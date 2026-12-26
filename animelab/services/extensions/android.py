"""Original Android APK execution boundary. No Java dependency on desktop/server."""
import asyncio
import hashlib
import json
import re
import uuid
from urllib.parse import urljoin

from animelab.errors import APIProblem
from animelab.models.anime import AnimeResult, AnimeDetail, Episode

_bridge = None


def public_metadata(value):
    """Memo/internalData belong to APK callbacks, never to the UI contract."""
    if isinstance(value,dict):
        return {key:public_metadata(item) for key,item in value.items() if key not in ('memo','internalData')}
    if isinstance(value,list):
        return [public_metadata(item) for item in value]
    return value


def configure(bridge):
    global _bridge
    _bridge = bridge


def available():
    return _bridge is not None


def unpack(value):
    data = json.loads(str(value))
    if not data.get('ok'):
        code = data.get('code', 'extension_runtime_unavailable')
        if code == 'verification_required':
            from animelab.services.network.http import VerificationRequired, source_http

            target_url = str(data.get('url') or '').strip()
            if target_url:
                try:
                    state = source_http.state(target_url)
                    with state.condition:
                        if not state.blocked_url:
                            state.blocked_url = target_url
                            state.blocked_scope = 'domain'
                except Exception:
                    pass
            raise VerificationRequired(target_url)
        status,category = {
            'extension_untrusted':(409,'permission'),
            'source_operation_unsupported':(400,'validation'),
            'extension_abi_incompatible':(422,'validation'),
            'extension_runtime_unavailable':(503,'internal'),
            'extension_runtime_timeout':(504,'internal'),
            'extension_runtime_busy':(429,'rate_limit'),
            'extension_runtime_error':(502,'internal'),
            'cancelled':(409,'conflict'),
            'rate_limited':(429,'rate_limit'),
        }.get(code,(502,'network'))
        raise APIProblem(code,status=status,category=category)
    return data['result']


def discover():
    if not available():
        return []
    import time

    for attempt in range(2):
        try:
            return unpack(_bridge.discover())
        except APIProblem as exc:
            if exc.problem.code == 'extension_runtime_unavailable' and attempt == 0:
                time.sleep(0.35)
                continue
            raise


async def invoke(pkg, operation, source_id=None, payload=None, **identity):
    if not available():
        raise ValueError('Le moteur APK Android est indisponible sur cette plateforme.')
    op = uuid.uuid4().hex
    request = {'operationId': op, 'pkg': pkg, 'operation': operation,
               'sourceId': str(source_id) if source_id is not None else '', 'payload': payload or {}, **identity}
    try:
        return unpack(await asyncio.to_thread(_bridge.invoke, json.dumps(request,ensure_ascii=False)))
    except asyncio.CancelledError:
        await asyncio.to_thread(_bridge.cancel, op)
        raise


async def install(path, pkg=''):
    if not available():
        raise ValueError('Installation APK réservée à Android.')
    return json.loads(str(await asyncio.to_thread(_bridge.install, str(path), pkg)))


async def uninstall(pkg):
    if not available():
        raise ValueError('Désinstallation APK réservée à Android.')
    return json.loads(str(await asyncio.to_thread(_bridge.uninstall, pkg)))


async def inspect(path):
    if not available():
        raise ValueError('Inspection APK native indisponible.')
    return json.loads(str(await asyncio.to_thread(_bridge.inspect, str(path))))


def staged_operations_sync():
    return json.loads(str(_bridge.operations())) if available() else []


async def operations():
    fn = getattr(_bridge, 'operations', None)
    return json.loads(str(await asyncio.to_thread(fn))) if callable(fn) else []


async def cancel_installation(operation):
    if not available():
        raise ValueError('Installation APK réservée à Android.')
    return json.loads(str(await asyncio.to_thread(_bridge.cancelInstallation,operation)))


async def confirm_operation(operation):
    if not available():
        raise ValueError('Installation APK réservée à Android.')
    return json.loads(str(await asyncio.to_thread(_bridge.confirmOperation, operation)))


async def clear_cookies(domain: str = '') -> int:
    """Clear isolated APK CookieJar entries for *domain* (or all domains) after verification."""
    if not available():
        return 0
    try:
        op = uuid.uuid4().hex
        request = {
            'operationId': op,
            'pkg': '',
            'operation': 'clear_cookies',
            'sourceId': '',
            'payload': {'domain': (domain or '').strip().lower()},
        }
        result = unpack(await asyncio.to_thread(_bridge.invoke, json.dumps(request, ensure_ascii=False)))
        return int((result or {}).get('cleared', 0))
    except Exception:
        return 0


