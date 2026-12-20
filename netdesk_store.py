"""Local non-secret storage for NetDesk Web Studio: command packs, custom dictionary,
hotplug settings, inventories, plans. Optional PostgreSQL sync via netdesk_db (schema: netdesk).
"""
from __future__ import annotations

import csv
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any

import netdesk as n
import netdesk_batch as batch
import netdesk_db as db
from netdesk_naming import slug_label

CONFIG_DIR = Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config')) / 'netdesk'
PACKS_PATH = CONFIG_DIR / 'command-packs.json'
DICT_PATH = CONFIG_DIR / 'dictionary.json'
PRESET_ADDITIONS_PATH = CONFIG_DIR / 'preset-additions.json'
HOTPLUG_SETTINGS_PATH = CONFIG_DIR / 'serial-hotplug.json'

DEFAULT_HOTPLUG_SETTINGS: dict[str, Any] = {
    'mode': 'ask',  # 'ask' | 'netdesk' | 'aether' | 'wezterm'
    'default_baud': 9600,
    'baud_by_port': {},
    'notify': True,
    'log': True,
    'log_dir': '',
}

VALID_HOTPLUG_MODES = ('ask', 'netdesk', 'aether', 'wezterm')

BUILTIN_PACKS: list[dict[str, Any]] = [
    {
        'id': 'builtin-huawei-dc-audit',
        'name': 'Huawei Health & Environment Check',
        'platform': 'huawei',
        'category': 'System & Health',
        'subcategory': 'Health Checks',
        'scope': 'both',
        'builtin': True,
        'description': 'Version, device slots, CPU, memory, temp, fan, power & active alarms',
        'commands': [
            'display version', 'display device', 'display cpu-usage', 'display memory-usage',
            'display temperature', 'display fan', 'display power', 'display alarm active',
        ],
    },
    {
        'id': 'builtin-huawei-optical',
        'name': 'Huawei Optical Transceivers (DOM)',
        'platform': 'huawei',
        'category': 'Interfaces & Optical',
        'subcategory': 'Optical Transceivers',
        'scope': 'both',
        'builtin': True,
        'description': 'SFP/QSFP optical power levels, Rx/Tx dBm, diagnosis & interface status',
        'commands': [
            'display transceiver', 'display transceiver verbose',
            'display transceiver diagnosis interface', 'display optical-module brief',
            'display interface brief',
        ],
    },
    {
        'id': 'builtin-huawei-routing-full',
        'name': 'Huawei Routing (Static, OSPF & BGP)',
        'platform': 'huawei',
        'category': 'Routing',
        'subcategory': 'Full Routing',
        'scope': 'both',
        'builtin': True,
        'description': 'IPv4 table, static routes, VPN-instance, OSPF & BGP peers/tables',
        'commands': [
            'display ip routing-table', 'display ip routing-table protocol static',
            'display ip routing-table statistics', 'display ip vpn-instance',
            'display ospf peer', 'display ospf interface',
            'display bgp peer', 'display bgp routing-table',
        ],
    },
    {
        'id': 'builtin-huawei-pre-cutover',
        'name': 'Huawei Pre-Cutover Snapshot',
        'platform': 'huawei',
        'category': 'Configuration',
        'subcategory': 'Cutover',
        'scope': 'both',
        'builtin': True,
        'description': 'Full config, routing, ARP, MAC, STP, BGP, OSPF & alarms before maintenance',
        'commands': [
            'display current-configuration', 'display saved-configuration',
            'display ip routing-table', 'display arp', 'display mac-address',
            'display stp brief', 'display bgp peer', 'display ospf peer', 'display alarm active',
        ],
    },
    {
        'id': 'builtin-huawei-usg-fw',
        'name': 'Huawei USG Firewall Check',
        'platform': 'huawei',
        'category': 'Security & VPN',
        'subcategory': 'Firewall & HA',
        'scope': 'both',
        'builtin': True,
        'description': 'Config, HRP HA state, interfaces, sessions, routing & logbuffer',
        'commands': [
            'display current-configuration', 'display hrp state verbose',
            'display firewall session table statistics', 'display interface brief',
            'display ip routing-table', 'display logbuffer',
        ],
    },
    {
        'id': 'builtin-cisco-health',
        'name': 'Cisco IOS Health & Environment',
        'platform': 'cisco_ios',
        'category': 'System & Health',
        'subcategory': 'Health Checks',
        'scope': 'both',
        'builtin': True,
        'description': 'Version, inventory, CPU, memory, environment & alarms',
        'commands': [
            'show version', 'show inventory', 'show processes cpu sorted',
            'show memory statistics', 'show env all', 'show facility-alarm status',
        ],
    },
    {
        'id': 'builtin-cisco-optical',
        'name': 'Cisco Optical Transceivers (DOM)',
        'platform': 'cisco_ios',
        'category': 'Interfaces & Optical',
        'subcategory': 'Optical Transceivers',
        'scope': 'both',
        'builtin': True,
        'description': 'SFP/QSFP optical Tx/Rx DOM levels, properties & port status',
        'commands': [
            'show interfaces transceiver', 'show interfaces transceiver detail',
            'show interfaces transceiver properties', 'show interface status', 'show inventory',
        ],
    },
    {
        'id': 'builtin-cisco-routing-full',
        'name': 'Cisco Routing (Static, OSPF & BGP)',
        'platform': 'cisco_ios',
        'category': 'Routing',
        'subcategory': 'Full Routing',
        'scope': 'both',
        'builtin': True,
        'description': 'Routing table, static routes, VRFs, OSPF & BGP summary/neighbors',
        'commands': [
            'show ip route', 'show ip route static', 'show ip route summary', 'show ip vrf',
            'show ip ospf neighbor', 'show ip ospf interface brief',
            'show ip bgp summary', 'show ip bgp neighbors',
        ],
    },
    {
        'id': 'builtin-cisco-nxos-audit',
        'name': 'Cisco NX-OS Core Audit',
        'platform': 'cisco_nxos',
        'category': 'System & Health',
        'subcategory': 'Data Center',
        'scope': 'both',
        'builtin': True,
        'description': 'Version, module, resources, vPC, optics, routing & BGP summary',
        'commands': [
            'show version', 'show module', 'show system resources', 'show vpc',
            'show interface transceiver', 'show ip route summary', 'show bgp ipv4 unicast summary',
        ],
    },
    {
        'id': 'builtin-forti-audit',
        'name': 'FortiGate Quick Audit',
        'platform': 'fortinet',
        'category': 'Security & VPN',
        'subcategory': 'Firewall',
        'scope': 'both',
        'builtin': True,
        'description': 'System status, performance, interfaces, routing & IPsec summary',
        'commands': [
            'get system status', 'get system performance status',
            'get system interface physical', 'get router info routing-table all',
            'get vpn ipsec tunnel summary',
        ],
    },
]

