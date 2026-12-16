"""Small platform boundary for FFmpeg/FFprobe and AES-CBC.

Android executes FFmpeg through JNI, never an executable extracted into writable
app storage. Desktop retains subprocesses and cryptography.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

DEFAULT_CPU_ALLOCATION_PERCENT = 80
MIN_CPU_ALLOCATION_PERCENT = 40
MAX_CPU_ALLOCATION_PERCENT = 100

_native_media = None
_native_aes = None
_desktop_hw_encoder_cache: dict[str, str | None] = {}


def cpu_allocation_percent() -> int:
    try:
        from animelab.services.app import preferences as app_preferences
        value = app_preferences.load().get('cpuAllocationPercent', DEFAULT_CPU_ALLOCATION_PERCENT)
        return max(MIN_CPU_ALLOCATION_PERCENT, min(MAX_CPU_ALLOCATION_PERCENT, int(value)))
    except Exception:
        return DEFAULT_CPU_ALLOCATION_PERCENT


def hardware_acceleration_enabled() -> bool:
    try:
        from animelab.services.app import preferences as app_preferences
        return bool(app_preferences.load().get('hardwareAcceleration', True))
    except Exception:
        return True


def media_thread_budget(percent: int | None = None, *, cores: int | None = None) -> tuple[int, int, int]:
    raw_pct = cpu_allocation_percent() if percent is None else percent
    pct = max(MIN_CPU_ALLOCATION_PERCENT, min(MAX_CPU_ALLOCATION_PERCENT, int(raw_pct)))
    cpu_cores = max(1, int((os.cpu_count() or 1) if cores is None else cores))
    threads = max(1, min(cpu_cores, int(cpu_cores * pct / 100.0 + 0.5)))
    filter_threads = 1 if threads <= 2 else min(2, threads // 2)
    nice = 0 if pct >= 95 else (10 if pct >= 70 else 16)
    return threads, filter_threads, nice


def sync_native_worker_priority(percent: int | None = None) -> int:
    _, _, nice = media_thread_budget(percent)
    if _native_media is not None and hasattr(_native_media, 'setWorkerPriority'):
        try:
            _native_media.setWorkerPriority(int(nice))
        except Exception:
            pass
    return nice


def configure_android(media, aes):
    global _native_media, _native_aes
    _native_media, _native_aes = media, aes
    sync_native_worker_priority()


def is_native():
    return _native_media is not None


def native_hardsub_status():
    """Only a successful JNI render probe can enable Android hardsub."""
    unavailable = dict(
        available=False,
        reason='Le hardsub Android reste à valider : pont JNI ou libass/libx264 indisponible',
        hardwareEncoderAvailable=False,
        hardwareEncoderName='',
        hardwareEncoderCodec='',
    )
    if not is_native() or not hasattr(_native_media, 'probeHardsub'):
        return unavailable
    import tempfile
    try:
        with tempfile.TemporaryDirectory(prefix='animelab-p14-') as directory:
            status = json.loads(str(_native_media.probeHardsub(directory)))
        if status.get('available') is True and status.get('renderVerified') is True:
            font = Path(status.get('fontPath', ''))
            if font.is_file() and font.is_absolute():
                hw_available = (
                    status.get('hardwareEncoderAvailable') is True
                    and status.get('hardwareEncoderCodec') == 'h264_mediacodec'
                )
                return dict(
                    available=True,
                    reason='',
                    fontPath=str(font),
                    hardwareEncoderAvailable=hw_available,
                    hardwareEncoderName=str(status.get('hardwareEncoderName') or '') if hw_available else '',
                    hardwareEncoderCodec='h264_mediacodec' if hw_available else '',
                )
        return dict(
            available=False,
            reason='Le hardsub Android reste à valider : essai JNI de rendu non réussi',
            hardwareEncoderAvailable=False,
            hardwareEncoderName='',
            hardwareEncoderCodec='',
        )
    except (OSError, ValueError, RuntimeError, TypeError):
        return unavailable


def which(name):
    if name not in ("ffmpeg", "ffprobe"):
        raise ValueError("Unsupported media tool")
    return name if is_native() else shutil.which(name)


def run(args, *, capture_output=True, text=True, timeout=30, check=False, cwd=None, cancel=None, on_event=None):
    if cancel is not None or on_event is not None:
        from animelab.services.media.execution import run_process, run_native
        kwargs = dict(timeout=timeout, cancel=cancel or (lambda: False),
                      emit=on_event or (lambda event: None), text=text, check=check, cwd=cwd)
        return run_native(_native_media, args, **kwargs) if is_native() else run_process(args, **kwargs)
    if not is_native():
        kwargs = dict(capture_output=capture_output, text=text, timeout=timeout, check=check)
        if cwd is not None:
            kwargs["cwd"] = cwd
        return subprocess.run(args, **kwargs)
    tool = Path(str(args[0])).name
    if tool not in ("ffmpeg", "ffprobe") or cwd is not None:
        raise ValueError("Android media commands require absolute input/output paths")
    payload = json.loads(str(_native_media.execute(tool, json.dumps(list(args[1:])), int(timeout * 1000))))
    if payload.get("timedOut"):
        raise subprocess.TimeoutExpired(args, timeout, output=payload.get("stdout"), stderr=payload.get("stderr"))
    result = subprocess.CompletedProcess(args, payload["returncode"], payload.get("stdout", ""), payload.get("stderr", ""))
    if check:
        result.check_returncode()
    return result


def capabilities():
    """Probe actual tools, not package names or assumed platform features."""
    result = {'native': is_native(), 'ffmpeg': bool(which('ffmpeg')), 'ffprobe': bool(which('ffprobe')),
              'filters': [], 'encoders': [], 'error': None}
    if not result['ffmpeg']:
        return result
    import re
    try:
        for key, flag in (('filters', '-filters'), ('encoders', '-encoders')):
            response = run([which('ffmpeg'), '-hide_banner', flag], timeout=15, check=True)
            result[key] = sorted(set(re.findall(r'^\s*[A-Z.]{2,6}\s+([a-zA-Z0-9_]+)\s', response.stdout, re.M)))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        result['error'] = 'Impossible de détecter les capacités des outils média'
    return result


def desktop_hardware_encoder() -> str | None:
    """Probe and cache a working desktop GPU H.264 encoder for FFmpeg."""
    if is_native():
        return None
    ffmpeg = which('ffmpeg')
    if not ffmpeg:
        return None
    if ffmpeg in _desktop_hw_encoder_cache:
        return _desktop_hw_encoder_cache[ffmpeg]
    if sys.platform == 'darwin':
        candidates: tuple[str, ...] = ('h264_videotoolbox',)
    elif sys.platform == 'win32':
        candidates = ('h264_nvenc', 'h264_qsv', 'h264_amf')
    else:
        candidates = ('h264_nvenc', 'h264_vaapi', 'h264_qsv')
    available = set(capabilities().get('encoders') or ())
    for candidate in candidates:
        if candidate not in available:
            continue
        if candidate == 'h264_vaapi':
            if not Path('/dev/dri/renderD128').exists():
                continue
            cmd = [
                ffmpeg, '-hide_banner', '-v', 'error',
                '-vaapi_device', '/dev/dri/renderD128',
                '-f', 'lavfi', '-i', 'color=c=black:s=320x192:d=0.2',
                '-vf', 'format=nv12,hwupload',
                '-c:v', 'h264_vaapi', '-b:v', '1500k',
                '-f', 'null', '-',
            ]
        else:
            cmd = [
                ffmpeg, '-hide_banner', '-v', 'error',
                '-f', 'lavfi', '-i', 'color=c=black:s=320x192:d=0.2',
                '-pix_fmt', 'yuv420p',
                '-c:v', candidate, '-b:v', '1500k',
                '-f', 'null', '-',
            ]
        try:
            probe = run(cmd, timeout=5, check=False)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            continue
        if probe.returncode == 0:
            _desktop_hw_encoder_cache[ffmpeg] = candidate
            return candidate
    _desktop_hw_encoder_cache[ffmpeg] = None
    return None


def decrypt_aes_cbc(data, key, iv, *, unpad=False):
    if len(key) != 16 or len(iv) != 16 or not data or len(data) % 16:
        raise ValueError("Invalid AES-128-CBC key, IV or ciphertext length")
    if _native_aes is not None:
        if hasattr(_native_aes, 'decryptBytes'):
            result = _native_aes.decryptBytes(data, key, iv, bool(unpad))
            if isinstance(result, (bytes, bytearray, memoryview)):
                return bytes(result)
            try:
                return bytes(result)
            except ValueError:
                return bytes(value & 0xFF for value in result)
        import base64
        result = _native_aes.decrypt(base64.b64encode(data).decode(), base64.b64encode(key).decode(),
                                     base64.b64encode(iv).decode(), bool(unpad))
        return base64.b64decode(str(result), validate=True)
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    plaintext = decryptor.update(data) + decryptor.finalize()
    if unpad:
        from cryptography.hazmat.primitives.padding import PKCS7
        decoder = PKCS7(128).unpadder()
        plaintext = decoder.update(plaintext) + decoder.finalize()
    return plaintext
