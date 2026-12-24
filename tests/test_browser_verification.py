import time
import asyncio
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from animelab.services.network.verification.browser import BrowserVerificationService
from animelab.services.network.http import SourceHTTPService, VerificationRequired
from animelab.services.network.proxy import proxy_service


@pytest.fixture
def verification(tmp_path, monkeypatch):
    monkeypatch.setattr(proxy_service, 'get_random_proxy', lambda: None)
    transport = SourceHTTPService(storage=tmp_path)
    service = BrowserVerificationService(transport)
    state = transport.state('https://source.example/episode')
    state.blocked_url = 'https://source.example/episode'
    service.jobs['job'] = {'id':'job','domain':'source.example','url':state.blocked_url,
                           'created':time.monotonic(),'mode':'browser','process':None,'window':None}
    service._cdp = AsyncMock(return_value={'userAgent': 'Real browser UA', 'cookies':[
        {'domain':'source.example','name':'cf_clearance','value':'private','expires':time.time()+120},
        {'domain':'other.example','name':'account','value':'unrelated'},
    ]})
    yield service, transport, state
    transport.close()


@pytest.mark.asyncio
async def test_completion_imports_scoped_cookies_without_an_emulated_probe(verification, monkeypatch):
    service, transport, state = verification
    calls=[]
    def request(method,url,**kwargs):
        calls.append((method,url,kwargs))
        return httpx.Response(200,request=httpx.Request(method,url))
    monkeypatch.setattr(transport,'request',request)
    result=await service.complete('job')
    assert result=={'success':True,'domain':'source.example','sessionImported':True,'accessVerified':False}
    assert state.blocked_url is None
    assert [cookie.name for cookie in state.cookies]==['cf_clearance']
    assert calls == []
    assert 'job' not in service.jobs


@pytest.mark.asyncio
async def test_cookie_transfer_failure_keeps_downloads_blocked(verification):
    service, transport, state = verification
    service._cdp.side_effect = ValueError('Cookie exchange failed')
    with pytest.raises(ValueError, match='Cookie exchange failed'):
        await service.complete('job')
    assert state.blocked_url and 'job' in service.jobs


@pytest.mark.asyncio
async def test_shutdown_failure_does_not_resume_the_source(verification, monkeypatch):
    service, transport, state = verification
    monkeypatch.setattr(service.mechanisms['browser'], 'close', AsyncMock(side_effect=OSError('shutdown failed')))
    with pytest.raises(OSError, match='shutdown failed'):
        await service.complete('job')
    assert state.blocked_url and 'job' in service.jobs


@pytest.mark.asyncio
async def test_expired_verification_is_cleaned_up(verification):
    service, transport, state = verification
    service.jobs['job']['created']-=601
    await service.expire()
    assert not service.jobs
    assert state.blocked_url


@pytest.mark.asyncio
async def test_verification_cannot_open_an_arbitrary_domain(verification):
    service, transport, state = verification
    with pytest.raises(ValueError,match='Aucune vérification'):
        await service.start('not-challenged.example')


@pytest.mark.asyncio
async def test_closed_browser_can_be_reopened(verification, monkeypatch):
    import importlib
    module = importlib.import_module('animelab.services.network.verification.browser')
    service, transport, state = verification
    old = MagicMock()
    old.poll.return_value = 0
    service.jobs['job']['process'] = old
    new = MagicMock()
    new.poll.return_value = None
    new.wait.return_value = 0
    monkeypatch.setattr(service, 'installed_browsers', lambda: [{'name': 'installed', 'path': '/fake/browser'}])
    monkeypatch.setattr(module, 'is_safe_url', lambda url: True)
    monkeypatch.setattr(importlib.import_module('animelab.services.network.verification.platform').subprocess, 'Popen', lambda *args, **kwargs: new)
    monkeypatch.setenv('DISPLAY', ':test')
    job = await service.start('SOURCE.EXAMPLE')
    assert job['domain'] == 'source.example' and job['id'] != 'job'
    assert 'job' not in service.jobs and service.jobs[job['id']]['process'] is new
    await service.close()


