"""Land Combat Laboratory: run a user-written battle scenario in the certified Land Combat Simulator (L01a).

PLANNING_APPROXIMATION. A JSON scenario file (keys, units and defaults: ``land_lab_schema.json``) gives a date, two
sides (tag, assumed technologies, one or more division groups, side modifiers), the battle conditions, how the
sides are sized (explicit counts, equal equipment IC, equal manpower) and the engine. Templates are evaluated and
checked for legality by ``division_eval`` (certified Land Designer v0.14), mapped by the certified Designer Combat
Adapter and fought by the certified Land Combat Simulator v2.9, both imported unmodified; nothing here recomputes a
combat formula. Unknown keys, unsupported inputs and illegal templates fail closed (exit 2).

L01g: a side may name ``stat_modifiers`` (doctrine / MIO selection, ``land_modifiers.py``), applied to its division
stats before the adapter under the named additive-stacking assumption (APPROXIMATED).

Division stats are SOURCE_DERIVED (Land goldens unrecoverable, so EXPERIMENTAL w.r.t. golden verification); every
battle condition, modifier and technology set is APPROXIMATED; air support, weather, supply-state effects beyond
the out_of_supply fraction, movement and country/idea/MIO stat modifiers not typed in by the user are UNRESOLVED.
Never exactness evidence.

L01b: reports also classify outcomes (with 95% intervals for stochastic runs), split losses by side, group and
equipment type with their replacement IC, and give hourly organisation/strength trajectories.

L01e: a group may name ``tank_designs`` (user designs or ``tank_designs`` output). The certified tank designer
checks each one for legality with the side's technologies and DLCs and calculates its stats; they replace the
by-date equipment of the sub-units that need that tank archetype (count templates only). A design that cannot be
fielded, or that no sub-unit of the template uses, fails closed with its cause.

L01c: ``--batch`` runs a scenario list or a parameter grid and a one-input sensitivity report
(``land_lab_batch.py``).

CLI:  python -m tools.approx.land_lab <scenario.json | example name> [--format json|text|markdown] [--csv PATH]
      python -m tools.approx.land_lab --batch <batch.json | example name> [--jobs N] [--format ...] [--csv PATH]
      python -m tools.approx.land_lab --list-examples | --list-batches | --list-doctrine-sources
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import csv
import json
import math
import sys
import zipfile
from pathlib import Path

from tools.approx import air_superiority as asup
from tools.approx import budget_guard as bg
from tools.approx import division_eval as de
from tools.approx import division_matchup as dm
from tools.approx import land_cas
from tools.approx import land_modifiers as lm
from tools.approx import research_feed as rf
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
    "air_support": "derived from the side's cas block (planes and design or ground_attack); not typed in",
    "enemy_air_defense_penalty": "air superiority combat against the land force is not exposed",
    "cas_hp_damage_per_hour": "derived from the side's cas block (planes and design or ground_attack); not typed in",
    "cas_org_damage_per_hour": "derived from the side's cas block (planes and design or ground_attack); not typed in",
    "enemy_cas_damage_reduction": "derived from the side's cas block (planes and design or ground_attack); not typed in",
    "weather": "the certified simulator has no weather model",
    "doctrine": "not a key of its own: select doctrine stat bonuses in the side's stat_modifiers block "
                "(tactic unlocks go in side doctrine_sources)",
}


OUTCOMES = {"Attacker wins": "attacker_victory", "Defender wins": "defender_victory", "Time limit": "time_limit",
            "Mutual break": "mutual_break"}
TRAJECTORY_FIELDS = ("engaged", "reserves", "org", "hp", "org_damage_taken", "hp_damage_taken")
LOSS_NOTE = ("division strength lost in the certified simulator x the template's equipment bill and unit IC (certified "
             "designer) x the simulator's combat loss factor, less post-combat recovery; means over runs")


CAS_NOTE = ("certified air CAS kernel (packet SOURCE_INFERRED, validation pending) copied onto the battle by the "
            "cas_land bridge; CAS is constant for the whole battle")
CAS_UNRESOLVED = ("CAS aircraft losses, air superiority, interception, weather and sortie depletion are not "
                  "simulated; the CAS hit chance is unverified (hit_model)")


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
        if "cas" in s:
            try:
                land_cas.check_block(s["cas"], f"sides.{side}.cas")
            except land_cas.CasError as exc:
                raise LandLabError(str(exc)) from exc
        if rf.KEY in s and (not isinstance(s[rf.KEY], str) or not s[rf.KEY]):
            raise LandLabError(f"sides.{side}.{rf.KEY} must be a research_lab schedule file path or example name")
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
    if "max_budget_gap" in sizing and not 0 <= _number(sizing["max_budget_gap"], "sizing.max_budget_gap") < 1:
        raise LandLabError("sizing.max_budget_gap must be at least 0 and below 1")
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


DESIGN_KEYS = ("schema_version", "name", "chassis", "role", "modules", "upgrades")
TANK_NOTE = ("certified tank designer v0.14: legality with the side's technologies and DLCs, equipment stats and "
             "resources; reliability and fuel are reported as stats only and have no effect on the battle")


def _design_ref(ref, base_dir, where):
    """(design object, source text) from an inline design, a design file or ``tank_designs`` JSON output
    (``path`` = its first listed design, ``path#2`` = its second)."""
    source = "inline design"
    if isinstance(ref, str):
        path, _, rank = ref.partition("#")
        local = base_dir / path
        p = local if local.is_file() else Path(path)
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise LandLabError(f"{where}: cannot read design file {path!r}: {exc}") from exc
        source = ref
        if isinstance(data, dict) and "designs" in data:
            listed = data["designs"]
            n = 1 if not rank else int(rank) if rank.isdigit() else 0
            if not isinstance(listed, list) or not 1 <= n <= len(listed):
                raise LandLabError(f"{where}: {ref!r} has no listed design number {rank or 1}")
            data = listed[n - 1].get("design")
        elif rank:
            raise LandLabError(f"{where}: {ref!r}: '#{rank}' applies only to tank_designs output")
        ref = data
    if not isinstance(ref, dict):
        raise LandLabError(f"{where}: a tank design is a JSON object or a path to one")
    unknown = sorted(set(ref) - set(DESIGN_KEYS))
    if unknown or "chassis" not in ref:
        raise LandLabError(f"{where}: a tank design needs 'chassis' and uses only {list(DESIGN_KEYS)}"
                           + (f"; unknown {unknown}" if unknown else ""))
    return ref, source


def _tank_design(mod, data, where):
    modules, upgrades = data.get("modules", {}), data.get("upgrades", {})
    try:
        if isinstance(modules, list):
            modules = {m["slot"]: m["module"] for m in modules}
        if isinstance(upgrades, list):
            upgrades = {u["upgrade"]: u["level"] for u in upgrades}
        return mod.TankDesign.from_mapping(data["chassis"], modules, upgrades, role=data.get("role", "armor"),
                                           name=data.get("name"))
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise LandLabError(f"{where}: not a tank design: {type(exc).__name__}: {exc}") from exc


def designed_profiles(refs, technologies, dlcs, land, cache, base_dir, where):
    """({equipment archetype: EquipmentProfile}, [design report rows]) from the certified tank designer."""
    mod, _, full = land
    if not isinstance(refs, list):
        raise LandLabError(f"{where} must be a list of tank designs")
    calc = cache.get("tank_calculator", ["land"], lambda: mod.TankStatCalculator.from_compiled(full))
    ctx = mod.TankDesignContext.from_dict({"game_version": "1.19.2", "country_tag": None,
                                           "enabled_dlcs": list(dlcs), "technologies": sorted(technologies)})
    profiles, rows = {}, []
    for i, ref in enumerate(refs):
        at = f"{where}[{i}]"
        data, source = _design_ref(ref, base_dir, at)
        design = _tank_design(mod, data, at)
        label = design.name or design.design_id
        try:
            result = calc.calculate(design, ctx)
        except mod.TankStatCalculationError as exc:
            legality = exc.args[1] if len(exc.args) > 1 else getattr(exc, "legality", None)
            issues = legality.to_dict().get("issues", []) if legality is not None else []
            causes = "; ".join(f"{x['code']}: {x['message']}" for x in issues if x.get("severity") == "error")
            raise LandLabError(f"{at}: design {label!r} cannot be fielded with this side's technologies and DLCs "
                               f"{list(dlcs)}: {causes or exc}") from exc
        except (KeyError, ValueError) as exc:
            raise LandLabError(f"{at}: design {label!r} is not known to the tank designer: {exc}") from exc
        profile = mod.EquipmentProfile.from_tank_result(result)
        if profile.archetype_id in profiles:
            raise LandLabError(f"{at}: two designs for {profile.archetype_id}; give one per tank archetype")
        profiles[profile.archetype_id] = profile
        rows.append({"name": label, "source": source, "design_id": result.design_id,
                     "archetype": profile.archetype_id, "design": design.to_dict(),
                     "stats": dict(profile.stats), "resources": dict(profile.resources)})
    return profiles, rows


def designed_template(tpl, profiles, techs, land, cache, where):
    """A count template with the designed equipment, as the designer's full DivisionTemplate JSON."""
    mod, _, full = land
    if not isinstance(tpl, dict) or "regiments" in tpl:
        raise LandLabError(f"{where}: tank_designs applies to count templates; a full DivisionTemplate already "
                           "carries its equipment")
    bcat, rules, _, _ = de.designer_objects(mod, full)
    built, resolutions, unresolved, _, _ = de.build_count_template(mod, (bcat, rules, full), tpl,
                                                                   sorted(set(techs)), profiles)
    unused = sorted(set(profiles) - {r["requirement"] for r in resolutions})
    if unused:
        raise LandLabError(f"{where}: no sub-unit of template {dm.tpl_name(tpl)!r} uses a design of {unused}")
    bare = bare_chassis({"equipment_resolution": [r for r in resolutions if r["requirement"] not in profiles]},
                        land, cache)
    if bare:
        raise LandLabError(f"{where}: template {dm.tpl_name(tpl)!r} also needs a tank design for {bare}")
    if built is None:
        raise LandLabError(f"{where}: template {dm.tpl_name(tpl)!r} still lacks equipment: "
                           + "; ".join(str(u["value"]) for u in unresolved))
    return built.to_dict()


def bare_chassis(ev, land, cache):
    """Modular tank chassis the by-date equipment rule put into a count template (empty when none)."""
    resolutions = ev["equipment_resolution"]
    if not isinstance(resolutions, list):
        return []  # full DivisionTemplate: the user's own equipment
    mod, _, full = land
    chassis = cache.get("tank_chassis", ["land"], lambda: frozenset(mod.TankCatalog.from_compiled(full).chassis))
    return sorted({r["equipment"]["value"] for r in resolutions if r["equipment"]["value"] in chassis})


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
    """Set each group's ``quantity`` in place; return the per-side totals report with the actual budget ratio.

    Budget sizing whose ratio is outside 1 +/- ``max_budget_gap`` is retried with both sides scaled up by the smallest
    whole multiple that fits (at most ``bg.MAX_SCALED_DIVISIONS`` a side); if none fits the sizing is unchanged."""
    mode = sizing.get("mode", "explicit")
    attr = {"equal_ic": "ic_cost", "equal_manpower": "manpower"}.get(mode)
    target = sizing.get("budget")
    ref = sizing.get("reference_side")
    gap = float(sizing.get("max_budget_gap", bg.DEFAULT_MAX_BUDGET_GAP))
    scale = 1
    if attr:
        original = {side: [g["quantity"] for g in groups_by_side[side]] for side in SIDES}

        def sized(k):
            counts = {}
            goal = target
            if ref:
                goal = k * sum(n * getattr(g["stats"], attr) for n, g in zip(original[ref], groups_by_side[ref]))
                counts[ref] = [k * n for n in original[ref]]
            for side in SIDES:
                if side != ref:
                    groups = groups_by_side[side]
                    counts[side] = size_counts(original[side], [getattr(g["stats"], attr) for g in groups],
                                               goal if ref else k * target)
            values = {side: sum(n * getattr(g["stats"], attr) for n, g in zip(counts[side], groups_by_side[side]))
                      for side in SIDES}
            return counts, bg.ratio(values["mine"], values["enemy"]), goal if ref else k * target

        chosen = sized(1)
        if not bg.within(chosen[1], gap):
            for k in range(2, bg.MAX_SCALED_DIVISIONS + 1):
                try:
                    option = sized(k)
                except LandLabError:
                    break
                if any(sum(option[0][side]) > bg.MAX_SCALED_DIVISIONS for side in SIDES):
                    break
                if bg.within(option[1], gap):
                    chosen, scale = option, k
                    break
        counts, _, target = chosen
        for side in SIDES:
            for g, n in zip(groups_by_side[side], counts[side]):
                g["quantity"] = n
    totals = {side: {"divisions": sum(g["quantity"] for g in gs),
                     "equipment_ic": sum(g["quantity"] * g["stats"].ic_cost for g in gs),
                     "manpower": sum(g["quantity"] * g["stats"].manpower for g in gs),
                     "combat_width": sum(g["quantity"] * g["stats"].width for g in gs)}
              for side, gs in groups_by_side.items()}
    ic = bg.ratio(totals["mine"]["equipment_ic"], totals["enemy"]["equipment_ic"])
    men = bg.ratio(totals["mine"]["manpower"], totals["enemy"]["manpower"])
    value = men if mode == "equal_manpower" else ic
    return {"mode": mode, "target": target, "reference_side": ref, "totals": totals, "budget_ratio": value,
            "ic_ratio": ic, "manpower_ratio": men, "scale": scale, "max_budget_gap": gap,
            "within_budget_tolerance": bg.within(value, gap) if attr else None}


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


@contextlib.contextmanager
def loss_recorder(sim):
    """Observe, without changing, the strength each group loses: the simulator's own two loss functions are
    wrapped, their results returned unchanged, and restored on exit. Yields
    {"expected"|"stochastic": {group label: summed lost strength in division equivalents}}."""
    individual, cohort = sim._individual_losses, sim._cohort_losses
    seen = {"expected": {}, "stochastic": {}}

    def add(engine, name, value):
        seen[engine][name] = seen[engine].get(name, 0.0) + value

    def individual_losses(states, multiplier):
        for s in states:
            add("stochastic", s.stats.name, s.hp_damage_taken / s.stats.hp)
        return individual(states, multiplier)

    def cohort_losses(side, multiplier):
        add("expected", side.stats.name, side.cumulative_hp_damage / side.stats.hp)
        return cohort(side, multiplier)

    sim._individual_losses, sim._cohort_losses = individual_losses, cohort_losses
    try:
        yield seen
    finally:
        sim._individual_losses, sim._cohort_losses = individual, cohort


def side_losses(sim, groups, equivalents, runs, casualty_multiplier):
    """Mean losses of one side: manpower, equipment by type and replacement IC, per group and in total."""
    total, rows, manpower = {}, [], 0.0
    for g in groups:
        lost = equivalents.get(g["label"], 0.0) / runs
        stats = g["stats"]
        kept = sim.CONSTANTS.equipment_combat_loss_factor * (1.0 - stats.post_combat_equipment_recovery)
        men = lost * stats.manpower * (1.0 - stats.casualty_trickleback) * casualty_multiplier
        equipment = {}
        for req in g["equipment"]:
            units = lost * req["quantity"] * kept
            for book in (equipment, total):
                row = book.setdefault(req["equipment_id"], {"units": 0.0, "unit_ic": req["unit_ic"],
                                                            "replacement_ic": 0.0})
                row["units"] += units
                row["replacement_ic"] += units * req["unit_ic"]
        manpower += men
        rows.append({"template": g["template_name"], "quantity": g["quantity"], "division_equivalents_lost": lost,
                     "manpower": men, "equipment": equipment,
                     "replacement_ic": sum(v["replacement_ic"] for v in equipment.values())})
    return {"manpower": manpower, "equipment": total,
            "replacement_ic": sum(v["replacement_ic"] for v in total.values()), "groups": rows}


def classify_outcomes(sim, results, attacker):
    defender = "enemy" if attacker == "mine" else "mine"
    winner = {"attacker_victory": attacker, "defender_victory": defender}
    out = {}
    if "expected" in results:
        e = results["expected"]
        kind = OUTCOMES.get(e["outcome"], e["outcome"])
        out["expected"] = {"classification": kind, "winner": winner.get(kind), "hours": e["hours"]}
    if "stochastic" in results:
        x = results["stochastic"]
        counts = {k: 0 for k in OUTCOMES.values()}
        for name, v in x["outcomes"].items():
            kind = OUTCOMES.get(name, name)
            counts[kind] = counts.get(kind, 0) + v["count"]
        probabilities = {}
        for kind, count in counts.items():
            low, high = sim._wilson_interval(count, x["runs"])
            probabilities[kind] = {"count": count, "probability": count / x["runs"],
                                   "ci95_lower": low, "ci95_upper": high}
        out["stochastic"] = {"runs": x["runs"], "probabilities": probabilities,
                             "mine_victory_probability": probabilities[f"{'attacker' if attacker == 'mine' else 'defender'}_victory"]["probability"],
                             "enemy_victory_probability": probabilities[f"{'attacker' if attacker == 'enemy' else 'defender'}_victory"]["probability"],
                             "hours": x["hours"]}
    return out


def trajectory(result, attacker):
    """One row per fought hour (0 .. hours-1) from the simulator's hourly records, expressed as mine / enemy.
    org and hp are the totals of the divisions engaged in that hour, as the simulator records them."""
    prefix = {"mine": "attacker", "enemy": "defender"} if attacker == "mine" else {"mine": "defender",
                                                                                 "enemy": "attacker"}
    rows = []
    for r in result.history:
        if r.hour >= result.hours:
            continue  # the expected engine also records the terminal state; it is not a fought hour
        row = {"hour": r.hour}
        for side, role in prefix.items():
            row.update({f"{side}_engaged": getattr(r, f"{role}_engaged"),
                        f"{side}_reserves": getattr(r, f"{role}_reserves"),
                        f"{side}_org": getattr(r, f"{role}_org"), f"{side}_hp": getattr(r, f"{role}_hp"),
                        f"{side}_org_damage_taken": getattr(r, f"org_damage_to_{role}"),
                        f"{side}_hp_damage_taken": getattr(r, f"hp_damage_to_{role}")})
        rows.append(row)
    return rows


def write_csv(report, path):
    columns = ["engine", "seed", "hour"] + [f"{s}_{f}" for s in SIDES for f in TRAJECTORY_FIELDS]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, columns)
        writer.writeheader()
        for engine, t in report["trajectories"]["value"].items():
            for row in t["records"]:
                writer.writerow({"engine": engine, "seed": t["seed"], **row})


