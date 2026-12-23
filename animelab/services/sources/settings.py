from animelab.db.database import init_db, sqlite_connection
import json
import logging
from typing import Dict, Any, Optional, List
from animelab.core.config import settings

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
        sid = (source_id or "").strip().lower()
        if sid in ["voir-anime", "voiranime"]:
            return {
                "quality_strategy": "highest",  # "highest" ou "lowest"
                "default_server": "auto",
            }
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
        """Retourne les options (langues/voix, lecteurs, qualités) réellement supportées par la source."""
        sid = (source_id or "").strip().lower()
        native_caps: Dict[str, Dict[str, Any]] = {
            "voir-anime": {
                "supportedVoices": ["VOSTFR", "VF"],
                "supportedServers": ["myTV", "VOE", "Streamtape", "FHD1", "MOON"],
                "supportedQualities": ["1080p", "720p", "480p", "360p"],
                "supportsCustomBaseUrl": True,
            },
            "french-manga": {
                "supportedVoices": ["VOSTFR", "VF"],
                "supportedServers": ["Vidzy", "VOE", "Lulustream", "VidMoly"],
                "supportedQualities": ["1080p", "720p", "480p"],
                "supportsCustomBaseUrl": True,
            },
            "french-stream": {
                "supportedVoices": ["VOSTFR", "VF"],
                "supportedServers": ["VidMoly", "VOE", "Lulustream", "Sibnet"],
                "supportedQualities": ["1080p", "720p", "480p"],
                "supportsCustomBaseUrl": True,
            },
            "animepahe": {
                "supportedVoices": ["SUB", "ENG"],
                "supportedServers": ["Kwik"],
                "supportedQualities": ["1080p", "720p", "360p"],
                "supportsCustomBaseUrl": True,
            },
        }
        if sid in native_caps:
            return native_caps[sid]

        # Extensions APK Android / Anikku fournissent leurs propres préférences natives
        if sid.startswith("aniyomi:") or sid.startswith("eu.kanade.tachiyomi."):
            return {
                "supportedVoices": [],
                "supportedServers": [],
                "supportedQualities": [],
                "supportsCustomBaseUrl": False,
            }

        # Sources plugins dynamiques : lire directement les métadonnées déclarées par le provider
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
            return {
                "supportedVoices": [str(v) for v in voices if v],
                "supportedServers": [str(s) for s in servers if s],
                "supportedQualities": [str(q) for q in qualities if q],
                "supportsCustomBaseUrl": bool(
                    getattr(provider, "base_url", None) or getattr(service, "base_url", None)
                ),
            }
        except Exception:
            return {
                "supportedVoices": [],
                "supportedServers": [],
                "supportedQualities": [],
                "supportsCustomBaseUrl": False,
            }

    def get_all_sources_with_settings(self) -> List[Dict[str, Any]]:
        """Retourne l'ensemble des sources disponibles (natives et extensions importées)
        avec leurs métadonnées et paramètres actuels.
        """
        sources_list: List[Dict[str, Any]] = []

        # 1. Sources natives d'Animan
        native_sources = [
            {
                "id": "voir-anime",
                "name": "VoirAnime",
                "type": "native",
                "lang": "fr",
                "icon": f"{settings.VOIR_ANIME_URL.rstrip('/')}/favicon.ico",
                "badge": "Français (VF / VOSTFR)",
                "description": "Source francophone avec multiples lecteurs (myTV, VOE, Streamtape, FHD1, MOON).",
                "has_custom_settings": True,
            },
            {
                "id": "animepahe",
                "name": "AnimePahe",
                "type": "native",
                "lang": "en",
                "icon": "https://animepahe.ru/favicon.ico",
                "badge": "Multilingue (Kwik)",
                "description": "Plateforme ultra-rapide avec flux encodés légers Kwik.",
                "has_custom_settings": False,
            },
            {
                "id": "french-manga",
                "name": "French-Manga",
                "type": "native",
                "lang": "fr",
                "icon": "https://french-manga.net/favicon.ico",
                "badge": "Français (VF / VOSTFR)",
                "description": "Catalogue anime historique Vidzy et lecteurs directs.",
                "has_custom_settings": False,
            },
            {
                "id": "french-stream",
                "name": "French-Stream",
                "type": "native",
                "lang": "fr",
                "icon": f"{settings.FRENCH_STREAM_URL.rstrip('/')}/favicon.ico",
                "badge": "Français (VF / VOSTFR)",
                "description": "Films, séries et animés en streaming (VF / VOSTFR) via le miroir officiel.",
                "has_custom_settings": False,
            },
        ]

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

        for s in native_sources:
            sid = s["id"].lower()
            s["settings"] = all_settings.get(sid, self._get_default_settings(sid))
            sources_list.append(s)

        # 2. Extensions Aniyomi importées
        try:
            with self._get_conn() as conn:
                from animelab.services.extensions import android as android_extensions
                if android_extensions.available():
                    for saved in conn.execute('SELECT s.*,e.is_enabled FROM extension_sources s JOIN imported_extensions e ON e.id=s.ext_id ORDER BY s.name'):
                        sid=saved['source_key']
                        sources_list.append({'id':sid,'pkg':saved['pkg'],'name':saved['name'],'type':'imported','lang':saved['lang'],
                                             'icon':'','baseUrl':saved['base_url'],'badge':'APK Android',
                                             'isEnabled':bool(saved['is_enabled'] and saved['enabled'] and json.loads(saved['metadata_json']).get('installed')),
                                             'has_custom_settings':False,'settings':all_settings.get(sid,{}),
                                             'preferencesLocation':'extensions'})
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
                        "badge": f"Extension Aniyomi ({ext['lang'].upper()})",
                        "isEnabled": bool(ext["is_enabled"]),
                        "description": f"Extension Aniyomi importée ({ext['pkg']}).",
                        "has_custom_settings": False,
                        "settings": all_settings.get(sid_lower, self._get_default_settings(sid_lower)),
                    })
        except Exception as e:
            logger.debug("[source_settings] Impossible de lister les extensions importées: %s", e)

        return sources_list


source_settings_service = SourceSettingsService()
