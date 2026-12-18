---
name: animelab-release-process
description: Prepare, validate, tag, and publish unified AnimeLab releases across Windows, Linux, macOS, and Android. Use when asked to bump version numbers, prepare release notes, update README downloads, or publish a `v0.*` GitHub release.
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

## 2. Pre-PR Local Verification

Run before committing:
```bash
cd frontend && npm run lint && npm run typecheck && npm test && npm run build && cd ..
uv run --locked ruff check .
uv run --locked python -m mypy
uv run --locked python scripts/i18n_sync.py check --strict-all
uv run --locked python -m pytest tests/test_release_tools.py tests/test_desktop_admin.py tests/test_lazy_boot_invariants.py -q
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
3. Verify the published non-draft release and all assets (`Windows-x64.zip`, `Linux-x64.tar.gz`, `macOS-arm64-UNTESTED.zip`, `macOS-x64-UNTESTED.zip`, `Android-arm64.apk`, build-info JSONs, `SHA256SUMS.txt`, `SHA256SUMS.txt.sig`):
   ```bash
   gh release view vX.Y.Z --json url,tagName,isDraft,isPrerelease,assets --jq '{url, tagName, isDraft, assets: [.assets[].name]}'
   ```
4. Refresh roadmap issue `#12` (`Post-vX.Y.Z`) if appropriate.
