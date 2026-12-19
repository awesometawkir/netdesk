"""Operational collection presets. See docs/PRESETS.md for scope and references.

These are command starting points, not a claim of compatibility with every model.
No preset changes persistent configuration, clears state, or starts continuous debug.
"""

SCENARIOS = {
    'quick': 'Quick health snapshot',
    'config': 'Configuration backup',
    'full': 'Broad diagnostic collection',
    'interfaces': 'Interface status and counters',
    'routing': 'Routing tables and ARP',
    'neighbors': 'Connected neighbors / discovery',
    'vlans': 'VLAN and switching overview',
    'bgp': 'BGP session troubleshooting',
    'ospf': 'OSPF adjacency troubleshooting',
    'system': 'System health and inventory',
    'logs': 'Recent device logs',
    'vpn': 'VPN tunnel overview',
    'sessions': 'Firewall session summary',
}

PLATFORMS = {
    'huawei': 'Huawei VRP', 'cisco_ios': 'Cisco IOS / IOS XE',
    'cisco_nxos': 'Cisco NX-OS', 'cisco_xr': 'Cisco IOS XR',
    'arista_eos': 'Arista EOS', 'juniper_junos': 'Juniper Junos',
    'fortinet': 'Fortinet FortiOS', 'paloalto_panos': 'Palo Alto PAN-OS',
    'aruba_aoscx': 'Aruba AOS-CX', 'hp_procurve': 'ArubaOS-Switch / ProCurve',
    'hp_comware': 'HPE / H3C Comware', 'dell_os10': 'Dell SmartFabric OS10',
    'mikrotik_routeros': 'MikroTik RouterOS v7', 'vyos': 'VyOS',
    'ubiquiti_edgerouter': 'Ubiquiti EdgeOS',
}

