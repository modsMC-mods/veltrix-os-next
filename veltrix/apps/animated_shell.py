"""Animated login and personalized desktop entry point for VELTRIX."""
from __future__ import annotations

import sys

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QTimer, Qt, QRect, QPointF
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QRadialGradient
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from veltrix.core.profiles import authenticate, create_user
from veltrix.apps import desktop as desktop_module
from veltrix.apps.desktop_plus import VELTRIX as BaseVELTRIX


class CursorGlow(QWidget):
    """Paint a softly animated, hue-shifting glow beneath the cursor."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self._cursor = QPointF(-500, -500)
        self._target = QPointF(-500, -500)
        self._phase = 0
        self._app = QApplication.instance()
        if self._app:
            self._app.installEventFilter(self)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate_glow)
        self._timer.start(16)

    def eventFilter(self, watched, event):
        if event.type() == event.Type.MouseMove:
            try:
                point = self.mapFromGlobal(event.globalPosition().toPoint())
                if self.rect().contains(point):
                    self._target = QPointF(point)
            except (AttributeError, RuntimeError):
                pass
        return False

    def _animate_glow(self):
        self._cursor += (self._target - self._cursor) * 0.16
        self._phase = (self._phase + 1) % 360
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor("#07101a"))
        gradient.setColorAt(0.52, QColor("#14243a"))
        gradient.setColorAt(1, QColor("#26172e"))
        painter.fillRect(self.rect(), gradient)

        if self._cursor.x() >= 0:
            hue = 92 + int((self._cursor.x() / max(1, self.width())) * 105)
            hue = (hue + self._phase // 18) % 360
            glow = QColor.fromHsv(hue, 220, 255, 115)
            radius = max(220, min(self.width(), self.height()) * 0.48)
            radial = QRadialGradient(self._cursor, radius)
            radial.setColorAt(0, glow)
            radial.setColorAt(0.42, QColor(glow.red(), glow.green(), glow.blue(), 42))
            radial.setColorAt(1, QColor(glow.red(), glow.green(), glow.blue(), 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(radial)
            painter.drawEllipse(QPointF(self._cursor), radius, radius)

        # Powolne, dekoracyjne orbity w tle.
        painter.setPen(QColor(210, 230, 255, 20))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        size = min(self.width(), self.height())
        painter.drawEllipse(int(self.width() * 0.68), int(self.height() * 0.12), size // 2, size // 2)
        painter.drawEllipse(int(self.width() * 0.72), int(self.height() * 0.17), size // 2 - 30, size // 2 - 30)

    def closeEvent(self, event):
        if self._app:
            self._app.removeEventFilter(self)
        super().closeEvent(event)


class LoginWindow(QMainWindow):
    """Local profile login; first-time users can create a profile here."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("VELTRIX • Logowanie")
        self.setMinimumSize(760, 560)
        self.resize(980, 680)
        self.desktop = None

        backdrop = CursorGlow()
        self.setCentralWidget(backdrop)
        root = QVBoxLayout(backdrop)
        root.setContentsMargins(24, 24, 24, 24)
        root.addWidget(QLabel("V/ELTRIX   •   PERSONAL DESKTOP", objectName="brand"))
        root.addStretch(1)

        card = QFrame()
        card.setObjectName("loginCard")
        card.setMaximumWidth(440)
        card.setMinimumWidth(360)
        card.setStyleSheet("""
            QFrame#loginCard { background: rgba(13, 19, 29, 238); border: 1px solid rgba(166,255,0,100); border-radius: 22px; }
            QLabel { color: #f2f6fa; }
            QLabel#muted { color: #a7b3c3; }
            QLineEdit { background: #111a26; color: #f2f6fa; border: 1px solid #344456; border-radius: 10px; padding: 13px; }
            QLineEdit:focus { border: 1px solid #a6ff00; }
            QPushButton { background: #192330; color: #f2f6fa; border: 1px solid #344456; border-radius: 10px; padding: 12px; font-weight: 700; }
            QPushButton:hover { border-color: #a6ff00; color: #c5ff66; }
            QPushButton#primary { background: #a6ff00; color: #10150a; border: 0; }
            QPushButton#primary:hover { background: #c1ff4c; }
        """)
        box = QVBoxLayout(card)
        box.setContentsMargins(30, 28, 30, 26)
        box.setSpacing(13)
        eyebrow = QLabel("SECURE SESSION")
        eyebrow.setStyleSheet("color:#a6ff00;font-size:11px;font-weight:800;letter-spacing:2px;")
        box.addWidget(eyebrow)
        title = QLabel("Zaloguj się do VELTRIX")
        title.setStyleSheet("font-size:25px;font-weight:800;")
        box.addWidget(title)
        subtitle = QLabel("Zaloguj się do swojego profilu albo utwórz nowy, lokalny profil.")
        subtitle.setObjectName("muted")
        subtitle.setWordWrap(True)
        box.addWidget(subtitle)
        self.username = QLineEdit()
        self.username.setPlaceholderText("Nazwa użytkownika")
        self.username.setMaxLength(48)
        self.password = QLineEdit()
        self.password.setPlaceholderText("Hasło")
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.returnPressed.connect(self.login)
        box.addWidget(self.username)
        box.addWidget(self.password)
        self.status = QLabel("Twoje dane profilu pozostają na tym komputerze.")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        box.addWidget(self.status)
        actions = QHBoxLayout()
        sign_in = QPushButton("ZALOGUJ")
        sign_in.setObjectName("primary")
        sign_in.clicked.connect(self.login)
        create = QPushButton("UTWÓRZ PROFIL")
        create.clicked.connect(self.register)
        actions.addWidget(sign_in)
        actions.addWidget(create)
        box.addLayout(actions)

        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(card)
        row.addStretch(1)
        root.addLayout(row)
        root.addStretch(2)
        footer = QLabel("VELTRIX DESKTOP   /   Windows + Linux")
        footer.setStyleSheet("color:rgba(235,242,250,155);font-size:10px;font-weight:700;letter-spacing:1px;")
        root.addWidget(footer)
        backdrop.setStyleSheet("QLabel#brand { color: white; font-size: 15px; font-weight: 900; letter-spacing: 2px; }")

        effect = QGraphicsOpacityEffect(card)
        card.setGraphicsEffect(effect)
        effect.setOpacity(0)
        self.card_animation = QPropertyAnimation(effect, b"opacity", self)
        self.card_animation.setDuration(700)
        self.card_animation.setStartValue(0.0)
        self.card_animation.setEndValue(1.0)
        self.card_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.card_animation.start()

    def login(self):
        username = self.username.text().strip()
        password = self.password.text()
        if not username or not password:
            self.status.setText("Wpisz nazwę użytkownika i hasło.")
            return
        try:
            if not authenticate(username, password):
                self.status.setText("Nieprawidłowa nazwa użytkownika lub hasło.")
                return
        except (OSError, ValueError) as error:
            self.status.setText(f"Nie można odczytać profili: {error}")
            return
        self.start_desktop(username)

    def register(self):
        username = self.username.text().strip()
        password = self.password.text()
        if len(username) < 2:
            self.status.setText("Nazwa użytkownika musi mieć co najmniej 2 znaki.")
            return
        if len(password) < 8:
            self.status.setText("Hasło musi mieć co najmniej 8 znaków.")
            return
        try:
            create_user(username, password)
        except (OSError, ValueError) as error:
            self.status.setText(str(error))
            return
        self.start_desktop(username)

    def start_desktop(self, username):
        self.desktop = AnimatedVELTRIX(username)
        self.desktop.showMaximized()
        self.hide()


