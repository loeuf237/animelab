"""Lot 2 unit tests: Android GPU h264_mediacodec hardsub and libx264 fallback."""
import json
from pathlib import Path
import subprocess

import pytest

from animelab.media import tools as media_tools
from animelab.models.download_task import DownloadStatus
from animelab.services.media.execution import MediaInterrupted
from animelab.services.media.output_profiles import snapshot
from animelab.services.media.output_processor import _mediacodec_video_bitrate
import test_output_profiles_p6_p7 as reference

output_case = reference.output_case


def test_mediacodec_video_bitrate_scales_with_resolution():
    assert _mediacodec_video_bitrate(640, 480) == '1500k'
    assert _mediacodec_video_bitrate(1280, 720) == '2500k'
    assert _mediacodec_video_bitrate(1920, 1080) == '4500k'


def _make_simulated_bridge(font: Path, calls: list[list[str]], *, fail_hw: bool = False, cancel_on_hw_task=None):
    class SimulatedBridge:
        @staticmethod
        def probeHardsub(directory):
            return json.dumps(dict(
                available=True,
                renderVerified=True,
                fontPath=str(font),
                hardwareEncoderAvailable=True,
                hardwareEncoderName='c2.test.avc.encoder',
                hardwareEncoderCodec='h264_mediacodec',
            ))

        @staticmethod
        def execute(tool, arguments, timeout):
            raw_args = json.loads(arguments)
            args = [tool, *raw_args]
            calls.append(args)
            if '-c:v' in args and args[args.index('-c:v') + 1] == 'h264_mediacodec':
                if cancel_on_hw_task is not None:
                    cancel_on_hw_task.paused = True
                    return json.dumps(dict(returncode=1, stdout='', stderr='Hardware encode paused'))
                if fail_hw:
                    return json.dumps(dict(returncode=1, stdout='', stderr='Hardware MediaCodec error'))
                rewritten = []
                idx = 0
                while idx < len(args):
                    if args[idx] == '-c:v' and idx + 1 < len(args) and args[idx + 1] == 'h264_mediacodec':
                        rewritten += ['-c:v', 'libx264']
                        idx += 2
                    elif args[idx] == '-b:v' and idx + 1 < len(args):
                        idx += 2
                    else:
                        rewritten.append(args[idx])
                        idx += 1
                result = subprocess.run(rewritten, capture_output=True, text=True, timeout=timeout / 1000)
                return json.dumps(dict(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
            result = subprocess.run(args, capture_output=True, text=True, timeout=timeout / 1000)
            return json.dumps(dict(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))

        @staticmethod
        def executeManaged(tool, arguments, timeout, job):
            return SimulatedBridge.execute(tool, arguments, timeout)

        @staticmethod
        def pollManaged(job):
            return '{}'

        @staticmethod
        def cancelManaged(job):
            pass

        @staticmethod
        def releaseManaged(job):
            pass

    return SimulatedBridge()


@pytest.mark.asyncio
async def test_hardsub_uses_mediacodec_when_probed_and_enabled(output_case, monkeypatch):
    manager, task, files, _ = output_case
    font = Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    if not font.is_file():
        pytest.skip('Host font required for simulated JNI adapter')
    calls: list[list[str]] = []
    monkeypatch.setattr(media_tools, '_native_media', _make_simulated_bridge(font, calls))
    monkeypatch.setattr(media_tools, 'hardware_acceleration_enabled', lambda: True)
    task.outputProfileJson = snapshot({'mode': 'MP4_HARD', 'keepOriginals': True})
    await manager._finalize_task(task)
    assert task.status == DownloadStatus.COMPLETED, task.error

    encode_calls = [args for args in calls if '-vf' in args]
    assert len(encode_calls) == 1
    encode = encode_calls[0]
    assert encode[encode.index('-c:v') + 1] == 'h264_mediacodec'
    assert encode[encode.index('-b:v') + 1] == '1500k'
    assert '-crf' not in encode and '-preset' not in encode
    assert '-threads' in encode and '-filter_threads' in encode
    # verify_output runs once (plus 1 verification in _prepare)
    verify_calls = [args for args in calls if '-f' in args and args[args.index('-f') + 1] == 'null']
    assert len(verify_calls) == 1


@pytest.mark.asyncio
async def test_hardsub_falls_back_to_libx264_when_mediacodec_fails(output_case, monkeypatch):
    manager, task, files, _ = output_case
    font = Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    if not font.is_file():
        pytest.skip('Host font required for simulated JNI adapter')
    calls: list[list[str]] = []
    monkeypatch.setattr(media_tools, '_native_media', _make_simulated_bridge(font, calls, fail_hw=True))
    monkeypatch.setattr(media_tools, 'hardware_acceleration_enabled', lambda: True)
    task.outputProfileJson = snapshot({'mode': 'MP4_HARD', 'keepOriginals': True})
    await manager._finalize_task(task)
    assert task.status == DownloadStatus.COMPLETED, task.error

    encode_calls = [args for args in calls if '-vf' in args]
    assert len(encode_calls) == 2
    assert encode_calls[0][encode_calls[0].index('-c:v') + 1] == 'h264_mediacodec'
    assert encode_calls[1][encode_calls[1].index('-c:v') + 1] == 'libx264'
    assert '-crf' in encode_calls[1] and '-preset' in encode_calls[1]
    warnings = manager.media_pipeline.output_processor.state(task)['warnings']
    assert any('libx264' in w for w in warnings)


@pytest.mark.asyncio
async def test_hardsub_skips_mediacodec_when_preference_disabled(output_case, monkeypatch):
    manager, task, files, _ = output_case
    font = Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    if not font.is_file():
        pytest.skip('Host font required for simulated JNI adapter')
    calls: list[list[str]] = []
    monkeypatch.setattr(media_tools, '_native_media', _make_simulated_bridge(font, calls))
    monkeypatch.setattr(media_tools, 'hardware_acceleration_enabled', lambda: False)
    task.outputProfileJson = snapshot({'mode': 'MP4_HARD', 'keepOriginals': True})
    await manager._finalize_task(task)
    assert task.status == DownloadStatus.COMPLETED, task.error

    encode_calls = [args for args in calls if '-vf' in args]
    assert len(encode_calls) == 1
    assert encode_calls[0][encode_calls[0].index('-c:v') + 1] == 'libx264'


@pytest.mark.asyncio
async def test_hardsub_mediacodec_adds_even_scale_filter_for_odd_dimensions(output_case, monkeypatch):
    manager, task, files, _ = output_case
    font = Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    if not font.is_file():
        pytest.skip('Host font required for simulated JNI adapter')
    calls: list[list[str]] = []
    monkeypatch.setattr(media_tools, '_native_media', _make_simulated_bridge(font, calls))
    monkeypatch.setattr(media_tools, 'hardware_acceleration_enabled', lambda: True)

    processor = manager.media_pipeline.output_processor
    orig_probe = processor.probe

    def odd_probe(path):
        info = orig_probe(path)
        if Path(path).name in ('reference.mkv', 'master.mkv'):
            for s in info['streams']:
                if s.get('codec_type') == 'video':
                    s['width'] = 641
                    s['height'] = 361
        return info

    monkeypatch.setattr(processor, 'probe', odd_probe)
    task.outputProfileJson = snapshot({'mode': 'MP4_HARD', 'keepOriginals': True})
    await manager._finalize_task(task)
    assert task.status == DownloadStatus.COMPLETED, task.error
    encode = next(args for args in calls if '-vf' in args)
    assert encode[encode.index('-vf') + 1].startswith('scale=trunc(iw/2)*2:trunc(ih/2)*2,')


@pytest.mark.asyncio
async def test_hardsub_pause_during_mediacodec_raises_interrupted_without_fallback(output_case, monkeypatch):
    manager, task, files, _ = output_case
    font = Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    if not font.is_file():
        pytest.skip('Host font required for simulated JNI adapter')
    calls: list[list[str]] = []
    monkeypatch.setattr(media_tools, '_native_media', _make_simulated_bridge(font, calls, cancel_on_hw_task=task))
    monkeypatch.setattr(media_tools, 'hardware_acceleration_enabled', lambda: True)
    task.outputProfileJson = snapshot({'mode': 'MP4_HARD', 'keepOriginals': True})

    processor = manager.media_pipeline.output_processor
    with pytest.raises(MediaInterrupted):
        processor.process(task)

    encode_calls = [args for args in calls if '-vf' in args]
    assert len(encode_calls) == 1
    assert encode_calls[0][encode_calls[0].index('-c:v') + 1] == 'h264_mediacodec'


def test_desktop_hardware_encoder_probes_and_caches(monkeypatch):
    monkeypatch.setattr(media_tools, '_native_media', None)
    monkeypatch.setattr(media_tools, '_desktop_hw_encoder_cache', {})
    monkeypatch.setattr(media_tools, 'which', lambda name: '/usr/bin/ffmpeg' if name == 'ffmpeg' else None)
    monkeypatch.setattr(media_tools.sys, 'platform', 'linux')
    monkeypatch.setattr(media_tools, 'capabilities', lambda: {'encoders': ['libx264', 'h264_nvenc', 'h264_vaapi']})

    probe_calls: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        probe_calls.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, '', '')

    monkeypatch.setattr(media_tools, 'run', fake_run)
    assert media_tools.desktop_hardware_encoder() == 'h264_nvenc'
    assert media_tools.desktop_hardware_encoder() == 'h264_nvenc'
    assert len(probe_calls) == 1


def test_desktop_hardware_encoder_returns_none_when_native_or_probes_fail(monkeypatch):
    monkeypatch.setattr(media_tools, '_desktop_hw_encoder_cache', {})
    monkeypatch.setattr(media_tools, '_native_media', object())
    assert media_tools.desktop_hardware_encoder() is None

    monkeypatch.setattr(media_tools, '_native_media', None)
    monkeypatch.setattr(media_tools, 'which', lambda name: '/usr/bin/ffmpeg' if name == 'ffmpeg' else None)
    monkeypatch.setattr(media_tools.sys, 'platform', 'linux')
    monkeypatch.setattr(media_tools, 'capabilities', lambda: {'encoders': ['libx264', 'h264_nvenc']})
    monkeypatch.setattr(
        media_tools,
        'run',
        lambda cmd, **kwargs: subprocess.CompletedProcess(cmd, 1, '', 'No NVENC device'),
    )
    assert media_tools.desktop_hardware_encoder() is None


def test_desktop_hardware_encoder_vaapi_probe_requires_render_node(monkeypatch):
    monkeypatch.setattr(media_tools, '_native_media', None)
    monkeypatch.setattr(media_tools, '_desktop_hw_encoder_cache', {})
    monkeypatch.setattr(media_tools, 'which', lambda name: '/usr/bin/ffmpeg' if name == 'ffmpeg' else None)
    monkeypatch.setattr(media_tools.sys, 'platform', 'linux')
    monkeypatch.setattr(media_tools, 'capabilities', lambda: {'encoders': ['libx264', 'h264_vaapi']})
    monkeypatch.setattr(Path, 'exists', lambda self: str(self) == '/dev/dri/renderD128')

    probe_calls: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        probe_calls.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, '', '')

    monkeypatch.setattr(media_tools, 'run', fake_run)
    assert media_tools.desktop_hardware_encoder() == 'h264_vaapi'
    assert '-vaapi_device' in probe_calls[0]
    assert 'format=nv12,hwupload' in probe_calls[0]


