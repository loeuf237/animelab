from animelab.services.network.http import source_http, VerificationRequired
import html as html_lib
import json
import asyncio
import logging
from pathlib import Path
import re
from typing import List, Dict, Any, Optional
from urllib.parse import urljoin, quote_plus, urlparse
lazy from bs4 import BeautifulSoup
lazy import httpx

from animelab.core.config import settings
from animelab.services.extensions.observability import APIOnlyExtensionError, InvalidSelector, SelectorMismatch
from animelab.models.anime import AnimeResult, AnimeDetail, Episode
from animelab.security.policy import is_safe_url
from animelab.services.extensions.aniyomi.dex_parser import SourceRecipe
lazy from animelab.services.network.proxy import proxy_service

logger = logging.getLogger("animelab.container")

lazy from animelab.services.extensions.recipes.runtime import RecipeRuntime
lazy from animelab.services.extensions.recipes.plans import compile_operations, repair_legacy_recipe
lazy from animelab.services.extensions.aniyomi.api_interpreter import ApiRecipeInterpreter
lazy from animelab.services.extensions.aniyomi import desktop_jvm as _desktop_jvm
lazy from animelab.services.extractors import extractor_registry


KNOWN_EMBED_HOSTS: dict[str, str] = {}


def _clean_selector(sel: Optional[str]) -> str:
    if not sel:
        return ""
    # Nettoie les virgules orphelines ou espaces en fin de chaîne
    return sel.strip().rstrip(",; ").strip()


def _translate_jsoup_selector(selector: str) -> str:
    """Convertit les pseudo-sélecteurs Jsoup (:contains, :containsOwn) vers SoupSieve."""
    s = _clean_selector(selector)
    if not s:
        return ""
    s = re.sub(r":containsOwn\(", ":-soup-contains-own(", s, flags=re.IGNORECASE)
    s = re.sub(r":contains\(", ":-soup-contains(", s, flags=re.IGNORECASE)
    s = re.sub(r":matches(?:Own)?\([^)]*\)", "", s, flags=re.IGNORECASE)
    return _clean_selector(s)


def _join_base_url(base_url: str, rel_path: str) -> str:
    """Résout rel_path par rapport à base_url en conservant son éventuel préfixe de chemin (ex. /v1)."""
    raw = (rel_path or "").strip()
    if not raw:
        return base_url
    if raw.startswith(("http://", "https://", "//")):
        return urljoin(base_url, raw)
    parsed_base = urlparse(base_url or "")
    base_path = parsed_base.path.rstrip("/")
    if base_path and raw.startswith("/"):
        if raw == base_path or raw.startswith(base_path + "/") or raw.startswith(base_path + "?"):
            return urljoin(base_url, raw)
        return urljoin(base_url.rstrip("/") + "/", raw.lstrip("/"))
    return urljoin(base_url.rstrip("/") + "/" if base_path else base_url, raw)


_HUB_NOISE_RE = re.compile(
    r"^/(?:tip|tips|category|categories|genre|genres|tag|tags|author|page|feed|news|blog)/?$",
    re.IGNORECASE,
)


def _is_single_segment_hub_url(href: str, base_url: str = "") -> bool:
    path = (urlparse(href).path or "/").rstrip("/") or "/"
    base_path = (urlparse(base_url).path or "").rstrip("/") if base_url else ""
    if base_path and (path == base_path or path.startswith(base_path + "/")):
        path = path[len(base_path):] or "/"
    return bool(_HUB_NOISE_RE.match(path))


def _same_registrable_domain(base_url: str, href: str) -> bool:
    base_host = (urlparse(base_url).hostname or "").lower()
    href_host = (urlparse(href).hostname or "").lower()
    if not base_host or not href_host or base_host == href_host:
        return True
    base_apex = ".".join(base_host.split(".")[-2:])
    href_apex = ".".join(href_host.split(".")[-2:])
    return base_apex == href_apex and bool(base_apex)


def _expand_popover_episodes(ep_items: List[Any], soup: Optional[BeautifulSoup] = None) -> List[Any]:
    """Développe les listes d'épisodes embarquées dans Bootstrap data-content (ex. #episodeLists)."""
    expanded: List[Any] = []
    seen_popover_ids: set[int] = set()
    for node in ep_items:
        raw_dc = node.get("data-content") if hasattr(node, "get") else None
        if raw_dc and ("<a" in raw_dc or "&lt;a" in raw_dc):
            seen_popover_ids.add(id(node))
            dc_soup = BeautifulSoup(html_lib.unescape(raw_dc), "html.parser")
            links = dc_soup.select("a[href]")
            if links:
                expanded.extend(links)
                continue
        expanded.append(node)

    has_real_href = any(
        (
            (n.get("href") if n.name == "a" else (n.select_one("a[href]").get("href") if hasattr(n, "select_one") and n.select_one("a[href]") else ""))
            not in ("", "#")
        )
        for n in expanded
    )
    if not has_real_href and soup is not None:
        for pop in soup.select("#episodeLists[data-content], [data-toggle='popover'][data-content]"):
            if id(pop) in seen_popover_ids:
                continue
            raw_dc = pop.get("data-content") or ""
            if "<a" in raw_dc or "&lt;a" in raw_dc:
                links = BeautifulSoup(html_lib.unescape(raw_dc), "html.parser").select("a[href]")
                if links:
                    expanded.extend(links)
    return expanded


def _safe_select(parent: Any, selector: str) -> List[Any]:
    s = _translate_jsoup_selector(selector)
    if s.startswith("api:"):
        raise NotImplementedError("This APK operation needs a supported data recipe; API markers are not CSS selectors")
    if not s:
        return []
    try:
        return parent.select(s)
    except VerificationRequired:
        raise
    except Exception:
        # Si le sélecteur composé échoue (syntaxe invalide), essayer chaque sous-sélecteur séparé par virgule
        valid: List[Any] = []
        any_valid = False
        for part in s.split(","):
            p = _translate_jsoup_selector(part)
            if p:
                try:
                    elements = parent.select(p)
                    any_valid = True
                    for el in elements:
                        if el not in valid:
                            valid.append(el)
                except VerificationRequired:
                    raise
                except Exception:
                    pass
        if not any_valid:
            raise InvalidSelector("Invalid extension selector")
        return valid

