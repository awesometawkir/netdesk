# Changelog

## Unreleased — NetDesk Web Studio & Serial Hotplug Popup

- **Full SSH & Serial Command Builder parity**: Serial Workspace now has the exact same `List` | `Raw` | `Catalog` command builder as SSH (custom commands, toggle/reorder/delete, raw multiline paste, fuzzy + alias autocomplete, Category → Subcategory browser, `Save Pack`, and editable live serial tab collection modal).
- **Deep Huawei VRP & Cisco IOS/NX-OS catalogs**: added `health_check`, `optical` (SFP/QSFP DOM), `static_routes`, `diagnostics`, `saved_config`, `redundancy`, plus `serial_optical`, `serial_routing_full`, `serial_health`, and a structured `VENDOR_COMMAND_CATALOG` mirrored in Aether Terminal.
- **Custom Dictionary**: shorthand aliases (`hw-opt`, `hw-health`, `hw-bgp`, `cs-opt`, `cs-ospf`, etc.) ranked first in autocomplete, manageable inside the `Ctrl+Shift+S` drawer (`Packs` | `Dictionary` | `SSH`) with 1-click `+ SSH`, `+ Serial`, and `Send`.
- **Optional shared PostgreSQL (dual schemas)**: `netdesk_db.py` uses schema `netdesk` (Aether Terminal uses schema `aether_terminal` in the same DB) via `~/.config/netops-suite/db.json` with automatic fallback to portable local JSON; device credentials never enter the DB.
- **Cross-distro installers**: `install.sh` prompts *Without Database* (default/simple) vs *With PostgreSQL* (`--without-db` / `--with-db` / `--db-url=DSN` / `--yes`).

- **Browser-based desktop UI (`netdesk_web.py` + `web/static/`)**: standalone Aether-styled app window (`netdesk-gui`, `--browser`, `--server-only`, `--tab=<name>`, `--qt` legacy fallback) with all 20 adaptive themes, 13 bundled offline coding fonts, Appearance Drawer (`Ctrl+,`), Command Packs & SSH Profiles Drawer (`Ctrl+Shift+S`), Command Palette (`Ctrl+Shift+P`), tab switcher dropdown (`Alt+Space`), Zen Mode (`Alt+f` / `F11`), and `xterm.js` WebGL multi-tab/split-pane consoles.
- **No CLI popups**: interactive SSH, local shells, serial consoles, guided serial session setup, Doctor diagnostics, hotplug settings, inventories, and credential vault controls all run inside NetDesk Web Studio.
- **Repeatable, zero-restart collections**: independent server-side `RunManager` streamed over WebSockets with 1-click *Retry Failed*, *New Run (Keep Devices)*, and *Start Fresh* transitions for both SSH and Serial runs.
- **Command Collection Builder**: visual command queue (toggle/reorder/delete/inline add with fuzzy & abbreviation autocomplete via `Tab`/`?`), raw multiline paste toggle, and reusable Command Packs persisted in `~/.config/netdesk/command-packs.json` (credentials never stored).
- **Auto hostname detection & organized post-log folders (`netdesk_naming.py`)**: extracts device hostnames from configs/outputs and prompts across 15 vendor families; creates `YYYY-MM-DD/<HH-MM-SS>_<label>/` with flat `configs/<Host>_<DateTime>.txt` and `devices/<Host>_<ip_or_port>/` subfolders while preserving backward compatibility with legacy runs and diffs.
- **Dedicated pre-built Serial Menu (`netdesk_presets.py`)**: 5 serial-specific presets (*Clean Config*, *Rack Audit*, *Hardware Inventory*, *Pre-Cutover Snapshot*, *Boot/Alarms Diagnostics*) across all 15 platforms, available in both the Serial Workspace and live serial tab toolbar (*Collect Preset ▾* with automatic `PortLease` pause/resume).
- **USB serial hotplug popup (`netdesk_serial_prompt.py` + `netdesk_serial_hotplug.py`)**: default `mode: "ask"` pops up a dialog when a USB serial cable is plugged in — Option A (*With Logging & Serial Menu*) opens/focuses **NetDesk Studio** in a new tab, Option B (*Console Only, No Log*) opens/focuses **Aether Terminal** in a new tab. Legacy WezTerm mode remains selectable.
- **Loopback security**: web backend binds strictly to `127.0.0.1:47840` with a random per-session `HttpOnly; SameSite=Strict` token; passwords remain strictly in backend RAM.

## Unreleased

- Stop now closes open SSH sessions immediately (partial logs kept); closing the app during a run stops and exits cleanly.
- A device that sends nothing for a set time (default 180 s, diagnostics at least 15 min) is closed and marked "Timed out" instead of hanging the run.
- One automatic reconnect for transient SSH channel errors such as "Unable to open channel" (never after commands started, never for unreachable hosts or bad logins).
- New session button; adding devices after a finished run asks "Start fresh" or "Keep them and add" (kept devices are unticked).
- Run tick boxes: only ticked devices are collected; successful devices are unticked after a run. Per-device "Stop selected device".
- Review screen lists every device, username and command before anything connects; plain-language status column and a result banner.
- Run history shows abandoned runs as "interrupted" instead of "running".
- Plain-language connection errors (unreachable, refused session, host key, unknown prompt) instead of long library text.
- Only one NetDesk window can run at a time; unexpected errors show a dialog and are logged to `logs/netdesk-gui-errors.log` instead of silently breaking.
- Progress updates can no longer freeze the window; a dead collection thread unlocks the UI. "Quit now" option if closing waits on connecting devices.
- Review screen warns when the same device is listed more than once; custom rows with no commands get a clear message.

- Added concurrent serial login and command collection for up to 16 ports, with per-port settings/credentials, presets and custom commands.
- Added a multi-port GUI and `netdesk serial-collect`, separate output folders, credential-filtered transcripts, partial output, cancellation, and duplicate/busy-port checks.
- Added virtual-device tests for three concurrent ports, login rejection, pagers, timeout/cancellation, disconnects and GUI progress.

- Added an **Add ranges & logins** table for multiple IP ranges or single devices, each with its own username/password, platform, preset and port.
- Added optional shared login across rows, validation before import, and automatic isolated login groups.
- Verified a 25-device, two-range simulated collection uses the intended credentials for every IP; 39 offline tests pass.

## 0.1.0 — 2026-11-16

Initial public release.

- Native Linux desktop GUI and preserved guided CLI.
- Multi-scenario collection with shared and per-device login groups.
- 15 platform families and 159 platform/scenario preset combinations.
- Parallel SSH sessions, same-endpoint serialization, partial logs, summaries and retries.
- Configuration comparison and saved-run browsing.
- Built-in serial recording and portable original serial helper workflows.
- Desktop installer, screenshots, sample plans/inventory, and offline test automation.

Presets are not physically validated on every platform. Model and software-specific limitations are documented in `docs/PRESETS.md`.
