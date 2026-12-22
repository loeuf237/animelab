import asyncio
import json
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock
import httpx
import pytest
from fastapi import FastAPI
from animelab.core.config import settings
from animelab.db.database import create_database_engine
from animelab.db.migrations import migrate
from animelab.services.app import preferences as app_preferences
from animelab.services.app.updates import AppUpdates, normalize_feed, version_key, current_version, MAX_FEED_BYTES


@pytest.fixture
def installation(tmp_path, monkeypatch):
    path = tmp_path / 'library.sqlite3'
    engine = create_database_engine('sqlite:///' + str(path))
    migrate(engine)
    migrate(engine)
    engine.dispose()
    monkeypatch.setattr(settings, 'DATABASE_PATH', str(path))
    monkeypatch.setattr(settings, 'DOWNLOAD_DIR', str(tmp_path / 'downloads'))
    from animelab.services.downloads.manager import download_manager
    monkeypatch.setattr(download_manager, 'download_dir', settings.DOWNLOAD_DIR)
    monkeypatch.setattr(download_manager, 'tasks', {})
    monkeypatch.delenv('ANIMELAB_SHARED_WORKER', raising=False)
    return path


def release(version='v0.1.7-beta.2', **changes):
    return {'tag_name': version, 'html_url': 'https://github.com/loeuf237/animelab/releases/tag/' + version,
            'body': '# New release\n- Changes', 'assets': [
                {'name': 'AnimeLab-Android-arm64.apk', 'browser_download_url': 'https://github.com/loeuf237/animelab/releases/download/' + version + '/AnimeLab.apk', 'size': 120}], **changes}


def mock_feed(monkeypatch, response):
    original = httpx.AsyncClient
    requests = []
    def handler(request):
        requests.append(request)
        if isinstance(response, Exception):
            raise response
        return response
    monkeypatch.setattr('animelab.services.app.updates.httpx.AsyncClient',
                        lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))
    return requests


def test_release_order_and_stable_channel_ignore_beta_even_when_not_prerelease():
    assert version_key('v0.1.7-beta.9') < version_key('0.1.7-beta.10') < version_key('0.1.7-rc.1') < version_key('0.1.7')
    assert version_key('0.1.10') > version_key('0.1.9')
    rows = [release(), release('v0.1.6'), release('v9.0.0', draft=True)]
    assert normalize_feed(rows, 'stable')['version'] == 'v0.1.6'
    assert normalize_feed(rows, 'beta')['version'] == 'v0.1.7-beta.2'


def test_custom_feed_and_untrusted_links():
    data = {'releases': [{'version': '1.2.0', 'notes': '<script>untrusted</script>',
        'url': 'https://downloads.example/releases/1.2.0', 'assets': [
            {'name': 'Linux-x64.tar.gz', 'url': 'https://downloads.example/Linux-x64.tar.gz'},
            {'name': 'evil.apk', 'url': 'javascript:alert(1)'},
            {'name': 'private.apk', 'url': 'https://user:password@example.com/a.apk'}]}]}
    result = normalize_feed(data, 'stable')
    assert len(result['assets']) == 1
    assert result['notes'] == '<script>untrusted</script>'  # UI renders it as text.
    assert normalize_feed([release(assets=None)], 'beta')['assets'] == []
    assert normalize_feed([release(html_url='javascript:alert(1)')], 'beta') is None


@pytest.mark.asyncio
async def test_update_check_compares_beta_versions_and_coalesces_requests(monkeypatch):
    monkeypatch.setenv('ANIMELAB_RELEASE_VERSION', '0.1.7-beta.1')
    calls = mock_feed(monkeypatch, httpx.Response(200, json=[release()]))
    service = AppUpdates()
    results = await asyncio.gather(*(service.check('beta') for _ in range(5)))
    assert all(result['status'] == 'available' for result in results)
    assert len(calls) == 1
    assert 'authorization' not in calls[0].headers
    await service.check('stable')
    assert len(calls) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize('response', [httpx.Response(403, text='private upstream details'),
    httpx.Response(302, headers={'Location': 'http://127.0.0.1/internal'}),
    httpx.Response(200, content=b' ' * (MAX_FEED_BYTES + 1)), httpx.Response(200, json={'wrong': 'schema'}),
    httpx.ConnectTimeout('no connection')])
async def test_feed_failures_are_bounded_nonblocking_and_cached(monkeypatch, response):
    calls = mock_feed(monkeypatch, response)
    service = AppUpdates()
    result = await service.check()
    assert result['status'] == 'offline' and result['release'] is None
    assert 'private' not in json.dumps(result)
    await service.check()
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_local_update_feed_is_rejected_before_any_request(monkeypatch):
    monkeypatch.setenv('ANIMELAB_UPDATE_FEED_URL', 'https://127.0.0.1/private')
    calls = mock_feed(monkeypatch, httpx.Response(200, json=[]))
    assert (await AppUpdates().check())['status'] == 'offline'
    assert not calls


@pytest.mark.asyncio
async def test_manual_refresh_is_throttled_and_offline_mode_makes_no_network_calls(monkeypatch):
    import time
    calls = mock_feed(monkeypatch, httpx.Response(200, json=[release()]))
    service = AppUpdates()
    await service.check()
    await service.check(refresh=True)
    assert len(calls) == 1
    key = next(iter(service.cache))
    expiry, result, _ = service.cache[key]
    service.cache[key] = (expiry, result, time.monotonic() - 61)
    await service.check(refresh=True)
    assert len(calls) == 2
    monkeypatch.setenv('ANIMELAB_UPDATE_CHECK_DISABLED', 'true')
    assert (await AppUpdates().check())['status'] == 'offline'
    assert len(calls) == 2


def test_packaged_version_uses_beta_tag_not_plain_base_version(monkeypatch, tmp_path):
    monkeypatch.delenv('ANIMELAB_RELEASE_VERSION', raising=False)
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, '_MEIPASS', str(tmp_path), raising=False)
    directory = tmp_path / 'release-metadata'; directory.mkdir()
    (directory / 'build-info.json').write_text(json.dumps({'release_tag': 'v0.1.6-beta.3'}))
    assert current_version() == '0.1.6-beta.3'


def app():
    from animelab.routers.startup import router
    result = FastAPI(); result.include_router(router)
    return result


