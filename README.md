<div align="center">

<h1>AnimeLab</h1>

<p><strong>Self-hosted & mobile anime downloader, library manager, and offline companion.</strong></p>

<p>
  <strong>English</strong> · <a href="README.fr.md">Français</a>
</p>

<p>
  <a href="https://getanimelab.pages.dev">Website</a> ·
  <a href="https://github.com/loeuf237/animelab/releases/latest">Latest Release (v0.4.11)</a> ·
  <a href="docs/releases/v0.4.11.md">Release Notes</a> ·
  <a href="https://github.com/loeuf237/animelab/issues/12">Roadmap (#12)</a>
</p>

<p>
  <a href="https://github.com/loeuf237/animelab/releases/tag/v0.4.11"><img src="https://img.shields.io/badge/release-v0.4.11-0ea5e9?style=flat-square" alt="Release v0.4.11"></a>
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
      <img src="docs/showcase/11-themes-palettes.png" alt="7 Color Palettes + Light Mode">
      <br><sub><strong>Theme Diversity</strong> — AMOLED, Teal, Indigo, Classic, Lavender, Ember & Light Mode</sub>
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

## What's New in v0.4.11

- **Fixed Luluvid / French-Manga MKV subtitle desync**: Replaced `-f concat` HLS segment stitching with continuous local HLS remuxing (`-f hls`), eliminating cumulative MPEG-TS PTS drift (~80–125 ms per segment) that made subtitles run ahead of video.
- **Hardened HLS WebVTT & multi-track subtitle pipelines**: Handled advancing `X-TIMESTAMP-MAP` offsets, boundary cue ID deduplication, chronological sorting, and segmented `.m3u8` subtitle inputs in `OutputProcessor`.
- **10-language UI, Native Sources SDK & Material 3 Hub (`v0.4.10`)**: Full `vue-i18n` localization, versioned local/community sources (`animelab-sources`), Library-first instant startup, and Teal/Indigo palettes.

Full details in [docs/releases/v0.4.11.md](docs/releases/v0.4.11.md) (see also [v0.4.10 notes](docs/releases/v0.4.10.md)).

---

## Downloads (v0.4.11)

| Platform | Package | Notes |
| --- | --- | --- |
| **Windows (x64)** | [`AnimeLab-v0.4.11-Windows-x64.zip`](https://github.com/loeuf237/animelab/releases/download/v0.4.11/AnimeLab-v0.4.11-Windows-x64.zip) | Native WebView2 window + tray launcher |
| **Linux (x64)** | [`AnimeLab-v0.4.11-Linux-x64.tar.gz`](https://github.com/loeuf237/animelab/releases/download/v0.4.11/AnimeLab-v0.4.11-Linux-x64.tar.gz) | Portable bundle (`run.sh` / WebUI) |
| **Android (ARM64)** | [`AnimeLab-v0.4.11-Android-arm64.apk`](https://github.com/loeuf237/animelab/releases/download/v0.4.11/AnimeLab-v0.4.11-Android-arm64.apk) | Signed ARM64 APK — tested on device & Waydroid |
| **macOS (Apple Silicon)** | [`AnimeLab-v0.4.11-macOS-arm64-UNTESTED.zip`](https://github.com/loeuf237/animelab/releases/download/v0.4.11/AnimeLab-v0.4.11-macOS-arm64-UNTESTED.zip) | **Experimental** — CI-built, untested on macOS hardware |
| **macOS (Intel x64)** | [`AnimeLab-v0.4.11-macOS-x64-UNTESTED.zip`](https://github.com/loeuf237/animelab/releases/download/v0.4.11/AnimeLab-v0.4.11-macOS-x64-UNTESTED.zip) | **Experimental** — CI-built, untested on macOS hardware |

<details>
<summary>Android installation: Google Play Protect &amp; Obtainium</summary>

- **Google Play Protect warning**: Because AnimeLab is open-source, embeds a local Python/FFmpeg runtime, and is distributed outside Google Play (with optional APK extension support), Play Protect may display *"Harmful app blocked"* during sideloading. If you downloaded the APK from the official GitHub Releases page above, tap **More details → Install anyway** for that installation only — **never disable Google Play Protect globally**.
- **Verify integrity & signing certificate**: Every release includes `SHA256SUMS.txt` and its Ed25519 signature `SHA256SUMS.txt.sig`. Official Android builds are always signed with the fixed production certificate SHA-256 `bdfde1d5b941680c8efb28f8692d894294762a9ad02292805457d5a82a3160b5` (allowing safe in-place upgrades without uninstalling).
- **Automatic updates via Obtainium**: Add `https://github.com/loeuf237/animelab` in [Obtainium](https://obtainium.imranr.dev/) with APK filter regex `AnimeLab-.*-Android-arm64\.apk` to track signed GitHub releases automatically.

</details>

---

## Sources, Extensions & Verification

- **Built-in Sources & Download Pipeline**: Native sources (`VoirAnime`, `AnimePahe`, `French-Stream`, `French-Manga`, etc.), smart queue (pause/resume, live rate limits, batch episode ranges, FFmpeg subtitle muxing), and Auto-DL favorite tracking.
- **Aniyomi / Anikku / Animiru Repositories**:
  - Concurrent single or multi-repo import; refreshing catalogues preserves installed versions and customized recipes.
  - **Desktop / Server**: extracts DEX selectors, URLs, and request constants from APKs into serializable `SourceRecipe` plans run through a shared Python runtime (AJAX episodes, JSON catalogues, literal player arrays, HTML extraction, and Anime-Sama's `lien:` / `epsJeton` database). Arbitrary compiled Kotlin bytecode or encrypted logic cannot run directly on PC — see [recipe execution and limitations](docs/extension-recipes.md).
  - **Android**: executes an isolated `:extension-runtime` APK worker host with explicit trust approval — see [extension usage and validation status](docs/studies/aniyomi-anikku/UTILISATION.md).
- **Seanime Extensions (JavaScript / TypeScript)**: Built-in **V8 (`mini-racer`)** engine on Desktop/Server (`seanime_runtime.py`) for browsing marketplaces, installing extensions, running local search/health tests, streaming, and downloading, paired with an integrated Android offscreen `WebView` JS bridge.
- **CloudStream (`.cs3`) & Host Extractors (Roadmap)**: Planned `.cs3` support for PC ([#64](https://github.com/loeuf237/animelab/issues/64)) and Android ([#65](https://github.com/loeuf237/animelab/issues/65)), expanded Anikku DEX compatibility ([#61](https://github.com/loeuf237/animelab/issues/61)), and multi-hoster video extractors ([#62](https://github.com/loeuf237/animelab/issues/62)).
- **Anti-Bot Verification & Proxies**: Controlled verification flows with cookie capture ([docs/browser-verification.md](docs/browser-verification.md)), background pre-checks, temporary system WebView on Android, isolated native WebView / Edge / Chromium handling on Desktop, and proxy settings under **Settings → Proxy & Network**.

---

## Shared Server & Accounts

An optional multi-user mode provides administrator-managed accounts, invitation and recovery codes, role permissions, and private per-user libraries, source sessions, and download queues. It runs from source, Docker, or locally via the desktop launcher's **Authentication** tab, while personal single-user mode remains the default. See [shared-server setup and security](docs/shared-server.md).

---

## Run from Source & Docker

**From a Release**: Download the package for your OS from the [Downloads table](#downloads-v0411), extract it, and launch `AnimeLab` (opens natively or at `http://127.0.0.1:8080/app/`).

**Source Requirements**: **Python 3.12 or 3.13** (`.python-version` defaults to `3.13`), **Node.js 22 LTS (22.13+)** + `npm`, **FFmpeg / ffprobe** on `PATH`, and **[uv](https://docs.astral.sh/uv/getting-started/installation/)**.

```bash
git clone https://github.com/loeuf237/animelab.git
cd animelab
uv sync --locked
npm --prefix frontend ci && npm --prefix frontend run build

# Web server (http://localhost:8080/app/)
uv run --locked python run.py

# Or Desktop launcher (Linux & Windows)
uv sync --locked --group desktop
uv run --locked --group desktop python desktop.py
```

**Docker**: `docker compose up -d --build --wait` — bundles Python backend, compiled Vue UI, FFmpeg, and persistent volumes ([Docker guide](docs/docker.md)).

<details>
<summary>Environment variables & CI checks</summary>

| Variable | Purpose | Default |
| --- | --- | --- |
| `ANIMELAB_HOST` | Server bind address | `127.0.0.1` |
| `ANIMELAB_PORT` | HTTP server port | `8080` |
| `ANIMELAB_ALLOWED_HOSTS` | Accepted HTTP `Host` headers (comma-separated) | `127.0.0.1,localhost` |
| `ANIMELAB_DOWNLOAD_DIR` | Default download directory | `~/Downloads/AnimeLab` |
| `ANIMELAB_RELOAD` | Auto-reload development server on code changes | `true` |
| `ANIMELAB_CHROMIUM_PATH` | Chromium-family binary for manual verification | Auto-detected |
| `ANIMELAB_CHROMIUM_HEADLESS` | Launch verification Chromium headlessly | `false` |

- **Legacy compatibility**: Legacy `ANIMAN_*` aliases, `~/.animan`, and Android package ID `com.animan.app` remain supported for seamless upgrades ([docs/legacy-identifiers.md](docs/legacy-identifiers.md)).
- **Local CI suite**: Run `uv run --locked python scripts/check.py all` (Ruff, mypy, ESLint, Prettier, Vue build, pytest, and Playwright).

</details>

---

## Community, Roadmap & Contributing

- **Community**: [Telegram Group](https://t.me/AnimeLabGroup) · [Telegram Channel](https://t.me/animelabchannel) · [GitHub Discussions](https://github.com/loeuf237/animelab/discussions) · [CONTRIBUTING.en.md](CONTRIBUTING.en.md) ([Français](CONTRIBUTING.md))
- **Roadmap**: Tracked in **[#12](https://github.com/loeuf237/animelab/issues/12)** — active priorities are **[#57](https://github.com/loeuf237/animelab/issues/57)** (Vite code-splitting), **[#25](https://github.com/loeuf237/animelab/issues/25)** (Android player touch/fluidity), **[#27](https://github.com/loeuf237/animelab/issues/27)** (Android offline playback), **[#61](https://github.com/loeuf237/animelab/issues/61)** (Anikku DEX recipes), and **[#62](https://github.com/loeuf237/animelab/issues/62)** (video hoster extractors).

---

## License

Licensed under the [GPL-3.0-only](LICENSE) License.
