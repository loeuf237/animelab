"""Run AndroidPerformanceBenchmarkTest inside the CI emulator and extract its JSON report."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time


PACKAGE = "com.animan.nativeprobe"
TEST_CLASS = "com.animan.nativeprobe.AndroidPerformanceBenchmarkTest"
DEVICE_REPORT_PATH = f"/sdcard/Android/data/{PACKAGE}/files/benchmark-report.json"


def run_bench(api: int) -> None:
    out_dir = Path("bench-results")
    out_dir.mkdir(parents=True, exist_ok=True)

    apks = [
        Path("hardsub-apks/debug/media-probe-debug.apk"),
        Path("hardsub-apks/androidTest/debug/media-probe-debug-androidTest.apk"),
    ]
    for apk in apks:
        if not apk.is_file():
            raise FileNotFoundError(f"Missing APK: {apk}")
        subprocess.run(["adb", "install", "-r", str(apk)], check=True, timeout=90)

    if api >= 33:
        subprocess.run(
            ["adb", "shell", "pm", "grant", PACKAGE, "android.permission.POST_NOTIFICATIONS"],
            check=False,
            timeout=15,
        )

    subprocess.run(["adb", "shell", "input", "keyevent", "KEYCODE_WAKEUP"], check=False, timeout=15)
    subprocess.run(["adb", "shell", "wm", "dismiss-keyguard"], check=False, timeout=15)
    time.sleep(2)

    cmd = [
        "adb", "shell", "am", "instrument", "-w", "-r",
        "-e", "class", TEST_CLASS,
        f"{PACKAGE}.test/androidx.test.runner.AndroidJUnitRunner",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    instrumentation_log = (proc.stdout or "") + (proc.stderr or "")
    (out_dir / "instrumentation.txt").write_text(instrumentation_log, encoding="utf-8")
    print(instrumentation_log, flush=True)

    logcat = subprocess.run(
        ["adb", "logcat", "-d", "-s", "ANIMAN_BENCHMARK:I", "AndroidRuntime:E", "TestRunner:E"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    (out_dir / "logcat.txt").write_text((logcat.stdout or "") + (logcat.stderr or ""), encoding="utf-8")

    local_report = out_dir / "benchmark-report.json"
    pulled = subprocess.run(
        ["adb", "pull", DEVICE_REPORT_PATH, str(local_report)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if pulled.returncode != 0 or not local_report.is_file() or local_report.stat().st_size == 0:
        fallback = subprocess.run(
            ["adb", "exec-out", "run-as", PACKAGE, "cat", "files/benchmark-report.json"],
            capture_output=True,
            timeout=30,
        )
        if fallback.returncode == 0 and fallback.stdout:
            local_report.write_bytes(fallback.stdout)

    passed = bool(re.search(r"OK\s*\(1\s+tests?\)", instrumentation_log))
    if proc.returncode != 0 or not passed:
        raise RuntimeError(f"Instrumentation failed (rc={proc.returncode})")
    if not local_report.is_file() or local_report.stat().st_size == 0:
        raise RuntimeError("benchmark-report.json was not retrieved from emulator")

    parsed = json.loads(local_report.read_text(encoding="utf-8"))
    print(
        f"Benchmark report saved ({local_report.stat().st_size} bytes): "
        f"hardsub={len(parsed.get('hardsubBenchmarks', []))}, "
        f"pipeline={len(parsed.get('pipelineBenchmarks', []))}",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("api", type=int)
    run_bench(parser.parse_args().api)