@pytest.mark.asyncio
async def test_setup_preferences_persist_and_reject_arbitrary_configuration(installation):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app()), base_url='http://test',) as client:
        original = (await client.get('/api/app/startup')).json()
        assert original['preferences']['onboardingCompleted'] is False
        response = await client.patch('/api/app/preferences', json={'onboardingCompleted': True, 'theme': 'system', 'palette': 'ember'})
        assert response.status_code == 200
        assert app_preferences.load()['onboardingCompleted'] is True
        assert app_preferences.load()['checkUpdates'] is True
        for valid_palette in ('classic', 'sarcelle', 'indigo', 'amoled'):
            palette_resp = await client.patch('/api/app/preferences', json={'palette': valid_palette})
            assert palette_resp.status_code == 200
            assert app_preferences.load()['palette'] == valid_palette
        for changes in ({'palette': 'unknown'}, {'updateFeed': 'http://127.0.0.1'}, {'downloadDirectory': '/private'}):
            assert (await client.patch('/api/app/preferences', json=changes)).status_code == 422
        assert 'downloadDirectory' not in response.json()


@pytest.mark.asyncio
async def test_selected_directory_persists_without_moving_existing_files(installation, tmp_path, monkeypatch):
    existing = tmp_path / 'existing.mp4'; existing.write_bytes(b'personal video')
    new = tmp_path / 'new-folder'
    from animelab.services.downloads.manager import download_manager
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app(), client=('127.0.0.1', 123)), base_url='http://localhost') as client:
        response = await client.post('/api/app/directory', json={'path': str(new)})
        assert response.status_code == 200
        assert download_manager.download_dir == str(new)
        monkeypatch.setattr(settings, 'DOWNLOAD_DIR', 'old')
        app_preferences.restore_download_directory()
        assert settings.DOWNLOAD_DIR == str(new)
        assert not list(new.iterdir())
        assert existing.read_bytes() == b'personal video'


@pytest.mark.asyncio
async def test_remote_and_shared_clients_cannot_change_host_directory(installation, tmp_path, monkeypatch):
    for peer, shared in [('192.0.2.10', False), ('127.0.0.1', True)]:
        if shared: monkeypatch.setenv('ANIMELAB_SHARED_WORKER', '1')
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app(), client=(peer, 1)), base_url='http://test') as client:
            response = await client.post('/api/app/directory', json={'path': str(tmp_path / 'denied')})
            assert response.status_code == 403
    assert not (tmp_path / 'denied').exists()


def test_folder_picker_rejects_foreign_pages_and_handles_cancel(monkeypatch):
    from animelab.desktop.window import DirectoryPicker
    picker = DirectoryPicker('http://127.0.0.1:8080/spa/')
    chooser = SimpleNamespace(FOLDER_DIALOG=10)
    monkeypatch.setitem(sys.modules, 'webview', chooser)
    picker._window = SimpleNamespace(get_current_url=lambda: 'https://example.com/', create_file_dialog=lambda *_: ['/private'])
    with pytest.raises(PermissionError): picker.choose_download_directory()
    picker._window.get_current_url = lambda: 'http://127.0.0.1:8080/spa/settings'
    picker._window.create_file_dialog = lambda *_: None
    assert picker.choose_download_directory() is None


def test_desktop_bridge_native_actions_require_local_origin():
    from animelab.desktop.window import DesktopBridge
    bridge = DesktopBridge('http://127.0.0.1:8080/spa/')
    titles = []
    bridge._window = SimpleNamespace(
        get_current_url=lambda: 'https://untrusted.example/phishing',
        set_title=titles.append,
    )
    for fn in (
        bridge.platform_info,
        lambda: bridge.set_title('Malicious'),
        lambda: bridge.set_theme('light'),
    ):
        with pytest.raises(PermissionError):
            fn()
    bridge._window.get_current_url = lambda: 'http://127.0.0.1:8080/spa/home'
    info = bridge.platform_info()
    assert info['runtime'] == 'desktop'
    assert info['os'] in ('windows', 'macos', 'linux')
    assert bridge.set_title('AnimeLab   —   Bibliothèque\n\n') == 'AnimeLab — Bibliothèque'
    assert titles == ['AnimeLab — Bibliothèque']
    assert bridge.set_theme('dark') is True
    assert bridge.set_theme('light') is True


def test_new_launcher_directory_overrides_a_previous_setup_choice(installation, tmp_path, monkeypatch):
    app_preferences.save({'downloadDirectory': str(tmp_path / 'wizard'), 'downloadDirectoryOrigin': '/old-launcher-choice'})
    monkeypatch.setenv('ANIMELAB_DOWNLOAD_DIR', '/old-launcher-choice')
    app_preferences.restore_download_directory()
    assert settings.DOWNLOAD_DIR == str(tmp_path / 'wizard')
    monkeypatch.setenv('ANIMELAB_DOWNLOAD_DIR', str(tmp_path / 'new-launcher-choice'))
    monkeypatch.setattr(settings, 'DOWNLOAD_DIR', str(tmp_path / 'new-launcher-choice'))
    app_preferences.restore_download_directory()
    assert settings.DOWNLOAD_DIR == str(tmp_path / 'new-launcher-choice')


@pytest.mark.asyncio
async def test_remote_preferences_do_not_disclose_host_paths(installation):
    app_preferences.save({'downloadDirectory': '/home/private-owner/secret-folder', 'downloadDirectoryOrigin': '/private'})
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app(), client=('192.0.2.10', 1)), base_url='http://test') as client:
        response = await client.get('/api/app/startup')
        assert response.status_code == 200
        assert 'private-owner' not in response.text
        assert 'downloadDirectoryOrigin' not in response.text


@pytest.mark.asyncio
async def test_active_media_processing_prevents_directory_changes(installation, tmp_path, monkeypatch):
    from animelab.services.downloads.manager import download_manager
    monkeypatch.setattr(download_manager, 'tasks', {'episode': SimpleNamespace(status=SimpleNamespace(value='MUXING'))})
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app(), client=('127.0.0.1', 1)), base_url='http://test') as client:
        assert (await client.post('/api/app/directory', json={'path': str(tmp_path / 'new')})).status_code == 409
    assert not (tmp_path / 'new').exists()


@pytest.mark.asyncio
async def test_android_prefixed_release_tags_and_compact_github_feed_size(monkeypatch):
    assert version_key('android-v0.1.6-beta.5') == version_key('v0.1.6-beta.5')
    assert version_key('android-v0.1.7-beta.1') > version_key('v0.1.6-beta.5')
    monkeypatch.setenv('ANIMELAB_RELEASE_VERSION', '0.1.6-beta.5')
    calls = mock_feed(monkeypatch, httpx.Response(200, json=[release('android-v0.1.7-beta.1')]))
    result = await AppUpdates().check('beta')
    assert result['status'] == 'available'
    assert result['release']['version'] == 'android-v0.1.7-beta.1'
    assert 'per_page=10' in str(calls[0].url)


