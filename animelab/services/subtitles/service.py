"""Shared subtitle representation used by extractors and downloads."""
import html
import json
import re
from collections.abc import Callable
from urllib.parse import urljoin
from typing import Any


def normalize_subtitles(value: object, base_url: str = "") -> list[dict[str, Any]]:
    if isinstance(value, str):
        value = json.loads(value or "[]")
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("Les sous-titres doivent être une liste")
    tracks = []
    seen = set()
    for item in value:
        if not isinstance(item, dict):
            raise ValueError("Piste de sous-titres invalide")
        url = item.get("url") or item.get("src") or item.get("file")
        if not isinstance(url, str) or not url.strip():
            raise ValueError("URL de sous-titres manquante")
        url = urljoin(base_url, html.unescape(url.strip().replace("\\/", "/")))
        identity = (url, item.get('lang') or item.get('srclang') or item.get('language') or 'und',
                    item.get('label') or 'Sous-titres', item.get('role'),
                    bool(item.get('forced')), bool(item.get('automatic')))
        if identity in seen:
            continue
        seen.add(identity)
        track = dict(item)
        track.update(url=url, label=item.get("label") or "Sous-titres",
                     lang=item.get("lang") or item.get("srclang") or item.get('language') or "und")
        if base_url:
            track.setdefault("referer", base_url)
        tracks.append(track)
    return tracks


_ISO_639_2_LANGS: frozendict[str, str] = frozendict({
    "fr": "fra", "fre": "fra",
    "en": "eng",
    "ja": "jpn",
    "de": "deu", "ger": "deu",
    "es": "spa",
    "it": "ita",
    "pt": "por",
    "ar": "ara",
    "ru": "rus",
    "zh": "zho", "chi": "zho",
    "ko": "kor",
    "nl": "nld", "dut": "nld",
    "cs": "ces", "cze": "ces",
    "el": "ell", "gre": "ell",
    "ro": "ron", "rum": "ron",
    "sk": "slk", "slo": "slk",
    "fa": "fas", "per": "fas",
})
_SRT_TIMING_RE = re.compile(r"\d{1,2}:\d{2}:\d{2}[,.]\d{3}\s*-->\s*\d{1,2}:\d{2}:\d{2}[,.]\d{3}")
_SRT_TO_VTT_RE = re.compile(
    r"(?m)^(\d{1,3}:\d{2}:\d{2}),(\d{3})(\s*-->\s*)(\d{1,3}:\d{2}:\d{2}),(\d{3})"
)


def subtitle_language(lang: str | None) -> str:
    primary = (lang or "und").lower().replace("_", "-").split("-")[0]
    return _ISO_639_2_LANGS.get(primary, primary if len(primary) == 3 else "und")


