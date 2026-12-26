#!/usr/bin/env python3
"""Build the AnimeLab Desktop Anikku JVM runtime fat JAR and optional minimal jlink JRE.

Usage:
    python scripts/build_desktop_jvm_runtime.py                # Build fat JAR into runtime/
    python scripts/build_desktop_jvm_runtime.py --with-jre     # Also generate ~40 MB jlink JRE into runtime/jre/
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANDROID_DIR = ROOT / "android"
DESKTOP_RUNTIME_PROJ = ROOT / "desktop-extension-runtime"
RUNTIME_DIR = ROOT / "runtime"
JAR_SRC = DESKTOP_RUNTIME_PROJ / "build" / "libs" / "animelab-desktop-extension-runtime.jar"
JAR_DEST = RUNTIME_DIR / "animelab-desktop-extension-runtime.jar"
JRE_DEST = RUNTIME_DIR / "jre"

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


def build_jar(jdk_home: Path | None) -> Path:
    gradlew = ANDROID_DIR / ("gradlew.bat" if os.name == "nt" else "gradlew")
    env = dict(os.environ)
    if jdk_home is not None:
        env["JAVA_HOME"] = str(jdk_home)
    cmd = [str(gradlew), "-p", str(DESKTOP_RUNTIME_PROJ), "desktopRuntimeJar", "--no-daemon", "--no-parallel", "--max-workers=2"]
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


def main() -> int:
    parser = argparse.ArgumentParser(description="Build AnimeLab Desktop JVM Anikku runtime")
    parser.add_argument("--with-jre", action="store_true", help="Also generate a stripped minimal jlink JRE in runtime/jre")
    args = parser.parse_args()

    jdk_home = _find_jdk_home()
    build_jar(jdk_home)
    if args.with_jre:
        if jdk_home is None:
            raise SystemExit("A JDK 17+ with jlink is required for --with-jre")
        build_jre(jdk_home)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