PRESETS = {
    'huawei': {
        'quick': ['display version', 'display interface brief', 'display ip routing-table', 'display lldp neighbor'],
        'config': ['display current-configuration'],
        'full': ['display current-configuration', 'display diagnostic-information', 'display lldp neighbor', 'display ip routing-table'],
        'interfaces': ['display interface brief', 'display interface'],
        'routing': ['display ip routing-table', 'display arp'],
        'neighbors': ['display lldp neighbor', 'display arp'],
        'vlans': ['display vlan', 'display mac-address', 'display stp brief'],
        'bgp': ['display bgp peer', 'display bgp routing-table'],
        'ospf': ['display ospf peer', 'display ospf interface'],
        'system': ['display version', 'display device', 'display cpu-usage', 'display memory-usage'],
        'logs': ['display logbuffer', 'display trapbuffer'],
    },
    'cisco_ios': {
        'quick': ['show version', 'show ip interface brief', 'show ip route', 'show cdp neighbors'],
        'config': ['show running-config'],
        'full': ['show running-config', 'show tech-support'],
        'interfaces': ['show ip interface brief', 'show interfaces'],
        'routing': ['show ip route', 'show ip arp'],
        'neighbors': ['show cdp neighbors detail', 'show lldp neighbors detail'],
        'vlans': ['show vlan brief', 'show interfaces trunk', 'show spanning-tree summary'],
        'bgp': ['show ip bgp summary', 'show ip bgp neighbors'],
        'ospf': ['show ip ospf neighbor', 'show ip ospf interface brief'],
        'system': ['show version', 'show inventory', 'show processes cpu sorted'],
        'logs': ['show logging'],
    },
    'cisco_nxos': {
        'quick': ['show version', 'show interface status', 'show ip route'],
        'config': ['show running-config'],
        'full': ['show running-config', 'show version', 'show module', 'show interface status', 'show ip route', 'show logging last 100'],
        'interfaces': ['show interface status', 'show interface counters errors'],
        'routing': ['show ip route', 'show ip arp', 'show vrf'],
        'neighbors': ['show cdp neighbors detail', 'show lldp neighbors detail'],
        'vlans': ['show vlan brief', 'show interface trunk', 'show spanning-tree summary'],
        'bgp': ['show bgp ipv4 unicast summary', 'show bgp ipv4 unicast neighbors'],
        'ospf': ['show ip ospf neighbors', 'show ip ospf interface brief'],
        'system': ['show version', 'show module', 'show system resources'],
        'logs': ['show logging last 100'],
    },
    'cisco_xr': {
        'quick': ['show version', 'show interfaces brief', 'show route summary'],
        'config': ['show running-config'],
        'full': ['show running-config', 'show version', 'show platform', 'show interfaces brief', 'show route summary', 'show logging'],
        'interfaces': ['show interfaces brief', 'show interfaces'],
        'routing': ['show route', 'show arp'],
        'neighbors': ['show cdp neighbors', 'show lldp neighbors'],
        'bgp': ['show bgp ipv4 unicast summary', 'show bgp neighbors'],
        'ospf': ['show ospf neighbor', 'show ospf interface brief'],
        'system': ['show version', 'show platform', 'show inventory'],
        'logs': ['show logging'],
    },
    'arista_eos': {
        'quick': ['show version', 'show interfaces status', 'show ip route summary'],
        'config': ['show running-config'],
        'full': ['show running-config', 'show version', 'show interfaces status', 'show ip route', 'show logging'],
        'interfaces': ['show interfaces status', 'show interfaces counters errors'],
        'routing': ['show ip route', 'show arp'],
        'neighbors': ['show lldp neighbors detail'],
        'vlans': ['show vlan', 'show interfaces trunk', 'show spanning-tree summary'],
        'bgp': ['show ip bgp summary', 'show ip bgp neighbors'],
        'ospf': ['show ip ospf neighbor', 'show ip ospf interface brief'],
        'system': ['show version', 'show inventory', 'show environment all'],
        'logs': ['show logging'],
    },
    'juniper_junos': {
        'quick': ['show version', 'show interfaces terse', 'show route summary'],
        'config': ['show configuration | display set'],
        'full': ['show configuration | display set', 'request support information'],
        'interfaces': ['show interfaces terse', 'show interfaces extensive'],
        'routing': ['show route', 'show arp no-resolve'],
        'neighbors': ['show lldp neighbors', 'show arp no-resolve'],
        'vlans': ['show vlans', 'show ethernet-switching table'],
        'bgp': ['show bgp summary', 'show bgp neighbor'],
        'ospf': ['show ospf neighbor', 'show ospf interface'],
        'system': ['show version', 'show chassis hardware', 'show chassis alarms', 'show system alarms'],
        'logs': ['show log messages | last 100'],
        'vpn': ['show security ike security-associations', 'show security ipsec security-associations'],
        'sessions': ['show security flow session summary'],
    },
    'fortinet': {
        'quick': ['get system status', 'get router info routing-table all'],
        'config': ['show full-configuration'],
        'full': ['get system status', 'show full-configuration', 'get router info routing-table all'],
        'interfaces': ['get system interface physical'],
        'routing': ['get router info routing-table all', 'get system arp'],
        'neighbors': ['get system arp'],
        'bgp': ['get router info bgp summary', 'get router info bgp neighbors'],
        'ospf': ['get router info ospf neighbor', 'get router info ospf interface'],
        'system': ['get system status', 'get system performance status'],
        'vpn': ['get vpn ipsec tunnel summary', 'diagnose vpn ike gateway list'],
        'sessions': ['diagnose sys session stat'],
    },
    'paloalto_panos': {
        'quick': ['show system info', 'show interface all', 'show routing route'],
        'config': ['show config running'],
        'full': ['show system info', 'show config running', 'show interface all', 'show routing route', 'show session info'],
        'interfaces': ['show interface all', 'show interface hardware'],
        'routing': ['show routing route', 'show arp all'],
        'neighbors': ['show arp all'],
        'system': ['show system info', 'show system disk-space'],
        'vpn': ['show vpn ike-sa', 'show vpn ipsec-sa'],
        'sessions': ['show session info'],
    },
    'aruba_aoscx': {
        'quick': ['show version', 'show interface brief', 'show ip route'],
        'config': ['show running-config'],
        'full': ['show running-config', 'show version', 'show interface brief', 'show ip route', 'show events'],
        'interfaces': ['show interface brief', 'show interface'],
        'routing': ['show ip route', 'show arp'],
        'neighbors': ['show lldp neighbor-info'],
        'vlans': ['show vlan', 'show mac-address-table'],
        'bgp': ['show bgp all summary'],
        'ospf': ['show ip ospf neighbors', 'show ip ospf interface'],
        'system': ['show version', 'show system', 'show environment'],
        'logs': ['show events'],
    },
    'hp_procurve': {
        'quick': ['show version', 'show interfaces brief', 'show ip route'],
        'config': ['show running-config'],
        'full': ['show running-config', 'show system-information', 'show interfaces brief', 'show logging -r'],
        'interfaces': ['show interfaces brief', 'show interfaces'],
        'routing': ['show ip route', 'show arp'],
        'neighbors': ['show lldp info remote-device'],
        'vlans': ['show vlans', 'show trunks', 'show mac-address'],
        'system': ['show version', 'show system-information'],
        'logs': ['show logging -r'],
    },
    'hp_comware': {
        'quick': ['display version', 'display interface brief', 'display ip routing-table'],
        'config': ['display current-configuration'],
        'full': ['display current-configuration', 'display version', 'display device', 'display interface brief', 'display logbuffer'],
        'interfaces': ['display interface brief', 'display interface'],
        'routing': ['display ip routing-table', 'display arp'],
        'neighbors': ['display lldp neighbor-information'],
        'vlans': ['display vlan', 'display mac-address', 'display stp brief'],
        'bgp': ['display bgp peer'],
        'ospf': ['display ospf peer', 'display ospf interface'],
        'system': ['display version', 'display device', 'display cpu-usage', 'display memory'],
        'logs': ['display logbuffer'],
    },
    'dell_os10': {
        'quick': ['show version', 'show interface status', 'show ip route'],
        'config': ['show running-configuration'],
        'full': ['show running-configuration', 'show version', 'show interface status', 'show ip route', 'show logging'],
        'interfaces': ['show interface status', 'show interface counters'],
        'routing': ['show ip route', 'show ip arp'],
        'neighbors': ['show lldp neighbors'],
        'vlans': ['show vlan', 'show mac address-table'],
        'bgp': ['show ip bgp summary', 'show ip bgp neighbors'],
        'ospf': ['show ip ospf neighbor'],
        'system': ['show version', 'show inventory'],
        'logs': ['show logging'],
    },
    'mikrotik_routeros': {
        'quick': ['/system resource print', '/interface print terse without-paging', '/ip route print terse without-paging'],
        'config': ['/export'],
        'full': ['/export', '/system resource print', '/interface print terse without-paging', '/ip route print terse without-paging', '/log print without-paging'],
        'interfaces': ['/interface print terse without-paging', '/interface ethernet print detail without-paging'],
        'routing': ['/ip route print terse without-paging', '/ip arp print terse without-paging'],
        'neighbors': ['/ip neighbor print detail without-paging'],
        'vlans': ['/interface vlan print detail without-paging', '/interface bridge vlan print detail without-paging'],
        'bgp': ['/routing bgp session print detail without-paging'],
        'ospf': ['/routing ospf neighbor print detail without-paging'],
        'system': ['/system resource print', '/system identity print'],
        'logs': ['/log print without-paging'],
        'vpn': ['/ip ipsec active-peers print without-paging', '/ip ipsec installed-sa print without-paging'],
    },
    'vyos': {
        'quick': ['show version', 'show interfaces', 'show ip route'],
        'config': ['show configuration commands'],
        'full': ['show configuration commands', 'show version', 'show interfaces', 'show ip route'],
        'interfaces': ['show interfaces'],
        'routing': ['show ip route', 'show arp'],
        'neighbors': ['show arp'],
        'bgp': ['show bgp ipv4 summary'],
        'ospf': ['show ip ospf neighbor'],
        'system': ['show version', 'show system uptime'],
    },
    'ubiquiti_edgerouter': {
        'quick': ['show version', 'show interfaces', 'show ip route'],
        'config': ['show configuration commands'],
        'full': ['show configuration commands', 'show version', 'show interfaces', 'show ip route'],
        'interfaces': ['show interfaces'],
        'routing': ['show ip route', 'show arp'],
        'neighbors': ['show arp'],
        'bgp': ['show ip bgp summary'],
        'ospf': ['show ip ospf neighbor'],
        'system': ['show version', 'show system uptime'],
    },
}


