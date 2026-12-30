---
title: Why AnimeLab Exists (Engineering Notes)
description: The concrete problems behind AnimeLab v2.0.0, architectural decisions (Python 3.15 lazy boot, 0 MB-bundled Desktop JVM, Android SAF MKV), and honest current limitations.
---

# Why AnimeLab Exists

AnimeLab did not start as a marketing project. It started to solve three very specific daily frustrations:

1. **Offline viewing that actually works in airplane mode:** Streaming apps often break as soon as a connection drops, or bury downloaded videos inside private storage where other players cannot see them.
2. **Clean batch downloads with real multi-track MKV support:** Downloading a full season with separate `VF` / `VOSTFR` / `VO` editions, bandwidth limits, resumable queues, and FFmpeg subtitle/audio muxing without re-encoding video.
3. **One stack across phone, laptop, and home server:** Being able to run standalone on Android 10+ on the go, as a native Desktop app on Windows/Linux, or as a multi-user Docker server with private libraries at home — with the exact same Vue 3 interface and open-source **GPL-3.0** codebase.

## Architectural Tradeoffs Worth Explaining

### 1. Progressive Python 3.15 Lazy Boot & Instant Android SPA
Running a full Python + FastAPI + FFmpeg backend directly inside an Android APK (via Chaquopy) is convenient — zero PC server needed — but naive Python imports make cold launches sluggish.

Instead of pretending startup was fast, we measured and refactored Stage 0 startup:
- Converted `models`, `routers`, and `services` packages to **PEP 562 lazy exports** and deferred OpenAPI schema generation.
- Bundled the compiled Vue 3 SPA inside Android `assets/spa/` via `SpaAssetInterceptor` so the **Library** tab renders immediately while Python warms up asynchronously behind `/api/engine/readiness`.
- **Measured impact (5-run median):** loaded modules cut from **`794` → `538`**, import time cut by **`63.9%`** (`2168 ms` → `784 ms`), and first startup time cut by **`47.2%`** (`2083 ms` → `1101 ms`).

### 2. Hybrid Desktop Anikku Engine (0 MB JVM Bundled by Default)
Shipping a full Java runtime inside every Windows/Linux download bloats every package for users who never need it. On the other hand, pure-Python scraping cannot execute obfuscated Kotlin bytecode from every Anikku APK.

Our `v2.0.0` solution is a two-tier hybrid engine:
- **Tier 1 (0 MB extra):** Pure-Python HTML, AJAX, REST JSON, and GraphQL interpreter with DEX schema decoding.
- **Tier 2 (On-demand):** Optional `desktop-extension-runtime` that detects **system Java 17+** first (~20 MB bridge only) or downloads a minimal `jlink` JRE (~45 MB total) in one click with live hot-reload.

### 3. Direct Android SAF `content://` Multi-Track MKV Playback
On Android 10+, exported videos live in `Downloads/AnimeLab` or user-granted Storage Access Framework folders (`content://` URIs) and private working copies are deleted to avoid doubling storage usage. Instead of copying gigabytes back into private storage just to inspect MKV tracks, `MediaBridge.kt` translates SAF URIs directly for `FFmpegKit` (`getSafParameterForRead`) so multi-audio switching and embedded WebVTT subtitle extraction work straight from public storage.

### 4. Decoupled Core
Mixing third-party scraping targets into a core application repository creates maintenance churn and legal ambiguity. In `v2.0.0`, AnimeLab decoupled its core completely: the core repository ships zero hardcoded streaming sites, `Android Core` ships with zero bundled repositories, and anyone can verify the app cleanly using the Creative Commons [Open Animation Demo](/docs/guides/migrating#step-1-test-first-with-zero-external-repos-open-cc-by-demo).

## Honest Current Limitations

Rather than hiding rough edges, here is what is still unfinished in `v2.0.0`:

- **Unsigned Desktop binaries:** Windows and macOS packages are built in public GitHub Actions without paid commercial code-signing certificates yet, triggering SmartScreen / Gatekeeper warnings (verify every download via `SHA256SUMS.txt` + `SHA256SUMS.txt.sig`).
- **macOS builds are `UNTESTED` on real Apple hardware:** CI compiles `arm64` and `x64` `.app` bundles, but we need real Mac testers in [issue #55](https://github.com/loeuf237/animelab/issues/55) before removing the experimental tag.
- **Torrent & CloudStream extensions:** Torrent extensions are currently disabled (*Coming soon*), and CloudStream `.cs3` support is still on the roadmap ([#64](https://github.com/loeuf237/animelab/issues/64), [#65](https://github.com/loeuf237/animelab/issues/65)).
- **Google Play / App Store:** Android distribution currently focuses on signed **GitHub Releases + Obtainium** rather than app stores.

## Want to Help?

Bug reports, macOS hardware tests ([#55](https://github.com/loeuf237/animelab/issues/55)), translations, and PRs are all welcome. Start with our [First Contribution Guide](https://github.com/loeuf237/animelab/blob/main/docs/first-contribution.en.md), browse open `good first issue` tickets (`#51`, `#78`, `#62`), or join our [Discord Server](https://discord.gg/uSDV9xkV5R), [GitHub Discussions](https://github.com/loeuf237/animelab/discussions), and [Telegram Group](https://t.me/AnimeLabGroup).
