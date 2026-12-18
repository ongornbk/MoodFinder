"""Model danych, SQLite i algorytm dopasowania — bez zależności GUI."""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from fractions import Fraction
from math import fsum, isclose, isfinite
import operator
import re
from pathlib import Path
import sqlite3
from typing import Mapping
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Mood:
    key: str
    label: str
    level: int


# Umowna taksonomia inspirowana mapą Hawkinsa; poziomy nie są wagami algorytmu.
MOODS = (
    Mood('shame', 'Wstyd', 20), Mood('guilt', 'Poczucie winy', 30),
    Mood('apathy', 'Apatia', 50), Mood('grief', 'Żal', 75),
    Mood('fear', 'Strach', 100), Mood('desire', 'Pożądanie', 125),
    Mood('anger', 'Gniew', 150), Mood('pride', 'Duma', 175),
    Mood('courage', 'Odwaga', 200), Mood('neutrality', 'Neutralność', 250),
    Mood('willingness', 'Gotowość', 310), Mood('acceptance', 'Akceptacja', 350),
    Mood('reason', 'Rozum', 400), Mood('love', 'Miłość', 500),
    Mood('joy', 'Radość', 540), Mood('peace', 'Pokój', 600),
    Mood('enlightenment', 'Oświecenie', 700),
)
MOOD_BY_KEY = {m.key: m for m in MOODS}


def profile(values: Mapping[str, float] | None = None) -> dict[str, float]:
    """Uzupełnij brakujące atrybuty zerem, odrzuć niepoprawne wartości."""
    values = {} if values is None else values
    unexpected = set(values) - set(MOOD_BY_KEY)
    if unexpected:
        raise ValueError(f'Nieznane nastroje: {", ".join(sorted(unexpected))}')
    result = {}
    for m in MOODS:
        try:
            v = float(values.get(m.key, 0.0))
        except (ValueError, TypeError, OverflowError) as e:
            raise ValueError(f'{m.label}: oczekiwano liczby od 0.0 do 1.0.') from e
        if not isfinite(v) or not 0.0 <= v <= 1.0:
            raise ValueError(f'{m.label}: wartość musi należeć do [0.0, 1.0].')
        result[m.key] = v
    return result


def normalize_record_profile(values: Mapping[str, float]) -> dict[str, float]:
    """Ustal średnią 0.5 przy zachowaniu zakresu [0,1] i kolejności nastrojów.

    Nadmiar skalujemy względem zera, niedobór względem jedynki.
    Operacja nie zmienia surowego profilu ani danych zapisanych w SQLite.
    """
    p = profile(values)
    count = len(p)
    target = 0.5 * count
    total = fsum(p.values())
    if isclose(total, target, rel_tol=0.0, abs_tol=1e-12):
        return p
    if total > target:
        scale = target / total
        return {key: value * scale for key, value in p.items()}
    scale = (count - target) / (count - total)
    return {key: 1.0 - (1.0 - value) * scale for key, value in p.items()}


def _preference_weights(expected: Mapping[str, float]) -> dict[str, float]:
    """Zamień dodatnie priorytety na udziały o sumie 1.

    Proporcje liczb dziesiętnych z GUI liczymy dokładnie przed konwersją
    do float, więc np. 0.1:0.2 i 0.3:0.6 dają identyczne wagi.
    """
    positive = {k: Fraction(str(v)) for k, v in profile(expected).items() if v > 0.0}
    if not positive:
        raise ValueError('Ustaw przynajmniej jedną wagę nastroju powyżej 0.0.')
    denominator = sum(positive.values())
    return {k: float(v / denominator) for k, v in positive.items()}


def _weighted_score(weights: Mapping[str, float], actual: Mapping[str, float]) -> float:
    result = fsum(w * actual[k] for k, w in weights.items())
    return min(1.0, max(0.0, result))  # tylko ochrona przed błędem precyzji float


def normalized_score(expected: Mapping[str, float], actual: Mapping[str, float]) -> float:
    """D = sum(O[i]*R[i])/sum(O[i]); R to profil porównawczy.

    Waga O[i]=0 pomija cechę. Zmiana skali przy stałych proporcjach
    nie zmienia dopasowania; normalizacja rekordu odbywa się w rank_records.
    """
    return _weighted_score(_preference_weights(expected), profile(actual))


def dominant_moods(values: Mapping[str, float], limit: int = 3) -> list[tuple[Mood, float]]:
    raw = profile(values)
    p = normalize_record_profile(raw)
    # Wartość zerowa w zapisie nie oznacza przypisanego nastroju, nawet jeśli
    # po normalizacji otrzymuje dodatnią wartość bazową.
    return sorted(((m, p[m.key]) for m in MOODS if raw[m.key] > 0.0),
                  key=lambda item: (-item[1], item[0].level))[:limit]


def validate_record(name: str, url: str, values: Mapping[str, float]):
    name, url = name.strip(), url.strip()
    if not name:
        raise ValueError('Podaj nazwę rekordu.')
    if not url:
        raise ValueError('Podaj adres URL.')
    try:
        parsed = urlsplit(url)
        if parsed.scheme.lower() not in ('http', 'https') or not parsed.hostname or any(c.isspace() or ord(c) < 32 for c in url):
            raise ValueError
        _ = parsed.port
    except ValueError:
        raise ValueError('Podaj poprawny URL rozpoczynający się od http:// lub https://.') from None
    return name, url, profile(values)


@dataclass(frozen=True)
class Record:
    id: int
    name: str
    url: str
    moods: dict[str, float]
    created_at: str
    updated_at: str

    @property
    def comparison_moods(self) -> dict[str, float]:
        return normalize_record_profile(self.moods)


