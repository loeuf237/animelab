#!/usr/bin/env python3
"""Developer CLI (`init`, `validate`, `test`, `pack`) for creating AnimeLab sources & extractors."""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from animelab.sdk.json_source import compile_json_recipe  # noqa: E402
from animelab.sdk.models import PluginManifest, SDK_API_VERSION  # noqa: E402
from animelab.services.sources.plugins.manager import NativePluginManager  # noqa: E402
from animelab.services.sources.plugins.trust import (  # noqa: E402
    compute_bytes_sha256,
    compute_directory_sha256,
    extract_manifest_from_python_ast,
)

_PYTHON_SOURCE_TEMPLATE = '''"""Custom AnimeLab source plugin: {name}."""
from __future__ import annotations

import re
from urllib.parse import quote_plus, urljoin
from bs4 import BeautifulSoup

from animelab.sdk import AnimeDetail, AnimeResult, Episode, SourcePlugin

MANIFEST = {{
    "id": "{id}",
    "name": "{name}",
    "version": "1.0.0",
    "apiVersion": {api_version},
    "kind": "source",
    "format": "python",
    "lang": "{lang}",
    "baseUrl": "{base_url}",
    "domains": {domains_json},
    "description": "Source personnalisée pour {name}.",
    "author": "Community",
}}


class Plugin(SourcePlugin):
    async def get_latest_releases(self) -> list[AnimeResult]:
        resp = await self.ctx.http.get(self.base_url)
        soup = BeautifulSoup(resp.text, "html.parser")
        results: list[AnimeResult] = []
        for card in soup.select("article a, .anime-card a")[:20]:
            title = card.get_text(" ", strip=True)
            href = card.get("href") or ""
            if title and href:
                results.append(AnimeResult(id=href, title=title, url=urljoin(self.base_url, href), source=self.id))
        return results

    async def search_anime(self, query: str) -> list[AnimeResult]:
        resp = await self.ctx.http.get(f"{{self.base_url.rstrip('/')}}/?s={{quote_plus(query)}}")
        soup = BeautifulSoup(resp.text, "html.parser")
        results: list[AnimeResult] = []
        for card in soup.select("article a, .anime-card a")[:20]:
            title = card.get_text(" ", strip=True)
            href = card.get("href") or ""
            if title and href:
                results.append(AnimeResult(id=href, title=title, url=urljoin(self.base_url, href), source=self.id))
        return results

    async def get_anime_detail(self, url: str) -> AnimeDetail | None:
        resp = await self.ctx.http.get(url)
        soup = BeautifulSoup(resp.text, "html.parser")
        h1 = soup.select_one("h1")
        episodes: list[Episode] = []
        for idx, link in enumerate(soup.select(".episodes a"), 1):
            href = link.get("href") or ""
            if href:
                episodes.append(Episode(number=idx, title=link.get_text(" ", strip=True) or f"Épisode {{idx}}", url=urljoin(url, href)))
        return AnimeDetail(
            id=url,
            title=h1.get_text(" ", strip=True) if h1 else url,
            url=url,
            source=self.id,
            episodes=episodes,
        )

    async def get_episode_sources(self, url: str) -> list[dict]:
        resp = await self.ctx.http.get(url)
        return [{{"url": m.group(1), "server": "Embed"}} for m in re.finditer(r'<iframe[^>]+src=["\\']([^"\\']+)["\\']', resp.text)]
'''

_PYTHON_EXTRACTOR_TEMPLATE = '''"""Custom AnimeLab video extractor plugin: {name}."""
from __future__ import annotations

import re
from animelab.sdk import ExtractorPlugin, ExtractorResult

MANIFEST = {{
    "id": "{id}",
    "name": "{name}",
    "version": "1.0.0",
    "apiVersion": {api_version},
    "kind": "extractor",
    "format": "python",
    "lang": "all",
    "domains": {domains_json},
    "description": "Extracteur personnalisé pour {name}.",
    "author": "Community",
}}


class Plugin(ExtractorPlugin):
    async def extract(self, url: str, referer: str | None = None, preferred_quality: str | None = None) -> ExtractorResult | None:
        resp = await self.ctx.http.get(url, headers={{"Referer": referer or self.get_default_referer(url) or ""}})
        match = re.search(r'(https?://[^"\\']+\\.(?:m3u8|mp4)[^"\\']*)', resp.text)
        if not match:
            return None
        return ExtractorResult(video_url=match.group(1), server_name=self.name, headers=self.get_headers(url))
'''