# Focused Huawei collections keep large output opt-in and existing presets intact.
HUAWEI_FOCUSED = {
    'config_review': ('Running configuration review', ['display current-configuration']),
    'port_health': ('Physical port status and error counters', ['display interface brief', 'display interface']),
    'ip_interfaces': ('Interface IP addresses and protocol status', ['display ip interface brief']),
    'vlan_ports': ('Port VLAN membership and VLAN inventory', ['display port vlan', 'display vlan']),
    'mac_table': ('Learned MAC addresses', ['display mac-address']),
    'spanning_tree': ('Spanning tree port roles and state', ['display stp brief']),
    'discovery': ('LLDP neighbor summary', ['display lldp neighbor brief']),
    'arp_table': ('IPv4 neighbor resolution', ['display arp']),
    'bgp_peers': ('BGP peer session state', ['display bgp peer']),
    'bgp_routes': ('BGP route inventory', ['display bgp routing-table']),
    'ospf_peers': ('OSPF neighbor adjacencies', ['display ospf peer']),
    'ospf_interfaces': ('OSPF enabled interfaces', ['display ospf interface']),
    'resources': ('CPU and memory utilization', ['display cpu-usage', 'display memory-usage']),
    'inventory': ('Hardware and VRP software inventory', ['display version', 'display device']),
    'event_logs': ('Buffered device event logs', ['display logbuffer']),
    'traps': ('Buffered device traps', ['display trapbuffer']),
    'time_sync': ('NTP synchronization status', ['display ntp-service status']),
}
for _key, (_description, _commands) in HUAWEI_FOCUSED.items():
    SCENARIOS[_key] = _description
    PRESETS['huawei'][_key] = _commands

# Extra high-value read-only scenarios (focused on Huawei VRP & Cisco IOS/NX-OS/XR).
EXTRA_SCENARIOS = {
    'health_check': 'Full system health (CPU, memory, temp, fan, power, alarms)',
    'optical': 'Optical transceivers & SFP/QSFP DOM levels',
    'static_routes': 'Routing table, static routes & VRF/VPN-instance',
    'diagnostics': 'Broad health, alarms, logs & tech-support/diagnostic',
    'saved_config': 'Saved, startup & running configurations',
    'redundancy': 'HA redundancy (VRRP, HSRP, HRP, BFD)',
}
SCENARIOS.update(EXTRA_SCENARIOS)

EXTRA_VENDOR_PRESETS = {
    'huawei': {
        'health_check': [
            'display version', 'display device', 'display cpu-usage', 'display memory-usage',
            'display temperature', 'display fan', 'display power', 'display alarm active',
        ],
        'optical': [
            'display transceiver', 'display transceiver verbose',
            'display transceiver diagnosis interface', 'display optical-module brief',
        ],
        'static_routes': [
            'display ip routing-table', 'display ip routing-table protocol static',
            'display ip routing-table statistics', 'display ip vpn-instance',
        ],
        'diagnostics': [
            'display version', 'display device', 'display alarm active',
            'display logbuffer', 'display trapbuffer', 'display diagnostic-information',
        ],
        'saved_config': [
            'display saved-configuration', 'display startup', 'display current-configuration',
        ],
        'redundancy': [
            'display vrrp brief', 'display bfd session all', 'display hrp state verbose',
        ],
    },
    'cisco_ios': {
        'health_check': [
            'show version', 'show inventory', 'show processes cpu sorted',
            'show memory statistics', 'show env all', 'show power inline',
        ],
        'optical': [
            'show interfaces transceiver', 'show interfaces transceiver detail',
            'show interfaces transceiver properties', 'show inventory',
        ],
        'static_routes': [
            'show ip route', 'show ip route static', 'show ip route summary', 'show ip vrf',
        ],
        'diagnostics': [
            'show version', 'show logging', 'show processes cpu sorted',
            'show memory statistics', 'show tech-support',
        ],
        'saved_config': [
            'show startup-config', 'show boot', 'show running-config',
        ],
        'redundancy': [
            'show standby brief', 'show vrrp brief', 'show bfd neighbors', 'show redundancy states',
        ],
    },
    'cisco_nxos': {
        'health_check': [
            'show version', 'show module', 'show system resources',
            'show environment', 'show cores',
        ],
        'optical': [
            'show interface transceiver', 'show interface transceiver details',
            'show interface transceiver calibrations', 'show inventory',
        ],
        'static_routes': [
            'show ip route', 'show ip route static', 'show ip route summary', 'show vrf',
        ],
        'diagnostics': [
            'show version', 'show module', 'show system resources',
            'show logging last 200', 'show tech-support brief',
        ],
        'saved_config': [
            'show startup-config', 'show boot', 'show running-config',
        ],
        'redundancy': [
            'show hsrp brief', 'show vrrp brief', 'show bfd neighbors', 'show vpc',
        ],
    },
    'cisco_xr': {
        'health_check': [
            'show version', 'show platform', 'show environment all',
            'show processes cpu', 'show memory summary',
        ],
        'optical': [
            'show controllers optics brief', 'show inventory',
        ],
        'static_routes': [
            'show route', 'show route static', 'show route summary', 'show vrf all',
        ],
        'diagnostics': [
            'show version', 'show platform', 'show logging', 'show alarms brief',
        ],
        'saved_config': [
            'show running-config', 'show configuration commit list',
        ],
        'redundancy': [
            'show vrrp summary', 'show hsrp summary', 'show bfd session', 'show redundancy',
        ],
    },
}

