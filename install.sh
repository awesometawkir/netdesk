#!/usr/bin/env bash
# Cross-distro Linux installer for NetDesk Web Studio & CLI.
# Options:
#   --without-db        Use portable local JSON storage (default / simple)
#   --with-db           Configure shared PostgreSQL (schemas: netdesk & aether_terminal)
#   --db-url=DSN        PostgreSQL connection URI (implies --with-db)
#   --yes               Non-interactive (defaults to --without-db unless --with-db given)
set -euo pipefail

project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
suite_cfg_dir="${XDG_CONFIG_HOME:-$HOME/.config}/netops-suite"
suite_cfg="${suite_cfg_dir}/db.json"

DB_MODE="ask"
DB_URL=""
NON_INTERACTIVE=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --with-db) DB_MODE="yes"; shift ;;
    --without-db) DB_MODE="no"; shift ;;
    --db-url=*) DB_MODE="yes"; DB_URL="${1#--db-url=}"; shift ;;
    --yes|-y) NON_INTERACTIVE=1; shift ;;
    -h|--help)
      cat <<'EOF'
Usage: ./install.sh [--without-db | --with-db] [--db-url=DSN] [--yes]

Storage choices:
  Without DB (default) : Portable local JSON files — zero database setup needed.
  With PostgreSQL DB   : Shared PostgreSQL with two isolated schemas:
                           • netdesk         (command packs, custom dictionary, run index)
                           • aether_terminal (presets, custom dictionary, preferences)
EOF
      exit 0
      ;;
    *) shift ;;
  esac
done

PY_SYS=$(command -v python3 || true)
[[ -n "$PY_SYS" ]] || { printf 'python3 is required. Install Python 3.10+ using your distro package manager.\n' >&2; exit 1; }

if command -v uv >/dev/null 2>&1; then
  [[ -x "$project_dir/.netdesk-venv/bin/python" ]] || uv venv --python "$PY_SYS" "$project_dir/.netdesk-venv"
  uv pip install --python "$project_dir/.netdesk-venv/bin/python" -r "$project_dir/requirements.txt"
else
  [[ -x "$project_dir/.netdesk-venv/bin/python" ]] || "$PY_SYS" -m venv "$project_dir/.netdesk-venv"
  "$project_dir/.netdesk-venv/bin/python" -m pip install -r "$project_dir/requirements.txt"
fi
PY_VENV="$project_dir/.netdesk-venv/bin/python"

# Ask user: With PostgreSQL or Without Database
if [[ "$DB_MODE" == "ask" ]]; then
  if [[ "$NON_INTERACTIVE" -eq 1 || ! -t 0 ]]; then
    DB_MODE="no"
  else
    printf '\nChoose storage backend for NetDesk (shared cleanly with Aether Terminal):\n'
    printf '  1) Without Database — Portable local JSON files (Simple, Recommended)\n'
    printf '  2) With PostgreSQL  — Shared DB with 2 schemas (netdesk & aether_terminal)\n'
    read -r -p 'Choice [1-2] (default 1): ' choice
    choice=${choice:-1}
    if [[ "$choice" == "2" ]]; then DB_MODE="yes"; else DB_MODE="no"; fi
  fi
fi

mkdir -p "$suite_cfg_dir"
if [[ "$DB_MODE" == "yes" ]]; then
  printf '\nConfiguring optional PostgreSQL support...\n'
  if command -v uv >/dev/null 2>&1; then
    uv pip install --python "$PY_VENV" "psycopg[binary]>=3.1" || true
  else
    "$PY_VENV" -m pip install "psycopg[binary]>=3.1" || true
  fi

  if [[ -z "$DB_URL" && "$NON_INTERACTIVE" -eq 0 && -t 0 ]]; then
    DEFAULT_DSN="postgresql://${USER}@127.0.0.1:5432/netops_suite"
    read -r -p "PostgreSQL DSN [${DEFAULT_DSN}]: " input_dsn
    DB_URL=${input_dsn:-$DEFAULT_DSN}
  fi
  DB_URL=${DB_URL:-"postgresql://${USER}@127.0.0.1:5432/netops_suite"}

  if command -v pg_isready >/dev/null 2>&1 && ! pg_isready -q 2>/dev/null; then
    printf 'Note: PostgreSQL does not appear to be accepting local connections right now.\n'
  fi

  umask 077
  "$PY_VENV" -c '
import json, sys
from pathlib import Path
Path(sys.argv[1]).write_text(json.dumps({"enabled": True, "dsn": sys.argv[2]}, indent=2) + "\n")
' "$suite_cfg" "$DB_URL"

  if PYTHONPYCACHEPREFIX=/tmp/netdesk-pycache "$PY_VENV" -c '
import sys; sys.path.insert(0, sys.argv[1])
import netdesk_db as db
ok, msg = db.ensure_schema()
print(("OK: " if ok else "FALLBACK: ") + msg)
sys.exit(0 if ok else 1)
' "$project_dir"; then
    printf 'Shared PostgreSQL schemas initialized (netdesk & aether_terminal).\n'
  else
    printf 'Saved DB config to %s.\n' "$suite_cfg"
    printf 'NetDesk will use portable local JSON automatically until PostgreSQL is reachable.\n'
    printf 'To create local DB & role on Debian/Ubuntu, run:\n'
    printf '  sudo -u postgres createuser --createdb %s || true\n' "$USER"
    printf '  createdb netops_suite || true\n'
  fi
else
  if [[ ! -f "$suite_cfg" ]]; then
    umask 077
    printf '{\n  "enabled": false,\n  "dsn": ""\n}\n' > "$suite_cfg"
  fi
  printf 'Using portable local JSON storage (no database required).\n'
fi

mkdir -p "$HOME/.local/bin"
launcher="$HOME/.local/bin/netdesk"
if [[ -e "$launcher" || -L "$launcher" ]]; then
  if [[ $(readlink -f -- "$launcher") != $(readlink -f -- "$project_dir/netdesk") ]]; then
    printf 'Another netdesk command exists at %s; leaving it untouched.\n' "$launcher" >&2
    exit 1
  fi
else
  ln -s "$project_dir/netdesk" "$launcher"
fi

"$project_dir/install-desktop.sh"
printf 'Installed! Run "netdesk-gui" for NetDesk Web Studio or "netdesk" for the CLI.\n'
