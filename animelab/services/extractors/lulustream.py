import logging
import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

from animelab.errors.base import MediaUnavailableError
from animelab.services.extractors.base import BaseVideoExtractor, ExtractorResult
from animelab.services.media.hls import parse_hls_master, select_hls_variant, variants_to_quality_map
from animelab.services.network.http import source_http
from animelab.services.extractors.unpacking import try_unpack

logger = logging.getLogger(__name__)

LULU_HOST_HINTS = ("lulustream.", "luluvdo.", "luluvid.", "lulu.st", "lplaygo.", "luplaylu.")
# Embed hosts plus the CDNs serving the HLS segments (allow-listed for proxying).
LULU_DOMAINS = [
    "lulustream.com",
    "luluvdo.com",
    "lplaygo.com",
    "luplaylu.com",
    "lulu.st",
    "tnmr.org",
    "cdn-tnmr.org",
]
_LULU_CDN_SUFFIXES = ("tnmr.org", "cdn-tnmr.org")
_FILE_RE = re.compile(r"""file\s*:\s*["']([^"']+\.(?:m3u8|mp4)[^"']*)["']""", re.IGNORECASE)
_UNAVAILABLE_RE = re.compile(
    r"(?:file\s+is\s+no\s+longer\s+available|expired\s+or\s+has\s+been\s+deleted|file\s+was\s+deleted|file\s+not\s+found|video\s+has\s+been\s+removed|removed\s+due\s+to\s+copyright)",
    re.IGNORECASE,
)


def is_lulu_unavailable_page(html: str) -> bool:
    """Return True when a Lulustream embed page explicitly signals permanent removal/expiration."""
    return bool(html) and bool(_UNAVAILABLE_RE.search(html))


def is_lulu_url(url: str) -> bool:
    host = (urlparse(url or "").hostname or "").lower()
    return bool(host) and any(h in host + "." or h in host for h in LULU_HOST_HINTS)


def is_lulu_cdn_url(url: str) -> bool:
    host = (urlparse(url or "").hostname or "").lower()
    return bool(host) and any(host == s or host.endswith("." + s) for s in _LULU_CDN_SUFFIXES)


def effective_embed_headers(embed_url: str, final_url: str = "") -> Dict[str, str]:
    """Return Referer + exact User-Agent used when fetching the embed page.

    Lulustream binds the CDN token ``t=`` to the User-Agent that requested the
    embed page. If ``lplaygo.com`` redirects to ``luplaylu.com`` which carries a
    WebView-captured User-Agent, CDN requests to ``*.tnmr.org`` must send that
    same User-Agent or nginx replies HTTP 403.
    """
    target = final_url or embed_url
    parsed = urlparse(target or "")
    origin = f"{parsed.scheme}://{parsed.netloc}/" if parsed.scheme and parsed.netloc else "https://lulustream.com/"
    ua = source_http.default_user_agent
    try:
        if target:
            state = source_http.state(target)
            ua = source_http._effective_user_agent(state) or source_http.default_user_agent
    except Exception:
        pass
    return {"Referer": origin, "User-Agent": ua}


def lulu_cdn_headers(referer: str = "") -> Dict[str, str]:
    """Best-effort headers for proxying Lulustream CDN URLs in playback routes."""
    for host in ("luplaylu.com", "lplaygo.com", "lulustream.com", "luluvdo.com"):
        try:
            state = source_http.state(f"https://{host}/")
            ua = source_http._effective_user_agent(state)
            if ua:
                return {"Referer": referer or f"https://{host}/", "User-Agent": ua}
        except Exception:
            continue
    return {"Referer": referer or "https://lplaygo.com/"}


def parse_lulu_sources(html: str) -> List[str]:
    """Return stream URLs found in a Lulustream embed page (packed JWPlayer setup)."""
    source = try_unpack(html or "")
    urls: List[str] = []
    for text in (source, html or ""):
        for m in _FILE_RE.finditer(text):
            u = m.group(1).replace("\\u0026", "&").replace("\\/", "/").replace("&amp;", "&")
            if u.startswith("//"):
                u = "https:" + u
            if u.startswith("http") and u not in urls:
                urls.append(u)
    # Prefer HLS masters over plain files
    urls.sort(key=lambda u: 0 if ".m3u8" in u.lower() else 1)
    return urls


_LANG_URLSET_RE = re.compile(r",lang/[a-z]{2,3}/[^/,]+,")


