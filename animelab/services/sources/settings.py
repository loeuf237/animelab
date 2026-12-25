from animelab.db.database import init_db, sqlite_connection
import json
import logging
from typing import Dict, Any, Optional, List
from animelab.core.config import is_core_edition, settings

logger = logging.getLogger("animelab.source_settings")


class SourceSettingsService:
    """Service de gestion de la persistance des configurations spécifiques par source."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or settings.DATABASE_PATH
        self._init_db()

    def _get_conn(self):
        return sqlite_connection(self.db_path)

    def _init_db(self):
        init_db(self.db_path)

    def _get_default_settings(self, source_id: str) -> Dict[str, Any]:
        """Retourne les paramètres par défaut pour une source donnée."""
        return {}

    def get_source_settings(self, source_id: str) -> Dict[str, Any]:
        """Retourne les paramètres enregistrés pour une source spécifique."""
        sid = (source_id or "").strip().lower()
        if not sid:
            return {}

        try:
            with self._get_conn() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT settings_json FROM source_settings WHERE LOWER(source_id) = ?;", (sid,))
                row = cursor.fetchone()
                if row and row["settings_json"]:
                    return json.loads(row["settings_json"])
        except Exception as e:
            logger.debug("[source_settings] Erreur lecture settings pour %s: %s", sid, e)

        return self._get_default_settings(sid)

    def save_source_settings(self, source_id: str, new_settings: Dict[str, Any]) -> Dict[str, Any]:
        """Enregistre ou met à jour les paramètres d'une source."""
        sid = (source_id or "").strip().lower()
        if not sid:
            raise ValueError("L'identifiant de la source ne peut pas être vide.")

        current = self.get_source_settings(sid)
        current.update(new_settings)

        try:
            with self._get_conn() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO source_settings (source_id, settings_json, updated_at)
                    VALUES (?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(source_id) DO UPDATE SET
                        settings_json = excluded.settings_json,
                        updated_at = CURRENT_TIMESTAMP;
                """, (sid, json.dumps(current)))
                conn.commit()
            logger.info("[source_settings] Paramètres enregistrés pour source '%s': %s", sid, current)
        except Exception as e:
            logger.error("[source_settings] Erreur enregistrement settings pour %s: %s", sid, e)
            raise

        return current

    def get_source_capabilities(self, source_id: str) -> Dict[str, Any]:
        """Retourne les options (langues/voix, lecteurs, qualités) déclarées dynamiquement par la source."""
        sid = (source_id or "").strip().lower()
        if not sid:
            return {
                "supportedVoices": [],
                "supportedServers": [],
                "supportedQualities": [],
                "supportsCustomBaseUrl": False,
            }

        # Extensions APK Android / Anikku fournissent leurs propres préférences natives
        if sid.startswith("aniyomi:") or sid.startswith("eu.kanade.tachiyomi."):
            return {
                "supportedVoices": [],
                "supportedServers": [],
                "supportedQualities": [],
                "supportsCustomBaseUrl": False,
            }

        # 1. Métadonnées issues du manifest du plugin natif (bundled / installed / local)
        try:
            from animelab.services.sources.plugins import native_plugin_manager

            catalog = native_plugin_manager.list_plugins()
            rec = next((p for p in catalog.get("plugins", []) if str(p.get("id", "")).lower() == sid), None)
            if rec:
                voices = [str(v) for v in (rec.get("supportedVoices") or []) if v]
                servers = [str(s) for s in (rec.get("supportedServers") or []) if s]
                qualities = [str(q) for q in (rec.get("supportedQualities") or []) if q]
                custom_url = bool(rec.get("supportsCustomBaseUrl")) or bool(rec.get("baseUrl"))
                if voices or servers or qualities or "supportsCustomBaseUrl" in rec:
                    return {
                        "supportedVoices": voices,
                        "supportedServers": servers,
                        "supportedQualities": qualities,
                        "supportsCustomBaseUrl": bool(rec.get("supportsCustomBaseUrl", custom_url)),
                    }
        except Exception:
            pass

        # 2. Métadonnées déclarées dynamiquement par le provider enregistré
        try:
            from animelab.services.sources.registry import source_registry

            provider = source_registry.get(source_id)
            service = getattr(provider, "service", None) if provider else None
            voices = list(
                getattr(provider, "supported_voices", None)
                or getattr(service, "supported_voices", None)
                or getattr(provider, "supported_languages", None)
                or getattr(service, "supported_languages", None)
                or []
            )
            servers = list(
                getattr(provider, "supported_servers", None)
                or getattr(service, "supported_servers", None)
                or []
            )
            qualities = list(
                getattr(provider, "supported_qualities", None)
                or getattr(service, "supported_qualities", None)
                or []
            )
            supports_custom = getattr(service, "supports_custom_base_url", None)
            if supports_custom is None:
                supports_custom = bool(
                    getattr(provider, "base_url", None) or getattr(service, "base_url", None)
                )
            return {
                "supportedVoices": [str(v) for v in voices if v],
                "supportedServers": [str(s) for s in servers if s],
                "supportedQualities": [str(q) for q in qualities if q],
                "supportsCustomBaseUrl": bool(supports_custom),
            }
        except Exception:
            return {
                "supportedVoices": [],
                "supportedServers": [],
                "supportedQualities": [],
                "supportsCustomBaseUrl": False,
            }

    def get_all_sources_with_settings(self) -> List[Dict[str, Any]]:
        """Retourne l'ensemble des sources disponibles (plugins natifs actifs et extensions importées)."""
        sources_list: List[Dict[str, Any]] = []

        all_settings: Dict[str, Dict[str, Any]] = {}
        try:
            with self._get_conn() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT source_id, settings_json FROM source_settings;")
                for row in cursor.fetchall():
                    if row["settings_json"]:
                        try:
                            all_settings[row["source_id"].lower()] = json.loads(row["settings_json"])
                        except Exception:
                            pass
        except Exception as e:
            logger.debug("[source_settings] Impossible de charger les paramètres de sources: %s", e)

        # 1. Sources plugins natifs chargés dynamiquement (aucune source codée en dur dans le cœur)
        if not is_core_edition():
            try:
                from animelab.services.sources.plugins import native_plugin_manager

                for rec in native_plugin_manager.list_plugins().get("plugins", []):
                    if rec.get("kind") != "source" or rec.get("origin") == "remote":
                        continue
                    sid = str(rec["id"]).lower()
                    sources_list.append({
                        "id": sid,
                        "name": rec.get("name") or sid,
                        "type": "native",
                        "lang": rec.get("lang") or "all",
                        "icon": rec.get("iconUrl") or "",
                        "baseUrl": rec.get("baseUrl") or "",
                        "badge": str(rec.get("lang") or "").upper(),
                        "description": rec.get("description") or "",
                        "has_custom_settings": True,
                        "settings": all_settings.get(sid, self._get_default_settings(sid)),
                    })
            except Exception as e:
                logger.debug("[source_settings] Impossible de lister les plugins natifs: %s", e)

        # 2. Extensions Aniyomi importées
        try:
            with self._get_conn() as conn:
                from animelab.services.extensions import android as android_extensions
                if android_extensions.available():
                    for saved in conn.execute('SELECT s.*,e.is_enabled FROM extension_sources s JOIN imported_extensions e ON e.id=s.ext_id ORDER BY s.name'):
                        sid = saved['source_key']
                        sources_list.append({
                            'id': sid,
                            'pkg': saved['pkg'],
                            'name': saved['name'],
                            'type': 'imported',
                            'lang': saved['lang'],
                            'icon': '',
                            'baseUrl': saved['base_url'],
                            'badge': 'APK Android',
                            'isEnabled': bool(saved['is_enabled'] and saved['enabled'] and json.loads(saved['metadata_json']).get('installed')),
                            'has_custom_settings': False,
                            'settings': all_settings.get(sid, {}),
                            'preferencesLocation': 'extensions',
                        })
                    return sources_list
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT id, pkg, name, lang, version, apk_url, base_url, icon_url, is_enabled
                    FROM imported_extensions
                    ORDER BY is_enabled DESC, name ASC;
                """)
                rows = cursor.fetchall()
                for r in rows:
                    ext = dict(r)
                    ext_id = ext["pkg"]
                    sid_lower = ext_id.lower()
                    sources_list.append({
                        "id": ext_id,
                        "name": ext["name"],
                        "type": "imported",
                        "lang": ext["lang"],
                        "version": ext["version"],
                        "icon": ext["icon_url"] or "",
                        "baseUrl": ext["base_url"] or "",
                        "badge": f"Extension ({ext['lang'].upper()})",
                        "isEnabled": bool(ext["is_enabled"]),
                        "description": f"Extension importée ({ext['pkg']}).",
                        "has_custom_settings": False,
                        "settings": all_settings.get(sid_lower, self._get_default_settings(sid_lower)),
                    })
        except Exception as e:
            logger.debug("[source_settings] Impossible de lister les extensions importées: %s", e)

        return sources_list


source_settings_service = SourceSettingsService()
