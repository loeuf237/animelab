from animelab.errors.base import MediaUnavailableError
from animelab.services.network.http import VerificationRequired
import logging
import threading
from typing import Dict, List, Optional
from urllib.parse import urlparse

from animelab.core.config import settings
from animelab.services.extractors.base import BaseVideoExtractor, ExtractorResult, resolve_effective_user_agent

logger = logging.getLogger(__name__)


class ExtractorRegistry:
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
            from animelab.services.extractors.vidmoly import VidmolyExtractor
            from animelab.services.extractors.sibnet import SibnetExtractor
            from animelab.services.extractors.sendvid import SendvidExtractor
            from animelab.services.extractors.streamtape import StreamtapeExtractor
            from animelab.services.extractors.voe import VoeExtractor
            from animelab.services.extractors.uqload import UqloadExtractor
            from animelab.services.extractors.filemoon import FilemoonExtractor
            from animelab.services.extractors.doodstream import DoodstreamExtractor
            from animelab.services.extractors.mp4upload import Mp4uploadExtractor
            from animelab.services.extractors.mailru import MailRuExtractor
            from animelab.services.extractors.kwik import KwikExtractor
            from animelab.services.extractors.lulustream import LulustreamExtractor
            from animelab.services.extractors.ytdlp_fallback import YtDlpFallbackExtractor

            self._fallback_extractor = YtDlpFallbackExtractor()
            for cls in (
                VidmolyExtractor,
                SibnetExtractor,
                SendvidExtractor,
                StreamtapeExtractor,
                VoeExtractor,
                UqloadExtractor,
                FilemoonExtractor,
                DoodstreamExtractor,
                Mp4uploadExtractor,
                MailRuExtractor,
                KwikExtractor,
                LulustreamExtractor,
            ):
                self._extractors.append(cls())
            self._loaded = True

    def register(self, extractor: BaseVideoExtractor):
        self._ensure_loaded()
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

    def domains(self):
        self._ensure_loaded()
        with self._load_lock:
            override_domains = {d for ext in self._overrides.values() for d in ext.domains}
            return override_domains | {domain for extractor in self._extractors for domain in extractor.domains}

    def find_extractor(self, url: str) -> Optional[BaseVideoExtractor]:
        if not url:
            return None
        self._ensure_loaded()
        with self._load_lock:
            for ext in self._overrides.values():
                if ext.matches(url):
                    return ext
        for ext in self._extractors:
            if ext.matches(url):
                return ext
        return None

    def is_known_embed(self, url: str) -> bool:
        if not url:
            return False
        return self.find_extractor(url) is not None

    def get_headers_for_url(self, url: str, server_type: Optional[str] = None) -> Dict[str, str]:
        """
        Génère les en-têtes HTTP requis pour une URL donnée en déléguant à l'extracteur correspondant.
        """
        ua = resolve_effective_user_agent(url)
        headers = {"User-Agent": ua}
        u_lower = (url or "").lower()
        s_lower = (server_type or "").lower()

        # 1. Recherche par extracteur dédié
        extractor = self.find_extractor(url)
        if extractor:
            ext_headers = extractor.get_headers(url)
            headers.update(ext_headers)
            return headers

        # 2. Cas particuliers par server_type
        if s_lower in ["stape", "streamtape"]:
            headers["Referer"] = "https://streamtape.com/"
        elif s_lower in ["vidmoly", "mytv", "voembed", "ansembed"]:
            headers["Referer"] = "https://ansembed.net/" if "ansembed" in u_lower else "https://voembed.net/"
        elif s_lower == "sibnet":
            headers["Referer"] = "https://video.sibnet.ru/"
        elif s_lower == "sendvid":
            headers["Referer"] = "https://sendvid.com/"
        elif s_lower == "uqload":
            headers["Referer"] = "https://uqload.is/"
        elif s_lower in ["fhd1", "mailru"]:
            headers["Referer"] = "https://my.mail.ru/"
        elif s_lower == "voe":
            headers["Referer"] = "https://voe.sx/"
        elif s_lower == "moon":
            va_base = settings.VOIR_ANIME_URL.rstrip("/")
            headers["Referer"] = "https://gn1r5n.org/"
            headers["X-Embed-Origin"] = urlparse(va_base).hostname or "voiranime.cx"
            headers["X-Embed-Referer"] = va_base + "/"
        elif s_lower == "kwik" or any(h in u_lower for h in ("owocdn", "uwucdn", "nextcdn", "kwik")):
            headers["Referer"] = "https://kwik.cx/"
            headers["Origin"] = "https://kwik.cx"
        elif "vidzy" in u_lower or s_lower == "vidzy":
            headers["Referer"] = "https://vidzy.org/" if "vidzy.org" in u_lower else "https://vidzy.live/"
        else:
            try:
                parsed = urlparse(url)
                if parsed.scheme and parsed.netloc:
                    headers["Referer"] = f"{parsed.scheme}://{parsed.netloc}/"
                else:
                    headers["Referer"] = "https://vidzy.live/"
            except VerificationRequired:
                raise
            except Exception:
                headers["Referer"] = "https://vidzy.live/"

        return headers

    async def extract(
        self,
        url: str,
        referer: Optional[str] = None,
        preferred_quality: Optional[str] = None,
    ) -> Optional[ExtractorResult]:
        """
        Extrait la vidéo directe. Tente d'abord l'extracteur natif dédié, puis repli vers yt-dlp.
        """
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

        # Repli silencieux vers yt-dlp
        self._ensure_loaded()
        logger.debug("Tentative repli yt-dlp pour URL: %s", url)
        try:
            res_ytdl = await self._fallback_extractor.extract(url, referer=referer, preferred_quality=preferred_quality)
            if res_ytdl and res_ytdl.video_url:
                return res_ytdl
        except (VerificationRequired, MediaUnavailableError):
            raise
        except Exception as e:
            logger.debug("Échec du repli yt-dlp: %s", e)

        return None

extractor_registry = ExtractorRegistry()
