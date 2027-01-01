"""Each refusal must name its own cause: folder permissions, CSRF, or a plain denial."""
import errno
import logging
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
import pytest

from animelab.errors import DownloadFolderNotWritable, ErrorContractMiddleware, install_error_handlers
from animelab.services.downloads.manager import download_manager
from animelab.services.downloads.storage import make_download_folder
from run import app

STORAGE_TEXT = 'Autorisez le stockage dans les paramètres.'
BATCH = {'animeName': 'Series', 'source': 'x',
         'episodes': [{'number': 4, 'version': 'VO', 'url': 'https://example.com/4', 'fileName': 'e4.mp4'}]}
SINGLE = {'animeName': 'Series', 'episodeNumber': 4, 'url': 'https://example.com/4', 'source': 'x'}


@pytest.fixture
def locked_folder(tmp_path, monkeypatch):
    if os.name == 'nt' or os.geteuid() == 0:
        pytest.skip('Needs POSIX permissions enforced for the current user')
    folder = tmp_path / 'locked-downloads'
    folder.mkdir()
    folder.chmod(0o555)
    monkeypatch.setattr(download_manager, 'download_dir', str(folder))
    monkeypatch.setattr(download_manager, 'tasks', {})
    yield folder
    folder.chmod(0o755)


@pytest.mark.parametrize('path,body', [('/api/download/batch', BATCH), ('/api/download', SINGLE)])
def test_unwritable_download_folder_names_the_folder_and_is_logged(locked_folder, caplog, path, body):
    with caplog.at_level(logging.WARNING, logger='animelab.download_manager'):
        response = TestClient(app).post(path, json=body, headers={'Accept-Language': 'fr'})
    assert response.status_code == 403
    problem = response.json()['problem']
    assert problem['code'] == 'download_folder_not_writable'
    assert problem['i18nKey'] == 'errors.code.download_folder_not_writable'
    assert problem['action'] == 'storage_settings'
    assert problem['params']['path'].endswith('locked-downloads')
    assert problem['params']['path'] in problem['messageKey']
    assert 'dossier de téléchargement' in response.json()['error']
    logged = caplog.text
    assert 'EACCES' in logged and 'locked-downloads' in logged and f'process_uid={os.getuid()}' in logged
    assert download_manager.tasks == {}


@pytest.mark.parametrize('shared', [False, True])
def test_unwritable_download_folder_hides_paths_from_remote_and_shared_clients(
        locked_folder, monkeypatch, caplog, shared):
    if shared:
        monkeypatch.setenv('ANIMELAB_SHARED_WORKER', '1')
        monkeypatch.setenv('ANIMELAB_SHARED_DOWNLOAD', '1')
        client = TestClient(app)
    else:
        client = TestClient(app, client=('192.0.2.10', 50000))
    with caplog.at_level(logging.WARNING, logger='animelab.download_manager'):
        response = client.post('/api/download/batch', json=BATCH)
    assert response.status_code == 403
    assert response.json()['problem']['i18nKey'] == 'errors.code.download_folder_not_writable_private'
    assert response.json()['problem']['params'] is None
    assert str(locked_folder.parent) not in response.text and 'locked-downloads' not in response.text
    assert 'EACCES' in caplog.text
    if shared:
        assert 'locked-downloads' not in caplog.text


class _RefusingFolder(type(Path())):
    error = errno.EROFS

    def mkdir(self, *args, **kwargs):
        raise OSError(self.error, os.strerror(self.error), str(self))


def test_read_only_volume_is_reported_but_other_disk_errors_are_not_relabelled(tmp_path):
    with pytest.raises(DownloadFolderNotWritable) as caught:
        make_download_folder(str(tmp_path), _RefusingFolder(tmp_path / 'series'))
    assert str(tmp_path) not in str(caught.value)

    folder = _RefusingFolder(tmp_path / 'series')
    folder.error = errno.ENOSPC
    with pytest.raises(OSError) as full:
        make_download_folder(str(tmp_path), folder)
    assert full.value.errno == errno.ENOSPC and not isinstance(full.value, DownloadFolderNotWritable)


@pytest.mark.parametrize('headers', [
    {'Origin': 'https://proxy.example'},
    {'Sec-Fetch-Site': 'cross-site'},
    {'Referer': 'https://proxy.example/private/path?token=abc'},
])
def test_csrf_rejection_has_its_own_message_and_log(caplog, headers):
    with caplog.at_level(logging.WARNING, logger='animelab'):
        response = TestClient(app).post(
            '/api/download/batch', json=BATCH, headers={**headers, 'Accept-Language': 'fr'})
    assert response.status_code == 403
    problem = response.json()['problem']
    assert problem['code'] == 'csrf_rejected'
    assert problem['action'] == 'none'
    assert 'CSRF' in problem['messageKey'] and problem['messageKey'] != STORAGE_TEXT
    assert 'CSRF blocked' in caplog.text
    assert 'private/path' not in caplog.text and 'token=abc' not in caplog.text


def test_other_refusals_stay_neutral_while_storage_grants_keep_their_text():
    api = FastAPI()
    install_error_handlers(api)
    api.add_middleware(ErrorContractMiddleware)

    @api.get('/api/forbidden')
    async def forbidden():
        raise HTTPException(403, 'Administrator required')

    @api.get('/api/os-denied')
    async def os_denied():
        raise PermissionError(errno.EACCES, 'Permission denied', '/home/someone/private')

    @api.get('/api/grant')
    async def grant():
        from fastapi.responses import JSONResponse
        return JSONResponse({'error': 'revoked', 'code': 'storage_permission_required'}, status_code=409)

    client = TestClient(api)
    for path in ('/api/forbidden', '/api/os-denied'):
        response = client.get(path, headers={'Accept-Language': 'fr'})
        problem = response.json()['problem']
        assert response.status_code == 403
        assert problem['category'] == 'permission' and problem['action'] == 'none'
        assert problem['messageKey'] != STORAGE_TEXT
        assert '/home/someone' not in response.text

    problem = client.get('/api/grant', headers={'Accept-Language': 'fr'}).json()['problem']
    assert problem['messageKey'] == STORAGE_TEXT
    assert problem['action'] == 'storage_settings'


@pytest.mark.parametrize('shared', [False, True])
def test_denied_access_is_logged_without_shared_paths(monkeypatch, caplog, shared):
    api = FastAPI()
    install_error_handlers(api)

    @api.get('/api/os-denied')
    async def os_denied():
        raise PermissionError(errno.EACCES, 'Permission denied', '/home/someone/private')

    if shared:
        monkeypatch.setenv('ANIMELAB_SHARED_WORKER', '1')
    with caplog.at_level(logging.WARNING, logger='animelab.api'):
        TestClient(api).get('/api/os-denied')
    records = [record for record in caplog.records if record.name == 'animelab.api']
    assert records and 'access_denied' in records[0].getMessage()
    assert bool(records[0].exc_info or 'someone' in caplog.text) is not shared
