"""Catalogue filters and stable pagination using generic declarative recipes, offline."""
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
import pytest

from animelab.services.extensions.aniyomi.container import AniyomiContainerSource
from animelab.services.extensions.aniyomi.dex_parser import SourceRecipe
from animelab.services.sources.catalogue import SourceCatalogueService, CatalogueError
from animelab.services.sources.registry import SourceRegistry


def _build_catalogue(recipe: SourceRecipe):
    source = AniyomiContainerSource(recipe)
    service = SourceCatalogueService()
    service.provider = lambda sid: SourceRegistry(natives={}).describe(sid, source)
    return service, source, source.data_runtime


def _series_recipe():
    return SourceRecipe(
        pkg='eu.kanade.tachiyomi.animeextension.fr.demoseries',
        name='DemoSeries',
        base_url='https://demoseries.example',
        multi_tags=True,
        popular_request_path='/api/animes/?order=note',
        popular_selector='api:demoseries',
        latest_request_path='/api/animes/?order=latest',
        latest_selector='api:demoseries',
        search_request_path='/api/animes/?q={query}',
        search_selector='api:demoseries',
        episode_list_selector='api:demoseries',
        filter_tags={'Action': 'Action', 'Romance': 'Romance'},
        filter_orders={'Mieux notés': 'note', 'Récents': 'latest'},
        filter_groups=[
            {'key': 'lang', 'label': 'Langue', 'param': 'lang', 'multi': False,
             'options': [{'label': 'VOSTFR', 'value': 'VOSTFR'}, {'label': 'VF', 'value': 'VF'}]},
            {'key': 'format', 'label': 'Format', 'param': 'format', 'multi': False,
             'options': [{'label': 'Série TV', 'value': 'TV'}, {'label': 'Film', 'value': 'FILM'}]},
            {'key': 'status', 'label': 'Statut', 'param': 'status', 'multi': False,
             'options': [{'label': 'En cours', 'value': 'EN COURS'}, {'label': 'Terminé', 'value': 'TERMINÉ'}]},
        ],
        runtime={
            'catalogue': {
                'url': '{api_base}/api/animes/',
                'kind': 'series',
                'ttl': 300,
                'aliases': {},
                'search_fields': ['title'],
                'slug_field': 'title',
                'languages': {'vo': 'VOSTFR', 'vf': 'VF'},
                'entry_url': '{base}/anime/{slug}?lang={language}&s={season}',
                'popular_order': 'note',
                'latest_order': 'latest',
            },
        },
    )


def _flat_recipe():
    return SourceRecipe(
        pkg='eu.kanade.tachiyomi.animeextension.en.demoflat',
        name='DemoFlat',
        base_url='https://demoflat.example',
        multi_tags=True,
        popular_request_path='/search?order_by=likes',
        popular_selector='api:demoflat',
        latest_request_path='/search?order_by=created_at_unix',
        latest_selector='api:demoflat',
        search_request_path='/search?q={query}',
        search_selector='api:demoflat',
        filter_tags={'Action': 'action'},
        filter_orders={'Récents': 'created_at_unix', 'Plus vus': 'views', 'Plus aimés': 'likes'},
        custom_feeds=[
            {'id': 'likes', 'label': 'Plus aimés', 'path': '/search?order_by=likes', 'selector': 'api:demoflat'},
            {'id': 'views', 'label': 'Plus vus', 'path': '/search?order_by=views', 'selector': 'api:demoflat'},
        ],
        runtime={
            'catalogue': {
                'url': '{base}/api/catalog.json',
                'kind': 'flat',
                'aliases': {'title': ['name'], 'genres': ['tags']},
                'entry_url': '{base}/videos/{slug}',
                'version': 'EN',
                'search_fields': ['title', 'name', 'slug', 'genres'],
                'popular_order': 'likes',
                'latest_order': 'created_at_unix',
            },
        },
    )


def series_rows(count):
    return [
        {
            'id': i,
            'title': f'Anime {i:03}',
            'note': i,
            'genres': ['Action'],
            'format': 'TV',
            'status': 'EN COURS',
            'seasons': [{'episodes': [{'languages': {'vo': {'players': ['host1']}}}]}],
        }
        for i in range(count)
    ]


