---
title: Credits & Founding Testers
description: Contributors, translators, Founding macOS Testers, and open-source technologies behind AnimeLab.
---

# Credits & Founding Testers

AnimeLab is a free, **GPL-3.0-only** open-source project built in the open. This page recognizes the contributors, testers, and open-source communities that make AnimeLab possible.

## Maintainer & Contributors

| Contributor | Area |
| --- | --- |
| **[@loeuf237](https://github.com/loeuf237)** | Creator & Lead Maintainer |
| **Beehtrix** | Test suite resilience ([PR #104](https://github.com/loeuf237/animelab/pull/104)) |
| **Mr-Neutr0n** | Aniyomi/Anikku APK compatibility report docs ([Issue #16](https://github.com/loeuf237/animelab/issues/16)) |
| **Turgay Nalbant** | Local library title filtering ([PR #31](https://github.com/loeuf237/animelab/pull/31)) |

See also [CONTRIBUTORS.md](https://github.com/loeuf237/animelab/blob/main/CONTRIBUTORS.md) in the repository.

---

## Founding Testers Program (macOS Hardware QA)

Because our macOS packages (`arm64` Apple Silicon and `x64` Intel) are compiled on GitHub Actions without access to physical Mac hardware, they remain marked **`UNTESTED`** until community testers verify them.

::: info First spots open!
No founding macOS testers yet — the first volunteers who complete the 5-minute macOS checklist will be permanently listed here, in `CONTRIBUTORS.md`, and in the release notes (plus the **macOS Tester** role on Discord).
:::

**How to join in 5 minutes:**
1. Download the latest macOS archive from [GitHub Releases](https://github.com/loeuf237/animelab/releases).
2. Remove quarantine if needed (`xattr -dr com.apple.quarantine AnimeLab.app`) and launch the app.
3. Load the 100% legal [Open Animation Demo (CC-BY)](/demo) or a local video folder, test playback + subtitle switching + one download.
4. Share your **macOS version**, **chip (Apple Silicon / Intel)**, and results in **`#macos-testers`** on [Discord](https://discord.gg/uSDV9xkV5R) or in [Issue #55](https://github.com/loeuf237/animelab/issues/55).

---

## Want to Contribute?

We keep beginner-friendly, well-scoped tasks labeled [`good first issue`](https://github.com/loeuf237/animelab/labels/good%20first%20issue) (for example `#51` keyboard shortcuts & PiP, `#62` video hoster extractors, `#74` Discord Rich Presence, and `#78` customizable Plex/Jellyfin naming templates).

- Read the [First Contribution Guide](https://github.com/loeuf237/animelab/blob/main/docs/first-contribution.en.md)
- Join our bilingual [Discord Server](https://discord.gg/uSDV9xkV5R) or [GitHub Discussions](https://github.com/loeuf237/animelab/discussions)

---

## Open-Source Stack & Creative Commons Media

- **Application stack:** Python 3.15, FastAPI, Vue 3, Vite, FFmpeg / ffprobe, SQLite, Chaquopy (Android), mini-racer (V8), PySide6 / WebView2 / WebKitGTK, VitePress.
- **Open Demo films:** Official Creative Commons (**CC-BY**) open movies produced by the **Blender Foundation** (*Sintel*, *Big Buck Bunny*, *Elephants Dream*, *Tears of Steel*).
