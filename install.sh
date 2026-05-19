#!/usr/bin/env bash
# Plutora MCP — one-shot installer.
# Creates a venv, installs the package, bootstraps credentials.cfg,
# and prints the Claude Code registration snippet.

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$REPO_DIR/.venv"
PYTHON_BIN="${PYTHON:-python3}"

printf '==> Plutora MCP installer\n'
printf '    repo: %s\n' "$REPO_DIR"

# --- Python version check ---------------------------------------------------
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
    printf 'error: %s not found on PATH. Install Python 3.12+ first.\n' "$PYTHON_BIN" >&2
    exit 1
fi

PY_VERSION="$("$PYTHON_BIN" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
PY_MAJOR="${PY_VERSION%%.*}"
PY_MINOR="${PY_VERSION##*.}"
if [ "$PY_MAJOR" -lt 3 ] || { [ "$PY_MAJOR" -eq 3 ] && [ "$PY_MINOR" -lt 12 ]; }; then
    printf 'error: Python 3.12+ required, found %s\n' "$PY_VERSION" >&2
    exit 1
fi

# --- venv -------------------------------------------------------------------
if [ ! -d "$VENV_DIR" ]; then
    printf '==> creating venv at %s\n' "$VENV_DIR"
    "$PYTHON_BIN" -m venv "$VENV_DIR"
else
    printf '==> venv already exists at %s\n' "$VENV_DIR"
fi

# --- install ----------------------------------------------------------------
printf '==> installing package\n'
"$VENV_DIR/bin/pip" install --quiet --upgrade pip
"$VENV_DIR/bin/pip" install --quiet "$REPO_DIR"

# --- credentials ------------------------------------------------------------
CFG="$REPO_DIR/credentials.cfg"
CFG_EXAMPLE="$REPO_DIR/credentials.cfg.example"
if [ ! -f "$CFG" ] && [ -f "$CFG_EXAMPLE" ]; then
    cp "$CFG_EXAMPLE" "$CFG"
    printf '==> copied credentials.cfg.example -> credentials.cfg (EDIT BEFORE RUNNING)\n'
elif [ -f "$CFG" ]; then
    printf '==> credentials.cfg already exists — leaving untouched\n'
fi

# --- snippet ----------------------------------------------------------------
cat <<EOF

==> Install complete.

Next steps:
  1. Edit $CFG with your Plutora credentials
     (or set PLUTORA_* environment variables in the snippet below).
  2. Add the following to ~/.claude/settings.json (merge with any existing mcpServers):

{
  "mcpServers": {
    "plutora": {
      "command": "$VENV_DIR/bin/plutora-mcp"
    }
  }
}

  3. Restart Claude Code and run /mcp to verify.
EOF
