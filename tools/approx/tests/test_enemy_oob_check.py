"""Focused regressions for R014: enemy force against the enemy's start order of battle (PLANNING_APPROXIMATION).

The fielded compositions are re-read independently from history/units by brace matching on the raw text. Nothing here
is exactness evidence."""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import enemy_oob_check as eoc
from tools.approx.clausewitz import open_pinned, read_member

BOUNDS = dict(top=2, pool=10, division_limit=20)


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


def _code(zf, member):
    return "\n".join(ln.split("#", 1)[0] for ln in read_member(zf, member).splitlines())


def _blocks(text, key):
    out = []
    for m in re.finditer(r"(?<![\w])" + key + r"\s*=\s*\{", text):
        depth, i = 1, m.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        out.append(text[m.end():i - 1])
    return out


def _hun_template_line(zf, name):
    """Line battalion counts of the named division_template in HUN_1936.txt, by raw brace matching."""
    text = _code(zf, "history/units/HUN_1936.txt")
    for body in _blocks(text, "division_template"):
        if re.search(r'name\s*=\s*"' + re.escape(name) + '"', body):
            regs = "\n".join(_blocks(body, "regiments"))
            counts = {}
            for m in re.finditer(r"(\w+)\s*=\s*\{\s*x\s*=\s*\d+\s*y\s*=\s*\d+\s*\}", regs):
                counts[m.group(1)] = counts.get(m.group(1), 0) + 1
            return counts
    raise AssertionError(name)


def _template(line, support=()):
    """A land_force_design-shaped template with one battalion per regiment row."""
    regs = []
    col = 0
    for unit, n in sorted(line.items()):
        for _ in range(n):
            regs.append({"column": col, "battalions": [{"row": 0, "unit": {"battalion": unit}}]})
            col += 1
    return {"regiments": regs, "support_companies": [{"unit": {"battalion": s}} for s in support]}


def _oob(templates, divisions_status="SOURCE_DERIVED"):
    return {"declared_dlcs": [], "unresolved": [],
            "land": {"divisions": {"status": divisions_status},
                     "templates": {n: {"line": ln, "support": sp, "divisions": {"value": d}}
                                   for n, (ln, sp, d) in templates.items()}}}


def _estimate(templates):
    return {"enemy_estimate": {"templates": {"value": [
        {"template_id": tid, "template": _template(ln, sp)} for tid, (ln, sp) in templates.items()]}}}


def test_composition_ignores_layout_and_counts_support():
    a = {"regiments": [{"column": 0, "battalions": [{"unit": {"battalion": "infantry"}},
                                                     {"unit": {"battalion": "infantry"}}]},
                       {"column": 1, "battalions": [{"unit": {"battalion": "artillery_brigade"}}]}],
         "support_companies": [{"unit": {"battalion": "recon"}}]}
    assert eoc.estimate_composition(a) == (((("artillery_brigade", 1), ("infantry", 2))), ("recon",))
    assert eoc.estimate_composition(_template({"infantry": 3}, ["recon"])) == (((("infantry", 3),)), ("recon",))


def test_synthetic_mismatch_is_contradicted_with_differences():
    oob = _oob({"A": ({"infantry": 6}, [], 10), "B": ({"cavalry": 4}, ["recon"], 2)})
    est = _estimate({"t1": ({"artillery_brigade": 6, "infantry": 1}, ["artillery"]),
                     "t2": ({"infantry": 6}, [])})
    r = eoc.check_pair(None, "AAA", "BBB", "1936.1.1", estimate=est, oob=oob)
    assert r["status"] == eoc.CONTRADICTED
    c = r["comparison"]
    assert [m["template_id"] for m in c["matched"]] == ["t2"] and c["matched"][0]["fielded_as"] == [
        {"name": "A", "divisions": 10}]
    assert [e["template_id"] for e in c["estimate_only"]] == ["t1"]
    near = c["estimate_only"][0]["nearest_fielded"]
    assert near["name"] == "A" and near["line_difference_estimate_minus_fielded"] == {"artillery_brigade": 6,
                                                                                      "infantry": -5}
    assert near["support_equal"] is False
    assert [o["name"] for o in c["oob_only"]] == ["B"] and c["oob_only"][0]["divisions"] == 2
    assert c["fielded_divisions"] == 12 and c["fielded_divisions_matched"] == 10