@pytest.mark.asyncio
async def test_in_app_release_download_checksum_verification_and_install(installation, tmp_path, monkeypatch):
    import hashlib
    import io
    import tarfile
    from animelab.core import platform_events
    from animelab.services.app.updates import app_updates

    monkeypatch.setattr(settings, 'CACHE_DIR', str(tmp_path / 'cache'))
    monkeypatch.setenv('ANIMELAB_RELEASE_VERSION', '0.1.7-beta.1')
    monkeypatch.setattr('animelab.services.app.updates.is_safe_url_async', AsyncMock(return_value=True))
    from animelab.services.app import updates as app_updates_module
    from animelab.services.sources.plugins.trust import generate_ed25519_keypair, sign_digest

    priv_pem, pub_pem = generate_ed25519_keypair()
    monkeypatch.setattr(app_updates_module, 'RELEASE_SIGNING_PUBLIC_KEY_PEM', pub_pem.decode('utf-8'))

    tar_buf = io.BytesIO()
    with tarfile.open(fileobj=tar_buf, mode='w:gz') as tf:
        info = tarfile.TarInfo('AnimeLab/AnimeLab')
        payload = b'#!/bin/sh\necho AnimeLab\n'
        info.size = len(payload)
        info.mode = 0o755
        tf.addfile(info, io.BytesIO(payload))
    tar_bytes = tar_buf.getvalue()
    tar_sha = hashlib.sha256(tar_bytes).hexdigest()
    apk_bytes = b'PK\x03\x04fake-signed-animelab-apk'
    apk_sha = hashlib.sha256(apk_bytes).hexdigest()
    sums_text = f'{tar_sha}  AnimeLab-v0.2.0-Linux-x64.tar.gz\n{apk_sha}  AnimeLab-v0.2.0-Android-arm64.apk\n'
    sums_sig = sign_digest(hashlib.sha256(sums_text.encode('utf-8')).hexdigest(), priv_pem) + '\n'

    feed_payload = [
        {
            'tag_name': 'v0.2.0',
            'html_url': 'https://github.com/loeuf237/animelab/releases/tag/v0.2.0',
            'body': '# AnimeLab v0.2.0\n- In-app update installer',
            'assets': [
                {
                    'name': 'AnimeLab-v0.2.0-Linux-x64.tar.gz',
                    'browser_download_url': 'https://github.com/loeuf237/animelab/releases/download/v0.2.0/AnimeLab-v0.2.0-Linux-x64.tar.gz',
                    'size': len(tar_bytes),
                },
                {
                    'name': 'AnimeLab-v0.2.0-Android-arm64.apk',
                    'browser_download_url': 'https://github.com/loeuf237/animelab/releases/download/v0.2.0/AnimeLab-v0.2.0-Android-arm64.apk',
                    'size': len(apk_bytes),
                },
                {
                    'name': 'SHA256SUMS.txt',
                    'browser_download_url': 'https://github.com/loeuf237/animelab/releases/download/v0.2.0/SHA256SUMS.txt',
                    'size': len(sums_text),
                },
                {
                    'name': 'SHA256SUMS.txt.sig',
                    'browser_download_url': 'https://github.com/loeuf237/animelab/releases/download/v0.2.0/SHA256SUMS.txt.sig',
                    'size': len(sums_sig),
                },
            ],
        }
    ]

    original_client = httpx.AsyncClient

    def handler(request: httpx.Request):
        url_str = str(request.url)
        if 'api.github.com' in url_str:
            return httpx.Response(200, json=feed_payload)
        if url_str.endswith('AnimeLab-v0.2.0-Linux-x64.tar.gz'):
            return httpx.Response(200, content=tar_bytes, headers={'Content-Length': str(len(tar_bytes))})
        if url_str.endswith('AnimeLab-v0.2.0-Android-arm64.apk'):
            return httpx.Response(200, content=apk_bytes, headers={'Content-Length': str(len(apk_bytes))})
        if url_str.endswith('SHA256SUMS.txt'):
            return httpx.Response(200, text=sums_text)
        if url_str.endswith('SHA256SUMS.txt.sig'):
            return httpx.Response(200, text=sums_sig)
        return httpx.Response(404)

    monkeypatch.setattr(
        'animelab.services.app.updates.httpx.AsyncClient',
        lambda **kwargs: original_client(**({'transport': httpx.MockTransport(handler)} | kwargs)),
    )
    app_updates.cache.clear()
    app_updates._install_task = None

    # 1. Remote client cannot trigger installation
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app(), client=('192.0.2.10', 1)), base_url='http://test') as remote:
        denied = await remote.post('/api/app/updates/install', json={})
        assert denied.status_code == 403

    # 2. Local client installs desktop archive and verifies extracted executable
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app(), client=('127.0.0.1', 1)), base_url='http://localhost') as local:
        bad_url = await local.post('/api/app/updates/install', json={'url': 'https://evil.example/payload.tar.gz'})
        assert bad_url.status_code == 400

        res = await local.post(
            '/api/app/updates/install',
            json={'url': 'https://github.com/loeuf237/animelab/releases/download/v0.2.0/AnimeLab-v0.2.0-Linux-x64.tar.gz'},
        )
        assert res.status_code == 200
        status = res.json()
        assert status['state'] == 'ready'
        assert status['percent'] == 100
        assert status['restartRequired'] is True
        assert status['executablePath'].endswith('AnimeLab')

        # 3. Android APK install invokes native PackageInstaller hook
        installed_apks = []
        monkeypatch.setattr(
            platform_events,
            'app_update_install_handler',
            lambda path: (installed_apks.append(path), {'state': 'waiting_user'})[1],
        )
        apk_res = await local.post(
            '/api/app/updates/install',
            json={'url': 'https://github.com/loeuf237/animelab/releases/download/v0.2.0/AnimeLab-v0.2.0-Android-arm64.apk'},
        )
        assert apk_res.status_code == 200
        apk_status = apk_res.json()
        assert apk_status['state'] == 'waiting_user'
        assert len(installed_apks) == 1
        assert installed_apks[0].endswith('AnimeLab-v0.2.0-Android-arm64.apk')


