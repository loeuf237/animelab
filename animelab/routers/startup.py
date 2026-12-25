"""First-run preferences and platform-aware startup capabilities."""
import asyncio
import os
from pathlib import Path
lazy import platform
lazy import tempfile
from typing import Literal
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from animelab import __version__
from animelab.core import platform_events
from animelab.api.contracts import ContractRoute
from animelab.core.config import settings, IS_ANDROID, is_core_edition
from animelab.core.environment import getenv
from animelab.security.request_origin import is_local
from animelab.security.policy import anonymize_path
from animelab.services.app import preferences as app_preferences
from animelab.core.version_info import current_version
lazy from animelab.media import tools as media_tools
lazy from animelab.services.app.updates import app_updates
lazy from animelab.services.downloads.manager import download_manager

router = APIRouter(route_class=ContractRoute, prefix='/api/app')


class Preferences(BaseModel):
    model_config = ConfigDict(extra='forbid')
    onboardingCompleted: bool | None = None
    theme: Literal['system', 'dark', 'light'] | None = None
    palette: Literal['classic', 'teal', 'sarcelle', 'indigo', 'lavender', 'ember', 'amoled', 'anikku'] | None = None
    checkUpdates: bool | None = None
    updateChannel: Literal['stable', 'beta'] | None = None
    lastSeenVersion: str | None = Field(default=None, max_length=64)
    cpuAllocationPercent: int | None = Field(default=None, ge=40, le=100)
    hardwareAcceleration: bool | None = None
    longPressLibrary: bool | None = None


class Directory(BaseModel):
    model_config = ConfigDict(extra='forbid')
    path: str = Field(min_length=1, max_length=4096)


class UpdateInstallRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    url: str | None = Field(default=None, max_length=4096)
    targetFlavor: Literal['full', 'standard', 'core'] | None = None


def _public_install_status(status: dict, local: bool) -> dict:
    result = dict(status)
    result.pop('exportedUri', None)
    if not local:
        for key in ('filePath', 'exportedPath', 'installDir', 'executablePath'):
            if result.get(key):
                result[key] = anonymize_path(str(result[key]))
    return result


def visible_preferences(values):
    return {key: values[key] for key in Preferences.model_fields if key in values}


@router.get('/startup')
async def startup_status(request: Request):
    native = await asyncio.to_thread(platform_events.storage_status)
    local = is_local(request)
    desktop = bool(getenv('ANIMAN_DESKTOP_PREFERENCES'))
    raw_flavor = (getenv('ANIMELAB_ANDROID_FLAVOR', '') or '').strip().lower()
    android_flavor = (
        'core' if raw_flavor == 'core'
        else 'standard' if raw_flavor == 'standard'
        else 'full'
    ) if IS_ANDROID else None
    return {'preferences': visible_preferences(await asyncio.to_thread(app_preferences.load)),
            'currentVersion': current_version(),
            'runtime': 'android' if IS_ANDROID else 'desktop' if desktop else 'web',
            'androidFlavor': android_flavor,
            'coreEdition': is_core_edition(),
            'os': 'android' if IS_ANDROID else platform.system().lower(), 'architecture': platform.machine().lower(),
            'cpuCores': max(1, os.cpu_count() or 1),
            'storageEditable': local and not IS_ANDROID, 'native': native,
            'downloadDirectory': str(settings.DOWNLOAD_DIR) if local else anonymize_path(str(settings.DOWNLOAD_DIR))}


@router.patch('/preferences')
async def save_startup_preferences(body: Preferences):
    changes = body.model_dump(exclude_none=True)
    saved = await asyncio.to_thread(app_preferences.save, changes)
    if 'cpuAllocationPercent' in changes:
        media_tools.sync_native_worker_priority(saved.get('cpuAllocationPercent'))
    return visible_preferences(saved)


@router.get('/updates')
async def check_application_updates(refresh: bool = False):
    prefs = await asyncio.to_thread(app_preferences.load)
    # A total deadline also bounds DNS and a peer which drips an endless body.
    try:
        return await asyncio.wait_for(app_updates.check(prefs['updateChannel'], refresh=refresh), timeout=12)
    except TimeoutError:
        return {'status': 'offline', 'currentVersion': current_version(),
                'channel': prefs['updateChannel'], 'release': None}


@router.get('/updates/install')
async def get_update_install_status(request: Request):
    status = await asyncio.to_thread(app_updates.install_status)
    return _public_install_status(status, is_local(request))


@router.post('/updates/install')
async def start_update_install(request: Request, body: UpdateInstallRequest | None = None):
    if not is_local(request):
        raise HTTPException(403, 'Application updates cannot be installed from a remote client')
    prefs = await asyncio.to_thread(app_preferences.load)
    try:
        status = await app_updates.start_install(
            url=body.url if body else None,
            channel=prefs['updateChannel'],
            target_flavor=body.targetFlavor if body else None,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return _public_install_status(status, True)


@router.post('/updates/cleanup')
async def cleanup_update_artifacts(request: Request):
    if not is_local(request):
        raise HTTPException(403, 'Application update files cannot be cleaned from a remote client')
    cleaned = await asyncio.to_thread(app_updates.cleanup_applied_updates, True)
    if cleaned.get('skippedActive'):
        raise HTTPException(409, 'An update download is currently in progress')
    return {'ok': True, **cleaned}


@router.post('/updates/apply')
async def apply_update_install(request: Request):
    if not is_local(request):
        raise HTTPException(403, 'Application updates cannot be launched from a remote client')
    try:
        status = await app_updates.apply_installed_update()
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return _public_install_status(status, True)


@router.post('/directory')
async def save_download_directory(body: Directory, request: Request):
    if not is_local(request) or IS_ANDROID:
        raise HTTPException(403, 'Host storage cannot be changed from this client')
    if any(task.status.value in ('DOWNLOADING', 'MUXING', 'RETRYING') for task in download_manager.tasks.values()):
        raise HTTPException(409, 'Pause active downloads before changing folders')
    path = Path(body.path).expanduser()
    if '\x00' in body.path or not path.is_absolute():
        raise HTTPException(400, 'Select an absolute folder path')
    def validate_and_save():
        path.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=path):
            pass
        resolved = str(path.resolve())
        app_preferences.save({'downloadDirectory': resolved, 'downloadDirectoryOrigin': getenv('ANIMELAB_DOWNLOAD_DIR')})
        return resolved
    try:
        directory = await asyncio.to_thread(validate_and_save)
    except (OSError, ValueError) as exc:
        raise HTTPException(409, 'The selected folder is not writable') from exc
    settings.DOWNLOAD_DIR = download_manager.download_dir = directory
    return {'downloadDirectory': directory}
