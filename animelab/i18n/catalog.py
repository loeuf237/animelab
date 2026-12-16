"""JSON-backed shared translation catalog with namespace lookup, plurals, and parity checks."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import re
import sys
from typing import Any

from animelab.i18n.locale import DEFAULT_LANGUAGE, SUPPORTED_LANGUAGES, current_lang
from animelab.i18n.protocol import MissingTranslationKeyError

_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")


def resolve_locales_dir() -> Path:
    """Locate the bundled `animelab/locales` directory in source or PyInstaller builds."""
    direct = Path(__file__).resolve().parents[1] / "locales"
    if direct.is_dir():
        return direct
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = Path(meipass) / "animelab" / "locales"
        if bundled.is_dir():
            return bundled
    return direct


def _flatten_entries(prefix: str, node: object, out: dict[str, str]) -> None:
    if isinstance(node, str):
        out[prefix] = node
        return
    if isinstance(node, dict):
        for child_key, child_val in node.items():
            full_key = f"{prefix}.{child_key}" if prefix else str(child_key)
            _flatten_entries(full_key, child_val, out)


def _placeholders(template: str) -> set[str]:
    return set(_PLACEHOLDER_RE.findall(template))


class JsonTranslationCatalog:
    """Loads shared JSON locale namespaces (`fr`, `en`) and implements `TranslationCatalog`."""

    def __init__(
        self,
        locales_dir: Path | None = None,
        *,
        supported_languages: tuple[str, ...] = SUPPORTED_LANGUAGES,
        default_language: str = DEFAULT_LANGUAGE,
    ) -> None:
        self.locales_dir = locales_dir or resolve_locales_dir()
        self.supported_languages = supported_languages
        self.default_language = default_language
        self._namespaces: dict[str, dict[str, dict[str, Any]]] = self._load_all()

    def _load_all(self) -> dict[str, dict[str, dict[str, Any]]]:
        loaded: dict[str, dict[str, dict[str, Any]]] = {}
        for lang in self.supported_languages:
            lang_dir = self.locales_dir / lang
            ns_map: dict[str, dict[str, Any]] = {}
            if lang_dir.is_dir():
                for file_path in sorted(lang_dir.glob("*.json")):
                    raw = json.loads(file_path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        ns_map[file_path.stem] = raw
            loaded[lang] = ns_map
        return loaded

    def _resolve_lang(self, lang: str | None) -> str:
        if lang and lang in self.supported_languages:
            return lang
        return current_lang(self.default_language)

    def _lookup_raw(self, key: str, lang: str) -> Any:
        ns_map = self._namespaces.get(lang, {})
        if "." in key:
            namespace, remainder = key.split(".", 1)
            if namespace in ns_map:
                node: Any = ns_map[namespace]
                for part in remainder.split("."):
                    if isinstance(node, dict) and part in node:
                        node = node[part]
                    else:
                        node = None
                        break
                if node is not None:
                    return node

        common = ns_map.get("common", {})
        if key in common:
            return common[key]
        normalized = key.replace(".", "_")
        if normalized in common:
            return common[normalized]
        return None

    def _select_plural(self, entry: dict[str, Any], lang: str, count: int) -> str | None:
        if count == 0 and isinstance(entry.get("zero"), str):
            return str(entry["zero"])
        is_one = (count in (0, 1)) if lang == "fr" else (count == 1)
        form = "one" if is_one else "other"
        candidate = entry.get(form) or entry.get("other") or entry.get("one")
        return str(candidate) if isinstance(candidate, str) else None

    def has_key(self, key: str, lang: str | None = None) -> bool:
        target = self._resolve_lang(lang)
        return self._lookup_raw(key, target) is not None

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
        raw = self._lookup_raw(key, target)
        used_lang = target
        if raw is None and target != self.default_language:
            raw = self._lookup_raw(key, self.default_language)
            used_lang = self.default_language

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
        ns = self._namespaces.get(target, {}).get(namespace)
        if ns is None:
            ns = self._namespaces.get(self.default_language, {}).get(namespace, {})
        return copy.deepcopy(ns)

    def get_catalog(self, lang: str | None = None) -> dict[str, str]:
        target = self._resolve_lang(lang)
        raw = self._namespaces.get(target, {}).get("common")
        if raw is None:
            raw = self._namespaces.get(self.default_language, {}).get("common", {})
        return {str(k): str(v) for k, v in raw.items()}

    def get_all_catalogs(self) -> dict[str, dict[str, str]]:
        return {lang: self.get_catalog(lang) for lang in self.supported_languages}

    def parity_errors(self) -> list[str]:
        """Validate namespace, key, and placeholder parity across all supported languages."""
        errors: list[str] = []
        base_lang = self.default_language
        base_namespaces = self._namespaces.get(base_lang, {})
        for other_lang in self.supported_languages:
            if other_lang == base_lang:
                continue
            other_namespaces = self._namespaces.get(other_lang, {})
            all_ns = sorted(set(base_namespaces) | set(other_namespaces))
            for ns in all_ns:
                if ns not in base_namespaces:
                    errors.append(f"Namespace '{ns}' missing in '{base_lang}'")
                    continue
                if ns not in other_namespaces:
                    errors.append(f"Namespace '{ns}' missing in '{other_lang}'")
                    continue
                flat_base: dict[str, str] = {}
                flat_other: dict[str, str] = {}
                _flatten_entries(ns, base_namespaces[ns], flat_base)
                _flatten_entries(ns, other_namespaces[ns], flat_other)
                for missing in sorted(set(flat_base) - set(flat_other)):
                    errors.append(f"Key '{missing}' present in '{base_lang}' missing in '{other_lang}'")
                for extra in sorted(set(flat_other) - set(flat_base)):
                    errors.append(f"Key '{extra}' present in '{other_lang}' missing in '{base_lang}'")
                for shared in sorted(set(flat_base) & set(flat_other)):
                    ph_base = _placeholders(flat_base[shared])
                    ph_other = _placeholders(flat_other[shared])
                    if ph_base != ph_other:
                        errors.append(
                            f"Placeholder mismatch for '{shared}': {base_lang}={sorted(ph_base)} vs {other_lang}={sorted(ph_other)}"
                        )
        return errors