@pytest.mark.asyncio
async def test_extract_release_archive_preserves_internal_symlinks_and_rejects_escapes(tmp_path):
    import io
    import stat
    import tarfile
    import zipfile
    from animelab.services.app.updates import _extract_release_archive

    tar_path = tmp_path / 'AnimeLab-v0.3.1-Linux-x64.tar.gz'
    with tarfile.open(tar_path, 'w:gz') as tf:
        exe_data = b'#!/bin/sh\necho ok\n'
        exe_info = tarfile.TarInfo('AnimeLab/AnimeLab')
        exe_info.size = len(exe_data)
        exe_info.mode = 0o755
        tf.addfile(exe_info, io.BytesIO(exe_data))

        lib_data = b'ELF'
        lib_info = tarfile.TarInfo('AnimeLab/_internal/libdemo.so.1')
        lib_info.size = len(lib_data)
        lib_info.mode = 0o644
        tf.addfile(lib_info, io.BytesIO(lib_data))

        sym_info = tarfile.TarInfo('AnimeLab/_internal/libdemo.so')
        sym_info.type = tarfile.SYMTYPE
        sym_info.linkname = 'libdemo.so.1'
        tf.addfile(sym_info)

    tar_out = _extract_release_archive(tar_path, tmp_path / 'tar-out')
    tar_sym = tar_out / '_internal' / 'libdemo.so'
    assert tar_sym.is_symlink()
    assert tar_sym.resolve() == (tar_out / '_internal' / 'libdemo.so.1').resolve()

    bad_tar = tmp_path / 'evil.tar.gz'
    with tarfile.open(bad_tar, 'w:gz') as tf:
        bad_sym = tarfile.TarInfo('AnimeLab/escape')
        bad_sym.type = tarfile.SYMTYPE
        bad_sym.linkname = '../../etc/passwd'
        tf.addfile(bad_sym)
    with pytest.raises(ValueError, match='Unsafe symlink'):
        _extract_release_archive(bad_tar, tmp_path / 'bad-tar-out')

    zip_path = tmp_path / 'AnimeLab-v0.3.1-macOS-arm64.zip'
    with zipfile.ZipFile(zip_path, 'w') as zf:
        fw = zipfile.ZipInfo('AnimeLab.app/Contents/Frameworks/Versions/A/QtCore')
        fw.external_attr = (stat.S_IFREG | 0o755) << 16
        zf.writestr(fw, b'mach-o')

        sym = zipfile.ZipInfo('AnimeLab.app/Contents/Frameworks/Versions/Current')
        sym.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(sym, b'A')

    zip_out = _extract_release_archive(zip_path, tmp_path / 'zip-out')
    zip_sym = zip_out / 'Contents' / 'Frameworks' / 'Versions' / 'Current'
    assert zip_sym.is_symlink()
    assert (zip_sym / 'QtCore').read_bytes() == b'mach-o'

    bad_zip = tmp_path / 'evil.zip'
    with zipfile.ZipFile(bad_zip, 'w') as zf:
        sym = zipfile.ZipInfo('AnimeLab/bad')
        sym.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(sym, b'/etc/passwd')
    with pytest.raises(ValueError, match='Unsafe symlink'):
        _extract_release_archive(bad_zip, tmp_path / 'bad-zip-out')


def test_clean_update_launch_env_and_desktop_commands(tmp_path, monkeypatch):
    from animelab.services.app.updates import _clean_update_launch_env, _desktop_launch_command

    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, '_MEIPASS', str(tmp_path / 'old_mei'), raising=False)
    cleaned = _clean_update_launch_env({
        'PATH': f"{tmp_path / 'old_mei' / 'bin'}:/usr/bin:/bin",
        'LD_LIBRARY_PATH': '/tmp/old_mei/lib',
        'LD_LIBRARY_PATH_ORIG': '/usr/local/lib',
        '_MEIPASS2': '/tmp/old_mei',
        'ANIMELAB_RELEASE_VERSION': '0.3.0',
        'ANIMAN_PORT': '8080',
        'HOME': '/home/tester',
    })
    assert cleaned['LD_LIBRARY_PATH'] == '/usr/local/lib'
    assert 'LD_LIBRARY_PATH_ORIG' not in cleaned
    assert '_MEIPASS2' not in cleaned
    assert 'ANIMELAB_RELEASE_VERSION' not in cleaned
    assert 'ANIMAN_PORT' not in cleaned
    assert cleaned['PATH'] == '/usr/bin:/bin'

    cleaned_no_orig = _clean_update_launch_env({'LD_LIBRARY_PATH': '/tmp/old_mei'})
    assert 'LD_LIBRARY_PATH' not in cleaned_no_orig

    assert _desktop_launch_command(tmp_path / 'AnimeLab', 'linux') == [
        str(tmp_path / 'AnimeLab'),
        '--launch',
        '--replace-instance',
    ]
    assert _desktop_launch_command(tmp_path / 'AnimeLab.exe', 'win32') == [
        str(tmp_path / 'AnimeLab.exe'),
        '--launch',
        '--replace-instance',
    ]
    monkeypatch.setattr('animelab.services.app.updates.shutil.which', lambda name: '/usr/bin/open' if name == 'open' else None)
    mac_bin = tmp_path / 'AnimeLab.app' / 'Contents' / 'MacOS' / 'AnimeLab'
    assert _desktop_launch_command(mac_bin, 'darwin') == [
        'open',
        '-n',
        str(tmp_path / 'AnimeLab.app'),
        '--args',
        '--launch',
        '--replace-instance',
    ]


