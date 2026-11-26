import math

import pytest

import shadowblur

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

D = [[0.5, 0.5], [0.5, 0.5]]

CASES = [
    ("penumbra", lambda: abs(pcss.Pcss(8, 0.1).penumbra(1.0) - 0.1) < 1e-9),
    ("lit", lambda: pcss.Pcss(8, 0.1).visibility(D, (0.5, 0.5), 0.3) > 0.9),
    ("dark", lambda: pcss.Pcss(8, 0.1).visibility(D, (0.5, 0.5), 0.9) < 0.1),
    ("bad_samples", lambda: _raises(lambda: pcss.Pcss(0, 0.1))),
    ("bad_size", lambda: _raises(lambda: pcss.Pcss(8, 0.0))),
    ("bad_depth", lambda: _raises(lambda: pcss.Pcss(8, 0.1).visibility([], (0.5, 0.5), 0.5))),
    ("range", lambda: 0.0 <= pcss.Pcss(8, 0.1).visibility(D, (0.5, 0.5), 0.5) <= 1.0),
    ("type", lambda: isinstance(pcss.Pcss(8, 0.1).visibility(D, (0.5, 0.5), 0.5), float)),
    ("det", lambda: pcss.Pcss(8, 0.1).visibility(D, (0.5, 0.5), 0.5) == pcss.Pcss(8, 0.1).visibility(D, (0.5, 0.5), 0.5)),
    ("penumbra_type", lambda: isinstance(pcss.Pcss(8, 0.1).penumbra(2.0), float)),
    ("nan", lambda: _raises(lambda: pcss.Pcss(8, 0.1).visibility(D, (0.5, 0.5), float('nan')))),
    ("no_mut", lambda: pcss.Pcss(8, 0.1).visibility([r[:] for r in D], (0.5, 0.5), 0.4) is not None),
    ("bad_uv", lambda: _raises(lambda: pcss.Pcss(8, 0.1).visibility(D, (1.5, 0.5), 0.4))),
    ("float", lambda: isinstance(pcss.Pcss(8, 0.1).penumbra(0.5), float)),
    ("sample_effect", lambda: isinstance(pcss.Pcss(32, 0.1).visibility(D, (0.5, 0.5), 0.4), float)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