for _plat, _items in EXTRA_VENDOR_PRESETS.items():
    PRESETS[_plat].update(_items)


def available_presets(platforms):
    """Only expose presets defined for every platform in a mixed inventory."""
    platforms = list(dict.fromkeys(platforms))
    if not platforms:
        return []
    return [name for name in SCENARIOS if all(name in PRESETS[p] for p in platforms)]


def get_commands(platform, preset):
    try:
        return PRESETS[platform][preset][:]
    except KeyError as error:
        raise ValueError(f'Preset {preset!r} is not defined for {platform}. Choose a supported scenario or custom commands.') from error


# Dedicated pre-built menus tailored for serial console log taking.
SERIAL_SCENARIOS = {
    'serial_config': 'Console Clean Config Backup',
    'serial_audit': 'Rack & Commissioning Quick Audit',
    'serial_inventory': 'Hardware & Serial Number Inventory',
    'serial_optical': 'Optical Transceivers & Interface Health',
    'serial_routing_full': 'Routing Table (Static, OSPF & BGP)',
    'serial_health': 'Full Device Health & Environment',
    'serial_cutover': 'Pre-Migration / Cutover Snapshot',
    'serial_boot_diag': 'Boot, Alarms & Crash Diagnostics',
}

SERIAL_PRESET_OVERRIDES = {
    'huawei': {
        'serial_config': ['display current-configuration'],
        'serial_audit': ['display version', 'display interface brief', 'display ip interface brief', 'display lldp neighbor brief', 'display alarm active'],
        'serial_inventory': ['display version', 'display device', 'display elabel brief', 'display temperature', 'display fan', 'display power'],
        'serial_optical': ['display transceiver', 'display transceiver verbose', 'display transceiver diagnosis interface', 'display optical-module brief', 'display interface brief'],
        'serial_routing_full': ['display ip routing-table', 'display ip routing-table protocol static', 'display ospf peer', 'display ospf lsdb', 'display bgp peer', 'display bgp routing-table', 'display ip vpn-instance'],
        'serial_health': ['display version', 'display device', 'display cpu-usage', 'display memory-usage', 'display temperature', 'display fan', 'display power', 'display alarm active', 'display clock'],
        'serial_cutover': ['display current-configuration', 'display ip routing-table', 'display arp', 'display mac-address', 'display stp brief', 'display bgp peer', 'display ospf peer'],
        'serial_boot_diag': ['display version', 'display startup', 'display alarm active', 'display logbuffer', 'display trapbuffer'],
    },
    'cisco_ios': {
        'serial_config': ['show running-config'],
        'serial_audit': ['show version', 'show ip interface brief', 'show interface status', 'show cdp neighbors', 'show lldp neighbors'],
        'serial_inventory': ['show version', 'show inventory', 'show env all', 'show module'],
        'serial_optical': ['show interfaces transceiver', 'show interfaces transceiver detail', 'show interfaces transceiver properties', 'show interface status'],
        'serial_routing_full': ['show ip route', 'show ip route static', 'show ip ospf neighbor', 'show ip ospf interface brief', 'show ip bgp summary', 'show ip bgp neighbors', 'show ip vrf'],
        'serial_health': ['show version', 'show inventory', 'show processes cpu sorted', 'show memory statistics', 'show env all', 'show clock'],
        'serial_cutover': ['show running-config', 'show ip route', 'show ip arp', 'show vlan brief', 'show spanning-tree summary', 'show ip bgp summary', 'show ip ospf neighbor'],
        'serial_boot_diag': ['show version', 'show boot', 'show logging', 'show processes cpu sorted'],
    },
    'cisco_nxos': {
        'serial_config': ['show running-config'],
        'serial_audit': ['show version', 'show interface status', 'show ip interface brief', 'show cdp neighbors', 'show lldp neighbors'],
        'serial_inventory': ['show version', 'show inventory', 'show module', 'show environment'],
        'serial_optical': ['show interface transceiver', 'show interface transceiver details', 'show interface status'],
        'serial_routing_full': ['show ip route', 'show ip route static', 'show ip ospf neighbors', 'show bgp ipv4 unicast summary', 'show bgp ipv4 unicast neighbors', 'show vrf'],
        'serial_health': ['show version', 'show module', 'show system resources', 'show environment', 'show cores', 'show clock'],
        'serial_cutover': ['show running-config', 'show ip route', 'show ip arp', 'show vlan brief', 'show spanning-tree summary', 'show bgp ipv4 unicast summary'],
        'serial_boot_diag': ['show version', 'show boot', 'show logging last 200', 'show system resources'],
    },
    'fortinet': {
        'serial_config': ['show full-configuration'],
        'serial_audit': ['get system status', 'get system interface physical', 'get router info routing-table all'],
        'serial_inventory': ['get system status', 'get hardware status', 'get system performance status'],
        'serial_cutover': ['show full-configuration', 'get router info routing-table all', 'get system arp', 'get router info bgp summary', 'get vpn ipsec tunnel summary'],
        'serial_boot_diag': ['get system status', 'get system performance status', 'diagnose debug crashlog read'],
    },
    'juniper_junos': {
        'serial_config': ['show configuration | display set'],
        'serial_audit': ['show version', 'show interfaces terse', 'show lldp neighbors', 'show system alarms'],
        'serial_inventory': ['show version', 'show chassis hardware', 'show chassis environment', 'show chassis alarms'],
        'serial_cutover': ['show configuration | display set', 'show route', 'show arp no-resolve', 'show vlans', 'show bgp summary', 'show ospf neighbor'],
        'serial_boot_diag': ['show version', 'show system uptime', 'show system alarms', 'show chassis alarms', 'show log messages | last 150'],
    },
    'mikrotik_routeros': {
        'serial_config': ['/export'],
        'serial_audit': ['/system identity print', '/system resource print', '/interface print terse without-paging', '/ip address print terse without-paging'],
        'serial_inventory': ['/system routerboard print', '/system resource print', '/system health print'],
        'serial_cutover': ['/export', '/ip route print terse without-paging', '/ip arp print terse without-paging', '/interface vlan print detail without-paging'],
        'serial_boot_diag': ['/system resource print', '/system history print', '/log print without-paging'],
    },
}


