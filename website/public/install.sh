#!/usr/bin/env bash
# AnimeLab verified installer for Linux (x64) and macOS (experimental arm64/x64).
# Verifies every download against SHA256SUMS.txt published on GitHub Releases.
# Source: https://github.com/loeuf237/animelab
set -euo pipefail

REPO="loeuf237/animelab"
VERSION=""
INSTALL_DIR=""
DRY_RUN=0
UNINSTALL=0

usage() {
  cat <<'EOF'
AnimeLab Installer (SHA-256 verified)

Usage:
  curl -fsSL https://getanimelab.pages.dev/install.sh | bash
  curl -fsSL https://getanimelab.pages.dev/install.sh | bash -s -- [options]

Options:
  --dry-run          Preview resolved release, asset URL, and install path without changing anything
  --version vX.Y.Z   Install a specific release tag (default: latest stable release)
  --dir PATH         Override installation directory (default: ~/.local/share/animelab on Linux, ~/Applications on macOS)
  --uninstall        Remove AnimeLab from the installation directory and ~/.local/bin/animelab
  -h, --help         Show this help message
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY_RUN=1 ;;
    --uninstall) UNINSTALL=1 ;;
    --version)
      shift
      VERSION="${1:-}"
      [ -n "$VERSION" ] || { echo "Error: --version requires a tag (e.g. v2.0.0)" >&2; exit 1; }
      ;;
    --dir)
      shift
      INSTALL_DIR="${1:-}"
      [ -n "$INSTALL_DIR" ] || { echo "Error: --dir requires a path" >&2; exit 1; }
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
  shift
done

OS="$(uname -s)"
ARCH="$(uname -m)"

case "$OS" in
  Linux)
    if [ "$ARCH" != "x86_64" ] && [ "$ARCH" != "amd64" ]; then
      echo "Error: Linux prebuilt packages currently target x86_64 (detected: $ARCH)." >&2
      echo "Consider Docker Compose or building from source: https://getanimelab.pages.dev/docs/guides/self-hosting" >&2
      exit 1
    fi
    PLATFORM="linux-x64"
    DEFAULT_DIR="${HOME}/.local/share/animelab"
    ;;
  Darwin)
    if [ "$ARCH" = "arm64" ]; then
      PLATFORM="macos-arm64"
    elif [ "$ARCH" = "x86_64" ]; then
      PLATFORM="macos-x64"
    else
      echo "Error: Unsupported macOS architecture: $ARCH" >&2
      exit 1
    fi
    DEFAULT_DIR="${HOME}/Applications"
    ;;
  *)
    echo "Error: Unsupported OS '$OS'. Download Windows/Android packages at https://getanimelab.pages.dev/download" >&2
    exit 1
    ;;
esac

INSTALL_DIR="${INSTALL_DIR:-$DEFAULT_DIR}"
BIN_LINK="${HOME}/.local/bin/animelab"

if [ "$UNINSTALL" -eq 1 ]; then
  if [ "$DRY_RUN" -eq 1 ]; then
    echo "[dry-run] Would remove: $INSTALL_DIR (or $INSTALL_DIR/AnimeLab.app) and $BIN_LINK"
    exit 0
  fi
  if [ "$OS" = "Darwin" ]; then
    rm -rf "${INSTALL_DIR}/AnimeLab.app"
  else
    rm -rf "$INSTALL_DIR"
    rm -f "$BIN_LINK"
  fi
  echo "AnimeLab removed. Your user library (~/.animan) and downloaded videos were left untouched."
  exit 0
fi

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || { echo "Error: required command '$1' not found." >&2; exit 1; }
}

need_cmd curl

if [ -z "$VERSION" ]; then
  API_JSON="$(curl -fsSL -H "Accept: application/vnd.github+json" "https://api.github.com/repos/${REPO}/releases/latest")"
  VERSION="$(printf '%s' "$API_JSON" | grep -m1 '"tag_name"' | sed -E 's/.*"tag_name"[[:space:]]*:[[:space:]]*"([^"]+)".*/\1/')"
  [ -n "$VERSION" ] || { echo "Error: could not determine latest release tag from GitHub API." >&2; exit 1; }
fi

case "$PLATFORM" in
  linux-x64)   ASSET="AnimeLab-${VERSION}-Linux-x64.tar.gz" ;;
  macos-arm64) ASSET="AnimeLab-${VERSION}-macOS-arm64-UNTESTED.zip" ;;
  macos-x64)   ASSET="AnimeLab-${VERSION}-macOS-x64-UNTESTED.zip" ;;
esac

BASE_URL="https://github.com/${REPO}/releases/download/${VERSION}"
ASSET_URL="${BASE_URL}/${ASSET}"
SHA_URL="${BASE_URL}/SHA256SUMS.txt"

