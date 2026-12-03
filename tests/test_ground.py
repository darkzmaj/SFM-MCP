"""Grounding from real game files (skipped when the SFM install is not present)."""
import pytest

from sfm_mcp import ground, live

G = live.sfm_game_dir()
pytestmark = pytest.mark.skipif(G is None, reason="SFM install not found")


def test_2fort_bridge_deck_is_found_under_the_actors_not_the_roof_or_phantom_brush_models():
    fl = ground.Floor(G / "tf" / "maps" / "ctf_2fort.bsp")
    for x, y in ((-28, 0), (28, 0), (0, 40), (60, -40)):
        assert fl.height(x, y, 48.0) == pytest.approx(12.0)      # wooden bridge deck


def test_hwm_soles_are_measured_from_the_mesh_on_the_right_axis():
    for c in ("scout", "engineer", "demo"):
        s = ground.sole_heights(G / "tf" / "models" / "player" / "hwm" / f"{c}.mdl")
        assert abs(s["R"]) < 0.5 and abs(s["L"]) < 0.5, (c, s)     # Y-up mesh: soles at the origin, not -6..-8 (the forward axis)


def test_root_z_puts_soles_on_the_deck():
    fl = ground.Floor(G / "tf" / "maps" / "ctf_2fort.bsp")
    m = G / "tf" / "models" / "player" / "hwm" / "engineer.mdl"
    z = ground.root_z(fl, 28, 0, m, 48.0)
    assert z + min(ground.sole_heights(m)["R"], ground.sole_heights(m)["L"]) == pytest.approx(12.0)


def test_game_vo_reads_valve_lipsync_phonemes():
    from sfm_mcp import dialogue
    v = dialogue.game_vo(G / "tf" / "sound" / "vo" / "engineer_sentryplanting02.wav")
    assert v["text"].startswith("That there wasn't")
    assert v["events"][0]["phoneme"] == "dh" and v["events"][0]["start"] == pytest.approx(0.048)
    assert sum(e["stress"] for e in v["events"]) == 6          # one stressed vowel per word
