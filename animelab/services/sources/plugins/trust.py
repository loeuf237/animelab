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


def _parse_ed25519_spki_pem(public_key_pem: bytes) -> bytes | None:
    try:
        pem_lines = [
            line.strip()
            for line in public_key_pem.decode("utf-8").splitlines()
            if line.strip() and not line.strip().startswith("-----")
        ]
        der = base64.b64decode("".join(pem_lines), validate=True)
        # RFC 8410 Ed25519 SubjectPublicKeyInfo has 12-byte ASN.1 header + 32-byte key.
        spki_prefix = bytes.fromhex("302a300506032b6570032100")
        if len(der) == 44 and der.startswith(spki_prefix):
            return der[12:]
        if len(der) >= 34 and der[-34:-32] == b"\x03\x21\x00"[:2]:
            return der[-32:]
    except Exception:
        pass
    return None


# Pure-Python RFC 8032 Ed25519 verification fallback for Android API < 33 without Java Ed25519 / cryptography.
_ED_Q = (1 << 255) - 19
_ED_L = (1 << 252) + 27742317777372353535851937790883648493
_ED_D = (-121665 * pow(121666, _ED_Q - 2, _ED_Q)) % _ED_Q
_ED_I = pow(2, (_ED_Q - 1) // 4, _ED_Q)


def _ed_xrecover(y: int) -> int:
    q = _ED_Q
    xx = (y * y - 1) * pow(_ED_D * y * y + 1, q - 2, q) % q
    x = pow(xx, (q + 3) // 8, q)
    if (x * x - xx) % q != 0:
        x = (x * _ED_I) % q
    if x % 2 != 0:
        x = q - x
    return x


_ED_BY = (4 * pow(5, _ED_Q - 2, _ED_Q)) % _ED_Q
_ED_BX = _ed_xrecover(_ED_BY)
_ED_B = (_ED_BX % _ED_Q, _ED_BY % _ED_Q)


def _ed_point_add(p: tuple[int, int, int, int], q_pt: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    q = _ED_Q
    x1, y1, z1, t1 = p
    x2, y2, z2, t2 = q_pt
    a = ((y1 - x1) * (y2 - x2)) % q
    b = ((y1 + x1) * (y2 + x2)) % q
    c = (2 * _ED_D * t1 * t2) % q
    d = (2 * z1 * z2) % q
    e = (b - a) % q
    f = (d - c) % q
    g = (d + c) % q
    h = (b + a) % q
    return ((e * f) % q, (g * h) % q, (f * g) % q, (e * h) % q)


def _ed_scalarmult(pt: tuple[int, int, int, int], e: int) -> tuple[int, int, int, int]:
    res = (0, 1, 1, 0)
    add = pt
    while e > 0:
        if e & 1:
            res = _ed_point_add(res, add)
        add = _ed_point_add(add, add)
        e >>= 1
    return res


def _ed_to_ext(pt: tuple[int, int]) -> tuple[int, int, int, int]:
    x, y = pt
    return (x, y, 1, (x * y) % _ED_Q)


def _ed_encode_point(pt: tuple[int, int, int, int]) -> bytes:
    q = _ED_Q
    x, y, z, _ = pt
    zi = pow(z, q - 2, q)
    xp = (x * zi) % q
    yp = (y * zi) % q
    return (yp | ((xp & 1) << 255)).to_bytes(32, "little")


def _ed_decode_point(raw: bytes) -> tuple[int, int, int, int]:
    q = _ED_Q
    y_int = int.from_bytes(raw, "little")
    sign = y_int >> 255
    y = y_int & ((1 << 255) - 1)
    if y >= q:
        raise ValueError("Invalid Ed25519 y coordinate")
    x = _ed_xrecover(y)
    if (x & 1) != sign:
        x = q - x
    if x == 0 and sign:
        raise ValueError("Invalid non-canonical Ed25519 zero")
    return _ed_to_ext((x, y))


def _verify_ed25519_pure_python(digest_hex: str, sig_bytes: bytes, public_key_pem: bytes) -> bool:
    if len(sig_bytes) != 64:
        return False
    pub_raw = _parse_ed25519_spki_pem(public_key_pem)
    if pub_raw is None:
        return False
    try:
        a_pt = _ed_decode_point(pub_raw)
        r_bytes = sig_bytes[:32]
        _ed_decode_point(r_bytes)
        s = int.from_bytes(sig_bytes[32:], "little")
        if s >= _ED_L:
            return False
        msg = digest_hex.encode("ascii")
        k = int.from_bytes(hashlib.sha512(r_bytes + pub_raw + msg).digest(), "little") % _ED_L
        lhs = _ed_scalarmult(_ed_to_ext(_ED_B), s)
        rhs = _ed_point_add(_ed_decode_point(r_bytes), _ed_scalarmult(a_pt, k))
        return _ed_encode_point(lhs) == _ed_encode_point(rhs)
    except Exception:
        return False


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
        return _verify_ed25519_pure_python(digest_hex, sig_bytes, public_key_pem)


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
