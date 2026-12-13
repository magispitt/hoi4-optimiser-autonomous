"""M011a/M011c: armor-role division candidates built with specific tank designs (default since M011c;
PLANNING_APPROXIMATION).

Structural regressions on small bounded scenarios against the pinned game files: the design's stats enter the
division, the design id is in the equipment list and is what production plans, a bare modular chassis is rejected,
and ``armor_tank_designs=0`` still
gives the previous chassis-less pool."""
import json

import pytest

from tools.approx import armor_designs as armor
from tools.approx import division_designs as dd
from tools.approx import force_for_date as ffd
from tools.approx import land_force_design as lfd
from tools.approx import land_lab as ll
from tools.approx import production_plan as pp
from tools.approx import tank_designs as td
from tools.approx.clausewitz import open_pinned
from tools.approx.division_eval import unlocked_equipment

# user-asserted technologies (the start technologies of GER hold no tank chassis in this approximation)
ASSUME = ["gwtank_chassis", "basic_light_tank_chassis", "basic_medium_tank_chassis", "engine_tech_1", "armor_tech_1",
          "radio", "motorised_infantry"]
STAT = "soft_attack_per_ic"
KW = dict(tank_roles=["medium"], division_roles=["armor"], top=2, tank_limit=10, division_limit=20, max_support=1,
          assume=ASSUME, division_objective=STAT, tank_objective=STAT)


@pytest.fixture(scope="module")
def land():
    return td._land()


@pytest.fixture(scope="module")
def reports(land):
    with open_pinned(None) as zf:
        return {k: lfd.build_report(zf, "GER", "1939.9.1", land=land, **KW,
                                    **({} if k is None else {"armor_tank_designs": k})) for k in (None, 0, 1)}


def _top(rep):
    return rep["division_templates"]["armor"]["templates"][0]


def test_default_is_one_tank_design(reports):
    # M011c: previously the default was the chassis-less pool; it now needs armor_tank_designs=0
    assert reports[None] == reports[1]


def test_zero_keeps_the_chassis_less_pool(reports, land):
    rep = reports[0]
    techs = rep["technologies"]["assumed"]["value"]
    assert rep["division_templates"]["armor"] == dd.designs_for(techs, 20.0, "armor", None, None, td.DEFAULT_DLCS,
                                                                STAT, 2, 20, 0.0, 1, "date", land)
    assert "armor_tank_designs" not in rep and "tank_design" not in _top(rep)
    assert "tank design tank-" not in lfd.render_text(rep)
    assert any("not inserted into the armor division" in str(u["value"]) for u in rep["unresolved"])


def test_armor_candidates_carry_the_tank_design_id(reports):
    rep = reports[1]
    sec = rep["division_templates"]["armor"]
    used = sec["tank_designs_used"]["value"]
    assert [d["design_id"] for d in used] == [d["design_id"] for d in rep["tank_designs"]["medium"]["designs"][:1]]
    for row in sec["templates"]:
        assert row["tank_design"] == used[0]["design_id"]
        assert used[0]["design_id"] in ffd.template_equipment(row["template"])
    assert rep["armor_tank_designs"]["value"] == {"tank_designs_per_class": 1, "templates_per_pool_limit": 20,
                                                  "ranking_of_designs": STAT}
    assert sec["search_bounds"]["value"]["tank_designs_per_class"] == 1
    assert len(rep["tank_designs"]["medium"]["designs"]) <= KW["top"]
    text = lfd.render_text(rep)
    assert f"armor tank design {used[0]['design_id']}" in text
    assert json.loads(json.dumps(rep)) == rep


def _section(land, design, extra=()):
    techs = json.loads((ll.HERE / "land_scenarios" / "ger_armour_attacks_fra_1941.json").read_text())
    techs = techs["sides"]["mine"]["assume_technologies"] + ["motorised_infantry", "infantry_weapons",
                                                             "gw_artillery", *extra]
    tanks = {"medium": {"designs": [{"design_id": "x", "chassis_id": design["chassis"], "design": design}]}}
    # design_id in the tank row only de-duplicates; the designer's own id is what the template carries
    return armor.armor_section(techs, 20.0, td.DEFAULT_DLCS, tanks, 1, 10, 0.0, 0, land), techs


