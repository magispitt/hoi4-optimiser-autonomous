"""Focused regressions for X086: division training time (PLANNING_APPROXIMATION).

Training days are re-read independently from common/units by regex; ready divisions are checked never to exceed
equipped or fielded divisions; a war date within the training time of the start gives zero ready new divisions.
Nothing here is exactness evidence.
"""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import force_for_date as ffd
from tools.approx import manpower_check as mc
from tools.approx import production_plan as pp
from tools.approx import training as trn
from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.division_eval import load_template_arg

TAG = "ROM"
ALLOC = {"infantry_equipment_1": 0.6, "artillery_equipment_1": 0.2, "support_equipment_1": 0.2}


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


def _raw_training_time(zf, file_line):
    name, line = file_line.rsplit(":", 1)
    depth, body = 0, []
    for ln in read_member(zf, name).splitlines()[int(line) - 1:]:
        code = ln.split("#", 1)[0]
        body.append(code)
        depth += code.count("{") - code.count("}")
        if depth == 0 and "{" in "".join(body):
            break
    return float(re.search(r"\btraining_time\s*=\s*([\d.]+)", "\n".join(body)).group(1))


@pytest.mark.parametrize("example", ["infantry_10", "infantry_7_2", "infantry_9_1"])
def test_training_days_equal_independent_reread(zf, example):
    data = load_template_arg(example)
    tr = trn.template_training(zf, data)
    rows = tr["sub_units"]["value"]
    assert tr["sub_units"]["status"] == "SOURCE_DERIVED"
    for r in rows:
        assert r["training_time"] == _raw_training_time(zf, r["file_line"])
    assert tr["division_training_days"]["value"] == max(_raw_training_time(zf, r["file_line"]) for r in rows)
    assert tr["division_training_days"]["status"] == "APPROXIMATED"


def test_defines_cited_with_lines(zf):
    d = trn.read_defines(zf)
    text = read_member(zf, trn.DEFINES).splitlines()
    for key, v in d.items():
        assert v["status"] == "SOURCE_DERIVED"
        line = int(v["note"].rsplit(":", 1)[1])
        assert re.match(rf"\s*{key}\s*=", text[line - 1])


def test_missing_sub_unit_fails_closed(zf):
    with pytest.raises(trn.TrainingError):
        trn.template_training(zf, {"name": "x", "line": {"no_such_unit": 1}, "support": []})


def _field(zf, date):
    rep = pp.build_report(zf, TAG, date, ALLOC)
    return pp.field_force(zf, TAG, rep, load_template_arg("infantry_7_2"))


def test_ready_never_exceeds_equipped(zf):
    tpl = load_template_arg("infantry_7_2")
    for war in ("1937.1.1", "1938.1.1", "1939.1.1"):
        now = _field(zf, war)
        sec = trn.build(zf, tpl, war, "1936.1.1", now, lambda d: _field(zf, d))
        ready = sec["divisions_ready"]["value"]
        assert 0 <= ready <= sec["divisions_fielded"]["value"] <= sec["divisions_equipped"]["value"]
        assert sec["divisions_ready"]["status"] == "APPROXIMATED"
        # independent: ready equals the fielded count evaluated at war date minus training days
        assert ready == _field(zf, sec["training_start_deadline"]["value"])["divisions_fielded"]["value"]
    assert sec["exactness_evidence"] is False


def test_war_date_inside_training_time_gives_zero_ready(zf):
    tpl = load_template_arg("infantry_7_2")
    war = "1936.3.1"  # 60 days after the start, training takes 120
    now = _field(zf, war)

    def boom(d):
        raise AssertionError("no earlier evaluation expected")
    sec = trn.build(zf, tpl, war, "1936.1.1", now, boom)
    assert sec["divisions_ready"]["value"] == 0


def test_cli_production_plan_training(zf):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = pp.main(["--tag", TAG, "--war-date", "1939.1.1", "--allocation", json.dumps(ALLOC),
                      "--field", "infantry_7_2", "--training", "--format", "json"])
    assert rc == 0
    sec = json.loads(buf.getvalue())["field"]["training"]
    assert sec["training_days"]["value"] == 120
    assert sec["divisions_ready"]["value"] <= sec["divisions_equipped"]["value"]


