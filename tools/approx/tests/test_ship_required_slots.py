"""M015: a cruiser without a module for a required slot has no design, and the tool says which technology is missing."""
from tools.approx import acceptance as ac
from tools.approx import ship_designs as sd
from tools.approx.clausewitz import open_pinned

HULL_FILE = "common/units/equipment/ship_hull_cruiser.txt"
TECH_FILE = "common/technologies/electronic_mechanical_engineering.txt"
# what ROM holds for a cruiser at 1939.9.1 without any fire-control or sonar technology
TECHS = ["basic_battery", "basic_cruiser_armor_scheme", "basic_light_battery", "basic_ship_hull_cruiser",
         "early_ship_hull_cruiser"]
FIRE_CONTROL_TECH = "electronic_mechanical_engineering"


def _source_text(zf, path):
    return zf.read(path).decode("utf-8-sig")


def test_requirement_is_in_the_pinned_files():
    """Re-derived from the game files, not from the designer's compiled data."""
    with open_pinned(None) as zf:
        hull = _source_text(zf, HULL_FILE)
        tech = _source_text(zf, TECH_FILE)
    slot = hull.split("fixed_ship_fire_control_system_slot = {", 1)[1].split("}", 2)
    assert "required = yes" in slot[0] and "ship_fire_control_system ship_sonar" in slot[0]
    block = tech.split(f"\t{FIRE_CONTROL_TECH} = {{", 1)[1].split("enable_equipment_modules", 1)[1]
    assert block.split("}", 1)[0].split() == ["=", "{", "ship_fire_control_system_0"]


def test_missing_fire_control_is_named_and_adding_it_gives_designs():
    without = sd.designs_for("light_cruiser", TECHS, limit=20)
    assert without["matching_class"] == 0 and without["designs"] == []
    notes = [u["value"] for u in without["unresolved"]]
    assert any("fixed_ship_fire_control_system_slot" in n and FIRE_CONTROL_TECH in n for n in notes)
    assert not any("fixed_ship_battery_slot" in n for n in notes)  # filled slots are not reported

    held = sd.designs_for("light_cruiser", TECHS + [FIRE_CONTROL_TECH], limit=20)
    assert held["matching_class"] > 0
    assert not any("required slot" in u["value"] for u in held["unresolved"])


def test_ship_acceptance_researches_the_fire_control_technology():
    with open_pinned(None) as zf:
        assert FIRE_CONTROL_TECH in ac.ship_research_targets(zf)
