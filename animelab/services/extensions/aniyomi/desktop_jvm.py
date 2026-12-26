"""Desktop native JVM runtime bridge for Anikku/Aniyomi APKs (Phase C of Hybrid Engine).

Lazily launches the local `animelab-desktop-extension-runtime.jar` worker using:
  1. An automatically detected system Java 17+ runtime (priority), or
  2. An on-demand lightweight `jlink` JRE installed in `~/.animan/runtime/jre/`.

Zero JVM processes or heavy imports occur at module import time (lazy-boot invariant).
If neither Java 17+ nor the runtime JAR is present (or `ANIMELAB_DISABLE_DESKTOP_JVM=1`),
`available()` returns False and AnimeLab transparently falls back to the pure-Python
engine (HTML + Phase A REST JSON/GraphQL interpreter).
"""
from __future__ import annotations

import asyncio
import atexit
import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

from animelab.errors import APIProblem
from animelab.models.anime import AnimeDetail, AnimeResult, Episode

logger = logging.getLogger("animelab.aniyomi.desktop_jvm")

_JAVA_VERSION_RE = re.compile(r'version\s+"(\d+)(?:\.(\d+))?')
_RELEASE_VERSION_RE = re.compile(r'JAVA_VERSION="(\d+)(?:\.(\d+))?')
_PROBE_LOCK = threading.Lock()
_CACHED_JAVA: Optional[Tuple[Optional[str], Optional[int], str]] = None
_CACHED_SYSTEM_JAVA: Optional[Tuple[Optional[str], Optional[int]]] = None
_CACHED_MANAGED_FP: Optional[Tuple[Any, ...]] = None


def _is_disabled_by_env() -> bool:
    return os.environ.get("ANIMELAB_DISABLE_DESKTOP_JVM", "").strip().lower() in ("1", "true", "yes", "on")


def managed_runtime_dir() -> Path:
    """User-writable directory where the on-demand desktop JVM runtime is installed."""
    override = os.environ.get("ANIMELAB_JVM_RUNTIME_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".animan" / "runtime"


def _managed_runtime_fingerprint() -> Tuple[Any, ...]:
    """Cheap filesystem fingerprint to detect cross-process installs/uninstalls immediately."""
    mdir = managed_runtime_dir()
    exe_name = "java.exe" if os.name == "nt" else "java"
    jar = mdir / "animelab-desktop-extension-runtime.jar"
    jre_exe = mdir / "jre" / "bin" / exe_name
    meta = mdir / "installed-manifest.json"

    def _stat_key(p: Path) -> Tuple[bool, int]:
        try:
            st = p.stat()
            return (True, int(st.st_mtime_ns))
        except OSError:
            return (False, 0)

    return (str(mdir), _stat_key(jar), _stat_key(jre_exe), _stat_key(meta))


def _app_roots() -> List[Path]:
    roots: List[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass))
    if getattr(sys, "frozen", False):
        roots.append(Path(sys.executable).resolve().parent)
    # Repo root: animelab/services/extensions/aniyomi/desktop_jvm.py -> 5 parents up
    roots.append(Path(__file__).resolve().parents[4])
    roots.append(Path.home() / ".animan")
    seen: set[str] = set()
    unique: List[Path] = []
    for r in roots:
        key = str(r)
        if key not in seen:
            seen.add(key)
            unique.append(r)
    return unique


def _probe_jre_release_major(java_exe: str) -> Optional[int]:
    """Read `<jre_home>/release` for instant, zero-subprocess verification of jlink JREs."""
    try:
        exe_path = Path(java_exe)
        jre_home = exe_path.parent.parent
        release_file = jre_home / "release"
        modules_file = jre_home / "lib" / "modules"
        if not release_file.is_file() or not modules_file.is_file():
            return None
        text = release_file.read_text(encoding="utf-8", errors="ignore")
        match = _RELEASE_VERSION_RE.search(text)
        if not match:
            return None
        major = int(match.group(1))
        if major == 1 and match.group(2):
            return int(match.group(2))
        return major
    except Exception:
        return None


