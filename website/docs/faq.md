---
title: Frequently Asked Questions (FAQ)
description: Common questions about AnimeLab, content disclaimer, GPL-3.0 license, Android storage, extensions, and upgrades.
---

# Frequently Asked Questions

## General & Legal

### Does AnimeLab host any anime or video files?
**No.** AnimeLab is a free, open-source (**GPL-3.0-only**) software client, library manager, and media player. It contains no media files, operates no content servers, and has no affiliation with any third-party websites or extension repositories.

### Is AnimeLab free and ad-free?
Yes. AnimeLab is 100% free, contains no trackers or advertisements, and its source code and CI build workflows are publicly auditable on [GitHub](https://github.com/loeuf237/animelab).

### Does AnimeLab track my viewing history externally?
No. All watch history, favorites, Auto-DL preferences, and download queues stay strictly local in your SQLite database (or inside your own self-hosted Docker instance).

---

## Android

### Why does the Android APK weigh ~90 MB?
Because the APK is completely self-contained. It embeds **Python 3.13** (via Chaquopy), core scraping/HTTP libraries (`curl_cffi`, `yt-dlp`), **FFmpeg / ffprobe** native JNI libraries (including full-GPL codecs/subtitle rendering), and the compiled **Vue 3** web UI so no PC server is required.

### Why is the Android package ID `com.animan.app`?
AnimeLab was originally named **Animan**. Retaining `com.animan.app` and the `~/.animan` user directory ensures existing installations can upgrade smoothly without losing favorites, libraries, downloaded files, or Android SAF folder grants.

### How does Android 10+ storage work?
In-progress downloads and metadata stay in the app's private directory for reliability. Completed videos and subtitles are exported automatically to **`Downloads/AnimeLab`** or any folder you grant via Android's **Storage Access Framework (SAF)**. If an export fails (for example due to low space), you can retry exporting directly without re-downloading the video.

---

## Desktop & Self-Hosting

### Windows or macOS warns about an unrecognized app — why?
Open-source Desktop builds are currently unsigned (code signing certificates are not configured in CI). On **Windows**, click *More info → Run anyway* after checking `SHA256SUMS.txt`. On **macOS**, note that Apple Silicon and Intel builds are marked **`UNTESTED`** on real Apple hardware and require removing the quarantine attribute (`xattr -dr com.apple.quarantine AnimeLab.app`).

### Why do I get `HTTP 400` when accessing AnimeLab over LAN or a reverse proxy?
By default, AnimeLab only accepts `127.0.0.1` and `localhost` `Host` headers as a security precaution. Set `ANIMELAB_ALLOWED_HOSTS` (for example `127.0.0.1,localhost,192.168.1.50,anime.example.org`) in Docker or your environment variables. See the [Self-Hosting Guide](/docs/guides/self-hosting).

---

## Sources & Extensions

### Why didn't an Aniyomi APK extension work on PC, even though it works on Android?
On Android, AnimeLab can execute Aniyomi/Anikku APK extensions inside an isolated `:extension-runtime` process. On Desktop/Docker (without an Android ART runtime), AnimeLab extracts metadata, CSS selectors, and HTTP patterns into a Python recipe (`SourceRecipe`). Pure HTML/JSON/AJAX sources work on PC, whereas extensions relying on heavy custom compiled Kotlin bytecode or `APIOnlyExtensionError` flows require Android.
