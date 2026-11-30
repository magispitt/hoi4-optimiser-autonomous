"""Two-division matchup with the certified Land Combat Simulator (PLANNING_APPROXIMATION, X026).

Against the expected enemy (1/2): your template at your date versus an enemy tag's template at the same
date, fought in a user-chosen terrain by the certified Land Combat Simulator v2.9.

Pipeline:
  1. technology sets for both tags at the date from ``tools.approx.tech_at_date`` (X013), plus any
     user-asserted technologies per side (APPROXIMATED, listed);
  2. each template (a ``division_eval`` count template / bundled example name, or a full Land Designer
     ``DivisionTemplate`` JSON such as one emitted by ``division_designs`` X017) is evaluated by
     ``division_eval.evaluate`` (X016): certified Land Designer v0.14 legality and full-strength stats;
  3. the designer's own ``DivisionStatResult`` and legality proof go through the certified Designer
     Combat Adapter v1.0 (``adapt_generated_division``: illegal designs are rejected) into the
     simulator's ``DivisionStats``;
  4. a battle is built from those stats and the printed setup, and run through the simulator's
     ``simulate_legacy_workbook_expected`` (deterministic expected-value engine) and/or ``monte_carlo``
     (stochastic engine, seeds ``seed .. seed+runs-1``).

The simulator (01) and adapter (02) are byte-verified against the project manifest and imported
unmodified through ``tools.approx.designer_bridge``; nothing here recomputes a combat formula.

Value tags:
  * division stats: SOURCE_DERIVED (certified designer outputs; Land golden corpus unrecoverable, so
    EXPERIMENTAL w.r.t. golden verification), the adapter mapping SOURCE_DERIVED;
  * battle setup (terrain, river, fort level, division counts, who attacks, max hours, tactics disabled,
    width targeting, neutral side modifiers: full org/strength, no planning/entrenchment/supply penalty)
    and technology availability at the date: APPROXIMATED and printed;
  * generals, doctrines, air support, country/idea modifiers, experience and terrain-specific movement/
    reinforcement from the map: UNRESOLVED (not applied);
  * outcome metrics: APPROXIMATED - exact outputs of the certified simulator, but of an APPROXIMATED
    battle setup.

Never writes to or feeds back into certified v0.89, frozen designers/simulators, exact owners, evidence
or audits; never exactness evidence. Nothing here is specific to a country.

CLI:  python -m tools.approx.division_matchup --tag <TAG> --enemy <TAG> --date <YYYY.M.D>
          --template <json|example> --enemy-template <json|example> [--terrain plains]
          [--attacker mine|enemy] [--divisions N] [--enemy-divisions N] [--river None|Small|Large]
          [--fort-level 0] [--max-hours 336] [--engine both|expected|stochastic] [--runs 100] [--seed 1]
          [--assume-technologies ID ...] [--enemy-assume-technologies ID ...] [--stat-context date|none]
          [--dlc NAME ...] [--start 1936.1.1] [--format json|text|markdown]
"""
from __future__ import annotations

import argparse
import json
import math
import sys

from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "division_matchup/1"
ENGINES = ("both", "expected", "stochastic")
SIDES = ("mine", "enemy")
RIVERS = ("None", "Small", "Large")
MAX_RUNS = 5000
SIM_NOTE = "exact output of the certified Land Combat Simulator v2.9 on the APPROXIMATED battle setup"
UNRESOLVED_ALWAYS = (
    "generals/field marshals (skills, traits, preferred tactics) are not applied",
    "doctrines (grand doctrines, subdoctrines, tactic unlocks) are not applied; tactics are disabled",
    "air support (air superiority, CAS) is not applied",
    "country, idea, MIO/design-company and other stat modifiers are not applied",
    "experience, entrenchment, planning, supply and weather state are not applied",
    "conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them with "
    "--assume-technologies / --enemy-assume-technologies if wanted",
)


class MatchupError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def _combat():
    from tools.approx.designer_bridge import load_combat_source
    sim, sreport = load_combat_source("combat_simulator")
    adapter, areport = load_combat_source("combat_adapter")
    return sim, adapter, {"simulator": sreport, "adapter": areport}


