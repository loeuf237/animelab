"""Typed source boundary shared by search, details, feeds, catalogue and tracking."""
from dataclasses import dataclass
import time
import asyncio
from pathlib import Path
from urllib.parse import urlparse

from animelab.core.diagnostics import telemetry, domain
from animelab.errors import APIProblem
from animelab.models.anime import AnimeResult, AnimeDetail
from animelab.ports.source import SourceProvider
from animelab.services.extensions.aniyomi.dex_parser import SourceRecipe


def source_identity(service, fallback):
    value = getattr(service, 'source_id', None)
    return value if isinstance(value, str) and value else fallback


@dataclass(frozen=True)
class SourceCapabilities:
    search: bool
    detail: bool
    latest: bool
    popular: bool = False
    catalogue: bool = False
    featured: bool = False
    multi_tags: bool = False

    def views(self) -> list[dict[str, str]]:
        labels = {
            'latest': 'Dernières sorties',
            'popular': 'Populaires',
            'featured': 'Coups de cœur',
            'catalogue': 'Catalogue',
            'search': 'Recherche',
        }
        return [{'id': mode, 'label': label} for mode, label in labels.items() if getattr(self, mode)]


@dataclass(frozen=True)
class RegisteredSource:
    id: str
    name: str
    language: str
    imported: bool
    service: SourceProvider
    capabilities: SourceCapabilities

    @property
    def base_url(self) -> str:
        return self.service.base_url

    def require(self, operation: str) -> None:
        if not getattr(self.capabilities, operation, False):
            raise APIProblem('source_operation_unsupported', status=400, category='validation')

    async def search_anime(self, query: str) -> list[AnimeResult]:
        self.require('search')
        return self._identify(await self.observe("search", self.service.search_anime(query)))

    async def get_latest_releases(self) -> list[AnimeResult]:
        self.require('latest')
        return self._identify(await self.observe("latest", self.service.get_latest_releases()))

    async def get_popular_anime(self, page: int = 1) -> list[AnimeResult]:
        self.require('popular')
        fn = getattr(self.service, 'get_popular_anime', None)
        if fn is None:
            raise APIProblem('source_operation_unsupported', status=400, category='validation')
        return self._identify(await self.observe("popular", fn(page=page)))

    async def get_anime_detail(self, url: str) -> AnimeDetail | None:
        self.require('detail')
        detail = await self.observe("detail", self.service.get_anime_detail(url))
        if detail is not None:
            detail = detail.model_copy(deep=True, update={'source': self.id})
        return detail

    async def observe(self, operation, work):
        from animelab.services.extensions.observability import extension_observability
        started = time.monotonic()
        revision = getattr(self.service, '_diagnostics_recipe_revision', None)
        error = None
        count = 0
        try:
            result = await work
            count = (
                len(result.episodes)
                if isinstance(result, AnimeDetail)
                else len(result['results'])
                if isinstance(result, dict) and isinstance(result.get('results'), list)
                else len(result)
                if result is not None
                else 0
            )
            return result
        except BaseException as exc:
            error = exc
            raise
        finally:
            duration = (time.monotonic() - started) * 1000
            telemetry.event(
                'source_request',
                source=self.id,
                domain=domain(self.base_url),
                operation=operation,
                durationMs=duration,
                status='failed' if error else 'completed',
                count=count,
            )
            if self.imported and not isinstance(error, asyncio.CancelledError):
                try:
                    path = getattr(self.service, '_diagnostics_db_path', None)
                    extension_observability.record(
                        self.id,
                        operation,
                        count=count,
                        error=error,
                        duration_ms=duration,
                        db_path=path if isinstance(path, (str, Path)) else None,
                        base_url=self.base_url,
                        recipe_revision=revision if isinstance(revision, int) else None,
                    )
                except Exception:
                    telemetry.event('extension_health_unavailable', source=self.id, operation=operation)

    def _identify(self, items: list[AnimeResult]) -> list[AnimeResult]:
        return [item.model_copy(update={'source': self.id}) for item in items or []]

    def descriptor(self) -> dict:
        views = list(self.capabilities.views())
        recipe = getattr(self.service, 'recipe', None)
        if isinstance(recipe, SourceRecipe) and recipe.custom_feeds:
            existing_ids = {v['id'] for v in views}
            for feed in recipe.custom_feeds:
                fid = f"feed:{feed.get('id')}"
                if feed.get('id') and feed.get('label') and fid not in existing_ids:
                    views.append({'id': fid, 'label': feed['label']})
                    existing_ids.add(fid)
        icon_url = str(getattr(self.service, 'icon_url', '') or '')
        proxy_images = bool(getattr(self.service, 'proxy_images', False))
        raw_domains = list(getattr(self.service, 'domains', ()) or ())
        media_domains = list(getattr(self.service, 'media_domains', ()) or ())
        base_host = (urlparse(self.base_url or '').hostname or '').lower()
        all_domains = list(dict.fromkeys([d for d in [base_host, *raw_domains, *media_domains] if d]))
        return {
            'id': self.id,
            'name': self.name,
            'baseUrl': self.base_url,
            'iconUrl': icon_url,
            'proxyImages': proxy_images,
            'domains': all_domains,
            'lang': self.language,
            'type': 'imported' if self.imported else 'native',
            'runtime': getattr(self.service, 'runtime', '') or ('native' if not self.imported else 'recipe'),
            'isEnabled': True,
            'views': views,
            'multiTags': self.capabilities.multi_tags,
            'capabilities': {key: getattr(self.capabilities, key) for key in self.capabilities.__dataclass_fields__},
        }