def _patch_desktop_hw_run(monkeypatch, hw_encoder: str, calls: list[list[str]], *, fail_hw: bool = False):
    orig_run = media_tools.run

    def fake_run(args, **kwargs):
        cmd = [str(item) for item in args]
        calls.append(cmd)
        if '-c:v' in cmd and cmd[cmd.index('-c:v') + 1] == hw_encoder:
            if fail_hw:
                return subprocess.CompletedProcess(cmd, 1, '', f'{hw_encoder} device busy')
            rewritten = []
            idx = 0
            while idx < len(cmd):
                if cmd[idx] == '-c:v' and idx + 1 < len(cmd) and cmd[idx + 1] == hw_encoder:
                    rewritten += ['-c:v', 'libx264']
                    idx += 2
                elif cmd[idx] in ('-b:v', '-vaapi_device') and idx + 1 < len(cmd):
                    idx += 2
                elif cmd[idx] == '-vf' and idx + 1 < len(cmd):
                    vf = cmd[idx + 1].removesuffix(',format=nv12,hwupload')
                    rewritten += ['-vf', vf]
                    idx += 2
                else:
                    rewritten.append(cmd[idx])
                    idx += 1
            if '-pix_fmt' not in rewritten:
                rewritten += ['-pix_fmt', 'yuv420p']
            return orig_run(rewritten, **kwargs)
        return orig_run(args, **kwargs)

    monkeypatch.setattr(media_tools, 'run', fake_run)