def terrain_name(sim, terrain):
    for name in sim.TERRAINS:
        if name.lower() == str(terrain).strip().lower():
            return name
    raise MatchupError(f"unknown terrain {terrain!r}; choose one of {sorted(t.lower() for t in sim.TERRAINS)}")


def default_count(sim, terrain, width):
    """APPROXIMATED default: as many divisions as fit in the terrain's base combat width (at least 1)."""
    base = sim.TERRAINS[terrain].base_width
    return max(1, int(math.floor(base / width))) if width > 0 else 1


def adapt_side(adapter, sim, evaluation, label):
    """Designer raw results -> (adapter CombatantSpec, simulator DivisionStats); illegal fails closed."""
    if not evaluation.get("evaluated"):
        raise MatchupError(f"{label} template not evaluated: equipment UNRESOLVED "
                           f"({[u['value'] for u in evaluation['unresolved']][:3]})")
    raw = evaluation.get("designer_raw")
    if raw is None:
        raise MatchupError(f"{label} template has no designer stats (UNRESOLVED): {evaluation['stats']}")
    if not evaluation["legality"]["is_legal"]:
        raise MatchupError(f"{label} template is illegal for its technology/DLC set "
                           f"{[i['code'] for i in evaluation['legality']['issues']]}; never repaired")
    try:
        spec = adapter.adapt_generated_division({"stats": raw["stat_result"], "legality": raw["legality_result"]},
                                                name=label)
        stats = spec.to_simulator_division_stats(sim)
    except (adapter.AdapterError, ValueError) as exc:
        raise MatchupError(f"{label}: certified adapter rejected the designer result: {exc}") from exc
    return spec, stats


def build_battle(sim, attacker_stats, attacker_n, defender_stats, defender_n, terrain, river="None",
                 fort_level=0, max_hours=None):
    """A neutral battle: one homogeneous group per side, default SideModifiers, tactics disabled,
    width targeting. Every choice here is APPROXIMATED and reported by ``setup_section``."""
    kwargs = dict(
        attacker=sim.Army(name=attacker_stats.name, groups=[sim.DivisionGroup(stats=attacker_stats, quantity=attacker_n)],
                          modifiers=sim.SideModifiers()),
        defender=sim.Army(name=defender_stats.name, groups=[sim.DivisionGroup(stats=defender_stats, quantity=defender_n)],
                          modifiers=sim.SideModifiers()),
        terrain=terrain, river=river, fort_level=fort_level, tactics="disabled", targeting="width")
    if max_hours is not None:
        kwargs["max_hours"] = max_hours
    battle = sim.Battle(**kwargs)
    try:
        battle.validate()
    except ValueError as exc:
        raise MatchupError(f"battle setup rejected by the simulator: {exc}") from exc
    return battle


def _result_metrics(r):
    keys = ("outcome", "hours", "attacker_manpower_lost", "defender_manpower_lost", "attacker_equipment_ic_lost",
            "defender_equipment_ic_lost", "attacker_all_surviving_org_fraction", "defender_all_surviving_org_fraction",
            "attacker_all_surviving_strength_fraction", "defender_all_surviving_strength_fraction",
            "attacker_routed", "defender_routed", "attacker_destroyed_divisions", "defender_destroyed_divisions")
    return {k: getattr(r, k) for k in keys}


def run_engines(sim, battle_factory, engine="both", runs=100, seed=1):
    """{engine: metrics}. ``battle_factory`` builds a fresh Battle per engine (no shared state)."""
    if engine not in ENGINES:
        raise MatchupError(f"--engine must be one of {ENGINES}")
    if not (isinstance(runs, int) and 1 <= runs <= MAX_RUNS):
        raise MatchupError(f"--runs must be an integer in 1..{MAX_RUNS}")
    out = {}
    if engine in ("both", "expected"):
        r = sim.simulate_legacy_workbook_expected(battle_factory(), include_history=False)
        out["expected"] = {"engine": "legacy_workbook_expected (deterministic expected-value cohort model)",
                           **_result_metrics(r)}
    if engine in ("both", "stochastic"):
        out["stochastic"] = sim.monte_carlo(battle_factory(), runs, seed)
    return out


