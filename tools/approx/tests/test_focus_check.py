"""Regressions for the focus duration check (X059, PLANNING_APPROXIMATION). Not exactness evidence."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import focus_check as fc
from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.focus_index import DEFINES, build_index
from tools.approx.save_summary import FIXTURE


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


def _evidence(focus, complete=False, date="1940.3.8", tag="ENG"):
    return {"kind": "synthetic", "path": "synthetic", "tag": tag, "date": date, "focus": focus,
            "completed_list_complete": complete}


def test_define_is_cited_by_line(zf):
    rule = fc.read_rule(zf)
    line = read_member(zf, DEFINES).split("\n")[rule["citation"]["line"] - 1]
    assert "FOCUS_POINT_DAYS" in line and rule["days_per_cost"]["value"] == build_index(zf)["focus_point_days"]["value"]


def test_rule_reproduced_for_two_focuses_with_different_costs(zf):
    index = build_index(zf)
    per_cost = fc.read_rule(zf)["days_per_cost"]["value"]
    catalogue = fc.focus_catalogue(index)
    tree = next(t for t in index["trees"] if t["id"] == "british_focus")
    by_cost = {}
    for f in tree["focuses"]:
        if f["cost"]["value"] is not None and len(catalogue[f["id"]]) == 1:
            by_cost.setdefault(f["cost"]["value"], f["id"])
    assert len(by_cost) >= 2
    ids = [by_cost[c] for c in sorted(by_cost)[:2]]
    rows = [fc.check_focus(zf, index, catalogue, "ENG", i, per_cost, {}) for i in ids]
    assert rows[0]["cost"]["value"] != rows[1]["cost"]["value"]
    for r in rows:
        assert r["result"] == "PASS" and r["route"]["result"] == "PASS"
        assert r["source_days"]["value"] == r["cost"]["value"] * per_cost == r["index_base_days"]


def test_frozen_snapshot_and_whole_index(zf):
    rep = fc.build_check(zf, fc.load_snapshot_focus())
    c = rep["checks"]
    assert c["index_rule"]["result"] == "PASS" and c["index_rule"]["compared"] > 1000
    assert c["observations"]["progress"]["result"] == "PASS"
    assert c["observations"]["completion_date"]["result"] == "NOT_COMPARABLE"
    assert c["observations"]["completed_total"]["result"] == "NOT_COMPARABLE"
    assert rep["result"] == "PASS" and rep["trust_status"] == "EXPERIMENTAL"
    assert "completion_date: NOT_COMPARABLE" in fc.render_text(rep)


def test_not_comparable_without_observation_and_contradiction(zf):
    for focus in (None, {"completed": [], "progress": 3}):
        obs = fc.build_check(zf, _evidence(focus, complete=True))["checks"]["observations"]
        assert {v["result"] for v in obs.values()} == {"NOT_COMPARABLE"}
    over = fc.build_check(zf, _evidence({"current": "radar_focus", "progress": 71, "completed": []}))
    assert over["checks"]["observations"]["progress"]["result"] == "CONTRADICTION" == over["result"]
    # more completed days than elapsed days cannot be judged: granted focuses are not separable
    early = fc.build_check(zf, _evidence({"completed": ["radar_focus"], "progress": 0}, True, "1936.1.2"))
    assert early["checks"]["observations"]["completed_total"]["result"] == "NOT_COMPARABLE"


def test_missing_define_is_unresolved(zf):
    class NoDefine:
        def read(self, name):
            return b"NDefines = {\nNFocus = {\n},\n}\n"
    rule = fc.read_rule(NoDefine())
    assert rule["days_per_cost"]["status"] == "UNRESOLVED" and rule["citation"] is None
    assert fc.check_index(zf, build_index(zf), None, {})["result"] == "UNRESOLVED"


def _run(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = fc.main(argv)
    return rc, buf.getvalue()


def test_cli_save_fixture_and_missing_evidence(tmp_path):
    rc, out = _run(["--save", str(FIXTURE), "--tag", "ENG", "--format", "json"])
    rep = json.loads(out)
    assert rc == 0 and rep["evidence"]["kind"] == "save"
    assert rep["evidence"]["focus"]["completed"] == ["limited_rearmament_focus"]
    empty = tmp_path / "empty.json"
    empty.write_text("{}", encoding="utf-8")
    for argv in (["--snapshot", str(tmp_path / "none.json")], ["--snapshot", str(empty)],
                 ["--save", str(tmp_path / "none.hoi4"), "--tag", "ENG"], ["--save", str(FIXTURE)]):
        rc, out = _run(argv)
        assert rc == 2 and json.loads(out)["status"] == "FAILED_CLOSED", argv
