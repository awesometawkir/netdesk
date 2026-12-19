#!/usr/bin/env bash
# Installs the per-user USB serial hotplug service (Linux desktop, systemd --user).
# Default mode ("ask") pops up a window letting you pick:
#   Log & Serial Menu -> NetDesk Studio   |   Console Only -> Aether Terminal
# Run with --uninstall to remove the service.
set -euo pipefail
project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
unit_dir="$HOME/.config/systemd/user"
unit="$unit_dir/netdesk-serial-hotplug.service"
config_dir="$HOME/.config/netdesk"
settings="$config_dir/serial-hotplug.json"

if [[ ${1:-} == --uninstall ]]; then
    systemctl --user disable --now netdesk-serial-hotplug.service 2>/dev/null || true
    rm -f "$unit"
    systemctl --user daemon-reload
    printf 'Serial hotplug service removed. Settings kept in %s\n' "$config_dir"
    exit 0
fi

python="$project_dir/.netdesk-venv/bin/python"
[[ -x $python ]] || { printf 'Run ./install.sh first to create %s\n' "$python" >&2; exit 1; }
id -nG | tr ' ' '\n' | grep -qx dialout || printf 'Warning: add yourself to the dialout group to open serial ports.\n' >&2

mkdir -p "$unit_dir" "$config_dir"
if [[ -f $settings && ! -f "$settings.bak" ]]; then
    cp "$settings" "$settings.bak"
fi
PYTHONPYCACHEPREFIX=/tmp/netdesk-pycache "$python" -c '
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import netdesk_serial_hotplug as h
p = h.ensure_settings_file(Path(sys.argv[2]))
data = json.loads(p.read_text())
changed = False
if "mode" not in data:
    data["mode"] = "ask"
    changed = True
if "log_dir" not in data or not data["log_dir"]:
    data["log_dir"] = str(h.default_log_dir())
    changed = True
if changed:
    p.write_text(json.dumps(data, indent=2) + "\n")
' "$project_dir" "$settings"

cat > "$unit" <<UNIT
[Unit]
Description=NetDesk: USB serial adapter hotplug prompt and consoles
PartOf=graphical-session.target
After=graphical-session.target

[Service]
Type=simple
WorkingDirectory=$project_dir
ExecStart=$python $project_dir/netdesk_serial_hotplug.py
Restart=on-failure
RestartSec=3

[Install]
WantedBy=graphical-session.target
UNIT

systemctl --user daemon-reload
systemctl --user enable --now netdesk-serial-hotplug.service
systemctl --user restart netdesk-serial-hotplug.service
printf 'Serial hotplug service running (mode=ask). Settings: %s\n' "$settings"
