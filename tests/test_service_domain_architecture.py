"""Regression & contract tests for domain slicing, ports, and namespace hygiene."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

from animelab.media import tools as media_tools
from animelab.core.diagnostics import telemetry
from animelab.ports import MediaPlatform, SourceProvider, TelemetryPort
from animelab.services.extensions.seanime.runtime import load_shim_source
from animelab.services.sources.registry import SourceProvider as RegistrySourceProvider


def test_legacy_service_aliases_removed() -> None:
    services_dir = Path("animelab/services")
    assert not (services_dir / "download_stages").exists()
    assert not (services_dir / "download_errors.py").exists()
    alias_files = [
        p
        for p in sorted(services_dir.glob("*.py"))
        if "sys.modules[__name__]" in p.read_text(encoding="utf-8")
    ]
    assert alias_files == []


def test_ports_contracts_and_seanime_shim_location() -> None:
    assert SourceProvider is RegistrySourceProvider
    assert isinstance(telemetry, TelemetryPort)
    assert isinstance(media_tools, MediaPlatform)

    shim_code = load_shim_source()
    assert len(shim_code) > 100
    assert Path("animelab/services/extensions/seanime/seanime_shim.js").is_file()


def test_domain_package_namespaces_avoid_eager_heavy_imports() -> None:
    script = """
import json, sys
import animelab.ports
import animelab.services.app
import animelab.services.downloads
import animelab.services.downloads.stages
import animelab.services.sources
import animelab.services.extensions
import animelab.services.extensions.aniyomi
import animelab.services.extensions.recipes
import animelab.services.extensions.seanime
import animelab.services.media
import animelab.services.subtitles
import animelab.services.network
import animelab.services.network.verification
import animelab.services.library

heavy = [
    name for name in (
        "sqlalchemy",
        "yt_dlp",
        "animelab.services.downloads.manager",
        "animelab.services.extensions.service",
        "animelab.services.extensions.seanime.service",
        "animelab.services.network.http",
    )
    if name in sys.modules
]
print(json.dumps({"heavy": heavy}))
"""
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(Path(__file__).resolve().parents[1]),
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    payload = json.loads(proc.stdout.strip().splitlines()[-1])
    assert payload["heavy"] == []
