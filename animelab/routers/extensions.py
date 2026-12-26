from animelab.api.contracts import ContractRoute
import logging
from typing import Any, Optional
from fastapi import APIRouter, HTTPException, Body, Query, Request
from fastapi.responses import JSONResponse

lazy from animelab.services.extensions.service import extension_service
lazy from animelab.services.extensions import android as android_extensions
lazy from animelab.services.extensions.backup import export_backup, restore_backup, MAX_BACKUP

logger = logging.getLogger("animelab.router.extensions")
router = APIRouter(route_class=ContractRoute)


@router.post('/api/extensions/source-aliases')
async def set_extension_source_alias(payload: dict = Body(...)):
    import asyncio
    try:
        return await asyncio.to_thread(extension_service.set_source_alias,payload.get('alias'),payload.get('source_key'))
    except ValueError as error:
        raise HTTPException(400,str(error)) from error


@router.get('/api/extensions/backup')
async def backup_extensions_api(include_artifacts: bool = False):
    import asyncio
    from fastapi.responses import Response
    try:
        content=await asyncio.to_thread(export_backup,extension_service,include_artifacts)
        return Response(content,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="animelab-extensions.zip"','Cache-Control':'no-store'})
    except ValueError as error:
        raise HTTPException(400,str(error)) from error


@router.post('/api/extensions/backup/restore')
async def restore_extensions_api(request: Request):
    import asyncio
    raw=bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw)>MAX_BACKUP:
            raise HTTPException(413,'Sauvegarde trop volumineuse.')
    try:
        return await asyncio.to_thread(restore_backup,extension_service,raw)
    except (ValueError,KeyError,TypeError) as error:
        raise HTTPException(400,'Sauvegarde invalide : '+str(error)) from error


@router.get('/api/extensions/android')
async def android_extensions_api():
    import asyncio
    packages = await asyncio.to_thread(extension_service.sync_android_extensions)
    return {'available':android_extensions.available(), 'packages':packages,
            'operations':await extension_service.android_operation_states(), 'securityBoundary':'same-uid-worker',
            'privateOtherAppStorageAccessible':False}


@router.post('/api/extensions/android/{pkg}/trust')
async def trust_android_extension(pkg: str, payload: dict = Body(...)):
    import asyncio, re
    if payload.get('approved') is not True or not re.fullmatch(r'[0-9a-f]{64}', str(payload.get('signer',''))):
        raise HTTPException(400,'Confirmez explicitement le signataire et la version APK.')
    result = await android_extensions.invoke(pkg,'trust',signer=payload['signer'],versionCode=str(payload.get('versionCode','')))
    with extension_service._get_conn() as conn:
        conn.execute("UPDATE imported_extensions SET is_enabled=1 WHERE pkg=? AND runtime='android-apk'",(pkg,))
    await asyncio.to_thread(extension_service.sync_android_extensions)
    return result


@router.post('/api/extensions/android/operations/{operation_id}/cancel')
async def cancel_android_installation(operation_id: str):
    try:
        return {'operation': await android_extensions.cancel_installation(operation_id)}
    except Exception as error:
        raise HTTPException(400, str(error)) from error


@router.post('/api/extensions/android/operations/{operation_id}/confirm')
async def confirm_android_installation(operation_id: str):
    try:
        return {'operation': await android_extensions.confirm_operation(operation_id)}
    except Exception as error:
        raise HTTPException(400, str(error)) from error


@router.post('/api/extensions/android/{pkg}/revoke')
async def revoke_android_extension(pkg: str):
    import asyncio
    result = await android_extensions.invoke(pkg,'revoke')
    await asyncio.to_thread(extension_service.sync_android_extensions)
    return result


@router.delete('/api/extensions/android/{pkg}')
async def uninstall_android_extension(pkg: str):
    return {'operation':await android_extensions.uninstall(pkg),'shared':True}