def _fallback_serial_commands(platform, preset):
    vendor = PRESETS.get(platform, {})
    if preset == 'serial_config':
        return list(vendor.get('config') or vendor.get('quick') or [])
    if preset == 'serial_audit':
        cmds = list(vendor.get('quick') or [])
        for extra in vendor.get('neighbors', ()):
            if extra not in cmds:
                cmds.append(extra)
        return cmds
    if preset == 'serial_inventory':
        return list(vendor.get('system') or vendor.get('quick') or [])
    if preset == 'serial_optical':
        return list(vendor.get('optical') or vendor.get('interfaces') or vendor.get('quick') or [])
    if preset == 'serial_routing_full':
        cmds = []
        for key in ('static_routes', 'routing', 'ospf', 'bgp'):
            for cmd in vendor.get(key, ()):
                if cmd not in cmds:
                    cmds.append(cmd)
        return cmds or list(vendor.get('quick') or [])
    if preset == 'serial_health':
        return list(vendor.get('health_check') or vendor.get('system') or vendor.get('quick') or [])
    if preset == 'serial_cutover':
        cmds = []
        for key in ('config', 'routing', 'vlans', 'bgp', 'ospf'):
            for cmd in vendor.get(key, ()):
                if cmd not in cmds:
                    cmds.append(cmd)
        return cmds or list(vendor.get('full') or vendor.get('quick') or [])
    if preset == 'serial_boot_diag':
        cmds = []
        for key in ('system', 'logs'):
            for cmd in vendor.get(key, ()):
                if cmd not in cmds:
                    cmds.append(cmd)
        return cmds or list(vendor.get('full') or vendor.get('quick') or [])
    return []


SERIAL_PRESETS = {
    platform: {
        key: list(SERIAL_PRESET_OVERRIDES.get(platform, {}).get(key) or _fallback_serial_commands(platform, key))
        for key in SERIAL_SCENARIOS
    }
    for platform in PLATFORMS
}


def available_serial_presets(platforms):
    platforms = list(dict.fromkeys(platforms))
    if not platforms:
        return list(SERIAL_SCENARIOS)
    return [name for name in SERIAL_SCENARIOS if all(SERIAL_PRESETS.get(p, {}).get(name) for p in platforms)]


def get_serial_commands(platform, preset):
    if preset in SERIAL_SCENARIOS:
        commands = SERIAL_PRESETS.get(platform, {}).get(preset)
        if commands:
            return commands[:]
    return get_commands(platform, preset)