echo "AnimeLab installer"
echo "  Release : ${VERSION}"
echo "  Platform: ${PLATFORM}"
echo "  Package : ${ASSET}"
echo "  Source  : ${ASSET_URL}"
echo "  Checksums: ${SHA_URL}"
echo "  Target  : ${INSTALL_DIR}"

if [ "$OS" = "Darwin" ]; then
  echo "  Notice  : macOS builds are CI-built, unsigned, and marked UNTESTED on real Apple hardware."
fi

if [ "$DRY_RUN" -eq 1 ]; then
  echo "[dry-run] No files downloaded or modified."
  exit 0
fi

TMPDIR_WORK="$(mktemp -d)"
trap 'rm -rf "$TMPDIR_WORK"' EXIT

echo "Downloading SHA256SUMS.txt..."
curl -fsSL "$SHA_URL" -o "${TMPDIR_WORK}/SHA256SUMS.txt"

EXPECTED_SHA="$(awk -v file="$ASSET" '$2 == file || $2 == ("*" file) { print $1; exit }' "${TMPDIR_WORK}/SHA256SUMS.txt")"
if [ -z "$EXPECTED_SHA" ]; then
  echo "Error: checksum entry for '${ASSET}' not found in SHA256SUMS.txt." >&2
  exit 1
fi

echo "Downloading ${ASSET}..."
curl -fL --progress-bar "$ASSET_URL" -o "${TMPDIR_WORK}/${ASSET}"

echo "Verifying SHA-256 digest..."
if command -v sha256sum >/dev/null 2>&1; then
  ACTUAL_SHA="$(sha256sum "${TMPDIR_WORK}/${ASSET}" | awk '{print $1}')"
elif command -v shasum >/dev/null 2>&1; then
  ACTUAL_SHA="$(shasum -a 256 "${TMPDIR_WORK}/${ASSET}" | awk '{print $1}')"
else
  echo "Error: neither sha256sum nor shasum found to verify download integrity." >&2
  exit 1
fi

if [ "$ACTUAL_SHA" != "$EXPECTED_SHA" ]; then
  echo "Error: SHA-256 mismatch!" >&2
  echo "  Expected: ${EXPECTED_SHA}" >&2
  echo "  Actual  : ${ACTUAL_SHA}" >&2
  exit 1
fi
echo "SHA-256 verified: ${ACTUAL_SHA}"

if [ "$OS" = "Linux" ]; then
  need_cmd tar
  mkdir -p "${TMPDIR_WORK}/extract"
  tar -xzf "${TMPDIR_WORK}/${ASSET}" -C "${TMPDIR_WORK}/extract"

  # Support both archive-with-top-dir and flat archive layouts
  TOP_BIN="$(find "${TMPDIR_WORK}/extract" -maxdepth 2 -type f -name 'AnimeLab' | head -n 1)"
  [ -n "$TOP_BIN" ] || { echo "Error: AnimeLab binary not found inside archive." >&2; exit 1; }
  SRC_ROOT="$(dirname "$TOP_BIN")"

  rm -rf "$INSTALL_DIR"
  mkdir -p "$(dirname "$INSTALL_DIR")"
  mv "$SRC_ROOT" "$INSTALL_DIR"
  chmod +x "${INSTALL_DIR}/AnimeLab"

  mkdir -p "$(dirname "$BIN_LINK")"
  ln -sf "${INSTALL_DIR}/AnimeLab" "$BIN_LINK"

  echo "Installed AnimeLab ${VERSION} to ${INSTALL_DIR}"
  echo "Launch with: ${BIN_LINK}  (ensure ~/.local/bin is in your PATH)"
else
  need_cmd unzip
  mkdir -p "${TMPDIR_WORK}/extract" "$INSTALL_DIR"
  unzip -q "${TMPDIR_WORK}/${ASSET}" -d "${TMPDIR_WORK}/extract"
  APP_BUNDLE="$(find "${TMPDIR_WORK}/extract" -maxdepth 2 -type d -name 'AnimeLab.app' | head -n 1)"
  [ -n "$APP_BUNDLE" ] || { echo "Error: AnimeLab.app not found inside archive." >&2; exit 1; }
  rm -rf "${INSTALL_DIR}/AnimeLab.app"
  mv "$APP_BUNDLE" "${INSTALL_DIR}/AnimeLab.app"

  echo "Installed AnimeLab ${VERSION} to ${INSTALL_DIR}/AnimeLab.app"
  echo "Because macOS builds are currently unsigned, if Gatekeeper blocks launch run:"
  echo "  xattr -dr com.apple.quarantine \"${INSTALL_DIR}/AnimeLab.app\""
  echo "  open \"${INSTALL_DIR}/AnimeLab.app\""
fi