@pytest.mark.asyncio
async def test_desktop_hardsub_uses_nvenc_and_falls_back_to_libx264(output_case, monkeypatch):
    manager, task, files, _ = output_case
    monkeypatch.setattr(media_tools, '_native_media', None)
    monkeypatch.setattr(media_tools, 'hardware_acceleration_enabled', lambda: True)
    monkeypatch.setattr(media_tools, 'desktop_hardware_encoder', lambda: 'h264_nvenc')
    calls: list[list[str]] = []
    _patch_desktop_hw_run(monkeypatch, 'h264_nvenc', calls, fail_hw=False)

    task.outputProfileJson = snapshot({'mode': 'MP4_HARD', 'keepOriginals': True})
    await manager._finalize_task(task)
    assert task.status == DownloadStatus.COMPLETED, task.error

    encode_calls = [cmd for cmd in calls if '-vf' in cmd]
    assert len(encode_calls) == 1
    assert encode_calls[0][encode_calls[0].index('-c:v') + 1] == 'h264_nvenc'
    assert '-pix_fmt' in encode_calls[0]


@pytest.mark.asyncio
async def test_desktop_hardsub_vaapi_uses_hwupload_without_yuv420p(output_case, monkeypatch):
    manager, task, files, _ = output_case
    monkeypatch.setattr(media_tools, '_native_media', None)
    monkeypatch.setattr(media_tools, 'hardware_acceleration_enabled', lambda: True)
    monkeypatch.setattr(media_tools, 'desktop_hardware_encoder', lambda: 'h264_vaapi')
    calls: list[list[str]] = []
    _patch_desktop_hw_run(monkeypatch, 'h264_vaapi', calls, fail_hw=False)

    task.outputProfileJson = snapshot({'mode': 'MP4_HARD', 'keepOriginals': True})
    await manager._finalize_task(task)
    assert task.status == DownloadStatus.COMPLETED, task.error

    encode_calls = [cmd for cmd in calls if '-vf' in cmd]
    assert len(encode_calls) == 1
    encode = encode_calls[0]
    assert encode[encode.index('-c:v') + 1] == 'h264_vaapi'
    assert '-vaapi_device' in encode and encode[encode.index('-vaapi_device') + 1] == '/dev/dri/renderD128'
    assert encode[encode.index('-vf') + 1].endswith(',format=nv12,hwupload')
    assert '-pix_fmt' not in encode


