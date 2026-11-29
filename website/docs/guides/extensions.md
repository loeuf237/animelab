---
title: Sources, Extensions & Network Tools
description: How AnimeLab supports built-in providers, Aniyomi/Anikku repositories, Seanime JS/TS extensions, WebView verification, and proxies.
---

# Sources, Extensions & Verification

AnimeLab separates built-in native sources from user-installed community extension ecosystems under **Sources → Extensions**.

## Built-in Native Sources

Out of the box, AnimeLab includes native scrapers and resolvers (with configurable mirrors and per-source preferences), notably **French-Stream**, **French-Manga**, **VoirAnime**, and **AnimePahe**.

## Aniyomi / Anikku / Animiru Repositories

You can add one or multiple Aniyomi-compatible `index.min.json` repositories concurrently:

- **On Desktop & Docker (`SourceRecipe`):** AnimeLab inspects APK metadata, DEX selectors, and HTTP constants to generate a serializable `SourceRecipe` executed by the Python runtime — including AJAX episode lists, Anime-Sama's `lien:` / `epsJeton` / `/api/lien.php`, Bootstrap `data-content` popovers, and Jsoup CSS selector translations.
  - *Limitation:* Extensions whose core logic relies on obfuscated compiled Kotlin bytecode or JSON-only API flows (`APIOnlyExtensionError`) cannot be arbitrarily executed outside an Android ART VM.
- **On Android (`:extension-runtime`):** Validation builds run an isolated APK worker process with explicit trust approval (recording package signing certificate and SHA-256) and `GatewayInterceptor` network mediation without direct socket leaks.

## Seanime Extensions (JavaScript / TypeScript)

AnimeLab includes built-in support for browsing **Seanime marketplaces**, testing source syntax/search locally, and resolving video streams:

- **Desktop & Docker:** Executed via an embedded **V8 (`mini-racer`)** engine (`seanime_runtime.py`) with isolated extension storage and HTTP bridge callbacks.
- **Android:** Executed through an isolated offscreen **Android WebView bridge (`SeanimeJsBridge`)** supporting `async` calls, cancellation scopes, and verification forwarding.

## Cloudflare Verification & Proxies

When a remote host presents an interactive bot check:

1. AnimeLab raises a **`VerificationRequired`** prompt instead of failing silently.
2. Click **Verify in WebView** to open a clean, isolated temporary verification window:
   - **Android:** `VerificationActivity` with navigation controls and automatic cookie capture on clearance.
   - **Linux / Windows / macOS:** Dedicated GTK3/WebKit2GTK, Edge WebView2, WKWebView, or compact Chromium `--app` window.
3. Once verified, AnimeLab captures session cookies and automatically retries your search or paused download without losing partial segments.

Need proxy routing? Configure **automatic public HTTPS proxies** or custom **HTTP / SOCKS5** endpoints under **Settings → Proxy & Network**.