@pytest.mark.asyncio
async def test_popular_catalogue_retains_every_entry_and_order_across_pages(monkeypatch):
    cat, source, adapter = _build_catalogue(_series_recipe())
    monkeypatch.setattr(adapter, 'catalogue', AsyncMock(return_value=series_rows(125)))
    pages, cursor = [], None
    for _ in range(4):
        page = await cat.browse(source.pkg, 'popular', cursor=cursor)
        pages.append(page)
        cursor = page['nextCursor']
        if not cursor:
            break
    assert [len(p['results']) for p in pages] == [48, 48, 29]
    assert [r.id for p in pages for r in p['results']] == [f'{i}-1-vo' for i in reversed(range(125))]
    assert all(r.genres == ['Action'] for p in pages for r in p['results'])


@pytest.mark.asyncio
async def test_popular_sort_survives_genre_query_and_explicit_order(monkeypatch):
    cat, source, adapter = _build_catalogue(_series_recipe())
    rows = series_rows(100)
    for row in rows[1::2]:
        row['genres'] = ['Romance']
    monkeypatch.setattr(adapter, 'catalogue', AsyncMock(return_value=rows))
    filters = await cat.filters(source.pkg)
    action = next(t['id'] for t in filters['tags'] if t['value'] == 'Action')
    page = await cat.browse(source.pkg, 'popular', 'Anime', [action])
    last = await cat.browse(source.pkg, 'popular', 'Anime', [action], cursor=page['nextCursor'])
    assert [r.id for r in page['results'] + last['results']] == [f'{i}-1-vo' for i in reversed(range(0, 100, 2))]
    latest = await cat.browse(source.pkg, 'latest', order='note')
    assert latest['results'][0].id == '99-1-vo'


@pytest.mark.asyncio
@pytest.mark.parametrize('mode,order,metric', [('feed:views', 'source', 'views'), ('feed:likes', 'source', 'likes'),
                                               ('catalogue', 'views', 'views'), ('latest', 'likes', 'likes')])
async def test_flat_catalogue_respects_metric_with_filters_and_pagination(monkeypatch, mode, order, metric):
    cat, source, _ = _build_catalogue(_flat_recipe())
    rows = [{'id': i, 'slug': f'anime-{i}', 'name': f'Anime {i}', 'likes': 65 - i, 'views': i,
             'created_at_unix': i, 'tags': ['Action']} for i in range(1, 66)]
    monkeypatch.setattr(source.data_runtime, 'catalogue', AsyncMock(return_value=rows))
    filters = await cat.filters(source.pkg)
    action = next(t['id'] for t in filters['tags'] if t['value'].lower() == 'action')
    first = await cat.browse(source.pkg, mode, 'Anime', [action], order)
    second = await cat.browse(source.pkg, mode, 'Anime', [action], order, first['nextCursor'])
    expected = sorted(rows, key=lambda row: row[metric], reverse=True)
    assert [r.id for r in first['results'] + second['results']] == [str(row['id']) for row in expected]


@pytest.mark.asyncio
async def test_query_filters_keep_query_defaults(monkeypatch):
    recipe = SourceRecipe(
        pkg='eu.kanade.tachiyomi.animeextension.fr.demomadara',
        name='DemoMadara',
        base_url='https://demomadara.example',
        multi_tags=True,
        search_request_path='/?s={query}&post_type=wp-manga',
        search_selector='.page-item-detail',
        tag_request_path='/?s=&post_type=wp-manga&genre[]={tag}&op=AND',
        tag_param='genre[]',
        order_param='m_orderby',
        filter_tags={'Action': 'action', 'Aventure': 'adventure'},
        filter_orders={'Note': 'rating'},
    )
    cat, source, _ = _build_catalogue(recipe)
    fetch = AsyncMock(side_effect=lambda service, url, *args: ('<div></div>', url))
    monkeypatch.setattr(cat, 'html', fetch)
    filters = await cat.filters(source.pkg)
    genres = [t['id'] for t in filters['tags'][:2]]
    await cat.browse(source.pkg, 'search', 'Naruto & Boruto', genres, 'rating')
    url = fetch.call_args.args[1]
    params = parse_qs(urlparse(url).query, keep_blank_values=True)
    assert params == {'s': ['Naruto & Boruto'], 'post_type': ['wp-manga'], 'genre[]': ['action', 'adventure'],
                      'op': ['AND'], 'm_orderby': ['rating']}
    assert '{' not in url


