"""Focused regressions for construction_check speed contributors (X041, construction_plan trust fix 3/3,
PLANNING_APPROXIMATION).

Each contributor is re-read from source here (raw text of the pinned game files and the accepted pre-turn
snapshot), independently of the module under test; residuals are recomputed from the frozen evidence."""
import io
import json
import re
from contextlib import redirect_stdout
from decimal import Decimal

import pytest

from tools.approx import construction_plan as cplan
from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.construction_check import (EVIDENCE_PATH, SNAPSHOT_PATH, CheckError, build_check,
                                             load_snapshot, main)


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


@pytest.fixture(scope="module")
def rep(zf):
    return build_check(zf)


@pytest.fixture(scope="module")
def sc(rep):
    return rep["speed_contributors"]


def _raw_block(text, key):
    i = re.search(rf"(?m)^\s*{re.escape(key)}\s*=\s*\{{", text)
    assert i, key
    depth, j = 0, i.end() - 1
    for k in range(j, len(text)):
        depth += {"{": 1, "}": -1}.get(text[k], 0)
        if depth == 0:
            return text[j:k + 1]
    raise AssertionError(key)


def test_snapshot_read_only_inputs():
    raw = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    snap = load_snapshot()
    assert snap["ideas"] == raw["ideas_laws_national_spirits"]["active_idea_ids"]["value"]
    assert len(snap["ideas"]) == 26 == raw["ideas_laws_national_spirits"]["active_idea_count"]
    assert len(snap["technologies"]) == len(raw["technology"]["completed_technologies"]["value"])


def test_contributors_reread_from_source(zf, sc):
    eco = read_member(zf, "common/ideas/_economic.txt")
    assert "production_speed_arms_factory_factor = 0.1" in " ".join(_raw_block(eco, "partial_economic_mobilisation").split())
    assert "production_speed_buildings_factor = 0.1" in " ".join(_raw_block(eco, "export_focus").split())
    ind = read_member(zf, "common/technologies/industry.txt")
    for t in ("construction1", "construction2", "construction3"):
        assert "production_speed_buildings_factor = 0.1" in " ".join(_raw_block(ind, t).split())
    gb = " ".join(_raw_block(read_member(zf, "common/ideas/britain.txt"), "ENG_fortify_the_empire_1").split())
    assert "production_speed_coastal_bunker_factor = 0.05" in gb
    lines = {ln["line_id"]: ln for ln in sc["lines"]}
    arms, bunker = lines[2696], lines[3136]
    for ln in (arms, bunker):
        for c in ln["contributions"]:
            assert c["status"] == "SOURCE_DERIVED" and re.match(r"common/(ideas|technologies)/\S+:\d+ ", c["note"])
    assert {c["source"] for c in arms["contributions"]} == {
        "partial_economic_mobilisation", "export_focus", "SWI_trading_with_switzerland_civilian",
        "construction1", "construction2", "construction3"}
    assert arms["idea_factor_sum"]["value"] == pytest.approx(0.3) and arms["technology_factor_sum"]["value"] == pytest.approx(0.3)
    # land-bunker factor does not apply to coastal bunkers
    assert ("ENG_fortify_the_empire_1", "production_speed_coastal_bunker_factor") in {
        (c["source"], c["key"]) for c in bunker["contributions"]}
    assert "production_speed_bunker_factor" not in {c["key"] for c in bunker["contributions"]}
    assert bunker["idea_factor_sum"]["value"] == pytest.approx(0.25)


def test_infrastructure_effect_reread(zf, sc):
    d = read_member(zf, "common/defines/00_defines.lua")
    assert re.search(r"\bINFRA_MAX_CONSTRUCTION_COST_EFFECT\s*=\s*1,", d)
    b = read_member(zf, "common/buildings/00_buildings.txt")
    for bid in ("arms_factory", "coastal_bunker"):
        assert "infrastructure_construction_effect = yes" in _raw_block(b, bid)
    assert "state_max = 5" in _raw_block(b, "infrastructure")
    london = read_member(zf, "history/states/126-Greater London Area.txt")
    cairo = read_member(zf, "history/states/446-Cairo.txt")
    assert re.search(r"infrastructure = 5", london) and re.search(r"infrastructure = 3", cairo)
    assert re.search(r"provinces = \{\s*1155 4073 9947 12049", cairo)
    lines = {ln["line_id"]: ln for ln in sc["lines"]}
    assert lines[2696]["state"]["value"] == 126 and lines[3136]["state"]["value"] == 446
    assert lines[2696]["infrastructure_effect"]["value"] == pytest.approx(1.0)
    assert lines[3137]["infrastructure_effect"]["value"] == pytest.approx(0.6)
    assert lines[2696]["infrastructure_effect"]["status"] == "APPROXIMATED"


def test_residuals_recomputed_from_evidence(sc):
    ev = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
    raw = {ln["line_id"]: ln for b in ev["boundaries"] for ln in b["construction_lines"] if ln["active_factories"] > 0}
    assert {ln["line_id"] for ln in sc["lines"]} == set(raw)
    for ln in sc["lines"]:
        r = raw[ln["line_id"]]
        f = ln["idea_factor_sum"]["value"] + ln["technology_factor_sum"]["value"]
        i = ln["infrastructure_effect"]["value"]
        base = r["active_factories"] * 4  # NProduction.BASE_FACTORY_SPEED
        mult = float(r["speed"]) / (base * (1 + f) * (1 + i))
        add = float(r["speed"]) / (base * (1 + f + i))
        c = ln["candidates"]["value"]
        assert c["multiplicative"]["residual_ratio"] == pytest.approx(mult, abs=1e-6)
        assert c["additive"]["residual_ratio"] == pytest.approx(add, abs=1e-6)
    lines = {ln["line_id"]: ln["candidates"]["value"] for ln in sc["lines"]}
    assert lines[2696]["multiplicative"]["residual_ratio"] == pytest.approx(1.328125)
    assert lines[3136]["multiplicative"]["residual_ratio"] == pytest.approx(1.25)


def test_speed_still_contradicted_and_experimental(rep, sc):
    assert sc["result"] == "CONTRADICTION" and all(r == "CONTRADICTION" for r in sc["candidate_results"])
    assert rep["trust_status"] == "EXPERIMENTAL" and rep["exactness_evidence"] is False
    text = " ".join(u["value"] for u in sc["unresolved"] if isinstance(u["value"], str))
    for word in ("stacking", "infrastructure effect curve", "targeted", "adviser"):
        assert word in text


def test_snapshot_fails_closed(tmp_path, zf):
    bad = tmp_path / "snap.json"
    bad.write_text("{}", encoding="utf-8")
    with pytest.raises(CheckError):
        load_snapshot(bad)
    with pytest.raises(CheckError):
        build_check(zf, snapshot_path=bad)


def test_cli_reports_contributors():
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--format", "json"]) == 0
    out = json.loads(buf.getvalue())
    assert out["speed_contributors"]["snapshot"]["active_ideas"] == 26
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main([]) == 0
    assert "speed contributors (fix 3/3)" in buf.getvalue()
