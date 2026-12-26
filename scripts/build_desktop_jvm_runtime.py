#!/usr/bin/env python3
"""Build and package the AnimeLab Desktop Anikku JVM runtime fat JAR and minimal jlink JRE.

Usage:
    python scripts/build_desktop_jvm_runtime.py                     # Build fat JAR into runtime/
    python scripts/build_desktop_jvm_runtime.py --with-jre          # Also generate ~45 MB jlink JRE into runtime/jre/
    python scripts/build_desktop_jvm_runtime.py --jre-only          # Only generate runtime/jre/
    python scripts/build_desktop_jvm_runtime.py --archive-dir DIR --platform-label Linux-x64 [--jre-only|--jar-only]
    python scripts/build_desktop_jvm_runtime.py --finalize-release DIR
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANDROID_DIR = ROOT / "android"
DESKTOP_RUNTIME_PROJ = ROOT / "desktop-extension-runtime"
RUNTIME_DIR = ROOT / "runtime"
JAR_SRC = DESKTOP_RUNTIME_PROJ / "build" / "libs" / "animelab-desktop-extension-runtime.jar"
JAR_DEST = RUNTIME_DIR / "animelab-desktop-extension-runtime.jar"
JRE_DEST = RUNTIME_DIR / "jre"

BRIDGE_ASSET_NAME = "runtime-anikku-bridge.jar"

# Minimal modules required by OkHttp + Kotlin + Coroutines + Serialization + Rhino + dex2jar + NanoHTTPD
JLINK_MODULES = [
    "java.base",
    "java.logging",
    "java.xml",
    "java.naming",
    "java.net.http",
    "java.management",
    "jdk.crypto.ec",
    "jdk.unsupported",
    "jdk.zipfs",
]


def _find_jdk_home() -> Path | None:
    env_home = os.environ.get("JAVA_HOME", "").strip()
    if env_home and (Path(env_home) / "bin" / ("jlink.exe" if os.name == "nt" else "jlink")).is_file():
        return Path(env_home)
    for cand in (
        Path("/usr/lib/jvm/java-21-openjdk-amd64"),
        Path("/usr/lib/jvm/java-17-openjdk-amd64"),
        Path("/usr/lib/jvm/default-java"),
    ):
        if (cand / "bin" / "jlink").is_file():
            return cand
    jlink_bin = shutil.which("jlink")
    if jlink_bin:
        return Path(jlink_bin).resolve().parents[1]
    return None


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _detect_java_version(jdk_home: Path) -> str:
    java_exe = jdk_home / "bin" / ("java.exe" if os.name == "nt" else "java")
    try:
        out = subprocess.run([str(java_exe), "-version"], capture_output=True, text=True, check=False)
        text = (out.stderr or "") + "\n" + (out.stdout or "")
        match = re.search(r'version\s+"([^"]+)"', text)
        if match:
            return match.group(1)
    except Exception:
        pass
    return "21"


def build_jar(jdk_home: Path | None) -> Path:
    gradlew = ANDROID_DIR / ("gradlew.bat" if os.name == "nt" else "gradlew")
    env = dict(os.environ)
    if jdk_home is not None:
        env["JAVA_HOME"] = str(jdk_home)
    cmd = [
        str(gradlew),
        "-p",
        str(DESKTOP_RUNTIME_PROJ),
        "desktopRuntimeJar",
        "--no-daemon",
        "--no-parallel",
        "--max-workers=2",
    ]
    print("+", " ".join(cmd))
    subprocess.run(cmd, cwd=DESKTOP_RUNTIME_PROJ, env=env, check=True)
    if not JAR_SRC.is_file():
        raise SystemExit(f"Expected JAR not found: {JAR_SRC}")
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(JAR_SRC, JAR_DEST)
    size_mb = JAR_DEST.stat().st_size / (1024 * 1024)
    print(f"Built Desktop JVM runtime JAR: {JAR_DEST} ({size_mb:.2f} MB)")
    return JAR_DEST


def build_jre(jdk_home: Path) -> Path:
    jlink_exe = jdk_home / "bin" / ("jlink.exe" if os.name == "nt" else "jlink")
    if not jlink_exe.is_file():
        raise SystemExit(f"jlink not found at {jlink_exe}")
    if JRE_DEST.exists():
        shutil.rmtree(JRE_DEST)
    cmd = [
        str(jlink_exe),
        "--add-modules",
        ",".join(JLINK_MODULES),
        "--strip-debug",
        "--no-man-pages",
        "--no-header-files",
        "--compress=zip-6",
        "--output",
        str(JRE_DEST),
    ]
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True)
    total_bytes = sum(p.stat().st_size for p in JRE_DEST.rglob("*") if p.is_file())
    print(f"Built minimal jlink JRE: {JRE_DEST} ({total_bytes / (1024 * 1024):.1f} MB)")
    return JRE_DEST


def archive_jre(jre_dir: Path, archive_dir: Path, platform_label: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9-]+", platform_label):
        raise SystemExit(f"Invalid platform label: {platform_label}")
    archive_dir.mkdir(parents=True, exist_ok=True)
    if platform_label.startswith("Windows"):
        dest = archive_dir / f"runtime-anikku-jre-{platform_label}.zip"
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for item in sorted(jre_dir.rglob("*")):
                if item.is_file():
                    zf.write(item, Path("jre") / item.relative_to(jre_dir))
    else:
        dest = archive_dir / f"runtime-anikku-jre-{platform_label}.tar.gz"
        with tarfile.open(dest, "w:gz", compresslevel=9) as tf:
            tf.add(jre_dir, arcname="jre")
    size_mb = dest.stat().st_size / (1024 * 1024)
    print(f"Archived minimal JRE: {dest} ({size_mb:.2f} MB)")
    return dest


def finalize_release(release_dir: Path, java_version: str = "21") -> Path:
    """Create runtime-manifest.json, SHA256SUMS.txt, and optional SHA256SUMS.txt.sig."""
    if not release_dir.is_dir():
        raise SystemExit(f"Release directory not found: {release_dir}")

    bridge_path = release_dir / BRIDGE_ASSET_NAME
    if not bridge_path.is_file():
        raise SystemExit(f"Missing required bridge asset: {bridge_path}")

    commit = "unknown"
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        pass

    jre_assets: dict[str, dict[str, object]] = {}
    for item in sorted(release_dir.iterdir()):
        match = re.fullmatch(r"runtime-anikku-jre-([A-Za-z0-9-]+)\.(zip|tar\.gz)", item.name)
        if not match:
            continue
        label = match.group(1)
        jre_assets[label] = {
            "filename": item.name,
            "size": item.stat().st_size,
            "sha256": _sha256_file(item),
            "format": match.group(2),
            "java_version": java_version,
        }

    if not jre_assets:
        raise SystemExit(f"No JRE archives found in {release_dir}")

    manifest = {
        "schema_version": 1,
        "release_tag": "desktop-jvm-runtime",
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commit": commit,
        "java_version": java_version,
        "bridge": {
            "filename": bridge_path.name,
            "size": bridge_path.stat().st_size,
            "sha256": _sha256_file(bridge_path),
        },
        "jres": jre_assets,
    }
    manifest_path = release_dir / "runtime-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    sums_path = release_dir / "SHA256SUMS.txt"
    lines: list[str] = []
    for path in sorted(p for p in release_dir.iterdir() if p.is_file() and p.name not in ("SHA256SUMS.txt", "SHA256SUMS.txt.sig")):
        lines.append(f"{_sha256_file(path)}  {path.name}")
    sums_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    signing_key = os.environ.get("ANIMELAB_RELEASE_SIGNING_KEY", "").strip()
    if signing_key:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519

        key_bytes = (signing_key.replace("\\n", "\n").rstrip() + "\n").encode("utf-8")
        loaded = serialization.load_pem_private_key(key_bytes, password=None)
        if not isinstance(loaded, ed25519.Ed25519PrivateKey):
            raise SystemExit("Expected an Ed25519 private key in ANIMELAB_RELEASE_SIGNING_KEY")
        sums_sha = hashlib.sha256(sums_path.read_bytes()).hexdigest()
        sig = loaded.sign(sums_sha.encode("ascii"))
        sig_path = release_dir / "SHA256SUMS.txt.sig"
        sig_path.write_text(base64.b64encode(sig).decode("ascii") + "\n", encoding="utf-8")
        print(f"Signed {sums_path.name} -> {sig_path.name}")
    else:
        print("ANIMELAB_RELEASE_SIGNING_KEY not set; skipping optional Ed25519 signature.")

    print(f"Finalized desktop-jvm-runtime release in {release_dir} ({len(jre_assets)} JRE platforms)")
    return manifest_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build & package AnimeLab Desktop JVM Anikku runtime")
    parser.add_argument("--with-jre", action="store_true", help="Also generate a stripped minimal jlink JRE in runtime/jre")
    parser.add_argument("--jre-only", action="store_true", help="Only build minimal jlink JRE (skip Gradle JAR)")
    parser.add_argument("--jar-only", action="store_true", help="Only build Gradle fat JAR")
    parser.add_argument("--archive-dir", type=Path, help="Copy/archive built artifacts into this directory")
    parser.add_argument("--platform-label", default="", help="Platform label for JRE archive (e.g. Windows-x64, Linux-x64)")
    parser.add_argument("--finalize-release", type=Path, help="Generate runtime-manifest.json, SHA256SUMS.txt and optional .sig in DIR")
    parser.add_argument("--java-version", default="21", help="Java version recorded in manifest when finalizing")
    args = parser.parse_args()

    if args.finalize_release is not None:
        finalize_release(args.finalize_release, java_version=args.java_version)
        return 0

    jdk_home = _find_jdk_home()
    if not args.jre_only:
        jar_path = build_jar(jdk_home)
        if args.archive_dir is not None:
            args.archive_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(jar_path, args.archive_dir / BRIDGE_ASSET_NAME)

    if args.with_jre or args.jre_only:
        if jdk_home is None:
            raise SystemExit("A JDK 17+ with jlink is required to build the minimal JRE")
        jre_dir = build_jre(jdk_home)
        if args.archive_dir is not None:
            if not args.platform_label:
                raise SystemExit("--platform-label is required with --archive-dir when building JRE")
            archive_jre(jre_dir, args.archive_dir, args.platform_label)
            meta = {"platform": args.platform_label, "java_version": _detect_java_version(jdk_home)}
            (args.archive_dir / f"jre-meta-{args.platform_label}.json").write_text(json.dumps(meta), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
