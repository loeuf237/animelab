---
title: Download AnimeLab
description: Download AnimeLab v2.0.0 for Android (Full, Standard, Core ARM64 APKs), Windows, Linux, macOS, or Docker with SHA-256 & Ed25519 verification.
---

# Download AnimeLab

Choose the package matching your device. Every desktop archive and Android APK is built in public GitHub Actions workflows and published with verifiable `SHA256SUMS.txt` checksums and an Ed25519 signature (`SHA256SUMS.txt.sig`).

<DownloadCenter lang="en" />

::: tip First time testing AnimeLab?
Try the **100% legal Creative Commons [Open Animation Demo](/demo)** (Blender Foundation films + EN/FR subtitles) to test playback, subtitle switching, and MKV downloads in 60 seconds with zero third-party sites.
:::

## Which Android Flavor Should I Pick?

| Edition | Anikku APK Support | Bundled Repos | Best For |
| --- | --- | --- | --- |
| **Android — Full** (`Android-arm64.apk`) | Yes (isolated `:extension-runtime`) | Signed community bundle | Full experience on Android via GitHub Releases / Obtainium |
| **Android — Standard** (`Android-standard-arm64.apk`) | No (no APK install permissions) | Signed community bundle | Users who prefer fewer Play Protect prompts |
| **Android — Core** (`Android-core-arm64.apk`) | Yes (isolated `:extension-runtime`) | **Zero** (100% clean start) | Bringing only your own repositories and local media |

## Android Installation: Play Protect & Obtainium

- **Standalone ARM64 APK (`Android 10+`):** Embeds Python 3.15 (Chaquopy), FFmpeg/ffprobe, and the compiled Vue 3 SPA shell (`SpaAssetInterceptor`) for instant launch without any PC server.
- **Google Play Protect warning:** Because AnimeLab is open-source, embeds a local Python/FFmpeg runtime, and is distributed outside Google Play, Play Protect may display *"Harmful app blocked"* during sideloading. If you downloaded from official GitHub Releases, tap **More details → Install anyway** for that install only — **never disable Google Play Protect globally**.
- **Automatic updates via Obtainium:** Add `https://github.com/loeuf237/animelab` in [Obtainium](https://obtainium.imranr.dev/) with APK filter regex `AnimeLab-.*-Android-arm64\.apk` (or `-standard-` / `-core-` depending on your chosen edition) to track signed GitHub Releases automatically.
- **Upgrade compatibility:** The Android package ID intentionally remains `com.animan.app` signed with the fixed production certificate (`bdfde1d5b941680c8efb28f8692d894294762a9ad02292805457d5a82a3160b5`), so in-place upgrades preserve your library, database, and SAF storage grants.

## Desktop (`Windows · Linux · macOS`)

### Quick Verified Installer (Linux x64 & Experimental macOS)

Preview what will be downloaded without modifying your system (`--dry-run`):

```bash
curl -fsSL https://getanimelab.pages.dev/install.sh | bash -s -- --dry-run
```

Install with automatic `SHA256SUMS.txt` verification against GitHub Releases:

```bash
curl -fsSL https://getanimelab.pages.dev/install.sh | bash
```

*(Supports `--version v2.0.0`, `--dir <path>`, and `--uninstall`. Read [install.sh](https://getanimelab.pages.dev/install.sh) directly before running.)*

- **0 MB JVM bundled by default:** Desktop packages stay lean. AnimeLab prioritizes your system **Java 17+** for complex Anikku extensions, or lets you install the lightweight JVM runtime in one click from **Desktop Launcher → Extensions** or **Extensions → Anikku**.
- **Windows x64:** Extract the `.zip` archive and launch `AnimeLab.exe` (uses native Edge WebView2, falling back cleanly to your default browser). Because open-source builds are currently unsigned, check `SHA256SUMS.txt` and click *More info → Run anyway* if SmartScreen prompts.
- **Linux x64:** Requires `glibc 2.39+`. Extract the `.tar.gz`, verify execute permission (`chmod +x AnimeLab`), and run `./AnimeLab`.
- **macOS (`arm64` & `x64` — Experimental):** Compiled automatically in GitHub Actions, unsigned/unnotarized, and **marked `UNTESTED` on physical Apple hardware**. After extracting, remove Gatekeeper quarantine with `xattr -dr com.apple.quarantine AnimeLab.app`. Real-hardware feedback is welcome in [issue #55](https://github.com/loeuf237/animelab/issues/55).

## Source & Docker

Want to deploy on a NAS/VPS or run from source with Python 3.15? See the [Self-Hosting Guide](/docs/guides/self-hosting).
