from animelab import __version__
from animelab.services.extensions.observability import save_recipe_revision,extension_observability,HEALTH_MESSAGES
from animelab.db.database import init_db, sqlite_connection
from animelab.services.network.http import source_http, VerificationRequired
import asyncio
import threading
from functools import wraps
import json
import hashlib
import io
import logging
import os
import re
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional, Set
from urllib.parse import urlparse, urljoin
lazy import httpx
lazy import zipfile

from animelab.security.policy import is_safe_url
from animelab.core.config import settings
lazy from animelab.services.extensions.aniyomi.dex_parser import AniyomiDexParser, SourceRecipe
lazy from animelab.services.extensions.aniyomi.container import AniyomiContainerSource
lazy from animelab.services.extensions import android_ops as _android_ops, compiler as _compiler
from animelab.services.extensions.versions import newer, version_code
lazy from animelab.services.extensions.catalog import read_catalog, MAX_INDEX_BYTES

logger = logging.getLogger("animelab.extensions")

EXTENSIONS_DIR = Path.home() / ".animan" / "extensions"
APKS_DIR = EXTENSIONS_DIR / "apks"


def serialized_extension(method):
    @wraps(method)
    async def execute(self,ext_id,*args,**kwargs):
        with self._get_conn() as conn:
            row=conn.execute('SELECT pkg FROM imported_extensions WHERE id=?',(ext_id,)).fetchone()
        if not row:
            raise ValueError('Extension introuvable.')
        lock=self._operation_locks.setdefault(row['pkg'],asyncio.Lock())
        async with lock:
            return await method(self,ext_id,*args,**kwargs)
    return execute