BUILTIN_DICTIONARY: list[dict[str, Any]] = [
    {'id': 'bdict-hw-cfg', 'alias': 'hw-cfg', 'command': 'display current-configuration', 'platform': 'huawei', 'category': 'Configuration', 'subcategory': 'Full & Saved Config', 'description': 'Huawei running config', 'builtin': True},
    {'id': 'bdict-hw-opt', 'alias': 'hw-opt', 'command': 'display transceiver verbose', 'platform': 'huawei', 'category': 'Interfaces & Optical', 'subcategory': 'Optical Transceivers', 'description': 'Huawei SFP/QSFP DOM Rx/Tx dBm', 'builtin': True},
    {'id': 'bdict-hw-optdiag', 'alias': 'hw-optdiag', 'command': 'display transceiver diagnosis interface', 'platform': 'huawei', 'category': 'Interfaces & Optical', 'subcategory': 'Optical Transceivers', 'description': 'Huawei optical alarm thresholds', 'builtin': True},
    {'id': 'bdict-hw-health', 'alias': 'hw-health', 'command': 'display health', 'platform': 'huawei', 'category': 'System & Health', 'subcategory': 'CPU, Memory & Power', 'description': 'Huawei unified device health', 'builtin': True},
    {'id': 'bdict-hw-diag', 'alias': 'hw-diag', 'command': 'display diagnostic-information', 'platform': 'huawei', 'category': 'System & Health', 'subcategory': 'Diagnostics', 'description': 'Huawei full support bundle', 'builtin': True},
    {'id': 'bdict-hw-static', 'alias': 'hw-static', 'command': 'display ip routing-table protocol static', 'platform': 'huawei', 'category': 'Routing', 'subcategory': 'Static Routes', 'description': 'Huawei static routes only', 'builtin': True},
    {'id': 'bdict-hw-ospf', 'alias': 'hw-ospf', 'command': 'display ospf peer', 'platform': 'huawei', 'category': 'Routing', 'subcategory': 'OSPF', 'description': 'Huawei OSPF neighbor table', 'builtin': True},
    {'id': 'bdict-hw-bgp', 'alias': 'hw-bgp', 'command': 'display bgp peer', 'platform': 'huawei', 'category': 'Routing', 'subcategory': 'BGP', 'description': 'Huawei BGP peer summary', 'builtin': True},
    {'id': 'bdict-hw-hrp', 'alias': 'hw-hrp', 'command': 'display hrp state verbose', 'platform': 'huawei', 'category': 'Routing', 'subcategory': 'Redundancy & HA', 'description': 'Huawei USG HRP HA state', 'builtin': True},
    {'id': 'bdict-cs-cfg', 'alias': 'cs-cfg', 'command': 'show running-config', 'platform': 'cisco_ios', 'category': 'Configuration', 'subcategory': 'Full & Saved Config', 'description': 'Cisco running config', 'builtin': True},
    {'id': 'bdict-cs-opt', 'alias': 'cs-opt', 'command': 'show interfaces transceiver detail', 'platform': 'cisco_ios', 'category': 'Interfaces & Optical', 'subcategory': 'Optical Transceivers', 'description': 'Cisco SFP/QSFP DOM detail', 'builtin': True},
    {'id': 'bdict-cs-health', 'alias': 'cs-health', 'command': 'show env all', 'platform': 'cisco_ios', 'category': 'System & Health', 'subcategory': 'CPU, Memory & Power', 'description': 'Cisco temp, fan & PSU health', 'builtin': True},
    {'id': 'bdict-cs-static', 'alias': 'cs-static', 'command': 'show ip route static', 'platform': 'cisco_ios', 'category': 'Routing', 'subcategory': 'Static Routes', 'description': 'Cisco static routes only', 'builtin': True},
    {'id': 'bdict-cs-ospf', 'alias': 'cs-ospf', 'command': 'show ip ospf neighbor', 'platform': 'cisco_ios', 'category': 'Routing', 'subcategory': 'OSPF', 'description': 'Cisco OSPF neighbors', 'builtin': True},
    {'id': 'bdict-cs-bgp', 'alias': 'cs-bgp', 'command': 'show ip bgp summary', 'platform': 'cisco_ios', 'category': 'Routing', 'subcategory': 'BGP', 'description': 'Cisco BGP summary', 'builtin': True},
    {'id': 'bdict-cs-diag', 'alias': 'cs-diag', 'command': 'show tech-support', 'platform': 'cisco_ios', 'category': 'System & Health', 'subcategory': 'Diagnostics', 'description': 'Cisco full TAC bundle', 'builtin': True},
]


