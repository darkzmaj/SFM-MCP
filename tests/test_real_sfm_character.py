"""REAL SFM test for the Character Studio manifest importer. Skipped unless SFM is running with the bridge."""
from pathlib import Path

import pytest

from sfm_mcp import character_import, live

SAMPLE = Path(__file__).resolve().parents[1] / "tests" / "data" / "sample_manifest.json"

pytestmark = [pytest.mark.real_sfm]


def _bridge_up() -> bool:
    try:
        live.bridge_call("ping", timeout=3)
        return True
    except live.BridgeError:
        return False


pytestmark.append(pytest.mark.skipif(not _bridge_up(), reason="SFM not running with the sfm-mcp bridge"))


@pytest.fixture(scope="module", autouse=True)
def ready(tmp_path_factory):
    """A fresh scratch session with an active camera (replaces whatever is open in SFM, like the other real tests)."""
    live.reload_helpers()
    live.new_session((tmp_path_factory.mktemp("char") / "char.dmx").as_posix(), "char", 24)
    live.show_animset_editor()
    live.setup_shot("ctf_2fort", 5.0)
    cam = live.new_animset("camera")
    live.call("camera", label="Claude: camera", animset=cam, name="cam", position=[0, -150, 56], look_at=[0, 0, 56], fov=40,
              active=True)
    live.wait_ready(timeout=90, min_settle=6)


def test_manifest_import_spawns_hwm_scout_with_skin_and_bodygroups_and_reports_missing():
    res = character_import.import_character(SAMPLE, animset="ImportedScout", position=[300, 0, 0])
    plan = res["plan"]
    assert plan["base"]["resolved"] == "models/player/hwm/scout.mdl"
    assert "models/player/items/scout/not_installed.mdl" in plan["missing"]          # reported, never substituted
    info = res["applied"]["model"]
    hat = next(g for g in info["groups"] if g["name"] == "hat")
    assert hat["index"] == 1 and info["skin"] == 0
    names = {c["name"]: c["status"] for c in res["cosmetics_not_attached"]}
    assert names["Ghost Hat"] == "missing"
    assert all(c["status"] != "attached" for c in res["cosmetics_not_attached"])      # nothing claimed attached
