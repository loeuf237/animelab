from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from run import app
from animelab.models.anime import AnimeResult
from animelab.services.sources.catalogue import SourceCatalogueService, CatalogueError
from animelab.services.sources.registry import source_registry
from animelab.services.network.http import VerificationRequired
from animelab.services.extensions.aniyomi.container import AniyomiContainerSource
from animelab.services.extensions.aniyomi.dex_parser import SourceRecipe
from animelab.services.extensions.service import extension_service
from animelab.services.extensions.seanime.service import seanime_service


@pytest.mark.parametrize('endpoint', ['catalogue?mode=search&q=bleach', 'filters'])
@pytest.mark.parametrize('failure,code,status', [
    ('dns', 'network_dns', 502), ('tls', 'network_tls', 502),
    ('timeout', 'network_timeout', 502), ('geo', 'geo_blocked', 502),
    ('rate', 'rate_limited', 429), ('challenge', 'verification_required', 409),
])
def test_catalogue_preserves_source_failure_details(monkeypatch, endpoint, failure, code, status):
    from animelab.routers.sources import source_catalogue
    from animelab.services.network.http import SourceNetworkError, RateLimited
    url = 'https://source.example/catalogue/?s=bleach'
    response = httpx.Response(403 if failure == 'geo' else 429, request=httpx.Request('GET', url))
    response.extensions['animelab_geo_blocked'] = failure == 'geo'
    if failure == 'challenge':
        error = VerificationRequired(url)
    elif failure == 'rate':
        error = RateLimited(response, 60)
    elif failure == 'geo':
        error = httpx.HTTPStatusError('Refused', request=response.request, response=response)
    else:
        error = SourceNetworkError('Source transport failed', failure, url)
    monkeypatch.setattr(source_catalogue, 'browse' if endpoint.startswith('catalogue') else 'filters',
                        AsyncMock(side_effect=error))
    result = TestClient(app).get('/api/sources/test/' + endpoint)
    assert result.status_code == status
    assert result.json()['code'] == code
    if failure == 'rate':
        assert result.headers['Retry-After'] == '60'


@pytest.fixture
def providers(monkeypatch):
    alpha = SimpleNamespace(name='Alpha', lang='fr', base_url='https://alpha.example', search_anime=AsyncMock(return_value=[]))
    beta = SimpleNamespace(name='Beta', lang='fr', base_url='https://beta.example', search_anime=AsyncMock(return_value=[]))
    monkeypatch.setattr(source_registry, '_natives', {'alpha': alpha, 'beta': beta})
    monkeypatch.setattr(extension_service, 'get_enabled_container_sources', lambda: [])
    monkeypatch.setattr(extension_service, 'get_container_source_by_id', lambda sid: None)
    monkeypatch.setattr(seanime_service, 'get_enabled_sources', lambda: [])
    monkeypatch.setattr(seanime_service, 'get_source_by_id', lambda sid: None)
    return TestClient(app), alpha, beta


def test_global_search_keeps_results_and_exposes_challenges(providers, monkeypatch):
    client, alpha, beta = providers
    challenge = VerificationRequired('https://beta.example/?s=naruto')
    beta.search_anime.side_effect = challenge
    alpha.search_anime.return_value = [AnimeResult(id='1', title='Naruto', url='https://alpha.example/1')]
    response = client.get('/api/search', params={'q': 'naruto', 'source': 'all', 'include_challenges': 'true'})
    assert response.status_code == 200
    data = response.json()
    assert data['results'][0]['source'] == 'alpha'
    assert data['challenges'] == [{**challenge.to_dict(), 'source': 'beta'}]
    assert not data['errors']
    # Legacy callers must receive a real error rather than an empty result set.
    assert client.get('/api/search?q=naruto&source=all').status_code == 409


