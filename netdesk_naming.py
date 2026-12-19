"""Device hostname extraction, date/time file naming, and organized log folder helpers."""
from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path

ANSI_RE = re.compile(r'\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-?]*[ -/]*[@-~]')

# Config/output hostname patterns across supported vendor families.
TEXT_PATTERNS = {
    'huawei': [r'(?m)^\s*sysname\s+"?([^\s"\r\n]+)"?\s*$'],
    'hp_comware': [r'(?m)^\s*sysname\s+"?([^\s"\r\n]+)"?\s*$'],
    'cisco_ios': [r'(?m)^\s*hostname\s+"?([^\s"\r\n]+)"?\s*$'],
    'cisco_nxos': [r'(?m)^\s*hostname\s+"?([^\s"\r\n]+)"?\s*$'],
    'cisco_xr': [r'(?m)^\s*hostname\s+"?([^\s"\r\n]+)"?\s*$'],
    'arista_eos': [r'(?m)^\s*hostname\s+"?([^\s"\r\n]+)"?\s*$'],
    'dell_os10': [r'(?m)^\s*hostname\s+"?([^\s"\r\n]+)"?\s*$'],
    'aruba_aoscx': [r'(?m)^\s*hostname\s+"?([^\s"\r\n]+)"?\s*$'],
    'hp_procurve': [r'(?m)^\s*hostname\s+"?([^\s"\r\n]+)"?\s*$'],
    'fortinet': [r'(?m)^\s*set\s+hostname\s+"([^"\r\n]+)"\s*$', r'(?m)^\s*set\s+hostname\s+([^\s"\r\n]+)\s*$'],
    'juniper_junos': [r'(?m)^\s*(?:set\s+system\s+)?host-name\s+"?([^";\s\r\n]+)"?\s*;?\s*$'],
    'vyos': [r'(?m)^\s*(?:set\s+system\s+)?host-name\s+\'?([^\';\s\r\n]+)\'?\s*$'],
    'ubiquiti_edgerouter': [r'(?m)^\s*(?:set\s+system\s+)?host-name\s+\'?([^\';\s\r\n]+)\'?\s*$'],
    'paloalto_panos': [r'(?m)^\s*hostname:\s*([^\s\r\n]+)\s*$', r'<hostname>\s*([^<\r\n]+?)\s*</hostname>'],
    'mikrotik_routeros': [
        r'(?m)^\s*name:\s+"?([^\s"\r\n]+)"?\s*$',
        r'(?m)/system\s+identity\s+set\s+name=(?:"([^"\r\n]+)"|([^\s\r\n]+))',
    ],
}

ALL_TEXT_PATTERNS = [
    r'(?m)^\s*sysname\s+"?([^\s"\r\n]+)"?\s*$',
    r'(?m)^\s*hostname\s+"?([^\s"\r\n]+)"?\s*$',
    r'(?m)^\s*set\s+hostname\s+"([^"\r\n]+)"\s*$',
    r'(?m)^\s*set\s+hostname\s+([^\s"\r\n]+)\s*$',
    r'(?m)^\s*(?:set\s+system\s+)?host-name\s+"?\'?([^"\';\s\r\n]+)"?\'?\s*;?\s*$',
    r'(?m)^\s*hostname:\s*([^\s\r\n]+)\s*$',
    r'<hostname>\s*([^<\r\n]+?)\s*</hostname>',
    r'(?m)/system\s+identity\s+set\s+name=(?:"([^"\r\n]+)"|([^\s\r\n]+))',
    r'(?m)^\s*name:\s+"?([^\s"\r\n]+)"?\s*$',
]

IGNORED_NAMES = {
    '', 'device', 'switch', 'router', 'hostname', 'sysname', 'name',
    'login', 'username', 'user', 'password', 'pass', 'error', 'invalid',
    'unknown', 'warning', 'info', 'none', 'null', 'localhost', 'console',
    'return', 'more', 'press', 'system',
}


def strip_ansi(text: str) -> str:
    text = ANSI_RE.sub('', text).replace('\r', '')
    while '\b' in text:
        new = re.sub(r'[^\n]?\x08', '', text)
        if new == text:
            break
        text = new
    return text


def sanitize_hostname(name: str | None, fallback: str = 'device', max_len: int = 80) -> str:
    """Return a filesystem-safe hostname segment."""
    raw = strip_ansi(str(name or '')).strip()
    cleaned = re.sub(r'[^A-Za-z0-9._-]+', '_', raw).strip('._-')
    cleaned = re.sub(r'_+', '_', cleaned)
    if not cleaned or cleaned in {'.', '..'} or '..' in cleaned:
        fb = re.sub(r'[^A-Za-z0-9._-]+', '_', str(fallback or '')).strip('._-')
        cleaned = fb if fb and fb not in {'.', '..'} else 'device'
    return cleaned[:max_len] or 'device'


