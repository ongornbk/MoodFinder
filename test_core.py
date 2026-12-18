import math
from pathlib import Path
import sqlite3
import tempfile
import unittest

from core import Database, MOODS, dominant_moods, normalized_score, profile, rank_records


class MatchingTests(unittest.TestCase):
    def test_formula(self):
        expected = {'peace': .9, 'joy': .6, 'love': .3}
        actual = {'peace': .8, 'joy': .4, 'love': .7}
        self.assertAlmostEqual(normalized_score(expected, actual), 1.47 / 1.8)

    def test_perfect_and_opposite(self):
        self.assertEqual(normalized_score({'peace': 1}, {'peace': 1}), 1.0)
        self.assertEqual(normalized_score({'peace': 1}, {}), 0.0)

    def test_zero_ignored(self):
        self.assertEqual(normalized_score({'peace': 1, 'anger': 0}, {'peace': 1, 'anger': 1}), 1.0)

    def test_all_zero_rejected(self):
        with self.assertRaises(ValueError):
            normalized_score({}, {})
        with self.assertRaises(ValueError):
            rank_records({}, [])

    def test_validation(self):
        for bad in (-0.01, 1.01, math.nan, math.inf, 'wrong'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                profile({'peace': bad})
        self.assertEqual(len(profile()), 17)

    def test_top3(self):
        top = dominant_moods({'peace': 0.95, 'joy': 0.8, 'love': 0.8, 'anger': 0.1})
        self.assertEqual([m.key for m,v in top], ['peace','love','joy'])
        self.assertEqual(dominant_moods({}), [])


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / 'database.db'
        self.db = Database(self.path)

    def tearDown(self):
        self.db.close()
        self.directory.cleanup()

    def test_schema_initialization(self):
        self.assertTrue(self.path.is_file())
        self.assertEqual(self.db.all_records(), [])
        self.assertEqual(self.db.conn.execute('SELECT count(*) FROM moods').fetchone()[0], len(MOODS))

    def test_add_update_reload_delete(self):
        rid = self.db.save('Spokój', 'https://example.com/peace', {'peace':.9,'love':.3})
        record = self.db.all_records()[0]
        self.assertEqual(record.id, rid)
        self.assertEqual(len(record.moods), 17)
        self.assertEqual(record.moods['peace'], .9)
        self.db.save('Nowa nazwa', 'https://example.com/new', {'joy':.7}, rid)
        self.db.close()
        self.db = Database(self.path)
        record = self.db.all_records()[0]
        self.assertEqual(record.name, 'Nowa nazwa')
        self.assertEqual(record.url, 'https://example.com/new')
        self.assertEqual(record.moods['peace'], 0.0)
        self.assertEqual(record.moods['joy'], .7)
        self.db.delete(rid)
        self.assertEqual(self.db.all_records(), [])
        self.assertEqual(self.db.conn.execute('SELECT count(*) FROM record_moods').fetchone()[0], 0)

    def test_sql_constraint(self):
        rid = self.db.save('Test', 'https://example.com', {})
        with self.assertRaises(sqlite3.IntegrityError), self.db.conn:
            self.db.conn.execute('UPDATE record_moods SET value=1.5 WHERE record_id=?', (rid,))
        self.assertEqual(self.db.all_records()[0].moods['peace'], 0.0)

    def test_invalid_record_not_saved(self):
        for name, url in [('', 'https://example.com'), ('Test', 'javascript:alert(1)'), ('Test','https://')]:
            with self.assertRaises(ValueError):
                self.db.save(name, url, {})
        self.assertEqual(self.db.all_records(), [])

    def test_ranking(self):
        self.db.save('Słabszy','https://example.com/low', {'peace':.3})
        self.db.save('Lepszy','https://example.com/high', {'peace':.9})
        result = rank_records({'peace':1}, self.db.all_records())
        self.assertEqual([r.name for r,s in result], ['Lepszy','Słabszy'])
        self.assertAlmostEqual(result[0][1], .9)

    def test_backup(self):
        self.db.save('Test', 'https://example.com', {'joy':.8})
        dest = self.path.with_name('backup.db')
        self.db.backup(dest)
        copied = Database(dest)
        try:
            self.assertEqual(copied.all_records(), self.db.all_records())
        finally:
            copied.close()
        with self.assertRaises(ValueError):
            self.db.backup(self.path)


if __name__ == '__main__':
    unittest.main()