class Cache:
    """Results shared between the scenarios of one batch (technology sets, evaluated templates, tactic
    catalogue), with hit and miss counts. Cached values are read, never modified."""

    def __init__(self):
        self.store, self.counts = {}, {}

    def get(self, kind, key, build):
        count = self.counts.setdefault(kind, {"hits": 0, "misses": 0})
        full = (kind, json.dumps(key, sort_keys=True, default=str))
        if full in self.store:
            count["hits"] += 1
        else:
            count["misses"] += 1
            self.store[full] = build()
        return self.store[full]


def air_superiority_section(zf, scenario, sides, base_dir, base_report, kw):
    """L04b: the battle rerun under each provisional air-superiority alternative, beside the run without it."""
    from tools.approx import land_lab_batch as lb
    inputs, names = {}, []
    for side in SIDES:
        block = scenario["sides"][side].get("cas", {}).get("air_superiority")
        if block is None:
            continue
        where = f"sides.{side}.cas.air_superiority"
        try:
            share, source = asup.resolve(zf, block, sides[side]["tag"], base_dir, where)
        except asup.AirSuperiorityError as exc:
            raise LandLabError(str(exc)) from exc
        inputs[side] = {"share": share, **source}
        names += [n for n in block.get("alternatives", list(asup.ALTERNATIVES)) if n not in names]
    if not inputs:
        return None
    if len(inputs) == 2 and sum(x["share"] for x in inputs.values()) > 1 + 1e-9:
        raise LandLabError("air_superiority shares of the two sides add up to more than 1")
    rows = [{"alternative": "no_air_superiority_input", "assumption": "the CAS wings are unaffected (L01f)",
             "planes": {s: scenario["sides"][s]["cas"]["planes"] for s in inputs},
             **lb.summarise(base_report)}]
    for name in names:
        sc, scale, planes = copy.deepcopy(scenario), {}, {}
        for side in SIDES:
            cas = sc["sides"][side].get("cas")
            if cas is None:
                continue
            block = cas.pop("air_superiority", None)
            if block is None:
                continue
            share = inputs[side]["share"]
            chosen = name in block.get("alternatives", list(asup.ALTERNATIVES))
            if not chosen:
                planes[side] = cas["planes"]
                continue
            planes[side] = math.floor(cas["planes"] * share + 1e-9) if name == "planes_by_share" else cas["planes"]
            if planes[side] < 1 or share == 0:
                planes[side] = 0
                del sc["sides"][side]["cas"]
            elif name == "planes_by_share":
                cas["planes"] = planes[side]
            else:
                scale[side] = share
        rep = build_report(zf, sc, cas_scale=scale, **kw)
        rows.append({"alternative": name, "assumption": asup.ALTERNATIVES[name], "planes": planes,
                     **lb.summarise(rep)})
    return {"inputs": inputs, "rows": rows}


