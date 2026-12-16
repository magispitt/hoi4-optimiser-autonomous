"""Army composition: mixes of role templates under one IC and manpower budget, fought in land_lab (F01a).

PLANNING_APPROXIMATION. A request (``army_composition_schema.json``) names two or more role templates, an equipment
IC and manpower budget, a frontage requirement and two ``land_lab`` scenarios: ``holding`` (the enemy attacks) and
``assault`` (your side attacks). Every whole-division mix on the count step that fits the budget and frontage is
fought in both, as mixed division groups, by ``land_lab`` unmodified; the report gives the Pareto set over holding
outcome, assault outcome and replacement IC. There is no separate scoring model and no overall winner.

Never exactness evidence.

CLI:  python -m tools.approx.army_composition <request.json | example name> [--format json|text|markdown]
      [--emit-scenarios DIR]
      python -m tools.approx.army_composition --list-examples
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import json
import sys
import zipfile
from pathlib import Path

from tools.approx import division_eval as de
from tools.approx import division_matchup as dm
from tools.approx import division_roles as dr
from tools.approx import land_lab as ll
from tools.approx import land_lab_batch as lb
from tools.approx.clausewitz import PINNED_ZIP, open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "army_composition/1"
REQUEST_SCHEMA = "army_composition_request/1"
HERE = Path(__file__).resolve().parent
EXAMPLES_DIR = HERE / "army_composition_requests"
SPEC = json.loads((HERE / "army_composition_schema.json").read_text(encoding="utf-8"))
SCENARIOS = {"holding": "enemy", "assault": "mine"}
MAX_MIXES = 200
MAX_ROLES = 4
# Both scenarios must give the searched side the same divisions, so one bill per role holds for both.
SHARED = (("date",), ("start",), ("dlc",), ("stat_context",), ("sides", "mine", "tag"),
          ("sides", "mine", "assume_technologies"), ("sides", "mine", "stat_modifiers"))
OBJECTIVES = [{"key": "hold_probability", "goal": "max"}, {"key": "assault_victory_probability", "goal": "max"},
              {"key": "replacement_ic", "goal": "min"}]
METRIC_NOTE = ("hold_probability = 1 - enemy victory probability in 'holding'; assault_victory_probability = your "
               "victory probability in 'assault'; replacement_ic = your replacement IC summed over one battle of "
               "each (means of the seeded runs)")
PRODUCTION_NOTE = ("production feasibility by the date is UNRESOLVED: production_plan fields copies of one template "
                   "per run, not a mix")


class ArmyCompositionError(dm.MatchupError):
    """Fail-closed error (CLI exit 2)."""


def _keys(data, section, where):
    if not isinstance(data, dict):
        raise ArmyCompositionError(f"{where} must be a JSON object")
    unknown = sorted(set(data) - set(SPEC[section]))
    if unknown:
        raise ArmyCompositionError(f"{where}: unsupported key(s) {unknown}; supported: {sorted(SPEC[section])}")
    missing = sorted(k for k, v in SPEC[section].items() if v.get("required") and k not in data)
    if missing:
        raise ArmyCompositionError(f"{where}: missing key(s) {missing}")
    return data


def example_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_request(arg):
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise ArmyCompositionError(f"request {arg!r} not found (file or example name; examples: {example_names()})")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ArmyCompositionError(f"request {arg!r} is not valid JSON: {exc}") from exc
    return data, p.parent


def _get(data, path):
    for key in path:
        data = data.get(key) if isinstance(data, dict) else None
    return data


def check_request(req):
    _keys(req, "top", "request")
    if req["schema"] != REQUEST_SCHEMA:
        raise ArmyCompositionError(f"request schema must be {REQUEST_SCHEMA!r}")
    roles = req["roles"]
    if not isinstance(roles, list) or not 2 <= len(roles) <= MAX_ROLES:
        raise ArmyCompositionError(f"roles must list 2 to {MAX_ROLES} role templates")
    for i, r in enumerate(roles):
        _keys(r, "role", f"roles[{i}]")
        if not isinstance(r["id"], str) or not r["id"]:
            raise ArmyCompositionError(f"roles[{i}].id must be a non-empty name")
    if len({dr.slug(r["id"]) for r in roles}) != len(roles):
        raise ArmyCompositionError("role ids must differ")
    budget = _keys(req["budget"], "budget", "budget")
    for key, value in budget.items():
        if ll._number(value, f"budget.{key}") <= 0:
            raise ArmyCompositionError(f"budget.{key} must be positive")
    frontage = _keys(req["frontage"], "frontage", "frontage")
    if not frontage:
        raise ArmyCompositionError("frontage needs min_divisions and/or min_combat_width")
    for key, value in frontage.items():
        if ll._number(value, f"frontage.{key}") <= 0:
            raise ArmyCompositionError(f"frontage.{key} must be positive")
    step = ll._int(req.get("count_step", 1), "count_step")
    bound = ll._int(req.get("max_mixes", MAX_MIXES), "max_mixes")
    if bound > MAX_MIXES:
        raise ArmyCompositionError(f"max_mixes must be at most {MAX_MIXES}")
    for name, attacker in SCENARIOS.items():
        sc = req[name]
        sides = sc.get("sides") if isinstance(sc, dict) else None
        if not isinstance(sides, dict) or not all(isinstance(sides.get(s), dict) for s in ll.SIDES):
            raise ArmyCompositionError(f"{name} must be a land_lab scenario with sides 'mine' and 'enemy'")
        mine = sides["mine"]
        if "groups" in mine:
            raise ArmyCompositionError(f"{name}.sides.mine takes no groups: the mixes are placed there")
        if "cas" in mine or "research_schedule" in mine or "tag" not in mine:
            raise ArmyCompositionError(f"{name}.sides.mine needs 'tag' and takes no cas or research_schedule block")
        if "research_schedule" in sides["enemy"]:
            raise ArmyCompositionError(f"{name}.sides.enemy takes no research_schedule: give assume_technologies")
        if sc.get("sizing", {}).get("mode", "explicit") != "explicit":
            raise ArmyCompositionError(f"{name}.sizing.mode must be explicit: the budget here sizes your mixes and "
                                       "the enemy force is given by its counts")
        if sc.get("engine", {}).get("engine") != "stochastic":
            raise ArmyCompositionError(f"{name}.engine.engine must be 'stochastic' (mixed groups, probabilities)")
        if sc.get("battle", {}).get("attacker", "mine") != attacker:
            raise ArmyCompositionError(f"{name}.battle.attacker must be {attacker!r}")
    for path in SHARED:
        if _get(req["holding"], path) != _get(req["assault"], path):
            raise ArmyCompositionError(f"holding and assault must give the same {'.'.join(path)}")
    return step, bound


def enumerate_mixes(units, budget, frontage, step, bound):
    """Count vectors (multiples of ``step``, not all zero) within both budgets that meet the frontage."""
    mixes = []

    def walk(i, counts, ic, men):
        if i == len(units):
            divisions = sum(counts)
            width = sum(n * u["combat_width"] for n, u in zip(counts, units))
            if divisions and divisions >= frontage.get("min_divisions", 0) \
                    and width >= frontage.get("min_combat_width", 0) - 1e-9:
                if len(mixes) >= bound:
                    raise ArmyCompositionError(f"more than {bound} mixes fit: raise count_step or frontage, or lower "
                                               "the budget")
                mixes.append(tuple(counts))
            return
        u, n = units[i], 0
        while ic + n * u["equipment_ic"] <= budget["equipment_ic"] + 1e-9 \
                and men + n * u["manpower"] <= budget["manpower"] + 1e-9:
            walk(i + 1, counts + [n], ic + n * u["equipment_ic"], men + n * u["manpower"])
            n += step
            if n > ll.MAX_DIVISIONS:
                raise ArmyCompositionError(f"a mix needs more than {ll.MAX_DIVISIONS} divisions in one group")

    walk(0, [], 0.0, 0.0)
    if not mixes:
        raise ArmyCompositionError("no mix fits the budget and frontage on this count step")
    return mixes


def scenario_for(req_scenario, roles, counts, name):
    sc = copy.deepcopy(req_scenario)
    sc["name"] = name
    sc["sides"]["mine"]["groups"] = [
        {"template": copy.deepcopy(r["template"]), "quantity": n,
         **({"tank_designs": copy.deepcopy(r["tank_designs"])} if "tank_designs" in r else {})}
        for r, n in zip(roles, counts) if n]
    return sc


def mix_id(roles, counts):
    return " + ".join(f"{n} {r['id']}" for r, n in zip(roles, counts) if n)


def build_report(zf, req, base_dir=EXAMPLES_DIR, combat=None, land=None, zip_path=None, cache=None):
    step, bound = check_request(req)
    combat, land, cache = combat or dm._combat(), land or de._land(), cache or ll.Cache()
    req = copy.deepcopy(req)
    roles = req["roles"]
    # Inline templates so emitted scenarios run from any directory.
    for i, r in enumerate(roles):
        r["template"] = dr._template(r["template"], base_dir, f"roles[{i}].template")
    for name in SCENARIOS:
        for i, g in enumerate(req[name]["sides"]["enemy"].get("groups", [])):
            if isinstance(g, dict) and "template" in g:
                g["template"] = dr._template(g["template"], base_dir, f"{name}.sides.enemy.groups[{i}]")

    def fight(sc):
        return ll.build_report(zf, sc, base_dir, combat=combat, land=land, zip_path=zip_path, cache=cache)

    units = []
    for i, r in enumerate(roles):
        probe = scenario_for(req["holding"], [r], [1], f"unit bill {r['id']}")
        probe["engine"] = {**probe["engine"], "runs": 1}
        units.append(dict(fight(probe)["sizing"]["value"]["totals"]["mine"]))
        units[i].pop("divisions")
    mixes = enumerate_mixes(units, req["budget"], req["frontage"], step, bound)
    rows, scenarios = {}, {}
    for counts in mixes:
        mid = mix_id(roles, counts)
        scenarios[mid] = {name: scenario_for(req[name], roles, counts, f"{mid} | {name}") for name in SCENARIOS}
        cells = {name: lb.summarise(fight(sc)) for name, sc in scenarios[mid].items()}
        totals = {k: sum(n * u[k] for n, u in zip(counts, units)) for k in ("equipment_ic", "manpower",
                                                                           "combat_width")}
        rows[mid] = {
            "counts": {r["id"]: n for r, n in zip(roles, counts)}, "divisions": sum(counts), **totals,
            "hold_probability": 1.0 - cells["holding"]["enemy_victory_probability"],
            "assault_victory_probability": cells["assault"]["mine_victory_probability"],
            "replacement_ic": sum(c["mine_replacement_ic"] for c in cells.values()),
            **{name: {k: c[k] for k in ("mine_replacement_ic", "enemy_replacement_ic", "mine_manpower_lost",
                                        "ic_exchange", "hours", "outcome", "time_limit_probability")}
               for name, c in cells.items()}}
    front, dominated = dr.pareto(rows, OBJECTIVES)
    engines = {name: {k: req[name]["engine"].get(k, d) for k, d in (("runs", 100), ("seed", 1))}
               for name in SCENARIOS}
    warnings = []
    for key in ("hold_probability", "assault_victory_probability"):
        if len({r[key] for r in rows.values()}) == 1:
            warnings.append(f"{key} is the same for every mix: this scenario does not separate them on it")
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "name": req.get("name"),
        "description": req.get("description"), "date": req["holding"]["date"],
        "tag": req["holding"]["sides"]["mine"]["tag"],
        "budget": tagged(req["budget"], "APPROXIMATED", "user input: full-strength equipment IC and manpower"),
        "frontage": tagged(req["frontage"], "APPROXIMATED", "user input"),
        "units": tagged({r["id"]: u for r, u in zip(roles, units)}, "SOURCE_DERIVED",
                        "one division of each role: certified designer through land_lab"),
        "enumeration": {"count_step": step, "max_mixes": bound, "mixes": len(mixes), "engines": engines},
        "metric": tagged(METRIC_NOTE, "APPROXIMATED", dm.SIM_NOTE),
        "pareto": tagged(front, "APPROXIMATED", "non-dominated mixes on point estimates; no order of preference "
                                                "beyond holding outcome"),
        "mixes": tagged(rows, "APPROXIMATED", dm.SIM_NOTE),
        "dominated": dominated, "warnings": warnings,
        "production": tagged(None, "UNRESOLVED", PRODUCTION_NOTE),
        "reproduction": {m: scenarios[m] for m in front},
        "unresolved": [tagged(u, "UNRESOLVED") for u in (
            PRODUCTION_NOTE,
            "only mixes of the listed role templates on the count step were compared",
            "one battle of each scenario: no redeployment, reserve timing across fronts or campaign sequence; "
            "divisions in one mix fight together",
            "dominance uses point estimates of seeded runs: small differences can be sampling noise",
            "weather, movement, air support for the searched side and reliability or attrition losses are not "
            "modelled",
            "Land division golden corpus unrecoverable: designer stats are not golden-verified")],
    }


def scenario_files(rep):
    """{file name: land_lab scenario} for every Pareto mix."""
    return {f"{dr.slug(mid)}__{name}.json": sc for mid, per in rep["reproduction"].items()
            for name, sc in per.items()}


def emit_scenarios(rep, directory):
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    files = scenario_files(rep)
    for name, sc in files.items():
        (target / name).write_text(json.dumps(sc, indent=1) + "\n", encoding="utf-8")
    return sorted(files)


HEADER = ["set", "mix", "IC", "manpower", "width", "hold", "assault win", "replacement IC"]


def _head(rep):
    b, f, e = rep["budget"]["value"], rep["frontage"]["value"], rep["enumeration"]
    front = ", ".join(f"{k} >= {v:g}" for k, v in sorted(f.items()))
    runs = "; ".join(f"{k} {v['runs']} runs seed {v['seed']}" for k, v in e["engines"].items())
    return [f"{rep['classification']} army composition for {rep['tag']} at {rep['date']} (not exactness evidence; "
            f"schema {rep['schema']})",
            f"budget {b['equipment_ic']:g} IC and {b['manpower']:g} manpower; frontage {front}; {e['mixes']} mixes "
            f"fought (count step {e['count_step']}, bound {e['max_mixes']}); {runs}",
            "one division: " + "; ".join(f"{k}: {u['equipment_ic']:.0f} IC, {u['manpower']:.0f} men, width "
                                         f"{u['combat_width']:g}" for k, u in rep["units"]["value"].items())]


def _rows(rep):
    front = rep["pareto"]["value"]
    for mid in front + sorted(rep["dominated"]):
        r = rep["mixes"]["value"][mid]
        yield ["PARETO" if mid in front else "dominated", mid, f"{r['equipment_ic']:.0f}", f"{r['manpower']:.0f}",
               f"{r['combat_width']:g}", f"{r['hold_probability']:.2f}", f"{r['assault_victory_probability']:.2f}",
               f"{r['replacement_ic']:.0f}"]


def render_text(rep):
    L = _head(rep) + ["  " + " | ".join(HEADER)] + ["  " + " | ".join(r) for r in _rows(rep)]
    L += [f"  WARNING: {w}" for w in rep["warnings"]] + [f"  {rep['metric']['value']}"]
    return "\n".join(L + [f"  [UNRESOLVED] {u['value']}" for u in rep["unresolved"]])


def render_markdown(rep):
    L = [f"# {rep['name'] or 'Army composition'}", ""] + [x + "  " for x in _head(rep)] + [""]
    L += ["| " + " | ".join(HEADER) + " |", "|" + "---|" * len(HEADER)]
    L += ["| " + " | ".join(r) + " |" for r in _rows(rep)]
    L += [""] + [f"- WARNING: {w}" for w in rep["warnings"]]
    L += [rep["metric"]["value"] + ".", "", "## Not modelled", ""] + [f"- {u['value']}" for u in rep["unresolved"]]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m tools.approx.army_composition", description=__doc__.split("\n")[0])
    ap.add_argument("request", nargs="?")
    ap.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    ap.add_argument("--emit-scenarios", metavar="DIR")
    ap.add_argument("--list-examples", action="store_true")
    ap.add_argument("--zip", default=None, help="pinned source zip")
    args = ap.parse_args(argv)
    try:
        if args.list_examples:
            print("\n".join(example_names()))
            return 0
        if not args.request:
            raise ArmyCompositionError("give a request file or example name (see --list-examples)")
        req, base_dir = load_request(args.request)
        zip_path = args.zip or PINNED_ZIP
        with contextlib.redirect_stdout(sys.stderr), open_pinned(args.zip) as zf:
            rep = build_report(zf, req, base_dir, zip_path=zip_path)
        if args.emit_scenarios:
            emit_scenarios(rep, args.emit_scenarios)
    except (dm.MatchupError, de.DivisionEvalError, zipfile.BadZipFile, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(rep, indent=2, sort_keys=True))
    else:
        print(render_text(rep) if args.format == "text" else render_markdown(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
