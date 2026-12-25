"""Versioned native source & video-extractor plugin manager, trust store, and loader."""
from animelab.services.sources.plugins.manager import (
    NativePluginManager,
    native_plugin_manager,
    resolve_catalog_dir,
)
from animelab.services.sources.plugins.updater import (
    NativeExtensionUpdater,
    native_extension_updater,
)
from animelab.services.sources.plugins.trust import (
    TrustStore,
    compute_bytes_sha256,
    compute_directory_sha256,
    extract_manifest_from_python_ast,
    generate_ed25519_keypair,
    is_python_import_allowed,
    sign_digest,
    verify_ed25519_signature,
)

__all__ = [
    "NativeExtensionUpdater",
    "NativePluginManager",
    "TrustStore",
    "compute_bytes_sha256",
    "compute_directory_sha256",
    "extract_manifest_from_python_ast",
    "generate_ed25519_keypair",
    "is_python_import_allowed",
    "native_extension_updater",
    "native_plugin_manager",
    "resolve_catalog_dir",
    "sign_digest",
    "verify_ed25519_signature",
]
