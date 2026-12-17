"""JSON-backed shared translation catalog with namespace lookup, CLDR plurals, fallback, and parity checks."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import re
import threading
from typing import Any

from animelab.i18n.locale import (
    DEFAULT_LANGUAGE,
    LOCALE_METADATA,
    OFFICIAL_LANGUAGES,
    SOURCE_LANGUAGE,
    SUPPORTED_LANGUAGES,
    current_lang,
    match_supported_language,
    resolve_locales_dir,
)
from animelab.i18n.protocol import MissingTranslationKeyError

_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")
_CLDR_PLURAL_KEYS = frozenset({"zero", "one", "two", "few", "many", "other"})


def _is_plural_dict(node: object) -> bool:
    return (
        isinstance(node, dict)
        and bool(node)
        and set(node.keys()) <= _CLDR_PLURAL_KEYS
        and all(isinstance(v, str) for v in node.values())
    )


def _flatten_entries(
    prefix: str,
    node: object,
    out: dict[str, str],
    *,
    collapse_plurals: bool = False,
) -> None:
    if isinstance(node, str):
        out[prefix] = node
        return
    if collapse_plurals and _is_plural_dict(node):
        assert isinstance(node, dict)
        chosen = node.get("other") or next(iter(node.values()))
        out[prefix] = str(chosen)
        return
    if isinstance(node, dict):
        for child_key, child_val in node.items():
            full_key = f"{prefix}.{child_key}" if prefix else str(child_key)
            _flatten_entries(full_key, child_val, out, collapse_plurals=collapse_plurals)


def _placeholders(template: str) -> set[str]:
    return set(_PLACEHOLDER_RE.findall(template))


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged: dict[str, Any] = copy.deepcopy(base)
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], val)
        else:
            merged[key] = copy.deepcopy(val)
    return merged


def _select_cldr_plural(entry: dict[str, Any], lang: str, count: int) -> str | None:
    if count == 0 and isinstance(entry.get("zero"), str):
        return str(entry["zero"])

    primary = lang.lower().split("-")[0]
    n = abs(count)
    if primary in ("ja", "zh", "ko", "vi", "th", "id"):
        form = "other"
    elif primary == "ar":
        mod100 = n % 100
        if n == 0:
            form = "zero"
        elif n == 1:
            form = "one"
        elif n == 2:
            form = "two"
        elif 3 <= mod100 <= 10:
            form = "few"
        elif 11 <= mod100 <= 99:
            form = "many"
        else:
            form = "other"
    elif primary == "ru":
        mod10 = n % 10
        mod100 = n % 100
        if mod10 == 1 and mod100 != 11:
            form = "one"
        elif 2 <= mod10 <= 4 and not (12 <= mod100 <= 14):
            form = "few"
        else:
            form = "many"
    elif primary in ("fr", "pt"):
        form = "one" if n in (0, 1) else "other"
    else:
        form = "one" if n == 1 else "other"

    for candidate_key in (form, "other", "many", "few", "one"):
        candidate = entry.get(candidate_key)
        if isinstance(candidate, str):
            return candidate
    return None


class JsonTranslationCatalog:
    """Loads shared JSON locale namespaces and implements `TranslationCatalog` with multi-language fallback."""

    def __init__(
        self,
        locales_dir: Path | None = None,
        *,
        supported_languages: tuple[str, ...] = SUPPORTED_LANGUAGES,
        default_language: str = DEFAULT_LANGUAGE,
        source_language: str = SOURCE_LANGUAGE,
    ) -> None:
        self.locales_dir = locales_dir or resolve_locales_dir()
        self.supported_languages = supported_languages
        self.default_language = default_language
        self.source_language = source_language
        self._lock = threading.RLock()
        self._namespaces: dict[str, dict[str, dict[str, Any]]] = {}
        self._missing_namespaces: set[tuple[str, str]] = set()
        self._loaded_all = False
        self._completion_stats_cache: dict[str, dict[str, Any]] | None = None

    def _load_namespace(self, lang: str, namespace: str) -> dict[str, Any] | None:
        with self._lock:
            lang_map = self._namespaces.get(lang)
            if lang_map is not None and namespace in lang_map:
                return lang_map[namespace]
            if (lang, namespace) in self._missing_namespaces:
                return None
            file_path = self.locales_dir / lang / f"{namespace}.json"
            if not file_path.is_file():
                self._missing_namespaces.add((lang, namespace))
                return None
            raw = json.loads(file_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                self._missing_namespaces.add((lang, namespace))
                return None
            self._namespaces.setdefault(lang, {})[namespace] = raw
            return raw

    def _ensure_all(self) -> None:
        with self._lock:
            if self._loaded_all:
                return
            for lang in self.supported_languages:
                lang_dir = self.locales_dir / lang
                ns_map = self._namespaces.setdefault(lang, {})
                if lang_dir.is_dir():
                    for file_path in sorted(lang_dir.glob("*.json")):
                        ns = file_path.stem
                        if ns in ns_map:
                            continue
                        raw = json.loads(file_path.read_text(encoding="utf-8"))
                        if isinstance(raw, dict):
                            ns_map[ns] = raw
            self._loaded_all = True

    def _resolve_lang(self, lang: str | None) -> str:
        if lang:
            if lang in self.supported_languages:
                return lang
            matched = match_supported_language(lang)
            if matched and matched in self.supported_languages:
                return matched
        active = current_lang(self.default_language)
        if active in self.supported_languages:
            return active
        if self.default_language in self.supported_languages:
            return self.default_language
        return self.supported_languages[0] if self.supported_languages else self.default_language

    def _fallback_chain(self, lang: str) -> list[str]:
        chain: list[str] = [lang]
        meta = LOCALE_METADATA.get(lang)
        if meta is not None:
            for fb in meta.fallback:
                if fb in self.supported_languages and fb not in chain:
                    chain.append(fb)
        for end_fb in (self.source_language, self.default_language):
            if end_fb in self.supported_languages and end_fb not in chain:
                chain.append(end_fb)
        return chain

    def _lookup_raw(self, key: str, lang: str) -> Any:
        if "." in key:
            namespace, remainder = key.split(".", 1)
            ns_data = self._load_namespace(lang, namespace)
            if ns_data:
                node: Any = ns_data
                for part in remainder.split("."):
                    if isinstance(node, dict) and part in node:
                        node = node[part]
                    else:
                        node = None
                        break
                if node is not None:
                    return node

        common = self._load_namespace(lang, "common") or {}
        if key in common:
            return common[key]
        normalized = key.replace(".", "_")
        if normalized in common:
            return common[normalized]
        return None

    def _select_plural(self, entry: dict[str, Any], lang: str, count: int) -> str | None:
        return _select_cldr_plural(entry, lang, count)

    def has_key(self, key: str, lang: str | None = None) -> bool:
        target = self._resolve_lang(lang)
        return any(self._lookup_raw(key, candidate) is not None for candidate in self._fallback_chain(target))

    def t(
        self,
        key: str,
        lang: str | None = None,
        *,
        count: int | None = None,
        strict: bool = False,
        **kwargs: object,
    ) -> str:
        target = self._resolve_lang(lang)
        raw: Any = None
        used_lang = target
        for candidate in self._fallback_chain(target):
            raw = self._lookup_raw(key, candidate)
            if raw is not None:
                used_lang = candidate
                break

        if raw is None:
            if strict:
                raise MissingTranslationKeyError(key, target)
            return key

        if isinstance(raw, dict):
            selected = self._select_plural(raw, used_lang, count if count is not None else 1)
            if selected is None:
                if strict:
                    raise MissingTranslationKeyError(key, target)
                return key
            text = selected
        else:
            text = str(raw)

        format_args: dict[str, object] = dict(kwargs)
        if count is not None:
            format_args.setdefault("count", count)
        if format_args:
            try:
                return text.format(**format_args)
            except (KeyError, ValueError, IndexError):
                return text
        return text

    def get_namespace(self, namespace: str, lang: str | None = None) -> dict[str, Any]:
        target = self._resolve_lang(lang)
        merged: dict[str, Any] = {}
        for candidate in reversed(self._fallback_chain(target)):
            ns = self._load_namespace(candidate, namespace)
            if isinstance(ns, dict) and ns:
                merged = _deep_merge(merged, ns)
        return merged

    def get_catalog(self, lang: str | None = None) -> dict[str, str]:
        raw = self.get_namespace("common", lang)
        return {str(k): str(v) for k, v in raw.items()}

    def get_all_catalogs(self) -> dict[str, dict[str, str]]:
        return {lang: self.get_catalog(lang) for lang in self.supported_languages}

    def completion_stats(self, base_lang: str | None = None) -> dict[str, dict[str, Any]]:
        """Compute translation completion counts & percentages against `base_lang` (default `en`)."""
        with self._lock:
            if base_lang is None and self._completion_stats_cache is not None:
                return copy.deepcopy(self._completion_stats_cache)
            self._ensure_all()
        source = base_lang or (
            self.source_language if self.source_language in self._namespaces else self.default_language
        )
        base_namespaces = self._namespaces.get(source, {})
        base_flat_by_ns: dict[str, dict[str, str]] = {}
        for ns, data in sorted(base_namespaces.items()):
            flat: dict[str, str] = {}
            _flatten_entries(ns, data, flat)
            base_flat_by_ns[ns] = flat
        total_keys = sum(len(flat) for flat in base_flat_by_ns.values())

        stats: dict[str, dict[str, Any]] = {}
        for lang in self.supported_languages:
            other_namespaces = self._namespaces.get(lang, {})
            ns_stats: dict[str, dict[str, int]] = {}
            translated_total = 0
            for ns, base_flat in base_flat_by_ns.items():
                other_flat: dict[str, str] = {}
                if ns in other_namespaces:
                    _flatten_entries(ns, other_namespaces[ns], other_flat)
                done = sum(
                    1 for k in base_flat if isinstance(other_flat.get(k), str) and other_flat[k].strip()
                )
                ns_total = len(base_flat)
                ns_pct = round(done * 100 / ns_total) if ns_total else 100
                ns_stats[ns] = {"translated": done, "total": ns_total, "percent": ns_pct}
                translated_total += done
            overall_pct = round(translated_total * 100 / total_keys) if total_keys else 100
            stats[lang] = {
                "translated": translated_total,
                "total": total_keys,
                "percent": overall_pct,
                "namespaces": ns_stats,
            }
        if base_lang is None:
            with self._lock:
                self._completion_stats_cache = copy.deepcopy(stats)
        return stats

    def parity_errors(self, *, strict_all: bool = False) -> list[str]:
        """Validate keys & placeholders across languages.

        Official tiers (or all languages when *strict_all* is True) require 100% key coverage.
        Community tiers allow partial coverage while strictly rejecting unknown keys, empty values,
        and placeholder mismatches.
        """
        self._ensure_all()
        errors: list[str] = []
        base_lang = (
            self.source_language if self.source_language in self._namespaces else self.default_language
        )
        base_namespaces = self._namespaces.get(base_lang, {})
        for other_lang in self.supported_languages:
            if other_lang == base_lang:
                continue
            require_full = strict_all or other_lang in OFFICIAL_LANGUAGES or (
                LOCALE_METADATA.get(other_lang) is None
            )
            other_namespaces = self._namespaces.get(other_lang, {})
            all_ns = sorted(set(base_namespaces) | set(other_namespaces))
            for ns in all_ns:
                if ns not in base_namespaces:
                    errors.append(f"Namespace '{ns}' missing in '{base_lang}'")
                    continue
                if ns not in other_namespaces:
                    if require_full:
                        errors.append(f"Namespace '{ns}' missing in '{other_lang}'")
                    continue
                flat_base: dict[str, str] = {}
                flat_other: dict[str, str] = {}
                _flatten_entries(ns, base_namespaces[ns], flat_base, collapse_plurals=True)
                _flatten_entries(ns, other_namespaces[ns], flat_other, collapse_plurals=True)
                if require_full:
                    for missing in sorted(set(flat_base) - set(flat_other)):
                        errors.append(f"Key '{missing}' present in '{base_lang}' missing in '{other_lang}'")
                for extra in sorted(set(flat_other) - set(flat_base)):
                    errors.append(f"Key '{extra}' present in '{other_lang}' missing in '{base_lang}'")
                for shared in sorted(set(flat_base) & set(flat_other)):
                    if not flat_other[shared].strip():
                        errors.append(f"Empty translation for '{shared}' in '{other_lang}'")
                    sub_path = shared.split(".")[1:]
                    raw_base: Any = base_namespaces[ns]
                    raw_other: Any = other_namespaces[ns]
                    for part in sub_path:
                        raw_base = raw_base.get(part) if isinstance(raw_base, dict) else None
                        raw_other = raw_other.get(part) if isinstance(raw_other, dict) else None
                    if isinstance(raw_other, dict) and isinstance(raw_base, dict):
                        allowed_ph = {
                            p for val in raw_base.values() for p in _placeholders(str(val))
                        }
                        for form, variant in raw_other.items():
                            variant_str = str(variant)
                            if not variant_str.strip():
                                errors.append(f"Empty translation for '{shared}.{form}' in '{other_lang}'")
                            ph_variant = _placeholders(variant_str)
                            if form == "other" and form in raw_base:
                                ph_expected = _placeholders(str(raw_base[form]))
                                if ph_expected != ph_variant:
                                    errors.append(
                                        f"Placeholder mismatch for '{shared}.{form}': {base_lang}={sorted(ph_expected)} vs {other_lang}={sorted(ph_variant)}"
                                    )
                            elif not ph_variant.issubset(allowed_ph):
                                errors.append(
                                    f"Placeholder mismatch for '{shared}.{form}': {base_lang}={sorted(allowed_ph)} vs {other_lang}={sorted(ph_variant)}"
                                )
                    else:
                        ph_base = _placeholders(flat_base[shared])
                        ph_other = _placeholders(flat_other[shared])
                        if ph_base != ph_other:
                            errors.append(
                                f"Placeholder mismatch for '{shared}': {base_lang}={sorted(ph_base)} vs {other_lang}={sorted(ph_other)}"
                            )
        return errors
