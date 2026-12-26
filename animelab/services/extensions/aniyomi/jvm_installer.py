"""On-demand installer for the AnimeLab Desktop Anikku JVM runtime.

Designed to be pure-stdlib (with optional `cryptography` for optional Ed25519 signature
verification) so it can be imported directly by both the Qt Desktop Launcher (even when
the FastAPI server is stopped) and the FastAPI extensions router without violating
AnimeLab's lazy-boot invariants.

Distribution model (B1-a):
  - Fetches assets from the dedicated GitHub release tag `desktop-jvm-runtime`.
  - Modular 2-brick download into `~/.animan/runtime/`:
      1. `runtime-anikku-bridge.jar` (~20 MB, universal across OSes)
      2. `runtime-anikku-jre-<platform>.(zip|tar.gz)` (~25 MB, downloaded ONLY when
         no system Java 17+ is detected, or when explicitly requested with `mode="full"`).
  - Always checks SHA-256 against `SHA256SUMS.txt` / `runtime-manifest.json` when present.
  - Ed25519 signature (`SHA256SUMS.txt.sig`) verification is optional by default:
    verified when present (rejecting forged signatures), skipped cleanly if absent
    unless `ANIMELAB_JVM_RUNTIME_REQUIRE_SIGNATURE=1`.
  - Atomic installation + immediate hot-reload via `desktop_jvm.find_java_executable(force_refresh=True)`.
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import logging
import os
import platform
import shutil
import stat
import sys
import tarfile
import tempfile
import threading
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from animelab.services.extensions.aniyomi import desktop_jvm

logger = logging.getLogger("animelab.aniyomi.jvm_installer")

DEFAULT_RELEASE_API_URL = (
    "https://api.github.com/repos/loeuf237/animelab/releases/tags/desktop-jvm-runtime"
)
BRIDGE_ASSET_NAME = "runtime-anikku-bridge.jar"
LOCAL_BRIDGE_NAME = "animelab-desktop-extension-runtime.jar"
MANIFEST_ASSET_NAME = "runtime-manifest.json"
CHECKSUMS_ASSET_NAME = "SHA256SUMS.txt"
SIGNATURE_ASSET_NAME = "SHA256SUMS.txt.sig"
INSTALLED_META_NAME = "installed-manifest.json"

MAX_META_BYTES = 2 * 1024 * 1024
MAX_ASSET_BYTES = 200 * 1024 * 1024
CHUNK_SIZE = 128 * 1024

RELEASE_SIGNING_PUBLIC_KEY_PEM = (
    "-----BEGIN PUBLIC KEY-----\n"
    "MCowBQYDK2VwAyEA+GK+yJRLrQE3wd7B1vg+ZJzRXAu/HZXUbMZKm8GmqAI=\n"
    "-----END PUBLIC KEY-----"
)

ProgressCallback = Callable[[Dict[str, Any]], None]


class InstallCancelled(RuntimeError):
    """Raised when the user cancels an active runtime download."""


def _is_android_env() -> bool:
    return bool(os.environ.get("ANDROID_ROOT") or os.environ.get("ANDROID_DATA")) or sys.platform == "android"


def current_platform_label() -> Optional[str]:
    """Map current desktop OS/architecture to the release JRE asset platform label."""
    if _is_android_env():
        return None
    machine = (platform.machine() or "").lower()
    if sys.platform == "win32":
        if machine in ("amd64", "x86_64", "x64", ""):
            return "Windows-x64"
        return None
    if sys.platform.startswith("linux"):
        if machine in ("x86_64", "amd64", "x64"):
            return "Linux-x64"
        return None
    if sys.platform == "darwin":
        if machine in ("arm64", "aarch64"):
            return "macOS-arm64"
        if machine in ("x86_64", "amd64", "x64"):
            return "macOS-x64"
        return None
    return None


def _release_api_url() -> str:
    override = os.environ.get("ANIMELAB_JVM_RUNTIME_RELEASE_URL", "").strip()
    return override or DEFAULT_RELEASE_API_URL


def _validate_download_url(url: str) -> str:
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    override_set = bool(os.environ.get("ANIMELAB_JVM_RUNTIME_RELEASE_URL", "").strip())
    if override_set and parsed.scheme in ("http", "https") and host in ("127.0.0.1", "localhost", "::1"):
        return url
    if parsed.scheme != "https" or not host or parsed.username or parsed.password:
        raise ValueError(f"Unsupported runtime download URL: {url}")
    if host == "localhost" or host.endswith((".localhost", ".local")):
        raise ValueError(f"Blocked local runtime download URL: {url}")
    try:
        if not ipaddress.ip_address(host).is_global:
            raise ValueError(f"Blocked non-public runtime download URL: {url}")
    except ValueError as exc:
        if "Blocked" in str(exc):
            raise
    return url


def _http_get_bytes(url: str, *, max_bytes: int = MAX_META_BYTES, timeout: float = 30.0) -> bytes:
    safe_url = _validate_download_url(url)
    req = Request(
        safe_url,
        headers={
            "User-Agent": "AnimeLab-Desktop-Runtime-Installer/1.0",
            "Accept": "application/vnd.github+json, application/octet-stream, */*",
        },
    )
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310
        data = bytearray()
        while True:
            chunk = resp.read(CHUNK_SIZE)
            if not chunk:
                break
            data.extend(chunk)
            if len(data) > max_bytes:
                raise ValueError(f"Response from {safe_url} exceeds {max_bytes} bytes")
        return bytes(data)


def _download_file(
    url: str,
    dest: Path,
    *,
    cancel_event: Optional[threading.Event] = None,
    on_chunk: Optional[Callable[[int, int], None]] = None,
    timeout: float = 60.0,
) -> Tuple_Sha_Size:
    safe_url = _validate_download_url(url)
    req = Request(
        safe_url,
        headers={
            "User-Agent": "AnimeLab-Desktop-Runtime-Installer/1.0",
            "Accept": "application/octet-stream, */*",
        },
    )
    hasher = hashlib.sha256()
    downloaded = 0
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310
        raw_len = resp.headers.get("Content-Length")
        total = int(raw_len) if raw_len and raw_len.isdigit() else 0
        with dest.open("wb") as fh:
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise InstallCancelled("Installation cancelled")
                chunk = resp.read(CHUNK_SIZE)
                if not chunk:
                    break
                downloaded += len(chunk)
                if downloaded > MAX_ASSET_BYTES:
                    raise ValueError(f"Downloaded asset exceeds {MAX_ASSET_BYTES} bytes")
                fh.write(chunk)
                hasher.update(chunk)
                if on_chunk is not None:
                    on_chunk(downloaded, total)
    return (hasher.hexdigest(), downloaded)


Tuple_Sha_Size = tuple[str, int]


def _parse_sha256sums(raw: bytes) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for line in raw.decode("utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        digest, name = parts[0].strip().lower(), parts[1].strip().lstrip("*")
        if len(digest) == 64:
            mapping[name] = digest
    return mapping


def _get_public_key_pem() -> bytes:
    override = os.environ.get("ANIMELAB_UPDATE_PUBLIC_KEY_PEM", "").strip()
    if override:
        return (override.replace("\\n", "\n").rstrip() + "\n").encode("utf-8")
    return RELEASE_SIGNING_PUBLIC_KEY_PEM.encode("utf-8")


def _verify_optional_signature(sums_bytes: bytes, sig_bytes: Optional[bytes]) -> bool:
    """Verify Ed25519 signature over SHA256(SHA256SUMS.txt) when present.

    Returns True if verified, False if absent/skipped (optional mode).
    Raises ValueError if a signature IS present and invalid, or if missing when
    `ANIMELAB_JVM_RUNTIME_REQUIRE_SIGNATURE=1` is explicitly set.
    """
    require_sig = os.environ.get("ANIMELAB_JVM_RUNTIME_REQUIRE_SIGNATURE", "").strip().lower() in (
        "1",
        "true",
        "yes",
    )
    if not sig_bytes:
        if require_sig:
            raise ValueError("Missing required Ed25519 signature for desktop JVM runtime")
        return False

    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519
    except Exception:
        if require_sig:
            raise ValueError("cryptography package is required to verify runtime signature")
        logger.warning("cryptography unavailable; skipping optional Ed25519 signature check")
        return False

    pub = serialization.load_pem_public_key(_get_public_key_pem())
    if not isinstance(pub, ed25519.Ed25519PublicKey):
        raise ValueError("Invalid Ed25519 public key configured for runtime verification")
    try:
        raw_sig = base64.b64decode(sig_bytes.strip(), validate=True)
    except Exception as exc:
        raise ValueError("Malformed Ed25519 signature file") from exc

    sums_sha = hashlib.sha256(sums_bytes).hexdigest().encode("ascii")
    try:
        pub.verify(raw_sig, sums_sha)
    except InvalidSignature as exc:
        raise ValueError("Invalid Ed25519 signature for desktop JVM runtime") from exc
    return True


def _safe_extract_archive(archive_path: Path, dest_dir: Path) -> Path:
    """Safely extract a JRE `.zip` or `.tar.gz` archive and return the extracted `jre` root."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest_dir.resolve()

    if archive_path.name.endswith(".zip"):
        with zipfile.ZipFile(archive_path, "r") as zf:
            for info in zf.infolist():
                normalized = info.filename.replace("\\", "/")
                member_path = Path(normalized)
                if member_path.is_absolute() or ".." in member_path.parts:
                    raise ValueError(f"Unsafe zip entry path: {info.filename}")
                target = (dest_resolved / member_path).resolve()
                if dest_resolved != target and dest_resolved not in target.parents:
                    raise ValueError(f"Zip entry escapes destination: {info.filename}")
                if info.is_dir() or normalized.endswith("/"):
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(info, "r") as src, target.open("wb") as dst:
                        shutil.copyfileobj(src, dst)
                    unix_mode = (info.external_attr >> 16) & 0o777
                    if unix_mode and os.name != "nt":
                        target.chmod(unix_mode)
    elif archive_path.name.endswith((".tar.gz", ".tgz")):
        with tarfile.open(archive_path, "r:gz") as tf:
            for member in tf.getmembers():
                member_path = Path(member.name)
                if member_path.is_absolute() or ".." in member_path.parts:
                    raise ValueError(f"Unsafe tar entry path: {member.name}")
                target = (dest_resolved / member_path).resolve()
                if dest_resolved != target and dest_resolved not in target.parents:
                    raise ValueError(f"Tar entry escapes destination: {member.name}")
                if member.issym() or member.islnk():
                    link_target = (target.parent / member.linkname).resolve()
                    if dest_resolved != link_target and dest_resolved not in link_target.parents:
                        raise ValueError(f"Unsafe symlink in tar archive: {member.name} -> {member.linkname}")
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                elif member.isfile():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    extracted = tf.extractfile(member)
                    if extracted is not None:
                        with extracted, target.open("wb") as dst:
                            shutil.copyfileobj(extracted, dst)
                    if os.name != "nt":
                        target.chmod(member.mode & 0o777)
                elif member.issym():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists() or target.is_symlink():
                        target.unlink()
                    os.symlink(member.linkname, target)
    else:
        raise ValueError(f"Unsupported JRE archive format: {archive_path.name}")

    jre_root = dest_resolved / "jre"
    if not jre_root.is_dir():
        # Support archives whose top-level directory is already the JRE root
        if (dest_resolved / "bin").is_dir():
            jre_root = dest_resolved
        else:
            children = [p for p in dest_resolved.iterdir() if p.is_dir()]
            if len(children) == 1 and (children[0] / "bin").is_dir():
                jre_root = children[0]
            else:
                raise ValueError("Extracted JRE archive is missing expected 'jre/bin' structure")

    # Ensure executables inside bin/ and lib/jspawnhelper remain executable on Unix
    if os.name != "nt":
        bin_dir = jre_root / "bin"
        if bin_dir.is_dir():
            for exe in bin_dir.iterdir():
                if exe.is_file():
                    exe.chmod(exe.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        for helper in (jre_root / "lib" / "jspawnhelper", jre_root / "lib" / "jexec"):
            if helper.is_file():
                helper.chmod(helper.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    return jre_root


def _read_installed_meta(runtime_dir: Path) -> Dict[str, Any]:
    meta_path = runtime_dir / INSTALLED_META_NAME
    if not meta_path.is_file():
        return {}
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


class DesktopJvmInstaller:
    """Coordinates status inspection, background download/install, cancellation, and removal."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._installing = False
        self._phase = "idle"
        self._percent = 0
        self._downloaded_bytes = 0
        self._total_bytes = 0
        self._current_file = ""
        self._error: Optional[str] = None
        self._cancel_event: Optional[threading.Event] = None
        self._worker: Optional[threading.Thread] = None

    def _update_progress(
        self,
        *,
        phase: str,
        percent: int,
        downloaded_bytes: int = 0,
        total_bytes: int = 0,
        current_file: str = "",
        callback: Optional[ProgressCallback] = None,
    ) -> None:
        with self._lock:
            self._phase = phase
            self._percent = max(0, min(100, int(percent)))
            self._downloaded_bytes = max(0, int(downloaded_bytes))
            self._total_bytes = max(0, int(total_bytes))
            self._current_file = current_file
            snapshot = {
                "installing": self._installing,
                "phase": self._phase,
                "percent": self._percent,
                "downloaded_bytes": self._downloaded_bytes,
                "total_bytes": self._total_bytes,
                "current_file": self._current_file,
            }
        if callback is not None:
            try:
                callback(snapshot)
            except Exception:
                pass

    def status(self, *, force_refresh: bool = False) -> Dict[str, Any]:
        platform_label = current_platform_label()
        supported = (not _is_android_env()) and (platform_label is not None)
        rt = desktop_jvm.runtime_status(force_refresh=force_refresh)
        mdir = desktop_jvm.managed_runtime_dir()
        meta = _read_installed_meta(mdir)

        if not supported or rt.get("disabled"):
            recommended_action = "none"
            estimated_mb = 0
        elif rt.get("available"):
            recommended_action = "none"
            estimated_mb = 0
        elif rt.get("system_java_available"):
            recommended_action = "install_bridge"
            estimated_mb = 20
        else:
            recommended_action = "install_full"
            estimated_mb = 45

        with self._lock:
            install_state = {
                "installing": self._installing,
                "phase": self._phase,
                "percent": self._percent,
                "downloaded_bytes": self._downloaded_bytes,
                "total_bytes": self._total_bytes,
                "current_file": self._current_file,
                "error": self._error,
            }

        return {
            **rt,
            **install_state,
            "supported": supported,
            "platform_label": platform_label,
            "recommended_action": recommended_action,
            "estimated_download_mb": estimated_mb,
            "installed_at": meta.get("installed_at"),
            "installed_commit": meta.get("commit"),
            "signature_verified": meta.get("signature_verified"),
        }

    def install(
        self,
        *,
        mode: str = "auto",
        on_progress: Optional[ProgressCallback] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> Dict[str, Any]:
        """Synchronously download, verify, extract, and hot-reload the desktop JVM runtime."""
        if mode not in ("auto", "bridge", "full"):
            raise ValueError(f"Unsupported install mode: {mode}")

        platform_label = current_platform_label()
        if _is_android_env() or not platform_label:
            raise RuntimeError("Desktop JVM runtime installation is not supported on this platform")

        ev = cancel_event or threading.Event()
        with self._lock:
            if self._installing:
                raise RuntimeError("A runtime installation is already in progress")
            self._installing = True
            self._error = None
            self._cancel_event = ev
            self._phase = "fetching_metadata"
            self._percent = 2
            self._downloaded_bytes = 0
            self._total_bytes = 0
            self._current_file = ""

        try:
            self._update_progress(phase="fetching_metadata", percent=3, callback=on_progress)
            release_raw = _http_get_bytes(_release_api_url())
            release = json.loads(release_raw.decode("utf-8"))
            assets_list = release.get("assets") if isinstance(release, dict) else None
            if not isinstance(assets_list, list):
                raise RuntimeError("Desktop JVM runtime release does not expose downloadable assets")

            assets: Dict[str, Dict[str, Any]] = {}
            for item in assets_list:
                if isinstance(item, dict) and item.get("name") and item.get("browser_download_url"):
                    assets[str(item["name"])] = item

            bridge_asset = assets.get(BRIDGE_ASSET_NAME)
            if not bridge_asset:
                raise RuntimeError(f"Missing {BRIDGE_ASSET_NAME} in desktop-jvm-runtime release")

            sys_java, sys_major = desktop_jvm.find_system_java(force_refresh=True)
            has_system_java = bool(sys_java and sys_major and sys_major >= 17)
            need_jre = mode == "full" or (mode == "auto" and not has_system_java)

            jre_asset: Optional[Dict[str, Any]] = None
            if need_jre:
                ext = "zip" if platform_label.startswith("Windows") else "tar.gz"
                jre_name = f"runtime-anikku-jre-{platform_label}.{ext}"
                jre_asset = assets.get(jre_name)
                if not jre_asset:
                    raise RuntimeError(f"Missing {jre_name} for {platform_label} in desktop-jvm-runtime release")

            # Fetch optional manifest, checksums, and signature
            expected_hashes: Dict[str, str] = {}
            manifest_commit: Optional[str] = None
            if MANIFEST_ASSET_NAME in assets:
                try:
                    mdata = json.loads(_http_get_bytes(assets[MANIFEST_ASSET_NAME]["browser_download_url"]).decode("utf-8"))
                    manifest_commit = mdata.get("commit")
                    bridge_info = mdata.get("bridge") if isinstance(mdata, dict) else None
                    if isinstance(bridge_info, dict) and bridge_info.get("sha256"):
                        expected_hashes[BRIDGE_ASSET_NAME] = str(bridge_info["sha256"]).lower()
                    jres_info = mdata.get("jres") if isinstance(mdata, dict) else None
                    if isinstance(jres_info, dict) and platform_label in jres_info:
                        jinfo = jres_info[platform_label]
                        if isinstance(jinfo, dict) and jinfo.get("filename") and jinfo.get("sha256"):
                            expected_hashes[str(jinfo["filename"])] = str(jinfo["sha256"]).lower()
                except Exception as exc:
                    logger.warning("Could not parse optional runtime-manifest.json: %s", exc)

            signature_verified: Optional[bool] = None
            if CHECKSUMS_ASSET_NAME in assets:
                sums_bytes = _http_get_bytes(assets[CHECKSUMS_ASSET_NAME]["browser_download_url"])
                sig_bytes: Optional[bytes] = None
                if SIGNATURE_ASSET_NAME in assets:
                    sig_bytes = _http_get_bytes(assets[SIGNATURE_ASSET_NAME]["browser_download_url"])
                signature_verified = _verify_optional_signature(sums_bytes, sig_bytes)
                expected_hashes.update(_parse_sha256sums(sums_bytes))
            else:
                signature_verified = _verify_optional_signature(b"", None)

            if ev.is_set():
                raise InstallCancelled("Installation cancelled")

            mdir = desktop_jvm.managed_runtime_dir()
            mdir.mkdir(parents=True, exist_ok=True)
            existing_meta = _read_installed_meta(mdir)
            existing_files = existing_meta.get("files") if isinstance(existing_meta.get("files"), dict) else {}

            # Skip already-installed up-to-date bricks so re-running never re-downloads 45 MB needlessly
            existing_bridge = mdir / LOCAL_BRIDGE_NAME
            bridge_up_to_date = False
            if existing_bridge.is_file():
                expected_bridge_sha = expected_hashes.get(BRIDGE_ASSET_NAME)
                recorded_bridge_sha = str(existing_files.get(BRIDGE_ASSET_NAME) or "").lower()
                if expected_bridge_sha and recorded_bridge_sha == expected_bridge_sha.lower():
                    bridge_up_to_date = True
                elif expected_bridge_sha:
                    h = hashlib.sha256()
                    with existing_bridge.open("rb") as fh:
                        for chunk in iter(lambda: fh.read(CHUNK_SIZE), b""):
                            h.update(chunk)
                    bridge_up_to_date = h.hexdigest().lower() == expected_bridge_sha.lower()

            managed_jre_exe, managed_jre_major = desktop_jvm.find_managed_jre()
            managed_jre_ok = bool(managed_jre_exe and managed_jre_major and managed_jre_major >= 17)
            jre_up_to_date = False
            if jre_asset is not None and managed_jre_ok:
                jname = str(jre_asset["name"])
                expected_jre_sha = expected_hashes.get(jname)
                recorded_jre_sha = str(existing_files.get(jname) or "").lower()
                if not expected_jre_sha or recorded_jre_sha == expected_jre_sha.lower():
                    jre_up_to_date = True

            downloads: list[tuple[str, Dict[str, Any]]] = []
            if not bridge_up_to_date:
                downloads.append((BRIDGE_ASSET_NAME, bridge_asset))
            if jre_asset is not None and not jre_up_to_date:
                downloads.append((str(jre_asset["name"]), jre_asset))

            if not downloads:
                desktop_jvm.find_java_executable(force_refresh=True)
                self._update_progress(phase="ready", percent=100, callback=on_progress)
                return self.status(force_refresh=True)

            total_expected = sum(int(item.get("size") or 0) for _, item in downloads)
            completed_before = 0

            with tempfile.TemporaryDirectory(prefix=".animelab-jvm-stage-", dir=str(mdir)) as stage_str:
                stage = Path(stage_str)
                staged_bridge: Optional[Path] = None
                staged_jre_dir: Optional[Path] = None
                recorded_hashes: Dict[str, str] = {
                    str(k): str(v) for k, v in existing_files.items() if isinstance(k, str) and isinstance(v, str)
                }

                for filename, asset in downloads:
                    dest = stage / filename
                    asset_size = int(asset.get("size") or 0)

                    def _on_chunk(dl: int, cur_total: int, fname: str = filename, base: int = completed_before) -> None:
                        denom = total_expected or cur_total or 1
                        overall = base + dl
                        pct = 5 + int((overall / denom) * 75)
                        self._update_progress(
                            phase="downloading",
                            percent=min(80, pct),
                            downloaded_bytes=overall,
                            total_bytes=total_expected or cur_total,
                            current_file=fname,
                            callback=on_progress,
                        )

                    self._update_progress(
                        phase="downloading",
                        percent=5 + int((completed_before / max(total_expected, 1)) * 75),
                        downloaded_bytes=completed_before,
                        total_bytes=total_expected,
                        current_file=filename,
                        callback=on_progress,
                    )
                    actual_sha, actual_size = _download_file(
                        str(asset["browser_download_url"]),
                        dest,
                        cancel_event=ev,
                        on_chunk=_on_chunk,
                    )
                    completed_before += actual_size or asset_size

                    expected = expected_hashes.get(filename)
                    if expected and actual_sha.lower() != expected.lower():
                        raise ValueError(
                            f"SHA-256 mismatch for {filename}: expected {expected[:12]}…, got {actual_sha[:12]}…"
                        )
                    recorded_hashes[filename] = actual_sha

                    if filename == BRIDGE_ASSET_NAME:
                        staged_bridge = dest
                    else:
                        self._update_progress(
                            phase="extracting",
                            percent=85,
                            downloaded_bytes=completed_before,
                            total_bytes=total_expected or completed_before,
                            current_file=filename,
                            callback=on_progress,
                        )
                        staged_jre_dir = _safe_extract_archive(dest, stage / "extracted")

                if ev.is_set():
                    raise InstallCancelled("Installation cancelled")

                self._update_progress(
                    phase="installing",
                    percent=94,
                    downloaded_bytes=completed_before,
                    total_bytes=total_expected or completed_before,
                    current_file=LOCAL_BRIDGE_NAME,
                    callback=on_progress,
                )

                # Stop any running JVM worker before swapping files (especially important on Windows)
                try:
                    desktop_jvm.desktop_jvm_runtime.stop()
                except Exception:
                    pass

                if staged_bridge is not None:
                    tmp_jar = mdir / f".{LOCAL_BRIDGE_NAME}.tmp"
                    shutil.copy2(staged_bridge, tmp_jar)
                    os.replace(tmp_jar, mdir / LOCAL_BRIDGE_NAME)

                if staged_jre_dir is not None:
                    target_jre = mdir / "jre"
                    backup_jre = mdir / ".jre.old"
                    if backup_jre.exists():
                        shutil.rmtree(backup_jre, ignore_errors=True)
                    moved_old = False
                    try:
                        if target_jre.exists():
                            target_jre.rename(backup_jre)
                            moved_old = True
                        shutil.move(str(staged_jre_dir), str(target_jre))
                    except Exception:
                        if moved_old and not target_jre.exists() and backup_jre.exists():
                            backup_jre.rename(target_jre)
                        raise
                    finally:
                        if backup_jre.exists():
                            shutil.rmtree(backup_jre, ignore_errors=True)

                meta_payload = {
                    "schema_version": 1,
                    "installed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "commit": manifest_commit,
                    "platform_label": platform_label,
                    "mode": mode,
                    "signature_verified": signature_verified,
                    "files": recorded_hashes,
                }
                (mdir / INSTALLED_META_NAME).write_text(
                    json.dumps(meta_payload, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )

            # Hot-reload Java & JAR detection immediately without restarting AnimeLab
            desktop_jvm.find_java_executable(force_refresh=True)
            self._update_progress(
                phase="ready",
                percent=100,
                downloaded_bytes=completed_before,
                total_bytes=total_expected or completed_before,
                current_file="",
                callback=on_progress,
            )
            return self.status(force_refresh=True)
        except InstallCancelled:
            with self._lock:
                self._phase = "cancelled"
                self._error = None
            raise
        except Exception as exc:
            with self._lock:
                self._phase = "error"
                self._error = str(exc)
            raise
        finally:
            with self._lock:
                self._installing = False
                self._cancel_event = None

    def start_install(self, *, mode: str = "auto") -> Dict[str, Any]:
        """Launch installation in a background daemon thread (for non-blocking API calls)."""
        with self._lock:
            if self._installing:
                return self.status()
            ev = threading.Event()
            self._cancel_event = ev

            def _runner() -> None:
                try:
                    self.install(mode=mode, cancel_event=ev)
                except InstallCancelled:
                    logger.info("Desktop JVM runtime installation cancelled by user")
                except Exception as exc:
                    logger.warning("Desktop JVM runtime installation failed: %s", exc)

            worker = threading.Thread(target=_runner, daemon=True, name="AnimeLabDesktopJvmInstall")
            self._worker = worker
            worker.start()

        # Give thread a tiny slice to flip `_installing` so the immediate response reflects active state
        for _ in range(20):
            if self._installing or self._phase in ("error", "ready", "cancelled"):
                break
            threading.Event().wait(0.01)
        return self.status()

    def cancel_install(self) -> Dict[str, Any]:
        with self._lock:
            if self._cancel_event is not None:
                self._cancel_event.set()
                self._phase = "cancelling"
        return self.status()

    def uninstall(self) -> Dict[str, Any]:
        """Stop the Desktop JVM worker and remove managed runtime files from `~/.animan/runtime/`."""
        with self._lock:
            if self._installing:
                raise RuntimeError("Cannot uninstall while an installation is in progress")

        try:
            desktop_jvm.desktop_jvm_runtime.stop()
        except Exception:
            pass

        mdir = desktop_jvm.managed_runtime_dir()
        for rel in (LOCAL_BRIDGE_NAME, INSTALLED_META_NAME):
            target = mdir / rel
            if target.is_file():
                target.unlink(missing_ok=True)
        jre_dir = mdir / "jre"
        if jre_dir.exists():
            shutil.rmtree(jre_dir, ignore_errors=True)

        with self._lock:
            self._phase = "idle"
            self._percent = 0
            self._downloaded_bytes = 0
            self._total_bytes = 0
            self._current_file = ""
            self._error = None

        desktop_jvm.find_java_executable(force_refresh=True)
        return self.status(force_refresh=True)


jvm_runtime_installer = DesktopJvmInstaller()