class ExtensionService:
    """Service de gestion des dépôts et extensions Aniyomi compatibles."""

    def __init__(self, db_path: Optional[str] = None, *, lazy: bool = False):
        self.db_path = db_path or settings.DATABASE_PATH
        self._active_container_sources: Dict[str, AniyomiContainerSource] = {}
        self._native_packages = []
        self._native_lock = threading.RLock()
        self._operation_locks = {}
        self._init_lock = threading.RLock()
        self._repaired_attempted: Set[tuple[int, str]] = set()
        self._initialized = False
        self._initializing = False
        if not lazy:
            self._ensure_initialized()

    def _ensure_initialized(self):
        if self._initialized:
            return
        with self._init_lock:
            if self._initialized or self._initializing:
                return
            self._initializing = True
            try:
                EXTENSIONS_DIR.mkdir(parents=True, exist_ok=True)
                APKS_DIR.mkdir(parents=True, exist_ok=True)
                self._init_db()
                self._load_enabled_sources()
                self._initialized = True
            finally:
                self._initializing = False

    def _get_conn(self):
        self._ensure_initialized()
        return sqlite_connection(self.db_path)

    def _init_db(self):
        init_db(self.db_path)

    # -------------------------------------------------------------------------
    # Gestion des dépôts
    # -------------------------------------------------------------------------

    async def import_repository(self, repo_url: str) -> Dict[str, Any]:
        """Importe massivement un catalogue d'extensions depuis une URL compatible Aniyomi (index.min.json).
        Les dépôts coexistent ; le catalogue ne modifie jamais une installation.
        RÈGLE : Toutes les sources importées sont désactivées par défaut (is_enabled = 0).
        """
        catalog = await read_catalog(repo_url, self._fetch_catalog_bytes)
        clean_url, data = catalog.url, catalog.entries
        metadata = catalog.metadata
        declared_key = str(metadata.get('signingKeyFingerprint') or '')
        if declared_key and not re.fullmatch(r'[0-9a-fA-F]{64}', declared_key):
            raise ValueError('Empreinte de signature de dépôt invalide.')
        declared_key = declared_key.lower() or None

        # Déduction du nom du dépôt et de la racine des APKs
        parsed_url = urlparse(clean_url)
        path_parts = parsed_url.path.strip("/").split("/")
        repo_name = "Magasin Aniyomi"
        if len(path_parts) >= 2:
            repo_name = f"{path_parts[0]}/{path_parts[1]}"
        elif parsed_url.netloc:
            repo_name = f"Dépôt {parsed_url.netloc}"

        repo_name = str(metadata.get('name') or repo_name)
        # Racine relative pour les APKs
        # Ex: https://example.org/repo/index.min.json -> https://example.org/repo/apk/
        repo_base = clean_url.rsplit("/", 1)[0]
        apk_base_dir = f"{repo_base}/apk"

        # Insertion en base et bascule du magasin actif
        with self._get_conn() as conn:
            cursor = conn.cursor()

            # 1. RÈGLE : Désactive tous les dépôts existants
            # Repository visibility and installed source lifetime are independent.

            # 2. Insère ou réactive le dépôt ciblé
            cursor.execute("""
                INSERT INTO extension_repos (url, name, is_active, created_at)
                VALUES (?, ?, 1, CURRENT_TIMESTAMP)
                ON CONFLICT(url) DO UPDATE SET
                    name = excluded.name,
                    is_active = 1,
                    created_at = CURRENT_TIMESTAMP;
            """, (clean_url, repo_name))

            cursor.execute("SELECT id FROM extension_repos WHERE url = ?;", (clean_url,))
            repo_id = cursor.fetchone()["id"]

            previous_key = cursor.execute('SELECT signing_key FROM extension_repos WHERE id=?', (repo_id,)).fetchone()['signing_key']
            pending = declared_key if previous_key and declared_key and previous_key != declared_key else None
            cursor.execute('UPDATE extension_repos SET signing_key=COALESCE(signing_key,?), pending_signing_key=?, metadata_json=?, checked_at=CURRENT_TIMESTAMP, snapshot_hash=? WHERE id=?',
                           (declared_key, pending, json.dumps({k:v for k,v in metadata.items() if k not in ('extensionList','extensionListUrl')}),
                            hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest(), repo_id))
            cursor.execute('UPDATE extension_offers SET present=0 WHERE repo_id=?', (repo_id,))

            # 3. Importe massivement toutes les extensions (désactivées par défaut)
            imported_count = 0
            seen_packages = set()
            for item in data:
                if not isinstance(item, dict):
                    continue
                pkg = item.get("pkg") or ""
                if not isinstance(pkg, str) or not re.fullmatch(r"[A-Za-z0-9_.]+", pkg) or pkg in seen_packages:
                    continue
                seen_packages.add(pkg)
                name = item.get("name") or pkg
                lang = item.get("lang") or "all"
                version = item.get("version") or str(item.get("code") or "1.0")
                remote_code = version_code(item.get('code'))
                raw_apk = item.get("apk") or ""

                if raw_apk.startswith("http"):
                    apk_url = raw_apk
                elif raw_apk:
                    apk_url = f"{apk_base_dir}/{raw_apk}"
                else:
                    apk_url = ""

                sources = item.get("sources") or []
                base_url = ""
                if sources and isinstance(sources, list) and isinstance(sources[0], dict):
                    base_url = sources[0].get("baseUrl") or ""

                icon_url = ""
                icon_file = item.get("icon")
                if icon_file:
                    icon_url = f"{repo_base}/icon/{icon_file}" if not icon_file.startswith("http") else icon_file

                cursor.execute("""
                    INSERT INTO imported_extensions (
                        repo_id, pkg, name, lang, version, available_version, apk_url, available_apk_url,
                        base_url, available_base_url, icon_url, sources_meta, is_enabled, has_update, available_code
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?)
                    ON CONFLICT(repo_id, pkg) DO UPDATE SET
                        name = excluded.name,
                        lang = excluded.lang,
                        version = CASE WHEN installed_version IS NOT NULL OR recipe_json IS NOT NULL OR is_enabled=1 THEN version ELSE excluded.version END,
                        available_version = excluded.version,
                        apk_url = CASE WHEN installed_version IS NOT NULL OR recipe_json IS NOT NULL OR is_enabled=1 THEN apk_url ELSE excluded.apk_url END,
                        available_apk_url = excluded.apk_url,
                        available_base_url = excluded.base_url,
                        base_url = CASE WHEN installed_version IS NOT NULL OR recipe_json IS NOT NULL OR is_enabled=1 THEN base_url ELSE excluded.base_url END,
                        icon_url = excluded.icon_url,
                        sources_meta = excluded.sources_meta,
                        catalog_state = 'available',
                        available_code = excluded.available_code;
                """, (
                    repo_id, pkg, name, lang, version, version, apk_url, apk_url, base_url, base_url, icon_url, json.dumps(sources), remote_code
                ))
                extension_lib = item.get('extensionLib')
                cursor.execute('UPDATE imported_extensions SET extension_lib=?, declared_signer=? WHERE repo_id=? AND pkg=?',
                               (extension_lib, declared_key, repo_id, pkg))
                cursor.execute("INSERT INTO extension_offers(repo_id,pkg,version_code,version_name,extension_lib,signer,apk_url,metadata_json,present) VALUES (?,?,?,?,?,?,?,?,1) "
                               "ON CONFLICT(repo_id,pkg) DO UPDATE SET version_code=excluded.version_code,version_name=excluded.version_name,extension_lib=excluded.extension_lib,signer=excluded.signer,apk_url=excluded.apk_url,metadata_json=excluded.metadata_json,present=1",
                               (repo_id,pkg,remote_code,version,extension_lib,declared_key,apk_url,json.dumps(item)))
                imported_count += 1

            if data and not seen_packages:
                raise ValueError("Le dépôt ne contient aucune extension valide.")
            if seen_packages:
                placeholders = ",".join("?" for _ in seen_packages)
                cursor.execute(f"UPDATE imported_extensions SET catalog_state='retired', has_update=0 WHERE repo_id=? AND pkg NOT IN ({placeholders})", (repo_id, *seen_packages))
            else:
                cursor.execute("UPDATE imported_extensions SET catalog_state='retired', has_update=0 WHERE repo_id=?", (repo_id,))
            for row in cursor.execute('SELECT * FROM imported_extensions WHERE repo_id=?', (repo_id,)).fetchall():
                update = row['catalog_state'] == 'available' and newer(row['available_version'], row['installed_version'], row['available_code'], row['installed_code'])
                cursor.execute('UPDATE imported_extensions SET has_update=? WHERE id=?', (int(update), row['id']))
            conn.commit()

        # Réinitialise le cache des sources en mémoire pour ne conserver que celles du dépôt actif
        self._load_enabled_sources()

        logger.info("[extensions] %d extensions imported from %s (All disabled by default)", imported_count, repo_name)
        return {
            "success": True,
            "repo_id": repo_id,
            "repo_name": repo_name,
            "repo_url": clean_url,
            "count": imported_count,
            "key_change_pending": bool(pending),
        }

    async def _get_repo_resource(self, client, url: str, **kwargs):
        response = await client.get(url, **kwargs)
        if response.status_code == 403:
            retry_kwargs = dict(kwargs)
            retry_headers = dict(retry_kwargs.get("headers") or {})
            retry_headers["User-Agent"] = f"AnimeLab/{__version__}"
            retry_kwargs["headers"] = retry_headers
            response = await client.get(url, **retry_kwargs)
        return response

    async def _fetch_catalog_bytes(self, url):
        async with source_http.async_client(timeout=15.0, verify=settings.SSL_VERIFY, follow_redirects=True,
                                            event_hooks={'request': [self._validate_request]}) as client:
            response = await self._get_repo_resource(client, url, max_response_bytes=MAX_INDEX_BYTES)
            if response.status_code != 200:
                raise ValueError(f'Catalogue indisponible (HTTP {response.status_code}).')
            if len(response.content) > MAX_INDEX_BYTES:
                raise ValueError('Index trop volumineux.')
            return response.content

    def get_active_repository(self) -> Optional[Dict[str, Any]]:
        """Retourne le dernier magasin d'extensions ajouté (seul actif)."""
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM extension_repos WHERE is_active = 1 ORDER BY id DESC LIMIT 1;")
            row = cursor.fetchone()
            return dict(row) if row else None

    @staticmethod
    def _build_capabilities_summary(entry: Dict[str, Any]) -> Dict[str, Any]:
        """Résume les recettes disponibles (populaires, tags, tris, flux dédiés) d'une extension."""
        recipe_data: Dict[str, Any] = {}
        if entry.get("recipe_json"):
            try:
                recipe_data = json.loads(entry["recipe_json"])
            except Exception:
                recipe_data = {}
        try:
            recipe = SourceRecipe.from_dict(recipe_data) if recipe_data else SourceRecipe(
                pkg=entry.get("pkg") or "",
                name=entry.get("name") or "",
                base_url=entry.get("base_url") or "",
                lang=entry.get("lang") or "all",
            )
            AniyomiDexParser._fill_heuristics(recipe)
            if recipe_data:
                recipe = SourceRecipe.from_dict({
                    **recipe.to_dict(),
                    **{k: v for k, v in recipe_data.items() if v not in ("", None, [])},
                })
        except Exception:
            recipe = SourceRecipe(
                pkg=entry.get("pkg") or "",
                name=entry.get("name") or "",
                base_url=entry.get("base_url") or "",
                lang=entry.get("lang") or "all",
            )
            AniyomiDexParser._fill_heuristics(recipe)
        return {
            "popular": bool(recipe.popular_request_path and recipe.popular_selector),
            "latest": bool(recipe.latest_request_path and recipe.latest_selector),
            "search": bool(recipe.search_request_path and recipe.search_selector),
            "multi_tags": bool(recipe.multi_tags),
            "tags_count": len(recipe.filter_tags or []),
            "orders_count": len(recipe.filter_orders or []),
            "feeds_count": len(recipe.custom_feeds or []),
            "custom_feeds": [
                f.get("label", f.get("id", ""))
                for f in (recipe.custom_feeds or [])
                if isinstance(f, dict) and (f.get("label") or f.get("id"))
            ],
            "multisrc_theme": recipe.multisrc_theme or "",
        }

    @staticmethod
    def _is_torrent_extension(entry: Dict[str, Any], offer_meta: Optional[Dict[str, Any]] = None) -> bool:
        """Detect torrent-based extensions from normalized index metadata or generic name markers."""
        if entry.get("is_torrent") or entry.get("isTorrent"):
            return True
        if isinstance(offer_meta, dict) and (offer_meta.get("is_torrent") or offer_meta.get("isTorrent")):
            return True
        name_low = str(entry.get("name") or "").lower()
        return "(torrent" in name_low or "torrent /" in name_low or "/ torrent)" in name_low

    def get_visible_extensions(self, query: Optional[str] = None, lang: Optional[str] = None, enabled_only: bool = False) -> List[Dict[str, Any]]:
        """Catalogue offers and retained installations, with actual Android state."""
        from animelab.services.extensions import android as android_extensions
        native = android_extensions.available()
        packages = {p['pkg']:p for p in self._native_packages}
        sql = ("SELECT e.*, r.name AS repo_name, r.url AS repo_url, "
               "o.metadata_json AS offer_metadata_json "
               "FROM imported_extensions e "
               "JOIN extension_repos r ON r.id=e.repo_id "
               "LEFT JOIN extension_offers o ON o.repo_id=e.repo_id AND o.pkg=e.pkg "
               "WHERE (r.is_active=1 OR e.installed_version IS NOT NULL OR e.recipe_json IS NOT NULL OR e.is_enabled=1)")
        params: List[Any] = []

        if query:
            sql += " AND (e.name LIKE ? OR e.pkg LIKE ? OR e.base_url LIKE ?)"
            q_like = f"%{query.strip()}%"
            params.extend([q_like, q_like, q_like])

        if lang and lang != "all":
            sql += " AND lang = ?"
            params.append(lang.lower().strip())

        if enabled_only and not native:
            sql += " AND is_enabled = 1"

        sql += " ORDER BY has_update DESC, is_enabled DESC, lang = 'fr' DESC, e.name ASC;"

        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, tuple(params))
            rows = cursor.fetchall()
            entries = [dict(r) for r in rows]
            for entry in entries:
                offer_meta_raw = entry.pop("offer_metadata_json", None)
                offer_meta = None
                nsfw_flag = bool(entry.get("nsfw"))
                if offer_meta_raw:
                    try:
                        parsed_meta = json.loads(offer_meta_raw)
                        if isinstance(parsed_meta, dict):
                            offer_meta = parsed_meta
                            if not nsfw_flag:
                                nsfw_flag = bool(parsed_meta.get("nsfw"))
                    except Exception:
                        pass
                entry["nsfw"] = nsfw_flag
                entry["is_torrent"] = self._is_torrent_extension(entry, offer_meta)
                entry["health"] = extension_observability.health(conn, entry["id"])
                is_installed = bool(entry.get("is_enabled") or entry.get("recipe_json") or entry.get("installed_version"))
                installed_ver = entry.get("installed_version") or (entry.get("version") if is_installed else None)
                if native:
                    actual = packages.get(entry['pkg'])
                    is_installed = actual is not None
                    installed_ver = actual['version'] if actual else None
                    entry['installed_code'] = version_code(actual['versionCode']) if actual else None
                    entry['trusted'] = bool(actual and actual.get('trusted'))
                    entry['awaiting_approval'] = bool(actual and not actual.get('trusted'))
                    entry['is_enabled'] = bool(actual and actual.get('enabled') and actual.get('trusted') and actual.get('state')=='loaded')
                    entry['runtime'] = 'android-apk'
                    entry['native_state'] = actual.get('state') if actual else 'not_installed'
                    entry['signer'] = actual.get('signer') if actual else None
                available_ver = entry.get("available_version") or entry.get("version")
                has_update = entry.get('catalog_state') == 'available' and is_installed and newer(
                    available_ver, installed_ver, entry.get('available_code'), entry.get('installed_code'))
                entry["is_installed"] = is_installed
                entry["installed_version"] = installed_ver
                entry["available_version"] = available_ver
                entry["has_update"] = has_update
                entry["capabilities_summary"] = self._build_capabilities_summary(entry)
            return [entry for entry in entries if not enabled_only or entry['is_enabled']]

    # -------------------------------------------------------------------------
    # Activation, Mise à jour & Compilation de Recette
    # -------------------------------------------------------------------------

    @serialized_extension
    async def toggle_extension(self, ext_id: int, enabled: bool) -> Dict[str, Any]:
        from animelab.services.extensions import android as android_extensions
        if android_extensions.available():
            return await self.toggle_android_extension(ext_id, enabled)
        """Active ou désactive manuellement une extension du magasin actif."""
        with self._get_conn() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM imported_extensions WHERE id = ?;", (ext_id,))
            row = cursor.fetchone()
            if not row:
                raise ValueError("Extension introuvable.")

            ext_data = dict(row)
            offer_row = cursor.execute(
                "SELECT metadata_json FROM extension_offers WHERE repo_id=? AND pkg=?",
                (ext_data["repo_id"], ext_data["pkg"]),
            ).fetchone()
            offer_meta = None
            if offer_row and offer_row["metadata_json"]:
                try:
                    parsed = json.loads(offer_row["metadata_json"])
                    if isinstance(parsed, dict):
                        offer_meta = parsed
                except Exception:
                    pass
            if enabled and self._is_torrent_extension(ext_data, offer_meta):
                raise ValueError("Bientôt disponible")
            if enabled and not ext_data.get('installed_version') and not ext_data.get('recipe_json'):
                repo = cursor.execute('SELECT is_active FROM extension_repos WHERE id=?', (ext_data['repo_id'],)).fetchone()
                if not repo or not repo['is_active'] or ext_data.get('catalog_state') == 'retired':
                    raise ValueError('Cette extension ne dispose pas d’une offre active.')
            pkg = ext_data["pkg"]

            if enabled:
                # Si activée et recette non encore compilée, télécharger l'APK et compiler
                recipe_dict = None
                if ext_data.get("recipe_json"):
                    try:
                        recipe_dict = json.loads(ext_data["recipe_json"])
                    except VerificationRequired:
                        raise
                    except Exception:
                        pass

                installed_ver = ext_data.get("installed_version") or ext_data.get("available_version") or ext_data.get("version")
                avail_ver = ext_data.get("available_version") or ext_data.get("version")
                has_upd = int(newer(avail_ver, installed_ver, ext_data.get('available_code'), ext_data.get('installed_code')))

                if not recipe_dict or self._is_empty_recipe(recipe_dict):
                    compile_target = self._available_target(ext_data)
                    upgrading = bool(ext_data.get('installed_version') and compile_target['version'] != ext_data['installed_version'])
                    recipe_dict = await self._compile_extension_recipe(compile_target, force_download=upgrading)
                    installed_ver = compile_target.get('version') or avail_ver or installed_ver
                    has_upd = 0
                    cursor.execute(
                        """
                        UPDATE imported_extensions
                        SET recipe_json = ?, is_enabled = 1,
                            installed_version = ?, version = ?, apk_url = ?, base_url = ?, installed_code=available_code,
                            available_version = COALESCE(available_version, ?),
                            has_update = ?, updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?;
                        """,
                        (json.dumps(recipe_dict), installed_ver, installed_ver, compile_target['apk_url'],
                         recipe_dict['base_url'], installed_ver, has_upd, ext_id),
                    )
                else:
                    cursor.execute(
                        """
                        UPDATE imported_extensions
                        SET is_enabled = 1,
                            installed_version = COALESCE(installed_version, version),
                            available_version = COALESCE(available_version, version),
                            has_update = ?
                        WHERE id = ?;
                        """,
                        (has_upd, ext_id),
                    )

                recipe = SourceRecipe.from_dict(recipe_dict)
                if not recipe.base_url or not await asyncio.to_thread(is_safe_url, recipe.base_url):
                    raise ValueError("Aucune adresse de source valide : configurez sa recette avant activation.")
                toggle_apk = self._apk_cache_path({**ext_data, 'version': ext_data.get('installed_version') or ext_data.get('version')})
                if not toggle_apk.exists():
                    alt_toggle_apk = self._apk_cache_path(self._available_target(ext_data))
                    toggle_apk = alt_toggle_apk if alt_toggle_apk.exists() else None
                source = AniyomiContainerSource(recipe, apk_path=toggle_apk)
                source._diagnostics_db_path = self.db_path
                source._diagnostics_recipe_revision = save_recipe_revision(conn, ext_id, source.recipe.to_dict(), 'activate')
                self._active_container_sources[pkg] = source
                logger.info("[extensions] Extension enabled: %s (%s)", ext_data["name"], pkg)
            else:
                cursor.execute("UPDATE imported_extensions SET is_enabled = 0 WHERE id = ?;", (ext_id,))
                self._active_container_sources.pop(pkg, None)
                logger.info("[extensions] Extension disabled: %s (%s)", ext_data["name"], pkg)

            conn.commit()

        return {
            "success": True,
            "id": ext_id,
            "pkg": pkg,
            "is_enabled": enabled,
            "name": ext_data["name"],
        }

    def list_repositories(self):
        with self._get_conn() as conn:
            return [dict(row) for row in conn.execute('SELECT * FROM extension_repos ORDER BY id')]

    def set_repository_enabled(self, repo_id, enabled):
        if type(enabled) is not bool:
            raise ValueError('enabled doit être un booléen.')
        with self._get_conn() as conn:
            if not conn.execute('SELECT id FROM extension_repos WHERE id=?', (repo_id,)).fetchone():
                raise ValueError('Dépôt introuvable.')
            conn.execute('UPDATE extension_repos SET is_active=? WHERE id=?', (int(enabled), repo_id))
        # Installed sources remain loaded when a repository stops publishing.
        return {'success': True, 'id': repo_id, 'is_active': enabled}

    def delete_repository(self, repo_id):
        with self._get_conn() as conn:
            row = conn.execute('SELECT id, url FROM extension_repos WHERE id=?', (repo_id,)).fetchone()
            if not row:
                raise ValueError('Dépôt introuvable.')
            if str(row['url'] or '').startswith('android:'):
                raise ValueError('Impossible de supprimer un dépôt système.')
            conn.execute('DELETE FROM extension_offers WHERE repo_id=?', (repo_id,))
            conn.execute('DELETE FROM imported_extensions WHERE repo_id=?', (repo_id,))
            conn.execute('DELETE FROM extension_repos WHERE id=?', (repo_id,))
        return {'success': True, 'id': repo_id}

    def approve_repository_key(self, repo_id, fingerprint):
        if not isinstance(fingerprint,str) or not re.fullmatch(r'[0-9a-f]{64}',fingerprint):
            raise ValueError('Empreinte invalide.')
        with self._get_conn() as conn:
            changed=conn.execute('UPDATE extension_repos SET signing_key=?,pending_signing_key=NULL,last_error=NULL WHERE id=? AND pending_signing_key=?',
                                 (fingerprint,repo_id,fingerprint)).rowcount
            if not changed:
                raise ValueError('La clé à approuver a changé ; actualisez les métadonnées.')
        return {'success':True,'id':repo_id}

    async def refresh_repositories(self):
        results, errors = [], []
        for repo in self.list_repositories():
            if not repo['is_active']:
                continue
            try:
                results.append(await self.import_repository(repo['url']))
                with self._get_conn() as conn:
                    conn.execute("UPDATE extension_repos SET last_error=CASE WHEN pending_signing_key IS NOT NULL THEN 'signing_key_changed' ELSE NULL END, checked_at=CURRENT_TIMESTAMP WHERE id=?", (repo['id'],))
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                code = type(exc).__name__
                errors.append({'id': repo['id'], 'code': code})
                with self._get_conn() as conn:
                    conn.execute('UPDATE extension_repos SET last_error=?, checked_at=CURRENT_TIMESTAMP WHERE id=?', (code, repo['id']))
        return {'success': not errors, 'repositories': results, 'errors': errors}

    async def check_updates(self) -> Dict[str, Any]:
        result = await self.refresh_repositories()
        updates = [entry for entry in self.get_visible_extensions() if entry['has_update']]
        return {**result, 'count': len(updates), 'updates': updates,
                'message': f'{len(updates)} mise(s) à jour disponible(s).'}

    @serialized_extension
    async def update_extension(self, ext_id: int) -> Dict[str, Any]:
        from animelab.services.extensions import android as android_extensions
        if android_extensions.available():
            return await self.install_android_extension(ext_id)
        """Met à jour une extension à la demande de l'utilisateur en téléchargeant le nouvel APK et en recompilant sa recette."""
        with self._get_conn() as conn:
            row = conn.execute("SELECT * FROM imported_extensions WHERE id = ?;", (ext_id,)).fetchone()
            if not row:
                raise ValueError("Extension introuvable.")
            ext_data = dict(row)
            repo = conn.execute('SELECT is_active FROM extension_repos WHERE id=?', (ext_data['repo_id'],)).fetchone()
            if not repo or not repo['is_active'] or ext_data.get('catalog_state') == 'retired':
                raise ValueError('Cette extension ne dispose pas d’une offre active.')

        compile_target = self._available_target(ext_data)
        target_version = compile_target['version']
        target_apk_url = compile_target['apk_url']
        # Updates must never silently install cached older bytes or a heuristic recipe.
        recipe_dict = await self._compile_extension_recipe(compile_target, force_download=True)
        recipe = SourceRecipe.from_dict(recipe_dict)
        if not recipe.base_url or not await asyncio.to_thread(is_safe_url, recipe.base_url):
            raise ValueError('URL de source invalide dans la mise à jour.')

        with self._get_conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if ext_data.get("recipe_json"):
                try:
                    save_recipe_revision(conn, ext_id, json.loads(ext_data["recipe_json"]), "legacy")
                except Exception:
                    pass
            conn.execute(
                """
                UPDATE imported_extensions
                SET version = ?,
                    installed_version = ?,
                    installed_code = available_code,
                    available_version = ?,
                    apk_url = ?,
                    available_apk_url = ?,
                    available_base_url = ?,
                    base_url = COALESCE(NULLIF(?, ''), base_url),
                    recipe_json = ?,
                    has_update = 0,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?;
                """,
                (
                    target_version,
                    target_version,
                    target_version,
                    target_apk_url,
                    target_apk_url,
                    recipe.base_url,
                    recipe.base_url,
                    json.dumps(recipe_dict),
                    ext_id,
                ),
            )
            save_recipe_revision(conn, ext_id, recipe_dict, "update", force=True)
            conn.commit()

        self._load_enabled_sources()
        return {
            "success": True,
            "id": ext_id,
            "pkg": ext_data["pkg"],
            "name": ext_data["name"],
            "version": target_version,
            "installed_version": target_version,
            "available_version": target_version,
            "has_update": False,
            "message": f"{ext_data['name']} mis à jour vers v{target_version}.",
        }

    async def update_all_extensions(self) -> Dict[str, Any]:
        """Met à jour toutes les extensions du dépôt actif disposant d'une nouvelle version."""
        visible = self.get_visible_extensions()
        to_update = [
            ext
            for ext in visible
            if ext.get("has_update") and not ext.get("is_torrent") and not ext.get("awaiting_approval")
        ]
        updated_ids: List[int] = []
        failed = []
        pending = []
        for ext in to_update:
            try:
                result = await self.update_extension(int(ext['id']))
                (pending if result.get('pending') else updated_ids).append(int(ext['id']))
            except asyncio.CancelledError:
                raise
            except Exception as error:
                failed.append({'id':ext['id'],'code':getattr(error,'code','extension_update_failed')})
        return {
            "success": not failed,
            "count": len(updated_ids),
            "updated_ids": updated_ids,
            "pending_ids": pending,
            "failed": failed,
            "message": (
                f"{len(updated_ids)} extension(s) mise(s) à jour."
                if updated_ids
                else (
                    f"{len(pending)} mise(s) à jour envoyée(s) à Android."
                    if pending
                    else "Aucune mise à jour en attente."
                )
            ),
        }

    @serialized_extension
    async def recompile_extension(self, ext_id: int) -> Dict[str, Any]:
        from animelab.services.extensions import android as android_extensions
        if android_extensions.available():
            raise ValueError('Un APK Android est exécuté directement ; aucune recompilation en recette.')
        """Recompile la recette DEX d'une extension depuis son APK (local ou distant)."""
        with self._get_conn() as conn:
            row = conn.execute("SELECT * FROM imported_extensions WHERE id = ?;", (ext_id,)).fetchone()
            if not row:
                raise ValueError("Extension introuvable.")
            ext_data = dict(row)
            repo = conn.execute('SELECT is_active FROM extension_repos WHERE id=?', (ext_data['repo_id'],)).fetchone()
            if not repo or not repo['is_active'] or ext_data.get('catalog_state') == 'retired':
                raise ValueError('Cette extension ne dispose pas d’une offre active.')

        compile_target = self._available_target(ext_data)
        recipe_dict = await self._compile_extension_recipe(compile_target)
        recipe = SourceRecipe.from_dict(recipe_dict)
        refreshed_version = compile_target.get("version") or ext_data.get("version")
        refreshed_apk_url = compile_target.get("apk_url") or ext_data.get("apk_url") or ""
        with self._get_conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if ext_data.get("recipe_json"):
                try:
                    save_recipe_revision(conn, ext_id, json.loads(ext_data["recipe_json"]), "legacy")
                except Exception:
                    pass
            conn.execute(
                """
                UPDATE imported_extensions
                SET recipe_json = ?,
                    base_url = COALESCE(NULLIF(?, ''), base_url),
                    version = COALESCE(?, version),
                    installed_version = COALESCE(?, installed_version, version),
                    available_version = COALESCE(?, available_version),
                    apk_url = COALESCE(NULLIF(?, ''), apk_url),
                    available_apk_url = COALESCE(NULLIF(?, ''), available_apk_url),
                    has_update = 0,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?;
                """,
                (
                    json.dumps(recipe_dict),
                    recipe.base_url,
                    refreshed_version,
                    refreshed_version,
                    refreshed_version,
                    refreshed_apk_url,
                    refreshed_apk_url,
                    ext_id,
                ),
            )
            save_recipe_revision(conn, ext_id, recipe_dict, "recompile", force=True)
            conn.commit()

        self._load_enabled_sources()
        return {
            "success": True,
            "id": ext_id,
            "pkg": ext_data["pkg"],
            "name": ext_data["name"],
            "message": f"Recette recompilée pour {ext_data['name']}.",
        }

    @staticmethod
    def _available_target(ext_data):
        return {
            **ext_data,
            'version': ext_data.get('available_version') or ext_data.get('version'),
            'apk_url': (ext_data['available_apk_url'] if ext_data.get('available_apk_url') is not None else ext_data.get('apk_url')) or '',
            'base_url': ext_data.get('available_base_url') or ext_data.get('base_url') or '',
        }

    @staticmethod
    def _apks_dir() -> Path:
        return APKS_DIR

    @staticmethod
    def _apk_cache_path(ext_data):
        return _compiler.apk_cache_path(ext_data, apks_dir=APKS_DIR)

    @staticmethod
    def _validate_apk(apk_bytes):
        _compiler.validate_apk(apk_bytes)

    @staticmethod
    def _is_empty_recipe(recipe_dict: Optional[Dict[str, Any]]) -> bool:
        return _compiler.is_empty_recipe(recipe_dict)

    async def _compile_extension_recipe(self, ext_data: Dict[str, Any], force_download: bool = False) -> Dict[str, Any]:
        """Télécharge l'APK et extrait la recette de scraping via AniyomiDexParser."""
        return await _compiler.compile_extension_recipe(self, ext_data, force_download=force_download)

    def _load_enabled_sources(self):
        """Load explicit recipe installations; Android uses original APK classes."""
        from animelab.services.extensions import android as android_extensions
        if android_extensions.available():
            self._active_container_sources = {key: source for key, source in self._active_container_sources.items()
                                               if getattr(source, 'runtime', '') == 'android-apk'}
            return
        loaded = {}
        failures = []
        with self._get_conn() as conn:
            conn.execute('BEGIN IMMEDIATE')
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM imported_extensions WHERE is_enabled = 1 ORDER BY id;")
            rows = cursor.fetchall()
            for r in rows:
                ext = dict(r)
                if not ext.get("recipe_json"):
                    recipe = SourceRecipe(pkg=ext["pkg"], name=ext["name"], base_url=ext["base_url"] or "", lang=ext["lang"])
                    AniyomiDexParser._fill_heuristics(recipe)
                    cached_apk = self._apk_cache_path({**ext, 'version': ext.get('installed_version') or ext.get('version')})
                    if cached_apk.exists():
                        try:
                            apk_bytes = cached_apk.read_bytes()
                            self._validate_apk(apk_bytes)
                            recipe = AniyomiDexParser.parse_apk(apk_bytes, pkg_name=ext['pkg'], default_base_url=ext['base_url'] or '')
                            recipe.name, recipe.lang = ext['name'], ext['lang']
                        except (OSError, ValueError):
                            logger.warning('[extensions] Ignoring invalid APK cache for %s', ext['pkg'])
                    if recipe.base_url:
                        loaded[ext["pkg"]] = AniyomiContainerSource(recipe, apk_path=cached_apk if cached_apk.exists() else None)
                        effective=loaded[ext['pkg']].recipe.to_dict()
                        conn.execute('UPDATE imported_extensions SET recipe_json=? WHERE id=?',(json.dumps(effective),ext['id']))
                        loaded[ext['pkg']]._diagnostics_recipe_revision=save_recipe_revision(conn,ext['id'],effective,'load')
                        conn.execute("DELETE FROM extension_health WHERE ext_id=? AND operation='load'",(ext['id'],))
                if ext.get("recipe_json"):
                    try:
                        recipe_data = json.loads(ext["recipe_json"])
                        if self._is_empty_recipe(recipe_data):
                            for candidate in (
                                self._apk_cache_path({**ext, 'version': ext.get('installed_version') or ext.get('version')}),
                                self._apk_cache_path(self._available_target(ext)),
                            ):
                                if candidate.exists():
                                    try:
                                        apk_bytes = candidate.read_bytes()
                                        self._validate_apk(apk_bytes)
                                        reparsed = AniyomiDexParser.parse_apk(apk_bytes, pkg_name=ext['pkg'], default_base_url=ext['base_url'] or '')
                                        reparsed.name, reparsed.lang = ext['name'], ext['lang']
                                        reparsed_dict = reparsed.to_dict()
                                        if not self._is_empty_recipe(reparsed_dict):
                                            recipe_data = reparsed_dict
                                            break
                                    except (OSError, ValueError):
                                        pass
                        recipe = SourceRecipe.from_dict(recipe_data)
                        from animelab.services.extensions.recipes.plans import repair_legacy_recipe
                        if repair_legacy_recipe(recipe):
                            save_recipe_revision(conn, ext['id'], recipe_data, 'before_identity_repair')
                            recipe_data = recipe.to_dict()
                            conn.execute('UPDATE imported_extensions SET base_url=? WHERE id=?', (recipe.base_url, ext['id']))
                        AniyomiDexParser._fill_heuristics(recipe)
                        # Keep user-defined paths/selectors; fill only missing values.
                        recipe = SourceRecipe.from_dict({**recipe.to_dict(), **{key: value for key, value in recipe_data.items() if value not in ("", None, [])}})
                        updated_dict = recipe.to_dict()
                        if updated_dict != recipe_data:
                            save_recipe_revision(conn,ext['id'],recipe_data,'legacy')
                            cursor.execute("UPDATE imported_extensions SET recipe_json = ? WHERE id = ?;", (json.dumps(updated_dict), ext["id"]))
                        cached_apk_path = self._apk_cache_path({**ext, 'version': ext.get('installed_version') or ext.get('version')})
                        if not cached_apk_path.exists():
                            alt_apk_path = self._apk_cache_path(self._available_target(ext))
                            cached_apk_path = alt_apk_path if alt_apk_path.exists() else None
                        loaded[ext["pkg"]] = AniyomiContainerSource(recipe, apk_path=cached_apk_path)
                        effective=loaded[ext['pkg']].recipe.to_dict()
                        cursor.execute('UPDATE imported_extensions SET recipe_json=? WHERE id=?',(json.dumps(effective),ext['id']))
                        loaded[ext['pkg']]._diagnostics_recipe_revision=save_recipe_revision(conn,ext['id'],effective,'load')
                        conn.execute("DELETE FROM extension_health WHERE ext_id=? AND operation='load'",(ext['id'],))
                    except Exception as e:
                        failures.append((ext, e))
                        logger.warning("[extensions] Error loading source %s: %s", ext["name"], type(e).__name__)

        for ext,error in failures:
            extension_observability.record(ext['pkg'],'load',error=error,db_path=self.db_path)
        for source in loaded.values(): source._diagnostics_db_path = self.db_path
        self._active_container_sources = loaded
        logger.info("[extensions] %d Aniyomi source(s) enabled in memory", len(self._active_container_sources))

    async def repair_empty_enabled_extension(self, pkg: str) -> bool:
        """Recompile an enabled Desktop extension whose stored recipe_json is empty."""
        return await _compiler.repair_empty_enabled_extension(self, pkg)

    async def repair_empty_enabled_extensions(self) -> int:
        """Recompile all enabled Desktop extensions that still have empty recipes."""
        return await _compiler.repair_empty_enabled_extensions(self)

    # -------------------------------------------------------------------------
    # Accesseurs pour le coeur d'Animan
    # -------------------------------------------------------------------------

    @staticmethod
    async def _validate_request(request):
        if not await asyncio.to_thread(is_safe_url, str(request.url)):
            raise ValueError("URL du dépôt ou de l’APK non autorisée.")

    async def configure_extension(self, ext_id: int, data: Dict[str, Any], *, revision_reason='configure', force_revision=False):
        from animelab.services.extensions import android as android_extensions
        if android_extensions.available():
            raise ValueError('Les APK Android utilisent leurs préférences natives, sans transformation en recette.')
        unknown = set(data) - set(SourceRecipe.__dataclass_fields__)
        if unknown:
            raise ValueError("Champs de recette inconnus : " + ", ".join(sorted(unknown)))
        with self._get_conn() as conn:
            row = conn.execute("SELECT * FROM imported_extensions WHERE id = ?", (ext_id,)).fetchone()
            if not row:
                raise ValueError("Extension introuvable dans le dépôt actif.")
            existing = json.loads(row["recipe_json"] or "{}")
            previous = dict(existing)
            existing.update(data)
            existing.update(pkg=row["pkg"], name=row["name"], lang=row["lang"])
            recipe = SourceRecipe.from_dict(existing)
            if not isinstance(recipe.base_url, str) or not await asyncio.to_thread(is_safe_url, recipe.base_url):
                raise ValueError("URL de source invalide.")
            from bs4 import BeautifulSoup
            for key, value in recipe.to_dict().items():
                if key.endswith("selector"):
                    if not isinstance(value, str):
                        raise ValueError("Les sélecteurs doivent être du texte.")
                    if value:
                        if value.startswith("api:") and key in ('popular_selector', 'latest_selector', 'search_selector', 'episode_list_selector'):
                            continue
                        try:
                            BeautifulSoup("", "html.parser").select(value)
                        except VerificationRequired:
                            raise
                        except Exception as exc:
                            raise ValueError(f"Sélecteur invalide : {key}") from exc
            try:
                re.compile(recipe.video_iframe_regex)
            except (TypeError, re.error) as exc:
                raise ValueError("Expression de lecteur invalide.") from exc
            conn.execute('BEGIN IMMEDIATE')
            if previous: save_recipe_revision(conn,ext_id,previous,'legacy')
            conn.execute("UPDATE imported_extensions SET recipe_json = ?, base_url = ? WHERE id = ?",
                         (json.dumps(recipe.to_dict()), recipe.base_url, ext_id))
            save_recipe_revision(conn,ext_id,recipe.to_dict(),revision_reason,force=force_revision)
        self._load_enabled_sources()
        return {"success": True, "id": ext_id}

    async def diagnose_extension(self, ext_id: int):
        ext = next((ext for ext in self.get_visible_extensions() if ext["id"] == ext_id), None)
        if not ext:
            raise ValueError("Extension introuvable dans le dépôt actif.")
        from animelab.services.extensions import android as android_extensions
        if android_extensions.available():
            sources=[source for source in self.get_enabled_container_sources() if source.pkg==ext['pkg']]
            if not sources:
                return {'success':False,'count':0,'status':ext.get('native_state','unavailable'),'message':'APK non chargé ; consultez sa version, son signataire et son approbation.'}
            source=sources[0]
            result=await source.catalogue('latest' if source.supports_latest else 'popular')
            return {'success':True,'count':len(result['results']),'status':'healthy','runtime':'android-apk','message':'Appel réel de la source APK terminé.'}
        recipe = SourceRecipe.from_dict(json.loads(ext["recipe_json"])) if ext.get("recipe_json") else SourceRecipe(
            pkg=ext["pkg"], name=ext["name"], base_url=ext["base_url"] or "", lang=ext["lang"])
        stored = recipe.to_dict()
        AniyomiDexParser._fill_heuristics(recipe)
        if ext.get("recipe_json"):
            recipe = SourceRecipe.from_dict({**recipe.to_dict(), **{k: v for k, v in stored.items() if v not in ("", None, [])}})
        diag_apk = self._apk_cache_path({**ext, 'version': ext.get('installed_version') or ext.get('version')})
        if not diag_apk.exists():
            alt_diag_apk = self._apk_cache_path(self._available_target(ext))
            diag_apk = alt_diag_apk if alt_diag_apk.exists() else None
        source = AniyomiContainerSource(recipe, apk_path=diag_apk)
        from animelab.services.sources.registry import source_registry
        from animelab.services.extensions.observability import classify
        source._diagnostics_db_path=self.db_path
        source._diagnostics_recipe_revision=ext['recipe_revision']
        provider=source_registry.describe(ext['pkg'],source)
        try:
            results = await asyncio.wait_for(provider.get_latest_releases(), timeout=20)
        except VerificationRequired:
            raise
        except Exception as exc:
            status,code=classify(exc)
            from animelab.errors import APIProblem
            if isinstance(exc,(TimeoutError,APIProblem)):
                extension_observability.record(ext['pkg'],'latest',error=exc,db_path=self.db_path,base_url=source.base_url,recipe_revision=ext['recipe_revision'])
            return {'success':False,'count':0,'status':status,'code':code,'message':HEALTH_MESSAGES[status]}
        return {'success':bool(results),'count':len(results),'status':'healthy' if results else 'empty',
                'message':HEALTH_MESSAGES['healthy' if results else 'empty']}

    def recipe_history(self,ext_id):
        if not any(ext['id']==ext_id for ext in self.get_visible_extensions()):
            raise ValueError('Extension introuvable dans le dépôt actif.')
        with self._get_conn() as conn:
            return {'revisions':extension_observability.history(conn,ext_id)}

    async def restore_recipe(self,ext_id,revision):
        self.recipe_history(ext_id)
        with self._get_conn() as conn:
            row=conn.execute('SELECT recipe_json FROM extension_recipe_versions WHERE ext_id=? AND revision=?',(ext_id,revision)).fetchone()
        if not row: raise ValueError('Révision de recette introuvable.')
        # Restore creates a new revision; the historical snapshot is immutable.
        return await self.configure_extension(ext_id,json.loads(row['recipe_json']),revision_reason='restore',force_revision=True)

    def sync_android_extensions(self):
        return _android_ops.sync_android_extensions(self)

    def set_source_state(self, source_key, values):
        if not values or set(values)-{'enabled','hidden','pinned'} or any(not isinstance(v,bool) for v in values.values()):
            raise ValueError('Réglages de source invalides.')
        with self._get_conn() as conn:
            if not conn.execute('SELECT 1 FROM extension_sources WHERE source_key=?',(source_key,)).fetchone():
                raise ValueError('Source inconnue.')
            for key,value in values.items():
                conn.execute(f'UPDATE extension_sources SET {key}=? WHERE source_key=?',(int(value),source_key))
        self.sync_android_extensions()
        return {'success':True}

    def retained_source_descriptors(self):
        with self._get_conn() as conn:
            return [dict(row) for row in conn.execute('SELECT * FROM extension_sources')]

    def set_source_alias(self, alias, source_key):
        self._ensure_initialized()
        self._ensure_android_synced()
        if not isinstance(alias,str) or not re.fullmatch(r'[a-z0-9_]+(?:\.[a-z0-9_]+)+',alias) or len(alias)>255:
            raise ValueError('Ancien identifiant de package invalide.')
        target=self._active_container_sources.get(source_key)
        if target is None or getattr(target,'runtime','')!='android-apk':
            raise ValueError('Choisissez une source APK chargée.')
        with self._get_conn() as conn:
            if not conn.execute('SELECT 1 FROM imported_extensions WHERE pkg=?',(alias,)).fetchone():
                raise ValueError('Aucune ancienne référence connue pour ce package.')
            conn.execute('INSERT INTO extension_source_aliases(alias,source_key) VALUES (?,?) ON CONFLICT(alias) DO UPDATE SET source_key=excluded.source_key',(alias,source_key))
        self.sync_android_extensions()
        return {'success':True,'alias':alias,'source_key':source_key,'libraryRowsDeleted':0}

    @staticmethod
    def _active_staged_hashes(operations=None) -> Set[str]:
        return _android_ops.active_staged_hashes(operations)

    def staged_apk_storage_summary(self, active_hashes: Optional[Set[str]] = None) -> tuple[int, int]:
        return _android_ops.staged_apk_storage_summary(self._apks_dir(), active_hashes)

    def prune_staged_apks(self, operations=None, *, min_age_seconds: float = 0.0) -> tuple[int, int]:
        return _android_ops.prune_staged_apks(self, operations, min_age_seconds=min_age_seconds)

    async def android_operation_states(self):
        return await _android_ops.android_operation_states(self)

    async def install_android_extension(self, ext_id):
        return await _android_ops.install_android_extension(self, ext_id)

    async def toggle_android_extension(self, ext_id, enabled):
        return await _android_ops.toggle_android_extension(self, ext_id, enabled)

    def _ensure_android_synced(self) -> None:
        from animelab.services.extensions import android as android_extensions

        if android_extensions.available() and not getattr(self, "_native_packages", None):
            try:
                self.sync_android_extensions()
            except Exception:
                pass

    def get_enabled_container_sources(self) -> List[AniyomiContainerSource]:
        """Retourne la liste des conteneurs de sources actuellement activés."""
        self._ensure_initialized()
        self._ensure_android_synced()
        return list(self._active_container_sources.values())

    def get_container_source_by_id(self, source_id: str) -> Optional[AniyomiContainerSource]:
        """Recherche une source active par identifiant ou nom de package."""
        if not source_id:
            return None
        self._ensure_initialized()
        self._ensure_android_synced()
        sid = source_id.lower().strip()
        if sid in self._active_container_sources:
            return self._active_container_sources[sid]
        with self._get_conn() as conn:
            alias=conn.execute('SELECT source_key FROM extension_source_aliases WHERE alias=?',(sid,)).fetchone()
        if alias:
            return self._active_container_sources.get(alias['source_key'])
        matches = [src for src in self._active_container_sources.values()
                   if src.name.lower() == sid or src.pkg.lower() == sid]
        return matches[0] if len(matches) == 1 else None

    def get_allowed_domains(self) -> Set[str]:
        """Retourne les domaines des sources activées pour la whitelist SSRF."""
        self._ensure_initialized()
        self._ensure_android_synced()
        domains = set()
        for src in self._active_container_sources.values():
            if src.base_url:
                try:
                    host = urlparse(src.base_url).hostname
                    if host:
                        domains.add(host.lower())
                except Exception:
                    pass
        return domains


extension_service = ExtensionService(lazy=True)
