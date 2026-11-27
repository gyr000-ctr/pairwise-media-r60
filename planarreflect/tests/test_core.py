import math

import pytest

import planarreflect

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

PT = (0.0, 0.0, 0.0)
N = (0.0, 1.0, 0.0)


def _p():
    return planarreflect.PlanarReflect()

CASES = [
    ("matrix_shape", lambda: len(_p().matrix(PT, N)) == 4),
    ("involution", lambda: _p().is_involutive(PT, N) is True),
    ("identity_diag", lambda: abs(_p().matrix(PT, N)[1][1] + 1.0) < 1e-12),
    ("oblique", lambda: isinstance(_p().oblique(0.1, N), list)),
    ("bad_plane", lambda: _raises(lambda: _p().matrix(PT, (0.0, 0.0, 0.0)))),
    ("bad_near", lambda: _raises(lambda: _p().oblique(0.0, N))),
    ("type", lambda: isinstance(_p().matrix(PT, N), list)),
    ("det", lambda: _p().matrix(PT, N) == _p().matrix(PT, N)),
    ("nan", lambda: _raises(lambda: _p().matrix(PT, (float('nan'), 1.0, 0.0)))),
    ("no_mut", lambda: _p().oblique(0.1, N) is not None),
    ("depth_sign", lambda: _p().matrix((0.0, 2.0, 0.0), N)[1][3] != 0.0),
    ("involution_type", lambda: isinstance(_p().is_involutive(PT, N), bool)),
    ("apply", lambda: isinstance(_p().apply(PT, N, (0.0, 3.0, 0.0)), tuple)),
    ("apply_type", lambda: isinstance(_p().apply(PT, N, (1.0, 2.0, 3.0)), tuple)),
    ("float", lambda: isinstance(_p().matrix(PT, N)[1][1], float)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
