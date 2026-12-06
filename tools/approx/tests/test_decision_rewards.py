"""Regressions for decision costs and opt-in decision rewards (X077; real pinned zip, one labelled synthetic decision)."""
import json
import re

import pytest

from tools.approx import decision_rewards as dr
from tools.approx import force_for_date as ffd
from tools.approx.clausewitz import open_pinned, parse_text, read_member
from tools.approx.construction_plan import parse_policy
from tools.approx.opening_plan import build_opening_plan, main as opening_main

LAW = "low_economic_mobilisation"
# SYNTHETIC test decision (not game data): an unconditional instant factory in a state BUL owns at the 1936 start,
# used only to exercise the application path because no real decision has such an unconditional reward.
SYNTHETIC = """
test_actions = {
  BUL_synthetic_factory_decision = {
    allowed = { original_tag = BUL }
    cost = 10
    days_re_enable = 30
    complete_effect = {
      add_political_power = 5
      211 = { add_building_construction = { type = arms_factory level = 2 instant_build = yes } }
    }
  }
}
"""


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


@pytest.fixture
def synthetic(monkeypatch):
    real = dr.load_decisions
    block, _ = parse_text(SYNTHETIC)
    extra = {}
    for cat in block:
        for d in cat["value"]:
            extra[d["key"]] = {"id": d["key"], "file": "SYNTHETIC", "line": d["line"], "category": cat["key"],
                               "allowed_tags": ["BUL"], "block": d["value"]}
    monkeypatch.setattr(dr, "load_decisions", lambda z: {**real(z), **extra})
    return "BUL_synthetic_factory_decision"


def _source_block(zf, row):
    """Independent re-read: the decision's text in its file, from its line to the next line starting a decision."""
    lines = read_member(zf, row["file"]).splitlines()
    i = row["line"] - 1
    j = i + 1
    while j < len(lines) and not re.match(r"\t[A-Za-z0-9_]+\s*=\s*\{", lines[j]):
        j += 1
    return "\n".join(lines[i:j])


@pytest.mark.parametrize("tag,decision,cost,kind,needle", [
    ("ENG", "ENG_operation_valentine", 25, "add_building_construction", "air_base"),
    ("BUL", "rename_guapore_to_rondonia_decision", 50, "add_extra_state_shared_building_slots",
     "add_extra_state_shared_building_slots"),
    ("ROM", "rename_guapore_to_rondonia_decision", 50, "add_extra_state_shared_building_slots",
     "add_extra_state_shared_building_slots"),
])
def test_cost_and_building_effect_match_source_text(zf, tag, decision, cost, kind, needle):
    row = dr.decision_rewards(zf, tag, [decision])["decisions"][0]
    text = _source_block(zf, row)
    assert re.search(rf"\bcost\s*=\s*{cost}\b", text)
    assert row["cost"]["cost"] == {"value": cost, "status": "SOURCE_DERIVED", "note": "political power as written (`cost`)"}
    effect = [r for r in row["complete_effect"] if r["kind"] == kind]
    assert effect and needle in text
    lines = read_member(zf, row["file"]).splitlines()
    for r in effect:  # each effect is traced to the line that holds it
        assert kind in lines[r["line"] - 1]


def test_reachability_is_lexical_and_unreachable_decisions_fail_closed(zf):
    assert "ENG_operation_valentine" in {d["decision"] for d in dr.decision_rewards(zf, "ENG")["decisions"]}
    assert "ENG_operation_valentine" not in {d["decision"] for d in dr.decision_rewards(zf, "BUL")["decisions"]}
    with pytest.raises(dr.DecisionError, match="UNKNOWN_DECISION"):
        dr.decision_rewards(zf, "BUL", ["ENG_operation_valentine"])
    assert dr.main(["--tag", "BUL", "--decision", "NOT_A_DECISION"]) == 2
    assert dr.main(["--tag", "ENG", "--decision", "ENG_operation_valentine"]) == 0


def test_non_literal_cost_is_unresolved_not_zero(zf):
    row = dr.decision_rewards(zf, "ENG", ["ENG_request_trade_union_support_for_new_factories"])["decisions"][0]
    assert row["cost"]["cost"]["status"] == "UNRESOLVED"
    assert isinstance(row["cost"]["cost"]["value"], str)


def test_selection_is_validated_and_never_automatic(zf):
    assert dr.parse_selection(["A@1936.3.1"]) == [("A", "1936.3.1")]
    for bad in ("A", "A@", "@1936.3.1", "A@not-a-date"):
        with pytest.raises(dr.DecisionError):
            dr.parse_selection([bad])
    with pytest.raises(dr.DecisionError, match="DUPLICATE"):
        dr.parse_selection(["A@1936.3.1", "A@1936.4.1"])
    with pytest.raises(dr.DecisionError, match="OUT_OF_RANGE"):
        dr.select(zf, "ENG", ["ENG_operation_valentine@1935.1.1"], "1936.1.1", "1938.12.31")
    plain = build_opening_plan(zf, "BUL", "branch:communism")
    assert "decision_rewards" not in plain


