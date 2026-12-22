"""Reproducible benchmark harness for Python 3.13 -> 3.15 migration phases.

Usage:
    python scripts/benchmark_python_migration.py --label phase0-py313 --output out.json
    python scripts/benchmark_python_migration.py --label phase1-py315 --output out.json --compare base.json
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gzip
import json
import os
from pathlib import Path
import platform
import re
import resource
import statistics
import subprocess
import sys
import tempfile
import time
from typing import Any
import zlib

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUNS = 7

SAMPLE_HLS_MASTER = """#EXTM3U
#EXT-X-VERSION:4
#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",NAME="Français",DEFAULT=YES,AUTOSELECT=YES,LANGUAGE="fr",URI="https://cdn.example.invalid/subs/fr.m3u8"
#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",NAME="English",DEFAULT=NO,AUTOSELECT=YES,LANGUAGE="en",URI="https://cdn.example.invalid/subs/en.m3u8"
#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",NAME="日本語",DEFAULT=NO,AUTOSELECT=NO,LANGUAGE="ja",URI="https://cdn.example.invalid/subs/ja.m3u8"
#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",NAME="Español",DEFAULT=NO,AUTOSELECT=NO,LANGUAGE="es",URI="https://cdn.example.invalid/subs/es.m3u8"
#EXT-X-STREAM-INF:BANDWIDTH=8200000,AVERAGE-BANDWIDTH=7500000,RESOLUTION=3840x2160,FRAME-RATE=23.976,CODECS="avc1.640033,mp4a.40.2",SUBTITLES="subs"
https://cdn.example.invalid/hls/2160p/index.m3u8?token=abc123&expires=1900000000
#EXT-X-STREAM-INF:BANDWIDTH=4800000,AVERAGE-BANDWIDTH=4200000,RESOLUTION=1920x1080,FRAME-RATE=23.976,CODECS="avc1.640028,mp4a.40.2",SUBTITLES="subs"
https://cdn.example.invalid/hls/1080p/index.m3u8?token=abc123&expires=1900000000
#EXT-X-STREAM-INF:BANDWIDTH=2600000,AVERAGE-BANDWIDTH=2200000,RESOLUTION=1280x720,FRAME-RATE=23.976,CODECS="avc1.4d401f,mp4a.40.2",SUBTITLES="subs"
https://cdn.example.invalid/hls/720p/index.m3u8?token=abc123&expires=1900000000
#EXT-X-STREAM-INF:BANDWIDTH=1200000,AVERAGE-BANDWIDTH=1000000,RESOLUTION=854x480,FRAME-RATE=23.976,CODECS="avc1.4d401e,mp4a.40.2",SUBTITLES="subs"
https://cdn.example.invalid/hls/480p/index.m3u8?token=abc123&expires=1900000000
#EXT-X-STREAM-INF:BANDWIDTH=650000,AVERAGE-BANDWIDTH=550000,RESOLUTION=640x360,FRAME-RATE=23.976,CODECS="avc1.42e01e,mp4a.40.2",SUBTITLES="subs"
https://cdn.example.invalid/hls/360p/index.m3u8?token=abc123&expires=1900000000
"""

SAMPLE_LULU_HTML = """<!doctype html>
<html><head><title>Embed</title></head><body>
<div id="player"></div>
<script>
var player = jwplayer("player");
player.setup({
  sources: [
    {file: "https://s9.cdn.example.invalid/hls2/01/00123/abcde12345_,l,n,h,.urlset/master.m3u8?t=tok123\\u0026s=1700000000\\u0026e=14400"},
    {file: "https://s9.cdn.example.invalid/v/abcde12345/video.mp4?t=tok456"}
  ],
  tracks: [
    {file: "https://s9.cdn.example.invalid/subs/fr.vtt", label: "Français", kind: "captions"},
    {file: "https://s9.cdn.example.invalid/subs/en.vtt", label: "English", kind: "captions"}
  ]
});
</script>
</body></html>
"""

_IMPORTTIME_RE = re.compile(r"^import time:\s+(\d+)\s+\|\s+(\d+)\s+\|\s+(.+)$")


def _isolated_env(directory: Path, *, progressive: bool) -> dict[str, str]:
    env = {
        k: v for k, v in os.environ.items()
        if not k.startswith(("ANIMAN_", "ANIMELAB_"))
    }
    home = directory / "home"
    home.mkdir(exist_ok=True)
    scratch = directory / "tmp"
    scratch.mkdir(exist_ok=True)
    env.update({
        "HOME": str(home),
        "USERPROFILE": str(home),
        "TMPDIR": str(scratch),
        "TEMP": str(scratch),
        "TMP": str(scratch),
        "ANIMAN_DB_PATH": str(directory / "library.sqlite3"),
        "ANIMAN_DOWNLOAD_DIR": str(directory / "downloads"),
        "ANIMAN_CACHE_DIR": str(directory / "cache"),
        "ANIMAN_STARTUP_REFRESH": "false",
        "ANIMAN_HOST": "127.0.0.1",
        "ANIMAN_ALLOWED_HOSTS": "localhost,127.0.0.1,testserver,test",
        "ANIMAN_RELOAD": "false",
        "ANIMELAB_PROGRESSIVE_BOOT": "1" if progressive else "0",
        "TMDB_API_KEY": "",
    })
    return env


def _git_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _runtime_metadata() -> dict[str, Any]:
    jit_available = False
    jit_enabled = False
    jit_mod = getattr(sys, "_jit", None)
    if jit_mod is not None:
        is_avail = getattr(jit_mod, "is_available", None)
        is_en = getattr(jit_mod, "is_enabled", None)
        jit_available = bool(is_avail()) if callable(is_avail) else False
        jit_enabled = bool(is_en()) if callable(is_en) else False
    gil_fn = getattr(sys, "_is_gil_enabled", None)
    gil_enabled = bool(gil_fn()) if callable(gil_fn) else True
    return {
        "python_version": sys.version,
        "python_short": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "implementation": sys.implementation.name,
        "jit_available": jit_available,
        "jit_enabled": jit_enabled,
        "python_jit_env": os.environ.get("PYTHON_JIT"),
        "gil_enabled": gil_enabled,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "git_commit": _git_commit(),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }


def _stats(values: list[float]) -> dict[str, float]:
    return {
        "median": round(statistics.median(values), 3),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
    }


def _measure_cold_import(module_name: str, *, progressive: bool, runs: int) -> dict[str, Any]:
    code = (
        "import json, resource, sys, time; "
        f"sys.path.insert(0, {str(ROOT)!r}); "
        "t0 = time.perf_counter(); "
        f"import {module_name}; "
        "elapsed_ms = (time.perf_counter() - t0) * 1000.0; "
        "rss_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss; "
        "rss_mb = rss_kb / (1024.0 * 1024.0) if sys.platform == 'darwin' else rss_kb / 1024.0; "
        "print(json.dumps({'ms': elapsed_ms, 'rss_mb': rss_mb, 'modules': len(sys.modules)}))"
    )
    times_ms: list[float] = []
    rss_mbs: list[float] = []
    mod_counts: list[float] = []
    with tempfile.TemporaryDirectory(prefix="animelab-bench-") as tmp:
        env = _isolated_env(Path(tmp), progressive=progressive)
        # Warmup filesystem/bytecode caches once before measuring.
        subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
        for _ in range(runs):
            proc = subprocess.run(
                [sys.executable, "-c", code],
                cwd=ROOT,
                env=env,
                check=True,
                capture_output=True,
                text=True,
                timeout=60,
            )
            payload = json.loads(proc.stdout.strip().splitlines()[-1])
            times_ms.append(float(payload["ms"]))
            rss_mbs.append(float(payload["rss_mb"]))
            mod_counts.append(float(payload["modules"]))
    return {
        "import_ms": _stats(times_ms),
        "peak_rss_mb": _stats(rss_mbs),
        "loaded_modules": int(statistics.median(mod_counts)),
    }


def _profile_importtime(module_name: str, *, progressive: bool, top_n: int = 15) -> list[dict[str, Any]]:
    with tempfile.TemporaryDirectory(prefix="animelab-importtime-") as tmp:
        env = _isolated_env(Path(tmp), progressive=progressive)
        proc = subprocess.run(
            [sys.executable, "-X", "importtime", "-c", f"import sys; sys.path.insert(0, {str(ROOT)!r}); import {module_name}"],
            cwd=ROOT,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
    entries: list[dict[str, Any]] = []
    for line in proc.stderr.splitlines():
        m = _IMPORTTIME_RE.match(line)
        if not m:
            continue
        self_us = int(m.group(1))
        cum_us = int(m.group(2))
        mod = m.group(3).strip()
        entries.append({
            "module": mod,
            "self_ms": round(self_us / 1000.0, 2),
            "cumulative_ms": round(cum_us / 1000.0, 2),
        })
    entries.sort(key=lambda e: e["cumulative_ms"], reverse=True)
    return entries[:top_n]


def _build_sample_srt(cues: int = 400) -> str:
    parts: list[str] = []
    for i in range(1, cues + 1):
        start_s = (i - 1) * 3
        end_s = start_s + 2
        sh, sr = divmod(start_s, 3600)
        sm, ss = divmod(sr, 60)
        eh, er = divmod(end_s, 3600)
        em, es = divmod(er, 60)
        parts.append(
            f"{i}\n"
            f"{sh:02d}:{sm:02d}:{ss:02d},120 --> {eh:02d}:{em:02d}:{es:02d},850\n"
            f"Épisode {i % 24 + 1} — Prépare-toi ! 準備はいいか？\n"
            "Nous partons à l'aube vers la cité engloutie.\n"
        )
    return "\n".join(parts)


def _build_telemetry_payload(events: int = 2000) -> bytes:
    rows = []
    for i in range(events):
        rows.append({
            "time": "2026-12-22T00:00:00.123456+00:00",
            "event": "phase_finished" if i % 2 else "phase_started",
            "taskId": f"task-{i % 40:04d}-abcdef",
            "source": "french-manga" if i % 3 == 0 else "voir-anime",
            "domain": "cdn.example.invalid",
            "phase": "transfer" if i % 5 else "subtitles",
            "status": "DOWNLOADING" if i % 4 else "COMPLETED",
            "durationMs": round((i % 150) * 12.34, 2),
            "attempt": (i % 3) + 1,
            "traceId": f"trace-{i:08x}",
        })
    report = {
        "schemaVersion": 1,
        "applicationVersion": "0.4.11",
        "generatedAt": "2026-12-22T00:00:00+00:00",
        "platform": sys.platform,
        "recentErrorCount": 12,
        "events": rows,
    }
    return json.dumps(report, ensure_ascii=False).encode("utf-8")


def _bench_callable(fn, *, runs: int) -> dict[str, float]:
    fn()  # warmup
    samples_ms: list[float] = []
    for _ in range(runs):
        t0 = time.perf_counter()
        fn()
        samples_ms.append((time.perf_counter() - t0) * 1000.0)
    return _stats(samples_ms)


def _run_workloads(runs: int) -> dict[str, Any]:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))

    from animelab.services.extractors.lulustream import (
        parse_lulu_master_variants,
        parse_lulu_sources,
    )
    from animelab.services.media.contracts import (
        ResolvedMedia,
        merge_stream_metadata,
    )
    from animelab.services.media.hls import parse_hls_master, select_hls_variant
    from animelab.services.subtitles.service import normalize_subtitles, to_webvtt

    master_url = "https://cdn.example.invalid/hls/master.m3u8"
    sample_srt = _build_sample_srt(400)
    sample_subs_input = [
        {"url": f"/subs/{lang}.vtt", "lang": lang, "label": label, "forced": idx == 0}
        for idx, (lang, label) in enumerate([
            ("fr", "Français"), ("en", "English"), ("ja", "日本語"), ("es", "Español")
        ])
    ]
    sample_info = {
        "videoUrl": "https://cdn.example.invalid/hls/1080p/index.m3u8?token=xyz&expires=1999999999",
        "format": "hls",
        "headers": {"Referer": "https://embed.example.invalid/", "User-Agent": "AnimeLab/0.4.11"},
        "subtitles": sample_subs_input,
        "audioTracks": [
            {"url": "/audio/jp.m3u8?sig=111", "lang": "ja", "label": "Japanese", "role": "main"},
            {"url": "/audio/fr.m3u8?sig=222", "lang": "fr", "label": "French", "role": "dub"},
        ],
    }
    sample_source_meta = {
        "headers": {"Origin": "https://embed.example.invalid"},
        "subtitles": [{"url": "/subs/de.vtt", "lang": "de", "label": "Deutsch"}],
        "audioTracks": [{"url": "/audio/en.m3u8?sig=333", "lang": "en", "label": "English"}],
        "requirements": ["separate_audio"],
    }

    def hls_workload() -> None:
        for _ in range(2000):
            variants, _subs = parse_hls_master(SAMPLE_HLS_MASTER, master_url)
            select_hls_variant(variants, preferred_quality="1080p")
            select_hls_variant(variants, preferred_quality="720p")

    def subtitle_workload() -> None:
        for _ in range(1000):
            to_webvtt(sample_srt)
            normalize_subtitles(sample_subs_input, "https://cdn.example.invalid/")

    def contracts_workload() -> None:
        for _ in range(2000):
            merged = merge_stream_metadata(sample_info, sample_source_meta, "https://cdn.example.invalid/")
            ResolvedMedia.from_info(merged, "https://cdn.example.invalid/")

    def lulu_workload() -> None:
        for _ in range(2000):
            urls = parse_lulu_sources(SAMPLE_LULU_HTML)
            parse_lulu_master_variants(SAMPLE_HLS_MASTER, urls[0], preferred_quality="720p")

    workloads: dict[str, Any] = {
        "hls_master_parse_ms": _bench_callable(hls_workload, runs=runs),
        "subtitle_vtt_pipeline_ms": _bench_callable(subtitle_workload, runs=runs),
        "media_contracts_normalize_ms": _bench_callable(contracts_workload, runs=runs),
        "lulustream_parse_ms": _bench_callable(lulu_workload, runs=runs),
    }

    payload = _build_telemetry_payload(2000)
    raw_len = len(payload)
    compression_results: dict[str, Any] = {"raw_bytes": raw_len}

    gz_comp = _bench_callable(lambda: gzip.compress(payload, compresslevel=6), runs=runs)
    gz_blob = gzip.compress(payload, compresslevel=6)
    gz_decomp = _bench_callable(lambda: gzip.decompress(gz_blob), runs=runs)
    compression_results["gzip_lvl6"] = {
        "compress_ms": gz_comp,
        "decompress_ms": gz_decomp,
        "compressed_bytes": len(gz_blob),
        "ratio_pct": round((len(gz_blob) / raw_len) * 100.0, 2),
    }

    zl_comp = _bench_callable(lambda: zlib.compress(payload, level=6), runs=runs)
    zl_blob = zlib.compress(payload, level=6)
    zl_decomp = _bench_callable(lambda: zlib.decompress(zl_blob), runs=runs)
    compression_results["zlib_lvl6"] = {
        "compress_ms": zl_comp,
        "decompress_ms": zl_decomp,
        "compressed_bytes": len(zl_blob),
        "ratio_pct": round((len(zl_blob) / raw_len) * 100.0, 2),
    }

    try:
        from compression import zstd  # type: ignore[import-not-found]
    except ImportError:
        compression_results["zstd_lvl3"] = None
    else:
        zs_comp = _bench_callable(lambda: zstd.compress(payload, level=3), runs=runs)
        zs_blob = zstd.compress(payload, level=3)
        zs_decomp = _bench_callable(lambda: zstd.decompress(zs_blob), runs=runs)
        compression_results["zstd_lvl3"] = {
            "compress_ms": zs_comp,
            "decompress_ms": zs_decomp,
            "compressed_bytes": len(zs_blob),
            "ratio_pct": round((len(zs_blob) / raw_len) * 100.0, 2),
        }

    workloads["diagnostics_compression"] = compression_results
    return workloads


def _fmt_delta(base: float, curr: float) -> str:
    if base <= 0:
        return "n/a"
    pct = ((curr - base) / base) * 100.0
    speedup = base / curr if curr > 0 else 0.0
    return f"{pct:+.1f}% ({speedup:.2f}x)"


def _print_comparison(base: dict[str, Any], curr: dict[str, Any]) -> None:
    print(f"\n### Comparison: `{base['label']}` ({base['runtime']['python_short']}) -> `{curr['label']}` ({curr['runtime']['python_short']})\n")
    print("| Metric | Baseline | Current | Delta (speedup) |")
    print("| --- | ---: | ---: | ---: |")

    for key in ("cold_import_progressive", "cold_import_eager", "cold_import_android_runtime"):
        b_ms = base["startup"][key]["import_ms"]["median"]
        c_ms = curr["startup"][key]["import_ms"]["median"]
        print(f"| `{key}` (ms) | {b_ms:.1f} | {c_ms:.1f} | {_fmt_delta(b_ms, c_ms)} |")
        b_rss = base["startup"][key]["peak_rss_mb"]["median"]
        c_rss = curr["startup"][key]["peak_rss_mb"]["median"]
        print(f"| `{key}` RSS (MB) | {b_rss:.1f} | {c_rss:.1f} | {_fmt_delta(b_rss, c_rss)} |")

    for key in (
        "hls_master_parse_ms",
        "subtitle_vtt_pipeline_ms",
        "media_contracts_normalize_ms",
        "lulustream_parse_ms",
    ):
        b_v = base["workloads"][key]["median"]
        c_v = curr["workloads"][key]["median"]
        print(f"| `{key}` | {b_v:.1f} | {c_v:.1f} | {_fmt_delta(b_v, c_v)} |")

    bc = base["workloads"]["diagnostics_compression"]
    cc = curr["workloads"]["diagnostics_compression"]
    for alg in ("gzip_lvl6", "zlib_lvl6"):
        b_c = bc[alg]["compress_ms"]["median"]
        c_c = cc[alg]["compress_ms"]["median"]
        print(f"| `compression.{alg}.compress` (ms) | {b_c:.2f} | {c_c:.2f} | {_fmt_delta(b_c, c_c)} |")
        b_d = bc[alg]["decompress_ms"]["median"]
        c_d = cc[alg]["decompress_ms"]["median"]
        print(f"| `compression.{alg}.decompress` (ms) | {b_d:.2f} | {c_d:.2f} | {_fmt_delta(b_d, c_d)} |")
    if cc.get("zstd_lvl3"):
        z = cc["zstd_lvl3"]
        gz = cc["gzip_lvl6"]
        print(f"| `zstd_lvl3` vs `gzip_lvl6` compress (ms) | {gz['compress_ms']['median']:.2f} | {z['compress_ms']['median']:.2f} | {_fmt_delta(gz['compress_ms']['median'], z['compress_ms']['median'])} |")
        print(f"| `zstd_lvl3` vs `gzip_lvl6` size (bytes) | {gz['compressed_bytes']} ({gz['ratio_pct']}%) | {z['compressed_bytes']} ({z['ratio_pct']}%) | {_fmt_delta(float(gz['compressed_bytes']), float(z['compressed_bytes']))} |")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--compare", type=Path, default=None)
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS)
    args = parser.parse_args()

    result: dict[str, Any] = {
        "label": args.label,
        "runs": args.runs,
        "runtime": _runtime_metadata(),
        "startup": {
            "cold_import_progressive": _measure_cold_import("run", progressive=True, runs=args.runs),
            "cold_import_eager": _measure_cold_import("run", progressive=False, runs=args.runs),
            "cold_import_android_runtime": _measure_cold_import("android_runtime", progressive=True, runs=args.runs),
        },
        "importtime_top15": {
            "progressive": _profile_importtime("run", progressive=True, top_n=15),
            "eager": _profile_importtime("run", progressive=False, top_n=15),
        },
        "workloads": _run_workloads(args.runs),
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    rt = result["runtime"]
    print(f"=== Benchmark {args.label} (Python {rt['python_short']}, jit={rt['jit_enabled']}, gil={rt['gil_enabled']}) ===")
    for key, val in result["startup"].items():
        print(f"  {key:28s}: {val['import_ms']['median']:7.1f} ms  RSS={val['peak_rss_mb']['median']:6.1f} MB  modules={val['loaded_modules']}")
    for key in ("hls_master_parse_ms", "subtitle_vtt_pipeline_ms", "media_contracts_normalize_ms", "lulustream_parse_ms"):
        val = result["workloads"][key]
        print(f"  {key:28s}: {val['median']:7.1f} ms (min={val['min']:.1f}, max={val['max']:.1f})")
    comp = result["workloads"]["diagnostics_compression"]
    print(f"  compression raw_bytes       : {comp['raw_bytes']}")
    for alg in ("gzip_lvl6", "zlib_lvl6", "zstd_lvl3"):
        item = comp.get(alg)
        if item is not None:
            print(
                f"  compression.{alg:15s}: comp={item['compress_ms']['median']:6.2f} ms  "
                f"decomp={item['decompress_ms']['median']:6.2f} ms  "
                f"bytes={item['compressed_bytes']} ({item['ratio_pct']}%)"
            )
    print(f"Saved: {args.output}")

    if args.compare:
        baseline = json.loads(args.compare.read_text(encoding="utf-8"))
        _print_comparison(baseline, result)


if __name__ == "__main__":
    main()
