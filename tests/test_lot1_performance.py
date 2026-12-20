"""Lot 1 unit tests: streaming segment commit, single-pass ensure_master, and CPU budget."""
import hashlib
import json
from pathlib import Path

import pytest

from animelab.media import tools as media_tools
from animelab.models.download_task import DownloadTask
from animelab.services.downloads import resume as download_resume
from animelab.services.media import output_processor as op_mod
from animelab.services.downloads.manager import DownloadManagerService
from animelab.services.library.service import library_service


def test_commit_segment_uses_streaming_digest_without_reread_or_fsync(tmp_path, monkeypatch):
    staging = tmp_path / "seg_00001.tmp"
    dest = tmp_path / "seg_00001.ts"
    payload = b"ts-packet-data" * 100
    staging.write_bytes(payload)
    digest_info = {"size": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}

    fsyncs = []
    monkeypatch.setattr(download_resume.os, "fsync", lambda fd: fsyncs.append(fd))
    monkeypatch.setattr(
        download_resume,
        "segment_digest",
        lambda path: pytest.fail("commit_segment must not re-read disk when digest_info is given"),
    )

    download_resume.commit_segment(staging, dest, digest_info=digest_info)
    assert fsyncs == []
    assert not staging.exists()
    assert json.loads(dest.with_suffix(".json").read_text(encoding="utf-8")) == digest_info

    # Real segment_digest must still agree with the persisted metadata.
    monkeypatch.undo()
    assert download_resume.valid_cached_segment(dest) is True

    # Opt-in sync=True still calls fsync when requested.
    staging2 = tmp_path / "seg_00002.tmp"
    dest2 = tmp_path / "seg_00002.ts"
    staging2.write_bytes(payload)
    fsyncs.clear()
    monkeypatch.setattr(download_resume.os, "fsync", lambda fd: fsyncs.append(fd))
    download_resume.commit_segment(staging2, dest2, digest_info=digest_info, sync=True)
    assert len(fsyncs) == 1


def test_ensure_master_computes_hash_in_single_pass_and_isolates_source(tmp_path, monkeypatch):
    manager = DownloadManagerService()
    manager.download_dir = str(tmp_path)
    processor = manager.media_pipeline.output_processor

    source = tmp_path / "episode.mkv"
    original_bytes = b"\x1a\x45\xdf\xa3" + b"video-frame-" * 500
    source.write_bytes(original_bytes)

    task = DownloadTask(animeName="Show", episodeNumber=1, fileName="episode.mkv", savePath=str(source))
    monkeypatch.setattr(library_service, "save_task", lambda t: None)
    monkeypatch.setattr(
        processor,
        "probe",
        lambda p: {"streams": [{"codec_type": "video"}], "format": {"duration": "120.5"}},
    )
    monkeypatch.setattr(
        op_mod,
        "digest",
        lambda path, t=None: pytest.fail("ensure_master must compute masterHash in the copy pass without re-reading master"),
    )

    master = processor.ensure_master(task)
    expected_hash = hashlib.sha256(original_bytes).hexdigest()
    state = processor.state(task)
    assert state["masterHash"] == expected_hash
    assert state["masterSize"] == len(original_bytes)
    assert task.videoDuration == 120.5

    # Inode isolation: mutating source in-place later must not alter master bytes.
    source.write_bytes(b"replaced-by-user")
    assert master.read_bytes() == original_bytes


def test_media_execution_applies_os_priority_budget(monkeypatch):
    from animelab.services.media import execution as media_execution
    calls = []
    monkeypatch.setattr(media_tools, "media_thread_budget", lambda: (3, 1, 10))

    class DummyBridge:
        @staticmethod
        def setWorkerPriority(priority):
            calls.append(("native", priority))

        @staticmethod
        def executeManaged(tool, arguments, timeout, job):
            return json.dumps({"returncode": 0, "stdout": "", "stderr": ""})

        @staticmethod
        def pollManaged(job):
            return "{}"

        @staticmethod
        def cancelManaged(job):
            pass

        @staticmethod
        def releaseManaged(job):
            pass

    media_execution.run_native(
        DummyBridge(),
        ["ffprobe", "-version"],
        timeout=5,
        cancel=lambda: False,
        emit=lambda ev: None,
    )
    assert calls == [("native", 10)]