def _cmd_init(
    plugin_id: str,
    fmt: str,
    kind: str,
    name: str,
    base_url: str,
    lang: str,
    out_dir: Path,
) -> int:
    if kind == "extractor" and fmt == "json":
        print("ERROR: Extractor plugins must use --format python", file=sys.stderr)
        return 1
    from urllib.parse import urlparse

    host = (urlparse(base_url).hostname or "").lower() if base_url else ""
    domains = [host] if host else []
    target = out_dir / plugin_id
    target.mkdir(parents=True, exist_ok=True)

    entry = "recipe.json" if fmt == "json" else ("extractor.py" if kind == "extractor" else "source.py")
    manifest = PluginManifest(
        id=plugin_id,
        name=name,
        version="1.0.0",
        apiVersion=SDK_API_VERSION,
        kind=kind,  # type: ignore[arg-type]
        format=fmt,  # type: ignore[arg-type]
        lang=lang,
        baseUrl=base_url,
        entry=entry,
        domains=domains,
        description=f"Custom {kind} plugin for {name}",
        author="Community",
    )
    (target / "manifest.json").write_text(
        json.dumps(manifest.model_dump(exclude={"sha256", "signature"}), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    if fmt == "json":
        recipe = {
            "id": plugin_id,
            "name": name,
            "version": "1.0.0",
            "lang": lang,
            "baseUrl": base_url,
            "searchPath": "/?s={query}",
            "searchSelector": "article.anime",
            "latestPath": "/",
            "latestSelector": "article.anime",
            "titleSelector": "h2, .title",
            "linkSelector": "a",
            "imageSelector": "img",
            "detailTitleSelector": "h1",
            "synopsisSelector": ".synopsis, .description",
            "episodeListSelector": ".episodes a",
            "episodeTitleSelector": "a",
            "episodeUrlSelector": "a",
            "supportsLatest": True,
        }
        (target / entry).write_text(json.dumps(recipe, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        tmpl = _PYTHON_EXTRACTOR_TEMPLATE if kind == "extractor" else _PYTHON_SOURCE_TEMPLATE
        code = tmpl.format(
            id=plugin_id,
            name=name,
            lang=lang,
            base_url=base_url,
            api_version=SDK_API_VERSION,
            domains_json=json.dumps(domains),
        )
        (target / entry).write_text(code, encoding="utf-8")

    print(f"Created {kind} plugin template at {target}")
    print(f"Deterministic SHA-256: {compute_directory_sha256(target)}")
    return 0


def _validate_dir(plugin_dir: Path) -> tuple[PluginManifest, str]:
    manifest_path = plugin_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing manifest.json in {plugin_dir}")
    manifest = PluginManifest.model_validate(json.loads(manifest_path.read_text(encoding="utf-8")))
    entry_path = plugin_dir / manifest.resolved_entry()
    if not entry_path.is_file():
        raise FileNotFoundError(f"Missing entrypoint {manifest.resolved_entry()} in {plugin_dir}")
    if manifest.format == "json":
        recipe_raw = json.loads(entry_path.read_text(encoding="utf-8"))
        compile_json_recipe(recipe_raw, manifest)
    else:
        ast_meta = extract_manifest_from_python_ast(entry_path.read_text(encoding="utf-8"))
        if ast_meta and ast_meta.get("id") and ast_meta["id"] != manifest.id:
            raise ValueError(f"AST MANIFEST id '{ast_meta['id']}' != manifest.json id '{manifest.id}'")
    return manifest, compute_directory_sha256(plugin_dir)


def _cmd_validate(path: Path) -> int:
    manifest, digest = _validate_dir(path)
    print(f"Valid plugin: {manifest.id} v{manifest.version} ({manifest.kind}/{manifest.format}, apiVersion={manifest.apiVersion})")
    print(f"SHA-256: {digest}")
    return 0


def _cmd_test(path: Path, query: str) -> int:
    manifest, digest = _validate_dir(path)
    with tempfile.TemporaryDirectory(prefix="animelab-source-test-") as tmp:
        mgr = NativePluginManager(plugins_dir=Path(tmp))
        dest = mgr.local_dir / manifest.id
        dest.parent.mkdir(parents=True, exist_ok=True)
        for item in path.rglob("*"):
            if item.is_file() and "__pycache__" not in item.parts:
                rel = item.relative_to(path)
                out = dest / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(item.read_bytes())
        if manifest.format == "python":
            mgr.trust_store.approve(manifest.id, digest, fmt="python", origin="local")
        mgr.reload()
        report = asyncio.run(mgr.diagnose_plugin(manifest.id, query=query))
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report.get("ok") else 1


def _cmd_pack(path: Path, out_dir: Path) -> int:
    manifest, _ = _validate_dir(path)
    out_dir.mkdir(parents=True, exist_ok=True)
    archive = out_dir / f"{manifest.id}-{manifest.version}.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in sorted(p for p in path.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"):
            zf.write(item, arcname=item.relative_to(path).as_posix())
    sha = compute_bytes_sha256(archive.read_bytes())
    print(f"Packed: {archive}")
    print(f"Archive SHA-256: {sha}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AnimeLab source & extractor developer CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create a new JSON or Python plugin scaffold")
    p_init.add_argument("id")
    p_init.add_argument("--format", choices=("json", "python"), default="json")
    p_init.add_argument("--kind", choices=("source", "extractor"), default="source")
    p_init.add_argument("--name", required=True)
    p_init.add_argument("--base-url", default="")
    p_init.add_argument("--lang", default="fr")
    p_init.add_argument("--out-dir", type=Path, default=Path("."))

    p_val = sub.add_parser("validate", help="Validate manifest & syntax")
    p_val.add_argument("path", type=Path)

    p_test = sub.add_parser("test", help="Run live search/latest/detail diagnostics")
    p_test.add_argument("path", type=Path)
    p_test.add_argument("--query", default="naruto")

    p_pack = sub.add_parser("pack", help="Package plugin directory into a .zip")
    p_pack.add_argument("path", type=Path)
    p_pack.add_argument("--out", type=Path, default=Path("dist"))

    args = parser.parse_args(argv)
    if args.command == "init":
        return _cmd_init(args.id, args.format, args.kind, args.name, args.base_url, args.lang, args.out_dir)
    if args.command == "validate":
        return _cmd_validate(args.path)
    if args.command == "test":
        return _cmd_test(args.path, args.query)
    if args.command == "pack":
        return _cmd_pack(args.path, args.out)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
