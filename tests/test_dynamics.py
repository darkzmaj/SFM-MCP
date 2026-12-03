import math

from sfm_mcp import dynamics as D


def _tracks(xs):
    # a 3-bone chain hanging straight down from a point that moves along x (character space, root static)
    return {f"b{j}": [[(x, 0.0, 60.0 - 3.0 * j), (0.0, 0.0, 0.0, 1.0)] for x in xs] for j in range(3)}


def test_chain_lags_behind_a_start_and_settles_at_rest():
    xs = [0.0] * 10 + [min(1.0, i / 6.0) * 20.0 for i in range(1, 7)] + [20.0] * 60
    ch = {"bones": ["b0", "b1", "b2"], "freq": 2.0, "zeta": 0.3, "max_deg": 45.0}
    out = D.simulate(_tracks(xs), ch, lambda f: (0.0, 0.0, 0.0), 0, {})
    ry = [out[f]["b0"][1] for f in range(len(xs))]
    assert all(abs(v) < 1e-6 for v in ry[:10])                    # still while the body is still
    assert max(abs(v) for v in ry[10:20]) > 3.0                  # swings when the attach point accelerates
    assert abs(ry[-1]) < 0.5                                       # settles back to the animated pose
