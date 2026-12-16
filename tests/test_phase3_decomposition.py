"""Unit & regression tests for Phase 3 god-module decompositions."""
from __future__ import annotations

from types import SimpleNamespace

from animelab.models.download_task import DownloadStatus, DownloadTask
from animelab.services.downloads import resolver as dl_resolver, storage as dl_storage
from animelab.services.downloads.events import DownloadEventBus
from animelab.services.downloads.manager import (
    DownloadManagerService,
    ResolvedVideoInfo as ManagerResolvedVideoInfo,
)
from animelab.services.extensions import android_ops as ext_android_ops, compiler as ext_compiler
from animelab.services.extensions.service import ExtensionService
from animelab.services.network import challenges as net_challenges, clients as net_clients
from animelab.services.network.http import (
    AsyncSourceClient,
    SourceClient,
    SourceStream,
    SourceStreamResponse,
    _looks_like_html_bytes,
    network_error_kind,
    response_headers,
    retry_delay,
)


def test_network_http_decompositions_and_identity() -> None:
    assert SourceClient is net_clients.SourceClient
    assert AsyncSourceClient is net_clients.AsyncSourceClient
    assert SourceStream is net_clients.SourceStream
    assert SourceStreamResponse is net_clients.SourceStreamResponse
    assert _looks_like_html_bytes is net_challenges._looks_like_html_bytes
    assert network_error_kind is net_challenges.network_error_kind
    assert response_headers is net_challenges.response_headers
    assert retry_delay is net_challenges.retry_delay

    assert net_challenges._looks_like_html_bytes(b"<!DOCTYPE html><html></html>") is True
    assert net_challenges._looks_like_html_bytes(b"\x00\x01\x02\x03") is False


def test_download_event_bus_subscribe_broadcast_and_unsubscribe() -> None:
    bus = DownloadEventBus()
    t1 = DownloadTask(id="t1", animeName="Anime A", fileName="ep1.mp4", status=DownloadStatus.DOWNLOADING)
    q = bus.subscribe([t1])
    assert q in bus.subscribers
    initial = q.get_nowait()
    assert initial["id"] == "t1"

    t1.progress = 55.0
    bus.broadcast(t1)
    updated = q.get_nowait()
    assert updated["progress"] == 55.0

    bus.unsubscribe(q)
    assert q not in bus.subscribers


def test_download_manager_delegates_storage_and_resolver() -> None:
    mgr = DownloadManagerService()
    assert mgr.sse_subscribers is mgr._event_bus.subscribers
    assert ManagerResolvedVideoInfo is dl_resolver.ResolvedVideoInfo

    assert mgr.sanitize_file_name("Test: Ep/1?") == dl_storage.sanitize_file_name("Test: Ep/1?")
    assert mgr._versioned_filename("Episode 1.mp4", "VF") == "Episode 1 [VF].mp4"
    assert mgr._needs_scraping_resolution("https://french-manga.net/x.html") is True
    assert mgr._needs_scraping_resolution("https://cdn.example/video.m3u8") is False


def test_extension_service_delegates_compiler_and_android_ops(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("animelab.services.extensions.service.APKS_DIR", tmp_path)
    cache_path = ExtensionService._apk_cache_path({"pkg": "eu.kanade.test", "version": "1.0", "apk_url": "https://a/b.apk"})
    assert cache_path.parent == tmp_path
    assert ExtensionService._is_empty_recipe({}) is True
    assert ExtensionService._is_empty_recipe({"popular_selector": ".item"}) is False
    assert ext_compiler.is_empty_recipe({"runtime": {"search": {"url": "/search"}}}) is False

    (tmp_path / "abc123.apk").write_bytes(b"apk")
    count, total = ext_android_ops.staged_apk_storage_summary(tmp_path, set())
    assert count == 1 and total == 3
    count_excl, _ = ext_android_ops.staged_apk_storage_summary(tmp_path, {"abc123"})
    assert count_excl == 0

    svc = SimpleNamespace(_apks_dir=lambda: tmp_path, _active_staged_hashes=ext_android_ops.active_staged_hashes)
    assert svc._apks_dir() == tmp_path
