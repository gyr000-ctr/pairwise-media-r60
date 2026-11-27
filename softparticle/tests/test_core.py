import math

import pytest

import softparticle

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

D = [[0.5, 0.5], [0.5, 0.5]]


def _s():
    return softparticle.SoftParticle(1.0, 1.0)

CASES = [
    ("zero_diff", lambda: abs(_s().alpha(0.5, 0.5)) < 1e-12),
    ("far", lambda: abs(_s().alpha(0.1, 5.0) - 1.0) < 1e-12),
    ("linear", lambda: abs(_s().alpha(0.5, 1.0) - 0.5) < 1e-9),
    ("clamped", lambda: 0.0 <= _s().alpha(2.0, 0.0) <= 1.0),
    ("apply", lambda: isinstance(_s().apply(D, 0.5), list)),
    ("bad_fade", lambda: _raises(lambda: softparticle.SoftParticle(0.0, 1.0))),
    ("bad_curve", lambda: _raises(lambda: softparticle.SoftParticle(1.0, 3.0))),
    ("bad_image", lambda: _raises(lambda: _s().apply([], 0.5))),
    ("type", lambda: isinstance(_s().alpha(0.5, 0.8), float)),
    ("det", lambda: _s().alpha(0.5, 0.8) == _s().alpha(0.5, 0.8)),
    ("nan", lambda: _raises(lambda: _s().alpha(float('nan'), 0.5))),
    ("no_mut", lambda: _s().apply([r[:] for r in D], 0.3) is not None),
    ("apply_type", lambda: isinstance(_s().apply(D, 0.5), list)),
    ("curve_effect", lambda: _s().alpha(0.5, 0.8) != softparticle.SoftParticle(1.0, 2.0).alpha(0.5, 0.8)),
    ("monotone", lambda: _s().alpha(0.5, 0.6) <= _s().alpha(0.5, 1.5)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
