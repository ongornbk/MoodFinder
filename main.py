"""MoodFinder — aplikacja desktopowa PySide6 + SQLite."""
from __future__ import annotations

import argparse
from html import escape
from pathlib import Path
import sqlite3
import sys

try:
    from PySide6.QtCore import Qt, QLocale, QSignalBlocker, QUrl, Signal
    from PySide6.QtGui import QColor, QDesktopServices, QFont, QPalette
    from PySide6.QtWidgets import (
        QApplication, QAbstractItemView, QAbstractSpinBox, QComboBox, QDialog, QDoubleSpinBox,
        QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
        QLineEdit, QMainWindow, QMessageBox, QPushButton, QScrollArea,
        QSizePolicy, QSlider, QSplitter, QTabWidget, QTableWidget, QTableWidgetItem,
        QVBoxLayout, QWidget,
    )
except ImportError:
    raise SystemExit('Brak PySide6. Zainstaluj zależności: python -m pip install -r requirements.txt')

from core import Database, MOODS, Record, dominant_moods, profile, rank_records, record_matches_filter, validate_record

APP_NAME = 'MoodFinder'
BASE_DIR = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent
STYLESHEET = '''
QWidget { color: #23332f; font-size: 13px; }
QMainWindow, QDialog, QWidget#page { background: #f2f5f3; }
QFrame#topbar { background: #ffffff; border-bottom: 1px solid #dfe7e2; }
QLabel#brand { font-size: 25px; font-weight: 700; color: #214f42; }
QLabel#heading { font-size: 18px; font-weight: 700; color: #23463b; }
QLabel#sub { color: #61736b; font-size: 12px; }
QLabel#strong { font-size: 14px; font-weight: 600; }
QLabel#empty { color: #60736a; font-size: 14px; }
QLabel#fileinfo { color: #426650; font-size: 12px; }
QFrame#panel { background: #ffffff; border: 1px solid #dfe7e2; border-radius: 12px; }
QFrame#hairline { background: #e7ede9; max-height: 1px; border: none; }
QTabWidget::pane { border: none; background: #f2f5f3; }
QTabWidget::tab-bar { left: 24px; }
QTabBar::tab { background: #f2f5f3; color: #64746c; padding: 13px 22px; border-bottom: 3px solid transparent; font-weight: 600; }
QTabBar::tab:selected { color: #235a48; border-bottom-color: #34775e; }
QTabBar::tab:hover:!selected { color: #235a48; background: #e9f0eb; }
QPushButton { background: #ffffff; border: 1px solid #cbd9d1; border-radius: 7px; color: #304d40; min-height: 33px; padding: 1px 14px; font-weight: 600; }
QPushButton:hover { background: #eef5f0; border-color: #94b5a2; }
QPushButton:pressed { background: #e4eee7; }
QPushButton:disabled { background: #f2f4f3; color: #a4afaa; border-color: #e0e5e2; }
QPushButton#primary { background: #28664f; border-color: #28664f; color: white; }
QPushButton#primary:hover { background: #20523f; }
QPushButton#primary:pressed { background: #173d30; }
QPushButton#primary:disabled { background: #a4b8ac; border-color: #a4b8ac; }
QPushButton#danger { color: #a83838; border-color: #e1c4c4; }
QPushButton#danger:hover { background: #fff1f0; }
QPushButton#danger:disabled { color: #b7aaa8; background: #f5f3f2; border-color: #e7e1df; }
QLineEdit, QDoubleSpinBox, QComboBox { background: #ffffff; border: 1px solid #cddbd3; border-radius: 6px; padding: 6px 8px; selection-background-color: #b9daca; selection-color: #173b2c; }
QLineEdit:focus, QDoubleSpinBox:focus, QComboBox:focus { border: 1px solid #43896c; }
QComboBox QAbstractItemView { background: white; selection-background-color: #dcece3; selection-color: #214f42; border: 1px solid #cddbd3; padding: 4px; }
QSlider::groove:horizontal { height: 5px; background: #e1e9e3; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #72a98d; border-radius: 2px; }
QSlider::handle:horizontal { background: #28664f; width: 15px; margin: -5px 0; border-radius: 7px; }
QSlider::handle:horizontal:hover { background: #174e38; }
QScrollArea { border: none; background: transparent; }
QWidget#moodContent, QWidget#resultContent { background: #ffffff; }
QDoubleSpinBox { padding: 3px 7px; }
QScrollBar:vertical { width: 9px; background: #f5f7f5; margin: 0; }
QScrollBar::handle:vertical { min-height: 32px; border-radius: 4px; background: #c1d1c6; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { height: 9px; background: #f5f7f5; }
QScrollBar::handle:horizontal { min-width: 24px; border-radius: 4px; background: #c1d1c6; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QTableWidget { background: #ffffff; alternate-background-color: #f6f9f7; border: 1px solid #e1e9e3; border-radius: 7px; gridline-color: #edf2ee; selection-background-color: #dceee2; selection-color: #203d2f; outline: 0; }
QTableWidget::item { padding: 8px; border-bottom: 1px solid #edf2ee; }
QHeaderView::section { background: #eaf1ec; color: #395c48; border: none; border-bottom: 1px solid #dbe5dd; padding: 9px 8px; font-weight: 600; }
QStatusBar { background: #ffffff; color: #61736b; border-top: 1px solid #dfe7e2; }
QSplitter::handle { background: transparent; width: 12px; }
QLabel#score { color: #28664f; font-size: 23px; font-weight: 700; }
QLabel#chip { background: #eaf3ed; color: #345f49; border-radius: 5px; padding: 5px 8px; font-size: 12px; }
'''


