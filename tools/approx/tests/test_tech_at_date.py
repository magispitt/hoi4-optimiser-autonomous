"""Focused regressions for the PLANNING_APPROXIMATION technology-at-date set (real pinned zip)."""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.tech_at_date import SCHEMA, TechAtDateError, build_report, main

TOP_KEYS = {"schema", "classification", "exactness_evidence", "tag", "date", "technologies", "per_technology",
            "counts", "start_technologies_unknown_to_index", "conditional_start_technologies", "research",
            "unresolved"}


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


def _raw_top_level_technologies(zf, name):
    """Independent re-read: ids in set_technology blocks at brace depth 0 (not inside any
    if/else or dated block), with plain text scanning."""
    text = re.sub(r"#[^\n]*", "", read_member(zf, name))
    out, depth, i = [], 0, 0
    for m in re.finditer(r"set_technology\s*=\s*\{|\{|\}", text):
        tok = m.group(0)
        if tok.startswith("set_technology"):
            if depth == 0:
                j, d = m.end(), 1
                while d:
                    d += {"{": 1, "}": -1}.get(text[j], 0)
                    j += 1
                for k in re.findall(r"([A-Za-z0-9_]+)\s*=\s*1\b", text[m.end():j - 1]):
                    if k not in out:
                        out.append(k)
            depth += 1
        elif tok == "{":
            depth += 1
        else:
            depth -= 1
    return out


def test_major_tag_start_technologies_reproduced_from_source(zf):
    rep = build_report(zf, "GER", "1936.1.1")
    expected = _raw_top_level_technologies(zf, "history/countries/GER - Germany.txt")
    assert expected, "source re-read found no unconditional set_technology rows"
    assert rep["technologies"]["value"] == sorted(expected)
    assert all(rep["per_technology"][t] == {"status": "start", "tag": "SOURCE_DERIVED",
                                            "note": "unconditional history set_technology"} for t in expected)
    assert rep["research"] is None
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False


def test_conditional_start_technologies_reported_separately_and_excluded(zf):
    rep = build_report(zf, "GER", "1936.1.1")
    cond = rep["conditional_start_technologies"]
    assert cond and all(c["status"] == "UNRESOLVED" and "has_dlc" in c["note"] for c in cond)
    owned = set(rep["technologies"]["value"])
    only_conditional = {t for c in cond for t in c["value"]} - owned
    assert only_conditional, "expected DLC-conditioned technologies absent from the unconditional set"
    assert not (only_conditional & set(rep["per_technology"]))


def test_later_date_never_yields_fewer_technologies(zf):
    targets = ["advanced_machine_tools"]
    prev = None
    for d in ("1936.1.1", "1936.7.1", "1937.1.1", "1937.7.1", "1938.6.1", "1939.1.1", "1940.1.1"):
        cur = set(build_report(zf, "ROM", d, targets)["technologies"]["value"])
        if prev is not None:
            assert prev <= cur, d
        prev = cur
    assert "advanced_machine_tools" in prev


def test_statuses_follow_both_schedule_bounds(zf):
    rep = build_report(zf, "GER", "1938.1.1", ["advanced_machine_tools"])
    for t, v in rep["per_technology"].items():
        if v["status"] == "start":
            continue
        lo, up = v["complete_lower"], v["complete_upper"]
        key = lambda s: tuple(int(x) for x in s.split("."))
        if key(up) <= key("1938.1.1"):
            assert v["status"] == "scheduled" and v["tag"] == "APPROXIMATED"
            assert t in rep["technologies"]["value"]
        elif key(lo) <= key("1938.1.1"):
            assert v["status"] == "scheduled_bound_dependent" and v["tag"] == "UNRESOLVED"
            assert t not in rep["technologies"]["value"]
        else:
            assert v["status"] == "pending" and t not in rep["technologies"]["value"]
    assert rep["per_technology"]["advanced_machine_tools"]["status"] == "pending"


def test_json_schema_stable(zf, tmp_path):
    pf = tmp_path / "prio.txt"
    pf.write_text("# research priorities\nadvanced_machine_tools  # tools\n\n", encoding="utf-8")
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--tag", "rom", "--date", "1939.1.1", "--priority-file", str(pf)]) == 0
    rep = json.loads(buf.getvalue())
    assert set(rep) == TOP_KEYS and rep["schema"] == SCHEMA
    assert rep["research"]["targets"] == ["advanced_machine_tools"]
    assert set(rep["counts"]) == {"start", "scheduled", "scheduled_bound_dependent", "pending"}
    for v in rep["per_technology"].values():
        assert v["status"] in rep["counts"]
        assert v["tag"] in ("SOURCE_DERIVED", "APPROXIMATED", "UNRESOLVED")
    assert rep["technologies"]["value"] == sorted(rep["technologies"]["value"])


@pytest.mark.parametrize("args", [
    ["--tag", "ROM", "--date", "1935.12.31"],
    ["--tag", "XXQ", "--date", "1937.1.1"],
    ["--tag", "ROM", "--date", "1937.1.1", "--research-targets", "not_a_tech"],
    ["--tag", "ROM", "--date", "1937.13.1"],
])
def test_fail_closed(args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(args) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"


def test_error_type(zf):
    with pytest.raises(TechAtDateError):
        build_report(zf, "ROM", "1936.1.1", start="1937.1.1")
