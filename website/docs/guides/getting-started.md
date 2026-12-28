---
title: Getting Started
description: Quick start guide for AnimeLab v2.0.0 onboarding, 7 visual palettes, 10 languages, batch multi-track MKV downloading, Auto-DL, and local-first playback.
---

# Getting Started with AnimeLab

Welcome to **AnimeLab v2.0.0**. Whether you run the standalone Android APK, a Desktop package, or a self-hosted Docker server, the interface and offline-first workflow stay consistent across devices.

## First-Run Onboarding

When you open AnimeLab for the first time, a quick setup assistant helps you configure:

1. **Optional update check:** Queries GitHub Releases without downloading anything unless you confirm. Returning users open directly into **Library** without blocking waits while updates check asynchronously.
2. **Theme & Language:** Choose **Dark**, **Light**, or **System**, pick from **7 color palettes** (including `Anikku Dark`, `AMOLED`, `Teal`, `Lavender`, and more), and switch across **10 supported languages**.
3. **Storage directory:**
   - On **Desktop / Docker**, choose or confirm your download directory (default: `~/Downloads/AnimeLab`).
   - On **Android**, use `Downloads/AnimeLab` or grant a custom folder (e.g. `Documents/AnimeLab` or SD card) via the system **SAF** folder picker.
4. **Android optional permissions:** Grant notifications (for compact 1DM-style download progress), unrestricted background battery mode for long queues, and optional APK install permission (only on `Full` / `Core` if you install Anikku APK extensions).

## Library-First Navigation & Quick Search (`Ctrl + K` / `Cmd + K`)

- **Library** opens first on launch so your saved series and downloaded episodes are available immediately, even offline or in airplane mode.
- **Flux** loads lazily in the background to show recent releases and quick resume cards from your active repositories.
- Press `Ctrl + K` (or `Cmd + K` on macOS) anywhere on Desktop/Web to jump directly to any series or repository search.

## Downloading Episodes & Multi-Track MKV

AnimeLab strictly isolates **`DUB`**, **`SUB`** (`VF`, `VOSTFR`, `VO`), and raw editions by metadata identity and file path so one language never overwrites another:

- Open any series to queue individual episodes or batch ranges.
- Choose your output profile:
  - **Multi-track Softsub MKV:** Muxes audio and subtitle tracks cleanly with FFmpeg without video re-encoding (fastest and lossless).
  - **Hardsubbed MP4:** Burns subtitles into H.264/AAC (with optional GPU acceleration) for universal TV/player compatibility.
- Manage the queue live: pause/resume, cap global bandwidth, reorder series priority from the `⋮` menu, and track progress via compact 1DM-style Android notifications.

## Local-First Built-In Player & External Players

- **Local-first playback:** Clicking an already-downloaded episode from its detail page automatically plays the local file instead of streaming.
- **Native multi-track MKV player (default on Desktop & Android):** Switch audio tracks and embedded MKV subtitles directly inside the built-in player — including from Android SAF `content://` storage without copying files.
- **External players:** Hand off local or streamed playback anytime to `mpv`, `VLC`, or your preferred Android media player.

## Library & Automatic Downloads (`Auto-DL`)

1. Star a series to add it to **Library**. Details and cover art are cached locally in SQLite so your library stays browseable offline.
2. Enable **`Auto-DL`** per favorite series with your preferred language/edition.
3. Enable **Plex / Jellyfin folder naming** under **Settings → Downloads** to structure exported episodes cleanly for media servers.

## Interface Preview

<ShowcaseGallery lang="en" />
