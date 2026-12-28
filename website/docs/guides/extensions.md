---
title: Sources, Extensions & Verification
description: How AnimeLab v2.0.0 decouples its core from external repositories and executes Aniyomi/Anikku extensions (pure Python + on-demand JVM) and Seanime JS/TS extensions safely.
---

# Sources, Extensions & Verification

AnimeLab follows a **decoupled core** design: the core application hosts **no media files** and embeds **no hardcoded third-party streaming providers**. All content discovery happens through user-selected extension ecosystems managed under **Sources → Extensions**.

## Decoupled Core & Signed OTA Extension Updates

- **Clean Core Architecture:** Official community extension bundles and companion video extractors live outside the core codebase and are excluded entirely from the **Android Core** build (`zero bundled repositories`).
- **OTA Extension Updates:** Installed extensions can be updated directly inside AnimeLab without reinstalling the application, and companion video extractors install automatically when adding a repository in `Android Core`.

## Aniyomi / Anikku / Animiru Repositories

Add one or multiple Aniyomi-compatible `index.min.json` repositories concurrently. Refreshing catalogues preserves installed versions and customized recipes. *(Torrent extensions are clearly marked **Coming soon** and disabled cleanly.)*

- **Desktop & Docker (Hybrid Engine — 0 MB JVM bundled by default):**
  1. **Pure-Python Phase (Zero JVM):** Decodes HTML/Jsoup selectors, AJAX endpoints, REST JSON, and GraphQL schemas directly in Python 3.15.
  2. **Optional On-Demand JVM Runtime:** For extensions relying on complex compiled Kotlin bytecode, AnimeLab uses your **system Java 17+** first or installs a minimal on-demand bridge (~20 MB) / `jlink` JRE (~45 MB total) in one click from **Desktop Launcher → Extensions** or **Extensions → Anikku**, with instant hot-reload and Android stream-resolution parity.
- **Android (`:extension-runtime`):** Executes Anikku APK extensions inside an isolated worker process with explicit **signing-certificate & SHA-256 trust approval**, loopback `HttpServer` lifecycle support, concurrent hoster resolution, and `GatewayInterceptor` network mediation.

## Seanime Extensions (JavaScript / TypeScript)

Browse Seanime marketplaces, test extensions locally, and resolve streams across every platform:

- **Desktop & Docker:** Sandboxed **V8 (`mini-racer`)** engine (`seanime_runtime.py`) with isolated extension storage and HTTP bridge callbacks.
- **Android:** Isolated offscreen **Android WebView bridge (`SeanimeJsBridge`)** supporting `async` calls, cancellation scopes, and verification forwarding.

## Built-In WebView Anti-Bot Verification & Proxies

When a remote host presents an interactive security or anti-bot challenge:

1. AnimeLab raises a generic manifest-driven **`VerificationRequired`** prompt instead of failing silently.
2. Click **Verify in WebView** to open an isolated verification window inside AnimeLab:
   - **Android:** Material 3 `VerificationActivity` with navigation controls, cookie reset, mobile user-agent parity, and automatic session capture.
   - **Desktop (Linux / Windows / macOS):** Isolated WebKitGTK, Edge WebView2, WKWebView, or compact Chromium window.
3. Once cleared, AnimeLab captures session cookies locally and automatically resumes your search or download.

Need custom routing? Configure **HTTP / SOCKS5** proxies under **Settings → Proxy & Network**. *(Optional public proxy list loading is strictly manual and marked experimental — never triggered automatically on startup.)*
