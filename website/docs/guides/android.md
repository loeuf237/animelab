---
title: Android Standalone App
description: Install and configure AnimeLab v2.0.0 on Android 10+ (ARM64) with embedded Python 3.15, multi-track MKV SAF playback, 1DM-style notifications, and Obtainium updates.
---

# Android Standalone App

AnimeLab for Android is a **fully standalone APK** (`ARM64`, **Android 10 / API 29+**, `targetSdk 36`). It runs its own embedded **Python 3.15**, **FastAPI**, and **FFmpeg/ffprobe** runtime directly on the device — no companion PC or Docker server is required.

## Installation & Choosing Your Edition

1. Download the `v2.0.0` APK matching your needs from the [Download](/download) page:
   - **Full (`Android-arm64.apk`)**: Embedded engine + isolated Anikku APK extension runtime.
   - **Standard (`Android-standard-arm64.apk`)**: Drops APK installation permissions for smoother Play Protect installs.
   - **Core (`Android-core-arm64.apk`)**: Clean build with the Anikku runtime and **zero** bundled repositories.
2. Open the APK and allow *Install unknown apps* if prompted. If Google Play Protect shows a warning for sideloaded open-source APKs, verify `SHA256SUMS.txt` and tap **More details → Install anyway** for this install only (never disable Play Protect globally).
3. Complete onboarding (theme, download folder, optional notifications).

::: tip Instant Launch & Lazy Boot
The Vue 3 SPA shell loads immediately from inside the APK (`SpaAssetInterceptor`) into **Library** while Python 3.15 and FastAPI boot progressively in the background.
:::

## Automatic Updates via Obtainium or In-App Updater

- **Obtainium (recommended):** Add `https://github.com/loeuf237/animelab` in [Obtainium](https://obtainium.imranr.dev/) with APK filter regex `AnimeLab-.*-Android-arm64\.apk` (or `-standard-` / `-core-`).
- **Built-in updater:** Downloads the release APK, verifies `SHA256SUMS.txt`, checks package identity (`com.animan.app`) and the fixed signing certificate (`bdfde1d5b941680c8efb28f8692d894294762a9ad02292805457d5a82a3160b5`), and launches Android's foreground installer safely.

## Storage, SAF Exports & 1DM-Style Notifications

- **Crash-safe working storage:** Active downloads, HLS segments, and SQLite metadata stay in private app storage during transfer.
- **Public library export:** Completed MKV/MP4 files and sidecar subtitles are atomically exported to **`Downloads/AnimeLab`** (`MediaStore`) or any folder granted via Android's **Storage Access Framework (SAF)**, freeing private storage automatically.
- **1DM-style compact notifications:** Monitor per-task speed, progress, ETA, and pause/cancel or *Pause All* actions straight from the notification shade.

## Multi-Track MKV Playback & External Players

- **Native multi-track MKV player:** Plays HLS streams and local `content://` SAF files with native **multi-audio switching** and **embedded MKV subtitle extraction** (read directly via SAF without copying the video).
- **Local-first launch:** Selecting an already-downloaded episode from a series page plays your local copy immediately.
- **External players (`MPV`, `VLC`, `MX Player`, etc.):** Hand off streamed URLs or `FileProvider` `content://` URIs and subtitles to your preferred Android media player.

## Aniyomi / Anikku & Seanime Extensions on Android

- **Aniyomi / Anikku APKs (`Full` & `Core`):** Executed inside an isolated `:extension-runtime` APK worker process with explicit signing-certificate / SHA-256 trust approval, loopback `HttpServer` support, concurrent hoster resolution, and `GatewayInterceptor` network mediation.
- **OTA extension updates:** Installed extensions update inside the app without reinstalling AnimeLab, with automatic companion video extractor installation when adding repositories in `Core`.
- **Seanime JS/TS:** Runs inside an isolated offscreen Android WebView JS bridge (`SeanimeJsBridge`).
- **Anti-bot verification:** Built-in Material 3 `VerificationActivity` (`✕`, `←`, `→`, `↻`, clear cookies, `Done`) captures session cookies cleanly and resumes searches or downloads automatically.
