"""Layered source & video-extractor plugin manager (`local > installed > bundled`) with rollback."""
from __future__ import annotations

import asyncio
import importlib.util
import io
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sys
import threading
import time
from typing import Any
import zipfile

from animelab.core.config import HOME_DIR, IS_ANDROID, is_core_edition
from urllib.parse import urlparse
from animelab.ports.source import SourceProvider
from animelab.sdk.base import ExtractorPlugin, SourcePlugin
from animelab.sdk.context import build_plugin_context
from animelab.sdk.json_source import JsonRecipeSourcePlugin, compile_json_recipe
from animelab.sdk.models import (
    MAX_SDK_API_VERSION,
    MIN_SDK_API_VERSION,
    PluginManifest,
    SDK_API_VERSION,
    is_newer_version,
)
from animelab.services.sources.plugins.trust import (
    TrustStore,
    compute_bytes_sha256,
    compute_directory_sha256,
    extract_manifest_from_python_ast,
    is_python_import_allowed,
    verify_ed25519_signature,
)

logger = logging.getLogger("animelab.source_plugins")

_MAX_PLUGIN_ARCHIVE_BYTES = 5 * 1024 * 1024
_SLUG_SANITIZE_RE = re.compile(r"[^a-z0-9_-]+")


def default_repositories(catalog_dir: Path | None = None) -> list[dict[str, str]]:
    """Return preconfigured repositories bundled at release time (empty in Core or clean source tree)."""
    if is_core_edition():
        return []
    root = catalog_dir or resolve_catalog_dir()
    bundled_repos = root / "repositories.json"
    if not bundled_repos.is_file():
        return []
    try:
        raw = json.loads(bundled_repos.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return []
        return [
            {
                "url": str(item.get("url", "")).strip(),
                "name": str(item.get("name", "")).strip(),
                "publicKeyPem": str(item.get("publicKeyPem", "")).strip(),
            }
            for item in raw
            if isinstance(item, dict) and str(item.get("url", "")).strip()
        ]
    except Exception as exc:
        logger.warning("Failed to read bundled repositories.json: %s", exc)
        return []


def resolve_catalog_dir() -> Path:
    """Locate bundled `animelab/sources_catalog` in source tree or PyInstaller bundle."""
    direct = Path(__file__).resolve().parents[3] / "sources_catalog"
    if direct.is_dir():
        return direct
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = Path(meipass) / "animelab" / "sources_catalog"
        if bundled.is_dir():
            return bundled
    return direct


def default_plugins_dir() -> Path:
    env_dir = os.getenv("ANIMAN_PLUGINS_DIR")
    if env_dir:
        return Path(env_dir)
    if IS_ANDROID:
        from animelab.core.config import APP_STORAGE_DIR

        return APP_STORAGE_DIR / "source_plugins"
    return HOME_DIR / ".animan" / "source_plugins"


class NativePluginManager:
    """Loads versioned sources and extractors across `local > installed > bundled` layers."""

    def __init__(
        self,
        plugins_dir: Path | None = None,
        catalog_dir: Path | None = None,
    ) -> None:
        self._explicit_plugins_dir = plugins_dir
        self._explicit_catalog_dir = catalog_dir
        self._lock = threading.RLock()
        self._initialized = False
        self._trust: TrustStore | None = None
        self._bundled_manifests: dict[str, PluginManifest] = {}
        self._active_sources: dict[str, SourceProvider] = {}
        self._all_sources: dict[str, SourceProvider] = {}
        self._active_extractors: dict[str, ExtractorPlugin] = {}
        self._disabled_ids: set[str] = set()
        self._records: dict[str, dict[str, Any]] = {}
        self._repositories: list[dict[str, str]] = []
        self._remote_index: dict[str, dict[str, Any]] = {}

    @property
    def plugins_dir(self) -> Path:
        return self._explicit_plugins_dir or default_plugins_dir()

    @property
    def catalog_dir(self) -> Path:
        return self._explicit_catalog_dir or resolve_catalog_dir()

    @property
    def local_dir(self) -> Path:
        return self.plugins_dir / "local"

    @property
    def installed_dir(self) -> Path:
        return self.plugins_dir / "installed"

    @property
    def trust_store(self) -> TrustStore:
        if self._trust is None:
            self._trust = TrustStore(self.plugins_dir / "trust.json")
        return self._trust

    def _repos_file(self) -> Path:
        return self.plugins_dir / "repositories.json"

    def _index_cache_file(self) -> Path:
        return self.plugins_dir / "index_cache.json"

    def _state_file(self) -> Path:
        return self.plugins_dir / "state.json"

    def _load_state(self) -> None:
        state_file = self._state_file()
        if state_file.is_file():
            try:
                raw = json.loads(state_file.read_text(encoding="utf-8"))
                disabled = raw.get("disabled") if isinstance(raw, dict) else []
                self._disabled_ids = {
                    str(item).strip().lower() for item in (disabled or []) if str(item).strip()
                }
                return
            except Exception as exc:
                logger.warning("Failed to read plugin state: %s", exc)
        self._disabled_ids = set()

    def _save_state(self) -> None:
        self.plugins_dir.mkdir(parents=True, exist_ok=True)
        tmp = self._state_file().with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"disabled": sorted(self._disabled_ids)}, indent=2) + "\n",
            encoding="utf-8",
        )
        tmp.replace(self._state_file())

    def _ensure_loaded(self) -> None:
        with self._lock:
            if not self._initialized:
                self.reload()

    def _load_repositories_and_index(self) -> None:
        repos_file = self._repos_file()
        if repos_file.is_file():
            try:
                raw = json.loads(repos_file.read_text(encoding="utf-8"))
                if isinstance(raw, list):
                    self._repositories = [
                        {
                            "url": str(item.get("url", "")).strip(),
                            "name": str(item.get("name", "")).strip(),
                            "publicKeyPem": str(item.get("publicKeyPem", "")).strip(),
                        }
                        for item in raw
                        if isinstance(item, dict) and item.get("url")
                    ]
            except Exception as exc:
                logger.warning("Failed to read plugin repositories: %s", exc)
                self._repositories = []
        else:
            self._repositories = default_repositories(self.catalog_dir)

        cache_file = self._index_cache_file()
        if cache_file.is_file():
            try:
                raw_idx = json.loads(cache_file.read_text(encoding="utf-8"))
                self._remote_index = raw_idx if isinstance(raw_idx, dict) else {}
            except Exception:
                self._remote_index = {}
        else:
            self._remote_index = {}

    def _save_repositories(self) -> None:
        self.plugins_dir.mkdir(parents=True, exist_ok=True)
        tmp = self._repos_file().with_suffix(".tmp")
        tmp.write_text(json.dumps(self._repositories, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(self._repos_file())

    def _save_index_cache(self) -> None:
        self.plugins_dir.mkdir(parents=True, exist_ok=True)
        tmp = self._index_cache_file().with_suffix(".tmp")
        tmp.write_text(json.dumps(self._remote_index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(self._index_cache_file())

    def _scan_bundled_dirs(self) -> dict[str, tuple[Path, PluginManifest]]:
        if is_core_edition():
            return {}
        found: dict[str, tuple[Path, PluginManifest]] = {}
        for sub in ("sources", "extractors"):
            root = self.catalog_dir / sub
            if not root.is_dir():
                continue
            for manifest_path in sorted(root.glob("*/manifest.json")):
                try:
                    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
                    manifest = PluginManifest.model_validate(raw)
                    found[manifest.id] = (manifest_path.parent, manifest)
                except Exception as exc:
                    logger.warning("Invalid bundled manifest %s: %s", manifest_path, exc)
        return found

    def _scan_bundled(self) -> dict[str, PluginManifest]:
        return {pid: manifest for pid, (_p, manifest) in self._scan_bundled_dirs().items()}

    def _instantiate_bundled(
        self,
        plugin_dir: Path,
        manifest: PluginManifest,
    ) -> SourceProvider | ExtractorPlugin | None:
        """Load a bundled plugin from release-merged `sources_catalog`."""
        entry_rel = manifest.resolved_entry()
        entry_path = (plugin_dir / entry_rel).resolve()
        has_bundled_entry = (
            str(entry_path).startswith(str(plugin_dir.resolve())) and entry_path.is_file()
        )
        if not has_bundled_entry:
            return None
        try:
            if manifest.format == "json" and manifest.kind == "source":
                raw_recipe = json.loads(entry_path.read_text(encoding="utf-8"))
                if isinstance(raw_recipe, dict):
                    return JsonRecipeSourcePlugin(
                        raw_recipe, manifest, ctx=build_plugin_context(manifest.id)
                    )
            elif manifest.format == "python":
                return self._instantiate_python_plugin(plugin_dir, manifest)
        except Exception as exc:
            logger.warning(
                "Failed to load bundled plugin '%s' from %s: %s",
                manifest.id,
                entry_path,
                exc,
            )
        return None

    def _scan_override_layer(self, layer_dir: Path) -> dict[str, tuple[Path, PluginManifest | None, str | None]]:
        entries: dict[str, tuple[Path, PluginManifest | None, str | None]] = {}
        if not layer_dir.is_dir():
            return entries
        for item_dir in sorted(p for p in layer_dir.iterdir() if p.is_dir()):
            manifest_path = item_dir / "manifest.json"
            if not manifest_path.is_file():
                continue
            try:
                raw = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest = PluginManifest.model_validate(raw)
                entries[manifest.id] = (item_dir, manifest, None)
            except Exception as exc:
                entries[item_dir.name] = (item_dir, None, f"Manifest invalide : {exc}")
        return entries

    def _instantiate_python_plugin(
        self,
        plugin_dir: Path,
        manifest: PluginManifest,
    ) -> SourcePlugin | ExtractorPlugin:
        entry_rel = manifest.resolved_entry()
        entry_path = (plugin_dir / entry_rel).resolve()
        if not str(entry_path).startswith(str(plugin_dir.resolve())):
            raise ValueError("Plugin entry path escapes plugin directory")
        if not entry_path.is_file():
            raise FileNotFoundError(f"Plugin entrypoint not found: {entry_rel}")

        mod_name = f"animelab_plugin_{manifest.id.replace('-', '_')}_{compute_bytes_sha256(str(plugin_dir).encode())[:8]}_{int(time.time() * 1000)}"
        spec = importlib.util.spec_from_file_location(mod_name, str(entry_path))
        if spec is None or spec.loader is None:
            raise ImportError(f"Unable to load spec for {entry_path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(mod_name, None)
            raise

        ctx = build_plugin_context(manifest.id)
        factory = getattr(module, "create_plugin", None)
        instance: Any = None
        if callable(factory):
            try:
                instance = factory(ctx)
            except TypeError:
                instance = factory()
        else:
            plugin_cls = getattr(module, "Plugin", None)
            if plugin_cls is None:
                expected_base = ExtractorPlugin if manifest.kind == "extractor" else SourcePlugin
                for obj in module.__dict__.values():
                    if (
                        isinstance(obj, type)
                        and issubclass(obj, expected_base)
                        and obj is not expected_base
                    ):
                        plugin_cls = obj
                        break
            if plugin_cls is None:
                raise TypeError(
                    f"Plugin module '{entry_rel}' must define create_plugin(ctx) or a SourcePlugin/ExtractorPlugin subclass"
                )
            try:
                instance = plugin_cls(ctx=ctx, manifest=manifest)
            except TypeError:
                try:
                    instance = plugin_cls(ctx)
                except TypeError:
                    instance = plugin_cls()

        if manifest.kind == "extractor":
            if not isinstance(instance, ExtractorPlugin):
                raise TypeError("Extractor plugin must inherit from animelab.sdk.ExtractorPlugin")
            instance.id = manifest.id
            instance.name = manifest.name
            instance.version = manifest.version
            if manifest.domains and not instance.domains:
                instance.domains = list(manifest.domains)
        else:
            if not isinstance(instance, SourcePlugin):
                raise TypeError("Source plugin must inherit from animelab.sdk.SourcePlugin")
            instance.id = manifest.id
            instance.source_id = manifest.id
            instance.name = manifest.name
            instance.lang = manifest.lang or instance.lang
            instance.base_url = manifest.baseUrl or instance.base_url
            instance.version = manifest.version
            if manifest.domains:
                instance.domains = tuple(dict.fromkeys([*getattr(instance, "domains", ()), *manifest.domains]))
            if manifest.mediaDomains:
                instance.media_domains = tuple(dict.fromkeys([*getattr(instance, "media_domains", ()), *manifest.mediaDomains]))
            if manifest.iconUrl or manifest.icon:
                instance.icon_url = manifest.iconUrl or manifest.icon
            if manifest.proxyImages:
                instance.proxy_images = True
            if manifest.supportedVoices:
                instance.supported_voices = tuple(manifest.supportedVoices)
            if manifest.supportedServers:
                instance.supported_servers = tuple(manifest.supportedServers)
            if manifest.supportedQualities:
                instance.supported_qualities = tuple(manifest.supportedQualities)
            if manifest.supportsCustomBaseUrl:
                instance.supports_custom_base_url = True
        return instance

    def _instantiate_override(
        self,
        plugin_dir: Path,
        manifest: PluginManifest,
        origin: str,
    ) -> tuple[SourcePlugin | ExtractorPlugin | None, str, str, bool]:
        """Return `(instance_or_none, status, error, trusted)`."""
        if not (MIN_SDK_API_VERSION <= manifest.apiVersion <= MAX_SDK_API_VERSION):
            return (
                None,
                "rolled_back",
                f"Incompatible SDK apiVersion={manifest.apiVersion} (supported: {MIN_SDK_API_VERSION}..{MAX_SDK_API_VERSION})",
                False,
            )

        digest = compute_directory_sha256(plugin_dir)
        if manifest.format == "json":
            if manifest.kind != "source":
                return None, "rolled_back", "JSON format is only supported for sources", False
            entry_path = (plugin_dir / manifest.resolved_entry()).resolve()
            if not str(entry_path).startswith(str(plugin_dir.resolve())) or not entry_path.is_file():
                return None, "rolled_back", f"Recipe file missing: {manifest.resolved_entry()}", False
            raw_recipe = json.loads(entry_path.read_text(encoding="utf-8"))
            if not isinstance(raw_recipe, dict):
                return None, "rolled_back", "JSON recipe root must be an object", False
            instance = JsonRecipeSourcePlugin(raw_recipe, manifest, ctx=build_plugin_context(manifest.id))
            return instance, "active", "", True

        # Python format requires allow flag AND explicit SHA-256 trust (or verified repo signature).
        if not is_python_import_allowed():
            return (
                None,
                "blocked",
                "Custom Python sources are disabled in shared server mode",
                False,
            )
        if not self.trust_store.is_trusted(manifest.id, digest):
            return (
                None,
                "pending_approval",
                "Approbation SHA-256 requise avant d’exécuter ce script Python",
                False,
            )
        instance = self._instantiate_python_plugin(plugin_dir, manifest)
        return instance, "active", "", True

    def reload(self) -> None:
        """Scan bundled, installed, and local layers, applying overrides & automatic rollback."""
        with self._lock:
            self.trust_store.load()
            self._load_state()
            self._load_repositories_and_index()
            bundled_dirs = self._scan_bundled_dirs()
            self._bundled_manifests = {pid: m for pid, (_d, m) in bundled_dirs.items()}
            installed = self._scan_override_layer(self.installed_dir)
            local = self._scan_override_layer(self.local_dir)

            raw_ids = set(self._bundled_manifests) | set(installed) | set(local)
            all_ids = sorted(raw_ids)
            new_sources: dict[str, SourceProvider] = {}
            new_all_sources: dict[str, SourceProvider] = {}
            new_extractors: dict[str, ExtractorPlugin] = {}
            new_records: dict[str, dict[str, Any]] = {}

            for pid in all_ids:
                bundled_manifest = self._bundled_manifests.get(pid)
                selected_origin = "bundled"
                selected_tuple = local.get(pid) or installed.get(pid)
                if pid in local:
                    selected_origin = "local"
                elif pid in installed:
                    selected_origin = "installed"

                active_manifest = bundled_manifest
                active_origin = "bundled"
                status = "active"
                error = ""
                trusted = True
                sha256 = ""
                pending_approval = False

                if selected_tuple is not None:
                    layer_dir, layer_manifest, parse_err = selected_tuple
                    sha256 = compute_directory_sha256(layer_dir)
                    if parse_err or layer_manifest is None:
                        status = "rolled_back" if bundled_manifest else "error"
                        error = parse_err or "Invalid manifest"
                        trusted = False
                    else:
                        active_manifest = layer_manifest
                        try:
                            inst, inst_status, inst_err, inst_trusted = self._instantiate_override(
                                layer_dir, layer_manifest, selected_origin
                            )
                        except Exception as exc:
                            inst, inst_status, inst_err, inst_trusted = (
                                None,
                                "rolled_back",
                                f"{type(exc).__name__}: {exc}",
                                False,
                            )

                        if inst is not None and inst_status == "active":
                            active_origin = selected_origin
                            status = "active"
                            trusted = True
                            if isinstance(inst, ExtractorPlugin):
                                if pid not in self._disabled_ids:
                                    new_extractors[pid] = inst
                            else:
                                new_all_sources[pid] = inst  # type: ignore[assignment]
                                if pid not in self._disabled_ids:
                                    new_sources[pid] = inst  # type: ignore[assignment]
                        else:
                            pending_approval = inst_status == "pending_approval"
                            trusted = inst_trusted
                            error = inst_err
                            if bundled_manifest is not None:
                                status = inst_status if pending_approval else "rolled_back"
                                active_origin = "bundled"
                            else:
                                status = inst_status

                if active_origin == "bundled" and bundled_manifest is not None:
                    active_manifest = active_manifest or bundled_manifest
                    bundled_dir = bundled_dirs[pid][0]
                    if bundled_manifest.kind == "source" and pid not in new_all_sources:
                        builtin_inst = self._instantiate_bundled(bundled_dir, bundled_manifest)
                        if builtin_inst is not None:
                            new_all_sources[pid] = builtin_inst  # type: ignore[assignment]
                            if pid not in self._disabled_ids:
                                new_sources[pid] = builtin_inst  # type: ignore[assignment]
                    elif bundled_manifest.kind == "extractor" and pid not in new_extractors:
                        bundled_ext = self._instantiate_bundled(bundled_dir, bundled_manifest)
                        if isinstance(bundled_ext, ExtractorPlugin) and pid not in self._disabled_ids:
                            new_extractors[pid] = bundled_ext

                if active_manifest is None:
                    continue

                is_enabled = pid not in self._disabled_ids
                record_status = "disabled" if (not is_enabled and status == "active") else status

                remote = self._remote_index.get(pid)
                available_ver = str(remote.get("version", "")) if isinstance(remote, dict) else ""
                base_ver = active_manifest.version if active_origin != "bundled" or not bundled_manifest else bundled_manifest.version
                update_available = bool(available_ver and is_newer_version(available_ver, base_ver))

                new_records[pid] = {
                    "id": pid,
                    "name": active_manifest.name,
                    "kind": active_manifest.kind,
                    "format": active_manifest.format if active_origin != "bundled" else (bundled_manifest.format if bundled_manifest else active_manifest.format),
                    "version": base_ver,
                    "bundledVersion": bundled_manifest.version if bundled_manifest else None,
                    "availableVersion": available_ver or None,
                    "updateAvailable": update_available,
                    "apiVersion": active_manifest.apiVersion,
                    "lang": active_manifest.lang,
                    "baseUrl": active_manifest.baseUrl,
                    "iconUrl": active_manifest.iconUrl or active_manifest.icon,
                    "proxyImages": bool(active_manifest.proxyImages),
                    "domains": list(active_manifest.domains),
                    "mediaDomains": list(active_manifest.mediaDomains),
                    "supportedVoices": list(active_manifest.supportedVoices),
                    "supportedServers": list(active_manifest.supportedServers),
                    "supportedQualities": list(active_manifest.supportedQualities),
                    "supportsCustomBaseUrl": bool(active_manifest.supportsCustomBaseUrl),
                    "requiresAuthVerification": bool(active_manifest.requiresAuthVerification),
                    "verificationAuthCookies": list(active_manifest.verificationAuthCookies),
                    "description": active_manifest.description,
                    "author": active_manifest.author,
                    "origin": active_origin,
                    "layer": selected_origin if selected_tuple is not None else "bundled",
                    "isBundled": bundled_manifest is not None,
                    "hasOverride": selected_tuple is not None,
                    "enabled": is_enabled,
                    "status": record_status,
                    "trusted": trusted,
                    "pendingApproval": pending_approval,
                    "sha256": sha256,
                    "error": error,
                }

            # Expose remote-only plugins discovered in configured repositories so users
            # can browse and install brand-new sources/extractors directly in the UI.
            for pid, remote in sorted(self._remote_index.items()):
                if pid in new_records or not isinstance(remote, dict):
                    continue
                r_kind = str(remote.get("kind") or "source")
                if r_kind not in ("source", "extractor"):
                    r_kind = "source"
                r_fmt = str(remote.get("format") or "python")
                if r_fmt not in ("json", "python"):
                    r_fmt = "python"
                r_ver = str(remote.get("version") or "1.0.0")
                r_api = int(remote.get("apiVersion", SDK_API_VERSION))
                new_records[pid] = {
                    "id": pid,
                    "name": str(remote.get("name") or pid),
                    "kind": r_kind,
                    "format": r_fmt,
                    "version": r_ver,
                    "bundledVersion": None,
                    "availableVersion": r_ver,
                    "updateAvailable": False,
                    "apiVersion": r_api,
                    "lang": str(remote.get("lang") or "all"),
                    "baseUrl": str(remote.get("baseUrl") or ""),
                    "iconUrl": str(remote.get("iconUrl") or remote.get("icon") or ""),
                    "proxyImages": bool(remote.get("proxyImages", False)),
                    "domains": list(remote.get("domains") or []),
                    "mediaDomains": list(remote.get("mediaDomains") or []),
                    "description": str(remote.get("description") or ""),
                    "author": str(remote.get("author") or ""),
                    "origin": "remote",
                    "layer": "remote",
                    "isBundled": False,
                    "hasOverride": False,
                    "enabled": False,
                    "status": "available",
                    "trusted": bool(remote.get("signature")),
                    "pendingApproval": False,
                    "sha256": str(remote.get("sha256") or ""),
                    "error": "",
                }

            self._active_sources = new_sources
            self._all_sources = new_all_sources
            self._active_extractors = new_extractors
            self._records = new_records
            self._initialized = True
            self._sync_extractor_overrides(new_extractors)

    def _sync_extractor_overrides(self, extractors: dict[str, ExtractorPlugin]) -> None:
        from animelab.services.extractors import extractor_registry

        extractor_registry.clear_overrides()
        for pid, ext in extractors.items():
            extractor_registry.register_override(pid, ext)

    def get_active_sources(self) -> dict[str, SourceProvider]:
        self._ensure_loaded()
        with self._lock:
            return dict(self._active_sources)

    def get_all_allowed_domains(self) -> set[str]:
        """Collect all domains & media domains declared by active source and extractor plugins."""
        self._ensure_loaded()
        domains: set[str] = set()
        with self._lock:
            for rec in self._records.values():
                if rec.get("origin") == "remote":
                    continue
                for d in rec.get("domains") or ():
                    if d:
                        domains.add(str(d).strip().lower())
                for d in rec.get("mediaDomains") or ():
                    if d:
                        domains.add(str(d).strip().lower())
                base_host = (urlparse(str(rec.get("baseUrl") or "")).hostname or "").lower()
                if base_host:
                    domains.add(base_host)
            for src in self._all_sources.values():
                base_host = (urlparse(str(getattr(src, "base_url", "") or "")).hostname or "").lower()
                if base_host:
                    domains.add(base_host)
                fn = getattr(src, "get_allowed_domains", None)
                if callable(fn):
                    try:
                        domains.update(str(d).strip().lower() for d in (fn() or ()) if d)
                    except Exception:
                        pass
            for ext in self._active_extractors.values():
                for d in getattr(ext, "domains", ()) or ():
                    if d:
                        domains.add(str(d).strip().lower())
        return domains

    def get_verification_auth_hints(self, domain: str) -> tuple[bool, tuple[str, ...]]:
        """Return `(requires_auth, auth_cookie_names)` declared by active plugins matching `domain`."""
        self._ensure_loaded()
        target = (domain or "").strip().lower()
        if not target:
            return False, ()
        target_apex = ".".join(target.split(".")[-2:]) if "." in target else target
        requires_auth = False
        auth_cookies: set[str] = set()
        with self._lock:
            for rec in self._records.values():
                if rec.get("origin") == "remote":
                    continue
                rec_domains: set[str] = set()
                for d in rec.get("domains") or ():
                    if d:
                        rec_domains.add(str(d).strip().lower())
                base_host = (urlparse(str(rec.get("baseUrl") or "")).hostname or "").lower()
                if base_host:
                    rec_domains.add(base_host)
                matched = any(
                    target == d
                    or target.endswith("." + d)
                    or d.endswith("." + target_apex)
                    or d == target_apex
                    for d in rec_domains
                )
                if not matched:
                    continue
                if rec.get("requiresAuthVerification"):
                    requires_auth = True
                for cookie_name in rec.get("verificationAuthCookies") or ():
                    clean_cookie = str(cookie_name).strip()
                    if clean_cookie:
                        auth_cookies.add(clean_cookie)
        return requires_auth or bool(auth_cookies), tuple(sorted(auth_cookies))

    def get_source_by_id(
        self, source_id: str, *, include_disabled: bool = False
    ) -> SourceProvider | None:
        self._ensure_loaded()
        sid = source_id.strip().lower()
        with self._lock:
            found = self._active_sources.get(sid)
            if found is None and include_disabled:
                found = self._all_sources.get(sid)
            return found

    def set_enabled(self, plugin_id: str, enabled: bool) -> dict[str, Any]:
        self._ensure_loaded()
        pid = plugin_id.strip().lower()
        with self._lock:
            if pid not in self._records:
                raise KeyError(f"Plugin '{pid}' introuvable")
            if enabled:
                self._disabled_ids.discard(pid)
            else:
                self._disabled_ids.add(pid)
            self._save_state()
            self.reload()
            return dict(self._records[pid])

    def is_bundled_source(self, source_id: str) -> bool:
        self._ensure_loaded()
        return source_id in self._bundled_manifests

    def list_plugins(self) -> dict[str, Any]:
        self._ensure_loaded()
        with self._lock:
            return {
                "sdkApiVersion": SDK_API_VERSION,
                "pythonImportAllowed": is_python_import_allowed(),
                "coreEdition": is_core_edition(),
                "plugins": list(self._records.values()),
                "repositories": list(self._repositories),
            }

    def add_repository(self, url: str, name: str = "", public_key_pem: str = "") -> dict[str, Any]:
        self._ensure_loaded()
        clean_url = url.strip()
        if not clean_url.startswith(("http://", "https://")):
            raise ValueError("L’URL du dépôt doit commencer par http:// ou https://")
        with self._lock:
            self._repositories = [r for r in self._repositories if r["url"] != clean_url]
            self._repositories.append(
                {
                    "url": clean_url,
                    "name": name.strip() or clean_url,
                    "publicKeyPem": public_key_pem.strip(),
                }
            )
            self._save_repositories()
        return {"repositories": list(self._repositories)}

    def remove_repository(self, url: str) -> dict[str, Any]:
        self._ensure_loaded()
        clean_url = url.strip()
        with self._lock:
            self._repositories = [r for r in self._repositories if r["url"] != clean_url]
            self._remote_index = {
                k: v for k, v in self._remote_index.items() if v.get("repositoryUrl") != clean_url
            }
            self._save_repositories()
            self._save_index_cache()
        self.reload()
        return self.list_plugins()

    async def refresh_repositories(self) -> dict[str, Any]:
        self._ensure_loaded()
        import httpx

        repos = list(self._repositories)
        discovered: dict[str, dict[str, Any]] = {}
        errors: list[dict[str, str]] = []
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            for repo in repos:
                try:
                    resp = await client.get(repo["url"])
                    resp.raise_for_status()
                    payload = resp.json()
                    items = payload.get("plugins") if isinstance(payload, dict) else payload
                    if not isinstance(items, list):
                        raise ValueError("index.json must contain a 'plugins' list")
                    base = repo["url"].rsplit("/", 1)[0] + "/"
                    for item in items:
                        if not isinstance(item, dict) or not item.get("id"):
                            continue
                        pid = str(item["id"]).strip().lower()
                        dl = str(item.get("downloadUrl") or item.get("url") or "")
                        if dl and not dl.startswith(("http://", "https://")):
                            dl = base + dl.lstrip("/")
                        existing = discovered.get(pid)
                        if existing and not is_newer_version(str(item.get("version", "0")), str(existing.get("version", "0"))):
                            continue
                        discovered[pid] = {
                            **item,
                            "id": pid,
                            "downloadUrl": dl,
                            "repositoryUrl": repo["url"],
                            "publicKeyPem": str(
                                repo.get("publicKeyPem")
                                or (payload.get("publicKeyPem") if isinstance(payload, dict) else "")
                                or ""
                            ),
                        }
                except Exception as exc:
                    logger.warning("Failed to refresh plugin repository %s: %s", repo.get("url"), exc)
                    errors.append({"url": repo["url"], "error": str(exc)})
        with self._lock:
            self._remote_index = discovered
            self._save_index_cache()
        self.reload()
        return {**self.list_plugins(), "errors": errors}

    async def install_repository_extractors(self, repo_url: str | None = None) -> dict[str, Any]:
        """Auto-install all video extractor plugins advertised by configured (or specific) repositories."""
        self._ensure_loaded()
        target_repo = (repo_url or "").strip()
        installed: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []

        with self._lock:
            remote_entries = list(self._remote_index.values())

        for entry in remote_entries:
            if not isinstance(entry, dict):
                continue
            if str(entry.get("kind") or "").strip().lower() != "extractor":
                continue
            if not entry.get("downloadUrl"):
                continue
            if target_repo and str(entry.get("repositoryUrl") or "").strip() != target_repo:
                continue
            pid = str(entry.get("id") or "").strip().lower()
            if not pid:
                continue
            with self._lock:
                rec = self._records.get(pid)
            if rec is not None:
                if rec.get("origin") == "local" or rec.get("layer") == "local":
                    continue
                if rec.get("origin") != "remote" and not bool(rec.get("updateAvailable")):
                    continue
            try:
                installed_rec = await self.install_from_repository(pid, _install_companions=False)
                installed.append(installed_rec)
            except Exception as exc:
                logger.warning("Auto-install of repository extractor '%s' failed: %s", pid, exc)
                errors.append({"id": pid, "error": str(exc)})

        return {"installed": installed, "errors": errors}

    async def install_from_repository(
        self,
        plugin_id: str,
        *,
        _install_companions: bool = True,
        _retried_refresh: bool = False,
    ) -> dict[str, Any]:
        self._ensure_loaded()
        import httpx

        pid = plugin_id.strip().lower()
        entry = self._remote_index.get(pid)
        if (not isinstance(entry, dict) or not entry.get("downloadUrl")) and not _retried_refresh:
            await self.refresh_repositories()
            entry = self._remote_index.get(pid)
            _retried_refresh = True
        if not isinstance(entry, dict) or not entry.get("downloadUrl"):
            raise KeyError(f"Plugin '{pid}' introuvable dans les dépôts configurés")
        api_ver = int(entry.get("apiVersion", SDK_API_VERSION))
        if not (MIN_SDK_API_VERSION <= api_ver <= MAX_SDK_API_VERSION):
            raise ValueError(
                f"Version d’API SDK incompatible ({api_ver}, attendu {MIN_SDK_API_VERSION}..{MAX_SDK_API_VERSION})"
            )

        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            resp = await client.get(str(entry["downloadUrl"]))
            if resp.status_code == 404 and not _retried_refresh:
                logger.info(
                    "Archive 404 for '%s' (%s); refreshing repository index and retrying once",
                    pid,
                    entry["downloadUrl"],
                )
                await self.refresh_repositories()
                return await self.install_from_repository(
                    pid,
                    _install_companions=_install_companions,
                    _retried_refresh=True,
                )
            resp.raise_for_status()
            archive_bytes = resp.content
        if len(archive_bytes) > _MAX_PLUGIN_ARCHIVE_BYTES:
            raise ValueError("Archive de plugin trop volumineuse (> 5 Mo)")

        actual_sha = compute_bytes_sha256(archive_bytes)
        expected_sha = str(entry.get("sha256") or "").strip().lower()
        if expected_sha and actual_sha != expected_sha:
            if not _retried_refresh:
                await self.refresh_repositories()
                return await self.install_from_repository(
                    pid,
                    _install_companions=_install_companions,
                    _retried_refresh=True,
                )
            raise ValueError(f"Empreinte SHA-256 invalide pour '{pid}'")

        pub_pem = str(entry.get("publicKeyPem") or "").strip().encode("utf-8")
        sig_verified = False
        if pub_pem:
            signature = str(entry.get("signature") or "").strip()
            if not signature or not verify_ed25519_signature(actual_sha, signature, pub_pem):
                raise ValueError(f"Signature Ed25519 invalide pour '{pid}'")
            sig_verified = True

        target_dir = self.installed_dir / pid
        stage_dir = self.installed_dir / f".stage-{pid}-{int(time.time() * 1000)}"
        stage_dir.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(io.BytesIO(archive_bytes)) as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    rel = Path(info.filename)
                    if rel.is_absolute() or ".." in rel.parts:
                        raise ValueError(f"Chemin interdit dans l’archive : {info.filename}")
                    dest = (stage_dir / rel).resolve()
                    if not str(dest).startswith(str(stage_dir.resolve())):
                        raise ValueError(f"Évasion de chemin dans l’archive : {info.filename}")
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(zf.read(info))

            if not (stage_dir / "manifest.json").is_file():
                raise ValueError("Archive invalide : manifest.json manquant")

            if target_dir.exists():
                shutil.rmtree(target_dir)
            stage_dir.replace(target_dir)
        except Exception:
            if stage_dir.exists():
                shutil.rmtree(stage_dir, ignore_errors=True)
            raise

        dir_sha = compute_directory_sha256(target_dir)
        manifest_raw = json.loads((target_dir / "manifest.json").read_text(encoding="utf-8"))
        manifest = PluginManifest.model_validate(manifest_raw)
        if manifest.format == "python" and sig_verified:
            self.trust_store.approve(manifest.id, dir_sha, fmt="python", origin="installed")

        self.reload()

        if _install_companions and manifest.kind == "source":
            companion_ids = list(
                dict.fromkeys(
                    cid.strip().lower()
                    for cid in [f"{manifest.id}-extractor", *manifest.companions]
                    if isinstance(cid, str) and cid.strip()
                )
            )
            for companion_id in companion_ids:
                companion_entry = self._remote_index.get(companion_id)
                companion_rec = self._records.get(companion_id)
                if (
                    isinstance(companion_entry, dict)
                    and str(companion_entry.get("kind") or "") == "extractor"
                    and companion_entry.get("downloadUrl")
                    and (
                        companion_rec is None
                        or companion_rec.get("origin") == "remote"
                        or bool(companion_rec.get("updateAvailable"))
                    )
                ):
                    try:
                        await self.install_from_repository(companion_id, _install_companions=False)
                    except Exception as exc:
                        logger.warning(
                            "Companion extractor '%s' auto-install failed after installing '%s': %s",
                            companion_id,
                            manifest.id,
                            exc,
                        )

        return self._records.get(manifest.id, {"id": manifest.id})

    def import_local_json(self, content: str, *, filename: str = "source.json") -> dict[str, Any]:
        """Validate & install a declarative JSON source file into `local/<id>/` (safe, zero code exec)."""
        self._ensure_loaded()
        try:
            raw = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON invalide : {exc}") from exc
        if not isinstance(raw, dict):
            raise ValueError("Le fichier JSON doit contenir un objet racine")

        stem = _SLUG_SANITIZE_RE.sub("-", Path(filename).stem.lower()).strip("-") or "custom-source"
        raw_id = str(raw.get("id") or raw.get("pkg") or stem).strip().lower()
        name = str(raw.get("name") or raw_id).strip()
        manifest = PluginManifest(
            id=raw_id,
            name=name,
            version=str(raw.get("version") or "1.0.0"),
            apiVersion=int(raw.get("apiVersion", SDK_API_VERSION)),
            kind="source",
            format="json",
            lang=str(raw.get("lang") or "fr"),
            baseUrl=str(raw.get("baseUrl") or raw.get("base_url") or ""),
            entry="recipe.json",
            domains=list(raw.get("domains") or []),
            description=str(raw.get("description") or ""),
            author=str(raw.get("author") or ""),
        )
        # Pre-validate recipe before writing to disk.
        compile_json_recipe(raw, manifest)

        dest_dir = self.local_dir / manifest.id
        dest_dir.mkdir(parents=True, exist_ok=True)
        (dest_dir / "manifest.json").write_text(
            json.dumps(manifest.model_dump(exclude={"sha256", "signature"}), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        (dest_dir / "recipe.json").write_text(
            json.dumps(raw, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        self.reload()
        return self._records[manifest.id]

    def import_local_python(
        self,
        content: str,
        *,
        manifest_override: dict[str, Any] | None = None,
        filename: str = "source.py",
        auto_approve: bool = False,
    ) -> dict[str, Any]:
        """Stage a local Python source/extractor plugin without executing it until SHA-256 approval."""
        self._ensure_loaded()
        if not is_python_import_allowed():
            raise PermissionError(
                "L’importation de scripts Python personnalisés est désactivée en mode serveur partagé."
            )

        ast_meta = extract_manifest_from_python_ast(content) or {}
        merged: dict[str, Any] = {**ast_meta, **(manifest_override or {})}
        stem = _SLUG_SANITIZE_RE.sub("-", Path(filename).stem.lower()).strip("-") or "custom-plugin"
        merged.setdefault("id", stem)
        merged.setdefault("name", merged["id"])
        merged["format"] = "python"
        kind = str(merged.get("kind") or "source")
        entry_name = "extractor.py" if kind == "extractor" else "source.py"
        merged["entry"] = entry_name

        manifest = PluginManifest.model_validate(merged)
        if not (MIN_SDK_API_VERSION <= manifest.apiVersion <= MAX_SDK_API_VERSION):
            raise ValueError(
                f"Version d’API SDK incompatible : {manifest.apiVersion} (supporté : {MIN_SDK_API_VERSION}..{MAX_SDK_API_VERSION})"
            )

        dest_dir = self.local_dir / manifest.id
        dest_dir.mkdir(parents=True, exist_ok=True)
        (dest_dir / "manifest.json").write_text(
            json.dumps(manifest.model_dump(exclude={"sha256", "signature"}), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        (dest_dir / entry_name).write_text(content, encoding="utf-8")

        digest = compute_directory_sha256(dest_dir)
        if auto_approve:
            self.trust_store.approve(manifest.id, digest, fmt="python", origin="local")
        else:
            # Any previous approval is invalidated automatically because digest changed.
            self.trust_store.revoke(manifest.id)

        self.reload()
        return self._records[manifest.id]

    def approve_python_plugin(self, plugin_id: str, sha256: str) -> dict[str, Any]:
        self._ensure_loaded()
        if not is_python_import_allowed():
            raise PermissionError(
                "L’approbation de scripts Python personnalisés est désactivée en mode serveur partagé."
            )
        pid = plugin_id.strip().lower()
        layer_dir = (self.local_dir / pid) if (self.local_dir / pid).is_dir() else (self.installed_dir / pid)
        if not layer_dir.is_dir():
            raise KeyError(f"Plugin '{pid}' introuvable sur disque")
        actual = compute_directory_sha256(layer_dir)
        if actual.lower() != sha256.strip().lower():
            raise ValueError(
                "L’empreinte SHA-256 du fichier ne correspond plus ; réimportez ou actualisez."
            )
        self.trust_store.approve(pid, actual, fmt="python", origin="local" if layer_dir.parent == self.local_dir else "installed")
        self.reload()
        return self._records[pid]

    def rollback_to_bundled(self, plugin_id: str) -> dict[str, Any]:
        self._ensure_loaded()
        pid = plugin_id.strip().lower()
        if pid not in self._bundled_manifests:
            raise ValueError(f"'{pid}' ne possède pas de version intégrée de secours")
        for base in (self.local_dir / pid, self.installed_dir / pid):
            if base.exists():
                shutil.rmtree(base)
        self.trust_store.revoke(pid)
        self.reload()
        return self._records[pid]

    def delete_plugin(self, plugin_id: str) -> dict[str, Any]:
        self._ensure_loaded()
        pid = plugin_id.strip().lower()
        removed = False
        for base in (self.local_dir / pid, self.installed_dir / pid):
            if base.exists():
                shutil.rmtree(base)
                removed = True
        self.trust_store.revoke(pid)
        if not removed and pid in self._bundled_manifests:
            raise ValueError("Impossible de supprimer une source intégrée ; utilisez « Revenir à la version intégrée ».")
        self.reload()
        return {"deleted": removed, "id": pid}

    async def diagnose_plugin(self, plugin_id: str, query: str = "naruto") -> dict[str, Any]:
        self._ensure_loaded()
        pid = plugin_id.strip().lower()
        record = self._records.get(pid)
        if not record:
            raise KeyError(f"Plugin '{pid}' introuvable")

        steps: list[dict[str, Any]] = []
        if record["kind"] == "extractor":
            from animelab.services.extractors import extractor_registry

            extractor = self._active_extractors.get(pid) or extractor_registry.find_extractor(
                f"https://{record['domains'][0]}/e/test" if record.get("domains") else ""
            )
            steps.append(
                {
                    "step": "extractor_ready",
                    "ok": extractor is not None,
                    "detail": f"domains={record.get('domains', [])}",
                }
            )
            return {"id": pid, "ok": extractor is not None, "steps": steps}

        source = self._active_sources.get(pid) or self._all_sources.get(pid)
        if source is None:
            return {
                "id": pid,
                "ok": False,
                "steps": [{"step": "load", "ok": False, "error": record.get("error") or "Plugin inactive"}],
            }

        async def _run_step(name: str, coro):
            started = time.monotonic()
            try:
                res = await asyncio.wait_for(coro, timeout=20.0)
                return {"step": name, "ok": True, "durationMs": round((time.monotonic() - started) * 1000, 1)}, res
            except Exception as exc:
                return {
                    "step": name,
                    "ok": False,
                    "durationMs": round((time.monotonic() - started) * 1000, 1),
                    "error": f"{type(exc).__name__}: {exc}",
                }, None

        latest_step, latest_items = await _run_step("latest", source.get_latest_releases())
        if isinstance(latest_items, list):
            latest_step["count"] = len(latest_items)
            latest_step["sample"] = [
                {"title": item.title, "url": item.url} for item in latest_items[:3]
            ]
        steps.append(latest_step)

        search_step, search_items = await _run_step("search", source.search_anime(query))
        if isinstance(search_items, list):
            search_step["count"] = len(search_items)
            search_step["sample"] = [
                {"title": item.title, "url": item.url} for item in search_items[:3]
            ]
        steps.append(search_step)

        first_url = ""
        if isinstance(search_items, list) and search_items:
            first_url = search_items[0].url
        elif isinstance(latest_items, list) and latest_items:
            first_url = latest_items[0].url

        if first_url:
            detail_step, detail_res = await _run_step("detail", source.get_anime_detail(first_url))
            if detail_res is not None:
                detail_step["title"] = detail_res.title
                detail_step["episodesCount"] = len(detail_res.episodes)
            else:
                detail_step["ok"] = False
                detail_step.setdefault("error", "Empty detail returned")
            steps.append(detail_step)

        overall_ok = any(s.get("ok") and s.get("count", 1) > 0 for s in steps if s["step"] in ("search", "latest"))
        return {"id": pid, "ok": overall_ok, "steps": steps}


native_plugin_manager = NativePluginManager()


__all__ = [
    "NativePluginManager",
    "default_plugins_dir",
    "default_repositories",
    "native_plugin_manager",
    "resolve_catalog_dir",
]