@pytest.mark.asyncio
async def test_desktop_apply_launches_clean_replacement_and_skips_early_exit_with_supervisor(
    installation, tmp_path, monkeypatch
):
    from animelab.desktop import state as desktop_state
    from animelab.services.app.updates import app_updates

    desk_dir = tmp_path / 'desktop-state'
    desk_dir.mkdir()
    desktop_state.write_json(desk_dir / 'runtime.json', {'port': 9999, 'token': 'x' * 40, 'instanceId': 'x' * 16})
    monkeypatch.setattr(desktop_state, 'state_directory', lambda: desk_dir)
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setenv('ANIMELAB_RELEASE_VERSION', '0.3.0')

    exe_path = tmp_path / 'new-release' / 'AnimeLab'
    exe_path.parent.mkdir(parents=True)
    exe_path.write_text('#!/bin/sh\necho ok\n', encoding='utf-8')

    app_updates._install_state = {
        'state': 'ready',
        'version': 'v0.3.1',
        'assetName': 'AnimeLab-v0.3.1-Linux-x64.tar.gz',
        'downloadedBytes': 10,
        'totalBytes': 10,
        'percent': 100,
        'filePath': str(tmp_path / 'pkg.tar.gz'),
        'installDir': str(exe_path.parent),
        'executablePath': str(exe_path),
        'operationId': None,
        'restartRequired': True,
        'message': 'Ready',
        'error': None,
    }
    popens = []
    exits = []
    monkeypatch.setattr('animelab.services.app.updates.subprocess.Popen', lambda cmd, **kw: popens.append((cmd, kw)))
    monkeypatch.setattr('animelab.services.app.updates.os._exit', exits.append)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app()), base_url='http://localhost') as local:
        res = await local.post('/api/app/updates/apply')
        assert res.status_code == 200
        body = res.json()
        assert body['state'] == 'completed'
        assert body['restartRequired'] is False

    assert len(popens) == 1
    cmd, kw = popens[0]
    assert cmd == [str(exe_path), '--launch', '--replace-instance']
    assert 'ANIMELAB_RELEASE_VERSION' not in kw['env']
    await asyncio.sleep(0.7)
    assert exits == []


@pytest.mark.asyncio
async def test_android_update_lifecycle_syncs_status_reuses_verified_apk_and_confirms(
    installation, tmp_path, monkeypatch
):
    import hashlib
    from animelab.core import platform_events
    from animelab.services.app.updates import app_updates

    monkeypatch.setattr(settings, 'CACHE_DIR', str(tmp_path / 'cache'))
    monkeypatch.setenv('ANIMELAB_RELEASE_VERSION', '0.3.0')
    monkeypatch.setattr('animelab.services.app.updates.is_safe_url_async', AsyncMock(return_value=True))
    from animelab.services.app import updates as app_updates_module
    from animelab.services.sources.plugins.trust import generate_ed25519_keypair, sign_digest

    priv_pem, pub_pem = generate_ed25519_keypair()
    monkeypatch.setattr(app_updates_module, 'RELEASE_SIGNING_PUBLIC_KEY_PEM', pub_pem.decode('utf-8'))

    apk_bytes = b'PK\x03\x04verified-animelab-apk-v031'
    apk_sha = hashlib.sha256(apk_bytes).hexdigest()
    sums_text = f'{apk_sha}  AnimeLab-v0.3.1-Android-arm64.apk\n'
    sums_sig = sign_digest(hashlib.sha256(sums_text.encode('utf-8')).hexdigest(), priv_pem) + '\n'
    apk_url = 'https://github.com/loeuf237/animelab/releases/download/v0.3.1/AnimeLab-v0.3.1-Android-arm64.apk'
    feed_payload = [
        {
            'tag_name': 'v0.3.1',
            'html_url': 'https://github.com/loeuf237/animelab/releases/tag/v0.3.1',
            'body': '# AnimeLab v0.3.1',
            'assets': [
                {'name': 'AnimeLab-v0.3.1-Android-arm64.apk', 'browser_download_url': apk_url, 'size': len(apk_bytes)},
                {'name': 'SHA256SUMS.txt', 'browser_download_url': 'https://github.com/loeuf237/animelab/releases/download/v0.3.1/SHA256SUMS.txt', 'size': len(sums_text)},
                {'name': 'SHA256SUMS.txt.sig', 'browser_download_url': 'https://github.com/loeuf237/animelab/releases/download/v0.3.1/SHA256SUMS.txt.sig', 'size': len(sums_sig)},
            ],
        }
    ]
    apk_gets = []
    original_client = httpx.AsyncClient

    def handler(request: httpx.Request):
        url_str = str(request.url)
        if 'api.github.com' in url_str:
            return httpx.Response(200, json=feed_payload)
        if url_str == apk_url:
            apk_gets.append(url_str)
            return httpx.Response(200, content=apk_bytes, headers={'Content-Length': str(len(apk_bytes))})
        if url_str.endswith('SHA256SUMS.txt'):
            return httpx.Response(200, text=sums_text)
        if url_str.endswith('SHA256SUMS.txt.sig'):
            return httpx.Response(200, text=sums_sig)
        return httpx.Response(404)

    monkeypatch.setattr(
        'animelab.services.app.updates.httpx.AsyncClient',
        lambda **kwargs: original_client(**({'transport': httpx.MockTransport(handler)} | kwargs)),
    )
    app_updates.cache.clear()
    app_updates._install_task = None

    current_op = {'id': 'op-31', 'state': 'waiting_user'}
    confirm_calls = []
    monkeypatch.setattr(platform_events, 'app_update_install_handler', lambda path: dict(current_op))
    monkeypatch.setattr(platform_events, 'app_update_status_handler', lambda op_id: dict(current_op) if op_id == 'op-31' else {})
    def confirm(op_id, path):
        confirm_calls.append((op_id, path))
        return {'id': op_id, 'state': 'installed'}
    monkeypatch.setattr(platform_events, 'app_update_confirm_handler', confirm)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app()), base_url='http://localhost') as local:
        first = (await local.post('/api/app/updates/install', json={'url': apk_url})).json()
        assert first['state'] == 'waiting_user'
        assert first['operationId'] == 'op-31'
        assert len(apk_gets) == 1

        # Calling install again while verified cached APK exists must not re-download it.
        second = (await local.post('/api/app/updates/install', json={'url': apk_url})).json()
        assert second['state'] == 'waiting_user'
        assert len(apk_gets) == 1

        # Live Android state transition is reflected by GET /api/app/updates/install.
        current_op['state'] = 'permission_required'
        polled = (await local.get('/api/app/updates/install')).json()
        assert polled['state'] == 'permission_required'

        # Applying/re-confirming invokes confirm_app_update(op_id, filePath) without downloading.
        applied = (await local.post('/api/app/updates/apply')).json()
        assert applied['state'] == 'completed'
        assert len(confirm_calls) == 1
        assert confirm_calls[0][0] == 'op-31'
        assert confirm_calls[0][1].endswith('AnimeLab-v0.3.1-Android-arm64.apk')


