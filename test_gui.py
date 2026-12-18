"""Testy okien bez otwierania przeglądarki; uruchom na platformie offscreen."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox
from PySide6.QtCore import QTimer
from core import Database
from main import MainWindow, RecordDialog, ResultCard, create_application


class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or create_application()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / 'database.db')
        self.window = MainWindow(self.db)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()
        self.tmp.cleanup()

    def test_create_edit_sort_filter_search_open_and_delete(self):
        page = self.window.db_page
        self.window.tabs.setCurrentWidget(page)
        first = RecordDialog(self.window, self.db)
        first.name.setText('Wieczór')
        first.url.setText('https://example.com/evening')
        first.editor.rows['peace'].spin.setValue(.95)
        first.editor.rows['joy'].slider.setValue(60)
        first.editor.rows['acceptance'].slider.setValue(75)
        first.save()
        self.assertEqual(first.result(), QDialog.DialogCode.Accepted)
        rid = first.saved_id
        second = RecordDialog(self.window, self.db)
        second.name.setText('Energia')
        second.url.setText('https://example.com/energy')
        second.editor.rows['joy'].slider.setValue(95)
        second.editor.rows['peace'].slider.setValue(20)
        second.save()
        page.reload(rid)
        self.assertEqual(page.table.rowCount(), 2)
        self.assertEqual(page.table.item(0,0).text(), 'Energia')
        page.sort_field.setCurrentIndex(page.sort_field.findData('mood:peace'))
        self.assertEqual(page.table.item(0,0).text(), 'Wieczór')
        self.assertIn('Pokój', page.table.item(0,2).text())
        self.assertIn('Akceptacja', page.table.item(0,3).text())
        self.assertIn('Radość', page.table.item(0,4).text())
        page.filter.setText('ener')
        self.assertEqual(page.table.rowCount(), 1)
        page.filter.clear()
        page.table.selectRow(0)
        edited = RecordDialog(self.window, self.db, page.selected_record())
        self.assertEqual(edited.editor.rows_layout.itemAt(0).widget().key, 'peace')
        edited.name.setText('Wieczór poprawiony')
        edited.save()
        page.reload(rid)
        self.assertEqual(page.selected_record().name, 'Wieczór poprawiony')
        with patch('main.open_url') as opened:
            page.cell_clicked(0, 1)
            self.assertEqual(opened.call_args.args[0], 'https://example.com/evening')
        search = self.window.search_page
        self.window.tabs.setCurrentWidget(search)
        search.editor.rows['peace'].slider.setValue(95)
        search.editor.rows['joy'].spin.setValue(.6)
        search.search_btn.click()
        self.app.processEvents()
        cards = search.result_container.findChildren(ResultCard)
        self.assertEqual(len(cards), 2)
        self.assertIn('Wieczór poprawiony', cards[0].findChildren(QLabel)[0].text())
        url_label = next(w for w in cards[0].findChildren(QLabel) if 'href=' in w.text())
        with patch('main.open_url') as opened:
            url_label.linkActivated.emit('open')
            self.assertEqual(opened.call_args.args[0], 'https://example.com/evening')
        search.reset()
        self.assertEqual(search.editor.rows['peace'].value(), 0.0)
        self.assertEqual(search.result_container.findChildren(ResultCard), [])
        page.table.selectRow(0)
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
            page.delete_record()
        self.assertEqual(page.table.rowCount(), 1)
        self.assertEqual(len(self.db.all_records()), 1)

    def test_normalized_sort_filter_and_top3(self):
        from core import MOODS, normalize_record_profile
        self.db.save('Wysokie surowe', 'https://example.com/high', {m.key: .8 for m in MOODS})
        self.db.save('Spokój', 'https://example.com/low', {'peace': .6})
        page = self.window.db_page
        page.reload()
        page.sort_field.setCurrentIndex(page.sort_field.findData('mood:peace'))
        self.assertEqual(page.table.item(0, 0).text(), 'Spokój')
        strength = normalize_record_profile({'peace': .6})['peace']
        self.assertEqual(page.table.item(0, 2).text(), f'Pokój  {strength:.2f}')
        page.filter.setText('Pokój >= 0.7')
        self.assertEqual(page.table.rowCount(), 1)
        self.assertEqual(page.table.item(0, 0).text(), 'Spokój')
        page.filter.setText('Miłość')
        self.assertEqual(page.table.rowCount(), 1)
        self.assertEqual(page.table.item(0, 0).text(), 'Wysokie surowe')

    def test_search_zero_and_empty_db(self):
        search = self.window.search_page
        search.search()
        self.assertIsNone(search.last_expected)
        search.editor.rows['joy'].spin.setValue(.5)
        search.search()
        self.assertEqual(search.result_count.text(), 'Rekordy: 0')

    def test_search_proportional_preferences_keep_cards_and_scores(self):
        self.db.save('Silny pokój', 'https://example.com/high', {'peace': .9})
        self.db.save('Słaby pokój', 'https://example.com/low', {'peace': .2})
        self.db.save('Bez ocen', 'https://example.com/empty', {})
        search = self.window.search_page

        def find_cards(weight):
            search.editor.rows['peace'].spin.setValue(weight)
            search.search_btn.click()
            return [[w.text() for w in card.findChildren(QLabel)]
                    for card in search.result_container.findChildren(ResultCard)]

        low = find_cards(.1)
        high = find_cards(.9)
        self.assertEqual(low, high)
        self.assertEqual(len(high), 2)
        self.assertIn('Silny pokój', high[0])
        self.assertIn('Bez ocen: 1', search.hint.text())
        self.assertEqual(search.result_count.text(), 'Rekordy: 2')
        self.assertEqual(len(self.db.all_records()), 3)

    def test_search_only_unannotated_records_has_correct_empty_message(self):
        self.db.save('Bez ocen', 'https://example.com/empty', {})
        search = self.window.search_page
        search.editor.rows['joy'].spin.setValue(.5)
        search.search_btn.click()
        self.assertEqual(search.result_count.text(), 'Rekordy: 0')
        self.assertEqual(search.result_container.findChildren(ResultCard), [])
        self.assertTrue(any('Brak ocenionych rekordów' in w.text()
                            for w in search.result_container.findChildren(QLabel)))


if __name__ == '__main__':
    unittest.main()
