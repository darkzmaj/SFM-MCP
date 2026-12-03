"""Character manifest importer: validation (hostile input) and local-asset planning. No SFM needed."""
import copy
import json
from pathlib import Path

import pytest

from sfm_mcp import manifest as M

DATA = Path(__file__).parent / "data" / "sample_manifest.json"


def sample():
    return json.loads(DATA.read_text(encoding="utf-8"))


def test_valid_manifest_parses():
    m = M.parse(DATA)
    assert m.name == "Pink Hood Scout" and m.class_name == "scout" and m.team == "red"
    assert m.bodygroups == {"hat": 1} and len(m.cosmetics) == 2 and m.cosmetics[0].paint_rgb == [255, 105, 180]
    assert m.notes["personality"].startswith("Energetic")


@pytest.mark.parametrize("path", [
    "../../windows/system32/x.mdl", "models/../secrets.mdl", "C:/models/x.mdl", "/etc/passwd.mdl", "models\\player\\scout.mdl",
    "models/player/scout.mdl; rm -rf /", "models/PLAYER/Scout.mdl", "models/player/scout.exe", "http://evil/models/x.mdl",
    "models//x.mdl", "", None, 5, "models/" + "a" * 300 + ".mdl"])
def test_unsafe_paths_are_rejected_not_cleaned(path):
    d = sample()
    d["cosmetics"][0]["modelPath"] = path
    if path is None:
        M.parse(d)                    # None = "no path" is allowed (reported as missing later), everything else is not
        return
    with pytest.raises(M.ManifestError):
        M.parse(d)
    d = sample()
    d["model"]["modelPath"] = path
    with pytest.raises(M.ManifestError):
        M.parse(d)


@pytest.mark.parametrize("mutate,msg", [
    (lambda d: d.update(format="other"), "format"),
    (lambda d: d.update(formatVersion=2), "newer"),
    (lambda d: d.update(formatVersion=0), "unsupported"),
    (lambda d: d.update(formatVersion="1"), "integer"),
    (lambda d: d["model"].update(team="green"), "team"),
    (lambda d: d["model"].update(cosmeticClass="medic2"), "class"),
    (lambda d: d["model"].update(skin=-1), "skin"),
    (lambda d: d["model"].update(skin=True), "skin"),
    (lambda d: d["model"].update(bodygroups={"hat; os.system": 1}), "bodygroup"),
    (lambda d: d["model"].update(bodygroups={"hat": 9999}), "bodygroup"),
    (lambda d: d["cosmetics"][0].update(uid=d["cosmetics"][1]["uid"]), "duplicate"),
    (lambda d: d["cosmetics"][0]["paint"].update(rgb=[300, 0, 0]), "rgb"),
    (lambda d: d["cosmetics"][0]["transform"].update(scale=1e9), "scale"),
    (lambda d: d["cosmetics"][0]["transform"].update(offset=[0, 0]), "offset"),
    (lambda d: d["cosmetics"][0]["transform"].update(offset=[1e12, 0, 0]), "offset"),
    (lambda d: d.update(cosmetics=[{"uid": str(i), "name": "x"} for i in range(100)]), "too many"),
    (lambda d: d.pop("model"), "missing"),
])
def test_malformed_manifests_are_rejected(mutate, msg):
    d = copy.deepcopy(sample())
    mutate(d)
    with pytest.raises(M.ManifestError, match=msg):
        M.parse(d)


def test_not_json_and_huge_input():
    with pytest.raises(M.ManifestError, match="JSON"):
        M.parse("{not json")
    with pytest.raises(M.ManifestError, match="large"):
        M.parse("{" + " " * (M.MAX_BYTES + 10) + "}")


def test_manifest_text_is_never_executed():
    d = sample()
    d["character"]["profile"]["name"] = "__import__('os').system('calc')"
    d["character"]["profile"]["personality"] = "$(rm -rf /)"
    m = M.parse(d)                     # parsed as inert text
    assert "calc" in m.name and m.notes["personality"] == "$(rm -rf /)"


def test_plan_reports_missing_and_never_substitutes():
    m = M.parse(DATA)
    have = {"models/player/hwm/scout.mdl", "models/workshop/player/items/scout/bonk_boy/bonk_boy.mdl"}
    p = M.plan(m, have.__contains__)
    assert p["base"]["resolved"] == "models/player/hwm/scout.mdl" and p["base"]["acting_ready"] is True
    st = {c["name"]: c["status"] for c in p["cosmetics"]}
    assert st == {"Bonk Boy": "available", "Ghost Hat": "missing"}
    assert p["missing"] == ["models/player/items/scout/not_installed.mdl"]


def test_plan_falls_back_to_standard_model_with_warning_and_flags_absent_base():
    m = M.parse(DATA)
    p = M.plan(m, {"models/player/scout.mdl"}.__contains__)
    assert p["base"]["resolved"] == "models/player/scout.mdl" and p["base"]["acting_ready"] is False
    assert any("hwm" in w for w in p["warnings"])
    p2 = M.plan(m, lambda _: False)
    assert p2["base"]["resolved"] is None and "models/player/scout.mdl" in p2["missing"]


def test_hidden_cosmetics_are_not_requested():
    d = sample()
    d["cosmetics"][0]["visible"] = False
    p = M.plan(M.parse(d), lambda _: False)
    assert p["cosmetics"][0]["status"] == "hidden" and "bonk_boy" not in " ".join(p["missing"])
