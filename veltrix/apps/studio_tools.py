"""Practical VELTRIX Studio tools: calendar, timer, clipboard, system and ZIP."""
from __future__ import annotations

import json
import shutil
import stat
import time
import zipfile
from datetime import date, datetime
from pathlib import Path

from PyQt6.QtCore import QDate, QTimer, Qt
from PyQt6.QtWidgets import (
    QApplication,
    QCalendarWidget,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
    QProgressBar,
)

try:
    import psutil
except ImportError:
    psutil = None

CONFIG_DIR = Path.home() / ".veltrix"
REMINDERS_FILE = CONFIG_DIR / "studio_reminders.json"

STYLE = """
QMainWindow,QWidget { background:#10141c; color:#f2f6fa; font-family:'Segoe UI',sans-serif; }
QFrame#card { background:#171d29; border:1px solid #30394a; border-radius:14px; }
QLabel#heading { font-size:24px; font-weight:800; }
QLabel#accent { color:#a6ff00; font-weight:800; }
QLabel#muted { color:#aab4c5; }
QPushButton { background:#222a38; color:#f2f6fa; border:1px solid #394457; border-radius:9px; padding:9px 13px; font-weight:600; }
QPushButton:hover { border-color:#a6ff00; color:#c6ff6a; }
QPushButton#primary { background:#a6ff00; color:#11150b; border:0; font-weight:800; }
QLineEdit,QSpinBox,QListWidget,QCalendarWidget { background:#121720; color:#f2f6fa; border:1px solid #394457; border-radius:8px; padding:7px; }
QProgressBar { background:#202a35; border:0; border-radius:5px; height:12px; text-align:center; }
QProgressBar::chunk { background:#a6ff00; border-radius:5px; }
QTabWidget::pane { border:1px solid #30394a; border-radius:10px; }
QTabBar::tab { background:#202735; color:#dce4ef; padding:10px 16px; border-radius:6px; }
QTabBar::tab:selected { background:#26351e; color:#c6ff6a; }
"""


