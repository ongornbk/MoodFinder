"""Reprodukowalny eksperyment syntetyczny do raportu MoodFinder.
Python 3.10+; wyłącznie standardowa biblioteka. Nie czyta prawdziwej bazy.
Formuły odtwarzają stan core.py z commit bfb57e221c6e445ae284f749b2de73a4d2193b2c.
Uruchom: python experiment_mood_ranking.py
"""
from __future__ import annotations

from math import fsum, isclose, sqrt
from random import Random
from statistics import mean
import json

N = 17
RECORDS = 600
SEED = 20261219
TOP_K = 10
MULTI_QUERIES = 100


def normalize(r):
    n = len(r)
    t = n * 0.5
    s = fsum(r)
    if isclose(s, t, rel_tol=0.0, abs_tol=1e-12):
        return tuple(r)
    if s > t:
        return tuple(x * (t / s) for x in r)
    a = (n - t) / (n - s)
    return tuple(1 - (1 - x) * a for x in r)


def old_score(q, z):
    return min(1.0, max(0.0, fsum((1 - abs(x-y))*x for x,y in zip(q,z)) / fsum(q)))


def weighted_score(q, z):
    return fsum(x*y for x,y in zip(q,z)) / fsum(q)


def cosine_score(q, z):
    norm_q = sqrt(fsum(x*x for x in q))
    norm_z = sqrt(fsum(y*y for y in z))
    return fsum(x*y for x,y in zip(q,z))/(norm_q*norm_z)


def generate_profiles(rng):
    raw = []
    for i in range(RECORDS):
        group = i % 3
        if group == 0:
            r = [rng.random() for _ in range(N)]
        elif group == 1:
            r = [0.0] * N
            for j in rng.sample(range(N), rng.randint(1,4)):
                r[j] = rng.uniform(.05, 1.0)
        else:
            r = [.3 * rng.random() for _ in range(N)]
        raw.append(tuple(r))
    return raw


def queries(rng):
    single = [tuple(float(i == j) for i in range(N)) for j in range(N)]
    multi = []
    for _ in range(MULTI_QUERIES):
        p = [0.0]*N
        for j in rng.sample(range(N), rng.randint(2,5)):
            p[j] = rng.uniform(.1,1.0)
        maximum = max(p)
        multi.append(tuple(x/maximum for x in p))
    return {'jeden_atrybut': single, 'wiele_atrybutow': multi}


def ranking(scores):
    return sorted(range(len(scores)), key=lambda i: (-scores[i], i))


def spearman_order(a,b):
    """Korelacja rang po deterministycznym rozstrzygnięciu remisów identyfikatorem."""
    pos = {k:i for i,k in enumerate(b)}
    n = len(a)
    return 1 - 6 * sum((i-pos[k])**2 for i,k in enumerate(a)) / (n*(n*n-1))


def run():
    rng = Random(SEED)
    raw = generate_profiles(rng)
    records = [normalize(r) for r in raw]
    assert all(abs(fsum(z)-N*.5) < 1e-10 and all(0 <= v <= 1 for v in z) for z in records)
    groups = queries(rng)
    result = {}
    for group, query_vectors in groups.items():
        result[group] = {}
        for name, fn in [('stary_L1',old_score), ('srednia_wazona',weighted_score), ('cosinus',cosine_score)]:
            same, overlaps, correlations, max_delta = [], [], [], []
            for p in query_vectors:
                q1, q2 = (tuple(c*x for x in p) for c in (.1,.9))
                s1, s2 = ([fn(q,z) for z in records] for q in (q1,q2))
                a,b = ranking(s1), ranking(s2)
                same.append(a==b)
                overlaps.append(len(set(a[:TOP_K]) & set(b[:TOP_K]))/TOP_K)
                correlations.append(spearman_order(a,b))
                max_delta.append(max(abs(x-y) for x,y in zip(s1,s2)))
            result[group][name] = dict(queries=len(query_vectors), exact_rankings=sum(same),
                                       mean_top10_overlap=mean(overlaps), mean_spearman=mean(correlations),
                                       max_score_difference=max(max_delta))
    a = (.8,) + ((8.5-.8)/16,)*16
    b = (.9,) + (1.0,)*7 + (.6,) + (0.0,)*8
    q = (1.0,) + (0.0,)*16
    return {'seed': SEED,'records': RECORDS,'dimensions': N,'results': result,
            'cosine_counterexample': {'A': {'weight':weighted_score(q,a),'cosine':cosine_score(q,a)},
                                      'B': {'weight':weighted_score(q,b),'cosine':cosine_score(q,b)}},
            'normalization_example': {'sparse_0.25':normalize((.25,)+(0.,)*16)[0],
                                      'uniform_0.8':normalize((.8,)*17)[0]}}


if __name__ == '__main__':
    print(json.dumps(run(), ensure_ascii=False, indent=2))
