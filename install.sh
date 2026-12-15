#!/usr/bin/env sh
set -eu

CLI_MODE=0
NO_WIZARD=0
DEFAULT_REF="v1.1.0"
REF=""
SHA256=""

while [ $# -gt 0 ]; do
  case "$1" in
    --cli) CLI_MODE=1; shift ;;
    --no-wizard) NO_WIZARD=1; shift ;;
    --ref)
      if [ $# -lt 2 ]; then
        echo "Option --ref requires a value" >&2
        exit 1
      fi
      REF="$2"
      shift 2
      ;;
    --ref=*)
      REF="${1#--ref=}"
      shift
      ;;
    --sha256)
      if [ $# -lt 2 ]; then
        echo "Option --sha256 requires a value" >&2
        exit 1
      fi
      SHA256="$2"
      shift 2
      ;;
    --sha256=*)
      SHA256="${1#--sha256=}"
      shift
      ;;
    -h|--help)
      cat <<EOF
Usage: ./install.sh [OPTIONS]
  --cli            Use terminal setup wizard instead of the desktop GUI window
  --no-wizard      Install sitaka-research only without launching the Setup Wizard
  --ref <ref>      Git release tag (v*), 40-char commit SHA, or branch name (default: ${DEFAULT_REF})
  --sha256 <hex>   Optional 64-char SHA-256 checksum to verify the downloaded archive
  -h, --help       Show this help message
EOF
      exit 0
      ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

if [ -n "$REF" ]; then
  case "$REF" in
    *..*|/*|*/) echo "Invalid --ref value: $REF" >&2; exit 1 ;;
  esac
  if ! printf '%s' "$REF" | grep -Eq '^[A-Za-z0-9._/-]+$'; then
    echo "Invalid --ref value: $REF" >&2
    exit 1
  fi
fi

EXPECTED_SHA256=""
if [ -n "$SHA256" ]; then
  if ! printf '%s' "$SHA256" | grep -Eq '^[0-9a-fA-F]{64}$'; then
    echo "Invalid --sha256 value (expected 64 hex characters): $SHA256" >&2
    exit 1
  fi
  EXPECTED_SHA256=$(printf '%s' "$SHA256" | tr '[:upper:]' '[:lower:]')
fi

EFFECTIVE_REF="${REF:-$DEFAULT_REF}"
if printf '%s' "$EFFECTIVE_REF" | grep -Eq '^[0-9a-fA-F]{40}$'; then
  ARCHIVE_URL="https://github.com/triwifarma-commits/sitaka-academic-research-suite/archive/${EFFECTIVE_REF}.zip"
else
  case "$EFFECTIVE_REF" in
    v*) ARCHIVE_URL="https://github.com/triwifarma-commits/sitaka-academic-research-suite/archive/refs/tags/${EFFECTIVE_REF}.zip" ;;
    *)  ARCHIVE_URL="https://github.com/triwifarma-commits/sitaka-academic-research-suite/archive/refs/heads/${EFFECTIVE_REF}.zip" ;;
  esac
fi

export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "[1/3] Installing Astral uv..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
fi

echo "[2/3] Installing Sitaka Academic Research Suite..."
if [ -z "$REF" ] && [ -z "$EXPECTED_SHA256" ] && [ -f "./pyproject.toml" ] && [ -f "./SKILL.md" ]; then
  uv tool install --force --python ">=3.10" --editable "."
elif [ -n "$EXPECTED_SHA256" ]; then
  TMP_DIR=$(mktemp -d)
  TMP_ARCHIVE="$TMP_DIR/sitaka.zip"
  trap 'rm -rf "$TMP_DIR"' EXIT INT TERM
  curl -LsSf "$ARCHIVE_URL" -o "$TMP_ARCHIVE"
  if command -v sha256sum >/dev/null 2>&1; then
    ACTUAL_SHA256=$(sha256sum "$TMP_ARCHIVE" | awk '{print $1}' | tr '[:upper:]' '[:lower:]')
  elif command -v shasum >/dev/null 2>&1; then
    ACTUAL_SHA256=$(shasum -a 256 "$TMP_ARCHIVE" | awk '{print $1}' | tr '[:upper:]' '[:lower:]')
  else
    echo "Neither sha256sum nor shasum is available to verify --sha256" >&2
    rm -rf "$TMP_DIR"
    exit 1
  fi
  if [ "$ACTUAL_SHA256" != "$EXPECTED_SHA256" ]; then
    echo "SHA-256 checksum mismatch for $ARCHIVE_URL (expected $EXPECTED_SHA256, got $ACTUAL_SHA256)" >&2
    rm -rf "$TMP_DIR"
    exit 1
  fi
  uv tool install --force --python ">=3.10" "$TMP_ARCHIVE"
  rm -rf "$TMP_DIR"
  trap - EXIT INT TERM
else
  uv tool install --force --python ">=3.10" "$ARCHIVE_URL"
fi

if [ "$NO_WIZARD" -eq 0 ]; then
  echo "[3/3] Opening Sitaka Setup Wizard..."
  if [ "$CLI_MODE" -eq 1 ]; then
    exec sitaka-research setup --cli
  fi
  exec sitaka-research setup
fi

echo "Installed! Run 'sitaka-research setup' anytime to configure Sitaka."