def _atomic_write_json(path: Path, value: Any, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f'.{path.name}.{uuid.uuid4().hex}.tmp')
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(value, stream, indent=2)
            stream.write('\n')
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _clean_commands(commands: Any, allow_empty: bool = False) -> list[str]:
    if commands is None and allow_empty:
        return []
    if isinstance(commands, str):
        items = [ln.strip() for ln in commands.splitlines() if ln.strip() and not ln.lstrip().startswith('#')]
    elif isinstance(commands, list):
        items = [str(c).strip() for c in commands if str(c).strip() and not str(c).lstrip().startswith('#')]
    else:
        raise ValueError('Commands must be a list or multiline text.')
    if not items:
        if allow_empty:
            return []
        raise ValueError('Enter at least one command.')
    if any('\n' in c or '\r' in c or '\x00' in c for c in items):
        raise ValueError('Commands must be single-line strings.')
    return items[:200]


def _clean_single_command(command: Any) -> str:
    clean = str(command or '').strip()
    if not clean:
        raise ValueError('Enter a command to add.')
    if '\n' in clean or '\r' in clean or '\x00' in clean:
        raise ValueError('Commands must be single-line strings.')
    if len(clean) > 300:
        raise ValueError('Command is too long (max 300 characters).')
    return clean


# Command Packs (local JSON + optional PostgreSQL `netdesk.command_packs`) ---

