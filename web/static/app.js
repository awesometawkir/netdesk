(() => {
  'use strict';

  const THEMES = window.NETDESK_THEMES || {};
  const FONTS = window.NETDESK_FONTS || {};
  const PREFS_KEY = 'netdesk_studio_prefs_v1';
  const LAYOUT_KEY = 'netdesk_studio_console_layout_v1';
  const WS_NAMES = {
    ssh: 'SSH Collections',
    serial: 'Serial Workspace',
    consoles: 'Live Consoles',
    history: 'History & Diff',
    tools: 'Tools & Doctor',
  };

  const DEFAULT_PREFS = {
    termTheme: 'obsidian',
    termFont: 'cascadia',
    termFontSize: 18,
    termLineHeight: 1.14,
    termLetterSpacing: 0,
    termPadding: 12,
    termCursorStyle: 'block',
    termCursorBlink: true,
    copyOnSelect: false,
    liveSuggest: true,
    uiFontSize: 15.5,
  };

  function loadPrefs() {
    try {
      const saved = JSON.parse(localStorage.getItem(PREFS_KEY) || '{}');
      const p = { ...DEFAULT_PREFS, ...saved };
      if (!THEMES[p.termTheme]) p.termTheme = 'obsidian';
      if (!FONTS[p.termFont]) p.termFont = 'cascadia';
      p.termFontSize = Math.max(11, Math.min(28, Number(p.termFontSize) || 15));
      p.termLetterSpacing = Math.max(-0.5, Math.min(2.0, Number(p.termLetterSpacing) || 0));
      p.termPadding = [6, 12, 18].includes(Number(p.termPadding)) ? Number(p.termPadding) : 12;
      p.uiFontSize = Math.max(12, Math.min(20, Number(p.uiFontSize) || 14));
      return p;
    } catch {
      return { ...DEFAULT_PREFS };
    }
  }

  const prefs = loadPrefs();
  const state = {
    ws: 'ssh',
    themeCat: 'all',
    zen: false,
    broadcast: false,
    platforms: {},
    scenarios: {},
    presets: {},
    serialScenarios: {},
    serialPresets: {},
    catalog: {},
    packs: [],
    presetAdditions: {},
    dictionary: [],
    sshPrevGroupVal: '',
    serPrevGroupVal: '',
    storage: null,
    vault: [],
    sshConfig: [],
    bookmarks: [],
    sshGroups: [],
    openSshGroups: new Set(),
    bmMode: 'shared',
    bmCat: 'All',
    bmSub: 'All',
    suggestIndex: [],
    activeSuggestions: [],
    ports: [],
    // SSH workspace
    sshJobs: [],
    sshExcluded: new Set(),
    sshSelected: new Set(),
    sshActiveRun: null,
    sshResults: {},
    sshProgress: {},
    sshWs: null,
    cmdBuilderMode: 'visual',
    cmdQueue: [], // [{text, enabled}]
    cmdSuggestions: [],
    cmdSuggestIdx: -1,
    sshCat: 'All',
    sshSub: 'All',
    // Serial workspace
    serRows: [], // [{id, selected, port, baud, platform, preset, commands, username, password, status, detail, manual}]
    serDismissed: new Set(),
    serSelectedId: null,
    serSelectedPreset: 'serial_audit',
    serBuilderMode: 'visual',
    serQueue: [], // [{text, enabled}]
    serSuggestions: [],
    serSuggestIdx: -1,
    serCat: 'All',
    serSub: 'All',
    serActiveRun: null,
    serWs: null,
    // Drawer filters
    packCat: 'All',
    packSub: 'All',
    dictCat: 'All',
    dictSub: 'All',
    // Consoles workspace (xterm.js)
    tabs: [], // [{id, title, customTitle, color, root, activeSessionId, zoomed}]
    activeTabId: null,
    detachedCids: new Map(),
    dragTabId: null,
    panes: new Map(), // cid -> {cid, term, fit, search, ws, el, bodyEl, headEl, resizeObs, locked, disposed}
    tabStages: new Map(), // tabId -> {el, sig} (non-destructive mount)
    consolesMeta: new Map(),
    ctxPaneCid: null,
    ctxTabId: null,
    serialCollectCid: null,
    // History workspace
    histRuns: [],
    histSessionLogs: [],
    histFilter: 'all',
    histSelectedRuns: [], // paths
    histActivePath: '',
    histActiveFile: '',
    // Tools
    doctor: null,
    hotplug: null,
  };

  const $ = (id) => document.getElementById(id);

  function savePrefs() {
    try { localStorage.setItem(PREFS_KEY, JSON.stringify(prefs)); } catch {}
  }

  function esc(str) {
    return String(str ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  }

  function toast(msg, ms = 2600) {
    const t = $('toast');
    if (!t) return;
    t.textContent = msg;
    t.classList.remove('hidden');
    clearTimeout(toast._timer);
    toast._timer = setTimeout(() => t.classList.add('hidden'), ms);
  }

  function uid(prefix = 'id') {
    return `${prefix}${Math.random().toString(36).slice(2, 10)}${Date.now().toString(36).slice(-4)}`;
  }

  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.body && typeof opts.body === 'object' && !(opts.body instanceof FormData)) {
      headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(opts.body);
    }
    const res = await fetch(path, { credentials: 'same-origin', ...opts, headers });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
    return data;
  }

  function wsUrl(path) {
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    return `${proto}//${location.host}${path}`;
  }

  function ensureFontLoaded(fontKey) {
    const spec = FONTS[fontKey] || FONTS.cascadia;
    if (document.fonts && spec.loadFamily) {
      document.fonts.load(`14px "${spec.loadFamily}"`).catch(() => {});
    }
  }

  function applyThemeAndFont() {
    const theme = THEMES[prefs.termTheme] || THEMES.obsidian;
    const font = FONTS[prefs.termFont] || FONTS.cascadia;
    const c = theme.chrome;
    const root = document.documentElement.style;
    root.setProperty('--studio-bg', c.bg);
    root.setProperty('--studio-bar', c.bar);
    root.setProperty('--studio-pane-head', c.paneHead);
    root.setProperty('--studio-surface', c.surface);
    root.setProperty('--studio-surface-2', c.surface2);
    root.setProperty('--studio-border', c.border);
    root.setProperty('--studio-border-strong', c.borderStrong);
    root.setProperty('--studio-text', c.text);
    root.setProperty('--studio-text-strong', c.textStrong);
    root.setProperty('--studio-muted', c.muted);
    root.setProperty('--studio-accent', c.accent);
    root.setProperty('--studio-accent-soft', c.accentSoft);
    root.setProperty('--studio-hover', c.hover);
    root.setProperty('--studio-tab-active', c.tabActive);
    root.setProperty('--studio-shadow', c.shadow);
    root.setProperty('--term-padding', `${prefs.termPadding}px`);
    root.setProperty('--font-mono', font.stack);
    document.body.classList.toggle('studio-dark', Boolean(c.dark));
    document.body.classList.toggle('studio-light', !c.dark);

    $('activeThemeName').textContent = theme.label;
    $('statusThemeBtn').textContent = theme.label;
    $('activeFontName').textContent = font.label;
    $('termFontSizeVal').textContent = `${prefs.termFontSize}px`;
    $('termFontSizeSlider').value = prefs.termFontSize;
    $('termResetBtn').textContent = prefs.termFontSize;
    $('termLetterSpacingVal').textContent = `${prefs.termLetterSpacing}px`;
    $('termLetterSpacingSlider').value = prefs.termLetterSpacing;
    $('cursorBlinkCheck').checked = Boolean(prefs.termCursorBlink);
    $('copyOnSelectCheck').checked = Boolean(prefs.copyOnSelect);
    if ($('liveSuggestCheck')) $('liveSuggestCheck').checked = Boolean(prefs.liveSuggest);
    if ($('statusSuggestBtn')) $('statusSuggestBtn').textContent = prefs.liveSuggest ? 'Suggest: ON' : 'Suggest: OFF';
    if (!prefs.liveSuggest && $('liveSuggestBar')) $('liveSuggestBar').classList.add('hidden');

    const uiSz = Math.max(12, Math.min(20, Number(prefs.uiFontSize) || 14));
    prefs.uiFontSize = uiSz;
    root.setProperty('--ui-font-size', `${uiSz}px`);
    root.setProperty('--ui-scale', String((uiSz / 14).toFixed(3)));
    if ($('uiFontSizeVal')) $('uiFontSizeVal').textContent = `${uiSz}px`;
    if ($('uiFontSizeSlider')) $('uiFontSizeSlider').value = uiSz;
    if ($('uiResetBtn')) $('uiResetBtn').textContent = String(uiSz);
    if ($('statusUiSizeLabel')) $('statusUiSizeLabel').textContent = `${uiSz}px`;
    if ($('uiSizePresets')) {
      $('uiSizePresets').querySelectorAll('[data-ui-size]').forEach((b) => {
        b.classList.toggle('active', Number(b.dataset.uiSize) === uiSz);
      });
    }

    document.querySelectorAll('[data-term-lh]').forEach((b) => b.classList.toggle('active', Number(b.dataset.termLh) === Number(prefs.termLineHeight)));
    document.querySelectorAll('[data-term-pad]').forEach((b) => b.classList.toggle('active', Number(b.dataset.termPad) === Number(prefs.termPadding)));
    document.querySelectorAll('[data-cursor]').forEach((b) => b.classList.toggle('active', b.dataset.cursor === prefs.termCursorStyle));

    ensureFontLoaded(prefs.termFont);
    state.panes.forEach((pane) => {
      if (pane.disposed) return;
      pane.term.options.theme = theme.term;
      pane.term.options.fontFamily = font.stack;
      pane.term.options.fontSize = prefs.termFontSize;
      pane.term.options.lineHeight = prefs.termLineHeight;
      pane.term.options.letterSpacing = prefs.termLetterSpacing;
      pane.term.options.cursorStyle = prefs.termCursorStyle;
      pane.term.options.cursorBlink = Boolean(prefs.termCursorBlink);
      try { pane.fit.fit(); } catch {}
    });
    renderSettingsPickers();
    savePrefs();
  }

  function renderSettingsPickers() {
    const grid = $('termThemeGrid');
    grid.innerHTML = '';
    Object.entries(THEMES).forEach(([key, info]) => {
      if (state.themeCat !== 'all' && info.category !== state.themeCat) return;
      const btn = document.createElement('button');
      btn.className = `theme-swatch-card ${prefs.termTheme === key ? 'active' : ''}`;
      btn.innerHTML = `<span class="swatch-dot" style="background:${info.term.background};box-shadow:inset 0 0 0 3px ${info.chrome.accent}"></span><span>${esc(info.label)}</span>`;
      btn.onclick = () => { prefs.termTheme = key; applyThemeAndFont(); };
      grid.appendChild(btn);
    });

    const fontList = $('termFontList');
    fontList.innerHTML = '';
    Object.entries(FONTS).forEach(([key, info]) => {
      const btn = document.createElement('button');
      btn.className = `font-row-btn ${prefs.termFont === key ? 'active' : ''}`;
      btn.innerHTML = `<span style="font-family:${info.stack};font-size:12px">${esc(info.label)}</span><span class="font-tag">${esc(info.tag)}</span>`;
      btn.onclick = () => { prefs.termFont = key; applyThemeAndFont(); };
      fontList.appendChild(btn);
    });
  }

  function switchWorkspace(ws) {
    if (!WS_NAMES[ws]) return;
    state.ws = ws;
    document.querySelectorAll('.workspace-view').forEach((v) => v.classList.toggle('active', v.id === `ws-${ws}`));
    document.querySelectorAll('.mode-btn').forEach((b) => b.classList.toggle('active', b.dataset.ws === ws));
    $('workspaceNavLabel').textContent = WS_NAMES[ws];
    closeAllDropdowns();
    if (ws === 'consoles') {
      setTimeout(() => refitActiveTab(), 30);
    } else {
      hideLiveSuggestions();
      if (ws === 'history') {
        loadHistory();
      } else if (ws === 'tools') {
        loadTools();
      } else if (ws === 'serial') {
        refreshPorts();
        renderSerialQueue();
        renderCatalogBrowser('serial');
      }
    }
  }

  function closeAllDropdowns() {
    $('workspaceDropdown').classList.add('hidden');
    $('tabDropdownMenu').classList.add('hidden');
    $('newConsoleMenu').classList.add('hidden');
    $('termContextMenu').classList.add('hidden');
    $('tabContextMenu').classList.add('hidden');
    $('cmdSuggestMenu').classList.add('hidden');
    const ss = $('serSuggestMenu');
    if (ss) ss.classList.add('hidden');
  }

  function updateVaultUi() {
    $('statusVault').textContent = `Vault: ${state.vault.length} group${state.vault.length === 1 ? '' : 's'}`;
    const dl = $('vaultGroupList');
    dl.innerHTML = state.vault.map((g) => `<option value="${esc(g.name)}">${esc(g.username)}</option>`).join('');
    const list = $('toolsVaultList');
    if (list) {
      if (!state.vault.length) {
        list.innerHTML = '<div class="muted-text">No active logins in memory.</div>';
      } else {
        list.innerHTML = state.vault.map((g) => `
          <div class="compact-item">
            <span><strong>${esc(g.name)}</strong> · <span class="mono muted-text">${esc(g.username)}</span></span>
            <button class="mini-pill danger-pill" data-del-vault="${esc(g.name)}">Clear</button>
          </div>
        `).join('');
        list.querySelectorAll('[data-del-vault]').forEach((b) => {
          b.onclick = async () => {
            const res = await api(`/api/vault/${encodeURIComponent(b.dataset.delVault)}`, { method: 'DELETE' });
            state.vault = res.vault || [];
            updateVaultUi();
            renderSshTable();
          };
        });
      }
    }
  }

  function populatePlatformSelect(sel, selected = 'huawei') {
    const prev = sel.value || selected;
    sel.innerHTML = Object.entries(state.platforms).map(([k, label]) => `<option value="${esc(k)}">${esc(label)}</option>`).join('');
    if (state.platforms[prev]) sel.value = prev;
  }

  function populateSshPresetSelect(sel, platform, includeCustom = true) {
    const vendor = state.presets[platform] || {};
    const prev = sel.value;
    let html = Object.keys(vendor).map((k) => `<option value="${esc(k)}">${esc(k)} — ${esc(state.scenarios[k] || k)}</option>`).join('');
    const packs = state.packs.filter((p) => (p.platform === platform || p.platform === 'all') && (p.scope === 'both' || p.scope === 'ssh' || !p.scope));
    if (packs.length) {
      html += `<optgroup label="Saved Command Packs &amp; Groups">` + packs.map((p) => `<option value="pack:${esc(p.id)}">${esc(p.name)} (${p.commands.length})${p.platform === 'all' ? ' · All' : ''}</option>`).join('') + `</optgroup>`;
    }
    if (includeCustom) html += `<option value="custom">custom — Command Builder</option>`;
    sel.innerHTML = html;
    if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;
  }

  function resolveCommands(platform, presetVal) {
    if (presetVal.startsWith('pack:')) {
      const pid = presetVal.slice(5);
      const pack = state.packs.find((p) => p.id === pid);
      return pack ? [...pack.commands] : [];
    }
    if (presetVal === 'custom') {
      return getBuilderCommands();
    }
    const base = [...((state.serialPresets[platform] || {})[presetVal] || (state.presets[platform] || {})[presetVal] || [])];
    const platAdd = (state.presetAdditions[platform] || {})[presetVal] || [];
    const allAdd = (state.presetAdditions.all || {})[presetVal] || [];
    const seen = new Set(base);
    [...platAdd, ...allAdd].forEach((c) => {
      if (c && !seen.has(c)) {
        seen.add(c);
        base.push(c);
      }
    });
    return base;
  }

  // ---- Command Collection Builder ----
  function getBuilderCommands() {
    if (state.cmdBuilderMode === 'raw') {
      return $('cmdRawText').value.split('\n').map((s) => s.trim()).filter((s) => s && !s.startsWith('#'));
    }
    return state.cmdQueue.filter((item) => item.enabled && item.text.trim()).map((item) => item.text.trim());
  }

  function setBuilderCommands(cmds) {
    state.cmdQueue = (cmds || []).map((t) => ({ text: String(t), enabled: true }));
    $('cmdRawText').value = (cmds || []).join('\n');
    renderCmdQueue();
  }

  function renderCmdQueue() {
    const list = $('cmdQueueList');
    if (!state.cmdQueue.length) {
      list.innerHTML = '<div class="muted-pad">No commands yet. Pick a preset above or type a command to add.</div>';
      return;
    }
    list.innerHTML = state.cmdQueue.map((item, idx) => `
      <div class="cmd-row ${item.enabled ? '' : 'disabled'}" data-idx="${idx}">
        <input type="checkbox" ${item.enabled ? 'checked' : ''} data-act="toggle" title="Include/exclude command" />
        <span class="cmd-row-text" title="${esc(item.text)}">${esc(item.text)}</span>
        <button class="cmd-act togrp" data-act="togrp" title="Save command to selected group">+Grp</button>
        <button class="cmd-act" data-act="up" title="Move up">↑</button>
        <button class="cmd-act" data-act="down" title="Move down">↓</button>
        <button class="cmd-act del" data-act="del" title="Remove">×</button>
      </div>
    `).join('');
    list.querySelectorAll('.cmd-row').forEach((row) => {
      const idx = Number(row.dataset.idx);
      row.querySelector('[data-act="toggle"]').onchange = (e) => { state.cmdQueue[idx].enabled = e.target.checked; syncRawFromQueue(); renderCmdQueue(); };
      row.querySelector('[data-act="togrp"]').onclick = () => saveCommandToSelectedGroup(state.cmdQueue[idx].text, false);
      row.querySelector('[data-act="up"]').onclick = () => { if (idx > 0) { [state.cmdQueue[idx - 1], state.cmdQueue[idx]] = [state.cmdQueue[idx], state.cmdQueue[idx - 1]]; syncRawFromQueue(); renderCmdQueue(); } };
      row.querySelector('[data-act="down"]').onclick = () => { if (idx < state.cmdQueue.length - 1) { [state.cmdQueue[idx + 1], state.cmdQueue[idx]] = [state.cmdQueue[idx], state.cmdQueue[idx + 1]]; syncRawFromQueue(); renderCmdQueue(); } };
      row.querySelector('[data-act="del"]').onclick = () => { state.cmdQueue.splice(idx, 1); syncRawFromQueue(); renderCmdQueue(); };
    });
  }

  function syncRawFromQueue() {
    $('cmdRawText').value = state.cmdQueue.filter((c) => c.enabled).map((c) => c.text).join('\n');
  }

  function addCommandToQueue(cmdText, opts = {}) {
    const clean = (cmdText || $('cmdAddInput').value).trim();
    if (!clean) return;
    if (!state.cmdQueue.some((c) => c.text === clean)) {
      state.cmdQueue.push({ text: clean, enabled: true });
      syncRawFromQueue();
      renderCmdQueue();
    }
    $('cmdAddInput').value = '';
    $('cmdSuggestMenu').classList.add('hidden');
    if (!opts.skipGroup) {
      const tgt = $('cmdTargetGroup') ? $('cmdTargetGroup').value : '';
      if (tgt && tgt !== '__new__') saveCommandToSelectedGroup(clean, false);
    }
  }

  let suggestTimer = null;
  async function loadSuggestions(text) {
    try {
      const res = await api('/api/commands/suggest', {
        method: 'POST',
        body: { text, platform: $('cmdBuilderPlatform').value || 'huawei' },
      });
      state.cmdSuggestions = res.suggestions || [];
      state.cmdSuggestIdx = -1;
      renderSuggestions();
    } catch {}
  }

  function renderSuggestions() {
    const menu = $('cmdSuggestMenu');
    if (!state.cmdSuggestions.length) {
      menu.classList.add('hidden');
      return;
    }
    menu.innerHTML = state.cmdSuggestions.map((s, i) => `
      <div class="ac-item ${i === state.cmdSuggestIdx ? 'active' : ''}" data-cmd="${esc(s.command)}">
        <span class="ac-cmd">${esc(s.command)}</span>
        <span class="ac-cat">${esc(s.category)}</span>
      </div>
    `).join('');
    menu.classList.remove('hidden');
    menu.querySelectorAll('.ac-item').forEach((el) => {
      el.onmousedown = (e) => { e.preventDefault(); addCommandToQueue(el.dataset.cmd); };
    });
  }

  // ---- SSH Collections Workspace ----
  let targetPreviewTimer = null;
  function updateTargetPreview() {
    clearTimeout(targetPreviewTimer);
    const text = $('sshTargets').value.trim();
    if (!text) { $('sshTargetPreview').textContent = ''; return; }
    targetPreviewTimer = setTimeout(async () => {
      try {
        const res = await api('/api/targets/parse', { method: 'POST', body: { text } });
        $('sshTargetPreview').textContent = `${res.count} target${res.count === 1 ? '' : 's'}`;
      } catch (e) {
        $('sshTargetPreview').textContent = e.message;
      }
    }, 220);
  }

  async function addSshTargets() {
    const text = $('sshTargets').value.trim();
    if (!text) { toast('Enter an IP, range, or CIDR subnet first.'); return; }
    const platform = $('sshPlatform').value || 'huawei';
    const port = Math.max(1, Math.min(65535, Number($('sshPort').value) || 22));
    const scenario = $('sshScenario').value.trim() || `Range ${new Set(state.sshJobs.map((j) => j.scenario)).size + 1}`;
    const preset = $('sshPreset').value || 'quick';
    const group = $('sshLoginGroup').value.trim() || scenario;
    const username = $('sshUsername').value.trim();
    const password = $('sshPassword').value;

    try {
      const parsed = await api('/api/targets/parse', { method: 'POST', body: { text } });
      const commands = resolveCommands(platform, preset);
      if (!commands.length) { toast('Add at least one command in the Command Builder.'); return; }
      if (Boolean(username) !== Boolean(password)) { toast('Enter both username and password, or leave both blank.'); return; }
      if (username && password) {
        const vr = await api('/api/vault', { method: 'POST', body: { name: group, username, password } });
        state.vault = vr.vault || [];
        updateVaultUi();
      }
      let added = 0;
      const existing = new Set(state.sshJobs.map((j) => `${j.scenario}|${j.device.ip}|${j.device.port}`));
      for (const ip of parsed.targets) {
        const key = `${scenario}|${ip}|${port}`;
        if (existing.has(key)) continue;
        state.sshJobs.push({
          id: uid('j'),
          scenario,
          device: { name: ip, ip, device_type: platform, port },
          credential_group: group,
          preset: preset.startsWith('pack:') ? 'custom' : preset,
          commands: [...commands],
        });
        existing.add(key);
        added++;
      }
      $('sshTargets').value = '';
      $('sshTargetPreview').textContent = '';
      $('sshPassword').value = '';
      $('sshResultBanner').classList.add('hidden');
      renderSshTable();
      toast(added ? `Added ${added} device(s) to ${scenario}.` : 'All listed targets already exist in that scenario.');
    } catch (e) {
      toast(e.message, 3600);
    }
  }

  function tickedSshJobs() {
    return state.sshJobs.filter((j) => !state.sshExcluded.has(j.id));
  }

  function statusBadgeHtml(st, detail = '') {
    const labels = {
      planned: 'Planned', waiting: 'Queued', connecting: 'Connecting…', running: 'Running',
      ok: 'Done ✓', command_error: 'Cmd Error', authentication_failed: 'Auth Failed',
      timeout: 'Timed Out', cancelled: 'Stopped', failed: 'Failed',
    };
    const cls = st || 'planned';
    return `<span class="status-badge ${esc(cls)}" title="${esc(detail || st)}">${esc(labels[cls] || cls)}</span>`;
  }

  function renderSshTable() {
    const body = $('sshTableBody');
    const empty = $('sshEmptyState');
    empty.classList.toggle('hidden', state.sshJobs.length > 0);
    const vaultMap = new Map(state.vault.map((g) => [g.name, g.username]));
    const isRunning = state.sshActiveRun && state.sshActiveRun.status === 'running';

    body.innerHTML = state.sshJobs.map((job) => {
      const checked = !state.sshExcluded.has(job.id);
      const sel = state.sshSelected.has(job.id);
      const loginUser = vaultMap.get(job.credential_group);
      const prog = state.sshProgress[job.id] || {};
      const res = state.sshResults[job.id] || {};
      const st = res.status || prog.status || 'planned';
      const detail = res.error || prog.detail || '';
      const hostDisp = res.detected_hostname ? `${res.detected_hostname}<div class="mono muted-text">${esc(job.device.ip)}:${job.device.port}</div>` : `<span class="mono">${esc(job.device.ip)}:${job.device.port}</span>`;
      return `
        <tr class="${sel ? 'selected' : ''}" data-jid="${esc(job.id)}">
          <td><input type="checkbox" data-act="tick" ${checked ? 'checked' : ''} /></td>
          <td>${esc(job.scenario)}</td>
          <td>${hostDisp}</td>
          <td><span class="mono">${esc(job.device.device_type)}</span></td>
          <td title="${esc(job.commands.join('\n'))}">${esc(job.preset)} · ${job.commands.length}</td>
          <td>${loginUser ? `<span class="status-badge ok">${esc(loginUser)}</span>` : `<span class="status-badge authentication_failed">Needs login</span>`} <button class="pane-mini-btn" data-act="setlogin" title="Set unique username &amp; password for this device">Set</button></td>
          <td>${statusBadgeHtml(st, detail)}</td>
          <td>
            <div style="display:flex;gap:4px">
              <button class="pane-mini-btn" data-act="ssh" title="Open live SSH console">SSH</button>
              ${isRunning && !['ok', 'failed', 'timeout', 'cancelled', 'authentication_failed', 'command_error'].includes(st) ? `<button class="pane-mini-btn" data-act="cancel" title="Stop only this device">Stop</button>` : ''}
            </div>
          </td>
        </tr>
      `;
    }).join('');

    body.querySelectorAll('tr').forEach((tr) => {
      const jid = tr.dataset.jid;
      const job = state.sshJobs.find((j) => j.id === jid);
      tr.onclick = (e) => {
        if (e.target.tagName === 'INPUT' || e.target.tagName === 'BUTTON') return;
        if (e.ctrlKey || e.metaKey) {
          if (state.sshSelected.has(jid)) state.sshSelected.delete(jid); else state.sshSelected.add(jid);
        } else {
          state.sshSelected = new Set([jid]);
        }
        if (job) {
          $('cmdBuilderTarget').textContent = `Selected: ${job.device.ip} (${state.sshSelected.size})`;
          $('cmdBuilderPlatform').value = job.device.device_type;
          populateSshPresetSelect($('cmdBuilderPreset'), job.device.device_type, false);
          renderQuickPresetChips();
          populateTargetGroupSelect(false);
          setBuilderCommands(job.commands);
        }
        renderSshTable();
      };
      tr.querySelector('[data-act="tick"]').onchange = (e) => {
        if (e.target.checked) state.sshExcluded.delete(jid); else state.sshExcluded.add(jid);
        updateSshCounts();
      };
      tr.querySelector('[data-act="ssh"]').onclick = () => {
        const user = vaultMap.get(job.credential_group) || '';
        openSshConsole({ host: job.device.ip, user, port: job.device.port, log: false });
      };
      const setLoginBtn = tr.querySelector('[data-act="setlogin"]');
      if (setLoginBtn) {
        setLoginBtn.onclick = async () => {
          const curUser = vaultMap.get(job.credential_group) || '';
          const u = window.prompt(`Username for ${job.device.ip}:`, curUser);
          if (!u || !u.trim()) return;
          const pw = window.prompt(`Password for ${u.trim()}@${job.device.ip} (kept in RAM only):`, '');
          if (!pw) return;
          const grp = `dev:${job.device.ip}`;
          try {
            const res = await api('/api/vault', { method: 'POST', body: { group: grp, username: u.trim(), password: pw } });
            state.vault = res.vault || state.vault;
            job.credential_group = grp;
            updateVaultUi();
            renderSshTable();
            toast(`Assigned login "${u.trim()}" to ${job.device.ip} (RAM only).`);
          } catch (err) { toast(err.message); }
        };
      }
      const cancelBtn = tr.querySelector('[data-act="cancel"]');
      if (cancelBtn) {
        cancelBtn.onclick = () => api(`/api/runs/${encodeURIComponent(state.sshActiveRun.id)}/cancel/${encodeURIComponent(jid)}`, { method: 'POST' });
      }
    });
    updateSshCounts();
  }

  function updateSshCounts() {
    const ticked = tickedSshJobs().length;
    const isRunning = state.sshActiveRun && state.sshActiveRun.status === 'running';
    $('sshCountLabel').textContent = `${ticked} of ${state.sshJobs.length} devices ticked`;
    $('sshCollectBtn').textContent = `Collect ${ticked} Device${ticked === 1 ? '' : 's'}`;
    $('sshCollectBtn').disabled = isRunning || ticked === 0;
    $('sshStopAllBtn').classList.toggle('hidden', !isRunning);
  }

  async function startSshRun(customJobs = null) {
    const jobs = customJobs || tickedSshJobs();
    if (!jobs.length) { toast('Tick at least one device first.'); return; }
    try {
      const payload = {
        jobs,
        workers: Number($('sshWorkers').value) || 4,
        timeout: Number($('sshTimeout').value) || 1200,
        diagnostic_timeout: Number($('sshDiagTimeout').value) || 7200,
        idle_timeout: Number($('sshIdleTimeout').value),
        strict_host_keys: $('sshStrictHostKeys').checked,
        run_name: $('sshRunName').value.trim(),
      };
      const res = await api('/api/ssh/runs', { method: 'POST', body: payload });
      state.sshActiveRun = res.run;
      state.sshResults = {};
      state.sshProgress = {};
      $('sshResultBanner').classList.add('hidden');
      $('sshProgressFill').style.width = '0%';
      $('sshProgressLabel').textContent = `0 / ${jobs.length}`;
      renderSshTable();
      attachRunWs('ssh', res.run.id);
      toast(`Started SSH collection (${jobs.length} device${jobs.length === 1 ? '' : 's'}).`);
    } catch (e) {
      toast(e.message, 4000);
    }
  }

  function attachRunWs(kind, runId) {
    const key = kind === 'ssh' ? 'sshWs' : 'serWs';
    if (state[key]) { try { state[key].close(); } catch {} }
    const ws = new WebSocket(wsUrl(`/ws/runs/${encodeURIComponent(runId)}`));
    state[key] = ws;
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.run) applyRunUpdate(kind, msg.run, msg.type === 'done');
      } catch {}
    };
  }

  function applyRunUpdate(kind, run, finished = false) {
    const pct = run.total ? Math.round((run.done / run.total) * 100) : 0;
    if (kind === 'ssh') {
      state.sshActiveRun = run;
      state.sshResults = run.results || {};
      state.sshProgress = run.progress || {};
      $('sshProgressFill').style.width = `${pct}%`;
      $('sshProgressLabel').textContent = `${run.done}/${run.total} (${run.ok} OK)`;
      $('sshActivity').textContent = (run.activity || []).join('\n') || 'Running…';
      $('sshActivity').scrollTop = $('sshActivity').scrollHeight;
      renderSshTable();
      if (finished || run.status !== 'running') {
        const banner = $('sshResultBanner');
        banner.classList.remove('hidden');
        banner.classList.toggle('warn', run.failed > 0 || run.status !== 'complete');
        $('sshResultText').textContent = `Finished (${run.status}): ${run.ok}/${run.total} OK` + (run.failed ? ` · ${run.failed} failed` : '');
        $('sshRetryFailedBtn').classList.toggle('hidden', run.failed === 0);
        // Untick successful devices so next run doesn't repeat them accidentally.
        Object.entries(run.results || {}).forEach(([jid, r]) => {
          if (r.status === 'ok') state.sshExcluded.add(jid);
        });
        renderSshTable();
      }
    } else {
      state.serActiveRun = run;
      $('serProgressFill').style.width = `${pct}%`;
      $('serProgressLabel').textContent = `${run.done}/${run.total} (${run.ok} OK)`;
      $('serActivity').textContent = (run.activity || []).join('\n') || 'Running…';
      $('serActivity').scrollTop = $('serActivity').scrollHeight;
      Object.entries(run.results || {}).forEach(([port, r]) => {
        const row = state.serRows.find((x) => x.port === port);
        if (row) { row.status = r.status; row.detail = r.error || r.detected_hostname || ''; }
      });
      Object.entries(run.progress || {}).forEach(([port, p]) => {
        const row = state.serRows.find((x) => x.port === port);
        if (row && !run.results[port]) { row.status = p.status; row.detail = p.detail || ''; }
      });
      renderSerialTable();
      $('serStopBtn').classList.toggle('hidden', run.status !== 'running');
      $('serCollectBtn').disabled = run.status === 'running' || state.serRows.filter((r) => r.selected).length === 0;
      if (finished || run.status !== 'running') {
        const banner = $('serResultBanner');
        banner.classList.remove('hidden');
        banner.classList.toggle('warn', run.failed > 0 || run.status !== 'complete');
        $('serResultText').textContent = `Serial run finished (${run.status}): ${run.ok}/${run.total} OK` + (run.failed ? ` · ${run.failed} failed` : '');
      }
    }
    updateRunStatusPill();
  }

  function updateRunStatusPill() {
    const pill = $('statusRunPill');
    const active = [state.sshActiveRun, state.serActiveRun].find((r) => r && r.status === 'running');
    if (active) {
      pill.textContent = `${active.kind.toUpperCase()}: ${active.done}/${active.total}`;
      pill.classList.remove('hidden');
    } else {
      pill.classList.add('hidden');
    }
  }

  // ---- Serial Workspace ----
  async function refreshPorts() {
    try {
      const res = await api('/api/serial/ports');
      state.ports = res.ports || [];
      $('statusUsb').textContent = `USB: ${state.ports.length}`;
      $('serDetectedBadge').textContent = `${state.ports.length} USB adapter${state.ports.length === 1 ? '' : 's'} detected`;

      // Update quick selectors without resetting user focus
      for (const id of ['serQuickPort', 'qcSerPort']) {
        const sel = $(id);
        if (!sel || document.activeElement === sel) continue;
        const prev = sel.value;
        sel.innerHTML = state.ports.length
          ? state.ports.map((p) => `<option value="${esc(p.device)}">${esc(p.name)}${p.description ? ' — ' + esc(p.description) : ''}</option>`).join('')
          : '<option value="">No USB adapters detected</option>';
        if (state.ports.some((p) => p.device === prev)) sel.value = prev;
      }

      // Auto-populate detected adapters into serial collection table without clobbering edits
      const pluggedSet = new Set(state.ports.map((p) => p.device));
      state.serDismissed.forEach((p) => { if (!pluggedSet.has(p)) state.serDismissed.delete(p); });
      const existing = new Set(state.serRows.map((r) => r.port));
      let added = false;
      for (const p of state.ports) {
        if (!existing.has(p.device) && !state.serDismissed.has(p.device)) {
          state.serRows.push({
            id: uid('sr'), selected: true, port: p.device, baud: p.suggested_baud || 9600,
            platform: 'huawei', preset: 'serial_audit', commands: null,
            username: '', password: '', status: 'planned', detail: p.description || '', manual: false,
          });
          added = true;
        }
      }
      if (added || !$('serTableBody').children.length) {
        // Avoid re-rendering while user is typing inside the serial table
        if (!$('serTableBody').contains(document.activeElement)) {
          renderSerialTable();
        }
      }
    } catch {}
  }

  function populateSerialPresetSelect(sel, platform, includeCustom = true) {
    const pre = Object.entries(state.serialScenarios).map(([k, label]) => `<option value="${esc(k)}">★ ${esc(label)}</option>`).join('');
    const std = Object.keys(state.presets[platform] || {}).map((k) => `<option value="${esc(k)}">${esc(k)} — ${esc(state.scenarios[k] || k)}</option>`).join('');
    const packs = state.packs.filter((p) => (p.platform === platform || p.platform === 'all') && (p.scope === 'both' || p.scope === 'serial' || !p.scope));
    const pHtml = packs.length ? `<optgroup label="Saved Command Packs &amp; Groups">` + packs.map((p) => `<option value="pack:${esc(p.id)}">${esc(p.name)} (${p.commands.length})${p.platform === 'all' ? ' · All' : ''}</option>`).join('') + `</optgroup>` : '';
    const customHtml = includeCustom ? `<option value="custom">custom — Serial Builder</option>` : '';
    const prev = sel.value;
    sel.innerHTML = `<optgroup label="Serial Pre-Built Menu">${pre}</optgroup><optgroup label="Standard Presets">${std}</optgroup>${pHtml}${customHtml}`;
    if ([...sel.options].some((o) => o.value === prev)) sel.value = prev;
  }

  function serialPresetOptionsHtml(platform, current) {
    const pre = Object.entries(state.serialScenarios).map(([k, label]) => `<option value="${esc(k)}" ${current === k ? 'selected' : ''}>★ ${esc(label)}</option>`).join('');
    const std = Object.keys(state.presets[platform] || {}).map((k) => `<option value="${esc(k)}" ${current === k ? 'selected' : ''}>${esc(k)} — ${esc(state.scenarios[k] || k)}</option>`).join('');
    const packs = state.packs.filter((p) => (p.platform === platform || p.platform === 'all') && (p.scope === 'both' || p.scope === 'serial' || !p.scope));
    const pHtml = packs.length ? `<optgroup label="Saved Command Packs &amp; Groups">` + packs.map((p) => `<option value="pack:${esc(p.id)}" ${current === 'pack:' + p.id ? 'selected' : ''}>${esc(p.name)}${p.platform === 'all' ? ' · All' : ''}</option>`).join('') + `</optgroup>` : '';
    return `<optgroup label="Serial Pre-Built Menu">${pre}</optgroup><optgroup label="Standard Presets">${std}</optgroup>${pHtml}<option value="custom" ${current === 'custom' ? 'selected' : ''}>custom — Builder Queue</option>`;
  }

  function getSerialBuilderCommands() {
    if (state.serBuilderMode === 'raw') {
      return $('serRawText').value.split('\n').map((s) => s.trim()).filter((s) => s && !s.startsWith('#'));
    }
    return state.serQueue.filter((item) => item.enabled && item.text.trim()).map((item) => item.text.trim());
  }

  function setSerialBuilderCommands(cmds) {
    state.serQueue = (cmds || []).map((t) => ({ text: String(t), enabled: true }));
    $('serRawText').value = (cmds || []).join('\n');
    renderSerialQueue();
  }

  function syncSerRawFromQueue() {
    $('serRawText').value = state.serQueue.filter((c) => c.enabled).map((c) => c.text).join('\n');
  }

  function renderSerialQueue() {
    const list = $('serQueueList');
    if (!list) return;
    if (!state.serQueue.length) {
      list.innerHTML = '<div class="muted-pad">No commands yet. Pick a preset above, add custom command, or switch to Catalog.</div>';
      return;
    }
    list.innerHTML = state.serQueue.map((item, idx) => `
      <div class="cmd-row ${item.enabled ? '' : 'disabled'}" data-idx="${idx}">
        <input type="checkbox" ${item.enabled ? 'checked' : ''} data-act="toggle" />
        <span class="cmd-row-text" title="${esc(item.text)}">${esc(item.text)}</span>
        <button class="cmd-act togrp" data-act="togrp" title="Save command to selected group">+Grp</button>
        <button class="cmd-act" data-act="up">↑</button>
        <button class="cmd-act" data-act="down">↓</button>
        <button class="cmd-act del" data-act="del">×</button>
      </div>
    `).join('');
    list.querySelectorAll('.cmd-row').forEach((row) => {
      const idx = Number(row.dataset.idx);
      row.querySelector('[data-act="toggle"]').onchange = (e) => { state.serQueue[idx].enabled = e.target.checked; syncSerRawFromQueue(); renderSerialQueue(); };
      row.querySelector('[data-act="togrp"]').onclick = () => saveCommandToSelectedGroup(state.serQueue[idx].text, true);
      row.querySelector('[data-act="up"]').onclick = () => { if (idx > 0) { [state.serQueue[idx - 1], state.serQueue[idx]] = [state.serQueue[idx], state.serQueue[idx - 1]]; syncSerRawFromQueue(); renderSerialQueue(); } };
      row.querySelector('[data-act="down"]').onclick = () => { if (idx < state.serQueue.length - 1) { [state.serQueue[idx + 1], state.serQueue[idx]] = [state.serQueue[idx], state.serQueue[idx + 1]]; syncSerRawFromQueue(); renderSerialQueue(); } };
      row.querySelector('[data-act="del"]').onclick = () => { state.serQueue.splice(idx, 1); syncSerRawFromQueue(); renderSerialQueue(); };
    });
  }

  function addCommandToSerialQueue(cmdText, opts = {}) {
    const clean = (cmdText || $('serAddInput').value).trim();
    if (!clean) return;
    if (!state.serQueue.some((c) => c.text === clean)) {
      state.serQueue.push({ text: clean, enabled: true });
      syncSerRawFromQueue();
      renderSerialQueue();
    }
    $('serAddInput').value = '';
    $('serSuggestMenu').classList.add('hidden');
    if (!opts.skipGroup) {
      const tgt = $('serTargetGroup') ? $('serTargetGroup').value : '';
      if (tgt && tgt !== '__new__') saveCommandToSelectedGroup(clean, true);
    }
  }

  let serSuggestTimer = null;
  async function loadSerSuggestions(text) {
    try {
      const res = await api('/api/commands/suggest', {
        method: 'POST',
        body: { text, platform: $('serPresetPlatform').value || 'huawei' },
      });
      state.serSuggestions = res.suggestions || [];
      state.serSuggestIdx = -1;
      const menu = $('serSuggestMenu');
      if (!state.serSuggestions.length) { menu.classList.add('hidden'); return; }
      menu.innerHTML = state.serSuggestions.map((s, i) => `
        <div class="ac-item ${i === state.serSuggestIdx ? 'active' : ''}" data-cmd="${esc(s.command)}">
          <span class="ac-cmd">${esc(s.command)}</span>
          <span class="ac-cat">${s.alias ? esc(s.alias) + ' · ' : ''}${esc(s.category)}</span>
        </div>
      `).join('');
      menu.classList.remove('hidden');
      menu.querySelectorAll('.ac-item').forEach((el) => {
        el.onmousedown = (e) => { e.preventDefault(); addCommandToSerialQueue(el.dataset.cmd); };
      });
    } catch {}
  }

  async function ensureCatalog(platform) {
    if (state.catalog[platform]) return state.catalog[platform];
    try {
      const res = await api(`/api/catalog?platform=${encodeURIComponent(platform)}`);
      state.catalog[platform] = res.catalog || {};
      return state.catalog[platform];
    } catch { return {}; }
  }

  async function renderCatalogBrowser(kind) {
    const isSer = kind === 'serial';
    const platform = $(isSer ? 'serPresetPlatform' : 'cmdBuilderPlatform').value || 'huawei';
    const catChips = $(isSer ? 'serCatChips' : 'sshCatChips');
    const subChips = $(isSer ? 'serSubChips' : 'sshSubChips');
    const listEl = $(isSer ? 'serCatalogList' : 'sshCatalogList');
    if (!catChips || !listEl) return;

    const tree = await ensureCatalog(platform);
    const catKey = isSer ? 'serCat' : 'sshCat';
    const subKey = isSer ? 'serSub' : 'sshSub';
    const cats = ['All', ...Object.keys(tree)];
    if (!cats.includes(state[catKey])) state[catKey] = 'All';

    catChips.innerHTML = cats.map((c) => `<button type="button" class="filter-pill ${state[catKey] === c ? 'active' : ''}" data-c="${esc(c)}">${esc(c)}</button>`).join('');
    catChips.querySelectorAll('[data-c]').forEach((b) => {
      b.onclick = () => { state[catKey] = b.dataset.c; state[subKey] = 'All'; renderCatalogBrowser(kind); };
    });

    let subs = [];
    if (state[catKey] !== 'All' && tree[state[catKey]]) {
      subs = ['All', ...Object.keys(tree[state[catKey]])];
    }
    if (!subs.includes(state[subKey])) state[subKey] = 'All';
    subChips.innerHTML = subs.length > 1 ? subs.map((s) => `<button type="button" class="filter-pill ${state[subKey] === s ? 'active' : ''}" data-s="${esc(s)}">${esc(s)}</button>`).join('') : '';
    subChips.querySelectorAll('[data-s]').forEach((b) => {
      b.onclick = () => { state[subKey] = b.dataset.s; renderCatalogBrowser(kind); };
    });

    const items = [];
    Object.entries(tree).forEach(([cat, subMap]) => {
      if (state[catKey] !== 'All' && state[catKey] !== cat) return;
      Object.entries(subMap).forEach(([sub, arr]) => {
        if (state[subKey] !== 'All' && state[subKey] !== sub) return;
        arr.forEach((it) => items.push({ ...it, cat, sub }));
      });
    });

    listEl.innerHTML = items.map((it) => `
      <div class="cat-item-card" data-cmd="${esc(it.command)}" title="${esc(it.desc || it.title)}">
        <div class="cat-item-main">
          <div class="cat-item-title">${esc(it.title)}</div>
          <div class="cat-item-cmd">${esc(it.command)}</div>
        </div>
        <span class="mini-pill active">+</span>
      </div>
    `).join('') || '<div class="muted-pad">No catalog items for this filter.</div>';

    listEl.querySelectorAll('.cat-item-card').forEach((card) => {
      card.onclick = () => {
        if (isSer) addCommandToSerialQueue(card.dataset.cmd);
        else addCommandToQueue(card.dataset.cmd);
        toast(`Added: ${card.dataset.cmd}`);
      };
    });
  }

  function renderSerialTable() {
    const body = $('serTableBody');
    $('serEmptyState').classList.toggle('hidden', state.serRows.length > 0);
    const shared = $('serSharedLogin').checked;
    const isRunning = state.serActiveRun && state.serActiveRun.status === 'running';

    body.innerHTML = state.serRows.map((row, idx) => {
      const cmdTip = (row.commands && row.commands.length ? row.commands : resolveCommands(row.platform, row.preset)).join('\n');
      return `
      <tr class="${state.serSelectedId === row.id ? 'selected' : ''}" data-srid="${esc(row.id)}">
        <td><input type="checkbox" data-f="selected" ${row.selected ? 'checked' : ''} /></td>
        <td>${row.manual ? `<input type="text" data-f="port" value="${esc(row.port)}" placeholder="/dev/ttyUSB0 or COM3" />` : `<span class="mono">${esc(row.port)}</span>`}</td>
        <td><input type="number" data-f="baud" value="${esc(row.baud)}" min="300" max="4000000" /></td>
        <td><select data-f="platform">${Object.entries(state.platforms).map(([k, l]) => `<option value="${esc(k)}" ${row.platform === k ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select></td>
        <td title="${esc(cmdTip)}"><select data-f="preset">${serialPresetOptionsHtml(row.platform, row.preset)}</select></td>
        <td><input type="text" data-f="username" value="${esc(row.username)}" placeholder="${shared && idx > 0 ? 'Shared (row 1)' : 'Optional'}" ${shared && idx > 0 ? 'disabled' : ''} /></td>
        <td><input type="password" data-f="password" value="${esc(row.password)}" placeholder="${shared && idx > 0 ? 'Shared (row 1)' : 'Optional'}" ${shared && idx > 0 ? 'disabled' : ''} /></td>
        <td>${statusBadgeHtml(row.status, row.detail)}</td>
        <td><button class="mini-pill danger-pill" data-act="rm">×</button></td>
      </tr>
    `;
    }).join('');

    body.querySelectorAll('tr').forEach((tr) => {
      const row = state.serRows.find((r) => r.id === tr.dataset.srid);
      if (!row) return;
      tr.onclick = () => {
        state.serSelectedId = row.id;
        $('serPresetPlatform').value = row.platform;
        populateSerialPresetSelect($('serBuilderPreset'), row.platform, false);
        $('serBuilderTarget').textContent = `Port: ${row.port || 'manual'}`;
        const cmds = (row.commands && row.commands.length) ? row.commands : resolveCommands(row.platform, row.preset);
        setSerialBuilderCommands(cmds);
        renderCatalogBrowser('serial');
        renderQuickPresetChips();
        populateTargetGroupSelect(true);
        body.querySelectorAll('tr').forEach((x) => x.classList.toggle('selected', x === tr));
      };
      tr.querySelector('[data-f="selected"]').onchange = (e) => { row.selected = e.target.checked; updateSerialBtn(); };
      const portEl = tr.querySelector('[data-f="port"]');
      if (portEl) portEl.oninput = (e) => { row.port = e.target.value.trim(); };
      tr.querySelector('[data-f="baud"]').onchange = (e) => { row.baud = Number(e.target.value) || 9600; };
      tr.querySelector('[data-f="platform"]').onchange = (e) => {
        row.platform = e.target.value; row.commands = null;
        $('serPresetPlatform').value = row.platform;
        populateSerialPresetSelect($('serBuilderPreset'), row.platform, false);
        renderSerialTable(); renderCatalogBrowser('serial');
        renderQuickPresetChips(); populateTargetGroupSelect(true);
      };
      tr.querySelector('[data-f="preset"]').onchange = (e) => {
        row.preset = e.target.value;
        if (row.preset === 'custom') {
          row.commands = getSerialBuilderCommands();
        } else {
          row.commands = resolveCommands(row.platform, row.preset);
          setSerialBuilderCommands(row.commands);
        }
      };
      tr.querySelector('[data-f="username"]').oninput = (e) => { row.username = e.target.value; };
      tr.querySelector('[data-f="password"]').oninput = (e) => { row.password = e.target.value; };
      tr.querySelector('[data-act="rm"]').onclick = (e) => {
        e.stopPropagation();
        if (row.port && !row.manual) state.serDismissed.add(row.port);
        state.serRows = state.serRows.filter((r) => r.id !== row.id);
        renderSerialTable();
      };
    });
    updateSerialBtn(isRunning);
  }

  function updateSerialBtn(isRunning = false) {
    const count = state.serRows.filter((r) => r.selected && r.port.trim()).length;
    $('serCollectBtn').textContent = `Collect ${count} Serial Port${count === 1 ? '' : 's'}`;
    $('serCollectBtn').disabled = isRunning || count === 0;
  }

  function renderSerialPresetCards() {
    renderSerialQueue();
    renderCatalogBrowser('serial');
  }

  async function startSerialRun() {
    const selected = state.serRows.filter((r) => r.selected && r.port.trim());
    if (!selected.length) { toast('Select at least one serial port.'); return; }
    const shared = $('serSharedLogin').checked;
    const first = state.serRows[0] || {};
    const jobs = selected.map((r) => {
      const cmds = (r.commands && r.commands.length)
        ? [...r.commands]
        : (r.preset === 'custom' ? getSerialBuilderCommands() : resolveCommands(r.platform, r.preset));
      return {
        port: r.port.trim(),
        baud: Number(r.baud) || 9600,
        platform: r.platform,
        preset: r.preset.startsWith('pack:') ? 'custom' : r.preset,
        commands: cmds,
      };
    });
    if (jobs.some((j) => !j.commands.length)) {
      toast('One or more selected ports have no commands. Add commands in the Serial Builder.');
      return;
    }
    const credentials = {};
    selected.forEach((r) => {
      const src = shared ? first : r;
      credentials[r.port.trim()] = [src.username || '', src.password || ''];
    });
    try {
      const res = await api('/api/serial/runs', {
        method: 'POST',
        body: { jobs, credentials, run_name: $('serRunName').value.trim(), auto_pause_consoles: true },
      });
      state.serActiveRun = res.run;
      $('serResultBanner').classList.add('hidden');
      $('serStopBtn').classList.remove('hidden');
      attachRunWs('serial', res.run.id);
      toast(`Started serial collection (${jobs.length} port${jobs.length === 1 ? '' : 's'}).`);
    } catch (e) {
      toast(e.message, 4000);
    }
  }

  // ---- Live Consoles (xterm.js Multi-Tab + Split Panes) ----
  function collectLeaves(node, out = []) {
    if (!node) return out;
    if (node.type === 'leaf') out.push(node.cid);
    else { collectLeaves(node.first, out); collectLeaves(node.second, out); }
    return out;
  }

  function findTab(tid) { return state.tabs.find((t) => t.id === tid) || null; }
  function getActiveTab() { return findTab(state.activeTabId) || state.tabs[0] || null; }
  function getActiveCid() { const t = getActiveTab(); return t ? t.activeSessionId : null; }

  function saveConsoleLayout() {
    try {
      localStorage.setItem(LAYOUT_KEY, JSON.stringify({ tabs: state.tabs, activeTabId: state.activeTabId }));
    } catch {}
  }

  function createPane(cid) {
    if (state.panes.has(cid)) return state.panes.get(cid);
    const theme = THEMES[prefs.termTheme] || THEMES.obsidian;
    const font = FONTS[prefs.termFont] || FONTS.cascadia;

    const el = document.createElement('div');
    el.className = 'term-pane';
    el.dataset.cid = cid;

    const headEl = document.createElement('div');
    headEl.className = 'pane-header';
    const bodyEl = document.createElement('div');
    bodyEl.className = 'pane-body';
    el.appendChild(headEl);
    el.appendChild(bodyEl);

    const term = new window.Terminal({
      theme: theme.term,
      fontFamily: font.stack,
      fontSize: prefs.termFontSize,
      lineHeight: prefs.termLineHeight,
      letterSpacing: prefs.termLetterSpacing,
      cursorStyle: prefs.termCursorStyle,
      cursorBlink: Boolean(prefs.termCursorBlink),
      scrollback: 15000,
      allowProposedApi: true,
    });
    const fit = new window.FitAddon.FitAddon();
    const search = new window.SearchAddon.SearchAddon();
    term.loadAddon(fit);
    term.loadAddon(search);
    if (window.WebLinksAddon) term.loadAddon(new window.WebLinksAddon.WebLinksAddon());
    term.open(bodyEl);
    try {
      if (window.WebglAddon) term.loadAddon(new window.WebglAddon.WebglAddon());
    } catch {}

    const pane = { cid, term, fit, search, el, headEl, bodyEl, ws: null, locked: false, disposed: false, opened: false, typedBuf: '', isPasswordPrompt: false, lastOutTail: '', savedAtBottom: true, savedViewportY: 0, _lastW: 0, _lastH: 0 };
    state.panes.set(cid, pane);
    term.onScroll(() => {
      if (el.offsetParent === null) return;
      try {
        const buf = term.buffer.active;
        if (buf.type === 'normal') {
          pane.savedAtBottom = buf.viewportY >= Math.max(0, buf.baseY - 1);
          pane.savedViewportY = buf.viewportY;
        }
      } catch {}
    });

    const ws = new WebSocket(wsUrl(`/ws/console/${encodeURIComponent(cid)}`));
    pane.ws = ws;
    ws.onopen = () => {
      pane.opened = true;
      try {
        fit.fit();
        ws.send(JSON.stringify({ type: 'resize', cols: term.cols, rows: term.rows }));
      } catch {}
    };
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.type === 'output') {
          term.write(msg.data);
          const stripped = String(msg.data || '').replace(/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-Z\\-_]/g, '');
          pane.lastOutTail = (pane.lastOutTail + stripped).slice(-160);
          pane.isPasswordPrompt = /(?:password|passphrase|pin|passcode)\s*:\s*$/i.test(pane.lastOutTail.trim());
          if (pane.isPasswordPrompt && cid === getActiveCid()) {
            pane.typedBuf = '';
            hideLiveSuggestions();
          }
        } else if (msg.type === 'exit') term.write(`\r\n\x1b[90m[Session closed (code ${msg.code ?? 0})]\x1b[0m\r\n`);
      } catch {}
    };

    term.attachCustomKeyEventHandler((e) => {
      if (e.type !== 'keydown') return true;
      if ((e.altKey && !e.ctrlKey && !e.shiftKey && e.key === 'ArrowRight') || (e.ctrlKey && !e.altKey && (e.key === ' ' || e.code === 'Space'))) {
        if (prefs.liveSuggest && state.activeSuggestions.length > 0 && cid === getActiveCid()) {
          e.preventDefault();
          acceptLiveSuggestion(pane, state.activeSuggestions[0], false);
          return false;
        }
      }
      return true;
    });

    term.onData((data) => {
      if (pane.locked) return;
      trackTypedInput(pane, data);
      if (state.broadcast) {
        const tab = getActiveTab();
        if (tab) {
          collectLeaves(tab.root).forEach((id) => {
            const p = state.panes.get(id);
            if (p && !p.locked && p.ws && p.ws.readyState === WebSocket.OPEN) {
              p.ws.send(JSON.stringify({ type: 'input', data }));
            }
          });
          return;
        }
      }
      if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'input', data }));
    });
    term.onSelectionChange(() => {
      if (prefs.copyOnSelect && term.hasSelection()) {
        navigator.clipboard.writeText(term.getSelection()).catch(() => {});
      }
    });
    el.addEventListener('mousedown', () => {
      const tab = getActiveTab();
      if (tab && tab.activeSessionId !== cid) {
        tab.activeSessionId = cid;
        updatePaneFocusStyles();
      }
    });
    el.addEventListener('contextmenu', (e) => {
      e.preventDefault();
      state.ctxPaneCid = cid;
      $('ctxLockLabel').textContent = pane.locked ? 'Unlock Pane' : 'Lock Pane (Read-Only)';
      const m = $('termContextMenu');
      m.style.left = `${Math.min(e.clientX, window.innerWidth - 220)}px`;
      m.style.top = `${Math.min(e.clientY, window.innerHeight - 260)}px`;
      m.classList.remove('hidden');
    });

    const ro = new ResizeObserver(() => {
      if (pane.disposed || state.ws !== 'consoles') return;
      try {
        fit.fit();
        if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'resize', cols: term.cols, rows: term.rows }));
      } catch {}
    });
    ro.observe(bodyEl);
    pane.resizeObs = ro;
    updatePaneHeader(pane);
    return pane;
  }

  function updatePaneHeader(pane) {
    const meta = state.consolesMeta.get(pane.cid) || {};
    const isSerial = meta.kind === 'serial';
    const hostBadge = meta.detected_hostname ? `<span class="pane-badge host">${esc(meta.detected_hostname)}</span>` : '';
    const logBadge = meta.logging ? `<span class="pane-badge logging">● LOG</span>` : '';
    const pausedBadge = meta.paused ? `<span class="pane-badge paused">PAUSED</span>` : '';
    const lockBadge = pane.locked ? `<span class="pane-badge paused">RO</span>` : '';
    pane.headEl.innerHTML = `
      <div class="pane-head-left">
        <span class="tab-dot ${esc(meta.kind || 'ssh')}"></span>
        <span class="pane-title">${esc(meta.title || pane.cid)}</span>
        ${hostBadge}${logBadge}${pausedBadge}${lockBadge}
      </div>
      <div class="pane-head-right">
        ${isSerial ? `
          <select class="pane-mini-btn" data-act="baud" title="Change baud rate">
            ${[9600, 19200, 38400, 57600, 115200].map((b) => `<option value="${b}" ${Number(meta.baud) === b ? 'selected' : ''}>${b}</option>`).join('')}
          </select>
          <button class="pane-mini-btn" data-act="break" title="Send serial break">Break</button>
          <button class="pane-mini-btn ${meta.logging ? 'accent' : ''}" data-act="log">${meta.logging ? 'Log On' : 'Log Off'}</button>
          <button class="pane-mini-btn accent" data-act="collect" title="Run pre-built serial log collection">Collect Preset ▾</button>
        ` : `
          <button class="pane-mini-btn ${meta.logging ? 'accent' : ''}" data-act="log">${meta.logging ? 'Log On' : 'Log Off'}</button>
        `}
        <button class="pane-mini-btn" data-act="export" title="Download pane buffer">↓</button>
        <button class="pane-mini-btn" data-act="close" title="Close pane">×</button>
      </div>
    `;
    const baudSel = pane.headEl.querySelector('[data-act="baud"]');
    if (baudSel) baudSel.onchange = async () => {
      const r = await api(`/api/consoles/${pane.cid}/action`, { method: 'POST', body: { action: 'set_baud', baud: Number(baudSel.value) } });
      state.consolesMeta.set(pane.cid, r.console);
      updatePaneHeader(pane);
    };
    const brkBtn = pane.headEl.querySelector('[data-act="break"]');
    if (brkBtn) brkBtn.onclick = () => api(`/api/consoles/${pane.cid}/action`, { method: 'POST', body: { action: 'send_break' } });
    const logBtn = pane.headEl.querySelector('[data-act="log"]');
    if (logBtn) logBtn.onclick = async () => {
      const r = await api(`/api/consoles/${pane.cid}/action`, { method: 'POST', body: { action: 'toggle_log' } });
      state.consolesMeta.set(pane.cid, r.console);
      updatePaneHeader(pane);
      toast(r.console.logging ? 'Logging enabled (auto-renames on close).' : 'Logging paused.');
    };
    const colBtn = pane.headEl.querySelector('[data-act="collect"]');
    if (colBtn) colBtn.onclick = () => openSerialCollectModal(pane.cid);
    pane.headEl.querySelector('[data-act="export"]').onclick = () => exportPaneBuffer(pane.cid);
    pane.headEl.querySelector('[data-act="close"]').onclick = () => closePane(pane.cid);
  }

  function renderSplitNode(node) {
    if (node.type === 'leaf') return createPane(node.cid).el;
    const wrap = document.createElement('div');
    wrap.className = `split-container ${node.dir}`;
    const first = renderSplitNode(node.first);
    const second = renderSplitNode(node.second);
    const div = document.createElement('div');
    div.className = 'split-divider';
    first.style.flex = `${node.ratio || 50} 1 0`;
    second.style.flex = `${100 - (node.ratio || 50)} 1 0`;
    wrap.append(first, div, second);
    return wrap;
  }

  function capturePaneScroll(p) {
    if (!p || !p.term || !p.term.buffer || p.el.offsetParent === null) return;
    try {
      const buf = p.term.buffer.active;
      if (buf.type !== 'normal') return;
      p.savedAtBottom = buf.viewportY >= Math.max(0, buf.baseY - 1);
      p.savedViewportY = buf.viewportY;
    } catch {}
  }

  function restorePaneScroll(p) {
    if (!p || p.disposed) return;
    try {
      const w = p.bodyEl.clientWidth;
      const h = p.bodyEl.clientHeight;
      if (w > 20 && h > 20 && (p._lastW !== w || p._lastH !== h)) {
        p._lastW = w;
        p._lastH = h;
        p.fit.fit();
        if (p.ws && p.ws.readyState === WebSocket.OPEN) {
          p.ws.send(JSON.stringify({ type: 'resize', cols: p.term.cols, rows: p.term.rows }));
        }
      }
    } catch {}
    requestAnimationFrame(() => {
      try {
        if (p.savedAtBottom !== false) p.term.scrollToBottom();
        else if (typeof p.savedViewportY === 'number') p.term.scrollToLine(p.savedViewportY);
      } catch {}
    });
  }

  function renderConsoleWorkspace() {
    const ws = $('termWorkspace');
    const empty = $('consolesEmpty');
    state.panes.forEach((p) => { if (!p.disposed && p.el.offsetParent !== null) capturePaneScroll(p); });
    const tab = getActiveTab();
    const validIds = new Set(state.tabs.map((t) => t.id));
    state.tabStages.forEach((stage, id) => {
      if (!validIds.has(id)) { stage.el.remove(); state.tabStages.delete(id); }
      else stage.el.classList.add('hidden');
    });
    if (!tab) {
      empty.classList.remove('hidden');
      renderConsoleTabs();
      return;
    }
    empty.classList.add('hidden');
    const sig = JSON.stringify({ root: tab.root, zoomed: Boolean(tab.zoomed), active: tab.zoomed ? tab.activeSessionId : '' });
    let stage = state.tabStages.get(tab.id);
    if (!stage || stage.sig !== sig) {
      if (stage) stage.el.remove();
      const stageEl = document.createElement('div');
      stageEl.className = 'tab-stage';
      if (tab.zoomed && tab.activeSessionId) stageEl.appendChild(createPane(tab.activeSessionId).el);
      else stageEl.appendChild(renderSplitNode(tab.root));
      ws.appendChild(stageEl);
      stage = { el: stageEl, sig };
      state.tabStages.set(tab.id, stage);
    } else {
      stage.el.classList.remove('hidden');
    }
    renderConsoleTabs();
    updatePaneFocusStyles();
    collectLeaves(tab.root).forEach((cid) => restorePaneScroll(state.panes.get(cid)));
  }

  function updatePaneFocusStyles() {
    const activeCid = getActiveCid();
    state.panes.forEach((p, cid) => {
      p.el.classList.toggle('focused', cid === activeCid);
    });
    const ap = activeCid ? state.panes.get(activeCid) : null;
    $('statusLocked').classList.toggle('hidden', !(ap && ap.locked));
    $('statusBroadcast').classList.toggle('hidden', !state.broadcast);
    $('broadcastBtn').classList.toggle('active', state.broadcast);
  }

  function refitActiveTab() {
    const tab = getActiveTab();
    if (!tab) return;
    collectLeaves(tab.root).forEach((cid) => {
      const p = state.panes.get(cid);
      if (p && !p.disposed) {
        try {
          p.fit.fit();
          if (p.ws && p.ws.readyState === WebSocket.OPEN) {
            p.ws.send(JSON.stringify({ type: 'resize', cols: p.term.cols, rows: p.term.rows }));
          }
        } catch {}
      }
    });
  }

  function moveConsoleTab(tabId, delta) {
    const idx = state.tabs.findIndex((t) => t.id === tabId);
    if (idx === -1) return;
    const target = idx + delta;
    if (target < 0 || target >= state.tabs.length) return;
    const [item] = state.tabs.splice(idx, 1);
    state.tabs.splice(target, 0, item);
    saveConsoleLayout();
    renderConsoleTabs();
  }

  function detachConsoleTabToNewWindow(tab) {
    if (!tab) return;
    const tk = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
    const leaves = collectLeaves(tab.root);
    try { localStorage.setItem(`netdesk_detach_${tk}`, JSON.stringify({ tab, ts: Date.now() })); } catch {}
    const w = window.open(`/?tab=consoles&detach=${encodeURIComponent(tk)}`, `netdesk_win_${tk}`, 'width=1360,height=860');
    if (!w) {
      try { localStorage.removeItem(`netdesk_detach_${tk}`); } catch {}
      toast('Popup blocked — allow popups for 127.0.0.1 to move tabs to a new window.');
      return;
    }
    const exp = Date.now() + 25000;
    leaves.forEach((cid) => state.detachedCids.set(cid, exp));
    const idx = state.tabs.findIndex((t) => t.id === tab.id);
    if (idx !== -1) state.tabs.splice(idx, 1);
    const stage = state.tabStages.get(tab.id);
    if (stage) { stage.el.remove(); state.tabStages.delete(tab.id); }
    leaves.forEach((cid) => {
      const p = state.panes.get(cid);
      if (p) { p.disposed = true; try { p.resizeObs.disconnect(); } catch {} try { if (p.ws) p.ws.close(); } catch {} try { p.term.dispose(); } catch {} state.panes.delete(cid); }
    });
    if (state.activeTabId === tab.id) state.activeTabId = state.tabs[Math.max(0, idx - 1)] ? state.tabs[Math.max(0, idx - 1)].id : null;
    saveConsoleLayout();
    renderConsoleWorkspace();
    toast('Moved console tab to a new window.');
  }

  function renderConsoleTabs() {
    const strip = $('consoleTabs');
    $('tabCountBadge').textContent = state.tabs.length;
    strip.innerHTML = state.tabs.map((t) => {
      const meta = state.consolesMeta.get(t.activeSessionId) || {};
      const title = t.customTitle || meta.detected_hostname || meta.title || t.title;
      const borderStyle = t.color ? `box-shadow:inset 0 -2px 0 ${esc(t.color)}` : '';
      return `
        <div class="studio-tab ${t.id === state.activeTabId ? 'active' : ''}" draggable="true" data-tid="${esc(t.id)}" style="${borderStyle}" title="${esc(title)}">
          <span class="tab-dot ${esc(meta.kind || 'ssh')}"></span>
          <span class="tab-title">${esc(title)}</span>
          <button class="tab-close" data-close-tid="${esc(t.id)}" title="Close tab">×</button>
        </div>
      `;
    }).join('');
    strip.querySelectorAll('.studio-tab').forEach((el) => {
      const tid = el.dataset.tid;
      el.onclick = (e) => {
        if (e.target.dataset.closeTid) return;
        state.activeTabId = tid;
        switchWorkspace('consoles');
        renderConsoleWorkspace();
        saveConsoleLayout();
      };
      el.ondragstart = (e) => {
        state.dragTabId = tid;
        el.classList.add('dragging');
        if (e.dataTransfer) { e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', tid); }
      };
      el.ondragover = (e) => {
        if (!state.dragTabId || state.dragTabId === tid) return;
        e.preventDefault();
        const before = (e.clientX - el.getBoundingClientRect().left) < el.getBoundingClientRect().width / 2;
        el.classList.toggle('drag-over-left', before);
        el.classList.toggle('drag-over-right', !before);
      };
      el.ondragleave = () => el.classList.remove('drag-over-left', 'drag-over-right');
      el.ondrop = (e) => {
        e.preventDefault();
        const before = el.classList.contains('drag-over-left');
        el.classList.remove('drag-over-left', 'drag-over-right');
        const fromId = state.dragTabId;
        state.dragTabId = null;
        if (!fromId || fromId === tid) return;
        const fromIdx = state.tabs.findIndex((t) => t.id === fromId);
        if (fromIdx === -1) return;
        const [moved] = state.tabs.splice(fromIdx, 1);
        let toIdx = state.tabs.findIndex((t) => t.id === tid);
        if (!before) toIdx += 1;
        state.tabs.splice(Math.max(0, toIdx), 0, moved);
        saveConsoleLayout();
        renderConsoleTabs();
      };
      el.ondragend = (e) => {
        el.classList.remove('dragging', 'drag-over-left', 'drag-over-right');
        const outside = e.clientY > 92 && (!e.dataTransfer || e.dataTransfer.dropEffect === 'none');
        const dragged = state.dragTabId;
        state.dragTabId = null;
        if (outside && dragged === tid) detachConsoleTabToNewWindow(findTab(tid));
      };
      el.oncontextmenu = (e) => {
        e.preventDefault();
        state.ctxTabId = tid;
        const m = $('tabContextMenu');
        m.style.left = `${Math.min(e.clientX, window.innerWidth - 220)}px`;
        m.style.top = `${Math.min(e.clientY, window.innerHeight - 220)}px`;
        m.classList.remove('hidden');
      };
    });
    strip.querySelectorAll('[data-close-tid]').forEach((b) => {
      b.onclick = (e) => { e.stopPropagation(); closeTab(b.dataset.closeTid); };
    });

    const dd = $('tabDropdownList');
    dd.innerHTML = state.tabs.length ? state.tabs.map((t) => {
      const meta = state.consolesMeta.get(t.activeSessionId) || {};
      return `<button class="dd-row ${t.id === state.activeTabId ? 'active' : ''}" data-tid="${esc(t.id)}"><span class="dd-title">${esc(t.customTitle || meta.title || t.title)}</span><span class="dd-tag">${esc(meta.kind || 'term')}</span></button>`;
    }).join('') : '<div class="muted-pad">No console tabs open</div>';
    dd.querySelectorAll('[data-tid]').forEach((b) => {
      b.onclick = () => {
        state.activeTabId = b.dataset.tid;
        switchWorkspace('consoles');
        renderConsoleWorkspace();
        closeAllDropdowns();
      };
    });
  }

  function adoptConsole(meta, focus = true) {
    state.consolesMeta.set(meta.id, meta);
    const known = new Set();
    state.tabs.forEach((t) => collectLeaves(t.root).forEach((cid) => known.add(cid)));
    if (known.has(meta.id)) {
      if (focus) {
        const owner = state.tabs.find((t) => collectLeaves(t.root).includes(meta.id));
        if (owner) { state.activeTabId = owner.id; owner.activeSessionId = meta.id; switchWorkspace('consoles'); renderConsoleWorkspace(); }
      }
      return;
    }
    const tab = {
      id: `t-${meta.id}`, title: meta.title || meta.kind, customTitle: '',
      color: meta.kind === 'serial' ? '#10b981' : '#38bdf8',
      root: { type: 'leaf', cid: meta.id }, activeSessionId: meta.id, zoomed: false,
    };
    state.tabs.push(tab);
    if (focus || !state.activeTabId) state.activeTabId = tab.id;
    saveConsoleLayout();
    renderConsoleTabs();
    if (focus) { switchWorkspace('consoles'); renderConsoleWorkspace(); }
  }

  async function openSshConsole({ host, user = '', port = 22, log = false, local_shell = false, title = '' }) {
    try {
      const res = await api('/api/consoles/ssh', {
        method: 'POST', body: { host, user, port, log, local_shell, title: title || undefined },
      });
      adoptConsole(res.console, true);
    } catch (e) { toast(e.message, 3500); }
  }

  async function openSerialConsole({ port, baud = 9600, log = true }) {
    if (!port) { toast('Select a serial port first.'); return; }
    try {
      const res = await api('/api/consoles/serial', { method: 'POST', body: { port, baud: Number(baud) || 9600, log } });
      adoptConsole(res.console, true);
      if (res.reused) toast(`Switched to existing tab for ${port}`);
    } catch (e) { toast(e.message, 3500); }
  }

  function splitReplace(node, targetCid, dir, newCid) {
    if (node.type === 'leaf') {
      if (node.cid === targetCid) return { type: 'split', dir, ratio: 50, first: node, second: { type: 'leaf', cid: newCid } };
      return node;
    }
    return { ...node, first: splitReplace(node.first, targetCid, dir, newCid), second: splitReplace(node.second, targetCid, dir, newCid) };
  }

  function removeLeaf(node, targetCid) {
    if (node.type === 'leaf') return node.cid === targetCid ? null : node;
    const f = removeLeaf(node.first, targetCid);
    const s = removeLeaf(node.second, targetCid);
    if (!f) return s;
    if (!s) return f;
    return { ...node, first: f, second: s };
  }

  async function splitActivePane(dir) {
    const tab = getActiveTab();
    if (!tab) { openSshConsole({ local_shell: true }); return; }
    try {
      const res = await api('/api/consoles/ssh', { method: 'POST', body: { local_shell: true } });
      state.consolesMeta.set(res.console.id, res.console);
      tab.root = splitReplace(tab.root, tab.activeSessionId, dir, res.console.id);
      tab.activeSessionId = res.console.id;
      tab.zoomed = false;
      saveConsoleLayout();
      switchWorkspace('consoles');
      renderConsoleWorkspace();
    } catch (e) { toast(e.message); }
  }

  function disposePane(cid) {
    const pane = state.panes.get(cid);
    if (!pane) return;
    pane.disposed = true;
    try { pane.resizeObs.disconnect(); } catch {}
    try { pane.ws.close(); } catch {}
    try { pane.term.dispose(); } catch {}
    pane.el.remove();
    state.panes.delete(cid);
  }

  async function closePane(cid) {
    disposePane(cid);
    state.consolesMeta.delete(cid);
    api(`/api/consoles/${encodeURIComponent(cid)}`, { method: 'DELETE' }).catch(() => {});
    state.tabs = state.tabs.map((t) => {
      const next = removeLeaf(t.root, cid);
      if (!next) return null;
      const leaves = collectLeaves(next);
      return { ...t, root: next, activeSessionId: leaves.includes(t.activeSessionId) ? t.activeSessionId : leaves[0] };
    }).filter(Boolean);
    if (!findTab(state.activeTabId)) state.activeTabId = state.tabs[0]?.id || null;
    saveConsoleLayout();
    renderConsoleWorkspace();
  }

  async function closeTab(tid) {
    const tab = findTab(tid);
    if (!tab) return;
    const leaves = collectLeaves(tab.root);
    leaves.forEach((cid) => {
      disposePane(cid);
      state.consolesMeta.delete(cid);
      api(`/api/consoles/${encodeURIComponent(cid)}`, { method: 'DELETE' }).catch(() => {});
    });
    state.tabs = state.tabs.filter((t) => t.id !== tid);
    if (state.activeTabId === tid) state.activeTabId = state.tabs[0]?.id || null;
    saveConsoleLayout();
    renderConsoleWorkspace();
  }

  async function exportPaneBuffer(cid) {
    try {
      const res = await api(`/api/consoles/${cid}/action`, { method: 'POST', body: { action: 'export' } });
      const blob = new Blob([res.text || ''], { type: 'text/plain;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      const name = (res.console.detected_hostname || res.console.title || cid).replace(/[^A-Za-z0-9._-]+/g, '_');
      a.download = `${name}_${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')}.txt`;
      a.click();
      URL.revokeObjectURL(a.href);
    } catch (e) { toast(e.message); }
  }

  function openSerialCollectModal(cid) {
    state.serialCollectCid = cid;
    populatePlatformSelect($('scPlatform'), 'huawei');
    const scPreset = $('scPreset');
    const fillPresets = () => {
      populateSerialPresetSelect(scPreset, $('scPlatform').value, false);
    };
    const updatePrev = () => {
      const cmds = resolveCommands($('scPlatform').value, scPreset.value);
      $('scCommands').value = cmds.join('\n');
    };
    fillPresets();
    $('scPlatform').onchange = () => { fillPresets(); updatePrev(); };
    scPreset.onchange = updatePrev;
    updatePrev();
    $('serialCollectModal').classList.remove('hidden');
  }

  async function pollConsolesMeta() {
    try {
      const now = Date.now();
      state.detachedCids.forEach((exp, cid) => { if (now > exp) state.detachedCids.delete(cid); });
      const res = await api('/api/consoles');
      const list = res.consoles || [];
      const known = new Set();
      state.tabs.forEach((t) => collectLeaves(t.root).forEach((cid) => known.add(cid)));
      let newlyAdopted = false;
      list.forEach((m) => {
        state.consolesMeta.set(m.id, m);
        const p = state.panes.get(m.id);
        if (p) updatePaneHeader(p);
        // Auto-adopt new hotplug tabs opened by netdesk-serial-hotplug!
        if (!known.has(m.id) && !state.detachedCids.has(m.id) && m.attached_clients === 0 && m.alive) {
          adoptConsole(m, true);
          newlyAdopted = true;
          toast(`Opened new ${m.kind} tab: ${m.title}`);
        }
      });
      if (!newlyAdopted) renderConsoleTabs();
    } catch {}
  }

  // ---- History & Diff Workspace ----
  async function loadHistory() {
    try {
      const res = await api('/api/history');
      state.histRuns = res.runs || [];
      state.histSessionLogs = res.session_logs || [];
      renderHistoryList();
    } catch (e) { toast(e.message); }
  }

  function renderHistoryList() {
    const q = $('histSearch').value.toLowerCase().trim();
    const list = $('histRunsList');
    let html = '';
    if (state.histFilter === 'sessions') {
      const items = state.histSessionLogs.filter((l) => !q || `${l.name} ${l.folder}`.toLowerCase().includes(q));
      html = items.map((l) => `
        <div class="hist-run-item ${state.histActiveFile === l.path ? 'active' : ''}" data-logfile="${esc(l.path)}">
          <div class="hr-top"><span class="hr-name">${esc(l.name)}</span><span class="dd-tag">${esc(l.kind)}</span></div>
          <div class="hr-meta"><span>${esc(l.folder)}</span><span>${Math.max(1, Math.round(l.size / 1024))} KB</span></div>
        </div>
      `).join('') || '<div class="muted-pad">No session logs found.</div>';
    } else {
      const items = state.histRuns.filter((r) => {
        if (state.histFilter !== 'all' && r.kind !== state.histFilter) return false;
        if (q && !`${r.name} ${r.run_name} ${r.date} ${(r.hostnames || []).join(' ')}`.toLowerCase().includes(q)) return false;
        return true;
      });
      html = items.map((r) => {
        const checked = state.histSelectedRuns.includes(r.path);
        return `
          <div class="hist-run-item ${state.histActivePath === r.path ? 'active' : ''}" data-runpath="${esc(r.path)}">
            <div class="hr-top">
              <label style="display:flex;align-items:center;gap:6px;min-width:0;cursor:pointer">
                <input type="checkbox" data-selrun="${esc(r.path)}" ${checked ? 'checked' : ''} />
                <span class="hr-name">${esc(r.run_name)}</span>
              </label>
              <span class="status-badge ${r.ok === r.total && r.total > 0 ? 'ok' : r.status === 'running' ? 'running' : 'failed'}">${r.ok}/${r.total}</span>
            </div>
            <div class="hr-meta"><span>${esc(r.date)}</span><span>${esc(r.kind.toUpperCase())}</span>${r.hostnames?.length ? `<span>${esc(r.hostnames.slice(0, 2).join(', '))}</span>` : ''}</div>
          </div>
        `;
      }).join('') || '<div class="muted-pad">No matching collection runs.</div>';
    }
    list.innerHTML = html;

    list.querySelectorAll('[data-logfile]').forEach((el) => {
      el.onclick = () => openHistoryFile(el.dataset.logfile);
    });
    list.querySelectorAll('[data-runpath]').forEach((el) => {
      el.onclick = (e) => {
        if (e.target.tagName === 'INPUT') return;
        selectHistoryRun(el.dataset.runpath);
      };
    });
    list.querySelectorAll('[data-selrun]').forEach((cb) => {
      cb.onchange = () => {
        const p = cb.dataset.selrun;
        if (cb.checked) {
          if (!state.histSelectedRuns.includes(p)) state.histSelectedRuns.push(p);
          if (state.histSelectedRuns.length > 2) state.histSelectedRuns.shift();
        } else {
          state.histSelectedRuns = state.histSelectedRuns.filter((x) => x !== p);
        }
        $('histCompareBtn').classList.toggle('hidden', state.histSelectedRuns.length !== 2);
        renderHistoryList();
      };
    });
    $('histCompareBtn').classList.toggle('hidden', state.histSelectedRuns.length !== 2);
  }

  async function selectHistoryRun(path) {
    state.histActivePath = path;
    renderHistoryList();
    try {
      const res = await api(`/api/history/tree?path=${encodeURIComponent(path)}`);
      $('histFileTree').innerHTML = renderTreeNodes(res.tree || []);
      $('histFileTree').querySelectorAll('[data-file]').forEach((el) => {
        el.onclick = () => openHistoryFile(el.dataset.file);
      });
      $('histZipAllBtn').classList.remove('hidden');
      $('histZipCfgBtn').classList.toggle('hidden', !(res.tree || []).some((n) => n.name === 'configs' && n.type === 'dir'));
      $('histOpenSelBtn').classList.remove('hidden');
      $('histRetryBtn').classList.toggle('hidden', !(res.summary && res.summary.jobs));
      state._activeSummary = res.summary || null;
    } catch (e) { toast(e.message); }
  }

  function renderTreeNodes(nodes) {
    return nodes.map((n) => {
      if (n.type === 'dir') {
        return `<div class="tree-dir">▾ ${esc(n.name)}/</div><div class="tree-nested">${renderTreeNodes(n.children || [])}</div>`;
      }
      return `<div class="tree-file ${state.histActiveFile === n.path ? 'active' : ''}" data-file="${esc(n.path)}"><span>${esc(n.name)}</span><span class="muted-text">${Math.max(1, Math.round((n.size || 0) / 1024))}K</span></div>`;
    }).join('');
  }

  async function openHistoryFile(path) {
    state.histActiveFile = path;
    try {
      const res = await api(`/api/history/file?path=${encodeURIComponent(path)}`);
      $('histViewerTitle').textContent = res.name + (res.truncated ? ' (truncated at 512 KB)' : '');
      $('histViewer').textContent = res.content;
      $('histCopyBtn').classList.remove('hidden');
    } catch (e) { toast(e.message); }
  }

  function renderDiffColored(diffText) {
    const viewer = $('histViewer');
    viewer.innerHTML = diffText.split('\n').map((ln) => {
      if (ln.startsWith('+++') || ln.startsWith('---') || ln.startsWith('@@')) return `<span class="diff-hdr">${esc(ln)}</span>`;
      if (ln.startsWith('+')) return `<span class="diff-add">${esc(ln)}</span>`;
      if (ln.startsWith('-')) return `<span class="diff-del">${esc(ln)}</span>`;
      return esc(ln);
    }).join('\n');
    $('histCopyBtn').classList.remove('hidden');
  }

  // ---- Tools & Doctor Workspace ----
  async function loadTools() {
    try {
      const [doc, invs, stCfg] = await Promise.all([api('/api/doctor'), api('/api/inventories'), api('/api/storage/config')]);
      state.doctor = doc;
      state.hotplug = doc.hotplug_settings;
      if (stCfg && stCfg.status) updateStorageUi(stCfg.status);
      const cards = [
        ['SSH Client', doc.ssh || 'Missing', Boolean(doc.ssh)],
        ['picocom', doc.picocom || 'Optional (not installed)', Boolean(doc.picocom)],
        ['dialout Group', doc.dialout ? 'Ready ✓' : 'Add user to dialout', doc.dialout],
        ['Netmiko', doc.netmiko, true],
        ['USB Adapters', `${doc.usb_ports_count} connected`, true],
        ['Inventories', `${doc.inventories_count} CSV file(s)`, true],
      ];
      $('doctorCards').innerHTML = cards.map(([k, v, ok]) => `
        <div class="doc-card"><div class="doc-label">${esc(k)}</div><div class="doc-value ${ok ? 'ok' : 'warn'}">${esc(v)}</div></div>
      `).join('');

      const hp = doc.hotplug_settings || {};
      $('hpMode').value = hp.mode || 'ask';
      $('hpDefaultBaud').value = hp.default_baud || 9600;
      $('hpLogDir').value = hp.log_dir || '';
      $('hpNotify').checked = hp.notify !== false;
      $('hpLog').checked = hp.log !== false;
      $('hpBaudMap').value = JSON.stringify(hp.baud_by_port || {}, null, 2);
      const badge = $('hotplugServiceBadge');
      badge.textContent = doc.hotplug_active ? 'Service Running ✓' : (doc.hotplug_supported ? 'Service Stopped' : 'Unsupported');
      badge.className = `pill-info ${doc.hotplug_active ? 'pill-ok' : 'pill-warn'}`;
      $('hpToggleSvcBtn').textContent = doc.hotplug_active ? 'Disable Service' : 'Enable Service';

      const invList = $('toolsInvList');
      const items = invs.inventories || [];
      invList.innerHTML = items.length ? items.map((g) => `
        <div class="compact-item">
          <span><strong>${esc(g.name)}</strong> · ${g.count} device(s)</span>
          <button class="mini-pill" data-load-inv="${esc(g.name)}">Load to SSH</button>
        </div>
      `).join('') : '<div class="muted-text">No saved CSV inventories yet.</div>';
      invList.querySelectorAll('[data-load-inv]').forEach((b) => {
        b.onclick = () => {
          const inv = items.find((x) => x.name === b.dataset.loadInv);
          if (!inv) return;
          inv.devices.forEach((d) => {
            state.sshJobs.push({
              id: uid('j'), scenario: inv.name, device: d, credential_group: inv.name,
              preset: 'quick', commands: [...((state.presets[d.device_type] || {}).quick || [])],
            });
          });
          switchWorkspace('ssh');
          renderSshTable();
          toast(`Loaded ${inv.count} device(s) from ${inv.name}.`);
        };
      });
      updateVaultUi();
    } catch (e) { toast(e.message); }
  }

  // ---- Command Packs, Custom Dictionary & SSH Profiles Drawer ----
  function renderPacksDrawer() {
    const q = $('packSearchInput').value.toLowerCase().trim();
    const cats = ['All', ...new Set(state.packs.map((p) => p.category || 'Custom'))];
    if (!cats.includes(state.packCat)) state.packCat = 'All';
    $('packCatChips').innerHTML = cats.map((c) => `<button type="button" class="filter-pill ${state.packCat === c ? 'active' : ''}" data-pc="${esc(c)}">${esc(c)}</button>`).join('');
    $('packCatChips').querySelectorAll('[data-pc]').forEach((b) => { b.onclick = () => { state.packCat = b.dataset.pc; state.packSub = 'All'; renderPacksDrawer(); }; });

    const subs = state.packCat === 'All' ? [] : ['All', ...new Set(state.packs.filter((p) => p.category === state.packCat).map((p) => p.subcategory || 'General'))];
    if (!subs.includes(state.packSub)) state.packSub = 'All';
    $('packSubChips').innerHTML = subs.length > 1 ? subs.map((s) => `<button type="button" class="filter-pill ${state.packSub === s ? 'active' : ''}" data-ps="${esc(s)}">${esc(s)}</button>`).join('') : '';
    $('packSubChips').querySelectorAll('[data-ps]').forEach((b) => { b.onclick = () => { state.packSub = b.dataset.ps; renderPacksDrawer(); }; });

    const list = $('packsList');
    const items = state.packs.filter((p) => {
      if (state.packCat !== 'All' && (p.category || 'Custom') !== state.packCat) return false;
      if (state.packSub !== 'All' && (p.subcategory || 'General') !== state.packSub) return false;
      if (q && !`${p.name} ${p.platform} ${p.category} ${p.subcategory} ${p.commands.join(' ')}`.toLowerCase().includes(q)) return false;
      return true;
    });
    list.innerHTML = items.map((p) => `
      <div class="pack-card">
        <div class="pack-card-head">
          <span class="pack-name">${esc(p.name)}</span>
          <span class="dd-tag">${esc(p.platform)}</span>
        </div>
        <div class="muted-text">${esc(p.category || 'Custom')} · ${esc(p.subcategory || 'General')}</div>
        <div class="pack-cmds">${esc(p.commands.join('\n'))}</div>
        <div class="pack-actions">
          <button class="mini-pill active" data-use-ssh="${esc(p.id)}">SSH Builder</button>
          <button class="mini-pill active" data-use-ser="${esc(p.id)}">Serial Builder</button>
          ${p.builtin ? '' : `<button class="mini-pill danger-pill" data-del-pack="${esc(p.id)}">Del</button>`}
        </div>
      </div>
    `).join('') || '<div class="muted-pad">No matching packs.</div>';

    list.querySelectorAll('[data-use-ssh]').forEach((b) => {
      b.onclick = () => {
        const p = state.packs.find((x) => x.id === b.dataset.useSsh);
        if (p) {
          if (p.platform && p.platform !== 'all' && state.platforms[p.platform]) $('cmdBuilderPlatform').value = p.platform;
          populateSshPresetSelect($('cmdBuilderPreset'), $('cmdBuilderPlatform').value, false);
          $('cmdBuilderPreset').value = `pack:${p.id}`;
          setBuilderCommands(p.commands);
          renderCatalogBrowser('ssh');
          renderQuickPresetChips();
          populateTargetGroupSelect(false, `pack:${p.id}`);
          switchWorkspace('ssh');
          $('packsDrawer').classList.add('hidden');
          toast(`Loaded "${p.name}" into SSH Builder.`);
        }
      };
    });
    list.querySelectorAll('[data-use-ser]').forEach((b) => {
      b.onclick = () => {
        const p = state.packs.find((x) => x.id === b.dataset.useSer);
        if (p) {
          if (p.platform && p.platform !== 'all' && state.platforms[p.platform]) $('serPresetPlatform').value = p.platform;
          populateSerialPresetSelect($('serBuilderPreset'), $('serPresetPlatform').value, false);
          $('serBuilderPreset').value = `pack:${p.id}`;
          setSerialBuilderCommands(p.commands);
          renderCatalogBrowser('serial');
          renderQuickPresetChips();
          populateTargetGroupSelect(true, `pack:${p.id}`);
          switchWorkspace('serial');
          $('packsDrawer').classList.add('hidden');
          toast(`Loaded "${p.name}" into Serial Builder.`);
        }
      };
    });
    list.querySelectorAll('[data-del-pack]').forEach((b) => {
      b.onclick = async () => {
        const res = await api(`/api/command-packs/${encodeURIComponent(b.dataset.delPack)}`, { method: 'DELETE' });
        state.packs = res.packs || [];
        refreshCommandGroupUIs();
      };
    });

    renderDictDrawer();
    renderBookmarksDrawer();

    const profList = $('sshProfilesDrawerList');
    profList.innerHTML = state.sshConfig.length ? state.sshConfig.map((h) => `
      <div class="compact-item">
        <span><strong>${esc(h.alias)}</strong> <span class="mono muted-text">${esc(h.hostname)}</span></span>
        <button class="mini-pill active" data-ssh-alias="${esc(h.alias)}">Connect</button>
      </div>
    `).join('') : '<div class="muted-text">No host aliases in ~/.ssh/config.</div>';
    profList.querySelectorAll('[data-ssh-alias]').forEach((b) => {
      b.onclick = () => { $('packsDrawer').classList.add('hidden'); openSshConsole({ host: b.dataset.sshAlias, title: b.dataset.sshAlias }); };
    });
  }

  function renderDictDrawer() {
    const q = ($('dictSearchInput').value || '').toLowerCase().trim();
    const cats = ['All', ...new Set(state.dictionary.map((d) => d.category || 'Custom'))];
    if (!cats.includes(state.dictCat)) state.dictCat = 'All';
    $('dictCatChips').innerHTML = cats.map((c) => `<button type="button" class="filter-pill ${state.dictCat === c ? 'active' : ''}" data-dc="${esc(c)}">${esc(c)}</button>`).join('');
    $('dictCatChips').querySelectorAll('[data-dc]').forEach((b) => { b.onclick = () => { state.dictCat = b.dataset.dc; state.dictSub = 'All'; renderDictDrawer(); }; });

    const subs = state.dictCat === 'All' ? [] : ['All', ...new Set(state.dictionary.filter((d) => d.category === state.dictCat).map((d) => d.subcategory || 'General'))];
    if (!subs.includes(state.dictSub)) state.dictSub = 'All';
    $('dictSubChips').innerHTML = subs.length > 1 ? subs.map((s) => `<button type="button" class="filter-pill ${state.dictSub === s ? 'active' : ''}" data-ds="${esc(s)}">${esc(s)}</button>`).join('') : '';
    $('dictSubChips').querySelectorAll('[data-ds]').forEach((b) => { b.onclick = () => { state.dictSub = b.dataset.ds; renderDictDrawer(); }; });

    const items = state.dictionary.filter((d) => {
      if (state.dictCat !== 'All' && (d.category || 'Custom') !== state.dictCat) return false;
      if (state.dictSub !== 'All' && (d.subcategory || 'General') !== state.dictSub) return false;
      if (q && !`${d.alias} ${d.command} ${d.platform} ${d.category} ${d.subcategory} ${d.description || ''}`.toLowerCase().includes(q)) return false;
      return true;
    });
    const list = $('dictList');
    list.innerHTML = items.map((d) => `
      <div class="pack-card">
        <div class="pack-card-head">
          <span class="pack-name mono">${esc(d.alias)}</span>
          <span class="dd-tag">${esc(d.platform || 'all')}</span>
        </div>
        <div class="muted-text">${esc(d.category)} · ${esc(d.subcategory)}</div>
        <div class="pack-cmds">${esc(d.command)}</div>
        <div class="pack-actions">
          <button class="mini-pill active" data-d-ssh="${esc(d.id)}">+ SSH</button>
          <button class="mini-pill active" data-d-ser="${esc(d.id)}">+ Serial</button>
          <button class="mini-pill" data-d-con="${esc(d.id)}">Send</button>
          ${d.builtin ? '' : `<button class="mini-pill danger-pill" data-d-del="${esc(d.id)}">Del</button>`}
        </div>
      </div>
    `).join('') || '<div class="muted-pad">No dictionary entries match.</div>';

    list.querySelectorAll('[data-d-ssh]').forEach((b) => {
      b.onclick = () => { const d = state.dictionary.find((x) => x.id === b.dataset.dSsh); if (d) { addCommandToQueue(d.command); toast(`Added "${d.alias}" to SSH Builder.`); } };
    });
    list.querySelectorAll('[data-d-ser]').forEach((b) => {
      b.onclick = () => { const d = state.dictionary.find((x) => x.id === b.dataset.dSer); if (d) { addCommandToSerialQueue(d.command); toast(`Added "${d.alias}" to Serial Builder.`); } };
    });
    list.querySelectorAll('[data-d-con]').forEach((b) => {
      b.onclick = () => {
        const d = state.dictionary.find((x) => x.id === b.dataset.dCon);
        const p = state.panes.get(getActiveCid());
        if (d && p && p.ws && p.ws.readyState === WebSocket.OPEN) {
          p.ws.send(JSON.stringify({ type: 'input', data: d.command + '\r' }));
          switchWorkspace('consoles');
          $('packsDrawer').classList.add('hidden');
        } else toast('Open a live SSH/Serial console first.');
      };
    });
    list.querySelectorAll('[data-d-del]').forEach((b) => {
      b.onclick = async () => {
        const res = await api(`/api/dictionary/${encodeURIComponent(b.dataset.dDel)}`, { method: 'DELETE' });
        state.dictionary = res.dictionary || [];
        renderDictDrawer();
      };
    });
  }

  function setBmFormMode(mode) {
    state.bmMode = mode || 'single';
    if ($('bmModeTabs')) $('bmModeTabs').querySelectorAll('[data-bm-mode]').forEach((b) => b.classList.toggle('active', b.dataset.bmMode === state.bmMode));
    if ($('bmSingleFields')) $('bmSingleFields').classList.toggle('hidden', state.bmMode !== 'single');
    if ($('bmSharedFields')) $('bmSharedFields').classList.toggle('hidden', state.bmMode !== 'shared');
    if ($('bmLinesFields')) $('bmLinesFields').classList.toggle('hidden', state.bmMode !== 'lines');
    if ($('bmUserInput')) $('bmUserInput').classList.toggle('hidden', state.bmMode === 'lines');
    if ($('bmPasswordInput')) $('bmPasswordInput').classList.toggle('hidden', state.bmMode === 'lines');
  }

  let ndGrpCtxTarget = '';
  let ndDevCtxTarget = null;
  function hideNdSshCtx() {
    if ($('sshGroupCtxMenu')) $('sshGroupCtxMenu').classList.add('hidden');
    if ($('sshDeviceCtxMenu')) $('sshDeviceCtxMenu').classList.add('hidden');
  }
  function openNdGroupCtx(x, y, grp) {
    hideNdSshCtx();
    ndGrpCtxTarget = grp;
    const m = $('sshGroupCtxMenu');
    if (!m) return;
    m.style.left = `${Math.min(x, window.innerWidth - 240)}px`;
    m.style.top = `${Math.min(y, window.innerHeight - 230)}px`;
    m.classList.remove('hidden');
  }
  function openNdDeviceCtx(x, y, dev) {
    hideNdSshCtx();
    ndDevCtxTarget = dev;
    const m = $('sshDeviceCtxMenu');
    const host = $('sshDeviceGroupChoices');
    if (!m || !host) return;
    const groups = [...new Set([...(state.sshGroups || []), ...(state.bookmarks || []).map((b) => b.category || 'General')])];
    host.innerHTML = groups.map((g) => `<button type="button" class="ctx-item" data-mv-grp="${esc(g)}"><span>${!dev.isSshConfig && (dev.category || 'General') === g ? '✓ ' : '→ '}${esc(g)}</span></button>`).join('');
    host.querySelectorAll('[data-mv-grp]').forEach((b) => {
      b.onclick = async () => { hideNdSshCtx(); await assignNdDeviceToGroup(dev, b.dataset.mvGrp); };
    });
    const eb = m.querySelector('[data-dact="edit"]'); const db = m.querySelector('[data-dact="delete"]');
    if (eb) eb.classList.toggle('hidden', Boolean(dev.isSshConfig));
    if (db) db.classList.toggle('hidden', Boolean(dev.isSshConfig));
    m.style.left = `${Math.min(x, window.innerWidth - 240)}px`;
    m.style.top = `${Math.min(y, window.innerHeight - 310)}px`;
    m.classList.remove('hidden');
  }
  async function assignNdDeviceToGroup(dev, grp) {
    if (dev.isSshConfig) {
      const r = await api('/api/bookmarks', { method: 'POST', body: { name: dev.name, category: grp, host: dev.host, port: dev.port || 22, platform: 'linux', username: dev.username || '' } });
      state.bookmarks = r.bookmarks || []; state.sshGroups = [...new Set([...(state.sshGroups || []), grp])];
    } else if (dev.id) {
      const r = await api(`/api/bookmarks/${encodeURIComponent(dev.id)}/group`, { method: 'PATCH', body: { category: grp } });
      state.bookmarks = r.bookmarks || []; state.sshGroups = r.groups || [];
    }
    state.openSshGroups.add(grp);
    renderBookmarksDrawer();
    renderBookmarkGroupSelect();
    toast(`Moved "${dev.name}" to group "${grp}".`);
  }

  function renderBookmarksDrawer() {
    const list = $('bmList');
    if (!list) return;
    const all = state.bookmarks || [];
    const groupNames = [...new Set([...(state.sshGroups || []), ...all.map((b) => b.category || 'General')])].sort((a, b) => a.localeCompare(b));
    if ($('bmCategoryList')) $('bmCategoryList').innerHTML = groupNames.map((c) => `<option value="${esc(c)}"></option>`).join('');
    if ($('bmSubcategoryList')) $('bmSubcategoryList').innerHTML = [...new Set(all.map((b) => b.subcategory || 'Default'))].map((s) => `<option value="${esc(s)}"></option>`).join('');
    const q = (($('bmSearchInput') && $('bmSearchInput').value) || '').toLowerCase().trim();
    list.innerHTML = '';
    if (!groupNames.length && !all.length) {
      list.innerHTML = '<div class="muted-pad">No SSH Groups yet. Click <strong>+ Group</strong> or <strong>+ Add IPs</strong> to add a set of IPs &amp; passwords!</div>';
      return;
    }
    groupNames.forEach((grp) => {
      const members = all.filter((b) => (b.category || 'General') === grp && (!q || `${b.name} ${b.host} ${b.username} ${b.category} ${b.subcategory} ${b.platform} ${b.notes || ''}`.toLowerCase().includes(q)));
      if (q && !grp.toLowerCase().includes(q) && !members.length) return;
      const isOpen = q ? true : state.openSshGroups.has(grp) || groupNames.length <= 2;
      const folder = document.createElement('div');
      folder.className = 'ssh-group-folder';
      const head = document.createElement('div');
      head.className = 'ssh-group-head';
      head.innerHTML = `
        <span class="ssh-group-title">${isOpen ? '▾' : '▸'} ${esc(grp)} <span class="ssh-group-count">(${members.length})</span></span>
        <span class="ssh-group-actions">
          <button type="button" class="mini-pill" data-gbtn="add">+ IPs</button>
          <button type="button" class="mini-pill active" data-gbtn="sshall" title="Open one SSH tab per device in this group">SSH All</button>
          <button type="button" class="mini-pill active" data-gbtn="load" title="Load group into SSH Collections for log collection">Load</button>
        </span>
      `;
      const body = document.createElement('div');
      body.className = 'ssh-group-body' + (isOpen ? '' : ' hidden');
      head.onclick = (e) => {
        const gb = e.target.closest('[data-gbtn]');
        if (gb) {
          e.stopPropagation();
          if (gb.dataset.gbtn === 'add') {
            state.openSshGroups.add(grp);
            $('bmEditId').value = ''; $('bmForm').reset(); $('bmPortInput').value = '22';
            $('bmCategoryInput').value = grp; setBmFormMode('shared'); $('bmClearPwWrap').classList.add('hidden');
            $('bmForm').classList.remove('hidden'); $('bmTargetsInput').focus();
          } else if (gb.dataset.gbtn === 'sshall') {
            if (!members.length) { toast(`Group "${grp}" is empty.`); return; }
            (async () => {
              $('packsDrawer').classList.add('hidden');
              toast(`Opening ${members.length} SSH tab(s) for "${grp}"...`);
              for (const bm of members) {
                try {
                  const r = await api(`/api/bookmarks/${encodeURIComponent(bm.id)}/connect`, { method: 'POST', body: { log: false } });
                  if (r.console) adoptConsole(r.console, true);
                } catch {}
              }
              switchWorkspace('consoles');
            })();
          } else loadBookmarksIntoSsh(null, grp, 'All');
          return;
        }
        if (state.openSshGroups.has(grp)) state.openSshGroups.delete(grp); else state.openSshGroups.add(grp);
        body.classList.toggle('hidden');
        head.querySelector('.ssh-group-title').innerHTML = `${body.classList.contains('hidden') ? '▸' : '▾'} ${esc(grp)} <span class="ssh-group-count">(${members.length})</span>`;
      };
      head.oncontextmenu = (e) => { e.preventDefault(); e.stopPropagation(); openNdGroupCtx(e.clientX, e.clientY, grp); };
      if (!members.length) {
        body.innerHTML = '<div class="ssh-group-empty">Empty group — click <b>+ IPs</b> or right-click a host to add it here.</div>';
      } else {
        members.forEach((b) => {
          const card = document.createElement('div');
          card.className = 'pack-card';
          card.innerHTML = `
            <div class="pack-card-head">
              <span class="pack-name">${esc(b.name)}</span>
              <span style="display:flex;gap:4px;align-items:center">${b.has_password ? '<span class="bm-lock-badge">Saved</span>' : ''}<span class="dd-tag">${esc(b.platform)}</span></span>
            </div>
            <div class="bm-meta">${esc(b.username ? `${b.username}@` : '')}${esc(b.host)}${Number(b.port) !== 22 ? `:${b.port}` : ''}${b.notes ? ` · ${esc(b.notes)}` : ''}</div>
            <div class="pack-actions">
              <button class="mini-pill active" data-bm-conn="${esc(b.id)}">SSH</button>
              <button class="mini-pill active" data-bm-col="${esc(b.id)}">+ Collect</button>
              <button class="mini-pill" data-bm-edit="${esc(b.id)}">Edit</button>
              <button class="mini-pill danger-pill" data-bm-del="${esc(b.id)}">Del</button>
            </div>
          `;
          card.querySelector('[data-bm-conn]').onclick = async () => {
            try {
              const res = await api(`/api/bookmarks/${encodeURIComponent(b.id)}/connect`, { method: 'POST', body: { log: false } });
              if (res.console) { adoptConsole(res.console, true); switchWorkspace('consoles'); $('packsDrawer').classList.add('hidden'); }
            } catch (err) { toast(err.message); }
          };
          card.querySelector('[data-bm-col]').onclick = () => loadBookmarksIntoSsh([b.id]);
          card.querySelector('[data-bm-edit]').onclick = () => {
            $('bmEditId').value = b.id; $('bmNameInput').value = b.name || '';
            $('bmCategoryInput').value = b.category || 'General'; $('bmSubcategoryInput').value = b.subcategory || 'Default';
            $('bmHostInput').value = b.host || ''; $('bmPortInput').value = String(b.port || 22);
            $('bmPlatformInput').value = b.platform || 'huawei'; $('bmUserInput').value = b.username || '';
            $('bmPasswordInput').value = ''; $('bmPasswordInput').placeholder = b.has_password ? 'Saved (leave blank to keep)' : 'Password (encrypted locally)';
            $('bmClearPwWrap').classList.toggle('hidden', !b.has_password); $('bmClearPwCheck').checked = false;
            $('bmNotesInput').value = b.notes || ''; setBmFormMode('single'); $('bmForm').classList.remove('hidden');
          };
          card.querySelector('[data-bm-del]').onclick = async () => {
            try {
              const res = await api(`/api/bookmarks/${encodeURIComponent(b.id)}`, { method: 'DELETE' });
              state.bookmarks = res.bookmarks || []; renderBookmarksDrawer(); renderBookmarkGroupSelect(); toast('Bookmark deleted.');
            } catch (err) { toast(err.message); }
          };
          card.oncontextmenu = (e) => { e.preventDefault(); e.stopPropagation(); openNdDeviceCtx(e.clientX, e.clientY, b); };
          body.appendChild(card);
        });
      }
      folder.append(head, body);
      list.appendChild(folder);
    });
  }

  function renderBookmarkGroupSelect() {
    const sel = $('sshBookmarkGroupSelect');
    if (!sel) return;
    const all = state.bookmarks || [];
    const groups = new Map();
    all.forEach((b) => {
      const cat = b.category || 'General';
      const sub = b.subcategory || 'Default';
      groups.set(`cat:${cat}`, (groups.get(`cat:${cat}`) || 0) + 1);
      groups.set(`sub:${cat}|||${sub}`, (groups.get(`sub:${cat}|||${sub}`) || 0) + 1);
    });
    const opts = [`<option value="">All Saved Devices (${all.length})</option>`];
    Array.from(groups.entries()).sort((a, b) => a[0].localeCompare(b[0])).forEach(([k, cnt]) => {
      if (k.startsWith('cat:')) {
        const c = k.slice(4);
        opts.push(`<option value="${esc(k)}">${esc(c)} (${cnt})</option>`);
      } else {
        const [c, s] = k.slice(4).split('|||');
        opts.push(`<option value="${esc(k)}">↳ ${esc(c)} › ${esc(s)} (${cnt})</option>`);
      }
    });
    sel.innerHTML = opts.join('');
  }

  const PRESET_CHIP_LABELS = {
    health_check: 'Health',
    quick: 'Quick',
    system: 'System',
    optical: 'Optical',
    interfaces: 'Interfaces',
    routing: 'Routing',
    ospf: 'OSPF',
    bgp: 'BGP',
    static_routes: 'Static',
    vlans: 'VLANs',
    neighbors: 'Neighbors',
    vpn: 'VPN',
    sessions: 'Sessions',
    logs: 'Logs',
    diagnostics: 'Diagnostics',
    full: 'Full Diag',
    config: 'Full Config',
    serial_health: 'Health',
    serial_optical: 'Optical',
    serial_routing_full: 'Routing',
    serial_audit: 'Full Audit',
    serial_config: 'Config',
  };
  const SSH_CHIP_ORDER = [
    'health_check', 'quick', 'system', 'optical', 'interfaces', 'routing',
    'ospf', 'bgp', 'static_routes', 'vlans', 'neighbors', 'vpn', 'sessions',
    'logs', 'diagnostics', 'full', 'config',
  ];
  const SER_CHIP_ORDER = ['serial_health', 'serial_optical', 'serial_routing_full', 'serial_audit', 'serial_config'];

  function presetFriendlyLabel(key) {
    return PRESET_CHIP_LABELS[key] || state.serialScenarios[key] || state.scenarios[key] || key;
  }

  function populateNewGroupScopeSelect(isSerial) {
    const sel = $(isSerial ? 'serNewGroupScope' : 'sshNewGroupScope');
    const plat = $(isSerial ? 'serPresetPlatform' : 'cmdBuilderPlatform').value || 'huawei';
    if (!sel) return;
    const curLabel = state.platforms[plat] || plat;
    const opts = [
      `<option value="${esc(plat)}">${esc(curLabel)} (Current)</option>`,
      `<option value="all">All Device Categories</option>`,
    ];
    Object.entries(state.platforms).forEach(([k, lbl]) => {
      if (k !== plat) opts.push(`<option value="${esc(k)}">${esc(lbl)}</option>`);
    });
    sel.innerHTML = opts.join('');
    sel.value = plat;
  }

  function openNewGroupForm(isSerial) {
    const form = $(isSerial ? 'serNewGroupForm' : 'sshNewGroupForm');
    const inp = $(isSerial ? 'serNewGroupName' : 'sshNewGroupName');
    if (!form || !inp) return;
    populateNewGroupScopeSelect(isSerial);
    form.classList.remove('hidden');
    inp.focus();
  }

  function closeNewGroupForm(isSerial) {
    const form = $(isSerial ? 'serNewGroupForm' : 'sshNewGroupForm');
    const inp = $(isSerial ? 'serNewGroupName' : 'sshNewGroupName');
    if (form) form.classList.add('hidden');
    if (inp) inp.value = '';
  }

  async function submitNewGroupForm(isSerial) {
    const inp = $(isSerial ? 'serNewGroupName' : 'sshNewGroupName');
    const sel = $(isSerial ? 'serNewGroupScope' : 'sshNewGroupScope');
    const name = (inp ? inp.value : '').trim();
    if (!name) { toast('Enter a group name first.'); if (inp) inp.focus(); return; }
    const platform = (sel && sel.value) || $(isSerial ? 'serPresetPlatform' : 'cmdBuilderPlatform').value || 'huawei';
    try {
      const res = await api('/api/command-packs', {
        method: 'POST',
        body: {
          name,
          platform,
          category: 'Custom',
          subcategory: 'User Group',
          scope: 'both',
          commands: [],
          allow_empty: true,
        },
      });
      state.packs = res.packs || [];
      closeNewGroupForm(isSerial);
      const targetVal = `pack:${res.pack.id}`;
      refreshCommandGroupUIs(isSerial ? null : targetVal, isSerial ? targetVal : null);
      const scopeLabel = platform === 'all' ? 'All Device Categories' : (state.platforms[platform] || platform);
      toast(`Created group "${res.pack.name}" (${scopeLabel}) — now selected in "Save to group".`);
    } catch (err) { toast(err.message, 4000); }
  }

  function populateTargetGroupSelect(isSerial, selectValue = null) {
    const sel = $(isSerial ? 'serTargetGroup' : 'cmdTargetGroup');
    if (!sel) return;
    const plat = $(isSerial ? 'serPresetPlatform' : 'cmdBuilderPlatform').value || 'huawei';
    const platLabel = state.platforms[plat] || plat;
    const prevKey = isSerial ? 'serPrevGroupVal' : 'sshPrevGroupVal';
    const desired = selectValue !== null ? selectValue : sel.value;

    const customGroups = state.packs.filter((p) => !p.builtin && (p.platform === plat || p.platform === 'all'));
    const customHtml = customGroups.length
      ? `<optgroup label="Custom Groups">` + customGroups.map((p) => `<option value="pack:${esc(p.id)}">${esc(p.name)} (${p.commands.length})${p.platform === 'all' ? ' · All' : ''}</option>`).join('') + `</optgroup>`
      : '';

    const builtinKeys = [];
    const seen = new Set();
    if (isSerial) {
      Object.keys(state.serialPresets[plat] || {}).forEach((k) => { if (!seen.has(k)) { seen.add(k); builtinKeys.push(k); } });
    }
    Object.keys(state.presets[plat] || {}).forEach((k) => { if (!seen.has(k)) { seen.add(k); builtinKeys.push(k); } });
    const builtinHtml = builtinKeys.length
      ? `<optgroup label="Built-in Groups (${esc(platLabel)})">` + builtinKeys.map((k) => `<option value="preset:${esc(plat)}:${esc(k)}">${esc(presetFriendlyLabel(k))} (${resolveCommands(plat, k).length})</option>`).join('') + `</optgroup>`
      : '';

    sel.innerHTML = `<option value="">Queue only (don't save to group)</option>${customHtml}${builtinHtml}<option value="__new__">＋ Create New Group…</option>`;
    if (desired && desired !== '__new__' && [...sel.options].some((o) => o.value === desired)) {
      sel.value = desired;
    } else {
      sel.value = '';
    }
    state[prevKey] = sel.value;
  }

  function refreshCommandGroupUIs(selectSshGroup = null, selectSerGroup = null) {
    populateSshPresetSelect($('sshPreset'), $('sshPlatform').value);
    populateSshPresetSelect($('cmdBuilderPreset'), $('cmdBuilderPlatform').value, false);
    populateSerialPresetSelect($('serBuilderPreset'), $('serPresetPlatform').value, false);
    renderQuickPresetChips();
    populateTargetGroupSelect(false, selectSshGroup);
    populateTargetGroupSelect(true, selectSerGroup);
    if ($('packsDrawer') && !$('packsDrawer').classList.contains('hidden')) {
      renderPacksDrawer();
    }
  }

  async function saveCommandToSelectedGroup(cmd, isSerial) {
    const clean = String(cmd || '').trim();
    if (!clean) return;
    const sel = $(isSerial ? 'serTargetGroup' : 'cmdTargetGroup');
    const target = sel ? sel.value : '';
    if (!target || target === '__new__') {
      toast('Pick a group in "Save to group" or click "+ Group" first.');
      if (sel) sel.focus();
      return;
    }
    try {
      if (target.startsWith('pack:')) {
        const packId = target.slice(5);
        const res = await api(`/api/command-packs/${encodeURIComponent(packId)}/commands`, {
          method: 'POST',
          body: { command: clean },
        });
        state.packs = res.packs || state.packs;
        refreshCommandGroupUIs(isSerial ? null : target, isSerial ? target : null);
        toast(`Saved "${clean}" to group "${res.pack.name}".`);
      } else if (target.startsWith('preset:')) {
        const [, pPlat, ...rest] = target.split(':');
        const pKey = rest.join(':');
        const res = await api('/api/preset-groups/commands', {
          method: 'POST',
          body: { platform: pPlat, preset: pKey, command: clean },
        });
        state.presetAdditions = res.preset_additions || state.presetAdditions;
        refreshCommandGroupUIs(isSerial ? null : target, isSerial ? target : null);
        const pLabel = state.platforms[pPlat] || pPlat;
        toast(`Saved "${clean}" to "${presetFriendlyLabel(pKey)}" (${pLabel}).`);
      }
    } catch (err) { toast(err.message, 4000); }
  }

  function renderQuickPresetChips() {
    const bindRow = (hostId, order, isSerial) => {
      const host = $(hostId);
      if (!host) return;
      const plat = $(isSerial ? 'serPresetPlatform' : 'cmdBuilderPlatform').value || 'huawei';
      const map = isSerial ? (state.serialPresets[plat] || {}) : (state.presets[plat] || {});
      const stdMap = state.presets[plat] || {};
      const keys = [];
      const seen = new Set();
      order.forEach((k) => { if (map[k] && !seen.has(k)) { seen.add(k); keys.push(k); } });
      Object.keys(map).forEach((k) => { if (!seen.has(k)) { seen.add(k); keys.push(k); } });
      if (isSerial) {
        Object.keys(stdMap).forEach((k) => { if (!seen.has(k) && ['optical', 'ospf', 'bgp', 'static_routes', 'interfaces', 'logs'].includes(k)) { seen.add(k); keys.push(k); } });
      }
      const addMap = state.presetAdditions[plat] || {};
      const allAddMap = state.presetAdditions.all || {};

      const builtinHtml = keys.map((k) => {
        const extra = (addMap[k] || []).length + (allAddMap[k] || []).length;
        const badge = extra ? ` +${extra}` : '';
        return `<button type="button" class="qp-chip" data-qp="${esc(k)}">${esc(presetFriendlyLabel(k))}${esc(badge)}</button>`;
      }).join('');

      const customGroups = state.packs.filter((p) => !p.builtin && (p.platform === plat || p.platform === 'all'));
      const customHtml = customGroups.map((p) => {
        const scopeHint = p.platform === 'all' ? ' · All' : '';
        return `<button type="button" class="qp-chip qp-custom" data-cg="${esc(p.id)}" title="${esc(p.name)} (${p.commands.length} cmds${scopeHint})"><span>${esc(p.name)} (${p.commands.length})</span><span class="qp-del" data-del-grp="${esc(p.id)}" title="Delete group">×</span></button>`;
      }).join('');

      const addBtnHtml = `<button type="button" class="qp-chip qp-add" data-add-grp="1" title="Create a new command group for this device category or all categories">+ Group</button>`;
      host.innerHTML = builtinHtml + customHtml + addBtnHtml;

      host.querySelectorAll('[data-qp]').forEach((btn) => {
        btn.onclick = () => {
          const pk = btn.dataset.qp;
          const cmds = resolveCommands(plat, pk);
          if (isSerial) {
            setSerialBuilderCommands(cmds);
            $('serBuilderPreset').value = pk;
          } else {
            setBuilderCommands(cmds);
            $('cmdBuilderPreset').value = pk;
          }
          populateTargetGroupSelect(isSerial, `preset:${plat}:${pk}`);
          host.querySelectorAll('.qp-chip').forEach((x) => x.classList.toggle('active', x === btn));
          toast(`Loaded "${presetFriendlyLabel(pk)}" (${cmds.length} commands) — click Apply or Collect.`);
        };
      });

      host.querySelectorAll('[data-cg]').forEach((btn) => {
        btn.onclick = async (e) => {
          const delEl = e.target.closest('[data-del-grp]');
          if (delEl) {
            e.stopPropagation();
            const gid = delEl.dataset.delGrp;
            const grp = state.packs.find((p) => p.id === gid);
            if (!grp || !window.confirm(`Delete custom group "${grp.name}"?`)) return;
            try {
              const res = await api(`/api/command-packs/${encodeURIComponent(gid)}`, { method: 'DELETE' });
              state.packs = res.packs || [];
              refreshCommandGroupUIs();
              toast(`Deleted group "${grp.name}".`);
            } catch (err) { toast(err.message); }
            return;
          }
          const gid = btn.dataset.cg;
          const grp = state.packs.find((p) => p.id === gid);
          if (!grp) return;
          if (isSerial) {
            setSerialBuilderCommands(grp.commands);
            $('serBuilderPreset').value = `pack:${grp.id}`;
          } else {
            setBuilderCommands(grp.commands);
            $('cmdBuilderPreset').value = `pack:${grp.id}`;
          }
          populateTargetGroupSelect(isSerial, `pack:${grp.id}`);
          host.querySelectorAll('.qp-chip').forEach((x) => x.classList.toggle('active', x === btn));
          toast(`Loaded group "${grp.name}" (${grp.commands.length} commands).`);
        };
      });

      const addChip = host.querySelector('[data-add-grp]');
      if (addChip) addChip.onclick = () => openNewGroupForm(isSerial);
    };
    bindRow('sshQuickPresetChips', SSH_CHIP_ORDER, false);
    bindRow('serQuickPresetChips', SER_CHIP_ORDER, true);
  }

  async function loadBookmarksIntoSsh(ids = null, overrideCategory = '', overrideSubcategory = '') {
    const cat = overrideCategory || (state.bmCat !== 'All' ? state.bmCat : '');
    const sub = overrideSubcategory || (state.bmSub !== 'All' ? state.bmSub : '');
    const body = ids ? { ids } : { category: cat, subcategory: sub };
    if (!ids && !body.category) {
      const allIds = (state.bookmarks || []).map((b) => b.id);
      if (!allIds.length) { toast('No saved device bookmarks yet. Click "+ Add Device / Group" to create one.'); return; }
      body.ids = allIds;
    }
    try {
      const res = await api('/api/bookmarks/load-to-vault', { method: 'POST', body });
      state.vault = res.vault || state.vault;
      updateVaultUi();
      const presetKey = $('sshPreset').value || 'quick';
      const existingKeys = new Set(state.sshJobs.map((j) => `${j.device.ip}:${j.device.port}`));
      let added = 0;
      (res.jobs || []).forEach((j) => {
        const key = `${j.host}:${j.port || 22}`;
        if (existingKeys.has(key)) return;
        existingKeys.add(key);
        const plat = j.platform && state.presets[j.platform] ? j.platform : 'huawei';
        const cmds = resolveCommands(plat, presetKey);
        state.sshJobs.push({
          id: j.id || `bm-${Date.now()}-${added}`,
          scenario: j.category ? `${j.category}${j.subcategory ? ` › ${j.subcategory}` : ''}` : 'Bookmarks',
          device: { ip: j.host, port: Number(j.port || 22), device_type: plat },
          credential_group: j.credential_group || 'default',
          preset: presetKey,
          commands: cmds,
          label: j.name || j.host,
        });
        added += 1;
      });
      renderSshTable();
      switchWorkspace('ssh');
      $('packsDrawer').classList.add('hidden');
      toast(`Loaded ${added} device(s) & ${res.loaded_credentials || 0} individual encrypted login(s) into SSH Queue.`);
    } catch (err) { toast(err.message); }
  }

  // ---- Kali-Style Live Command Suggestions (Consoles) ----
  const CMD_HIST_KEY = 'netdesk_console_cmd_history_v1';
  const SECRET_CMD_RE = /(?:password|passwd|passphrase|secret|api[_-]?key|token)\s*[=: ]/i;

  function loadCmdHistory() {
    try {
      const arr = JSON.parse(localStorage.getItem(CMD_HIST_KEY) || '[]');
      return Array.isArray(arr) ? arr.filter((x) => typeof x === 'string' && x.trim()) : [];
    } catch { return []; }
  }

  function recordCmdHistory(cmd) {
    const clean = String(cmd || '').trim();
    if (clean.length < 3 || clean.length > 180 || SECRET_CMD_RE.test(clean)) return;
    const hist = loadCmdHistory().filter((x) => x !== clean);
    hist.unshift(clean);
    try { localStorage.setItem(CMD_HIST_KEY, JSON.stringify(hist.slice(0, 150))); } catch {}
    rebuildSuggestIndex();
  }

  function rebuildSuggestIndex() {
    const out = [];
    const seen = new Set();
    (state.dictionary || []).forEach((d) => {
      if (!d || !d.command) return;
      out.push({ cmd: d.command, alias: d.alias || '', tag: d.alias ? `dict:${d.alias}` : (d.platform || 'dict'), rank: 1 });
      seen.add(d.command.toLowerCase());
    });
    loadCmdHistory().forEach((h) => {
      const low = h.toLowerCase();
      if (seen.has(low)) return;
      seen.add(low);
      out.push({ cmd: h, alias: '', tag: 'hist', rank: 2 });
    });
    Object.entries(state.catalog || {}).forEach(([plat, cats]) => {
      const shortPlat = plat.includes('huawei') ? 'HW' : plat.includes('nxos') ? 'NX-OS' : 'Cisco';
      Object.values(cats || {}).forEach((subs) => {
        Object.values(subs || {}).forEach((cmds) => {
          (cmds || []).forEach((entry) => {
            const c = typeof entry === 'string' ? entry : (entry && entry.cmd) || '';
            if (!c || seen.has(c.toLowerCase())) return;
            seen.add(c.toLowerCase());
            out.push({ cmd: c, alias: '', tag: shortPlat, rank: 3 });
          });
        });
      });
    });
    state.suggestIndex = out;
  }

  function hideLiveSuggestions() {
    state.activeSuggestions = [];
    if ($('liveSuggestBar')) $('liveSuggestBar').classList.add('hidden');
  }

  function acceptLiveSuggestion(pane, item, execute = false) {
    if (!pane || !item || !pane.ws || pane.ws.readyState !== WebSocket.OPEN || pane.locked) return;
    const typed = pane.typedBuf || '';
    let payload = '';
    if (typed && item.cmd.toLowerCase().startsWith(typed.toLowerCase())) {
      payload = item.cmd.slice(typed.length);
    } else {
      payload = '\x7f'.repeat(typed.length) + item.cmd;
    }
    if (execute) {
      payload += '\r';
      recordCmdHistory(item.cmd);
      pane.typedBuf = '';
      hideLiveSuggestions();
    } else {
      pane.typedBuf = item.cmd;
      updateLiveSuggestions(pane);
    }
    pane.ws.send(JSON.stringify({ type: 'input', data: payload }));
    pane.term.focus();
  }

  function updateLiveSuggestions(pane) {
    if (!prefs.liveSuggest || state.ws !== 'consoles' || !$('liveSuggestBar') || !$('liveSuggestList')) {
      hideLiveSuggestions();
      return;
    }
    if (!pane || pane.cid !== getActiveCid() || pane.isPasswordPrompt) {
      hideLiveSuggestions();
      return;
    }
    try {
      if (pane.term.buffer && pane.term.buffer.active.type === 'alternate') { hideLiveSuggestions(); return; }
    } catch {}
    const typed = (pane.typedBuf || '').trimStart();
    if (typed.length < 2) { hideLiveSuggestions(); return; }
    const q = typed.toLowerCase();
    const matches = [];
    const seen = new Set();
    const push = (it, score) => {
      const k = it.cmd.toLowerCase();
      if (k === q || seen.has(k)) return;
      seen.add(k);
      matches.push({ ...it, score });
    };
    (state.suggestIndex || []).forEach((it) => {
      const cLow = it.cmd.toLowerCase();
      const aLow = (it.alias || '').toLowerCase();
      if (aLow && aLow.startsWith(q)) push(it, 100 - aLow.length);
      else if (cLow.startsWith(q)) push(it, (it.rank === 2 ? 85 : it.rank === 1 ? 80 : 70) - Math.min(30, cLow.length - q.length));
      else if (q.length >= 3 && (cLow.includes(q) || aLow.includes(q))) push(it, 40 - it.rank * 5);
    });
    matches.sort((a, b) => b.score - a.score);
    const top = matches.slice(0, 5);
    state.activeSuggestions = top;
    if (!top.length) { $('liveSuggestBar').classList.add('hidden'); return; }
    $('liveSuggestPrefix').textContent = typed;
    $('liveSuggestList').innerHTML = '';
    top.forEach((it) => {
      const chip = document.createElement('div');
      chip.className = 'suggest-chip';
      chip.innerHTML = `<span>${esc(it.cmd)}</span><span class="suggest-tag">${esc(it.tag)}</span><button type="button" class="suggest-run" title="Insert &amp; Run">▶</button>`;
      chip.onclick = (e) => acceptLiveSuggestion(pane, it, Boolean(e.target.closest('.suggest-run')));
      $('liveSuggestList').appendChild(chip);
    });
    $('liveSuggestBar').classList.remove('hidden');
  }

  function trackTypedInput(pane, data) {
    if (!pane || !data) return;
    if (pane.isPasswordPrompt) { pane.typedBuf = ''; hideLiveSuggestions(); return; }
    try {
      if (pane.term.buffer && pane.term.buffer.active.type === 'alternate') { pane.typedBuf = ''; hideLiveSuggestions(); return; }
    } catch {}
    if (data === '\r' || data === '\n') {
      if (pane.typedBuf) recordCmdHistory(pane.typedBuf);
      pane.typedBuf = '';
      hideLiveSuggestions();
      return;
    }
    if (data === '\x7f' || data === '\b') { pane.typedBuf = pane.typedBuf.slice(0, -1); updateLiveSuggestions(pane); return; }
    if (data === '\x03' || data === '\x15' || data === '\x04' || data.startsWith('\x1b')) { pane.typedBuf = ''; hideLiveSuggestions(); return; }
    if (!/[\x00-\x1f\x7f]/.test(data)) { pane.typedBuf = (pane.typedBuf + data).slice(-160); updateLiveSuggestions(pane); }
  }

  // ---- Workspace Profiles ----
  const WS_PROFILES_KEY = 'netdesk_workspace_profiles_v1';
  const BUILTIN_WS_PROFILES = [
    { id: 'ws-netops', name: 'Network Ops', termTheme: 'obsidian', termFont: 'jetbrains', termFontSize: 13.5, termLineHeight: 1.14, liveSuggest: true, builtin: true },
    { id: 'ws-paper', name: 'Daylight Docs', termTheme: 'parchment', termFont: 'cascadia', termFontSize: 14, termLineHeight: 1.22, liveSuggest: true, builtin: true },
    { id: 'ws-kali', name: 'Cyber / Kali', termTheme: 'cobalt2', termFont: 'firacode', termFontSize: 13.5, termLineHeight: 1.14, liveSuggest: true, builtin: true },
  ];
  function loadCustomWsProfiles() {
    try { const a = JSON.parse(localStorage.getItem(WS_PROFILES_KEY) || '[]'); return Array.isArray(a) ? a : []; } catch { return []; }
  }
  function renderWorkspaceProfiles() {
    const host = $('workspaceProfileList');
    if (!host) return;
    const all = [...BUILTIN_WS_PROFILES, ...loadCustomWsProfiles()];
    host.innerHTML = '';
    all.forEach((wp) => {
      const chip = document.createElement('span');
      chip.className = 'ws-profile-chip';
      chip.innerHTML = `<span>${esc(wp.name)}</span>${wp.builtin ? '' : '<span class="ws-profile-del" title="Delete">×</span>'}`;
      chip.onclick = (e) => {
        if (e.target.closest('.ws-profile-del')) {
          try { localStorage.setItem(WS_PROFILES_KEY, JSON.stringify(loadCustomWsProfiles().filter((x) => x.id !== wp.id))); } catch {}
          renderWorkspaceProfiles();
          return;
        }
        prefs.termTheme = wp.termTheme || prefs.termTheme;
        prefs.termFont = wp.termFont || prefs.termFont;
        prefs.termFontSize = wp.termFontSize || prefs.termFontSize;
        prefs.termLineHeight = wp.termLineHeight || prefs.termLineHeight;
        if (wp.liveSuggest !== undefined) prefs.liveSuggest = Boolean(wp.liveSuggest);
        applyThemeAndFont();
        toast(`Applied workspace: ${wp.name}`);
      };
      host.appendChild(chip);
    });
  }

  function updateStorageUi(statusObj, dsnText = '') {
    if (!statusObj) return;
    state.storage = statusObj;
    const badge = $('storageModeBadge');
    if (badge) {
      badge.textContent = statusObj.connected ? `PostgreSQL (${statusObj.schema})` : (statusObj.mode === 'local-fallback' ? 'Local Fallback' : 'Local JSON');
      badge.className = `pill-info ${statusObj.connected ? 'pill-ok' : ''}`;
    }
    const detail = $('storageDetailText');
    if (detail && statusObj.detail) detail.textContent = statusObj.detail;
    const en = $('storagePgEnabled');
    if (en) en.checked = Boolean(statusObj.enabled);
    if (dsnText && $('storagePgDsn')) $('storagePgDsn').value = dsnText;
  }

  // ---- Command Palette ----
  function openPalette() {
    $('paletteModal').classList.remove('hidden');
    $('paletteInput').value = '';
    renderPalette('');
    $('paletteInput').focus();
  }

  function renderPalette(q) {
    const query = q.toLowerCase().trim();
    const actions = [
      { label: 'Workspace: SSH Collections', tag: 'Alt+1', run: () => switchWorkspace('ssh') },
      { label: 'Workspace: Serial Workspace', tag: 'Alt+2', run: () => switchWorkspace('serial') },
      { label: 'Workspace: Live Consoles', tag: 'Alt+3', run: () => switchWorkspace('consoles') },
      { label: 'Workspace: History & Diff', tag: 'Alt+4', run: () => switchWorkspace('history') },
      { label: 'Workspace: Tools & Doctor', tag: 'Alt+5', run: () => switchWorkspace('tools') },
      { label: 'New Local Shell Tab', tag: 'Shell', run: () => openSshConsole({ local_shell: true }) },
      { label: 'Move Active Tab to New Window', tag: 'Tab', run: () => detachConsoleTabToNewWindow(getActiveTab()) },
      { label: 'Open Appearance & Settings', tag: 'Ctrl+,', run: () => $('settingsDrawer').classList.remove('hidden') },
      { label: 'Open Command Packs & Profiles', tag: 'Ctrl+Shift+S', run: () => { renderPacksDrawer(); $('packsDrawer').classList.remove('hidden'); } },
      { label: 'Toggle Zen Mode', tag: 'Alt+f', run: toggleZen },
      { label: 'Forget All Session Credentials', tag: 'Vault', run: clearAllVault },
      ...Object.entries(THEMES).map(([k, t]) => ({ label: `Theme: ${t.label}`, tag: t.category, run: () => { prefs.termTheme = k; applyThemeAndFont(); } })),
      ...Object.entries(FONTS).map(([k, f]) => ({ label: `Font: ${f.label}`, tag: f.tag, run: () => { prefs.termFont = k; applyThemeAndFont(); } })),
      ...state.bookmarks.map((bm) => ({
        label: `Bookmark [${bm.category} › ${bm.subcategory}]: ${bm.name} (${bm.host})`,
        tag: bm.has_password ? 'SSH 🔒' : 'SSH',
        run: async () => {
          try {
            const res = await api(`/api/bookmarks/${encodeURIComponent(bm.id)}/connect`, { method: 'POST', body: { log: false } });
            if (res.console) { adoptConsole(res.console, true); switchWorkspace('consoles'); }
          } catch (err) { toast(err.message); }
        },
      })),
      ...state.sshConfig.map((h) => ({ label: `SSH: ${h.alias}`, tag: h.hostname || 'host', run: () => openSshConsole({ host: h.alias, title: h.alias }) })),
    ];
    const filtered = actions.filter((a) => !query || `${a.label} ${a.tag}`.toLowerCase().includes(query)).slice(0, 40);
    const list = $('paletteList');
    list.innerHTML = filtered.map((a, i) => `<button class="dd-row" data-pi="${i}"><span class="dd-title">${esc(a.label)}</span><span class="dd-tag">${esc(a.tag)}</span></button>`).join('');
    list.querySelectorAll('[data-pi]').forEach((b) => {
      b.onclick = () => { $('paletteModal').classList.add('hidden'); filtered[Number(b.dataset.pi)].run(); };
    });
  }

  function toggleZen() {
    state.zen = !state.zen;
    document.body.classList.toggle('zen-mode', state.zen);
    $('exitZenBtn').classList.toggle('hidden', !state.zen);
    setTimeout(() => refitActiveTab(), 30);
  }

  async function clearAllVault() {
    await api('/api/vault/clear', { method: 'POST' });
    state.vault = [];
    updateVaultUi();
    renderSshTable();
    toast('All in-memory credentials cleared.');
  }

  function wireEvents() {
    // Workspace switcher
    document.querySelectorAll('.mode-btn, #workspaceDropdown [data-ws]').forEach((b) => {
      b.onclick = () => switchWorkspace(b.dataset.ws);
    });
    $('workspaceNavBtn').onclick = (e) => { e.stopPropagation(); const h = $('workspaceDropdown').classList.contains('hidden'); closeAllDropdowns(); if (h) $('workspaceDropdown').classList.remove('hidden'); };
    $('tabDropdownBtn').onclick = (e) => { e.stopPropagation(); const h = $('tabDropdownMenu').classList.contains('hidden'); closeAllDropdowns(); if (h) $('tabDropdownMenu').classList.remove('hidden'); };
    $('newConsoleBtn').onclick = (e) => { e.stopPropagation(); const h = $('newConsoleMenu').classList.contains('hidden'); closeAllDropdowns(); if (h) $('newConsoleMenu').classList.remove('hidden'); };
    document.querySelectorAll('[data-new-console]').forEach((b) => {
      b.onclick = () => {
        closeAllDropdowns();
        if (b.dataset.newConsole === 'local') openSshConsole({ local_shell: true });
        else if (b.dataset.newConsole === 'serial') switchWorkspace('serial');
        else switchWorkspace('consoles');
      };
    });
    document.addEventListener('click', (e) => {
      if (!e.target.closest('.tab-dropdown-anchor') && !e.target.closest('.ctx-menu')) closeAllDropdowns();
    });

    // Top bar icon buttons
    $('splitRowBtn').onclick = () => splitActivePane('row');
    $('splitColBtn').onclick = () => splitActivePane('col');
    $('zoomPaneBtn').onclick = () => { const t = getActiveTab(); if (t) { t.zoomed = !t.zoomed; renderConsoleWorkspace(); } };
    $('findTermBtn').onclick = () => { $('termFindBar').classList.toggle('hidden'); $('termFindInput').focus(); };
    $('termFindClose').onclick = () => $('termFindBar').classList.add('hidden');
    $('termFindNext').onclick = () => { const p = state.panes.get(getActiveCid()); if (p) p.search.findNext($('termFindInput').value, { caseSensitive: $('termFindCase').classList.contains('active'), regex: $('termFindRegex').classList.contains('active') }); };
    $('termFindPrev').onclick = () => { const p = state.panes.get(getActiveCid()); if (p) p.search.findPrevious($('termFindInput').value, { caseSensitive: $('termFindCase').classList.contains('active'), regex: $('termFindRegex').classList.contains('active') }); };
    $('termFindCase').onclick = () => $('termFindCase').classList.toggle('active');
    $('termFindRegex').onclick = () => $('termFindRegex').classList.toggle('active');
    $('broadcastBtn').onclick = () => { state.broadcast = !state.broadcast; updatePaneFocusStyles(); toast(state.broadcast ? 'Broadcast input ON' : 'Broadcast input OFF'); };
    $('paletteBtn').onclick = openPalette;
    $('statusPaletteBtn').onclick = openPalette;
    $('packsBtn').onclick = () => { renderPacksDrawer(); $('packsDrawer').classList.toggle('hidden'); };
    $('statusPacksBtn').onclick = () => { renderPacksDrawer(); $('packsDrawer').classList.toggle('hidden'); };
    $('closePacksBtn').onclick = () => $('packsDrawer').classList.add('hidden');
    $('reloadUiBtn').onclick = () => location.reload();
    $('zenBtn').onclick = toggleZen;
    $('exitZenBtn').onclick = toggleZen;
    $('settingsBtn').onclick = () => $('settingsDrawer').classList.toggle('hidden');
    $('statusSettingsBtn').onclick = () => $('settingsDrawer').classList.toggle('hidden');
    $('statusThemeBtn').onclick = () => $('settingsDrawer').classList.toggle('hidden');
    $('closeSettingsBtn').onclick = () => $('settingsDrawer').classList.add('hidden');
    $('statusHelpBtn').onclick = () => $('shortcutsModal').classList.remove('hidden');
    $('closeModalBtn').onclick = () => $('shortcutsModal').classList.add('hidden');

    // Settings drawer controls
    $('themeFilterRow').querySelectorAll('[data-theme-cat]').forEach((b) => {
      b.onclick = () => {
        state.themeCat = b.dataset.themeCat;
        $('themeFilterRow').querySelectorAll('.filter-pill').forEach((x) => x.classList.toggle('active', x === b));
        renderSettingsPickers();
      };
    });
    $('termFontSizeSlider').oninput = (e) => { prefs.termFontSize = Number(e.target.value); applyThemeAndFont(); };
    $('termDecBtn').onclick = () => { prefs.termFontSize = Math.max(11, prefs.termFontSize - 0.5); applyThemeAndFont(); };
    $('termIncBtn').onclick = () => { prefs.termFontSize = Math.min(28, prefs.termFontSize + 0.5); applyThemeAndFont(); };
    $('termResetBtn').onclick = () => { prefs.termFontSize = 15; applyThemeAndFont(); };
    $('termLetterSpacingSlider').oninput = (e) => { prefs.termLetterSpacing = Number(e.target.value); applyThemeAndFont(); };
    document.querySelectorAll('[data-term-lh]').forEach((b) => { b.onclick = () => { prefs.termLineHeight = Number(b.dataset.termLh); applyThemeAndFont(); }; });
    document.querySelectorAll('[data-term-pad]').forEach((b) => { b.onclick = () => { prefs.termPadding = Number(b.dataset.termPad); applyThemeAndFont(); }; });
    document.querySelectorAll('[data-cursor]').forEach((b) => { b.onclick = () => { prefs.termCursorStyle = b.dataset.cursor; applyThemeAndFont(); }; });
    if ($('uiFontSizeSlider')) $('uiFontSizeSlider').oninput = (e) => { prefs.uiFontSize = Number(e.target.value); applyThemeAndFont(); };
    if ($('uiDecBtn')) $('uiDecBtn').onclick = () => { prefs.uiFontSize = Math.max(12, prefs.uiFontSize - 0.5); applyThemeAndFont(); };
    if ($('uiIncBtn')) $('uiIncBtn').onclick = () => { prefs.uiFontSize = Math.min(20, prefs.uiFontSize + 0.5); applyThemeAndFont(); };
    if ($('uiResetBtn')) $('uiResetBtn').onclick = () => { prefs.uiFontSize = 14; applyThemeAndFont(); };
    if ($('statusUiDecBtn')) $('statusUiDecBtn').onclick = () => { prefs.uiFontSize = Math.max(12, prefs.uiFontSize - 0.5); applyThemeAndFont(); };
    if ($('statusUiIncBtn')) $('statusUiIncBtn').onclick = () => { prefs.uiFontSize = Math.min(20, prefs.uiFontSize + 0.5); applyThemeAndFont(); };
    if ($('uiSizePresets')) $('uiSizePresets').querySelectorAll('[data-ui-size]').forEach((b) => { b.onclick = () => { prefs.uiFontSize = Number(b.dataset.uiSize); applyThemeAndFont(); }; });
    if ($('sshLoadGroupBtn')) $('sshLoadGroupBtn').onclick = () => {
      const val = ($('sshBookmarkGroupSelect') && $('sshBookmarkGroupSelect').value) || '';
      if (!val) loadBookmarksIntoSsh(null, '', '');
      else if (val.startsWith('cat:')) loadBookmarksIntoSsh(null, val.slice(4), 'All');
      else if (val.startsWith('sub:')) {
        const [c, s] = val.slice(4).split('|||');
        loadBookmarksIntoSsh(null, c, s);
      }
    };
    if ($('sshAddDeviceBmBtn')) $('sshAddDeviceBmBtn').onclick = () => {
      renderPacksDrawer();
      switchDrawerTab('profiles');
      $('packsDrawer').classList.remove('hidden');
      $('bmEditId').value = ''; $('bmForm').reset(); $('bmPortInput').value = '22';
      $('bmClearPwWrap').classList.add('hidden');
      $('bmForm').classList.remove('hidden');
      $('bmNameInput').focus();
    };
    $('cursorBlinkCheck').onchange = (e) => { prefs.termCursorBlink = e.target.checked; applyThemeAndFont(); };
    $('copyOnSelectCheck').onchange = (e) => { prefs.copyOnSelect = e.target.checked; savePrefs(); };
    if ($('liveSuggestCheck')) $('liveSuggestCheck').onchange = (e) => { prefs.liveSuggest = e.target.checked; applyThemeAndFont(); };
    if ($('statusSuggestBtn')) $('statusSuggestBtn').onclick = () => { prefs.liveSuggest = !prefs.liveSuggest; applyThemeAndFont(); toast(prefs.liveSuggest ? 'Live command suggestions ON.' : 'Live command suggestions OFF.'); };
    if ($('saveWorkspaceProfileBtn')) $('saveWorkspaceProfileBtn').onclick = () => {
      const name = window.prompt('Workspace profile name (e.g. Core Maintenance):');
      if (!name || !name.trim()) return;
      const custom = loadCustomWsProfiles();
      custom.push({ id: `ws-c-${Date.now().toString(36)}`, name: name.trim().slice(0, 32), termTheme: prefs.termTheme, termFont: prefs.termFont, termFontSize: prefs.termFontSize, termLineHeight: prefs.termLineHeight, liveSuggest: prefs.liveSuggest });
      try { localStorage.setItem(WS_PROFILES_KEY, JSON.stringify(custom)); } catch {}
      renderWorkspaceProfiles();
      toast(`Saved workspace "${name.trim()}".`);
    };
    if ($('sshOpenBookmarksBtn')) $('sshOpenBookmarksBtn').onclick = () => { renderPacksDrawer(); switchDrawerTab('profiles'); $('packsDrawer').classList.remove('hidden'); };
    if ($('bmSearchInput')) $('bmSearchInput').oninput = renderBookmarksDrawer;
    if ($('toggleNewBmBtn')) $('toggleNewBmBtn').onclick = () => {
      if ($('bmForm').classList.contains('hidden')) {
        $('bmEditId').value = ''; $('bmForm').reset(); $('bmPortInput').value = '22';
        $('bmCategoryInput').value = state.bmCat !== 'All' ? state.bmCat : '';
        $('bmSubcategoryInput').value = state.bmSub !== 'All' ? state.bmSub : '';
        $('bmPasswordInput').placeholder = 'Password (encrypted locally with 0600 key)';
        $('bmClearPwWrap').classList.add('hidden');
      }
      $('bmForm').classList.toggle('hidden');
    };
    if ($('cancelBmBtn')) $('cancelBmBtn').onclick = () => $('bmForm').classList.add('hidden');
    if ($('bmLoadCatBtn')) $('bmLoadCatBtn').onclick = () => loadBookmarksIntoSsh(null);
    if ($('bmModeTabs')) $('bmModeTabs').onclick = (e) => { const b = e.target.closest('[data-bm-mode]'); if (b) setBmFormMode(b.dataset.bmMode); };
    if ($('newSshGroupBtn')) $('newSshGroupBtn').onclick = async () => {
      const name = window.prompt('New SSH Group name (e.g. Customer A, Core DC):');
      if (!name || !name.trim()) return;
      const r = await api('/api/ssh-groups', { method: 'POST', body: { name: name.trim() } });
      state.sshGroups = r.groups || []; state.openSshGroups.add(name.trim());
      renderBookmarksDrawer(); renderBookmarkGroupSelect(); toast(`Created SSH Group "${name.trim()}".`);
    };
    if ($('sshGroupCtxMenu')) $('sshGroupCtxMenu').onclick = async (e) => {
      const it = e.target.closest('[data-gact]'); if (!it || !ndGrpCtxTarget) return;
      const grp = ndGrpCtxTarget; const act = it.dataset.gact; hideNdSshCtx();
      if (act === 'collect') loadBookmarksIntoSsh(null, grp, 'All');
      else if (act === 'open-all') {
        const mem = (state.bookmarks || []).filter((b) => (b.category || 'General') === grp);
        for (const bm of mem) { const r = await api(`/api/bookmarks/${encodeURIComponent(bm.id)}/connect`, { method: 'POST', body: { log: false } }); if (r.console) adoptConsole(r.console, true); }
        if (mem.length) { switchWorkspace('consoles'); $('packsDrawer').classList.add('hidden'); }
      } else if (act === 'add-ips') {
        state.openSshGroups.add(grp); $('bmEditId').value = ''; $('bmForm').reset(); $('bmPortInput').value = '22';
        $('bmCategoryInput').value = grp; setBmFormMode('shared'); $('bmClearPwWrap').classList.add('hidden'); $('bmForm').classList.remove('hidden');
      } else if (act === 'rename') {
        const nx = window.prompt(`Rename group "${grp}" to:`, grp); if (!nx || !nx.trim()) return;
        const r = await api('/api/ssh-groups', { method: 'PUT', body: { old_name: grp, new_name: nx.trim() } });
        state.sshGroups = r.groups || []; state.bookmarks = r.bookmarks || []; state.openSshGroups.add(nx.trim());
        renderBookmarksDrawer(); renderBookmarkGroupSelect();
      } else if (act === 'delete') {
        if (!window.confirm(`Delete group "${grp}"? (Devices move to General)`)) return;
        const r = await api(`/api/ssh-groups/${encodeURIComponent(grp)}?delete_devices=false`, { method: 'DELETE' });
        state.sshGroups = r.groups || []; state.bookmarks = r.bookmarks || [];
        renderBookmarksDrawer(); renderBookmarkGroupSelect();
      }
    };
    if ($('sshDeviceCtxMenu')) $('sshDeviceCtxMenu').onclick = async (e) => {
      const it = e.target.closest('[data-dact]'); if (!it || !ndDevCtxTarget) return;
      const dev = ndDevCtxTarget; const act = it.dataset.dact; hideNdSshCtx();
      if (act === 'connect') {
        if (dev.isSshConfig) openSshConsole({ host: dev.name, title: dev.name });
        else { const r = await api(`/api/bookmarks/${encodeURIComponent(dev.id)}/connect`, { method: 'POST', body: { log: false } }); if (r.console) { adoptConsole(r.console, true); switchWorkspace('consoles'); $('packsDrawer').classList.add('hidden'); } }
      } else if (act === 'collect' && !dev.isSshConfig) loadBookmarksIntoSsh([dev.id]);
      else if (act === 'new-group') { const g = window.prompt('Create new SSH Group & add this device:'); if (g && g.trim()) await assignNdDeviceToGroup(dev, g.trim()); }
      else if (act === 'edit' && !dev.isSshConfig) {
        $('bmEditId').value = dev.id; $('bmNameInput').value = dev.name || '';
        $('bmCategoryInput').value = dev.category || 'General'; $('bmSubcategoryInput').value = dev.subcategory || 'Default';
        $('bmHostInput').value = dev.host || ''; $('bmPortInput').value = String(dev.port || 22);
        $('bmPlatformInput').value = dev.platform || 'huawei'; $('bmUserInput').value = dev.username || '';
        $('bmPasswordInput').value = ''; $('bmClearPwWrap').classList.toggle('hidden', !dev.has_password);
        $('bmNotesInput').value = dev.notes || ''; setBmFormMode('single'); $('bmForm').classList.remove('hidden');
      }
      else if (act === 'delete' && !dev.isSshConfig) {
        const r = await api(`/api/bookmarks/${encodeURIComponent(dev.id)}`, { method: 'DELETE' });
        state.bookmarks = r.bookmarks || []; renderBookmarksDrawer(); renderBookmarkGroupSelect();
      }
    };
    document.addEventListener('click', (e) => { if (!e.target.closest('#sshGroupCtxMenu') && !e.target.closest('#sshDeviceCtxMenu')) hideNdSshCtx(); });

    if ($('bmForm')) $('bmForm').onsubmit = async (e) => {
      e.preventDefault();
      const editId = $('bmEditId').value.trim();
      const category = $('bmCategoryInput').value.trim() || 'General';
      const subcategory = $('bmSubcategoryInput').value.trim() || 'Default';
      const platform = $('bmPlatformInput').value || 'huawei';
      const notes = $('bmNotesInput').value.trim();
      try {
        if (!editId && (state.bmMode === 'shared' || state.bmMode === 'lines')) {
          const res = await api('/api/bookmarks/bulk', {
            method: 'POST',
            body: {
              mode: state.bmMode, category, subcategory, platform,
              port: Number($('bmPortInput').value || 22),
              name_prefix: ($('bmNamePrefixInput') && $('bmNamePrefixInput').value.trim()) || '',
              targets: ($('bmTargetsInput') && $('bmTargetsInput').value) || '',
              lines: ($('bmLinesInput') && $('bmLinesInput').value) || '',
              username: $('bmUserInput').value.trim(),
              password: $('bmPasswordInput').value || '',
              notes,
            },
          });
          state.bookmarks = res.bookmarks || []; state.sshGroups = res.groups || [];
          state.openSshGroups.add(category); $('bmPasswordInput').value = ''; $('bmForm').classList.add('hidden');
          renderBookmarksDrawer(); renderBookmarkGroupSelect();
          toast(`Added ${res.added} device(s) to "${category}".`);
          return;
        }
        const res = await api(editId ? `/api/bookmarks/${encodeURIComponent(editId)}` : '/api/bookmarks', {
          method: editId ? 'PUT' : 'POST',
          body: {
            id: editId || undefined,
            name: $('bmNameInput').value.trim() || $('bmHostInput').value.trim(),
            category, subcategory,
            host: $('bmHostInput').value.trim(),
            port: Number($('bmPortInput').value || 22),
            platform,
            username: $('bmUserInput').value.trim(),
            password: $('bmPasswordInput').value || undefined,
            clear_password: Boolean($('bmClearPwCheck') && $('bmClearPwCheck').checked),
            notes,
          },
        });
        state.bookmarks = res.bookmarks || []; state.sshGroups = res.groups || state.sshGroups;
        state.openSshGroups.add(category); $('bmPasswordInput').value = ''; $('bmForm').classList.add('hidden');
        renderBookmarksDrawer(); renderBookmarkGroupSelect();
        toast(`Saved "${res.bookmark.name}" in "${category}".`);
      } catch (err) { toast(err.message); }
    };
    $('exportConfigBtn').onclick = () => {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([JSON.stringify(prefs, null, 2)], { type: 'application/json' }));
      a.download = 'netdesk-studio-prefs.json'; a.click();
    };
    $('importConfigBtn').onclick = () => $('importConfigFile').click();
    $('importConfigFile').onchange = async (e) => {
      const f = e.target.files[0]; if (!f) return;
      try { Object.assign(prefs, JSON.parse(await f.text())); applyThemeAndFont(); toast('Theme preferences imported.'); } catch { toast('Invalid JSON file.'); }
    };
    $('resetConfigBtn').onclick = () => { Object.assign(prefs, DEFAULT_PREFS); applyThemeAndFont(); toast('Reset to defaults.'); };

    // SSH workspace events
    $('sshTargets').oninput = updateTargetPreview;
    $('sshPlatform').onchange = () => populateSshPresetSelect($('sshPreset'), $('sshPlatform').value);
    $('sshAddBtn').onclick = addSshTargets;
    $('sshCollectBtn').onclick = () => startSshRun();
    $('sshStopAllBtn').onclick = () => { if (state.sshActiveRun) api(`/api/runs/${state.sshActiveRun.id}/stop`, { method: 'POST' }); };
    $('sshConnSettingsToggle').onclick = () => $('sshConnSettings').classList.toggle('hidden');
    $('sshTickAllBtn').onclick = () => { state.sshExcluded.clear(); renderSshTable(); };
    $('sshTickNoneBtn').onclick = () => { state.sshJobs.forEach((j) => state.sshExcluded.add(j.id)); renderSshTable(); };
    $('sshRemoveSelBtn').onclick = () => {
      state.sshJobs = state.sshJobs.filter((j) => !state.sshSelected.has(j.id));
      state.sshSelected.clear(); renderSshTable();
    };
    $('sshAssignLoginBtn').onclick = async () => {
      if (!state.sshSelected.size) { toast('Select one or more device rows first.'); return; }
      const group = prompt('Login group name:', 'Shared');
      if (!group) return;
      const username = prompt(`Username for "${group}":`, '');
      const password = username ? prompt(`Password for "${username}" (kept in RAM only):`, '') : '';
      if (!username || !password) return;
      const vr = await api('/api/vault', { method: 'POST', body: { name: group, username, password } });
      state.vault = vr.vault || [];
      state.sshJobs.forEach((j) => { if (state.sshSelected.has(j.id)) j.credential_group = group; });
      updateVaultUi(); renderSshTable();
    };
    const clearSshSession = (keepDevices = false) => {
      state.sshResults = {}; state.sshProgress = {}; state.sshActiveRun = null;
      $('sshResultBanner').classList.add('hidden');
      $('sshProgressFill').style.width = '0%';
      $('sshProgressLabel').textContent = 'Idle';
      if (keepDevices) {
        state.sshExcluded.clear();
        $('sshActivity').textContent = 'Ready for a new run on the same devices (logins retained in RAM).';
      } else {
        state.sshJobs = []; state.sshExcluded.clear(); state.sshSelected.clear();
        $('sshActivity').textContent = 'New session started. Add devices to collect.';
      }
      renderSshTable(); updateRunStatusPill();
    };
    $('sshNewFreshBtn').onclick = () => clearSshSession(false);
    $('sshFreshAfterBtn').onclick = () => clearSshSession(false);
    $('sshRerunSameBtn').onclick = () => clearSshSession(true);
    $('sshRetryFailedBtn').onclick = () => {
      const failed = state.sshJobs.filter((j) => state.sshResults[j.id] && state.sshResults[j.id].status !== 'ok');
      if (failed.length) startSshRun(failed);
    };
    $('sshViewHistoryBtn').onclick = () => switchWorkspace('history');
    $('sshZipBtn').onclick = () => { if (state.sshActiveRun?.run_dir) location.href = `/api/history/zip?path=${encodeURIComponent(state.sshActiveRun.run_dir)}&configs_only=true`; };
    $('sshOpenFolderBtn').onclick = () => { if (state.sshActiveRun?.run_dir) api('/api/history/open', { method: 'POST', body: { path: state.sshActiveRun.run_dir } }); };
    $('sshImportInvBtn').onclick = () => $('csvImportInput').click();
    $('csvImportInput').onchange = async (e) => {
      const f = e.target.files[0]; if (!f) return;
      const text = await f.text();
      const lines = text.split(/\r?\n/).filter((l) => l.trim());
      if (lines.length < 2) return;
      const hdr = lines[0].split(',').map((s) => s.trim().toLowerCase());
      const scenario = f.name.replace(/\.csv$/i, '');
      for (const ln of lines.slice(1)) {
        const cols = ln.split(',').map((s) => s.trim());
        const obj = {}; hdr.forEach((h, i) => { obj[h] = cols[i] || ''; });
        if (!obj.ip) continue;
        const dt = obj.device_type && state.presets[obj.device_type] ? obj.device_type : 'huawei';
        state.sshJobs.push({
          id: uid('j'), scenario,
          device: { name: obj.name || obj.ip, ip: obj.ip, device_type: dt, port: Number(obj.port) || 22 },
          credential_group: scenario, preset: 'quick', commands: [...((state.presets[dt] || {}).quick || [])],
        });
      }
      renderSshTable(); e.target.value = '';
    };
    $('sshSavePlanBtn').onclick = async () => {
      if (!state.sshJobs.length) { toast('Add devices before saving a plan.'); return; }
      const name = prompt('Plan name (credentials excluded):', 'my-collection');
      if (!name) return;
      try {
        await api('/api/plans', { method: 'POST', body: { name, jobs: state.sshJobs } });
        toast(`Saved plan "${name}" (no credentials saved).`);
      } catch (e) { toast(e.message); }
    };
    $('sshLoadPlanBtn').onclick = () => $('planLoadInput').click();
    $('planLoadInput').onchange = async (e) => {
      const f = e.target.files[0]; if (!f) return;
      try {
        const data = JSON.parse(await f.text());
        if (data.jobs) { state.sshJobs = data.jobs; state.sshExcluded.clear(); state.sshResults = {}; renderSshTable(); toast(`Loaded ${data.jobs.length} job(s).`); }
      } catch { toast('Invalid NetDesk plan JSON.'); }
      e.target.value = '';
    };

    // Command Builder events (SSH)
    $('cmdBuilderPlatform').onchange = () => { populateSshPresetSelect($('cmdBuilderPreset'), $('cmdBuilderPlatform').value, false); renderCatalogBrowser('ssh'); renderQuickPresetChips(); populateTargetGroupSelect(false); };
    $('cmdBuilderPreset').onchange = () => { setBuilderCommands(resolveCommands($('cmdBuilderPlatform').value, $('cmdBuilderPreset').value)); };
    $('cmdTargetGroup').onchange = () => {
      if ($('cmdTargetGroup').value === '__new__') {
        $('cmdTargetGroup').value = state.sshPrevGroupVal || '';
        openNewGroupForm(false);
      } else {
        state.sshPrevGroupVal = $('cmdTargetGroup').value;
      }
    };
    $('cmdNewGroupBtn').onclick = () => openNewGroupForm(false);
    $('sshNewGroupCreateBtn').onclick = () => submitNewGroupForm(false);
    $('sshNewGroupCancelBtn').onclick = () => closeNewGroupForm(false);
    $('sshNewGroupName').onkeydown = (e) => {
      if (e.key === 'Enter') { e.preventDefault(); submitNewGroupForm(false); }
      else if (e.key === 'Escape') { e.preventDefault(); closeNewGroupForm(false); }
    };
    const setSshBuilderMode = (m) => {
      state.cmdBuilderMode = m;
      $('cmdModeVisual').classList.toggle('active', m === 'visual');
      $('cmdModeRaw').classList.toggle('active', m === 'raw');
      $('cmdModeCatalog').classList.toggle('active', m === 'catalog');
      $('cmdVisualPane').classList.toggle('hidden', m !== 'visual');
      $('cmdRawPane').classList.toggle('hidden', m !== 'raw');
      $('cmdCatalogPane').classList.toggle('hidden', m !== 'catalog');
      if (m === 'raw') syncRawFromQueue();
      if (m === 'visual') {
        const lines = $('cmdRawText').value.split('\n').map((s) => s.trim()).filter((s) => s && !s.startsWith('#'));
        if (lines.length) { state.cmdQueue = lines.map((text) => ({ text, enabled: true })); renderCmdQueue(); }
      }
      if (m === 'catalog') renderCatalogBrowser('ssh');
    };
    $('cmdModeVisual').onclick = () => setSshBuilderMode('visual');
    $('cmdModeRaw').onclick = () => setSshBuilderMode('raw');
    $('cmdModeCatalog').onclick = () => setSshBuilderMode('catalog');
    $('cmdAddBtn').onclick = () => addCommandToQueue();
    $('cmdAddInput').oninput = () => { clearTimeout(suggestTimer); suggestTimer = setTimeout(() => loadSuggestions($('cmdAddInput').value), 120); };
    $('cmdAddInput').onkeydown = (e) => {
      if (e.key === 'Tab' || e.key === '?') {
        e.preventDefault();
        if (e.key === 'Tab' && state.cmdSuggestions.length === 1) { $('cmdAddInput').value = state.cmdSuggestions[0].command; $('cmdSuggestMenu').classList.add('hidden'); }
        else loadSuggestions($('cmdAddInput').value);
      } else if (e.key === 'ArrowDown' && state.cmdSuggestions.length) {
        e.preventDefault(); state.cmdSuggestIdx = (state.cmdSuggestIdx + 1) % state.cmdSuggestions.length; renderSuggestions();
      } else if (e.key === 'ArrowUp' && state.cmdSuggestions.length) {
        e.preventDefault(); state.cmdSuggestIdx = (state.cmdSuggestIdx - 1 + state.cmdSuggestions.length) % state.cmdSuggestions.length; renderSuggestions();
      } else if (e.key === 'Enter') {
        e.preventDefault();
        if (state.cmdSuggestIdx >= 0 && state.cmdSuggestions[state.cmdSuggestIdx]) addCommandToQueue(state.cmdSuggestions[state.cmdSuggestIdx].command);
        else addCommandToQueue();
      } else if (e.key === 'Escape') { $('cmdSuggestMenu').classList.add('hidden'); }
    };
    $('cmdApplySelectedBtn').onclick = () => {
      const cmds = getBuilderCommands();
      if (!cmds.length) { toast('Add at least one command first.'); return; }
      const targets = state.sshSelected.size ? state.sshJobs.filter((j) => state.sshSelected.has(j.id)) : state.sshJobs;
      targets.forEach((j) => { j.commands = [...cmds]; j.preset = 'custom'; });
      renderSshTable(); toast(`Applied ${cmds.length} command(s) to ${targets.length} device(s).`);
    };
    $('cmdSavePackBtn').onclick = async () => {
      const cmds = getBuilderCommands();
      if (!cmds.length) { toast('Add commands first.'); return; }
      const name = prompt('Command pack name:', '');
      if (!name) return;
      try {
        const res = await api('/api/command-packs', { method: 'POST', body: { name, platform: $('cmdBuilderPlatform').value, commands: cmds, scope: 'both' } });
        state.packs = res.packs || [];
        refreshCommandGroupUIs(`pack:${res.pack.id}`, null);
        toast(`Saved pack "${name}".`);
      } catch (e) { toast(e.message); }
    };
    $('cmdOpenPacksBtn').onclick = () => { renderPacksDrawer(); $('packsDrawer').classList.remove('hidden'); };

    // Serial workspace events
    $('serRefreshBtn').onclick = refreshPorts;
    $('serOpenLogsBtn').onclick = () => api('/api/history/open', { method: 'POST', body: { path: '__LOGS_ROOT__' } });
    $('serOpenTabBtn').onclick = () => openSerialConsole({ port: $('serQuickPort').value, baud: $('serQuickBaud').value, log: $('serQuickMode').value === 'log' });
    $('serAddRowBtn').onclick = () => {
      state.serRows.push({ id: uid('sr'), selected: true, port: '', baud: 9600, platform: 'huawei', preset: 'serial_audit', commands: null, username: '', password: '', status: 'planned', detail: '', manual: true });
      renderSerialTable();
    };
    $('serSelectAllBtn').onclick = () => { state.serRows.forEach((r) => { r.selected = true; }); renderSerialTable(); };
    $('serSelectNoneBtn').onclick = () => { state.serRows.forEach((r) => { r.selected = false; }); renderSerialTable(); };
    $('serSharedLogin').onchange = renderSerialTable;
    $('serCollectBtn').onclick = startSerialRun;
    $('serStopBtn').onclick = () => { if (state.serActiveRun) api(`/api/runs/${state.serActiveRun.id}/stop`, { method: 'POST' }); };
    const resetSerialRun = () => {
      state.serActiveRun = null;
      state.serRows.forEach((r) => { r.status = 'planned'; r.detail = ''; });
      $('serResultBanner').classList.add('hidden');
      $('serProgressFill').style.width = '0%';
      $('serProgressLabel').textContent = 'Idle';
      $('serActivity').textContent = 'Ready for another serial log run.';
      renderSerialTable(); updateRunStatusPill();
    };
    $('serNewFreshBtn').onclick = resetSerialRun;
    $('serResetAfterBtn').onclick = resetSerialRun;
    $('serViewHistoryBtn').onclick = () => switchWorkspace('history');
    $('serOpenRunBtn').onclick = () => { if (state.serActiveRun?.run_dir) api('/api/history/open', { method: 'POST', body: { path: state.serActiveRun.run_dir } }); };
    $('serPresetPlatform').onchange = () => { populateSerialPresetSelect($('serBuilderPreset'), $('serPresetPlatform').value, false); renderCatalogBrowser('serial'); renderQuickPresetChips(); populateTargetGroupSelect(true); };
    $('serBuilderPreset').onchange = () => { setSerialBuilderCommands(resolveCommands($('serPresetPlatform').value, $('serBuilderPreset').value)); };
    $('serTargetGroup').onchange = () => {
      if ($('serTargetGroup').value === '__new__') {
        $('serTargetGroup').value = state.serPrevGroupVal || '';
        openNewGroupForm(true);
      } else {
        state.serPrevGroupVal = $('serTargetGroup').value;
      }
    };
    $('serNewGroupBtn').onclick = () => openNewGroupForm(true);
    $('serNewGroupCreateBtn').onclick = () => submitNewGroupForm(true);
    $('serNewGroupCancelBtn').onclick = () => closeNewGroupForm(true);
    $('serNewGroupName').onkeydown = (e) => {
      if (e.key === 'Enter') { e.preventDefault(); submitNewGroupForm(true); }
      else if (e.key === 'Escape') { e.preventDefault(); closeNewGroupForm(true); }
    };
    const setSerBuilderMode = (m) => {
      state.serBuilderMode = m;
      $('serModeVisual').classList.toggle('active', m === 'visual');
      $('serModeRaw').classList.toggle('active', m === 'raw');
      $('serModeCatalog').classList.toggle('active', m === 'catalog');
      $('serVisualPane').classList.toggle('hidden', m !== 'visual');
      $('serRawPane').classList.toggle('hidden', m !== 'raw');
      $('serCatalogPane').classList.toggle('hidden', m !== 'catalog');
      if (m === 'raw') syncSerRawFromQueue();
      if (m === 'visual') {
        const lines = $('serRawText').value.split('\n').map((s) => s.trim()).filter((s) => s && !s.startsWith('#'));
        if (lines.length) { state.serQueue = lines.map((text) => ({ text, enabled: true })); renderSerialQueue(); }
      }
      if (m === 'catalog') renderCatalogBrowser('serial');
    };
    $('serModeVisual').onclick = () => setSerBuilderMode('visual');
    $('serModeRaw').onclick = () => setSerBuilderMode('raw');
    $('serModeCatalog').onclick = () => setSerBuilderMode('catalog');
    $('serAddBtn').onclick = () => addCommandToSerialQueue();
    $('serAddInput').oninput = () => { clearTimeout(serSuggestTimer); serSuggestTimer = setTimeout(() => loadSerSuggestions($('serAddInput').value), 120); };
    $('serAddInput').onkeydown = (e) => {
      if (e.key === 'Tab' || e.key === '?') {
        e.preventDefault();
        if (e.key === 'Tab' && state.serSuggestions.length === 1) { $('serAddInput').value = state.serSuggestions[0].command; $('serSuggestMenu').classList.add('hidden'); }
        else loadSerSuggestions($('serAddInput').value);
      } else if (e.key === 'ArrowDown' && state.serSuggestions.length) {
        e.preventDefault(); state.serSuggestIdx = (state.serSuggestIdx + 1) % state.serSuggestions.length;
        $('serSuggestMenu').querySelectorAll('.ac-item').forEach((el, i) => el.classList.toggle('active', i === state.serSuggestIdx));
      } else if (e.key === 'ArrowUp' && state.serSuggestions.length) {
        e.preventDefault(); state.serSuggestIdx = (state.serSuggestIdx - 1 + state.serSuggestions.length) % state.serSuggestions.length;
        $('serSuggestMenu').querySelectorAll('.ac-item').forEach((el, i) => el.classList.toggle('active', i === state.serSuggestIdx));
      } else if (e.key === 'Enter') {
        e.preventDefault();
        if (state.serSuggestIdx >= 0 && state.serSuggestions[state.serSuggestIdx]) addCommandToSerialQueue(state.serSuggestions[state.serSuggestIdx].command);
        else addCommandToSerialQueue();
      } else if (e.key === 'Escape') { $('serSuggestMenu').classList.add('hidden'); }
    };
    $('serApplyPresetBtn').onclick = () => {
      const cmds = getSerialBuilderCommands();
      if (!cmds.length) { toast('Add at least one command in the Serial Builder.'); return; }
      const target = state.serRows.find((r) => r.id === state.serSelectedId) || state.serRows[0];
      if (!target) { toast('Add or detect a serial port first.'); return; }
      target.platform = $('serPresetPlatform').value;
      target.preset = 'custom';
      target.commands = [...cmds];
      renderSerialTable();
      toast(`Applied ${cmds.length} command(s) to ${target.port || 'row 1'}.`);
    };
    $('serSavePackBtn').onclick = async () => {
      const cmds = getSerialBuilderCommands();
      if (!cmds.length) { toast('Add commands first.'); return; }
      const name = prompt('Command pack name:', '');
      if (!name) return;
      try {
        const res = await api('/api/command-packs', { method: 'POST', body: { name, platform: $('serPresetPlatform').value, commands: cmds, scope: 'both' } });
        state.packs = res.packs || [];
        refreshCommandGroupUIs(null, `pack:${res.pack.id}`);
        toast(`Saved pack "${name}".`);
      } catch (e) { toast(e.message); }
    };
    $('serOpenPacksBtn').onclick = () => { renderPacksDrawer(); $('packsDrawer').classList.remove('hidden'); };

    // Live console quick connect
    $('sshProfileSelect').onchange = () => {
      const alias = $('sshProfileSelect').value;
      if (!alias) return;
      const h = state.sshConfig.find((x) => x.alias === alias);
      if (h) { $('qcSshHost').value = h.alias; $('qcSshUser').value = h.user || ''; $('qcSshPort').value = h.port || 22; }
    };
    $('qcSshConnectBtn').onclick = () => {
      const host = $('qcSshHost').value.trim();
      if (!host) { toast('Enter an IP or host.'); return; }
      openSshConsole({ host, user: $('qcSshUser').value.trim(), port: Number($('qcSshPort').value) || 22, log: $('qcSshLog').checked });
    };
    $('qcSerConnectBtn').onclick = () => openSerialConsole({ port: $('qcSerPort').value, baud: $('qcSerBaud').value, log: $('qcSerLog').checked });
    $('emptyNewLocalBtn').onclick = () => openSshConsole({ local_shell: true });
    $('emptyGoSerialBtn').onclick = () => switchWorkspace('serial');

    // Serial collect modal
    $('closeSerCollectModalBtn').onclick = () => $('serialCollectModal').classList.add('hidden');
    $('scCancelBtn').onclick = () => $('serialCollectModal').classList.add('hidden');
    $('scStartBtn').onclick = async () => {
      const cid = state.serialCollectCid;
      if (!cid) return;
      try {
        const customCmds = $('scCommands').value.split('\n').map((s) => s.trim()).filter((s) => s && !s.startsWith('#'));
        if (!customCmds.length) { toast('Enter at least one command.'); return; }
        const presetVal = $('scPreset').value;
        const res = await api(`/api/serial/console-collect/${encodeURIComponent(cid)}`, {
          method: 'POST',
          body: {
            platform: $('scPlatform').value,
            preset: presetVal.startsWith('pack:') ? 'custom' : presetVal,
            commands: customCmds,
            username: $('scUser').value,
            password: $('scPass').value,
          },
        });
        $('serialCollectModal').classList.add('hidden');
        $('scPass').value = '';
        state.serActiveRun = res.run;
        attachRunWs('serial', res.run.id);
        toast('Running serial preset — console will resume automatically.');
      } catch (e) { toast(e.message, 4000); }
    };

    // Context menus
    $('termContextMenu').querySelectorAll('[data-action]').forEach((b) => {
      b.onclick = async () => {
        const cid = state.ctxPaneCid; const p = state.panes.get(cid);
        closeAllDropdowns(); if (!p) return;
        const a = b.dataset.action;
        if (a === 'copy') navigator.clipboard.writeText(p.term.getSelection()).catch(() => {});
        else if (a === 'paste') navigator.clipboard.readText().then((t) => { if (t && !p.locked) p.ws.send(JSON.stringify({ type: 'input', data: t })); }).catch(() => {});
        else if (a === 'split-row') splitActivePane('row');
        else if (a === 'split-col') splitActivePane('col');
        else if (a === 'lock') { p.locked = !p.locked; updatePaneHeader(p); updatePaneFocusStyles(); }
        else if (a === 'export-log') exportPaneBuffer(cid);
        else if (a === 'clear') p.term.clear();
        else if (a === 'close') closePane(cid);
      };
    });
    $('tabContextMenu').querySelectorAll('[data-action]').forEach((b) => {
      b.onclick = () => {
        const tab = findTab(state.ctxTabId); closeAllDropdowns(); if (!tab) return;
        if (b.dataset.action === 'rename') { const v = prompt('Tab name:', tab.customTitle || tab.title); if (v !== null) { tab.customTitle = v.trim(); saveConsoleLayout(); renderConsoleTabs(); } }
        else if (b.dataset.action === 'pop-out') detachConsoleTabToNewWindow(tab);
        else if (b.dataset.action === 'move-left') moveConsoleTab(tab.id, -1);
        else if (b.dataset.action === 'move-right') moveConsoleTab(tab.id, 1);
        else if (b.dataset.action === 'close-tab') closeTab(tab.id);
      };
    });
    $('tabContextMenu').querySelectorAll('[data-tab-color]').forEach((b) => {
      b.onclick = () => { const tab = findTab(state.ctxTabId); if (tab) { tab.color = b.dataset.tabColor; saveConsoleLayout(); renderConsoleTabs(); } closeAllDropdowns(); };
    });

    // History events
    $('histFilterPills').querySelectorAll('[data-hf]').forEach((b) => {
      b.onclick = () => {
        state.histFilter = b.dataset.hf;
        $('histFilterPills').querySelectorAll('.filter-pill').forEach((x) => x.classList.toggle('active', x === b));
        renderHistoryList();
      };
    });
    $('histSearch').oninput = renderHistoryList;
    $('histRefreshBtn').onclick = loadHistory;
    $('histOpenRootBtn').onclick = () => api('/api/history/open', { method: 'POST', body: { path: '__LOGS_ROOT__' } });
    $('histOpenSelBtn').onclick = () => { if (state.histActivePath) api('/api/history/open', { method: 'POST', body: { path: state.histActivePath } }); };
    $('histZipAllBtn').onclick = () => { if (state.histActivePath) location.href = `/api/history/zip?path=${encodeURIComponent(state.histActivePath)}`; };
    $('histZipCfgBtn').onclick = () => { if (state.histActivePath) location.href = `/api/history/zip?path=${encodeURIComponent(state.histActivePath)}&configs_only=true`; };
    $('histCopyBtn').onclick = () => { navigator.clipboard.writeText($('histViewer').innerText).then(() => toast('Copied to clipboard.')); };
    $('histCompareBtn').onclick = async () => {
      if (state.histSelectedRuns.length !== 2) return;
      try {
        const res = await api('/api/history/diff', { method: 'POST', body: { older: state.histSelectedRuns[0], newer: state.histSelectedRuns[1] } });
        $('histViewerTitle').textContent = 'Configuration Diff';
        renderDiffColored(res.diff || 'No differences.');
      } catch (e) { toast(e.message); }
    };
    $('histRetryBtn').onclick = () => {
      const s = state._activeSummary;
      if (!s || !s.jobs) return;
      const ok = new Set((s.results || []).filter((r) => r.status === 'ok').map((r) => r.job_id));
      const failed = s.jobs.filter((j) => !ok.has(j.id));
      if (!failed.length) { toast('All jobs in that run succeeded!'); return; }
      state.sshJobs = failed; state.sshExcluded.clear(); state.sshResults = {};
      switchWorkspace('ssh'); renderSshTable();
      toast(`Loaded ${failed.length} failed job(s) into SSH Collections.`);
    };

    // Tools & Hotplug events
    $('toolsRefreshBtn').onclick = loadTools;
    $('invOpenFolderBtn').onclick = loadTools;
    $('toolsOpenDataBtn').onclick = () => api('/api/history/open', { method: 'POST', body: { path: '__DATA_ROOT__' } });
    $('vaultClearAllBtn').onclick = clearAllVault;
    $('hpSaveBtn').onclick = async () => {
      try {
        const baud_by_port = JSON.parse($('hpBaudMap').value || '{}');
        await api('/api/hotplug/settings', {
          method: 'PUT',
          body: {
            mode: $('hpMode').value, default_baud: Number($('hpDefaultBaud').value) || 9600,
            log_dir: $('hpLogDir').value.trim(), notify: $('hpNotify').checked, log: $('hpLog').checked, baud_by_port,
          },
        });
        toast('Hotplug settings saved (auto-reloaded by service).');
      } catch (e) { toast(e.message, 4000); }
    };
    $('hpToggleSvcBtn').onclick = async () => {
      const action = state.doctor?.hotplug_active ? 'disable' : 'enable';
      const r = await api('/api/hotplug/service', { method: 'POST', body: { action } });
      toast(r.message || (r.ok ? 'Done.' : 'Failed.'));
      loadTools();
    };
    $('hpRestartSvcBtn').onclick = async () => {
      const r = await api('/api/hotplug/service', { method: 'POST', body: { action: 'restart' } });
      toast(r.message || 'Restarted.'); loadTools();
    };

    // Packs / Dictionary / SSH drawer events
    const switchDrawerTab = (which) => {
      $('drawerTabPacks').classList.toggle('active', which === 'packs');
      $('drawerTabDict').classList.toggle('active', which === 'dict');
      $('drawerTabProfiles').classList.toggle('active', which === 'profiles');
      $('packsPanel').classList.toggle('hidden', which !== 'packs');
      $('dictPanel').classList.toggle('hidden', which !== 'dict');
      $('profilesPanel').classList.toggle('hidden', which !== 'profiles');
    };
    $('drawerTabPacks').onclick = () => switchDrawerTab('packs');
    $('drawerTabDict').onclick = () => { switchDrawerTab('dict'); renderDictDrawer(); };
    $('drawerTabProfiles').onclick = () => { switchDrawerTab('profiles'); renderBookmarksDrawer(); };
    $('packSearchInput').oninput = renderPacksDrawer;
    $('toggleNewPackBtn').onclick = () => $('packForm').classList.toggle('hidden');
    $('cancelPackBtn').onclick = () => $('packForm').classList.add('hidden');
    $('packForm').onsubmit = async (e) => {
      e.preventDefault();
      try {
        const res = await api('/api/command-packs', {
          method: 'POST',
          body: {
            name: $('packNameInput').value.trim(),
            platform: $('packPlatformInput').value,
            category: $('packCategoryInput').value.trim(),
            subcategory: $('packSubcategoryInput').value.trim(),
            commands: $('packCmdsInput').value,
            scope: 'both',
          },
        });
        state.packs = res.packs || [];
        $('packForm').classList.add('hidden');
        $('packForm').reset();
        refreshCommandGroupUIs();
        toast('Command pack saved.');
      } catch (err) { toast(err.message); }
    };
    $('dictSearchInput').oninput = renderDictDrawer;
    $('toggleNewDictBtn').onclick = () => $('dictForm').classList.toggle('hidden');
    $('cancelDictBtn').onclick = () => $('dictForm').classList.add('hidden');
    $('dictForm').onsubmit = async (e) => {
      e.preventDefault();
      try {
        const res = await api('/api/dictionary', {
          method: 'POST',
          body: {
            alias: $('dictAliasInput').value.trim(),
            platform: $('dictPlatformInput').value,
            category: $('dictCategoryInput').value.trim(),
            subcategory: $('dictSubcategoryInput').value.trim(),
            command: $('dictCommandInput').value.trim(),
            description: $('dictDescInput').value.trim(),
          },
        });
        state.dictionary = res.dictionary || [];
        $('dictForm').classList.add('hidden');
        $('dictForm').reset();
        renderDictDrawer();
        toast('Dictionary entry saved.');
      } catch (err) { toast(err.message); }
    };
    $('storageSaveBtn').onclick = async () => {
      try {
        const res = await api('/api/storage/config', {
          method: 'PUT',
          body: { enabled: $('storagePgEnabled').checked, dsn: $('storagePgDsn').value.trim() },
        });
        updateStorageUi(res.status);
        toast(res.status.connected ? 'Connected to PostgreSQL (schema: netdesk)!' : res.status.detail, 4000);
        // Reload packs & dictionary from active backend
        const [pk, dk] = await Promise.all([api('/api/command-packs'), api('/api/dictionary')]);
        state.packs = pk.packs || []; state.dictionary = dk.dictionary || [];
        renderPacksDrawer();
      } catch (err) { toast(err.message, 4000); }
    };

    // Palette
    $('paletteInput').oninput = () => renderPalette($('paletteInput').value);
    $('paletteModal').onclick = (e) => { if (e.target === $('paletteModal')) $('paletteModal').classList.add('hidden'); };
    $('shortcutsModal').onclick = (e) => { if (e.target === $('shortcutsModal')) $('shortcutsModal').classList.add('hidden'); };
    $('serialCollectModal').onclick = (e) => { if (e.target === $('serialCollectModal')) $('serialCollectModal').classList.add('hidden'); };

    // Global keyboard shortcuts
    document.addEventListener('keydown', (e) => {
      const inInput = ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName);
      if (e.key === 'Escape') {
        closeAllDropdowns();
        $('paletteModal').classList.add('hidden');
        $('shortcutsModal').classList.add('hidden');
        $('serialCollectModal').classList.add('hidden');
        $('termFindBar').classList.add('hidden');
        if (state.zen) toggleZen();
        return;
      }
      if (e.ctrlKey && e.key === ',') { e.preventDefault(); $('settingsDrawer').classList.toggle('hidden'); return; }
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 'p') { e.preventDefault(); openPalette(); return; }
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 's') { e.preventDefault(); renderPacksDrawer(); $('packsDrawer').classList.toggle('hidden'); return; }
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 'f') { e.preventDefault(); $('termFindBar').classList.remove('hidden'); $('termFindInput').focus(); return; }
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 'k') { e.preventDefault(); const p = state.panes.get(getActiveCid()); if (p) p.term.clear(); return; }
      if (e.ctrlKey && (e.key === '=' || e.key === '+')) { e.preventDefault(); prefs.termFontSize = Math.min(28, prefs.termFontSize + 0.5); applyThemeAndFont(); return; }
      if (e.ctrlKey && e.key === '-') { e.preventDefault(); prefs.termFontSize = Math.max(11, prefs.termFontSize - 0.5); applyThemeAndFont(); return; }
      if (e.ctrlKey && e.key === '0') { e.preventDefault(); prefs.termFontSize = 15; applyThemeAndFont(); return; }
      if (e.altKey && !e.ctrlKey) {
        const wsMap = { '1': 'ssh', '2': 'serial', '3': 'consoles', '4': 'history', '5': 'tools' };
        if (wsMap[e.key]) { e.preventDefault(); switchWorkspace(wsMap[e.key]); return; }
        if (e.key === '\\') { e.preventDefault(); splitActivePane('row'); return; }
        if (e.key === '-') { e.preventDefault(); splitActivePane('col'); return; }
        if (e.key.toLowerCase() === 'z') { e.preventDefault(); const t = getActiveTab(); if (t) { t.zoomed = !t.zoomed; renderConsoleWorkspace(); } return; }
        if (e.key.toLowerCase() === 'f') { e.preventDefault(); toggleZen(); return; }
        if (e.key.toLowerCase() === 'l') { e.preventDefault(); const p = state.panes.get(getActiveCid()); if (p) { p.locked = !p.locked; updatePaneHeader(p); updatePaneFocusStyles(); } return; }
        if (e.key.toLowerCase() === 'w') { e.preventDefault(); const cid = getActiveCid(); if (cid) closePane(cid); return; }
        if (e.key === ' ') { e.preventDefault(); $('tabDropdownMenu').classList.toggle('hidden'); return; }
      }
      if (e.key === 'F11') { e.preventDefault(); toggleZen(); return; }
      if (e.key === '?' && !inInput && state.ws !== 'consoles') { $('shortcutsModal').classList.remove('hidden'); }
    });
  }

  async function init() {
    applyThemeAndFont();
    wireEvents();
    try {
      const data = await api('/api/bootstrap');
      state.platforms = data.platforms || {};
      state.scenarios = data.scenarios || {};
      state.presets = data.presets || {};
      state.serialScenarios = data.serial_scenarios || {};
      state.serialPresets = data.serial_presets || {};
      state.catalog = data.catalog || {};
      state.packs = data.packs || [];
      state.presetAdditions = data.preset_additions || {};
      state.dictionary = data.dictionary || [];
      state.storage = data.storage || null;
      state.vault = data.vault || [];
      state.sshConfig = data.ssh_config || [];
      state.bookmarks = data.bookmarks || [];
      state.sshGroups = data.ssh_groups || [];
      rebuildSuggestIndex();
      renderWorkspaceProfiles();
      renderBookmarkGroupSelect();

      populatePlatformSelect($('sshPlatform'), 'huawei');
      populatePlatformSelect($('cmdBuilderPlatform'), 'huawei');
      populatePlatformSelect($('serPresetPlatform'), 'huawei');
      $('packPlatformInput').innerHTML = `<option value="all">All Device Categories</option>` + Object.entries(state.platforms).map(([k, l]) => `<option value="${esc(k)}">${esc(l)}</option>`).join('');
      $('dictPlatformInput').innerHTML = `<option value="all">All Platforms</option>` + Object.entries(state.platforms).map(([k, l]) => `<option value="${esc(k)}">${esc(l)}</option>`).join('');
      populateSshPresetSelect($('sshPreset'), 'huawei');
      populateSshPresetSelect($('cmdBuilderPreset'), 'huawei', false);
      populateSerialPresetSelect($('serBuilderPreset'), 'huawei', false);
      renderQuickPresetChips();
      populateTargetGroupSelect(false);
      populateTargetGroupSelect(true);
      setBuilderCommands(resolveCommands('huawei', 'quick'));
      setSerialBuilderCommands(resolveCommands('huawei', 'serial_audit'));
      renderCatalogBrowser('ssh');
      renderCatalogBrowser('serial');
      updateStorageUi(state.storage);

      $('sshProfileSelect').innerHTML = '<option value="">~/.ssh/config…</option>' + state.sshConfig.map((h) => `<option value="${esc(h.alias)}">${esc(h.alias)}</option>`).join('');

      updateVaultUi();
      renderSerialPresetCards();
      renderSshTable();

      // Re-attach live consoles from backend (or single detached tab!)
      const detachTk = new URLSearchParams(location.search).get('detach');
      let detachedHandled = false;
      if (detachTk) {
        const raw = localStorage.getItem(`netdesk_detach_${detachTk}`);
        localStorage.removeItem(`netdesk_detach_${detachTk}`);
        history.replaceState({}, '', '/?tab=consoles');
        if (raw) {
          try {
            const dTab = JSON.parse(raw).tab;
            const liveMap = new Map((data.consoles || []).map((m) => [m.id, m]));
            if (dTab && collectLeaves(dTab.root).every((cid) => liveMap.has(cid))) {
              collectLeaves(dTab.root).forEach((cid) => state.consolesMeta.set(cid, liveMap.get(cid)));
              state.tabs = [dTab];
              state.activeTabId = dTab.id;
              detachedHandled = true;
            }
          } catch {}
        }
      }
      if (!detachedHandled) {
        (data.consoles || []).forEach((m) => adoptConsole(m, false));
      }
      renderConsoleWorkspace();

      // Re-attach latest active run if page was reloaded mid-run
      const activeRun = (data.runs || []).find((r) => r.status === 'running');
      if (activeRun) {
        applyRunUpdate(activeRun.kind, activeRun, false);
        attachRunWs(activeRun.kind, activeRun.id);
      }

      // Check URL ?tab= parameter (used by hotplug launcher)
      const tabParam = new URLSearchParams(location.search).get('tab');
      if (tabParam && WS_NAMES[tabParam]) {
        switchWorkspace(tabParam);
      }

      await refreshPorts();
      setInterval(refreshPorts, 2000);
      setInterval(pollConsolesMeta, 2500);
    } catch (e) {
      toast(`Failed to load NetDesk backend: ${e.message}`, 5000);
    }
  }

  init();
})();