def test_training_needs_field(zf):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = pp.main(["--tag", TAG, "--war-date", "1939.1.1", "--allocation", json.dumps(ALLOC), "--training"])
    assert rc == 2 and "FAILED_CLOSED" in buf.getvalue()


def test_cli_force_for_date_training():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ffd.main(["--tag", TAG, "--war-date", "1939.1.1", "--field", "infantry_7_2", "--training",
                       "--format", "json"])
    assert rc == 0
    rep = json.loads(buf.getvalue())
    t = rep["training"]
    assert t["divisions_ready"]["value"] <= t["divisions_equipped"]["value"]
    assert rep["stages"]["training"]["trust_status"].startswith("EXPERIMENTAL")


def test_force_for_date_field_without_training_still_rejected():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ffd.main(["--tag", TAG, "--war-date", "1939.1.1", "--field", "infantry_7_2"])
    assert rc == 2


def _day_zero_field(stock_units, manned=5, fielded=1):
    """Synthetic X035 section: one archetype, need 100 per division, no dependence on game files."""
    return {"equipment_limit": {"value": [{"archetype": "infantry_equipment", "need_per_division": 100,
                                           "produced_units": 100, "stockpile_units": stock_units}]},
            "divisions_equipped": {"value": fielded}, "divisions_manned": {"value": manned},
            "divisions_fielded": {"value": fielded}}


def test_division_ready_at_setup_counts_exactly_at_start_plus_training_days(zf):
    """M016: equipped and manned on day zero with 60 training days: 0 ready at start+59, 1 at start+60."""
    times = {"m016_unit": {"training_time": 60.0, "file_line": "synthetic:1"}}
    tpl = {"name": "m016", "line": {"m016_unit": 1}, "support": []}
    start = trn.date_to_day("1936.1.1")

    def no_call(date):
        raise AssertionError("there is no production plan to evaluate on or before the start date")
    for offset, ready in ((59, 0), (60, 1)):
        war = trn.day_to_date(start + offset)
        sec = trn.build(zf, tpl, war, "1936.1.1", _day_zero_field(100), no_call, times=times, defines={})
        assert sec["divisions_ready"]["value"] == ready, offset
        assert sec["earliest_ready_date"]["value"] == trn.day_to_date(start + 60)
    # nothing in the stockpile: nothing is ready on the day-zero boundary, though one is fielded by the war date
    war = trn.day_to_date(start + 60)
    sec = trn.build(zf, tpl, war, "1936.1.1", _day_zero_field(0), no_call, times=times, defines={})
    assert sec["divisions_ready"]["value"] == 0
    # one day later the earlier plan is evaluated as before
    seen = []
    sec = trn.build(zf, tpl, trn.day_to_date(start + 61), "1936.1.1", _day_zero_field(100),
                    lambda d: seen.append(d) or _day_zero_field(100), times=times, defines={})
    assert seen == [trn.day_to_date(start + 1)] and sec["divisions_ready"]["value"] == 1


def test_day_zero_readiness_from_the_real_start_stockpile(zf):
    """M016 on real data: Sweden's start rifle stockpile supplies divisions that are ready on start + training days."""
    tpl = load_template_arg("infantry_10")
    days = int(trn.template_training(zf, tpl)["division_training_days"]["value"])
    war = trn.day_to_date(trn.date_to_day("1936.1.1") + days)
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = pp.main(["--tag", "SWE", "--war-date", war, "--allocation", json.dumps({"infantry_equipment_1": 1.0}),
                      "--field", "infantry_10", "--training", "--format", "json"])
    assert rc == 0, buf.getvalue()
    field = json.loads(buf.getvalue())["field"]
    sec = field["training"]
    expected = min(min(r.get("stockpile_units", 0) // r["need_per_division"]
                       for r in field["equipment_limit"]["value"]), field["divisions_manned"]["value"])
    assert sec["training_start_deadline"]["value"] == "1936.1.1"
    assert sec["divisions_ready"]["value"] == min(expected, field["divisions_fielded"]["value"])
    assert sec["divisions_ready"]["value"] > 0
