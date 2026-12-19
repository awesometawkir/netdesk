/* NetDesk Web Studio — 20 Adaptive Themes & 13 Bundled Fonts (matching Aether Terminal) */
(function (global) {
  'use strict';

  const TERM_FONTS = {
    cascadia: { label: 'Cascadia Code', tag: 'Windows Terminal', loadFamily: 'Cascadia Code', stack: "'Cascadia Code', 'JetBrains Mono', monospace" },
    jetbrains: { label: 'JetBrains Mono', tag: 'Clean Coding', loadFamily: 'JetBrains Mono', stack: "'JetBrains Mono', 'DejaVu Sans Mono', monospace" },
    jetbrains_nf: { label: 'JetBrainsMono NF', tag: 'Nerd Icons', loadFamily: 'JetBrainsMono Nerd Font', stack: "'JetBrainsMono Nerd Font', 'JetBrains Mono', monospace" },
    fira: { label: 'Fira Code', tag: 'Ligatures', loadFamily: 'Fira Code', stack: "'Fira Code', 'JetBrains Mono', monospace" },
    geist: { label: 'Geist Mono', tag: 'Minimalist UI', loadFamily: 'Geist Mono', stack: "'Geist Mono', 'JetBrains Mono', monospace" },
    ibmplex: { label: 'IBM Plex Mono', tag: 'Industrial Crisp', loadFamily: 'IBM Plex Mono', stack: "'IBM Plex Mono', 'DejaVu Sans Mono', monospace" },
    sourcecode: { label: 'Source Code Pro', tag: 'Adobe Balanced', loadFamily: 'Source Code Pro', stack: "'Source Code Pro', 'DejaVu Sans Mono', monospace" },
    hack: { label: 'Hack', tag: 'High Legibility', loadFamily: 'Hack', stack: "'Hack', 'DejaVu Sans Mono', monospace" },
    victor: { label: 'Victor Mono', tag: 'Crisp & Slender', loadFamily: 'Victor Mono', stack: "'Victor Mono', 'JetBrains Mono', monospace" },
    roboto: { label: 'Roboto Mono', tag: 'Google Clean', loadFamily: 'Roboto Mono', stack: "'Roboto Mono', 'DejaVu Sans Mono', monospace" },
    ubuntu: { label: 'Ubuntu Mono', tag: 'Linux Classic', loadFamily: 'Ubuntu Mono', stack: "'Ubuntu Mono', 'DejaVu Sans Mono', monospace" },
    inconsolata: { label: 'Inconsolata', tag: 'Editorial Sharp', loadFamily: 'Inconsolata', stack: "'Inconsolata', 'DejaVu Sans Mono', monospace" },
    dejavu: { label: 'DejaVu Sans Mono', tag: 'System Classic', loadFamily: 'DejaVu Sans Mono', stack: "'DejaVu Sans Mono', 'JetBrains Mono', monospace" },
  };

  function makeChrome({ dark, bg, bar, paneHead, surface, surface2, border, borderStrong, text, textStrong, muted, accent, accentSoft, hover, tabActive }) {
    return {
      dark, bg, bar, paneHead, surface, surface2, border, borderStrong,
      text, textStrong, muted, accent, accentSoft, hover, tabActive,
      shadow: dark ? '0 20px 50px rgba(0, 0, 0, 0.56)' : '0 18px 44px rgba(15, 23, 42, 0.14)',
    };
  }

  const TERM_THEMES = {
    onehalflight: {
      label: 'One Half Light', category: 'white', wt: true,
      term: { background: '#FAFAFA', foreground: '#383A42', cursor: '#383A42', cursorAccent: '#FAFAFA', selectionBackground: '#D6E4F7', black: '#383A42', red: '#E45649', green: '#50A14F', yellow: '#C18301', blue: '#0184BC', magenta: '#A626A4', cyan: '#0997B3', white: '#EAEAEA', brightBlack: '#A0A1A7', brightRed: '#E45649', brightGreen: '#50A14F', brightYellow: '#C18301', brightBlue: '#0184BC', brightMagenta: '#A626A4', brightCyan: '#0997B3', brightWhite: '#FAFAFA' },
      chrome: makeChrome({ dark: false, bg: '#EFEFF1', bar: '#F5F5F7', paneHead: '#F2F2F4', surface: '#FFFFFF', surface2: '#F6F6F8', border: 'rgba(15, 23, 42, 0.10)', borderStrong: 'rgba(15, 23, 42, 0.20)', text: '#383A42', textStrong: '#111827', muted: '#6B7280', accent: '#0184BC', accentSoft: 'rgba(1, 132, 188, 0.12)', hover: 'rgba(15, 23, 42, 0.05)', tabActive: '#FFFFFF' }),
    },
    tangolight: {
      label: 'Tango Light', category: 'white', wt: true,
      term: { background: '#FFFFFF', foreground: '#2E3436', cursor: '#2E3436', cursorAccent: '#FFFFFF', selectionBackground: '#D3E3FD', black: '#2E3436', red: '#CC0000', green: '#4E9A06', yellow: '#C4A000', blue: '#3465A4', magenta: '#75507B', cyan: '#06989A', white: '#D3D7CF', brightBlack: '#555753', brightRed: '#EF2929', brightGreen: '#8AE234', brightYellow: '#C4A000', brightBlue: '#3465A4', brightMagenta: '#AD7FA8', brightCyan: '#06989A', brightWhite: '#EEEEEC' },
      chrome: makeChrome({ dark: false, bg: '#F1F3F5', bar: '#F8F9FA', paneHead: '#F5F6F7', surface: '#FFFFFF', surface2: '#F6F7F9', border: 'rgba(15, 23, 42, 0.10)', borderStrong: 'rgba(15, 23, 42, 0.22)', text: '#2E3436', textStrong: '#0F172A', muted: '#64748B', accent: '#3465A4', accentSoft: 'rgba(52, 101, 164, 0.12)', hover: 'rgba(15, 23, 42, 0.05)', tabActive: '#FFFFFF' }),
    },
    githublight: {
      label: 'GitHub Light', category: 'white', wt: false,
      term: { background: '#FFFFFF', foreground: '#1F2328', cursor: '#0969DA', cursorAccent: '#FFFFFF', selectionBackground: '#DBEAFE', black: '#24292F', red: '#CF222E', green: '#116329', yellow: '#9A6700', blue: '#0969DA', magenta: '#8250DF', cyan: '#1B7C83', white: '#6E7781', brightBlack: '#57606A', brightRed: '#A40E26', brightGreen: '#1A7F37', brightYellow: '#BF8700', brightBlue: '#218BFF', brightMagenta: '#A475F9', brightCyan: '#3192AA', brightWhite: '#8C959F' },
      chrome: makeChrome({ dark: false, bg: '#F3F4F6', bar: '#F6F8FA', paneHead: '#F6F8FA', surface: '#FFFFFF', surface2: '#F6F8FA', border: 'rgba(31, 35, 40, 0.12)', borderStrong: 'rgba(31, 35, 40, 0.22)', text: '#1F2328', textStrong: '#090D12', muted: '#59636E', accent: '#0969DA', accentSoft: 'rgba(9, 105, 218, 0.11)', hover: 'rgba(31, 35, 40, 0.05)', tabActive: '#FFFFFF' }),
    },
    catppuccinlatte: {
      label: 'Catppuccin Latte', category: 'white', wt: false,
      term: { background: '#EFF1F5', foreground: '#4C4F69', cursor: '#DC8A78', cursorAccent: '#EFF1F5', selectionBackground: '#CCD0DA', black: '#5C5F77', red: '#D20F39', green: '#40A02B', yellow: '#DF8E1D', blue: '#1E66F5', magenta: '#8839EF', cyan: '#179299', white: '#ACB0BE', brightBlack: '#6C6F85', brightRed: '#D20F39', brightGreen: '#40A02B', brightYellow: '#DF8E1D', brightBlue: '#1E66F5', brightMagenta: '#8839EF', brightCyan: '#179299', brightWhite: '#BCC0CC' },
      chrome: makeChrome({ dark: false, bg: '#E6E9EF', bar: '#DCE0E8', paneHead: '#E8EBF1', surface: '#EFF1F5', surface2: '#E6E9EF', border: 'rgba(76, 79, 105, 0.14)', borderStrong: 'rgba(76, 79, 105, 0.26)', text: '#4C4F69', textStrong: '#2C2E3E', muted: '#6C6F85', accent: '#1E66F5', accentSoft: 'rgba(30, 102, 245, 0.12)', hover: 'rgba(76, 79, 105, 0.07)', tabActive: '#EFF1F5' }),
    },
    tokyoday: {
      label: 'Tokyo Day', category: 'white', wt: false,
      term: { background: '#E1E2E7', foreground: '#3760BF', cursor: '#2E7DE9', cursorAccent: '#E1E2E7', selectionBackground: '#B7C1E3', black: '#B4B5B9', red: '#F52A65', green: '#587539', yellow: '#8C6C3E', blue: '#2E7DE9', magenta: '#9854F1', cyan: '#007197', white: '#6172B0', brightBlack: '#848CB5', brightRed: '#F52A65', brightGreen: '#587539', brightYellow: '#8C6C3E', brightBlue: '#2E7DE9', brightMagenta: '#9854F1', brightCyan: '#007197', brightWhite: '#3760BF' },
      chrome: makeChrome({ dark: false, bg: '#D5D6DB', bar: '#D0D5E3', paneHead: '#DADCE3', surface: '#E9E9ED', surface2: '#DCDDE4', border: 'rgba(55, 96, 191, 0.15)', borderStrong: 'rgba(55, 96, 191, 0.28)', text: '#344166', textStrong: '#1C2645', muted: '#6172B0', accent: '#2E7DE9', accentSoft: 'rgba(46, 125, 233, 0.13)', hover: 'rgba(55, 96, 191, 0.08)', tabActive: '#E9E9ED' }),
    },
    solarizedlight: {
      label: 'Solarized Light', category: 'cream', wt: true,
      term: { background: '#FDF6E3', foreground: '#586E75', cursor: '#268BD2', cursorAccent: '#FDF6E3', selectionBackground: '#EEE8D5', black: '#073642', red: '#DC322F', green: '#859900', yellow: '#B58900', blue: '#268BD2', magenta: '#6C71C4', cyan: '#2AA198', white: '#EEE8D5', brightBlack: '#586E75', brightRed: '#CB4B16', brightGreen: '#586E75', brightYellow: '#657B83', brightBlue: '#839496', brightMagenta: '#6C71C4', brightCyan: '#93A1A1', brightWhite: '#FDF6E3' },
      chrome: makeChrome({ dark: false, bg: '#F4ECD6', bar: '#EEE8D5', paneHead: '#F3ECD8', surface: '#FDF6E3', surface2: '#F3ECD8', border: 'rgba(88, 110, 117, 0.16)', borderStrong: 'rgba(88, 110, 117, 0.30)', text: '#475B62', textStrong: '#073642', muted: '#657B83', accent: '#268BD2', accentSoft: 'rgba(38, 139, 210, 0.13)', hover: 'rgba(7, 54, 66, 0.06)', tabActive: '#FDF6E3' }),
    },
    rosepine_dawn: {
      label: 'Rosé Pine Dawn', category: 'cream', wt: false,
      term: { background: '#FAF4ED', foreground: '#575279', cursor: '#575279', cursorAccent: '#FAF4ED', selectionBackground: '#DFDAD9', black: '#797593', red: '#B4637A', green: '#286983', yellow: '#EA9D34', blue: '#56949F', magenta: '#907AA9', cyan: '#D7827E', white: '#575279', brightBlack: '#9893A5', brightRed: '#B4637A', brightGreen: '#286983', brightYellow: '#EA9D34', brightBlue: '#56949F', brightMagenta: '#907AA9', brightCyan: '#D7827E', brightWhite: '#2B273C' },
      chrome: makeChrome({ dark: false, bg: '#F2E9E1', bar: '#EFE6DC', paneHead: '#F4ECE4', surface: '#FAF4ED', surface2: '#F2E9E1', border: 'rgba(87, 82, 121, 0.14)', borderStrong: 'rgba(87, 82, 121, 0.26)', text: '#575279', textStrong: '#2D2944', muted: '#797593', accent: '#286983', accentSoft: 'rgba(40, 105, 131, 0.13)', hover: 'rgba(87, 82, 121, 0.06)', tabActive: '#FAF4ED' }),
    },
    gruvboxcream: {
      label: 'Gruvbox Cream', category: 'cream', wt: false,
      term: { background: '#FBF1C7', foreground: '#3C3836', cursor: '#AF3A03', cursorAccent: '#FBF1C7', selectionBackground: '#EBDBB2', black: '#3C3836', red: '#9D0006', green: '#79740E', yellow: '#B57614', blue: '#076678', magenta: '#8F3F71', cyan: '#427B58', white: '#7C6F64', brightBlack: '#665C54', brightRed: '#CC241D', brightGreen: '#98971A', brightYellow: '#D79921', brightBlue: '#458588', brightMagenta: '#B16286', brightCyan: '#689D6A', brightWhite: '#282828' },
      chrome: makeChrome({ dark: false, bg: '#F2E5BC', bar: '#EBDBB2', paneHead: '#F2E5BC', surface: '#FBF1C7', surface2: '#F2E5BC', border: 'rgba(60, 56, 54, 0.15)', borderStrong: 'rgba(60, 56, 54, 0.28)', text: '#3C3836', textStrong: '#1D2021', muted: '#665C54', accent: '#076678', accentSoft: 'rgba(7, 102, 120, 0.13)', hover: 'rgba(60, 56, 54, 0.06)', tabActive: '#FBF1C7' }),
    },
    everforestcream: {
      label: 'Everforest Cream', category: 'cream', wt: false,
      term: { background: '#F8F5E4', foreground: '#5C6A72', cursor: '#8DA101', cursorAccent: '#F8F5E4', selectionBackground: '#E6E2CC', black: '#5C6A72', red: '#F85552', green: '#8DA101', yellow: '#DFA000', blue: '#3A94C5', magenta: '#DF69BA', cyan: '#35A77C', white: '#829181', brightBlack: '#708089', brightRed: '#F85552', brightGreen: '#8DA101', brightYellow: '#DFA000', brightBlue: '#3A94C5', brightMagenta: '#DF69BA', brightCyan: '#35A77C', brightWhite: '#465258' },
      chrome: makeChrome({ dark: false, bg: '#EFEBD4', bar: '#EAE5CB', paneHead: '#F0ECD6', surface: '#F8F5E4', surface2: '#EFEBD4', border: 'rgba(92, 106, 114, 0.15)', borderStrong: 'rgba(92, 106, 114, 0.28)', text: '#4B575E', textStrong: '#2C3438', muted: '#708089', accent: '#3A94C5', accentSoft: 'rgba(58, 148, 197, 0.13)', hover: 'rgba(92, 106, 114, 0.06)', tabActive: '#F8F5E4' }),
    },
    parchment: {
      label: 'Warm Parchment', category: 'cream', wt: false,
      term: { background: '#F7F3EA', foreground: '#2E2822', cursor: '#944E24', cursorAccent: '#F7F3EA', selectionBackground: '#E5DBC7', black: '#2E2822', red: '#B43C3C', green: '#4A7C3A', yellow: '#9C6B16', blue: '#2E5E8E', magenta: '#82467E', cyan: '#287878', white: '#6B6054', brightBlack: '#5C4F42', brightRed: '#C94A4A', brightGreen: '#5B9248', brightYellow: '#B57F1C', brightBlue: '#3A74AD', brightMagenta: '#9D5998', brightCyan: '#329292', brightWhite: '#1D1814' },
      chrome: makeChrome({ dark: false, bg: '#ECE4D4', bar: '#E6DCCA', paneHead: '#EDE5D6', surface: '#F7F3EA', surface2: '#EDE5D5', border: 'rgba(46, 40, 34, 0.14)', borderStrong: 'rgba(46, 40, 34, 0.25)', text: '#2E2822', textStrong: '#1A1510', muted: '#6B5E50', accent: '#944E24', accentSoft: 'rgba(148, 78, 36, 0.12)', hover: 'rgba(46, 40, 34, 0.06)', tabActive: '#F7F3EA' }),
    },
    powershell: {
      label: 'PowerShell Blue', category: 'blue', wt: true,
      term: { background: '#012456', foreground: '#EEEDF0', cursor: '#FFFFFF', cursorAccent: '#012456', selectionBackground: '#1E4D8C', black: '#0C0C0C', red: '#C50F1F', green: '#13A10E', yellow: '#C19C00', blue: '#3B78FF', magenta: '#881798', cyan: '#3A96DD', white: '#CCCCCC', brightBlack: '#767676', brightRed: '#E74856', brightGreen: '#16C60C', brightYellow: '#F9F1A5', brightBlue: '#66A3FF', brightMagenta: '#B4009E', brightCyan: '#61D6D6', brightWhite: '#F2F2F2' },
      chrome: makeChrome({ dark: true, bg: '#011B40', bar: '#011F4B', paneHead: '#022252', surface: '#032961', surface2: '#011C42', border: 'rgba(147, 197, 253, 0.16)', borderStrong: 'rgba(147, 197, 253, 0.30)', text: '#DBEAFE', textStrong: '#FFFFFF', muted: '#8BB3E8', accent: '#61D6D6', accentSoft: 'rgba(97, 214, 214, 0.16)', hover: 'rgba(255, 255, 255, 0.08)', tabActive: 'rgba(97, 214, 214, 0.14)' }),
    },
    cobalt2: {
      label: 'Cobalt2', category: 'blue', wt: true,
      term: { background: '#193549', foreground: '#FFFFFF', cursor: '#FFC600', cursorAccent: '#193549', selectionBackground: '#265373', black: '#0D1C28', red: '#FF628C', green: '#3AD900', yellow: '#FFC600', blue: '#1478DB', magenta: '#FF9D00', cyan: '#80FCFF', white: '#E5E5E5', brightBlack: '#5E7C94', brightRed: '#FF628C', brightGreen: '#3AD900', brightYellow: '#FFE17D', brightBlue: '#50A5FF', brightMagenta: '#FFB454', brightCyan: '#9EFFFF', brightWhite: '#FFFFFF' },
      chrome: makeChrome({ dark: true, bg: '#122838', bar: '#152E40', paneHead: '#173245', surface: '#1D3E56', surface2: '#142B3C', border: 'rgba(148, 210, 255, 0.15)', borderStrong: 'rgba(148, 210, 255, 0.28)', text: '#E0F2FE', textStrong: '#FFFFFF', muted: '#8DB3CE', accent: '#FFC600', accentSoft: 'rgba(255, 198, 0, 0.15)', hover: 'rgba(255, 255, 255, 0.07)', tabActive: 'rgba(255, 255, 255, 0.10)' }),
    },
    solarizeddark: {
      label: 'Solarized Dark', category: 'blue', wt: true,
      term: { background: '#002B36', foreground: '#93A1A1', cursor: '#93A1A1', cursorAccent: '#002B36', selectionBackground: '#073642', black: '#073642', red: '#DC322F', green: '#859900', yellow: '#B58900', blue: '#268BD2', magenta: '#6C71C4', cyan: '#2AA198', white: '#EEE8D5', brightBlack: '#586E75', brightRed: '#CB4B16', brightGreen: '#586E75', brightYellow: '#657B83', brightBlue: '#839496', brightMagenta: '#6C71C4', brightCyan: '#93A1A1', brightWhite: '#FDF6E3' },
      chrome: makeChrome({ dark: true, bg: '#00212B', bar: '#00252E', paneHead: '#022A35', surface: '#073642', surface2: '#00232C', border: 'rgba(147, 161, 161, 0.16)', borderStrong: 'rgba(147, 161, 161, 0.30)', text: '#93A1A1', textStrong: '#FDF6E3', muted: '#657B83', accent: '#2AA198', accentSoft: 'rgba(42, 161, 152, 0.18)', hover: 'rgba(255, 255, 255, 0.06)', tabActive: 'rgba(42, 161, 152, 0.16)' }),
    },
    nightowl: {
      label: 'Night Owl', category: 'blue', wt: false,
      term: { background: '#011627', foreground: '#D6DEEB', cursor: '#80A4C2', cursorAccent: '#011627', selectionBackground: '#1D3B53', black: '#011627', red: '#EF5350', green: '#22DA6E', yellow: '#ADDB67', blue: '#82AAFF', magenta: '#C792EA', cyan: '#21C7A8', white: '#FFFFFF', brightBlack: '#575656', brightRed: '#EF5350', brightGreen: '#22DA6E', brightYellow: '#FFEB95', brightBlue: '#82AAFF', brightMagenta: '#C792EA', brightCyan: '#7FDBCA', brightWhite: '#FFFFFF' },
      chrome: makeChrome({ dark: true, bg: '#01111E', bar: '#011423', paneHead: '#03182B', surface: '#062038', surface2: '#011321', border: 'rgba(130, 170, 255, 0.14)', borderStrong: 'rgba(130, 170, 255, 0.28)', text: '#D6DEEB', textStrong: '#FFFFFF', muted: '#7E97B0', accent: '#82AAFF', accentSoft: 'rgba(130, 170, 255, 0.16)', hover: 'rgba(255, 255, 255, 0.06)', tabActive: 'rgba(130, 170, 255, 0.14)' }),
    },
    nord: {
      label: 'Nord Frost', category: 'blue', wt: true,
      term: { background: '#2E3440', foreground: '#ECEFF4', cursor: '#88C0D0', cursorAccent: '#2E3440', selectionBackground: '#434C5E', black: '#3B4252', red: '#BF616A', green: '#A3BE8C', yellow: '#EBCB8B', blue: '#81A1C1', magenta: '#B48EAD', cyan: '#88C0D0', white: '#E5E9F0', brightBlack: '#4C566A', brightRed: '#BF616A', brightGreen: '#A3BE8C', brightYellow: '#EBCB8B', brightBlue: '#81A1C1', brightMagenta: '#B48EAD', brightCyan: '#8FBCBB', brightWhite: '#ECEFF4' },
      chrome: makeChrome({ dark: true, bg: '#272C36', bar: '#2A303B', paneHead: '#2E3440', surface: '#3B4252', surface2: '#2B313C', border: 'rgba(216, 222, 233, 0.12)', borderStrong: 'rgba(216, 222, 233, 0.24)', text: '#D8DEE9', textStrong: '#ECEFF4', muted: '#8E99AD', accent: '#88C0D0', accentSoft: 'rgba(136, 192, 208, 0.16)', hover: 'rgba(255, 255, 255, 0.06)', tabActive: 'rgba(136, 192, 208, 0.14)' }),
    },
    campbell: {
      label: 'Campbell', category: 'dark', wt: true,
      term: { background: '#0C0C0C', foreground: '#CCCCCC', cursor: '#FFFFFF', cursorAccent: '#0C0C0C', selectionBackground: '#333333', black: '#0C0C0C', red: '#C50F1F', green: '#13A10E', yellow: '#C19C00', blue: '#0037DA', magenta: '#881798', cyan: '#3A96DD', white: '#CCCCCC', brightBlack: '#767676', brightRed: '#E74856', brightGreen: '#16C60C', brightYellow: '#F9F1A5', brightBlue: '#3B78FF', brightMagenta: '#B4009E', brightCyan: '#61D6D6', brightWhite: '#F2F2F2' },
      chrome: makeChrome({ dark: true, bg: '#070708', bar: '#111113', paneHead: '#121215', surface: '#18181B', surface2: '#0F0F12', border: 'rgba(255, 255, 255, 0.10)', borderStrong: 'rgba(255, 255, 255, 0.20)', text: '#D4D4D8', textStrong: '#FFFFFF', muted: '#8A8A93', accent: '#3B78FF', accentSoft: 'rgba(59, 120, 255, 0.16)', hover: 'rgba(255, 255, 255, 0.06)', tabActive: 'rgba(255, 255, 255, 0.10)' }),
    },
    onehalfdark: {
      label: 'One Half Dark', category: 'dark', wt: true,
      term: { background: '#282C34', foreground: '#DCDFE4', cursor: '#DCDFE4', cursorAccent: '#282C34', selectionBackground: '#3E4451', black: '#282C34', red: '#E06C75', green: '#98C379', yellow: '#E5C07B', blue: '#61AFEF', magenta: '#C678DD', cyan: '#56B6C2', white: '#DCDFE4', brightBlack: '#5A6374', brightRed: '#E06C75', brightGreen: '#98C379', brightYellow: '#E5C07B', brightBlue: '#61AFEF', brightMagenta: '#C678DD', brightCyan: '#56B6C2', brightWhite: '#FFFFFF' },
      chrome: makeChrome({ dark: true, bg: '#21252B', bar: '#242830', paneHead: '#272B33', surface: '#2C313A', surface2: '#21252B', border: 'rgba(255, 255, 255, 0.09)', borderStrong: 'rgba(255, 255, 255, 0.18)', text: '#DCDFE4', textStrong: '#FFFFFF', muted: '#7F848E', accent: '#61AFEF', accentSoft: 'rgba(97, 175, 239, 0.15)', hover: 'rgba(255, 255, 255, 0.06)', tabActive: 'rgba(255, 255, 255, 0.09)' }),
    },
    obsidian: {
      label: 'Obsidian Cyber', category: 'dark', wt: false,
      term: { background: '#06080D', foreground: '#EAF2FB', cursor: '#38BDF8', cursorAccent: '#06080D', selectionBackground: '#163252', black: '#0D121F', red: '#FF4D6D', green: '#10F5A0', yellow: '#F5B942', blue: '#3B8EFF', magenta: '#A87FFB', cyan: '#00D9FF', white: '#C9D7E8', brightBlack: '#566882', brightRed: '#FF6B88', brightGreen: '#4DFFBE', brightYellow: '#FFD166', brightBlue: '#66ADFF', brightMagenta: '#C4A5FF', brightCyan: '#5CE8FF', brightWhite: '#F8FBFF' },
      chrome: makeChrome({ dark: true, bg: '#080A0F', bar: '#0D1017', paneHead: '#0B0E15', surface: '#10141D', surface2: '#0A0D14', border: 'rgba(255, 255, 255, 0.08)', borderStrong: 'rgba(255, 255, 255, 0.16)', text: '#D9E1EC', textStrong: '#FFFFFF', muted: '#7A8599', accent: '#38BDF8', accentSoft: 'rgba(56, 189, 248, 0.14)', hover: 'rgba(255, 255, 255, 0.06)', tabActive: 'rgba(255, 255, 255, 0.08)' }),
    },
    tokyonight: {
      label: 'Tokyo Night', category: 'dark', wt: false,
      term: { background: '#1A1B26', foreground: '#C0CAF5', cursor: '#7AA2F7', cursorAccent: '#1A1B26', selectionBackground: '#283457', black: '#15161E', red: '#F7768E', green: '#9ECE6A', yellow: '#E0AF68', blue: '#7AA2F7', magenta: '#BB9AF7', cyan: '#7DCFFF', white: '#A9B1D6', brightBlack: '#414868', brightRed: '#FF899D', brightGreen: '#B9F27C', brightYellow: '#FF9E64', brightBlue: '#89B4FA', brightMagenta: '#C0CAF5', brightCyan: '#B4F9F8', brightWhite: '#C0CAF5' },
      chrome: makeChrome({ dark: true, bg: '#16161E', bar: '#181924', paneHead: '#1A1B26', surface: '#1F2335', surface2: '#16161E', border: 'rgba(192, 202, 245, 0.10)', borderStrong: 'rgba(192, 202, 245, 0.20)', text: '#C0CAF5', textStrong: '#FFFFFF', muted: '#737AA2', accent: '#7AA2F7', accentSoft: 'rgba(122, 162, 247, 0.16)', hover: 'rgba(255, 255, 255, 0.06)', tabActive: 'rgba(122, 162, 247, 0.15)' }),
    },
    dracula: {
      label: 'Dracula', category: 'dark', wt: false,
      term: { background: '#282A36', foreground: '#F8F8F2', cursor: '#F8F8F2', cursorAccent: '#282A36', selectionBackground: '#44475A', black: '#21222C', red: '#FF5555', green: '#50FA7B', yellow: '#F1FA8C', blue: '#BD93F9', magenta: '#FF79C6', cyan: '#8BE9FD', white: '#F8F8F2', brightBlack: '#6272A4', brightRed: '#FF6E6E', brightGreen: '#69FF94', brightYellow: '#FFFFA5', brightBlue: '#D6ACFF', brightMagenta: '#FF92DF', brightCyan: '#A4FFFF', brightWhite: '#FFFFFF' },
      chrome: makeChrome({ dark: true, bg: '#21222C', bar: '#232530', paneHead: '#272935', surface: '#2D303E', surface2: '#21222C', border: 'rgba(248, 248, 242, 0.10)', borderStrong: 'rgba(248, 248, 242, 0.20)', text: '#F8F8F2', textStrong: '#FFFFFF', muted: '#8F9BBF', accent: '#BD93F9', accentSoft: 'rgba(189, 147, 249, 0.16)', hover: 'rgba(255, 255, 255, 0.06)', tabActive: 'rgba(189, 147, 249, 0.15)' }),
    },
  };

  global.NETDESK_THEMES = TERM_THEMES;
  global.NETDESK_FONTS = TERM_FONTS;
})(window);
