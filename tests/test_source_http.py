import asyncio
import copy
import threading
import time
from unittest.mock import AsyncMock

import httpx
import pytest
from curl_cffi.requests import Cookies

from animelab.services.network.proxy import proxy_service
from animelab.services.network.http import SourceHTTPService, VerificationRequired, RateLimited, SourceNetworkError, USER_AGENT, PROFILE


class FakeSession:
    def __init__(self, handler, **options):
        self.handler, self.options = handler, options
        self.cookies = Cookies()
        self.closed = False

    def request(self, method, url, **kwargs):
        return self.handler(self, method, url, kwargs)

    def close(self):
        self.closed = True


class RedirectRaw:
    def __init__(self,url,code=200,headers=None):
        self.url,self.status_code,self.headers=url,code,httpx.Headers(headers or {})
        self.content=b'ok'
    def close(self): pass
    def iter_content(self,chunk_size=65536): yield self.content


@pytest.mark.asyncio
@pytest.mark.parametrize('bounded',[False,True])
@pytest.mark.parametrize('follow_ssl',[False,True])
async def test_redirect_scheme_policy_is_respected_before_forwarding_credentials(transport,monkeypatch,bounded,follow_ssl):
    monkeypatch.setattr('animelab.services.network.http.is_safe_url',lambda url:url.startswith(('https://','http://')))
    visited=[]
    def handler(session,method,url,kwargs):
        assert '_follow_ssl_redirects' not in kwargs
        visited.append((url,dict(kwargs['headers'])))
        return RedirectRaw(url,302,{'location':'http://source.example/end'}) if url.endswith('/start') else RedirectRaw(url)
    service=transport(handler)
    options={'_follow_ssl_redirects':follow_ssl,'headers':{'Authorization':'private','Cookie':'private=1'}}
    if bounded:
        result=await service.async_client().get('https://source.example/start',max_response_bytes=1024,**options)
    else:
        result=service.client().get('https://source.example/start',**options)
    assert result.status_code==(200 if follow_ssl else 302)
    assert len(visited)==(2 if follow_ssl else 1)
    if follow_ssl:
        assert 'authorization' not in visited[1][1] and 'cookie' not in visited[1][1]


@pytest.mark.asyncio
@pytest.mark.parametrize('status,expected_method',[(301,'GET'),(302,'GET'),(303,'GET'),(307,'POST'),(308,'POST')])
async def test_bounded_requests_preserve_http_redirect_method_and_body_semantics(transport,status,expected_method):
    visited=[]
    def handler(session,method,url,kwargs):
        visited.append((method,kwargs.get('content'),dict(kwargs['headers'])))
        return RedirectRaw(url,status,{'location':'/end'}) if url.endswith('/start') else RedirectRaw(url)
    service=transport(handler)
    result=await service.async_client().request('POST','https://source.example/start',content=b'private-body',
        headers={'Content-Type':'application/json','Content-Length':'12'},max_response_bytes=1024)
    assert result.status_code==200 and len(visited)==2
    assert visited[1][0]==expected_method
    if expected_method=='GET':
        assert visited[1][1] is None and 'content-type' not in visited[1][2] and 'content-length' not in visited[1][2]
    else:
        assert visited[1][1]==b'private-body'


@pytest.fixture
def transport(tmp_path, monkeypatch):
    monkeypatch.setattr('animelab.services.network.http.is_safe_url', lambda url: url.startswith('https://'))
    monkeypatch.setattr(proxy_service, 'get_random_proxy', lambda: None)
    services = []
    def make(handler, **options):
        instances = []
        def factory(**kwargs):
            s = FakeSession(handler, **kwargs)
            instances.append(s)
            return s
        s = SourceHTTPService(storage=tmp_path, min_interval=0, session_factory=factory, **options)
        s.instances = instances
        services.append(s)
        return s
    yield make
    for service in services:
        service.close()


def response(url, code=200, text='ok', headers=None):
    return httpx.Response(code, text=text, headers=headers, request=httpx.Request('GET', url))


@pytest.mark.asyncio
async def test_sync_async_share_cookies_connections_profile_and_sticky_proxy(transport, monkeypatch):
    requests = []
    proxy = ['http://proxy-one:8080']
    monkeypatch.setattr(proxy_service, 'get_random_proxy', lambda: proxy[0])
    def handler(session, method, url, kwargs):
        requests.append((session.options['proxy'], kwargs['headers']['user-agent'], session.cookies.get_dict()))
        session.cookies.set('session', 'secret', domain='source.example')
        return response(url, headers={'cache-control': 'no-store'})
    service = transport(handler)
    service.client().get('https://source.example/first')
    proxy[0] = 'http://proxy-two:8080'
    await service.async_client().get('https://source.example/second')
    service.client().get('https://other.example/third')
    assert len(service.instances) == 2
    assert requests[1] == ('http://proxy-one:8080', USER_AGENT, {'session': 'secret'})
    assert requests[2][0] == 'http://proxy-two:8080'
    assert requests[2][2] == {}
    assert service.instances[0].options['impersonate'] == PROFILE
    assert all('secret' not in str(x) for x in service.diagnostics())


