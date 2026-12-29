---
title: Migrating from Aniyomi, Anikku, Animiru, or Seanime
description: How to reuse your existing Aniyomi/Anikku repositories and Seanime JS/TS extensions in AnimeLab v2.0.0 across Desktop, Docker, and Android.
---

# Coming from Aniyomi, Anikku, Animiru, or Seanime?

You do not need to rebuild your extension setup from scratch to try AnimeLab. AnimeLab is built to work cleanly alongside existing **Aniyomi / Anikku / Animiru** `index.min.json` repositories and **Seanime** JavaScript/TypeScript marketplaces — on **Desktop**, **Docker**, and **Android**.

## Step 1: Test First With Zero External Repos (Open CC-BY Demo)

Want to verify MKV playback, multi-subtitle muxing, and offline downloads before adding any external repository?

1. Open **Extensions → Seanime** in AnimeLab.
2. Click **Load Open Demo** (or paste `https://getanimelab.pages.dev/demo/open-animation.json`).
3. Search for **`Sintel`**, **`Big Buck Bunny`**, **`Elephants Dream`**, or **`Tears of Steel`** (official Creative Commons Blender Foundation open movies) and test streaming, multi-language `.vtt` subtitles, and local MKV downloads immediately.

## Step 2: Import Your Aniyomi / Anikku / Animiru Repositories

1. Open **Extensions → Anikku**.
2. Paste one or multiple `index.min.json` repository URLs (AnimeLab supports concurrent multi-repo imports and preserves installed versions and custom recipes on refresh).
3. **On Android (`Full` or `Core`):** Install an extension APK and approve its signing certificate / SHA-256 fingerprint once. AnimeLab executes it inside the isolated `:extension-runtime` process.
4. **On Desktop & Docker (`Windows` / `Linux` / `macOS` / `Docker`):**
   - Pure HTML, AJAX, REST JSON, and GraphQL extensions run immediately in **Python 3.15** (**0 MB JVM bundled**).
   - For extensions requiring compiled Kotlin bytecode, click **Download lightweight JVM runtime** in **Desktop Launcher → Extensions** or **Extensions → Anikku** (uses your system **Java 17+** first, or installs a ~45 MB minimal `jlink` JRE on demand with instant hot-reload).

## Step 3: Import Your Seanime Marketplaces or Manifests

1. Open **Extensions → Seanime**.
2. Paste either a Seanime marketplace URL (`Main.json`), a `{ "urls": [...] }` repository, or a direct extension manifest `.json` URL.
3. Executable `onlinestream-provider` extensions run natively via **V8 (`mini-racer`)** on Desktop/Docker and via **Android WebView (`SeanimeJsBridge`)** on all Android editions (including `Standard` and `Core`).

## Honest Compatibility Matrix (`v2.0.0`)

| Feature | Android (`Full` / `Core`) | Android (`Standard`) | Desktop (`Windows` / `Linux`) | Docker / Self-Hosted |
| --- | --- | --- | --- | --- |
| **Aniyomi / Anikku APK extensions** | Native isolated worker | Disabled (no APK install perm) | Hybrid: Pure Python + optional on-demand JVM | Hybrid: Pure Python + optional JVM |
| **Seanime JS/TS (`onlinestream-provider`)** | `SeanimeJsBridge` | `SeanimeJsBridge` | Embedded V8 (`mini-racer`) | Embedded V8 (`mini-racer`) |
| **Multi-track MKV player & FFmpeg muxing** | Native (incl. SAF `content://`) | Native (incl. SAF `content://`) | Native (default player) | WebUI + FFmpeg muxing |
| **Torrent extensions** | Marked *Coming soon* | Marked *Coming soon* | Marked *Coming soon* | Marked *Coming soon* |
| **CloudStream (`.cs3`) extensions** | Roadmap ([#65](https://github.com/loeuf237/animelab/issues/65)) | — | Roadmap ([#64](https://github.com/loeuf237/animelab/issues/64)) | Roadmap ([#64](https://github.com/loeuf237/animelab/issues/64)) |

## Backups & Library Portability

- **Extension metadata backups:** AnimeLab already supports portable export/import of repository lists and extension identities without leaking session cookies or executable trust approvals.
- **Full library & backup migration (Roadmap):** Full portable backup export/import (including library, watch history, and settings) is tracked in [issue #46](https://github.com/loeuf237/animelab/issues/46), and cross-source series migration is tracked in [issue #47](https://github.com/loeuf237/animelab/issues/47).
- **Local media:** All downloaded episodes are standard MKV/MP4 files with optional Plex/Jellyfin naming, so your media folder stays interoperable with any player or server.