def label(text, kind=None):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if kind:
        widget.setObjectName(kind)
    return widget


def button(text, callback, kind=None):
    widget = QPushButton(text)
    if kind:
        widget.setObjectName(kind)
    widget.clicked.connect(callback)
    return widget


def panel():
    widget = QFrame()
    widget.setObjectName('panel')
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(17, 17, 17, 17)
    layout.setSpacing(12)
    return widget, layout


def page_layout(page):
    page.setObjectName('page')
    layout = QVBoxLayout(page)
    layout.setContentsMargins(24, 16, 24, 20)
    layout.setSpacing(14)
    return layout


def scroll_area(content):
    scroller = QScrollArea()
    scroller.setWidgetResizable(True)
    scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroller.setWidget(content)
    return scroller


def open_url(url, parent):
    # Dopuszczamy jedynie URL HTTP(S), również gdy baza była edytowana zewnętrznie.
    try:
        validate_record('URL', url, {})
    except ValueError as exc:
        QMessageBox.warning(parent, 'Niepoprawny URL', str(exc))
        return
    if not QDesktopServices.openUrl(QUrl(url)):
        QMessageBox.warning(parent, 'Przeglądarka', 'Nie udało się otworzyć adresu w domyślnej przeglądarce.')


class MoodRow(QWidget):
    changed = Signal()

    def __init__(self, mood, value=0.0):
        super().__init__()
        self.key = mood.key
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 1, 0, 1)
        self._layout.setSpacing(8)
        name = label(mood.label)
        name.setMinimumWidth(112)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setAccessibleName(mood.label)
        self.slider.setSingleStep(1)
        self.slider.setPageStep(10)
        self.spin = QDoubleSpinBox()
        self.spin.setRange(0.0, 1.0)
        self.spin.setDecimals(2)
        self.spin.setSingleStep(0.01)
        self.spin.setLocale(QLocale.c())
        self.spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.spin.setFixedSize(66, 26)
        self.spin.setAccessibleName(mood.label + ' — wartość')
        self.spin.setKeyboardTracking(False)
        self._layout.addWidget(name)
        self._layout.addWidget(self.slider, 1)
        self._layout.addWidget(self.spin)
        self.set_value(value)
        self.slider.valueChanged.connect(self._from_slider)
        self.spin.valueChanged.connect(self._from_spin)

    def _from_slider(self, value):
        with QSignalBlocker(self.spin):
            self.spin.setValue(value / 100)
        self.changed.emit()

    def _from_spin(self, value):
        with QSignalBlocker(self.slider):
            self.slider.setValue(round(value * 100))
        self.changed.emit()

    def set_value(self, value):
        with QSignalBlocker(self.spin), QSignalBlocker(self.slider):
            self.spin.setValue(value)
            self.slider.setValue(round(value * 100))

    def value(self):
        self.spin.interpretText()
        return self.spin.value()