@pytest.mark.parametrize('delete', [False, True])
def test_stale_lease_does_not_restore_or_overwrite_a_cookie(transport, delete):
    service = transport(lambda *args: None)
    service.import_cookies('https://source.example', [
        {'domain': 'source.example', 'name': 'session', 'value': 'old'}])
    state = service.state('https://source.example')
    with service.lease(state):
        with service.lease(state) as fresh:
            if delete:
                fresh.cookies.delete('session', domain='source.example', path='/')
            else:
                fresh.cookies.set('session', 'new', domain='source.example', path='/')
    assert [c.value for c in state.cookies if c.name == 'session'] == ([] if delete else ['new'])


def test_expiry_persistence_and_deletion(transport, tmp_path):
    def handler(session, method, url, kwargs):
        if url.endswith('delete'):
            session.cookies.delete('clearance', domain='source.example', path='/')
        return response(url, headers={'cache-control': 'no-store'})
    service = transport(handler)
    service.import_cookies('https://source.example', [
        {'name': 'clearance', 'value': 'valid', 'domain': 'source.example', 'expires': time.time()+100},
        {'name': 'expired', 'value': 'old', 'domain': 'source.example', 'expires': time.time()-10},
        {'name': 'foreign', 'value': 'x', 'domain': 'unrelated.example'},
    ])
    assert len(service.state('https://source.example').cookies) == 1
    restored = SourceHTTPService(storage=tmp_path)
    assert len(restored.state('https://source.example').cookies) == 1
    restored.close()
    service.client().get('https://source.example/delete')
    assert len(service.state('https://source.example').cookies) == 0


@pytest.mark.parametrize('code,headers,text', [
    (200, {'cf-mitigated':'challenge'}, 'challenge'),
    (503, {'content-type':'text/html'}, '<html>Just a moment /cdn-cgi/challenge-platform/ cf-chl-token</html>'),
])
def test_challenge_blocks_domain_without_retries(transport, code, headers, text):
    calls = []
    service = transport(lambda s,m,u,k: calls.append(u) or response(u, code, text, headers))
    with pytest.raises(VerificationRequired):
        service.client().get('https://source.example/episode')
    with pytest.raises(VerificationRequired):
        service.client().get('https://source.example/other')
    assert len(calls) == 1
    assert service.diagnostics()[0]['verificationRequired']


def test_plain_403_is_not_a_challenge(transport):
    service = transport(lambda s,m,u,k: response(u,403,headers={'server':'cloudflare'}))
    r = service.client().get('https://source.example/episode')
    with pytest.raises(httpx.HTTPStatusError): r.raise_for_status()
    assert not service.diagnostics()[0]['verificationRequired']


@pytest.mark.asyncio
async def test_bounded_source_html_is_allowed_and_retains_distinct_set_cookies(transport):
    def raw(session,method,url,options):
        result=response(url,200,'<h1>Actual catalogue</h1>',[('content-type','text/html'),('set-cookie','one=1; Path=/'),('set-cookie','two=2; Path=/')])
        result.iter_content=lambda:iter([result.content])
        return result
    service=transport(raw)
    async with service.async_client() as client:
        result=await client.get('https://source.example/catalogue',max_response_bytes=1000)
    assert result.text=='<h1>Actual catalogue</h1>'
    assert len(result.headers.get_list('set-cookie'))==2


@pytest.mark.asyncio
@pytest.mark.parametrize('code',[200,403,503])
async def test_bounded_source_html_still_detects_challenge_before_returning_it(transport,code):
    def raw(session,method,url,options):
        result=response(url,code,'<html>Just a moment /cdn-cgi/challenge-platform/ cf-chl-token</html>',{'content-type':'text/html'})
        result.iter_content=lambda:iter([result.content])
        return result
    service=transport(raw)
    with pytest.raises(VerificationRequired):
        await service.async_client().get('https://source.example/check',max_response_bytes=1000)


def test_rate_limit_respects_retry_after_without_long_blocking_wait(transport):
    calls = []
    service = transport(lambda s,m,u,k: calls.append(u) or response(u,429,headers={'retry-after':'120'}))
    with pytest.raises(RateLimited) as error:
        service.client().get('https://source.example/api')
    assert error.value.retry_after == 120
    assert len(calls) == 1
    assert service.state('https://source.example').cooldown > time.monotonic()+100


