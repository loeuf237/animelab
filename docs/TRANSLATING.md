# Contributing Translations to AnimeLab

Thank you for helping make **AnimeLab** accessible in more languages!

All interface, desktop launcher, and structured error texts live in plain UTF-8 JSON files under `animelab/locales/`, managed through a single manifest: [`animelab/locales/manifest.json`](../animelab/locales/manifest.json).

- **Source language:** `en` (`animelab/locales/en/*.json`)
- **Official reference languages:** `fr`, `en` (100% key coverage enforced by CI)
- **Community languages:** `es`, `pt-BR`, `ar`, `de`, `it`, `ru`, `ja`, `zh-Hans` (partial coverage falls back cleanly `lang → en → fr`)

---

## Option A — Translate in Your Browser (Weblate / Crowdin)

Non-technical contributors do not need Git or Python:

1. Open the configured **Hosted Weblate** or **Crowdin** project linked from the AnimeLab repository (see [`crowdin.yml`](../crowdin.yml) at the repository root for CrowdIn mapping, or use Weblate file masks `animelab/locales/*/ui.json`, `animelab/locales/*/common.json`, `animelab/locales/*/desktop.json`, and `animelab/locales/*/errors.json` with `en` as base language).
2. Pick a target language and select untranslated or fuzzy strings.
3. Keep placeholders and formatting tags intact, save, and changes are synced back to GitHub via Pull Request.

---

## Option B — Translate via GitHub Pull Request

### 1. Check current translation coverage

```bash
python3 scripts/i18n_sync.py stats
```

### 2. Improve an existing language

Edit the JSON files under `animelab/locales/<code>/`:
- `ui.json` — main Vue interface labels & hints
- `common.json` — navigation tabs, notifications, and pluralized strings
- `errors.json` — structured API error categories & codes
- `desktop.json` — native desktop launcher window labels

### 3. Add a brand-new language

Run the scaffold helper (using standard Python 3 only):

```bash
python3 scripts/i18n_sync.py init pl --native-name "Polski" --dir ltr --tier community
```

This creates `animelab/locales/pl/` seeded from `en/` and registers the entry in `animelab/locales/manifest.json`. Zero Python or TypeScript source code changes are needed.

> Tip: For right-to-left (RTL) languages such as Arabic, Hebrew, or Persian, pass `--dir rtl`.

### 4. Validate before committing

Always run the validator:

```bash
python3 scripts/i18n_sync.py check --lang <code>
# Or enforce 100% coverage for every key:
python3 scripts/i18n_sync.py check --lang <code> --strict-all
```

GitHub Actions automatically runs `scripts/i18n_sync.py check` on every Pull Request.

---

## Rules for Translators

1. **Keep placeholders exact:**
   - Named placeholders like `{p0}`, `{p1}`, `{domain}`, `{count}`, `{code}`, `{path}`, `{version}` **must remain identical** in spelling and braces.
   - Example: `"Coverage: {p0}%"` → `"Cobertura: {p0}%"` (do **not** translate `{p0}`).
2. **Respect `vue-i18n` escaped special characters:**
   - Characters `{`, `}`, `|`, and `@` are syntax tokens in `vue-i18n`. When they appear literally in a string, preserve the single-quote brace escaping: `{'{'}`, `{'}'}`, `{'|'}`, `{'@'}`. Never introduce bare `{`, `}`, `|`, or `@`.
3. **Glossary of Anime & Platform Terms (leave untouched unless a standard local term applies):**
   - `AnimeLab`, `Aniyomi`, `Tachiyomi`, `Seanime`, `OpenSubtitles`, `WebView`, `HLS`, `MP4`, `MKV`, `H.264`, `HEVC`, `ASS`, `SRT`, `VTT`, `SAF`, `MediaStore`, `VF` *(French dub)*, `VOSTFR` *(Japanese audio + French subs)*, `RAW`.
4. **CLDR Plurals (`common.json` & `errors.json`):**
   - AnimeLab automatically applies CLDR plural rules per locale on both Python (`animelab/i18n/catalog.py`) and the Vue frontend (`Intl.PluralRules`). Keep plural objects matching the English leaf structure.
