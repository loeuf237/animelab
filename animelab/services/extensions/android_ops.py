"""Android native APK extension discovery, staging cleanup, and installation operations."""
from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
import tempfile
import time
from typing import Optional, Set

from animelab.services.extensions.versions import version_code
from animelab.services.network.http import source_http


def active_staged_hashes(operations=None) -> Set[str]:
    active = {"preparing", "permission_required", "waiting_user", "installing"}
    return {
        op["sha256"]
        for op in (operations or [])
        if isinstance(op, dict) and op.get("state") in active and op.get("sha256")
    }


def staged_apk_storage_summary(apks_dir: Path, active_hashes: Optional[Set[str]] = None) -> tuple[int, int]:
    if not apks_dir.is_dir():
        return (0, 0)
    count = 0
    total = 0
    for apk_path in apks_dir.glob("*.apk"):
        if active_hashes and apk_path.stem in active_hashes:
            continue
        try:
            if apk_path.is_file() and not apk_path.is_symlink():
                total += apk_path.stat().st_size
                count += 1
        except OSError:
            pass
    return (count, total)


def prune_staged_apks(
    service,
    operations=None,
    *,
    min_age_seconds: float = 0.0,
) -> tuple[int, int]:
    from animelab.services.extensions import android as android_extensions

    apks_dir = service._apks_dir()
    if not android_extensions.available() or not apks_dir.is_dir():
        return (0, 0)
    active_hashes = service._active_staged_hashes(operations)
    terminal_hashes = {
        op["sha256"]
        for op in (operations or [])
        if isinstance(op, dict)
        and op.get("state") in ("installed", "uninstalled", "failed", "cancelled")
        and op.get("sha256")
    } - active_hashes
    now = time.time()
    removed = 0
    freed = 0
    for apk_path in list(apks_dir.glob("*.apk")):
        if apk_path.stem in active_hashes:
            continue
        try:
            if apk_path.is_symlink() or not apk_path.is_file():
                continue
            stat = apk_path.stat()
            age = max(0.0, now - stat.st_mtime)
            should_delete = (
                apk_path.stem in terminal_hashes
                if operations is not None and min_age_seconds <= 0.0
                else age >= min_age_seconds
            )
            if should_delete:
                size = stat.st_size
                apk_path.unlink(missing_ok=True)
                removed += 1
                freed += size
        except OSError:
            pass
    return (removed, freed)


