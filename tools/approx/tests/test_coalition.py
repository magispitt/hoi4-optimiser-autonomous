"""Focused regressions for several enemies at once (X071, PLANNING_APPROXIMATION tooling)."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import coalition as co
from tools.approx import enemy_force as ef
from tools.approx import force_for_date as ffd
from tools.approx import production_plan as pp
from tools.approx import vs_domains as vd
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import tagged
from tools.approx.vs_enemy import Scorer

LAND = ["--top", "1", "--division-limit", "30", "--tank-limit", "5", "--date", "1936.6.1"]


def run(main, args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = main(args)
    return code, buf.getvalue()


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.mark.parametrize("raw", ["HUN,HUN", "HUN,hun", "HUN,ROM", "HUN,", "HUN,XXQ"])
def test_bad_lists_exit_2_in_all_three_tools(raw):
    for main, args in (
            (ef.main, ["--tag", "ROM", "--enemy", raw, "--date", "1936.6.1"]),
            (pp.main, ["--tag", "ROM", "--war-date", "1937.1.1", "--optimise", "vs-enemy", "--enemy", raw,
                       "--candidates", "infantry_equipment_1", "--field", "infantry_10"]),
            (ffd.main, ["--tag", "ROM", "--war-date", "1937.6.1", "--enemy", raw])):
        code, out = run(main, args)
        assert code == 2 and "--enemy" in json.loads(out)["error"]


def test_unresolved_start_divisions_fail_closed():
    code, out = run(ef.main, ["--tag", "ROM", "--enemy", "HUN,BUL", "--date", "1936.6.1"])
    assert code == 2 and "--dlc" in json.loads(out)["error"]


def test_enemy_force_combined_equals_sum_and_single_is_unchanged(zf):
    code, out = run(ef.main, ["--tag", "ROM", "--enemy", "HUN,BUL", "--dlc", "none", "--format", "json"] + LAND)
    assert code == 0, out
    rep = json.loads(out)
    per, comb = rep["per_enemy"], rep["combined"]
    starts = {e: per[e]["start_divisions"]["divisions"]["value"] for e in ("HUN", "BUL")}
    assert comb["weights"]["value"] == starts
    assert comb["fielded_force"]["divisions"]["value"] == sum(starts.values())
    for row in comb["ranking"]["value"]:
        means = {e: [c["score"]["value"] for c in per[e]["grid"] if c["mine"] == row["template_id"]] for e in starts}
        want = sum(starts[e] * sum(s) / len(s) for e, s in means.items()) / sum(starts.values())
        assert row["mean"] == pytest.approx(want)
        assert row["worst_case"] == min(min(s) for s in means.values())
    assert any("theatre split" in u["value"] for u in rep["unresolved"])
    # one enemy: the CLI output is exactly the single-enemy report
    code, single = run(ef.main, ["--tag", "ROM", "--enemy", "HUN"] + LAND)
    direct = ef.build_report(zf, "ROM", "HUN", "1936.6.1", top=1, division_limit=30, tank_limit=5,
                             targets=[], assume=[], start="1936.1.1")
    assert code == 0 and single == json.dumps(direct, indent=1, default=str) + "\n"
    shown = {k: v for k, v in per["HUN"].items() if k != "start_divisions"}
    assert shown == json.loads(single)
    text = ef.render_text(rep)
    assert "Per enemy: HUN" in text and "Per enemy: BUL" in text and "combined enemy divisions" in text


def test_sum_with_unresolved_term_is_unresolved():
    a, b = tagged(3, "APPROXIMATED"), tagged(4, "APPROXIMATED")
    assert co.summed([a, b], "n")["value"] == 7
    c = co.summed([a, tagged(None, "UNRESOLVED")], "n")
    assert c["value"] is None and c["status"] == "UNRESOLVED"


def test_combined_scorer_is_division_weighted():
    a = Scorer(lambda n: (1.0, 0.5), 3, {"enemy": "AAA"})
    b = Scorer(lambda n: (-1.0, -0.5), 1, {"enemy": "BBB"})
    s = co.CombinedScorer({"AAA": a, "BBB": b})
    assert s.enemy_divisions == 4 and s.score(5) == (0.5, 0.25)
    assert s.score(0) == (-1.0, 0.0)
    d = s.describe()
    assert d["enemy"] == "AAA+BBB" and d["distinct_battles_simulated"] == 2 and d["aggregation"] == co.LAND_SEARCH


def test_combined_domains_sum_enemy_forces():
    def part(fighters, ships):
        air = {"tags": {"a": 1}, "lines": {}, "enemy_fighters": fighters,
               "fight": lambda key, planes, enemy: planes / (planes + enemy)}
        naval = {"tags": {"s": 1}, "lines": {}, "enemy_fleet": {"destroyer": ships}, "enemy": [("x", ships)],
                 "fight": lambda mine, enemy: float(sum(n for _, n in enemy))}
        return vd.Domains(vd.DEFAULT_WEIGHTS, "default_equal", air, naval, tagged({}, "APPROXIMATED"))

    d = co.combine_domains({"AAA": part(10, 2), "BBB": part(30, 5)})
    assert d.air["enemy_fighters"] == 40 and d.naval["enemy_fleet"] == {"destroyer": 7}
    assert d.air["score"]({"a": 40}) == pytest.approx(0.5)  # every battle against the summed 40 fighters
    assert d.naval["score"]({"s": 1}) == 7.0


def test_production_plan_two_enemies(zf):
    base = ["--tag", "ROM", "--war-date", "1937.1.1", "--optimise", "vs-enemy", "--candidates",
            "infantry_equipment_1", "artillery_equipment_1", "--field", "infantry_10", "--grid-step", "0.5",
            "--construction-policy", "none", "--format", "json"]
    reps = {}
    for enemy in ("HUN", "BUL", "HUN,BUL"):
        code, out = run(pp.main, base + ["--enemy", enemy])
        assert code == 0, out
        reps[enemy] = json.loads(out)["search"]["value"]["vs_enemy"]
    both = reps["HUN,BUL"]
    assert both["enemy_divisions"] == reps["HUN"]["enemy_divisions"] + reps["BUL"]["enemy_divisions"]
    assert set(both["per_enemy"]) == {"HUN", "BUL"} and "per_enemy" not in reps["HUN"]
    assert both["per_enemy"]["HUN"]["enemy_template"] == reps["HUN"]["enemy_template"]


def test_force_for_date_estimate_and_auto_date():
    args = ["--tag", "ROM", "--war-date", "1937.6.1", "--enemy", "HUN,BUL", "--enemy-model", "ai-files", "--dlc",
            "none", "--tank-roles", "light", "--top", "1", "--tank-limit", "10", "--division-limit", "30",
            "--air-limit", "50", "--ship-limit", "20", "--max-hulls", "1", "--assume-technologies",
            "basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light", "basic_battery", "basic_torpedo",
            "gwtank_chassis", "engine_tech_1", "armor_tech_1", "--format", "json"]
    code, out = run(ffd.main, args)
    assert code == 0, out
    rep = json.loads(out)
    est = rep["enemy_estimate"]
    parts = [est["per_enemy"][e]["start_divisions"]["divisions"]["value"] for e in ("HUN", "BUL")]
    assert est["combined"]["start_divisions"]["value"] == sum(parts)
    assert "combined HUN + BUL" in ffd.render_markdown(rep)

    def resolve(zf, tag, war_date, enemy, save):
        return {"HUN": "1940.1.1", "BUL": "1939.1.1"}[enemy], {"enemy": enemy}

    date, auto = co.war_date_auto(None, "ROM", ["HUN", "BUL"], None, resolve)
    assert date == "1939.1.1" and auto["enemies"] == ["HUN", "BUL"] and set(auto["per_enemy"]) == {"HUN", "BUL"}
