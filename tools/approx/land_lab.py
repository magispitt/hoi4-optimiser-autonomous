"""Land Combat Laboratory: run a user-written battle scenario in the certified Land Combat Simulator (L01a).

PLANNING_APPROXIMATION. A JSON scenario file (keys, units and defaults: ``land_lab_schema.json``) gives a date, two
sides (tag, assumed technologies, one or more division groups, side modifiers), the battle conditions, how the
sides are sized (explicit counts, equal equipment IC, equal manpower) and the engine. Templates are evaluated and
checked for legality by ``division_eval`` (certified Land Designer v0.14), mapped by the certified Designer Combat
Adapter and fought by the certified Land Combat Simulator v2.9, both imported unmodified; nothing here recomputes a
combat formula. Unknown keys, unsupported inputs and illegal templates fail closed (exit 2).

Division stats are SOURCE_DERIVED (Land goldens unrecoverable, so EXPERIMENTAL w.r.t. golden verification); every
battle condition, modifier and technology set is APPROXIMATED; air support, weather, supply-state effects beyond
the out_of_supply fraction, movement and country/idea/MIO stat modifiers not typed in by the user are UNRESOLVED.
Never exactness evidence.

CLI:  python -m tools.approx.land_lab <scenario.json | example name> [--format json|text]
      python -m tools.approx.land_lab --list-examples | --list-doctrine-sources
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import zipfile
from pathlib import Path

from tools.approx import division_eval as de
from tools.approx import division_matchup as dm
from tools.approx.clausewitz import PINNED_ZIP, open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "land_lab/1"
SCENARIO_SCHEMA = "land_lab_scenario/1"
HERE = Path(__file__).resolve().parent
EXAMPLES_DIR = HERE / "land_scenarios"
SPEC = json.loads((HERE / "land_lab_schema.json").read_text(encoding="utf-8"))
SIDES = ("mine", "enemy")
SIZING_MODES = ("explicit", "equal_ic", "equal_manpower")
TACTICS = ("disabled", "catalogue")
MAX_DIVISIONS = 10_000  # simulator DivisionGroup bound
NOT_SUPPORTED = {
    "air_support": "air superiority / CAS is not exposed yet (queued task L01f)",
    "enemy_air_defense_penalty": "air interaction is not exposed yet (queued task L01f)",
    "cas_hp_damage_per_hour": "CAS is not exposed yet (queued task L01f)",
    "cas_org_damage_per_hour": "CAS is not exposed yet (queued task L01f)",
    "enemy_cas_damage_reduction": "divisional anti-air against CAS is not exposed yet (queued task L01f)",
    "weather": "the certified simulator has no weather model",
    "doctrine": "doctrine stat bonuses are not modelled; give tactic unlocks as side doctrine_sources",
}


class LandLabError(dm.MatchupError):
    """Fail-closed error (CLI exit 2)."""


def _section(data, name, where):
    """``data`` must be an object using only the keys of the schema section ``name``."""
    if not isinstance(data, dict):
        raise LandLabError(f"{where} must be a JSON object")
    spec = SPEC[name]
    for key in data:
        if key not in spec:
            why = NOT_SUPPORTED.get(key)
            raise LandLabError(f"{where}: unsupported key {key!r}" + (f": {why}" if why else "")
                               + f"; supported keys: {sorted(spec)}")
    missing = [k for k, v in spec.items() if v.get("required") and k not in data]
    if missing:
        raise LandLabError(f"{where}: missing required key(s) {missing}")
    return data


def _int(value, where, low=1):
    if isinstance(value, bool) or not isinstance(value, int) or value < low:
        raise LandLabError(f"{where} must be an integer >= {low}")
    return value


def _number(value, where):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise LandLabError(f"{where} must be a finite number")
    return value


def check_modifiers(mods, where):
    _section(mods, "modifiers", where)
    for key, value in mods.items():
        spec = SPEC["modifiers"][key]
        _number(value, f"{where}.{key}")
        if spec["type"] == "integer" and not isinstance(value, int):
            raise LandLabError(f"{where}.{key} must be an integer")
        if not spec["min"] <= value <= spec["max"]:
            raise LandLabError(f"{where}.{key} = {value} is outside {spec['min']}..{spec['max']} ({spec['unit']})")
    return mods


def validate_scenario(sc):
    """Structural check against ``land_lab_schema.json``; returns the scenario unchanged."""
    _section(sc, "top", "scenario")
    if sc["schema"] != SCENARIO_SCHEMA:
        raise LandLabError(f"scenario schema must be {SCENARIO_SCHEMA!r}")
    if sc.get("stat_context", "date") not in de.STAT_CONTEXTS:
        raise LandLabError(f"stat_context must be one of {de.STAT_CONTEXTS}")
    sides = sc["sides"]
    if not isinstance(sides, dict) or set(sides) != set(SIDES):
        raise LandLabError("sides must be an object with exactly the keys 'mine' and 'enemy'")
    battle = _section(sc.get("battle", {}), "battle", "battle")
    sizing = _section(sc.get("sizing", {}), "sizing", "sizing")
    engine = _section(sc.get("engine", {}), "engine", "engine")
    for key in ("runs", "seed"):
        if key in engine:
            _int(engine[key], f"engine.{key}", low=0 if key == "seed" else 1)
    for side in SIDES:
        s = _section(sides[side], "side", f"sides.{side}")
        for key, value in (("dlc", sc.get("dlc", [])), ("assume_technologies", s.get("assume_technologies", [])),
                           ("doctrine_sources", s.get("doctrine_sources", []))):
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                raise LandLabError(f"sides.{side}: {key} must be a list of names")
        groups = s["groups"]
        if not isinstance(groups, list) or not groups:
            raise LandLabError(f"sides.{side}.groups must be a non-empty list")
        for i, g in enumerate(groups):
            _section(g, "group", f"sides.{side}.groups[{i}]")
            _int(g["quantity"], f"sides.{side}.groups[{i}].quantity")
        check_modifiers(s.get("modifiers", {}), f"sides.{side}.modifiers")
        if s.get("doctrine_sources") and battle.get("tactics", "disabled") != "catalogue":
            raise LandLabError(f"sides.{side}.doctrine_sources needs battle.tactics 'catalogue'")
    if battle.get("attacker", "mine") not in SIDES:
        raise LandLabError(f"battle.attacker must be one of {SIDES}")
    if battle.get("river", "None") not in dm.RIVERS:
        raise LandLabError(f"battle.river must be one of {dm.RIVERS}")
    if battle.get("tactics", "disabled") not in TACTICS:
        raise LandLabError(f"battle.tactics must be one of {TACTICS}")
    mode = sizing.get("mode", "explicit")
    if mode not in SIZING_MODES:
        raise LandLabError(f"sizing.mode must be one of {SIZING_MODES}")
    given = [k for k in ("reference_side", "budget") if k in sizing]
    if mode == "explicit" and given:
        raise LandLabError(f"sizing.mode 'explicit' takes no {given}")
    if mode != "explicit":
        if len(given) != 1:
            raise LandLabError(f"sizing.mode {mode!r} needs exactly one of reference_side or budget")
        if "budget" in sizing and _number(sizing["budget"], "sizing.budget") <= 0:
            raise LandLabError("sizing.budget must be positive")
        if "reference_side" in sizing and sizing["reference_side"] not in SIDES:
            raise LandLabError(f"sizing.reference_side must be one of {SIDES}")
    return sc


def example_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_scenario(arg):
    """(scenario, directory for relative template paths) from a file path or a bundled example name."""
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise LandLabError(f"scenario {arg!r} not found (file or example name; examples: {example_names()})")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise LandLabError(f"scenario {arg!r} is not valid JSON: {exc}") from exc
    return data, p.parent


def size_counts(weights, unit_values, target):
    """Integer counts (each >= 1) in about the ratio ``weights`` whose total ``sum(n*value)`` is as close to
    ``target`` as this greedy rounding gets (within one division of the largest group's value when the target
    covers one division of every group)."""
    if any(v <= 0 for v in unit_values):
        raise LandLabError("cannot size by budget: a template has zero IC cost or manpower")
    k = target / sum(w * v for w, v in zip(weights, unit_values))
    counts = [max(1, int(math.floor(k * w))) for w in weights]
    total = sum(n * v for n, v in zip(counts, unit_values))
    order = sorted(range(len(counts)), key=lambda i: (-(k * weights[i] - math.floor(k * weights[i])), i))
    for i in order:
        if abs(total + unit_values[i] - target) < abs(total - target):
            counts[i] += 1
            total += unit_values[i]
    if any(n > MAX_DIVISIONS for n in counts):
        raise LandLabError(f"sizing needs more than {MAX_DIVISIONS} divisions in one group")
    return counts


def apply_sizing(groups_by_side, sizing):
    """Set each group's ``quantity`` in place; return the per-side totals report."""
    mode = sizing.get("mode", "explicit")
    attr = {"equal_ic": "ic_cost", "equal_manpower": "manpower"}.get(mode)
    target = sizing.get("budget")
    if attr and "reference_side" in sizing:
        target = sum(g["quantity"] * getattr(g["stats"], attr) for g in groups_by_side[sizing["reference_side"]])
    if attr:
        for side in SIDES:
            if side == sizing.get("reference_side"):
                continue
            groups = groups_by_side[side]
            counts = size_counts([g["quantity"] for g in groups], [getattr(g["stats"], attr) for g in groups], target)
            for g, n in zip(groups, counts):
                g["quantity"] = n
    totals = {side: {"divisions": sum(g["quantity"] for g in gs),
                     "equipment_ic": sum(g["quantity"] * g["stats"].ic_cost for g in gs),
                     "manpower": sum(g["quantity"] * g["stats"].manpower for g in gs),
                     "combat_width": sum(g["quantity"] * g["stats"].width for g in gs)}
              for side, gs in groups_by_side.items()}
    return {"mode": mode, "target": target, "reference_side": sizing.get("reference_side"), "totals": totals}