def sync_android_extensions(service):
    service._ensure_initialized()
    from animelab.services.extensions import android as android_extensions

    if not android_extensions.available():
        return []
    with service._native_lock:
        packages = android_extensions.discover()
        loaded = {}
        with service._get_conn() as conn:
            conn.execute(
                "INSERT INTO extension_repos(url,name,is_active) VALUES ('android:installed','APK Android installés',0) ON CONFLICT(url) DO NOTHING"
            )
            repo_id = conn.execute("SELECT id FROM extension_repos WHERE url='android:installed'").fetchone()["id"]
            present = {package["pkg"] for package in packages}
            for old in conn.execute("SELECT id,pkg FROM imported_extensions WHERE runtime='android-apk'").fetchall():
                if old["pkg"] not in present:
                    # Keep the user's enable choice; availability comes from PackageManager.
                    conn.execute(
                        "UPDATE imported_extensions SET installed_version=NULL,installed_code=NULL,catalog_state='missing' WHERE id=?",
                        (old["id"],),
                    )
            conn.execute("UPDATE extension_sources SET metadata_json=json_set(metadata_json,'$.installed',0) WHERE runtime='android-apk'")
            for package in packages:
                conn.execute(
                    "INSERT INTO imported_extensions(repo_id,pkg,name,lang,version,installed_version,installed_code,runtime,is_enabled,catalog_state) "
                    "VALUES (?,?,?,'all',?,?,?,'android-apk',?,'local') ON CONFLICT(repo_id,pkg) DO UPDATE SET "
                    "installed_version=excluded.installed_version,installed_code=excluded.installed_code,name=excluded.name,version=excluded.version,runtime='android-apk'",
                    (
                        repo_id,
                        package["pkg"],
                        package["name"],
                        package["version"],
                        package["version"],
                        version_code(package["versionCode"]),
                        int(package.get("trusted", False)),
                    ),
                )
                row = conn.execute(
                    "SELECT * FROM imported_extensions WHERE repo_id=? AND pkg=?",
                    (repo_id, package["pkg"]),
                ).fetchone()
                for descriptor in package.get("sources") or []:
                    source_key = "aniyomi:" + str(descriptor["id"])
                    previous_package = next((p for p in service._native_packages if p["pkg"] == package["pkg"]), None)
                    same_identity = previous_package and all(
                        previous_package.get(k) == package.get(k) for k in ("versionCode", "signer", "lastUpdateTime")
                    )
                    source = service._active_container_sources.get(source_key) if same_identity else None
                    source = source or android_extensions.AndroidAPKSource(package, descriptor, db_path=service.db_path)
                    if source.base_url != (descriptor.get("baseUrl") or ""):
                        source._episodes.clear()
                        source._animes.clear()
                    source.base_url = descriptor.get("baseUrl") or ""
                    source.name = descriptor["name"]
                    source.lang = descriptor.get("lang") or "all"
                    source.supports_latest = bool(descriptor.get("supportsLatest"))
                    source.metadata = descriptor
                    conn.execute(
                        "INSERT INTO extension_sources(source_key,ext_id,upstream_id,pkg,name,lang,base_url,runtime,enabled,metadata_json) "
                        "VALUES (?,?,?,?,?,?,?,'android-apk',1,?) ON CONFLICT(source_key) DO UPDATE SET "
                        "name=excluded.name,lang=excluded.lang,base_url=excluded.base_url,metadata_json=excluded.metadata_json",
                        (
                            source.source_id,
                            row["id"],
                            source.native_id,
                            source.pkg,
                            source.name,
                            source.lang,
                            source.base_url,
                            json.dumps({**descriptor, "installed": True}),
                        ),
                    )
                    state = conn.execute(
                        "SELECT enabled,pkg,hidden,pinned FROM extension_sources WHERE source_key=?",
                        (source.source_id,),
                    ).fetchone()
                    if state["pkg"] != source.pkg:
                        raise ValueError("Collision d’identifiants entre deux extensions APK.")
                    if row["is_enabled"] and state["enabled"]:
                        source._diagnostics_db_path = service.db_path
                        loaded[source.source_id] = source
                    descriptor.update(
                        enabled=bool(state["enabled"]),
                        hidden=bool(state["hidden"]),
                        pinned=bool(state["pinned"]),
                    )
                    descriptor["aliases"] = [
                        alias["alias"]
                        for alias in conn.execute(
                            "SELECT alias FROM extension_source_aliases WHERE source_key=?",
                            (source.source_id,),
                        )
                    ]
                package["enabled"] = bool(row["is_enabled"])
                package["extension_id"] = row["id"]
        service._native_packages = packages
        service._active_container_sources = loaded
        return packages


async def android_operation_states(service):
    from animelab.services.extensions import android as android_extensions

    operations = await android_extensions.operations()
    with service._get_conn() as conn:
        for operation in operations:
            conn.execute(
                "UPDATE extension_operations SET state=?,error=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (operation["state"], operation.get("error"), operation["id"]),
            )
            if operation["state"] == "installed" and operation.get("sha256"):
                conn.execute(
                    "UPDATE extension_artifacts SET authentication='android-package-installer-verified' WHERE sha256=? AND pkg=? AND signer=? AND version_code=?",
                    (
                        operation["sha256"],
                        operation["pkg"],
                        operation.get("signer"),
                        version_code(operation.get("versionCode")),
                    ),
                )
    await asyncio.to_thread(service.prune_staged_apks, operations)
    return operations