def slug_label(value: str | None, fallback: str = 'run', max_len: int = 48) -> str:
    raw = re.sub(r'[^A-Za-z0-9._-]+', '-', str(value or '').strip()).strip('._-')
    raw = re.sub(r'-+', '-', raw)
    return (raw[:max_len].rstrip('-_.') or fallback)


def _is_valid_candidate(candidate: str | None) -> bool:
    if not candidate:
        return False
    value = candidate.strip().strip('"\'')
    if len(value) < 2 or len(value) > 80:
        return False
    if value.lower() in IGNORED_NAMES:
        return False
    if not re.search(r'[A-Za-z0-9]', value):
        return False
    # Reject bare numbers or IP-like tokens when looking for a real hostname in text
    if re.fullmatch(r'[\d.:]+', value):
        return False
    return True


def extract_hostname_from_text(text: str | None, platform: str | None = None) -> str | None:
    """Parse device hostname from vendor config/status output."""
    if not text:
        return None
    clean = strip_ansi(text)
    patterns = list(TEXT_PATTERNS.get(platform or '', []))
    for pat in ALL_TEXT_PATTERNS:
        if pat not in patterns:
            patterns.append(pat)
    for pat in patterns:
        for match in re.finditer(pat, clean):
            candidate = next((g for g in match.groups() if g), None)
            if _is_valid_candidate(candidate):
                return sanitize_hostname(candidate)
    return None


def extract_hostname_from_prompt(prompt: str | None) -> str | None:
    """Extract hostname from common CLI prompts across network vendors."""
    if not prompt:
        return None
    clean = strip_ansi(prompt).strip()
    if not clean:
        return None
    # Take last non-empty line in case banner text preceded the prompt.
    lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]
    if not lines:
        return None
    line = lines[-1]

    # Reject login/password prompts.
    if re.search(r'(?i)(?:username|user\s*name|login|password)\s*:?\s*$', line):
        return None

    # Huawei / Comware: <DC-FW-01>, [DC-FW-01], [~DC-FW-01-vlan10]
    m = re.fullmatch(r'[<\[]([~*+]?)([^\]<>]+?)(?:-[A-Za-z0-9_./]+)?[\]>]\s*[>#$%]?', line)
    if m and '@' not in m.group(2):
        # For Huawei [SYSNAME-GigabitEthernet...] or [SYSNAME], keep before sub-view only if known?
        inner = m.group(2).strip()
        full = re.fullmatch(r'[<\[]([~*+]?)([^\]<>]+?)[\]>]', line)
        if full:
            cand = full.group(2).strip()
            # If user-view <HOST> or sysview [HOST], prefer exact token.
            if line.startswith('<') or not re.search(r'-(?:vlan|ui|aaa|bgp|ospf|acl|ike|ipsec|diagnose|GigabitEthernet|XGE|100GE|Eth-Trunk)', cand, re.I):
                inner = cand
        if _is_valid_candidate(inner):
            return sanitize_hostname(inner)

    # MikroTik: [admin@CORE-R1] >
    m = re.match(r'^\[[^@\s]+@([^\]\s/]+)(?:\s*/[^\]]*)?\]\s*[>#]\s*$', line)
    if m and _is_valid_candidate(m.group(1)):
        return sanitize_hostname(m.group(1))

    # Cisco IOS XR: RP/0/RSP0/CPU0:CORE-XR-01#
    m = re.match(r'^(?:[A-Z0-9]+/\d+/[A-Z0-9]+/[A-Z0-9]+:)+([^\s(#>:]+)(?:\([^)]*\))?[>#$]\s*$', line)
    if m and _is_valid_candidate(m.group(1)):
        return sanitize_hostname(m.group(1))

    # Junos / VyOS / Linux: user@HOST> or user@HOST:~$
    m = re.match(r'^[^@\s]+@([^\s:#>$~]+)(?::[^#>$]*)?[>#$]\s*$', line)
    if m and _is_valid_candidate(m.group(1)):
        return sanitize_hostname(m.group(1))

    # FortiOS: FGT-DC-01 (root) #  or  FGT-DC-01 #
    # Cisco / Arista / Dell / Aruba / PAN-OS: CORE-SW-01(config)# or CORE-SW-01#
    m = re.match(r'^([^\s(#>$%]+)(?:\s*\([^)]*\))?\s*[>#$%]\s*$', line)
    if m and _is_valid_candidate(m.group(1)):
        return sanitize_hostname(m.group(1))

    return None