def _safe_select_one(parent: Any, selector: str) -> Optional[Any]:
    results=_safe_select(parent,selector)
    return results[0] if results else None


def _item_title(card, link, selector, image=None):
    # A union CSS selector returns DOM order: badges/images may precede h3.
    # Prefer a real text title, rather than flattening an entire card's labels.
    nodes = _safe_select(card, selector)
    for node in nodes:
        if node.name != 'img':
            title = node.get_text(' ', strip=True)
            if title:
                return title
    owner = card if card.get('data-nom') else card.parent
    if owner and owner.get('data-nom'):
        return owner['data-nom'].strip()
    return (link.get('title') or link.get('aria-label') or
            (image.get('alt') if image else '') or link.get_text(' ', strip=True)).strip()


def _extract_img_url(img_el: Any, base_url: str) -> str:
    if not img_el:
        return ""
    for attr in ("data-original", "data-src", "data-lazy-src", "data-cfsrc", "data-echo", "data-bg", "src"):
        raw = img_el.get(attr)
        if isinstance(raw, str) and raw.strip() and not raw.strip().startswith("data:image/"):
            return _join_base_url(base_url, raw.strip())
    srcset = img_el.get("srcset") or img_el.get("data-srcset") or ""
    if isinstance(srcset, str) and srcset.strip():
        first_src = srcset.split(",")[0].strip().split()[0]
        if first_src and not first_src.startswith("data:image/"):
            return _join_base_url(base_url, first_src)
    return ""


_AD_IFRAME_SKIP_MARKERS = (
    "about:blank",
    "javascript:",
    "recaptcha",
    "hcaptcha",
    "challenges.cloudflare.com",
    "doubleclick.net",
    "googlesyndication.com",
    "googletagmanager.com",
    "facebook.com/plugins",
    "disqus.com",
    "platform.twitter.com",
)


def _is_usable_video_iframe(url: str) -> bool:
    low = (url or "").strip().lower()
    if not low or low.startswith("#"):
        return False
    return not any(m in low for m in _AD_IFRAME_SKIP_MARKERS)


