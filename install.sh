#!/usr/bin/env sh
set -eu

CLI_MODE=0
NO_WIZARD=0
REF=""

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
    -h|--help)
      cat <<'EOF'
Usage: ./install.sh [OPTIONS]
  --cli         Use terminal setup wizard instead of the desktop GUI window
  --no-wizard   Install sitaka-research only without launching the Setup Wizard
  --ref <ref>   Optional git tag or 40-char commit SHA (defaults to main archive)
  -h, --help    Show this help message
EOF
      exit 0
      ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

ARCHIVE_URL="https://github.com/triwifarma-commits/sitaka-academic-research-suite/archive/refs/heads/main.zip"
if [ -n "$REF" ]; then
  case "$REF" in
    *..*) echo "Invalid --ref value: $REF" >&2; exit 1 ;;
  esac
  if ! printf '%s' "$REF" | grep -Eq '^[A-Za-z0-9._/-]+$'; then
    echo "Invalid --ref value: $REF" >&2
    exit 1
  fi
  if printf '%s' "$REF" | grep -Eq '^[0-9a-fA-F]{40}$'; then
    ARCHIVE_URL="https://github.com/triwifarma-commits/sitaka-academic-research-suite/archive/${REF}.zip"
  else
    ARCHIVE_URL="https://github.com/triwifarma-commits/sitaka-academic-research-suite/archive/refs/tags/${REF}.zip"
  fi
fi

export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "[1/3] Installing Astral uv..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
fi

echo "[2/3] Installing Sitaka Academic Research Suite..."
if [ -z "$REF" ] && [ -f "./pyproject.toml" ] && [ -f "./SKILL.md" ]; then
  uv tool install --force --python ">=3.10" --editable "."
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