def build_report(zf, scenario, base_dir=HERE, combat=None, land=None, zip_path=None, cache=None, cas_scale=None):
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    sc = validate_scenario(scenario)
    sim, adapter, creport = combat or dm._combat()
    land = land or de._land()
    cache = cache or Cache()
    if rf.uses_schedule(sc):  # L06c: one plain run per research completion estimate
        from tools.approx import land_lab_batch as lb
        from tools.approx.designer_bridge import DesignerBridgeError

        def plain(variant):
            return build_report(zf, variant, base_dir, (sim, adapter, creport), land, zip_path, cache, cas_scale)

        return rf.run(zf, sc, base_dir, plain, lb.summarise, LandLabError,
                      (dm.MatchupError, de.DivisionEvalError, DesignerBridgeError))
    date, start = sc["date"], sc.get("start", "1936.1.1")
    dlcs, context = tuple(sc.get("dlc", ())), sc.get("stat_context", "date")
    battle_in, engine_in = sc.get("battle", {}), sc.get("engine", {})
    groups_by_side, side_out, overlays, scopes = {}, {}, {}, None
    for side in SIDES:
        s = sc["sides"][side]
        try:
            tr = cache.get("technologies", [s["tag"], date, start],
                           lambda: tech_report(zf, s["tag"], date, (), start))
        except TechAtDateError as exc:
            raise LandLabError(f"sides.{side} ({s['tag']}): {exc}") from exc
        techs = list(tr["technologies"]["value"])
        assumed = [t for t in dict.fromkeys(s.get("assume_technologies", [])) if t not in techs]
        groups, mods, overlay_rows = [], None, []
        if "stat_modifiers" in s:
            mods, source = lm.resolve(zf, s["stat_modifiers"], tr["tag"], date, base_dir, cache,
                                      f"sides.{side}.stat_modifiers", LandLabError)
            scopes = scopes or cache.get("modifier_scopes", [str(zip_path)], lambda: lm.mo.Scopes(zf))
            overlays[side] = (source, overlay_rows)
        for i, g in enumerate(s["groups"]):
            tpl = g["template"]
            if isinstance(tpl, str):
                local = base_dir / tpl
                tpl = de.load_template_arg(str(local) if local.is_file() else tpl)
            designs = []
            name = dm.tpl_name(tpl)
            if "tank_designs" in g:
                where = f"sides.{side}.groups[{i}]"
                profiles, designs = designed_profiles(g["tank_designs"], techs + assumed, dlcs, land, cache,
                                                      base_dir, f"{where}.tank_designs")
                if profiles:
                    tpl = designed_template(tpl, profiles, techs + assumed, land, cache, where)
                    tpl["name"] = name
            ev = cache.get("templates", [tpl, sorted(set(techs + assumed)), list(dlcs), context],
                           lambda: de.evaluate(tpl, techs + assumed, dlcs, context, land, raw=True))
            bare = bare_chassis(ev, land, cache)
            if bare:
                raise LandLabError(f"sides.{side}.groups[{i}]: template {name!r} needs a tank design for {bare}: "
                                   "without one the by-date rule would field a bare chassis with no armament; give "
                                   "tank_designs")
            label = f"{side} {tr['tag']} group {i} ({dm.tpl_name(tpl)})"
            if mods is not None and ev.get("designer_raw") is not None:
                ev, row = lm.apply(ev, mods, scopes)
                overlay_rows.append({"template": name, **row})
            spec, stats = dm.adapt_side(adapter, sim, ev, label)
            groups.append({"label": label, "template_name": name, "stats": stats, "spec": spec, "designs": designs,
                           "quantity": g["quantity"], "unresolved": ev["unresolved"],
                           "air_attack": float(ev["designer_raw"]["stat_result"]["stats"]["air_attack"]),
                           "equipment": ev["designer_raw"]["stat_result"]["equipment_requirements"]})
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
        catalogue, unlocks = cache.get("tactic_catalogue", [str(zip_path)], lambda: tactic_catalogue(sim, zip_path))
        kwargs.update(tactics="automatic", tactic_catalog=catalogue, doctrine_tactic_unlocks=unlocks,
                      tactic_trigger_mode="evaluate",
                      attacker_country_tag=side_out[attacker]["tag"], defender_country_tag=side_out[defender]["tag"],
                      attacker_doctrine_sources=list(sc["sides"][attacker].get("doctrine_sources", [])),
                      defender_doctrine_sources=list(sc["sides"][defender].get("doctrine_sources", [])))
    else:
        kwargs["tactics"] = "disabled"

    wings, cas_report = {}, {}
    for side in SIDES:
        if "cas" not in sc["sides"][side]:
            continue
        where = f"sides.{side}.cas"
        try:
            block = land_cas.check_block(sc["sides"][side]["cas"], where)
            aircraft, source = land_cas.wing(zf, block, side_out[side]["tag"], date,
                                             sc["sides"][side].get("assume_technologies", []), dlcs,
                                             sc.get("start", "1936.1.1"), where)
        except land_cas.CasError as exc:
            raise LandLabError(str(exc)) from exc
        wings[side] = (block, aircraft, source)

    def apply_cas(battle):
        for side, (block, aircraft, source) in wings.items():
            target = groups_by_side["enemy" if side == "mine" else "mine"]
            divisions = sum(g["quantity"] for g in target)
            air_attack = sum(g["quantity"] * g["air_attack"] for g in target) / divisions
            width = min(sum(g["quantity"] * g["stats"].width for g in target), sim.battle_width(battle))
            result = land_cas.mission(aircraft, block, width, air_attack)
            if side in (cas_scale or {}):
                result = asup.scale_result(result, cas_scale[side])
            land_cas.apply(battle, result, "attacker" if side == attacker else "defender")
            cas_report[side] = {"inputs": block, "wing": source, "target_divisional_air_attack": air_attack,
                                "target_engaged_width": width, "kernel_result": result}

    def factory():
        def army(side):
            return sim.Army(name=side, modifiers=sim.SideModifiers(**sc["sides"][side].get("modifiers", {})),
                            groups=[sim.DivisionGroup(stats=g["stats"], quantity=g["quantity"])
                                    for g in groups_by_side[side]])
        battle = sim.Battle(attacker=army(attacker), defender=army(defender), terrain=terrain, targeting="width",
                            **kwargs)
        apply_cas(battle)
        try:
            battle.validate()
        except (ValueError, TypeError) as exc:
            raise LandLabError(f"battle setup rejected by the simulator: {exc}") from exc
        return battle

    battle = factory()
    runs, seed = engine_in.get("runs", 100), engine_in.get("seed", 1)
    histories = {}
    try:
        with loss_recorder(sim) as recorded:
            results = dm.run_engines(sim, factory, engine, runs, seed)
        if "expected" in results:
            histories["expected"] = (None, sim.simulate_legacy_workbook_expected(factory(), include_history=True))
        if "stochastic" in results:
            histories["stochastic"] = (seed, sim.simulate_stochastic(factory(), seed, include_history=True))
    except ValueError as exc:
        if isinstance(exc, dm.MatchupError):
            raise
        raise LandLabError(f"simulator refused the run: {exc}") from exc

    losses = {}
    for name in results:
        n = runs if name == "stochastic" else 1
        losses[name] = {side: side_losses(sim, groups_by_side[side], recorded[name], n,
                                          battle.manpower_casualty_multiplier) for side in SIDES}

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
                     "unresolved": g["unresolved"],
                     **({"tank_designs": tagged(g["designs"], "SOURCE_DERIVED", TANK_NOTE)} if g["designs"] else {})}
                    for g in groups_by_side[side]])
        if side in overlays:
            side_out[side]["stat_modifiers"] = lm.side_section(*overlays[side])
    setup = {k: getattr(battle, k) for k in
             ("terrain", "river", "fort_level", "attack_directions", "defender_encircled", "daylight_fraction",
              "daylight_start_hour", "max_hours", "targeting")}
    setup.update(attacker=attacker, tactics=tactics)
    report = {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "name": sc.get("name"), "date": date, "enabled_dlcs": list(dlcs), "sources": creport,
        "sides": side_out,
        "sizing": tagged(sizing, "APPROXIMATED", "full-strength equipment IC and manpower of the fielded divisions"),
        "battle": tagged(setup, "APPROXIMATED", "user conditions or simulator defaults"),
        "engine": {"engine": engine, "runs": runs, "seed": seed},
        "results": tagged(results, "APPROXIMATED", dm.SIM_NOTE),
        "outcomes": tagged(classify_outcomes(sim, results, attacker), "APPROXIMATED", dm.SIM_NOTE),
        "losses": tagged(losses, "APPROXIMATED", LOSS_NOTE),
        "trajectories": tagged({name: {"seed": s, "records": trajectory(r, attacker)}
                                for name, (s, r) in histories.items()}, "APPROXIMATED",
                               "hourly records of one simulator run (stochastic: the first seed only, not a mean)"),
        "warnings": warnings,
        **({"cas": tagged(cas_report, "APPROXIMATED", CAS_NOTE)} if cas_report else {}),
        "unresolved": [tagged(u, "UNRESOLVED") for u in (
            (CAS_UNRESOLVED if cas_report else "no CAS or air support applied (no side has a cas block)"),
            "weather and season, movement and map-dependent reinforcement are not modelled",
            ("doctrine and MIO stat bonuses are applied only from a side's stat_modifiers selection; idea, law and "
             "design-company bonuses only if typed in as modifiers" if overlays else
             "doctrine, idea, law, MIO and design-company stat bonuses are applied only if typed in as modifiers"),
            "equipment capture, attrition and reliability losses are not modelled; losses are combat losses only",
            "Land division golden corpus unrecoverable: designer stats are not golden-verified",
            *((lm.LIMITS,) if overlays else ()))],
    }
    section = air_superiority_section(zf, sc, side_out, base_dir, report,
                                      dict(base_dir=base_dir, combat=(sim, adapter, creport), land=land,
                                           zip_path=zip_path, cache=cache))
    if section:
        report["air_superiority"] = tagged(section, "APPROXIMATED", "PROVISIONAL alternatives; the engine's rule "
                                           "is UNRESOLVED; every other section of this report ignores air "
                                           "superiority")
        report["unresolved"].append(tagged(asup.UNRESOLVED, "UNRESOLVED"))
    return report