def _load_custom_packs(path: Path = PACKS_PATH) -> list[dict[str, Any]]:
    if path == PACKS_PATH:
        db_rows = db.list_packs_db()
        if db_rows is not None:
            return db_rows
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(data, dict):
            data = data.get('packs', [])
        return [
            {**p, 'subcategory': p.get('subcategory') or 'General'}
            for p in data
            if isinstance(p, dict) and p.get('id') and p.get('name') and isinstance(p.get('commands'), list)
        ]
    except (OSError, ValueError):
        return []


def list_packs(path: Path = PACKS_PATH) -> list[dict[str, Any]]:
    custom = _load_custom_packs(path)
    return [dict(p) for p in BUILTIN_PACKS] + [dict(p, builtin=False) for p in custom]


def save_pack(payload: dict[str, Any], path: Path = PACKS_PATH) -> dict[str, Any]:
    name = str(payload.get('name') or '').strip()
    if not name or len(name) > 80:
        raise ValueError('Give the command pack a name (1–80 characters).')
    platform = str(payload.get('platform') or 'huawei').strip()
    if platform != 'all' and platform not in n.PRESETS:
        raise ValueError(f'Unsupported platform: {platform}')
    category = str(payload.get('category') or 'Custom').strip()[:40] or 'Custom'
    subcategory = str(payload.get('subcategory') or 'General').strip()[:40] or 'General'
    scope = str(payload.get('scope') or 'both').strip()
    if scope not in ('ssh', 'serial', 'both'):
        scope = 'both'
    description = str(payload.get('description') or '').strip()[:200]
    commands = _clean_commands(payload.get('commands'), allow_empty=bool(payload.get('allow_empty', False)))

    pack_id = str(payload.get('id') or '').strip()
    if pack_id.startswith('builtin-'):
        pack_id = ''
    if not pack_id or not re.fullmatch(r'[A-Za-z0-9_-]{3,64}', pack_id):
        pack_id = f'pack-{uuid.uuid4().hex[:10]}'

    record = {
        'id': pack_id,
        'name': name,
        'platform': platform,
        'category': category,
        'subcategory': subcategory,
        'scope': scope,
        'description': description,
        'commands': commands,
        'builtin': False,
    }
    packs = _load_custom_packs(path)
    for idx, existing in enumerate(packs):
        if existing.get('id') == pack_id:
            packs[idx] = record
            break
    else:
        packs.append(record)
    _atomic_write_json(path, {'version': 1, 'packs': packs})
    if path == PACKS_PATH:
        db.upsert_pack_db(record)
    return record


def append_command_to_pack(pack_id: str, command: str, path: Path = PACKS_PATH) -> dict[str, Any]:
    if pack_id.startswith('builtin-'):
        raise ValueError('Built-in packs cannot be modified directly.')
    clean = _clean_single_command(command)
    packs = _load_custom_packs(path)
    for existing in packs:
        if existing.get('id') == pack_id:
            cmds = list(existing.get('commands') or [])
            if clean not in cmds:
                if len(cmds) >= 200:
                    raise ValueError('Command group is full (max 200 commands).')
                cmds.append(clean)
            existing['commands'] = cmds
            existing['builtin'] = False
            _atomic_write_json(path, {'version': 1, 'packs': packs})
            if path == PACKS_PATH:
                db.upsert_pack_db(existing)
            return dict(existing)
    raise ValueError('Command group not found.')