@router.post('/api/extensions/android/install-apk')
async def import_android_apk(request: Request):
    import hashlib, tempfile
    from pathlib import Path
    from animelab.services.extensions.service import APKS_DIR
    if not android_extensions.available():
        raise HTTPException(400,'Installation APK réservée à Android.')
    path = None
    try:
        with tempfile.NamedTemporaryFile(dir=APKS_DIR,delete=False) as stream:
            path=Path(stream.name)
            size=0
            async for chunk in request.stream():
                size+=len(chunk)
                if size > 64*1024*1024:
                    raise HTTPException(413,'APK trop volumineux.')
                stream.write(chunk)
        inspected = await android_extensions.inspect(path)
        with path.open('rb') as artifact:
            digest=hashlib.file_digest(artifact,'sha256').hexdigest()
        if digest != inspected['sha256']:
            raise HTTPException(400,'APK modifié pendant son inspection.')
        final=APKS_DIR/(digest+'.apk')
        path.replace(final); path=None
        return {'operation':await android_extensions.install(final,inspected['pkg'])}
    finally:
        if path:
            path.unlink(missing_ok=True)


@router.post('/api/extensions/android/sources/{source_id}/{operation}')
async def call_android_source(source_id: str, operation: str, payload: dict = Body(default={})):
    if operation == 'state':
        import asyncio
        try:
            return await asyncio.to_thread(extension_service.set_source_state,source_id,payload)
        except ValueError as error:
            raise HTTPException(400,str(error)) from error
    if operation not in ('filters','preferences','set_preferences','seasons','related','search','popular','latest'):
        raise HTTPException(400,'Opération de source inconnue.')
    source=extension_service.get_container_source_by_id(source_id)
    if source is None or not isinstance(source,android_extensions.AndroidAPKSource):
        raise HTTPException(404,'Source APK non chargée.')
    return {'result':await source.public_call(operation,payload)}