def test_tls_errors_and_posts_are_not_retried(transport):
    calls = []
    def fail(s,m,u,k):
        calls.append(u)
        raise RuntimeError('SSL certificate verification failed')
    service = transport(fail)
    with pytest.raises(SourceNetworkError) as exc:
        service.client().get('https://source.example')
    assert exc.value.kind == 'tls'
    assert len(calls) == 1
    service = transport(lambda s,m,u,k: calls.append(u) or response(u,503))
    assert service.client().post('https://source.example').status_code == 503
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_identical_requests_are_grouped_cached_and_expire(transport):
    calls=[]
    def handler(s,m,u,k):
        calls.append(u)
        time.sleep(0.02)
        return response(u,headers={'content-type':'text/html'})
    service=transport(handler,cache_ttl=0.05)
    client=service.async_client()
    result=await asyncio.gather(*(client.get('https://source.example/feed') for _ in range(8)))
    assert len(result)==8 and len(calls)==1
    assert (await client.get('https://source.example/feed')).text=='ok'
    assert len(calls)==1
    await asyncio.sleep(0.06)
    await client.get('https://source.example/feed')
    assert len(calls)==2
    for _ in range(2): await client.get('https://source.example/live.m3u8')
    assert len(calls)==4


def test_unsafe_redirect_is_stopped_before_second_request(transport, monkeypatch):
    calls=[]
    service=transport(lambda s,m,u,k: calls.append(u) or response(u,302,headers={'location':'http://127.0.0.1/private'}))
    with pytest.raises(ValueError): service.client().get('https://source.example/redirect')
    assert len(calls)==1


@pytest.mark.asyncio
async def test_challenge_media_stream_releases_connection(transport):
    class Stream:
        status_code=403
        headers=httpx.Headers({'cf-mitigated':'challenge'})
        url='https://source.example/video.mp4'
        closed=False
        def close(self): self.closed=True
    raw=Stream()
    service=transport(lambda s,m,u,k: raw)
    with pytest.raises(VerificationRequired):
        async with service.async_client().stream('GET',raw.url):
            pytest.fail('Challenge must be intercepted before writing the file')
    assert raw.closed and service.state(raw.url).leased==0


@pytest.mark.asyncio
async def test_download_challenge_is_persisted_without_retry_and_resumes_after_verification(monkeypatch,tmp_path):
    from animelab.services.downloads.manager import DownloadManagerService, library_service
    from animelab.models.download_task import DownloadTask, DownloadStatus
    manager=DownloadManagerService()
    task=DownloadTask(fileUrl='https://cdn.example/episode.mp4', savePath=str(tmp_path/'episode.mp4'))
    challenge=VerificationRequired('https://cdn.example/episode.mp4')
    fail=AsyncMock(side_effect=challenge)
    monkeypatch.setattr(manager,'_download_single_file',fail)
    monkeypatch.setattr(manager,'_trigger_process_queue',lambda: None)
    saved=[]
    monkeypatch.setattr(library_service,'save_task',lambda t:saved.append(t.status))
    manager.tasks[task.id]=task
    await manager._execute_download(task)
    assert task.status==DownloadStatus.VERIFICATION_REQUIRED
    assert task.verificationUrl==challenge.url
    assert fail.await_count==1
    assert saved[-1]==DownloadStatus.VERIFICATION_REQUIRED
    assert task.to_entity().to_task().verificationUrl==challenge.url

@pytest.mark.asyncio
async def test_hls_rate_limit_stops_segment_retries(monkeypatch, tmp_path):
    from animelab.services.downloads.manager import DownloadManagerService
    from animelab.models.download_task import DownloadTask
    blocked = RateLimited(response('https://cdn.example/segment.ts', 429), 120)
    calls = []
    class Client:
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def get(self, url, **kwargs):
            calls.append(url)
            if url.endswith('.ts'): raise blocked
            return response(url, text='#EXTM3U\n#EXTINF:10,\nsegment.ts\n#EXT-X-ENDLIST')
    manager = DownloadManagerService()
    monkeypatch.setattr(manager, '_create_async_client', lambda **kwargs: Client())
    task = DownloadTask(fileName='episode.mp4', savePath=str(tmp_path/'episode.mp4'))
    with pytest.raises(RateLimited):
        await manager._download_hls_segments_native(task, 'https://cdn.example/main.m3u8')
    assert calls == ['https://cdn.example/main.m3u8', 'https://cdn.example/segment.ts']