def _side_view(results, my_role):
    """Re-express attacker/defender metrics from the user's perspective ('mine' vs 'enemy')."""
    en_role = "defender" if my_role == "attacker" else "attacker"
    view = {}
    if "expected" in results:
        e = results["expected"]
        view["expected"] = {"my_win": e["outcome"] == f"{my_role.capitalize()} wins",
                            "enemy_win": e["outcome"] == f"{en_role.capitalize()} wins",
                            "outcome": e["outcome"], "hours": e["hours"],
                            "my_manpower_lost": e[f"{my_role}_manpower_lost"],
                            "enemy_manpower_lost": e[f"{en_role}_manpower_lost"],
                            "my_equipment_ic_lost": e[f"{my_role}_equipment_ic_lost"],
                            "enemy_equipment_ic_lost": e[f"{en_role}_equipment_ic_lost"]}
    if "stochastic" in results:
        s = results["stochastic"]
        oc = s["outcomes"]
        view["stochastic"] = {
            "runs": s["runs"],
            "my_win_probability": oc.get(f"{my_role.capitalize()} wins", {}).get("probability", 0.0),
            "enemy_win_probability": oc.get(f"{en_role.capitalize()} wins", {}).get("probability", 0.0),
            "time_limit_probability": oc.get("Time limit", {}).get("probability", 0.0),
            "mean_hours": s["hours"]["mean"],
            "my_manpower_lost_mean": s[f"{my_role}_manpower_lost"]["mean"],
            "enemy_manpower_lost_mean": s[f"{en_role}_manpower_lost"]["mean"],
            "my_equipment_ic_lost_mean": s[f"{my_role}_equipment_ic_lost"]["mean"],
            "enemy_equipment_ic_lost_mean": s[f"{en_role}_equipment_ic_lost"]["mean"],
        }
    return view


def matchup(sim, adapter, my_eval, enemy_eval, terrain="plains", attacker="mine", divisions=None,
            enemy_divisions=None, river="None", fort_level=0, max_hours=None, engine="both", runs=100, seed=1,
            my_label="mine", enemy_label="enemy"):
    """Core matchup on two division_eval evaluations (``raw=True``). Returns (setup, results, view, sides)."""
    if attacker not in SIDES:
        raise MatchupError(f"--attacker must be one of {SIDES}")
    if river not in RIVERS:
        raise MatchupError(f"--river must be one of {RIVERS}")
    tname = terrain_name(sim, terrain)
    my_spec, my_stats = adapt_side(adapter, sim, my_eval, my_label)
    en_spec, en_stats = adapt_side(adapter, sim, enemy_eval, enemy_label)
    n_my = divisions if divisions is not None else default_count(sim, tname, my_stats.width)
    n_en = enemy_divisions if enemy_divisions is not None else default_count(sim, tname, en_stats.width)
    for n, lab in ((n_my, "--divisions"), (n_en, "--enemy-divisions")):
        if not (isinstance(n, int) and n >= 1):
            raise MatchupError(f"{lab} must be a positive integer")
    if attacker == "mine":
        a, an, d, dn = my_stats, n_my, en_stats, n_en
    else:
        a, an, d, dn = en_stats, n_en, my_stats, n_my

    def factory():
        return build_battle(sim, a, an, d, dn, tname, river, fort_level, max_hours)

    battle = factory()
    setup = {
        "terrain": tagged(tname, "APPROXIMATED", "user-chosen terrain; no province, weather or season effects"),
        "river": tagged(river, "APPROXIMATED", "user choice"),
        "fort_level": tagged(fort_level, "APPROXIMATED", "user choice"),
        "attacker": tagged(attacker, "APPROXIMATED", "user choice: which side attacks"),
        "divisions": tagged({"mine": n_my, "enemy": n_en}, "APPROXIMATED",
                            ("user choice" if divisions is not None and enemy_divisions is not None else
                             "default where not given: as many divisions as fit in the terrain's base combat width")),
        "terrain_width": tagged({"base": sim.TERRAINS[tname].base_width, "extra_per_direction": sim.TERRAINS[tname].extra_width},
                                "SOURCE_DERIVED", "simulator TERRAINS table (validated by its golden test against 00_terrain.txt)"),
        "max_hours": tagged(battle.max_hours, "APPROXIMATED", "simulator default unless given"),
        "tactics": tagged("disabled", "APPROXIMATED", "neutral baseline: no doctrine/general tactic data supplied"),
        "targeting": tagged("width", "APPROXIMATED", "simulator's width-based target selection"),
        "side_modifiers": tagged("simulator defaults (full org/strength; no planning, entrenchment, supply, "
                                 "air or leader modifiers)", "APPROXIMATED", "neutral side modifiers"),
    }
    results = run_engines(sim, factory, engine, runs, seed)
    my_role = "attacker" if attacker == "mine" else "defender"
    sides = {"mine": {"combatant": my_spec.to_dict(), "role": my_role},
             "enemy": {"combatant": en_spec.to_dict(), "role": "defender" if my_role == "attacker" else "attacker"}}
    return setup, results, _side_view(results, my_role), sides


