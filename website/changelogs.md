---
title: Changelogs
description: Release history and changelogs for AnimeLab across Android, Windows, Linux, macOS, and Docker.
---

# Changelogs

All official releases, `SHA256SUMS.txt` digests, and Ed25519 signatures (`SHA256SUMS.txt.sig`) are published on [GitHub Releases](https://github.com/loeuf237/animelab/releases).

## v2.0.0 — Hybrid Desktop Anikku Engine, Decoupled Core & Multi-Track MKV Player

*2026-12-26 · [GitHub Release](https://github.com/loeuf237/animelab/releases/tag/v2.0.0) · [Compare v1.0.0...v2.0.0](https://github.com/loeuf237/animelab/compare/v1.0.0...v2.0.0) · [SHA256SUMS.txt](https://github.com/loeuf237/animelab/releases/download/v2.0.0/SHA256SUMS.txt)*

### Highlights

- **Hybrid Desktop Anikku Engine & On-Demand JVM Runtime (`0 MB` bundled by default):**
  - Pure-Python REST JSON & GraphQL interpreter with DEX schema decoding for zero-JVM execution of API-based Anikku extensions.
  - Optional on-demand Desktop JVM runtime (`desktop-extension-runtime`) prioritizing your **system Java 17+** first, or installing a lightweight bridge (~20 MB) / minimal `jlink` JRE (~45 MB total) in one click with instant hot-reload and Android parity.
- **Decoupled Core, Android `Core` Edition & Signed OTA Extension Updates:**
  - Separated external extension repositories from the core application repository.
  - Added **Android `Core`** (`AnimeLab-v2.0.0-Android-core-arm64.apk`) with the Anikku runtime and **zero bundled repositories**, alongside `Full` and `Standard`.
  - In-app OTA extension updates without reinstalling AnimeLab, plus automatic companion extractor installation.
- **Native Multi-Track MKV Player & 1DM-Style Android Notifications:**
  - Native multi-audio and embedded MKV subtitle switching in the built-in player on Desktop (now default) and Android (including direct SAF `content://` reads without copying).
  - Local-first playback when launching already-downloaded episodes from Anime Detail.
  - Compact per-task Android download notifications with progress, ETA, pause/cancel, and Pause All.
- **Android Runtime & Verification Upgrades:**
  - Loopback `HttpServer` lifecycle support, concurrent hoster resolution, hardened Android WebView cookie capture, embedded V8 JS bridge support, and clean *Coming soon* handling for torrent extensions.

---

## v1.0.0 — Material 3 Redesign, Offline Cache & Python 3.15 Modernization

*2026-12-24 · [GitHub Release](https://github.com/loeuf237/animelab/releases/tag/v1.0.0) · [Compare v0.5.0...v1.0.0](https://github.com/loeuf237/animelab/compare/v0.5.0...v1.0.0) · [SHA256SUMS.txt](https://github.com/loeuf237/animelab/releases/download/v1.0.0/SHA256SUMS.txt)*

- **Anikku-Inspired Material 3 UI & 7 Color Palettes:** Unified **Explore** view, redesigned Anime Detail hero, compact Flux history, swipe-to-dismiss mobile bottom sheets, pull-to-refresh, and long-press library actions.
- **Queue Prioritization & Separate-Audio HLS Muxing:** `⋮` series priority menu, automatic separate-audio muxing in `ORIGINAL` mode, and improved offline library/detail cover caching.
- **In-App Android Verification WebView:** Redesigned Material 3 toolbar with cookie reset, navigation controls, and persistent verification session support.

---

## v0.3.2 — Progressive Android Boot & Instant SPA Shell

*2026-11-26 · [GitHub Release](https://github.com/loeuf237/animelab/releases/tag/v0.3.2) · [Compare v0.3.1...v0.3.2](https://github.com/loeuf237/animelab/compare/v0.3.1...v0.3.2)*

- **Progressive Python Engine Boot:** PEP 562 lazy exports, deferred OpenAPI generation, and staged ASGI readiness (`/api/engine/readiness`) — cutting loaded modules from `794` → `538`, import time by **63.9%** (`2168 ms` → `784 ms`), and first startup time by **47.2%** (`2083 ms` → `1101 ms`).
- **Instant Android SPA Shell:** Bundled the Vue 3 SPA inside Android `assets/spa/` (`SpaAssetInterceptor`) so the UI renders immediately while Python warms up in the background.

---

## v0.2.0 – v0.3.1 — Foundations: External Players, Offline SQLite Details & Verified Updaters

*2026-11-23 – 2026-11-25*

- External media player handoff (`mpv`, `VLC`, Android `ACTION_VIEW` via `FileProvider`), offline SQLite series details & cover caching, isolated WebView verification windows, strict `VF`/`VOSTFR`/`VO` edition isolation, and SHA-256 verified in-app updates.
