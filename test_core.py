import math
import random
from pathlib import Path
import sqlite3
import tempfile
import unittest

from core import Database, MOODS, dominant_moods, normalize_record_profile, normalized_score, profile, rank_records, record_matches_filter


class MatchingTests(unittest.TestCase):
    def test_normalization_bounds_target_and_idempotence(self):
        rng = random.Random(42)
        candidates = [{}, {'peace': 1.0}, {m.key: 1.0 for m in MOODS},
                      {m.key: .5 for m in MOODS}]
        candidates += [{m.key: rng.random() for m in MOODS} for _ in range(100)]
        for original in candidates:
            with self.subTest(original=original):
                snapshot = original.copy()
                result = normalize_record_profile(original)
                self.assertEqual(original, snapshot)
                self.assertAlmostEqual(math.fsum(result.values()), 0.5 * len(MOODS), places=11)
                self.assertTrue(all(0.0 <= v <= 1.0 for v in result.values()))
                self.assertEqual(result, normalize_record_profile(result))
                raw = profile(original)
                self.assertEqual(sorted(raw, key=raw.get), sorted(result, key=result.get))

    def test_normalize_sparse_full_and_balanced_profiles(self):
        self.assertEqual(normalize_record_profile({}), {m.key: .5 for m in MOODS})
        self.assertEqual(normalize_record_profile({m.key: 1 for m in MOODS}), {m.key: .5 for m in MOODS})
        p = normalize_record_profile({'peace': 1.0})
        self.assertEqual(p['peace'], 1.0)
        self.assertAlmostEqual(p['joy'], 7.5 / 16)
        already = profile({'peace': 1.0, **{m.key: .46875 for m in MOODS if m.key != 'peace'}})
        self.assertEqual(normalize_record_profile(already), already)

    def test_formula(self):
        expected = {'peace': .9, 'joy': .6, 'love': .3}
        actual = {'peace': .8, 'joy': .4, 'love': .7}
        self.assertAlmostEqual(normalized_score(expected, actual), 1.17 / 1.8)

    def test_single_preference_score_is_actual_strength(self):
        for strength in (.2, .5, .8):
            for step in range(1, 101):
                self.assertEqual(normalized_score({'peace': step / 100},
                                                  {'peace': strength, 'joy': 1}), strength)

    def test_proportional_weights_give_identical_scores(self):
        actual = {'peace': .8, 'joy': .4, 'love': .7}
        baseline = normalized_score({'peace': .02, 'joy': .01}, actual)
        for step in range(1, 51):
            expected = {'peace': 2 * step / 100, 'joy': step / 100}
            self.assertEqual(normalized_score(expected, actual), baseline)
        self.assertNotEqual(normalized_score({'peace': .1, 'joy': .2}, actual), baseline)

    def test_monotonicity_and_nonzero_extreme_weight(self):
        expected = {'peace': .1, 'joy': .2}
        x = {'peace': .1, 'joy': .5}
        y = {'peace': .2, 'joy': .5}
        self.assertLess(normalized_score(expected, x), normalized_score(expected, y))
        self.assertEqual(normalized_score({'peace': 5e-324}, {'peace': .7}), .7)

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
        raw = {'peace': .95, 'joy': .8, 'love': .8, 'anger': .1}
        self.assertAlmostEqual(top[0][1], normalize_record_profile(raw)['peace'])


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
        self.assertAlmostEqual(result[0][1], normalize_record_profile({'peace': .9})['peace'])

    def test_rank_single_mood_regression_all_slider_levels(self):
        for name, strength in [('Niski', .1), ('Średni', .5), ('Wysoki', .9)]:
            self.db.save(name, 'https://example.com', {'peace': strength})
        records = self.db.all_records()
        baseline = rank_records({'peace': .1}, records)
        self.assertEqual([r.name for r, _ in baseline], ['Wysoki', 'Średni', 'Niski'])
        for step in range(1, 101):
            self.assertEqual(rank_records({'peace': step / 100}, records), baseline)
        for r, score in baseline:
            self.assertEqual(score, r.comparison_moods['peace'])

    def test_rank_multi_mood_proportional_and_changed_proportions(self):
        self.db.save('Pokojowy', 'https://example.com/peace', {'peace': .9})
        self.db.save('Radosny', 'https://example.com/joy', {'joy': .9})
        records = self.db.all_records()
        first = rank_records({'peace': .2, 'joy': .1}, records)
        second = rank_records({'peace': .8, 'joy': .4}, records)
        self.assertEqual(first, second)
        self.assertEqual(first[0][0].name, 'Pokojowy')
        changed = rank_records({'peace': .4, 'joy': .8}, records)
        self.assertEqual(changed[0][0].name, 'Radosny')

    def test_uniform_preferences_exact_tie_sorted_by_name_then_id(self):
        self.db.save('B', 'https://example.com/b', {'peace': .8})
        first = self.db.save('A', 'https://example.com/a1', {'joy': .6})
        second = self.db.save('a', 'https://example.com/a2', {m.key: .50000000000001 for m in MOODS})
        records = self.db.all_records()
        for weight in (.01, .5, .9, 1):
            result = rank_records({m.key: weight for m in MOODS}, records)
            self.assertEqual([r.id for r, _ in result][:2], [first, second])
            self.assertEqual([score for _, score in result], [.5, .5, .5])

    def test_unannotated_records_excluded_without_sql_mutation(self):
        empty_id = self.db.save('Bez ocen', 'https://example.com/empty', {})
        records = self.db.all_records()
        self.assertEqual(rank_records({'peace': .5}, records), [])
        self.db.save('Oceniony', 'https://example.com/rated', {'joy': .1})
        results = rank_records({'peace': .5}, self.db.all_records())
        self.assertEqual([r.name for r, _ in results], ['Oceniony'])
        self.assertEqual(len(self.db.all_records()), 2)
        self.assertEqual(self.db.all_records()[0], records[0])
        self.db.save('Bez ocen', 'https://example.com/empty', {'peace': .9}, empty_id)
        self.assertEqual(len(rank_records({'peace': .5}, self.db.all_records())), 2)

    def test_normalization_changes_ranking_and_numeric_filter_without_mutating_sql(self):
        high_raw = {m.key: .8 for m in MOODS}
        self.db.save('Wysokie surowe', 'https://example.com/high', high_raw)
        self.db.save('Spokój', 'https://example.com/low', {'peace': .6})
        records = self.db.all_records()
        ranked = rank_records({'peace': 1}, records)
        self.assertEqual(ranked[0][0].name, 'Spokój')
        self.assertAlmostEqual(ranked[0][1], normalize_record_profile({'peace': .6})['peace'])
        self.assertEqual([r.name for r in records if record_matches_filter(r, 'Pokój >= 0.7')], ['Spokój'])
        self.assertEqual([r.name for r in records if record_matches_filter(r, 'peace = 0.5')], ['Wysokie surowe'])
        self.assertEqual([r.name for r in records if record_matches_filter(r, 'Miłość')], ['Wysokie surowe'])
        self.assertEqual(self.db.all_records()[0].moods, high_raw)
        self.assertEqual(self.db.all_records()[1].moods['peace'], .6)
        self.assertEqual(self.db.all_records()[1].moods['joy'], 0.0)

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