def test_targeted_search_challenge_and_cookie_validation_retry(providers, monkeypatch, tmp_path):
    client, _, beta = providers
    from curl_cffi.requests import Cookies
    from animelab.services.network.http import SourceHTTPService
    from animelab.services.network.verification.browser import BrowserVerificationService
    from animelab.routers import network
    import time
    url = 'https://source.example/search?q=naruto'
    class Session:
        def __init__(self, **kwargs): self.cookies = Cookies()
        def request(self, method, target, **kwargs):
            success = self.cookies.get('clearance') == 'verified'
            return httpx.Response(200 if success else 403, text='Naruto' if success else 'challenge',
                headers={'cache-control':'no-store', **({} if success else {'cf-mitigated':'challenge'})}, request=httpx.Request(method, target))
        def close(self): pass
    monkeypatch.setattr('animelab.services.network.http.is_safe_url', lambda target: target == url)
    transport = SourceHTTPService(storage=tmp_path, min_interval=0, session_factory=Session)
    browser = BrowserVerificationService(transport)
    browser._cdp = AsyncMock(return_value={'cookies':[{'name':'clearance','value':'verified','domain':'source.example'}]})
    browser.jobs['job'] = {'id':'job','domain':'source.example','url':url,'created':time.monotonic(), 'mode':'browser','window':None,'process':None}
    monkeypatch.setattr(network, 'browser_verification', browser)
    monkeypatch.setattr(network.download_manager, 'resume_verified_domain', lambda domain: 0)
    async def search(q):
        response = await transport.async_client().get(url)
        return [AnimeResult(id='1', title=response.text, url='https://source.example/anime/1')]
    monkeypatch.setattr(beta, 'search_anime', search)
    try:
        initial = client.get('/api/search?q=naruto&source=beta&include_challenges=true').json()
        assert initial['challenges'][0]['domain'] == 'source.example' and not initial['results']
        verified = client.post('/api/network/verification/job/complete')
        assert verified.status_code == 200 and verified.json()['domain'] == 'source.example'
        retried = client.get('/api/search?q=naruto&source=beta&include_challenges=true').json()
        assert not retried['challenges'] and retried['results'][0]['title'] == 'Naruto'
    finally: transport.close()


def test_unknown_source_does_not_search_another_catalogue(providers):
    client, alpha, _ = providers
    assert client.get('/api/search?q=naruto&source=missing').status_code == 404
    alpha.search_anime.assert_not_called()


@pytest.fixture
def catalogue(monkeypatch):
    alpha = SimpleNamespace(name='Alpha', lang='fr', base_url='https://alpha.example', search_anime=AsyncMock(return_value=[]))
    beta = SimpleNamespace(name='Beta', lang='fr', base_url='https://beta.example', search_anime=AsyncMock(return_value=[]))
    monkeypatch.setattr(source_registry, '_natives', {'alpha': alpha, 'beta': beta})
    service = SourceCatalogueService()
    monkeypatch.setattr(extension_service, 'get_visible_extensions', lambda: [])
    monkeypatch.setattr(extension_service, 'get_enabled_container_sources', lambda: [])
    monkeypatch.setattr(seanime_service, 'get_enabled_sources', lambda: [])
    monkeypatch.setattr(seanime_service, 'get_source_by_id', lambda sid: None)
    return service


def test_source_list_includes_compiled_extensions_only(catalogue, monkeypatch):
    enabled = AniyomiContainerSource(SourceRecipe(pkg='installed', name='Installed', base_url='https://installed.example', popular_request_path='/popular', popular_selector='article'))
    monkeypatch.setattr(extension_service, 'get_enabled_container_sources', lambda: [enabled])
    monkeypatch.setattr(extension_service, 'get_visible_extensions', lambda: [
        {'pkg':'available','name':'Available','lang':'fr','recipe_json':None},
        {'pkg':'disabled','name':'Disabled','lang':'fr','recipe_json':'{}'},
    ])
    sources = catalogue.sources()
    assert len(sources) == 5
    assert any(s['id'] == 'local' for s in sources)
    assert any(s['id'] == 'alpha' for s in sources)
    assert not any(s['id'] == 'available' for s in sources)
    assert next(s for s in sources if s['id'] == 'disabled')['isEnabled'] is False
    assert 'popular' in [v['id'] for v in next(s for s in sources if s['id'] == 'installed')['views']]
    assert 'popular' not in [view['id'] for source in sources if source['id']=='alpha' for view in source['views']]


@pytest.mark.asyncio
async def test_empty_search_does_not_request_the_site(catalogue, monkeypatch):
    fetch = AsyncMock()
    monkeypatch.setattr(catalogue, 'html', fetch)
    alpha = source_registry.natives()['alpha']
    page = await catalogue.browse('alpha', 'search')
    assert not page['results'] and page['nextCursor'] is None
    fetch.assert_not_called()
    alpha.search_anime.assert_not_called()