class MoodEditor(QWidget):
    changed = Signal()

    def __init__(self, values=None, sort_by_strength=False):
        super().__init__()
        values = profile(values)
        content = QWidget()
        content.setObjectName('moodContent')
        self.rows_layout = QVBoxLayout(content)
        self.rows_layout.setContentsMargins(0, 0, 9, 0)
        self.rows_layout.setSpacing(2)
        self.rows = {m.key: MoodRow(m, values[m.key]) for m in MOODS}
        for row in self.rows.values():
            row.changed.connect(self.changed)
        self.rows_layout.addStretch()
        self.reorder(sort_by_strength)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll_area(content))

    def reorder(self, by_strength=True):
        values = self.values()
        moods = sorted(MOODS, key=lambda m: (-values[m.key], m.level)) if by_strength else MOODS
        for m in MOODS:
            self.rows_layout.removeWidget(self.rows[m.key])
        for i, m in enumerate(moods):
            self.rows_layout.insertWidget(i, self.rows[m.key])

    def values(self):
        return {key: row.value() for key, row in self.rows.items()}

    def clear(self):
        for row in self.rows.values():
            row.set_value(0.0)
        self.changed.emit()


class RecordDialog(QDialog):
    def __init__(self, parent, database, record=None):
        super().__init__(parent)
        self.database, self.record, self.saved_id = database, record, None
        self.setWindowTitle('Edytuj rekord' if record else 'Nowy rekord')
        self.resize(625, 730)
        self.setMinimumSize(475, 500)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(21, 21, 21, 21)
        layout.setSpacing(12)
        layout.addWidget(label('Edytuj rekord' if record else 'Dodaj rekord', 'heading'))
        info, fields = panel()
        self.name = QLineEdit(record.name if record else '')
        self.name.setPlaceholderText('np. Wieczorna playlista')
        self.url = QLineEdit(record.url if record else '')
        self.url.setPlaceholderText('https://...')
        name_label = label('Nazwa')
        name_label.setBuddy(self.name)
        url_label = label('Adres URL')
        url_label.setBuddy(self.url)
        fields.addWidget(name_label)
        fields.addWidget(self.name)
        fields.addWidget(url_label)
        fields.addWidget(self.url)
        layout.addWidget(info)
        mood_panel, mood_layout = panel()
        top = QHBoxLayout()
        top.addWidget(label('Profil nastroju', 'strong'))
        top.addStretch()
        self.editor = MoodEditor(record.moods if record else None, sort_by_strength=bool(record))
        top.addWidget(button('Sortuj wg siły', lambda: self.editor.reorder(True)))
        mood_layout.addLayout(top)
        mood_layout.addWidget(label('Wartości surowe 0.0–1.0; przy porównaniu średnia wyniesie 0.5.', 'sub'))
        mood_layout.addWidget(self.editor, 1)
        layout.addWidget(mood_panel, 1)
        footer = QHBoxLayout()
        footer.addWidget(button('Wyzeruj nastroje', self.editor.clear))
        footer.addStretch()
        footer.addWidget(button('Anuluj', self.reject))
        save_btn = button('Zapisz rekord', self.save, 'primary')
        save_btn.setDefault(True)
        footer.addWidget(save_btn)
        layout.addLayout(footer)
        self.name.setFocus()

    def save(self):
        try:
            self.saved_id = self.database.save(self.name.text(), self.url.text(), self.editor.values(), self.record.id if self.record else None)
        except (ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, 'Nie zapisano rekordu', str(exc))
            return
        self.accept()


