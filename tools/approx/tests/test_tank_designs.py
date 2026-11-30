"""Focused regressions for tools.approx.tank_designs (X015, PLANNING_APPROXIMATION tooling).

Design stats are the certified Land Designer v0.14's exact outputs through the X014 bridge; the tank
golden corpus is unrecoverable, so these outputs are EXPERIMENTAL and nothing here regenerates it."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import tank_designs as td
from tools.approx.clausewitz import open_pinned

EARLY = ["gwtank_chassis", "engine_tech_1"]
LATER = EARLY + ["basic_light_tank_chassis", "basic_medium_tank_chassis", "basic_heavy_tank_chassis",
                 "improved_medium_tank_chassis", "armor_tech_1", "radio"]


@pytest.fixture(scope="module")
def land():
    return td._land()


@pytest.fixture(scope="module")
def medium(land):
    return td.designs_for(LATER, role="medium", top=4, limit=40, land=land)


def test_every_listed_design_is_legal_and_equals_direct_designer_call(land, medium):
    mod, _, full = land
    ctx = td.make_context(mod, LATER, td.DEFAULT_DLCS)
    validator = mod.TankLegalityValidator(mod.TankCatalog.from_compiled(full))
    calc = mod.TankStatCalculator.from_compiled(full)
    assert len(medium["designs"]) == 4
    for row in medium["designs"]:
        design = mod.TankDesign.from_dict(row["design"])
        assert validator.validate(design, ctx).is_legal
        direct = calc.calculate(design, ctx).to_dict()
        assert direct["design_id"] == row["design_id"]
        assert direct["stats"] == row["stats"] and direct["resources"] == row["resources"]
        assert row["stats_tag"] == "SOURCE_DERIVED" and row["objective"]["status"] == "APPROXIMATED"
        assert td.chassis_class(row["chassis_id"]) == "medium"


def test_ranking_follows_named_objective(medium):
    vals = [r["objective"]["value"] for r in medium["designs"]]
    assert vals == sorted(vals, reverse=True)
    r = medium["designs"][0]
    assert r["objective"]["value"] == r["stats"]["soft_attack"] / r["stats"]["build_cost_ic"]
    assert medium["objective"]["value"]["stat"] == "soft_attack" and medium["objective"]["value"]["per_ic"]


def test_later_date_never_offers_fewer_chassis(land):
    early = set(td.available_chassis(EARLY, land=land))
    later = set(td.available_chassis(LATER, land=land))
    assert early and early <= later and later - early
    assert {"light_tank_chassis_0", "medium_tank_chassis_0", "heavy_tank_chassis_0"} <= early
    assert "medium_tank_chassis_2" in later and "medium_tank_chassis_2" not in early


def test_bounds_and_omissions_are_labelled(medium):
    b = medium["search_bounds"]
    assert b["status"] == "APPROXIMATED" and b["value"]["max_designs_per_chassis"] == 40
    assert b["value"]["stopped_by_limit"]  # 40/chassis truncates; must be stated
    text = json.dumps(medium["unresolved"])
    assert "--limit 40" in text and "level 0" in text
    assert "EXPERIMENTAL" in medium["designer"]["golden_status"]


def test_armor_objective_and_td_role(land):
    # anti_tank leaves are sparse in the walk order, so keep the bound small (CI time)
    sec = td.designs_for(EARLY + ["basic_medium_tank_chassis", "antitank1"], role="td", classes=["medium"],
                         objective="armor", top=2, limit=5, land=land)
    assert sec["designer_role"] == "anti_tank"
    assert sec["designs"] and all(r["resolved_role"] == "anti_tank" for r in sec["designs"])
    vals = [r["objective"]["value"] for r in sec["designs"]]
    assert vals == sorted(vals, reverse=True) and vals[0] == sec["designs"][0]["stats"]["armor_value"]


def test_no_technologies_is_unresolved_not_empty_success(land):
    sec = td.designs_for([], role="armor", limit=5, land=land)
    assert sec["designs"] == [] and sec["available_chassis"]["value"] == []
    assert sec["unresolved"][0]["status"] == "UNRESOLVED"


def test_unknown_role_and_class_fail_closed(land):
    with pytest.raises(td.TankDesignsError, match="UNRESOLVED"):
        td.designs_for(LATER, role="battleship", land=land)
    with pytest.raises(td.TankDesignsError, match="UNRESOLVED"):
        td.designs_for(LATER, classes=["hover"], land=land)
    with pytest.raises(td.TankDesignsError):
        td.designs_for(LATER, limit=0, land=land)


def test_cli_report_country_general(land):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = td.main(["--tag", "ROM", "--date", "1936.6.1", "--role", "light", "--top", "2", "--limit", "10",
                      "--assume-technologies", *EARLY])
    assert rc == 0
    rep = json.loads(buf.getvalue())
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False
    assert rep["technologies"]["status"] == "APPROXIMATED"
    assert set(EARLY) <= set(rep["technologies"]["value"]) | set((rep["assumed_technologies"] or {}).get("value", []))
    assert rep["searched_chassis"] == ["light_tank_chassis_0"] and len(rep["designs"]) == 2
    with open_pinned() as zf:
        other = td.build_report(zf, "GER", "1936.6.1", role="light", top=1, limit=5, assume=EARLY)
    assert other["tag"] == "GER" and other["searched_chassis"] == ["light_tank_chassis_0"]


def test_cli_bad_role_exits_2():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = td.main(["--tag", "ROM", "--date", "1936.6.1", "--role", "zeppelin"])
    assert rc == 2 and json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"