@pytest.mark.asyncio
async def test_recipe_popular_pagination_is_bound_to_criteria(catalogue, monkeypatch):
    source = AniyomiContainerSource(SourceRecipe(pkg='recipe', name='Recipe', base_url='https://source.example',
        popular_request_path='/popular/{page}', popular_selector='article', popular_next_selector='a.next'))
    monkeypatch.setattr(extension_service, 'get_container_source_by_id', lambda sid: source)
    calls = []
    async def fetch(service, url, *args):
        calls.append(url)
        if url.endswith('/2'): return '<article><a href="/anime/second"><img alt="Second" src="/2.jpg"></a></article>', url
        return '<article><a href="/anime/first"><img alt="First" src="/1.jpg"></a></article><a class="next" href="/popular/2">Next</a>', url
    monkeypatch.setattr(catalogue, 'html', fetch)
    first = await catalogue.browse('recipe', 'popular')
    assert first['results'][0].source == 'recipe' and first['results'][0].imageUrl == 'https://source.example/1.jpg'
    second = await catalogue.browse('recipe', 'popular', cursor=first['nextCursor'])
    assert second['results'][0].title == 'Second' and not second['nextCursor']
    with pytest.raises(CatalogueError, match='expiré'):
        await catalogue.browse('recipe', 'latest', cursor=first['nextCursor'])
    assert calls == ['https://source.example/popular/1', 'https://source.example/popular/2']


@pytest.mark.asyncio
async def test_filters_reject_unknown_ids_and_foreign_pagination(catalogue, monkeypatch):
    fetch = AsyncMock(return_value=('<a href="/xfsearch/tagz/magic/">Magie</a>', 'https://alpha.example/'))
    monkeypatch.setattr(catalogue, 'html', fetch)
    with pytest.raises(CatalogueError, match='Filtre inconnu'):
        await catalogue.browse('alpha', tags=['http://127.0.0.1/private'])
    assert fetch.await_count == 1
    assert not catalogue.next_cursor('<a rel="next" href="http://127.0.0.1/private">Next</a>', 'https://source.example/', ('source',))
    assert not catalogue.next_cursor('<a rel="next" href="#">Next</a>', 'https://source.example/', ('source',))


@pytest.mark.asyncio
async def test_series_api_tags_search_and_pagination(catalogue, monkeypatch):
    recipe = SourceRecipe(
        pkg='animeextension.fr.demoseries',
        name='DemoSeries',
        base_url='https://demoseries.example',
        popular_request_path='/api/animes/',
        popular_selector='api:demoseries',
        runtime={
            'catalogue': {
                'url': '{base}/api/animes/',
                'kind': 'series',
                'ttl': 300,
                'aliases': {},
                'search_fields': ['title'],
                'slug_field': 'title',
                'languages': {'vo': 'VOSTFR', 'vf': 'VF'},
                'entry_url': '{base}/anime/{slug}?lang={language}&s={season}',
            },
        },
    )
    source = AniyomiContainerSource(recipe)
    monkeypatch.setattr(extension_service, 'get_container_source_by_id', lambda sid: source)
    rows = [AnimeResult(id=str(i),title=f'Anime {i:03}',url=f'https://demoseries.example/anime/{i}',genres=['Action']) for i in range(70)]
    monkeypatch.setattr(catalogue, 'api_catalogue', AsyncMock(return_value=rows))
    filters = await catalogue.filters(source.pkg)
    first = await catalogue.browse(source.pkg, 'catalogue', 'Anime', [filters['tags'][0]['id']], 'title')
    assert len(first['results']) == 48 and first['queryScope'] == 'catalogue'
    second = await catalogue.browse(source.pkg, 'catalogue', 'Anime', [filters['tags'][0]['id']], 'title', first['nextCursor'])
    assert len(second['results']) == 22 and not second['nextCursor']


