# NetDesk Web Studio — Future Sessions Guide

Last updated: `2026-12-19`  
Branch: `main` (`https://github.com/awesometawkir/netdesk`)

## Quick Overview
NetDesk Web Studio is the browser-based, Aether-styled desktop UI for multi-device SSH & USB Serial log collection, live `xterm.js` consoles, history/diff inspection, and hotplug serial routing.

- **Default URL / Port**: `http://127.0.0.1:47840/`
- **Launcher**: `./netdesk-gui` (`--browser`, `--server-only`, `--tab=<ssh|serial|consoles|history|tools>`, `--qt` legacy Qt fallback)
- **Active Tests**: `PYTHONPYCACHEPREFIX=/tmp/netdesk-pycache .netdesk-venv/bin/python -m unittest discover -s tests -v`

## Key Features Added (2026-12-19)
1. **Shared Encrypted Customer / Device Bookmark Manager (`netdesk_bookmarks.py`)**:
   - Shared with **Aether Terminal** via `~/.config/netops-suite/bookmarks.json` + `.vault.key` (both mode `0600`, Fernet-encrypted `password_enc`, never plaintext in JSON/DB/API).
   - Organize devices by **Category → Subcategory** (e.g., `Customer A → Core Switches`).
   - **Per-device unique usernames & passwords**: Load an entire saved group into SSH Collections in 1 click via the **Saved Device Groups** bar at the top of `SSH Collections` (`Load Group → Queue`), OR click **`Set`** on any individual row in the SSH target table to assign a unique RAM-only login for that IP.
   - **1-click Connect** in `Live Consoles` uses an in-memory one-shot PTY password watcher (`SshConsoleSession._maybe_inject_password`) — no `sshpass`, invisible to `ps aux`.
2. **Easy Preset Chips (`SSH` & `Serial` Builders)**:
   - Prominent quick-pick chips (`Health`, `Optical`, `Routing`, `OSPF`, `BGP`, `Static`, `Diagnostics`, `Full Config`) sit directly below the Platform/Preset dropdowns in both SSH and Serial Command Builders.
   - Full `List | Raw | Catalog` parity across SSH and Serial, plus Custom Dictionary (`Ctrl+Shift+S`).
3. **App UI Text Size Controls (`A−` / `A+` + Presets)**:
   - Adjust **App Text Size** independently of console font size from the bottom status bar (`A− / 14px / A+`) or Settings Drawer (`Ctrl+,`: *Compact 12px*, *Standard 14px*, *Comfortable 16px*, *Large 18px* + slider).
   - Applied via `--ui-scale` CSS `zoom` on app views/drawers/modals only — **never** on `#termWorkspace`, keeping `xterm.js` canvas exact.
4. **Smooth Tab Switching (No Scroll Jump / No Hang)**:
   - `Live Consoles` uses non-destructive mounted `.tab-stage` containers + `capturePaneScroll()` / `restorePaneScroll()`. Switching tabs preserves exact scrollback position and never stalls WebGL.
5. **Kali-Style Live Command Suggestions (`Consoles`)**:
   - Docked `#liveSuggestBar` above the status bar suggests Dictionary aliases, local non-secret history, and Huawei/Cisco presets as you type (`Alt+→` or `Ctrl+Space` to complete; suppresses during password prompts and alternate-screen TUIs like `vim`/`htop`).
6. **Workspace Profiles**:
   - One-click switching between *Network Ops*, *Daylight Docs*, *Cyber / Kali*, or custom saved profiles inside Settings (`Ctrl+,`).
7. **USB Serial Hotplug Popup**:
   - `netdesk_serial_prompt.py` + `AskRouterController` (`mode: "ask"`): Option A (Log + Serial Menu → NetDesk tab), Option B (Console Only → Aether Terminal tab).
8. **Optional Dual-Schema PostgreSQL (`netdesk_db.py`)**:
   - Local JSON by default; optional shared PostgreSQL via `~/.config/netops-suite/db.json` with isolated schemas `netdesk`, `aether_terminal`, and `netops_suite`.