# Rich categorized command catalog (Huawei VRP & Cisco IOS/NX-OS deeply curated).
VENDOR_COMMAND_CATALOG = {
    'huawei': {
        'Configuration': {
            'Full & Saved Config': [
                {'title': 'Running configuration', 'command': 'display current-configuration', 'desc': 'Active running configuration'},
                {'title': 'Saved configuration', 'command': 'display saved-configuration', 'desc': 'Startup config stored on flash'},
                {'title': 'Startup files & next boot', 'command': 'display startup', 'desc': 'Boot image, patch and startup config'},
                {'title': 'Patch information', 'command': 'display patch-information', 'desc': 'Active/inactive VRP patches'},
            ],
            'Config Checks': [
                {'title': 'Unsaved diff check', 'command': 'compare configuration', 'desc': 'Diff running vs saved config'},
                {'title': 'Device clock & timezone', 'command': 'display clock', 'desc': 'Current system time'},
                {'title': 'NTP sync status', 'command': 'display ntp-service status', 'desc': 'Time synchronization state'},
                {'title': 'SNMP status', 'command': 'display snmp-agent sys-info', 'desc': 'SNMP contact, location & version'},
            ],
        },
        'System & Health': {
            'Version & Hardware': [
                {'title': 'VRP version & uptime', 'command': 'display version', 'desc': 'Software version, model & uptime'},
                {'title': 'Device slots & modules', 'command': 'display device', 'desc': 'Hardware slot & card status'},
                {'title': 'Electronic labels (S/N)', 'command': 'display elabel brief', 'desc': 'Serial numbers & part numbers'},
                {'title': 'Chassis manufacture info', 'command': 'display device manufacture-info', 'desc': 'Factory serials & BOM'},
                {'title': 'License status', 'command': 'display license', 'desc': 'Activated licenses & expiry'},
            ],
            'CPU, Memory & Power': [
                {'title': 'CPU usage', 'command': 'display cpu-usage', 'desc': 'Overall & per-task CPU load'},
                {'title': 'Memory usage', 'command': 'display memory-usage', 'desc': 'RAM utilization & free memory'},
                {'title': 'Temperature sensors', 'command': 'display temperature', 'desc': 'Board & inlet temperatures'},
                {'title': 'Fan status', 'command': 'display fan', 'desc': 'Fan trays & speed status'},
                {'title': 'Power supply status', 'command': 'display power', 'desc': 'PSU health & wattage'},
                {'title': 'Health summary', 'command': 'display health', 'desc': 'Unified CPU/mem/temp/PSU health'},
            ],
            'Diagnostics, Alarms & Logs': [
                {'title': 'Active alarms', 'command': 'display alarm active', 'desc': 'Current uncleared alarms'},
                {'title': 'Alarm history', 'command': 'display alarm history', 'desc': 'Recent cleared/historical alarms'},
                {'title': 'Log buffer', 'command': 'display logbuffer', 'desc': 'Recent system log messages'},
                {'title': 'Trap buffer', 'command': 'display trapbuffer', 'desc': 'Buffered SNMP traps'},
                {'title': 'Full diagnostic dump', 'command': 'display diagnostic-information', 'desc': 'Large TAC/support bundle'},
            ],
        },
        'Interfaces & Optical': {
            'Interface Status & Errors': [
                {'title': 'Interface brief', 'command': 'display interface brief', 'desc': 'Physical/protocol status & util'},
                {'title': 'IP interface brief', 'command': 'display ip interface brief', 'desc': 'Layer 3 IPs & up/down status'},
                {'title': 'Interface descriptions', 'command': 'display interface description', 'desc': 'Port labels & state'},
                {'title': 'Full interface counters', 'command': 'display interface', 'desc': 'Errors, CRC, drops & rates'},
                {'title': 'Eth-Trunk / LAG summary', 'command': 'display eth-trunk', 'desc': 'Link aggregation member health'},
            ],
            'Optical Transceivers (SFP/DOM)': [
                {'title': 'Transceiver summary', 'command': 'display transceiver', 'desc': 'SFP/QSFP type, wavelength & vendor'},
                {'title': 'Transceiver verbose DOM', 'command': 'display transceiver verbose', 'desc': 'Rx/Tx dBm, temp, voltage & bias'},
                {'title': 'Transceiver diagnosis', 'command': 'display transceiver diagnosis interface', 'desc': 'DOM alarm/warning thresholds'},
                {'title': 'Optical module brief', 'command': 'display optical-module brief', 'desc': 'Compact optical power overview'},
                {'title': 'Transceiver brief', 'command': 'display transceiver brief', 'desc': 'Installed optics inventory'},
            ],
        },
        'Switching & L2': {
            'VLANs & Trunks': [
                {'title': 'VLAN summary', 'command': 'display vlan', 'desc': 'Configured VLANs & membership'},
                {'title': 'Port VLAN mapping', 'command': 'display port vlan', 'desc': 'Access/trunk/hybrid assignments'},
                {'title': 'VLANIF summary', 'command': 'display vlan summary', 'desc': 'VLAN counts & static/dynamic'},
            ],
            'MAC, ARP, STP & LLDP': [
                {'title': 'MAC address table', 'command': 'display mac-address', 'desc': 'Learned MACs & ports'},
                {'title': 'ARP table', 'command': 'display arp', 'desc': 'IP-to-MAC resolution table'},
                {'title': 'ARP statistics', 'command': 'display arp statistics', 'desc': 'Total dynamic/static ARP counts'},
                {'title': 'STP brief', 'command': 'display stp brief', 'desc': 'Spanning tree role & state'},
                {'title': 'LLDP neighbor brief', 'command': 'display lldp neighbor brief', 'desc': 'Connected neighbor summary'},
                {'title': 'LLDP neighbor detail', 'command': 'display lldp neighbor', 'desc': 'Detailed neighbor info'},
            ],
        },
        'Routing': {
            'Routing Table & Static': [
                {'title': 'IPv4 routing table', 'command': 'display ip routing-table', 'desc': 'Active IPv4 routes'},
                {'title': 'Static routes only', 'command': 'display ip routing-table protocol static', 'desc': 'Configured static routes'},
                {'title': 'Direct routes only', 'command': 'display ip routing-table protocol direct', 'desc': 'Connected subnets'},
                {'title': 'Routing table stats', 'command': 'display ip routing-table statistics', 'desc': 'Route counts per protocol'},
                {'title': 'VPN-Instance / VRF list', 'command': 'display ip vpn-instance', 'desc': 'Configured VRFs & RD values'},
                {'title': 'IPv6 routing table', 'command': 'display ipv6 routing-table', 'desc': 'Active IPv6 routes'},
            ],
            'OSPF': [
                {'title': 'OSPF peers', 'command': 'display ospf peer', 'desc': 'Neighbor states & DR/BDR'},
                {'title': 'OSPF peers brief', 'command': 'display ospf peer brief', 'desc': 'Compact neighbor table'},
                {'title': 'OSPF interfaces', 'command': 'display ospf interface', 'desc': 'OSPF-enabled interfaces & cost'},
                {'title': 'OSPF LSDB', 'command': 'display ospf lsdb', 'desc': 'Link-state database summary'},
                {'title': 'OSPF routes', 'command': 'display ospf routing', 'desc': 'Routes learned via OSPF'},
                {'title': 'OSPF error counters', 'command': 'display ospf error', 'desc': 'Hello/mismatch/checksum errors'},
            ],
            'BGP': [
                {'title': 'BGP peers', 'command': 'display bgp peer', 'desc': 'BGP sessions & prefix counts'},
                {'title': 'BGP routing table', 'command': 'display bgp routing-table', 'desc': 'All BGP prefixes & best paths'},
                {'title': 'BGP peer verbose', 'command': 'display bgp peer verbose', 'desc': 'Detailed timers, caps & resets'},
                {'title': 'BGP VPNv4 peers', 'command': 'display bgp vpnv4 all peer', 'desc': 'MP-BGP VPNv4 peer status'},
                {'title': 'EVPN peers', 'command': 'display bgp evpn peer', 'desc': 'VXLAN EVPN peer state'},
            ],
            'Redundancy & BFD': [
                {'title': 'VRRP brief', 'command': 'display vrrp brief', 'desc': 'Master/Backup VRRP state'},
                {'title': 'BFD sessions', 'command': 'display bfd session all', 'desc': 'All BFD neighbor states'},
                {'title': 'HRP HA state (USG)', 'command': 'display hrp state verbose', 'desc': 'Firewall active/standby sync'},
                {'title': 'Stack / CSS state', 'command': 'display stack', 'desc': 'Switch stack topology & health'},
            ],
        },
        'Security & VPN': {
            'Firewall, NAT & ACL': [
                {'title': 'ACL summary', 'command': 'display acl all', 'desc': 'Access lists & match counts'},
                {'title': 'Session statistics', 'command': 'display firewall session table statistics', 'desc': 'USG active session totals'},
                {'title': 'NAT session stats', 'command': 'display nat statistics', 'desc': 'NAT pool & hit counters'},
                {'title': 'Security zone list', 'command': 'display zone', 'desc': 'USG zones & interfaces'},
                {'title': 'Security policy stats', 'command': 'display security-policy rule all', 'desc': 'Firewall rule list'},
            ],
            'IPsec & IKE VPN': [
                {'title': 'IKE SA status', 'command': 'display ike sa', 'desc': 'Phase 1 IKE tunnels'},
                {'title': 'IPsec SA status', 'command': 'display ipsec sa', 'desc': 'Phase 2 ESP tunnels & bytes'},
                {'title': 'IPsec statistics', 'command': 'display ipsec statistics', 'desc': 'Encrypted/dropped packets'},
            ],
        },
    },
    'cisco_ios': {
        'Configuration': {
            'Full & Saved Config': [
                {'title': 'Running configuration', 'command': 'show running-config', 'desc': 'Active running configuration'},
                {'title': 'Startup configuration', 'command': 'show startup-config', 'desc': 'Saved NVRAM startup config'},
                {'title': 'Boot variables', 'command': 'show boot', 'desc': 'IOS boot image & register'},
                {'title': 'Config diff (running vs startup)', 'command': 'show archive config differences', 'desc': 'Unsaved config changes'},
            ],
            'Config Checks': [
                {'title': 'Clock & timezone', 'command': 'show clock', 'desc': 'Device system clock'},
                {'title': 'NTP status', 'command': 'show ntp status', 'desc': 'Stratum & sync state'},
                {'title': 'NTP associations', 'command': 'show ntp associations', 'desc': 'Configured NTP peers'},
                {'title': 'Flash filesystems', 'command': 'show flash:', 'desc': 'Available storage & images'},
            ],
        },
        'System & Health': {
            'Version & Hardware': [
                {'title': 'IOS version & uptime', 'command': 'show version', 'desc': 'Software version, model & S/N'},
                {'title': 'Hardware inventory', 'command': 'show inventory', 'desc': 'Chassis, linecards & SFP PIDs/SNs'},
                {'title': 'Module / slot status', 'command': 'show module', 'desc': 'Installed modules & states'},
                {'title': 'License summary', 'command': 'show license summary', 'desc': 'Active licenses & tier'},
            ],
            'CPU, Memory & Power': [
                {'title': 'CPU utilization (sorted)', 'command': 'show processes cpu sorted', 'desc': 'Top CPU processes & 5s/1m/5m'},
                {'title': 'Memory statistics', 'command': 'show memory statistics', 'desc': 'Processor & I/O memory'},
                {'title': 'Environment (temp/fan/PSU)', 'command': 'show env all', 'desc': 'Thermal, fan & power readings'},
                {'title': 'PoE inline status', 'command': 'show power inline', 'desc': 'Per-port PoE draw & budget'},
            ],
            'Diagnostics, Alarms & Logs': [
                {'title': 'System logs', 'command': 'show logging', 'desc': 'Buffered syslog entries'},
                {'title': 'Facility alarms', 'command': 'show facility-alarm status', 'desc': 'Active hardware alarms'},
                {'title': 'Full tech-support', 'command': 'show tech-support', 'desc': 'Complete TAC diagnostic bundle'},
            ],
        },
        'Interfaces & Optical': {
            'Interface Status & Errors': [
                {'title': 'IP interface brief', 'command': 'show ip interface brief', 'desc': 'L3 IPs & up/down state'},
                {'title': 'Interface status', 'command': 'show interface status', 'desc': 'Port VLAN, duplex, speed & SFP'},
                {'title': 'Interface descriptions', 'command': 'show interfaces description', 'desc': 'Port labels & state'},
                {'title': 'Full interface counters', 'command': 'show interfaces', 'desc': 'CRC, drops, input/output errors'},
                {'title': 'Port-channel summary', 'command': 'show etherchannel summary', 'desc': 'LACP/PAgP bundle health'},
            ],
            'Optical Transceivers (SFP/DOM)': [
                {'title': 'Transceiver DOM summary', 'command': 'show interfaces transceiver', 'desc': 'Temp, volt, current, Tx/Rx dBm'},
                {'title': 'Transceiver detail', 'command': 'show interfaces transceiver detail', 'desc': 'Thresholds & alarm flags'},
                {'title': 'Transceiver properties', 'command': 'show interfaces transceiver properties', 'desc': 'Wavelength, range & media'},
                {'title': 'Optics inventory (PID/SN)', 'command': 'show inventory', 'desc': 'Transceiver part & serial numbers'},
            ],
        },
        'Switching & L2': {
            'VLANs & Trunks': [
                {'title': 'VLAN brief', 'command': 'show vlan brief', 'desc': 'VLAN IDs, names & ports'},
                {'title': 'Trunk interfaces', 'command': 'show interfaces trunk', 'desc': 'Allowed & active VLANs'},
                {'title': 'VTP status', 'command': 'show vtp status', 'desc': 'VTP mode & revision'},
            ],
            'MAC, ARP, STP & CDP/LLDP': [
                {'title': 'MAC address table', 'command': 'show mac address-table', 'desc': 'Learned MACs & ports'},
                {'title': 'ARP table', 'command': 'show ip arp', 'desc': 'IP-to-MAC bindings'},
                {'title': 'Spanning tree summary', 'command': 'show spanning-tree summary', 'desc': 'STP mode & port states'},
                {'title': 'CDP neighbors detail', 'command': 'show cdp neighbors detail', 'desc': 'Cisco neighbor IP, model & port'},
                {'title': 'LLDP neighbors detail', 'command': 'show lldp neighbors detail', 'desc': 'LLDP neighbor details'},
            ],
        },
        'Routing': {
            'Routing Table & Static': [
                {'title': 'IPv4 routing table', 'command': 'show ip route', 'desc': 'Active IPv4 routes'},
                {'title': 'Static routes only', 'command': 'show ip route static', 'desc': 'Configured static routes'},
                {'title': 'Connected routes only', 'command': 'show ip route connected', 'desc': 'Directly connected subnets'},
                {'title': 'Route summary', 'command': 'show ip route summary', 'desc': 'Counts per routing protocol'},
                {'title': 'VRF list', 'command': 'show ip vrf', 'desc': 'VRFs & route distinguishers'},
                {'title': 'IPv6 routing table', 'command': 'show ipv6 route', 'desc': 'Active IPv6 routes'},
            ],
            'OSPF': [
                {'title': 'OSPF neighbors', 'command': 'show ip ospf neighbor', 'desc': 'Adjacency states & timers'},
                {'title': 'OSPF interfaces brief', 'command': 'show ip ospf interface brief', 'desc': 'Areas, costs & states'},
                {'title': 'OSPF database', 'command': 'show ip ospf database', 'desc': 'OSPF LSDB summary'},
                {'title': 'OSPF routes', 'command': 'show ip route ospf', 'desc': 'Routes learned via OSPF'},
            ],
            'BGP': [
                {'title': 'BGP summary', 'command': 'show ip bgp summary', 'desc': 'BGP neighbors & prefix counts'},
                {'title': 'BGP table', 'command': 'show ip bgp', 'desc': 'All BGP paths & attributes'},
                {'title': 'BGP neighbors detail', 'command': 'show ip bgp neighbors', 'desc': 'Timers, caps & reset reasons'},
                {'title': 'BGP routes only', 'command': 'show ip route bgp', 'desc': 'Installed BGP routes'},
            ],
            'Redundancy & BFD': [
                {'title': 'HSRP brief', 'command': 'show standby brief', 'desc': 'Active/Standby HSRP state'},
                {'title': 'VRRP brief', 'command': 'show vrrp brief', 'desc': 'Master/Backup VRRP state'},
                {'title': 'BFD neighbors', 'command': 'show bfd neighbors', 'desc': 'BFD session status'},
                {'title': 'Redundancy / SSO state', 'command': 'show redundancy states', 'desc': 'Active/Standby supervisor'},
            ],
        },
        'Security & VPN': {
            'ACLs & NAT': [
                {'title': 'Access lists & hits', 'command': 'show access-lists', 'desc': 'ACLs with match counters'},
                {'title': 'NAT translations', 'command': 'show ip nat translations', 'desc': 'Active NAT entries'},
                {'title': 'NAT statistics', 'command': 'show ip nat statistics', 'desc': 'Hits, misses & pool usage'},
            ],
            'IPsec & IKE VPN': [
                {'title': 'IKEv1 / ISAKMP SA', 'command': 'show crypto isakmp sa', 'desc': 'Phase 1 tunnels'},
                {'title': 'IKEv2 SA', 'command': 'show crypto ikev2 sa', 'desc': 'IKEv2 Phase 1 tunnels'},
                {'title': 'IPsec SA', 'command': 'show crypto ipsec sa', 'desc': 'Phase 2 encap/decap counters'},
            ],
        },
    },
}
# Mirror Cisco IOS catalog for NX-OS/XR with vendor-accurate overrides where relevant.
VENDOR_COMMAND_CATALOG['cisco_nxos'] = {
    **VENDOR_COMMAND_CATALOG['cisco_ios'],
    'Interfaces & Optical': {
        'Interface Status & Errors': [
            {'title': 'Interface status', 'command': 'show interface status', 'desc': 'Port VLAN, speed & SFP'},
            {'title': 'IP interface brief', 'command': 'show ip interface brief', 'desc': 'L3 IPs & status'},
            {'title': 'Error counters', 'command': 'show interface counters errors', 'desc': 'CRC, FCS & drops'},
            {'title': 'Port-channel summary', 'command': 'show port-channel summary', 'desc': 'LACP bundle health'},
        ],
        'Optical Transceivers (SFP/DOM)': [
            {'title': 'Transceiver DOM summary', 'command': 'show interface transceiver', 'desc': 'SFP/QSFP optical status'},
            {'title': 'Transceiver details', 'command': 'show interface transceiver details', 'desc': 'Tx/Rx dBm & thresholds'},
            {'title': 'Transceiver calibrations', 'command': 'show interface transceiver calibrations', 'desc': 'Calibration data'},
            {'title': 'Optics inventory', 'command': 'show inventory', 'desc': 'PIDs & serial numbers'},
        ],
    },
    'Routing': {
        **VENDOR_COMMAND_CATALOG['cisco_ios']['Routing'],
        'Redundancy & BFD': [
            {'title': 'vPC status', 'command': 'show vpc', 'desc': 'Virtual Port-Channel peer health'},
            {'title': 'HSRP brief', 'command': 'show hsrp brief', 'desc': 'HSRP active/standby'},
            {'title': 'VRRP brief', 'command': 'show vrrp brief', 'desc': 'VRRP master/backup'},
            {'title': 'BFD neighbors', 'command': 'show bfd neighbors', 'desc': 'BFD session status'},
        ],
    },
}