def modifier_lines(rep):
    return [x for side in SIDES if "stat_modifiers" in rep["sides"][side]
            for x in lm.lines(side, rep["sides"][side]["stat_modifiers"])]


def cas_lines(rep):
    return [f"  CAS ({side}): {c['inputs']['planes']} planes, ground attack {c['wing']['ground_attack']}, "
            f"{c['inputs']['hit_model']}; org/strength damage per hour before anti-air "
            f"{c['kernel_result']['pre_aa_org_damage_per_hour']:.3f}/"
            f"{c['kernel_result']['pre_aa_str_damage_per_hour']:.3f}; divisional air attack "
            f"{c['target_divisional_air_attack']:.1f} removes {c['kernel_result']['target_aa_damage_reduction']:.0%}"
            for side, c in rep.get("cas", {}).get("value", {}).items()]


AS_HEAD = ("alternative", "CAS planes", "outcome", "hours", "mine repl. IC", "enemy repl. IC", "mine mp lost",
           "enemy mp lost")


def air_superiority_table(rep):
    s = rep["air_superiority"]["value"]
    shares = ", ".join(f"{side} {x['share']:.3f} ({x['source']})" for side, x in s["inputs"].items())
    rows = [(r["alternative"], ", ".join(f"{k} {v}" for k, v in r["planes"].items()), r["outcome"],
             f"{r['hours']:.1f}", f"{r['mine_replacement_ic']:.1f}", f"{r['enemy_replacement_ic']:.1f}",
             f"{r['mine_manpower_lost']:.0f}", f"{r['enemy_manpower_lost']:.0f}") for r in s["rows"]]
    notes = [f"{r['alternative']}: {r['assumption']}" for r in s["rows"]]
    return shares, rows, notes


