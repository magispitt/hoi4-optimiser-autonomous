"""Focused regressions for M009 (enemy estimate models, PLANNING_APPROXIMATION).

The start-date estimate is compared with history/units re-read by brace matching on the raw text. Nothing here is
exactness evidence."""
import re
from collections import Counter

import pytest

from tools.approx import division_combat as dc
from tools.approx import division_matchup as dm
from tools.approx import enemy_estimate as ee
from tools.approx import enemy_force as ef
from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.division_eval import _land


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def combat():
    return dm._combat()


def _blocks(text, key):
    out = []
    for m in re.finditer(r"(?<![\w])" + key + r"\s*=\s*\{", text):
        depth, i = 1, m.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        out.append(text[m.end():i - 1])
    return out


def _fielded_line(zf, name):
    """Line battalion counts of a named division_template in HUN_1936.txt."""
    text = "\n".join(ln.split("#", 1)[0] for ln in read_member(zf, "history/units/HUN_1936.txt").splitlines())
    for body in _blocks(text, "division_template"):
        if re.search(r'name\s*=\s*"' + re.escape(name) + '"', body):
            regs = "\n".join(_blocks(body, "regiments"))
            return Counter(re.findall(r"(\w+)\s*=\s*\{\s*x\s*=\s*\d+\s*y\s*=\s*\d+\s*\}", regs))
    raise AssertionError(name)


def _line(template):
    return Counter(b["unit"]["battalion"] for r in template["regiments"] for b in r["battalions"])


def test_resolve_by_date():
    assert ee.resolve("auto", "1936.1.1", "1936.1.1") == "start-oob"
    assert ee.resolve("auto", "1936.6.1", "1936.1.1") == "combat-ranked"
    with pytest.raises(ee.EnemyEstimateError):
        ee.resolve("start-oob", "1939.9.1", "1936.1.1")
    with pytest.raises(ee.EnemyEstimateError):
        ee.resolve("soft_attack", "1936.1.1", "1936.1.1")


def test_start_date_opponents_equal_the_history_units_templates(zf, combat):
    ops, info = dc.enemy_opponents(zf, "HUN", "1936.1.1", land=_land(), combat=combat[:2], start_dlcs=[], model="auto")
    assert info["model"] == "start-oob" and "fallback_reason" not in info
    assert info["source"].startswith("enemy_force estimate: HUN start order of battle")
    assert len(ops) == 2
    for o in ops:
        name = o["id"][len("oob-HUN-"):]
        assert _line(o["evaluation"]["template"]) == _fielded_line(zf, name) and _line(o["evaluation"]["template"])


def test_later_date_is_combat_ranked_and_labelled_approximated(zf, combat):
    rep = ef.build_report(zf, "ROM", "HUN", "1936.6.1", combat=combat, division_limit=30, top=1, tank_limit=5)
    assert rep["enemy_model"] == "combat-ranked" and rep["enemy_model_requested"] == "auto"
    src = rep["enemy_estimate"]["source"]
    assert src["status"] == "APPROXIMATED" and "never the enemy's actual order of battle" in src["note"]
    assert "enemy model combat-ranked" in ef.render_text(rep)


def test_former_single_stat_estimate_stays_selectable(zf, combat):
    rep = ef.build_report(zf, "ROM", "HUN", "1936.6.1", combat=combat, division_limit=30, top=1, tank_limit=5,
                          enemy_model="top-ranked")
    assert "enemy_model" not in rep and "source" not in rep["enemy_estimate"]


def test_unresolved_order_of_battle_is_printed_for_auto_and_fails_closed_when_named(zf, combat):
    # France's land order of battle is UNRESOLVED (R014)
    _, info = dc.enemy_opponents(zf, "FRA", "1936.1.1", land=_land(), combat=combat[:2], start_dlcs=[], top=1, model="auto")
    assert info["model"] == "combat-ranked" and "UNRESOLVED" in info["fallback_reason"]
    with pytest.raises(dc.CombatRankError):
        dc.enemy_opponents(zf, "FRA", "1936.1.1", land=_land(), combat=combat[:2], start_dlcs=[], model="start-oob")
    with pytest.raises(ef.EnemyForceError):
        ef.build_report(zf, "ROM", "HUN", "1939.9.1", combat=combat, enemy_model="start-oob")
