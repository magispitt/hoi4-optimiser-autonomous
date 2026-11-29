"""Focused regressions for the PLANNING_APPROXIMATION technology index and research route (real pinned zip)."""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.tech_index import build_index
from tools.approx.tech_path import TechPathError, granted_technologies, main, plan


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


@pytest.fixture(scope="module")
def index(zf):
    return build_index(zf)


def _raw_tech(zf, file, tid):
    """Independent regex re-read of one technology block's research_cost/start_year/path edges."""
    text = re.sub(r"#[^\n]*", "", read_member(zf, file))
    start = re.search(r"^\s*" + re.escape(tid) + r"\s*=\s*\{", text, re.M).end()
    depth, i = 1, start
    while depth:
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
    body = text[start:i - 1]
    cost = float(re.search(r"research_cost\s*=\s*([0-9.]+)", body).group(1))
    year = int(re.search(r"start_year\s*=\s*(\d+)", body).group(1))
    leads = re.findall(r"leads_to_tech\s*=\s*(\w+)", body)
    return cost, year, leads


def test_index_labelled_and_complete(index):
    assert index["classification"] == "PLANNING_APPROXIMATION"
    assert index["exactness_evidence"] is False
    assert index["files_scanned"] == 13
    assert len(index["technologies"]) > 500
    assert index["malformed_files"] == []
    assert index["defines"]["BASE_TECH_COST"] == {
        "value": 110, "status": "SOURCE_DERIVED",
        "note": "common/defines/00_defines.lua NTechnology.BASE_TECH_COST"}


@pytest.mark.parametrize("tid", ["basic_machine_tools", "improved_machine_tools", "advanced_machine_tools",
                                 "infantry_weapons1", "tech_signal_company"])
def test_index_rows_match_source(zf, index, tid):
    t = index["technologies"][tid]
    cost, year, leads = _raw_tech(zf, t["file"], tid)
    assert t["research_cost"]["value"] == cost and t["research_cost"]["status"] == "SOURCE_DERIVED"
    assert t["start_year"]["value"] == year
    assert [p["leads_to_tech"] for p in t["paths"]] == leads
    assert t["base_days"]["value"] == pytest.approx(cost * 110)


def test_known_prerequisite_chain_reproduced(index):
    rep = plan(index, ["advanced_machine_tools"])
    assert rep["status"] == "ROUTE"
    assert [r["id"] for r in rep["route"]] == ["basic_machine_tools", "improved_machine_tools",
                                               "advanced_machine_tools"]
    assert rep["total_base_days"]["value"] == 165 + 165 + 220
    assert rep["total_base_days"]["status"] == "APPROXIMATED"
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False


def test_dependencies_are_anded(index):
    rep = plan(index, ["tech_signal_company"])
    ids = [r["id"] for r in rep["route"]]
    assert {"radio", "motorised_infantry", "tech_support"} <= set(ids)
    assert ids.index("radio") < ids.index("tech_signal_company")
    assert ids.index("motorised_infantry") < ids.index("tech_signal_company")


def test_starting_techs_excluded_for_tag(zf, index):
    granted, cond = granted_technologies(zf, "ROM", "1936.1.1")
    assert "infantry_weapons1" in granted
    assert cond and all(c["status"] == "UNRESOLVED" for c in cond)
    rep = plan(index, ["infantry_weapons2"], granted)
    assert [r["id"] for r in rep["route"]] == ["infantry_weapons2"]
    assert rep["excluded_granted"] == ["infantry_weapons", "infantry_weapons1"]
    untagged = plan(index, ["infantry_weapons2"])
    assert [r["id"] for r in untagged["route"]] == ["infantry_weapons", "infantry_weapons1", "infantry_weapons2"]


def test_xor_conflict_reported(index):
    rep = plan(index, ["flexible_line", "streamlined_line"])
    assert rep["status"] == "XOR_CONFLICT"
    assert ("flexible_line", "streamlined_line") in [tuple(x) for x in rep["xor_conflicts"]]
    one = plan(index, ["flexible_line"])
    assert one["status"] == "ROUTE" and "streamlined_line" in one["locked_out_by_route"]


def test_or_choice_recorded_as_approximated(index):
    rep = plan(index, ["main_battle_tank_chassis"])
    ch = rep["or_choices"]["main_battle_tank_chassis"]
    assert ch["status"] == "APPROXIMATED"
    assert {ch["chosen"], *ch["alternatives"]} == {"advanced_medium_tank_chassis", "advanced_heavy_tank_chassis"}


def test_unknown_tech_fails_closed(index):
    with pytest.raises(TechPathError):
        plan(index, ["no_such_tech"])
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--target", "no_such_tech"]) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"


def test_cli_tag_and_formats():
    for fmt in ("text", "markdown", "json"):
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert main(["--target", "infantry_weapons2", "--tag", "ROM", "--format", fmt]) == 0
        assert "infantry_weapons2" in buf.getvalue()
