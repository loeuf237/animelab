"""Shared subtitle representation used by extractors and downloads."""
import html
import json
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


def subtitle_language(lang: str | None) -> str:
    primary = (lang or "und").lower().replace("_", "-").split("-")[0]
    return {"fr": "fra", "en": "eng", "ja": "jpn", "de": "deu",
            "es": "spa", "it": "ita", "pt": "por", "ar": "ara",
            "ru": "rus", "zh": "zho", "ko": "kor"}.get(primary, primary if len(primary) == 3 else "und")


def subtitle_extension(content: bytes) -> str:
    text = content.decode("utf-8-sig", errors="replace").strip()
    if text.startswith("WEBVTT"):
        return ".vtt"
    import re
    if re.search(r"\d{1,2}:\d{2}:\d{2}[,.]\d{3}\s*-->\s*\d{1,2}:\d{2}:\d{2}[,.]\d{3}", text):
        return ".srt"
    if "[Events]" in text and "Dialogue:" in text:
        return ".ass"
    raise ValueError("Contenu de sous-titres invalide (VTT, SRT ou ASS attendu)")


def to_webvtt(text: str, *, format_hint: str = '') -> str:
    """VTT/SRT for the browser track element; ASS needs a renderer, not stripping."""
    import re
    text = text.lstrip('\ufeff').replace('\r\n', '\n')
    extension = subtitle_extension(text.encode())
    if extension == '.vtt':
        return text
    if extension != '.srt':
        raise ValueError('Les sous-titres ASS nécessitent un lecteur avec rendu ASS.')
    text = re.sub(r'(?m)^(\d{1,3}:\d{2}:\d{2}),(\d{3})(\s*-->\s*)(\d{1,3}:\d{2}:\d{2}),(\d{3})',
                  r'\1.\2\3\4.\5', text)
    return 'WEBVTT\n\n' + text


def is_hls_playlist(content: bytes | str) -> bool:
    head = content[:16]
    if isinstance(head, bytes):
        head = head.decode("utf-8", errors="ignore")
    return head.lstrip("\ufeff \r\n\t").startswith("#EXTM3U")


def hls_playlist_segments(playlist_text: str, base_url: str) -> list[str]:
    return [urljoin(base_url, line.strip()) for line in playlist_text.splitlines()
            if line.strip() and not line.startswith("#")]


def merge_webvtt_segments(texts: list[str]) -> str:
    """Join HLS WebVTT segments into one file (cue times are already absolute)."""
    blocks: list[str] = []
    seen: set[str] = set()
    for text in texts:
        text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
        for block in text.split("\n\n"):
            block = block.strip("\n")
            if not block or block.startswith(("WEBVTT", "X-TIMESTAMP-MAP")):
                continue
            if block not in seen:  # cues spanning a segment boundary are repeated
                seen.add(block)
                blocks.append(block)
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