def _subtitle_extension_text(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("WEBVTT"):
        return ".vtt"
    if _SRT_TIMING_RE.search(stripped):
        return ".srt"
    if "[Events]" in stripped and "Dialogue:" in stripped:
        return ".ass"
    raise ValueError("Contenu de sous-titres invalide (VTT, SRT ou ASS attendu)")


def subtitle_extension(content: bytes) -> str:
    return _subtitle_extension_text(content.decode("utf-8-sig", errors="replace"))


def to_webvtt(text: str, *, format_hint: str = '') -> str:
    """VTT/SRT for the browser track element; ASS needs a renderer, not stripping."""
    text = text.lstrip('\ufeff').replace('\r\n', '\n')
    extension = _subtitle_extension_text(text)
    if extension == '.vtt':
        return text
    if extension != '.srt':
        raise ValueError('Les sous-titres ASS nécessitent un lecteur avec rendu ASS.')
    text = _SRT_TO_VTT_RE.sub(r'\1.\2\3\4.\5', text)
    return 'WEBVTT\n\n' + text


def is_hls_playlist(content: bytes | str) -> bool:
    head = content[:16]
    if isinstance(head, bytes):
        head = head.decode("utf-8", errors="ignore")
    return head.lstrip("\ufeff \r\n\t").startswith("#EXTM3U")


def hls_playlist_segments(playlist_text: str, base_url: str) -> list[str]:
    return [urljoin(base_url, line.strip()) for line in playlist_text.splitlines()
            if line.strip() and not line.startswith("#")]


_TIMESTAMP_MAP_RE = re.compile(r"X-TIMESTAMP-MAP\s*=\s*(.+)", re.IGNORECASE)
_MPEGTS_RE = re.compile(r"MPEGTS\s*:\s*(\d+)", re.IGNORECASE)
_LOCAL_RE = re.compile(r"LOCAL\s*:\s*(\d{1,3}:\d{2}(?::\d{2})?[.,]\d{3})", re.IGNORECASE)
_VTT_CUE_TIMING_RE = re.compile(
    r"^(\d{1,3}:\d{2}(?::\d{2})?[.,]\d{3})\s+-->\s+(\d{1,3}:\d{2}(?::\d{2})?[.,]\d{3})"
)
_MPEGTS_WRAP_TICKS = 1 << 33


def _parse_timestamp_map_offset(header_text: str) -> float | None:
    """Return (MPEGTS / 90000 - LOCAL) in seconds if X-TIMESTAMP-MAP is present."""
    from animelab.services.subtitles.timing import seconds as _ts_seconds

    match = _TIMESTAMP_MAP_RE.search(header_text)
    if not match:
        return None
    mapping = match.group(1)
    mpegts_m = _MPEGTS_RE.search(mapping)
    local_m = _LOCAL_RE.search(mapping)
    if not (mpegts_m and local_m):
        return None
    mpegts_ticks = int(mpegts_m.group(1)) % _MPEGTS_WRAP_TICKS
    return (mpegts_ticks / 90000.0) - _ts_seconds(local_m.group(1))


def _canonical_vtt_cue(block: str) -> tuple[float, float, str] | None:
    """Extract (start_sec, end_sec, normalized_cue) stripping optional cue identifiers."""
    from animelab.services.subtitles.timing import seconds as _ts_seconds

    lines = block.split("\n")
    timing_idx = -1
    timing_match = None
    for idx, line in enumerate(lines):
        m = _VTT_CUE_TIMING_RE.match(line.strip())
        if m:
            timing_idx = idx
            timing_match = m
            break
    if timing_idx < 0 or timing_match is None:
        return None
    # Drop cue identifier line(s) before timing so segment-local IDs (1, 2, 3...)
    # never cause boundary-repeated cues to duplicate or mismatch.
    cue_lines = lines[timing_idx:]
    cue_body = "\n".join(cue_lines).strip("\n")
    return _ts_seconds(timing_match.group(1)), _ts_seconds(timing_match.group(2)), cue_body


def merge_webvtt_segments(texts: list[str]) -> str:
    """Join HLS WebVTT segments into one monotonic, deduplicated WebVTT file.

    Handles both absolute-timestamp segments (e.g. Lulustream) and relative
    segments whose ``X-TIMESTAMP-MAP`` advances per segment (RFC 8216 §3.5).
    """
    from animelab.services.subtitles.timing import shift as _shift_subtitles

    entries: list[tuple[float, float, int, str]] = []
    seen: set[str] = set()
    base_ts_offset: float | None = None
    order = 0

    for raw in texts:
        text = raw.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
        seg_offset = _parse_timestamp_map_offset(text)
        delta = 0.0
        if seg_offset is not None:
            if base_ts_offset is None:
                base_ts_offset = seg_offset
            else:
                delta = seg_offset - base_ts_offset
                wrap_sec = _MPEGTS_WRAP_TICKS / 90000.0
                if delta < -(wrap_sec / 2.0):
                    delta += wrap_sec
                elif delta > (wrap_sec / 2.0):
                    delta -= wrap_sec

        if abs(delta) > 0.001:
            text = _shift_subtitles(text.encode("utf-8"), delta, ".vtt").decode("utf-8")

        for block in re.split(r"\n{2,}", text):
            block = block.strip("\n")
            if not block or block.startswith(("WEBVTT", "X-TIMESTAMP-MAP", "NOTE")):
                continue
            parsed = _canonical_vtt_cue(block)
            if parsed is None:
                continue
            start_s, end_s, cue_body = parsed
            if cue_body not in seen:  # cues spanning a segment boundary are repeated
                seen.add(cue_body)
                entries.append((start_s, end_s, order, cue_body))
                order += 1

    entries.sort(key=lambda item: (item[0], item[1], item[2]))
    blocks = [item[3] for item in entries]
    return "WEBVTT\n\n" + "\n\n".join(blocks) + ("\n" if blocks else "")


async def fetch_hls_webvtt(client: Any, playlist_text: str, playlist_url: str, *,
                           headers: dict[str, str] | None = None, concurrency: int = 2,
                           max_segments: int = 2000, retries: int = 3,
                           cancel_check: Callable[[], bool] | None = None) -> str:
    """Download every segment of an HLS WebVTT playlist and merge them."""
    import asyncio
    urls = hls_playlist_segments(playlist_text, playlist_url)
    if not urls:
        raise ValueError("Playlist de sous-titres HLS vide")
    if len(urls) > max_segments:
        raise ValueError("Playlist de sous-titres HLS trop volumineuse")
    gate = asyncio.Semaphore(max(1, concurrency))
    attempts = max(1, retries)

    async def one(url: str) -> str:
        async with gate:
            for attempt in range(attempts):
                if cancel_check and cancel_check():
                    return ""
                try:
                    resp = await client.get(url, headers=headers or {})
                    if getattr(resp, "status_code", 200) in (408, 429, 500, 502, 503, 504) and attempt < attempts - 1:
                        await asyncio.sleep(0.3 * (attempt + 1))
                        continue
                    resp.raise_for_status()
                    return str(resp.text)
                except Exception as exc:
                    status = getattr(getattr(exc, "response", None), "status_code", None)
                    transient_http = status in (408, 429, 500, 502, 503, 504)
                    # Retry network/timeout errors and transient HTTP statuses (e.g. 503 on Lulustream CDN).
                    if attempt >= attempts - 1 or (status is not None and not transient_http):
                        raise
                    await asyncio.sleep(0.3 * (attempt + 1))
            return ""

    texts = list(await asyncio.gather(*(one(u) for u in urls)))
    if cancel_check and cancel_check():
        return ""
    return merge_webvtt_segments(texts)