def _probe_java_major(java_exe: str, *, allow_release_shortcut: bool = False) -> Optional[int]:
    if allow_release_shortcut:
        rel_major = _probe_jre_release_major(java_exe)
        if rel_major is not None and rel_major >= 17:
            return rel_major
    try:
        kwargs: Dict[str, Any] = {
            "stdin": subprocess.DEVNULL,
            "capture_output": True,
            "text": True,
            "timeout": 20,
            "check": False,
        }
        if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        proc = subprocess.run([java_exe, "-version"], **kwargs)
        out = (proc.stderr or "") + "\n" + (proc.stdout or "")
        match = _JAVA_VERSION_RE.search(out)
        if not match:
            return _probe_jre_release_major(java_exe)
        major = int(match.group(1))
        if major == 1 and match.group(2):
            return int(match.group(2))
        return major
    except Exception:
        # On Windows, Defender cold-scanning a freshly extracted jlink JRE can stall
        # `java.exe -version`; fall back to the jlink `release` metadata when present.
        return _probe_jre_release_major(java_exe)


def _system_java_candidates() -> List[Path]:
    exe_name = "java.exe" if os.name == "nt" else "java"
    candidates: List[Path] = []

    java_home = os.environ.get("JAVA_HOME", "").strip()
    if java_home:
        candidates.append(Path(java_home) / "bin" / exe_name)

    which_java = shutil.which("java")
    if which_java:
        candidates.append(Path(which_java))

    # Standard OS JDK/JRE installation directories
    if sys.platform.startswith("linux"):
        jvm_dir = Path("/usr/lib/jvm")
        if jvm_dir.is_dir():
            for sub in sorted(jvm_dir.iterdir(), reverse=True):
                if sub.is_dir():
                    candidates.append(sub / "bin" / "java")
    elif os.name == "nt":
        for base_env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            base = os.environ.get(base_env)
            if not base:
                continue
            for vendor in ("Eclipse Adoptium", "Java", "Microsoft", "Zulu", "BellSoft"):
                vdir = Path(base) / vendor
                if vdir.is_dir():
                    for sub in sorted(vdir.iterdir(), reverse=True):
                        candidates.append(sub / "bin" / "java.exe")
    elif sys.platform == "darwin":
        jvms = Path("/Library/Java/JavaVirtualMachines")
        if jvms.is_dir():
            for sub in sorted(jvms.iterdir(), reverse=True):
                candidates.append(sub / "Contents" / "Home" / "bin" / "java")
    return candidates


def _probe_first_valid(candidates: List[Tuple[Path, str]]) -> Tuple[Optional[str], Optional[int], str]:
    seen_paths: set[str] = set()
    for path, kind in candidates:
        try:
            if not path.is_file():
                continue
            resolved = str(path.resolve())
            if resolved in seen_paths:
                continue
            seen_paths.add(resolved)
            major = _probe_java_major(
                resolved,
                allow_release_shortcut=(kind in ("managed_jlink", "bundled_jlink")),
            )
            if major is not None and major >= 17:
                return (resolved, major, kind)
        except Exception:
            continue
    return (None, None, "none")


def find_system_java(*, force_refresh: bool = False) -> Tuple[Optional[str], Optional[int]]:
    """Locate a system-installed Java 17+ executable (ignoring AnimeLab managed/bundled JREs)."""
    global _CACHED_SYSTEM_JAVA
    if _is_disabled_by_env():
        return (None, None)
    with _PROBE_LOCK:
        if _CACHED_SYSTEM_JAVA is not None and not force_refresh:
            return _CACHED_SYSTEM_JAVA
        path, major, _ = _probe_first_valid([(p, "system") for p in _system_java_candidates()])
        _CACHED_SYSTEM_JAVA = (path, major)
        return _CACHED_SYSTEM_JAVA


def find_managed_jre() -> Tuple[Optional[str], Optional[int]]:
    """Locate the on-demand lightweight jlink JRE installed in `managed_runtime_dir()/jre`."""
    exe_name = "java.exe" if os.name == "nt" else "java"
    candidate = managed_runtime_dir() / "jre" / "bin" / exe_name
    path, major, _ = _probe_first_valid([(candidate, "managed_jlink")])
    return (path, major)


