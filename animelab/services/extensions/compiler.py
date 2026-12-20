"""APK verification, recipe compilation, and automated empty-recipe repair helpers."""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
from pathlib import Path
import re
import tempfile
from typing import Any, Dict, Optional, Set
import zipfile

import httpx

from animelab.core.config import settings
from animelab.errors import VerificationRequired
from animelab.services.extensions.aniyomi.dex_parser import AniyomiDexParser, SourceRecipe
from animelab.services.network.http import source_http

logger = logging.getLogger("animelab.extensions")


def apk_cache_path(ext_data: Dict[str, Any], *, apks_dir: Path) -> Path:
    identity = f"{ext_data.get('pkg') or ''}:{ext_data.get('version')}:{ext_data.get('apk_url') or ''}"
    return apks_dir / f"{hashlib.sha256(identity.encode()).hexdigest()}.apk"


def validate_apk(apk_bytes: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(apk_bytes)) as archive:
            names = [name for name in archive.namelist() if re.fullmatch(r"classes(?:\d+)?\.dex", name)]
            if not names:
                raise ValueError("L’APK ne contient aucun fichier DEX.")
            for name in names:
                with archive.open(name) as stream:
                    header = stream.read(112)
                if len(header) < 112 or not header.startswith(b"dex\n"):
                    raise ValueError("Fichier DEX invalide dans l’APK.")
    except (zipfile.BadZipFile, OSError, EOFError, RuntimeError) as exc:
        raise ValueError("Le fichier reçu n’est pas un APK valide.") from exc