def test_synthetic_factory_decision_gives_pointwise_larger_or_equal_series(zf, synthetic):
    args = (zf, "BUL", "branch:communism", [], parse_policy("mil-only"))
    with_d = build_opening_plan(*args, decisions=[f"{synthetic}@1936.6.1"])
    without = build_opening_plan(*args)
    a, b = with_d["construction"]["monthly"]["value"], without["construction"]["monthly"]["value"]
    for x, y in zip(a, b):
        assert x["civilian_factories"] >= y["civilian_factories"] and x["military_factories"] >= y["military_factories"]
    assert any(x["military_factories"] > y["military_factories"] for x, y in zip(a, b))
    sec = with_d["decision_rewards"]
    assert any(r["kind"] == "add_building_construction" and r["decision"] and r["date"] == "1936.6.1"
               for r in sec["applied"])
    assert sec["unresolved"] and sec["pp_cost_handling"]["value"].startswith("no PP pool")
    # focus rewards of the route are unchanged by the decision
    assert with_d["focus_rewards"]["applied"] == without["focus_rewards"]["applied"]
    assert all("decision" not in r for r in with_d["focus_rewards"]["applied"] + with_d["focus_rewards"]["skipped"])


def test_decision_applies_with_no_focus_rewards_and_costs_pp_from_pool(zf, synthetic):
    rep = build_opening_plan(zf, "BUL", "branch:communism", [], parse_policy("mil-only"), apply_rewards=False,
                             decisions=[f"{synthetic}@1936.6.1"], target_laws=[LAW])
    assert "focus_rewards" not in rep and rep["decision_rewards"]["applied"]
    pp = rep["laws"]["focus_political_power"]
    day = {r["kind"]: r["amount"] for r in pp}
    assert day == {"decision_cost": -10, "decision_reward": 5}
    assert rep["decision_rewards"]["pp_cost_handling"]["value"] == "deducted from the PP pool"
    free = build_opening_plan(zf, "BUL", "branch:communism", [], parse_policy("mil-only"), apply_rewards=False,
                              target_laws=[LAW])
    assert rep["laws"]["adopted"]["value"][0]["date"] >= free["laws"]["adopted"]["value"][0]["date"]


def test_unowned_state_and_non_instant_effects_are_skipped_with_reasons(zf):
    rep = build_opening_plan(zf, "ENG", _first_goal(zf, "ENG"), [], parse_policy("mil-only"),
                             decisions=["ENG_operation_valentine@1936.6.1"])
    sec = rep["decision_rewards"]
    assert not sec["applied"]
    assert {x for r in sec["skipped"] for x in r["reasons"]} == {"STATE_NOT_OWNED_AT_START"}


def _first_goal(zf, tag):
    from tools.approx.focus_branch import branch_report
    from tools.approx.focus_index import build_index
    for ideology in ("democratic", "fascism", "communism", "neutrality"):
        rep = branch_report(build_index(zf, keep_raw=True), zf, tag, ideology, None)
        if rep["status"] == "ROUTE":
            return f"branch:{ideology}"
    raise AssertionError("no routable branch")


def test_opening_plan_and_force_for_date_exit_2_on_unknown_decision(capsys):
    assert opening_main(["--tag", "BUL", "--goal", "branch:communism", "--decisions", "NOPE@1936.3.1",
                         "--format", "json"]) == 2
    assert "UNKNOWN_DECISION" in capsys.readouterr().out
    assert ffd.main(["--tag", "BUL", "--war-date", "1938.1.1", "--decisions", "NOPE@1936.3.1"]) == 2
    assert "UNKNOWN_DECISION" in capsys.readouterr().out
    assert ffd.main(["--tag", "BUL", "--war-date", "1938.1.1", "--decisions", "NOPE@1936.3.1",
                     "--war-date-sweep", "1938.1.1,1939.1.1"]) == 2


def test_without_decisions_output_is_byte_equal(zf):
    args = (zf, "BUL", "branch:communism", ["advanced_machine_tools"], parse_policy("mil-only"))
    assert json.dumps(build_opening_plan(*args)) == json.dumps(build_opening_plan(*args, decisions=()))
    a = ffd.build_report(zf, "BUL", "1938.1.1", goal="branch:communism")
    b = ffd.build_report(zf, "BUL", "1938.1.1", goal="branch:communism", decisions=[])
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True) and "decisions" not in a


def test_force_for_date_applies_selected_decision_and_rejects_save(zf, synthetic):
    base = ffd.build_report(zf, "BUL", "1938.1.1")
    got = ffd.build_report(zf, "BUL", "1938.1.1", decisions=[f"{synthetic}@1936.6.1"])
    assert got["decisions"]["applied"] and "decisions" not in base
    a, b = got["construction"]["monthly"]["value"], base["construction"]["monthly"]["value"]
    assert all(x["military_factories"] >= y["military_factories"] and x["civilian_factories"] >= y["civilian_factories"]
               for x, y in zip(a, b))
    assert any(x["military_factories"] > y["military_factories"] for x, y in zip(a, b))
    with pytest.raises(ffd.ForceForDateError, match="--save"):
        ffd.build_report(zf, "BUL", "1938.1.1", decisions=[f"{synthetic}@1936.6.1"], save_start=object())
