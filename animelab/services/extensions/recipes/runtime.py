"""Small data interpreter for serializable JSON and HTML recipe operations.

There is no package/domain dispatch here and no execution of downloaded code.
All HTTP requests use the container's checked, session-aware transport.
"""
import asyncio
import base64
import hashlib
import json
import os
import re
import time
from typing import Any
from urllib.parse import parse_qs, quote, quote_plus, urlencode, urljoin, urlparse

lazy from bs4 import BeautifulSoup

from animelab.models.anime import AnimeDetail, AnimeResult, Episode
from animelab.services.network.http import VerificationRequired, source_http


_HANIME_HANDSHAKE_KEY = hashlib.sha256(b"htv-insecure-handshake-v1").digest()
_HANIME_HANDSHAKE_AAD = b"htv-insecure-v1"


def _to_bytes(raw: Any) -> bytes:
    if isinstance(raw, (bytes, bytearray, memoryview)):
        return bytes(raw)
    try:
        return bytes(raw)
    except ValueError:
        return bytes(value & 0xFF for value in raw)


def _android_aesgcm_crypt(mode_attr: str, key: bytes, iv: bytes, data: bytes, aad: bytes) -> bytes:
    from java import jclass  # type: ignore[import-not-found]

    Cipher = jclass("javax.crypto.Cipher")
    SecretKeySpec = jclass("javax.crypto.spec.SecretKeySpec")
    GCMParameterSpec = jclass("javax.crypto.spec.GCMParameterSpec")
    cipher = Cipher.getInstance("AES/GCM/NoPadding")
    cipher.init(getattr(Cipher, mode_attr), SecretKeySpec(key, "AES"), GCMParameterSpec(128, iv))
    if aad:
        cipher.updateAAD(aad)
    return _to_bytes(cipher.doFinal(data))


def _aesgcm_encrypt(key: bytes, iv: bytes, plaintext: bytes, aad: bytes) -> bytes:
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ModuleNotFoundError:
        return _android_aesgcm_crypt("ENCRYPT_MODE", key, iv, plaintext, aad)
    return AESGCM(key).encrypt(iv, plaintext, aad)


def _aesgcm_decrypt(key: bytes, iv: bytes, ciphertext_and_tag: bytes, aad: bytes) -> bytes:
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ModuleNotFoundError:
        return _android_aesgcm_crypt("DECRYPT_MODE", key, iv, ciphertext_and_tag, aad)
    return AESGCM(key).decrypt(iv, ciphertext_and_tag, aad)


def _hanime_b64decode(value: str) -> bytes:
    clean = value.strip().replace("-", "+").replace("_", "/")
    padding = "=" * ((4 - len(clean) % 4) % 4)
    return base64.b64decode(clean + padding)


def _hanime_handshake_encrypt(payload: dict) -> str:
    iv = os.urandom(12)
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ct_tag = _aesgcm_encrypt(_HANIME_HANDSHAKE_KEY, iv, raw, _HANIME_HANDSHAKE_AAD)
    ct, tag = ct_tag[:-16], ct_tag[-16:]
    envelope = json.dumps(
        {
            "v": 1,
            "alg": "AES-256-GCM",
            "iv": base64.b64encode(iv).decode("ascii"),
            "tag": base64.b64encode(tag).decode("ascii"),
            "data": base64.b64encode(ct).decode("ascii"),
        },
        separators=(",", ":"),
    ).encode("utf-8")
    return base64.b64encode(envelope).decode("ascii")


def _hanime_handshake_decrypt(token: str) -> dict:
    envelope_raw = _hanime_b64decode(token).decode("utf-8")
    envelope = json.loads(envelope_raw)
    iv = _hanime_b64decode(str(envelope["iv"]))
    tag = _hanime_b64decode(str(envelope["tag"]))
    data = _hanime_b64decode(str(envelope["data"]))
    plaintext = _aesgcm_decrypt(_HANIME_HANDSHAKE_KEY, iv, data + tag, _HANIME_HANDSHAKE_AAD).decode("utf-8")
    return json.loads(plaintext)


def _hanime_signature_headers(ts: int, base_url: str = "https://hanime.tv") -> dict[str, str]:
    clean_base = (base_url or "https://hanime.tv").rstrip("/")
    sig = hashlib.sha256(f"{ts},Xkdi29,{clean_base},mn2,{ts}".encode("utf-8")).hexdigest()
    return {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Origin": clean_base,
        "Referer": clean_base + "/",
        "x-signature-version": "web2",
        "x-signature": sig,
        "x-time": str(ts),
        "x-csrf-token": "null",
    }


