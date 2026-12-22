"""S01b regressions: start_oob exports a tag's start air wings and fleets as air_lab and naval_lab scenarios."""
import json
import re

import pytest

from tools.approx import air_lab as al
from tools.approx import naval_lab as nl
from tools.approx import start_air_naval as san
from tools.approx import start_oob as so
from tools.approx.clausewitz import open_pinned

AIR = al.EXAMPLES_DIR / "start_wings_eng_vs_ger_1939.json"
NAVAL = nl.EXAMPLES_DIR / "start_fleets_eng_vs_ger_1939.json"
DLCS = ["By Blood Alone", "Man the Guns"]
LIMIT = 2000  # the committed air example was exported with --design-limit 2000


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as handle:
        yield handle


@pytest.fixture(scope="module")
def air(zf):
    return san.air_lab_scenario(zf, "ENG", "GER", DLCS[:1], "1939.9.1", limit=LIMIT)


@pytest.fixture(scope="module")
def naval(zf):
    return san.naval_lab_scenario(zf, "ENG", "GER", DLCS, "1939.9.1", ["Home Command"], ["Kriegsmarine"])


def _amounts(text, frame, owner):
    """Amounts of the ``frame = { ... }`` blocks of one owner, read from the raw file text (attribute order varies)."""
    blocks = re.findall(rf"^[^#\n]*?\b{frame}\s*=\s*\{{([^}}]*)\}}", text, re.M)
    return [int(re.search(r"amount\s*=\s*(\d+)", b).group(1)) for b in blocks if f'owner = "{owner}"' in b]


def _text(zf, name):
    return zf.read(name).decode("utf-8", "replace")


def test_committed_air_scenario_is_the_current_export(air):
    assert air == json.loads(AIR.read_text(encoding="utf-8"))


def test_committed_naval_scenario_is_the_current_export(naval):
    assert naval == json.loads(NAVAL.read_text(encoding="utf-8"))


def test_air_wing_counts_equal_the_history_files_by_hand(zf, air):
    # ENG small_plane_airframe_1: sum of the amounts written in the selected air file, counted here with a regex
    by_hand = sum(_amounts(_text(zf, "history/units/ENG_1939_air_bba.txt"), "small_plane_airframe_1", "ENG"))
    assert by_hand == 394
    wings = {w["design"]["airframe_id"]: w["planes"] for w in air["sides"]["mine"]["wings"]}
    assert wings["small_plane_airframe_1"] == by_hand
    ger = so.build_report(zf, "GER", DLCS[:1], "1939.9.1", evaluate_templates=False)
    files = [f for f in ger["files_read"] if f.endswith("_air_bba.txt")]
    ger_by_hand = sum(sum(_amounts(_text(zf, f), "small_plane_airframe_1", "GER")) for f in files)
    assert [w["planes"] for w in air["sides"]["enemy"]["wings"]] == [ger_by_hand] == [1278]


def test_unmappable_airframes_are_reported_and_omitted(air):
    d = air["description"]
    exported = {w["design"]["airframe_id"] for s in air["sides"].values() for w in s["wings"]}
    # no designable airframe, bombers, CAS, naval bombers, carrier groups and transports: named, never fielded
    for name in ("medium_plane_fighter_airframe_1", "medium_plane_airframe_1", "small_plane_cas_airframe_1",
                 "small_plane_naval_bomber_airframe_0", "cv_small_plane_airframe_0", "transport_plane_equipment_1"):
        assert name in d and name not in exported
    assert "has no designable airframe 'medium_plane_fighter_airframe_1'" in d
    assert "carrier air group" in d and "role is not fought by air_lab" in d
    assert exported == {"small_plane_airframe_0", "small_plane_airframe_1", "small_plane_airframe_2"}


def test_air_designs_are_legal_and_the_assumption_is_named(zf, air):
    assert "modules are not in the history file" in air["description"]
    rep = al.build_report(zf, air)  # fights every pairing in the certified kernel
    assert len(rep["engagements"]) == 3


def test_legacy_equipment_names_resolve_to_airframes_from_the_pinned_file(zf):
    resolve = san.variant_to_airframe(zf)
    assert resolve["fighter_equipment_1"] == "small_plane_airframe_1"
    assert resolve["fighter_equipment_2"] == "small_plane_airframe_2"
    frames, omitted = san.air_groups(zf, so.build_report(zf, "ENG", ["none"], "1939.9.1", evaluate_templates=False))
    assert frames["small_plane_airframe_1"]["history_names"] == ["fighter_equipment_1"]
    assert any(o["equipment"] == "CAS_equipment_1" for o in omitted)


