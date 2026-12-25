---
name: animelab-release-process
description: Prepare, validate, tag, and publish unified AnimeLab releases across Windows, Linux, macOS, and Android. Use when asked to bump version numbers, prepare release notes, update README downloads, publish a `vX.Y.Z` GitHub release, or optionally scan/submit Android releases to VirusTotal and Google Play Protect.
---

# AnimeLab Cross-Platform Release Runbook

Follow these exact steps to prepare and publish a unified `vX.Y.Z` release without triggering CI gate failures or slow macOS builds.

## 1. Version Bump & Notes Checklist

Update the version string across every release-validated file (and `versionCode` for Android):
1. `animelab/__init__.py` (`__version__`)
2. `pyproject.toml` (`version`) → then run `uv lock` so `uv run --locked` passes in CI
3. `frontend/package.json` & `frontend/package-lock.json` (`"version"`)
4. `android/app/build.gradle.kts` (increment `versionCode`, update `versionName`)
5. `animelab/static/sw.js` (`CACHE_NAME = "animelab-cache-vX.Y.Z-1"`)
6. `.github/workflows/release-desktop.yml` (`tag_name.default: vX.Y.Z`) & `.github/workflows/release-android.yml` (`tag_name.default: android-vX.Y.Z`)
7. Create `docs/releases/vX.Y.Z.md` with `# AnimeLab vX.Y.Z` header and required `## Changes` + `## Downloads` sections, then validate:
   ```bash
   RELEASE_TAG=vX.Y.Z uv run --locked python scripts/desktop_release.py release-info
   rm -rf build/release-notes.md
   ```