def find_java_executable(*, force_refresh: bool = False) -> Tuple[Optional[str], Optional[int], str]:
    """Locate a Java 17+ executable. Returns `(path, major_version, source_kind)`.

    Priority:
      1. Explicit `ANIMELAB_JVM_JAVA` environment override (`env`)
      2. System Java 17+ (`system`) — always preferred when already installed
      3. User-installed lightweight `jlink` JRE in `~/.animan/runtime/jre/` (`managed_jlink`)
      4. Dev/optional bundled `runtime/jre/` (`bundled_jlink`)
    """
    global _CACHED_JAVA, _CACHED_SYSTEM_JAVA, _CACHED_MANAGED_FP
    if _is_disabled_by_env():
        return (None, None, "disabled")
    with _PROBE_LOCK:
        fp = _managed_runtime_fingerprint()
        fp_changed = fp != _CACHED_MANAGED_FP
        if _CACHED_JAVA is not None and not force_refresh and not fp_changed:
            return _CACHED_JAVA
        if force_refresh:
            _CACHED_SYSTEM_JAVA = None

        exe_name = "java.exe" if os.name == "nt" else "java"
        candidates: List[Tuple[Path, str]] = []

        env_java = os.environ.get("ANIMELAB_JVM_JAVA", "").strip()
        if env_java:
            candidates.append((Path(env_java), "env"))

        # System Java 17+ always takes priority over AnimeLab's optional lightweight JRE
        for sys_cand in _system_java_candidates():
            candidates.append((sys_cand, "system"))

        # User-installed on-demand lightweight JRE (~/.animan/runtime/jre)
        managed_jre = managed_runtime_dir() / "jre" / "bin" / exe_name
        candidates.append((managed_jre, "managed_jlink"))

        # Optional local/dev runtime/jre directories
        for root in _app_roots():
            candidates.append((root / "runtime" / "jre" / "bin" / exe_name, "bundled_jlink"))

        best = _probe_first_valid(candidates)
        _CACHED_JAVA = best
        _CACHED_MANAGED_FP = fp
        return best


def find_runtime_jar() -> Optional[Path]:
    """Locate `animelab-desktop-extension-runtime.jar`."""
    if _is_disabled_by_env():
        return None
    env_jar = os.environ.get("ANIMELAB_JVM_RUNTIME_JAR", "").strip()
    if env_jar:
        p = Path(env_jar)
        if p.is_file():
            return p

    jar_name = "animelab-desktop-extension-runtime.jar"
    managed_jar = managed_runtime_dir() / jar_name
    if managed_jar.is_file():
        return managed_jar

    for root in _app_roots():
        for rel in (
            Path("runtime") / jar_name,
            Path("desktop-extension-runtime") / "build" / "libs" / jar_name,
        ):
            cand = root / rel
            if cand.is_file():
                return cand
    return None


def available(*, force_refresh: bool = False) -> bool:
    """Return True when Desktop JVM execution is enabled, Java 17+ is found, and the runtime JAR exists."""
    if _is_disabled_by_env():
        return False
    # Never compete with the real Android native APK runtime
    from animelab.services.extensions import android as android_extensions

    if android_extensions.available():
        return False
    java_exe, major, _ = find_java_executable(force_refresh=force_refresh)
    if not java_exe or not major or major < 17:
        return False
    return find_runtime_jar() is not None


def runtime_status(*, force_refresh: bool = False) -> Dict[str, Any]:
    java_exe, major, kind = find_java_executable(force_refresh=force_refresh)
    sys_java, sys_major = find_system_java(force_refresh=force_refresh)
    managed_jre_exe, managed_jre_major = find_managed_jre()
    jar = find_runtime_jar()
    mdir = managed_runtime_dir()
    managed_jar = mdir / "animelab-desktop-extension-runtime.jar"
    managed_jre_dir = mdir / "jre"
    return {
        "available": available(force_refresh=force_refresh),
        "running": desktop_jvm_runtime.is_running,
        "java_path": java_exe,
        "java_version": major,
        "jre_kind": kind,
        "system_java_available": bool(sys_java and sys_major and sys_major >= 17),
        "system_java_version": sys_major,
        "system_java_path": sys_java,
        "managed_jre_installed": bool(managed_jre_exe and managed_jre_major and managed_jre_major >= 17),
        "managed_jre_version": managed_jre_major,
        "jar_installed": jar is not None,
        "jar_path": str(jar) if jar else None,
        "managed_dir": str(mdir),
        "managed_has_files": managed_jar.is_file() or managed_jre_dir.exists(),
        "disabled": _is_disabled_by_env(),
    }


