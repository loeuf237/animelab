#!/usr/bin/env python3
"""Static repository publisher (`keygen`, `build`) for standalone `animelab-sources` repos.

Generates distributable `.zip` plugin archives, computes SHA-256 digests,
optionally signs digests with an Ed25519 private key, and writes `index.json`.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from animelab.sdk.models import PluginManifest, SDK_API_VERSION  # noqa: E402
from animelab.services.sources.plugins.trust import (  # noqa: E402
    compute_bytes_sha256,
    generate_ed25519_keypair,
    sign_digest,
)


def _cmd_keygen(out_dir: Path) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    priv_pem, pub_pem = generate_ed25519_keypair()
    priv_path = out_dir / "private_key.pem"
    pub_path = out_dir / "public_key.pem"
    priv_path.write_bytes(priv_pem)
    pub_path.write_bytes(pub_pem)
    try:
        priv_path.chmod(0o600)
    except OSError:
        pass
    print(f"Generated Ed25519 keypair in {out_dir}:")
    print(f"  - Private (keep secret in CI!): {priv_path}")
    print(f"  - Public (share in repo/config): {pub_path}")
    return 0


def _zip_plugin_dir(plugin_dir: Path, dest_zip: Path, manifest: PluginManifest) -> bytes:
    dest_zip.parent.mkdir(parents=True, exist_ok=True)
    files = sorted(
        (
            p
            for p in plugin_dir.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc" and not p.name.startswith(".")
        ),
        key=lambda p: p.relative_to(plugin_dir).as_posix(),
    )
    with zipfile.ZipFile(dest_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fpath in files:
            rel = fpath.relative_to(plugin_dir).as_posix()
            # Re-write manifest deterministically without signature/sha256 transport fields
            if rel == "manifest.json":
                clean = json.dumps(
                    manifest.model_dump(exclude={"sha256", "signature"}),
                    indent=2,
                    ensure_ascii=False,
                ) + "\n"
                zf.writestr(rel, clean.encode("utf-8"))
            else:
                zf.write(fpath, arcname=rel)
    return dest_zip.read_bytes()


def _cmd_build(catalog_dir: Path, out_dir: Path, base_url: str, sign_key_path: Path | None) -> int:
    if not catalog_dir.is_dir():
        print(f"ERROR: Catalog directory not found: {catalog_dir}", file=sys.stderr)
        return 1

    priv_pem: bytes | None = None
    pub_pem_str = ""
    if sign_key_path is not None:
        priv_pem = sign_key_path.read_bytes()
        from cryptography.hazmat.primitives import serialization

        priv_obj = serialization.load_pem_private_key(priv_pem, password=None)
        pub_pem_str = priv_obj.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("utf-8")

    out_dir.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, object]] = []
    clean_base = base_url.rstrip("/")

    for sub, expected_kind in (("sources", "source"), ("extractors", "extractor")):
        section = catalog_dir / sub
        if not section.is_dir():
            continue
        for manifest_path in sorted(section.glob("*/manifest.json")):
            plugin_dir = manifest_path.parent
            raw = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest = PluginManifest.model_validate(raw)
            if manifest.kind != expected_kind:
                raise ValueError(f"{manifest_path}: expected kind={expected_kind}, got {manifest.kind}")

            rel_pkg = f"packages/{sub}/{manifest.id}-{manifest.version}.zip"
            pkg_bytes = _zip_plugin_dir(plugin_dir, out_dir / rel_pkg, manifest)
            digest = compute_bytes_sha256(pkg_bytes)
            signature = sign_digest(digest, priv_pem) if priv_pem is not None else ""
            dl_url = f"{clean_base}/{rel_pkg}" if clean_base else rel_pkg

            entries.append(
                {
                    "id": manifest.id,
                    "name": manifest.name,
                    "version": manifest.version,
                    "apiVersion": manifest.apiVersion,
                    "kind": manifest.kind,
                    "format": manifest.format,
                    "lang": manifest.lang,
                    "baseUrl": manifest.baseUrl,
                    "domains": list(manifest.domains),
                    "description": manifest.description,
                    "author": manifest.author,
                    "sha256": digest,
                    "signature": signature,
                    "downloadUrl": dl_url,
                }
            )

    index_payload: dict[str, object] = {
        "schemaVersion": 1,
        "sdkApiVersion": SDK_API_VERSION,
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "plugins": entries,
    }
    if pub_pem_str:
        index_payload["publicKeyPem"] = pub_pem_str
        (out_dir / "public_key.pem").write_text(pub_pem_str, encoding="utf-8")

    index_path = out_dir / "index.json"
    index_path.write_text(json.dumps(index_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    min_text = json.dumps(index_payload, separators=(",", ":"), ensure_ascii=False)
    (out_dir / "index.min.json").write_text(min_text, encoding="utf-8")
    if priv_pem is not None:
        min_sha = compute_bytes_sha256(min_text.encode("utf-8"))
        (out_dir / "index.min.json.sig").write_text(
            sign_digest(min_sha, priv_pem) + "\n", encoding="utf-8"
        )
    print(f"Built {len(entries)} plugin package(s) -> {index_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build static AnimeLab sources repository")
    sub = parser.add_subparsers(dest="command", required=True)

    p_kg = sub.add_parser("keygen", help="Generate Ed25519 signing keypair")
    p_kg.add_argument("--out-dir", type=Path, required=True)

    p_build = sub.add_parser("build", help="Package sources/extractors and generate index.json")
    p_build.add_argument("--catalog", type=Path, default=ROOT / "animelab" / "sources_catalog")
    p_build.add_argument("--out", type=Path, required=True)
    p_build.add_argument("--base-url", default="")
    p_build.add_argument("--sign-key", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.command == "keygen":
        return _cmd_keygen(args.out_dir)
    if args.command == "build":
        return _cmd_build(args.catalog, args.out, args.base_url, args.sign_key)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
