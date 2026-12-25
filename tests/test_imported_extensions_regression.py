"""Regression cases for generic declarative recipe runtimes (series JSON, js_arrays, redirects)."""
import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from animelab.services.extensions.aniyomi.container import AniyomiContainerSource
from animelab.services.extensions.aniyomi.dex_parser import SourceRecipe
from animelab.services.extensions.recipes.plans import section_listing_plan
from animelab.services.network.http import VerificationRequired


def _series_json_container():
    recipe = SourceRecipe(
        pkg='eu.kanade.tachiyomi.animeextension.fr.demoseries',
        base_url='https://demoseries.example',
        popular_selector='api:demoseries',
        latest_selector='api:demoseries',
        search_selector='api:demoseries',
        episode_list_selector='api:demoseries',
        runtime={
            'catalogue': {
                'url': '{api_base}/api/animes/',
                'kind': 'series',
                'ttl': 300,
                'aliases': {
                    'originalTitle': ['titleO', 'originalTitle'],
                    'titlesAlt': ['titles', 'titlesAlt'],
                    'poster': ['affiche', 'poster'],
                    'genres': ['themes', 'genres'],
                    'seasons': ['saisons', 'seasons'],
                    'languages': ['lang', 'languages'],
                    'players': ['lecteurs', 'players'],
                },
                'search_fields': ['title', 'originalTitle', 'titlesAlt'],
                'slug_field': 'originalTitle',
                'languages': {'vo': 'VOSTFR', 'vf': 'VF'},
                'entry_url': '{base}/anime/{slug}?lang={language}&s={season}',
                'popular_order': 'note',
                'latest_order': 'latest',
            },
            'players': {
                'url': '{api_base}/api/anime/{id}/{season_index}/{episode_index}/{language}/{player_index}',
                'response': 'url',
            },
        },
    )
    return AniyomiContainerSource(recipe)


def _sections_container():
    recipe = SourceRecipe(
        pkg='eu.kanade.tachiyomi.animeextension.fr.demosections',
        base_url='https://demosections.example',
        latest_selector='#containerSorties .as-carte-anime',
        item_title_selector='.as-carte-titre, h3',
        item_thumb_selector='img[src]',
        item_link_selector='a[href]',
        runtime={
            'exclude_urls': ['/scan/'],
            'listing_expansion': section_listing_plan(),
            'episodes': {
                'kind': 'js_arrays',
                'array_pattern': r'(?:var|let|const)\s+(eps\w*)\s*=\s*\[([^\]]*)\]',
                'pages_pattern': r'panneauAnime\([^,]+,\s*["\x27]([^"\x27]+)["\x27]\)',
                'script_path': 'episodes.js',
            },
        },
    )
    return AniyomiContainerSource(recipe)


def _redirect_container():
    recipe = SourceRecipe(
        pkg='eu.kanade.tachiyomi.animeextension.de.demoredirect',
        base_url='https://demoredirect.example',
        search_request_path='/ajax/seriesSearch?keyword={query}',
        details_title_selector='.series-title h1 span, h1',
        runtime={
            'search': {
                'response': 'json',
                'title': 'name',
                'link': 'link',
                'image': 'cover',
                'relative_prefix': '/anime/stream/',
                'version': 'DE',
                'image_replace': ['150x225', '220x330'],
            },
            'episodes': {
                'kind': 'pages',
                'pages': '#stream > ul:first-child > li > a[href]',
                'selector': 'table.seasonEpisodesList tbody tr',
                'link': 'td.seasonEpisodeTitle a[href]',
                'number': 'td meta[content]',
                'number_attr': 'content',
                'version': 'DE',
            },
            'players': {
                'response': 'redirects',
                'selector': 'ul.row li[data-lang-key]',
                'link': 'a.watchEpisode[href]',
                'name': 'h4',
                'language_attr': 'data-lang-key',
                'languages': {'1': 'DE', '2': 'EN-SUB', '3': 'DE-SUB'},
            },
        },
    )
    return AniyomiContainerSource(recipe)


@pytest.mark.asyncio
async def test_series_json_wire_fields_search_detail_and_player_indices():
    source = _series_json_container()
    row = {
        'id': 13051,
        'title': 'Boruto: Naruto Next Generations',
        'titleO': 'Boruto',
        'titles': {'en_jp': 'Boruto'},
        'affiche': 'https://cdn.example/poster.jpg',
        'themes': ['Action'],
        'saisons': [{'episodes': [{'title': 'Début', 'lang': {'vo': {'lecteurs': ['host1']}, 'vf': {'lecteurs': ['host2']}}}]}],
    }
    source._fetch_html = AsyncMock(return_value=json.dumps([row]))
    search, latest = await asyncio.gather(source.search_anime('naruto'), source.get_latest_releases())
    assert len(search) == len(latest) == 2
    assert source._fetch_html.await_count == 1
    assert search[0].url.endswith('/anime/boruto?lang=vo&s=1')
    assert search[0].imageUrl == row['affiche']
    detail = await source.get_anime_detail(search[1].url)
    assert detail.genres == ['Action']
    assert detail.episodes[0].version == 'VF'
    source._fetch_html.return_value = 'https://host2.example/example'
    streams = await source.get_episode_sources(detail.episodes[0].playerUrl)
    assert streams[0]['server'] == 'host2'
    assert source._fetch_html.call_args.args[0].endswith('/anime/13051/0/0/vf/0')