@pytest.mark.asyncio
async def test_desktop_hardsub_falls_back_to_libx264_when_gpu_fails(output_case, monkeypatch):
    manager, task, files, _ = output_case
    monkeypatch.setattr(media_tools, '_native_media', None)
    monkeypatch.setattr(media_tools, 'hardware_acceleration_enabled', lambda: True)
    monkeypatch.setattr(media_tools, 'desktop_hardware_encoder', lambda: 'h264_nvenc')
    calls: list[list[str]] = []
    _patch_desktop_hw_run(monkeypatch, 'h264_nvenc', calls, fail_hw=True)

    task.outputProfileJson = snapshot({'mode': 'MP4_HARD', 'keepOriginals': True})
    await manager._finalize_task(task)
    assert task.status == DownloadStatus.COMPLETED, task.error

    encode_calls = [cmd for cmd in calls if '-vf' in cmd]
    assert len(encode_calls) == 2
    assert encode_calls[0][encode_calls[0].index('-c:v') + 1] == 'h264_nvenc'
    assert encode_calls[1][encode_calls[1].index('-c:v') + 1] == 'libx264'
    warnings = manager.media_pipeline.output_processor.state(task)['warnings']
    assert any('libx264' in w for w in warnings)


@pytest.mark.asyncio
async def test_desktop_hardsub_skips_gpu_when_preference_disabled(output_case, monkeypatch):
    manager, task, files, _ = output_case
    monkeypatch.setattr(media_tools, '_native_media', None)
    monkeypatch.setattr(media_tools, 'hardware_acceleration_enabled', lambda: False)
    probed = False

    def fail_if_called():
        nonlocal probed
        probed = True
        return 'h264_nvenc'

    monkeypatch.setattr(media_tools, 'desktop_hardware_encoder', fail_if_called)
    task.outputProfileJson = snapshot({'mode': 'MP4_HARD', 'keepOriginals': True})
    await manager._finalize_task(task)
    assert task.status == DownloadStatus.COMPLETED, task.error
    assert probed is False
