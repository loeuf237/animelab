"""Lot 2 unit tests: Android GPU h264_mediacodec hardsub and libx264 fallback."""
import json
from pathlib import Path
import subprocess

import pytest

from animelab import media_tools
from animelab.models.download_task import DownloadStatus
from animelab.services.media_execution import MediaInterrupted
from animelab.services.output_profiles import snapshot
from animelab.services.output_processor import _mediacodec_video_bitrate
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
