"""Regressions for domestic strategic resources and production demand (X054, PLANNING_APPROXIMATION)."""
import json
import re
from pathlib import Path

import pytest

from tools.approx import resources as rs
from tools.approx.clausewitz import open_pinned, read_member

TAG = "ROM"
FIXTURE = Path("workspace/campaign/tests/fixtures/v085_minimal_1_19_2.melted.hoi4")
ALLOC = {"infantry_equipment_1": 0.5, "artillery_equipment_1": 0.5}


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as handle:
        yield handle


@pytest.fixture(scope="module")
def report(zf):
    return rs.build_report(zf, TAG, "1938.1.1", ALLOC)


def test_one_state_resources_re_read_from_source(zf, report):
    state = report["states"][0]
    member = state["resources"]["note"].rsplit(":", 1)[0]
    block = re.search(r"\bresources\s*=?\s*\{([^}]*)\}", read_member(zf, member)).group(1)
    raw = {k: float(v) for k, v in re.findall(r"(\w+)\s*=\s*([0-9.]+)", re.sub(r"#.*", "", block))}
    assert raw and raw == state["resources"]["value"]


def test_demand_equals_table_resources_times_lines_hand_case():
    equipment = {"a": {"value": {"steel": 2}, "status": "SOURCE_DERIVED"},
                 "b": {"value": {"steel": 1, "tungsten": 3}, "status": "SOURCE_DERIVED"}}
    rows, per_factory, per_line, unknown = rs.demand([("a", 1), ("b", 1), ("c", 4)], equipment)
    assert per_factory == per_line and per_line["steel"] == 3 and per_line["tungsten"] == 3 and unknown == ["c"]
    _, per_factory, per_line, _ = rs.demand([("a", 5), ("b", 0)], equipment)
    assert per_factory["steel"] == 10 and per_line["steel"] == 2 and per_factory["tungsten"] == 0
    assert rows[-1]["demand"]["status"] == "UNRESOLVED"


def test_report_demand_matches_production_table(report):
    from tools.approx.designer_bridge import load_compiled
    from tools.approx.production_table import equipment_rows
    table = {r["id"]: r["resources"]["value"] for r in equipment_rows(load_compiled()[0])}
    for r in rs.RESOURCES:
        expected = sum(table[x["equipment"]].get(r, 0) * x["factories"] for x in report["demand"]["lines"])
        assert report["demand"]["total"]["value"][r] == pytest.approx(expected)


def test_shortfall_never_negative(report):
    for r in rs.RESOURCES:
        value = report["shortfall"]["value"][r]
        assert value >= 0
        assert value == pytest.approx(max(0, report["demand"]["total"]["value"][r] - report["available"]["value"][r]))
    zero = {r: 0.0 for r in rs.RESOURCES}
    assert rs.shortfall({r: 100.0 for r in rs.RESOURCES}, zero) == zero


def test_supply_applies_factor_and_flat():
    factor = {r: 0.0 for r in rs.RESOURCES} | {"steel": 0.1}
    flat = {r: 0.0 for r in rs.RESOURCES} | {"oil": 5.0}
    base, available = rs.supply([{"steel": 10.0}, {"steel": 10.0, "coal": 9.0}], factor, flat)
    assert base["steel"] == 20 and available["steel"] == 22 and available["oil"] == 5


def test_excavation_technology_modifier_is_source_resolved(zf):
    factor, _, contributions, _ = rs.modifier_sums(zf, [], ["excavation1"])
    assert factor["steel"] == pytest.approx(0.10)
    assert contributions[0]["note"].startswith("common/technologies/industry.txt:")


def test_save_start_and_cli(capsys):
    assert rs.main(["--tag", "ENG", "--date", "1937.1.1", "--save", str(FIXTURE)]) == 0
    out = capsys.readouterr().out
    assert "PLANNING_APPROXIMATION" in out and "FALLBACK" in out and "UNRESOLVED" in out
    assert rs.main(["--tag", TAG, "--date", "1935.1.1"]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "FAILED_CLOSED"
