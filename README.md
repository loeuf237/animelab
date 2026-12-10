<div align="center">

<h1>AnimeLab</h1>

<p><strong>Self-hosted & mobile anime downloader, library manager, and offline companion.</strong></p>

<p>
  <strong>English</strong> · <a href="README.fr.md">Français</a>
</p>

<p>
  <a href="https://getanimelab.pages.dev">Website</a> ·
  <a href="https://github.com/loeuf237/animelab/releases/latest">Latest Release (v0.4.0)</a> ·
  <a href="docs/releases/v0.4.0.md">Release Notes</a> ·
  <a href="https://github.com/loeuf237/animelab/issues/12">Roadmap (#12)</a>
</p>

<p>
  <a href="https://github.com/loeuf237/animelab/releases/tag/v0.4.0"><img src="https://img.shields.io/badge/release-v0.4.0-0ea5e9?style=flat-square" alt="Release v0.4.0"></a>
  <a href="https://github.com/loeuf237/animelab/actions"><img src="https://img.shields.io/github/actions/workflow/status/loeuf237/animelab/ci.yml?branch=main&style=flat-square" alt="CI Status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--only-22c55e?style=flat-square" alt="License: GPL-3.0-only"></a>
  <img src="https://img.shields.io/badge/platforms-Windows%20%7C%20Linux%20%7C%20Android%20%7C%20macOS%20(exp.)-6366f1?style=flat-square" alt="Platforms">
</p>

</div>

---

## Visual Overview

Captured on **Linux (AMOLED Dark)** and **Android ARM64 (Waydroid)** with live `VoirAnime` and `Anime-Sama` extensions, end-to-end episode downloads, and theme switching.

<div align="center">
  <img src="docs/showcase/animelab-overview.gif" alt="AnimeLab v0.4.0 Linux AMOLED walkthrough" width="100%">
  <p>
    <a href="docs/showcase/animelab-demo.mp4">Watch full Desktop walkthrough (MP4)</a> ·
    <a href="docs/showcase/animelab-android.mp4">Watch full Android Waydroid walkthrough (MP4)</a>
  </p>
</div>

### Desktop Experience (AMOLED Default & Themes)

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/showcase/03-home-dashboard.png" alt="AMOLED Home Dashboard">
      <br><sub><strong>Home Dashboard</strong> — Resume history, favorites, and latest releases</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/showcase/04-quick-search.png" alt="Quick Search Ctrl+K">
      <br><sub><strong>Global Quick Search (Ctrl+K)</strong> — Instant cross-source search</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/showcase/06-batch-download-modal.png" alt="Series Detail & Bulk Download">
      <br><sub><strong>Series & Bulk Download</strong> — One-click range and multi-episode queueing</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/showcase/07a-downloads-overview.png" alt="Active & Completed Downloads">
      <br><sub><strong>Downloads Queue</strong> — Real-time progress, speed limits, and retry controls</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/showcase/08-library-autodl.png" alt="Library & Auto-DL">
      <br><sub><strong>Library & Auto-DL</strong> — Per-series automatic episode monitoring</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/showcase/09b-extensions-actions.png" alt="Extensions Catalog">
      <br><sub><strong>Extensions Manager</strong> — Built-in sources and Aniyomi/Yūzōnō repos</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/showcase/12-settings-downloads-subtitles.png" alt="Settings General & Downloads">
      <br><sub><strong>Settings</strong> — Theme switcher, concurrency, CPU allocation & subtitle pipeline</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/showcase/11-themes-palettes.png" alt="5 Color Palettes + Light Mode">
      <br><sub><strong>Theme Diversity</strong> — AMOLED, Teal, Classic, Lavender, Ember & Light Mode</sub>
    </td>
  </tr>
</table>

### Mobile Experience (Android ARM64 / Waydroid)

<div align="center">
  <img src="docs/showcase/10-mobile-android-views.png" alt="Android ARM64 AMOLED Views" width="100%">
</div>

<details>
<summary>Animated Android Waydroid walkthrough (GIF)</summary>
<div align="center">
  <br>
  <img src="docs/showcase/animelab-android.gif" alt="AnimeLab Android ARM64 Waydroid walkthrough" width="380">
</div>
</details>

---

## What's New in v0.4.0

- **Smaller & faster Android APK**: Reduced `arm64` APK size to **55.1 MB** (**-41.65%** vs `v0.3.2`) with native embedded Python runtime improvements.
- **Reliable bot verification across platforms**: Background verification attempts on source load, dedicated non-blocking verification access from the Home banner, and isolated native system WebView / Edge / Chromium handling on Windows, Linux, and Android.
- **AMOLED Dark & 5 Color Palettes**: Pitch-black `#000000` AMOLED mode plus Classic, Teal, Lavender, Ember, and high-contrast Light mode.
- **Smoother downloads & FFmpeg muxing**: Resilient segmented/HLS/hoster extraction, per-download rate limiting, and hardware-accelerated subtitle merging.

Full details in [docs/releases/v0.4.0.md](docs/releases/v0.4.0.md).

---

## Downloads (v0.4.0)

| Platform | Package | Notes |
| --- | --- | --- |
| **Windows (x64)** | [`AnimeLab-v0.4.0-Windows-x64.zip`](https://github.com/loeuf237/animelab/releases/download/v0.4.0/AnimeLab-v0.4.0-Windows-x64.zip) | Native WebView2 window + tray launcher |
| **Linux (x64)** | [`AnimeLab-v0.4.0-Linux-x64.tar.gz`](https://github.com/loeuf237/animelab/releases/download/v0.4.0/AnimeLab-v0.4.0-Linux-x64.tar.gz) | Portable bundle (`run.sh` / WebUI) |
| **Android (ARM64)** | [`AnimeLab-v0.4.0-Android-arm64.apk`](https://github.com/loeuf237/animelab/releases/download/v0.4.0/AnimeLab-v0.4.0-Android-arm64.apk) | `55.1 MB` — tested on physical ARM64 & Waydroid |
| **macOS (Apple Silicon)** | [`AnimeLab-v0.4.0-macOS-arm64-UNTESTED.zip`](https://github.com/loeuf237/animelab/releases/download/v0.4.0/AnimeLab-v0.4.0-macOS-arm64-UNTESTED.zip) | **Experimental** — CI-built, untested on macOS hardware |
| **macOS (Intel x64)** | [`AnimeLab-v0.4.0-macOS-x64-UNTESTED.zip`](https://github.com/loeuf237/animelab/releases/download/v0.4.0/AnimeLab-v0.4.0-macOS-x64-UNTESTED.zip) | **Experimental** — CI-built, untested on macOS hardware |

---

## Key Features

- **Unified Source Engine**: Built-in sources (`VoirAnime`, `AnimePahe`, `French-Stream`, `French-Manga`, and more) plus Aniyomi / Yūzōnō repository imports.
- **Smart Download Queue**: Pause, resume, rate-limit, prioritize, batch-queue ranges, and automatically merge subtitles via FFmpeg.
- **Auto-Download Library**: Track ongoing favorites and automatically fetch newly aired episodes.
- **Custom Appearance & Localization**: Full English and French UI across Light, Dark, and System modes with 5 accent palettes.

---

## Quick Start

### From a Release Archive
1. Download the archive for your OS from the [Downloads table](#downloads-v040) (or install the Android APK).
2. Extract and launch `AnimeLab` (desktop opens natively or on `http://127.0.0.1:8080/app/`).

### From Source (Python 3.11+ & Node.js 20+)
```bash
git clone https://github.com/loeuf237/animelab.git
cd animelab
pip install -r requirements.txt
npm --prefix frontend install && npm --prefix frontend run build
python3 run.py
```

### Docker
```bash
docker compose up -d
```

---

## Roadmap & Contributing

Active development is tracked in the main roadmap issue **[#12](https://github.com/loeuf237/animelab/issues/12)**. Our **5 active priorities** for the next milestone are:

- **[#57](https://github.com/loeuf237/animelab/issues/57)** — Frontend Vite code-splitting & bundle performance
- **[#25](https://github.com/loeuf237/animelab/issues/25)** — Android in-app player touch controls & UI fluidity
- **[#27](https://github.com/loeuf237/animelab/issues/27)** — Android offline playback from local downloads
- **[#61](https://github.com/loeuf237/animelab/issues/61)** — Anikku / Aniyomi DEX compatibility recipes
- **[#62](https://github.com/loeuf237/animelab/issues/62)** — Video hoster extractors reliability & coverage

Bug reports and pull requests are welcome!

---

## License

Licensed under the [GPL-3.0-only](LICENSE) License.