def detect_hostname(
    prompt: str | None = None,
    outputs: list[str] | tuple[str, ...] | None = None,
    fallback: str | None = None,
    platform: str | None = None,
) -> str:
    """Detect best device hostname: config/output -> prompt -> fallback -> 'device'."""
    for text in outputs or ():
        found = extract_hostname_from_text(text, platform=platform)
        if found:
            return found
    found = extract_hostname_from_prompt(prompt)
    if found:
        return found
    return sanitize_hostname(fallback, fallback='device')


def detect_real_hostname(
    prompt: str | None = None,
    outputs: list[str] | tuple[str, ...] | None = None,
    platform: str | None = None,
) -> str | None:
    """Return a detected hostname or None if no hostname was found (used for live serial logs)."""
    for text in outputs or ():
        found = extract_hostname_from_text(text, platform=platform)
        if found:
            return found
    return extract_hostname_from_prompt(prompt)


def file_timestamp(dt: datetime | None = None) -> str:
    return (dt or datetime.now()).strftime('%Y-%m-%d_%H-%M-%S')


def unique_path(path: Path) -> Path:
    """Return path if unused, otherwise append _2, _3, ... before suffix."""
    if not path.exists():
        return path
    stem = path.stem
    suffix = path.suffix
    parent = path.parent
    counter = 2
    while True:
        candidate = parent / f'{stem}_{counter}{suffix}'
        if not candidate.exists():
            return candidate
        counter += 1


def unique_dir(path: Path) -> Path:
    """Return directory path if unused, otherwise append _2, _3, ..."""
    if not path.exists():
        return path
    counter = 2
    while True:
        candidate = path.parent / f'{path.name}_{counter}'
        if not candidate.exists():
            return candidate
        counter += 1


def make_run_dir(base_dir: Path, label: str = '', dt: datetime | None = None) -> Path:
    """Create organized run directory: <base>/<YYYY-MM-DD>/<HH-MM-SS>_<label>/ with configs/ & devices/."""
    now = dt or datetime.now()
    day_dir = Path(base_dir) / now.strftime('%Y-%m-%d')
    day_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    clean_label = slug_label(label, fallback='collection')
    run_dir = day_dir / f'{now.strftime("%H-%M-%S")}_{clean_label}'
    if run_dir.exists():
        run_dir = unique_dir(run_dir)
    run_dir.mkdir(parents=True, mode=0o700)
    (run_dir / 'configs').mkdir(exist_ok=True, mode=0o700)
    (run_dir / 'devices').mkdir(exist_ok=True, mode=0o700)
    return run_dir


def discover_summaries(root: Path) -> list[Path]:
    """Find summary.json across both legacy flat runs and YYYY-MM-DD/<run>/ folders, newest first."""
    root = Path(root)
    if not root.exists():
        return []
    found: dict[Path, float] = {}
    for pattern in ('*/summary.json', '*/*/summary.json', '*/*/*/summary.json'):
        for path in root.glob(pattern):
            try:
                resolved = path.resolve()
                if resolved not in found and path.is_file():
                    found[resolved] = path.stat().st_mtime
            except OSError:
                continue
    return sorted(found.keys(), key=lambda p: (found[p], str(p)), reverse=True)


def rename_log_with_hostname(log_path: Path, platform: str | None = None, max_bytes: int = 32768) -> Path:
    """Inspect a finished serial log file and rename it to include the detected device hostname."""
    log_path = Path(log_path)
    if not log_path.is_file():
        return log_path
    try:
        size = log_path.stat().st_size
        with log_path.open('rb') as stream:
            head = stream.read(max_bytes)
            tail = b''
            if size > max_bytes:
                stream.seek(max(0, size - max_bytes))
                tail = stream.read(max_bytes)
    except OSError:
        return log_path

    head_text = head.decode('utf-8', errors='replace')
    tail_text = tail.decode('utf-8', errors='replace')
    hostname = extract_hostname_from_text(head_text + '\n' + tail_text, platform=platform)
    if not hostname:
        # Try prompts from tail backwards, then head.
        for line in reversed((tail_text or head_text).splitlines()):
            hostname = extract_hostname_from_prompt(line)
            if hostname:
                break
    if not hostname:
        return log_path

    name = log_path.name
    if name.startswith(hostname + '_') or name.startswith(hostname + '-'):
        return log_path
    target = unique_path(log_path.with_name(f'{hostname}_{name}'))
    try:
        shutil.move(str(log_path), str(target))
        return target
    except OSError:
        return log_path