def remove_command_from_pack(pack_id: str, command: str, path: Path = PACKS_PATH) -> dict[str, Any]:
    if pack_id.startswith('builtin-'):
        raise ValueError('Built-in packs cannot be modified directly.')
    target = str(command or '').strip()
    packs = _load_custom_packs(path)
    for existing in packs:
        if existing.get('id') == pack_id:
            existing['commands'] = [c for c in (existing.get('commands') or []) if c != target]
            existing['builtin'] = False
            _atomic_write_json(path, {'version': 1, 'packs': packs})
            if path == PACKS_PATH:
                db.upsert_pack_db(existing)
            return dict(existing)
    raise ValueError('Command group not found.')


def delete_pack(pack_id: str, path: Path = PACKS_PATH) -> bool:
    if pack_id.startswith('builtin-'):
        raise ValueError('Built-in packs cannot be deleted.')
    packs = _load_custom_packs(path)
    kept = [p for p in packs if p.get('id') != pack_id]
    if len(kept) == len(packs):
        return False
    _atomic_write_json(path, {'version': 1, 'packs': kept})
    if path == PACKS_PATH:
        db.delete_pack_db(pack_id)
    return True


# Built-in Preset Group Extensions (per-platform or 'all') -------------------

def list_preset_additions(path: Path = PRESET_ADDITIONS_PATH) -> dict[str, dict[str, list[str]]]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        raw = data.get('additions', data) if isinstance(data, dict) else {}
        if not isinstance(raw, dict):
            return {}
        out: dict[str, dict[str, list[str]]] = {}
        for plat, presets in raw.items():
            if not isinstance(plat, str) or not isinstance(presets, dict):
                continue
            cleaned_presets: dict[str, list[str]] = {}
            for key, cmds in presets.items():
                if not isinstance(key, str) or not isinstance(cmds, list):
                    continue
                valid_cmds = [str(c).strip() for c in cmds if str(c).strip()]
                if valid_cmds:
                    cleaned_presets[key] = valid_cmds[:200]
            if cleaned_presets:
                out[plat] = cleaned_presets
        return out
    except (OSError, ValueError):
        return {}


def add_preset_command(
    platform: str,
    preset_key: str,
    command: str,
    path: Path = PRESET_ADDITIONS_PATH,
) -> dict[str, dict[str, list[str]]]:
    plat = str(platform or '').strip()
    if plat != 'all' and plat not in n.PRESETS:
        raise ValueError(f'Unsupported platform: {plat}')
    key = str(preset_key or '').strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', key):
        raise ValueError('Invalid preset group key.')
    clean = _clean_single_command(command)
    additions = list_preset_additions(path)
    plat_map = additions.setdefault(plat, {})
    cmds = plat_map.setdefault(key, [])
    if clean not in cmds:
        if len(cmds) >= 200:
            raise ValueError('Preset group additions are full (max 200 commands).')
        cmds.append(clean)
    _atomic_write_json(path, {'version': 1, 'additions': additions})
    return additions


def remove_preset_command(
    platform: str,
    preset_key: str,
    command: str,
    path: Path = PRESET_ADDITIONS_PATH,
) -> dict[str, dict[str, list[str]]]:
    plat = str(platform or '').strip()
    key = str(preset_key or '').strip()
    target = str(command or '').strip()
    additions = list_preset_additions(path)
    plat_map = additions.get(plat)
    if plat_map and key in plat_map:
        kept = [c for c in plat_map[key] if c != target]
        if kept:
            plat_map[key] = kept
        else:
            del plat_map[key]
        if not plat_map:
            del additions[plat]
        _atomic_write_json(path, {'version': 1, 'additions': additions})
    return additions


# Custom Dictionary (local JSON + optional PG `netdesk.custom_dictionary`) ---