def tactic_catalogue(sim, zip_path=None):
    """(tactic definitions, doctrine unlock sources) parsed by the simulator from the pinned zip."""
    unlocks = {}
    with zipfile.ZipFile(zip_path or PINNED_ZIP) as zf:
        catalogue = sim.combat_tactics_from_text(zf.read("common/combat_tactics.txt").decode("utf-8-sig"),
                                                 "common/combat_tactics.txt")
        for name in sorted(zf.namelist()):
            if name.startswith("common/doctrines/") and name.endswith(".txt"):
                text = zf.read(name).decode("utf-8-sig")
                if "enable_tactic" in text:
                    for source, tactics in sim.doctrine_tactic_unlocks_from_text(text, name).items():
                        unlocks.setdefault(source, []).extend(t for t in tactics if t not in unlocks.get(source, []))
    return catalogue, unlocks


def build_report(zf, scenario, base_dir=HERE, combat=None, land=None, zip_path=None):
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    sc = validate_scenario(scenario)
    sim, adapter, creport = combat or dm._combat()
    land = land or de._land()
    date, start = sc["date"], sc.get("start", "1936.1.1")
    dlcs, context = tuple(sc.get("dlc", ())), sc.get("stat_context", "date")
    battle_in, engine_in = sc.get("battle", {}), sc.get("engine", {})
    groups_by_side, side_out = {}, {}
    for side in SIDES:
        s = sc["sides"][side]
        try:
            tr = tech_report(zf, s["tag"], date, (), start)
        except TechAtDateError as exc:
            raise LandLabError(f"sides.{side} ({s['tag']}): {exc}") from exc
        techs = list(tr["technologies"]["value"])
        assumed = [t for t in dict.fromkeys(s.get("assume_technologies", [])) if t not in techs]
        groups = []
        for i, g in enumerate(s["groups"]):
            tpl = g["template"]
            if isinstance(tpl, str):
                local = base_dir / tpl
                tpl = de.load_template_arg(str(local) if local.is_file() else tpl)
            ev = de.evaluate(tpl, techs + assumed, dlcs, context, land, raw=True)
            label = f"{side} {tr['tag']} group {i} ({dm.tpl_name(tpl)})"
            spec, stats = dm.adapt_side(adapter, sim, ev, label)
            groups.append({"label": label, "template_name": dm.tpl_name(tpl), "stats": stats, "spec": spec,
                           "quantity": g["quantity"], "unresolved": ev["unresolved"]})
        groups_by_side[side] = groups
        side_out[side] = {"tag": tr["tag"], "technologies": tagged(len(techs), "APPROXIMATED",
                                                                  "count of the tech_at_date set at the date"),
                          "assumed_technologies": tagged(assumed, "APPROXIMATED", "user assertion")}
    sizing = apply_sizing(groups_by_side, sc.get("sizing", {}))

    attacker = battle_in.get("attacker", "mine")
    defender = "enemy" if attacker == "mine" else "mine"
    terrain = dm.terrain_name(sim, battle_in.get("terrain", "plains"))
    tactics = battle_in.get("tactics", "disabled")
    kwargs = {k: battle_in[k] for k in ("river", "fort_level", "attack_directions", "defender_encircled",
                                        "daylight_fraction", "daylight_start_hour", "max_hours") if k in battle_in}
    mixed = any(len(g) > 1 for g in groups_by_side.values())
    engine = engine_in.get("engine", "stochastic" if tactics == "catalogue" or mixed else "both")
    if mixed and engine != "stochastic":
        raise LandLabError("a side with several division groups needs engine 'stochastic' (the simulator's "
                           "expected-value engine requires one homogeneous group per side)")
    if tactics == "catalogue":
        if engine != "stochastic":
            raise LandLabError("catalogue tactics are only supported by the stochastic engine (the simulator's "
                               "expected-value engine cannot average a tactic catalogue)")
        catalogue, unlocks = tactic_catalogue(sim, zip_path)
        kwargs.update(tactics="automatic", tactic_catalog=catalogue, doctrine_tactic_unlocks=unlocks,
                      tactic_trigger_mode="evaluate",
                      attacker_country_tag=side_out[attacker]["tag"], defender_country_tag=side_out[defender]["tag"],
                      attacker_doctrine_sources=list(sc["sides"][attacker].get("doctrine_sources", [])),
                      defender_doctrine_sources=list(sc["sides"][defender].get("doctrine_sources", [])))
    else:
        kwargs["tactics"] = "disabled"

    def factory():
        def army(side):
            return sim.Army(name=side, modifiers=sim.SideModifiers(**sc["sides"][side].get("modifiers", {})),
                            groups=[sim.DivisionGroup(stats=g["stats"], quantity=g["quantity"])
                                    for g in groups_by_side[side]])
        battle = sim.Battle(attacker=army(attacker), defender=army(defender), terrain=terrain, targeting="width",
                            **kwargs)
        try:
            battle.validate()
        except (ValueError, TypeError) as exc:
            raise LandLabError(f"battle setup rejected by the simulator: {exc}") from exc
        return battle

    battle = factory()
    try:
        results = dm.run_engines(sim, factory, engine, engine_in.get("runs", 100), engine_in.get("seed", 1))
    except ValueError as exc:
        if isinstance(exc, dm.MatchupError):
            raise
        raise LandLabError(f"simulator refused the run: {exc}") from exc

    warnings = []
    for side in SIDES:
        role = "attacker" if side == attacker else "defender"
        army = battle.attacker if role == "attacker" else battle.defender
        given = sc["sides"][side].get("modifiers", {})
        effective = {}
        for name, spec in SPEC["modifiers"].items():
            effective[name] = {"value": getattr(army.modifiers, name), "unit": spec["unit"],
                               "source": "user" if name in given else "simulator default"}
            if name in given and spec["applies"] not in ("both", role):
                warnings.append(f"sides.{side}.modifiers.{name} applies only to the {spec['applies']} in the "
                                f"simulator; {side} is the {role}, so it has no effect")
        side_out[side].update(
            role=role, modifiers=tagged(effective, "APPROXIMATED", "user input or simulator default"),
            groups=[{"template": g["template_name"], "quantity": g["quantity"],
                     "division_stats": tagged(g["spec"].to_dict()["division_stats"], "SOURCE_DERIVED",
                                              "certified designer through the certified adapter"),
                     "unresolved": g["unresolved"]} for g in groups_by_side[side]])
    setup = {k: getattr(battle, k) for k in
             ("terrain", "river", "fort_level", "attack_directions", "defender_encircled", "daylight_fraction",
              "daylight_start_hour", "max_hours", "targeting")}
    setup.update(attacker=attacker, tactics=tactics)
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "name": sc.get("name"), "date": date, "enabled_dlcs": list(dlcs), "sources": creport,
        "sides": side_out,
        "sizing": tagged(sizing, "APPROXIMATED", "full-strength equipment IC and manpower of the fielded divisions"),
        "battle": tagged(setup, "APPROXIMATED", "user conditions or simulator defaults"),
        "engine": {"engine": engine, "runs": engine_in.get("runs", 100), "seed": engine_in.get("seed", 1)},
        "results": tagged(results, "APPROXIMATED", dm.SIM_NOTE),
        "warnings": warnings,
        "unresolved": [tagged(u, "UNRESOLVED") for u in (
            "air support, CAS and divisional anti-air interaction are not applied (queued L01f)",
            "weather and season, movement and map-dependent reinforcement are not modelled",
            "doctrine, idea, law, MIO and design-company stat bonuses are applied only if typed in as modifiers",
            "Land division golden corpus unrecoverable: designer stats are not golden-verified")],
    }


