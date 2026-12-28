---
title: Frequently Asked Questions (FAQ)
description: Common questions about AnimeLab v2.0.0, content disclaimer, GPL-3.0 license, data ownership, Android flavors, Desktop JVM runtime, and extensions.
---

# Frequently Asked Questions

## General, Legal & Privacy

### Does AnimeLab host any anime or video files?
**No.** AnimeLab is a free, open-source (**GPL-3.0-only**) software client, library manager, and offline media player. It hosts no media files, runs no content servers, and has no affiliation with any third-party websites or extension repositories.

### Is AnimeLab free, ad-free, and telemetry-free?
Yes. AnimeLab is 100% free, contains no ads, no analytics, and no mandatory accounts. Its entire source code and GitHub Actions release pipelines are publicly auditable on [GitHub](https://github.com/loeuf237/animelab).

### What happens to my library if the project ever stops?
Your downloaded **MKV/MP4** files, external subtitles, and **SQLite** database live locally on your own device or Docker server. Even if the project disappeared tomorrow, your entire media collection remains 100% readable in AnimeLab or any standard media player (`mpv`, `VLC`, Jellyfin, Plex).

### Does AnimeLab send my viewing history anywhere?
No. All watch history, favorites, Auto-DL rules, and download queues stay strictly local in your SQLite database (or inside your own self-hosted Docker server).

---

## Android

### Which Android APK flavor should I install?
- **Full (`Android-arm64.apk`):** Full experience with isolated Anikku APK extension runtime and signed community extension updates.
- **Standard (`Android-standard-arm64.apk`):** Drops APK installation permissions to reduce Google Play Protect friction.
- **Core (`Android-core-arm64.apk`):** Includes the Anikku runtime with **zero** bundled repositories so you start from a completely clean slate.

### Why does the Android APK weigh ~95 MB?
Because the APK is completely standalone. It embeds **Python 3.15** (via Chaquopy), HTTP/media libraries (`curl_cffi`, `yt-dlp`), **FFmpeg / ffprobe** native JNI libraries for multi-track MKV muxing and subtitle extraction, and the compiled **Vue 3** SPA shell so no desktop server is required.

### Why is the Android package ID `com.animan.app`?
AnimeLab was originally named **Animan**. Retaining `com.animan.app` and the `~/.animan` user directory (signed with the fixed certificate SHA-256 `bdfde1d5b941680c8efb28f8692d894294762a9ad02292805457d5a82a3160b5`) guarantees seamless in-place upgrades without losing favorites, downloads, or Android SAF folder grants.

### How does Android 10+ storage and SAF playback work?
In-progress downloads and metadata stay in private app storage for crash-safe resumption. Completed MKV/MP4 videos and subtitles are exported automatically to **`Downloads/AnimeLab`** or any folder granted via Android's **Storage Access Framework (SAF)**. The built-in player reads multi-audio tracks and embedded MKV subtitles directly from `content://` URIs without copying files back to private storage.

---

## Desktop & Self-Hosting

### Windows or macOS warns about an unrecognized app — why?
Open-source Desktop builds are currently unsigned (no paid commercial code-signing certificate in CI). Always verify `SHA256SUMS.txt` (and `SHA256SUMS.txt.sig`) from GitHub Releases. On **Windows**, click *More info → Run anyway*. On **macOS**, note that Apple Silicon and Intel builds are marked **`UNTESTED`** on real Apple hardware and require removing quarantine (`xattr -dr com.apple.quarantine AnimeLab.app`).

### Why do I get `HTTP 400` when accessing AnimeLab over LAN or a reverse proxy?
By default, AnimeLab only accepts `127.0.0.1` and `localhost` `Host` headers as a security precaution. Set `ANIMELAB_ALLOWED_HOSTS` (for example `127.0.0.1,localhost,192.168.1.50,anime.example.org`) in Docker or your environment variables. See the [Self-Hosting Guide](/docs/guides/self-hosting).

---

## Sources & Extensions

### Do Aniyomi / Anikku extensions work on Desktop (Windows / Linux / Docker)?
**Yes — with a hybrid engine since `v2.0.0`.** AnimeLab first runs pure-Python HTML, REST JSON, and GraphQL decoding with **0 MB of JVM bundled**. For extensions relying on complex compiled Kotlin bytecode, you can enable the **optional on-demand Desktop JVM runtime**: AnimeLab uses your existing **system Java 17+** first, or downloads a lightweight bridge (~20 MB) / minimal `jlink` JRE (~45 MB total) in one click from **Desktop Launcher → Extensions** or **Extensions → Anikku**, achieving parity with Android without restarting.

### Are torrent extensions supported?
Not yet. Torrent extensions in imported catalogues are clearly marked *Coming soon* and disabled cleanly.
