"""Low-overhead Tachyon (PEP 799 `profiling.sampling`) helper for AnimeLab.

Examples:
    uv run --locked python scripts/profile_animelab.py --target startup-eager
    uv run --locked python scripts/profile_animelab.py --target workloads --mode cpu --format flamegraph --output /tmp/workloads.html
"""
from __future__ import annotations

import argparse
from collections import Counter
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def _isolated_env(directory: Path, *, progressive: bool) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ANIMAN_", "ANIMELAB_"))}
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


def _target_script(target: str) -> str:
    if target in ("startup-progressive", "startup-eager"):
        return f"import sys; sys.path.insert(0, {str(ROOT)!r}); import run\n"
    if target == "workloads":
        return (
            f"import sys; sys.path.insert(0, {str(ROOT)!r})\n"
            "from scripts.benchmark_python_migration import _run_workloads\n"
            "_run_workloads(runs=3)\n"
        )
    raise ValueError(f"Unsupported target: {target}")


def _summarize_collapsed(path: Path, top_n: int = 15) -> None:
    leaf_counts: Counter[str] = Counter()
    total = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            stack, raw_count = line.rsplit(" ", 1)
            count = int(raw_count)
        except ValueError:
            continue
        total += count
        leaf = stack.split(";")[-1]
        leaf_counts[leaf] += count
    print(f"Total Tachyon samples: {total}")
    if total == 0:
        return
    print(f"\nTop {top_n} hot frames:")
    print("| Share | Samples | Frame |")
    print("| ---: | ---: | --- |")
    for frame, count in leaf_counts.most_common(top_n):
        pct = (count / total) * 100.0
        print(f"| {pct:5.1f}% | {count:7d} | `{frame}` |")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target",
        choices=("startup-progressive", "startup-eager", "workloads"),
        default="workloads",
    )
    parser.add_argument("--mode", choices=("wall", "cpu", "gil"), default="wall")
    parser.add_argument("--rate", type=int, default=1000, help="Sampling interval in microseconds")
    parser.add_argument(
        "--format",
        choices=("text", "collapsed", "flamegraph", "pstats"),
        default="text",
    )
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--top", type=int, default=15)
    args = parser.parse_args()

    progressive = args.target == "startup-progressive"
    with tempfile.TemporaryDirectory(prefix="animelab-tachyon-") as tmp:
        tmp_path = Path(tmp)
        driver = tmp_path / "driver.py"
        driver.write_text(_target_script(args.target), encoding="utf-8")
        out_file = args.output or (tmp_path / f"profile.{args.format}")
        fmt_flag = "--collapsed" if args.format in ("text", "collapsed") else f"--{args.format}"
        cmd = [
            sys.executable,
            "-m",
            "profiling.sampling",
            "run",
            "--mode",
            args.mode,
            "-r",
            str(args.rate),
            fmt_flag,
            "-o",
            str(out_file),
            str(driver),
        ]
        subprocess.run(cmd, cwd=ROOT, env=_isolated_env(tmp_path, progressive=progressive), check=True)
        if args.format == "text":
            _summarize_collapsed(out_file, top_n=args.top)
        else:
            print(f"Saved Tachyon profile ({args.format}) to {out_file}")


if __name__ == "__main__":
    main()