class AndroidAPKSource:
    """A real source instance enumerated by the original APK's factory."""
    runtime = 'android-apk'

    @staticmethod
    def _version(*values):
        match = re.search(r'(?<![a-z])(vostfr|vf|vost|vo)(?![a-z])', ' '.join(str(value or '') for value in values), re.I)
        return match.group(1).upper() if match else ''

    def __init__(self, package, metadata, *, db_path=None):
        self.pkg = package['pkg']
        self.native_id = str(metadata['id'])
        self.source_id = 'aniyomi:' + self.native_id
        self.name = metadata['name']
        self.lang = metadata.get('lang') or 'all'
        self.base_url = metadata.get('baseUrl') or ''
        self.supports_latest = bool(metadata.get('supportsLatest'))
        self.metadata = metadata
        self._episodes = {}
        self._animes = {}
        from animelab.services.extensions.references import NativeReferences
        self._references = NativeReferences(db_path,self.source_id) if db_path is not None else None

    async def call(self, operation, payload=None):
        return await invoke(self.pkg, operation, self.native_id, payload)

    async def public_call(self, operation, payload):
        if operation in ('seasons','related'):
            anime=payload.get('anime',payload)
            payload={**payload,'anime':self._input('anime',anime['url'],anime)}
        result=await self.call(operation,payload)
        if operation not in ('search','popular','latest','seasons','related'):
            return result
        if operation in ('search','popular','latest'):
            items=result['results']
        elif operation=='seasons':
            items=[result['anime'],*result['seasons']]
        else:
            items=[anime for group in result for anime in group['animes']]
        if self._references is not None:
            self._references.remember_many([('anime',urljoin(self.base_url+'/',item['url']),item) for item in items])
        for item in items:
            self._result(item,persist=False)
        return public_metadata(result)

    def _input(self, kind, url, fallback):
        cached = (self._animes if kind=='anime' else self._episodes).get(url)
        return cached or (self._references.get(kind,url) if self._references is not None else None) or fallback

    def _result(self, item, *, persist=True):
        url = urljoin(self.base_url + '/', item['url'])
        if persist and self._references is not None:
            self._references.remember('anime',url,item)
        if len(self._animes) >= 5000:
            self._animes.pop(next(iter(self._animes)))
        self._animes[url] = item
        return AnimeResult(id=hashlib.sha256((self.source_id + ':' + item['url']).encode()).hexdigest()[:24],
                           title=item['title'], imageUrl=item.get('thumbnail_url') or '', url=url,
                           source=self.source_id, genres=[s.strip() for s in (item.get('genre') or '').split(',') if s.strip()])

    async def catalogue(self, operation, page=1, query='', filters=None):
        result = await self.call(operation, {'page': page, 'query': query, **({'filters': filters} if filters is not None else {})})
        if self._references is not None:
            self._references.remember_many([('anime',urljoin(self.base_url+'/',item['url']),item) for item in result['results']])
        return {'results': [self._result(item,persist=False) for item in result['results']], 'hasNextPage': result['hasNextPage']}

    async def search_anime(self, query):
        return (await self.catalogue('search', query=query))['results']

    async def get_latest_releases(self):
        return (await self.catalogue('latest'))['results']

    async def get_popular_anime(self, page=1):
        return (await self.catalogue('popular', page=page))['results']

    async def get_anime_detail(self, url):
        anime_input = self._input('anime', url, {'url': url, 'title': url})
        result = await self.call('detail', anime_input)
        item = result['anime']
        version = self._version(item.get('title'), item.get('url'))
        raw_episodes = list(result.get('episodes') or [])
        seasons_list = list(result.get('seasons') or [])
        if not raw_episodes and str(item.get('fetch_type') or '').upper() == 'SEASONS' and not seasons_list:
            season_payload = await self.call('seasons', item)
            item = season_payload.get('anime') or item
            seasons_list = list(season_payload.get('seasons') or [])

        episodes = []
        references = []
        if not raw_episodes and seasons_list:
            max_seasons = seasons_list[:24]
            multi_seasons = len(max_seasons) > 1
            for s_idx, season_item in enumerate(max_seasons, 1):
                season_url = urljoin(self.base_url + '/', season_item.get('url') or '')
                if not season_url:
                    continue
                season_title = (season_item.get('title') or '').strip()
                season_num = season_item.get('season_number', -1)
                season_num_int = int(season_num) if isinstance(season_num, (int, float)) and season_num > 0 and float(season_num).is_integer() else s_idx
                try:
                    sub_detail = await self.call('detail', {**season_item, 'fetch_type': 'Episodes'})
                except asyncio.CancelledError:
                    raise
                except Exception:
                    continue
                for row in (sub_detail.get('episodes') or []):
                    absolute = urljoin(self.base_url + '/', row['url'])
                    enriched_row = dict(row)
                    meta_row = public_metadata(enriched_row)
                    if multi_seasons or season_num_int > 1:
                        meta_row['season'] = season_num_int
                    references.append(('episode', absolute, enriched_row))
                    number = row.get('episode_number', -1)
                    ep_name = row['name']
                    if multi_seasons and season_title:
                        ep_name = f"{season_title} — {ep_name}"
                    episodes.append(Episode(
                        number=int(number) if number >= 0 and float(number).is_integer() else len(episodes) + 1,
                        title=ep_name,
                        playerUrl=absolute,
                        downloadPageUrl=absolute,
                        version=self._version(ep_name, row['url'], row.get('scanlator')) or version,
                        synopsis=row.get('summary'),
                        thumbnailUrl=row.get('preview_url'),
                        nativeMetadata=meta_row,
                    ))
        else:
            for index, row in enumerate(raw_episodes, 1):
                absolute = urljoin(self.base_url + '/', row['url'])
                references.append(('episode', absolute, row))
                number = row.get('episode_number', -1)
                # Preserve fractional upstream numbers in nativeMetadata; existing
                # queue numbering remains an integer display/order field.
                episodes.append(Episode(number=int(number) if number >= 0 and float(number).is_integer() else index,
                                        title=row['name'], playerUrl=absolute, downloadPageUrl=absolute,
                                        version=self._version(row['name'], row['url'], row.get('scanlator')) or version,
                                        synopsis=row.get('summary'), thumbnailUrl=row.get('preview_url'), nativeMetadata=public_metadata(row)))
        related_seasons = []
        if seasons_list:
            seen_season_urls = set()
            for season_item in seasons_list[:24]:
                raw_s_url = (season_item.get('url') or '').strip()
                if not raw_s_url:
                    continue
                abs_s_url = urljoin(self.base_url + '/', raw_s_url)
                if abs_s_url in seen_season_urls:
                    continue
                seen_season_urls.add(abs_s_url)
                references.append(('anime', abs_s_url, season_item))
                self._animes[abs_s_url] = season_item
                s_num = season_item.get('season_number', -1)
                ep_info = f"Saison {int(s_num)}" if isinstance(s_num, (int, float)) and s_num > 0 and float(s_num).is_integer() else ""
                related_seasons.append(AnimeResult(
                    id=hashlib.sha256((self.source_id + ':' + raw_s_url).encode()).hexdigest()[:24],
                    title=season_item.get('title') or raw_s_url,
                    imageUrl=season_item.get('thumbnail_url') or item.get('thumbnail_url') or '',
                    url=abs_s_url,
                    source=self.source_id,
                    type='Season',
                    episodeInfo=ep_info,
                    genres=[s.strip() for s in (season_item.get('genre') or '').split(',') if s.strip()],
                ))

        related_anime = []
        if self.metadata.get('supportsRelatedAnime'):
            try:
                related_groups = await asyncio.wait_for(self.call('related', item), timeout=8.0)
                seen_rel_urls = {url}
                for group in (related_groups or []):
                    group_name = str(group.get('name') or '').strip()
                    for rel_item in (group.get('animes') or []):
                        raw_r_url = (rel_item.get('url') or '').strip()
                        if not raw_r_url:
                            continue
                        abs_r_url = urljoin(self.base_url + '/', raw_r_url)
                        if abs_r_url in seen_rel_urls:
                            continue
                        seen_rel_urls.add(abs_r_url)
                        references.append(('anime', abs_r_url, rel_item))
                        self._animes[abs_r_url] = rel_item
                        related_anime.append(AnimeResult(
                            id=hashlib.sha256((self.source_id + ':' + raw_r_url).encode()).hexdigest()[:24],
                            title=rel_item.get('title') or raw_r_url,
                            imageUrl=rel_item.get('thumbnail_url') or '',
                            url=abs_r_url,
                            source=self.source_id,
                            type=group_name or 'Suggestion',
                            genres=[s.strip() for s in (rel_item.get('genre') or '').split(',') if s.strip()],
                        ))
                        if len(related_anime) >= 30:
                            break
                    if len(related_anime) >= 30:
                        break
            except Exception:
                pass

        if self._references is not None:
            self._references.remember_many([('anime', url, item), *references])
        self._animes[url] = item
        self._episodes.update({absolute: row for kind, absolute, row in references if kind == 'episode'})
        if len(self._episodes) > 5000:
            self._episodes = {absolute: row for kind, absolute, row in references if kind == 'episode'}
        return AnimeDetail(title=item['title'], synopsis=item.get('description'), imageUrl=item.get('thumbnail_url') or '',
                           bannerUrl=item.get('background_url'), url=url, source=self.source_id, episodes=episodes, version=version,
                           studio=item.get('author') or item.get('artist'),
                           genres=[s.strip() for s in (item.get('genre') or '').split(',') if s.strip()],
                           relatedAnime=related_anime, relatedSeasons=related_seasons,
                           nativeMetadata=public_metadata(item))

    async def get_episode_sources(self, play_url):
        hosts = await self.call('hosters', self._input('episode', play_url, {'url': play_url, 'name': play_url}))
        sem = asyncio.Semaphore(4)

        async def _load_host(host):
            videos = host.get('videoList')
            if videos is None or (host.get('lazy') and not videos):
                async with sem:
                    videos = await self.call('videos', host)
            return host, list(videos or [])

        results = await asyncio.gather(*(_load_host(h) for h in (hosts or [])), return_exceptions=True)
        candidates = []
        failures = []
        for outcome in results:
            if isinstance(outcome, asyncio.CancelledError):
                raise outcome
            if isinstance(outcome, BaseException):
                failures.append(outcome)
                continue
            host, videos = outcome
            for video in videos:
                candidates.append({'url': video.get('videoUrl') or host.get('hosterUrl') or play_url,
                                   'server': host.get('hosterName') or self.name,
                                   'quality': video.get('videoTitle') or 'Source', '_native_video': video})
        if not candidates and failures:
            raise failures[0]
        return candidates

    @staticmethod
    def _is_local_extension_http_server_url(url: str) -> bool:
        """Allow ephemeral loopback URLs served by an extension's own HttpServer (NanoHTTPD)."""
        from urllib.parse import urlparse
        parsed = urlparse(url or '')
        return (
            parsed.scheme == 'http'
            and (parsed.hostname or '').lower() in ('127.0.0.1', 'localhost')
            and (parsed.port or 0) >= 1024
        )

    async def resolve_candidate(self, candidate):
        video = await self.call('resolve_video', candidate['_native_video'])
        from animelab.security.policy import is_safe_url
        video_url = (video.get('videoUrl') or video.get('url') or '').replace('\\/', '/').strip()
        if not video_url or (
            not self._is_local_extension_http_server_url(video_url)
            and not await asyncio.to_thread(is_safe_url, video_url)
        ):
            raise ValueError('Ressource vidéo APK non autorisée.')
        safe_subtitles_raw = []
        for t in video.get('subtitleTracks') or []:
            t_url = (t.get('url') or '').replace('\\/', '/').strip() if isinstance(t, dict) else ''
            if t_url and (
                self._is_local_extension_http_server_url(t_url)
                or await asyncio.to_thread(is_safe_url, t_url)
            ):
                safe_subtitles_raw.append({**t, 'url': t_url})
        safe_audio_raw = []
        for t in video.get('audioTracks') or []:
            t_url = (t.get('url') or '').replace('\\/', '/').strip() if isinstance(t, dict) else ''
            if t_url and (
                self._is_local_extension_http_server_url(t_url)
                or await asyncio.to_thread(is_safe_url, t_url)
            ):
                safe_audio_raw.append({**t, 'url': t_url})
        headers = dict(video.get('headers') or [])
        from animelab.services.media.contracts import UnsupportedMedia
        if any(video.get(key) for key in ('mpvArgs','ffmpegStreamArgs','ffmpegVideoArgs')):
            raise UnsupportedMedia('Cette vidéo exige des options de lecteur APK non prises en charge.')
        from animelab.services.media.contracts import normalize_tracks
        subtitles = normalize_tracks(safe_subtitles_raw, video_url, kind='subtitle')
        audio = normalize_tracks(safe_audio_raw, video_url, kind='audio')
        return {'videoUrl': video_url, 'headers': headers, 'subtitles': subtitles, 'audioTracks': audio,
                'serverType': candidate.get('server') or self.name, 'selectedQuality': video.get('videoTitle') or 'Source',
                'timestamps': video.get('timestamps') or [], 'provenance': 'android-apk',
                'unsupportedArguments': any(video.get(key) for key in ('mpvArgs', 'ffmpegStreamArgs', 'ffmpegVideoArgs'))}
