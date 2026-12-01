"""Focused regressions for X033: start production modifiers in production_plan (PLANNING_APPROXIMATION)."""
import io
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import production_plan as pp
from tools.approx.clausewitz import open_pinned
from tools.approx.production_check import build_check

KEYS = set(pp.PRODUCTION_KEYS)
INF = {"infantry_equipment_1": 1.0}


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


def _block_at(zf, file_line):
    """Independent re-read: the brace block opened on the cited line, comments stripped."""
    name, line = file_line.rsplit(":", 1)
    text = zf.read(name).decode("utf-8-sig")
    lines = [ln.split("#")[0] for ln in text.splitlines()]
    out, depth, started = [], 0, False
    for ln in lines[int(line) - 1:]:
        out.append(ln)
        depth += ln.count("{") - ln.count("}")
        started = started or "{" in ln
        if started and depth <= 0:
            break
    return "\n".join(out)


def _assert_reread(zf, contributions):
    assert contributions
    for c in contributions:
        block = _block_at(zf, c["file_line"])
        assert re.search(r"\b" + re.escape(c["source"]) + r"\s*=\s*\{", block.splitlines()[0])
        vals = [float(v) for v in re.findall(r"\b" + c["key"] + r"\s*=\s*(-?[\d.]+)", block)]
        assert c["value"] in vals, (c, vals)


def test_start_idea_modifiers_reread_from_source(zf):
    rep = pp.build_report(zf, "ROM", "1937.1.1", INF, ["none"])
    pm = rep["inputs"]["production_modifiers"]
    assert pm["applied"] is True
    _assert_reread(zf, pm["contributions"])
    assert {c["key"] for c in pm["contributions"]} <= KEYS
    s = pm["sums"]["value"]
    assert pm["military_output_multiplier"]["value"] == pytest.approx(1 + s["industrial_capacity_factory"])
    assert pm["naval_output_multiplier"]["value"] == pytest.approx(1 + s["industrial_capacity_dockyard"])
    # ROM's trade law is a category default (APPROXIMATED), so its contributions are APPROXIMATED
    assert all(c["status"] == "APPROXIMATED" for c in pm["contributions"])


def test_technology_modifiers_reread_from_source(zf):
    res = pp.resolve_production_modifiers(zf, [], ["basic_machine_tools", "concentrated_industry"])
    _assert_reread(zf, res["contributions"])
    assert {c["status"] for c in res["contributions"]} == {"SOURCE_DERIVED"}
    assert res["sums"]["production_factory_max_efficiency_factor"] == pytest.approx(0.1)
    assert res["sums"]["industrial_capacity_factory"] == pytest.approx(0.15)
    assert res["sums"]["industrial_capacity_dockyard"] == pytest.approx(0.1)


def test_unknown_start_row_is_unresolved_not_zeroed(zf):
    res = pp.resolve_production_modifiers(zf, [("no_such_idea_x033", "SOURCE_DERIVED")], ["no_such_tech_x033"])
    assert res["contributions"] == []
    assert res["unresolved"][0]["status"] == "UNRESOLVED"
    assert set(res["unresolved"][0]["value"]) == {"no_such_idea_x033", "no_such_tech_x033"}


def test_tag_without_modifiers_reproduces_pre_change_output(zf, monkeypatch):
    before = pp.build_report(zf, "ROM", "1937.1.1", INF, ["none"], naval_allocation={"ship_hull_light_2": 1.0},
                             apply_modifiers=False)
    monkeypatch.setattr(pp, "start_modifier_inputs", lambda z, tag: ([], []))
    after = pp.build_report(zf, "ROM", "1937.1.1", INF, ["none"], naval_allocation={"ship_hull_light_2": 1.0})
    assert after["inputs"]["production_modifiers"]["contributions"] == []
    assert after["lines"] == before["lines"]
    for k in ("efficiency_cap", "start_efficiency", "efficiency_rate", "factory_speed_mil", "factory_speed_nav"):
        assert after["inputs"][k]["value"] == before["inputs"][k]["value"]
        assert after["inputs"][k]["status"] == before["inputs"][k]["status"]
    pm = after["inputs"]["production_modifiers"]
    assert pm["military_output_multiplier"]["value"] == 1 and pm["naval_output_multiplier"]["value"] == 1