_FILTER_OPERATORS = {">=": operator.ge, "<=": operator.le, ">": operator.gt,
                     "<": operator.lt, "=": operator.eq, "==": operator.eq}


def record_matches_filter(record: Record, phrase: str) -> bool:
    """Filtr tekstowy i opcjonalne porównanie znormalizowanej siły, np. Pokój >= 0.7."""
    phrase = phrase.strip().casefold()
    if not phrase:
        return True
    condition = re.fullmatch(r"(.+?)\s*(>=|<=|==|=|>|<)\s*(\d+(?:[.,]\d+)?)", phrase)
    if condition:
        mood_name, op, threshold = condition.groups()
        mood = next((m for m in MOODS if mood_name.strip() in (m.label.casefold(), m.key)), None)
        if mood is not None:
            value = float(threshold.replace(',', '.'))
            if not 0.0 <= value <= 1.0:
                return False
            actual = record.comparison_moods[mood.key]
            if op in ('=', '=='):
                return isclose(actual, value, rel_tol=0.0, abs_tol=1e-12)
            if op in ('>=', '<=') and isclose(actual, value, rel_tol=0.0, abs_tol=1e-12):
                return True
            return _FILTER_OPERATORS[op](actual, value)
    # Wyszukiwanie po samej nazwie nastroju nadal wymaga, by był przypisany
    # w surowym profilu. Normalizacja nie powinna nagle dopasowywać wszystkich rekordów.
    return (phrase in record.name.casefold() or phrase in record.url.casefold()
            or any(record.moods[m.key] > 0.0 and phrase in m.label.casefold() for m in MOODS))


class Database:
    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, timeout=5.0)
        self.conn.row_factory = sqlite3.Row
        try:
            self.conn.execute('PRAGMA foreign_keys = ON')
            self._init_schema()
        except Exception:
            self.conn.close()
            raise

    def _init_schema(self):
        with self.conn:
            self.conn.executescript('''
                BEGIN;
                CREATE TABLE IF NOT EXISTS records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL CHECK(length(trim(name)) > 0),
                    url TEXT NOT NULL CHECK(length(trim(url)) > 0),
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE TABLE IF NOT EXISTS moods (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    level INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS record_moods (
                    record_id INTEGER NOT NULL REFERENCES records(id) ON DELETE CASCADE,
                    mood_id TEXT NOT NULL REFERENCES moods(id),
                    value REAL NOT NULL CHECK(typeof(value) IN ('integer','real') AND value BETWEEN 0.0 AND 1.0),
                    PRIMARY KEY(record_id, mood_id)
                );
                CREATE INDEX IF NOT EXISTS idx_record_name ON records(name);
                COMMIT;
            ''')
            self.conn.executemany('INSERT INTO moods(id,name,level) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name, level=excluded.level',
                                  ((m.key, m.label, m.level) for m in MOODS))

    def all_records(self) -> list[Record]:
        rows = self.conn.execute('''SELECT r.id, r.name, r.url, r.created_at, r.updated_at, rm.mood_id, rm.value
                FROM records r LEFT JOIN record_moods rm ON rm.record_id=r.id ORDER BY r.id''')
        records = {}
        for row in rows:
            rid = row['id']
            if rid not in records:
                records[rid] = Record(rid, row['name'], row['url'], profile(), row['created_at'], row['updated_at'])
            if row['mood_id'] in MOOD_BY_KEY:
                records[rid].moods[row['mood_id']] = float(row['value'])
        return list(records.values())

    def save(self, name: str, url: str, values: Mapping[str, float], record_id: int | None = None) -> int:
        name, url, p = validate_record(name, url, values)
        with self.conn:
            if record_id is None:
                cur = self.conn.execute('INSERT INTO records(name,url) VALUES(?,?)', (name,url))
                record_id = cur.lastrowid
            else:
                cur = self.conn.execute("UPDATE records SET name=?,url=?,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?", (name,url,record_id))
                if cur.rowcount != 1:
                    raise ValueError('Rekord już nie istnieje.')
            self.conn.executemany('''INSERT INTO record_moods(record_id,mood_id,value) VALUES(?,?,?)
                   ON CONFLICT(record_id,mood_id) DO UPDATE SET value=excluded.value''',
                                  ((record_id, k, v) for k,v in p.items()))
        return record_id

    def delete(self, record_id: int):
        with self.conn:
            if self.conn.execute('DELETE FROM records WHERE id=?', (record_id,)).rowcount != 1:
                raise ValueError('Rekord już nie istnieje.')

    def backup(self, destination: str | Path):
        destination = Path(destination).expanduser().resolve()
        if destination == self.path or (destination.exists() and destination.samefile(self.path)):
            raise ValueError('Wybierz inny plik niż aktywna baza danych.')
        with closing(sqlite3.connect(destination)) as output:
            self.conn.backup(output)

    def close(self):
        self.conn.close()


def rank_records(expected: Mapping[str, float], records: list[Record]) -> list[tuple[Record, float]]:
    weights = _preference_weights(expected)
    # Przy jednakowej wadze wszystkich 17 cech wynik jest dokładnie 0.5
    # (suma znormalizowanych sił = 8.5). Unikamy pozornych różnic
    # wynikających z błędu zaokrąglenia normalizacji.
    uniform = len(weights) == len(MOODS) and len(set(weights.values())) == 1
    ranked = [(r, 0.5 if uniform else _weighted_score(weights, r.comparison_moods))
              for r in records if any(r.moods.values())]
    return sorted(ranked, key=lambda pair: (-pair[1], pair[0].name.casefold(), pair[0].id))