@pytest.mark.asyncio
async def test_app_update_fail_closed_when_checksums_or_signature_missing_or_invalid(monkeypatch, tmp_path):
    import hashlib
    from animelab.services.app import updates as app_updates_module
    from animelab.services.app.updates import AppUpdates
    from animelab.services.sources.plugins.trust import generate_ed25519_keypair, sign_digest

    priv_pem, pub_pem = generate_ed25519_keypair()
    monkeypatch.setattr(app_updates_module, 'RELEASE_SIGNING_PUBLIC_KEY_PEM', pub_pem.decode('utf-8'))

    apk_bytes = b'PK\x03\x04test-apk'
    apk_sha = hashlib.sha256(apk_bytes).hexdigest()
    good_sums = f'{apk_sha}  AnimeLab-v0.9.0-Android-arm64.apk\n'
    good_sig = sign_digest(hashlib.sha256(good_sums.encode('utf-8')).hexdigest(), priv_pem) + '\n'
    missing_asset_sums = f'{apk_sha}  OtherFile.zip\n'
    missing_asset_sig = sign_digest(hashlib.sha256(missing_asset_sums.encode('utf-8')).hexdigest(), priv_pem) + '\n'

    base_url = 'https://github.com/loeuf237/animelab/releases/download/v0.9.0'
    original_client = httpx.AsyncClient
    scenarios = [
        # 1. Missing SHA256SUMS.txt
        {'sums_url': None, 'sig_url': f'{base_url}/SHA256SUMS.txt.sig', 'sums': '', 'sig': ''},
        # 2. Missing SHA256SUMS.txt.sig
        {'sums_url': f'{base_url}/SHA256SUMS.txt', 'sig_url': None, 'sums': good_sums, 'sig': ''},
        # 3. Tampered signature
        {'sums_url': f'{base_url}/SHA256SUMS.txt', 'sig_url': f'{base_url}/SHA256SUMS.txt.sig', 'sums': good_sums, 'sig': 'AAAA' + good_sig[4:]},
        # 4. Valid signature, but asset missing from SHA256SUMS.txt
        {'sums_url': f'{base_url}/SHA256SUMS.txt', 'sig_url': f'{base_url}/SHA256SUMS.txt.sig', 'sums': missing_asset_sums, 'sig': missing_asset_sig},
    ]

    for idx, case in enumerate(scenarios):
        def handler(request: httpx.Request, c=case):
            url_str = str(request.url)
            if url_str.endswith('SHA256SUMS.txt'):
                return httpx.Response(200, text=c['sums'])
            if url_str.endswith('SHA256SUMS.txt.sig'):
                return httpx.Response(200, text=c['sig'])
            return httpx.Response(200, content=apk_bytes)

        monkeypatch.setattr(
            'animelab.services.app.updates.httpx.AsyncClient',
            lambda **kwargs: original_client(**({'transport': httpx.MockTransport(handler)} | kwargs)),
        )
        svc = AppUpdates()
        dest = tmp_path / f'case-{idx}.apk'
        release = {
            'version': 'v0.9.0',
            'checksumsUrl': case['sums_url'],
            'checksumsSignatureUrl': case['sig_url'],
        }
        asset = {'name': 'AnimeLab-v0.9.0-Android-arm64.apk', 'url': f'{base_url}/AnimeLab-v0.9.0-Android-arm64.apk', 'size': len(apk_bytes)}
        await svc._run_install(asset, release, dest, tmp_path)
        status = svc.install_status()
        assert status['state'] == 'failed'
        assert not dest.exists()


@pytest.mark.asyncio
async def test_cpu_allocation_preference_defaults_validates_and_syncs_native_priority(installation, monkeypatch):
    from animelab.media import tools as media_tools

    synced = []

    class PriorityBridge:
        @staticmethod
        def setWorkerPriority(priority):
            synced.append(priority)

    monkeypatch.setattr(media_tools, '_native_media', PriorityBridge())

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app()), base_url='http://test') as client:
        startup = (await client.get('/api/app/startup')).json()
        assert startup['preferences']['cpuAllocationPercent'] == 80
        assert startup['preferences']['hardwareAcceleration'] is True
        assert isinstance(startup['cpuCores'], int) and startup['cpuCores'] >= 1

        hw_off = await client.patch('/api/app/preferences', json={'hardwareAcceleration': False})
        assert hw_off.status_code == 200
        assert hw_off.json()['hardwareAcceleration'] is False
        assert app_preferences.load()['hardwareAcceleration'] is False

        hw_on = await client.patch('/api/app/preferences', json={'hardwareAcceleration': True})
        assert hw_on.status_code == 200
        assert hw_on.json()['hardwareAcceleration'] is True
        assert app_preferences.load()['hardwareAcceleration'] is True

        for bad in (39, 101):
            assert (await client.patch('/api/app/preferences', json={'cpuAllocationPercent': bad})).status_code == 422

        for valid, expected_nice in ((40, 16), (80, 10), (100, 0)):
            resp = await client.patch('/api/app/preferences', json={'cpuAllocationPercent': valid})
            assert resp.status_code == 200
            assert resp.json()['cpuAllocationPercent'] == valid
            assert app_preferences.load()['cpuAllocationPercent'] == valid
            assert synced[-1] == expected_nice


def test_select_platform_asset_aligns_android_full_and_standard_variants(monkeypatch):
    from animelab.services.app.updates import select_platform_asset

    full_asset = {'name': 'AnimeLab-v0.4.12-Android-arm64.apk', 'url': 'https://example.invalid/full.apk'}
    standard_asset = {'name': 'AnimeLab-v0.4.12-Android-standard-arm64.apk', 'url': 'https://example.invalid/standard.apk'}
    # ASCII release order puts `full` first so clients <= 0.4.11 never switch unexpectedly.
    ordered_assets = sorted([standard_asset, full_asset], key=lambda item: item['name'])
    assert ordered_assets[0]['name'] == full_asset['name']

    monkeypatch.delenv('ANIMELAB_ANDROID_FLAVOR', raising=False)
    assert select_platform_asset(ordered_assets, runtime='android')['name'] == full_asset['name']

    monkeypatch.setenv('ANIMELAB_ANDROID_FLAVOR', 'full')
    assert select_platform_asset(ordered_assets, runtime='android')['name'] == full_asset['name']
    # Even if GitHub returns standard first, `full` still chooses the full APK.
    assert select_platform_asset([standard_asset, full_asset], runtime='android')['name'] == full_asset['name']

    monkeypatch.setenv('ANIMELAB_ANDROID_FLAVOR', 'standard')
    assert select_platform_asset(ordered_assets, runtime='android')['name'] == standard_asset['name']


