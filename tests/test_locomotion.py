import math

from sfm_mcp import locomotion as L


def _path(f0, f1, a, b, yaw):
    def root(f):
        u = min(1.0, max(0.0, (f - f0) / (f1 - f0)))
        e = u * u * (3 - 2 * u)
        return (a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e, yaw)
    return root


REST = {"R": (-3.0, -6.0), "L": (-3.0, 6.0)}


def _world(root, f, off, sd):
    x, y, yaw = root(f)
    rx, ry = REST[sd]
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    lx, ly = rx + off[0], ry + off[1]
    return (x + c * lx - s * ly, y + s * lx + c * ly)


def test_planted_feet_do_not_slide_and_contacts_alternate():
    root = _path(0, 60, (0, 0), (0, 90), 90.0)
    p = L.plan(root, 0, 72, L.GAITS["scout_walk"], REST)
    sides = [s for _, s in p["contacts"]]
    assert all(a != b for a, b in zip(sides, sides[1:]))
    for sd in ("R", "L"):
        prev = None
        for f in range(0, 73):
            off = p["frames"][f][sd]
            w = _world(root, f, off, sd)
            if off[2] == 0.0 and prev is not None and prev[1] == 0.0:
                assert math.dist(w, prev[0]) < 0.05, (sd, f)      # grounded on consecutive frames -> no slide
            prev = (w, off[2])


def test_walk_ends_in_rest_stance_and_lifts_feet():
    root = _path(0, 60, (0, 0), (0, 90), 90.0)
    p = L.plan(root, 0, 72, L.GAITS["scout_walk"], REST)
    end = p["frames"][72]
    assert abs(end["R"][0]) < 0.5 and abs(end["R"][1]) < 0.5 and abs(end["L"][0]) < 0.5 and abs(end["L"][1]) < 0.5
    assert max(p["frames"][f]["R"][2] for f in range(73)) > 2.0
    assert end["pelvis"] == (0.0, 0.0, -0.0) or abs(end["pelvis"][2]) < 1e-6
