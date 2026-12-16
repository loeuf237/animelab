"""SHA-256 integrity, Ed25519 signature verification, AST manifest extraction, and explicit Python trust store."""
from __future__ import annotations

import ast
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from typing import Any


def is_python_import_allowed() -> bool:
    """Block arbitrary local Python source execution in shared multi-user deployments unless opted in."""
    explicit = os.getenv("ANIMELAB_ALLOW_CUSTOM_PYTHON_SOURCES")
    if explicit is not None:
        return explicit.strip().lower() in ("1", "true", "yes")
    return os.getenv("ANIMELAB_SHARED_WORKER", "0") != "1"


def compute_bytes_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_manifest_bytes(raw_bytes: bytes) -> bytes:
    """Strip transport-level `sha256`/`signature` fields when computing deterministic package hashes."""
    try:
        parsed = json.loads(raw_bytes.decode("utf-8"))
        if isinstance(parsed, dict):
            cleaned = {k: v for k, v in parsed.items() if k not in ("sha256", "signature")}
            return json.dumps(cleaned, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    except Exception:
        pass
    return raw_bytes


def compute_directory_sha256(directory: Path) -> str:
    """Compute a deterministic SHA-256 digest over all source files inside *directory*."""
    h = hashlib.sha256()
    if not directory.is_dir():
        return h.hexdigest()
    files = sorted(
        (
            p
            for p in directory.rglob("*")
            if p.is_file()
            and "__pycache__" not in p.parts
            and p.suffix != ".pyc"
            and not p.name.startswith(".")
        ),
        key=lambda p: p.relative_to(directory).as_posix(),
    )
    for file_path in files:
        rel = file_path.relative_to(directory).as_posix()
        h.update(rel.encode("utf-8"))
        h.update(b"\x00")
        raw = file_path.read_bytes()
        if rel == "manifest.json":
            raw = _canonical_manifest_bytes(raw)
        h.update(raw)
        h.update(b"\x00")
    return h.hexdigest()


def generate_ed25519_keypair() -> tuple[bytes, bytes]:
    """Generate a PEM-encoded `(private_key_pem, public_key_pem)` Ed25519 pair."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519

    priv = ed25519.Ed25519PrivateKey.generate()
    priv_pem = priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_pem = priv.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return priv_pem, pub_pem


def sign_digest(digest_hex: str, private_key_pem: bytes) -> str:
    """Sign a hex SHA-256 digest string with an Ed25519 private key PEM, returning base64."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519

    loaded = serialization.load_pem_private_key(private_key_pem, password=None)
    if not isinstance(loaded, ed25519.Ed25519PrivateKey):
        raise ValueError("Expected an Ed25519 private key")
    sig = loaded.sign(digest_hex.encode("ascii"))
    return base64.b64encode(sig).decode("ascii")


def _verify_ed25519_android(digest_hex: str, sig_bytes: bytes, public_key_pem: bytes) -> bool:
    try:
        from java import jclass  # type: ignore[import-not-found]

        pem_lines = [
            line.strip()
            for line in public_key_pem.decode("utf-8").splitlines()
            if line.strip() and not line.strip().startswith("-----")
        ]
        der_bytes = base64.b64decode("".join(pem_lines))
        key_spec = jclass("java.security.spec.X509EncodedKeySpec")(der_bytes)
        kf = jclass("java.security.KeyFactory").getInstance("Ed25519")
        pub_key = kf.generatePublic(key_spec)
        verifier = jclass("java.security.Signature").getInstance("Ed25519")
        verifier.initVerify(pub_key)
        verifier.update(digest_hex.encode("ascii"))
        return bool(verifier.verify(sig_bytes))
    except Exception:
        return False


def verify_ed25519_signature(digest_hex: str, signature_b64: str, public_key_pem: bytes) -> bool:
    """Verify an Ed25519 base64 signature against *digest_hex* and *public_key_pem*."""
    if not digest_hex or not signature_b64 or not public_key_pem:
        return False
    try:
        sig_bytes = base64.b64decode(signature_b64.strip(), validate=True)
    except Exception:
        return False
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519

        loaded = serialization.load_pem_public_key(public_key_pem)
        if not isinstance(loaded, ed25519.Ed25519PublicKey):
            return False
        loaded.verify(sig_bytes, digest_hex.encode("ascii"))
        return True
    except ModuleNotFoundError:
        return _verify_ed25519_android(digest_hex, sig_bytes, public_key_pem)
    except (InvalidSignature, Exception):
        return False


def extract_manifest_from_python_ast(source_code: str) -> dict[str, Any] | None:
    """Safely extract top-level `MANIFEST = { ... }` metadata without executing the Python file."""
    try:
        tree = ast.parse(source_code)
    except SyntaxError as exc:
        raise ValueError(f"Invalid Python syntax: {exc.msg} (line {exc.lineno})") from exc

    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "MANIFEST":
                    val = ast.literal_eval(node.value)
                    if isinstance(val, dict):
                        return val
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id == "MANIFEST" and node.value is not None:
                val = ast.literal_eval(node.value)
                if isinstance(val, dict):
                    return val
    return None


class TrustStore:
    """Persists SHA-256 trust approvals for locally imported or unsigned Python plugins."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._records: dict[str, dict[str, str]] = {}
        self.load()

    def load(self) -> None:
        if not self.path.is_file():
            self._records = {}
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self._records = raw if isinstance(raw, dict) else {}
        except Exception:
            self._records = {}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(self.path)

    def approve(self, plugin_id: str, sha256: str, *, fmt: str = "python", origin: str = "local") -> None:
        self._records[plugin_id] = {
            "sha256": sha256.lower(),
            "format": fmt,
            "origin": origin,
            "approvedAt": datetime.now(timezone.utc).isoformat(),
        }
        self.save()

    def revoke(self, plugin_id: str) -> None:
        if plugin_id in self._records:
            del self._records[plugin_id]
            self.save()

    def is_trusted(self, plugin_id: str, sha256: str) -> bool:
        rec = self._records.get(plugin_id)
        if not isinstance(rec, dict):
            return False
        return bool(sha256) and rec.get("sha256", "").lower() == sha256.lower()


__all__ = [
    "TrustStore",
    "compute_bytes_sha256",
    "compute_directory_sha256",
    "extract_manifest_from_python_ast",
    "generate_ed25519_keypair",
    "is_python_import_allowed",
    "sign_digest",
    "verify_ed25519_signature",
]
