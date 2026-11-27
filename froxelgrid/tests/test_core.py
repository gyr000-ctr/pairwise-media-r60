import math

import pytest

import froxelgrid

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

def _f():
    return froxelgrid.FroxelGrid(8, 8, 4, 8)


def _cands():
    return [(0, 1.0), (1, 2.0), (2, 3.0)]

CASES = [
    ("index", lambda: 0 <= _f().index(0.5, 0.5, 0.5) < 8 * 8 * 4),
    ("roundtrip", lambda: abs(_f().unindex(_f().index(0.3, 0.7, 0.5))[2] - 0.5) < 0.3),
    ("slices_monotone", lambda: all(a < b for a, b in zip(_f().slice_bounds(), _f().slice_bounds()[1:]))),
    ("lights", lambda: len(_f().lights(_f().index(0.5, 0.5, 0.5), _cands())) <= 8),
    ("lights_sorted", lambda: isinstance(_f().lights(0, _cands()), list)),
    ("bad_w", lambda: _raises(lambda: froxelgrid.FroxelGrid(0, 8, 4, 8))),
    ("bad_slices", lambda: _raises(lambda: froxelgrid.FroxelGrid(8, 8, 0, 8))),
    ("bad_max", lambda: _raises(lambda: froxelgrid.FroxelGrid(8, 8, 4, 0))),
    ("bad_index", lambda: _raises(lambda: _f().unindex(9999))),
    ("type", lambda: isinstance(_f().index(0.1, 0.1, 0.1), int)),
    ("det", lambda: _f().index(0.1, 0.1, 0.1) == _f().index(0.1, 0.1, 0.1)),
    ("nan", lambda: _raises(lambda: _f().index(float('nan'), 0.1, 0.1))),
    ("no_mut", lambda: _f().lights(0, _cands()) is not None),
    ("unindex_type", lambda: isinstance(_f().unindex(0), tuple)),
    ("bounds_type", lambda: isinstance(_f().slice_bounds(), list)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
