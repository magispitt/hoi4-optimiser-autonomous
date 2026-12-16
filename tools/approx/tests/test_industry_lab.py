"""Focused regressions for L05a: tools.approx.industry_lab (PLANNING_APPROXIMATION).

No factory or unit count is hard-coded: a policy file must equal the direct construction_plan / production_plan
calls, and unsupported inputs must fail closed."""
import copy
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import construction_plan as cp
from tools.approx import industry_lab as il
from tools.approx import milestone_a_economy as eco
from tools.approx import production_plan as pp
from tools.approx.clausewitz import open_pinned

EXAMPLES = ["ger_allocation_war_1939", "ger_switch_dates_war_1939", "ger_switch_dates_war_1942",
            "rom_switch_dates_war_1941"]
ALLOC = {"infantry_equipment_1": 0.6, "artillery_equipment_1": 0.4}
WAR = "1938.3.15"


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


def _cli(main, argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = main(argv)
    return code, buf.getvalue()


def _sc(policy=None, **kw):
    pol = {"name": "a", "construction": ["civ-first-until", "1937.1.1"], "allocation": ALLOC, **(policy or {})}
    return {"schema": "industry_lab_scenario/1", "tag": "ROM", "war_date": WAR, "policies": [pol], **kw}


def _units(prod):
    return {x["equipment"]: x["units"]["value"] for x in prod["lines"]}


def test_single_policy_equals_the_direct_cli_calls(zf, tmp_path):
    path = tmp_path / "one.json"
    path.write_text(json.dumps(_sc(ranges=False)), encoding="utf-8")
    code, out = _cli(il.main, [str(path), "--format", "json"])
    assert code == 0, out
    rep = json.loads(out)
    at = rep["policies"][0]["at_war_date"]["value"]
    policy = ["civ-first-until", "1937.1.1"]
    code, out = _cli(pp.main, ["--tag", "ROM", "--war-date", WAR, "--allocation", json.dumps(ALLOC),
                               "--construction-policy", *policy, "--format", "json"])
    assert code == 0, out
    prod = json.loads(out)
    assert {e: v["low"] for e, v in at["equipment_units"].items()} == _units(prod)
    assert at["military_factories"]["low"] == prod["inputs"]["military_factories"]["value"][
        "military_factories_at_war_date"]
    assert at["military_ic"]["low"] == pytest.approx(sum(x["ic_produced"]["value"] for x in prod["lines"]))
    code, out = _cli(cp.main, ["--tag", "ROM", "--months", str(pp._months_between("1936.1.1", WAR)),
                               "--policy", *policy, "--format", "json"])
    assert code == 0, out
    direct = [m for m in json.loads(out)["monthly"]["value"] if il.date_to_day(m["date"]) <= il.date_to_day(WAR)]
    got = rep["policies"][0]["monthly"]["value"]
    assert [(m["date"], m["civilian_factories"]["low"], m["military_factories"]["low"]) for m in got] == \
           [(m["date"], m["civilian_factories"], m["military_factories"]) for m in direct]
    assert rep["levels"] == ["low"] and rep["exactness_evidence"] is False


def test_ranges_and_consumer_goods_reach_the_simulators(zf):
    rep = il.build_report(zf, _sc({"consumer_goods": 0.1}))
    at = rep["policies"][0]["at_war_date"]["value"]
    assert rep["policies"][0]["inputs"]["consumer_goods_fraction"]["value"] == 0.1
    table = eco.levels(eco.model_values(zf, "ROM"), eco.calibration_ranges(zf))
    assert rep["parameter_ranges"]["value"] == table and rep["levels"] == list(eco.LEVELS)
    for level in ("low", "high"):
        prod = pp.build_report(zf, "ROM", WAR, ALLOC, ["civ-first-until", "1937.1.1"],
                               economy=eco.variant(table, level), consumer_fraction=0.1)
        assert {e: v[level] for e, v in at["equipment_units"].items()} == _units(prod)
        assert at["military_factories"][level] == prod["inputs"]["military_factories"]["value"][
            "military_factories_at_war_date"]
    law = pp.build_report(zf, "ROM", WAR, ALLOC, ["civ-first-until", "1937.1.1"])
    assert _units(law) != _units(pp.build_report(zf, "ROM", WAR, ALLOC, ["civ-first-until", "1937.1.1"],
                                                 consumer_fraction=0.1))


@pytest.mark.parametrize("change,message", [
    (lambda s: s["policies"][0].update(speed=2), "unsupported key 'speed'"),
    (lambda s: s["policies"][0].update(laws=[]), "law changes"),
    (lambda s: s.update(dlc=1), "unsupported key 'dlc'"),
    (lambda s: s.update(start="1939.1.1"), "start must be"),
    (lambda s: s.update(war_date="1935.1.1"), "war_date"),
    (lambda s: s["policies"].append(copy.deepcopy(s["policies"][0])), "unique"),
    (lambda s: s["policies"][0].pop("allocation"), "allocation"),
    (lambda s: s["policies"][0].update(construction=["none"]), "unknown policy"),
    (lambda s: s["policies"][0].update(allocation={"no_such_equipment": 1.0}), "unknown equipment"),
])
def test_unsupported_inputs_fail_closed(tmp_path, change, message):
    sc = _sc(ranges=False)
    change(sc)
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(sc), encoding="utf-8")
    code, out = _cli(il.main, [str(path)])
    assert code == 2 and message in json.loads(out)["error"], out


def test_committed_switch_date_example_runs_from_its_file():
    assert il.example_names() == EXAMPLES
    for name in EXAMPLES:
        il.validate_scenario(il.load_scenario(name))
    code, out = _cli(il.main, ["ger_switch_dates_war_1939", "--format", "markdown"])
    assert code == 0, out
    for text in ("switch 1937.1", "switch 1938.1", "most military ic", "Factories by month", "## Not modelled"):
        assert text in out