def _load_custom_dictionary(path: Path = DICT_PATH) -> list[dict[str, Any]]:
    if path == DICT_PATH:
        db_rows = db.list_dict_db()
        if db_rows is not None:
            return db_rows
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(data, dict):
            data = data.get('entries', [])
        return [e for e in data if isinstance(e, dict) and e.get('id') and e.get('alias') and e.get('command')]
    except (OSError, ValueError):
        return []


def list_dictionary(path: Path = DICT_PATH) -> list[dict[str, Any]]:
    custom = _load_custom_dictionary(path)
    return [dict(e) for e in BUILTIN_DICTIONARY] + [dict(e, builtin=False) for e in custom]


def save_dictionary_entry(payload: dict[str, Any], path: Path = DICT_PATH) -> dict[str, Any]:
    alias = str(payload.get('alias') or '').strip()
    if not alias or len(alias) > 40 or any(c.isspace() for c in alias):
        raise ValueError('Alias must be 1–40 characters with no spaces (e.g. hw-opt).')
    command = str(payload.get('command') or '').strip()
    if not command or '\n' in command or '\r' in command or '\x00' in command:
        raise ValueError('Enter a single-line command.')
    platform = str(payload.get('platform') or 'huawei').strip()
    if platform != 'all' and platform not in n.PRESETS:
        raise ValueError(f'Unsupported platform: {platform}')
    category = str(payload.get('category') or 'Custom').strip()[:40] or 'Custom'
    subcategory = str(payload.get('subcategory') or 'General').strip()[:40] or 'General'
    description = str(payload.get('description') or '').strip()[:200]

    entry_id = str(payload.get('id') or '').strip()
    if entry_id.startswith('bdict-'):
        entry_id = ''
    if not entry_id or not re.fullmatch(r'[A-Za-z0-9_-]{3,64}', entry_id):
        entry_id = f'dict-{uuid.uuid4().hex[:10]}'

    record = {
        'id': entry_id,
        'alias': alias,
        'command': command,
        'platform': platform,
        'category': category,
        'subcategory': subcategory,
        'description': description,
        'builtin': False,
    }
    entries = _load_custom_dictionary(path)
    for idx, existing in enumerate(entries):
        if existing.get('id') == entry_id:
            entries[idx] = record
            break
    else:
        entries.append(record)
    _atomic_write_json(path, {'version': 1, 'entries': entries})
    if path == DICT_PATH:
        db.upsert_dict_db(record)
    return record


def delete_dictionary_entry(entry_id: str, path: Path = DICT_PATH) -> bool:
    if entry_id.startswith('bdict-'):
        raise ValueError('Built-in dictionary entries cannot be deleted.')
    entries = _load_custom_dictionary(path)
    kept = [e for e in entries if e.get('id') != entry_id]
    if len(kept) == len(entries):
        return False
    _atomic_write_json(path, {'version': 1, 'entries': kept})
    if path == DICT_PATH:
        db.delete_dict_db(entry_id)
    return True


# Hotplug Settings ------------------------------------------------------------

def default_serial_log_dir() -> str:
    return str(n.ROOT / 'logs' / 'serial' / 'sessions')


def load_hotplug_settings(path: Path = HOTPLUG_SETTINGS_PATH) -> dict[str, Any]:
    merged = dict(DEFAULT_HOTPLUG_SETTINGS)
    merged['log_dir'] = default_serial_log_dir()
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(loaded, dict):
                merged.update(loaded)
        except (OSError, ValueError):
            pass
    if merged.get('mode') not in VALID_HOTPLUG_MODES:
        merged['mode'] = 'ask'
    if not merged.get('log_dir'):
        merged['log_dir'] = default_serial_log_dir()
    if not isinstance(merged.get('baud_by_port'), dict):
        merged['baud_by_port'] = {}
    return merged


