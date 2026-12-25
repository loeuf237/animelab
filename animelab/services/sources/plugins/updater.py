"""Automatic background OTA updater for AnimeLab native source & extractor plugins.

Periodically checks configured signed repositories, verifies SHA-256 + Ed25519
signatures, and hot-installs newer versions of bundled/installed plugins into
`installed/` so users receive source & extractor fixes without updating the
entire application.
"""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
import time
from typing import Any

from animelab.sdk.models import MAX_SDK_API_VERSION, MIN_SDK_API_VERSION, SDK_API_VERSION
from animelab.services.sources.plugins.manager import (
    NativePluginManager,
    default_repositories,
    native_plugin_manager,
)

logger = logging.getLogger("animelab.extension_updater")

DEFAULT_UPDATE_INTERVAL_SECONDS = 6 * 3600  # 6 hours
MIN_UPDATE_INTERVAL_SECONDS = 300  # 5 minutes
STARTUP_DELAY_SECONDS = 5.0


class NativeExtensionUpdater:
    """Manages periodic & on-demand automatic updates for signed native plugins."""

    def __init__(
        self,
        manager: NativePluginManager | None = None,
        *,
        interval_seconds: int = DEFAULT_UPDATE_INTERVAL_SECONDS,
    ) -> None:
        self._manager = manager
        self._default_interval = max(MIN_UPDATE_INTERVAL_SECONDS, int(interval_seconds))
        self._enabled: bool = True
        self._interval_seconds: int = self._default_interval
        self._last_check_at: float | None = None
        self._last_success_at: float | None = None
        self._last_error: str = ""
        self._last_updated: list[dict[str, Any]] = []
        self._state_loaded: bool = False
        self._running: bool = False
        self._lock = asyncio.Lock()

    @property
    def manager(self) -> NativePluginManager:
        return self._manager if self._manager is not None else native_plugin_manager

    def _state_file(self) -> Path:
        return self.manager.plugins_dir / "auto_update_state.json"

    def _ensure_state_loaded(self) -> None:
        if self._state_loaded:
            return
        self._state_loaded = True
        path = self._state_file()
        if not path.is_file():
            return
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return
            if isinstance(raw.get("enabled"), bool):
                self._enabled = raw["enabled"]
            if isinstance(raw.get("intervalSeconds"), (int, float)):
                self._interval_seconds = max(MIN_UPDATE_INTERVAL_SECONDS, int(raw["intervalSeconds"]))
            if isinstance(raw.get("lastCheckAt"), (int, float)):
                self._last_check_at = float(raw["lastCheckAt"])
            if isinstance(raw.get("lastSuccessAt"), (int, float)):
                self._last_success_at = float(raw["lastSuccessAt"])
            if isinstance(raw.get("lastError"), str):
                self._last_error = raw["lastError"]
            if isinstance(raw.get("lastUpdatedPlugins"), list):
                self._last_updated = [
                    item for item in raw["lastUpdatedPlugins"] if isinstance(item, dict)
                ][:30]
        except Exception as exc:
            logger.debug("Unable to load extension auto-update state: %s", exc)

    def _save_state(self) -> None:
        try:
            self.manager.plugins_dir.mkdir(parents=True, exist_ok=True)
            path = self._state_file()
            tmp = path.with_suffix(".tmp")
            payload = {
                "enabled": self._enabled,
                "intervalSeconds": self._interval_seconds,
                "lastCheckAt": self._last_check_at,
                "lastSuccessAt": self._last_success_at,
                "lastError": self._last_error,
                "lastUpdatedPlugins": self._last_updated[:30],
            }
            tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            tmp.replace(path)
        except Exception as exc:
            logger.debug("Unable to save extension auto-update state: %s", exc)

    def get_status(self) -> dict[str, Any]:
        self._ensure_state_loaded()
        return {
            "enabled": self._enabled,
            "running": self._running,
            "intervalSeconds": self._interval_seconds,
            "lastCheckAt": self._last_check_at,
            "lastSuccessAt": self._last_success_at,
            "lastError": self._last_error,
            "lastUpdatedPlugins": list(self._last_updated),
        }

    def set_enabled(self, enabled: bool) -> dict[str, Any]:
        self._ensure_state_loaded()
        self._enabled = bool(enabled)
        self._save_state()
        return self.get_status()

    def is_due(self, *, now: float | None = None) -> bool:
        self._ensure_state_loaded()
        if not self._enabled:
            return False
        if self._last_check_at is None:
            return True
        current = time.time() if now is None else now
        return (current - self._last_check_at) >= self._interval_seconds

    @staticmethod
    def _is_trusted_auto_update_entry(entry: dict[str, Any]) -> bool:
        if not isinstance(entry, dict) or not entry.get("downloadUrl"):
            return False
        try:
            api_ver = int(entry.get("apiVersion", SDK_API_VERSION))
        except (TypeError, ValueError):
            return False
        if not (MIN_SDK_API_VERSION <= api_ver <= MAX_SDK_API_VERSION):
            return False
        fmt = str(entry.get("format") or "python").strip().lower()
        if fmt == "json":
            return True
        # Python plugins are NEVER auto-installed unless backed by a pinned Ed25519
        # repository public key, a package signature, and a SHA-256 digest.
        return bool(
            str(entry.get("publicKeyPem") or "").strip()
            and str(entry.get("signature") or "").strip()
            and str(entry.get("sha256") or "").strip()
        )

    async def check_and_apply_updates(self, *, force: bool = False) -> dict[str, Any]:
        """Refresh repositories and auto-install signed updates for active/bundled plugins."""
        self._ensure_state_loaded()
        if not force and not self._enabled:
            return {**self.get_status(), "checked": False, "updated": [], "errors": []}
        if not force and not self.is_due():
            return {**self.get_status(), "checked": False, "updated": [], "errors": []}

        async with self._lock:
            self._ensure_state_loaded()
            if not force and (not self._enabled or not self.is_due()):
                return {**self.get_status(), "checked": False, "updated": [], "errors": []}

            self._running = True
            updated: list[dict[str, Any]] = []
            errors: list[dict[str, str]] = []
            now = time.time()
            try:
                refresh_res = await self.manager.refresh_repositories()
                repo_errors = list(refresh_res.get("errors") or [])
                for err in repo_errors:
                    if isinstance(err, dict):
                        errors.append(
                            {"id": str(err.get("url") or "repository"), "error": str(err.get("error") or "")}
                        )

                plugins = list(refresh_res.get("plugins") or [])
                candidates: list[tuple[dict[str, Any], str]] = []
                for rec in plugins:
                    if not isinstance(rec, dict):
                        continue
                    pid = str(rec.get("id") or "").strip().lower()
                    if not pid:
                        continue
                    origin = str(rec.get("origin") or "")
                    # Never overwrite local developer plugins automatically.
                    if origin == "local" or rec.get("layer") == "local":
                        continue
                    remote_entry = self.manager._remote_index.get(pid)
                    if not isinstance(remote_entry, dict) or not self._is_trusted_auto_update_entry(remote_entry):
                        continue

                    bundled_repo_urls = {
                        str(r.get("url") or "").strip()
                        for r in default_repositories(self.manager.catalog_dir)
                        if str(r.get("publicKeyPem") or "").strip()
                    }
                    if origin in ("bundled", "installed") and bool(rec.get("updateAvailable")):
                        candidates.append((rec, "update"))
                    elif (
                        origin == "remote"
                        and str(rec.get("kind") or "") == "extractor"
                        and str(remote_entry.get("repositoryUrl") or "").strip() in bundled_repo_urls
                    ):
                        # Automatically install new signed extractors from bundled repositories
                        # so existing sources can use new hosters without an app update.
                        candidates.append((rec, "new_extractor"))

                for rec, reason in candidates:
                    pid = str(rec["id"])
                    prev_ver = str(rec.get("version") or "")
                    target_ver = str(rec.get("availableVersion") or "")
                    try:
                        installed_rec = await self.manager.install_from_repository(
                            pid, _install_companions=False
                        )
                        if installed_rec.get("status") in ("active", "disabled"):
                            updated.append(
                                {
                                    "id": pid,
                                    "name": str(installed_rec.get("name") or rec.get("name") or pid),
                                    "kind": str(installed_rec.get("kind") or rec.get("kind") or "source"),
                                    "reason": reason,
                                    "fromVersion": "" if reason == "new_extractor" else prev_ver,
                                    "toVersion": str(installed_rec.get("version") or target_ver),
                                    "updatedAt": time.time(),
                                }
                            )
                            logger.info(
                                "Auto-updated native %s '%s' (%s -> %s)",
                                installed_rec.get("kind", "plugin"),
                                pid,
                                prev_ver or "none",
                                installed_rec.get("version", target_ver),
                            )
                        else:
                            err_msg = str(installed_rec.get("error") or installed_rec.get("status") or "rollback")
                            errors.append({"id": pid, "error": err_msg})
                            logger.warning(
                                "Auto-update for '%s' rolled back / inactive: %s",
                                pid,
                                err_msg,
                            )
                    except Exception as exc:
                        errors.append({"id": pid, "error": str(exc)})
                        logger.warning("Auto-update failed for '%s': %s", pid, exc)

                self._last_check_at = now
                if not repo_errors or updated:
                    self._last_success_at = time.time()
                if updated:
                    self._last_updated = (updated + self._last_updated)[:30]
                self._last_error = errors[0]["error"] if (errors and not updated and repo_errors) else ""
                self._save_state()
                return {
                    **self.get_status(),
                    "checked": True,
                    "updated": updated,
                    "errors": errors,
                }
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self._last_check_at = now
                self._last_error = str(exc)
                self._save_state()
                logger.debug("Background extension auto-update check failed: %s", exc)
                return {
                    **self.get_status(),
                    "checked": True,
                    "updated": updated,
                    "errors": [*errors, {"id": "updater", "error": str(exc)}],
                }
            finally:
                self._running = False

    async def run_background_loop(self, *, startup_delay: float = STARTUP_DELAY_SECONDS) -> None:
        """Long-lived background task that checks on startup and periodically thereafter."""
        try:
            if startup_delay > 0:
                await asyncio.sleep(startup_delay)
            while True:
                try:
                    if self.is_due():
                        await self.check_and_apply_updates(force=False)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.debug("Extension auto-update loop iteration failed: %s", exc)
                sleep_for = max(MIN_UPDATE_INTERVAL_SECONDS, self._interval_seconds)
                await asyncio.sleep(sleep_for)
        except asyncio.CancelledError:
            return


native_extension_updater = NativeExtensionUpdater()

__all__ = [
    "DEFAULT_UPDATE_INTERVAL_SECONDS",
    "NativeExtensionUpdater",
    "native_extension_updater",
]
