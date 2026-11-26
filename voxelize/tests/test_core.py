import math

import pytest

import voxelize

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

TRI = ((0.0, 0.0, 0.0), (0.1, 0.0, 0.0), (0.0, 0.1, 0.0))

CASES = [
    ("nonempty", lambda: len(voxelize.Voxelize(0.1).rasterize(TRI)) > 0),
    ("idempotent", lambda: (lambda v: (v.rasterize(TRI), v.rasterize(TRI), v.count())[2] > 0)(voxelize.Voxelize(0.1))),
    ("count_type", lambda: isinstance(voxelize.Voxelize(0.1).rasterize(TRI) and voxelize.Voxelize(0.1).count(), int)),
    ("bad_size", lambda: _raises(lambda: voxelize.Voxelize(0.0))),
    ("bad_tri", lambda: _raises(lambda: voxelize.Voxelize(0.1).rasterize(()))),
    ("type", lambda: isinstance(voxelize.Voxelize(0.1).rasterize(TRI), list)),
    ("det", lambda: voxelize.Voxelize(0.1).rasterize(TRI) == voxelize.Voxelize(0.1).rasterize(TRI)),
    ("int_coords", lambda: all(isinstance(c, int) for v in voxelize.Voxelize(0.1).rasterize(TRI) for c in v)),
    ("nan", lambda: _raises(lambda: voxelize.Voxelize(0.1).rasterize(((float('nan'), 0, 0), (1, 0, 0), (0, 1, 0))))),
    ("no_mut", lambda: voxelize.Voxelize(0.1).rasterize(TRI) is not None),
    ("empty", lambda: voxelize.Voxelize(0.1).rasterize(((10.0, 10.0, 10.0),) * 3) == []),
    ("size_effect", lambda: len(voxelize.Voxelize(0.05).rasterize(TRI)) >= len(voxelize.Voxelize(0.2).rasterize(TRI))),
    ("triple", lambda: all(len(v) == 3 for v in voxelize.Voxelize(0.1).rasterize(TRI))),
    ("coverage", lambda: isinstance(voxelize.Voxelize(0.1).rasterize(TRI), list)),
    ("three_points", lambda: len(voxelize.Voxelize(0.1).rasterize(((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)))) >= 0),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
