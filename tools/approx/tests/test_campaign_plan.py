"""Focused regressions for the sequential-war campaign plan (X080, PLANNING_APPROXIMATION).

Expectations are equality with the direct force_for_date run and structural properties of the carry-forward;
nothing here is a golden or exactness evidence."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import campaign_plan as cpl
from tools.approx import force_for_date as ffd

COMMON = ["--tag", "ROM", "--tank-roles", "light", "--top", "1", "--tank-limit", "10", "--division-limit", "30",
          "--air-limit", "50", "--ship-limit", "20", "--max-hulls", "1",
          "--allocation", json.dumps({"infantry_equipment_1": 0.7, "artillery_equipment_1": 0.3}),
          "--assume-technologies", "basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light",
          "basic_battery", "basic_torpedo", "gwtank_chassis", "engine_tech_1", "armor_tech_1"]


def run(main, args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = main(args)
    return code, out.getvalue()


@pytest.fixture(scope="module")
def two_wars():
    code, out = run(cpl.main, COMMON + ["--wars", "GER@1938.1.1,SOV@1939.6.1", "--checklist", "--format", "json"])
    assert code == 0, out
    return json.loads(out)


def test_one_war_is_byte_equal_to_force_for_date():
    for fmt in ("json", "markdown"):
        code, camp = run(cpl.main, COMMON + ["--wars", "GER@1938.1.1", "--format", fmt])
        code2, direct = run(ffd.main, COMMON + ["--war-date", "1938.1.1", "--format", fmt])
        assert code == code2 == 0
        assert camp == direct


def test_factories_and_technologies_never_decrease(two_wars):
    assert two_wars["schema"] == cpl.SCHEMA and two_wars["classification"] == "PLANNING_APPROXIMATION"
    assert two_wars["exactness_evidence"] is False
    s1, s2 = (s["report"]["summary"] for s in two_wars["stages"])
    for k in ("civilian_factories", "military_factories"):
        assert s2["factories_on_war_date"]["value"][k] >= s1["factories_on_war_date"]["value"][k]
    assert s2["technologies_on_war_date"]["value"] >= s1["technologies_on_war_date"]["value"]


def test_stage_two_starts_at_war_one_and_carries_produced_units(two_wars):
    first, second = two_wars["stages"]
    assert second["report"]["start"] == "1938.1.1"
    carried = second["carried_in"]["stockpile"]["value"]
    units = {ln["equipment"]: ln["units"]["value"] for ln in first["report"]["production"]["lines"]}
    assert carried == units and all(v > 0 for v in carried.values())
    assert second["carried_in"]["stockpile"]["status"] == "APPROXIMATED"
    stock = second["report"]["production"]["save_continuation"]["stockpile"]["value"]
    assert stock == units


def test_unresolved_between_wars_and_simplifications_are_listed(two_wars):
    cf = two_wars["carry_forward"]
    assert len(cf["unresolved_between_wars"]) == len(cpl.UNRESOLVED_BETWEEN_WARS)
    assert all(u["status"] == "UNRESOLVED" for u in cf["unresolved_between_wars"])
    assert cf["simplifications"]["status"] == "APPROXIMATED"
    assert any("without any losses" in s for s in cf["simplifications"]["value"])


def test_checklist_merges_by_date_and_round_trips(two_wars):
    ck = two_wars["checklist"]
    assert json.loads(json.dumps(ck)) == ck
    dated = [a for a in ck["actions"] if a["date"] is not None]
    keys = [(cpl.date_to_day(a["date"]), a["war"]) for a in dated]
    assert keys == sorted(keys)
    assert {a["war"] for a in ck["actions"]} == {1, 2}


@pytest.mark.parametrize("wars", ["GER@1939.1.1,SOV@1938.1.1", "GER@1938.1.1,SOV@1938.1.1", "ROM@1938.1.1",
                                  "GER1938.1.1", ""])
def test_bad_wars_exit_2(wars):
    code, out = run(cpl.main, COMMON + ["--wars", wars])
    assert code == 2
    assert json.loads(out)["status"] == "FAILED_CLOSED"


def test_parse_wars_normalises_tags():
    assert cpl.parse_wars("ger@1938.1.1, sov@1939.6.1", "rom") == [("GER", "1938.1.1"), ("SOV", "1939.6.1")]