def render_text(rep):
    b = rep["battle"]["value"]
    L = [f"{rep['classification']} land_lab: {rep['name'] or 'scenario'} at {rep['date']} (not exactness evidence)",
         f"  battle: {b['terrain']}, river {b['river']}, fort {b['fort_level']}, directions {b['attack_directions']}, "
         f"attacker {b['attacker']}, tactics {b['tactics']}, max hours {b['max_hours']}"]
    for side in SIDES:
        s, t = rep["sides"][side], rep["sizing"]["value"]["totals"][side]
        mix = " + ".join(f"{g['quantity']} x {g['template']}" for g in s["groups"])
        changed = {k: v["value"] for k, v in s["modifiers"]["value"].items() if v["source"] == "user"}
        L.append(f"  {side} {s['tag']} ({s['role']}): {mix}; IC {round(t['equipment_ic'], 1)}, manpower "
                 f"{round(t['manpower'])}, width {round(t['combat_width'], 1)}; modifiers {changed or 'defaults'}")
    r = rep["results"]["value"]
    if "expected" in r:
        e = r["expected"]
        L.append(f"  expected engine: {e['outcome']} after {e['hours']} h; manpower lost attacker "
                 f"{round(e['attacker_manpower_lost'])} / defender {round(e['defender_manpower_lost'])}")
    if "stochastic" in r:
        x = r["stochastic"]
        odds = ", ".join(f"{k} {round(v['probability'], 3)}" for k, v in x["outcomes"].items())
        L.append(f"  stochastic engine, {x['runs']} runs: {odds}; mean {round(x['hours']['mean'], 1)} h")
    L += [f"  WARNING: {w}" for w in rep["warnings"]]
    L += [f"  [UNRESOLVED] {u['value']}" for u in rep["unresolved"]]
    return "\n".join(L)


def main(argv=None):
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.tech_at_date import TechAtDateError
    ap = argparse.ArgumentParser(description="Land Combat Laboratory: run a scenario file in the certified Land "
                                             "Combat Simulator (PLANNING_APPROXIMATION)")
    ap.add_argument("scenario", nargs="?", help="scenario JSON file or bundled example name")
    ap.add_argument("--format", choices=("json", "text"), default="text")
    ap.add_argument("--list-examples", action="store_true")
    ap.add_argument("--list-doctrine-sources", action="store_true")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        if a.list_examples:
            print("\n".join(example_names()))
            return 0
        if a.list_doctrine_sources:
            _, unlocks = tactic_catalogue(dm._combat()[0], a.zip)
            print("\n".join(f"{k}: {', '.join(v)}" for k, v in sorted(unlocks.items())))
            return 0
        if not a.scenario:
            raise LandLabError("give a scenario file or example name")
        scenario, base = load_scenario(a.scenario)
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, scenario, base, zip_path=a.zip)
    except (dm.MatchupError, de.DivisionEvalError, DesignerBridgeError, TechAtDateError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "result": "UNRESOLVED",
                          "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1, default=str) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
