"""Focused regressions for X084: start equipment stockpiles (PLANNING_APPROXIMATION).

Stockpile amounts are checked against an independent regex re-read of the raw country history file and its
line numbers. Nothing here is exactness evidence.
"""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import production_plan as pp
from tools.approx import start_stockpile as ss
from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.division_eval import load_template_arg


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


def _raw_stock(zf, member, upto_line=None):
    """(type, amount, line) of every add_equipment_to_stockpile block by regex over the raw text."""
    lines = read_member(zf, member).splitlines()
    out = []
    for i, ln in enumerate(lines):
        if ln.split("#", 1)[0].strip().startswith("add_equipment_to_stockpile"):
            body = "\n".join(x.split("#", 1)[0] for x in lines[i:i + 8])
            body = body.split("}", 1)[0]
            out.append((re.search(r"type\s*=\s*(\w+)", body).group(1),
                        int(re.search(r"amount\s*=\s*(\d+)", body).group(1)), i + 1))
    return out


def test_amounts_equal_independent_reread_of_the_source_lines(zf):
    member = "history/countries/ITA - Italy.txt"
    raw = _raw_stock(zf, member)
    rep = ss.build_report(zf, "ITA", ["all"])
    got = {(e["type"], e["units"], e["line"]) for e in rep["entries"]}
    unconditional = {r for r in raw if r[2] in (933, 937)}
    assert unconditional and unconditional <= got
    for e in rep["entries"]:  # every reported entry exists at that source line with that amount
        assert (e["type"], e["units"], e["line"]) in set(raw)
        assert e["source"] == f"{member}:{e['line']}"
    assert rep["by_archetype"]["value"]["motorized_equipment"] >= 150
    assert rep["exactness_evidence"] is False and rep["classification"] == "PLANNING_APPROXIMATION"


def test_undeclared_dlc_branch_is_unresolved_not_dropped(zf):
    rep = ss.build_report(zf, "CHI")
    assert rep["by_archetype"]["status"] == "UNRESOLVED"
    assert any(isinstance(u["value"], dict) and "unevaluated condition" in u["value"]["reason"]
               for u in rep["unresolved"])


def test_tag_without_stockpile_entries_has_an_empty_section(zf):
    rep = ss.build_report(zf, "ROM", ["none"])
    assert rep["entries"] == [] and rep["by_archetype"]["value"] == {}
    assert rep["by_archetype"]["status"] == "SOURCE_DERIVED"


def test_unmapped_type_is_listed_unresolved(zf):
    rep = ss.build_report(zf, "ITA", ["all"], rows={"motorized_equipment_1": {
        "is_archetype": False, "archetype": "motorized_equipment"}})
    assert rep["unmapped"], "types missing from the supplied equipment rows must be listed"
    assert rep["by_archetype"]["status"] == "UNRESOLVED"
    assert all(u["reason"] for u in rep["unmapped"])


def _field(*extra):
    out = io.StringIO()
    with redirect_stdout(out):
        code = pp.main(["--tag", "ITA", "--war-date", "1937.1.1", "--allocation",
                        json.dumps({"infantry_equipment_1": 0.4, "motorized_equipment_1": 0.3,
                                    "artillery_equipment_1": 0.3}),
                        "--field", "infantry_10", "--format", "json", *extra])
    assert code == 0
    return json.loads(out.getvalue())


def test_field_counts_stockpile_and_no_flag_restores_previous_output(zf):
    counted = _field()["field"]
    plain = _field("--no-start-stockpile")["field"]
    assert "start_stockpile" in counted and "start_stockpile" not in plain
    assert all("stockpile_units" not in r for r in plain["equipment_limit"]["value"])
    assert any(u["value"].startswith("equipment stockpiles at the start") for u in plain["unresolved"]
               if isinstance(u["value"], str))
    c = {r["archetype"]: r for r in counted["equipment_limit"]["value"]}
    p = {r["archetype"]: r for r in plain["equipment_limit"]["value"]}
    assert c.keys() == p.keys()
    for arch in c:
        assert c[arch]["produced_units"] == p[arch]["produced_units"]
        assert c[arch]["stockpile_units"] == counted["start_stockpile"]["by_archetype"]["value"].get(arch, 0)


def test_flag_state_does_not_leak_between_runs():
    _field("--no-start-stockpile")
    assert "start_stockpile" in _field()["field"]


def test_tag_without_entries_gives_identical_field_with_and_without_flag():
    def run(*extra):
        out = io.StringIO()
        with redirect_stdout(out):
            assert pp.main(["--tag", "ROM", "--war-date", "1937.1.1", "--allocation",
                            json.dumps({"infantry_equipment_1": 0.6, "artillery_equipment_1": 0.2,
                                        "support_equipment_1": 0.2}),
                            "--field", "infantry_9_1", "--format", "json", *extra]) == 0
        return out.getvalue()
    # ROM has no stockpile entry: identical bytes
    assert run() == run("--no-start-stockpile")


def test_cli_exit_codes():
    assert ss.main(["--tag", "ZZZ"]) == 2
    assert ss.main(["--tag", "ROM", "--dlc", "none"]) == 0
