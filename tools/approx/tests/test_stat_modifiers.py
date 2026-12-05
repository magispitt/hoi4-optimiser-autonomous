"""Focused regressions for tools.approx.stat_modifiers (X062, PLANNING_APPROXIMATION).

Values are re-read from the cited line of the pinned file with a plain regex. Not exactness evidence."""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import stat_modifiers as sm
from tools.approx.clausewitz import open_pinned, read_member

DIVISION = {"regiments": [{"battalions": [{"unit": {"battalion": "infantry"}}]}], "support_companies": []}
TANK = {"chassis": "medium_tank_chassis_0", "modules": []}
DOCTRINE, MIO = "mobile_infantry", "generic_tank_organization"


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def reports(zf):
    return {k: sm.build_report(zf, "ROM", "1939.1.1", [DOCTRINE], [MIO], d)
            for k, d in (("division", DIVISION), ("tank", TANK))}


def _reread(zf, entry):
    line = read_member(zf, entry["file"]).splitlines()[entry["line"] - 1].split("#", 1)[0]
    m = re.search(rf"\b{entry['stat']}\s*=\s*(-?[0-9.]+)", line)
    assert m, (entry, line)
    return float(m.group(1))


def test_doctrine_and_mio_values_reread_from_source_with_scope(zf, reports):
    rows = reports["tank"]["modifiers"]
    doc = [m for m in rows if m["source"] == "doctrine"]
    mio = [m for m in rows if m["source"] == "mio"]
    assert doc and mio
    for m in doc + mio:
        assert m["tag"] == "SOURCE_DERIVED" and _reread(zf, m) == m["value"]
    assert doc[0]["scope_kind"] == "sub_unit" and doc[0]["scope"] == ["category_all_infantry"]
    assert mio[0]["scope"] == ["mio_cat_eq_all_light_tank", "mio_cat_eq_all_medium_tank"]


def test_design_and_template_matching(reports):
    tank, div = reports["tank"]["design"], reports["division"]["design"]
    assert {m["source"] for m in tank["matched"]} == {"mio"}
    assert {m["source"] for m in div["matched"]} == {"doctrine"}
    for rep in reports.values():
        d = rep["design"]
        assert len(d["matched"]) + len(d["unmatched"]) == len(rep["modifiers"])


def test_reward_selection_trait_scope_and_include(zf):
    base = sm.build_report(zf, "ROM", "1939.1.1", [DOCTRINE], [])
    every = sm.build_report(zf, "ROM", "1939.1.1", [DOCTRINE + ".*"], [])
    reward = sm.build_report(zf, "ROM", "1939.1.1", [DOCTRINE + ".cavalry_charge"], [])
    assert {m["id"] for m in reward["modifiers"]} == {DOCTRINE + ".cavalry_charge"}
    assert len(every["modifiers"]) > len(base["modifiers"]) + len(reward["modifiers"])
    orgs = sm.mio_index(zf, [])
    child = next(o for o in orgs.values() if o["include"] and o["traits"])
    assert set(child["traits"]) & set(orgs[child["include"]]["traits"])


def test_unknown_ids_exit_2_and_nothing_is_stacked(reports):
    base = ["--tag", "ROM", "--date", "1939.1.1"]
    for bad in (["--doctrines", "no_such_doctrine"], ["--mio", "no_such_mio"], ["--mio", MIO + ":no_such_trait"],
                ["--doctrines", DOCTRINE + ".no_such_reward"]):
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert sm.main(base + bad) == 2
        assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"
    with redirect_stdout(io.StringIO()):
        assert sm.main(["--tag", "ZZZ", "--date", "1939.1.1"]) == 2
    text = sm.render_text(reports["tank"])
    assert "PLANNING_APPROXIMATION" in text and "not stacked" in text