def _load_reminders():
    try:
        data = json.loads(REMINDERS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save_reminders(items):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    REMINDERS_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


class StudioTools(QMainWindow):
    """A compact, local-first toolbox with a consistent polished interface."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("VELTRIX Studio • Centrum narzędzi")
        self.resize(940, 680)
        self.setMinimumSize(760, 560)
        self.setStyleSheet(STYLE)
        self._reminders = _load_reminders()
        self._clipboard_items = []
        self._clipboard_last = ""
        self._countdown_left = 0
        self._stopwatch_elapsed = 0
        self._countdown_running = False
        self._stopwatch_running = False

        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(22, 18, 22, 20)
        outer.setSpacing(14)
        heading = QLabel("Twoje narzędzia, w jednym miejscu")
        heading.setObjectName("heading")
        outer.addWidget(heading)
        intro = QLabel("Lokalny kalendarz, timer, schowek i diagnostyka — bez wysyłania danych.")
        intro.setObjectName("muted")
        outer.addWidget(intro)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._make_calendar(), "▦  Kalendarz")
        self.tabs.addTab(self._make_timer(), "◷  Timer")
        self.tabs.addTab(self._make_clipboard(), "▤  Schowek")
        self.tabs.addTab(self._make_system(), "⌁  System")
        self.tabs.addTab(self._make_archives(), "▣  ZIP i kopie")
        outer.addWidget(self.tabs, 1)
        self.setCentralWidget(root)

        self._tick = QTimer(self)
        self._tick.timeout.connect(self._on_tick)
        self._tick.start(1000)
        self._metrics_tick = QTimer(self)
        self._metrics_tick.timeout.connect(self.refresh_metrics)
        self._metrics_tick.start(1800)
        self.refresh_metrics()
        self._refresh_reminders()

    @staticmethod
    def _card(title):
        card = QFrame(objectName="card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(17, 15, 17, 15)
        label = QLabel(title)
        label.setObjectName("accent")
        layout.addWidget(label)
        return card, layout

    def _make_calendar(self):
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(14)
        self.calendar = QCalendarWidget()
        self.calendar.setGridVisible(True)
        self.calendar.setSelectedDate(QDate.currentDate())
        self.calendar.selectionChanged.connect(self._refresh_reminders)
        layout.addWidget(self.calendar, 3)

        side = QVBoxLayout()
        title = QLabel("Przypomnienia")
        title.setObjectName("heading")
        side.addWidget(title)
        self.reminder_list = QListWidget()
        side.addWidget(self.reminder_list, 1)
        self.reminder_text = QLineEdit()
        self.reminder_text.setPlaceholderText("Co chcesz sobie przypomnieć?")
        side.addWidget(self.reminder_text)
        add = QPushButton("＋  Dodaj przypomnienie")
        add.setObjectName("primary")
        add.clicked.connect(self.add_reminder)
        side.addWidget(add)
        remove = QPushButton("Usuń zaznaczone")
        remove.clicked.connect(self.remove_reminder)
        side.addWidget(remove)
        layout.addLayout(side, 2)
        return page

    def _refresh_reminders(self):
        if not hasattr(self, "reminder_list"):
            return
        self.reminder_list.clear()
        selected = self.calendar.selectedDate().toString("yyyy-MM-dd")
        for item in self._reminders:
            if item.get("date") == selected:
                self.reminder_list.addItem(item.get("text", ""))

    def add_reminder(self):
        text = self.reminder_text.text().strip()
        if not text:
            self.reminder_text.setFocus()
            return
        self._reminders.append({"date": self.calendar.selectedDate().toString("yyyy-MM-dd"), "text": text})
        try:
            _save_reminders(self._reminders)
        except OSError as error:
            QMessageBox.warning(self, "Kalendarz", f"Nie udało się zapisać przypomnienia:\n{error}")
            self._reminders.pop()
            return
        self.reminder_text.clear()
        self._refresh_reminders()

    def remove_reminder(self):
        row = self.reminder_list.currentRow()
        if row < 0:
            return
        selected = self.calendar.selectedDate().toString("yyyy-MM-dd")
        matches = [i for i, item in enumerate(self._reminders) if item.get("date") == selected]
        if row < len(matches):
            self._reminders.pop(matches[row])
            _save_reminders(self._reminders)
            self._refresh_reminders()

    def _make_timer(self):
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        countdown_card, cbox = self._card("ODLICZANIE")
        cbox.addWidget(QLabel("Ustaw czas, a VELTRIX da znać po zakończeniu."))
        controls = QHBoxLayout()
        self.hours = QSpinBox(); self.hours.setRange(0, 99); self.hours.setSuffix(" h")
        self.minutes = QSpinBox(); self.minutes.setRange(0, 59); self.minutes.setSuffix(" min")
        self.seconds = QSpinBox(); self.seconds.setRange(0, 59); self.seconds.setSuffix(" s")
        for control in (self.hours, self.minutes, self.seconds): controls.addWidget(control)
        cbox.addLayout(controls)
        self.countdown_label = QLabel("00:00:00")
        self.countdown_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.countdown_label.setStyleSheet("font-size:38px;font-weight:800;color:#a6ff00;padding:16px;")
        cbox.addWidget(self.countdown_label)
        buttons = QHBoxLayout()
        start = QPushButton("Start / Pauza"); start.setObjectName("primary"); start.clicked.connect(self.toggle_countdown)
        reset = QPushButton("Reset"); reset.clicked.connect(self.reset_countdown)
        buttons.addWidget(start); buttons.addWidget(reset); cbox.addLayout(buttons)
        layout.addWidget(countdown_card, 1)

        watch_card, wbox = self._card("STOPER")
        wbox.addWidget(QLabel("Mierz czas pracy, treningu albo przerwy."))
        self.stopwatch_label = QLabel("00:00:00")
        self.stopwatch_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stopwatch_label.setStyleSheet("font-size:38px;font-weight:800;color:#44ddff;padding:16px;")
        wbox.addWidget(self.stopwatch_label)
        start_watch = QPushButton("Start / Pauza"); start_watch.setObjectName("primary"); start_watch.clicked.connect(self.toggle_stopwatch)
        reset_watch = QPushButton("Wyzeruj stoper"); reset_watch.clicked.connect(self.reset_stopwatch)
        wbox.addWidget(start_watch); wbox.addWidget(reset_watch); layout.addWidget(watch_card, 1)
        return page

    @staticmethod
    def _format_time(seconds):
        hours, remainder = divmod(max(0, int(seconds)), 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    def toggle_countdown(self):
        if self._countdown_running:
            self._countdown_running = False
        else:
            if self._countdown_left <= 0:
                self._countdown_left = self.hours.value() * 3600 + self.minutes.value() * 60 + self.seconds.value()
            if self._countdown_left > 0:
                self._countdown_running = True

    def reset_countdown(self):
        self._countdown_running = False
        self._countdown_left = 0
        self.countdown_label.setText("00:00:00")

    def toggle_stopwatch(self):
        self._stopwatch_running = not self._stopwatch_running

    def reset_stopwatch(self):
        self._stopwatch_running = False
        self._stopwatch_elapsed = 0
        self.stopwatch_label.setText("00:00:00")

    def _on_tick(self):
        if self._countdown_running:
            self._countdown_left -= 1
            self.countdown_label.setText(self._format_time(self._countdown_left))
            if self._countdown_left <= 0:
                self._countdown_running = False
                QApplication.beep()
                QMessageBox.information(self, "Timer", "Czas minął!")
        if self._stopwatch_running:
            self._stopwatch_elapsed += 1
            self.stopwatch_label.setText(self._format_time(self._stopwatch_elapsed))
        if getattr(self, "clipboard_opt_in", None) and self.clipboard_opt_in.isChecked():
            text = QApplication.clipboard().text().strip()
            if text and text != self._clipboard_last:
                self._clipboard_last = text
                self._clipboard_items.insert(0, text[:2000])
                del self._clipboard_items[50:]
                self._refresh_clipboard()

    def _make_clipboard(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        title = QLabel("Historia schowka")
        title.setObjectName("heading")
        layout.addWidget(title)
        note = QLabel("Historia jest domyślnie wyłączona i przechowywana tylko w pamięci tej sesji.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.clipboard_opt_in = QCheckBox("Włącz lokalne zapamiętywanie tekstu schowka (maks. 50 wpisów)")
        layout.addWidget(self.clipboard_opt_in)
        self.clipboard_list = QListWidget()
        self.clipboard_list.itemDoubleClicked.connect(lambda item: QApplication.clipboard().setText(item.text()))
        layout.addWidget(self.clipboard_list, 1)
        actions = QHBoxLayout()
        copy = QPushButton("Kopiuj zaznaczone"); copy.clicked.connect(self.copy_clipboard_item)
        clear = QPushButton("Wyczyść historię"); clear.clicked.connect(self.clear_clipboard_history)
        actions.addWidget(copy); actions.addWidget(clear); actions.addStretch()
        layout.addLayout(actions)
        return page

    def _refresh_clipboard(self):
        self.clipboard_list.clear()
        for text in self._clipboard_items:
            self.clipboard_list.addItem(text.replace("\n", " "))

    def copy_clipboard_item(self):
        item = self.clipboard_list.currentItem()
        if item:
            QApplication.clipboard().setText(item.text())

    def clear_clipboard_history(self):
        self._clipboard_items.clear()
        self._clipboard_last = ""
        self._refresh_clipboard()

    def _make_system(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        title = QLabel("Stan komputera")
        title.setObjectName("heading")
        layout.addWidget(title)
        self.platform_info = QLabel(f"{shutil.which('python') or 'Python'} • {Path.home()}")
        self.platform_info.setObjectName("muted")
        layout.addWidget(self.platform_info)
        self.cpu_text = QLabel("Procesor  •  zbieram dane…")
        self.cpu_bar = QProgressBar(); self.cpu_bar.setRange(0, 100)
        self.ram_text = QLabel("Pamięć  •  zbieram dane…")
        self.ram_bar = QProgressBar(); self.ram_bar.setRange(0, 100)
        layout.addSpacing(14)
        for label, bar in ((self.cpu_text, self.cpu_bar), (self.ram_text, self.ram_bar)):
            card, box = self._card("TELEMETRIA NA ŻYWO")
            box.addWidget(label); box.addWidget(bar)
            layout.addWidget(card)
        self.disk_text = QLabel("")
        self.disk_text.setObjectName("muted")
        layout.addWidget(self.disk_text)
        layout.addStretch()
        if psutil is None:
            hint = QLabel("Opcjonalnie zainstaluj psutil, aby zobaczyć odczyty CPU i RAM.")
            hint.setObjectName("muted"); layout.addWidget(hint)
        return page

    def refresh_metrics(self):
        if psutil is not None:
            cpu = psutil.cpu_percent()
            memory = psutil.virtual_memory()
            self.cpu_text.setText(f"Procesor  •  {cpu:.0f}%")
            self.cpu_bar.setValue(int(cpu))
            self.ram_text.setText(f"Pamięć  •  {memory.percent:.0f}% ({memory.used / 1024**3:.1f} / {memory.total / 1024**3:.1f} GB)")
            self.ram_bar.setValue(int(memory.percent))
        try:
            disk = shutil.disk_usage(Path.home())
            used = disk.total - disk.free
            self.disk_text.setText(f"Dysk domowy: {used / 1024**3:.1f} GB użyte • {disk.free / 1024**3:.1f} GB wolne")
        except OSError:
            self.disk_text.setText("Nie udało się odczytać informacji o dysku domowym.")

    def _make_archives(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 14, 14, 14)
        title = QLabel("Archiwa i kopie ZIP")
        title.setObjectName("heading")
        layout.addWidget(title)
        description = QLabel("Twórz archiwa ZIP i rozpakowuj je z kontrolą ścieżek. Przy rozpakowywaniu odrzucane są niebezpieczne ścieżki i archiwa o nadmiernym rozmiarze.")
        description.setObjectName("muted")
        description.setWordWrap(True)
        layout.addWidget(description)
        create = QPushButton("＋  Utwórz ZIP z wybranych plików")
        create.setObjectName("primary")
        create.clicked.connect(self.create_archive)
        extract = QPushButton("⇩  Bezpiecznie rozpakuj ZIP")
        extract.clicked.connect(self.extract_archive)
        layout.addWidget(create); layout.addWidget(extract)
        self.archive_status = QLabel("Archiwa pozostają lokalnie na tym urządzeniu.")
        self.archive_status.setObjectName("muted")
        self.archive_status.setWordWrap(True)
        layout.addWidget(self.archive_status)
        layout.addStretch()
        return page

    def create_archive(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Wybierz pliki do archiwum", str(Path.home()))
        if not paths:
            return
        target, _ = QFileDialog.getSaveFileName(self, "Zapisz archiwum", str(Path.home() / "veltrix-backup.zip"), "Archiwa ZIP (*.zip)")
        if not target:
            return
        try:
            with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                for raw in paths:
                    path = Path(raw)
                    if path.is_file() and not path.is_symlink():
                        archive.write(path, path.name)
            self.archive_status.setText(f"Gotowe — zapisano {len(paths)} plików: {target}")
        except (OSError, zipfile.BadZipFile) as error:
            QMessageBox.critical(self, "Nie udało się utworzyć ZIP", str(error))

    def extract_archive(self):
        raw, _ = QFileDialog.getOpenFileName(self, "Wybierz archiwum ZIP", str(Path.home()), "Archiwa ZIP (*.zip)")
        if not raw:
            return
        destination = QFileDialog.getExistingDirectory(self, "Wybierz folder docelowy", str(Path.home()))
        if not destination:
            return
        root = Path(destination).resolve()
        try:
            with zipfile.ZipFile(raw) as archive:
                entries = archive.infolist()
                if len(entries) > 5000 or sum(entry.file_size for entry in entries) > 1024**3:
                    raise ValueError("Archiwum przekracza limit bezpieczeństwa (5000 wpisów / 1 GB rozpakowanych danych).")
                for entry in entries:
                    mode = entry.external_attr >> 16
                    if stat.S_ISLNK(mode):
                        raise ValueError(f"Archiwum zawiera dowiązanie symboliczne: {entry.filename}")
                    target = (root / entry.filename).resolve()
                    if target != root and root not in target.parents:
                        raise ValueError(f"Archiwum zawiera niedozwoloną ścieżkę: {entry.filename}")
                archive.extractall(root)
            self.archive_status.setText(f"Rozpakowano {len(entries)} wpisów do: {root}")
        except (OSError, ValueError, zipfile.BadZipFile, RuntimeError) as error:
            QMessageBox.critical(self, "Nie udało się rozpakować ZIP", str(error))


__all__ = ["StudioTools"]