8. Update `README.md` and `README.fr.md` (badges, latest version, What's New summary, Downloads table/anchors).

## 1.5. Mandatory `animelab-sources` Merge & 3-Flavor Android Policy

- Official AnimeLab sources & extractors live in the dedicated signed repository `loeuf237/animelab-sources` (branch `repo`).
- **Desktop (`Windows`, `Linux`, `macOS`)**, **Android `full`**, and **Android `standard`** releases MUST automatically run `python scripts/sync_release_extensions.py` before packaging so the latest Ed25519-signed extensions are merged into `animelab/sources_catalog/`. Both `.github/workflows/release-desktop.yml` and `.github/workflows/release-android.yml` enforce this, and `scripts/android_release.py --require-bundled-extensions` fails the build if `bundle_meta.json` is missing.
- **Android `core`** (store/donation-friendly clean flavor) MUST be built **before** `sync_release_extensions.py` with `-Panimelab.excludeBundledExtensions=true` and validated with `scripts/android_release.py --flavor core`:
  - Includes the Anikku APK extension runtime (`EXTENSION_RUNTIME_ENABLED = true`)
  - Zero files under `animelab/sources_catalog/`
  - Zero preconfigured extension repositories (`default_repositories()` returns `[]`) and zero hardcoded third-party site/hoster/repository URLs anywhere in the core codebase.
- After running `scripts/sync_release_extensions.py` locally, always clean gitignored bundled files while preserving `.gitkeep` before committing or running unit tests:
  ```bash
  find animelab/sources_catalog -mindepth 1 ! -name '.gitkeep' -exec rm -rf {} +
  ```

## 2. Pre-PR Local Verification

Run before committing:
```bash
cd frontend && npm run lint && npm run typecheck && npm test && npm run build && cd ..
uv run --locked ruff check .
uv run --locked python -m mypy
uv run --locked python scripts/i18n_sync.py check --strict-all
uv run --locked python scripts/check.py python -k "test_release_tools or test_desktop_admin or test_lazy_boot_invariants"
```
If Android code, `frontend/dist`, or packaged Python files changed, also run the `waydroid-android-testing` skill locally before opening the PR.

## 3. Staging Discipline & PR Merge

- Stage **explicitly** only the intended release files (`git add -- ...`). Never stage stray untracked workspace artifacts (`android/quickjs-compat/.cxx/`, `skills/`, `tests/test_extractors_base.py`, `build/`, `dist/`).
- Open a PR against `main`, wait for all PR checks (`gh pr checks <pr> --watch --interval 15`), and squash-merge into `main`.

## 4. Mandatory `CI (push)` Gate Before Tagging

`release-desktop.yml`'s `publish` job verifies that the `CI` workflow (`name == "CI"`, `event == "push"`) completed with `conclusion == "success"` on the **exact commit SHA** pointed to by tag `vX.Y.Z`.
1. Pull `main` and capture the exact SHA:
   ```bash
   git checkout main && git pull origin main
   RELEASE_SHA=$(git rev-parse HEAD)
   gh run list --workflow=ci.yml --commit "$RELEASE_SHA" --event push --json databaseId,status,conclusion,url
   ```
2. Wait until that run passes (`gh run watch <run-id> --exit-status`). **Never push the release tag before this finishes.**

## 5. Tagging, Monitoring & Verification

1. Create and push the annotated tag:
   ```bash
   git tag -a vX.Y.Z -m "AnimeLab vX.Y.Z"
   git push origin vX.Y.Z
   ```
2. Watch `release-desktop.yml`:
   - Keep `macOS media tools` on SHA256-verified static binaries (never revert to `brew install ffmpeg`, which builds from source on Intel runners; fetch via `curl`, as `ffmpeg.martin-riedl.de` rejects Python `urllib` with HTTP 403).
3. Verify the published non-draft release and all assets (`AnimeLab-vX.Y.Z-Android-arm64.apk`, `AnimeLab-vX.Y.Z-Android-core-arm64.apk`, `AnimeLab-vX.Y.Z-Android-standard-arm64.apk`, `AnimeLab-vX.Y.Z-Desktop-Windows-x64.zip`, `AnimeLab-vX.Y.Z-Linux-x64.tar.gz`, `AnimeLab-vX.Y.Z-macOS-arm64-UNTESTED.zip`, `AnimeLab-vX.Y.Z-macOS-x64-UNTESTED.zip`, build-info JSONs, `SHA256SUMS.txt`, `SHA256SUMS.txt.sig`):
   ```bash
   gh release view vX.Y.Z --json url,tagName,isDraft,isPrerelease,assets --jq '{url, tagName, isDraft, assets: [.assets[].name]}'
   ```
4. Refresh roadmap issue `#12` (`Post-vX.Y.Z`) if appropriate.

## 6. Optional Post-Release: VirusTotal Scan & Google Play Protect Submission

**Strictly optional:** Never run or block a release on this step automatically. After publishing `vX.Y.Z`, ask the user if they want to perform the VirusTotal binary scan and prepare the Google Play Protect submission (unless already explicitly requested).

1. **Download & verify the published APK:**
   ```bash
   mkdir -p /tmp/animelab-release-vX.Y.Z
   gh release download vX.Y.Z -p "AnimeLab-vX.Y.Z-Android-arm64.apk" -p "SHA256SUMS.txt" --dir /tmp/animelab-release-vX.Y.Z --clobber
   (cd /tmp/animelab-release-vX.Y.Z && sha256sum -c SHA256SUMS.txt --ignore-missing)
   ```
   Capture `APK_SHA256` (`sha256sum /tmp/animelab-release-vX.Y.Z/AnimeLab-vX.Y.Z-Android-arm64.apk`) and `versionCode` from `android/app/build.gradle.kts`.

2. **VirusTotal binary scan (file, NOT URL):**
   - If `VT_API_KEY` is set in the environment: check `GET https://www.virustotal.com/api/v3/files/$APK_SHA256`; if HTTP 404, request a large-file upload URL via `GET https://www.virustotal.com/api/v3/files/upload_url` (APK is >32 MB), upload the APK, and wait for the analysis summary (`0 / N` clean).
   - Otherwise: give the user the local file path `/tmp/animelab-release-vX.Y.Z/AnimeLab-vX.Y.Z-Android-arm64.apk` to upload manually on `https://www.virustotal.com/` (remind them to scan the **file**, not the GitHub URL), then verify the detection URL `https://www.virustotal.com/gui/file/<APK_SHA256>/detection` shows `0 / N`.

3. **Prepare Google Play Protect Appeals submission:**
   - Always point to the English form URL with `?hl=en` (localized URLs redirect to the wrong generic `play.google.com/console/help` form):
     `https://support.google.com/googleplay/android-developer/contact/protectappeals?hl=en`
   - Read [references/play-protect-appeal-template.md](./references/play-protect-appeal-template.md) and output a ready-to-paste summary filled with `{{DEVELOPER_NAME}}` (default `AnimeLab` or the submitting maintainer's name/handle), `vX.Y.Z`, `versionCode`, `APK_SHA256`, VirusTotal report URL & score, and fixed signing cert SHA-256 `bdfde1d5b941680c8efb28f8692d894294762a9ad02292805457d5a82a3160b5`.

4. **Cleanup:** Remove `/tmp/animelab-release-vX.Y.Z` once the user confirms submission or no longer needs the downloaded APK.
