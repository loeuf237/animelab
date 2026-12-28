# Your first AnimeLab contribution

[Français](first-contribution.md) | [English](first-contribution.en.md)

Choose one task below and comment on its issue with your approach, platform, and
any help you need. Check recent comments first to avoid duplicate work. The
[roadmap tracker #12](https://github.com/loeuf237/animelab/issues/12) lists the
full backlog.

The maintainer can help scope the change, point to the right files, and guide
local checks (`uv run --locked python scripts/check.py all`). A hardware test
report or draft PR is plenty to start. See [CONTRIBUTING](../CONTRIBUTING.en.md).

Baseline as of **28 December 2026**: release **[v2.0.0](https://github.com/loeuf237/animelab/releases/tag/v2.0.0)**
(**Python 3.15**, **Node.js 22.13+**, **uv**, **FFmpeg/ffprobe**, 7 color palettes).
Always record the exact tag or `git rev-parse HEAD` you tested.

## 1. Frontend & UX (`good first issue`)

- **[#57 — Code-split the main Vite bundle](https://github.com/loeuf237/animelab/issues/57)** *(Active priority)*:
  split routes and heavy chunks in `frontend/` to speed up cold starts in Android and Desktop WebViews.
- **[#51 — Keyboard shortcuts & Picture-in-Picture (PiP)](https://github.com/loeuf237/animelab/issues/51)**:
  add full keyboard playback shortcuts (`Space`, arrow keys, `F`, `M`, etc.) and PiP support in the built-in Desktop/Web player.
- **[#78 — Customizable filename & folder templates (Plex / Jellyfin / Kodi)](https://github.com/loeuf237/animelab/issues/78)**:
  allow users to customize exported folder and episode filename patterns.

**Local validation:** `npm --prefix frontend run build` and `uv run --locked python scripts/check.py frontend` (plus `uv run --locked python scripts/i18n_sync.py check --strict-all` whenever adding translated UI strings).

## 2. Hardware & Offline QA (`help wanted` — no code required)

- **[#55 — Real-hardware macOS validation (Apple Silicon & Intel)](https://github.com/loeuf237/animelab/issues/55)**:
  our CI-built `v2.0.0` macOS archives are currently marked `UNTESTED`. Test `AnimeLab-v2.0.0-macOS-arm64-UNTESTED.zip` or `x64` after running `xattr -dr com.apple.quarantine AnimeLab.app` and post a short report (launch, WebView, MKV playback, on-demand JVM runtime).
- **[#27 — Android airplane-mode offline playback](https://github.com/loeuf237/animelab/issues/27)** *(Active priority)*:
  verify cold launch, local/SAF media access, multi-track MKV audio/subtitle switching, and position restore with no network on Android 10+ ARM64.

**Deliverable:** a structured comment on the relevant issue (device model, OS version, observed steps — never share cookies or personal databases).

## 3. Extensions & Video Extractors (`good first issue` / `help wanted`)

- **[#62 — Video hoster extractors & embed fallback resolution](https://github.com/loeuf237/animelab/issues/62)** *(Active priority)*:
  improve generic video stream and HLS/DASH fallback resolution for compatible Aniyomi/Anikku/Seanime extensions while respecting the decoupled-core rule (zero hardcoded third-party streaming sites in the main repo).

## Proposals and review

In your comment or PR, include the chosen task, platform/version, checks run, and
any questions. Keep each PR focused on a single deliverable.

Use [GitHub Discussions](https://github.com/loeuf237/animelab/discussions) (or
the [Telegram Group](https://t.me/AnimeLabGroup)) for open questions. Accepted
contributions — code, hardware testing, translations, and docs — are credited in
release notes.