@pytest.mark.asyncio
async def test_startup_snapshot_exposes_android_flavor(installation, monkeypatch):
    from animelab.routers import startup as startup_router

    monkeypatch.setattr(startup_router, 'IS_ANDROID', True)
    monkeypatch.setenv('ANIMELAB_ANDROID_FLAVOR', 'standard')
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app()), base_url='http://test') as client:
        data = (await client.get('/api/app/startup')).json()
        assert data['runtime'] == 'android'
        assert data['androidFlavor'] == 'standard'

        monkeypatch.setenv('ANIMELAB_ANDROID_FLAVOR', 'full')
        data_full = (await client.get('/api/app/startup')).json()
        assert data_full['androidFlavor'] == 'full'


@pytest.mark.asyncio
async def test_android_edition_switch_exports_recoverable_apk_and_auto_purges_once_applied(installation, monkeypatch, tmp_path):
    import hashlib
    from pathlib import Path
    from animelab.core import platform_events
    from animelab.services.app import updates as app_updates_module
    from animelab.services.app.updates import app_updates
    from animelab.services.sources.plugins.trust import generate_ed25519_keypair, sign_digest

    priv_pem, pub_pem = generate_ed25519_keypair()
    monkeypatch.setattr(app_updates_module, 'RELEASE_SIGNING_PUBLIC_KEY_PEM', pub_pem.decode('utf-8'))
    monkeypatch.setattr(app_updates_module, 'IS_ANDROID', True)
    monkeypatch.setattr(settings, 'CACHE_DIR', str(tmp_path / 'cache'))

    full_bytes = b'PK\x03\x04full-edition-apk'
    std_bytes = b'PK\x03\x04standard-edition-apk'
    full_name = 'AnimeLab-v0.4.12-Android-arm64.apk'
    std_name = 'AnimeLab-v0.4.12-Android-standard-arm64.apk'
    full_url = f'https://github.com/loeuf237/animelab/releases/download/v0.4.12/{full_name}'
    std_url = f'https://github.com/loeuf237/animelab/releases/download/v0.4.12/{std_name}'
    sums_text = (
        f'{hashlib.sha256(full_bytes).hexdigest()}  {full_name}\n'
        f'{hashlib.sha256(std_bytes).hexdigest()}  {std_name}\n'
    )
    sums_sig = sign_digest(hashlib.sha256(sums_text.encode('utf-8')).hexdigest(), priv_pem) + '\n'
    feed_payload = [
        {
            'tag_name': 'v0.4.12',
            'prerelease': False,
            'html_url': 'https://github.com/loeuf237/animelab/releases/tag/v0.4.12',
            'body': 'Dual edition release',
            'assets': [
                {'name': full_name, 'browser_download_url': full_url, 'size': len(full_bytes)},
                {'name': std_name, 'browser_download_url': std_url, 'size': len(std_bytes)},
                {'name': 'SHA256SUMS.txt', 'browser_download_url': 'https://github.com/loeuf237/animelab/releases/download/v0.4.12/SHA256SUMS.txt', 'size': len(sums_text)},
                {'name': 'SHA256SUMS.txt.sig', 'browser_download_url': 'https://github.com/loeuf237/animelab/releases/download/v0.4.12/SHA256SUMS.txt.sig', 'size': len(sums_sig)},
            ],
        }
    ]
    original_client = httpx.AsyncClient

    def handler(request: httpx.Request):
        u = str(request.url)
        if 'api.github.com' in u:
            return httpx.Response(200, json=feed_payload)
        if u == full_url:
            return httpx.Response(200, content=full_bytes, headers={'Content-Length': str(len(full_bytes))})
        if u == std_url:
            return httpx.Response(200, content=std_bytes, headers={'Content-Length': str(len(std_bytes))})
        if u.endswith('SHA256SUMS.txt'):
            return httpx.Response(200, text=sums_text)
        if u.endswith('SHA256SUMS.txt.sig'):
            return httpx.Response(200, text=sums_sig)
        return httpx.Response(404)

    monkeypatch.setattr(
        'animelab.services.app.updates.httpx.AsyncClient',
        lambda **kwargs: original_client(**({'transport': httpx.MockTransport(handler)} | kwargs)),
    )

    exported_store: dict[str, bytes] = {}
    deleted_uris: list[str] = []

    def fake_export(path: str) -> str:
        uri = f'content://media/external/downloads/{Path(path).name}'
        exported_store[uri] = Path(path).read_bytes()
        return uri

    def fake_delete(uri: str) -> bool:
        deleted_uris.append(uri)
        return exported_store.pop(uri, None) is not None

    media_deletes: list[str] = []
    monkeypatch.setattr(platform_events, 'export_update_apk_handler', fake_export)
    monkeypatch.setattr(platform_events, 'delete_update_apk_handler', fake_delete)
    monkeypatch.setattr(platform_events, 'delete_exported_copy_handler', lambda uri: (media_deletes.append(uri), True)[1])
    monkeypatch.setattr(platform_events, 'exported_copy_exists_handler', lambda uri: uri in exported_store)
    monkeypatch.setattr(platform_events, 'storage_status_handler', lambda: {'android': True, 'destination': 'Downloads/AnimeLab'})

    # Case 1: Standard edition -> switch to Full (no PackageInstaller; exported to Downloads, private copy purged).
    monkeypatch.setenv('ANIMELAB_ANDROID_FLAVOR', 'standard')
    monkeypatch.setattr(app_updates_module, 'current_version', lambda: '0.4.12')
    monkeypatch.setattr(platform_events, 'app_update_install_handler', None)
    monkeypatch.setattr(platform_events, 'app_update_status_handler', None)
    monkeypatch.setattr(platform_events, 'app_update_confirm_handler', None)
    app_updates.cache.clear()
    app_updates._install_task = None
    app_updates._install_state = app_updates._idle_state()

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app()), base_url='http://localhost') as local:
        res = (await local.post('/api/app/updates/install', json={'targetFlavor': 'full'})).json()
        assert res['state'] == 'completed'
        assert res['assetName'] == full_name
        assert res['targetFlavor'] == 'full'
        assert res['manualInstallRequired'] is True
        assert res['exportedPath'] == f'Downloads/AnimeLab/{full_name}'
        assert 'exportedUri' not in res
        # Redundant private staging file was deleted once exported to Downloads/AnimeLab.
        assert not (Path(settings.CACHE_DIR) / 'app-updates' / full_name).exists()
        assert len(exported_store) == 1

        # Cleanup while STILL on standard must preserve the exported APK so the user can install it manually.
        kept = app_updates.cleanup_applied_updates()
        assert kept['removedExported'] == 0
        assert len(exported_store) == 1

        # Even after a restart (in-memory state reset), GET /api/app/updates/install still surfaces exportedPath.
        app_updates._install_state = app_updates._idle_state()
        surfaced = (await local.get('/api/app/updates/install')).json()
        assert surfaced['exportedPath'] == f'Downloads/AnimeLab/{full_name}'
        assert surfaced['manualInstallRequired'] is True

        # Once the user installs `full` and restarts on `full`, startup cleanup purges the exported APK automatically.
        monkeypatch.setenv('ANIMELAB_ANDROID_FLAVOR', 'full')
        purged = app_updates.cleanup_applied_updates()
        assert purged['removedExported'] == 1
        assert len(exported_store) == 0

        # Case 2: Full edition -> switch to Standard, PackageInstaller fails -> APK stays in Downloads for manual retry,
        # then manual cleanup endpoint purges both copies cleanly.
        monkeypatch.setattr(platform_events, 'app_update_install_handler', lambda path: {'id': 'op-fail', 'state': 'failed', 'error': 'package_installer_blocked'})
        failed_res = (await local.post('/api/app/updates/install', json={'targetFlavor': 'standard'})).json()
        assert failed_res['state'] == 'failed'
        assert failed_res['assetName'] == std_name
        assert failed_res['exportedPath'] == f'Downloads/AnimeLab/{std_name}'
        assert (Path(settings.CACHE_DIR) / 'app-updates' / std_name).is_file()
        assert len(exported_store) == 1

        cleaned = (await local.post('/api/app/updates/cleanup')).json()
        assert cleaned['ok'] is True
        assert cleaned['removedPrivate'] == 1
        assert cleaned['removedExported'] == 1
        assert not (Path(settings.CACHE_DIR) / 'app-updates' / std_name).exists()
        assert len(exported_store) == 0

        # Case 3: Full edition -> PackageInstaller succeeds live -> immediately purges both private & exported copies.
        monkeypatch.setattr(platform_events, 'app_update_install_handler', lambda path: {'id': 'op-ok', 'state': 'installed'})
        ok_res = (await local.post('/api/app/updates/install', json={'targetFlavor': 'standard'})).json()
        assert ok_res['state'] == 'completed'
        assert ok_res['exportedPath'] is None
        assert not (Path(settings.CACHE_DIR) / 'app-updates' / std_name).exists()
        assert len(exported_store) == 0
        # Media export deletion hook must never be called by app-update cleanup.
        assert media_deletes == []