def build_report(zf, tag, enemy, date, template_data, enemy_template_data, *, terrain="plains", attacker="mine",
                 divisions=None, enemy_divisions=None, river="None", fort_level=0, max_hours=None, engine="both",
                 runs=100, seed=1, assume=(), enemy_assume=(), stat_context="date", dlcs=(), start="1936.1.1",
                 combat=None, land=None):
    from tools.approx.division_eval import _land, evaluate
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    sim, adapter, creport = combat or _combat()
    land = land or _land()
    sides_in = {}
    for side, t, tpl, extra in (("mine", tag, template_data, assume), ("enemy", enemy, enemy_template_data, enemy_assume)):
        try:
            tr = tech_report(zf, t, date, (), start)
        except TechAtDateError as exc:
            raise MatchupError(f"{side} ({t}): {exc}") from exc
        techs = list(tr["technologies"]["value"])
        assumed = [x for x in dict.fromkeys(extra) if x not in techs]
        ev = evaluate(tpl, techs + assumed, dlcs, stat_context, land, raw=True)
        sides_in[side] = {"tag": tr["tag"], "technologies": techs, "assumed": assumed, "evaluation": ev}
    setup, results, view, sides = matchup(
        sim, adapter, sides_in["mine"]["evaluation"], sides_in["enemy"]["evaluation"], terrain, attacker, divisions,
        enemy_divisions, river, fort_level, max_hours, engine, runs, seed,
        my_label=f"{sides_in['mine']['tag']} ({tpl_name(template_data)})",
        enemy_label=f"{sides_in['enemy']['tag']} ({tpl_name(enemy_template_data)})")
    side_out = {}
    for side, s in sides_in.items():
        ev = s["evaluation"]
        side_out[side] = {
            "tag": s["tag"], "role": sides[side]["role"],
            "technologies": tagged(len(s["technologies"]), "APPROXIMATED", "count of tech_at_date (X013) set at the date"),
            "assumed_technologies": tagged(s["assumed"], "APPROXIMATED", "user-asserted, not derived") if s["assumed"] else None,
            "template_form": ev["template_form"],
            "legality": ev["legality"],
            "division_stats": {"value": ev["stats"]["value"], "status": "SOURCE_DERIVED",
                               "note": ev["stats"]["note"] + "; " + ev["designer"]["golden_status"]},
            "simulator_division_stats": tagged(sides[side]["combatant"]["division_stats"], "SOURCE_DERIVED",
                                               "certified Designer Combat Adapter v1.0 mapping (adapt_generated_division)"),
            "unresolved": ev["unresolved"],
        }
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "date": date, "stat_context": tagged(stat_context, "APPROXIMATED", "see division_eval"),
        "enabled_dlcs": tagged(list(dlcs), "APPROXIMATED", "user assumption (default none)"),
        "sources": {**creport, "designer": land[1]["bundle"]},
        "sides": side_out, "setup": setup,
        "results": tagged(results, "APPROXIMATED", SIM_NOTE),
        "summary": tagged(view, "APPROXIMATED", SIM_NOTE + "; re-expressed from your side"),
        "unresolved": [tagged(u, "UNRESOLVED") for u in UNRESOLVED_ALWAYS],
    }


def tpl_name(data):
    return str(data.get("name") or data.get("template_id") or "template") if isinstance(data, dict) else "template"