@pytest.mark.asyncio
async def test_native_hls_aes128_uses_shared_transport_and_correct_media_sequence(monkeypatch,tmp_path):
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives.padding import PKCS7
    from animelab.services.downloads.manager import DownloadManagerService
    from animelab.models.download_task import DownloadTask
    key=b'0123456789abcdef'
    plaintext=b'video segment for unit test'
    padder=PKCS7(128).padder()
    padded=padder.update(plaintext)+padder.finalize()
    encryptor=Cipher(algorithms.AES(key),modes.CBC((42).to_bytes(16,'big'))).encryptor()
    ciphertext=encryptor.update(padded)+encryptor.finalize()
    visited=[]
    async def get(url,**kwargs):
        visited.append(url)
        data=key if url.endswith('key') else ciphertext
        if url.endswith('m3u8'):
            data=b'#EXTM3U\n#EXT-X-MEDIA-SEQUENCE:42\n#EXT-X-KEY:METHOD=AES-128,URI="key"\n#EXTINF:10.0,\nsegment.ts\n#EXT-X-ENDLIST'
        return httpx.Response(200,content=data,request=httpx.Request('GET',url))
    class Client:
        async def __aenter__(self): return self
        async def __aexit__(self,*args): pass
    client=Client()
    client.get=get
    manager=DownloadManagerService()
    monkeypatch.setattr(manager,'_create_async_client',lambda **kwargs:client)
    monkeypatch.setattr(manager,'is_ffmpeg_available',lambda:False)
    monkeypatch.setattr(manager,'_finalize_task',AsyncMock())
    task=DownloadTask(fileName='episode.mp4',savePath=str(tmp_path/'episode.mp4'))
    await manager._download_hls_segments_native(task,'https://cdn.example/main.m3u8')
    assert (tmp_path/'episode.mp4').read_bytes()==plaintext
    assert visited==['https://cdn.example/main.m3u8','https://cdn.example/segment.ts','https://cdn.example/key']

@pytest.mark.asyncio
async def test_stream_checks_redirects_before_opening_destination(transport):
    class Raw:
        def __init__(self,url,status,headers):
            self.url,self.status_code,self.headers=url,status,httpx.Headers(headers)
        def close(self): pass
        def iter_content(self,chunk_size=65536): yield b'video'
    visited=[]
    def handle(s,m,u,k):
        visited.append(u)
        return Raw(u,302,{'content-type':'text/html','location':'https://cdn.example/video'}) if len(visited)==1 else Raw(u,200,{'content-type':'video/mp4'})
    service=transport(handle)
    async with service.async_client().stream('GET','https://source.example/video') as response:
        assert b''.join([chunk async for chunk in response.aiter_bytes()])==b'video'
    assert visited==['https://source.example/video','https://cdn.example/video']
    assert all(state.leased==0 for state in service._domains.values())

@pytest.mark.asyncio
async def test_real_curl_transport_decompresses_once_and_streams_without_buffering(transport,monkeypatch):
    import gzip
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from curl_cffi.requests import Session
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body=gzip.compress(b'actual transport response')
            self.send_response(200)
            self.send_header('Content-Type','text/plain')
            self.send_header('Content-Encoding','gzip')
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            self.wfile.write(body)
        def log_message(self,*args): pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    url=f'http://127.0.0.1:{server.server_port}/test'
    monkeypatch.setattr('animelab.services.network.http.is_safe_url',lambda candidate:candidate==url)
    service=transport(lambda *args:None)
    service.session_factory=Session
    try:
        response=await service.async_client().get(url)
        assert response.text=='actual transport response'
        assert 'content-encoding' not in response.headers
        async with service.async_client().stream('GET',url) as upstream:
            assert b''.join([chunk async for chunk in upstream.aiter_bytes()])==b'actual transport response'
    finally:
        server.shutdown()
        server.server_close()

@pytest.mark.parametrize('code,body', [
    (403, '<title>DDoS-Guard</title><script src="/.well-known/ddos-guard/js-challenge/view.js"></script>'),
    (403, '<div id="cf-error-details">Sorry, you have been blocked</div>'),
    (200, '<title>Verify you are human</title><div class="h-captcha"></div>'),
])
def test_other_protections_and_cloudflare_blocks_include_manual_url(transport, code, body):
    url = 'https://source.example/search?q=one+piece'
    service = transport(lambda s,m,u,k: response(u, code, body, {'content-type': 'text/html'}))
    with pytest.raises(VerificationRequired) as error:
        service.client().get(url)
    assert error.value.to_dict()['url'] == url
    assert service.state(url).blocked_url == url


def test_normal_page_with_captcha_widget_is_not_blocked(transport):
    service = transport(lambda s,m,u,k: response(u,200,'<h1>Catalogue</h1><div class="g-recaptcha"></div>', {'content-type': 'text/html'}))
    assert service.client().get('https://source.example/').status_code == 200
    assert not service.diagnostics()[0]['verificationRequired']

