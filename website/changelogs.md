---
title: Changelogs
description: Release history and changelogs for AnimeLab across Android, Windows, Linux, macOS, and Docker.
---

# Changelogs

All official releases and SHA-256 checksums are published on [GitHub Releases](https://github.com/loeuf237/animelab/releases).

## v0.3.2 — Progressive Android Boot & Instant SPA Shell

*2026-11-26 · [GitHub Release](https://github.com/loeuf237/animelab/releases/tag/v0.3.2) · [Compare v0.3.1...v0.3.2](https://github.com/loeuf237/animelab/compare/v0.3.1...v0.3.2) · [SHA256SUMS.txt](https://github.com/loeuf237/animelab/releases/download/v0.3.2/SHA256SUMS.txt)*

### Highlights

- **Progressive Python Engine Boot (Android & Backend):**
  - Decoupled Stage 0 startup dependencies (`sqlite_conn`, `request_origin`, `version_info`) and converted `models`, `routers`, and `services` packages to PEP 562 lazy exports.
  - Deferred OpenAPI schema generation and cached per-route `TypeAdapter` instances in `ContractRoute`.
  - Added staged ASGI routing (`ANIMELAB_PROGRESSIVE_BOOT=1`, `/api/engine/readiness`) with serialized SQLite WAL initialization for concurrent startup safety.
  - **Local Python 3.13 benchmark (5-run median):** loaded modules cut from `794` → `538`, import time cut by **63.9%** (`2168 ms` → `784 ms`), and first startup time cut by **47.2%** (`2083 ms` → `1101 ms`).
- **Instant Android SPA Shell Before `Python.start()`:**
  - Bundled the Vue 3 SPA directly inside Android `assets/spa/` and intercepted static asset requests via `SpaAssetInterceptor` so the UI renders in ~1.4–2.6 s on emulators while the local Python engine warms up in parallel.
  - Added `EngineHost` loopback readiness probing and `AnimeLabAndroid.getEngineState()` / `animelab:engine-ready` coordination.
- **Non-Blocking Returning-User Startup:** Returning users enter their library immediately without waiting for remote update checks; update notices appear asynchronously via a notification banner.

---

## v0.3.1 — Reliable In-App Updater (Android & Desktop)

*2026-11-25 · [GitHub Release](https://github.com/loeuf237/animelab/releases/tag/v0.3.1) · [Compare v0.3.0...v0.3.1](https://github.com/loeuf237/animelab/compare/v0.3.0...v0.3.1) · [SHA256SUMS.txt](https://github.com/loeuf237/animelab/releases/download/v0.3.1/SHA256SUMS.txt)*

- **Android self-update fix:** Exposed JNI updater bridges on `ExtensionBridge`, launched Android system installers (`ACTION_VIEW` via `FileProvider` / `PackageInstaller`) from the foreground `Activity` to avoid Android 10–15 background launch blocks, exposed `app-updates/` paths in `file_paths.xml`, and added live state tracking (`permission_required`, `waiting_user`, `installed`).
- **Desktop self-update fix:** Preserved relative symlinks when extracting `.tar.gz`/`.zip` archives, sanitized inherited PyInstaller environment variables before relaunch, and handled `--launch --replace-instance` handoff cleanly.
- **UI clarity:** Added explicit action buttons (`Open Installer`, `Allow Installation`, `Retry Installation`, `Launch New Version`) in startup and Settings.

---

## v0.3.0 — French-Stream, External Players, Offline Details & Extension Fixes

*2026-11-25 · [GitHub Release](https://github.com/loeuf237/animelab/releases/tag/v0.3.0) · [Compare v0.2.0...v0.3.0](https://github.com/loeuf237/animelab/compare/v0.2.0...v0.3.0)*

- **Native French-Stream source:** Automatic mirror discovery, series & film scraping, and hoster resolution alongside VoirAnime, AnimePahe, and French-Manga.
- **External Media Players (`#49`):** Play local or streamed episodes in `mpv`, `VLC`, custom players, or Android `ACTION_VIEW` intents with `FileProvider` URI sharing.
- **Offline SQLite Library Details:** Mihon-style local persistence for anime details and cover artwork, plus fixed local playback on Desktop disk and Android SAF/MediaStore `content://` range streams.
- **Android Seanime JS Bridge & Aniyomi Compatibility:** Stabilized `SeanimeJsBridge`, fixed `FetchType.Seasons`, v16 `getHosterList`, Jsoup selector translation, and `APIOnlyExtensionError` reporting across 15+ audited extensions.
- **Mihon-Style Isolated WebView Verification:** Dedicated `VerificationActivity` on Android and GTK3/WebKit2GTK / WebView2 / Chromium `--app` verification windows on Desktop.

---

## v0.2.0 — First Major Release

*2026-11-23 · [GitHub Release](https://github.com/loeuf237/animelab/releases/tag/v0.2.0) · [SHA256SUMS.txt](https://github.com/loeuf237/animelab/releases/download/v0.2.0/SHA256SUMS.txt)*

- **In-app release checks & SHA-256 verification** across Stable and Beta update channels.
- **Reworked Dark & Light Hero Card** with blurred ambient backdrop across all 5 palettes.
- **Anime-Sama `lien:` / `epsJeton` / `/api/lien.php`** episode database resolver & Bot-Guard-compatible Codeberg repository imports.
- **Strict VF / VOSTFR / VO edition isolation** and multi-season resolution fixes.
