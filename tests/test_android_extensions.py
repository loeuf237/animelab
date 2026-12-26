"""Python/native boundary contracts; actual APK execution is tested on Android."""
import copy
import json
from unittest.mock import AsyncMock

import pytest

from animelab.services.extensions import android as native
from animelab.services.extensions.service import ExtensionService
from animelab.services.network.http import VerificationRequired


def package(pkg='fixture.one', source='1152921504606846977'):
    return {'pkg':pkg,'name':'Fixture','version':'17.1','versionCode':'1','signer':'a'*64,
            'trusted':True,'state':'loaded','compatible':True,
            'sources':[{'id':source,'name':'Français','lang':'fr','baseUrl':'https://fixture.example','supportsLatest':True}]}


@pytest.fixture
def host(tmp_path,monkeypatch):
    monkeypatch.setattr(native,'_bridge',None)
    service=ExtensionService(str(tmp_path/'extensions.sqlite'))
    monkeypatch.setattr(native,'_bridge',object())
    packages=[]
    monkeypatch.setattr(native,'discover',lambda:copy.deepcopy(packages))
    return service,packages


def test_native_discovery_retains_ids_and_source_instance_metadata(host):
    service,packages=host
    first=package()
    first['sources'].append({**first['sources'][0],'id':'1152921504606846978','lang':'en'})
    packages.append(first)
    service.sync_android_extensions()
    sources=service.get_enabled_container_sources()
    assert len(sources)==2
    assert {s.source_id for s in sources}=={'aniyomi:1152921504606846977','aniyomi:1152921504606846978'}
    assert service.get_container_source_by_id('fixture.one') is None
    from animelab.services.sources.registry import SourceRegistry
    assert {entry.id for entry in SourceRegistry(natives={},extensions=service).all()}=={source.source_id for source in sources}
    from animelab.services.sources.settings import SourceSettingsService
    settings=SourceSettingsService(service.db_path).get_all_sources_with_settings()
    assert {s['id'] for s in settings if s['type']=='imported'}=={source.source_id for source in sources}
    source=sources[0]
    service.set_source_alias('fixture.one',source.source_id)
    assert service.get_container_source_by_id('fixture.one') is source
    assert SourceRegistry(natives={},extensions=service).get('fixture.one').id==source.source_id
    source._episodes['https://fixture.example/episode']={'memo':{'cursor':'native'}}
    service.sync_android_extensions()
    assert service.get_container_source_by_id(source.source_id) is source
    assert source._episodes['https://fixture.example/episode']['memo']['cursor']=='native'
    packages[0]['sources'][0]['baseUrl']='https://mirror.example'
    service.sync_android_extensions()
    assert service.get_container_source_by_id(source.source_id) is source
    assert source.base_url=='https://mirror.example' and source._episodes=={}
    packages[0]['lastUpdateTime']='changed-even-with-the-same-version-code'
    service.sync_android_extensions()
    assert service.get_container_source_by_id(source.source_id) is not source
    service.set_source_state(source.source_id,{'enabled':False})
    assert len(service.get_enabled_container_sources())==1


def test_external_uninstall_retains_stub_without_claiming_installation(host):
    service,packages=host
    packages.append(package())
    service.sync_android_extensions()
    assert service.get_visible_extensions()[0]['is_installed']
    packages.clear()
    service.sync_android_extensions()
    assert not service.get_enabled_container_sources()
    with service._get_conn() as conn:
        row=conn.execute('SELECT installed_code,is_enabled,catalog_state FROM imported_extensions').fetchone()
        assert tuple(row)==(None,1,'missing')  # Remember intent while the source is unavailable.
    assert service.get_visible_extensions()[0]['is_enabled'] is False
    assert service.retained_source_descriptors()[0]['source_key']=='aniyomi:1152921504606846977'


def test_no_recipe_is_counted_as_installed_apk(host):
    service,_=host
    with service._get_conn() as conn:
        conn.execute("INSERT INTO extension_repos(url,name) VALUES ('https://repo.example','Repo')")
        conn.execute("INSERT INTO imported_extensions(repo_id,pkg,name,lang,version,installed_version,is_enabled,recipe_json) VALUES (1,'fixture.one','Fixture','fr','1','1',1,'{}')")
    row=service.get_visible_extensions()[0]
    assert row['is_installed'] is False and row['is_enabled'] is False and row['installed_version'] is None


def test_collision_does_not_replace_another_package_or_publish_partial_map(host):
    service,packages=host
    packages.append(package())
    service.sync_android_extensions()
    original=service.get_enabled_container_sources()[0]
    packages.append(package(pkg='fixture.two'))
    with pytest.raises(ValueError,match='Collision'):
        service.sync_android_extensions()
    assert service.get_enabled_container_sources()==[original]
    with service._get_conn() as conn:
        assert conn.execute('SELECT count(*) FROM extension_sources').fetchone()[0]==1


