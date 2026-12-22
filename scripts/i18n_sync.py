#!/usr/bin/env python3
"""Locale catalog management & validation CLI (`stats`, `check`, `init`).

Runs using Python's standard library only so CI and contributors can validate
`animelab/locales/` without heavy setup.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from animelab.i18n import JsonTranslationCatalog, LOCALE_METADATA, SOURCE_LANGUAGE, SUPPORTED_LANGUAGES  # noqa: E402
from animelab.i18n.catalog import _flatten_entries  # noqa: E402

_LITERAL_ESC_RE = re.compile(r"\{\s*'[^']*'\s*\}")
_IDENT_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


def _check_vue_i18n_syntax(message: str) -> str | None:
    """Verify balanced braces and ensure `@`, `|`, `{`, `}` are properly escaped for vue-i18n."""
    if not message:
        return "empty string"
    stripped = _LITERAL_ESC_RE.sub("", message)
    stripped = _IDENT_PLACEHOLDER_RE.sub("", stripped)
    for bad in ("{", "}", "|", "@"):
        if bad in stripped:
            return f"unescaped vue-i18n special character {bad!r} in {message!r}"
    return None


def _cmd_stats() -> int:
    catalog = JsonTranslationCatalog()
    stats = catalog.completion_stats()
    header = f"{'Code':<10} {'Native Name':<22} {'Tier':<10} {'Dir':<4} {'Translated':<14} {'%'}"
    print(header)
    print("-" * len(header))
    for code in SUPPORTED_LANGUAGES:
        meta = LOCALE_METADATA.get(code)
        entry = stats.get(code, {})
        translated = entry.get("translated", 0)
        total = entry.get("total", 0)
        pct = entry.get("percent", 0)
        native = meta.native_name if meta else code
        tier = meta.tier if meta else "unknown"
        direction = meta.dir if meta else "ltr"
        print(f"{code:<10} {native:<22} {tier:<10} {direction:<4} {f'{translated}/{total}':<14} {pct}%")
    return 0


def _cmd_check(lang: str | None, strict_all: bool) -> int:
    manifest_path = ROOT / "animelab" / "locales" / "manifest.json"
    errors: list[str] = []
    if not manifest_path.is_file():
        print(f"ERROR: Missing manifest file: {manifest_path}", file=sys.stderr)
        return 1

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"ERROR: Invalid manifest.json: {exc}", file=sys.stderr)
        return 1

    if not isinstance(manifest.get("languages"), list) or not manifest["languages"]:
        print("ERROR: manifest.json must define a non-empty 'languages' array", file=sys.stderr)
        return 1

    target_langs = [lang] if lang else list(SUPPORTED_LANGUAGES)
    for code in target_langs:
        if code not in LOCALE_METADATA:
            errors.append(f"Language '{code}' is not declared in manifest.json")
            continue
        lang_dir = ROOT / "animelab" / "locales" / code
        if not lang_dir.is_dir():
            errors.append(f"Locale directory missing for '{code}': {lang_dir}")
            continue
        for json_file in sorted(lang_dir.glob("*.json")):
            try:
                raw = json.loads(json_file.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                errors.append(f"Invalid JSON in {json_file.relative_to(ROOT)}: {exc}")
                continue
            if not isinstance(raw, dict):
                errors.append(f"Root must be a JSON object in {json_file.relative_to(ROOT)}")
                continue
            flat: dict[str, str] = {}
            _flatten_entries(json_file.stem, raw, flat)
            for key, text in flat.items():
                syntax_err = _check_vue_i18n_syntax(text)
                if syntax_err:
                    errors.append(f"{code} {key}: {syntax_err}")

    catalog = JsonTranslationCatalog()
    for err in catalog.parity_errors(strict_all=strict_all):
        if not lang or f"'{lang}'" in err:
            errors.append(err)

    if errors:
        print(f"Found {len(errors)} i18n error(s):", file=sys.stderr)
        for item in errors[:50]:
            print(f"  - {item}", file=sys.stderr)
        if len(errors) > 50:
            print(f"  ... and {len(errors) - 50} more", file=sys.stderr)
        return 1

    scope = lang or f"all {len(target_langs)} languages"
    mode = "strict" if strict_all else "official-strict + community-partial"
    print(f"i18n check passed for {scope} ({mode}).")
    return 0


def _cmd_init(code: str, native_name: str, direction: str, tier: str) -> int:
    locales_root = ROOT / "animelab" / "locales"
    manifest_path = locales_root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    source_dir = locales_root / (manifest.get("sourceLanguage") or SOURCE_LANGUAGE)
    target_dir = locales_root / code

    target_dir.mkdir(parents=True, exist_ok=True)
    created = 0
    for src_file in sorted(source_dir.glob("*.json")):
        dst_file = target_dir / src_file.name
        if not dst_file.exists():
            dst_file.write_text(src_file.read_text(encoding="utf-8"), encoding="utf-8")
            created += 1

    existing = {item.get("code") for item in manifest.get("languages", []) if isinstance(item, dict)}
    if code not in existing:
        manifest["languages"].append(
            {
                "code": code,
                "nativeName": native_name,
                "dir": direction,
                "fallback": ["en", "fr"],
                "tier": tier,
                "aliases": [],
            }
        )
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"Added '{code}' ({native_name}) to manifest.json.")
    print(f"Initialized {created} locale file(s) under {target_dir.relative_to(ROOT)}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AnimeLab i18n catalog CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("stats", help="Show translation coverage statistics")

    p_check = sub.add_parser("check", help="Validate locale JSON syntax, vue-i18n escapes, and key parity")
    p_check.add_argument("--lang", help="Validate only a specific language code")
    p_check.add_argument(
        "--strict-all",
        action="store_true",
        help="Require 100%% key coverage for community languages as well as official ones",
    )

    p_init = sub.add_parser("init", help="Scaffold a new locale directory from the English source")
    p_init.add_argument("code", help="BCP-47 language code (e.g. 'pl', 'ko', 'id')")
    p_init.add_argument("--native-name", required=True, help="Native display name (e.g. 'Polski')")
    p_init.add_argument("--dir", choices=("ltr", "rtl"), default="ltr")
    p_init.add_argument("--tier", choices=("official", "community"), default="community")

    args = parser.parse_args(argv)
    if args.command == "stats":
        return _cmd_stats()
    if args.command == "check":
        return _cmd_check(args.lang, args.strict_all)
    if args.command == "init":
        return _cmd_init(args.code, args.native_name, args.dir, args.tier)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
