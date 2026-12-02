"""VELTRIX Studio: extra motion, quick actions and transparent command feedback.

This adapts interaction ideas (natural-language action requests and visible
feedback) without reusing Fable OS code. Every request is matched against a
small local allow-list; arbitrary text is never sent to a shell or executed.
"""
from __future__ import annotations

import math
import sys
import time

from PyQt6.QtCore import QPointF, QTimer, Qt
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QInputDialog, QPushButton

from veltrix.apps import animated_shell
from veltrix.apps.animated_shell import AnimatedVELTRIX, CursorGlow, LoginWindow
from veltrix.apps.studio_tools import StudioTools


class AmbientWallpaper(CursorGlow):
    """Cursor-reactive wallpaper with gently drifting ambient particles."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._started = time.monotonic()
        self._particle_timer = QTimer(self)
        self._particle_timer.timeout.connect(self.update)
        self._particle_timer.start(40)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        elapsed = time.monotonic() - self._started
        for index in range(34):
            x = (index * 137 + 41) % max(1, self.width())
            base_y = (index * 83 + 29) % max(1, self.height())
            y = base_y + math.sin(elapsed * 0.55 + index) * 10
            alpha = 34 + int((math.sin(elapsed + index * 0.7) + 1) * 24)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(192, 230, 255, alpha))
            radius = 1.4 + (index % 3) * 0.45
            painter.drawEllipse(QPointF(x, y), radius, radius)


class StudioDesktop(AnimatedVELTRIX):
    """Desktop with a conversational but strictly allow-listed action palette."""

    def __init__(self, username):
        original_wallpaper = animated_shell.CursorGlow
        animated_shell.CursorGlow = AmbientWallpaper
        try:
            super().__init__(username)
        finally:
            animated_shell.CursorGlow = original_wallpaper
        self.setWindowTitle(f"VELTRIX Studio • {username}")
        self._studio_tools_window = None
        self._install_studio_controls()

    def _install_studio_controls(self):
        taskbar = self.findChild(QFrame, "taskbar")
        if taskbar and taskbar.layout():
            tools = QPushButton("✦  Studio")
            tools.setToolTip("Kalendarz, timer, schowek, system i ZIP")
            tools.setStyleSheet("QPushButton { background:#1b2832; border:1px solid #44ddff; color:#d5f8ff; font-weight:800; }")
            tools.clicked.connect(self.open_studio_tools)
            taskbar.layout().insertWidget(2, tools)
            ask = QPushButton("✧  Zapytaj")
            ask.setToolTip("Napisz zwykłym językiem, co chcesz otworzyć")
            ask.setStyleSheet("QPushButton { background:#1b2832; border:1px solid #a6ff00; color:#d5ff91; font-weight:800; }")
            ask.clicked.connect(self.open_action_palette)
            taskbar.layout().insertWidget(3, ask)

        for panel in self.canvas.findChildren(QFrame, "glass"):
            layout = panel.layout()
            if layout:
                caption = QLabel("✦  VELTRIX STUDIO  /  RUCHOME ŚWIATŁO • SZYBKIE AKCJE • LOKALNIE")
                caption.setStyleSheet("color:#c6ff6a;font-size:10px;font-weight:800;letter-spacing:1px;padding-top:8px;")
                caption.setWordWrap(True)
                layout.addWidget(caption)
                self._activity_label = QLabel("Gotowy. Wpisz zwykłym językiem np. „otwórz terminal” albo „włącz jasny motyw”.")
                self._activity_label.setStyleSheet("color:#d2d9e3;font-size:12px;padding-top:4px;")
                self._activity_label.setWordWrap(True)
                layout.addWidget(self._activity_label)
                break

    def open_studio_tools(self):
        if self._studio_tools_window is None:
            self._studio_tools_window = StudioTools(self)
            self._studio_tools_window.destroyed.connect(lambda: setattr(self, "_studio_tools_window", None))
        self._studio_tools_window.show()
        self._studio_tools_window.raise_()
        self._studio_tools_window.activateWindow()

    def open_action_palette(self):
        text, accepted = QInputDialog.getText(
            self,
            "Zapytaj VELTRIX",
            "Co chcesz zrobić? (np. otwórz terminal, pokaż komputer, włącz jasny motyw)",
        )
        if accepted and text.strip():
            self.handle_action_request(text.strip())

    def handle_action_request(self, text):
        """Resolve only explicit, supported desktop intents; never run input as code."""
        query = text.casefold()
        actions = (
            (("terminal", "konsol"), self.open_terminal, "Otwieram Terminal."),
            (("eksplorator", "plik", "folder", "file manager"), self.open_explorer, "Otwieram Eksplorator."),
            (("przeglądark", "browser", "internet", "stron"), self.open_browser, "Otwieram przeglądarkę."),
            (("gaming", "gry", "steam"), self.open_gaming, "Otwieram Gaming Hub."),
            (("ustawien", "settings", "personaliz"), self.open_settings, "Otwieram Ustawienia."),
            (("komputer", "system", "specyfikac"), self.show_system, "Pokazuję informacje o komputerze."),
            (("studio", "timer", "kalendarz", "przypomnien", "schowek", "zip"), self.open_studio_tools, "Otwieram Centrum narzędzi Studio."),
        )
        if any(word in query for word in ("jasny motyw", "motyw jasny", "light theme")):
            self.set_theme(True)
            self._report_action("Włączono jasny motyw.")
            return
        if any(word in query for word in ("ciemny motyw", "motyw ciemny", "dark theme")):
            self.set_theme(False)
            self._report_action("Włączono ciemny motyw.")
            return
        for phrases, callback, result in actions:
            if any(phrase in query for phrase in phrases):
                callback()
                self._report_action(result)
                return
        self._report_action("Nie rozpoznaję tej akcji. Mogę otwierać Terminal, Eksplorator, przeglądarkę, Gaming Hub i Studio, pokazać komputer lub zmienić motyw.")

    def _report_action(self, message):
        if hasattr(self, "_activity_label"):
            self._activity_label.setText("✦  " + message)
        self._show_welcome_toast_text(message)

    def _show_welcome_toast_text(self, message):
        toast = QLabel("✦  " + message, self.canvas)
        toast.setStyleSheet("QLabel { background:rgba(14,22,31,238); color:#f2f6fa; border:1px solid #44ddff; border-radius:12px; padding:11px 16px; font-weight:700; }")
        toast.adjustSize()
        toast.move(max(20, self.canvas.width() - toast.width() - 28), 82)
        toast.show()
        toast.raise_()
        QTimer.singleShot(2800, toast.deleteLater)


class StudioLogin(LoginWindow):
    def start_desktop(self, username):
        self.desktop = StudioDesktop(username)
        self.desktop.showMaximized()
        self.hide()


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("VELTRIX Studio")
    app.setStyle("Fusion")
    window = StudioLogin()
    window.showMaximized()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
