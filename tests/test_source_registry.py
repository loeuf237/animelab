"""A04: same identities and real capabilities across source entry points."""
from types import SimpleNamespace
from unittest.mock import AsyncMock
import asyncio

import pytest

from animelab.api_errors import APIProblem
from animelab.models.anime import AnimeResult,AnimeDetail,Episode
from animelab.services.extensions.aniyomi.container import AniyomiContainerSource
from animelab.services.extensions.aniyomi.dex_parser import SourceRecipe
from animelab.services.sources.registry import SourceProvider,SourceRegistry
from animelab.services.sources.catalogue import SourceCatalogueService
from animelab.routers import anime as router


def provider(sid):
    base=f'https://{sid}.example'
    return SimpleNamespace(base_url=base,name=sid,lang='en',
        search_anime=AsyncMock(return_value=[AnimeResult(id='1',title='Series',url=base+'/series',source='cached')]),
        get_latest_releases=AsyncMock(return_value=[AnimeResult(id='1',title='Series',url=base+'/series')]),
        get_anime_detail=AsyncMock(return_value=AnimeDetail(title='Series',url=base+'/series',episodes=[Episode(number=1,title='One')])) )


@pytest.mark.asyncio
@pytest.mark.parametrize('sid',['french-manga','voir-anime','animepahe','installed.extension'])
async def test_all_source_entry_points_share_the_registry_without_mutating_provider_cache(sid,monkeypatch):
    natives={key:provider(key) for key in ('french-manga','voir-anime','animepahe')}
    extension=provider('installed.extension');extension.pkg='installed.extension'
    extensions=SimpleNamespace(get_enabled_container_sources=lambda:[extension],
        get_container_source_by_id=lambda key:extension if key==extension.pkg else None)
    registry=SourceRegistry(natives,extensions)
    monkeypatch.setattr(router,'source_registry',registry)
    monkeypatch.setattr('animelab.services.sources.catalogue.source_registry',registry)
    monkeypatch.setattr(router.library_service,'get_all_favorites',lambda:[])
    monkeypatch.setattr(router.library_service,'get_history',lambda:[])
    registered=registry.get(sid)
    assert isinstance(registered.service,SourceProvider)
    search=await router.search_api('series',sid,True)
    feed=await router.api_source_feed(sid)
    detail=await SourceCatalogueService().provider(sid).get_anime_detail(registered.base_url+'/series')
    home=await router.api_home_feed()
    assert search['results'][0].source==sid
    assert feed['source']==sid and feed['releases'][0].source==sid
    assert detail.source==sid and home['latestReleases'][sid][0]['source']==sid
    assert registered.service.search_anime.return_value[0].source=='cached'


@pytest.mark.asyncio
async def test_unknown_or_disabled_source_never_falls_back_and_capabilities_do_not_invent_popularity():
    generic=AniyomiContainerSource(SourceRecipe(pkg='generic',name='Generic',base_url='https://generic.example',
        search_selector='article',episode_list_selector='.episode',latest_selector='article',supports_latest=False))
    active={'generic':generic}
    extensions=SimpleNamespace(get_enabled_container_sources=lambda:list(active.values()),get_container_source_by_id=active.get)
    registry=SourceRegistry({'french-manga':provider('french-manga')},extensions)
    registered=registry.get('generic')
    assert registered.capabilities.search and registered.capabilities.detail
    assert not registered.capabilities.latest and not registered.capabilities.popular and not registered.capabilities.catalogue
    generic.get_latest_releases=AsyncMock()
    with pytest.raises(APIProblem): await registered.get_latest_releases()
    generic.get_latest_releases.assert_not_called()
    active.clear()
    for sid in ('generic','missing'):
        with pytest.raises(APIProblem) as failure: registry.get(sid)
        assert failure.value.status==404
    assert registry.detect('https://french-manga.example.evil.invalid/series','missing')=='missing'


def test_explicit_apk_identity_wins_over_another_provider_on_the_same_domain():
    native = provider('voir-anime')
    native.base_url = 'https://voiranime.example'
    apk = provider('voiranime-apk')
    apk.base_url = native.base_url
    apk.pkg = 'fixture.voiranime'
    apk.source_id = 'aniyomi:1152921504606846977'
    extensions = SimpleNamespace(get_enabled_container_sources=lambda: [apk],
        get_container_source_by_id=lambda sid: apk if sid == apk.pkg else None)
    registry = SourceRegistry({'voir-anime': native}, extensions)
    assert registry.detect(native.base_url+'/series', apk.source_id) == apk.source_id
    assert registry.detect(native.base_url+'/series', apk.pkg) == apk.source_id
    assert registry.detect(native.base_url+'/series', 'voir-anime') == 'voir-anime'
    assert registry.detect('https://voiranime.example.evil.invalid/series', apk.source_id) == apk.source_id


@pytest.mark.asyncio
@pytest.mark.parametrize('selection', ['specific', 'all'])
@pytest.mark.parametrize('runtime,delay,succeeds', [('android-apk', .2, True),
    ('recipe', .2, False), ('android-apk', 2, False)])
async def test_apk_search_can_finish_season_expansion_and_still_has_a_deadline(monkeypatch,selection,runtime,delay,succeeds):
    source=provider('fixture')
    source.pkg='fixture.extension'
    source.source_id='aniyomi:6170936930338275444' if runtime=='android-apk' else 'fixture.extension'
    source.runtime=runtime
    source.supports_latest=True
    cancelled=False
    async def search(query):
        nonlocal cancelled
        try:
            await asyncio.sleep(delay)
            return [AnimeResult(id='season1',title='Bleach Saison 1',url=source.base_url+'/season1')]
        except asyncio.CancelledError:
            cancelled=True
            raise
    source.search_anime=search
    extensions=SimpleNamespace(get_enabled_container_sources=lambda:[source],get_container_source_by_id=lambda key:source)
    monkeypatch.setattr(router,'source_registry',SourceRegistry(natives={},extensions=extensions))
    # Scale wall time while exercising real wait_for cancellation and cleanup.
    wait_for=asyncio.wait_for
    async def scaled_wait_for(work,timeout):
        return await wait_for(work,timeout=timeout/100)
    monkeypatch.setattr(router.asyncio,'wait_for',scaled_wait_for)
    result=await router.search_api('Bleach',source.source_id if selection=='specific' else 'all',True)
    assert bool(result['results']) is succeeds
    assert bool(result['errors']) is not succeeds
    assert cancelled is not succeeds


@pytest.mark.asyncio
async def test_native_search_keeps_timeout_code_without_calling_it_a_site_challenge(monkeypatch):
    apk = provider('fixture')
    apk.pkg = 'fixture.extension'
    apk.source_id = 'aniyomi:1152921504606846977'
    apk.runtime = 'android-apk'
    apk.supports_latest = True
    apk.search_anime = AsyncMock(side_effect=APIProblem('extension_runtime_timeout',status=504,category='internal'))
    registry = SourceRegistry(natives={},extensions=SimpleNamespace(get_enabled_container_sources=lambda:[apk],get_container_source_by_id=lambda sid:apk))
    monkeypatch.setattr(router,'source_registry',registry)
    result = await router.search_api('series',apk.source_id,True)
    assert result['challenges'] == []
    assert result['errors'][0]['code'] == 'extension_runtime_timeout'
    assert result['errors'][0]['message'] == 'L’extension a dépassé le délai autorisé pour cette opération.'
