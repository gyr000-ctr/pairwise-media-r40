import math

import pytest

import caustic

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

def _c():
    return caustic.Caustic(1.33, 1)

CASES = [
    ("shape", lambda: len(_c().pattern(8)) == 8),
    ("energy", lambda: abs(sum(sum(r) for r in _c().pattern(8)) - 64.0) < 1e-6),
    ("bad_ior", lambda: _raises(lambda: caustic.Caustic(0.0, 1))),
    ("bad_size", lambda: _raises(lambda: _c().pattern(0))),
    ("det", lambda: _c().pattern(8) == _c().pattern(8)),
    ("seed_diff", lambda: _c().pattern(8) != caustic.Caustic(1.33, 2).pattern(8)),
    ("range", lambda: all(v >= 0.0 for row in _c().pattern(8) for v in row)),
    ("type", lambda: isinstance(_c().pattern(8), list)),
    ("nan", lambda: _raises(lambda: caustic.Caustic(float('nan'), 1))),
    ("no_mut", lambda: _c().pattern(4) is not None),
    ("float", lambda: isinstance(_c().pattern(4)[0][0], float)),
    ("ior_effect", lambda: _c().pattern(8) != caustic.Caustic(1.5, 1).pattern(8)),
    ("zero_size", lambda: _raises(lambda: _c().pattern(-1))),
    ("row_len", lambda: len(_c().pattern(8)[0]) == 8),
    ("sum_type", lambda: isinstance(sum(sum(r) for r in _c().pattern(4)), float)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