def test_download_resume_requires_validated_domain(verification, monkeypatch):
    from animelab.services.downloads.manager import DownloadManagerService, library_service
    from animelab.models.download_task import DownloadTask, DownloadStatus
    import importlib
    module=importlib.import_module('animelab.services.downloads.manager')
    service, transport, state = verification
    manager=DownloadManagerService()
    task=DownloadTask(status=DownloadStatus.VERIFICATION_REQUIRED,verificationUrl=state.blocked_url)
    manager.tasks[task.id]=task
    monkeypatch.setattr(module,'source_http',transport)
    monkeypatch.setattr(library_service,'save_task',lambda task:None)
    monkeypatch.setattr(manager,'_trigger_process_queue',lambda:None)
    assert manager.resume_download(task.id) is False
    assert task.status==DownloadStatus.VERIFICATION_REQUIRED
    state.blocked_url=None
    assert manager.resume_verified_domain('other.example')==0
    assert manager.resume_verified_domain('source.example')==1
    assert task.status==DownloadStatus.PENDING and task.verificationUrl is None

@pytest.mark.asyncio
async def test_installed_chrome_cookie_exchange_with_local_server(tmp_path, monkeypatch):
    """Exercise CDP and cookie transfer with a local simulated challenge only."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import subprocess
    import threading
    browser = next(iter(BrowserVerificationService().installed_browsers()), None)
    if not browser:
        pytest.skip('No installed Chrome-family browser')
    observed = []
    browser_ua = []
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            # Chrome can fetch /favicon.ico after its initial page has loaded.
            # Measure the blocked source operation, independently of those real
            # browser requests; the unit probe test covers every transport URL.
            if self.path == '/episode':
                observed.append((self.path, self.headers.get('User-Agent')))
            if self.path == '/verify': browser_ua.append(self.headers.get('User-Agent'))
            verified=self.path=='/verify' or ('access=local-test' in self.headers.get('Cookie','') and self.headers.get('User-Agent') in browser_ua)
            self.send_response(200 if verified else 403)
            if self.path=='/verify': self.send_header('Set-Cookie','access=local-test; Max-Age=120; Path=/')
            if not verified: self.send_header('cf-mitigated','challenge')
            self.send_header('Content-Type','text/html')
            self.end_headers()
            self.wfile.write(b'<html>local fixture</html>')
        def log_message(self,*args): pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    base=f'http://127.0.0.1:{server.server_port}'
    monkeypatch.setattr('animelab.services.network.http.is_safe_url',lambda url:url.startswith(base+'/'))
    monkeypatch.setattr(proxy_service,'get_random_proxy',lambda:None)
    transport=SourceHTTPService(storage=tmp_path/'cookies',min_interval=0)
    service=BrowserVerificationService(transport)
    profile=tmp_path/'profile'
    profile.mkdir()
    browser_log=tmp_path/'browser-startup.log'
    with browser_log.open('wb') as stderr:
        process=subprocess.Popen([browser['path'],'--headless=new',f'--user-data-dir={profile}',
            '--remote-debugging-port=0','--remote-debugging-address=127.0.0.1','--no-first-run',
            '--no-default-browser-check','--disable-background-networking',base+'/verify'],
            stdout=subprocess.DEVNULL,stderr=stderr)
    service.jobs['real']={'id':'real','domain':'127.0.0.1','url':base+'/episode','created':time.monotonic(),
        'mode':'browser','process':process,'window':None,'port_file':profile/'DevToolsActivePort'}
    try:
        with pytest.raises(VerificationRequired): await transport.async_client().get(base+'/episode')
        # A cold browser on a shared runner may take longer than a normal CDP
        # command's readiness budget. Wait for startup explicitly, retaining
        # diagnostics instead of skipping or weakening the browser sandbox.
        deadline=time.monotonic()+30
        port_file=profile/'DevToolsActivePort'
        while time.monotonic()<deadline:
            if process.poll() is not None:
                pytest.fail('Browser exited during startup: '+browser_log.read_text(errors='replace')[-3000:])
            try:
                if port_file.exists() and len(port_file.read_text().splitlines())>=2:
                    break
            except OSError:
                pass
            await asyncio.sleep(0.1)
        else:
            pytest.fail('Browser startup timed out: '+browser_log.read_text(errors='replace')[-3000:])
        # The local fixture page sets a cookie; no production challenge is automated.
        for _ in range(30):
            cookies=(await service._cdp(service.jobs['real'],'Storage.getCookies')).get('cookies',[])
            if any(c['name']=='access' for c in cookies): break
            await asyncio.sleep(0.1)
        assert any(c['name']=='access' for c in cookies)
        identity = await service._cdp(service.jobs['real'], 'Browser.getVersion')
        transport.adopt_browser_identity(base, identity['userAgent'])
        transport.pause_for_webview(base, 'real')
        before = len(observed)
        with pytest.raises(VerificationRequired):
            await transport.async_client().get(base+'/episode', verify_challenge=True)
        assert len(observed) == before
        result=await service.complete('real')
        assert len(observed) == before and process.poll() is not None
        assert transport.state(base).user_agent in browser_ua
        assert result['success'] and transport.state(base).blocked_url is None
        assert (await transport.async_client().get(base+'/episode')).status_code==200
    finally:
        await service.close()
        transport.close()
        server.shutdown()
        server.server_close()


@pytest.mark.asyncio
async def test_compact_chromium_app_args_and_auto_close_detection(tmp_path, monkeypatch):
    import importlib
    from animelab.services.network.verification.platform import ChromiumVerification

    platform_mod = importlib.import_module('animelab.services.network.verification.platform')
    browser_mod = importlib.import_module('animelab.services.network.verification.browser')
    transport = SourceHTTPService(storage=tmp_path / 'cookies', min_interval=0)
    service = BrowserVerificationService(transport)
    state = transport.state('https://source.example/episode')
    state.blocked_url = 'https://source.example/episode'

    launched_args = []
    proc = MagicMock()
    proc.poll.return_value = None
    proc.wait.return_value = 0

    def fake_popen(args, **kwargs):
        launched_args.append(list(args))
        return proc

    service._cdp = AsyncMock(side_effect=lambda job, cmd, params=None: (
        {'userAgent': 'Chrome/130'} if cmd == 'Browser.getVersion'
        else {'targetInfos': [{'targetId': 't1', 'type': 'page', 'url': 'about:blank'}]} if cmd == 'Target.getTargets'
        else {'cookies': []}
    ))
    navigated = []

    async def fake_nav(job, target_id, url):
        navigated.append((target_id, url))
        return True

    service._cdp_navigate = fake_nav
    monkeypatch.setattr(service, 'installed_browsers', lambda: [{'name': 'chrome', 'path': '/fake/chrome'}])
    monkeypatch.setattr(browser_mod, 'is_safe_url', lambda url: True)
    monkeypatch.setattr(platform_mod.subprocess, 'Popen', fake_popen)
    monkeypatch.setenv('DISPLAY', ':0')
    monkeypatch.setattr(service.configuration, 'snapshot', lambda: {'chromiumPath': '', 'headless': False})

    started = await service.start('source.example', mode='browser')
    assert '--app=about:blank' in launched_args[0]
    assert '--window-size=920,740' in launched_args[0]
    assert '--new-window' not in launched_args[0]
    assert navigated == [('t1', 'https://source.example/episode')]

    job = service.jobs[started['id']]
    job['created'] = time.monotonic() - 5.0
    job['capturedCookies'] = [{'name': 'cf_clearance', 'value': 'fresh', 'domain': '.source.example', 'path': '/'}]

    # First tick sees challenge title -> does not auto-close
    service._cdp = AsyncMock(return_value={'targetInfos': [{'targetId': 't1', 'type': 'page', 'url': 'https://source.example/episode', 'title': 'Just a moment...'}]})
    assert await ChromiumVerification.ready_to_auto_close(service, job) is False

    # Two consecutive clean non-challenge ticks with cf_clearance -> auto-closes
    service._cdp = AsyncMock(return_value={'targetInfos': [{'targetId': 't1', 'type': 'page', 'url': 'https://source.example/episode', 'title': 'Anime Catalogue'}]})
    assert await ChromiumVerification.ready_to_auto_close(service, job) is False
    assert await ChromiumVerification.ready_to_auto_close(service, job) is True

    await service.close()
    transport.close()


@pytest.mark.asyncio
async def test_edge_uses_new_window_isolated_profile_and_navigates_newtab(tmp_path, monkeypatch):
    """Edge ignores --app=about:blank; verify unique per-job profile, --new-window, and target navigation."""
    import importlib

    platform_mod = importlib.import_module('animelab.services.network.verification.platform')
    browser_mod = importlib.import_module('animelab.services.network.verification.browser')
    transport = SourceHTTPService(storage=tmp_path / 'cookies', min_interval=0)
    service = BrowserVerificationService(transport)
    state = transport.state('https://animepahe.pw/')
    state.blocked_url = 'https://animepahe.pw/'

    launched_args = []
    procs = []

    def fake_popen(args, **kwargs):
        launched_args.append(list(args))
        p = MagicMock()
        p.pid = 4242 + len(procs)
        p.poll.return_value = None
        p.wait.return_value = 0
        procs.append(p)
        return p

    service._cdp = AsyncMock(side_effect=lambda job, cmd, params=None: (
        {'userAgent': 'Edg/153'} if cmd == 'Browser.getVersion'
        else {
            'targetInfos': [
                {'targetId': 'ext1', 'type': 'background_page', 'url': 'chrome-extension://abc/bg.html'},
                {'targetId': 'tab1', 'type': 'page', 'url': 'edge://newtab/'},
            ]
        } if cmd == 'Target.getTargets'
        else {'cookies': []}
    ))
    navigated = []

    async def fake_nav(job, target_id, url):
        navigated.append((target_id, url))
        return True

    service._cdp_navigate = fake_nav
    killed_cmds = []
    monkeypatch.setattr(service, 'installed_browsers', lambda: [{'name': 'msedge.exe', 'path': r'C:\Edge\msedge.exe'}])
    monkeypatch.setattr(browser_mod, 'is_safe_url', lambda url: True)
    monkeypatch.setattr(platform_mod.subprocess, 'Popen', fake_popen)
    monkeypatch.setattr(platform_mod.subprocess, 'run', lambda cmd, **kw: killed_cmds.append(list(cmd)))
    monkeypatch.setenv('DISPLAY', ':0')
    monkeypatch.setattr(
        service.configuration,
        'snapshot',
        lambda: {'chromiumPath': '', 'headless': False, 'persistSessions': False},
    )

    first = await service.start('animepahe.pw', mode='browser')
    assert '--new-window' in launched_args[0]
    assert 'about:blank' in launched_args[0]
    assert '--app=about:blank' not in launched_args[0]
    assert navigated == [('tab1', 'https://animepahe.pw/')]
    first_profile = next(a for a in launched_args[0] if a.startswith('--user-data-dir='))

    await service.cancel(first['id'])
    second = await service.start('animepahe.pw', mode='browser')
    second_profile = next(a for a in launched_args[1] if a.startswith('--user-data-dir='))
    assert first_profile != second_profile
    if platform_mod.os.name == 'nt':
        assert any('taskkill' in cmd[0].lower() and str(procs[0].pid) in cmd for cmd in killed_cmds)

    await service.cancel(second['id'])
    monkeypatch.setattr(
        service.configuration,
        'snapshot',
        lambda: {'chromiumPath': '', 'headless': False, 'persistSessions': True},
    )
    third = await service.start('animepahe.pw', mode='browser')
    third_profile = next(a for a in launched_args[2] if a.startswith('--user-data-dir='))
    assert third_profile.endswith('/shared') or third_profile.endswith('\\shared')

    await service.close()
    transport.close()


@pytest.mark.asyncio
async def test_webview_cookies_uses_final_records_after_window_closes(tmp_path):
    """Closing a desktop WebView must still read final cookies even after earlier watcher ticks."""
    from animelab.services.network.verification.platform import WebViewVerification

    class FakeWindow:
        def __init__(self):
            self.closed = False
            self.records = [{'name': 'old', 'value': '1', 'domain': 'animepahe.pw', 'path': '/', 'secure': True, 'httpOnly': True}]

        def is_closed(self):
            return self.closed

        def get_cookie_records(self):
            return list(self.records)

        def destroy(self):
            self.closed = True

    win = FakeWindow()
    mech = WebViewVerification()
    job = {'domain': 'animepahe.pw', 'url': 'https://animepahe.pw/', 'window': win}

    initial = await mech.cookies(None, job)
    assert [c['name'] for c in initial] == ['old']

    win.records.append({'name': '__ddg2_', 'value': 'fresh-clearance', 'domain': '.animepahe.pw', 'path': '/', 'secure': True, 'httpOnly': True})
    win.closed = True

    final = await mech.cookies(None, job)
    assert any(c['name'] == '__ddg2_' and c['httpOnly'] is True for c in final)


@pytest.mark.asyncio
async def test_android_persistent_webview_completes_when_closed_with_no_cookies():
    from animelab.services.network.verification.platform import WebViewVerification

    class FakeAndroidWindow:
        persistent_cookie_store = True

        def is_closed(self):
            return True

        def get_cookie_records(self):
            return []

    mech = WebViewVerification()
    job = {'domain': 'xanime.me', 'url': 'https://xanime.me/', 'window': FakeAndroidWindow()}
    assert await mech.cookies(None, job) == []
    assert job['capturedCookies'] == []


def test_windows_verification_webview_helpers():
    from types import SimpleNamespace
    from animelab.desktop.windows_verification_webview import (
        is_allowed_verification_url,
        is_challenge_title,
        same_or_subdomain,
        serialize_webview2_cookie,
    )

    assert same_or_subdomain('https://animepahe.pw/', 'https://animepahe.pw/anime/one-piece') is True
    assert same_or_subdomain('https://animepahe.pw/', 'https://sub.animepahe.pw/') is True
    assert same_or_subdomain('https://animepahe.pw/', 'https://other.example/') is False
    assert is_challenge_title('Just a moment...') is True
    assert is_challenge_title('DDoS-Guard') is True
    assert is_challenge_title('animepahe :: Latest Releases') is False
    assert is_allowed_verification_url('https://animepahe.pw/') is True
    assert is_allowed_verification_url('http://127.0.0.1:8080/') is False
    assert is_allowed_verification_url('javascript:alert(1)') is False

    fake_cookie = SimpleNamespace(
        Name='__ddg2_',
        Value='abc123',
        Domain='.animepahe.pw',
        Path='/',
        IsSecure=True,
        IsHttpOnly=True,
        IsSession=True,
        Expires=None,
        SameSite='Lax',
    )
    rec = serialize_webview2_cookie(fake_cookie, default_domain='animepahe.pw')
    assert rec == {
        'name': '__ddg2_',
        'value': 'abc123',
        'domain': '.animepahe.pw',
        'path': '/',
        'secure': True,
        'httpOnly': True,
        'expires': None,
        'sameSite': 'Lax',
    }