async def install_android_extension(service, ext_id):
    from animelab.services.extensions import android as android_extensions

    apks_dir = service._apks_dir()
    with service._get_conn() as conn:
        row = conn.execute("SELECT * FROM imported_extensions WHERE id=?", (ext_id,)).fetchone()
        if not row:
            raise ValueError("Extension introuvable.")
        ext_dict = dict(row)
        offer_row = conn.execute(
            "SELECT metadata_json FROM extension_offers WHERE repo_id=? AND pkg=?",
            (row["repo_id"], row["pkg"]),
        ).fetchone()
        offer_meta = None
        if offer_row and offer_row["metadata_json"]:
            try:
                parsed = json.loads(offer_row["metadata_json"])
                if isinstance(parsed, dict):
                    offer_meta = parsed
            except Exception:
                pass
        if service._is_torrent_extension(ext_dict, offer_meta):
            raise ValueError("Bientôt disponible")
        target = service._available_target(ext_dict)
        repo = conn.execute(
            "SELECT is_active,pending_signing_key FROM extension_repos WHERE id=?",
            (row["repo_id"],),
        ).fetchone()
        if not repo or not repo["is_active"] or repo["pending_signing_key"] or row["catalog_state"] == "retired":
            raise ValueError("Offre inactive ou changement de signataire en attente d’approbation.")

    # Never re-download or start a duplicate install session if an install is already in flight
    # or if this APK package is already installed on Android and awaiting user approval.
    active_ops = await android_extensions.operations()
    active_states = {"preparing", "permission_required", "waiting_user", "installing"}
    existing_op = next(
        (
            op
            for op in (active_ops or [])
            if isinstance(op, dict)
            and op.get("pkg") == target["pkg"]
            and op.get("action") == "install"
            and op.get("state") in active_states
        ),
        None,
    )
    if existing_op is not None:
        return {
            "success": True,
            "operation": existing_op,
            "is_installed": False,
            "pending": True,
            "message": "Une installation de cette extension est déjà en cours dans Android.",
        }

    try:
        packages = await asyncio.to_thread(service.sync_android_extensions)
    except Exception:
        packages = list(service._native_packages or [])
    installed = next((p for p in packages if p["pkg"] == target["pkg"]), None)
    if installed is not None and not installed.get("trusted"):
        raise ValueError(
            "Cette extension est déjà installée et en attente d’approbation dans le panneau Android."
        )

    if not target.get("apk_url"):
        raise ValueError("Aucun APK disponible ; cette extension est déjà installée localement ou retirée du dépôt.")
    async with source_http.async_client(
        timeout=45,
        follow_redirects=True,
        event_hooks={"request": [service._validate_request]},
    ) as client:
        response = await service._get_repo_resource(client, target["apk_url"], max_response_bytes=64 * 1024 * 1024)
        if response.status_code != 200:
            raise ValueError("Téléchargement APK refusé.")
        service._validate_apk(response.content)
    digest = hashlib.sha256(response.content).hexdigest()
    path = apks_dir / (digest + ".apk")
    with tempfile.NamedTemporaryFile(dir=apks_dir, delete=False) as stream:
        scratch = Path(stream.name)
        stream.write(response.content)
    try:
        scratch.replace(path)
    finally:
        scratch.unlink(missing_ok=True)
    inspected = await android_extensions.inspect(path)
    if inspected["pkg"] != target["pkg"] or inspected["sha256"] != digest:
        raise ValueError("Identité APK différente de celle du catalogue.")
    if target.get("available_code") is not None and version_code(inspected["versionCode"]) != target["available_code"]:
        raise ValueError("Code de version APK différent de celui du catalogue.")
    if target.get("declared_signer") and target["declared_signer"] != inspected["signer"]:
        raise ValueError("Signataire APK différent de celui annoncé par le dépôt.")
    operation = await android_extensions.install(path, target["pkg"])
    with service._get_conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO extension_artifacts(sha256,pkg,version_code,signer,path,authentication) VALUES (?,?,?,?,?,?)",
            (
                digest,
                target["pkg"],
                version_code(inspected["versionCode"]),
                inspected["signer"],
                str(path),
                "android-archive-metadata",
            ),
        )
        conn.execute(
            "INSERT INTO extension_operations(id,ext_id,action,state) VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state, updated_at=CURRENT_TIMESTAMP",
            (operation["id"], ext_id, "android-install", operation["state"]),
        )
    message = (
        "Autorisez AnimeLab à installer des APK dans Android, puis revenez ici."
        if operation.get("state") == "permission_required"
        else "Confirmez l’installation dans Android, puis approuvez le paquet installé."
    )
    return {"success": True, "operation": operation, "is_installed": False, "pending": True, "message": message}


async def toggle_android_extension(service, ext_id, enabled):
    with service._get_conn() as conn:
        row = conn.execute("SELECT * FROM imported_extensions WHERE id=?", (ext_id,)).fetchone()
        if not row:
            raise ValueError("Extension introuvable.")
        pkg = row["pkg"]
        offer_row = conn.execute(
            "SELECT metadata_json FROM extension_offers WHERE repo_id=? AND pkg=?",
            (row["repo_id"], pkg),
        ).fetchone()
        offer_meta = None
        if offer_row and offer_row["metadata_json"]:
            try:
                parsed = json.loads(offer_row["metadata_json"])
                if isinstance(parsed, dict):
                    offer_meta = parsed
            except Exception:
                pass
        if enabled and service._is_torrent_extension(dict(row), offer_meta):
            raise ValueError("Bientôt disponible")
    packages = await asyncio.to_thread(service.sync_android_extensions)
    installed = next((p for p in packages if p["pkg"] == pkg), None)
    if enabled and not installed:
        return await service.install_android_extension(ext_id)
    if enabled and not installed.get("trusted"):
        raise ValueError("Approuvez la version et le signataire de l’APK dans le panneau Android.")
    with service._get_conn() as conn:
        conn.execute(
            "UPDATE imported_extensions SET is_enabled=? WHERE pkg=? AND runtime='android-apk'",
            (int(enabled), pkg),
        )
    await asyncio.to_thread(service.sync_android_extensions)
    return {"success": True, "id": ext_id, "pkg": pkg, "is_enabled": enabled, "runtime": "android-apk"}
