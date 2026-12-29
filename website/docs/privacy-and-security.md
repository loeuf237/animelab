---
title: Privacy, Security & Network Transparency
description: Exhaustive breakdown of what can leave your device in AnimeLab v2.0.0, extension sandboxing, Android APK trust approval, server hardening, and SHA-256 / Ed25519 verification.
---

# Privacy, Security & Network Transparency

AnimeLab is designed to run **offline-first** on your own device or self-hosted server under the **GPL-3.0-only** license. There is no analytics SDK, no advertising network, no telemetry beacon, and no mandatory cloud account.

## What Can Leave Your Device, and When

Because an extension-based media manager still makes network requests when you ask it to, here is the **complete list** of outbound connections AnimeLab can make:

| Outbound connection | When it happens | Required? |
| --- | --- | --- |
| **GitHub Releases API** (`api.github.com`) | Optional update check on startup or in **Settings → General**. Never downloads binaries without explicit confirmation. | Optional |
| **GitHub Releases Assets** (`github.com`) | Only when you click to download an app update or install the optional on-demand Desktop JVM runtime (`desktop-extension-runtime`). | Explicit click |
| **User-configured extension repos & sources** | When you add an Aniyomi/Anikku `index.min.json` repository, a Seanime marketplace/manifest, or browse/download episodes from enabled extensions. | User-chosen |
| **Official Open Demo Catalog** (`getanimelab.pages.dev/demo/` & `download.blender.org`) | Only if you click **Load Open Demo** to test Creative Commons Blender Foundation short films. | Optional |
| **Public HTTPS proxy list** | Strictly manual and marked **experimental** in **Settings → Proxy & Network**. Never fetched automatically on startup. | Manual only |

Everything else — your **SQLite library**, watch history, favorites, Auto-DL rules, download queue, and downloaded **MKV/MP4** files — stays strictly local on your device or inside your own Docker volume.

## Extension Security Model

Running third-party extension code is the highest-risk surface in any media manager. AnimeLab isolates each extension runtime explicitly:

- **Android Anikku APK Worker (`:extension-runtime`)**
  - Extensions run in a dedicated, isolated Android worker process — never inside the main app process.
  - Before any extension APK executes, AnimeLab requires **explicit user trust approval** recording the APK's package name, signing certificate, and SHA-256 digest.
  - Network traffic from extensions is mediated through `GatewayInterceptor` to keep session handling controlled.
- **Desktop / Docker Hybrid Engine**
  - **Pure-Python Phase (Default):** Parses HTML/Jsoup, REST JSON, and GraphQL safely without executing arbitrary Java bytecode (**0 MB JVM bundled**).
  - **Optional Desktop JVM Worker:** Isolated child process launched only when installed and enabled; can be disabled completely with `ANIMELAB_DISABLE_DESKTOP_JVM=true`.
- **Seanime JS/TS Sandboxing**
  - **Desktop / Docker:** Executes inside an embedded **V8 (`mini-racer`)** isolate (`seanime_runtime.py`) with explicit SSRF URL validation (`is_safe_url_async`) blocking requests to loopback/private addresses (`127.0.0.1`, `localhost`, `file://`, metadata IPs).
  - **Android:** Executes inside an isolated offscreen Android WebView bridge (`SeanimeJsBridge`).
- **Isolated Anti-Bot Verification WebViews**
  - Verification windows (`VerificationActivity` on Android, WebKitGTK / Edge WebView2 on Desktop) run in dedicated views with `setSupportMultipleWindows(false)` and an explicit **Clear cookies** action. Cookies captured for a source are stored locally and never uploaded.

## Self-Hosted Server Hardening

When deploying AnimeLab with Docker or `run.py`:

- **Host Header Protection:** Binds to `127.0.0.1` by default and rejects unknown HTTP `Host` headers (`HTTP 400`) unless explicitly whitelisted in `ANIMELAB_ALLOWED_HOSTS`.
- **Per-User Isolation (Shared Server Mode):** Enabling `compose.shared.yaml` isolates libraries, watch history, source sessions, and download queues per account, managed by administrator-issued one-time invitation and recovery codes.
- **Safe File Access:** Local media serving and subtitle discovery enforce strict path-containment checks (`is_safe_path`) against configured download roots.

## Verifying Release Integrity

Every official release published on [GitHub Releases](https://github.com/loeuf237/animelab/releases) is built from public CI workflows in `.github/workflows/` and ships with:

1. **`SHA256SUMS.txt`** — SHA-256 digests for every Android APK and Desktop archive.
2. **`SHA256SUMS.txt.sig`** — Ed25519 signature over `SHA256SUMS.txt`.
3. **Fixed Android Production Signing Certificate (SHA-256):**
   ```txt
   bdfde1d5b941680c8efb28f8692d894294762a9ad02292805457d5a82a3160b5
   ```
   Every official Android build (`Full`, `Standard`, and `Core`) is signed with this exact certificate, guaranteeing both cryptographic continuity and safe in-place upgrades.