@pytest.mark.asyncio
@pytest.mark.parametrize('streaming', [False, True])
async def test_media_policy_checks_every_redirect_even_when_source_cache_is_warm(transport, streaming):
    from fastapi import HTTPException
    from animelab.media.policy import validate_media_url
    from unittest.mock import patch
    class Raw:
        def __init__(self, url, code, headers):
            self.url, self.status_code, self.headers = url, code, httpx.Headers(headers)
        def close(self): pass
        def iter_content(self, chunk_size=65536): yield b'video'
    visited = []
    def handle(session, method, url, kwargs):
        visited.append(url)
        assert '_url_validator' not in kwargs
        if url.endswith('/start'):
            if streaming:
                return Raw(url, 302, {'location': 'https://outside.example/file', 'content-type': 'video/mp4'})
            return response(url, 302, headers={'location': 'https://outside.example/file'})
        if streaming:
            return Raw(url, 200, {'content-type': 'video/mp4'})
        return response(url)
    service = transport(handle)
    if not streaming:
        service.client().get('https://allowed-source.example/start')  # Shared cache populated without media policy.
        visited.clear()
    with patch.dict('os.environ', {'ANIMELAB_SHARED_WORKER': '1', 'ANIMELAB_MEDIA_DOMAINS': 'allowed-source.example'}):
        client = service.async_client(url_validator=validate_media_url)
        with pytest.raises(HTTPException) as error:
            if streaming:
                async with client.stream('GET', 'https://allowed-source.example/start'):
                    pytest.fail('A forbidden destination must not be opened')
            else:
                await client.get('https://allowed-source.example/start')
        assert error.value.status_code == 400
    assert visited == ['https://allowed-source.example/start']
    assert all(state.leased == 0 for state in service._domains.values())


def test_browser_identity_is_scoped_persisted_and_used_for_metadata_and_cache(transport, tmp_path):
    calls = []
    def handler(session, method, url, kwargs):
        calls.append(kwargs['headers'])
        assert session.options['default_headers'] is False
        return response(url)
    service = transport(handler)
    url = 'https://source.example/catalogue'
    service.client().get(url, headers={'User-Agent': 'Extension supplied UA'})
    assert calls[-1]['user-agent'] == 'Extension supplied UA'
    service.import_cookies(url, [
        {'name': 'cf_clearance', 'value': 'old', 'expires': time.time()+3600},
        {'name': 'account', 'value': 'login', 'expires': time.time()+3600}])
    state = service.state(url)
    service.adopt_browser_identity(url, 'Actual browser UA', (state.proxy, state.generation))
    assert [c.name for c in state.cookies] == ['account']
    service.client().get(url, headers={'User-Agent': 'Extension supplied UA', 'sec-ch-ua-platform': '"Windows"'})
    assert calls[-1]['user-agent'] == 'Actual browser UA'
    assert 'sec-ch-ua-platform' not in calls[-1]
    assert service.state('https://other.example/').user_agent is None
    restarted = SourceHTTPService(storage=tmp_path)
    try:
        assert restarted.state(url).user_agent == 'Actual browser UA'
        assert [c.name for c in restarted.state(url).cookies] == ['account']
    finally:
        restarted.close()
    service.adopt_browser_identity(url, 'Updated browser UA')
    before = len(calls)
    service.client().get(url, headers={'User-Agent': 'Extension supplied UA', 'sec-ch-ua-platform': '"Windows"'})
    assert len(calls) == before+1 and calls[-1]['user-agent'] == 'Updated browser UA'


@pytest.mark.asyncio
async def test_stream_and_redirect_use_their_own_domain_browser_identity(transport):
    seen = []
    def handler(session, method, url, kwargs):
        seen.append((url, kwargs['headers']['user-agent']))
        return RedirectRaw(url, 302, {'location': 'https://cdn.example/video.mp4'}) if 'source.example' in url else RedirectRaw(url)
    service = transport(handler)
    service.adopt_browser_identity('https://source.example', 'Source browser UA')
    service.adopt_browser_identity('https://cdn.example', 'CDN browser UA')
    async with service.async_client().stream('GET', 'https://source.example/watch', headers={'User-Agent': 'Extension UA'}) as stream:
        assert b''.join([chunk async for chunk in stream.aiter_bytes()]) == b'ok'
    assert [ua for _, ua in seen] == ['Source browser UA', 'CDN browser UA']


@pytest.mark.parametrize('value', ['', 'UA\r\nCookie: injected=1', 'UA\x00', 'é', 'A'*2049])
def test_browser_identity_rejects_invalid_headers_without_mutating_session(transport, value):
    service = transport(lambda *args: None)
    with pytest.raises(ValueError):
        service.adopt_browser_identity('https://source.example', value)
    assert service.state('https://source.example').user_agent is None