def test_modified_report_equals_pure_simulation_with_modified_inputs(zf):
    rep = pp.build_report(zf, "ROM", "1937.1.1", INF, ["none"])
    pm = rep["inputs"]["production_modifiers"]
    mil = rep["inputs"]["military_factories"]["value"]["start_military_factories"]
    res, _ = pp.simulate_lines([mil] * rep["days_produced"], {"x": 1.0}, {"x": 0.5},
                               speed=3.5 * pm["military_output_multiplier"]["value"],
                               start_eff=rep["inputs"]["start_efficiency"]["value"],
                               cap_eff=rep["inputs"]["efficiency_cap"]["value"],
                               rate=pm["effective_efficiency_rate"]["value"], line_cap=150)
    assert rep["lines"][0]["units"]["value"] == int(res["x"]["units"] + 1e-9)
    plain = pp.build_report(zf, "ROM", "1937.1.1", INF, ["none"], apply_modifiers=False)
    assert rep["lines"][0]["units"]["value"] > plain["lines"][0]["units"]["value"]


def test_efficiency_rule_hand_computed(zf, monkeypatch):
    fake = {"sums": {k: 0.0 for k in KEYS}, "contributions": [], "unresolved": []}
    fake["sums"].update(production_factory_max_efficiency_factor=0.1, production_factory_start_efficiency_factor=0.05,
                        production_factory_efficiency_gain_factor=0.5)
    monkeypatch.setattr(pp, "resolve_production_modifiers", lambda z, i, t: fake)
    rep = pp.build_report(zf, "ROM", "1937.1.1", INF, ["none"])
    assert rep["inputs"]["efficiency_cap"]["value"] == pytest.approx(0.6)  # 50/100 + 0.1
    assert rep["inputs"]["start_efficiency"]["value"] == pytest.approx(0.15)  # 10/100 + 0.05
    assert rep["inputs"]["efficiency_cap"]["status"] == "APPROXIMATED"
    pm = rep["inputs"]["production_modifiers"]
    assert pm["effective_efficiency_rate"]["value"] == pytest.approx(rep["inputs"]["efficiency_rate"]["value"] * 1.5)
    fake["sums"]["production_factory_start_efficiency_factor"] = 0.9  # start above cap fails closed
    with pytest.raises(pp.ProductionPlanError):
        pp.build_report(zf, "ROM", "1937.1.1", INF, ["none"])


def test_negative_idea_modifier_lowers_output(zf):
    rep = pp.build_report(zf, "FRA", "1937.1.1", INF, ["none"])
    pm = rep["inputs"]["production_modifiers"]
    _assert_reread(zf, pm["contributions"])
    assert any(c["value"] < 0 and c["source"] == "FRA_inefficient_economy_2" for c in pm["contributions"])
    assert pm["military_output_multiplier"]["value"] == pytest.approx(
        1 + sum(c["value"] for c in pm["contributions"] if c["key"] == "industrial_capacity_factory"))


def test_cli_flag_and_unresolved_list(zf):
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert pp.main(["--tag", "ROM", "--war-date", "1936.3.1", "--allocation", '{"infantry_equipment_1": 1}',
                        "--construction-policy", "none", "--no-start-modifiers"]) == 0
    assert "production modifiers NOT applied" in buf.getvalue()
    rep = pp.build_report(zf, "ROM", "1937.1.1", INF, ["none"])
    assert any("gained after the start" in u["value"] for u in rep["unresolved"] if isinstance(u["value"], str))
    assert any("v0.90 factory-efficiency" in u["value"] for u in rep["unresolved"] if isinstance(u["value"], str))


def test_x023_check_rerun_records_ceiling(zf):
    rep = build_check(zf)
    assert rep["fix_task"] == "1/3" and rep["rerun"].startswith("X033") and rep["exactness_evidence"] is False
    c = rep["checks"]
    assert c["tick"]["result"] == "PASS" and c["line_cap"]["result"] == "PASS"
    assert {"speed", "efficiency_cap", "efficiency_growth"} <= set(rep["contradicted_checks"])
    assert rep["trust_status"] == "EXPERIMENTAL"
    mc = rep["modifier_ceiling"]
    assert mc["status"] == "APPROXIMATED"
    # independent comment-stripped regex sum over common/technologies
    tot = {k: 0.0 for k in KEYS}
    for n in zf.namelist():
        if n.startswith("common/technologies/") and n.endswith(".txt"):
            t = "\n".join(ln.split("#")[0] for ln in zf.read(n).decode("utf-8-sig").splitlines())
            for k, v in re.findall(r"\b(" + "|".join(KEYS) + r")\s*=\s*(-?[\d.]+)", t):
                tot[k] += float(v)
    for k in KEYS:
        assert mc["value"]["technology_sums"][k] == pytest.approx(tot[k])
    pc = mc["value"]["per_check"]
    assert pc["speed"]["naval"]["within_ceiling"] is False
    assert pc["efficiency_growth"]["within_ceiling"] is False