@pytest.mark.asyncio
async def test_installer_pending_does_not_mean_installed(host,monkeypatch,tmp_path):
    service,_=host
    with service._get_conn() as conn:
        conn.execute("INSERT INTO extension_repos(url,name) VALUES ('https://repo.example','Repo')")
        conn.execute("INSERT INTO imported_extensions(repo_id,pkg,name,lang,apk_url) VALUES (1,'fixture.one','Fixture','fr','https://repo.example/a.apk')")
    expected={'success':True,'pending':True,'is_installed':False,'operation':{'state':'waiting_user'}}
    installer=AsyncMock(return_value=expected)
    monkeypatch.setattr(service,'install_android_extension',installer)
    assert await service.toggle_extension(1,True)==expected
    assert service.get_visible_extensions()[0]['is_installed'] is False


@pytest.mark.asyncio
async def test_native_call_cancellation_reaches_worker(monkeypatch):
    import asyncio
    import threading
    entered=threading.Event()
    release=threading.Event()
    class Bridge:
        def invoke(self,raw):
            self.operation=json.loads(raw)['operationId']; entered.set(); release.wait(2)
            return '{"ok":true,"result":{}}'
        def cancel(self,operation):
            assert operation==self.operation
            release.set()
    bridge=Bridge()
    monkeypatch.setattr(native,'_bridge',bridge)
    task=asyncio.create_task(native.invoke('fixture.one','search','123'))
    await asyncio.to_thread(entered.wait,2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert release.is_set()


@pytest.mark.asyncio
async def test_native_requests_keep_unicode_within_the_jni_character_budget(monkeypatch):
    class Bridge:
        def invoke(self,payload):
            assert '日本語' in payload and '\\u65e5' not in payload
            return '{"ok":true,"result":{}}'
    monkeypatch.setattr(native,'_bridge',Bridge())
    assert await native.invoke('fixture.one','search','123',{'query':'日本語'})=={}


def test_native_network_verification_is_not_hidden():
    with pytest.raises(VerificationRequired) as error:
        native.unpack('{"ok":false,"code":"verification_required","url":"https://fixture.example/check"}')
    assert error.value.domain=='fixture.example'


def test_native_default_user_agent_matches_the_verification_session(monkeypatch):
    import android_runtime
    from animelab.services.network.http import source_http
    monkeypatch.setattr(source_http, 'default_user_agent', 'Actual Android WebView UA')
    assert json.loads(android_runtime.extension_http('{"action":"user_agent"}'))=={'userAgent':'Actual Android WebView UA'}


@pytest.mark.parametrize('kind,expected',[
    ('dns','network_dns'),('tls','network_tls'),('timeout','network_timeout'),('network','network_error')])
def test_android_network_gateway_keeps_the_failure_category(monkeypatch,kind,expected):
    import android_runtime
    from animelab.services.network.http import source_http, SourceNetworkError
    class FailedClient:
        async def __aenter__(self):
            raise SourceNetworkError('Private transport details must remain private',kind,'https://fixture.example')
        async def __aexit__(self,*args):
            return False
    monkeypatch.setattr(source_http,'async_client',lambda **kwargs:FailedClient())
    payload=json.dumps({'method':'GET','url':'https://fixture.example','body':''})
    assert json.loads(android_runtime.extension_http(payload))=={'error':expected}


@pytest.mark.parametrize('options,timeout,follow_ssl',[
    ({},30,True),({'readTimeoutMillis':4000,'followRedirects':False,'followSslRedirects':False},4,False),
    ({'readTimeoutMillis':0},30,True),({'readTimeoutMillis':90000},30,True)])
def test_android_network_gateway_keeps_derived_client_policy_within_parent_budgets(monkeypatch,options,timeout,follow_ssl):
    import android_runtime
    import httpx
    from animelab.services.network.http import source_http
    class Client:
        async def __aenter__(self): return self
        async def __aexit__(self,*args): return False
        async def request(self,method,url,**kwargs):
            assert kwargs['_follow_ssl_redirects'] is follow_ssl
            assert kwargs['max_response_bytes']==16_000_000
            return httpx.Response(200,text='controlled',request=httpx.Request(method,url))
    def client(**kwargs):
        assert kwargs=={'timeout':timeout,'follow_redirects':options.get('followRedirects',True)}
        return Client()
    monkeypatch.setattr(source_http,'async_client',client)
    payload=json.dumps({'method':'GET','url':'https://fixture.example','body':'',**options})
    assert json.loads(android_runtime.extension_http(payload))['status']==200


@pytest.mark.parametrize('code,status,category',[
    ('extension_abi_incompatible',422,'validation'),('rate_limited',429,'rate_limit'),
    ('extension_untrusted',409,'permission'),('extension_runtime_timeout',504,'internal'),
    ('source_operation_unsupported',400,'validation'),('network_dns',502,'network')])
def test_native_failures_keep_their_actual_category(code,status,category):
    from animelab.errors import APIProblem
    with pytest.raises(APIProblem) as caught:
        native.unpack(json.dumps({'ok':False,'code':code}))
    assert caught.value.status==status and caught.value.problem.category==category


@pytest.mark.asyncio
async def test_catalogue_and_episode_memos_survive_callbacks(monkeypatch):
    source=native.AndroidAPKSource(package(),package()['sources'][0])
    source._result({'url':'/anime','title':'Fixture','memo':{'ticket':'x'}})
    call=AsyncMock(return_value={'anime':{'url':'/anime','title':'Fixture'},'episodes':[
        {'url':'/ep','name':'1.5','episode_number':1.5,'memo':{'ticket':'y'}}]})
    monkeypatch.setattr(source,'call',call)
    detail=await source.get_anime_detail('https://fixture.example/anime')
    assert call.call_args.args[1]['memo']=={'ticket':'x'}
    assert detail.episodes[0].nativeMetadata['episode_number']==1.5
    call.return_value=[{'hosterName':'Fixture','videoList':[]}]
    await source.get_episode_sources('https://fixture.example/ep')
    assert call.call_args.args[1]['memo']=={'ticket':'y'}


@pytest.mark.asyncio
async def test_bulk_update_reports_partial_failure(host,monkeypatch):
    service,_=host
    monkeypatch.setattr(service,'get_visible_extensions',lambda:[{'id':1,'has_update':True},{'id':2,'has_update':True}])
    update=AsyncMock(side_effect=[ValueError('secret URL must not appear in result'),{'success':True,'pending':True}])
    monkeypatch.setattr(service,'update_extension',update)
    result=await service.update_all_extensions()
    assert result['pending_ids']==[2] and result['failed']==[{'id':1,'code':'extension_update_failed'}]
    assert result['success'] is False


@pytest.mark.asyncio
async def test_update_all_reports_android_pending_message(host, monkeypatch):
    service, _ = host
    monkeypatch.setattr(service, 'get_visible_extensions', lambda: [{'id': 1, 'has_update': True}])
    monkeypatch.setattr(service, 'update_extension', AsyncMock(return_value={'success': True, 'pending': True}))
    result = await service.update_all_extensions()
    assert result['success'] is True
    assert result['pending_ids'] == [1]
    assert '1 mise(s) à jour envoyée(s) à Android' in result['message']


@pytest.mark.asyncio
async def test_confirm_operation_delegates_to_bridge(monkeypatch):
    calls = []

    class Bridge:
        def confirmOperation(self, op_id):
            calls.append(op_id)
            return json.dumps({'id': op_id, 'state': 'waiting_user', 'canConfirm': True})

    monkeypatch.setattr(native, '_bridge', Bridge())
    result = await native.confirm_operation('op-42')
    assert calls == ['op-42']
    assert result['state'] == 'waiting_user'


@pytest.mark.asyncio
async def test_retrying_install_upserts_existing_operation_id(host, monkeypatch, tmp_path):
    import hashlib
    import io
    import zipfile
    from animelab.services.extensions import service as ext_mod
    from animelab.services.network.http import source_http

    service, _ = host
    monkeypatch.setattr(ext_mod, 'APKS_DIR', tmp_path / 'apks')
    (tmp_path / 'apks').mkdir()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as zf:
        zf.writestr('classes.dex', b'dex\n035\x00' + b'\x00' * 120)
    apk_bytes = buf.getvalue()
    sha256 = hashlib.sha256(apk_bytes).hexdigest()

    class Response:
        status_code = 200
        content = apk_bytes

    class Client:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def get(self, url, **kwargs):
            return Response()

    monkeypatch.setattr(source_http, 'async_client', lambda **kwargs: Client())
    monkeypatch.setattr(ext_mod, 'is_safe_url', lambda url: True)
    monkeypatch.setattr(native, 'inspect', AsyncMock(return_value={
        'pkg': 'fixture.one', 'versionCode': '2', 'version': '1.2', 'signer': 'b' * 64, 'sha256': sha256,
    }))
    monkeypatch.setattr(native, 'install', AsyncMock(return_value={
        'id': 'op-same', 'pkg': 'fixture.one', 'action': 'install', 'state': 'waiting_user', 'canConfirm': True,
    }))
    with service._get_conn() as conn:
        conn.execute("INSERT INTO extension_repos(url,name,is_active) VALUES ('https://repo.example','Repo',1)")
        conn.execute("INSERT INTO imported_extensions(repo_id,pkg,name,lang,apk_url,version) VALUES (1,'fixture.one','Fixture','fr','https://repo.example/a.apk','1.2')")

    first = await service.install_android_extension(1)
    second = await service.install_android_extension(1)
    assert first['pending'] is True and second['pending'] is True
    assert first['operation']['id'] == second['operation']['id'] == 'op-same'
    with service._get_conn() as conn:
        rows = conn.execute('SELECT id, state FROM extension_operations').fetchall()
        assert [(r['id'], r['state']) for r in rows] == [('op-same', 'waiting_user')]


@pytest.mark.asyncio
async def test_untrusted_android_extension_cannot_be_redownloaded_or_reinstalled(host, monkeypatch, tmp_path):
    """An Anikku APK already installed and awaiting approval must never be downloaded/installed twice."""
    from animelab.services.extensions import service as ext_mod
    from animelab.services.network.http import source_http

    service, _ = host
    monkeypatch.setattr(ext_mod, 'APKS_DIR', tmp_path / 'apks')
    (tmp_path / 'apks').mkdir()

    untrusted_pkg = {
        'pkg': 'fixture.pending', 'name': 'Pending Ext', 'version': '1.0', 'versionCode': '1',
        'lastUpdateTime': '1', 'api': 16, 'signer': 'c' * 64, 'trusted': False, 'compatible': True,
        'state': 'untrusted', 'sources': [],
    }
    monkeypatch.setattr(native, 'discover', lambda: [untrusted_pkg])
    monkeypatch.setattr(native, 'operations', AsyncMock(return_value=[]))
    download_called = False

    def fail_if_downloaded(**kwargs):
        nonlocal download_called
        download_called = True
        raise AssertionError("Should not download APK for already-installed untrusted package")

    monkeypatch.setattr(source_http, 'async_client', fail_if_downloaded)

    with service._get_conn() as conn:
        conn.execute("INSERT INTO extension_repos(url,name,is_active) VALUES ('https://repo.example','Repo',1)")
        conn.execute(
            "INSERT INTO imported_extensions(repo_id,pkg,name,lang,apk_url,version) VALUES (1,'fixture.pending','Pending Ext','fr','https://repo.example/p.apk','1.0')"
        )

    service.sync_android_extensions()
    visible = service.get_visible_extensions()
    row = next(e for e in visible if e['pkg'] == 'fixture.pending')
    assert row['is_installed'] is True
    assert row['trusted'] is False
    assert row['awaiting_approval'] is True

    with pytest.raises(ValueError, match="en attente d’approbation"):
        await service.install_android_extension(row['id'])
    assert download_called is False


@pytest.mark.asyncio
async def test_torrent_extension_metadata_and_install_blocked(host):
    """Torrent extensions must be flagged as is_torrent and blocked from installation."""
    import json
    from animelab.services.extensions.catalog import normalize_entries

    entries = normalize_entries(
        [{
            'pkg': 'eu.example.animeextension.all.sampletorrent',
            'name': 'Sample (Torrent)',
            'version': '1.0.0',
            'code': 10,
            'isTorrent': 1,
            'apk': 'sample.apk',
            'sources': [{'id': 123, 'name': 'Sample', 'lang': 'all', 'baseUrl': 'https://torrent.example'}],
        }],
        'https://repo.example',
    )
    assert entries[0]['is_torrent'] is True
    assert entries[0]['isTorrent'] == 1

    service, _ = host
    with service._get_conn() as conn:
        conn.execute("INSERT INTO extension_repos(url,name,is_active) VALUES ('https://repo.example','Repo',1)")
        conn.execute(
            "INSERT INTO imported_extensions(repo_id,pkg,name,lang,apk_url,version) VALUES (1,'eu.example.animeextension.all.sampletorrent','Sample (Torrent)','all','https://repo.example/s.apk','1.0.0')"
        )
        conn.execute(
            "INSERT INTO extension_offers(repo_id,pkg,version_code,version_name,apk_url,metadata_json,present) VALUES (1,'eu.example.animeextension.all.sampletorrent',10,'1.0.0','https://repo.example/s.apk',?,1)",
            (json.dumps(entries[0]),),
        )

    visible = service.get_visible_extensions()
    row = next(e for e in visible if e['pkg'] == 'eu.example.animeextension.all.sampletorrent')
    assert row['is_torrent'] is True
    with pytest.raises(ValueError, match="Bientôt disponible"):
        await service.toggle_extension(row['id'], True)