class AnimatedVELTRIX(BaseVELTRIX):
    """VELTRIX shell with a personalized greeting and animated windows."""

    def __init__(self, username):
        self.username = username
        original_wallpaper = desktop_module.Wallpaper
        desktop_module.Wallpaper = CursorGlow
        try:
            super().__init__()
        finally:
            desktop_module.Wallpaper = original_wallpaper

        self.setWindowTitle(f"VELTRIX Desktop • {username}")
        for label in self.canvas.findChildren(QLabel):
            if label.text().strip() == "Witaj w VELTRIX.":
                label.setText(f"Witaj, {username}!")
                label.setAccessibleName("Wiadomość powitalna")
                label.setStyleSheet("font-size:30px;font-weight:800;color:white;")
                effect = QGraphicsOpacityEffect(label)
                label.setGraphicsEffect(effect)
                effect.setOpacity(0)
                self._welcome_animation = QPropertyAnimation(effect, b"opacity", self)
                self._welcome_animation.setDuration(850)
                self._welcome_animation.setStartValue(0.0)
                self._welcome_animation.setEndValue(1.0)
                self._welcome_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
                self._welcome_animation.start()
                break
        self._show_welcome_toast()

    def _show_welcome_toast(self):
        self.welcome_toast = QLabel(f"✦  Witaj, {self.username}! Miło Cię widzieć.", self.canvas)
        self.welcome_toast.setStyleSheet("""
            QLabel { background: rgba(14, 22, 31, 235); color: #f2f6fa; border: 1px solid #a6ff00;
                     border-radius: 13px; padding: 13px 18px; font-size: 14px; font-weight: 700; }
        """)
        self.welcome_toast.adjustSize()
        end_x = max(20, self.canvas.width() - self.welcome_toast.width() - 28)
        end_y = 28
        self.welcome_toast.setGeometry(end_x + 24, end_y, self.welcome_toast.width(), self.welcome_toast.height())
        self.welcome_toast.raise_()
        effect = QGraphicsOpacityEffect(self.welcome_toast)
        self.welcome_toast.setGraphicsEffect(effect)
        effect.setOpacity(0)
        self._toast_fade = QPropertyAnimation(effect, b"opacity", self)
        self._toast_fade.setDuration(650)
        self._toast_fade.setStartValue(0.0)
        self._toast_fade.setEndValue(1.0)
        self._toast_fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._toast_move = QPropertyAnimation(self.welcome_toast, b"geometry", self)
        self._toast_move.setDuration(650)
        self._toast_move.setStartValue(self.welcome_toast.geometry())
        self._toast_move.setEndValue(QRect(end_x, end_y, self.welcome_toast.width(), self.welcome_toast.height()))
        self._toast_move.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._toast_fade.start()
        self._toast_move.start()
        QTimer.singleShot(5000, self._fade_welcome_toast)

    def _fade_welcome_toast(self):
        if not hasattr(self, "welcome_toast"):
            return
        effect = self.welcome_toast.graphicsEffect()
        if effect:
            self._toast_fade = QPropertyAnimation(effect, b"opacity", self)
            self._toast_fade.setDuration(500)
            self._toast_fade.setStartValue(effect.opacity())
            self._toast_fade.setEndValue(0.0)
            self._toast_fade.start()

    def show_window(self, window):
        super().show_window(window)
        effect = QGraphicsOpacityEffect(window)
        window.setGraphicsEffect(effect)
        effect.setOpacity(0)
        animation = QPropertyAnimation(effect, b"opacity", window)
        animation.setDuration(220)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        window._veltrix_open_animation = animation
        animation.start()


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("VELTRIX Desktop")
    app.setStyle("Fusion")
    window = LoginWindow()
    window.showMaximized()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
