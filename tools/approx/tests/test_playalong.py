"""Focused regressions for the dated playalong checklist (X045, force_for_date --checklist, PLANNING_APPROXIMATION).

Expectations are structural properties and equality with the stage outputs the checklist cites; nothing here is a
golden or exactness evidence."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import force_for_date as ffd
from tools.approx import playalong as pa
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_schedule import date_to_day

ASSUME = ["basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light", "basic_battery", "basic_torpedo",
          "gwtank_chassis", "basic_medium_tank_chassis", "engine_tech_1", "armor_tech_1"]
KW = dict(assume=ASSUME, tank_roles=["light"], top=1, tank_limit=10, division_limit=30, air_limit=50,
          ship_limit=20, max_hulls=1, targets=["infantry_weapons2"], checklist=True)
WAR = "1939.9.1"


@pytest.fixture(scope="module")
def rep():
    with open_pinned(None) as zf:
        return ffd.build_report(zf, "ROM", WAR, **KW)


def test_checklist_present_and_design_availability_implied(rep):
    c = rep["checklist"]
    assert c["schema"] == pa.SCHEMA and c["classification"] == "PLANNING_APPROXIMATION"
    assert c["exactness_evidence"] is False and "design_availability" in rep and c["actions"]
    cats = {a["category"] for a in c["actions"]}
    assert {"construction", "research", "production", "expected_force"} <= cats


def test_without_flag_no_checklist():
    with open_pinned(None) as zf:
        kw = {k: v for k, v in KW.items() if k != "checklist"}
        r = ffd.build_report(zf, "ROM", WAR, **kw)
    assert "checklist" not in r and "design_availability" not in r


def test_actions_chronological_and_undated_last(rep):
    acts = rep["checklist"]["actions"]
    days = [date_to_day(a["date"]) for a in acts if a["date"] is not None]
    assert days == sorted(days)
    undated = [i for i, a in enumerate(acts) if a["date"] is None]
    assert undated == list(range(len(acts) - len(undated), len(acts)))
    assert all(a["date_status"] == "UNRESOLVED" for a in acts if a["date"] is None)


def test_every_action_has_stage_trust_and_tag(rep):
    table = ffd.trust_status()
    for a in rep["checklist"]["actions"]:
        assert a["stage"] in rep["stages"] and a["tool"] == rep["stages"][a["stage"]]["tool"]
        assert a["trust_status"] == rep["stages"][a["stage"]]["trust_status"]
        assert a["trust_status"].split()[0] in ("TRUSTED", "EXPERIMENTAL")
        assert a["status"] in ("SOURCE_DERIVED", "APPROXIMATED", "UNRESOLVED")
        assert a["legality"] == "UNRESOLVED"  # no action is claimed legal


def test_consistent_with_stage_outputs(rep):
    acts = rep["checklist"]["actions"]
    comp = [a["date"] for a in acts if a["category"] == "construction" and a["action"].startswith("Expect")]
    assert comp == [e["date"] for e in rep["construction"]["completions"]]
    joins = [a["date"] for a in acts if a["category"] == "production" and a["action"].startswith("Assign")]
    assert joins == [pa.day_to_date(date_to_day(e["date"]) + 1) for e in rep["construction"]["completions"]
                     if e["type"] == "arms_factory"]
    lines = {a["details"]["equipment"] for a in acts if a["action"].startswith("Create a ")}
    assert lines == {ln["equipment"] for ln in rep["production"]["lines"] if ln["share"]["value"] > 0}
    tech = rep["technologies"]["per_technology"]["infantry_weapons2"]
    r = [a for a in acts if a["category"] == "research"]
    assert [a["details"]["technology"] for a in r] == ["infantry_weapons2"]
    assert r[0]["date"] == tech["start_lower"] <= tech["complete_lower"]
    d = [a for a in acts if a["category"] == "design"]
    assert len(d) == len(rep["design_availability"]["designs"])
    last = acts[[a["category"] for a in acts].index("expected_force")]
    assert last["date"] == WAR and last["details"]["production_lines"] == rep["summary"]["production_lines"]


def test_civ_first_until_has_switch_action():
    with open_pinned(None) as zf:
        kw = {k: v for k, v in KW.items() if k != "targets"}
        r = ffd.build_report(zf, "ROM", WAR, construction_policy=["civ-first-until", "1937.1.1"], **kw)
    sw = [a for a in r["checklist"]["actions"] if a["action"].startswith("Switch construction")]
    assert [a["date"] for a in sw] == ["1937.1.1"]


def test_json_round_trip_and_renderers(rep):
    assert json.loads(json.dumps(rep["checklist"], default=str)) == json.loads(json.dumps(rep["checklist"],
                                                                                          default=str))
    md = ffd.render_markdown(rep)
    assert "## Dated checklist (PLANNING_APPROXIMATION)" in md and "Expected force on the war date" in md
    assert "Dated checklist" in ffd.render_text(rep)


def test_checklist_requires_design_availability(rep):
    r = {k: v for k, v in rep.items() if k != "design_availability"}
    with pytest.raises(ValueError):
        pa.build_checklist(r)


def test_cli_checklist_json():
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = ffd.main(["--tag", "ROM", "--war-date", "1938.1.1", "--checklist", "--format", "json",
                         "--assume-technologies", *ASSUME, "--tank-roles", "light", "--top", "1",
                         "--tank-limit", "10", "--division-limit", "30", "--air-limit", "50", "--ship-limit", "20"])
    assert code == 0
    out = json.loads(buf.getvalue())
    assert out["checklist"]["war_date"] == "1938.1.1" and out["checklist"]["actions"]
