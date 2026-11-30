---
title: Android Standalone App
description: Install and configure AnimeLab on Android 10+ (ARM64) with embedded Python engine, SAF storage export, external players, and in-app updates.
---

# Android Standalone App

AnimeLab for Android is a **fully standalone APK** (`ARM64`, **Android 10 / API 29+**). It runs its own embedded **Python 3.13**, **FastAPI**, and **FFmpeg/ffprobe** runtime locally on the device — no companion PC or Docker server is required.

## Installation

1. Download **`AnimeLab-v0.3.2-Android-arm64.apk`** from the [Download](/download) page.
2. Open the APK on your Android device and allow *Install unknown apps* if prompted.
3. Complete the onboarding steps (theme, download folder, optional permissions).

::: tip Instant Launch in v0.3.2
Starting with `v0.3.2`, the Vue SPA shell loads immediately from inside the APK's assets via `SpaAssetInterceptor` while Python and FastAPI boot progressively in the background — eliminating long blank startup screens on cold launches.
:::

## Storage & SAF Exports

- **Private working files:** Active downloads, HLS segments, and SQLite metadata stay inside private app storage for crash-safe resumption.
- **Public library export:** Completed MP4/MKV files and external subtitles are atomically published to **`Downloads/AnimeLab`** (via `MediaStore`) or any folder granted via Android's **Storage Access Framework (SAF)**.
- **Retry failed exports:** If an export is interrupted (for example, temporary storage limits), you can re-trigger the export in **Downloads** without re-downloading any video chunks.

## Playback & External Players

- **Built-in WebView player:** Supports HLS streams and local disk/`content://` files with quality selection, fullscreen landscape orientation lock, wake lock, and resume memory.
- **External players (`MPV`, `VLC`, `MX Player`, etc.):** Configure an external player preference to hand off streamed URLs or local `FileProvider` `content://` URIs and subtitle URIs directly to your preferred Android media player.

## In-App Updates

When a new release is detected in **Settings → General** (or startup):

1. AnimeLab downloads the APK and automatically verifies its digest against `SHA256SUMS.txt`.
2. It verifies package identity (`com.animan.app`) and signing certificate match before launching Android's `PackageInstaller` / `ACTION_VIEW` prompt from the foreground activity.
3. If *Install unknown apps* is not yet enabled, AnimeLab guides you straight to the system toggle and resumes installation automatically when you return.

## Aniyomi & Seanime Extensions on Android

- **Aniyomi / Anikku APKs:** Validation builds include the isolated `:extension-runtime` host with explicit APK signature/hash trust approval before running extension code.
- **Seanime JS/TS:** Executes via an isolated offscreen `SeanimeJsBridge` WebView runtime (`#63` ongoing parity improvements).
- **Cloudflare / Bot Checks:** Built-in `VerificationActivity` opens an in-app browser toolbar (`✕`, `←`, `→`, `↻`, `Done`) and automatically syncs cookies back to AnimeLab upon completion.