class ResultCard(QFrame):
    def __init__(self, record, score, parent=None):
        super().__init__(parent)
        self.setObjectName('panel')
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(15, 13, 15, 13)
        outer.setSpacing(8)
        top = QHBoxLayout()
        text_layout = QVBoxLayout()
        text_layout.setSpacing(5)
        name = label(record.name, 'strong')
        name.setWordWrap(True)
        name.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        shown_url = record.url if len(record.url) <= 90 else record.url[:87] + "…"
        url = QLabel(f'<a style="color:#287651;text-decoration:underline" href="open">{escape(shown_url)}</a>')
        url.setToolTip(record.url)
        url.setWordWrap(True)
        url.setTextFormat(Qt.TextFormat.RichText)
        url.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse | Qt.TextInteractionFlag.LinksAccessibleByKeyboard)
        url.setOpenExternalLinks(False)
        url.linkActivated.connect(lambda _link: open_url(record.url, self))
        text_layout.addWidget(name)
        text_layout.addWidget(url)
        top.addLayout(text_layout, 1)
        numbers = QVBoxLayout()
        numbers.setSpacing(2)
        score_label = label(f'{score:.4f}', 'score')
        score_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        percent = label(f'{score * 100:.2f}% dopasowania', 'sub')
        percent.setAlignment(Qt.AlignmentFlag.AlignRight)
        numbers.addWidget(score_label)
        numbers.addWidget(percent)
        top.addLayout(numbers)
        outer.addLayout(top)
        moods = dominant_moods(record.moods)
        chips = QHBoxLayout()
        chips.setSpacing(5)
        if moods:
            for mood, value in moods:
                chip = label(f'{mood.label}  {value:.2f}', 'chip')
                chips.addWidget(chip)
        else:
            chips.addWidget(label('Brak przypisanych nastrojów', 'sub'))
        chips.addStretch()
        outer.addLayout(chips)


class SearchPage(QWidget):
    def __init__(self, database):
        super().__init__()
        self.database = database
        self.last_expected = None
        self.page = page_layout(self)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(12)
        self.page.addWidget(self.splitter, 1)
        left, left_layout = panel()
        left.setMinimumWidth(330)
        left_layout.addWidget(label('Wagi preferencji', 'heading'))
        note = label('Ustaw względną ważność nastrojów. 0.0 = bez preferencji.', 'sub')
        note.setWordWrap(True)
        left_layout.addWidget(note)
        self.editor = MoodEditor()
        left_layout.addWidget(self.editor, 1)
        self.editor.changed.connect(self.profile_changed)
        bar = QHBoxLayout()
        self.search_btn = button('OK — wyszukaj', self.search, 'primary')
        self.search_btn.setAccessibleName('Wyszukaj rekordy według nastroju')
        bar.addWidget(self.search_btn, 2)
        bar.addWidget(button('Reset', self.reset), 1)
        left_layout.addLayout(bar)
        self.splitter.addWidget(left)
        right, right_layout = panel()
        right.setMinimumWidth(430)
        heading = QHBoxLayout()
        heading.addWidget(label('Wyniki', 'heading'))
        heading.addStretch()
        self.result_count = label('—', 'sub')
        heading.addWidget(self.result_count)
        right_layout.addLayout(heading)
        self.hint = label('Dopasowanie malejąco • kliknij URL, aby go otworzyć', 'sub')
        self.hint.setWordWrap(True)
        right_layout.addWidget(self.hint)
        self.result_container = QWidget()
        self.result_container.setObjectName('resultContent')
        self.result_layout = QVBoxLayout(self.result_container)
        self.result_layout.setContentsMargins(0, 0, 7, 0)
        self.result_layout.setSpacing(10)
        self.result_scroll = scroll_area(self.result_container)
        right_layout.addWidget(self.result_scroll, 1)
        self.splitter.addWidget(right)
        self.splitter.setSizes([385, 750])
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.show_empty('Ustaw nastrój i kliknij OK, aby wyszukać adresy z bazy.')

    def clear_results(self):
        while self.result_layout.count():
            item = self.result_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def show_empty(self, message):
        self.clear_results()
        self.result_layout.addStretch()
        empty = label(message, 'empty')
        empty.setWordWrap(True)
        empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.result_layout.addWidget(empty)
        self.result_layout.addStretch()

    def profile_changed(self):
        if self.last_expected is not None:
            self.hint.setText('Profil zmieniony — kliknij OK, aby przeliczyć wyniki.')

    def search(self):
        expected = self.editor.values()
        if not any(expected.values()):
            self.last_expected = None
            self.result_count.setText('—')
            self.hint.setText('Dopasowanie malejąco • kliknij URL, aby go otworzyć')
            self.show_empty('Ustaw przynajmniej jedną wagę nastroju powyżej 0.0.')
            return
        self.last_expected = expected
        self.refresh()

    def refresh(self):
        if self.last_expected is None:
            return
        try:
            records = self.database.all_records()
            results = rank_records(self.last_expected, records)
        except (sqlite3.Error, ValueError) as exc:
            self.result_count.setText('—')
            self.show_empty(f'Nie udało się wyszukać rekordów: {exc}')
            return
        self.result_count.setText(f'Rekordy: {len(results)}')
        if self.editor.values() == self.last_expected:
            self.hint.setText('Dopasowanie malejąco • kliknij URL, aby go otworzyć')
        else:
            self.hint.setText('Wyniki ostatniego wyszukiwania — kliknij OK, aby przeliczyć zmieniony profil.')
        skipped = len(records) - len(results)
        if skipped:
            self.hint.setText(f'{self.hint.text()} • Bez ocen: {skipped} (pominięto)')
        self.clear_results()
        if not results:
            if records:
                self.show_empty('Brak ocenionych rekordów. Uzupełnij nastroje w zakładce Baza danych.')
            else:
                self.show_empty('Baza jest pusta. Dodaj pierwszy rekord w zakładce Baza danych.')
            return
        for record, score in results:
            self.result_layout.addWidget(ResultCard(record, score))
        self.result_layout.addStretch()
        self.result_scroll.verticalScrollBar().setValue(0)

    def reset(self):
        self.last_expected = None
        self.editor.clear()
        self.result_count.setText('—')
        self.hint.setText('Dopasowanie malejąco • kliknij URL, aby go otworzyć')
        self.show_empty('Ustaw nastrój i kliknij OK, aby wyszukać adresy z bazy.')