@pytest.mark.asyncio
async def test_multi_group_tags_and_custom_feeds_with_script_sections(catalogue, monkeypatch):
    recipe = SourceRecipe(
        pkg='eu.kanade.tachiyomi.animeextension.fr.democatalog',
        name='DemoCatalog',
        base_url='https://democatalog.example',
        multi_tags=True,
        popular_request_path='/catalogue/?page={page}',
        popular_selector='#list_catalog > div',
        tag_request_path='/catalogue/?genre[]={tag}&page={page}',
        tag_param='genre[]',
        filter_tags={'Action': 'Action', 'Drame': 'Drame'},
        filter_groups=[
            {'key': 'type', 'label': 'Type', 'param': 'type[]', 'multi': True, 'options': [{'label': 'Anime', 'value': 'Anime'}]},
            {'key': 'langue', 'label': 'Langue', 'param': 'langue[]', 'multi': True, 'options': [{'label': 'VOSTFR', 'value': 'VOSTFR'}]},
        ],
        custom_feeds=[
            {'id': 'pepites', 'label': 'Pépites', 'path': '/', 'selector': '#containerPepites > div'},
            {'id': 'classiques', 'label': 'Classiques', 'path': '/', 'selector': '#containerClassiques > div'},
        ],
        runtime={
            'listing_expansion': {
                'kind': 'script_sections',
                'entry_path': r'^/catalogue/[^/]+/',
                'root_depth': 2,
                'function': 'panneauAnime',
                'title_selector': 'h1',
                'image_selector': 'img',
                'synopsis_selector': 'p',
                'genre_selector': '.genre',
                'season_pattern': r'saison(\d+)',
            },
        },
    )
    source = AniyomiContainerSource(recipe)
    monkeypatch.setattr(extension_service, 'get_container_source_by_id', lambda sid: source)
    monkeypatch.setattr(extension_service, 'get_enabled_container_sources', lambda: [source])

    sources = catalogue.sources()
    catalog_desc = next(s for s in sources if s['id'] == recipe.pkg)
    view_ids = [v['id'] for v in catalog_desc['views']]
    assert 'popular' in view_ids
    assert 'feed:pepites' in view_ids
    assert 'feed:classiques' in view_ids

    filters = await catalogue.filters(recipe.pkg)
    assert any(t['group'] == 'Genres' and t['value'] == 'Action' for t in filters['tags'])
    assert any(t['group'] == 'Type' and t['value'] == 'Anime' for t in filters['tags'])
    assert any(t['group'] == 'Langue' and t['value'] == 'VOSTFR' for t in filters['tags'])

    requests = []
    sample_html = '''
    <div id="containerPepites">
      <div class="shrink-0 m-3 rounded border-2"><a href="/catalogue/frieren"><img src="/frieren.jpg"><h2 class="card-title">Frieren</h2></a></div>
    </div>
    <div id="list_catalog">
      <div class="catalog-card"><a href="/catalogue/solo-leveling"><img src="/sl.jpg"><h2 class="card-title">Solo Leveling</h2></a></div>
    </div>
    '''
    async def fetch(svc, url, *args):
        requests.append(url)
        return sample_html, url

    monkeypatch.setattr(catalogue, 'html', fetch)
    async def series_html(url, **kwargs):
        title = 'Frieren' if '/frieren/' in url else 'Solo Leveling'
        return f'<h1>{title}</h1><script>panneauAnime("Saison 1", "saison1/vostfr");</script>'
    monkeypatch.setattr(source, '_fetch_html', series_html)

    # Test custom feed "feed:pepites"
    pepites_page = await catalogue.browse(recipe.pkg, 'feed:pepites')
    assert len(pepites_page['results']) == 1
    assert pepites_page['results'][0].title == 'Frieren — Saison 1'

    # Test multi-parameter filter groups (genre[] + type[] + langue[])
    action_tag = next(t['id'] for t in filters['tags'] if t['group'] == 'Genres' and t['value'] == 'Action')
    type_tag = next(t['id'] for t in filters['tags'] if t['group'] == 'Type' and t['value'] == 'Anime')
    lang_tag = next(t['id'] for t in filters['tags'] if t['group'] == 'Langue' and t['value'] == 'VOSTFR')
    filtered_page = await catalogue.browse(recipe.pkg, 'catalogue', '', [action_tag, type_tag, lang_tag])
    assert any(r.title == 'Solo Leveling — Saison 1' for r in filtered_page['results'])
    parsed = parse_qs(urlparse(requests[-1]).query)
    assert parsed['genre[]'] == ['Action']
    assert parsed['type[]'] == ['Anime']
    assert parsed['langue[]'] == ['VOSTFR']