def test_synthetic_all_fielded_is_pass_and_oob_only_does_not_fail():
    oob = _oob({"A": ({"infantry": 6}, [], 10), "B": ({"cavalry": 4}, ["recon"], 2)})
    r = eoc.check_pair(None, "AAA", "BBB", "1936.1.1", estimate=_estimate({"t": ({"infantry": 6}, [])}), oob=oob)
    assert r["status"] == eoc.PASS and r["comparison"]["estimate_only"] == []
    assert [o["name"] for o in r["comparison"]["oob_only"]] == ["B"]


def test_not_comparable_cases_never_pass():
    oob = _oob({"A": ({"infantry": 6}, [], 10)})
    est = _estimate({"t": ({"infantry": 6}, [])})
    later = eoc.check_pair(None, "AAA", "BBB", "1939.9.1", estimate=est, oob=oob)
    assert later["status"] == eoc.NOT_COMPARABLE and "no source reference" in later["reason"]
    unresolved = eoc.check_pair(None, "AAA", "BBB", "1936.1.1", estimate=est, oob=_oob(
        {"A": ({"infantry": 6}, [], 10)}, "UNRESOLVED"))
    assert unresolved["status"] == eoc.NOT_COMPARABLE and "UNRESOLVED" in unresolved["reason"]
    empty = eoc.check_pair(None, "AAA", "BBB", "1936.1.1", estimate=est, oob=_oob({"A": ({"infantry": 6}, [], 0)}))
    assert empty["status"] == eoc.NOT_COMPARABLE


def test_hun_fielded_composition_matches_independent_raw_read(zf):
    from tools.approx import start_oob as so
    oob = so.build_report(zf, "HUN", ["none"], evaluate_templates=False)
    fielded = {n: (c, d) for n, c, d in eoc.fielded_templates(oob)}
    infantry = _hun_template_line(zf, "Gyalogdandár")
    assert infantry == {"infantry": 6}
    assert fielded["Gyalogdandár"][0] == eoc.composition(infantry, [])
    # divisions: count the raw division blocks that name the template
    text = _code(zf, "history/units/HUN_1936.txt")
    raw = sum(1 for b in _blocks(text, "division") if re.search(r'division_template\s*=\s*"Gyalogdandár"', b))
    assert fielded["Gyalogdandár"][1] == raw == 14
    # a one-template estimate re-read from history/units is matched, not contradicted
    est = _estimate({"copy": (infantry, [])})
    r = eoc.check_pair(zf, "ROM", "HUN", "1936.1.1", estimate=est, oob=oob)
    assert r["status"] == eoc.PASS and [m["fielded_as"] for m in r["comparison"]["matched"]] == [
        [{"name": "Gyalogdandár", "divisions": 14}]]


@pytest.fixture(scope="module")
def report(zf):
    return eoc.build_report(zf, **BOUNDS)


def test_real_pairs_statuses_and_labels(report):
    assert report["classification"] == "PLANNING_APPROXIMATION" and report["exactness_evidence"] is False
    by = {(r["tag"], r["enemy"]): r for r in report["pairs"]}
    assert set(by) == set(eoc.PAIRS)
    assert by[("ROM", "HUN")]["status"] == eoc.CONTRADICTED
    assert by[("ENG", "GER")]["status"] == eoc.CONTRADICTED
    assert by[("GER", "FRA")]["status"] == eoc.NOT_COMPARABLE  # FRA's land OOB has an unevaluated/unreadable part
    assert report["overall"] == eoc.CONTRADICTED and report["enemy_force_status"] == "EXPERIMENTAL"
    for r in report["pairs"]:
        c = r["comparison"]
        assert c["fielded_divisions_matched"] <= c["fielded_divisions"]
    assert by[("ROM", "HUN")]["comparison"]["fielded_divisions"] == 16
    assert by[("ENG", "GER")]["comparison"]["fielded_divisions"] == 30


def test_cli_json_and_text_and_errors(capsys):
    assert eoc.main(["--pair", "ROM:HUN", "--date", "1939.9.1", "--format", "json", "--top", "2", "--pool", "10",
                     "--division-limit", "20"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["pairs"][0]["status"] == eoc.NOT_COMPARABLE and out["overall"] == eoc.NOT_COMPARABLE
    assert eoc.main(["--pair", "ROM"]) == 2