def air_superiority_lines(rep):
    if "air_superiority" not in rep:
        return []
    shares, rows, notes = air_superiority_table(rep)
    return ([f"  air superiority share: {shares}; results above ignore it", "  " + " | ".join(AS_HEAD)]
            + ["  " + " | ".join(r) for r in rows] + ["  - " + n for n in notes])


RESEARCH_COLUMNS = (("hours", lambda r: f"{r['hours']:.1f}"),
                    ("mine repl. IC", lambda r: f"{r['mine_replacement_ic']:.1f}"),
                    ("enemy repl. IC", lambda r: f"{r['enemy_replacement_ic']:.1f}"))


def render_text(rep):
    b = rep["battle"]["value"]
    L = [f"{rep['classification']} land_lab: {rep['name'] or 'scenario'} at {rep['date']} (not exactness evidence)",
         f"  battle: {b['terrain']}, river {b['river']}, fort {b['fort_level']}, directions {b['attack_directions']}, "
         f"attacker {b['attacker']}, tactics {b['tactics']}, max hours {b['max_hours']}"]
    for side in SIDES:
        s, t = rep["sides"][side], rep["sizing"]["value"]["totals"][side]
        mix = " + ".join(f"{g['quantity']} x {g['template']}" for g in s["groups"])
        changed = {k: v["value"] for k, v in s["modifiers"]["value"].items() if v["source"] == "user"}
        for g in s["groups"]:
            for d in g.get("tank_designs", {}).get("value", []):
                L.append(f"  {side} {g['template']} tank design {d['name']}: "
                         + ", ".join(f"{k} {d['stats'].get(k, 0.0):.6g}" for k in DESIGN_STATS))
        L.append(f"  {side} {s['tag']} ({s['role']}): {mix}; IC {round(t['equipment_ic'], 1)}, manpower "
                 f"{round(t['manpower'])}, width {round(t['combat_width'], 1)}; modifiers {changed or 'defaults'}")
    L.append("  " + budget_line(rep))
    r = rep["results"]["value"]
    if "expected" in r:
        e = r["expected"]
        L.append(f"  expected engine: {e['outcome']} after {e['hours']} h; manpower lost attacker "
                 f"{round(e['attacker_manpower_lost'])} / defender {round(e['defender_manpower_lost'])}")
    if "stochastic" in r:
        x = r["stochastic"]
        odds = ", ".join(f"{k} {round(v['probability'], 3)}" for k, v in x["outcomes"].items())
        L.append(f"  stochastic engine, {x['runs']} runs: {odds}; mean {round(x['hours']['mean'], 1)} h")
    for engine, sides in rep["losses"]["value"].items():
        L.append(f"  {engine} losses, replacement IC: mine {sides['mine']['replacement_ic']:.1f} / enemy "
                 f"{sides['enemy']['replacement_ic']:.1f}")
    L += ["  " + x for x in modifier_lines(rep)]
    L += cas_lines(rep)
    L += air_superiority_lines(rep)
    L += ["  " + x for x in rf.lines(rep, RESEARCH_COLUMNS)]
    L += [f"  WARNING: {w}" for w in rep["warnings"]]
    L += [f"  [UNRESOLVED] {u['value']}" for u in rep["unresolved"]]
    return "\n".join(L)