def save_hotplug_settings(payload: dict[str, Any], path: Path = HOTPLUG_SETTINGS_PATH) -> dict[str, Any]:
    current = load_hotplug_settings(path)
    mode = str(payload.get('mode', current['mode'])).strip().lower()
    if mode not in VALID_HOTPLUG_MODES:
        raise ValueError(f'Mode must be one of: {", ".join(VALID_HOTPLUG_MODES)}.')
    default_baud = int(payload.get('default_baud', current['default_baud']))
    if not 300 <= default_baud <= 4000000:
        raise ValueError('Default baud rate must be between 300 and 4000000.')
    raw_map = payload.get('baud_by_port', current['baud_by_port'])
    if not isinstance(raw_map, dict):
        raise ValueError('baud_by_port must be an object mapping adapter/port to baud.')
    clean_map: dict[str, int] = {}
    for k, v in raw_map.items():
        key = str(k).strip()
        if not key:
            continue
        baud = int(v)
        if not 300 <= baud <= 4000000:
            raise ValueError(f'Invalid baud rate for {key}: {baud}')
        clean_map[key] = baud
    log_dir = str(payload.get('log_dir', current['log_dir']) or '').strip() or default_serial_log_dir()
    settings = {
        'mode': mode,
        'default_baud': default_baud,
        'baud_by_port': clean_map,
        'notify': bool(payload.get('notify', current['notify'])),
        'log': bool(payload.get('log', current['log'])),
        'log_dir': log_dir,
    }
    _atomic_write_json(path, settings, mode=0o644)
    return settings


# Inventories (CSV) -----------------------------------------------------------

def _safe_child(folder: Path, filename: str, suffix: str) -> Path:
    name = Path(filename).name
    if not name.endswith(suffix):
        name += suffix
    stem = slug_label(name[:-len(suffix)], fallback='item')
    target = (folder / f'{stem}{suffix}').resolve()
    if folder.resolve() not in target.parents:
        raise ValueError('Invalid filename.')
    return target


def list_inventories() -> list[dict[str, Any]]:
    folder = n.GROUPS
    if not folder.exists():
        return []
    out = []
    for path in sorted(folder.glob('*.csv')):
        try:
            devices = n.load_inventory(path)
            out.append({'name': path.stem, 'filename': path.name, 'count': len(devices), 'devices': devices})
        except (OSError, ValueError, KeyError):
            out.append({'name': path.stem, 'filename': path.name, 'count': 0, 'devices': [], 'error': 'Invalid CSV'})
    return out


def save_inventory_group(name: str, devices: list[dict[str, Any]]) -> dict[str, Any]:
    validated = n.validate_devices(devices)
    n.GROUPS.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = _safe_child(n.GROUPS, name, '.csv')
    tmp = target.with_name(f'.{target.name}.{uuid.uuid4().hex}.tmp')
    try:
        with tmp.open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=['name', 'ip', 'device_type', 'port'])
            writer.writeheader()
            writer.writerows(validated)
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)
    return {'name': target.stem, 'filename': target.name, 'count': len(validated), 'devices': validated}


def delete_inventory_group(name: str) -> bool:
    target = _safe_child(n.GROUPS, name, '.csv')
    if not target.is_file():
        return False
    target.unlink()
    return True


# Plans (JSON, strictly sanitized — never stores credentials) -----------------

def plans_dir() -> Path:
    return n.ROOT / 'plans'


def list_plans() -> list[dict[str, Any]]:
    folder = plans_dir()
    if not folder.exists():
        return []
    out = []
    for path in sorted(folder.glob('*.json'), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            jobs = batch.load_plan(path)
            out.append({
                'name': path.stem,
                'filename': path.name,
                'count': len(jobs),
                'scenarios': list(dict.fromkeys(j['scenario'] for j in jobs)),
                'jobs': jobs,
            })
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return out


def save_plan_file(name: str, jobs: list[dict[str, Any]]) -> dict[str, Any]:
    folder = plans_dir()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = _safe_child(folder, name, '.json')
    batch.save_plan(target, jobs)
    cleaned = batch.load_plan(target)
    return {'name': target.stem, 'filename': target.name, 'count': len(cleaned), 'jobs': cleaned}


def delete_plan_file(name: str) -> bool:
    target = _safe_child(plans_dir(), name, '.json')
    if not target.is_file():
        return False
    target.unlink()
    return True
