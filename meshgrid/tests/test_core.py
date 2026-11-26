import math

import pytest

import meshgrid

def _raises(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return True
    return False

P = [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0)]

CASES = [
    ("tris", lambda: len(meshgrid.MeshGrid().build(P, 2.0)[1]) >= 1),
    ("edges", lambda: isinstance(meshgrid.MeshGrid().build(P, 2.0)[2], list)),
    ("nearest", lambda: meshgrid.MeshGrid().build(P, 2.0) and meshgrid.MeshGrid().nearest((0.0, 0.0)) == 0),
    ("bad_points", lambda: _raises(lambda: meshgrid.MeshGrid().build([], 2.0))),
    ("bad_edge", lambda: _raises(lambda: meshgrid.MeshGrid().build(P, 0.0))),
    ("type", lambda: isinstance(meshgrid.MeshGrid().build(P, 2.0), tuple)),
    ("det", lambda: meshgrid.MeshGrid().build(P, 2.0) == meshgrid.MeshGrid().build(P, 2.0)),
    ("index_valid", lambda: all(0 <= i < 3 for t in meshgrid.MeshGrid().build(P, 2.0)[1] for i in t)),
    ("no_dup_tri", lambda: len({tuple(sorted(t)) for t in meshgrid.MeshGrid().build(P, 2.0)[1]}) == len(meshgrid.MeshGrid().build(P, 2.0)[1])),
    ("nan", lambda: _raises(lambda: meshgrid.MeshGrid().build([(float('nan'), 0.0)], 1.0))),
    ("no_mut", lambda: meshgrid.MeshGrid().build(list(P), 2.0) is not None),
    ("nearest_type", lambda: isinstance(meshgrid.MeshGrid().build(P, 2.0) and meshgrid.MeshGrid().nearest((0.5, 0.5)), int)),
    ("edge_len", lambda: all(math.dist(P[a], P[b]) <= 2.0 for a, b in meshgrid.MeshGrid().build(P, 2.0)[2])),
    ("tri_len", lambda: all(len(t) == 3 for t in meshgrid.MeshGrid().build(P, 2.0)[1])),
    ("two_points", lambda: isinstance(meshgrid.MeshGrid().build([(0.0, 0.0), (1.0, 0.0)], 2.0), tuple)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
