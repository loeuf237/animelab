"""Regression & contract tests for Phase 2 domain slicing, ports, and lazy shims."""
from __future__ import annotations

import importlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from animelab import media_tools
from animelab.diagnostics import telemetry
from animelab.ports import MediaPlatform, SourceProvider, TelemetryPort
from animelab.services.extensions.seanime.runtime import load_shim_source
from animelab.services.sources.registry import SourceProvider as RegistrySourceProvider


SHIM_PAIRS: list[tuple[str, str]] = [
    ("animelab.services.app_preferences", "animelab.services.app.preferences"),
    ("animelab.services.app_updates", "animelab.services.app.updates"),
    ("animelab.services.background", "animelab.services.app.background"),
    ("animelab.services.download_manager", "animelab.services.downloads.manager"),
    ("animelab.services.download_resume", "animelab.services.downloads.resume"),
    ("animelab.services.download_stages.transfer", "animelab.services.downloads.stages.transfer"),
    ("animelab.services.scraping_service", "animelab.services.sources.french_manga"),
    ("animelab.services.source_registry", "animelab.services.sources.registry"),
    ("animelab.services.unpacking", "animelab.services.extractors.unpacking"),
    ("animelab.services.extension_service", "animelab.services.extensions.service"),
    ("animelab.services.seanime_runtime", "animelab.services.extensions.seanime.runtime"),
    ("animelab.services.aniyomi_dex_parser", "animelab.services.extensions.aniyomi.dex_parser"),
    ("animelab.services.verification_service", "animelab.services.media.integrity"),
    ("animelab.services.output_processor", "animelab.services.media.output_processor"),
    ("animelab.services.subtitle_service", "animelab.services.subtitles.service"),
    ("animelab.services.source_http", "animelab.services.network.http"),
    ("animelab.services.browser_verification", "animelab.services.network.verification.browser"),
    ("animelab.services.library_service", "animelab.services.library.service"),
]


@pytest.mark.parametrize(("legacy_name", "canonical_name"), SHIM_PAIRS)
def test_legacy_shims_preserve_exact_module_identity(
    legacy_name: str,
    canonical_name: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    legacy_mod = importlib.import_module(legacy_name)
    canonical_mod = importlib.import_module(canonical_name)
    assert legacy_mod is canonical_mod
    assert sys.modules[legacy_name] is sys.modules[canonical_name]

    marker_attr = "_phase2_monkeypatch_probe"
    monkeypatch.setattr(legacy_mod, marker_attr, "from-legacy", raising=False)
    assert getattr(canonical_mod, marker_attr) == "from-legacy"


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
