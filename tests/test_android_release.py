"""Regression for native libraries which align correctly but cannot load."""
import struct
import zipfile
import json
import hashlib

import pytest
from scripts.android_release import inspect_apk


def apk_fixture(tmp_path, *, mapped_end, alignment=16384, relro_size=0x1000):
    elf = bytearray(64 + 2 * 56)
    elf[:6] = b'\x7fELF\x02\x01'
    struct.pack_into('<H', elf, 18, 183)
    struct.pack_into('<Q', elf, 32, 64)
    struct.pack_into('<HH', elf, 54, 56, 2)
    for index, (kind, address, size, align) in enumerate([(1, 0, mapped_end, alignment), (0x6474E552, 0x4000, relro_size, 1)]):
        struct.pack_into('<IIQQQQQQ', elf, 64 + index * 56, kind, 0, 0, address, 0, size, size, align)
    apk = tmp_path / 'candidate.apk'
    with zipfile.ZipFile(apk, 'w') as archive:
        for marker in ['frontend/dist/index.html', 'android_runtime.py', 'animelab/services/downloads/manager.py',
                       'curl_cffi/_wrapper.py', 'pydantic_core/_pydantic_core.py']:
            archive.writestr(marker, '')
        archive.writestr('lib/arm64-v8a/libffmpegkit.so', elf)
    return apk


def test_rejects_aligned_library_with_unmapped_relro(tmp_path):
    with pytest.raises(ValueError, match='RELRO exceeds'):
        inspect_apk(apk_fixture(tmp_path, mapped_end=0x5000, relro_size=0x4000))


def test_accepts_padded_relro_mapping(tmp_path):
    assert inspect_apk(apk_fixture(tmp_path, mapped_end=0x8000))['native_16kb_alignment']


def test_accepts_valid_load_ending_mid_page(tmp_path):
    assert inspect_apk(apk_fixture(tmp_path, mapped_end=0x5000))['native_16kb_alignment']


def test_rejects_old_page_alignment(tmp_path):
    with pytest.raises(ValueError, match='not 16 KB aligned'):
        inspect_apk(apk_fixture(tmp_path, mapped_end=0x8000, alignment=4096))


def test_rejects_archive_changed_after_chaquopy_hashing(tmp_path):
    apk = apk_fixture(tmp_path, mapped_end=0x8000)
    with zipfile.ZipFile(apk, "a") as archive:
        archive.writestr("assets/chaquopy/requirements-common.imy", b"optimized")
        archive.writestr("assets/chaquopy/build.json", json.dumps({
            "assets": {"requirements-common.imy": hashlib.sha1(b"original").hexdigest()}
        }))
    with pytest.raises(ValueError, match="asset hash mismatch"):
        inspect_apk(apk)