class SourceRegistry:
    def __init__(self, natives=None, extensions=None, seanime=None):
        self._natives = natives
        self._extensions = extensions
        self._seanime = seanime

    def seanime(self):
        if self._seanime is not None:
            return self._seanime
        if self._extensions is not None:
            return None
        from animelab.services.extensions.seanime.service import seanime_service
        return seanime_service

    def natives(self) -> dict[str, SourceProvider]:
        if self._natives is not None:
            return self._natives
        from animelab.services.sources.plugins import native_plugin_manager

        return native_plugin_manager.get_active_sources()

    def extensions(self):
        if self._extensions is not None:
            return self._extensions
        from animelab.services.extensions.service import extension_service
        return extension_service

    def describe(self, source_id: str, service: SourceProvider) -> RegisteredSource:
        runtime_name = getattr(service, 'runtime', '')
        in_natives = source_id in self.natives()
        imported = (not in_natives) and runtime_name not in ('sdk-json', 'sdk-python')
        recipe = getattr(service, 'recipe', None)
        explicit_caps = getattr(service, 'capabilities', None)
        if explicit_caps is not None and not isinstance(explicit_caps, dict):
            capabilities = SourceCapabilities(
                search=bool(getattr(explicit_caps, 'search', True)),
                detail=bool(getattr(explicit_caps, 'detail', True)),
                latest=bool(getattr(explicit_caps, 'latest', True)),
                popular=bool(getattr(explicit_caps, 'popular', False)),
                catalogue=bool(getattr(explicit_caps, 'catalogue', False)),
                featured=bool(getattr(explicit_caps, 'featured', False)),
                multi_tags=bool(getattr(explicit_caps, 'multi_tags', False)),
            )
        elif imported and runtime_name == 'android-apk':
            capabilities = SourceCapabilities(
                search=True, detail=True, latest=service.supports_latest,
                popular=True, catalogue=True, multi_tags=True,
            )
        elif imported and runtime_name == 'seanime':
            capabilities = SourceCapabilities(
                search=True, detail=True, latest=False,
                popular=False, catalogue=False, multi_tags=False,
            )
        elif isinstance(recipe, SourceRecipe):
            api_catalogue = bool(recipe.runtime.get('catalogue'))
            popular = bool(
                (recipe.popular_request_path and recipe.popular_selector)
                or api_catalogue
            )
            has_filters = bool(recipe.filter_tags or recipe.filter_orders or recipe.filter_groups)
            capabilities = SourceCapabilities(
                search=bool(api_catalogue or recipe.runtime.get('search') or recipe.search_selector),
                detail=bool(api_catalogue or recipe.runtime.get('episodes') or recipe.runtime.get('single_video') or recipe.episode_list_selector),
                latest=bool(recipe.supports_latest and (api_catalogue or recipe.latest_selector or recipe.popular_selector)),
                popular=popular,
                catalogue=bool(api_catalogue or popular or has_filters),
                featured=bool(recipe.custom_feeds),
                multi_tags=bool(api_catalogue or recipe.multi_tags),
            )
        else:
            capabilities = SourceCapabilities(
                search=True,
                detail=True,
                latest=True,
                popular=hasattr(service, 'get_popular_anime'),
                catalogue=not imported,
                featured=False,
                multi_tags=False,
            )
        return RegisteredSource(
            source_id,
            getattr(service, 'name', None) or source_id,
            getattr(service, 'lang', 'fr'),
            imported,
            service,
            capabilities,
        )

    def all(self) -> list[RegisteredSource]:
        providers = dict(self.natives())
        providers.update({source_identity(source, source.pkg): source for source in self.extensions().get_enabled_container_sources()})
        seanime_svc = self.seanime()
        if seanime_svc is not None:
            providers.update({source.source_id: source for source in seanime_svc.get_enabled_sources()})
        return [self.describe(sid, service) for sid, service in providers.items()]

    def default_source_id(self) -> str:
        natives = self.natives()
        if natives:
            return next(iter(natives.keys()))
        providers = self.all()
        return providers[0].id if providers else ''

    def get(self, source_id: str) -> RegisteredSource:
        source_id = (source_id or '').strip().lower()
        if not source_id:
            source_id = self.default_source_id()
        service = self.natives().get(source_id) if source_id else None
        if service is None and source_id and self._natives is None:
            from animelab.services.sources.plugins import native_plugin_manager

            service = native_plugin_manager.get_source_by_id(source_id, include_disabled=True)
        if service is None and source_id:
            service = self.extensions().get_container_source_by_id(source_id)
        if service is None and source_id:
            seanime_svc = self.seanime()
            if seanime_svc is not None:
                service = seanime_svc.get_source_by_id(source_id)
        if service is None:
            raise APIProblem('source_not_found', status=404, category='not_found')
        return self.describe(source_identity(service, source_id), service)

    def normalize_url(self, url: str) -> str:
        if not url or not isinstance(url, str):
            return url
        current = url
        for provider in self.all():
            fn = getattr(provider.service, 'normalize_url', None)
            if callable(fn):
                try:
                    updated = fn(current)
                    if isinstance(updated, str) and updated:
                        current = updated
                except Exception:
                    continue
        return current

    def detect(self, url: str, fallback: str = '') -> str:
        host = (urlparse(url).hostname or '').lower()
        if not host:
            return fallback or self.default_source_id()
        providers = self.all()
        preferred_id = (fallback or '').strip().lower()
        if preferred_id and not any(provider.id == preferred_id for provider in providers):
            resolve_alias = getattr(self.extensions(), 'get_container_source_by_id', None)
            selected = resolve_alias(preferred_id) if resolve_alias is not None else None
            if selected is not None:
                preferred_id = source_identity(selected, preferred_id)
        providers.sort(key=lambda provider: provider.id != preferred_id)
        for provider in providers:
            matches_fn = getattr(provider.service, 'matches_url', None)
            if callable(matches_fn):
                try:
                    if matches_fn(url):
                        return provider.id
                except Exception:
                    pass
            extra_domains = list(getattr(provider.service, 'domains', ()) or ())
            media_domains = list(getattr(provider.service, 'media_domains', ()) or ())
            allowed_fn = getattr(provider.service, 'get_allowed_domains', None)
            allowed_domains = list(allowed_fn() or ()) if callable(allowed_fn) else []
            domains = [urlparse(provider.base_url or '').hostname or ''] + extra_domains + media_domains + allowed_domains
            if any(d and (host == d or host.endswith('.' + d)) for d in domains):
                return provider.id
        return fallback or self.default_source_id()


source_registry = SourceRegistry()