def test_naval_counts_equal_the_history_file_by_hand(zf, naval):
    text = _text(zf, "history/units/ENG_1939_Naval.txt")
    home = text[text.index('name = "Home Command"'):text.index('name = "Foreign Stations Command"')]
    home = re.sub(r"#[^\n]*", "", home)  # the file keeps commented-out ships (e.g. "# ship = { name = HMS Starfish ...")
    by_hand = {c: len(re.findall(rf"definition = {c}\b", home)) for c in ("battleship", "destroyer", "submarine")}
    assert by_hand == {"battleship": 9, "destroyer": 110, "submarine": 30}
    exported = {e["design"]["hull"]: e["quantity"] for e in naval["sides"]["mine"]["fleet"]}
    assert all(exported[c] == n for c, n in by_hand.items())


def test_unmappable_ships_are_reported_and_omitted(naval):
    name = naval["name"]
    for hull, why in (("ship_hull_heavy_1 / battle_cruiser", "battle_cruiser"),
                      ("ship_hull_carrier_conversion_bb / carrier", "carrier"),
                      ("ship_hull_pre_dreadnought / battleship", "battleship"),
                      ("ship_hull_cruiser_panzerschiff / heavy_cruiser", "heavy_cruiser")):
        assert hull in name and f"class {why!r}" in name
    assert "no buildable rank-1 design" in name  # heavy cruisers: no design at the start technologies
    assert {e["design"]["hull"] for s in naval["sides"].values() for e in s["fleet"]} <= {
        "battleship", "light_cruiser", "destroyer", "carrier", "submarine"}


def test_ship_hull_mapping_uses_the_history_class():
    assert san.ship_hull("destroyer_1", "destroyer") == ("destroyer", None)
    assert san.ship_hull("ship_hull_light_2", "destroyer") == ("destroyer", None)
    assert san.ship_hull("ship_hull_cruiser_1", "light_cruiser") == ("light_cruiser", None)
    assert san.ship_hull("ship_hull_cruiser_1", "heavy_cruiser") == ("heavy_cruiser", None)
    assert san.ship_hull("ship_hull_heavy_1", "battleship") == ("battleship", None)
    for hull_type, definition in (("ship_hull_heavy_1", "battle_cruiser"), ("ship_hull_cruiser_1", "destroyer"),
                                  ("battleship_1", "battle_cruiser"), ("ship_hull_pre_dreadnought", "battleship"),
                                  ("ship_hull_light_1", None)):
        assert san.ship_hull(hull_type, definition)[0] is None


def test_naval_export_runs_in_naval_lab_from_its_file(capsys):
    assert nl.main([str(NAVAL), "--format", "json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert {e["ships"] for e in rep["sides"]["mine"]["fleet"]} == {9, 24, 110, 1, 30}


@pytest.mark.parametrize("args, message", [
    (["--air-lab-scenario", "OUT"], "need --vs"),
    (["--naval-lab-scenario", "OUT"], "need --vs"),
    (["--air-lab-scenario", "OUT", "--naval-lab-scenario", "OUT", "--vs", "GER"], "one scenario kind"),
    (["--air-lab-scenario", "OUT", "--vs", "GER", "--fleets", "Home Command"], "apply to --naval-lab-scenario"),
    (["--naval-lab-scenario", "OUT", "--vs", "GER", "--design-limit", "5"], "applies to --air-lab-scenario"),
    (["--naval-lab-scenario", "OUT", "--vs", "GER"], "Man the Guns"),
    (["--air-lab-scenario", "OUT", "--vs", "GER", "--templates", "X"], "--land-lab-scenario"),
    (["--fleets", "Home Command"], "need --air-lab-scenario or --naval-lab-scenario"),
    (["--air-lab-scenario", "OUT", "--vs", "GER", "--design-limit", "0"], "positive integer"),
])
def test_cli_fails_closed(tmp_path, capsys, args, message):
    args = [str(tmp_path / "s.json") if a == "OUT" else a for a in args]
    assert so.main(["--tag", "ENG", "--date", "1939.9.1", "--dlc", "By Blood Alone", *args]) == 2
    assert message in json.loads(capsys.readouterr().out)["error"]
    assert not (tmp_path / "s.json").exists()


def test_unknown_fleet_fails_closed(tmp_path, capsys):
    args = ["--tag", "ENG", "--date", "1939.9.1", "--dlc", *DLCS, "--vs", "GER", "--fleets", "No Such Fleet",
            "--naval-lab-scenario", str(tmp_path / "s.json")]
    assert so.main(args) == 2
    assert "has no start fleet" in json.loads(capsys.readouterr().out)["error"]
