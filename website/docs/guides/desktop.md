---
title: Desktop Guide (Windows, Linux & macOS)
description: Run AnimeLab v2.0.0 on Windows, Linux, or macOS with the Qt Desktop Launcher, 0 MB-bundled on-demand JVM runtime, multi-track MKV player, and CLI flags.
---

# Desktop Guide (Windows, Linux & macOS)

AnimeLab Desktop packages the **Python 3.15** backend, `curl_cffi`, `yt-dlp`, FFmpeg, ffprobe, and the compiled Vue 3 frontend into a portable self-contained archive — with **0 MB of JVM bundled by default**.

## Launching on Your OS

### Windows (`x64`)
1. Download `AnimeLab-v2.0.0-Desktop-Windows-x64.zip` and **extract the entire archive** (do not run from inside the ZIP preview).
2. Double-click **`AnimeLab.exe`** (or run `.\AnimeLab.exe` from PowerShell).
3. Uses **Microsoft Edge WebView2** for native window mode, falling back cleanly to your default browser if WebView2 is absent.

### Linux (`x64 · glibc 2.39+`)
1. Extract `AnimeLab-v2.0.0-Linux-x64.tar.gz`.
2. Run inside the extracted directory:
   ```bash
   chmod +x AnimeLab
   ./AnimeLab
   ```
3. Uses **GTK 3 + WebKit2GTK** when available, with automatic fallback to your default browser.

### macOS (`arm64` & `x64` — Experimental / Untested)
::: warning Untested Apple Hardware Notice
macOS builds are generated automatically in GitHub Actions without Apple Developer signing/notarization and have **not yet been verified on physical Apple hardware**. Feedback from Mac testers is welcome in [issue #55](https://github.com/loeuf237/animelab/issues/55).
:::
After unpacking `AnimeLab.app`, remove the macOS Gatekeeper quarantine attribute before testing:
```bash
xattr -dr com.apple.quarantine AnimeLab.app
open AnimeLab.app
```

## On-Demand Desktop JVM Runtime (Optional, 0 MB Bundled)

Many Aniyomi/Anikku extensions work out of the box on Desktop via AnimeLab's pure-Python HTML, REST JSON, and GraphQL engine. When an extension requires compiled Kotlin bytecode execution:

1. Open **Desktop Launcher → Extensions** or **Extensions → Anikku** in the app.
2. AnimeLab automatically detects any existing **system Java 17+** installation first (installing only the ~20 MB lightweight bridge).
3. If no system Java is present, click **Download lightweight JVM runtime (~45 MB)** to install a minimal `jlink` JRE on demand with instant hot-reload and zero restart.

You can disable the Desktop JVM worker anytime with `ANIMELAB_DISABLE_DESKTOP_JVM=true` or point to a specific JDK via `ANIMELAB_JVM_JAVA`.

## Desktop Admin Launcher & CLI Flags

Running `AnimeLab` opens the native **Qt Desktop Launcher** with dedicated tabs:

- **WebUI / Server:** Bind host, HTTP port (auto-picks a free port if busy), native window vs. browser mode, and one-click Launch / Restart / Stop.
- **Downloader / Directories:** Output folders, bandwidth caps, CPU/GPU subtitle encoding settings.
- **Extensions:** Manage optional Desktop JVM runtime, browse sources, and run diagnostics.
- **Authentication:** Enable optional multi-user shared-server mode locally on your LAN.
- **Proxy / Backup / Diagnostics:** Configure HTTP/SOCKS5 proxies, export diagnostic bundles, or back up your database.

### Useful Command-Line Flags

```bash
# Reopen the Desktop Admin Launcher even if direct launch is enabled
./AnimeLab --admin

# Launch immediately using your saved preferences (skipping the launcher window)
./AnimeLab --launch
```

*(Replace `./AnimeLab` with `.\AnimeLab.exe` on Windows.)*

## Built-In Multi-Track MKV Player & External Players (`mpv`, `VLC`)

On Desktop, AnimeLab opens episodes in its **built-in multi-track MKV player by default** (switching audio tracks and embedded subtitles natively, with local-first playback for downloaded episodes). A quick-handoff button inside the player modal also lets you open any episode in `mpv`, `VLC`, or a custom player executable whenever you prefer.
