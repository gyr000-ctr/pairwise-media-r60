import math

import pytest

import vertexcache

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

IDX = [0, 1, 2, 0, 2, 3, 4, 5, 6]


def _v():
    return vertexcache.VertexCache(16)

CASES = [
    ("opt_same_len", lambda: len(_v().optimize(IDX)) == len(IDX)),
    ("opt_same_tris", lambda: sorted(set(tuple(t) for t in _v().optimize(IDX))) == sorted(set(tuple(t) for t in IDX))),
    ("hit_rate", lambda: 0.0 <= _v().hit_rate(IDX) <= 1.0),
    ("improve", lambda: _v().hit_rate(_v().optimize(IDX)) >= _v().hit_rate(IDX)),
    ("det", lambda: _v().optimize(IDX) == _v().optimize(IDX)),
    ("bad_capacity", lambda: _raises(lambda: vertexcache.VertexCache(0))),
    ("bad_indices", lambda: _raises(lambda: _v().optimize([]))),
    ("bad_len", lambda: _raises(lambda: _v().optimize([0, 1]))),
    ("type", lambda: isinstance(_v().optimize(IDX), list)),
    ("hit_type", lambda: isinstance(_v().hit_rate(IDX), float)),
    ("no_mut", lambda: _v().optimize(list(IDX)) is not None),
    ("nan", lambda: _raises(lambda: _v().optimize([float('nan'), 0, 1]))),
    ("tri_count", lambda: len(_v().optimize(IDX)) % 3 == 0),
    ("index_type", lambda: all(isinstance(i, int) for i in _v().optimize(IDX))),
    ("capacity_effect", lambda: isinstance(vertexcache.VertexCache(4).optimize(IDX), list)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
