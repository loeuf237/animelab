<div align="center">

<h1>AnimeLab</h1>

<p><strong>Self-hosted & mobile anime downloader, library manager, and offline companion.</strong></p>

<p>
  <strong>English</strong> · <a href="README.fr.md">Français</a>
</p>

<p>
  <a href="https://getanimelab.pages.dev">Website</a> ·
  <a href="https://github.com/loeuf237/animelab/releases/latest">Latest Release (v2.0.0)</a> ·
  <a href="docs/releases/v2.0.0.md">Release Notes</a> ·
  <a href="https://paypal.me/viny237">Sponsor</a> ·
  <a href="https://github.com/loeuf237/animelab/issues/12">Roadmap (#12)</a>
</p>

<p>
  <a href="https://github.com/loeuf237/animelab/releases/tag/v2.0.0"><img src="https://img.shields.io/badge/release-v2.0.0-0ea5e9?style=flat-square" alt="Release v2.0.0"></a>
  <a href="https://github.com/loeuf237/animelab/actions"><img src="https://img.shields.io/github/actions/workflow/status/loeuf237/animelab/ci.yml?branch=main&style=flat-square" alt="CI Status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--only-22c55e?style=flat-square" alt="License: GPL-3.0-only"></a>
  <a href="https://paypal.me/viny237"><img src="https://img.shields.io/badge/sponsor-PayPal-ec4899?style=flat-square&logo=paypal&logoColor=white" alt="Sponsor via PayPal"></a>
  <img src="https://img.shields.io/badge/platforms-Windows%20%7C%20Linux%20%7C%20Android%20%7C%20macOS%20(exp.)-6366f1?style=flat-square" alt="Platforms">
</p>

</div>

---

## Visual Overview

Captured on **Linux (AMOLED Dark)** and **Android ARM64 (Waydroid)** with live extensions, end-to-end episode downloads, and theme switching.

<div align="center">
  <img src="docs/showcase/animelab-overview.gif" alt="AnimeLab v0.4.0 Linux AMOLED walkthrough" width="100%">
  <p>
    <a href="docs/showcase/animelab-demo.mp4">Watch full Desktop walkthrough (MP4)</a> ·
    <a href="docs/showcase/animelab-android.mp4">Watch full Android Waydroid walkthrough (MP4)</a>
  </p>
</div>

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

**From a Release**: Download the package for your OS from the [Downloads table](#downloads-v050), extract it, and launch `AnimeLab` (opens natively or at `http://127.0.0.1:8080/app/`).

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