@router.post("/api/extensions/import-repo")
async def import_repo_api(payload: dict = Body(...)):
    """Importe massivement un nouveau magasin d'extensions."""
    url = payload.get("url", "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="Veuillez fournir une URL de magasin valide.")

    try:
        result = await extension_service.import_repository(url)
        return JSONResponse(content=result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("[router.extensions] Error importing repository: %s", e)
        raise HTTPException(status_code=500, detail=f"Internal error during import: {e}")


@router.post("/api/extensions/{ext_id}/toggle")
async def toggle_extension_api(ext_id: int, payload: dict = Body(...)):
    """Active ou désactive une extension à la demande de l'utilisateur."""
    enabled = payload.get("enabled", False)
    if not isinstance(enabled, bool):
        raise HTTPException(status_code=400, detail="enabled doit être un booléen.")
    try:
        result = await extension_service.toggle_extension(ext_id, enabled)
        return JSONResponse(content=result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("[router.extensions] Error toggling extension %d: %s", ext_id, e)
        raise HTTPException(status_code=500, detail=f"Error toggling extension: {e}")


@router.get("/api/extensions/list")
async def list_extensions_api(
    q: Optional[str] = Query(None),
    lang: Optional[str] = Query(None),
    enabled_only: bool = Query(False)
):
    """Retourne la liste JSON des extensions visibles (uniquement du dernier magasin actif)."""
    active_repo = extension_service.get_active_repository()
    extensions = extension_service.get_visible_extensions(query=q, lang=lang, enabled_only=enabled_only)
    updates_count = sum(1 for e in extensions if e.get("has_update"))
    return JSONResponse(content={
        "active_repo": active_repo,
        "repositories": extension_service.list_repositories(),
        "count": len(extensions),
        "updates_count": updates_count,
        "extensions": extensions
    })


@router.post("/api/extensions/refresh")
async def refresh_extensions_api():
    try:
        return await extension_service.refresh_repositories()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get('/api/extensions/repositories')
async def list_repositories_api():
    return {'repositories': extension_service.list_repositories()}


@router.put('/api/extensions/repositories/{repo_id}')
async def set_repository_api(repo_id: int, payload: dict = Body(...)):
    try:
        return extension_service.set_repository_enabled(repo_id, payload.get('enabled'))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete('/api/extensions/repositories/{repo_id}')
async def delete_repository_api(repo_id: int):
    try:
        return extension_service.delete_repository(repo_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post('/api/extensions/repositories/{repo_id}/approve-key')
async def approve_repository_key(repo_id: int, payload: dict = Body(...)):
    if payload.get('approved') is not True:
        raise HTTPException(400,'Approbation explicite requise.')
    try:
        return extension_service.approve_repository_key(repo_id,payload.get('fingerprint'))
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc


@router.post("/api/extensions/check-updates")
async def check_updates_api():
    """Vérifie si de nouvelles versions sont disponibles dans le dépôt actif sans écraser les extensions installées."""
    try:
        return await extension_service.check_updates()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/extensions/update-all")
async def update_all_extensions_api():
    """Met à jour toutes les extensions disposant d'une nouvelle version."""
    try:
        return await extension_service.update_all_extensions()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/extensions/{ext_id}/update")
async def update_extension_api(ext_id: int):
    """Met à jour une extension spécifique vers la dernière version disponible."""
    try:
        return await extension_service.update_extension(ext_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/extensions/{ext_id}/recompile")
async def recompile_extension_api(ext_id: int):
    """Recompile la recette DEX d'une extension depuis son APK."""
    try:
        return await extension_service.recompile_extension(ext_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/api/extensions/{ext_id}/recipe")
async def configure_extension_api(ext_id: int, payload: dict = Body(...)):
    try:
        return await extension_service.configure_extension(ext_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/extensions/{ext_id}/diagnose")
async def diagnose_extension_api(ext_id: int):
    try:
        return await extension_service.diagnose_extension(ext_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get('/api/extensions/{ext_id}/recipe-history')
async def extension_recipe_history(ext_id: int):
    try: return extension_service.recipe_history(ext_id)
    except ValueError as exc: raise HTTPException(404,str(exc)) from exc


from pydantic import BaseModel,Field
class RestoreRecipeRequest(BaseModel):
    revision: int = Field(ge=1)


@router.post('/api/extensions/{ext_id}/recipe-restore')
async def restore_extension_recipe(ext_id: int, body: RestoreRecipeRequest):
    try: return await extension_service.restore_recipe(ext_id,body.revision)
    except ValueError as exc: raise HTTPException(400,str(exc)) from exc


class SeanimeRepoRequest(BaseModel):
    url: str = Field(min_length=1, max_length=4096)
    name: str | None = Field(default=None, max_length=256)


class SeanimeToggleRequest(BaseModel):
    enabled: bool


class SeanimeInstallRequest(BaseModel):
    repo_id: int | None = None
    enable: bool = True


class SeanimeManifestInstallRequest(BaseModel):
    manifest_url: str = Field(min_length=1, max_length=4096)
    enable: bool = True


class SeanimeConfigRequest(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


class SeanimeDiagnoseRequest(BaseModel):
    query: str = Field(default="naruto", max_length=250)


@router.get("/api/extensions/seanime")
async def list_seanime_extensions_api(
    repo_id: int | None = None,
    ext_type: str | None = None,
    installed_only: bool = False,
    supported_only: bool = False,
    search: str | None = None,
):
    from animelab.services.extensions.seanime.service import seanime_service

    return seanime_service.list_extensions(
        repo_id=repo_id,
        ext_type=ext_type,
        installed_only=installed_only,
        supported_only=supported_only,
        search=search,
    )


@router.get("/api/extensions/seanime/repositories")
async def list_seanime_repositories_api():
    from animelab.services.extensions.seanime.service import seanime_service

    return {"repositories": seanime_service.list_repositories()}


@router.post("/api/extensions/seanime/repositories")
async def import_seanime_repository_api(body: SeanimeRepoRequest):
    from animelab.services.extensions.seanime.service import seanime_service

    try:
        return await seanime_service.import_repository(body.url, name=body.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/extensions/seanime/repositories/{repo_id}/toggle")
async def toggle_seanime_repository_api(repo_id: int, body: SeanimeToggleRequest):
    from animelab.services.extensions.seanime.service import seanime_service

    try:
        return seanime_service.set_repository_enabled(repo_id, body.enabled)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/api/extensions/seanime/repositories/{repo_id}")
async def delete_seanime_repository_api(repo_id: int):
    from animelab.services.extensions.seanime.service import seanime_service

    try:
        seanime_service.delete_repository(repo_id)
        return {"success": True}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/extensions/seanime/refresh")
async def refresh_seanime_repositories_api(repo_id: int | None = None):
    from animelab.services.extensions.seanime.service import seanime_service

    return await seanime_service.refresh_repositories(repo_id=repo_id)


@router.post("/api/extensions/seanime/install-manifest")
async def install_seanime_manifest_api(body: SeanimeManifestInstallRequest):
    from animelab.services.extensions.seanime.service import seanime_service

    try:
        return await seanime_service.install_from_manifest_url(body.manifest_url, enable=body.enable)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/extensions/seanime/check-updates")
async def check_seanime_updates_api():
    from animelab.services.extensions.seanime.service import seanime_service

    return await seanime_service.check_updates()


@router.post("/api/extensions/seanime/update-all")
async def update_all_seanime_extensions_api():
    from animelab.services.extensions.seanime.service import seanime_service

    return await seanime_service.update_all_extensions()


@router.post("/api/extensions/seanime/{ext_id}/install")
async def install_seanime_extension_api(ext_id: str, body: SeanimeInstallRequest | None = None):
    from animelab.services.extensions.seanime.service import seanime_service

    req = body or SeanimeInstallRequest()
    try:
        return await seanime_service.install_extension(ext_id, repo_id=req.repo_id, enable=req.enable)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/extensions/seanime/{ext_id}/toggle")
async def toggle_seanime_extension_api(ext_id: str, body: SeanimeToggleRequest):
    from animelab.services.extensions.seanime.service import seanime_service

    try:
        return seanime_service.toggle_extension(ext_id, body.enabled)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/api/extensions/seanime/{ext_id}")
async def uninstall_seanime_extension_api(ext_id: str):
    from animelab.services.extensions.seanime.service import seanime_service

    try:
        return seanime_service.uninstall_extension(ext_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/extensions/seanime/{ext_id}/update")
async def update_seanime_extension_api(ext_id: str):
    from animelab.services.extensions.seanime.service import seanime_service

    try:
        return await seanime_service.update_extension(ext_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/extensions/seanime/{ext_id}/config")
async def get_seanime_extension_config_api(ext_id: str):
    from animelab.services.extensions.seanime.service import seanime_service

    try:
        return seanime_service.get_user_config(ext_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/api/extensions/seanime/{ext_id}/config")
async def save_seanime_extension_config_api(ext_id: str, body: SeanimeConfigRequest):
    from animelab.services.extensions.seanime.service import seanime_service

    try:
        return seanime_service.save_user_config(ext_id, body.values)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/extensions/seanime/{ext_id}/diagnose")
async def diagnose_seanime_extension_api(ext_id: str, body: SeanimeDiagnoseRequest | None = None):
    from animelab.services.extensions.seanime.service import seanime_service

    req = body or SeanimeDiagnoseRequest()
    try:
        return await seanime_service.diagnose_extension(ext_id, query=req.query)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --- Native Versioned Source & Video Extractor Plugins (SDK v1) ---

class NativePluginRepoRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=2048)
    name: str = ""
    publicKeyPem: str = ""


class NativePluginImportRequest(BaseModel):
    format: str = Field(..., pattern="^(json|python)$")
    content: str = Field(..., min_length=1, max_length=512_000)
    filename: str = ""
    manifest: Optional[dict[str, Any]] = None


class NativePluginTrustRequest(BaseModel):
    sha256: str = Field(..., min_length=16, max_length=128)


class NativePluginDiagnoseRequest(BaseModel):
    query: str = "naruto"


class NativePluginToggleRequest(BaseModel):
    enabled: bool


class NativePluginAutoUpdateRequest(BaseModel):
    enabled: Optional[bool] = None
    runNow: bool = False


@router.get("/api/extensions/native/auto-update")
async def get_native_auto_update_api():
    from animelab.services.sources.plugins import native_extension_updater

    return native_extension_updater.get_status()


@router.post("/api/extensions/native/auto-update")
async def update_native_auto_update_api(body: NativePluginAutoUpdateRequest):
    from animelab.services.sources.plugins import native_extension_updater

    if body.enabled is not None:
        native_extension_updater.set_enabled(body.enabled)
    if body.runNow:
        return await native_extension_updater.check_and_apply_updates(force=True)
    return native_extension_updater.get_status()


@router.get("/api/extensions/native")
async def list_native_plugins_api():
    from animelab.services.sources.plugins import native_plugin_manager

    return native_plugin_manager.list_plugins()


@router.post("/api/extensions/native/repositories")
async def add_native_plugin_repo_api(body: NativePluginRepoRequest):
    from animelab.services.sources.plugins import native_plugin_manager

    try:
        added = native_plugin_manager.add_repository(
            body.url, name=body.name, public_key_pem=body.publicKeyPem
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    refresh_errors: list[dict[str, str]] = []
    installed_extractors: list[dict[str, Any]] = []
    try:
        refreshed = await native_plugin_manager.refresh_repositories()
        refresh_errors.extend(refreshed.get("errors") or [])
        ext_res = await native_plugin_manager.install_repository_extractors(repo_url=body.url.strip())
        installed_extractors = list(ext_res.get("installed") or [])
        refresh_errors.extend(ext_res.get("errors") or [])
    except Exception as exc:
        refresh_errors.append({"url": body.url.strip(), "error": str(exc)})

    catalog = native_plugin_manager.list_plugins()
    return {
        **added,
        "plugins": catalog.get("plugins", []),
        "installedExtractors": installed_extractors,
        "errors": refresh_errors,
    }


@router.delete("/api/extensions/native/repositories")
async def remove_native_plugin_repo_api(url: str = Query(..., min_length=1)):
    from animelab.services.sources.plugins import native_plugin_manager

    return native_plugin_manager.remove_repository(url)


@router.post("/api/extensions/native/refresh")
async def refresh_native_plugins_api():
    from animelab.services.sources.plugins import native_plugin_manager

    return await native_plugin_manager.refresh_repositories()


@router.post("/api/extensions/native/import")
async def import_local_native_plugin_api(body: NativePluginImportRequest):
    from animelab.services.sources.plugins import native_plugin_manager

    try:
        if body.format == "json":
            fname = body.filename or "source.json"
            return native_plugin_manager.import_local_json(body.content, filename=fname)
        fname = body.filename or "source.py"
        return native_plugin_manager.import_local_python(
            body.content, manifest_override=body.manifest, filename=fname
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/extensions/native/{plugin_id}/install")
async def install_native_plugin_api(plugin_id: str):
    from animelab.services.sources.plugins import native_plugin_manager

    try:
        return await native_plugin_manager.install_from_repository(plugin_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/extensions/native/{plugin_id}/trust")
async def trust_native_plugin_api(plugin_id: str, body: NativePluginTrustRequest):
    from animelab.services.sources.plugins import native_plugin_manager

    try:
        return native_plugin_manager.approve_python_plugin(plugin_id, body.sha256)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/extensions/native/{plugin_id}/rollback")
async def rollback_native_plugin_api(plugin_id: str):
    from animelab.services.sources.plugins import native_plugin_manager

    try:
        return native_plugin_manager.rollback_to_bundled(plugin_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/extensions/native/{plugin_id}/toggle")
async def toggle_native_plugin_api(plugin_id: str, body: NativePluginToggleRequest):
    from animelab.services.sources.plugins import native_plugin_manager

    try:
        return native_plugin_manager.set_enabled(plugin_id, body.enabled)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/extensions/native/{plugin_id}/diagnose")
async def diagnose_native_plugin_api(plugin_id: str, body: NativePluginDiagnoseRequest | None = None):
    from animelab.services.sources.plugins import native_plugin_manager

    req = body or NativePluginDiagnoseRequest()
    try:
        return await native_plugin_manager.diagnose_plugin(plugin_id, query=req.query)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/api/extensions/native/{plugin_id}")
async def delete_native_plugin_api(plugin_id: str):
    from animelab.services.sources.plugins import native_plugin_manager

    try:
        return native_plugin_manager.delete_plugin(plugin_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/extensions/desktop-jvm/status")
async def desktop_jvm_status_api(refresh: bool = False):
    import asyncio
    from animelab.services.extensions.aniyomi.jvm_installer import jvm_runtime_installer

    return await asyncio.to_thread(jvm_runtime_installer.status, force_refresh=refresh)


@router.post("/api/extensions/desktop-jvm/install")
async def desktop_jvm_install_api(payload: dict = Body(default_factory=dict)):
    from animelab.services.extensions.aniyomi.jvm_installer import jvm_runtime_installer

    mode = str((payload or {}).get("mode") or "auto").strip().lower()
    if mode not in ("auto", "bridge", "full"):
        raise HTTPException(status_code=400, detail=f"Invalid install mode: {mode}")
    st = jvm_runtime_installer.status()
    if not st.get("supported"):
        raise HTTPException(status_code=400, detail="Desktop JVM runtime is only available on supported desktop platforms.")
    return jvm_runtime_installer.start_install(mode=mode)


@router.post("/api/extensions/desktop-jvm/cancel")
async def desktop_jvm_cancel_api():
    from animelab.services.extensions.aniyomi.jvm_installer import jvm_runtime_installer

    return jvm_runtime_installer.cancel_install()


@router.delete("/api/extensions/desktop-jvm")
async def desktop_jvm_uninstall_api():
    import asyncio
    from animelab.services.extensions.aniyomi.jvm_installer import jvm_runtime_installer

    try:
        return await asyncio.to_thread(jvm_runtime_installer.uninstall)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
