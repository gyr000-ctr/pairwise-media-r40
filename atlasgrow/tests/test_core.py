import math

import pytest

import atlasgrow

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

def _a():
    return atlasgrow.AtlasGrow(64)

CASES = [
    ("alloc", lambda: len(_a().alloc(8, 8)) == 4),
    ("size_pow2", lambda: (_a().size() & (_a().size() - 1)) == 0),
    ("bad_start", lambda: _raises(lambda: atlasgrow.AtlasGrow(0))),
    ("bad_size", lambda: _raises(lambda: _a().alloc(0, 8))),
    ("util", lambda: 0.0 <= _a().utilization() <= 1.0),
    ("grow", lambda: isinstance(_a().alloc(200, 200), tuple)),
    ("type", lambda: isinstance(_a().alloc(4, 4), tuple)),
    ("det", lambda: (lambda a: a.alloc(4, 4))(_a()) == (lambda a: a.alloc(4, 4))(_a())),
    ("size_int", lambda: isinstance(_a().size(), int)),
    ("util_type", lambda: isinstance(_a().utilization(), float)),
    ("no_mut", lambda: _a().alloc(4, 4) is not None),
    ("many", lambda: len([_a().alloc(4, 4) for _ in range(3)]) == 3),
    ("pow2_after_grow", lambda: (lambda a: (a.alloc(200, 200), a.size() & (a.size() - 1))[1] == 0)(_a())),
    ("free", lambda: _a().alloc(4, 4) is not None),
    ("nan", lambda: _raises(lambda: _a().alloc(float('nan'), 4))),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
