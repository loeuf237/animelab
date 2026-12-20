"""Exhaustive static and live audit of all extensions in yuzono/anime-repo.

Supports:
  - fetch: Download index.min.json and all APKs into an external cache directory.
  - static-android: Verify manifest metadata, DEX bytecode ABI against :extension-runtime + dependencies + Android SDK, shadowed classes, and bundled lib/multisrc packages.
  - static-desktop: Run AniyomiDexParser + compile_operations + SoupSieve selector checks across all APKs.
  - live-desktop: Run AniyomiContainerSource live probes across all APKs and classify failures.
  - summarize-android: Aggregate sharded CI emulator JSONL results into JSON + Markdown reports.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import time
from typing import Any
from urllib.parse import urlparse
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

YUZONO_INDEX_URL = "https://raw.githubusercontent.com/yuzono/anime-repo/repo/index.min.json"
DEFAULT_CACHE_DIR = Path("/tmp/animelab-yuzono-cache")
DEFAULT_OUT_DIR = ROOT / ".git" / "yuzono-audit-reports"  # overridden in CLI for artifacts

# Exact parent-first shared prefixes from ExtensionRuntimeService.kt:184-188
SHARED_PREFIXES = (
    "java.", "android.", "androidx.", "kotlin.", "kotlinx.", "rx.", "okhttp3.", "okio.",
    "app.cash.quickjs.", "org.jsoup.", "uy.kohesive.injekt.",
    "eu.kanade.tachiyomi.animesource.", "eu.kanade.tachiyomi.network.",
    "eu.kanade.tachiyomi.util.", "tachiyomi.core.", "mihon.core.",
)
INTERESTING_ABI_PREFIXES = (
    "eu.kanade.tachiyomi.animesource.",
    "eu.kanade.tachiyomi.network.",
    "eu.kanade.tachiyomi.util.",
    "eu.kanade.tachiyomi.AppInfo",
    "tachiyomi.core.",
    "mihon.core.",
    "aniyomi.",
    "app.cash.quickjs.",
    "okhttp3.",
    "okio.",
    "org.jsoup.",
    "uy.kohesive.injekt.",
    "rx.",
    "kotlinx.",
    "androidx.preference.",
    "org.nanohttpd.",
)

PRIMITIVE_DESCRIPTORS = {
    "V": "void", "Z": "boolean", "B": "byte", "S": "short",
    "C": "char", "I": "int", "J": "long", "F": "float", "D": "double",
}


def _find_aapt2() -> str | None:
    for sdk_env in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        root = Path(os_environ_get(sdk_env, ""))
        if root.is_dir():
            candidates = sorted((root / "build-tools").glob("*/aapt2"))
            if candidates:
                return str(candidates[-1])
    home_bt = sorted((Path.home() / "Android/Sdk/build-tools").glob("*/aapt2"))
    if home_bt:
        return str(home_bt[-1])
    return shutil.which("aapt2")


def os_environ_get(name: str, default: str = "") -> str:
    import os
    return os.environ.get(name, default)


def _find_android_jars(extra_paths: list[Path] | None = None) -> list[Path]:
    jars: list[Path] = list(extra_paths or [])
    aar = ROOT / "android/extension-runtime/build/outputs/aar/extension-runtime-debug.aar"
    if aar.is_file() and aar not in jars:
        jars.append(aar)
    sdk_roots = [Path(os_environ_get("ANDROID_HOME", "")), Path(os_environ_get("ANDROID_SDK_ROOT", "")), Path.home() / "Android/Sdk"]
    for sdk in sdk_roots:
        if (sdk / "platforms").is_dir():
            plats = sorted((sdk / "platforms").glob("android-*/android.jar"))
            if plats:
                # Prefer android-36* then highest
                preferred = [p for p in plats if "android-36" in p.parent.name]
                jars.append(preferred[0] if preferred else plats[-1])
                break
    return jars


def _descriptor_to_dotted(desc: str) -> str:
    if desc.startswith("L") and desc.endswith(";"):
        return desc[1:-1].replace("/", ".")
    return desc


def _parse_classfile(data: bytes) -> dict[str, Any] | None:
    """Minimal JVM .class parser extracting class name, super, interfaces, methods & fields."""
    if len(data) < 12 or struct.unpack_from(">I", data, 0)[0] != 0xCAFEBABE:
        return None
    pos = 8
    cp_count = struct.unpack_from(">H", data, pos)[0]
    pos += 2
    cp: list[Any] = [None] * cp_count
    i = 1
    while i < cp_count:
        tag = data[pos]
        pos += 1
        if tag == 1:  # Utf8
            ln = struct.unpack_from(">H", data, pos)[0]
            pos += 2
            cp[i] = ("utf8", data[pos:pos + ln].decode("utf-8", errors="replace"))
            pos += ln
        elif tag in (3, 4, 9, 10, 11, 12, 17, 18):
            if tag in (9, 10, 11, 12, 17, 18):
                cp[i] = (tag, struct.unpack_from(">HH", data, pos))
            pos += 4
        elif tag in (5, 6):
            pos += 8
            i += 1
        elif tag in (7, 8, 16, 19, 20):
            cp[i] = (tag, struct.unpack_from(">H", data, pos)[0])
            pos += 2
        elif tag == 15:
            pos += 3
        else:
            return None
        i += 1

    def utf8(idx: int) -> str:
        item = cp[idx] if 0 <= idx < len(cp) else None
        return item[1] if item and item[0] == "utf8" else ""

    def cls_name(idx: int) -> str:
        item = cp[idx] if 0 <= idx < len(cp) else None
        return utf8(item[1]).replace("/", ".") if item and item[0] == 7 else ""

    _acc, this_cls, super_cls = struct.unpack_from(">HHH", data, pos)
    pos += 6
    iface_count = struct.unpack_from(">H", data, pos)[0]
    pos += 2
    interfaces = [cls_name(struct.unpack_from(">H", data, pos + 2 * k)[0]) for k in range(iface_count)]
    pos += 2 * iface_count

    fields: set[tuple[str, str]] = set()
    f_count = struct.unpack_from(">H", data, pos)[0]
    pos += 2
    for _ in range(f_count):
        _f_acc, name_i, desc_i, attr_count = struct.unpack_from(">HHHH", data, pos)
        pos += 8
        fields.add((utf8(name_i), utf8(desc_i)))
        for _ in range(attr_count):
            _an, alen = struct.unpack_from(">HI", data, pos)
            pos += 6 + alen

    methods: set[tuple[str, str]] = set()
    m_count = struct.unpack_from(">H", data, pos)[0]
    pos += 2
    for _ in range(m_count):
        _m_acc, name_i, desc_i, attr_count = struct.unpack_from(">HHHH", data, pos)
        pos += 8
        methods.add((utf8(name_i), utf8(desc_i)))
        for _ in range(attr_count):
            _an, alen = struct.unpack_from(">HI", data, pos)
            pos += 6 + alen

    return {
        "name": cls_name(this_cls),
        "super": cls_name(super_cls),
        "interfaces": [ifc for ifc in interfaces if ifc],
        "fields": fields,
        "methods": methods,
    }


def _collect_host_symbols(extra_jars: list[Path]) -> dict[str, dict[str, Any]]:
    """Build complete symbol index from :extension-runtime AAR, host APK DEXs, Gradle dependency JARs, and android.jar."""
    symbols: dict[str, dict[str, Any]] = {}

    def merge_cls(parsed: dict[str, Any]) -> None:
        name = parsed.get("name", "")
        if not name:
            return
        existing = symbols.get(name)
        if existing:
            existing["methods"].update(parsed.get("methods", ()))
            existing["fields"].update(parsed.get("fields", ()))
        else:
            symbols[name] = {
                "name": name,
                "super": parsed.get("super", ""),
                "interfaces": list(parsed.get("interfaces", ())),
                "fields": set(parsed.get("fields", ())),
                "methods": set(parsed.get("methods", ())),
            }

    def ingest_jar_bytes(raw_bytes: bytes) -> None:
        import io
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            for name in zf.namelist():
                if not name.endswith(".class") or name.endswith("module-info.class"):
                    continue
                parsed = _parse_classfile(zf.read(name))
                if parsed:
                    merge_cls(parsed)

    for path in extra_jars:
        if not path.is_file():
            continue
        if path.suffix == ".aar":
            with zipfile.ZipFile(path) as zf:
                for member in zf.namelist():
                    if member.endswith(".jar"):
                        ingest_jar_bytes(zf.read(member))
        elif path.suffix == ".apk":
            with zipfile.ZipFile(path) as zf:
                for member in sorted(n for n in zf.namelist() if re.fullmatch(r"classes\d*\.dex", n)):
                    parsed = _parse_dex_symbols(zf.read(member), collect_defined_methods=True)
                    for cls_info in parsed["defined"].values():
                        merge_cls(cls_info)
        elif path.suffix == ".jar":
            ingest_jar_bytes(path.read_bytes())

    # Resolve exact dependency JARs from Gradle cache matching extension-runtime/build.gradle.kts
    gradle_cache = Path.home() / ".gradle/caches/modules-2/files-2.1"
    deps = [
        ("org.jspecify", "jspecify", "1.0.0"),
        ("com.squareup.okhttp3", "okhttp-jvm", "5.4.0"),
        ("com.squareup.okhttp3", "okhttp", "5.4.0"),
        ("com.squareup.okio", "okio-jvm", "3."),
        ("org.jsoup", "jsoup", "1.22.2"),
        ("io.reactivex", "rxjava", "1.3.8"),
        ("org.jetbrains.kotlinx", "kotlinx-coroutines-core-jvm", "1.10.2"),
        ("org.jetbrains.kotlinx", "kotlinx-coroutines-android", "1.10.2"),
        ("org.jetbrains.kotlinx", "kotlinx-serialization-core-jvm", "1.9.0"),
        ("org.jetbrains.kotlinx", "kotlinx-serialization-json-jvm", "1.9.0"),
        ("org.jetbrains.kotlinx", "kotlinx-serialization-json-okio-jvm", "1.9.0"),
        ("com.github.mihonapp", "injekt", "91edab2317"),
        ("androidx.preference", "preference", "1.2.1"),
        ("androidx.preference", "preference-ktx", "1.2.1"),
        ("org.nanohttpd", "nanohttpd", "2.3.1"),
        ("org.jetbrains.kotlin", "kotlin-stdlib", "2."),
        ("org.jetbrains.kotlin", "kotlin-stdlib-jdk8", "2."),
    ]
    if gradle_cache.is_dir():
        for group, artifact, ver_prefix in deps:
            art_dir = gradle_cache / group / artifact
            if not art_dir.is_dir():
                continue
            ver_dirs = sorted(p for p in art_dir.iterdir() if p.is_dir() and p.name.startswith(ver_prefix))
            if not ver_dirs:
                ver_dirs = sorted(p for p in art_dir.iterdir() if p.is_dir())
            if not ver_dirs:
                continue
            target_ver = ver_dirs[-1]
            for jfile in list(target_ver.rglob("*.jar")) + list(target_ver.rglob("*.aar")):
                if jfile.name.endswith(("-sources.jar", "-javadoc.jar")):
                    continue
                if jfile.suffix == ".aar":
                    with zipfile.ZipFile(jfile) as zf:
                        for m in zf.namelist():
                            if m.endswith(".jar"):
                                ingest_jar_bytes(zf.read(m))
                else:
                    ingest_jar_bytes(jfile.read_bytes())

    return symbols


def _resolve_method_in_hierarchy(
    symbols: dict[str, dict[str, Any]],
    cls_name: str,
    m_name: str,
    m_desc: str,
    extra_defined: dict[str, dict[str, Any]],
) -> bool:
    visited: set[str] = set()
    queue = [cls_name]
    while queue:
        cur = queue.pop(0)
        if not cur or cur in visited:
            continue
        visited.add(cur)
        entry = symbols.get(cur) or extra_defined.get(cur)
        if not entry:
            continue
        if "methods" in entry and (m_name, m_desc) in entry["methods"]:
            return True
        if entry.get("super"):
            queue.append(entry["super"])
        for ifc in entry.get("interfaces", ()):
            queue.append(ifc)
    return False


def _read_mutf8(dex: bytes, offset: int) -> str:
    # Skip ULEB128 utf16_size
    pos = offset
    while pos < len(dex) and (dex[pos] & 0x80):
        pos += 1
    pos += 1
    end = dex.find(b"\x00", pos)
    if end == -1:
        end = len(dex)
    return dex[pos:end].decode("utf-8", errors="replace")


def _read_uleb128(buf: bytes, pos: int) -> tuple[int, int]:
    val = 0
    shift = 0
    while pos < len(buf):
        b = buf[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7
    return val, pos


def _parse_dex_symbols(dex: bytes, *, collect_defined_methods: bool = False) -> dict[str, Any]:
    """Parse type_ids, proto_ids, method_ids, field_ids and class_defs from a DEX file."""
    if len(dex) < 0x70 or not dex.startswith(b"dex\n"):
        return {"defined": {}, "types": set(), "methods": [], "fields": []}
    str_size, str_off = struct.unpack_from("<II", dex, 0x38)
    type_size, type_off = struct.unpack_from("<II", dex, 0x40)
    proto_size, proto_off = struct.unpack_from("<II", dex, 0x48)
    field_size, field_off = struct.unpack_from("<II", dex, 0x50)
    method_size, method_off = struct.unpack_from("<II", dex, 0x58)
    class_size, class_off = struct.unpack_from("<II", dex, 0x60)

    strings: list[str] = []
    for idx in range(str_size):
        s_off = struct.unpack_from("<I", dex, str_off + 4 * idx)[0]
        strings.append(_read_mutf8(dex, s_off))

    types: list[str] = []
    for idx in range(type_size):
        desc_idx = struct.unpack_from("<I", dex, type_off + 4 * idx)[0]
        types.append(strings[desc_idx] if desc_idx < len(strings) else "")

    protos: list[str] = []
    for idx in range(proto_size):
        _shorty, ret_t_idx, params_off = struct.unpack_from("<III", dex, proto_off + 12 * idx)
        ret_desc = types[ret_t_idx] if ret_t_idx < len(types) else "V"
        params_desc = ""
        if params_off:
            p_cnt = struct.unpack_from("<I", dex, params_off)[0]
            parts = []
            for k in range(p_cnt):
                pt_idx = struct.unpack_from("<H", dex, params_off + 4 + 2 * k)[0]
                parts.append(types[pt_idx] if pt_idx < len(types) else "")
            params_desc = "".join(parts)
        protos.append(f"({params_desc}){ret_desc}")

    methods: list[tuple[str, str, str]] = []
    for idx in range(method_size):
        c_idx, p_idx, n_idx = struct.unpack_from("<HHI", dex, method_off + 8 * idx)
        cls_desc = types[c_idx] if c_idx < len(types) else ""
        if cls_desc.startswith("["):
            methods.append(("", "", ""))
            continue
        cls_dotted = _descriptor_to_dotted(cls_desc)
        m_name = strings[n_idx] if n_idx < len(strings) else ""
        m_desc = protos[p_idx] if p_idx < len(protos) else ""
        methods.append((cls_dotted, m_name, m_desc))

    defined: dict[str, dict[str, Any]] = {}
    for idx in range(class_size):
        base = class_off + 32 * idx
        c_idx, _acc, sup_idx, ifaces_off, _sf, _ann, cd_off, _sv = struct.unpack_from("<IIIIIIII", dex, base)
        c_name = _descriptor_to_dotted(types[c_idx]) if c_idx < len(types) else ""
        sup_name = _descriptor_to_dotted(types[sup_idx]) if sup_idx < len(types) and sup_idx != 0xFFFFFFFF else ""
        ifaces: list[str] = []
        if ifaces_off:
            n_ifc = struct.unpack_from("<I", dex, ifaces_off)[0]
            for k in range(n_ifc):
                t_i = struct.unpack_from("<H", dex, ifaces_off + 4 + 2 * k)[0]
                if t_i < len(types):
                    ifaces.append(_descriptor_to_dotted(types[t_i]))
        cls_methods: set[tuple[str, str]] = set()
        if collect_defined_methods and cd_off:
            p = cd_off
            sf_cnt, p = _read_uleb128(dex, p)
            if_cnt, p = _read_uleb128(dex, p)
            dm_cnt, p = _read_uleb128(dex, p)
            vm_cnt, p = _read_uleb128(dex, p)
            for _ in range((sf_cnt + if_cnt) * 2):
                _, p = _read_uleb128(dex, p)
            for cnt in (dm_cnt, vm_cnt):
                m_idx = 0
                for _ in range(cnt):
                    diff, p = _read_uleb128(dex, p)
                    m_idx += diff
                    _, p = _read_uleb128(dex, p)  # access_flags
                    _, p = _read_uleb128(dex, p)  # code_off
                    if m_idx < len(methods) and methods[m_idx][1]:
                        cls_methods.add((methods[m_idx][1], methods[m_idx][2]))
        if c_name:
            defined[c_name] = {"name": c_name, "super": sup_name, "interfaces": ifaces, "methods": cls_methods, "fields": set()}

    methods = [m for m in methods if m[0] and m[1]]

    fields: list[tuple[str, str, str]] = []
    for idx in range(field_size):
        c_idx, t_idx, n_idx = struct.unpack_from("<HHI", dex, field_off + 8 * idx)
        cls_desc = types[c_idx] if c_idx < len(types) else ""
        if cls_desc.startswith("["):
            continue
        cls_dotted = _descriptor_to_dotted(cls_desc)
        f_name = strings[n_idx] if n_idx < len(strings) else ""
        f_desc = types[t_idx] if t_idx < len(types) else ""
        if cls_dotted and f_name:
            fields.append((cls_dotted, f_name, f_desc))

    dotted_types = {
        _descriptor_to_dotted(t)
        for t in types
        if t.startswith("L") and not t.startswith("[")
    }
    return {"defined": defined, "types": dotted_types, "methods": methods, "fields": fields}


def _compute_apk_api(version_name: str, metadata: dict[str, str]) -> int:
    declared = int(metadata.get("aniyomix.extensionLib") or 0) if str(metadata.get("aniyomix.extensionLib", "")).isdigit() else 0
    if declared != 0:
        return declared
    prefix = (version_name or "").rsplit(".", 1)[0] if "." in (version_name or "") else ""
    try:
        value = float(prefix)
    except ValueError:
        return -1
    return int(value * 10 + 0.01) if 1.2 <= value <= 1.7 else int(value)


def _inspect_manifest_aapt2(aapt2_bin: str | None, apk_path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {
        "has_feature": False,
        "ext_class": "",
        "ext_lib_meta": "",
        "version_name": "",
        "version_code": "",
        "api": -1,
    }
    if not aapt2_bin:
        return info
    try:
        res = subprocess.run([aapt2_bin, "dump", "xmltree", str(apk_path), "--file", "AndroidManifest.xml"],
                             capture_output=True, text=True, timeout=15)
        txt = res.stdout
        m_vname = re.search(r'versionName.*="([^"]+)"', txt)
        m_vcode = re.search(r'versionCode.*=(?:\(type [^)]+\))?(0x[0-9a-fA-F]+|\d+)', txt)
        if m_vname:
            info["version_name"] = m_vname.group(1)
        if m_vcode:
            raw_vc = m_vcode.group(1)
            info["version_code"] = str(int(raw_vc, 16) if raw_vc.startswith("0x") else int(raw_vc))
        info["has_feature"] = "tachiyomi.animeextension" in txt
        # Extract meta-data blocks
        blocks = txt.split("E: meta-data")
        meta: dict[str, str] = {}
        for blk in blocks[1:]:
            k = re.search(r'android:name\([^)]*\)="([^"]+)"', blk)
            v = re.search(r'android:value\([^)]*\)=(?:"([^"]*)"|([^\s\n]+))', blk)
            if k and v:
                meta[k.group(1)] = v.group(1) if v.group(1) is not None else v.group(2)
        info["ext_class"] = meta.get("tachiyomi.animeextension.class", "")
        info["ext_lib_meta"] = meta.get("aniyomix.extensionLib", "")
        info["api"] = _compute_apk_api(info["version_name"], meta)
    except Exception:
        pass
    return info


def cmd_fetch(args: argparse.Namespace) -> None:
    import httpx
    cache: Path = args.cache_dir
    apks_dir = cache / "apks"
    apks_dir.mkdir(parents=True, exist_ok=True)
    with httpx.Client(http2=False, timeout=30.0, follow_redirects=True) as client:
        resp = client.get(YUZONO_INDEX_URL)
        resp.raise_for_status()
        index_data = resp.json()
    (cache / "index.min.json").write_text(json.dumps(index_data, indent=2), encoding="utf-8")
    base_apk_url = YUZONO_INDEX_URL.rsplit("/", 1)[0] + "/apk/"

    def download_one(entry: dict[str, Any]) -> dict[str, Any]:
        apk_name = entry["apk"]
        dest = apks_dir / apk_name
        if dest.is_file() and zipfile.is_zipfile(dest):
            sha = hashlib.sha256(dest.read_bytes()).hexdigest()
            return {"pkg": entry["pkg"], "apk": apk_name, "ok": True, "cached": True, "size": dest.stat().st_size, "sha256": sha}
        url = base_apk_url + apk_name
        for attempt in range(4):
            try:
                with httpx.Client(http2=False, timeout=45.0, follow_redirects=True) as c:
                    r = c.get(url)
                    r.raise_for_status()
                    dest.write_bytes(r.content)
                if not zipfile.is_zipfile(dest):
                    raise ValueError("Invalid APK zip")
                sha = hashlib.sha256(dest.read_bytes()).hexdigest()
                return {"pkg": entry["pkg"], "apk": apk_name, "ok": True, "cached": False, "size": dest.stat().st_size, "sha256": sha}
            except Exception as exc:
                if attempt == 3:
                    return {"pkg": entry["pkg"], "apk": apk_name, "ok": False, "error": str(exc)}
                time.sleep(1.5 * (attempt + 1))
        return {"pkg": entry["pkg"], "apk": apk_name, "ok": False, "error": "unreachable"}

    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(download_one, entry) for entry in index_data]
        for fut in as_completed(futs):
            results.append(fut.result())

    ok_count = sum(1 for r in results if r["ok"])
    corpus = {
        "index_url": YUZONO_INDEX_URL,
        "apk_count": len(index_data),
        "downloaded_ok": ok_count,
        "source_count": sum(len(x.get("sources", [])) for x in index_data),
        "entries": index_data,
        "files": {r["pkg"]: r for r in results},
    }
    (cache / "corpus.json").write_text(json.dumps(corpus, indent=2), encoding="utf-8")
    print(json.dumps({"apk_count": corpus["apk_count"], "downloaded_ok": ok_count, "source_count": corpus["source_count"]}, indent=2))
    if ok_count != len(index_data):
        raise SystemExit(1)


def cmd_static_android(args: argparse.Namespace) -> None:
    cache: Path = args.cache_dir
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    corpus = json.loads((cache / "corpus.json").read_text(encoding="utf-8"))
    aapt2_bin = _find_aapt2()
    host_jars = _find_android_jars(args.host_artifact)
    print(f"Collecting host symbols from {len(host_jars)} primary jars/aars/apks + Gradle cache...")
    symbols = _collect_host_symbols(host_jars)
    print(f"Loaded {len(symbols)} host classes.")

    missing_class_counter: Counter[str] = Counter()
    missing_method_counter: Counter[str] = Counter()
    shadowed_class_counter: Counter[str] = Counter()
    lib_pkg_counter: Counter[str] = Counter()
    multisrc_pkg_counter: Counter[str] = Counter()
    ext_reports: list[dict[str, Any]] = []

    for entry in corpus["entries"]:
        pkg = entry["pkg"]
        apk_path = cache / "apks" / entry["apk"]
        manifest = _inspect_manifest_aapt2(aapt2_bin, apk_path)
        all_defined: dict[str, dict[str, Any]] = {}
        all_types: set[str] = set()
        all_methods: list[tuple[str, str, str]] = []

        with zipfile.ZipFile(apk_path) as zf:
            dex_names = sorted(n for n in zf.namelist() if re.fullmatch(r"classes\d*\.dex", n))
            for dn in dex_names:
                parsed = _parse_dex_symbols(zf.read(dn))
                all_defined.update(parsed["defined"])
                all_types.update(parsed["types"])
                all_methods.extend(parsed["methods"])

        # Track lib.* and multisrc.* packages
        seen_libs: set[str] = set()
        seen_multisrc: set[str] = set()
        for cls_name in all_defined:
            m_lib = re.match(r"^((?:eu\.kanade\.tachiyomi|aniyomi)\.lib\.[^.$]+)", cls_name)
            if m_lib:
                seen_libs.add(m_lib.group(1))
            m_ms = re.match(r"^((?:eu\.kanade\.tachiyomi|aniyomi)\.multisrc\.[^.$]+)", cls_name)
            if m_ms:
                seen_multisrc.add(m_ms.group(1))
        for lb in seen_libs:
            lib_pkg_counter[lb] += 1
        for ms in seen_multisrc:
            multisrc_pkg_counter[ms] += 1

        # Shadowed classes: defined in APK AND match parent-first SHARED_PREFIXES
        shadowed = sorted(c for c in all_defined if any(c.startswith(p) for p in SHARED_PREFIXES))
        for sc in shadowed:
            shadowed_class_counter[sc] += 1

        # Missing external classes & methods in INTERESTING_ABI_PREFIXES
        missing_classes: set[str] = set()
        for t in all_types:
            if t in all_defined:
                continue
            if any(t.startswith(p) for p in INTERESTING_ABI_PREFIXES) and t not in symbols:
                missing_classes.add(t)
        for mc in missing_classes:
            missing_class_counter[mc] += 1

        missing_methods: set[str] = set()
        for cls_dotted, m_name, m_desc in all_methods:
            if cls_dotted in all_defined or cls_dotted in missing_classes:
                continue
            if not any(cls_dotted.startswith(p) for p in INTERESTING_ABI_PREFIXES):
                continue
            if not _resolve_method_in_hierarchy(symbols, cls_dotted, m_name, m_desc, all_defined):
                sig = f"{cls_dotted}.{m_name}{m_desc}"
                missing_methods.add(sig)
        for mm in missing_methods:
            missing_method_counter[mm] += 1

        compatible = manifest["has_feature"] and bool(manifest["ext_class"]) and (12 <= manifest["api"] <= 17)
        abi_clean = compatible and not missing_classes and not missing_methods
        ext_reports.append({
            "pkg": pkg,
            "name": entry["name"],
            "lang": entry["lang"],
            "version": entry["version"],
            "api": manifest["api"],
            "compatible": compatible,
            "abi_clean": abi_clean,
            "has_feature": manifest["has_feature"],
            "ext_class": manifest["ext_class"],
            "source_count": len(entry.get("sources", [])),
            "missing_classes": sorted(missing_classes),
            "missing_methods": sorted(missing_methods),
            "shadowed_classes": shadowed,
            "bundled_libs": sorted(seen_libs),
            "bundled_multisrc": sorted(seen_multisrc),
        })

    summary = {
        "total_apks": len(ext_reports),
        "compatible_manifest": sum(1 for r in ext_reports if r["compatible"]),
        "abi_clean": sum(1 for r in ext_reports if r["abi_clean"]),
        "with_missing_classes": sum(1 for r in ext_reports if r["missing_classes"]),
        "with_missing_methods": sum(1 for r in ext_reports if r["missing_methods"]),
        "with_shadowed_classes": sum(1 for r in ext_reports if r["shadowed_classes"]),
        "top_missing_classes": missing_class_counter.most_common(40),
        "top_missing_methods": missing_method_counter.most_common(60),
        "top_shadowed_classes": shadowed_class_counter.most_common(30),
        "top_bundled_libs": lib_pkg_counter.most_common(30),
        "top_bundled_multisrc": multisrc_pkg_counter.most_common(30),
        "extensions": ext_reports,
    }
    (out_dir / "static-android.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    md = [
        "# Yuzono Static Android ABI Audit (248 APKs)",
        f"- Host classes indexed: **{len(symbols)}**",
        f"- Manifest compatible (`api 12..17`): **{summary['compatible_manifest']} / {summary['total_apks']}**",
        f"- ABI clean (0 missing classes/methods): **{summary['abi_clean']} / {summary['total_apks']}**",
        f"- APKs referencing missing classes: **{summary['with_missing_classes']}**",
        f"- APKs referencing missing methods: **{summary['with_missing_methods']}**",
        f"- APKs defining shadowed classes under `SHARED_PREFIXES`: **{summary['with_shadowed_classes']}**",
        "",
        "## Top Missing Host Classes",
    ]
    for cls_name, cnt in summary["top_missing_classes"][:25]:
        md.append(f"- `{cls_name}`: {cnt} APKs")
    md.append("\n## Top Missing Host Methods")
    for m_sig, cnt in summary["top_missing_methods"][:30]:
        md.append(f"- `{m_sig}`: {cnt} APKs")
    md.append("\n## Top Bundled `eu.kanade.tachiyomi.lib.*`")
    for name, cnt in summary["top_bundled_libs"][:25]:
        md.append(f"- `{name}`: {cnt} APKs")
    md.append("\n## Top Bundled `eu.kanade.tachiyomi.multisrc.*`")
    for name, cnt in summary["top_bundled_multisrc"][:25]:
        md.append(f"- `{name}`: {cnt} APKs")
    (out_dir / "static-android.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "extensions"}, indent=2))


def cmd_static_desktop(args: argparse.Namespace) -> None:
    import soupsieve
    from animelab.services.extensions.aniyomi.container import _translate_jsoup_selector
    from animelab.services.extensions.aniyomi.dex_parser import AniyomiDexParser

    cache: Path = args.cache_dir
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    corpus = json.loads((cache / "corpus.json").read_text(encoding="utf-8"))

    reports: list[dict[str, Any]] = []
    theme_counter: Counter[str] = Counter()
    issue_counter: Counter[str] = Counter()

    for entry in corpus["entries"]:
        pkg = entry["pkg"]
        apk_bytes = (cache / "apks" / entry["apk"]).read_bytes()
        expected_sources = entry.get("sources", [])
        expected_base = (expected_sources[0].get("baseUrl") if expected_sources else "") or ""

        issues: list[str] = []
        try:
            recipe = AniyomiDexParser.parse_apk(
                apk_bytes,
                pkg_name=pkg,
                default_base_url=expected_base,
            )
            recipe.name = entry["name"]
            recipe.lang = entry["lang"]
        except Exception as exc:
            issues.append(f"parse_exception:{type(exc).__name__}")
            issue_counter["parse_exception"] += 1
            reports.append({"pkg": pkg, "name": entry["name"], "issues": issues})
            continue

        theme = recipe.multisrc_theme or "(none)"
        theme_counter[theme] += 1

        if recipe.runtime.get("api_only_apk"):
            issues.append("api_only_apk")
            issue_counter["api_only_apk"] += 1
        if len(expected_sources) > 1:
            issues.append(f"multi_source_factory:{len(expected_sources)}")
            issue_counter["multi_source_factory"] += 1
        if not recipe.base_url:
            issues.append("missing_base_url")
            issue_counter["missing_base_url"] += 1
        elif expected_base and recipe.base_url.rstrip("/") != expected_base.rstrip("/"):
            issues.append("base_url_mismatch")
            issue_counter["base_url_mismatch"] += 1

        invalid_sels: list[str] = []
        for field_name in ("popular_selector", "latest_selector", "search_selector", "episode_list_selector",
                           "item_title_selector", "item_link_selector", "item_thumb_selector"):
            raw_sel = getattr(recipe, field_name) or ""
            if not raw_sel or raw_sel.startswith("api:"):
                continue
            translated = _translate_jsoup_selector(raw_sel)
            try:
                soupsieve.compile(translated)
            except Exception:
                invalid_sels.append(f"{field_name}:{raw_sel}")
        if invalid_sels:
            issues.append("invalid_css_selector")
            issue_counter["invalid_css_selector"] += 1

        if not recipe.runtime.get("api_only_apk") and not recipe.popular_selector and "catalogue" not in recipe.runtime:
            issues.append("missing_popular_selector")
            issue_counter["missing_popular_selector"] += 1
        if not recipe.runtime.get("api_only_apk") and not recipe.episode_list_selector and "episodes" not in recipe.runtime:
            issues.append("missing_episode_selector")
            issue_counter["missing_episode_selector"] += 1

        reports.append({
            "pkg": pkg,
            "name": entry["name"],
            "lang": entry["lang"],
            "parsed_base_url": recipe.base_url,
            "expected_base_url": expected_base,
            "multisrc_theme": recipe.multisrc_theme,
            "api_only_apk": bool(recipe.runtime.get("api_only_apk")),
            "runtime_keys": sorted(recipe.runtime.keys()),
            "popular_request_path": recipe.popular_request_path,
            "popular_selector": recipe.popular_selector,
            "search_request_path": recipe.search_request_path,
            "episode_list_selector": recipe.episode_list_selector,
            "invalid_selectors": invalid_sels,
            "issues": issues,
        })

    summary = {
        "total_apks": len(reports),
        "issue_counts": dict(issue_counter.most_common()),
        "multisrc_themes": dict(theme_counter.most_common()),
        "extensions": reports,
    }
    (out_dir / "static-desktop.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    md = [
        "# Yuzono Static Desktop DEX Parser Audit (248 APKs)",
        f"- Total APKs: **{len(reports)}**",
        "\n## Issue Counts",
    ]
    for k, v in summary["issue_counts"].items():
        md.append(f"- `{k}`: **{v}**")
    md.append("\n## Detected Multisrc Themes")
    for k, v in summary["multisrc_themes"].items():
        md.append(f"- `{k}`: **{v}**")
    (out_dir / "static-desktop.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "extensions"}, indent=2))


async def _run_live_desktop_async(args: argparse.Namespace) -> None:
    import httpx
    from animelab.services.extensions.aniyomi.container import AniyomiContainerSource
    from animelab.services.extensions.aniyomi.dex_parser import AniyomiDexParser
    from animelab.services.extensions.observability import APIOnlyExtensionError, SelectorMismatch
    from animelab.services.network.http import VerificationRequired

    cache: Path = args.cache_dir
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    corpus = json.loads((cache / "corpus.json").read_text(encoding="utf-8"))
    entries = corpus["entries"]
    if args.sfw_only:
        entries = [e for e in entries if not e.get("nsfw")]

    global_sem = asyncio.Semaphore(8)
    host_locks: dict[str, asyncio.Semaphore] = defaultdict(lambda: asyncio.Semaphore(1))

    async def probe_one(entry: dict[str, Any]) -> dict[str, Any]:
        pkg = entry["pkg"]
        apk_bytes = (cache / "apks" / entry["apk"]).read_bytes()
        expected_base = (entry.get("sources") or [{}])[0].get("baseUrl", "")
        recipe = AniyomiDexParser.parse_apk(apk_bytes, pkg_name=pkg, default_base_url=expected_base)
        recipe.name = entry["name"]
        recipe.lang = entry["lang"]
        # Keep parsed recipe intact to reflect real baseline Desktop behavior
        if not recipe.base_url or not recipe.base_url.startswith(("http://", "https://")):
            return {"pkg": pkg, "name": entry["name"], "expected_base": expected_base, "status": "INVALID_BASE_URL", "detail": recipe.base_url}
        if recipe.runtime.get("api_only_apk"):
            return {"pkg": pkg, "name": entry["name"], "base_url": recipe.base_url, "status": "API_ONLY"}

        host = (urlparse(recipe.base_url).hostname or "").lower()
        src = AniyomiContainerSource(recipe)
        t0 = time.monotonic()

        async def _op(coro):
            return await asyncio.wait_for(coro, timeout=15.0)

        async with global_sem, host_locks[host]:
            res: dict[str, Any] = {
                "pkg": pkg, "name": entry["name"], "lang": entry["lang"], "nsfw": bool(entry.get("nsfw")),
                "torrent": bool(entry.get("torrent")), "base_url": recipe.base_url,
                "popular_count": 0, "episode_count": 0, "player_count": 0, "search_count": 0,
                "hosts": [], "error": "",
            }
            try:
                catalog = await _op(src.get_popular_anime(1))
                if not catalog:
                    try:
                        catalog = await _op(src.get_latest_releases())
                    except Exception:
                        pass
                res["popular_count"] = len(catalog)
                if not catalog:
                    res["status"] = "EMPTY_CATALOG"
                    res["ms"] = int((time.monotonic() - t0) * 1000)
                    return res

                first = catalog[0]
                detail = await _op(src.get_anime_detail(first.url))
                res["episode_count"] = len(detail.episodes)
                if detail.episodes and not entry.get("torrent"):
                    players = await _op(src.get_episode_sources(detail.episodes[0].playerUrl))
                    res["player_count"] = len(players)
                    res["hosts"] = sorted({p.get("server", "") for p in players if p.get("server")})
                try:
                    q = next((w for w in re.findall(r"[A-Za-z0-9]{4,}", first.title)), "anime")
                    search_res = await _op(src.search_anime(q))
                    res["search_count"] = len(search_res)
                except Exception:
                    pass

                if res["player_count"] > 0 or (entry.get("torrent") and res["episode_count"] > 0):
                    res["status"] = "OK_FULL"
                elif res["episode_count"] > 0:
                    res["status"] = "OK_DETAIL_NO_PLAYERS"
                else:
                    res["status"] = "OK_CATALOG_NO_EPISODES"
            except APIOnlyExtensionError:
                res["status"] = "API_ONLY"
            except VerificationRequired as exc:
                res["status"] = "CLOUDFLARE"
                res["error"] = str(exc)[:180]
            except SelectorMismatch as exc:
                res["status"] = "SELECTOR_MISMATCH"
                res["error"] = str(exc)[:180]
            except httpx.HTTPStatusError as exc:
                code = exc.response.status_code
                res["status"] = "CLOUDFLARE" if code in (403, 429, 503) else f"HTTP_{code}"
                res["error"] = str(exc)[:180]
            except (httpx.RequestError, asyncio.TimeoutError, TimeoutError) as exc:
                res["status"] = "NETWORK_TIMEOUT" if isinstance(exc, (asyncio.TimeoutError, TimeoutError, httpx.TimeoutException)) else "SITE_UNREACHABLE"
                res["error"] = f"{type(exc).__name__}: {str(exc)[:150]}"
            except ValueError as exc:
                msg = str(exc)
                res["status"] = "SITE_DNS_OR_URL_BLOCKED" if "URL source non autorisée" in msg else "ENGINE_ERROR"
                res["error"] = f"ValueError: {msg[:180]}"
            except Exception as exc:
                res["status"] = "ENGINE_ERROR"
                res["error"] = f"{type(exc).__name__}: {str(exc)[:180]}"
            res["ms"] = int((time.monotonic() - t0) * 1000)
            return res

    rows = await asyncio.gather(*(probe_one(e) for e in entries))
    counts = Counter(r["status"] for r in rows)
    unmatched_hosts: Counter[str] = Counter()
    for r in rows:
        for h in r.get("hosts", []):
            unmatched_hosts[h] += 1

    summary = {
        "total_tested": len(rows),
        "status_counts": dict(counts.most_common()),
        "top_player_servers": unmatched_hosts.most_common(40),
        "extensions": rows,
    }
    (out_dir / "live-desktop.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    md = [
        f"# Yuzono Live Desktop Container Audit ({len(rows)} APKs)",
        "\n## Status Breakdown",
    ]
    for k, v in counts.most_common():
        md.append(f"- `{k}`: **{v}**")
    md.append("\n## Top Player Servers Seen")
    for k, v in summary["top_player_servers"][:25]:
        md.append(f"- `{k}`: {v}")
    (out_dir / "live-desktop.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({"total_tested": len(rows), "status_counts": dict(counts.most_common())}, indent=2))


def cmd_live_desktop(args: argparse.Namespace) -> None:
    asyncio.run(_run_live_desktop_async(args))


def cmd_summarize_android(args: argparse.Namespace) -> None:
    input_dir: Path = args.input_dir
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for jf in sorted(input_dir.rglob("*.jsonl")):
        for line in jf.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except ValueError:
                pass

    pkg_counts = Counter(r.get("outcome") or r.get("load_state") or "UNKNOWN" for r in records)
    src_rows = [s for r in records for s in r.get("sources", [])]
    src_counts = Counter(s.get("outcome", "UNKNOWN") for s in src_rows)
    step_ok = Counter()
    err_counter = Counter()
    for r in records:
        if r.get("load_error"):
            err_counter[f"load:{r['load_error']}"] += 1
        for s in r.get("sources", []):
            for step in ("filters", "preferences", "popular", "detail", "hosters", "videos", "search"):
                st = s.get(step, {})
                if st.get("ok"):
                    step_ok[step] += 1
                elif st.get("code") and st.get("code") != "skipped":
                    err_counter[f"{step}:{st['code']}:{st.get('type', '')}"] += 1

    summary = {
        "apks_recorded": len(records),
        "sources_recorded": len(src_rows),
        "apk_outcomes": dict(pkg_counts.most_common()),
        "source_outcomes": dict(src_counts.most_common()),
        "source_step_passes": dict(step_ok),
        "top_errors": err_counter.most_common(50),
        "apks": records,
    }
    (out_dir / "android-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    md = [
        "# Yuzono Android CI Emulator Audit Summary",
        f"- APKs audited: **{len(records)}**",
        f"- Sources audited: **{len(src_rows)}**",
        "\n## APK Outcomes",
    ]
    for k, v in pkg_counts.most_common():
        md.append(f"- `{k}`: **{v}**")
    md.append("\n## Source Step Passes")
    for k, v in step_ok.most_common():
        md.append(f"- `{k}`: **{v} / {len(src_rows)}**")
    md.append("\n## Top Error Signatures")
    for k, v in err_counter.most_common(35):
        md.append(f"- `{k}`: **{v}**")
    (out_dir / "android-summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "apks"}, indent=2))


def cmd_run_android_shard(args: argparse.Namespace) -> None:
    """Install APKs for one CI shard in sub-batches and run YuzonoCorpusAuditTest."""
    work_dir: Path = args.work_dir
    results_dir: Path = args.results_dir
    results_dir.mkdir(parents=True, exist_ok=True)
    shard_id: int = args.shard

    subprocess.run(["adb", "wait-for-device"], check=True)
    probe_apk = next(work_dir.rglob("extension-probe-validation.apk"), None)
    test_apk = next(work_dir.rglob("extension-probe-validation-androidTest.apk"), None)
    if not probe_apk or not test_apk:
        raise FileNotFoundError(f"Missing probe/test APK under {work_dir}")
    subprocess.run(["adb", "install", "-r", str(probe_apk)], check=True)
    subprocess.run(["adb", "install", "-r", str(test_apk)], check=True)

    shard_json = next(work_dir.rglob(f"shard-{shard_id}.json"), None)
    if not shard_json:
        raise FileNotFoundError(f"Missing shard-{shard_id}.json under {work_dir}")
    shard = json.loads(shard_json.read_text(encoding="utf-8"))
    apk_dir = work_dir / "shard-apks"
    out_jsonl = results_dir / f"shard-{shard_id}.jsonl"
    log_file = results_dir / f"shard-{shard_id}-logcat.txt"
    torrent_pkgs = {e["pkg"] for e in shard if e.get("torrent")}

    batch_size = 14
    for b_idx in range(0, len(shard), batch_size):
        batch = shard[b_idx:b_idx + batch_size]
        installed_pkgs: list[str] = []
        for entry in batch:
            apk = apk_dir / entry["apk"]
            res = subprocess.run(["adb", "install", "-r", "-t", str(apk)], capture_output=True, text=True)
            if res.returncode == 0:
                installed_pkgs.append(entry["pkg"])
            else:
                with out_jsonl.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps({
                        "pkg": entry["pkg"],
                        "outcome": "ADB_INSTALL_FAILED",
                        "load_error": (res.stderr or res.stdout)[-300:],
                    }) + "\n")

        if not installed_pkgs:
            continue

        subprocess.run(["adb", "logcat", "-c"], check=False)
        batch_label = f"s{shard_id}_b{b_idx}"
        cmd = [
            "adb", "shell", "am", "instrument", "-w", "-r",
            "-e", "class", "com.animan.extensions.probe.YuzonoCorpusAuditTest",
            "-e", "yuzono_audit", "true",
            "-e", "yuzono_run_live", args.run_live,
            "-e", "yuzono_batch", batch_label,
            "-e", "yuzono_packages", ",".join(installed_pkgs),
            "-e", "yuzono_torrent_pkgs", ",".join(sorted(torrent_pkgs)),
            "com.animan.extensions.probe.test/androidx.test.runner.AndroidJUnitRunner",
        ]
        inst = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
        print(f"Batch {batch_label} ({len(installed_pkgs)} APKs) rc={inst.returncode}", flush=True)
        remote_path = f"/sdcard/Android/data/com.animan.extensions.probe/files/yuzono-audit-{batch_label}.jsonl"
        local_batch = results_dir / f"tmp-{batch_label}.jsonl"
        pull = subprocess.run(["adb", "pull", remote_path, str(local_batch)], capture_output=True, text=True)
        if pull.returncode == 0 and local_batch.is_file():
            with out_jsonl.open("a", encoding="utf-8") as dst:
                dst.write(local_batch.read_text(encoding="utf-8", errors="replace"))
            local_batch.unlink(missing_ok=True)
        else:
            with out_jsonl.open("a", encoding="utf-8") as dst:
                for p in installed_pkgs:
                    dst.write(json.dumps({
                        "pkg": p,
                        "outcome": "INSTRUMENTATION_CRASH",
                        "load_error": (inst.stdout + inst.stderr)[-400:],
                    }) + "\n")

        lc = subprocess.run(
            ["adb", "logcat", "-d", "-s", "ExtensionRuntime:W", "AndroidRuntime:E", "YUZONO_AUDIT:I"],
            capture_output=True, text=True,
        )
        with log_file.open("a", encoding="utf-8") as lf:
            lf.write(f"=== {batch_label} ===\n" + lc.stdout + "\n")

        for pkg in installed_pkgs:
            subprocess.run(["adb", "uninstall", pkg], capture_output=True, check=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("fetch")
    p_sa = sub.add_parser("static-android")
    p_sa.add_argument("--host-artifact", type=Path, action="append", default=[])
    sub.add_parser("static-desktop")
    p_live = sub.add_parser("live-desktop")
    p_live.add_argument("--sfw-only", action="store_true")
    p_shard = sub.add_parser("run-android-shard")
    p_shard.add_argument("--shard", type=int, required=True)
    p_shard.add_argument("--work-dir", type=Path, default=Path("work"))
    p_shard.add_argument("--results-dir", type=Path, default=Path("results"))
    p_shard.add_argument("--run-live", default="true")
    p_sum = sub.add_parser("summarize-android")
    p_sum.add_argument("input_dir", type=Path)

    args = parser.parse_args()
    {
        "fetch": cmd_fetch,
        "static-android": cmd_static_android,
        "static-desktop": cmd_static_desktop,
        "live-desktop": cmd_live_desktop,
        "run-android-shard": cmd_run_android_shard,
        "summarize-android": cmd_summarize_android,
    }[args.cmd](args)


if __name__ == "__main__":
    main()
