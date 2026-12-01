"""Focused regressions for X035: field-a-force objective (PLANNING_APPROXIMATION).

Template needs are re-read independently from common/units, the recruitable factor from the law idea in
common/ideas, and divisions fielded is checked to be the minimum of the equipment and manpower limits.
Nothing here is exactness evidence.
"""
import io
import json
import math
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import manpower_check as mc
from tools.approx import production_plan as pp
from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.division_eval import load_template_arg

TAG, WAR = "ROM", "1937.1.1"
ALLOC = {"infantry_equipment_1": 0.6, "artillery_equipment_1": 0.2, "support_equipment_1": 0.2}


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


@pytest.fixture(scope="module")
def units(zf):
    return mc.read_units(zf)


def _raw_sub_unit(zf, file_line):
    """Independent re-read of a sub-unit block: manpower and need counts by regex on the raw file text."""
    name, line = file_line.rsplit(":", 1)
    lines = read_member(zf, name).splitlines()[int(line) - 1:]
    depth, body = 0, []
    for ln in lines:
        code = ln.split("#", 1)[0]
        body.append(code)
        depth += code.count("{") - code.count("}")
        if depth == 0 and "{" in "".join(body):
            break
    text = "\n".join(body)
    mp = float(re.search(r"\bmanpower\s*=\s*([\d.]+)", text).group(1))
    need = {}
    for blk in re.findall(r"\bneed\s*=\s*\{([^}]*)\}", text):
        for k, v in re.findall(r"(\w+)\s*=\s*([\d.]+)", blk):
            need[k] = need.get(k, 0) + float(v)
    return mp, need


@pytest.mark.parametrize("example", ["infantry_10", "infantry_7_2", "infantry_9_1"])
def test_template_needs_equal_sum_over_battalions(zf, units, example):
    data = load_template_arg(example)
    needs = mc.template_needs(data, units)
    counts = dict(data["line"])
    for s in data["support"]:
        counts[s] = counts.get(s, 0) + 1
    exp_eq, exp_mp = {}, 0.0
    for sub, n in counts.items():
        mp, need = _raw_sub_unit(zf, units[sub]["file_line"])
        exp_mp += n * mp
        for k, v in need.items():
            exp_eq[k] = exp_eq.get(k, 0) + n * v
    assert needs["manpower"]["value"] == exp_mp and needs["manpower"]["status"] == "SOURCE_DERIVED"
    assert needs["equipment"]["value"] == exp_eq and needs["equipment"]["status"] == "SOURCE_DERIVED"


def test_infantry_battalion_reread(zf, units):
    u = units["infantry"]
    assert u["file_line"].startswith("common/units/infantry.txt:")
    assert (u["manpower"], u["need"]) == _raw_sub_unit(zf, u["file_line"])


def test_recruitable_factor_reread_from_law_idea(zf):
    law, status, _ = mc.mobilization_law(zf, TAG)
    factor, src = mc.law_factor(zf, law)
    name, line = src.rsplit(":", 1)
    text = "\n".join(read_member(zf, name).splitlines()[int(line) - 1:])
    m = re.search(r"modifier\s*=\s*\{[^}]*?\bconscription\s*=\s*([\d.]+)", text)
    assert law in read_member(zf, name).splitlines()[int(line) - 1]
    assert factor == float(m.group(1))
    lim = mc.manpower_limit(zf, TAG, 10000.0)
    assert lim["recruitable_factor"]["value"] == factor
    assert lim["recruitable_manpower"]["value"] == pytest.approx(lim["state_manpower"]["value"] * factor)
    assert lim["divisions_supported"]["value"] == math.floor(lim["recruitable_manpower"]["value"] / 10000.0 + 1e-9)


def test_save_ideas_select_law(zf):
    law, status, _ = mc.mobilization_law(zf, TAG, ["neutrality_idea", "extensive_conscription", "civilian_economy"])
    assert (law, status) == ("extensive_conscription", "SOURCE_DERIVED")
    with pytest.raises(mc.ManpowerCheckError):
        mc.mobilization_law(zf, TAG, ["neutrality_idea"])


def test_fail_closed(zf, units):
    with pytest.raises(mc.ManpowerCheckError):
        mc.template_needs({"line": {"no_such_sub_unit": 1}, "support": []}, units)
    with pytest.raises(mc.ManpowerCheckError):
        mc.template_needs({"schema_version": 1, "regiments": []}, units)
    with pytest.raises(mc.ManpowerCheckError):
        mc.law_factor(zf, "no_such_law")


@pytest.fixture(scope="module")
def plan(zf):
    return pp.build_report(zf, TAG, WAR, dict(ALLOC))


def test_fielded_is_min_of_equipment_and_manpower(zf, plan):
    f = pp.field_force(zf, TAG, plan, load_template_arg("infantry_7_2"))
    per = f["equipment_limit"]["value"]
    units_by_eq = {ln["equipment"]: ln["units"]["value"] for ln in plan["lines"]}
    for r in per:
        produced = sum(v for k, v in units_by_eq.items() if k.rsplit("_", 1)[0] == r["archetype"])
        assert r["produced_units"] == produced
        assert r["divisions"] == math.floor(produced / r["need_per_division"] + 1e-9)
    eq = min(r["divisions"] for r in per)
    assert f["divisions_equipped"]["value"] == eq
    assert f["divisions_fielded"]["value"] == min(eq, f["divisions_manned"]["value"])
    assert f["divisions_fielded"]["status"] == "APPROXIMATED"


def test_unproduced_archetype_gives_zero(zf):
    rep = pp.build_report(zf, TAG, WAR, {"infantry_equipment_1": 1.0})
    f = pp.field_force(zf, TAG, rep, load_template_arg("infantry_7_2"))
    assert f["divisions_equipped"]["value"] == 0 and f["divisions_fielded"]["value"] == 0
    assert any("stockpile" in u["value"] for u in f["unresolved"])


def test_cli_field(capsys):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = pp.main(["--tag", TAG, "--war-date", WAR, "--allocation", json.dumps(ALLOC), "--field", "infantry_9_1",
                      "--format", "json"])
    assert rc == 0
    rep = json.loads(buf.getvalue())
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False
    assert rep["field"]["divisions_fielded"]["value"] is not None
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = pp.main(["--tag", TAG, "--war-date", WAR, "--allocation", json.dumps(ALLOC), "--field", "nope"])
    assert rc == 2 and "FAILED_CLOSED" in buf.getvalue()


def test_manpower_check_cli():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = mc.main(["--tag", TAG, "--template", "infantry_10", "--format", "json"])
    assert rc == 0
    rep = json.loads(buf.getvalue())
    assert rep["schema"] == "manpower_check/1" and rep["exactness_evidence"] is False
    assert rep["manpower_limit"]["recruitable_manpower"]["status"] == "APPROXIMATED"
