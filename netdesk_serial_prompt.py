#!/usr/bin/env python3
"""Modern popup dialog shown when a USB serial adapter is plugged in.

Outputs a single JSON line to stdout and exits:
  {"action": "netdesk" | "aether" | "ignore", "baud": 9600}
"""
from __future__ import annotations

import argparse
import json
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

STYLE = '''
QDialog {
  background: #0d1017;
  color: #e2e8f0;
  font-family: "DejaVu Sans", sans-serif;
  border: 1px solid #243044;
}
QLabel#eyebrow {
  color: #38bdf8;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 1px;
}
QLabel#title {
  color: #f8fafc;
  font-size: 17px;
  font-weight: 700;
}
QLabel#sub {
  color: #94a3b8;
  font-size: 12px;
}
QComboBox {
  background: #151b26;
  color: #f1f5f9;
  border: 1px solid #334155;
  border-radius: 7px;
  padding: 6px 10px;
  font-size: 12.5px;
}
QPushButton {
  background: #151b26;
  color: #e2e8f0;
  border: 1px solid #334155;
  border-radius: 8px;
  padding: 11px 14px;
  font-size: 12.5px;
  font-weight: 600;
  text-align: left;
}
QPushButton:hover {
  background: #1e293b;
  border-color: #64748b;
}
QPushButton#optLog {
  background: #0f2938;
  border-color: #0ea5e9;
  color: #e0f2fe;
}
QPushButton#optLog:hover {
  background: #143a50;
  border-color: #38bdf8;
}
QPushButton#optConsole {
  background: #102a24;
  border-color: #10b981;
  color: #d1fae5;
}
QPushButton#optConsole:hover {
  background: #153c32;
  border-color: #34d399;
}
QPushButton#ignoreBtn {
  text-align: center;
  padding: 7px 14px;
  font-size: 11.5px;
  color: #94a3b8;
}
'''

COMMON_BAUDS = ['9600', '115200', '57600', '38400', '19200']


class SerialHotplugPrompt(QDialog):
    def __init__(self, port: str, label: str = '', default_baud: int = 9600):
        super().__init__()
        self.result_payload = {'action': 'ignore', 'baud': int(default_baud or 9600)}
        self.setWindowTitle('USB Serial Cable Detected')
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.setFixedWidth(440)
        self.setStyleSheet(STYLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        eyebrow = QLabel('NETDESK · SERIAL HOTPLUG')
        eyebrow.setObjectName('eyebrow')
        layout.addWidget(eyebrow)

        title = QLabel(port)
        title.setObjectName('title')
        layout.addWidget(title)

        sub_text = label.strip() or 'USB Serial Console Adapter'
        sub = QLabel(sub_text)
        sub.setObjectName('sub')
        sub.setWordWrap(True)
        layout.addWidget(sub)

        baud_row = QHBoxLayout()
        baud_lbl = QLabel('Baud rate (8N1):')
        baud_lbl.setObjectName('sub')
        self.baud = QComboBox()
        self.baud.setEditable(True)
        self.baud.addItems(COMMON_BAUDS)
        self.baud.setCurrentText(str(default_baud))
        baud_row.addWidget(baud_lbl)
        baud_row.addWidget(self.baud, 1)
        layout.addLayout(baud_row)

        layout.addSpacing(4)

        btn_log = QPushButton('  [1]  With Logging & Serial Menu  →  NetDesk Studio\n        Auto-named hostname logs + pre-built serial presets')
        btn_log.setObjectName('optLog')
        btn_log.setDefault(True)
        btn_log.clicked.connect(lambda: self.choose('netdesk'))
        layout.addWidget(btn_log)

        btn_console = QPushButton('  [2]  Console Only (No Log)  →  Aether Terminal\n        Opens a raw tab in your main Aether Terminal')
        btn_console.setObjectName('optConsole')
        btn_console.clicked.connect(lambda: self.choose('aether'))
        layout.addWidget(btn_console)

        bottom = QHBoxLayout()
        bottom.addStretch()
        btn_ignore = QPushButton('Ignore until replug (Esc)')
        btn_ignore.setObjectName('ignoreBtn')
        btn_ignore.clicked.connect(lambda: self.choose('ignore'))
        bottom.addWidget(btn_ignore)
        layout.addLayout(bottom)

    def _current_baud(self) -> int:
        raw = self.baud.currentText().strip()
        try:
            val = int(raw)
            if 300 <= val <= 4000000:
                return val
        except ValueError:
            pass
        return 9600

    def choose(self, action: str) -> None:
        self.result_payload = {'action': action, 'baud': self._current_baud()}
        self.accept()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_1:
            self.choose('netdesk')
            return
        if event.key() == Qt.Key.Key_2:
            self.choose('aether')
            return
        super().keyPressEvent(event)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', required=True)
    parser.add_argument('--label', default='')
    parser.add_argument('--baud', type=int, default=9600)
    args = parser.parse_args(argv)

    app = QApplication.instance() or QApplication(['netdesk-serial-prompt'])
    dialog = SerialHotplugPrompt(args.port, args.label, args.baud)
    dialog.exec()
    print(json.dumps(dialog.result_payload), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