def _unpack_jvm_response(data: Dict[str, Any]) -> Any:
    if not data.get("ok"):
        code = str(data.get("code") or "extension_runtime_unavailable")
        if code == "verification_required":
            from animelab.services.network.http import VerificationRequired, source_http

            target_url = str(data.get("url") or "").strip()
            if target_url:
                try:
                    state = source_http.state(target_url)
                    with state.condition:
                        if not state.blocked_url:
                            state.blocked_url = target_url
                            state.blocked_scope = "domain"
                except Exception:
                    pass
            raise VerificationRequired(target_url)
        status, category = {
            "extension_untrusted": (409, "permission"),
            "source_operation_unsupported": (400, "validation"),
            "extension_abi_incompatible": (422, "validation"),
            "extension_runtime_unavailable": (503, "internal"),
            "extension_runtime_timeout": (504, "internal"),
            "extension_runtime_busy": (429, "rate_limit"),
            "extension_runtime_error": (502, "internal"),
            "cancelled": (409, "conflict"),
            "rate_limited": (429, "rate_limit"),
        }.get(code, (502, "network"))
        raise APIProblem(code, status=status, category=category)
    return data.get("result")


class DesktopJvmRuntime:
    """Manages a single lazy-started local JVM worker process for Desktop APK execution."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._proc: Optional[subprocess.Popen[str]] = None
        self._port: int = 0
        self._token: str = ""
        self._loaded_apks: Dict[str, Tuple[str, Dict[str, Any]]] = {}
        self._atexit_registered = False

    @property
    def is_running(self) -> bool:
        proc = self._proc
        return proc is not None and proc.poll() is None and self._port > 0

    def _data_dir(self) -> Path:
        base = os.environ.get("ANIMAN_DATA_DIR")
        root = Path(base) if base else (Path.home() / ".animan")
        d = root / "extensions" / "jvm_runtime"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _ensure_started_sync(self) -> Tuple[int, str]:
        with self._lock:
            if self.is_running:
                return (self._port, self._token)

            java_exe, major, kind = find_java_executable()
            jar_path = find_runtime_jar()
            if not java_exe or not major or major < 17 or not jar_path:
                raise RuntimeError("Desktop JVM extension runtime is unavailable (Java 17+ or runtime JAR missing).")

            self._token = secrets.token_hex(24)
            env = dict(os.environ)
            env["ANIMELAB_JVM_TOKEN"] = self._token
            env["ANIMELAB_JVM_DATA_DIR"] = str(self._data_dir())

            cmd = [
                java_exe,
                "-Xmx512m",
                "-Djava.awt.headless=true",
                "-Dfile.encoding=UTF-8",
                "-jar",
                str(jar_path),
                "--data-dir",
                str(self._data_dir()),
                "--port",
                "0",
            ]
            creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                creationflags=creationflags,
            )

            # Drain stderr on a daemon thread so the subprocess never deadlocks on logs
            stderr_lines: List[str] = []

            def _drain_stderr() -> None:
                if proc.stderr is None:
                    return
                try:
                    for line in proc.stderr:
                        line = line.rstrip()
                        if line:
                            if len(stderr_lines) < 30:
                                stderr_lines.append(line)
                            logger.debug("[desktop-jvm] %s", line)
                except Exception:
                    pass

            threading.Thread(target=_drain_stderr, name="desktop-jvm-stderr", daemon=True).start()

            ready_port = 0
            ready_event = threading.Event()
            ready_error: List[str] = []

            def _read_ready() -> None:
                nonlocal ready_port
                try:
                    assert proc.stdout is not None
                    for line in proc.stdout:
                        text = line.strip()
                        if not text:
                            continue
                        if text.startswith("{") and '"ready"' in text:
                            info = json.loads(text)
                            if info.get("ready") and int(info.get("port") or 0) > 0:
                                ready_port = int(info["port"])
                                ready_event.set()
                                # Keep draining stdout so buffer never fills
                                for _ in proc.stdout:
                                    pass
                                return
                except Exception as exc:
                    ready_error.append(str(exc))
                finally:
                    ready_event.set()

            threading.Thread(target=_read_ready, name="desktop-jvm-stdout", daemon=True).start()

            if not ready_event.wait(timeout=25.0) or ready_port <= 0:
                runCatching_kill = proc.terminate
                try:
                    runCatching_kill()
                    proc.wait(timeout=3)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                tail = " | ".join(stderr_lines[-5:]) if stderr_lines else (ready_error[0] if ready_error else "timeout")
                raise RuntimeError(f"Desktop JVM runtime failed to start: {tail}")

            self._proc = proc
            self._port = ready_port
            self._loaded_apks.clear()
            if not self._atexit_registered:
                atexit.register(self.stop)
                self._atexit_registered = True
            logger.info("[desktop-jvm] Started (%s Java %s) on 127.0.0.1:%d", kind, major, ready_port)
            return (self._port, self._token)

    def stop(self) -> None:
        with self._lock:
            proc = self._proc
            port = self._port
            token = self._token
            self._proc = None
            self._port = 0
            self._loaded_apks.clear()
            if proc is None:
                return
            if port > 0 and proc.poll() is None:
                try:
                    import httpx

                    httpx.post(
                        f"http://127.0.0.1:{port}/invoke",
                        headers={"Authorization": f"Bearer {token}"},
                        json={"operation": "shutdown"},
                        timeout=1.5,
                        trust_env=False,
                    )
                except Exception:
                    pass
            try:
                proc.wait(timeout=2.0)
            except Exception:
                try:
                    proc.terminate()
                    proc.wait(timeout=2.0)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass

    async def invoke(
        self,
        pkg: str,
        operation: str,
        source_id: str = "",
        payload: Optional[Dict[str, Any]] = None,
        *,
        timeout: float = 130.0,
    ) -> Any:
        import httpx

        op_id = uuid.uuid4().hex
        body = {
            "operationId": op_id,
            "pkg": pkg,
            "operation": operation,
            "sourceId": str(source_id) if source_id else "",
            "payload": payload or {},
        }
        last_exc: Optional[Exception] = None
        for attempt in range(2):
            port, token = await asyncio.to_thread(self._ensure_started_sync)
            try:
                async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
                    resp = await client.post(
                        f"http://127.0.0.1:{port}/invoke",
                        headers={"Authorization": f"Bearer {token}"},
                        json=body,
                    )
                    resp.raise_for_status()
                    data = resp.json()
                return _unpack_jvm_response(data)
            except asyncio.CancelledError:
                try:
                    async with httpx.AsyncClient(timeout=2.0, trust_env=False) as client:
                        await client.post(
                            f"http://127.0.0.1:{port}/invoke",
                            headers={"Authorization": f"Bearer {token}"},
                            json={"operation": "cancel", "payload": {"targetOperationId": op_id}},
                        )
                except Exception:
                    pass
                raise
            except (httpx.ConnectError, httpx.RemoteProtocolError, httpx.ReadError) as exc:
                last_exc = exc
                if attempt == 0 and not self.is_running:
                    self.stop()
                    continue
                raise APIProblem("extension_runtime_unavailable", status=503, category="internal") from exc
        raise APIProblem("extension_runtime_unavailable", status=503, category="internal")

    async def load_apk(self, apk_path: Path) -> Dict[str, Any]:
        resolved = str(apk_path.resolve())
        stat = apk_path.stat()
        cache_key = f"{resolved}:{stat.st_size}:{int(stat.st_mtime)}"
        cached = self._loaded_apks.get(resolved)
        if cached and cached[0] == cache_key and self.is_running:
            return cached[1]
        info = await self.invoke("", "load_apk", payload={"apkPath": resolved}, timeout=60.0)
        self._loaded_apks[resolved] = (cache_key, info)
        return info

    async def sync_cookies_for_url(self, url: str) -> None:
        """Forward AnimeLab WebView/session cookies for `url`'s domain into the Desktop JVM CookieManager."""
        if not url or not self.is_running:
            return
        try:
            from animelab.services.network.http import source_http

            cookies_dict = source_http.cookies_for_url(url) if hasattr(source_http, "cookies_for_url") else {}
            if not cookies_dict:
                return
            cookie_headers = [f"{k}={v}; Path=/" for k, v in cookies_dict.items() if k and v is not None]
            if cookie_headers:
                await self.invoke("", "set_cookies", payload={"url": url, "cookies": cookie_headers}, timeout=5.0)
        except Exception:
            pass


