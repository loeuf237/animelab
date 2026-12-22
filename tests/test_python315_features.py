"""Regression tests for Python 3.15 stdlib & language features adopted in Phase 3."""
from compression import zstd
import io
import json
import sys
from types import SimpleNamespace
import zipfile

from fastapi.testclient import TestClient
import pytest

from animelab.core.diagnostics import telemetry
from animelab.core.progressive import ROUTE_GROUP_SPECS
from animelab.errors.taxonomy import ACTIONS, CATEGORY_I18N_KEYS, CODE_I18N_KEYS
from animelab.i18n.locale import LOCALE_METADATA
from animelab.services.extensions.backup import export_backup, restore_backup
from animelab.services.extensions.service import ExtensionService
from animelab.services.media.hls import _QUALITY_ALIASES
from animelab.services.network.clients import SourceStreamResponse, _STREAM_END
from animelab.services.subtitles.imports import unpack
from animelab.services.subtitles.provider import ProviderError
from animelab.services.subtitles.service import _ISO_639_2_LANGS


SAMPLE_SRT = (
    "1\n"
    "00:00:01,000 --> 00:00:03,500\n"
    "Épisode 1 — Prêt ? 準備はいいか？\n"
)


def test_diagnostics_export_supports_zstd_and_preserves_json():
    from run import app

    for idx in range(50):
        telemetry.event("phase_started", taskId=f"zst-task-{idx}", phase="transfer", status="DOWNLOADING")

    client = TestClient(app)
    r_json = client.get("/api/diagnostics/export")
    assert r_json.status_code == 200
    assert r_json.headers["content-type"].startswith("application/json")
    json_payload = r_json.json()
    assert json_payload["schemaVersion"] == 1

    r_zst = client.get("/api/diagnostics/export?format=zst")
    assert r_zst.status_code == 200
    assert r_zst.headers["content-type"] == "application/zstd"
    assert "animelab-diagnostics.json.zst" in r_zst.headers["content-disposition"]
    decompressed = json.loads(zstd.decompress(r_zst.content).decode("utf-8"))
    assert decompressed["schemaVersion"] == 1
    assert len(decompressed["events"]) >= 50
    assert len(r_zst.content) < len(r_json.content)


def test_subtitle_import_supports_zstd_and_zip_zstandard_and_rejects_corrupt():
    compressed = zstd.compress(SAMPLE_SRT.encode("utf-8"), level=3)
    entries = unpack(compressed, "S01E01.srt.zst")
    assert len(entries) == 1
    assert entries[0]["name"] == "S01E01.srt"
    assert entries[0]["format"] == "srt"
    assert entries[0]["cues"] == 1

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_ZSTANDARD) as zf:
        zf.writestr("S01E02.srt", SAMPLE_SRT)
    zip_entries = unpack(buf.getvalue(), "subs.zip")
    assert len(zip_entries) == 1
    assert zip_entries[0]["name"] == "S01E02.srt"

    with pytest.raises(ProviderError, match="Zstandard"):
        unpack(b"not-a-valid-zstd-frame", "broken.srt.zst")


def test_extension_backup_supports_zstd_roundtrip(tmp_path):
    svc = ExtensionService(db_path=str(tmp_path / "ext_zstd.sqlite3"))
    with svc._get_conn() as conn:
        conn.execute(
            "INSERT INTO extension_repos(url, name, is_active) VALUES (?, ?, 1)",
            ("https://example.invalid/repo/index.min.json", "Demo Repo"),
        )
    deflate_blob = export_backup(svc, compression="deflate")
    zstd_blob = export_backup(svc, compression="zstd")

    with zipfile.ZipFile(io.BytesIO(zstd_blob)) as zf:
        assert zf.getinfo("extensions.json").compress_type == zipfile.ZIP_ZSTANDARD

    target_svc = ExtensionService(db_path=str(tmp_path / "ext_restore.sqlite3"))
    restored = restore_backup(target_svc, zstd_blob)
    assert restored["success"] is True
    assert restored["repositories"] == 1
    assert len(deflate_blob) > 0

    with pytest.raises(ValueError, match="compression"):
        export_backup(svc, compression="invalid")


def test_immutable_frozendict_registries_reject_mutation():
    registries = (
        ROUTE_GROUP_SPECS,
        ACTIONS,
        CATEGORY_I18N_KEYS,
        CODE_I18N_KEYS,
        LOCALE_METADATA,
        _QUALITY_ALIASES,
        _ISO_639_2_LANGS,
    )
    for reg in registries:
        assert isinstance(reg, frozendict)
        with pytest.raises(TypeError):
            reg["__mutated__"] = "nope"  # type: ignore[index]


@pytest.mark.asyncio
async def test_stream_end_uses_pep661_sentinel():
    assert isinstance(_STREAM_END, sentinel)
    assert "_STREAM_END" in repr(_STREAM_END)

    chunks = [b"hello ", b"world"]
    ctx = SimpleNamespace(raw=SimpleNamespace(iter_content=lambda: iter(chunks)), close=lambda: None)
    resp = SimpleNamespace(status_code=200, headers={}, url=SimpleNamespace(host="example.invalid"), request=None)
    stream = SourceStreamResponse(ctx, resp)
    collected = [chunk async for chunk in stream.aiter_bytes(chunk_size=4)]
    assert b"".join(collected) == b"hello world"


def test_pep686_default_utf8_encoding(tmp_path):
    assert sys.flags.utf8_mode == 1
    target = tmp_path / "sub_fr_jp.srt"
    with open(target, "w") as handle:
        handle.write(SAMPLE_SRT)
    with open(target, "r") as handle:
        assert handle.read() == SAMPLE_SRT
