"""Focused regressions for X065: start order of battle (PLANNING_APPROXIMATION).

Division, regiment and ship counts are re-read independently from history/units by brace matching on the raw
text. Nothing here is exactness evidence.
"""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import production_plan as pp
from tools.approx import start_oob as so
from tools.approx.clausewitz import open_pinned, read_member

ALLOC = '{"infantry_equipment_1": 0.6, "artillery_equipment_1": 0.2, "support_equipment_1": 0.2}'


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


@pytest.fixture(scope="module")
def rom(zf):
    return so.build_report(zf, "ROM", ["none"], evaluate_templates=False)


@pytest.fixture(scope="module")
def eng(zf):
    return so.build_report(zf, "ENG", ["Man the Guns"], evaluate_templates=False)


def _code(zf, member):
    return "\n".join(ln.split("#", 1)[0] for ln in read_member(zf, member).splitlines())


def _blocks(text, key):
    """Bodies of every ``key = { ... }`` block, by brace matching."""
    out = []
    for m in re.finditer(r"(?<![\w])" + key + r"\s*=\s*\{", text):
        depth, i = 1, m.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        out.append(text[m.end():i - 1])
    return out


def test_two_tags_select_different_files(rom, eng):
    assert "history/units/ROM_1936.txt" in rom["files_read"]
    assert "history/units/ENG_1936.txt" in eng["files_read"]
    assert not set(rom["files_read"]) & set(eng["files_read"])


@pytest.mark.parametrize("tag", ["rom", "eng"])
def test_division_count_and_one_template_reread(zf, request, tag):
    rep = request.getfixturevalue(tag)
    member = f"history/units/{tag.upper()}_1936.txt"
    text = _code(zf, member)
    divisions = _blocks(text, "division")
    assert rep["land"]["divisions"]["value"] == len(divisions) > 0
    name, tpl = max(rep["land"]["templates"].items(), key=lambda kv: kv[1]["divisions"]["value"])
    assert tpl["divisions"]["value"] == sum(f'division_template = "{name}"' in d for d in divisions)
    assert sum(tpl["by_state"].values()) == tpl["divisions"]["value"]
    body = next(b for b in _blocks(text, "division_template") if f'name = "{name}"' in b)
    regiments = re.findall(r"(\w+)\s*=\s*\{\s*x\s*=", _blocks(body, "regiments")[0])
    assert tpl["line"] == {k: regiments.count(k) for k in set(regiments)}


def test_fleet_ship_count_reread(zf, eng):
    member = next(f for f in eng["files_read"] if f.lower().endswith("naval.txt"))
    fleets = _blocks(_code(zf, member), "fleet")
    name = re.search(r'name\s*=\s*"([^"]+)"', fleets[0]).group(1)
    expected = sum(len(_blocks(b, "ship")) for b in fleets
                   if re.search(r'name\s*=\s*"([^"]+)"', b).group(1) == name)
    assert sum(eng["naval"]["fleets"][name].values()) == expected > 0
    assert eng["naval"]["ships"]["value"] == sum(len(_blocks(b, "ship")) for b in fleets)


def test_undeclared_dlc_branches_are_unresolved_with_condition(zf):
    rep = so.build_report(zf, "ROM", evaluate_templates=False)
    assert rep["land"]["divisions"]["value"] is None
    assert rep["land"]["divisions"]["status"] == "UNRESOLVED"
    assert any("has_dlc=No Step Back" in u["value"]["conditions"]
               for u in rep["unresolved"] if isinstance(u["value"], dict))


def test_declared_dlc_changes_the_selection(zf, rom):
    rep = so.build_report(zf, "ROM", ["No Step Back"], evaluate_templates=False)
    assert "history/units/ROM_1936_nsb.txt" in rep["files_read"]
    assert "history/units/ROM_1936.txt" not in rep["files_read"]


def test_templates_in_use_are_evaluated_or_unresolved(zf):
    rep = so.build_report(zf, "ROM", ["none"])
    used = [t for t in rep["land"]["templates"].values() if t["divisions"]["value"]]
    assert used and all(t["evaluation"]["status"] in ("APPROXIMATED", "UNRESOLVED") for t in used)
    assert any(t["evaluation"]["value"] is not None for t in used)


def test_unknown_tag_exits_2():
    out = io.StringIO()
    with redirect_stdout(out):
        assert so.main(["--tag", "QQQ"]) == 2
    assert json.loads(out.getvalue())["status"] == "FAILED_CLOSED"


def _plan(*extra):
    out = io.StringIO()
    with redirect_stdout(out):
        code = pp.main(["--tag", "ROM", "--war-date", "1937.1.1", "--allocation", ALLOC,
                        "--format", "json", *extra])
    return code, out.getvalue()


def test_count_start_oob_adds_start_divisions_only_with_the_flag(rom):
    code, plain = _plan("--field", "infantry_9_1")
    assert code == 0
    code, counted = _plan("--field", "infantry_9_1", "--count-start-oob", "--dlc", "none")
    assert code == 0
    plain, counted = json.loads(plain), json.loads(counted)
    field = counted.pop("field")
    base = plain.pop("field")
    assert plain == counted
    assert "start_oob" not in base and "template_composition" not in field
    assert field["divisions_fielded_from_production"] == base["divisions_fielded"]
    assert field["divisions_fielded"]["value"] == (base["divisions_fielded"]["value"]
                                                   + rom["land"]["divisions"]["value"])


def test_count_start_oob_without_dlc_declaration_is_unresolved():
    code, out = _plan("--field", "infantry_9_1", "--count-start-oob")
    assert code == 0
    assert json.loads(out)["field"]["divisions_fielded"]["status"] == "UNRESOLVED"


@pytest.mark.parametrize("extra", [("--count-start-oob",), ("--field", "infantry_9_1", "--dlc", "none")])
def test_flag_misuse_exits_2(extra):
    assert _plan(*extra)[0] == 2