def is_empty_recipe(recipe_dict: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(recipe_dict, dict) or not recipe_dict:
        return True
    if any(
        recipe_dict.get(k)
        for k in (
            "popular_selector",
            "latest_selector",
            "search_selector",
            "episode_list_selector",
            "multisrc_theme",
        )
    ):
        return False
    runtime = recipe_dict.get("runtime") or {}
    if isinstance(runtime, dict) and any(
        runtime.get(k) for k in ("catalogue", "search", "episodes", "players", "single_video", "api_only_apk")
    ):
        return False
    return True


async def compile_extension_recipe(
    service,
    ext_data: Dict[str, Any],
    force_download: bool = False,
) -> Dict[str, Any]:
    """Télécharge l'APK et extrait la recette de scraping via AniyomiDexParser."""
    apk_url = ext_data.get("apk_url") or ""
    pkg = ext_data.get("pkg") or ""
    base_url = ext_data.get("base_url") or ""
    name = ext_data.get("name") or pkg
    lang = ext_data.get("lang") or "all"

    apk_bytes = b""
    apks_dir = service._apks_dir()
    local_apk = service._apk_cache_path(ext_data)

    if not force_download and local_apk.exists():
        try:
            cached = local_apk.read_bytes()
            service._validate_apk(cached)
            apk_bytes = cached
        except (OSError, ValueError):
            logger.warning("[extensions] Ignoring invalid APK cache for %s", pkg)

    async def _download_apk_bytes(target_url: str) -> bytes:
        logger.info("[extensions] Downloading APK for %s from %s", name, target_url)
        async with source_http.async_client(
            timeout=25.0,
            verify=settings.SSL_VERIFY,
            follow_redirects=True,
            event_hooks={"request": [service._validate_request]},
        ) as client:
            resp = await service._get_repo_resource(client, target_url)
            if resp.status_code != 200:
                raise ValueError(f"Téléchargement de l’APK impossible (HTTP {resp.status_code}).")
            service._validate_apk(resp.content)
            return resp.content

    if not apk_bytes and apk_url:
        try:
            apk_bytes = await _download_apk_bytes(apk_url)
        except VerificationRequired:
            raise
        except Exception as e:
            is_404 = (
                isinstance(e, httpx.HTTPStatusError) and e.response.status_code == 404
            ) or ("HTTP 404" in str(e))
            refreshed = False
            if is_404 and ext_data.get("repo_id") and pkg:
                try:
                    with service._get_conn() as conn:
                        repo_row = conn.execute(
                            "SELECT url FROM extension_repos WHERE id = ? AND is_active = 1;",
                            (ext_data["repo_id"],),
                        ).fetchone()
                    if repo_row and str(repo_row["url"] or "").startswith(("http://", "https://")):
                        await service.import_repository(str(repo_row["url"]))
                        with service._get_conn() as conn:
                            row = conn.execute(
                                """
                                SELECT version, installed_version, available_version,
                                       apk_url, available_apk_url, base_url, available_base_url
                                FROM imported_extensions
                                WHERE repo_id = ? AND pkg = ?;
                                """,
                                (ext_data["repo_id"], pkg),
                            ).fetchone()
                        if row:
                            new_apk_url = row["available_apk_url"] or row["apk_url"] or ""
                            if new_apk_url and new_apk_url != apk_url and new_apk_url.startswith(("http://", "https://")):
                                refreshed = True
                                apk_url = new_apk_url
                                ext_data["apk_url"] = new_apk_url
                                ext_data["version"] = row["available_version"] or row["version"] or ext_data.get("version") or ""
                                ext_data["base_url"] = row["available_base_url"] or row["base_url"] or base_url
                                base_url = ext_data["base_url"]
                                local_apk = service._apk_cache_path(ext_data)
                                if not force_download and local_apk.exists():
                                    try:
                                        cached = local_apk.read_bytes()
                                        service._validate_apk(cached)
                                        apk_bytes = cached
                                    except (OSError, ValueError):
                                        apk_bytes = b""
                                if not apk_bytes:
                                    apk_bytes = await _download_apk_bytes(apk_url)
                except VerificationRequired:
                    raise
                except Exception as refresh_err:
                    logger.warning("[extensions] Failed refreshing 404 APK for %s: %s", name, refresh_err)
            if not apk_bytes:
                if not refreshed:
                    logger.warning("[extensions] Failed downloading APK for %s: %s", name, e)
                if force_download:
                    raise ValueError("Mise à jour annulée : impossible de récupérer un APK valide.") from e

    if force_download and not apk_bytes:
        raise ValueError("Mise à jour annulée : aucune URL d’APK disponible.")

    if apk_bytes:
        recipe = AniyomiDexParser.parse_apk(
            apk_bytes,
            pkg_name=pkg,
            default_base_url=base_url,
            strict=force_download,
        )
        # Publish a complete cache entry only after validation and parsing.
        with tempfile.NamedTemporaryFile(dir=apks_dir, delete=False) as cached:
            scratch = Path(cached.name)
            cached.write(apk_bytes)
        try:
            scratch.replace(local_apk)
        finally:
            scratch.unlink(missing_ok=True)
    else:
        recipe = SourceRecipe(pkg=pkg, base_url=base_url)
        AniyomiDexParser._fill_heuristics(recipe)

    recipe.name = name
    recipe.lang = lang
    return recipe.to_dict()


async def repair_empty_enabled_extension(service, pkg: str) -> bool:
    """Recompile an enabled Desktop extension whose stored recipe_json is empty."""
    from animelab.services.extensions import android as android_extensions

    if android_extensions.available():
        return False
    key = (pkg or "").strip()
    if not key:
        return False
    repaired = False
    with service._get_conn() as conn:
        rows = conn.execute(
            """
            SELECT ie.id, ie.pkg, ie.recipe_json, ie.version
            FROM imported_extensions ie
            JOIN extension_repos er ON er.id = ie.repo_id
            WHERE ie.is_enabled = 1 AND ie.pkg = ? AND er.is_active = 1
              AND COALESCE(ie.catalog_state, 'active') != 'retired'
            ORDER BY ie.id DESC;
            """,
            (key,),
        ).fetchall()
    for row in rows:
        attempt_key = (int(row["id"]), str(row["pkg"]))
        if attempt_key in service._repaired_attempted:
            continue
        try:
            existing = json.loads(row["recipe_json"] or "{}")
        except Exception:
            existing = {}
        if not service._is_empty_recipe(existing):
            continue
        service._repaired_attempted.add(attempt_key)
        try:
            await service.recompile_extension(int(row["id"]))
            with service._get_conn() as conn:
                updated_row = conn.execute(
                    "SELECT recipe_json FROM imported_extensions WHERE id = ?;",
                    (row["id"],),
                ).fetchone()
                updated_recipe = json.loads((updated_row["recipe_json"] if updated_row else None) or "{}")
            if not service._is_empty_recipe(updated_recipe):
                repaired = True
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.debug("[extensions] Auto-repair skipped for %s: %s", key, exc)
    return repaired


async def repair_empty_enabled_extensions(service) -> int:
    """Recompile all enabled Desktop extensions that still have empty recipes."""
    from animelab.services.extensions import android as android_extensions

    if android_extensions.available():
        return 0
    with service._get_conn() as conn:
        rows = conn.execute(
            """
            SELECT ie.id, ie.pkg, ie.recipe_json
            FROM imported_extensions ie
            JOIN extension_repos er ON er.id = ie.repo_id
            WHERE ie.is_enabled = 1 AND er.is_active = 1
              AND COALESCE(ie.catalog_state, 'active') != 'retired'
            ORDER BY ie.id;
            """
        ).fetchall()
    repaired = 0
    seen_pkgs: Set[str] = set()
    for row in rows:
        pkg = str(row["pkg"] or "")
        if not pkg or pkg in seen_pkgs:
            continue
        seen_pkgs.add(pkg)
        try:
            existing = json.loads(row["recipe_json"] or "{}")
        except Exception:
            existing = {}
        if service._is_empty_recipe(existing):
            if await service.repair_empty_enabled_extension(pkg):
                repaired += 1
    return repaired