def test_browser_identity_never_survives_a_route_change_or_wrong_owner_route(transport):
    from animelab.errors import APIProblem
    service = transport(lambda *args: None)
    state = service.state('https://source.example')
    service.adopt_browser_identity('https://source.example', 'Browser UA')
    route = (state.proxy, state.generation)
    service._change_proxy(state, 'http://new-route.example:8080')
    assert state.user_agent is None
    with pytest.raises(APIProblem):
        service.adopt_browser_identity('https://source.example', 'Stale browser UA', route)


def test_legacy_random_agent_preference_now_uses_a_stable_native_default(monkeypatch):
    from animelab.services.network.http import source_http
    monkeypatch.setattr(source_http, 'default_user_agent', 'Actual default WebView UA')
    monkeypatch.setattr(proxy_service, 'selected_user_agent', 'Random (Rotator)')
    assert {proxy_service.get_user_agent() for _ in range(12)} == {'Actual default WebView UA'}


@pytest.mark.parametrize('status', [403, 503])
def test_custom_cloudflare_html_refusal_offers_assisted_verification(transport, status):
    service = transport(lambda s, m, u, k: response(u, status, text='<html>Accès refusé par le site</html>',
        headers={'server': 'cloudflare', 'content-type': 'text/html'}))
    with pytest.raises(VerificationRequired): service.client().get('https://source.example')
    assert service.state('https://source.example').proxy is None


@pytest.mark.asyncio
@pytest.mark.parametrize('mode', ['request', 'bounded', 'stream'])
@pytest.mark.parametrize('interstitial', [False, True])
async def test_optional_file_refusal_does_not_poison_other_source_operations(transport, mode, interstitial):
    blocked = 'https://source.example/optional/episodes.js'
    search = 'https://source.example/catalogue/?search=Bleach'
    visited = []
    class Raw(RedirectRaw):
        def __init__(self, url, code, headers, body):
            super().__init__(url, code, headers)
            self.content = body
    def handle(session, method, url, kwargs):
        visited.append(url)
        if url == blocked:
            return Raw(url, 403, {'content-type': 'text/html', 'server': 'cloudflare',
                **({'cf-mitigated': 'challenge'} if interstitial else {})},
                b'<div id="cf-error-details">Sorry, you have been blocked</div>')
        return Raw(url, 200, {'content-type': 'application/json'}, b'Bleach')
    service = transport(handle)
    async def fetch(url, **kwargs):
        if mode == 'stream':
            async with service.async_client().stream('GET', url, **kwargs) as stream:
                return b''.join([chunk async for chunk in stream.aiter_bytes()])
        response = await service.async_client().get(url,
            **({'max_response_bytes': 4096} if mode == 'bounded' else {}), **kwargs)
        return response.content
    with pytest.raises(VerificationRequired):
        await fetch(blocked)
    assert service.state(blocked).blocked_scope == ('domain' if interstitial else 'url')
    # Neither type of refusal should blindly retry the rejected resource.
    with pytest.raises(VerificationRequired):
        await fetch(blocked)
    assert visited == [blocked]
    if interstitial:
        with pytest.raises(VerificationRequired):
            await fetch(search)
        assert visited == [blocked]
    else:
        assert await fetch(search) == b'Bleach'
        # Opening a managed browser still pauses every request on this host,
        # including operations with the internal challenge-verification flag.
        service.pause_for_webview(blocked, 'reader')
        before = list(visited)
        with pytest.raises(VerificationRequired):
            await fetch(search, verify_challenge=True)
        assert visited == before
        service.release_webview(blocked, 'reader')
        assert await fetch(search) == b'Bleach'


def test_inflight_file_refusal_does_not_downgrade_a_recorded_domain_challenge(transport):
    service = transport(lambda *args: None)
    challenge_url = 'https://source.example/catalogue/'
    file_url = 'https://source.example/optional/episodes.js'
    state = service.state(challenge_url)
    for url, headers in [(challenge_url, {'cf-mitigated': 'challenge'}), (file_url, {})]:
        response = httpx.Response(403, headers={'content-type': 'text/html', 'server': 'cloudflare', **headers},
                                  text='Sorry, you have been blocked', request=httpx.Request('GET', url))
        with pytest.raises(VerificationRequired):
            service.classify(state, response, url)
    assert state.blocked_url == challenge_url
    assert state.blocked_scope == 'domain'
    assert service.verification_required(state, 'https://source.example/another-page')


def test_legacy_clearance_with_unknown_agent_is_removed_even_if_new_default_matches_browser(transport):
    service = transport(lambda *args: None)
    url = 'https://source.example'
    service.default_user_agent = 'Native browser UA'
    service.import_cookies(url, [{'name': 'cf_clearance', 'value': 'legacy'}, {'name': 'account', 'value': 'login'}])
    service.adopt_browser_identity(url, 'Native browser UA')
    assert [c.name for c in service.state(url).cookies] == ['account']


