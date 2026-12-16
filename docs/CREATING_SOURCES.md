# Creating & Maintaining AnimeLab Sources and Video Extractors

AnimeLab decouples **sources** and **video host extractors** from the core application, inspired by Tachiyomi's extension architecture (`extensions-lib` + static `index.json` repositories + signature/trust gates).

---

## Architecture Overview

1. **Public SDK v1 (`animelab.sdk`, `apiVersion = 1`)**:
   Sources and extractors import from `animelab.sdk` rather than private internals. They receive an isolated `PluginContext` (`ctx.http`, `ctx.extractors`, `ctx.logger`) wired automatically to AnimeLab's proxy pool, cookie jar, and Cloudflare/WebView verification flow.
2. **Three-tier Precedence (`local > installed > bundled`)**:
   - `local/` — User-imported JSON recipes or Python plugins (`~/.animan/source_plugins/local/` on desktop/server, `filesDir/source_plugins/local/` on Android).
   - `installed/` — Versioned updates downloaded from remote `index.json` repositories.
   - `bundled/` — Snapshot shipped with the app (`animelab/sources_catalog/`) guaranteeing out-of-the-box offline fallback.
3. **Automatic Rollback**:
   If a repository update or local override raises a load, syntax, or SDK compatibility error, AnimeLab disables the broken override and automatically restores the bundled version.
4. **Trust & Security Model**:
   - **JSON recipes (`format: "json"`)** run inside AnimeLab's declarative parser (`AniyomiContainerSource`) with **zero arbitrary code execution** and can be imported freely.
   - **Python plugins (`format: "python"`)**:
     - Remote packages verify **SHA-256** and optional **Ed25519** cryptographic signatures.
     - Locally imported Python scripts are statically inspected via Python's AST (without executing code), stay inactive (`pending_approval`) until the user explicitly reviews the **SHA-256 fingerprint** and clicks **Trust**, and automatically revoke trust if edited on disk.
     - Disabled in multi-user shared deployments (`ANIMELAB_SHARED_WORKER=1`) unless `ANIMELAB_ALLOW_CUSTOM_PYTHON_SOURCES=1` is set.

---

## Option A — Declarative JSON Recipe (`format: "json"`, Recommended)

JSON recipes cover most HTML/WordPress/API anime sites with zero code. You can import a single `.json` file directly in **Extensions → AnimeLab → Import local source**.

### Example `recipe.json`

```json
{
  "id": "my-anime-site",
  "name": "My Anime Site",
  "version": "1.0.0",
  "lang": "fr",
  "baseUrl": "https://example.anime",
  "searchPath": "/?s={query}",
  "searchSelector": "article.anime-card",
  "latestPath": "/latest/",
  "latestSelector": "article.anime-card",
  "popularPath": "/popular/",
  "popularSelector": "article.anime-card",
  "titleSelector": "h2.entry-title",
  "linkSelector": "a.poster-link",
  "imageSelector": "img",
  "detailTitleSelector": "h1.anime-title",
  "synopsisSelector": ".synopsis p",
  "genreSelector": ".genres a",
  "episodeListSelector": ".episodes-list a",
  "episodeUrlSelector": "a",
  "episodeTitleSelector": "a",
  "supportsLatest": true
}
```

---

## Option B — Python SDK v1 Plugin (`format: "python"`)

Use Python when a site needs multi-step API calls, dynamic tokens, custom decryption, or a new **video host extractor**.

Declare a static `MANIFEST` dictionary at module level so AnimeLab can inspect metadata safely before execution, and export `class Plugin(SourcePlugin)` (or `create_plugin(ctx)`).

### 1. Python Source Example (`source.py`)