desktop_jvm_runtime = DesktopJvmRuntime()


def _is_local_extension_http_server_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return (
            parsed.scheme == "http"
            and (parsed.hostname or "").lower() in ("127.0.0.1", "localhost")
            and parsed.port is not None
            and parsed.port >= 1024
        )
    except Exception:
        return False


class DesktopJvmSource:
    """Executes an installed Desktop Anikku/Aniyomi APK natively via `DesktopJvmRuntime`."""

    runtime = "desktop-jvm"

    @staticmethod
    def _version(*values: Any) -> str:
        match = re.search(r"(?<![a-z])(vostfr|vf|vost|vo)(?![a-z])", " ".join(str(v or "") for v in values), re.I)
        return match.group(1).upper() if match else ""

    def __init__(
        self,
        pkg: str,
        apk_path: Path,
        metadata: Optional[Dict[str, Any]] = None,
        *,
        preferred_lang: str = "",
    ) -> None:
        self.pkg = pkg
        self.apk_path = apk_path
        self.preferred_lang = (preferred_lang or "").lower()
        self.metadata: Dict[str, Any] = metadata or {}
        self.native_id: str = str(self.metadata.get("id") or "")
        self.source_id: str = pkg
        self.name: str = str(self.metadata.get("name") or pkg.split(".")[-1].capitalize())
        self.lang: str = str(self.metadata.get("lang") or "all")
        self.base_url: str = str(self.metadata.get("baseUrl") or "").rstrip("/")
        self.supports_latest: bool = bool(self.metadata.get("supportsLatest", True))
        self._animes: Dict[str, Dict[str, Any]] = {}
        self._episodes: Dict[str, Dict[str, Any]] = {}
        self._loaded_pkg_info: Optional[Dict[str, Any]] = None
        self._load_lock = asyncio.Lock()

    async def _ensure_loaded(self) -> None:
        if self._loaded_pkg_info is not None and self.native_id and desktop_jvm_runtime.is_running:
            return
        async with self._load_lock:
            if self._loaded_pkg_info is not None and self.native_id and desktop_jvm_runtime.is_running:
                return
            info = await desktop_jvm_runtime.load_apk(self.apk_path)
            self._loaded_pkg_info = info
            sources = info.get("sources") or []
            if not sources:
                raise RuntimeError(f"APK {self.pkg} exported zero AnimeSource instances.")
            chosen = sources[0]
            if self.native_id:
                chosen = next((s for s in sources if str(s.get("id")) == self.native_id), chosen)
            elif self.preferred_lang:
                chosen = next((s for s in sources if str(s.get("lang") or "").lower() == self.preferred_lang), chosen)
            else:
                for pref in ("fr", "en", "all"):
                    cand = next((s for s in sources if str(s.get("lang") or "").lower() == pref), None)
                    if cand is not None:
                        chosen = cand
                        break
            self.metadata = chosen
            self.native_id = str(chosen["id"])
            self.name = str(chosen.get("name") or self.name)
            self.lang = str(chosen.get("lang") or self.lang)
            if chosen.get("baseUrl"):
                self.base_url = str(chosen["baseUrl"]).rstrip("/")
            self.supports_latest = bool(chosen.get("supportsLatest", False))

    async def call(self, operation: str, payload: Optional[Dict[str, Any]] = None) -> Any:
        await self._ensure_loaded()
        if self.base_url:
            await desktop_jvm_runtime.sync_cookies_for_url(self.base_url)
        full_payload = dict(payload or {})
        full_payload.setdefault("apkPath", str(self.apk_path.resolve()))
        return await desktop_jvm_runtime.invoke(self.pkg, operation, self.native_id, full_payload)

    def _result(self, item: Dict[str, Any]) -> AnimeResult:
        raw_url = str(item.get("url") or "")
        url = urljoin(self.base_url + "/", raw_url) if self.base_url else raw_url
        if len(self._animes) >= 5000:
            self._animes.pop(next(iter(self._animes)))
        self._animes[url] = item
        return AnimeResult(
            id=hashlib.sha256(f"{self.source_id}:{raw_url}".encode()).hexdigest()[:24],
            title=str(item.get("title") or raw_url),
            imageUrl=str(item.get("thumbnail_url") or ""),
            url=url,
            source=self.source_id,
            genres=[s.strip() for s in str(item.get("genre") or "").split(",") if s.strip()],
        )

    async def catalogue(self, operation: str, page: int = 1, query: str = "", filters: Any = None) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"page": page, "query": query}
        if filters is not None:
            payload["filters"] = filters
        result = await self.call(operation, payload)
        return {
            "results": [self._result(item) for item in (result.get("results") or [])],
            "hasNextPage": bool(result.get("hasNextPage")),
        }

    async def get_popular_anime(self, page: int = 1) -> List[AnimeResult]:
        return (await self.catalogue("popular", page=page))["results"]

    async def get_latest_releases(self) -> List[AnimeResult]:
        await self._ensure_loaded()
        op = "latest" if self.supports_latest else "popular"
        return (await self.catalogue(op, page=1))["results"]

    async def search_anime(self, query: str) -> List[AnimeResult]:
        return (await self.catalogue("search", page=1, query=query))["results"]

    async def get_anime_detail(self, anime_url: str) -> AnimeDetail:
        await self._ensure_loaded()
        anime_input = self._animes.get(anime_url) or {"url": anime_url, "title": anime_url}
        result = await self.call("detail", anime_input)
        item = result.get("anime") or anime_input
        version = self._version(item.get("title"), item.get("url"))
        raw_episodes = list(result.get("episodes") or [])
        seasons_list = list(result.get("seasons") or [])
        if not raw_episodes and str(item.get("fetch_type") or "").upper() == "SEASONS" and not seasons_list:
            season_payload = await self.call("seasons", item)
            item = season_payload.get("anime") or item
            seasons_list = list(season_payload.get("seasons") or [])

        episodes: List[Episode] = []
        if not raw_episodes and seasons_list:
            max_seasons = seasons_list[:24]
            multi_seasons = len(max_seasons) > 1
            for s_idx, season_item in enumerate(max_seasons, 1):
                try:
                    sub_detail = await self.call("detail", {**season_item, "fetch_type": "Episodes"})
                except asyncio.CancelledError:
                    raise
                except Exception:
                    continue
                season_title = str(season_item.get("title") or "").strip()
                for row in (sub_detail.get("episodes") or []):
                    absolute = urljoin(self.base_url + "/", row["url"]) if self.base_url else row["url"]
                    self._episodes[absolute] = row
                    number = row.get("episode_number", -1)
                    ep_name = row.get("name") or f"Épisode {len(episodes) + 1}"
                    if multi_seasons and season_title:
                        ep_name = f"{season_title} — {ep_name}"
                    episodes.append(
                        Episode(
                            number=int(number) if isinstance(number, (int, float)) and number >= 0 and float(number).is_integer() else len(episodes) + 1,
                            title=ep_name,
                            playerUrl=absolute,
                            downloadPageUrl=absolute,
                            version=self._version(ep_name, row.get("url"), row.get("scanlator")) or version,
                            synopsis=row.get("summary"),
                            thumbnailUrl=row.get("preview_url"),
                        )
                    )
        else:
            for idx, row in enumerate(raw_episodes, 1):
                absolute = urljoin(self.base_url + "/", row["url"]) if self.base_url else row["url"]
                self._episodes[absolute] = row
                number = row.get("episode_number", -1)
                episodes.append(
                    Episode(
                        number=int(number) if isinstance(number, (int, float)) and number >= 0 and float(number).is_integer() else idx,
                        title=row.get("name") or f"Épisode {idx}",
                        playerUrl=absolute,
                        downloadPageUrl=absolute,
                        version=self._version(row.get("name"), row.get("url"), row.get("scanlator")) or version,
                        synopsis=row.get("summary"),
                        thumbnailUrl=row.get("preview_url"),
                    )
                )

        related_seasons: List[AnimeResult] = []
        for s_item in seasons_list[:24]:
            raw_s_url = str(s_item.get("url") or "").strip()
            if not raw_s_url:
                continue
            abs_s_url = urljoin(self.base_url + "/", raw_s_url) if self.base_url else raw_s_url
            self._animes[abs_s_url] = s_item
            related_seasons.append(
                AnimeResult(
                    id=hashlib.sha256(f"{self.source_id}:{raw_s_url}".encode()).hexdigest()[:24],
                    title=str(s_item.get("title") or abs_s_url),
                    imageUrl=str(s_item.get("thumbnail_url") or item.get("thumbnail_url") or ""),
                    url=abs_s_url,
                    type="Season",
                    source=self.source_id,
                )
            )

        related_anime: List[AnimeResult] = []
        if self.metadata.get("supportsRelatedAnime"):
            try:
                rel_groups = await self.call("related", item)
                for group in (rel_groups or []):
                    for r_item in (group.get("animes") or [])[:12]:
                        raw_r_url = str(r_item.get("url") or "").strip()
                        if not raw_r_url:
                            continue
                        abs_r_url = urljoin(self.base_url + "/", raw_r_url) if self.base_url else raw_r_url
                        self._animes[abs_r_url] = r_item
                        related_anime.append(
                            AnimeResult(
                                id=hashlib.sha256(f"{self.source_id}:{raw_r_url}".encode()).hexdigest()[:24],
                                title=str(r_item.get("title") or abs_r_url),
                                imageUrl=str(r_item.get("thumbnail_url") or ""),
                                url=abs_r_url,
                                type="Suggestion",
                                source=self.source_id,
                            )
                        )
            except Exception:
                pass

        return AnimeDetail(
            title=str(item.get("title") or anime_url),
            url=anime_url,
            source=self.source_id,
            imageUrl=str(item.get("thumbnail_url") or ""),
            synopsis=str(item.get("description") or ""),
            genres=[s.strip() for s in str(item.get("genre") or "").split(",") if s.strip()],
            version=version,
            episodes=episodes,
            relatedSeasons=related_seasons,
            relatedAnime=related_anime,
        )

    async def get_episode_sources(self, play_url: str) -> List[Dict[str, Any]]:
        await self._ensure_loaded()
        ep_input = self._episodes.get(play_url) or {"url": play_url, "name": play_url}
        hosts = await self.call("hosters", ep_input)

        sem = asyncio.Semaphore(4)

        async def _load_host(host: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
            videos = host.get("videoList")
            if videos is None or (host.get("lazy") and not videos):
                async with sem:
                    try:
                        videos = await self.call("videos", host)
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        videos = []
            return (host, videos or [])

        host_results = await asyncio.gather(*(_load_host(h) for h in (hosts or [])))
        sources: List[Dict[str, Any]] = []
        for host, videos in host_results:
            for video in videos:
                raw_url = str(video.get("videoUrl") or "").replace(r"\/", "/").strip()
                if not raw_url:
                    try:
                        resolved = await self.call("resolve_video", video)
                        if isinstance(resolved, dict) and resolved.get("videoUrl"):
                            video = resolved
                            raw_url = str(resolved.get("videoUrl") or "").replace(r"\/", "/").strip()
                    except Exception:
                        pass
                if not raw_url:
                    continue
                if not _is_local_extension_http_server_url(raw_url):
                    from animelab.security.policy import is_safe_url

                    if not is_safe_url(raw_url):
                        continue
                hdrs = {k: v for k, v in (video.get("headers") or []) if isinstance(k, str) and isinstance(v, str)}
                title = str(video.get("videoTitle") or "").strip()
                server_name = str(host.get("hosterName") or self.name).strip()
                res = video.get("resolution")
                quality = f"{res}p" if res else (title or "auto")
                sources.append(
                    {
                        "name": title or server_name,
                        "server": server_name,
                        "label": title or server_name,
                        "url": raw_url,
                        "quality": quality,
                        "is_hls": ".m3u8" in raw_url.lower(),
                        "format": "hls" if ".m3u8" in raw_url.lower() else "direct",
                        "headers": hdrs,
                        "referer": hdrs.get("Referer") or hdrs.get("referer") or (self.base_url + "/"),
                        "subtitles": [
                            {"url": str(t.get("url") or "").strip(), "lang": str(t.get("lang") or "und")}
                            for t in (video.get("subtitleTracks") or [])
                            if str(t.get("url") or "").strip()
                        ],
                        "audio_tracks": [
                            {"url": str(t.get("url") or "").strip(), "lang": str(t.get("lang") or "und")}
                            for t in (video.get("audioTracks") or [])
                            if str(t.get("url") or "").strip()
                        ],
                        "native_video": video,
                    }
                )
        return sources