@pytest.mark.asyncio
@pytest.mark.parametrize('message,kind', [('Could not resolve host', 'dns'), ('Operation timed out', 'timeout'), ('SSL certificate problem', 'tls')])
async def test_stream_opening_preserves_network_failure_category_without_considering_proxy(transport, monkeypatch, message, kind):
    from curl_cffi.requests.exceptions import RequestException
    def handler(*args): raise RequestException(message)
    service = transport(handler)
    monkeypatch.setattr(service, 'rotate_proxy', lambda *args, **kwargs: pytest.fail('A network error must not consider a proxy'))
    with pytest.raises(SourceNetworkError) as caught:
        async with service.async_client().stream('GET', 'https://source.example/video.mp4'):
            pass
    assert caught.value.kind == kind


@pytest.mark.asyncio
async def test_stream_allows_disguised_binary_media_with_text_html_header(transport):
    payload = bytes(range(256)) * 16 + b'\x00\xffsegment-tail'

    class StreamRaw(RedirectRaw):
        def iter_content(self, chunk_size=65536):
            yield payload[:1024]
            yield payload[1024:]

    service = transport(lambda *args: StreamRaw('https://cdn.example/seg.html', 200, {'content-type': 'text/html; charset=utf-8'}))
    async with service.async_client().stream('GET', 'https://cdn.example/seg.html') as resp:
        received = b''.join([chunk async for chunk in resp.aiter_bytes()])
    assert received == payload


@pytest.mark.asyncio
async def test_stream_still_rejects_actual_html_and_non_html_403(transport):
    class StreamRaw(RedirectRaw):
        def __init__(self, url, code, headers, chunks):
            super().__init__(url, code, headers)
            self._chunks = chunks

        def iter_content(self, chunk_size=65536):
            yield from self._chunks

    html_service = transport(lambda *args: StreamRaw(
        'https://cdn.example/err.mp4',
        200,
        {'content-type': 'text/html; charset=utf-8'},
        [b'<!DOCTYPE html><html><body>Not found</body></html>'],
    ))
    with pytest.raises(httpx.HTTPStatusError, match='Réponse HTML reçue à la place du média'):
        async with html_service.async_client().stream('GET', 'https://cdn.example/err.mp4'):
            pass

    api_service = transport(lambda *args: StreamRaw(
        'https://cdn.example/forbidden.ts',
        403,
        {'content-type': 'application/json'},
        [b'{"error": "forbidden"}'],
    ))
    with pytest.raises(httpx.HTTPStatusError) as exc_info:
        async with api_service.async_client().stream('GET', 'https://cdn.example/forbidden.ts'):
            pass
    assert exc_info.value.response.status_code == 403
    assert 'Réponse HTML reçue à la place du média' not in str(exc_info.value)


@pytest.mark.asyncio
async def test_source_http_and_stream_pin_validated_dns_ips(tmp_path, monkeypatch):
    from curl_cffi.const import CurlOpt
    from animelab.security import policy as security

    monkeypatch.setattr(proxy_service, 'get_random_proxy', lambda: None)
    monkeypatch.setattr(security, '_resolve_dns', lambda host: ['93.184.216.34'] if host == 'pinned.example' else ['2606:4700:4700::1111'])
    ok, host, port, ips = security.resolve_safe_url('https://pinned.example:8443/ep1')
    assert ok and host == 'pinned.example' and port == 8443 and ips == ['93.184.216.34']

    # Private/rebinding IPs must fail resolve_safe_url
    monkeypatch.setattr(security, '_resolve_dns', lambda _h: ['93.184.216.34', '127.0.0.1'])
    bad_ok, *_ = security.resolve_safe_url('https://rebind.example/')
    assert bad_ok is False

    # Validated IPv4 and IPv6 pinning on both SourceHTTPService.request and SourceStream
    monkeypatch.setattr(security, '_resolve_dns', lambda host: ['93.184.216.34'] if host == 'v4.example' else ['2606:4700:4700::1111'])
    setopt_calls = []

    class FakeCurl:
        def setopt(self, opt, val):
            setopt_calls.append((opt, list(val)))

    class PinnedSession(FakeSession):
        def __init__(self, handler, **options):
            super().__init__(handler, **options)
            self.curl = FakeCurl()

    def ok_handler(session, method, url, kwargs):
        assert (CurlOpt.RESOLVE, ['v4.example:443:93.184.216.34']) in setopt_calls or (
            CurlOpt.RESOLVE, ['v6.example:443:[2606:4700:4700::1111]']
        ) in setopt_calls
        return RedirectRaw(url, 200, {'content-type': 'video/mp4'})

    svc = SourceHTTPService(storage=tmp_path, min_interval=0, session_factory=lambda **kw: PinnedSession(ok_handler, **kw))
    try:
        res = svc.client().get('https://v4.example/page')
        assert res.status_code == 200
        assert setopt_calls == [
            (CurlOpt.RESOLVE, ['v4.example:443:93.184.216.34']),
            (CurlOpt.RESOLVE, ['-v4.example:443']),
        ]

        setopt_calls.clear()
        async with svc.async_client().stream('GET', 'https://v6.example/media.mp4') as stream_resp:
            assert stream_resp.status_code == 200
        assert setopt_calls == [
            (CurlOpt.RESOLVE, ['v6.example:443:[2606:4700:4700::1111]']),
            (CurlOpt.RESOLVE, ['-v6.example:443']),
        ]
    finally:
        svc.close()


