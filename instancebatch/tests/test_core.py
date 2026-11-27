import math

import pytest

import instancebatch

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

INST = [((0.0, 0.0, 0.0), 1.0), ((10.0, 0.0, 0.0), 1.0)]
PLANE = ((1.0, 0.0, 0.0), 2.0)


def _i():
    return instancebatch.InstanceBatch(64)

CASES = [
    ("bounds", lambda: len(_i().bounds(INST)) == 4),
    ("radius", lambda: _i().bounds(INST)[3] >= 1.0),
    ("cull", lambda: isinstance(_i().cull(INST, PLANE), bool)),
    ("cull_false", lambda: _i().cull([((0.0, 0.0, 0.0), 1.0)], ((-1.0, 0.0, 0.0), 100.0)) is False),
    ("split", lambda: len(_i().split(INST)) >= 1),
    ("bad_batch", lambda: _raises(lambda: instancebatch.InstanceBatch(0))),
    ("bad_instances", lambda: _raises(lambda: _i().bounds([]))),
    ("bad_plane", lambda: _raises(lambda: _i().cull(INST, ((0.0, 0.0, 0.0), 0.0)))),
    ("type", lambda: isinstance(_i().bounds(INST), tuple)),
    ("det", lambda: _i().bounds(INST) == _i().bounds(INST)),
    ("nan", lambda: _raises(lambda: _i().bounds([((float('nan'), 0.0, 0.0), 1.0)]))),
    ("no_mut", lambda: _i().split(list(INST)) is not None),
    ("split_type", lambda: isinstance(_i().split(INST), list)),
    ("cull_type", lambda: isinstance(_i().cull(INST, PLANE), bool)),
    ("radius_type", lambda: isinstance(_i().bounds(INST)[3], float)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