def _design(gun):
    data = json.loads((ll.HERE / "land_scenarios" / "ger_armour_attacks_fra_1941.json").read_text())
    design = dict(data["sides"]["mine"]["groups"][0]["tank_designs"][0])
    design["modules"] = {**design["modules"], "main_armament_slot": gun}
    design["name"] = gun
    return design


def test_a_templates_soft_attack_changes_with_its_tank_design(land):
    by_gun = {}
    for gun in ("tank_medium_howitzer", "tank_medium_cannon"):
        sec, _ = _section(land, _design(gun))
        by_gun[gun] = {tuple(sorted(r["composition"].items())): r for r in sec["templates"]}
    common = sorted(set(by_gun["tank_medium_howitzer"]) & set(by_gun["tank_medium_cannon"]))
    assert common
    for key in common:
        a, b = by_gun["tank_medium_howitzer"][key], by_gun["tank_medium_cannon"][key]
        assert a["tank_design"] != b["tank_design"]
        assert a["stats"]["soft_attack"] > b["stats"]["soft_attack"]
        assert a["equipment_ic"] != b["equipment_ic"]


def test_a_bare_chassis_fill_is_rejected_and_listed(land):
    mod, _, full = land
    # a heavy chassis is unlocked but no heavy design is given: the by-date rule would field it without a gun
    sec, techs = _section(land, _design("tank_medium_cannon"), extra=["basic_heavy_tank_chassis"])
    chassis = frozenset(mod.TankCatalog.from_compiled(full).chassis)
    bcat = mod.BattalionCatalog.from_compiled(full)
    unlocked, _ = unlocked_equipment(techs, full)
    _, by_date, _ = dd.candidate_pool(mod, bcat, ["heavy_armor"], unlocked)
    assert by_date["heavy_armor"] and set(by_date["heavy_armor"]) <= chassis  # the default rule: a gunless chassis
    cands, _, reasons = dd.candidate_pool(mod, bcat, ["heavy_armor"], unlocked, {}, chassis)
    assert not cands and dd.BARE_CHASSIS in reasons[0]
    assert dd.BARE_CHASSIS in " ".join(str(u["value"]) for u in sec["unresolved"])
    for row in sec["templates"]:
        assert "heavy_armor" not in row["composition"]
        assert not set(ffd.template_equipment(row["template"])) & chassis


def test_no_design_means_no_armor_recommendation(land):
    sec = armor.armor_section([], 20.0, td.DEFAULT_DLCS, {"medium": {"designs": []}}, 1, 5, 0.0, 0, land)
    assert sec["templates"] == [] and sec["tank_designs_excluded"]
    assert any("no chassis-less substitute" in str(u["value"]) for u in sec["unresolved"])


def test_fail_closed_arguments(land):
    with open_pinned(None) as zf:
        for bad, match in ((dict(armor_tank_designs=-1), "positive integer"),
                           (dict(armor_tank_designs=1, division_roles=["infantry"]), "armor division role"),
                           (dict(armor_tank_designs=0, armor_design_templates=5), "only with --armor-tank-designs")):
            with pytest.raises(lfd.LandForceDesignError, match=match):
                lfd.build_report(zf, "GER", "1939.9.1", land=land, **{**KW, **bad})