def lulu_master_fallback_url(master_url: str) -> str:
    """Return the master URL without the ``,lang/xx/..,`` urlset component.

    Some freshly uploaded files advertise a separate-language urlset that 404s on
    the CDN while the plain ``,<id>_h,.urlset`` master (which still lists the
    audio renditions) is served normally. Returns ``""`` when not applicable.
    """
    stripped = _LANG_URLSET_RE.sub(",", master_url or "", count=1)
    return stripped if stripped != master_url else ""


def parse_lulu_master_variants(
    text: str,
    master_url: str,
    preferred_quality: Optional[str] = None,
) -> Tuple[str, str, Dict[str, str], List[Dict[str, str]]]:
    """Parse Lulustream HLS master into (chosen_url, chosen_label, qualities_map, subtitles)."""
    variants, subtitles = parse_hls_master(text, master_url)
    if not variants:
        return master_url, preferred_quality or "HD", {}, subtitles
    chosen = select_hls_variant(variants, preferred_quality=preferred_quality)
    qualities_map = variants_to_quality_map(variants)
    assert chosen is not None
    return chosen.url, chosen.label, qualities_map, subtitles


def parse_lulu_master(
    text: str,
    master_url: str,
    preferred_quality: Optional[str] = None,
) -> Tuple[str, List[Dict[str, str]]]:
    """Split a Lulustream HLS master into (muxed video variant URL, subtitle tracks).

    The master lists French subtitles as a separate rendition, which the native
    downloader and the in-app player cannot consume as part of the video. The
    variant itself already carries video + audio, so play/download that and hand
    the subtitle rendition over as a regular subtitle track instead.
    """
    chosen_url, _label, _qualities, subtitles = parse_lulu_master_variants(
        text, master_url, preferred_quality=preferred_quality
    )
    return chosen_url, subtitles


class LulustreamExtractor(BaseVideoExtractor):
    name = "Lulustream"
    domains = LULU_DOMAINS

    def matches(self, url: str) -> bool:
        return is_lulu_url(url)

    async def extract(
        self,
        url: str,
        referer: Optional[str] = None,
        preferred_quality: Optional[str] = None,
    ) -> Optional[ExtractorResult]:
        try:
            headers = self.get_headers(url)
            async with self.create_async_client(headers=headers, timeout=15.0) as client:
                resp = await client.get(url)
                if resp.status_code in (404, 410):
                    raise MediaUnavailableError(hoster="Lulustream", url=url)
                if resp.status_code != 200:
                    return None
                urls = parse_lulu_sources(resp.text)
                if not urls:
                    if is_lulu_unavailable_page(resp.text):
                        raise MediaUnavailableError(hoster="Lulustream", url=url)
                    return None
                final_url = str(getattr(resp, "url", "") or "")
                cdn_headers = effective_embed_headers(url, final_url)
                req_headers_sent = getattr(getattr(resp, "request", None), "headers", None)
                sent_ua = req_headers_sent.get("user-agent") if req_headers_sent else None
                if sent_ua and cdn_headers.get("User-Agent") == source_http.default_user_agent:
                    cdn_headers["User-Agent"] = sent_ua
                video_url, chosen_quality, qualities_map, subtitles = urls[0], preferred_quality or "HD", {}, []
                if ".m3u8" in video_url.lower():
                    master = await client.get(video_url, headers=cdn_headers)
                    fallback = lulu_master_fallback_url(video_url) if master.status_code == 404 else ""
                    if fallback:
                        retry = await client.get(fallback, headers=cdn_headers)
                        if retry.status_code == 200:
                            master, video_url = retry, fallback
                    if master.status_code != 200:
                        logger.warning("Lulustream master HTTP %s for %s", master.status_code, url)
                        return None
                    video_url, chosen_quality, qualities_map, subtitles = parse_lulu_master_variants(
                        master.text, video_url, preferred_quality=preferred_quality
                    )
                    for track in subtitles:
                        track["headers"] = dict(cdn_headers)
            return ExtractorResult(
                video_url=video_url,
                server_name="Lulustream",
                quality=chosen_quality,
                qualities=qualities_map or {chosen_quality: video_url},
                headers=cdn_headers,
                subtitles=subtitles,
            )
        except Exception as e:
            if isinstance(e, MediaUnavailableError) or e.__class__.__name__ == "VerificationRequired":
                raise
            logger.debug("Lulustream extraction failed for %s: %s", url, e)
            return None