def render_text(rep, markdown=False):
    b = "- " if markdown else "  "
    m, e = rep["sides"]["mine"], rep["sides"]["enemy"]
    L = [("## " if markdown else "") + f"{rep['classification']} division matchup at {rep['date']}: "
         f"{m['tag']} ({m['role']}) vs {e['tag']} ({e['role']}) (not exactness evidence; schema {rep['schema']})"]
    s = rep["setup"]
    L.append(f"{b}setup [APPROXIMATED]: terrain {s['terrain']['value']}, river {s['river']['value']}, fort "
             f"{s['fort_level']['value']}, divisions {s['divisions']['value']}, max hours {s['max_hours']['value']}, "
             "tactics disabled, neutral side modifiers")
    for side in ("mine", "enemy"):
        x = rep["sides"][side]
        st = x["division_stats"]["value"]
        L.append(f"{b}{side} {x['tag']} [SOURCE_DERIVED designer stats]: width {st['combat_width']}, org "
                 f"{round(st['max_organisation'], 2)}, HP {round(st['max_strength'], 2)}, SA {round(st['soft_attack'], 2)}, "
                 f"HA {round(st['hard_attack'], 2)}, def {round(st['defense'], 2)}, brk {round(st['breakthrough'], 2)}, "
                 f"armor {round(st['armor_value'], 2)}, pierce {round(st['ap_attack'], 2)}")
    v = rep["summary"]["value"]
    if "expected" in v:
        x = v["expected"]
        L.append(f"{b}expected engine [APPROXIMATED]: {x['outcome']} after {x['hours']} h; manpower lost mine "
                 f"{round(x['my_manpower_lost'], 1)} / enemy {round(x['enemy_manpower_lost'], 1)}")
    if "stochastic" in v:
        x = v["stochastic"]
        L.append(f"{b}stochastic engine, {x['runs']} runs [APPROXIMATED]: P(my win) {round(x['my_win_probability'], 3)}, "
                 f"P(enemy win) {round(x['enemy_win_probability'], 3)}, P(time limit) {round(x['time_limit_probability'], 3)}; "
                 f"mean {round(x['mean_hours'], 1)} h; mean manpower lost mine {round(x['my_manpower_lost_mean'], 1)} / "
                 f"enemy {round(x['enemy_manpower_lost_mean'], 1)}")
    for u in rep["unresolved"]:
        L.append(f"{b}[{u['status']}] {u['value']}")
    return "\n".join(L)


def main(argv=None):
    from tools.approx.division_eval import STAT_CONTEXTS, example_names, load_template_arg, DivisionEvalError
    ap = argparse.ArgumentParser(description="Two-division matchup with the certified Land Combat Simulator "
                                             "(PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--enemy", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--template", required=True, help=f"JSON file or example name ({', '.join(example_names())})")
    ap.add_argument("--enemy-template", required=True)
    ap.add_argument("--terrain", default="plains")
    ap.add_argument("--attacker", choices=SIDES, default="mine")
    ap.add_argument("--divisions", type=int, default=None)
    ap.add_argument("--enemy-divisions", type=int, default=None)
    ap.add_argument("--river", choices=RIVERS, default="None")
    ap.add_argument("--fort-level", type=int, default=0)
    ap.add_argument("--max-hours", type=int, default=None)
    ap.add_argument("--engine", choices=ENGINES, default="both")
    ap.add_argument("--runs", type=int, default=100)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--enemy-assume-technologies", nargs="*", default=[])
    ap.add_argument("--stat-context", choices=STAT_CONTEXTS, default="date")
    ap.add_argument("--dlc", nargs="*", default=[])
    ap.add_argument("--start", default="1936.1.1")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="json")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.tech_at_date import TechAtDateError
    try:
        mine, enemy = load_template_arg(a.template), load_template_arg(a.enemy_template)
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.enemy, a.date, mine, enemy, terrain=a.terrain, attacker=a.attacker,
                               divisions=a.divisions, enemy_divisions=a.enemy_divisions, river=a.river,
                               fort_level=a.fort_level, max_hours=a.max_hours, engine=a.engine, runs=a.runs,
                               seed=a.seed, assume=a.assume_technologies, enemy_assume=a.enemy_assume_technologies,
                               stat_context=a.stat_context, dlcs=tuple(a.dlc), start=a.start)
    except (MatchupError, DivisionEvalError, DesignerBridgeError, TechAtDateError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED",
                          "result": "UNRESOLVED", "error": str(exc)}))
        return 2
    if a.format == "json":
        print(json.dumps(rep, indent=1, default=str))
    else:
        print(render_text(rep, markdown=a.format == "markdown"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