class DatabasePage(QWidget):
    changed = Signal()
    status = Signal(str)

    def __init__(self, database):
        super().__init__()
        self.database = database
        self.records = []
        layout = page_layout(self)
        body, body_layout = panel()
        layout.addWidget(body, 1)
        header = QHBoxLayout()
        header.addWidget(label('Baza danych', 'heading'))
        header.addStretch()
        self.count = label('Rekordy: 0', 'sub')
        header.addWidget(self.count)
        header.addWidget(button('Kopia bazy', self.backup))
        header.addWidget(button('+ Dodaj rekord', self.add_record, 'primary'))
        body_layout.addLayout(header)
        controls = QHBoxLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText('Szukaj nazwy, URL, nastroju lub np. Pokój >= 0.7…')
        self.filter.setToolTip('Filtr liczbowy używa znormalizowanej siły, np. Pokój >= 0.7')
        self.filter.setClearButtonEnabled(True)
        self.filter.setAccessibleName('Wyszukiwanie w bazie')
        controls.addWidget(self.filter, 1)
        controls.addWidget(label('Sortuj:'))
        self.sort_field = QComboBox()
        self.sort_field.addItem('Nazwa', 'name')
        self.sort_field.addItem('Data dodania', 'created_at')
        self.sort_field.addItem('Data edycji', 'updated_at')
        self.sort_field.addItem('Najsilniejszy nastrój', 'top')
        for mood in MOODS:
            self.sort_field.addItem(mood.label, 'mood:' + mood.key)
        self.sort_field.setMinimumWidth(170)
        controls.addWidget(self.sort_field)
        self.sort_order = QComboBox()
        self.sort_order.addItem('Rosnąco', False)
        self.sort_order.addItem('Malejąco', True)
        controls.addWidget(self.sort_order)
        body_layout.addLayout(controls)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(['Nazwa', 'URL (kliknij)', 'Nastrój 1', 'Nastrój 2', 'Nastrój 3'])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(46)
        headers = self.table.horizontalHeader()
        headers.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        headers.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        headers.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col in (2, 3, 4):
            self.table.setColumnWidth(col, 155)
        self.table.setMinimumWidth(0)
        body_layout.addWidget(self.table, 1)
        self.empty_hint = label('', 'empty')
        self.empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_hint.setWordWrap(True)
        body_layout.addWidget(self.empty_hint)
        footer = QHBoxLayout()
        self.edit_btn = button('Edytuj', self.edit_record)
        self.delete_btn = button('Usuń', self.delete_record, 'danger')
        footer.addWidget(self.edit_btn)
        footer.addWidget(self.delete_btn)
        footer.addStretch()
        footer.addWidget(label('TOP 3: znormalizowane siły • pominięto nieprzypisane', 'sub'))
        body_layout.addLayout(footer)
        self.filter.textChanged.connect(self.render)
        self.sort_field.currentIndexChanged.connect(self.sort_changed)
        self.sort_order.currentIndexChanged.connect(self.render)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.cellClicked.connect(self.cell_clicked)
        self.table.cellDoubleClicked.connect(self.double_clicked)
        self.reload()

    def selected_id(self):
        items = self.table.selectedItems()
        if not items:
            return None
        first = self.table.item(items[0].row(), 0)
        return first.data(Qt.ItemDataRole.UserRole) if first else None

    def selected_record(self):
        selected = self.selected_id()
        return next((r for r in self.records if r.id == selected), None)

    def update_buttons(self):
        selected = self.selected_record() is not None
        self.edit_btn.setEnabled(selected)
        self.delete_btn.setEnabled(selected)

    def sort_changed(self):
        # Nazwy domyślnie A–Z; wartości i daty — najwyższe/najnowsze na górze.
        with QSignalBlocker(self.sort_order):
            self.sort_order.setCurrentIndex(0 if self.sort_field.currentData() == 'name' else 1)
        self.render()

    def reload(self, select_id=None):
        try:
            self.records = self.database.all_records()
        except sqlite3.Error as exc:
            QMessageBox.warning(self, 'Błąd odczytu bazy', str(exc))
            return
        self.render(select_id=select_id)

    def render(self, *_args, select_id=None):
        if select_id is None:
            select_id = self.selected_id()
        phrase = self.filter.text().strip().casefold()
        visible = [r for r in self.records if record_matches_filter(r, phrase)]
        key = self.sort_field.currentData()
        if key == 'name':
            sort_key = lambda r: r.name.casefold()
        elif key == 'top':
            sort_key = lambda r: max(r.comparison_moods.values())
        elif key.startswith('mood:'):
            mood_key = key.split(':', 1)[1]
            sort_key = lambda r: r.comparison_moods[mood_key]
        else:
            sort_key = lambda r: getattr(r, key)
        visible.sort(key=lambda r: (r.name.casefold(), r.id))
        visible.sort(key=sort_key, reverse=bool(self.sort_order.currentData()))
        self.table.setUpdatesEnabled(False)
        try:
            with QSignalBlocker(self.table):
                self.table.clearContents()
                self.table.clearSelection()
                self.table.setRowCount(len(visible))
                for row, record in enumerate(visible):
                    name_item = QTableWidgetItem(record.name)
                    name_item.setData(Qt.ItemDataRole.UserRole, record.id)
                    name_item.setToolTip(record.name)
                    self.table.setItem(row, 0, name_item)
                    url_item = QTableWidgetItem(record.url)
                    url_item.setForeground(QColor('#287651'))
                    font = url_item.font()
                    font.setUnderline(True)
                    url_item.setFont(font)
                    url_item.setToolTip(f'Otwórz: {record.url}')
                    self.table.setItem(row, 1, url_item)
                    top = dominant_moods(record.moods)
                    for i in range(3):
                        text = f'{top[i][0].label}  {top[i][1]:.2f}' if i < len(top) else '—'
                        mood_item = QTableWidgetItem(text)
                        mood_item.setToolTip(text)
                        self.table.setItem(row, i + 2, mood_item)
                    if record.id == select_id:
                        self.table.selectRow(row)
        finally:
            self.table.setUpdatesEnabled(True)
        self.count.setText(f'Rekordy: {len(visible)} / {len(self.records)}')
        self.empty_hint.setText('Brak pasujących rekordów.' if self.records else 'Baza jest pusta. Kliknij + Dodaj rekord, aby rozpocząć.')
        self.empty_hint.setVisible(not visible)
        self.update_buttons()

    def cell_clicked(self, row, column):
        if column == 1:
            item = self.table.item(row, column)
            if item:
                open_url(item.text(), self)

    def double_clicked(self, _row, column):
        if column != 1:
            self.edit_record()

    def add_record(self):
        dialog = RecordDialog(self, self.database)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.reload(dialog.saved_id)
            self.changed.emit()
            self.status.emit('Dodano rekord — zapisano w SQLite.')

    def edit_record(self):
        record = self.selected_record()
        if record is None:
            return
        dialog = RecordDialog(self, self.database, record)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.reload(dialog.saved_id)
            self.changed.emit()
            self.status.emit('Zaktualizowano rekord — zapisano w SQLite.')

    def delete_record(self):
        record = self.selected_record()
        if record is None:
            return
        confirmation = QMessageBox.question(self, 'Usuń rekord', f'Czy na pewno usunąć rekord „{record.name}”?',
                                             QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                             QMessageBox.StandardButton.No)
        if confirmation != QMessageBox.StandardButton.Yes:
            return
        try:
            self.database.delete(record.id)
        except (ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, 'Nie usunięto rekordu', str(exc))
            return
        self.reload()
        self.changed.emit()
        self.status.emit('Usunięto rekord — zapisano w SQLite.')

    def backup(self):
        filename, _ = QFileDialog.getSaveFileName(self, 'Zapisz kopię bazy SQLite', str(self.database.path.with_name('database-backup.db')),
                                                  'Bazy SQLite (*.db *.sqlite *.sqlite3);;Wszystkie pliki (*)')
        if not filename:
            return
        try:
            self.database.backup(filename)
        except (OSError, sqlite3.Error, ValueError) as exc:
            QMessageBox.warning(self, 'Nie zapisano kopii', str(exc))
            return
        self.status.emit(f'Zapisano kopię bazy: {filename}')
        QMessageBox.information(self, 'Kopia bazy', f'Zapisano kopię bazy w pliku:\n{filename}')