```python
from __future__ import annotations

import re
from urllib.parse import quote_plus, urljoin
from bs4 import BeautifulSoup

from animelab.sdk import (
    AnimeDetail,
    AnimeResult,
    Episode,
    PluginCapabilities,
    SourcePlugin,
)

MANIFEST = {
    "id": "custom-python-site",
    "name": "Custom Python Site",
    "version": "1.0.0",
    "apiVersion": 1,
    "kind": "source",
    "format": "python",
    "lang": "fr",
    "baseUrl": "https://custom.anime",
    "domains": ["custom.anime"],
    "description": "Custom Python source example.",
    "author": "Community",
}


class Plugin(SourcePlugin):
    capabilities = PluginCapabilities(search=True, detail=True, latest=True, popular=False)

    async def get_latest_releases(self) -> list[AnimeResult]:
        resp = await self.ctx.http.get(self.base_url)
        soup = BeautifulSoup(resp.text, "html.parser")
        out: list[AnimeResult] = []
        for card in soup.select(".card a"):
            href = card.get("href") or ""
            title = card.get_text(" ", strip=True)
            if href and title:
                out.append(AnimeResult(id=href, title=title, url=urljoin(self.base_url, href), source=self.id))
        return out

    async def search_anime(self, query: str) -> list[AnimeResult]:
        resp = await self.ctx.http.get(f"{self.base_url}/search?q={quote_plus(query)}")
        soup = BeautifulSoup(resp.text, "html.parser")
        out: list[AnimeResult] = []
        for card in soup.select(".card a"):
            href = card.get("href") or ""
            title = card.get_text(" ", strip=True)
            if href and title:
                out.append(AnimeResult(id=href, title=title, url=urljoin(self.base_url, href), source=self.id))
        return out

    async def get_anime_detail(self, url: str) -> AnimeDetail | None:
        resp = await self.ctx.http.get(url)
        soup = BeautifulSoup(resp.text, "html.parser")
        h1 = soup.select_one("h1")
        episodes = [
            Episode(
                number=idx,
                title=link.get_text(" ", strip=True) or f"Episode {idx}",
                url=urljoin(url, link.get("href") or ""),
            )
            for idx, link in enumerate(soup.select(".episodes a"), 1)
            if link.get("href")
        ]
        return AnimeDetail(
            id=url,
            title=h1.get_text(" ", strip=True) if h1 else url,
            url=url,
            source=self.id,
            episodes=episodes,
        )

    async def get_episode_sources(self, url: str) -> list[dict]:
        resp = await self.ctx.http.get(url)
        return [
            {"url": match.group(1), "server": "Embed"}
            for match in re.finditer(r'<iframe[^>]+src=["\']([^"\']+)["\']', resp.text)
        ]
```

> `self.ctx.http` automatically raises `animelab.sdk.VerificationRequired(url)` if Cloudflare/anti-bot protection triggers so the WebView verification prompt appears seamlessly in the UI.

### 2. Python Video Extractor Example (`extractor.py`)

If a video hoster (like Lulustream or Vidmoly) changes its obfuscation, publish or override just the extractor:

```python
import re
from animelab.sdk import ExtractorPlugin, ExtractorResult

MANIFEST = {
    "id": "myhost",
    "name": "MyHost",
    "version": "1.0.1",
    "apiVersion": 1,
    "kind": "extractor",
    "format": "python",
    "lang": "all",
    "domains": ["myhost.example"],
    "author": "Community",
}


class Plugin(ExtractorPlugin):
    async def extract(self, url: str, referer: str | None = None, preferred_quality: str | None = None):
        resp = await self.ctx.http.get(url, headers={"Referer": referer or self.get_default_referer(url) or ""})
        match = re.search(r'(https?://[^"\']+\.(?:m3u8|mp4)[^"\']*)', resp.text)
        if not match:
            return None
        return ExtractorResult(video_url=match.group(1), server_name=self.name, headers=self.get_headers(url))
```

---

## Developer CLI (`scripts/source_dev.py`)

```bash
# Scaffold a new JSON or Python source
uv run python scripts/source_dev.py init my-site --format json --name "My Site" --base-url "https://my.site"
uv run python scripts/source_dev.py init my-py-site --format python --name "My Py Site" --base-url "https://my.site"

# Validate manifest, AST/recipe & compute deterministic SHA-256
uv run python scripts/source_dev.py validate ./my-site

# Run live latest + search + detail test
uv run python scripts/source_dev.py test ./my-site --query naruto

# Package into a distributable .zip
uv run python scripts/source_dev.py pack ./my-site --out ./dist
```

---

## Publishing a Standalone `animelab-sources` Repository

Like Tachiyomi's `repo` branch, you can host updates statically on GitHub Pages or GitHub Raw with **zero backend**:

```bash
# 1. Generate an Ed25519 keypair once (store private_key.pem as a GitHub Actions secret)
uv run python scripts/build_sources_repo.py keygen --out-dir ./keys

# 2. Build signed .zip packages + index.json
uv run python scripts/build_sources_repo.py build \
  --catalog ./animelab/sources_catalog \
  --out ./repo-dist \
  --base-url "https://raw.githubusercontent.com/<user>/animelab-sources/repo" \
  --sign-key ./keys/private_key.pem
```

Users add `<base-url>/index.json` (plus optional `public_key.pem`) inside **Extensions → AnimeLab → Repositories** and receive source or extractor hotfixes immediately without updating AnimeLab itself.