class AniyomiContainerSource:
    """Conteneur d'exécution dynamique qui exécute une SourceRecipe extraite d'une extension Aniyomi."""

    def __init__(self, recipe: SourceRecipe, apk_path: Optional[Path] = None):
        for field in ("popular_request_path", "latest_request_path"):
            path = getattr(recipe, field)
            if path.endswith("?page="):
                setattr(recipe, field, path + "1")
        repair_legacy_recipe(recipe)
        compile_operations(recipe)
        self.recipe = recipe
        self.name = recipe.name or recipe.pkg.split(".")[-1].capitalize()
        self.base_url = recipe.base_url.rstrip("/")
        self.pkg = recipe.pkg
        self.lang = recipe.lang
        self.last_error = None
        self.source_id = recipe.pkg  # Identifiant unique de la source
        self.apk_path: Optional[Path] = Path(apk_path) if apk_path is not None else None
        self._jvm_delegate: Optional[Any] = None
        self._jvm_failed: bool = False
        self.data_runtime = RecipeRuntime(self)
        api_plan = recipe.runtime.get("api_plan")
        self.api_interpreter = ApiRecipeInterpreter(self, api_plan) if isinstance(api_plan, dict) else None

    def _get_jvm_delegate(self) -> Optional[Any]:
        if self._jvm_failed or self.apk_path is None or not self.apk_path.is_file():
            return None
        if self._jvm_delegate is not None:
            return self._jvm_delegate
        if not _desktop_jvm.available():
            return None
        self._jvm_delegate = _desktop_jvm.DesktopJvmSource(
            self.pkg,
            self.apk_path,
            preferred_lang=self.lang,
        )
        return self._jvm_delegate

    async def _try_jvm(self, method_name: str, *args: Any, **kwargs: Any) -> tuple[bool, Any]:
        delegate = self._get_jvm_delegate()
        if delegate is None:
            return (False, None)
        try:
            fn = getattr(delegate, method_name)
            return (True, await fn(*args, **kwargs))
        except VerificationRequired:
            raise
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # If the JVM worker failed to load/convert this APK, fall back cleanly to Phase A / HTML.
            # Keep network/upstream errors visible when no fallback exists.
            msg = str(exc)
            if "extension_abi_incompatible" in msg or "ClassNotFound" in msg or "NoClassDefFound" in msg or "Unsupported extension API" in msg:
                self._jvm_failed = True
            logger.debug("[container:%s] Desktop JVM %s fallback (%s): %s", self.name, method_name, type(exc).__name__, exc)
            return (False, None)

    def _get_headers(self, referer: Optional[str] = None) -> Dict[str, str]:
        return {
            "User-Agent": settings.DEFAULT_USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "fr-FR,fr;q=0.9,en-US;q=0.8,en;q=0.7",
            "Referer": referer or (self.base_url + "/"),
        }

    async def _fetch_html(self, url: str, method: str = "GET", data: Optional[Dict[str, Any]] = None, timeout: float = 10.0) -> str:
        headers = self._get_headers(referer=self.base_url + "/")
        headers["Origin"] = self.base_url
        headers["X-Requested-With"] = "XMLHttpRequest"
        try:
            # The common transport checks initial and redirected URLs before any I/O.
            async with source_http.async_client(headers=headers, timeout=timeout) as client:
                response = await client.request(method, url, data=data, retry_safe=method.upper() == "POST")
                response.raise_for_status()
                self.last_error = None
                return response.text
        except VerificationRequired as exc:
            self.last_error = str(exc)
            raise
        except Exception as exc:
            self.last_error = str(exc)
            logger.warning("[container:%s] Échec requête %s: %s", self.name, url, exc)
            raise

    # -------------------------------------------------------------------------
    # Recherche
    # -------------------------------------------------------------------------

    async def search_anime(self, query: str) -> List[AnimeResult]:
        clean_q = query.strip()
        if not clean_q or not self.base_url:
            return []

        ok, jvm_res = await self._try_jvm("search_anime", clean_q)
        if ok:
            return jvm_res

        if self.recipe.runtime.get('catalogue') or self.recipe.runtime.get('search'):
            return await self.data_runtime.search(clean_q)
        if self.api_interpreter is not None:
            return await self.api_interpreter.fetch_listing("search", page=1, query=clean_q)

        return await self._search_anime_html(clean_q)

    def _require_desktop_supported(self) -> None:
        if self.recipe.runtime.get("api_only_apk"):
            raise APIOnlyExtensionError(
                "Cette extension Aniyomi utilise une API JSON/GraphQL compilée ; son exécution native est prise en charge sur Android."
            )

    async def _fetch_listing_html(self, rel_path: str) -> str:
        target_url = _join_base_url(self.base_url, rel_path)
        try:
            return await self._fetch_html(target_url)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                if "/page/1" in rel_path:
                    stripped = re.sub(r"/page/1/?", "/", rel_path, count=1)
                    if stripped != rel_path:
                        try:
                            return await self._fetch_html(_join_base_url(self.base_url, stripped))
                        except httpx.HTTPStatusError:
                            pass
                if rel_path.endswith("/") and rel_path != "/" and not re.search(r"/\d+/$", rel_path):
                    try:
                        return await self._fetch_html(_join_base_url(self.base_url, rel_path + "1"))
                    except httpx.HTTPStatusError:
                        pass
                if rel_path.strip("/") != "":
                    try:
                        return await self._fetch_html(self.base_url + "/")
                    except httpx.HTTPStatusError:
                        pass
            raise

    def _filter_noisy_cards(self, results: List[AnimeResult]) -> List[AnimeResult]:
        if not results:
            return results
        non_hub = [r for r in results if not _is_single_segment_hub_url(r.url, self.base_url)]
        same_domain = [r for r in non_hub if _same_registrable_domain(self.base_url, r.url)]
        if same_domain:
            return same_domain
        return non_hub

    async def _search_anime_html(self, clean_q: str) -> List[AnimeResult]:
        self._require_desktop_supported()
        logger.info("[container:%s] Recherche: '%s'", self.name, clean_q)
        results: List[AnimeResult] = []

        method = self.recipe.search_method or "GET"
        post_data = None
        if method == "POST":
            target_url = _join_base_url(self.base_url, self.recipe.search_request_path or "/index.php?do=search")
            post_data = {
                "do": "search",
                "subaction": "search",
                "search_start": "1",
                "story": clean_q,
                "full_search": "0",
                "result_from": "1",
                **{k: v.replace("{query}", clean_q) for k, v in self.recipe.search_post_params.items()},
                self.recipe.search_query_param or "story": clean_q,
            }
        else:
            path_tmpl = (self.recipe.search_request_path or f"/?{self.recipe.search_query_param or 's'}={{query}}").replace("{page}", "1")
            if "{query}" in path_tmpl:
                rel_path = path_tmpl.replace("{query}", quote_plus(clean_q))
            elif path_tmpl.endswith("="):
                rel_path = f"{path_tmpl}{quote_plus(clean_q)}"
            else:
                sep = "&" if "?" in path_tmpl else "?"
                param = self.recipe.search_query_param or "s"
                rel_path = f"{path_tmpl}{sep}{param}={quote_plus(clean_q)}"
            target_url = _join_base_url(self.base_url, rel_path)

        html = await self._fetch_html(target_url, method=method, data=post_data)
        if not html:
            return []

        soup = BeautifulSoup(html, "html.parser")
        selector = self.recipe.search_selector or self.recipe.popular_selector or ".search-result, .movie-poster, .anime-card, article, .item"
        items = _safe_select(soup, selector)

        # Si le sélecteur strict n'a rien trouvé, repli heuristique étendu
        if not items:
            fallbacks = [
                "#list_catalog > div", "#list_catalog > div a", ".catalog-card",
                "#containerAjoutsAnimes > div", "div.ml-item", ".film_list article",
                "div#archive-content > article", ".search-page .result-item",
                ".c-tabs-item__content", "div.movie-poster", ".search-result",
                "article", ".short-story", ".item"
            ]
            for fallback_sel in fallbacks:
                items = _safe_select(soup, fallback_sel)
                if items:
                    break

        seen_hrefs = set()
        for it in items[:30]:
            link_el = _safe_select_one(it, self.recipe.item_link_selector or "a[href]") or (it if it.name == "a" else None)
            if not link_el or not link_el.get("href"):
                continue

            href = _join_base_url(self.base_url, link_el.get("href"))
            if any(part in href for part in self.recipe.runtime.get("exclude_urls", [])):
                continue
            if href in seen_hrefs:
                continue
            seen_hrefs.add(href)

            img_el = _safe_select_one(it, self.recipe.item_thumb_selector or "img[src], img[data-src], img[data-original], img")
            img_url = _extract_img_url(img_el, self.base_url)

            title = _item_title(it, link_el, self.recipe.item_title_selector or
                                'h2, h3, .title, .movie-title, .card-title', img_el)

            if title:
                results.append(
                    AnimeResult(
                        id=str(hash(href))[-8:],
                        title=title,
                        imageUrl=img_url,
                        url=href,
                        version="VF" if "/vf/" in href else "VOSTFR" if "/vostfr/" in href else self.lang.upper(),
                        type="Anime",
                        episodeInfo=self.name,
                        source=self.source_id,
                    )
                )

        filtered = self._filter_noisy_cards(results)
        logger.info("[container:%s] Trouvé %d résultat(s)", self.name, len(filtered))
        return await self.data_runtime.expand_listing(filtered)

    # -------------------------------------------------------------------------
    # Dernières sorties
    # -------------------------------------------------------------------------

    async def get_latest_releases(self) -> List[AnimeResult]:
        if not self.base_url:
            return []

        ok, jvm_res = await self._try_jvm("get_latest_releases")
        if ok:
            return jvm_res

        if self.recipe.runtime.get('catalogue'):
            from animelab.services.sources.catalogue import source_catalogue
            return (await source_catalogue.api_catalogue(self, order=self.recipe.runtime['catalogue']['latest_order']))[:24]
        if self.api_interpreter is not None:
            return await self.api_interpreter.fetch_listing("latest", page=1)

        return await self._latest_html()

    def _parse_list_items(self, items: List[Any], info_label: str = "Récents", limit: int = 24) -> List[AnimeResult]:
        results: List[AnimeResult] = []
        seen_hrefs = set()
        for it in items[:limit]:
            link_el = _safe_select_one(it, self.recipe.item_link_selector or "a[href]") or (it if it.name == "a" else None)
            if not link_el or not link_el.get("href"):
                continue
            href = _join_base_url(self.base_url, link_el.get("href"))
            if any(part in href for part in self.recipe.runtime.get("exclude_urls", [])):
                continue
            if href in seen_hrefs:
                continue
            seen_hrefs.add(href)
            img_el = _safe_select_one(it, self.recipe.item_thumb_selector or "img[src], img[data-src], img[data-original], img")
            title = _item_title(it, link_el, self.recipe.item_title_selector or
                                'h2, h3, .title, .movie-title', img_el)
            img_url = _extract_img_url(img_el, self.base_url)

            if title:
                results.append(
                    AnimeResult(
                        id=str(hash(href))[-8:],
                        title=title,
                        imageUrl=img_url,
                        url=href,
                        version="VF" if "/vf/" in href else "VOSTFR" if "/vostfr/" in href else self.lang.upper(),
                        type="Anime",
                        episodeInfo=info_label,
                        source=self.source_id,
                    )
                )
        return self._filter_noisy_cards(results)

    @staticmethod
    def _select_listing_items_with_fallback(soup: Any, primary_selector: str) -> List[Any]:
        items = _safe_select(soup, primary_selector)
        if items:
            return items
        for fallback_sel in (
            "div.listupd article",
            ".flw-item",
            "div.ml-item",
            "div#archive-content > article",
            ".c-tabs-item__content",
            "div.movie-poster",
            ".film_list article",
            ".film-poster",
            "article.bs",
            "article.item",
            "article.post",
            ".anime-card",
            ".video-img-box",
            "article",
        ):
            try:
                cand = _safe_select(soup, fallback_sel)
                # Ensure matched nodes actually contain navigable links
                linked = [el for el in cand if (el.name == "a" and el.get("href")) or el.select_one("a[href]")]
                if len(linked) >= 2:
                    return linked
            except Exception:
                continue
        return []

    async def _latest_html(self) -> List[AnimeResult]:
        self._require_desktop_supported()
        rel_path = (self.recipe.latest_request_path or self.recipe.popular_request_path or "/").replace("{page}", "1")
        html = await self._fetch_listing_html(rel_path)
        if not html:
            return []

        soup = BeautifulSoup(html, "html.parser")
        selector = self.recipe.latest_selector or self.recipe.popular_selector or ".movie-poster, .c-tabs-item__content, article"
        items = self._select_listing_items_with_fallback(soup, selector)
        if not items and html.strip() and not re.search(r'(?i)no (?:results|anime)|aucun (?:résultat|anime)', soup.get_text(' ', strip=True)):
            raise SelectorMismatch('Expected catalogue elements were not found')

        return await self.data_runtime.expand_listing(self._parse_list_items(items, info_label="Récents", limit=18))

    # -------------------------------------------------------------------------
    # Séries populaires & Recettes spécifiques à la source
    # -------------------------------------------------------------------------

    async def get_popular_anime(self, page: int = 1) -> List[AnimeResult]:
        if not self.base_url:
            return []

        ok, jvm_res = await self._try_jvm("get_popular_anime", page=page)
        if ok:
            return jvm_res

        if self.recipe.runtime.get('catalogue'):
            from animelab.services.sources.catalogue import source_catalogue
            items = await source_catalogue.api_catalogue(self, order=self.recipe.runtime['catalogue']['popular_order'])
            return items[(page-1)*24:page*24]
        if self.api_interpreter is not None:
            return await self.api_interpreter.fetch_listing("popular", page=page)

        return await self._popular_html(page=page)

    async def _popular_html(self, page: int = 1) -> List[AnimeResult]:
        self._require_desktop_supported()
        rel_path = (self.recipe.popular_request_path or self.recipe.latest_request_path or "/").replace("{page}", str(page))
        html = await self._fetch_listing_html(rel_path)
        if not html:
            return []

        soup = BeautifulSoup(html, "html.parser")
        selector = self.recipe.popular_selector or self.recipe.latest_selector or ".movie-poster, .c-tabs-item__content, article"
        items = self._select_listing_items_with_fallback(soup, selector)
        if not items and html.strip() and not re.search(r'(?i)no (?:results|anime)|aucun (?:résultat|anime)', soup.get_text(' ', strip=True)):
            raise SelectorMismatch('Expected popular catalogue elements were not found')

        return await self.data_runtime.expand_listing(self._parse_list_items(items, info_label="Populaires", limit=24))

    async def get_custom_feed(self, feed_id: str, page: int = 1) -> List[AnimeResult]:
        if not self.base_url:
            return []

        return await self._custom_feed_html(feed_id, page=page)

    async def _custom_feed_html(self, feed_id: str, page: int = 1) -> List[AnimeResult]:
        self._require_desktop_supported()
        feed = next((f for f in (self.recipe.custom_feeds or []) if f.get("id") == feed_id), None)
        if not feed:
            return await self.get_popular_anime(page=page)
        rel_path = (feed.get("path") or "/").replace("{page}", str(page))
        target_url = _join_base_url(self.base_url, rel_path)
        html = await self._fetch_html(target_url)
        if not html:
            return []
        soup = BeautifulSoup(html, "html.parser")
        selector = feed.get("selector") or self.recipe.popular_selector or self.recipe.latest_selector or "article"
        items = _safe_select(soup, selector)
        return await self.data_runtime.expand_listing(self._parse_list_items(items, info_label=feed.get("label") or feed_id, limit=24))

    # -------------------------------------------------------------------------
    # Détails & Épisodes
    # -------------------------------------------------------------------------

    async def get_anime_detail(self, anime_url: str) -> Optional[AnimeDetail]:
        if not is_safe_url(anime_url):
            return None

        ok, jvm_res = await self._try_jvm("get_anime_detail", anime_url)
        if ok:
            return jvm_res

        if self.recipe.runtime.get('catalogue'):
            return await self.data_runtime.detail(anime_url)
        if self.recipe.runtime.get('listing_expansion'):
            section = await self.data_runtime.section_detail(anime_url)
            if section is not None:
                return section
        if self.api_interpreter is not None:
            return await self.api_interpreter.fetch_detail(anime_url)

        self._require_desktop_supported()
        html = await self._fetch_html(anime_url)
        if not html:
            return None

        soup = BeautifulSoup(html, "html.parser")

        # Titre
        title_el = _safe_select_one(soup, self.recipe.details_title_selector or "h1.title, h1.entry-title, h1, .movie-title")
        title = title_el.get_text().strip() if title_el else (soup.title.string if soup.title else self.name)

        # Synopsis
        syn_el = _safe_select_one(soup, self.recipe.details_synopsis_selector or ".synopsis, .description, .entry-content p, #dle-content .full-text")
        synopsis = (syn_el.get("data-full-description") or syn_el.get_text().strip()) if syn_el else ""

        # Affiche
        img_el = _safe_select_one(soup, self.recipe.details_thumb_selector or ".poster img, .fposter img, meta[property='og:image']")
        img_url = ""
        if img_el:
            img_src = img_el.get("content") if img_el.name == "meta" else (img_el.get("src") or img_el.get("data-src"))
            if img_src:
                img_url = _join_base_url(self.base_url, img_src)

        # Genres
        genres = [g.get_text().strip() for g in _safe_select(soup, self.recipe.details_genre_selector or ".genre a, .genres a, a[href*='/genre/']") if g.get_text().strip()]

        # Épisodes
        episodes: List[Episode] = []
        ep_selector = (
            self.recipe.episode_list_selector
            or "li.wp-manga-chapter, select.new_player_selector option, div.eplister ul li a, ul.episodios > li, .episodes a, a[href*='episode']"
        )
        ep_items = _safe_select(soup, ep_selector)
        if not ep_items and "?" not in anime_url and not self.recipe.runtime.get("single_video") and (
            self.recipe.multisrc_theme == "madara"
            or (bool(self.recipe.episode_list_selector) and "wp-manga-chapter" in self.recipe.episode_list_selector)
            or soup.select_one(".listing-chapters_wrap, #manga-chapters-holder")
        ):
            try:
                ajax_html = await self._fetch_html(f"{anime_url.rstrip('/')}/ajax/chapters/", method="POST")
                if ajax_html:
                    ajax_soup = BeautifulSoup(ajax_html, "html.parser")
                    ep_items = _safe_select(ajax_soup, ep_selector)
            except Exception:
                pass
        if not ep_items:
            for fallback_ep_sel in (
                "div.eplister ul li a",
                "ul.episodios > li, #seasons .episodiotitle a, .episodiotitle a",
                "div.list-episodios a, ul.episodes-list a, .episodes-list a, .ep-list a",
                "a[href*='/ver/'], a[href*='/episodio'], a[href*='/capitulo'], a[href*='/episode'], a[href*='/watch/']",
            ):
                ep_items = _safe_select(soup, fallback_ep_sel)
                if ep_items:
                    break
        ep_items = _expand_popover_episodes(ep_items, soup)
        matched_ids = {id(el) for el in ep_items}
        seen_hrefs: set[str] = set()
        parsed_rows: List[tuple[Optional[int], int, Episode]] = []
        base_version = "VF" if re.search(r"(?<![a-z])vf(?![a-z])", anime_url + " " + title, re.I) else "VOSTFR"

        ep_idx = 1
        for ep_el in ep_items:
            if any(id(parent) in matched_ids for parent in ep_el.parents):
                continue

            href = ""
            ep_thumb = img_url
            if ep_el.name == "option":
                ep_title = ep_el.get_text(" ", strip=True)
                val = ep_el.get("value") or ""
                # Si option a une url ou un index d'épisode
                if val.startswith("http") or val.startswith("/"):
                    href = _join_base_url(self.base_url, val)
                else:
                    continue
            else:
                title_a = ep_el.select_one(".episodiotitle a[href]")
                a_tag = title_a or (ep_el if ep_el.name == "a" else ep_el.select_one("a[href]"))
                raw_href = (a_tag.get("href") or "").strip() if a_tag else ""
                if raw_href and not raw_href.startswith(("#", "javascript:")):
                    href = _join_base_url(self.base_url, raw_href) if raw_href.startswith("/") else urljoin(anime_url, raw_href)
                else:
                    onclick_urls: List[str] = []
                    click_nodes = ([ep_el] if ep_el.get("onclick") else []) + ep_el.select("[onclick]")
                    for click_el in click_nodes:
                        for found in re.findall(r"https?://[^\s\"'<>)]+", click_el.get("onclick") or ""):
                            cleaned = found.rstrip(";,")
                            if cleaned not in onclick_urls:
                                onclick_urls.append(cleaned)
                    if onclick_urls:
                        from urllib.parse import quote_plus
                        href = (
                            onclick_urls[0] + "#players=" + quote_plus(json.dumps(onclick_urls))
                            if len(onclick_urls) > 1
                            else onclick_urls[0]
                        )
                ep_title = (title_a.get_text(" ", strip=True) if title_a else ep_el.get_text(" ", strip=True))
                ep_thumb_el = ep_el.select_one(".imagen img, img[data-src], img[src]")
                if ep_thumb_el:
                    raw_ep_thumb = (
                        ep_thumb_el.get("src")
                        or ep_thumb_el.get("data-src")
                        or ep_thumb_el.get("data-lazy-src")
                        or ""
                    )
                    if raw_ep_thumb:
                        ep_thumb = urljoin(anime_url, raw_ep_thumb)

            if not href:
                continue
            href_key = href.rstrip("/").lower()
            if href_key in seen_hrefs:
                continue
            seen_hrefs.add(href_key)

            season: Optional[int] = None
            ep_num: Optional[int] = None
            num_el = ep_el.select_one(".numerando")
            if num_el:
                num_text = num_el.get_text(" ", strip=True)
                pair = re.search(r"(\d+)\s*[-xX]\s*(\d+)", num_text)
                if pair:
                    season = int(pair.group(1))
                    ep_num = int(pair.group(2))
            if ep_num is None:
                combined = f"{ep_title} {href}"
                season_match = (
                    re.search(r"(?i)(?:saison|season)[\s\-_]*(\d+)[\s\-_/]+(?:ep|[ée]pisode|episode)[\s\-_]*(\d+)", combined)
                    or re.search(r"(?i)(?:^|[\s\-_/])S(\d{1,2})E(\d{1,4})(?:$|[\s\-_/])", combined)
                    or re.search(r"(?:^|[\s\-_/])(\d{1,2})x(\d{1,4})(?:$|[\s\-_/])", href)
                )
                if season_match:
                    season = int(season_match.group(1))
                    ep_num = int(season_match.group(2))
            if ep_num is None:
                num_match = re.search(r"(?:ep|[ée]pisode|episode|ch)[\s\-_]*(\d+)", ep_title + " " + href, re.IGNORECASE)
                ep_num = int(num_match.group(1)) if num_match else ep_idx

            parsed_rows.append(
                (
                    season,
                    ep_idx,
                    Episode(
                        number=ep_num,
                        title=ep_title or f"Épisode {ep_num}",
                        version=base_version,
                        downloadPageUrl=href,
                        playerUrl=href,
                        thumbnailUrl=ep_thumb,
                    ),
                )
            )
            ep_idx += 1

        seasons_present = {s for s, _, _ in parsed_rows if s is not None}
        has_multi_seasons = len(seasons_present) > 1 or any(s > 1 for s in seasons_present)
        if has_multi_seasons:
            for season, _, ep in parsed_rows:
                if season is not None:
                    ep.nativeMetadata["season"] = season
                    if not re.search(rf"(?i)\b(?:s0*{season}|saison\s*{season}|season\s*{season})\b", ep.title):
                        ep.title = f"S{season:02d}E{ep.number:02d} — {ep.title}"

        parsed_rows.sort(key=lambda row: (row[0] if row[0] is not None else 0, row[2].number, row[1]))
        episodes = [row[2] for row in parsed_rows]

        version = base_version
        interpreted = await self.data_runtime.episodes(anime_url, soup, version)
        if interpreted is not None:
            episodes = interpreted

        if not episodes:
            has_button_players = bool(soup.select("div[id^='buttons_'] div[id], div[id^='player_']"))
            has_dooplay_players = bool(soup.select("#playeroptionsul li[data-post][data-nume]:not([data-nume='trailer'])"))
            if has_button_players:
                from urllib.parse import parse_qsl, urlencode, urlunparse
                parsed = urlparse(anime_url)
                params = dict(parse_qsl(parsed.query))
                params.setdefault("episode", "1")
                ep_url = urlunparse(parsed._replace(query=urlencode(params)))
                episodes = [
                    Episode(
                        number=1,
                        title=title or "Épisode 1",
                        version=version,
                        downloadPageUrl=ep_url,
                        playerUrl=ep_url,
                        thumbnailUrl=img_url,
                    )
                ]
            elif has_dooplay_players:
                episodes = [
                    Episode(
                        number=1,
                        title=title or "Épisode 1",
                        version=version,
                        downloadPageUrl=anime_url,
                        playerUrl=anime_url,
                        thumbnailUrl=img_url,
                    )
                ]
            elif (
                self.recipe.runtime.get("single_video")
                or "html5player.setVideo" in html
                or soup.select_one("video source[src], video[src]")
                or re.search(self.recipe.video_iframe_regex or r'<iframe[^>]*\ssrc=["\']([^"\']+)["\']', html, re.I)
            ):
                episodes = [
                    Episode(
                        number=1,
                        title=title or "Vidéo",
                        version=version,
                        downloadPageUrl=anime_url,
                        playerUrl=anime_url,
                        thumbnailUrl=img_url,
                    )
                ]

        related_seasons: List[AnimeResult] = []
        related_anime: List[AnimeResult] = []
        try:
            seen_seasons: set[str] = {anime_url}
            for s_el in _safe_select(
                soup,
                ".seasons-list a[href], .season-list a[href], #seasons-list a[href], "
                ".anime-seasons a[href], .rel-seasons a[href], .saisons a[href], "
                ".os-list a[href], .related-seasons a[href], .bixbox .ts-chl-collapsible-content a[href]",
            ):
                s_href = _join_base_url(self.base_url, (s_el.get("href") or "").strip())
                if not s_href or s_href in seen_seasons or s_href.startswith("#"):
                    continue
                s_title = (s_el.get("title") or s_el.get_text(" ", strip=True) or "").strip()
                if not s_title or len(s_title) > 120:
                    continue
                seen_seasons.add(s_href)
                s_img_el = s_el.select_one("img[src], img[data-src]")
                s_img = _join_base_url(
                    self.base_url,
                    (s_img_el.get("data-src") or s_img_el.get("src") or "").strip(),
                ) if s_img_el else img_url
                related_seasons.append(
                    AnimeResult(
                        id=str(hash(s_href))[-8:],
                        title=s_title,
                        imageUrl=s_img,
                        url=s_href,
                        type="Season",
                        source=self.source_id,
                    )
                )
                if len(related_seasons) >= 24:
                    break

            seen_rel: set[str] = {anime_url, *seen_seasons}
            for r_container in _safe_select(
                soup,
                ".related-anime, .recommendations, .similar-anime, .also-like, "
                "#related, .related-series, .listupd.related, .film_list-wrap",
            ):
                r_items = _safe_select(r_container, "article, .bs, .flw-item, .item, li, a[href]")
                for r_el in r_items:
                    r_link = r_el if r_el.name == "a" else r_el.select_one("a[href]")
                    if not r_link or not r_link.get("href"):
                        continue
                    r_href = _join_base_url(self.base_url, r_link.get("href"))
                    if not r_href or r_href in seen_rel or r_href.startswith("#"):
                        continue
                    r_img_el = r_el.select_one("img[src], img[data-src], img[data-lazy-src]")
                    r_title = _item_title(r_el, r_link, "h2, h3, h4, .tt, .title, .film-name", r_img_el)
                    if not r_title or len(r_title) > 140:
                        continue
                    r_img = _join_base_url(
                        self.base_url,
                        (r_img_el.get("data-src") or r_img_el.get("data-lazy-src") or r_img_el.get("src") or "").strip(),
                    ) if r_img_el else ""
                    if not r_img:
                        continue
                    seen_rel.add(r_href)
                    related_anime.append(
                        AnimeResult(
                            id=str(hash(r_href))[-8:],
                            title=r_title,
                            imageUrl=r_img,
                            url=r_href,
                            type="Suggestion",
                            source=self.source_id,
                        )
                    )
                    if len(related_anime) >= 20:
                        break
                if len(related_anime) >= 20:
                    break
        except Exception:
            pass

        return AnimeDetail(
            id=str(hash(anime_url))[-8:],
            title=title,
            imageUrl=img_url,
            synopsis=synopsis,
            genres=genres[:6],
            episodes=episodes,
            source=self.source_id,
            url=anime_url,
            version=version,
            relatedAnime=related_anime,
            relatedSeasons=related_seasons,
        )

    # -------------------------------------------------------------------------
    # Sources Vidéo & Hébergeurs
    # -------------------------------------------------------------------------

    async def _resolve_player_url(self, link: str) -> str:
        if not link or not is_safe_url(link):
            return ""
        parsed = urlparse(link)
        if parsed.path.rstrip("/") != "/api/lien.php":
            return link
        from urllib.parse import parse_qs, urlencode
        params = parse_qs(parsed.query)
        lid = (params.get("l") or [""])[0].strip()
        jeton = (params.get("j") or [""])[0].strip()
        page = (params.get("page") or [""])[0].strip()
        if not lid:
            return ""
        base_api = f"{parsed.scheme}://{parsed.netloc}/api/lien.php"

        async def _call_lien_api(token_value: str) -> Dict[str, Any]:
            if not token_value:
                return {}
            target = f"{base_api}?{urlencode({'j': token_value, 'l': lid})}"
            raw = await self._fetch_html(target)
            if not raw:
                return {}
            try:
                payload = json.loads(raw)
                return payload if isinstance(payload, dict) else {}
            except ValueError:
                return {}

        if not jeton and page and is_safe_url(page):
            page_html = await self._fetch_html(page)
            jeton, _ = self.data_runtime.extract_lien_context(page_html)

        data = await _call_lien_api(jeton)
        if data.get("erreur") == "expire" and page and is_safe_url(page):
            page_html = await self._fetch_html(page)
            fresh_jeton, _ = self.data_runtime.extract_lien_context(page_html)
            if fresh_jeton and fresh_jeton != jeton:
                data = await _call_lien_api(fresh_jeton)

        target_url = str(data.get("u") or "").strip()
        return target_url if target_url.startswith(("http://", "https://")) and is_safe_url(target_url) else ""

    async def get_episode_sources(self, play_url: str) -> List[Dict[str, Any]]:
        if not is_safe_url(play_url):
            return []

        ok, jvm_res = await self._try_jvm("get_episode_sources", play_url)
        if ok and jvm_res:
            return jvm_res

        from urllib.parse import parse_qs, unquote_plus
        fragment = parse_qs(urlparse(play_url).fragment)
        if 'players' in fragment or 'servers' in fragment:
            raw = fragment.get('players', fragment.get('servers'))[0]
            players = json.loads(raw)
            links = players.values() if isinstance(players, dict) else players
            if not isinstance(players, (dict, list)) or len(players) > 100:
                raise ValueError('Invalid recipe player list')
            results = []
            for link in links:
                if not isinstance(link, str) or not is_safe_url(link):
                    continue
                resolved_link = await self._resolve_player_url(link)
                if not resolved_link:
                    continue
                extractor = extractor_registry.find_extractor(resolved_link)
                results.append(self.data_runtime.stream(resolved_link, extractor.name if extractor else 'Player'))
            return results
        play_url = await self._resolve_player_url(play_url)
        if not play_url:
            return []
        interpreted = await self.data_runtime.players(play_url)
        if interpreted is not None:
            return interpreted
        if self.api_interpreter is not None:
            api_sources = await self.api_interpreter.fetch_episode_sources(play_url)
            if api_sources:
                return api_sources

        self._require_desktop_supported()

        # 2. Si l'URL de lecture est déjà un lien d'intégration vidéo direct via le hub d'extracteurs
        matched_ext = extractor_registry.find_extractor(play_url)
        if matched_ext:
            return [{
                "name": f"{self.name} - {matched_ext.name}",
                "server": matched_ext.name,
                "url": play_url,
                "quality": "HD",
                "format": "embed",
            }]

        html = await self._fetch_html(play_url)
        if not html:
            return []

        sources: List[Dict[str, Any]] = []

        # 1. Détection des balises iframe vidéo + options encodées base64 (Themesia/WordPress) + attributs data-video/data-embed
        import base64
        regex = self.recipe.video_iframe_regex or r'<iframe[^>]*\ssrc=["\']([^"\']+)["\']'
        iframes = [u for u in re.findall(regex, html, re.IGNORECASE) if isinstance(u, str) and u.strip()]
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup.select("iframe[src], iframe[data-src], iframe[data-lazy-src], iframe[data-litespeed-src]"):
            cand = tag.get("src") or tag.get("data-src") or tag.get("data-lazy-src") or tag.get("data-litespeed-src")
            if isinstance(cand, str) and cand.strip():
                iframes.append(cand.strip())
        for el in soup.select("[data-video], [data-embed], [data-iframe], [data-player-url], select.mirror option[value], .mirror option[value], .server-item[data-src]"):
            for attr in ("data-video", "data-embed", "data-iframe", "data-player-url", "data-src", "value"):
                raw_val = el.get(attr)
                if not isinstance(raw_val, str) or not raw_val.strip():
                    continue
                val = raw_val.strip()
                if val.startswith(("http://", "https://", "//")):
                    iframes.append(val)
                elif len(val) >= 16 and re.fullmatch(r"[A-Za-z0-9+/=_-]+", val):
                    try:
                        padded = val + "=" * (-len(val) % 4)
                        decoded = base64.b64decode(padded).decode("utf-8", errors="ignore")
                        if "<iframe" in decoded.lower():
                            for dec_url in re.findall(r'src=["\']([^"\']+)["\']', decoded, re.I):
                                if dec_url.strip():
                                    iframes.append(dec_url.strip())
                        elif decoded.strip().startswith(("http://", "https://", "//")):
                            iframes.append(decoded.strip())
                    except Exception:
                        pass
        for ld_script in soup.select("script[type='application/ld+json']"):
            try:
                ld_data = json.loads(ld_script.string or "")
                ld_items = ld_data if isinstance(ld_data, list) else [ld_data]
                for item in ld_items:
                    if not isinstance(item, dict):
                        continue
                    for k in ("embedUrl", "contentUrl"):
                        v = item.get(k)
                        if isinstance(v, str) and v.strip().startswith(("http://", "https://")):
                            iframes.append(v.strip())
            except Exception:
                pass
        for player in soup.select("#playeroptionsul li[data-post][data-nume]"):
            if player.get("data-nume") == "trailer":
                continue
            from urllib.parse import urlencode
            endpoint = _join_base_url(self.base_url, f"/wp-json/dooplayer/v1/post/{player['data-post']}")
            embed = ""
            try:
                payload = await self._fetch_html(endpoint + "?" + urlencode({"type": player.get("data-type", "tv"), "source": player["data-nume"]}))
                embed = (json.loads(payload).get("embed_url") or "") if isinstance(payload, str) else ""
            except Exception:
                try:
                    ajax_url = _join_base_url(self.base_url, "/wp-admin/admin-ajax.php")
                    payload = await self._fetch_html(
                        ajax_url,
                        method="POST",
                        data={
                            "action": "doo_player_ajax",
                            "post": player["data-post"],
                            "nume": player["data-nume"],
                            "type": player.get("data-type", "tv"),
                        },
                    )
                    embed = (json.loads(payload).get("embed_url") or "") if isinstance(payload, str) else ""
                except Exception:
                    continue
            if isinstance(embed, str) and embed.startswith("<"):
                tag = BeautifulSoup(embed, "html.parser").find("iframe")
                embed = (tag.get("src") or tag.get("data-src") or "") if tag else ""
            if isinstance(embed, str) and embed.strip():
                iframes.append(embed.strip())

        # 2. Détection d'hébergeurs vidéo via les extracteurs actifs ou le nom de domaine
        for iframe_url in dict.fromkeys(iframes):
            if not isinstance(iframe_url, str) or not iframe_url.strip():
                continue
            iframe_url = iframe_url.strip()
            if not _is_usable_video_iframe(iframe_url):
                continue
            if iframe_url.startswith("//"):
                iframe_url = "https:" + iframe_url
            elif not iframe_url.startswith("http"):
                iframe_url = urljoin(play_url, iframe_url)

            # Identification du nom de l'hébergeur
            matched_ext = extractor_registry.find_extractor(iframe_url)
            if matched_ext:
                host_name = matched_ext.name
            else:
                host_name = "Lecteur Externe"
                i_domain = urlparse(iframe_url).netloc.lower()
                for k_domain, s_name in KNOWN_EMBED_HOSTS.items():
                    if k_domain in i_domain:
                        host_name = s_name
                        break
                else:
                    host_name = i_domain.replace("www.", "").split(".")[0].capitalize()

            sources.append({
                "name": f"{self.name} - {host_name}",
                "server": host_name,
                "url": iframe_url,
                "quality": "HD",
                "format": "iframe",
            })

        # 3. Si aucun iframe trouvé mais que la page contient des flux vidéo / sources directs
        if not sources:
            seen_direct: set[str] = set()
            for label, fmt, pat in (
                ("HLS", "hls", r"html5player\.setVideoHLS\(\s*['\"](https?://[^'\"]+)['\"]\s*\)"),
                ("High", "mp4", r"html5player\.setVideoUrlHigh\(\s*['\"](https?://[^'\"]+)['\"]\s*\)"),
                ("Low", "mp4", r"html5player\.setVideoUrlLow\(\s*['\"](https?://[^'\"]+)['\"]\s*\)"),
            ):
                for m_url in re.findall(pat, html):
                    if m_url not in seen_direct and is_safe_url(m_url, require_dns=False):
                        seen_direct.add(m_url)
                        sources.append({
                            "name": f"{self.name} - {label}",
                            "server": label if fmt == "hls" else "Direct",
                            "url": m_url,
                            "quality": label,
                            "format": fmt,
                        })
            m_m3u8 = (
                re.findall(r'sources:\s*\[\s*\{\s*file:\s*["\']([^"\']+)["\']', html)
                or re.findall(r'file:\s*["\'](https?://[^"\']+\.m3u8[^"\']*)["\']', html)
                or [u.replace("\\/", "/") for u in re.findall(r'https?:\\?/\\?/[^"\'\s<>]+\.m3u8[^"\'\s<>]*', html)]
            )
            for m_url in set(m_m3u8):
                if m_url in seen_direct:
                    continue
                seen_direct.add(m_url)
                sources.append({
                    "name": f"{self.name} - HLS",
                    "server": "HLS",
                    "url": m_url,
                    "quality": "HD",
                    "format": "hls",
                })
            m_mp4 = re.findall(r'<video[^>]*src=["\']([^"\']+\.mp4[^"\']*)["\']', html) or re.findall(r'<source[^>]*src=["\']([^"\']+\.mp4[^"\']*)["\']', html)
            for mp4_url in set(m_mp4):
                full_mp4 = urljoin(play_url, mp4_url)
                if full_mp4 in seen_direct:
                    continue
                seen_direct.add(full_mp4)
                sources.append({
                    "name": f"{self.name} - MP4",
                    "server": "Direct",
                    "url": full_mp4,
                    "quality": "HD",
                    "format": "mp4",
                })

        return sources