@pytest.mark.asyncio
async def test_series_json_invalid_catalogue_is_not_cached_as_empty():
    source = _series_json_container()
    source._fetch_html = AsyncMock(return_value='{"error":"maintenance"}')
    runtime = source.data_runtime
    with pytest.raises(ValueError):
        await source.search_anime('naruto')
    assert runtime._cached is None


@pytest.mark.asyncio
async def test_section_release_cards_preserve_version_and_exclude_scans():
    source = _sections_container()
    source._fetch_html = AsyncMock(return_value='''<div id="containerSorties">
      <div class="as-carte as-carte-anime"><a href="/catalogue/blue-box/saison2/vf/">
      <img src="/box.jpg"><h3 class="as-carte-titre">Blue Box</h3></a></div>
      <div class="as-carte as-carte-scan"><a href="/catalogue/box/scan/vf/">Scans</a></div></div>''')
    results = await source.get_latest_releases()
    assert [(r.title, r.version) for r in results] == [('Blue Box', 'VF')]
    source._fetch_html.side_effect = VerificationRequired(source.base_url)
    with pytest.raises(VerificationRequired):
        await source.get_latest_releases()
    assert source._fetch_html.await_count == 2


@pytest.mark.asyncio
async def test_json_search_and_challenge_propagation():
    source = _redirect_container()
    source._fetch_html = AsyncMock(return_value=json.dumps([{'name': '<em>Naruto</em>', 'link': 'naruto',
                                                           'cover': '/150x225/naruto.jpg'}]))
    results = await source.search_anime('naruto & boruto')
    assert results[0].title == 'Naruto'
    assert results[0].url.endswith('/anime/stream/naruto')
    assert '/220x330/' in results[0].imageUrl
    assert source._fetch_html.call_args.args[0].endswith('keyword=naruto+%26+boruto')
    source._fetch_html.side_effect = VerificationRequired(source.base_url)
    with pytest.raises(VerificationRequired):
        await source.search_anime('naruto')


def test_incomplete_page_query_repaired_without_overwriting_custom_paths():
    s = AniyomiContainerSource(SourceRecipe(pkg='demo.ext', base_url='https://demo.example', latest_request_path='/recently-added/?page='))
    assert s.recipe.latest_request_path.endswith('page=1')
    custom = AniyomiContainerSource(SourceRecipe(pkg='demo.ext', base_url='https://demo.example', latest_request_path='/custom'))
    assert custom.recipe.latest_request_path == '/custom'


@pytest.mark.asyncio
async def test_season_pages_and_redirected_players(monkeypatch):
    source = _redirect_container()
    source._fetch_html = AsyncMock(side_effect=[
        '<div class="series-title"><h1><span>Naruto</span></h1></div><div id="stream"><ul><li><a href="/anime/stream/naruto/staffel-1">1</a></li></ul></div>',
        '<table class="seasonEpisodesList"><tbody><tr data-episode-season-id="1"><td class="seasonEpisodeTitle"><meta content="1"><a href="/anime/stream/naruto/staffel-1/episode-1"><span>Début</span></a></td></tr></tbody></table>',
        '<ul class="row"><li data-lang-key="3"><a class="watchEpisode" href="/redirect/123"><h4>DemoHost</h4></a></li></ul>',
    ])
    detail = await source.get_anime_detail(source.base_url + '/anime/stream/naruto')
    assert len(detail.episodes) == 1
    assert detail.episodes[0].title == 'Début'
    import httpx
    from animelab.services.network.http import AsyncSourceClient
    response = httpx.Response(200, request=httpx.Request('GET', 'https://host.example/embed/123'))
    monkeypatch.setattr(AsyncSourceClient, 'get', AsyncMock(return_value=response))
    streams = await source.get_episode_sources(detail.episodes[0].playerUrl)
    assert streams[0]['url'] == 'https://host.example/embed/123'
    assert streams[0]['name'] == 'DemoHost (DE-SUB)'


@pytest.mark.asyncio
async def test_vf_detail_keeps_episode_language():
    source = _sections_container()
    source._fetch_html = AsyncMock(return_value="<h1>Blue Box</h1><script>var eps1 = ['https://host2.example/abc'];</script>")
    detail = await source.get_anime_detail(source.base_url + '/catalogue/blue-box/saison1/vf/')
    assert detail.version == 'VF'
    assert detail.episodes[0].version == 'VF'