@pytest.mark.asyncio
async def test_update_purge_hardening_guards_confinement_uri_isolation_and_active_lock(installation, monkeypatch, tmp_path):
    from pathlib import Path
    from animelab.core import platform_events
    from animelab.services.app.updates import app_updates

    monkeypatch.setattr(settings, 'CACHE_DIR', str(tmp_path / 'cache'))
    updates_dir = Path(settings.CACHE_DIR) / 'app-updates'
    updates_dir.mkdir(parents=True, exist_ok=True)

    outside_video = tmp_path / 'downloads' / 'episode.mp4'
    outside_video.parent.mkdir(parents=True, exist_ok=True)
    outside_video.write_bytes(b'precious-video')

    outside_apk = tmp_path / 'outside.apk'
    outside_apk.write_bytes(b'outside-apk')
    symlink_apk = updates_dir / 'escape.apk'
    symlink_apk.symlink_to(outside_apk)

    non_apk_inside = updates_dir / 'notes.txt'
    non_apk_inside.write_text('keep', encoding='utf-8')

    in_progress_part = updates_dir / 'AnimeLab-v0.4.12-Android-arm64.apk.part'
    in_progress_part.write_bytes(b'partial')

    media_deletes: list[str] = []
    apk_deletes: list[str] = []
    monkeypatch.setattr(platform_events, 'delete_exported_copy_handler', lambda uri: (media_deletes.append(uri), True)[1])
    monkeypatch.setattr(platform_events, 'delete_update_apk_handler', lambda uri: (apk_deletes.append(uri), True)[1])

    # Guard 1: Tampered pending-apk.json pointing outside app-updates/ or to a symlink must never delete target files.
    for bad_path in (str(outside_video), str(outside_apk), str(symlink_apk), str(non_apk_inside)):
        app_updates._write_pending_apk({
            'version': '0.0.1',
            'targetFlavor': None,
            'assetName': 'tampered.apk',
            'privatePath': bad_path,
            'exportedUri': 'content://media/external/downloads/123',
            'exportedPath': 'Downloads/AnimeLab/tampered.apk',
        })
        app_updates._install_task = None
        app_updates.cleanup_applied_updates(force=True)
        assert outside_video.is_file()
        assert outside_apk.is_file()
        assert non_apk_inside.is_file()
        assert symlink_apk.is_symlink()

    # Guard 2: Only delete_update_apk_handler is used, never delete_exported_copy_handler.
    assert media_deletes == []
    assert len(apk_deletes) == 4

    # Guard 3: Active download task prevents cleanup (and API returns 409) without touching .part files.
    in_progress_part.write_bytes(b'active-download-bytes')
    blocker = asyncio.Event()

    async def active_download():
        await blocker.wait()

    app_updates._install_task = asyncio.create_task(active_download())
    try:
        skipped = app_updates.cleanup_applied_updates(force=True)
        assert skipped.get('skippedActive') == 1
        assert in_progress_part.is_file()

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app()), base_url='http://localhost') as local:
            resp = await local.post('/api/app/updates/cleanup')
            assert resp.status_code == 409
            assert in_progress_part.is_file()
    finally:
        blocker.set()
        await app_updates._install_task
        app_updates._install_task = None

    # Guard 4: Automatic startup orphan sweep (force=False) respects the grace window so
    # freshly created files are never deleted mid-operation, while stale ones and force=True are purged.
    import os
    from animelab.services.app.updates import ORPHAN_MIN_AGE_SECONDS

    fresh_orphan = updates_dir / 'fresh-probe.apk'
    stale_orphan = updates_dir / 'stale-old.apk'
    fresh_orphan.write_bytes(b'fresh')
    stale_orphan.write_bytes(b'stale')
    old_ts = os.path.getmtime(stale_orphan) - (ORPHAN_MIN_AGE_SECONDS + 60)
    os.utime(stale_orphan, (old_ts, old_ts))

    auto_stats = app_updates.cleanup_applied_updates(force=False)
    assert auto_stats['removedOrphans'] == 1
    assert fresh_orphan.is_file()
    assert not stale_orphan.exists()

    forced_stats = app_updates.cleanup_applied_updates(force=True)
    assert forced_stats['removedOrphans'] >= 1
    assert not fresh_orphan.exists()
