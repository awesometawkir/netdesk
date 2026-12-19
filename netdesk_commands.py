"""Offline command discovery with Category -> Subcategory catalog & Custom Dictionary ranking."""
from __future__ import annotations

from difflib import get_close_matches

from netdesk_presets import PRESETS, SCENARIOS, VENDOR_COMMAND_CATALOG

CATEGORIES = {
    'Configuration': ['config', 'config_review', 'saved_config'],
    'Interfaces & Optical': ['interfaces', 'neighbors', 'vlans', 'port_health', 'ip_interfaces', 'vlan_ports', 'mac_table', 'spanning_tree', 'discovery', 'optical'],
    'Routing': ['routing', 'static_routes', 'bgp', 'ospf', 'arp_table', 'bgp_peers', 'bgp_routes', 'ospf_peers', 'ospf_interfaces', 'redundancy'],
    'System & Health': ['quick', 'full', 'system', 'health_check', 'diagnostics', 'logs', 'resources', 'inventory', 'event_logs', 'traps', 'time_sync'],
    'Security & VPN': ['vpn', 'sessions'],
}


def category(preset):
    return next((name for name, keys in CATEGORIES.items() if preset in keys), 'Other')


def structured_catalog(platform: str) -> dict[str, dict[str, list[dict[str, str]]]]:
    """Return Category -> Subcategory -> [{title, command, desc}] for a platform."""
    curated = VENDOR_COMMAND_CATALOG.get(platform)
    if curated:
        return curated
    # Build a clean structured view dynamically for all other platforms
    out: dict[str, dict[str, list[dict[str, str]]]] = {}
    for preset_key, cmds in PRESETS.get(platform, {}).items():
        cat = category(preset_key)
        sub = preset_key.replace('_', ' ').title()
        bucket = out.setdefault(cat, {}).setdefault(sub, [])
        seen = {item['command'] for item in bucket}
        for cmd in cmds:
            if cmd not in seen:
                seen.add(cmd)
                bucket.append({'title': cmd, 'command': cmd, 'desc': SCENARIOS.get(preset_key, '')})
    return out


def command_catalog(platform):
    """Flat command -> (category, description) map for autocomplete & fuzzy suggestions."""
    result = {}
    for key, commands in PRESETS.get(platform, {}).items():
        for command in commands:
            result.setdefault(command, (category(key), SCENARIOS.get(key, '')))
    curated = VENDOR_COMMAND_CATALOG.get(platform) or {}
    for cat_name, subcats in curated.items():
        for sub_name, items in subcats.items():
            for item in items:
                result.setdefault(item['command'], (f'{cat_name} · {sub_name}', item.get('desc') or item.get('title', '')))
    return result


def suggestions(text, platform='huawei', dictionary=None):
    """Return matching vendor commands (and custom dictionary alias matches ranked first)."""
    query = text.lower().strip()
    ranked: list[str] = []
    if dictionary:
        for entry in dictionary:
            ep = entry.get('platform', 'all')
            if ep not in ('all', '', platform):
                continue
            alias = str(entry.get('alias') or '').lower()
            cmd = str(entry.get('command') or '').strip()
            if cmd and query and (alias == query or alias.startswith(query) or query in cmd.lower()):
                if cmd not in ranked:
                    ranked.append(cmd)

    commands = list(command_catalog(platform))
    words = query.split()
    matches = [
        c for c in commands
        if len(words) <= len(c.split())
        and all(full.startswith(part) for part, full in zip(words, c.lower().split()))
    ]
    if matches:
        for m in matches:
            if m not in ranked:
                ranked.append(m)
        return ranked
    for m in get_close_matches(query, commands, n=8, cutoff=.55):
        if m not in ranked:
            ranked.append(m)
    return ranked
