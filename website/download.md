---
title: Download AnimeLab
description: Download the latest AnimeLab release for Android (ARM64 APK), Windows, Linux, macOS, or run via Docker with SHA-256 checksum verification.
---

# Download AnimeLab

Choose the package matching your device. Every desktop archive and Android APK is built in GitHub Actions and published together with verifiable `SHA256SUMS.txt` checksums.

<DownloadCenter lang="en" />

## Release Notes & Platform Notes

::: warning Upgrading from v0.2.0 or v0.3.0
Releases `v0.2.0` and `v0.3.0` used an older in-app installer flow. If you are updating from those versions, install **`v0.3.1` or newer (`v0.3.2`) manually once** (via APK or desktop archive) to enable the fixed in-app updater for all future releases.
:::

### Android (`ARM64 · Android 10+`)

- **Self-contained APK:** Includes the Python 3.13 / Chaquopy backend, FFmpeg/ffprobe, and Vue UI offline — no desktop server needed.
- **Instant SPA shell (`v0.3.2`):** The interface appears immediately from packaged APK assets while the local Python engine starts cleanly in the background.
- **Upgrade compatibility:** The Android package ID remains `com.animan.app` intentionally so upgrades preserve your database, library, downloads, and SAF storage grants.

### Desktop (`Windows · Linux · macOS`)

- **Windows x64:** Extract the `.zip` archive and launch `AnimeLab.exe`. Uses Edge WebView2 (or your default browser if WebView2 is unavailable).
- **Linux x64:** Requires `glibc 2.35+` (Ubuntu 22.04+, Debian 12+, Fedora 36+). Extract the `.tar.gz`, ensure execute permission (`chmod +x AnimeLab`), and run `./AnimeLab`.
- **macOS (`arm64` & `x64`):** Packages are compiled in GitHub Actions CI, currently unsigned/unnotarized, and **marked `UNTESTED` on physical Apple hardware**. Because macOS Gatekeeper quarantines unsigned apps, you may need `xattr -dr com.apple.quarantine AnimeLab.app` after extracting.

### Source & Docker

Want to build from source or deploy on a NAS/VPS? See the [Self-Hosting Guide](/docs/guides/self-hosting).