@pytest.mark.asyncio
async def test_dns_ipv4_first_multi_ip_resolve_and_empty_not_cached(tmp_path, monkeypatch):
    from curl_cffi.const import CurlOpt

    from animelab.security import policy as security
    from animelab.services.network.http import SourceNetworkError

    monkeypatch.setattr(proxy_service, 'get_random_proxy', lambda: None)
    security._DNS_CACHE.clear()
    ordered = security._order_resolved_ips(['2606:4700::1111', '93.184.216.34', '93.184.216.34', '198.51.100.2'])
    assert ordered == ['93.184.216.34', '198.51.100.2', '2606:4700::1111']

    # Failed / empty DNS lookup must NEVER be cached so the next lookup retries socket.getaddrinfo.
    calls = {'n': 0}

    def flaky_getaddrinfo(host, port):
        calls['n'] += 1
        if calls['n'] == 1:
            raise OSError('Temporary failure in name resolution')
        return [
            (10, 1, 6, '', ('2606:4700::1111', 0, 0, 0)),
            (2, 1, 6, '', ('93.184.216.34', 0)),
            (2, 1, 6, '', ('198.51.100.2', 0)),
        ]

    monkeypatch.setattr(security.socket, 'getaddrinfo', flaky_getaddrinfo)
    assert security._resolve_dns('flaky-cdn.example') == []
    assert 'flaky-cdn.example' not in security._DNS_CACHE
    resolved = security._resolve_dns('flaky-cdn.example')
    assert resolved == ['93.184.216.34', '198.51.100.2', '2606:4700::1111']
    assert calls['n'] == 2

    # Detailed SSRF check distinguishes transient DNS failures from hard SSRF blocks.
    monkeypatch.setattr(security, '_resolve_dns', lambda _h: [])
    ok, reason, *_ = security.resolve_safe_url_detailed('https://missing-dns.example/path')
    assert ok is False and reason == 'dns_failed'

    ok_bad, reason_bad, *_ = security.resolve_safe_url_detailed('http://127.0.0.1/secret')
    assert ok_bad is False and reason_bad == 'ssrf_blocked'

    # SourceHTTPService converts dns_failed into retryable SourceNetworkError('dns', ...),
    # while SSRF still fails loudly as ValueError.
    monkeypatch.setattr(security, '_resolve_dns', lambda _h: [])
    svc = SourceHTTPService(storage=tmp_path, min_interval=0)
    try:
        with pytest.raises(SourceNetworkError) as caught:
            svc.client().get('https://transient-dns.example/feed')
        assert caught.value.kind == 'dns'
        with pytest.raises(ValueError, match='URL source non autorisée'):
            svc.client().get('http://127.0.0.1/internal')
    finally:
        svc.close()

    # Multi-IP pinning formats comma-separated IPv4 + bracketed IPv6 entries for CurlOpt.RESOLVE.
    monkeypatch.setattr(
        security,
        '_resolve_dns',
        lambda _h: ['93.184.216.34', '2606:4700:4700::1111'],
    )
    setopt_calls = []

    class MultiCurl:
        def setopt(self, opt, val):
            setopt_calls.append((opt, list(val)))

    class MultiSession(FakeSession):
        def __init__(self, handler, **options):
            super().__init__(handler, **options)
            self.curl = MultiCurl()

    svc_multi = SourceHTTPService(
        storage=tmp_path,
        min_interval=0,
        session_factory=lambda **kw: MultiSession(
            lambda s, m, u, kw: RedirectRaw(u, 200, {'content-type': 'text/html'}),
            **kw,
        ),
    )
    try:
        resp = svc_multi.client().get('https://dualstack.example/list')
        assert resp.status_code == 200
        assert setopt_calls == [
            (CurlOpt.RESOLVE, ['dualstack.example:443:93.184.216.34,[2606:4700:4700::1111]']),
            (CurlOpt.RESOLVE, ['-dualstack.example:443']),
        ]
    finally:
        svc_multi.close()