## Key Files
- `netdesk_web.py` — FastAPI + Uvicorn + WebSockets backend & token auth
- `netdesk_pty.py` — Interactive SSH/local PTYs + `pyserial` `PortLease` sessions + one-shot auto-password
- `netdesk_bookmarks.py` — Shared Fernet-encrypted bookmark vault
- `netdesk_store.py` — Command Packs, Custom Dictionary, Hotplug settings, Inventories, Plans
- `netdesk_db.py` — Optional PostgreSQL backend (`netdesk` schema)
- `netdesk_naming.py` — 15-vendor hostname extraction & date-grouped log folder naming
- `netdesk_presets.py` — Vendor presets & `VENDOR_COMMAND_CATALOG` (Huawei VRP, Cisco IOS/NX-OS)
- `web/static/{index.html,studio.css,themes.js,app.js}` — Browser studio frontend

## Restart / Health Check
```bash
# Restart NetDesk backend (safe — independent of Aether Terminal)
kill "$(cat /tmp/netdesk-web-$(id -u)/server.pid 2>/dev/null)" 2>/dev/null || true
./netdesk-gui --server-only
curl -s http://127.0.0.1:47840/api/health
```

## Security & Git Hygiene
- **Never commit**: `~/.config/netops-suite/.vault.key`, `bookmarks.json`, `inventories/*.csv`, `logs/`, `plans/*.json`, `.netdesk-venv/`, `AGENTS.md`.
- Always mock SSH/Serial devices in unit tests — never connect to live production devices during testing.
- Pass `PYTHONPYCACHEPREFIX=/tmp/netdesk-pycache` when compiling/testing (original `__pycache__` is root-owned).

## Tomorrow's Review Checklist
- [ ] Verify App UI Text Size (`14px`–`18px` presets & status bar `A−`/`A+`) looks crisp across all 5 tabs.
- [ ] Add a sample customer category with 2+ devices having **different** usernames/passwords, test `Load Group → Queue` and row `Set` login button.
- [ ] Test quick preset chips (`Health`, `Optical`, `OSPF`, `BGP`, etc.) on both SSH and Serial builders.
- [ ] Confirm switching between multiple `Live Consoles` tabs preserves scrollback position without jumping to top.
- [ ] Test live Kali-style suggestion bar with `Alt+→` / `Ctrl+Space` and `Suggest: ON/OFF` toggle.

## Update (2026-12-20)
- **Real Always-Visible Scrollbar**: Styled a crisp 14px native draggable scrollbar on `.xterm-viewport` in `Live Consoles`.
- **Movable & Pop-Out Browser Tabs**: Added drag-and-drop tab reordering on `Live Consoles` tabs (with left/right accent indicator), drag-below-bar pop-out, right-click **`Move Tab to New Window`** / **`Move Tab Left`** / **`Move Tab Right`**, Command Palette action, and zero-loss `?tab=consoles&detach=<tk>` handoff.

## Update (2026-12-20, Scale & Visual SSH Groups)
- **Native 1.4× Readable Font & Logo Scale**: Upgraded top bar (`52px`), logo (`28px`), tabs (`34px`), icon buttons (`34px`), status bar (`30px`), drawer (`440px`), default `uiFontSize: 15.5`, and default `termFontSize: 18`.
- **Visual Folder-Style SSH Groups**: Expandable group folders, `+ Group`, `+ Add IPs` (3-mode: `Single` | `IP Set` | `Bulk Pass`), folder `Load` button, and right-click context menus to Load, Connect All, Add IP Set, Rename, Delete, or Move any device to another group.

## Update (2026-12-20, Manual Command Groups Across All Device Categories)
- **Manual Command Groups (`+ Group`)**: Added inline group creation right in both **SSH** and **Serial** Command Builders — create empty or populated custom groups scoped to the **current device category** or **All Device Categories** (`platform="all"`). Groups persist locally (`~/.config/netdesk/command-packs.json`, optional PostgreSQL sync).
- **`Save to group:` Picker & Preset Extensions**: Added target group dropdown next to the command input in both builders showing Custom Groups, all Built-in Preset Groups for the active platform (across all 15 categories), and `＋ Create New Group…`. Adding from input/Catalog or clicking `+Grp` on any queued row saves directly into the chosen group (built-in preset extensions persist in `~/.config/netdesk/preset-additions.json`).