def _arm64_elf_with_sections(section_names: list[str]) -> bytes:
    shstrtab = b"\x00" + b"".join(name.encode() + b"\x00" for name in section_names)
    entries = [("", 0, 0)]
    pos = 1
    for name in section_names:
        entries.append((name, pos, 1))
        pos += len(name) + 1
    shoff = 64 + 56
    buf = bytearray(shoff + len(entries) * 64 + len(shstrtab))
    buf[:6] = b"\x7fELF\x02\x01"
    struct.pack_into("<H", buf, 18, 183)
    struct.pack_into("<Q", buf, 32, 64)
    struct.pack_into("<Q", buf, 40, shoff)
    struct.pack_into("<HHH", buf, 54, 56, 1, 64)
    struct.pack_into("<HH", buf, 60, len(entries), 1)
    struct.pack_into("<IIQQQQQQ", buf, 64, 1, 0, 0, 0, 0, 0x1000, 0x1000, 16384)
    strtab_offset = shoff + len(entries) * 64
    buf[strtab_offset:strtab_offset + len(shstrtab)] = shstrtab
    for idx, (_name, name_off, stype) in enumerate(entries):
        off = shoff + idx * 64
        if idx == 0:
            struct.pack_into("<IIQQQQIIQQ", buf, off, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
        elif idx == 1:
            struct.pack_into("<IIQQQQIIQQ", buf, off, name_off, 3, 0, 0, strtab_offset, len(shstrtab), 0, 0, 1, 0)
        else:
            struct.pack_into("<IIQQQQIIQQ", buf, off, name_off, stype, 0, 0, 0, 16, 0, 0, 1, 0)
    return bytes(buf)


def test_rejects_unstripped_top_level_native_library_when_optimized(tmp_path):
    apk = tmp_path / "optimized-check.apk"
    dex = b"".join(
        f"Lcom/animan/app/{bridge};".encode()
        for bridge in ("MediaBridge", "CryptoBridge", "NativeHooks", "VerificationBridge", "StorageAccess")
    )
    req_data = b"ok"
    req_sha1 = hashlib.sha1(req_data).hexdigest()

    def build(extra_elf: bytes) -> None:
        with zipfile.ZipFile(apk, "w") as archive:
            for marker in [
                "frontend/dist/index.html",
                "android_runtime.py",
                "animelab/services/downloads/manager.py",
                "curl_cffi/_wrapper.py",
                "pydantic_core/_pydantic_core.py",
            ]:
                archive.writestr(marker, "")
            archive.writestr("classes.dex", dex)
            archive.writestr("assets/chaquopy/requirements-common.imy", req_data)
            archive.writestr("assets/chaquopy/build.json", json.dumps({"assets": {"requirements-common.imy": req_sha1}}))
            archive.writestr("lib/arm64-v8a/libffmpegkit.so", _arm64_elf_with_sections([".shstrtab", ".text"]))
            archive.writestr("lib/arm64-v8a/libquickjs.so", extra_elf)

    build(_arm64_elf_with_sections([".shstrtab", ".text", ".debug_info"]))
    with pytest.raises(ValueError, match="Unstripped native library: lib/arm64-v8a/libquickjs.so"):
        inspect_apk(apk, require_optimized=True)

    build(_arm64_elf_with_sections([".shstrtab", ".text"]))
    assert inspect_apk(apk, require_optimized=True)["a11_optimized_packaging_checked"] is True


def test_standard_flavor_rejects_extension_runtime_and_install_permissions(tmp_path):
    apk = tmp_path / "standard-check.apk"
    base_dex = b"".join(
        f"Lcom/animan/app/{bridge};".encode()
        for bridge in ("MediaBridge", "CryptoBridge", "NativeHooks", "VerificationBridge", "StorageAccess")
    )
    req_data = b"ok"
    req_sha1 = hashlib.sha1(req_data).hexdigest()

    def build(*, extra_dex=b"", manifest_bytes=b"android.permission.INTERNET", include_quickjs=False):
        with zipfile.ZipFile(apk, "w") as archive:
            for marker in [
                "frontend/dist/index.html",
                "android_runtime.py",
                "animelab/services/downloads/manager.py",
                "curl_cffi/_wrapper.py",
                "pydantic_core/_pydantic_core.py",
            ]:
                archive.writestr(marker, "")
            archive.writestr("AndroidManifest.xml", manifest_bytes)
            archive.writestr("classes.dex", base_dex + extra_dex)
            archive.writestr("assets/chaquopy/requirements-common.imy", req_data)
            archive.writestr("assets/chaquopy/build.json", json.dumps({"assets": {"requirements-common.imy": req_sha1}}))
            archive.writestr("lib/arm64-v8a/libffmpegkit.so", _arm64_elf_with_sections([".shstrtab", ".text"]))
            if include_quickjs:
                archive.writestr("lib/arm64-v8a/libquickjs.so", _arm64_elf_with_sections([".shstrtab", ".text"]))

    build()
    report = inspect_apk(apk, require_optimized=True, flavor="standard")
    assert report["distribution_flavor"] == "standard"

    build(include_quickjs=True)
    with pytest.raises(ValueError, match="libquickjs.so"):
        inspect_apk(apk, require_optimized=True, flavor="standard")

    build(extra_dex=b"Lcom/animan/app/ExtensionPackages;")
    with pytest.raises(ValueError, match="ExtensionPackages"):
        inspect_apk(apk, require_optimized=True, flavor="standard")

    build(manifest_bytes="android.permission.REQUEST_INSTALL_PACKAGES".encode("utf-16le"))
    with pytest.raises(ValueError, match="REQUEST_INSTALL_PACKAGES"):
        inspect_apk(apk, require_optimized=True, flavor="standard")

    build(manifest_bytes=b"android.permission.QUERY_ALL_PACKAGES")
    with pytest.raises(ValueError, match="QUERY_ALL_PACKAGES"):
        inspect_apk(apk, require_optimized=True, flavor="standard")