def budget_line(rep):
    z = rep["sizing"]["value"]
    state = {None: "explicit counts, not an equal-budget comparison", True: "within tolerance",
             False: "OUTSIDE tolerance: not a fair equal-budget comparison"}[z["within_budget_tolerance"]]
    scaled = f", both sides scaled x{z['scale']}" if z["scale"] > 1 else ""
    return (f"budget ratio mine/enemy: IC {z['ic_ratio']:.3f}, manpower {z['manpower_ratio']:.3f} "
            f"({state}{scaled})")


DESIGN_STATS = ("build_cost_ic", "soft_attack", "hard_attack", "ap_attack", "armor_value", "breakthrough",
                "defense", "maximum_speed", "reliability")


def render_markdown(rep):
    """Human-readable summary; every number is read from the JSON report."""
    b = rep["battle"]["value"]
    L = [f"# {rep['name'] or 'Land battle scenario'} ({rep['date']})", "",
         f"{rep['classification']}: not exactness evidence.", "",
         f"Battle: {b['terrain']}, river {b['river']}, fort {b['fort_level']}, attacker {b['attacker']}, "
         f"max hours {b['max_hours']}.", "", "## Forces", "", "| Side | Tag | Role | Divisions |", "|---|---|---|---|"]
    for side in SIDES:
        s = rep["sides"][side]
        L.append(f"| {side} | {s['tag']} | {s['role']} | "
                 + " + ".join(f"{g['quantity']} x {g['template']}" for g in s["groups"]) + " |")
    L += ["", budget_line(rep)[0].upper() + budget_line(rep)[1:] + "."]
    fielded = [(side, g) for side in SIDES for g in rep["sides"][side]["groups"] if "tank_designs" in g]
    if fielded:
        L += ["", "## Tank designs", "", "| Side | Template | Design | " + " | ".join(DESIGN_STATS) + " |",
              "|---|---|---|" + "---|" * len(DESIGN_STATS)]
        L += [f"| {side} | {g['template']} | {d['name']} | "
              + " | ".join(f"{d['stats'].get(k, 0.0):.6g}" for k in DESIGN_STATS) + " |"
              for side, g in fielded for d in g["tank_designs"]["value"]]
    L += ["", "## Outcomes", ""]
    oc = rep["outcomes"]["value"]
    if "expected" in oc:
        L.append(f"Expected engine: {oc['expected']['classification']} after {oc['expected']['hours']} h.")
    if "stochastic" in oc:
        x = oc["stochastic"]
        L += ["", f"Stochastic engine, {x['runs']} runs; mean duration {x['hours']['mean']:.1f} h "
              f"(5th-95th percentile {x['hours']['p05']:.0f}-{x['hours']['p95']:.0f}).", "",
              "| Outcome | Probability | 95% interval |", "|---|---|---|"]
        L += [f"| {k} | {v['probability']:.3f} | {v['ci95_lower']:.3f}-{v['ci95_upper']:.3f} |"
              for k, v in x["probabilities"].items()]
    L += ["", "## Losses (means)", "", "| Engine | Side | Manpower | Replacement IC |", "|---|---|---|---|"]
    detail = ["", "| Engine | Side | Equipment | Units | Replacement IC |", "|---|---|---|---|---|"]
    for engine, sides in rep["losses"]["value"].items():
        for side in SIDES:
            x = sides[side]
            L.append(f"| {engine} | {side} | {x['manpower']:.1f} | {x['replacement_ic']:.1f} |")
            detail += [f"| {engine} | {side} | {k} | {v['units']:.1f} | {v['replacement_ic']:.1f} |"
                       for k, v in x["equipment"].items()]
    if modifier_lines(rep):
        L += ["", "## Stat modifiers", ""] + ["- " + x.strip() for x in modifier_lines(rep)]
    if "cas" in rep:
        L += ["", "## Close air support", ""] + ["- " + line.strip() for line in cas_lines(rep)]
    if "air_superiority" in rep:
        shares, rows, notes = air_superiority_table(rep)
        L += ["", "## Air superiority (provisional alternatives)", "",
              f"Share: {shares}. The other sections ignore air superiority.", "",
              "| " + " | ".join(AS_HEAD) + " |", "|" + "---|" * len(AS_HEAD)]
        L += ["| " + " | ".join(r) + " |" for r in rows] + [""] + ["- " + n for n in notes]
    if rf.KEY in rep:
        L += ["", "## Research schedule", ""] + ["- " + x for x in rf.lines(rep, RESEARCH_COLUMNS)]
    L += detail + ["", "## Not modelled", ""] + [f"- {u['value']}" for u in rep["unresolved"]]
    L += [f"- WARNING: {w}" for w in rep["warnings"]]
    return "\n".join(L)


