"""Pure plugin-driven video extractor registry with generic yt-dlp fallback."""
from animelab.errors.base import MediaUnavailableError
from animelab.services.network.http import VerificationRequired
import logging
import threading
from typing import Dict, List, Optional
from urllib.parse import urlparse

from animelab.services.extractors.base import (
    BaseVideoExtractor,
    ExtractorResult,
    resolve_effective_user_agent,
)

lazy from animelab.services.extractors.ytdlp_fallback import YtDlpFallbackExtractor

logger = logging.getLogger(__name__)


class ExtractorRegistry:
    """Manages dynamically loaded extractor plugins plus the generic yt-dlp fallback."""

    def __init__(self):
        self._extractors: List[BaseVideoExtractor] = []
        self._overrides: Dict[str, BaseVideoExtractor] = {}
        self._fallback_extractor: Optional[BaseVideoExtractor] = None
        self._loaded = False
        self._load_lock = threading.RLock()

    def _ensure_loaded(self):
        if self._loaded:
            return
        with self._load_lock:
            if self._loaded:
                return
            self._fallback_extractor = YtDlpFallbackExtractor()
            self._loaded = True
            has_overrides = bool(self._overrides)
        # Ensure native plugin extractors are discovered when registry is first queried.
        if not has_overrides:
            try:
                from animelab.services.sources.plugins import native_plugin_manager

                native_plugin_manager._ensure_loaded()
            except Exception:
                pass

    def register(self, extractor: BaseVideoExtractor):
        self._ensure_loaded()
        with self._load_lock:
            self._extractors.append(extractor)

    def register_override(self, plugin_id: str, extractor: BaseVideoExtractor):
        with self._load_lock:
            self._overrides[plugin_id] = extractor

    def unregister_override(self, plugin_id: str):
        with self._load_lock:
            self._overrides.pop(plugin_id, None)

    def clear_overrides(self):
        with self._load_lock:
            self._overrides.clear()

    def _iter_all(self) -> List[BaseVideoExtractor]:
        self._ensure_loaded()
        with self._load_lock:
            return [*self._overrides.values(), *self._extractors]

    def domains(self):
        return {domain for ext in self._iter_all() for domain in getattr(ext, "domains", ()) or ()}

    def find_extractor(self, url: str) -> Optional[BaseVideoExtractor]:
        if not url:
            return None
        for ext in self._iter_all():
            try:
                if ext.matches(url):
                    return ext
            except Exception:
                continue
        return None

    def find_by_name(self, name: str) -> Optional[BaseVideoExtractor]:
        clean = (name or "").strip().lower()
        if not clean:
            return None
        for ext in self._iter_all():
            ext_name = str(getattr(ext, "name", "") or "").strip().lower()
            ext_id = str(getattr(ext, "id", "") or "").strip().lower()
            if clean in (ext_name, ext_id):
                return ext
        return None

    def is_known_embed(self, url: str) -> bool:
        if not url:
            return False
        return self.find_extractor(url) is not None

    def is_cdn_url(self, url: str) -> bool:
        if not url:
            return False
        for ext in self._iter_all():
            fn = getattr(ext, "is_cdn_url", None)
            if callable(fn):
                try:
                    if fn(url):
                        return True
                except Exception:
                    continue
        return False

    def get_stream_headers_for_url(self, url: str) -> Dict[str, str]:
        """Ask active extractor & source plugins for custom CDN/stream headers."""
        if not url:
            return {}
        for ext in self._iter_all():
            fn = getattr(ext, "get_stream_headers", None)
            if callable(fn):
                try:
                    extra = fn(url)
                    if isinstance(extra, dict) and extra:
                        return dict(extra)
                except Exception:
                    continue
        try:
            from animelab.services.sources.plugins import native_plugin_manager

            for src in native_plugin_manager.get_active_sources().values():
                fn = getattr(src, "get_stream_headers", None)
                if callable(fn):
                    extra = fn(url)
                    if isinstance(extra, dict) and extra:
                        return dict(extra)
        except Exception:
            pass
        return {}

    def get_headers_for_url(self, url: str, server_type: Optional[str] = None) -> Dict[str, str]:
        """Generate HTTP headers required for *url* by delegating to active extractor/source plugins."""
        ua = resolve_effective_user_agent(url)
        headers: Dict[str, str] = {"User-Agent": ua}

        # 1. Exact extractor match by URL
        extractor = self.find_extractor(url)
        if extractor is not None:
            headers.update(extractor.get_headers(url))
            return headers

        # 2. Custom stream/CDN headers from active extractor or source plugins
        plugin_headers = self.get_stream_headers_for_url(url)
        if plugin_headers:
            headers.update(plugin_headers)
            return headers

        # 3. Match by server_type name against installed extractor plugins
        if server_type:
            by_name = self.find_by_name(server_type)
            if by_name is not None:
                headers.update(by_name.get_headers(url))
                return headers

        # 4. Generic same-origin Referer fallback
        try:
            parsed = urlparse(url or "")
            if parsed.scheme and parsed.netloc:
                headers["Referer"] = f"{parsed.scheme}://{parsed.netloc}/"
        except VerificationRequired:
            raise
        except Exception:
            pass
        return headers

    async def _extract_generic_embed(
        self,
        url: str,
        referer: Optional[str] = None,
        *,
        _depth: int = 0,
    ) -> Optional[ExtractorResult]:
        """Generic HTML embed/packed-JS resolver (zero hardcoded hosters) before yt-dlp fallback."""
        import base64
        import re
        from urllib.parse import urljoin

        from animelab.security.policy import is_safe_url
        from animelab.services.extractors.unpacking import unpack_all
        from animelab.services.network.http import source_http

        if not url or not is_safe_url(url):
            return None
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}/" if parsed.scheme and parsed.netloc else ""
        headers = {
            "User-Agent": resolve_effective_user_agent(url),
            "Referer": referer or origin,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
        try:
            async with source_http.async_client(headers=headers, timeout=12.0, follow_redirects=True) as client:
                resp = await client.get(url, max_response_bytes=2 * 1024 * 1024)
                if resp.status_code != 200:
                    return None
                ct = (resp.headers.get("content-type") or "").lower()
                if "mpegurl" in ct or ct.startswith("video/"):
                    return ExtractorResult(
                        video_url=str(resp.url),
                        headers={"Referer": referer or origin, "User-Agent": headers["User-Agent"]},
                        server_name=parsed.netloc.replace("www.", "").split(".")[0].capitalize() or "Direct",
                    )
                html = resp.text
                final_url = str(resp.url)
        except VerificationRequired:
            raise
        except Exception:
            return None

        if not html:
            return None

        blobs = [html, *unpack_all(html)]
        # Also decode inline atob("...") base64 payloads that may hold stream URLs
        for b64_match in re.findall(r'atob\(\s*["\']([A-Za-z0-9+/=]{16,400})["\']\s*\)', html):
            try:
                padded = b64_match + "=" * (-len(b64_match) % 4)
                dec = base64.b64decode(padded).decode("utf-8", errors="ignore")
                if "http" in dec:
                    blobs.append(dec)
            except Exception:
                pass

        combined = "\n".join(blobs)
        final_parsed = urlparse(final_url)
        embed_origin = f"{final_parsed.scheme}://{final_parsed.netloc}/" if final_parsed.scheme and final_parsed.netloc else origin
        stream_headers = {
            "Referer": embed_origin or final_url,
            "Origin": embed_origin.rstrip("/") if embed_origin else "",
            "User-Agent": headers["User-Agent"],
        }
        stream_headers = {k: v for k, v in stream_headers.items() if v}

        # Prefer HLS (.m3u8) then MP4 (.mp4)
        for pat in (
            r'https?:\\?/\\?/[^"\'\s<>\\]+\.m3u8(?:[^"\'\s<>\\]*)',
            r'(?:file|src|hls|url)\s*[:=]\s*["\'](https?://[^"\'\s<>]+(?:\.m3u8|\.mp4)[^"\'\s<>]*)["\']',
            r'<source[^>]+src=["\']([^"\']+(?:\.m3u8|\.mp4)[^"\']*)["\']',
            r'<video[^>]+src=["\']([^"\']+(?:\.m3u8|\.mp4)[^"\']*)["\']',
            r'https?:\\?/\\?/[^"\'\s<>\\]+\.mp4(?:\?[^"\'\s<>\\]*)?',
        ):
            for raw_cand in re.findall(pat, combined, re.IGNORECASE):
                cand = raw_cand.replace("\\/", "/").strip()
                if not cand:
                    continue
                if cand.startswith("//"):
                    cand = "https:" + cand
                elif not cand.startswith(("http://", "https://")):
                    cand = urljoin(final_url, cand)
                if any(bad in cand.lower() for bad in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".css", ".js?", "preview.mp4", "trailer")):
                    continue
                if is_safe_url(cand, require_dns=False):
                    return ExtractorResult(
                        video_url=cand,
                        headers=stream_headers,
                        server_name=final_parsed.netloc.replace("www.", "").split(".")[0].capitalize() or "Embed",
                    )

        # Follow at most 1 nested iframe hop (e.g. wrapper player -> actual video hoster)
        if _depth == 0:
            for nested in re.findall(r'<iframe[^>]+src=["\']([^"\']+)["\']', html, re.IGNORECASE):
                nested_url = urljoin(final_url, nested.strip())
                if (
                    nested_url.startswith(("http://", "https://"))
                    and nested_url != final_url
                    and not any(s in nested_url.lower() for s in ("recaptcha", "hcaptcha", "cloudflare", "doubleclick", "facebook", "disqus"))
                ):
                    matched = self.find_extractor(nested_url)
                    if matched:
                        try:
                            res = await matched.extract(nested_url, referer=final_url)
                            if res and res.video_url:
                                return res
                        except Exception:
                            pass
                    nested_res = await self._extract_generic_embed(nested_url, referer=final_url, _depth=1)
                    if nested_res and nested_res.video_url:
                        return nested_res
        return None

    async def extract(
        self,
        url: str,
        referer: Optional[str] = None,
        preferred_quality: Optional[str] = None,
    ) -> Optional[ExtractorResult]:
        """Extract direct video stream via matching plugin extractor, generic embed unpacker, then yt-dlp."""
        if not url:
            return None

        extractor = self.find_extractor(url)
        if extractor:
            logger.debug("Extraction via %s pour URL: %s", extractor.name, url)
            try:
                res = await extractor.extract(url, referer=referer, preferred_quality=preferred_quality)
                if res and res.video_url:
                    return res
            except (VerificationRequired, MediaUnavailableError):
                raise
            except Exception as e:
                logger.debug("Échec de l'extracteur %s: %s", extractor.name, e)

        try:
            res_generic = await self._extract_generic_embed(url, referer=referer)
            if res_generic and res_generic.video_url:
                return res_generic
        except (VerificationRequired, MediaUnavailableError):
            raise
        except Exception as e:
            logger.debug("Échec du résolveur générique embed: %s", e)

        self._ensure_loaded()
        assert self._fallback_extractor is not None
        logger.debug("Tentative repli yt-dlp pour URL: %s", url)
        try:
            res_ytdl = await self._fallback_extractor.extract(
                url, referer=referer, preferred_quality=preferred_quality
            )
            if res_ytdl and res_ytdl.video_url:
                return res_ytdl
        except (VerificationRequired, MediaUnavailableError):
            raise
        except Exception as e:
            logger.debug("Échec du repli yt-dlp: %s", e)

        return None


extractor_registry = ExtractorRegistry()
