<div align="center">

<h1>AnimeLab</h1>

<p><strong>Self-hosted & mobile anime downloader, library manager, and offline companion.</strong></p>

<p>
  <strong>English</strong> · <a href="README.fr.md">Français</a>
</p>

<p>
  <a href="https://getanimelab.pages.dev">Website</a> ·
  <a href="https://getanimelab.pages.dev/demo">Open Demo</a> ·
  <a href="https://github.com/loeuf237/animelab/releases/latest">Latest Release (v2.0.0)</a> ·
  <a href="https://discord.gg/uSDV9xkV5R">Discord</a> ·
  <a href="https://paypal.me/viny237">Sponsor</a> ·
  <a href="https://github.com/loeuf237/animelab/issues/12">Roadmap (#12)</a>
</p>

<p>
  <a href="https://github.com/loeuf237/animelab/releases/tag/v2.0.0"><img src="https://img.shields.io/badge/release-v2.0.0-0ea5e9?style=flat-square" alt="Release v2.0.0"></a>
  <a href="https://github.com/loeuf237/animelab/actions"><img src="https://img.shields.io/github/actions/workflow/status/loeuf237/animelab/ci.yml?branch=main&style=flat-square" alt="CI Status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--only-22c55e?style=flat-square" alt="License: GPL-3.0-only"></a>
  <a href="https://discord.gg/uSDV9xkV5R"><img src="https://img.shields.io/badge/Discord-Join%20Server-5865F2?style=flat-square&logo=discord&logoColor=white" alt="Join Discord"></a>
  <a href="https://paypal.me/viny237"><img src="https://img.shields.io/badge/sponsor-PayPal-ec4899?style=flat-square&logo=paypal&logoColor=white" alt="Sponsor via PayPal"></a>
  <img src="https://img.shields.io/badge/platforms-Windows%20%7C%20Linux%20%7C%20Android%20%7C%20macOS%20(exp.)-6366f1?style=flat-square" alt="Platforms">
</p>

</div>

---

## What AnimeLab Is (and Isn't)

- **What it is:** A free, open-source (**GPL-3.0-only**) self-hosted & standalone anime library manager, batch multi-track MKV downloader, and offline media player for **Android**, **Windows**, **Linux**, **macOS**, and **Docker**. Everything you download (MKV/MP4 files, subtitles, SQLite metadata) stays locally on your device or server — **if this project vanishes tomorrow, your library remains 100% yours**.
- **What it isn't:** AnimeLab is **not** a content host, **not** a streaming service, and has **no affiliation** with any third-party site or extension repository. It contains **zero ads**, **zero telemetry**, and **no mandatory cloud account**.

---

## Visual Overview

Captured on **Desktop (Anikku Dark, Light & Qt Launcher)** and **Android ARM64 (Material 3 mobile layout)** showcasing **AnimeLab v2.0.0** — Flux, Library, Anime Detail with multi-track MKV playback, Hybrid Anikku Extensions with the on-demand Desktop JVM Runtime, and Download Queue.

<div align="center">
  <img src="docs/showcase/animelab-overview.gif" alt="AnimeLab v2.0.0 Desktop walkthrough" width="100%">
  <p>
    <a href="docs/showcase/animelab-demo.mp4">Watch Desktop walkthrough (MP4)</a> ·
    <a href="docs/showcase/animelab-android.mp4">Watch Android Mobile walkthrough (MP4)</a>
  </p>
</div>

<details>
<summary>Screenshots gallery (Desktop, Qt Launcher, Mobile Android &amp; Themes)</summary>

| Library &amp; Auto-DL | Flux &amp; Compact History |
| --- | --- |
| ![Library](docs/showcase/08-library-autodl.png) | ![Flux](docs/showcase/03-home-dashboard.png) |

| Anime Detail (Anikku Dark) | Extensions &amp; On-Demand Desktop JVM |
| --- | --- |
| ![Anime Detail](docs/showcase/05-series-episode-selection.png) | ![Extensions](docs/showcase/09-extensions-explorer.png) |

| Active Downloads Queue | Native Qt Desktop Launcher |
| --- | --- |
| ![Downloads](docs/showcase/07-active-downloads.png) | ![Launcher](docs/showcase/01-desktop-admin.png) |

| Mobile Android Views | Theme Palettes (Dark, AMOLED, Light) |
| --- | --- |
| ![Android](docs/showcase/10-mobile-android-views.png) | ![Themes](docs/showcase/11-themes-palettes.png) |

</details>

---

## What's New in v2.0.0

- **Hybrid Desktop Anikku Engine & On-Demand JVM Runtime**: Pure-Python REST JSON/GraphQL decoding plus an optional on-demand Desktop JVM runtime (0 MB bundled by default, prioritizing system Java 17+, installable in one click from the Launcher or Extensions view).
- **Decoupled Core, Android `Core` Edition & OTA Extension Updates**: Clean store-friendly **Android Core** flavor with zero bundled repos, automatic OTA extension updates without reinstalling the app, and automatic companion extractor installation.
- **Native Multi-Track MKV Player & 1DM-Style Android Notifications**: Built-in multi-audio & multi-subtitle MKV playback on Desktop (default) and Android (including SAF), local-first playback for downloaded episodes, and compact per-task Android download notifications.

Full details in [docs/releases/v2.0.0.md](docs/releases/v2.0.0.md) (see also [v1.0.0 notes](docs/releases/v1.0.0.md)).

---

## Downloads (v2.0.0)

| Platform | Package | Notes |
| --- | --- | --- |
| **Android — Full (ARM64)** | [`AnimeLab-v2.0.0-Android-arm64.apk`](https://github.com/loeuf237/animelab/releases/download/v2.0.0/AnimeLab-v2.0.0-Android-arm64.apk) | Signed ARM64 APK with Anikku APK extension support |
| **Android — Standard (ARM64)** | [`AnimeLab-v2.0.0-Android-standard-arm64.apk`](https://github.com/loeuf237/animelab/releases/download/v2.0.0/AnimeLab-v2.0.0-Android-standard-arm64.apk) | Signed ARM64 APK without Anikku / install permissions (Play Protect-friendly) |
| **Android — Core (ARM64)** | [`AnimeLab-v2.0.0-Android-core-arm64.apk`](https://github.com/loeuf237/animelab/releases/download/v2.0.0/AnimeLab-v2.0.0-Android-core-arm64.apk) | Clean ARM64 APK with Anikku runtime and zero bundled repositories |
| **Windows (x64)** | [`AnimeLab-v2.0.0-Desktop-Windows-x64.zip`](https://github.com/loeuf237/animelab/releases/download/v2.0.0/AnimeLab-v2.0.0-Desktop-Windows-x64.zip) | Native WebView2 window + launcher (0 MB JVM bundled) |
| **Linux (x64)** | [`AnimeLab-v2.0.0-Linux-x64.tar.gz`](https://github.com/loeuf237/animelab/releases/download/v2.0.0/AnimeLab-v2.0.0-Linux-x64.tar.gz) | Portable bundle (`run.sh` / WebUI, 0 MB JVM bundled) |
| **macOS (Apple Silicon)** | [`AnimeLab-v2.0.0-macOS-arm64-UNTESTED.zip`](https://github.com/loeuf237/animelab/releases/download/v2.0.0/AnimeLab-v2.0.0-macOS-arm64-UNTESTED.zip) | **Experimental** — CI-built, untested on macOS hardware |
| **macOS (Intel x64)** | [`AnimeLab-v2.0.0-macOS-x64-UNTESTED.zip`](https://github.com/loeuf237/animelab/releases/download/v2.0.0/AnimeLab-v2.0.0-macOS-x64-UNTESTED.zip) | **Experimental** — CI-built, untested on macOS hardware |

<details>
<summary>Android installation: Google Play Protect &amp; Obtainium</summary>

- **Google Play Protect warning**: Because AnimeLab is open-source, embeds a local Python/FFmpeg runtime, and is distributed outside Google Play (with optional APK extension support), Play Protect may display *"Harmful app blocked"* during sideloading. If you downloaded the APK from the official GitHub Releases page above, tap **More details → Install anyway** for that installation only — **never disable Google Play Protect globally**.
- **Verify integrity & signing certificate**: Every release includes `SHA256SUMS.txt` and its Ed25519 signature `SHA256SUMS.txt.sig`. Official Android builds are always signed with the fixed production certificate SHA-256 `bdfde1d5b941680c8efb28f8692d894294762a9ad02292805457d5a82a3160b5` (allowing safe in-place upgrades without uninstalling).
- **Automatic updates via Obtainium**: Add `https://github.com/loeuf237/animelab` in [Obtainium](https://obtainium.imranr.dev/) with APK filter regex `AnimeLab-.*-Android-arm64\.apk` to track signed GitHub releases automatically.

</details>

---

## Sources, Extensions & Verification

- **Decoupled Core & Signed Extension Updates**: Official community sources and companion extractors live in the signed external repository [`loeuf237/animelab-sources`](https://github.com/loeuf237/animelab-sources) (merged at release for Desktop, Android **Full**, and Android **Standard**, and excluded from the store-friendly **Android Core** build). Installed extensions update **OTA** inside the app without reinstalling AnimeLab.
- **Download Queue & Multi-Track MKV Player**: Smart queue (pause/resume, live rate limits, `⋮` series priority reordering, batch episode ranges, FFmpeg subtitle/audio muxing, 1DM-style Android notifications), Auto-DL favorite tracking, local-first playback for downloaded episodes, and native **multi-audio & MKV subtitle** track selection on Desktop and Android (including SAF `content://`).
- **Aniyomi / Anikku / Animiru Repositories**:
  - Concurrent single or multi-repo import; refreshing catalogues preserves installed versions and customized recipes. Torrent extensions are clearly marked *Coming soon*.
  - **Desktop / Server (Hybrid Engine)**: Combines a zero-JVM **pure-Python HTML, REST JSON & GraphQL interpreter** with an optional **on-demand Desktop JVM runtime** (`desktop-extension-runtime`, **0 MB bundled by default**). AnimeLab uses your **system Java 17+** first, and offers one-click installation of the lightweight bridge (~20 MB) or minimal `jlink` JRE (~45 MB total) from **Desktop Launcher → Extensions** or **Extensions → Anikku** with instant hot-reload — see [Hybrid Desktop Anikku engine & recipes](docs/extension-recipes.md).
  - **Android**: Executes an isolated `:extension-runtime` APK worker host with explicit trust approval, loopback `HttpServer` support, and concurrent hoster resolution — see [extension usage and validation status](docs/studies/aniyomi-anikku/UTILISATION.md).
- **Seanime Extensions (JavaScript / TypeScript)**: Built-in **V8 (`mini-racer`)** engine on Desktop/Server (`seanime_runtime.py`) paired with an integrated Android offscreen `WebView` JS bridge.
- **CloudStream (`.cs3`) & Host Extractors (Roadmap)**: Planned `.cs3` support for PC ([#64](https://github.com/loeuf237/animelab/issues/64)) and Android ([#65](https://github.com/loeuf237/animelab/issues/65)), expanded Anikku compatibility ([#61](https://github.com/loeuf237/animelab/issues/61)), and multi-hoster video extractors ([#62](https://github.com/loeuf237/animelab/issues/62)).
- **Anti-Bot Verification & Proxies**: Generic manifest-driven verification flows with cookie capture ([docs/browser-verification.md](docs/browser-verification.md)), Anikku-style Android `VerificationActivity`, isolated WebKitGTK / Edge WebView2 / Chromium handling on Desktop, and proxy settings under **Settings → Proxy & Network**.

---

## Shared Server & Accounts

An optional multi-user mode provides administrator-managed accounts, invitation and recovery codes, role permissions, and private per-user libraries, source sessions, and download queues. It runs from source, Docker, or locally via the desktop launcher's **Authentication** tab, while personal single-user mode remains the default. See [shared-server setup and security](docs/shared-server.md).

---

## Run from Source & Docker

**From a Release**: Download the package for your OS from the [Downloads table](#downloads-v200), extract it, and launch `AnimeLab` (opens natively or at `http://127.0.0.1:8080/app/`).

**Source Requirements**: **Python 3.15** (`.python-version` defaults to `3.15`), **Node.js 22 LTS (22.13+)** + `npm`, **FFmpeg / ffprobe** on `PATH`, and **[uv](https://docs.astral.sh/uv/getting-started/installation/)**.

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
| `ANIMELAB_DISABLE_DESKTOP_JVM` | Force pure-Python Anikku engine (disable Desktop JVM worker) | `false` |
| `ANIMELAB_JVM_JAVA` | Explicit Java 17+ executable path override for Desktop JVM | Auto-detected |

- **Legacy compatibility**: Legacy `ANIMAN_*` aliases, `~/.animan`, and Android package ID `com.animan.app` remain supported for seamless upgrades ([docs/legacy-identifiers.md](docs/legacy-identifiers.md)).
- **Local CI suite**: Run `uv run --locked python scripts/check.py all` (Ruff, mypy, ESLint, Prettier, Vue build, pytest, and Playwright).

</details>

---

## Community, Roadmap & Contributing

- **Community**: [Discord Server](https://discord.gg/uSDV9xkV5R) · [Telegram Group](https://t.me/AnimeLabGroup) · [Telegram Channel](https://t.me/animelabchannel) · [GitHub Discussions](https://github.com/loeuf237/animelab/discussions) · [CONTRIBUTORS.md](CONTRIBUTORS.md) · [CONTRIBUTING.en.md](CONTRIBUTING.en.md) ([Français](CONTRIBUTING.md))
- **Roadmap**: Tracked in **[#12](https://github.com/loeuf237/animelab/issues/12)** — active priorities are **[#57](https://github.com/loeuf237/animelab/issues/57)** (Vite code-splitting), **[#25](https://github.com/loeuf237/animelab/issues/25)** (Android player touch/fluidity), **[#27](https://github.com/loeuf237/animelab/issues/27)** (Android offline playback), **[#61](https://github.com/loeuf237/animelab/issues/61)** (Anikku DEX recipes), and **[#62](https://github.com/loeuf237/animelab/issues/62)** (video hoster extractors).

---

## License

Licensed under the [GPL-3.0-only](LICENSE) License.