def main(argv=None):
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.tech_at_date import TechAtDateError
    ap = argparse.ArgumentParser(description="Land Combat Laboratory: run a scenario file in the certified Land "
                                             "Combat Simulator (PLANNING_APPROXIMATION)")
    ap.add_argument("scenario", nargs="?", help="scenario JSON file or bundled example name")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="text")
    ap.add_argument("--csv", default=None, help="also write the hourly trajectories to this CSV file")
    ap.add_argument("--list-examples", action="store_true")
    ap.add_argument("--batch", default=None, help="batch JSON file or bundled batch name (see --list-batches)")
    ap.add_argument("--jobs", type=int, default=None, help="with --batch: worker processes (default 1)")
    ap.add_argument("--list-batches", action="store_true")
    ap.add_argument("--list-doctrine-sources", action="store_true")
    ap.add_argument("--zip", default=None)
    from tools.gamedata import registry as _reg
    _reg.add_cli_arguments(ap)
    a = ap.parse_args(argv)
    try:
        if a.list_batches:
            from tools.approx import land_lab_batch as lb
            print("\n".join(lb.batch_names()))
            return 0
        if a.batch:
            from tools.approx import land_lab_batch as lb
            if a.scenario:
                raise LandLabError("give either a scenario or --batch, not both")
            return lb.run_cli(a.batch, 1 if a.jobs is None else a.jobs, a.format, a.csv, a.zip)
        if a.jobs is not None:
            raise LandLabError("--jobs needs --batch")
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
        zip_arg, vcheck = _reg.resolve_for_tool(a.game_version, scenario.get("game_version"),
                                                a.allow_version_mismatch, a.zip)
        with open_pinned(zip_arg) as zf:
            rep = build_report(zf, scenario, base, zip_path=zip_arg)
        if vcheck["mismatch"] or a.game_version or scenario.get("game_version"):
            _reg.label_report(rep, vcheck)  # default runs stay byte-identical to before V02b
    except _reg.VersionError as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "result": "UNRESOLVED",
                          "error": str(exc)}))
        return 2
    except (dm.MatchupError, de.DivisionEvalError, DesignerBridgeError, TechAtDateError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "result": "UNRESOLVED",
                          "error": str(exc)}))
        return 2
    if a.csv:
        try:
            write_csv(rep, a.csv)
        except OSError as exc:
            print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "result": "UNRESOLVED",
                              "error": f"cannot write --csv {a.csv}: {exc}"}))
            return 2
    render = {"json": lambda r: json.dumps(r, indent=1, default=str), "text": render_text,
              "markdown": render_markdown}
    out = render[a.format](rep)
    if rep.get("VERSION_MISMATCH") and a.format != "json":
        out = f"!!! {rep['VERSION_MISMATCH']} !!!\n\n{out}\n\n!!! {rep['VERSION_MISMATCH']} !!!"
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
