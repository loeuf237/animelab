"""Source failures must remain distinguishable from a successful empty catalogue."""
from unittest.mock import AsyncMock
from types import SimpleNamespace

import httpx
import pytest

from animelab.models.anime import AnimeResult
from animelab.routers import anime as router
from animelab.services.extensions.service import extension_service
from animelab.services.network.http import VerificationRequired
from animelab.services.sources.registry import source_registry
from animelab.services.extensions.aniyomi.container import AniyomiContainerSource
from animelab.services.extensions.aniyomi.dex_parser import SourceRecipe


@pytest.mark.asyncio
async def test_home_feed_reports_protections_and_loads_more_than_four_extensions(monkeypatch):
    challenge = VerificationRequired('https://blocked-native.example/api?m=airing')
    blocked_native = SimpleNamespace(
        name='BlockedNative',
        lang='en',
        base_url='https://blocked-native.example',
        get_latest_releases=AsyncMock(side_effect=challenge),
    )
    ok_native = SimpleNamespace(
        name='OkNative',
        lang='fr',
        base_url='https://ok-native.example',
        get_latest_releases=AsyncMock(return_value=[]),
    )
    monkeypatch.setattr(
        source_registry,
        '_natives',
        {'ok-native': ok_native, 'blocked-native': blocked_native},
    )
    extensions = [SimpleNamespace(pkg=f'ext{i}', name=f'Extension {i}', base_url=f'https://ext{i}.example',
        get_latest_releases=AsyncMock(return_value=[AnimeResult(id=str(i),title=f'Anime {i}',url=f'https://ext{i}.example/anime')])) for i in range(6)]
    extensions[1].get_latest_releases.side_effect = VerificationRequired('https://ext1.example/latest')
    extensions[2].get_latest_releases.side_effect = TimeoutError()
    monkeypatch.setattr(extension_service, 'get_enabled_container_sources', lambda: extensions)
    monkeypatch.setattr(router.library_service, 'get_all_favorites', lambda: [])
    monkeypatch.setattr(router.library_service, 'get_history', lambda: [])
    feed = await router.api_home_feed()
    assert feed['latestReleases']['ext5'][0]['title'] == 'Anime 5'
    assert {item['source'] for item in feed['challenges']} == {'blocked-native', 'ext1'}
    assert feed['challenges'][0]['url'] == challenge.url
    assert feed['errors'][0]['source'] == 'ext2'
    assert all(ext.get_latest_releases.await_count == 1 for ext in extensions)


@pytest.mark.asyncio
async def test_extension_request_failure_is_not_an_empty_catalogue(monkeypatch):
    from animelab.services.extensions.aniyomi import container as aniyomi_container
    source = AniyomiContainerSource(SourceRecipe(pkg='test', base_url='https://source.example'))
    client = SimpleNamespace(request=AsyncMock(side_effect=httpx.ConnectError('offline')))
    class Context:
        async def __aenter__(self): return client
        async def __aexit__(self, *args): pass
    monkeypatch.setattr(aniyomi_container.source_http, 'async_client', lambda **kwargs: Context())
    with pytest.raises(httpx.ConnectError):
        await source.get_latest_releases()


def test_manual_retry_keeps_blocked_state_until_transport_accepts(monkeypatch):
    import threading
    from fastapi.testclient import TestClient
    from run import app
    from animelab.services.network import http as transport_module
    url = 'https://source.example/search?q=one'
    state = SimpleNamespace(condition=threading.RLock(), blocked_url=url, generation=0, last_error='challenge')
    get = AsyncMock(side_effect=VerificationRequired(url))
    transport = SimpleNamespace(state=lambda target: state, async_client=lambda: SimpleNamespace(get=get))
    monkeypatch.setattr(transport_module, 'source_http', transport)
    client = TestClient(app)
    first = client.post('/api/network/recheck', json={'domain': 'source.example'})
    assert first.status_code == 409 and first.json()['url'] == url
    assert state.blocked_url == url
    get.side_effect = None
    get.return_value = httpx.Response(200, json={'data': []}, request=httpx.Request('GET', url))
    assert client.post('/api/network/recheck', json={'domain': 'source.example'}).status_code == 200
    assert state.blocked_url is None and state.last_error is None and state.generation == 1
    # Further retries do not invent another URL or make an unnecessary request.
    assert client.post('/api/network/recheck', json={'domain': 'source.example'}).status_code == 200
    assert get.await_count == 2


@pytest.mark.asyncio
async def test_imported_voiranime_old_recipe_reads_current_cards(monkeypatch):
    source = AniyomiContainerSource(SourceRecipe(pkg='imported.voiranime', base_url='https://voiranime.cx',
        search_selector='div.c-tabs-item__content, article', popular_selector='div.c-tabs-item__content, article'))
    monkeypatch.setattr(source, '_fetch_html', AsyncMock(return_value='<div class="page-item-detail video"><div class="post-title"><h3 class="h5"><a href="/anime/one/">One</a></h3></div><img src="/one.jpg"></div>'))
    results = await source.get_latest_releases()
    assert results[0].title == 'One' and results[0].source == source.pkg
    legacy = AniyomiContainerSource(SourceRecipe(pkg='legacy.voiranime', base_url='https://voir-anime.to',
        search_selector='div.c-tabs-item__content, article', popular_selector='div.c-tabs-item__content, article'))
    assert '.page-item-detail.video' in legacy.recipe.popular_selector
    custom = AniyomiContainerSource(SourceRecipe(pkg='custom.voiranime', base_url=source.base_url, latest_selector='.custom-card'))
    assert custom.recipe.latest_selector == '.custom-card'
