---
title: Desktop Guide (Windows, Linux & macOS)
description: Run AnimeLab on Windows, Linux, or macOS with the native Desktop Launcher, Edge WebView2, GTK/WebKit2GTK, external players, and CLI flags.
---

# Desktop Guide (Windows, Linux & macOS)

AnimeLab Desktop packages the Python backend, `curl_cffi`, `yt-dlp`, FFmpeg, ffprobe, and the compiled Vue 3 frontend into a self-contained portable folder.

## Launching on Your OS

### Windows (`x64`)
1. Download `AnimeLab-v0.3.2-Windows-x64.zip` and **extract the entire archive** (do not run from inside the ZIP preview).
2. Double-click **`AnimeLab.exe`** (or run `.\AnimeLab.exe` from PowerShell).
3. Windows uses **Microsoft Edge WebView2** for native window mode, falling back cleanly to your default browser if WebView2 is absent.

### Linux (`x64 · glibc 2.35+`)
1. Extract `AnimeLab-v0.3.2-Linux-x64.tar.gz` (validated on Ubuntu 22.04+ / Debian 12+).
2. Run in a terminal inside the extracted folder:
   ```bash
   chmod +x AnimeLab
   ./AnimeLab
   ```
3. Linux uses **GTK 3 + WebKit2GTK** when available, with automatic fallback to your default browser.

### macOS (`arm64` & `x64` — CI Built / Untested)
::: warning Untested Apple Hardware Notice
macOS builds are generated in GitHub Actions without Apple Developer signing/notarization and have **not yet been verified on physical Apple hardware**.
:::
If Gatekeeper blocks first launch after unpacking `AnimeLab.app`, remove the quarantine attribute and test carefully:
```bash
xattr -dr com.apple.quarantine AnimeLab.app
open AnimeLab.app
```

## Desktop Admin Launcher & CLI Flags

Running `AnimeLab` opens the **Desktop Admin Launcher**, organized into dedicated management tabs:

- **General:** Server bind host, HTTP port (automatically picks another free port if busy), UI mode (**Native window** or **Browser**), and one-click Launch / Stop.
- **Downloads & Sources:** Configure default output folders and inspect source health.
- **Extensions:** Manage Aniyomi/Seanime packages and run diagnostics.
- **Authentication:** Enable multi-user shared-server mode locally if sharing on your LAN.
- **Proxies, Backups & Diagnostics:** Configure HTTP/SOCKS5 proxies, export diagnostic bundles, or restore databases.

### Useful Command-Line Flags

```bash
# Reopen the Desktop Admin Launcher even if auto-launch is enabled
./AnimeLab --admin

# Launch immediately using your saved preferences (skipping the launcher window)
./AnimeLab --launch
```

*(Replace `./AnimeLab` with `.\AnimeLab.exe` on Windows.)*

## External Players (`mpv`, `VLC`, Custom)

On Desktop, AnimeLab automatically detects installed `mpv` and `VLC` binaries (or lets you pick any custom media player executable) so you can play local files or stream links externally with optional watch-progress confirmation prompts.
