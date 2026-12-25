#!/usr/bin/env python3
"""Fetch, verify (Ed25519 + SHA-256), and merge official extensions into `animelab/sources_catalog`.

Used during GitHub Actions desktop & Android release builds (and optionally local builds)
so every release ships with the latest signed extensions from `loeuf237/animelab-sources`
without duplicating extension code inside the main repository.

Depends only on the Python standard library and `cryptography`.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys
import urllib.request
import zipfile

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG_DIR = PROJECT_ROOT / "animelab" / "sources_catalog"
DEFAULT_REPO_BASE_URL = "https://raw.githubusercontent.com/loeuf237/animelab-sources/repo"
OFFICIAL_PUBLIC_KEY_PEM = (
    "-----BEGIN PUBLIC KEY-----\n"
    "MCowBQYDK2VwAyEAxfVHkmX4qLfmiul2zzxRDByiF1XStSEE4wgpUMLh32Y=\n"
    "-----END PUBLIC KEY-----\n"
)
_MAX_ARCHIVE_BYTES = 5 * 1024 * 1024


def _load_public_key(pem_bytes: bytes):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519

    key = serialization.load_pem_public_key(pem_bytes)
    if not isinstance(key, ed25519.Ed25519PublicKey):
        raise ValueError("Expected an Ed25519 public key in PEM format")
    return key


def _verify_hex_digest(digest_hex: str, signature_b64: str, pub_key) -> bool:
    try:
        pub_key.verify(base64.b64decode(signature_b64), digest_hex.encode("ascii"))
        return True
    except Exception:
        return False


def _http_get_bytes(url: str, timeout: float = 30.0, attempts: int = 3) -> bytes:
    import time as _time

    last_exc: Exception | None = None
    for attempt in range(1, max(1, attempts) + 1):
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "AnimeLab-Release-Sync/1.0"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as exc:
            last_exc = exc
            if attempt < attempts:
                _time.sleep(attempt * 2.0)
    assert last_exc is not None
    raise last_exc


def _read_source_bytes(base_url: str, rel_or_url: str, local_dist: Path | None) -> bytes:
    if local_dist is not None:
        if rel_or_url.startswith(("http://", "https://")):
            rel = rel_or_url.split("/repo/", 1)[-1] if "/repo/" in rel_or_url else Path(rel_or_url).name
        else:
            rel = rel_or_url.lstrip("/")
        candidate = (local_dist / rel).resolve()
        if not str(candidate).startswith(str(local_dist.resolve())) or not candidate.is_file():
            raise FileNotFoundError(f"Local dist file not found: {candidate}")
        return candidate.read_bytes()
    url = rel_or_url if rel_or_url.startswith(("http://", "https://")) else f"{base_url.rstrip('/')}/{rel_or_url.lstrip('/')}"
    return _http_get_bytes(url)


def sync_extensions(
    *,
    catalog_dir: Path = DEFAULT_CATALOG_DIR,
    repo_base_url: str = DEFAULT_REPO_BASE_URL,
    public_key_pem: bytes = OFFICIAL_PUBLIC_KEY_PEM.encode("utf-8"),
    local_dist: Path | None = None,
    include_ids: set[str] | None = None,
    exclude_ids: set[str] | None = None,
    verify_only: bool = False,
) -> dict[str, object]:
    """Download, verify, and merge signed extensions into *catalog_dir*."""
    pub_key = _load_public_key(public_key_pem)

    index_bytes = _read_source_bytes(repo_base_url, "index.min.json", local_dist)
    sig_bytes = _read_source_bytes(repo_base_url, "index.min.json.sig", local_dist)

    index_sha = hashlib.sha256(index_bytes).hexdigest()
    sig_b64 = sig_bytes.decode("utf-8").strip()
    if not _verify_hex_digest(index_sha, sig_b64, pub_key):
        raise ValueError("Ed25519 signature verification failed for index.min.json.sig")

    payload = json.loads(index_bytes.decode("utf-8"))
    plugins = payload.get("plugins")
    if not isinstance(plugins, list) or not plugins:
        raise ValueError("Remote index.min.json contains no plugins")

    synced: list[dict[str, str]] = []
    for entry in plugins:
        if not isinstance(entry, dict) or not entry.get("id"):
            continue
        pid = str(entry["id"]).strip().lower()
        if include_ids and pid not in include_ids:
            continue
        if exclude_ids and pid in exclude_ids:
            continue

        kind = str(entry.get("kind") or "source").strip().lower()
        if kind not in ("source", "extractor"):
            continue
        version = str(entry.get("version") or "1.0.0").strip()
        expected_sha = str(entry.get("sha256") or "").strip().lower()
        signature = str(entry.get("signature") or "").strip()
        dl_url = str(entry.get("downloadUrl") or f"packages/{kind}s/{pid}-{version}.zip").strip()

        if not expected_sha or not signature:
            raise ValueError(f"Plugin '{pid}' is missing required sha256 or Ed25519 signature")

        archive_bytes = _read_source_bytes(repo_base_url, dl_url, local_dist)
        if len(archive_bytes) > _MAX_ARCHIVE_BYTES:
            raise ValueError(f"Plugin archive '{pid}' exceeds {_MAX_ARCHIVE_BYTES} bytes")

        actual_sha = hashlib.sha256(archive_bytes).hexdigest()
        if actual_sha != expected_sha:
            raise ValueError(f"SHA-256 mismatch for '{pid}': expected {expected_sha}, got {actual_sha}")
        if not _verify_hex_digest(actual_sha, signature, pub_key):
            raise ValueError(f"Ed25519 signature mismatch for '{pid}'")

        if not verify_only:
            sub = "sources" if kind == "source" else "extractors"
            target_dir = catalog_dir / sub / pid
            stage_dir = catalog_dir / sub / f".stage-{pid}"
            if stage_dir.exists():
                shutil.rmtree(stage_dir)
            stage_dir.mkdir(parents=True, exist_ok=True)
            try:
                with zipfile.ZipFile(io.BytesIO(archive_bytes)) as zf:
                    for info in zf.infolist():
                        if info.is_dir():
                            continue
                        rel = Path(info.filename)
                        if rel.is_absolute() or ".." in rel.parts:
                            raise ValueError(f"Unsafe path in archive '{pid}': {info.filename}")
                        dest = (stage_dir / rel).resolve()
                        if not str(dest).startswith(str(stage_dir.resolve())):
                            raise ValueError(f"Path traversal in archive '{pid}': {info.filename}")
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(zf.read(info))
                if not (stage_dir / "manifest.json").is_file():
                    raise ValueError(f"Archive '{pid}' is missing manifest.json")
                if target_dir.exists():
                    shutil.rmtree(target_dir)
                stage_dir.replace(target_dir)
            except Exception:
                shutil.rmtree(stage_dir, ignore_errors=True)
                raise

        synced.append(
            {
                "id": pid,
                "kind": kind,
                "version": version,
                "sha256": actual_sha,
            }
        )

    meta: dict[str, object] = {
        "schemaVersion": 1,
        "repository": repo_base_url,
        "generatedAt": payload.get("generatedAt", ""),
        "syncedAt": datetime.now(timezone.utc).isoformat(),
        "indexSha256": index_sha,
        "count": len(synced),
        "plugins": synced,
    }
    if not verify_only:
        catalog_dir.mkdir(parents=True, exist_ok=True)
        (catalog_dir / "bundle_meta.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        index_url = f"{repo_base_url.rstrip('/')}/index.min.json"
        repo_entries = [
            {
                "url": index_url,
                "name": "AnimeLab Official Sources",
                "publicKeyPem": public_key_pem.decode("utf-8").strip(),
            }
        ]
        (catalog_dir / "repositories.json").write_text(
            json.dumps(repo_entries, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return meta


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fetch, verify, and merge signed remote extensions into animelab/sources_catalog"
    )
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG_DIR)
    parser.add_argument("--repo-url", default=DEFAULT_REPO_BASE_URL)
    parser.add_argument("--public-key", type=Path, default=None)
    parser.add_argument("--local-dist", type=Path, default=None)
    parser.add_argument("--include", default="", help="Comma-separated plugin IDs to include")
    parser.add_argument("--exclude", default="", help="Comma-separated plugin IDs to exclude")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args(argv)

    pub_pem = args.public_key.read_bytes() if args.public_key else OFFICIAL_PUBLIC_KEY_PEM.encode("utf-8")
    include_ids = {s.strip().lower() for s in args.include.split(",") if s.strip()} or None
    exclude_ids = {s.strip().lower() for s in args.exclude.split(",") if s.strip()} or None

    meta = sync_extensions(
        catalog_dir=args.catalog,
        repo_base_url=args.repo_url,
        public_key_pem=pub_pem,
        local_dist=args.local_dist,
        include_ids=include_ids,
        exclude_ids=exclude_ids,
        verify_only=args.verify_only,
    )
    action = "Verified" if args.verify_only else "Merged"
    print(f"{action} {meta['count']} signed extension(s) from {meta['repository']} into {args.catalog}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