def test_a_design_line_waits_for_its_last_part():
    design = _design("tank_medium_cannon")
    with open_pinned(None) as zf:
        def tech(t, status, date=None):
            return {"status": status, **({"complete_upper": date} if date else {})}
        from tools.approx import design_techs as dt
        index = dt.unlock_index(zf)
        techs = {e["technology"] for cat, pid in dt.design_parts(design)[1] for e in index[cat].get(pid, [])}
        held = {t: tech(t, "start") for t in techs}
        fn = pp.line_availability(zf, held, "1936.1.1", designs={"d": design})
        assert fn("d")["date"] == "1936.1.1"
        late = sorted(e["technology"] for e in index["module"]["tank_medium_cannon"])
        later = {**held, **{t: tech(t, "scheduled", "1938.5.1") for t in late}}
        assert pp.line_availability(zf, later, "1936.1.1", designs={"d": design})("d")["date"] == "1938.5.1"
        missing = {t: v for t, v in held.items() if t not in late}
        assert pp.line_availability(zf, missing, "1936.1.1", designs={"d": design})("d")["date"] is None


def test_start_tank_technology_under_the_enabled_dlc_gives_the_default_a_design(land):
    """No user-asserted technology: the start's NSB chassis (DLC-gated history block) reach the tank and armor stages
    only, so the default armor recommendation holds a tank design and the infantry role is unchanged."""
    kw = dict(tank_roles=["light"], top=1, tank_limit=5, division_limit=20, max_support=1,
              division_objective=STAT, tank_objective=STAT)
    with open_pinned(None) as zf:
        both = lfd.build_report(zf, "GER", "1939.9.1", land=land, division_roles=["infantry", "armor"], **kw)
        alone = lfd.build_report(zf, "GER", "1939.9.1", land=land, division_roles=["infantry"], **kw)
    techs = both["technologies"]
    added = techs["armor_start_technologies"]["value"]
    assert "gwtank_chassis" in added and not set(added) & set(techs["assumed"]["value"])
    assert techs["assumed"] == alone["technologies"]["assumed"]
    assert both["division_templates"]["infantry"] == alone["division_templates"]["infantry"]
    assert "armor_start_technologies" not in alone["technologies"] and "armor_tank_designs" not in alone
    top = _top(both)
    assert top["tank_design"] in ffd.template_equipment(top["template"])


def test_force_for_date_plans_the_tank_design_by_default(capsys):
    argv = ["--tag", "GER", "--war-date", "1939.9.1", "--tank-roles", "light", "--division-roles", "armor",
            "--division-objective", STAT, "--tank-limit", "5", "--division-limit", "20", "--air-missions", "fighter",
            "--objective", "fieldable", "--grid-step", "0.5", "--format", "json"]
    assert ffd.main(argv) == 0
    rep = json.loads(capsys.readouterr().out)
    design = rep["land"]["division_templates"]["armor"]["templates"][0]["tank_design"]
    assert design in rep["production"]["candidates"]["value"]["candidates"]
    lines = {ln["equipment"]: ln for ln in rep["production"]["lines"]}
    assert lines[design]["units"]["value"] > 0  # the design line is dated by the start's chassis technology


def test_force_for_date_produces_and_fields_the_chosen_design(capsys):
    argv = ["--tag", "GER", "--war-date", "1939.9.1", "--assume-technologies", *ASSUME, "--armor-tank-designs", "1",
            "--tank-roles", "medium", "--division-roles", "armor", "--division-objective", STAT,
            "--tank-limit", "10", "--division-limit", "20", "--air-missions", "fighter", "--objective", "fieldable",
            "--grid-step", "0.5", "--format", "json"]
    assert ffd.main(argv) == 0
    rep = json.loads(capsys.readouterr().out)
    top = rep["land"]["division_templates"]["armor"]["templates"][0]
    design = top["tank_design"]
    assert design in rep["production"]["candidates"]["value"]["candidates"]
    lines = {ln["equipment"]: ln for ln in rep["production"]["lines"]}
    assert lines[design]["units"]["value"] > 0
    row = rep["production"]["design_equipment"][design]
    assert row["archetype"] == "medium_tank_chassis"
    with open_pinned(None) as zf:
        field = pp.field_force(zf, "GER", rep["production"], ffd.template_counts(top["template"]))
    tank = next(r for r in field["equipment_limit"]["value"] if r["archetype"] == "medium_tank_chassis")
    assert tank["produced_units"] == lines[design]["units"]["value"]