def field(data, path, default=None):
    for part in path.split('.') if path else []:
        if not isinstance(data, dict) or part not in data:
            return default
        data = data[part]
    return data


def normalize(data, aliases):
    if isinstance(data, list):
        return [normalize(v, aliases) for v in data]
    if not isinstance(data, dict):
        return data
    result = {k: normalize(v, aliases) for k, v in data.items()}
    for target, paths in aliases.items():
        for path in paths:
            value = field(result, path)
            if value is not None:
                result[target] = value
                break
    return result


class RecipeRuntime:
    def __init__(self, container):
        self.source = container
        self.plan = container.recipe.runtime
        self._cached = None
        self._sections = {}
        self._lock = asyncio.Lock()

    @staticmethod
    def uncomment(text):
        # Preserve quoted URLs and escaped punctuation while dropping JS comments.
        tokens = r'''("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)|/\*.*?\*/|//[^\r\n]*'''
        return re.sub(tokens, lambda match: match.group(1) or '', text, flags=re.S)

    @classmethod
    def script_text(cls, text):
        if not text:
            return ''
        if '<script' in text.lower():
            soup = BeautifulSoup(text, 'html.parser')
            return '\n'.join(cls.uncomment(node.get_text()) for node in soup.select('script'))
        return cls.uncomment(text)

    def section_root(self, url):
        config = self.plan.get('listing_expansion', {})
        parsed, base = urlparse(url), urlparse(self.source.base_url)
        parts = [part for part in parsed.path.split('/') if part]
        depth = config.get('root_depth', 2)
        if ((parsed.scheme, parsed.netloc) != (base.scheme, base.netloc) or
                not re.search(config.get('entry_path', r'^/[^/]+/'), parsed.path.rstrip('/') + '/') or
                not isinstance(depth, int) or not 1 <= depth <= 8 or len(parts) < depth):
            return None
        return parsed._replace(path='/' + '/'.join(parts[:depth]) + '/', query='', fragment='').geturl()

    async def section_data(self, root):
        config = self.plan['listing_expansion']
        cached = self._sections.get(root)
        if cached and cached[0] > time.monotonic():
            return cached[1:]
        html = await self.source._fetch_html(root)
        soup = BeautifulSoup(html, 'html.parser')
        title = soup.select_one(config['title_selector'])
        title = title.get_text(' ', strip=True) if title else ''
        image = soup.select_one(config['image_selector'])
        image = urljoin(root, image.get('content') or image.get('data-src') or image.get('src') or '') if image else ''
        synopsis = soup.select_one(config['synopsis_selector'])
        metadata = dict(title=title, imageUrl=image,
            synopsis=synopsis.get_text(' ', strip=True) if synopsis else '',
            genres=[node.get_text(' ', strip=True) for node in soup.select(config['genre_selector'])])
        scripts = '\n'.join(self.uncomment(node.get_text()) for node in soup.select('script:not([src])'))
        literal = r'''("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')'''
        pattern = r'\b' + re.escape(config['function']) + r'\s*\(\s*' + literal + r'\s*,\s*' + literal + r'\s*\)'
        import ast
        candidates = []
        for name, path in re.findall(pattern, scripts):
            try:
                candidates.append((ast.literal_eval(name), ast.literal_eval(path).replace(r'\/', '/')))
            except (ValueError, SyntaxError):
                continue
        for card in soup.select('a.oe-panneau[href]:not(.oe-panneau-scan)'):
            raw_href = (card.get('href') or '').strip()
            if not raw_href:
                continue
            title_node = card.select_one('.oe-panneau-titre')
            card_label = title_node.get_text(' ', strip=True) if title_node else card.get_text(' ', strip=True)
            candidates.append((card_label or raw_href.strip('/'), raw_href))
        seen, results = set(), []
        for label, path in candidates:
            clean_segments = [seg.lower() for seg in path.split('/') if seg]
            if path.strip('/') in ('', 'url', 'undefined') or 'scan' in clean_segments:
                continue
            href = urljoin(root, path)
            # The section operation can only navigate below this catalogue entry.
            if not href.startswith(root) or href == root or href in seen:
                continue
            seen.add(href)
            stem = urlparse(href).path[len(urlparse(root).path):].split('/')[0]
            season = re.fullmatch(config.get('season_pattern', r'(?!)'), stem)
            display = f'Saison {season.group(1)}' if season else label.strip()
            version = self.section_version(href)
            results.append(AnimeResult(id=hashlib.sha256(href.encode()).hexdigest()[:16],
                title=f'{title} — {display}' if title else display, url=href,
                imageUrl=image, genres=metadata['genres'], version=version,
                type='Film' if 'film' in stem.lower() else 'Anime', episodeInfo=label.strip(), source=self.source.pkg))
        if len(self._sections) >= 128:
            self._sections.pop(next(iter(self._sections)))
        self._sections[root] = (time.monotonic() + config.get('ttl', 180), metadata, results)
        return metadata, results

    @staticmethod
    def section_version(url):
        voice = urlparse(url).path.rstrip('/').split('/')[-1].lower()
        return 'VOSTFR' if voice == 'vostfr' else 'VF' if re.fullmatch(r'vf\d*', voice) else voice.upper()

    async def _expand_roots(self, items):
        def work_root(item):
            root = self.section_root(item.url)
            return root if root and urlparse(item.url).path.rstrip('/') == urlparse(root).path.rstrip('/') else None

        roots = []
        by_root = {}
        passthrough = []
        for item in items:
            root = work_root(item)
            if root:
                if root not in by_root:
                    roots.append(root)
                    by_root[root] = []
                by_root[root].append(item)
            else:
                passthrough.append(item)

        semaphore = asyncio.Semaphore(5)

        async def expand(root):
            async with semaphore:
                _, sections = await self.section_data(root)
                return root, [item.model_copy(deep=True) for item in sections]

        return work_root, roots, by_root, passthrough, expand

    async def expand_listing(self, items):
        if self.plan.get('listing_expansion', {}).get('kind') != 'script_sections':
            return items
        # Release feeds already point to a season/language. Keep that exact entry;
        # expanding it would lose the selected voice and repeat unrelated seasons.
        work_root, roots, by_root, _, expand = await self._expand_roots(items)

        async def safe_expand(root):
            try:
                _, sections = await expand(root)
                return sections, None
            except VerificationRequired as exc:
                return None, exc
            except Exception:
                return by_root[root], None

        outcome = await asyncio.gather(*(safe_expand(root) for root in roots))
        first_verification = next((exc for _, exc in outcome if exc is not None), None)
        if first_verification and not any(secs for secs, exc in outcome if exc is None and secs):
            raise first_verification
        expanded = {
            root: (secs if secs is not None else by_root[root])
            for root, (secs, _) in zip(roots, outcome)
        }
        results, seen = [], set()
        for item in items:
            for entry in expanded.get(work_root(item), [item]):
                if entry.url not in seen:
                    results.append(entry)
                    seen.add(entry.url)
        return results

    async def expand_listing_stream(self, items, batch_size: int = 12):
        if self.plan.get('listing_expansion', {}).get('kind') != 'script_sections':
            for index in range(0, len(items), batch_size):
                batch = items[index : index + batch_size]
                if batch:
                    yield batch
            return
        _, roots, by_root, passthrough, expand = await self._expand_roots(items)
        seen = set()
        if passthrough:
            unique_passthrough = []
            for entry in passthrough:
                if entry.url not in seen:
                    seen.add(entry.url)
                    unique_passthrough.append(entry)
            if unique_passthrough:
                yield unique_passthrough
        if not roots:
            return

        async def guarded_expand(root):
            try:
                _, sections = await expand(root)
                return root, sections, None
            except VerificationRequired as exc:
                return root, None, exc
            except Exception:
                return root, by_root[root], None

        tasks = [asyncio.create_task(guarded_expand(root)) for root in roots]
        yielded_sections = False
        pending_verification = None
        try:
            for fut in asyncio.as_completed(tasks):
                root, sections, exc = await fut
                if exc is not None:
                    if pending_verification is None:
                        pending_verification = exc
                    continue
                yielded_sections = True
                batch = []
                for entry in sections:
                    if entry.url not in seen:
                        seen.add(entry.url)
                        batch.append(entry)
                if batch:
                    yield batch
            if pending_verification is not None and not yielded_sections:
                raise pending_verification
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()

    async def section_detail(self, url):
        root = self.section_root(url)
        if not root or root.rstrip('/') == url.rstrip('/'):
            return None
        metadata, sections = await self.section_data(root)
        path = urlparse(url).path.rstrip('/')
        section = next((item for item in sections if urlparse(item.url).path.rstrip('/') == path), None)
        if section is None:
            # A language variant uses the same season metadata without opening another season.
            parent = path.rsplit('/', 1)[0]
            section = next((item for item in sections if urlparse(item.url).path.rstrip('/').rsplit('/', 1)[0] == parent), None)
        if section is None:
            return None
        html = await self.source._fetch_html(url)
        version = self.section_version(url)
        episodes = await self.episodes(url, BeautifulSoup(html, 'html.parser'), version)
        return AnimeDetail(title=section.title, url=url, source=self.source.pkg,
            imageUrl=metadata['imageUrl'], synopsis=metadata['synopsis'], genres=metadata['genres'],
            version=version, episodes=episodes or [])


    def url(self, template, **values):
        base = self.source.base_url
        host = urlparse(base)
        raw = template.replace('{base}', base).replace('{api_base}', f'{host.scheme}://api.{host.hostname.removeprefix("www.")}')
        for key, value in values.items():
            raw = raw.replace('{' + key + '}', quote(str(value), safe=''))
        if re.search(r'\{\w+\}', raw):
            raise ValueError('Unresolved recipe URL parameter')
        return urljoin(base + '/', raw)

    async def catalogue(self):
        config = self.plan['catalogue']
        async with self._lock:
            if self._cached and time.monotonic() < self._cached[0]:
                return self._cached[1]
            data = json.loads(await self.source._fetch_html(self.url(config['url']), timeout=40))
            rows = data if isinstance(data, list) and config.get('allow_root_list', not config.get('root')) else field(data, config.get('root', ''))
            if not isinstance(rows, list):
                raise ValueError('Unexpected catalogue payload; expected a JSON list')
            rows = [normalize(r, config.get('aliases', {})) for r in rows if isinstance(r, dict)]
            self._cached = (time.monotonic() + config.get('ttl', 300), rows)
            return rows

    def slug(self, row):
        config = self.plan['catalogue']
        return row.get('slug') or re.sub(r'[^A-Za-z0-9 ]', '', row.get(config.get('slug_field', 'title')) or row.get('title') or '').replace(' ', '-').lower()

    def entries(self, rows):
        config = self.plan['catalogue']
        entries = []
        for row in rows:
            row = normalize(row, config.get('aliases', {}))
            title = row.get('title') or self.slug(row)
            if not title:
                continue
            versions = [(None, None, config.get('version', ''), None)]
            if config['kind'] == 'series':
                versions = [(n, lang, version, season)
                    for n, season in enumerate(row.get('seasons') or [], 1)
                    for lang, version in config['languages'].items()
                    if any(ep.get('languages', {}).get(lang, {}).get('players') for ep in season.get('episodes', []))]
            for season, language, version, _ in versions:
                href = self.url(config['entry_url'], slug=self.slug(row), season=season, language=language)
                ident = row.get('id') if row.get('id') is not None else self.slug(row)
                entries.append(AnimeResult(id=f'{ident}-{season}-{language}' if season else str(ident),
                    title=f'{title} S{season} ({version})' if season else title,
                    url=href, imageUrl=row.get('poster') or '', version=version,
                    genres=[str(g) for g in row.get('genres') or []], source=self.source.pkg))
        return entries

    async def search(self, query):
        if 'catalogue' in self.plan:
            rows = await self.catalogue()
            config = self.plan['catalogue']
            return self.entries([r for r in rows if query.casefold() in json.dumps([field(r, f) for f in config.get('search_fields', ['title', 'slug'])], ensure_ascii=False).casefold()])[:50]
        config = self.plan['search']
        target = self.source.recipe.search_request_path.replace('{query}', quote_plus(query))
        data = json.loads(await self.source._fetch_html(self.url(target)))
        if not isinstance(data, list):
            raise ValueError('Unexpected search payload; expected a JSON list')
        results = []
        for row in data:
            if not isinstance(row, dict) or not row.get(config['title']) or not row.get(config['link']):
                continue
            link = row[config['link']]
            if not link.startswith(('/', 'http')):
                link = config.get('relative_prefix', '') + link
            href = urljoin(self.source.base_url, link)
            image = row.get(config.get('image')) or ''
            if config.get('image_replace'):
                image = image.replace(*config['image_replace'])
            results.append(AnimeResult(id=hashlib.sha256(href.encode()).hexdigest()[:16],
                title=BeautifulSoup(row[config['title']], 'html.parser').get_text(), url=href,
                imageUrl=urljoin(self.source.base_url, image), version=config.get('version', ''), source=self.source.pkg))
        return results

    async def find(self, url):
        slug = urlparse(url).path.rstrip('/').split('/')[-1]
        return next((r for r in await self.catalogue() if self.slug(r) == slug), None)

    def selection(self, url):
        params = parse_qs(urlparse(url).query)
        season = int(params.get('s', ['1'])[0]) - 1
        episode = int(params.get('ep', ['1'])[0]) - 1
        if min(season, episode) < 0:
            raise ValueError('Invalid season or episode')
        return season, episode, params.get('lang', ['vo'])[0]

    async def detail(self, url):
        row = await self.find(url)
        if not row:
            return None
        config = self.plan['catalogue']
        version = config.get('version', '')
        title = row['title']
        episodes = []
        related_seasons = []
        related_anime = []
        if config['kind'] == 'series':
            try:
                season, _, language = self.selection(url)
                version = config['languages'][language]
                data = row['seasons'][season]['episodes']
            except (KeyError, ValueError, IndexError):
                return None
            base_title = title
            title += f' S{season+1}'
            for n, ep in enumerate(data, 1):
                if ep.get('languages', {}).get(language, {}).get('players'):
                    href = url.split('?', 1)[0] + '?' + urlencode({'lang': language, 's': season+1, 'ep': n})
                    episodes.append(Episode(number=n, title=ep.get('title') or f'Épisode {n}', version=version,
                        downloadPageUrl=href, playerUrl=href))
            all_seasons = row.get('seasons') or []
            if len(all_seasons) > 1:
                for s_num, s_obj in enumerate(all_seasons, 1):
                    s_eps = s_obj.get('episodes') or []
                    if not any(ep.get('languages', {}).get(language, {}).get('players') for ep in s_eps):
                        continue
                    s_href = self.url(config['entry_url'], slug=self.slug(row), season=s_num, language=language)
                    related_seasons.append(AnimeResult(
                        id=f'{self.slug(row)}-s{s_num}-{language}',
                        title=s_obj.get('title') or f'{base_title} — Saison {s_num}',
                        imageUrl=row.get('poster') or '',
                        url=s_href,
                        version=version,
                        type='Season',
                        episodeInfo=f'{len(s_eps)} ép.',
                        source=self.source.pkg,
                    ))
            target_genres = {str(g).casefold() for g in (row.get('genres') or []) if g}
            if target_genres:
                try:
                    rows = await self.catalogue()
                    scored = []
                    for cand in rows:
                        if self.slug(cand) == self.slug(row):
                            continue
                        cand_genres = {str(g).casefold() for g in (cand.get('genres') or []) if g}
                        overlap = len(target_genres & cand_genres)
                        if overlap > 0:
                            scored.append((overlap, cand))
                    scored.sort(key=lambda pair: pair[0], reverse=True)
                    for _, cand in scored[:12]:
                        cand_seasons = cand.get('seasons') or []
                        if not cand_seasons:
                            continue
                        cand_href = self.url(config['entry_url'], slug=self.slug(cand), season=1, language=language)
                        related_anime.append(AnimeResult(
                            id=f'{self.slug(cand)}-1-{language}',
                            title=cand.get('title') or self.slug(cand),
                            imageUrl=cand.get('poster') or '',
                            url=cand_href,
                            version=version,
                            type='Suggestion',
                            genres=[str(g) for g in cand.get('genres') or []],
                            source=self.source.pkg,
                        ))
                except Exception:
                    pass
        else:
            episodes = [Episode(number=1, title=title, downloadPageUrl=url, playerUrl=url, version=version)]
        return AnimeDetail(title=title, url=url, imageUrl=row.get('poster') or '', source=self.source.pkg,
            synopsis=BeautifulSoup(row.get('description') or '', 'html.parser').get_text(),
            genres=row.get('genres') or [], version=version, episodes=episodes,
            relatedAnime=related_anime, relatedSeasons=related_seasons)

    def stream(self, url, name='Player', quality='HD', metadata=None):
        from animelab.services.media.contracts import merge_stream_metadata
        result = merge_stream_metadata({'videoUrl': url}, metadata, self.source.base_url + '/')
        stream_type = str((metadata or {}).get('type') or '').lower()
        fmt = 'hls' if ('.m3u8' in url.lower() or 'mpegurl' in stream_type) else 'mp4' if '.mp4' in url.lower() else 'embed'
        result.update(url=url, server=name, name=name, quality=quality, format=fmt)
        return result

    async def _hanime_handshake_players(self, url, config):
        parsed = urlparse(url)
        slug = (parse_qs(parsed.query).get('id') or [''])[0].strip() or parsed.path.rstrip('/').split('/')[-1]
        if not slug:
            return []
        page_url = self.url(config.get('warmup_url') or '{base}/videos/hentai/{slug}', slug=slug)
        player_headers = dict(config.get('headers') or {})
        try:
            await asyncio.to_thread(
                source_http.request,
                'GET',
                page_url,
                headers=self.source._get_headers(),
                timeout=15,
            )
        except VerificationRequired:
            raise VerificationRequired(page_url)
        except Exception:
            pass

        ts = int(time.time())
        token = _hanime_handshake_encrypt({
            'timestamp_unix': ts,
            'directive': 'htv_player_handshake',
            'slug': slug,
        })
        handshake_headers = {
            **self.source._get_headers(),
            **_hanime_signature_headers(ts, self.source.base_url),
        }
        resp = None
        try:
            resp = await asyncio.to_thread(
                source_http.request,
                'POST',
                config['url'],
                headers=handshake_headers,
                content=json.dumps({'token': token}, separators=(',', ':')),
                timeout=20,
            )
        except VerificationRequired:
            page_state = source_http.state(page_url)
            with page_state.condition:
                page_state.blocked_url = page_url
                page_state.blocked_scope = 'domain'
                page_state.last_error = 'challenge'
            raise VerificationRequired(page_url)
        except Exception:
            resp = None

        if resp is not None and 200 <= resp.status_code < 300:
            x_token = resp.headers.get('x-token') or resp.headers.get('X-Token')
            if x_token:
                decoded = _hanime_handshake_decrypt(x_token)
                raw_sources = decoded.get('sources') or []
                normal = [item for item in raw_sources if isinstance(item, dict) and item.get('kind') == 'normal' and item.get('src')]
                selected = normal or [item for item in raw_sources if isinstance(item, dict) and item.get('src')]

                def _sort_height(item):
                    try:
                        return int(item.get('height') or 0)
                    except (TypeError, ValueError):
                        return 0

                streams = []
                for item in sorted(selected, key=_sort_height, reverse=True):
                    src = str(item.get('src') or '').strip()
                    if not src:
                        continue
                    if not src.startswith(('http://', 'https://')):
                        src = urljoin(self.source.base_url.rstrip('/') + '/', src)
                    height = item.get('height')
                    quality = f'{height}p' if height is not None and str(height).isdigit() else (
                        str(height) if height else (item.get('label') or 'HD')
                    )
                    streams.append(self.stream(
                        src,
                        'Hanime',
                        quality,
                        metadata={'headers': player_headers, 'type': item.get('type')},
                    ))
                if streams:
                    return streams

        fallback_url = config.get('fallback_url')
        if fallback_url:
            try:
                raw_fallback = await self.source._fetch_html(self.url(fallback_url, slug=slug))
            except VerificationRequired:
                page_state = source_http.state(page_url)
                with page_state.condition:
                    page_state.blocked_url = page_url
                    page_state.blocked_scope = 'domain'
                    page_state.last_error = 'challenge'
                raise VerificationRequired(page_url)
            data = json.loads(raw_fallback)
            return [
                self.stream(
                    s['url'],
                    server.get('name', 'Player'),
                    str(s.get(config['quality'], 'HD')) + ('p' if str(s.get(config['quality'], '')).isdigit() else ''),
                    metadata={**s, 'headers': {**player_headers, **(s.get('headers') or {})}},
                )
                for server in field(data, config['servers'], [])
                for s in field(server, config['streams'], [])
                if s.get('url')
            ]
        return []

    async def players(self, url):
        config = self.plan.get('players', {})
        response = config.get('response')
        if response == 'hanime_handshake':
            return await self._hanime_handshake_players(url, config)
        if response == 'url':
            row = await self.find(url)
            if not row:
                return []
            try:
                season, episode, language = self.selection(url)
                names = row['seasons'][season]['episodes'][episode]['languages'][language]['players']
            except (ValueError, KeyError, IndexError):
                return []
            sources = []
            for index, name in enumerate(names):
                target = self.url(config['url'], id=row['id'], season_index=season,
                    episode_index=episode, language=language, player_index=index)
                raw = await self.source._fetch_html(target)
                try:
                    link = json.loads(raw)
                except ValueError:
                    link = raw.strip()
                if isinstance(link, str) and link.startswith(('https://', 'http://')):
                    sources.append(self.stream(link, name))
            return sources
        if response == 'streams':
            data = json.loads(await self.source._fetch_html(self.url(config['url'], slug=urlparse(url).path.rstrip('/').split('/')[-1])))
            return [self.stream(s['url'], server.get('name', 'Player'), str(s.get(config['quality'], 'HD')) + ('p' if str(s.get(config['quality'], '')).isdigit() else ''), metadata=s)
                for server in field(data, config['servers'], []) for s in field(server, config['streams'], []) if s.get('url')]
        if response in ('redirects', 'json_html'):
            raw = await self.source._fetch_html(url)
            html = field(json.loads(raw), config['root']) if response == 'json_html' else raw
            soup = BeautifulSoup(html, 'html.parser')
            sources = []
            for item in soup.select(config['selector']):
                if response == 'json_html':
                    episode_id = parse_qs(urlparse(url).query).get('episodeId', [''])[0]
                    target = self.url(config['url'], server_id=item['data-id'], episode_id=episode_id)
                    link = field(json.loads(await self.source._fetch_html(target)), config['link_field'])
                    if link:
                        sources.append(self.stream(urljoin(url, link), item.get_text(strip=True)))
                else:
                    link = item.select_one(config['link'])
                    if not link:
                        continue
                    async with source_http.async_client(headers=self.source._get_headers(), timeout=12, follow_redirects=True) as client:
                        result = await client.get(urljoin(url, link['href']))
                        result.raise_for_status()
                    name = item.select_one(config['name'])
                    name = name.get_text(strip=True) if name else 'Player'
                    language = config['languages'].get(item.get(config['language_attr']), '')
                    stream = self.stream(str(result.url), name)
                    stream['name'] = f'{name} ({language})'
                    sources.append(stream)
            return sources
        return None

    async def episodes(self, url, soup, version):
        config = self.plan.get('episodes', {})
        kind = config.get('kind')
        if not kind:
            return None
        if kind == 'text_pairs':
            node = soup.select_one(config['selector'])
            result = []
            for entry in node.get_text().split() if node else []:
                number, sep, urls = entry.partition(config['separator'])
                try:
                    n = int(float(number))
                except ValueError:
                    continue
                links = [urljoin(url, link) for link in urls.split(',') if link.startswith(('http://', 'https://', '/'))]
                if not sep or not links:
                    continue
                # A local fragment preserves all players without using an invented URL scheme.
                href = links[0] + '#players=' + quote_plus(json.dumps(links)) if len(links) > 1 else links[0]
                result.append(Episode(number=n, title=f'Épisode {number}', playerUrl=href, downloadPageUrl=href, version=version))
            return sorted(result, key=lambda e: e.number)
        if kind == 'js_arrays':
            active_text = str(soup)
            active_url = url
            arrays = self.arrays(active_text, config)
            directory = url if url.endswith('/') else url + '/'
            if not arrays:
                paths = list(re.findall(config['pages_pattern'], self.script_text(active_text)))
                paths.extend(
                    (card.get('href') or '').strip()
                    for card in soup.select('a.oe-panneau[href]:not(.oe-panneau-scan)')
                )
                for path in paths:
                    clean_segments = [seg.lower() for seg in path.split('/') if seg]
                    if path.strip('/') in ('', 'url', 'undefined') or 'scan' in clean_segments:
                        continue
                    sub = urljoin(directory, path.strip('/') + '/')
                    html = await self.source._fetch_html(sub)
                    arrays = self.arrays(html, config)
                    if arrays:
                        active_text, active_url = html, sub
                        break
                    script_text = await self.source._fetch_html(urljoin(sub, config['script_path']))
                    arrays = self.arrays(script_text, config)
                    if arrays:
                        active_text, active_url = script_text, sub
                        break
                if not arrays:
                    script_text = await self.source._fetch_html(urljoin(directory, config['script_path']))
                    arrays = self.arrays(script_text, config)
                    if arrays:
                        active_text = script_text
            token, meta = self.extract_lien_context(active_text)
            result = []
            for n in range(max((len(a) for a in arrays.values()), default=0)):
                raw_items = [a[n] for a in arrays.values() if n < len(a) and a[n]]
                ordered_items = sorted(
                    raw_items,
                    key=lambda item: (
                        1
                        if item.startswith('lien:')
                        and isinstance(meta.get(item.split(':', 1)[1]), list)
                        and len(meta[item.split(':', 1)[1]]) > 1
                        and meta[item.split(':', 1)[1]][1] in (1, 2)
                        else 0
                    ),
                )
                links = []
                for item in ordered_items:
                    if item.startswith('lien:'):
                        lid = item.split(':', 1)[1]
                        params = {'l': lid, 'page': active_url}
                        if token:
                            params['j'] = token
                        resolved = urljoin(active_url, '/api/lien.php?' + urlencode(params))
                    else:
                        resolved = urljoin(active_url, item)
                    if resolved not in links:
                        links.append(resolved)
                if links:
                    href = links[0] + '#players=' + quote_plus(json.dumps(links)) if len(links) > 1 else links[0]
                    result.append(Episode(number=n+1, title=f'Épisode {n+1:02d}', playerUrl=href, downloadPageUrl=href, version=version))
            return result
        if kind == 'json_html':
            canonical = soup.select_one('link[rel="canonical"]')
            page_id = urlparse(canonical.get('href') if canonical else url).path.rstrip('/').rsplit('-', 1)[-1]
            raw = await self.source._fetch_html(self.url(config['url'], page_id=page_id))
            pages = [(url, BeautifulSoup(field(json.loads(raw), config['root']), 'html.parser'))]
        elif kind == 'pages':
            links = list(dict.fromkeys(urljoin(url, a['href']) for a in soup.select(config['pages'])))
            pages = [(link, soup if link == url else BeautifulSoup(await self.source._fetch_html(link), 'html.parser')) for link in links or [url]]
        else:
            raise NotImplementedError('Unsupported episode recipe operation: ' + str(kind))
        results, seen = [], set()
        for page_url, page in pages:
            for item in page.select(config['selector']):
                link = item.select_one(config['link']) if config.get('link') else item
                if not link or not link.get('href'):
                    continue
                href = urljoin(page_url, link['href'])
                if kind == 'json_html':
                    episode_id = parse_qs(urlparse(href).query).get('ep', [''])[0]
                    href = self.url(config['entry_url'], episode_id=episode_id)
                if href in seen:
                    continue
                seen.add(href)
                node = item.select_one(config['number']) if config.get('number') else item
                raw_number = node.get(config.get('number_attr', ''), len(results)+1) if node else len(results)+1
                try:
                    number = int(float(raw_number))
                except (ValueError, TypeError):
                    number = len(results)+1
                results.append(Episode(number=number, title=link.get('title') or link.get_text(' ', strip=True) or f'Épisode {number}',
                    playerUrl=href, downloadPageUrl=href, version=config.get('version', version)))
        return sorted(results, key=lambda e: e.number)

    @classmethod
    def extract_lien_context(cls, text):
        clean = cls.script_text(text or '')
        token_match = re.search(r'\bvar\s+epsJeton\s*=\s*(["\'])([^"\']+)\1', clean)
        token = token_match.group(2).strip() if token_match else ''
        meta = {}
        meta_match = re.search(r'\bvar\s+epsMeta\s*=\s*(\{.*?\})\s*;', clean, re.S)
        if meta_match:
            try:
                parsed = json.loads(meta_match.group(1))
                if isinstance(parsed, dict):
                    meta = parsed
            except ValueError:
                pass
        return token, meta

    @classmethod
    def arrays(cls, text, config):
        # Parse only literal URL or lien:<id> arrays, never evaluate downloaded JavaScript.
        clean = cls.script_text(text or '')
        result = {}
        for name, body in re.findall(config['array_pattern'], clean, re.S):
            tokens = re.findall(r'''(["'])(.*?)\1|(\bnull\b)''', body, re.S)
            parsed = []
            for _, value, _ in tokens:
                val = value.replace(r'\/', '/').strip()
                if val.startswith(('http://', 'https://')) or re.fullmatch(r'lien:[A-Za-z0-9_-]+', val):
                    parsed.append(val)
                else:
                    parsed.append('')
            if any(parsed):
                result[name] = parsed
        return result
