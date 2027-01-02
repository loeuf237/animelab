"""Optional native lifecycle hooks. No platform imports in the shared engine."""
progress_handler = None
completed_handler = None
storage_status_handler = None
storage_action_handler = None
app_update_install_handler = None
app_update_status_handler = None
app_update_confirm_handler = None
exported_copy_exists_handler = None
exported_copy_size_handler = None
read_exported_copy_handler = None
delete_exported_copy_handler = None
exported_copy_metadata_handler = None
export_update_apk_handler = None
delete_update_apk_handler = None
scan_saf_folder_handler = None
saf_folder_fingerprint_handler = None
release_saf_folder_handler = None


def progress(task):
    if progress_handler:
        progress_handler(task)


def completed(task):
    if completed_handler:
        return completed_handler(task)


def storage_status():
    return storage_status_handler() if storage_status_handler else None


def install_app_update(path):
    return app_update_install_handler(path) if app_update_install_handler else None


def app_update_status(operation_id: str):
    return app_update_status_handler(operation_id) if app_update_status_handler and operation_id else None


def confirm_app_update(operation_id: str | None, path: str | None):
    if app_update_confirm_handler:
        return app_update_confirm_handler(operation_id or "", path or "")
    if app_update_install_handler and path:
        return app_update_install_handler(path)
    return None


def exported_copy_exists(uri: str) -> bool | None:
    return bool(exported_copy_exists_handler(uri)) if exported_copy_exists_handler else None


def exported_copy_size(uri: str) -> int | None:
    if not exported_copy_size_handler:
        return None
    size = int(exported_copy_size_handler(uri))
    return size if size >= 0 else None


def read_exported_copy(uri: str, offset: int, length: int) -> bytes:
    if not read_exported_copy_handler or offset < 0 or length <= 0:
        return b""
    return bytes(read_exported_copy_handler(uri, offset, length))


def delete_exported_copy(uri: str) -> bool:
    if not delete_exported_copy_handler or not uri:
        return False
    return bool(delete_exported_copy_handler(uri))


def exported_copy_metadata(uri: str) -> dict | None:
    if not exported_copy_metadata_handler or not uri:
        return None
    res = exported_copy_metadata_handler(uri)
    return res if isinstance(res, dict) else None


def export_update_apk(path: str) -> str | None:
    if not export_update_apk_handler or not path:
        return None
    uri = export_update_apk_handler(path)
    return str(uri) if uri else None


def delete_update_apk(uri: str) -> bool:
    if not delete_update_apk_handler or not uri:
        return False
    return bool(delete_update_apk_handler(uri))


def scan_saf_folder(uri: str, max_depth: int = 4, max_files: int = 10000) -> dict | None:
    if not scan_saf_folder_handler or not uri:
        return None
    return scan_saf_folder_handler(uri, int(max_depth), int(max_files))


def saf_folder_fingerprint(uri: str) -> str | None:
    if not saf_folder_fingerprint_handler or not uri:
        return None
    val = saf_folder_fingerprint_handler(uri)
    return str(val) if val is not None else None


def release_saf_folder(uri: str) -> None:
    if release_saf_folder_handler and uri:
        release_saf_folder_handler(uri)


def subtitle_folder_paths(task) -> list[str]:
    import json

    try:
        info = json.loads(getattr(task, "mediaJson", "{}") or "{}")
    except (TypeError, ValueError):
        return []
    if not isinstance(info, dict):
        return []
    raw = info.get("subtitleFolderFiles")
    if not isinstance(raw, list):
        return []
    return list(dict.fromkeys(str(p) for p in raw if isinstance(p, str) and p.strip()))


def export_paths(task) -> list[str]:
    return list(dict.fromkeys([*completed_paths(task), *subtitle_folder_paths(task)]))


def completed_paths(task):
    import json
    from animelab.services.subtitles.service import normalize_subtitles
    state = json.loads(task.mediaJson).get('outputState', {})
    if json.loads(task.outputProfileJson).get('strict') and state.get('completed'):
        return [task.savePath, *state.get('sidecars', [])]
    paths = [task.savePath]
    tracks = normalize_subtitles(task.subtitlesJson)
    paths.extend(track['path'] for track in tracks if not track.get('muxed') and track.get('path'))
    if task.savePathSubtitle and not any(track.get('muxed') for track in tracks):
        try:
            sidecars = json.loads(task.savePathSubtitle)
        except ValueError:
            sidecars = task.savePathSubtitle
        paths.extend(sidecars if isinstance(sidecars, list) else [sidecars])
    return list(dict.fromkeys(path for path in paths if path))