@pytest.mark.asyncio
async def test_filtered_custom_feed_keeps_its_default_type(monkeypatch):
    recipe = SourceRecipe(
        pkg='eu.kanade.tachiyomi.animeextension.fr.demofeed',
        name='DemoFeed',
        base_url='https://demofeed.example',
        multi_tags=True,
        tag_request_path='/catalogue/?genre[]={tag}&page={page}',
        tag_param='genre[]',
        filter_tags={'Action': 'Action'},
        custom_feeds=[{'id': 'films', 'label': 'Films', 'path': '/catalogue/?type[]=Film', 'selector': '#list_catalog > div'}],
    )
    cat, source, _ = _build_catalogue(recipe)
    fetch = AsyncMock(side_effect=lambda service, url, *args: ('<div></div>', url))
    monkeypatch.setattr(cat, 'html', fetch)
    filters = await cat.filters(source.pkg)
    action = next(t['id'] for t in filters['tags'] if t['group'] == 'Genres' and t['value'] == 'Action')
    await cat.browse(source.pkg, 'feed:films', tags=[action])
    params = parse_qs(urlparse(fetch.call_args.args[1]).query)
    assert params['type[]'] == ['Film'] and params['genre[]'] == ['Action']


@pytest.mark.asyncio
async def test_series_filters_use_format_status_language_and_genres_together(monkeypatch):
    cat, source, adapter = _build_catalogue(_series_recipe())
    rows = series_rows(3)
    rows[1].update(format='MOVIE', status='TERMINÉ')
    rows[2].update(format='OVA', status='TERMINÉ')
    rows[1]['seasons'][0]['episodes'][0]['languages']['vf'] = {'players': ['host2']}
    monkeypatch.setattr(adapter, 'catalogue', AsyncMock(return_value=rows))
    filters = await cat.filters(source.pkg)
    def tag(group, value):
        return next(t['id'] for t in filters['tags'] if t['group'] == group and t['value'] == value)
    page = await cat.browse(source.pkg, 'catalogue', tags=[tag('Format', 'FILM'), tag('Statut', 'TERMINÉ'),
                                                           tag('Langue', 'VF'), tag('Genres', 'Action')])
    assert [r.id for r in page['results']] == ['1-1-vf']
    page = await cat.browse(source.pkg, 'catalogue', tags=[tag('Format', 'TV'), tag('Statut', 'TERMINÉ')])
    assert not page['results']


@pytest.mark.asyncio
async def test_series_previous_seasons_are_completed(monkeypatch):
    cat, source, adapter = _build_catalogue(_series_recipe())
    rows = series_rows(1)
    rows[0]['seasons'] = rows[0]['seasons'] * 2
    monkeypatch.setattr(adapter, 'catalogue', AsyncMock(return_value=rows))
    filters = await cat.filters(source.pkg)
    completed = next(t['id'] for t in filters['tags'] if t['group'] == 'Statut' and t['value'] == 'TERMINÉ')
    result = await cat.browse(source.pkg, 'catalogue', tags=[completed])
    assert [r.id for r in result['results']] == ['0-1-vo']


@pytest.mark.asyncio
async def test_single_groups_are_exposed_and_conflicting_values_rejected(monkeypatch):
    cat, source, adapter = _build_catalogue(_series_recipe())
    monkeypatch.setattr(adapter, 'catalogue', AsyncMock(return_value=series_rows(2)))
    filters = await cat.filters(source.pkg)
    assert next(g for g in filters['groups'] if g['name'] == 'Langue')['single']
    languages = [t['id'] for t in filters['tags'] if t['group'] == 'Langue']
    with pytest.raises(CatalogueError, match='une seule option'):
        await cat.browse(source.pkg, 'catalogue', tags=languages)
    from run import app
    monkeypatch.setattr('animelab.routers.sources.source_catalogue', cat)
    client = TestClient(app)
    response = client.get(f'/api/sources/{source.pkg}/filters')
    assert response.status_code == 200
    assert next(g for g in response.json()['groups'] if g['name'] == 'Langue') == {
        'name': 'Langue', 'param': 'lang', 'single': True}
    assert client.get(f'/api/sources/{source.pkg}/catalogue', params=[('mode', 'catalogue'),
        *[('tags', value) for value in languages]]).status_code == 400