class MainWindow(QMainWindow):
    def __init__(self, database):
        super().__init__()
        self.database = database
        self.setWindowTitle(APP_NAME)
        self.resize(1220, 790)
        self.setMinimumSize(900, 600)
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        top = QFrame()
        top.setObjectName('topbar')
        top_layout = QHBoxLayout(top)
        top_layout.setContentsMargins(27, 16, 27, 16)
        top_layout.addWidget(label(APP_NAME, 'brand'))
        top_layout.addStretch()
        self.fileinfo = label(f'SQLite  •  {database.path.name}', 'fileinfo')
        self.fileinfo.setToolTip(str(database.path))
        top_layout.addWidget(self.fileinfo)
        layout.addWidget(top)
        tabs = QTabWidget()
        self.search_page = SearchPage(database)
        self.db_page = DatabasePage(database)
        tabs.addTab(self.search_page, 'Wyszukiwarka')
        tabs.addTab(self.db_page, 'Baza danych')
        self.tabs = tabs
        layout.addWidget(tabs, 1)
        self.statusBar().showMessage(f'Baza: {database.path}')
        self.db_page.changed.connect(self.search_page.refresh)
        self.db_page.status.connect(lambda message: self.statusBar().showMessage(message, 6000))

    def closeEvent(self, event):
        self.database.close()
        super().closeEvent(event)


def create_application():
    QLocale.setDefault(QLocale.c())
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setStyle('Fusion')
    app.setFont(QFont('Segoe UI', 10))
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor('#f2f5f3'))
    palette.setColor(QPalette.ColorRole.WindowText, QColor('#23332f'))
    palette.setColor(QPalette.ColorRole.Base, QColor('#ffffff'))
    palette.setColor(QPalette.ColorRole.Text, QColor('#23332f'))
    palette.setColor(QPalette.ColorRole.Button, QColor('#ffffff'))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor('#23332f'))
    palette.setColor(QPalette.ColorRole.Highlight, QColor('#dceee2'))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor('#203d2f'))
    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET)
    return app


def main():
    parser = argparse.ArgumentParser(description='MoodFinder — lokalna wyszukiwarka nastrojów')
    parser.add_argument('--db', type=Path, default=BASE_DIR / 'database.db', help='ścieżka do pliku SQLite')
    args = parser.parse_args()
    app = create_application()
    try:
        database = Database(args.db)
    except (OSError, sqlite3.Error) as exc:
        QMessageBox.critical(None, 'Nie można otworzyć bazy danych', f'{args.db}\n\n{exc}')
        return 1
    window = MainWindow(database)
    window.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
