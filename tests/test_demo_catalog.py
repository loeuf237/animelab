"""Offline tests validating the public CC-BY Blender Studio demo catalog."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from animelab.services.extensions.seanime.catalog import normalize_manifest, read_seanime_catalog
from animelab.services.extensions.seanime.runtime import MiniRacerSeanimeRuntime

DEMO_DIR = Path(__file__).resolve().parents[1] / "website" / "public" / "demo"


def test_demo_marketplace_and_manifest_validate_cleanly():
    marketplace_raw = (DEMO_DIR / "marketplace.json").read_bytes()
    manifest_raw = (DEMO_DIR / "open-animation.json").read_bytes()

    async def fake_fetch(url: str, _max_bytes: int) -> bytes:
        if url.endswith("marketplace.json"):
            return marketplace_raw
        if url.endswith("open-animation.json"):
            return manifest_raw
        raise AssertionError(f"Unexpected fetch URL: {url}")

    catalog = asyncio.run(
        read_seanime_catalog("https://getanimelab.pages.dev/demo/marketplace.json", fake_fetch)
    )
    assert catalog.kind == "marketplace"
    assert len(catalog.entries) == 1
    assert catalog.entries[0]["ext_id"] == "open-animation-demo"

    manifest = normalize_manifest(json.loads(manifest_raw.decode("utf-8")))
    assert manifest["ext_id"] == "open-animation-demo"
    assert manifest["ext_type"] == "onlinestream-provider"
    assert manifest["language"] == "javascript"
    assert manifest["payload"]

    # Every referenced local poster and subtitle file must exist under website/public/demo/
    for rel in (
        "posters/sintel.svg",
        "posters/big-buck-bunny.svg",
        "posters/elephants-dream.svg",
        "posters/tears-of-steel.svg",
        "subtitles/sintel-en.vtt",
        "subtitles/sintel-fr.vtt",
        "subtitles/bbb-en.vtt",
        "subtitles/bbb-fr.vtt",
    ):
        target = DEMO_DIR / rel
        assert target.is_file() and target.stat().st_size > 0, f"Missing demo asset: {rel}"


def test_demo_manifest_executes_in_mini_racer_runtime():
    manifest = normalize_manifest(
        json.loads((DEMO_DIR / "open-animation.json").read_text(encoding="utf-8"))
    )
    rt = MiniRacerSeanimeRuntime()
    if not rt.is_available:
        return

    ok, err = rt.validate_syntax(
        manifest["payload"], language="javascript", extension_id=manifest["ext_id"]
    )
    assert ok, err

    async def run():
        settings, _, _ = await rt.invoke(
            extension_id=manifest["ext_id"],
            source=manifest["payload"],
            language="javascript",
            method="getSettings",
        )
        assert settings["episodeServers"] == ["blender-cdn"]

        results, _, _ = await rt.invoke(
            extension_id=manifest["ext_id"],
            source=manifest["payload"],
            language="javascript",
            method="search",
            args=[{"query": "Sintel", "dub": False}],
        )
        assert len(results) == 1
        assert results[0]["id"] == "sintel"

        all_results, _, _ = await rt.invoke(
            extension_id=manifest["ext_id"],
            source=manifest["payload"],
            language="javascript",
            method="search",
            args=[{"query": "demo", "dub": False}],
        )
        assert len(all_results) == 4

        episodes, _, _ = await rt.invoke(
            extension_id=manifest["ext_id"],
            source=manifest["payload"],
            language="javascript",
            method="findEpisodes",
            args=["sintel"],
        )
        assert len(episodes) == 2
        assert episodes[0]["id"] == "sintel-mp4"
        assert episodes[1]["id"] == "sintel-mkv"

        server, _, _ = await rt.invoke(
            extension_id=manifest["ext_id"],
            source=manifest["payload"],
            language="javascript",
            method="findEpisodeServer",
            args=[episodes[0], "blender-cdn"],
        )
        assert server["server"] == "blender-cdn"
        assert len(server["videoSources"]) == 3
        assert server["videoSources"][0]["url"].startswith("https://download.blender.org/")
        assert len(server["videoSources"][0]["subtitles"]) == 2

    asyncio.run(run())
