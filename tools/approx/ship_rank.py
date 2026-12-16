"""Ship Optimizer: rank one hull's designs inside a fixed fleet by Naval Combat Laboratory battles (O04a).

PLANNING_APPROXIMATION. A request (keys and defaults: ``ship_rank_schema.json``) gives a tag, a date, the hull role to
optimise, the other ships of the fleet (fixed), an enemy fleet and an IC budget for the role's ships. Each candidate
design of that hull (``ship_designs``, screened by the ``air_naval_combat`` stat screen) buys ``floor(budget / IC)``
ships, is placed in the fleet and the whole fleet fights the enemy in ``naval_lab``. The result is the Pareto set over
enemy damage, own replacement IC and own HP lost, plus the ``naval_lab`` scenario that reproduces each candidate's
battle. Nothing here computes a combat formula; the ``ship_designs`` ranking is unchanged. Never exactness evidence.

CLI:  python -m tools.approx.ship_rank <request.json | example name> [--format json|text|markdown]
          [--emit-scenarios DIR] | --list-examples
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import asdict
from pathlib import Path

from tools.approx import air_naval_combat as anc
from tools.approx import budget_guard as bg
from tools.approx import naval_lab as nl
from tools.approx import naval_matchup as nm
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "ship_rank/1"
REQUEST_SCHEMA = "ship_rank_request/1"
HERE = Path(__file__).resolve().parent
SPEC = json.loads((HERE / "ship_rank_schema.json").read_text(encoding="utf-8"))
EXAMPLES_DIR = HERE / "ship_rank_requests"
MAX_CANDIDATES = 24
ROLE_NAME = "candidate"
# (metric, +1 larger is better / -1 smaller is better)
PARETO_METRICS = (("enemy_ic_damage", 1), ("replacement_ic", -1), ("hp_lost_fraction", -1))
METRIC_NOTE = ("enemy_ic_damage = IC-equivalent strength damage dealt to the enemy fleet; replacement_ic = the same "
               "taken by your whole fleet; hp_lost_fraction = share of your fleet's HP lost. Pareto: no other ranked "
               "candidate is at least as good in all three and better in one")


class ShipRankError(nm.NavalMatchupError):
    """Fail-closed error (CLI exit 2)."""


def validate_request(req):
    if not isinstance(req, dict):
        raise ShipRankError("request must be a JSON object")
    for key in req:
        if key not in SPEC["top"]:
            why = nl.NOT_SUPPORTED.get(key)
            raise ShipRankError(f"request: unsupported key {key!r}" + (f": {why}" if why else "")
                                + f"; supported keys: {sorted(SPEC['top'])}")
    missing = [k for k, v in SPEC["top"].items() if v.get("required") and k not in req]
    if missing:
        raise ShipRankError(f"request: missing required key(s) {missing}")
    if req["schema"] != REQUEST_SCHEMA:
        raise ShipRankError(f"request schema must be {REQUEST_SCHEMA!r}")
    from tools.approx.ship_designs import HULLS
    if req["hull"] not in HULLS:
        raise ShipRankError(f"hull {req['hull']!r} is UNRESOLVED: supported {sorted(HULLS)}")
    budget = req["budget"]
    if isinstance(budget, bool) or not isinstance(budget, (int, float)) or not 1.0 <= budget <= 1e9:
        raise ShipRankError("budget must be a number from 1 to 1e9 (IC for the candidate ships)")
    if not bg.valid_gap(req.get("max_budget_gap", bg.DEFAULT_MAX_BUDGET_GAP)):
        raise ShipRankError("max_budget_gap must be a number from 0 to below 1")
    for key, high in (("candidates", MAX_CANDIDATES), ("limit", nl.MAX_LIMIT), ("max_hulls", 5)):
        nl._int(req.get(key, SPEC["top"][key]["default"]), key, 1, high)
    fleet = req.get("fleet", [])
    if not isinstance(fleet, list) or len(fleet) >= nl.MAX_ENTRIES:
        raise ShipRankError(f"fleet must be a list of at most {nl.MAX_ENTRIES - 1} fixed entries")
    nl.validate_scenario(_scenario(req, fleet, {"hull": req["hull"]}, 1))  # sides, battle, entries: naval_lab's rules
    return req


def _scenario(req, fixed, design, ships, enemy_fleet=None):
    """One ``naval_lab`` scenario: the fixed ships plus ``ships`` of ``design`` against the enemy."""
    role = {"name": ROLE_NAME, "quantity": ships, "design": design}
    mine = {"tag": req["tag"], "assume_technologies": req.get("assume_technologies", []),
            "fleet": [*fixed, role], "settings": req.get("settings", {})}
    enemy = req["enemy"]
    if enemy_fleet is not None:
        enemy = {**enemy, "fleet": enemy_fleet}
    sc = {"schema": nl.SCENARIO_SCHEMA, "name": req.get("name", "ship ranking"), "date": req["date"],
          "battle": req.get("battle", {}), "sides": {"mine": mine, "enemy": enemy}}
    for key in ("start", "dlc"):
        if key in req:
            sc[key] = req[key]
    return sc


def _exact(design):
    return {"hull_id": design["hull_id"], "modules": dict(design.get("modules", {}))}


def _freeze(designs, fleet, where):
    """Every entry as an exact hull + modules, so an emitted scenario does not depend on a design search."""
    out = []
    for i, entry in enumerate(fleet):
        row, info = designs.row(entry["design"], f"{where}[{i}].design")
        out.append({**entry, "design": _exact(info["design"])})
    return out


def dominates(a, b):
    diff = [sign * (a[k] - b[k]) for k, sign in PARETO_METRICS]
    return min(diff) >= 0 and max(diff) > 0


def metrics(report):
    s = report["summary"]["value"]
    return {"enemy_ic_damage": s["enemy_ic_equivalent_damage_taken"],
            "replacement_ic": s["my_ic_equivalent_damage_taken"],
            "hp_lost_fraction": s["my_hp"]["lost_fraction"],
            "enemy_hp_lost_fraction": s["enemy_hp"]["lost_fraction"], "ic_exchange": s["ic_exchange"]}


def build_report(zf, request):
    from tools.approx import ship_designs as sd
    from tools.approx.designer_bridge import load_designer
    req = validate_request(request)
    opt = {k: req.get(k, SPEC["top"][k]["default"]) for k in ("candidates", "limit", "max_hulls", "max_budget_gap")}
    hull, budget, gap = req["hull"], float(req["budget"]), opt["max_budget_gap"]
    probe = _scenario(req, req.get("fleet", []), {"hull": hull}, 1)
    mine = nl._Designs(zf, probe, "mine")
    fixed = _freeze(mine, req.get("fleet", []), "fleet")
    enemy = _freeze(nl._Designs(zf, probe, "enemy"), req["enemy"]["fleet"], "enemy.fleet")
    try:
        sec = sd.designs_for(hull, mine.techs, mine.dlcs, None, anc.ALL, opt["limit"], opt["max_hulls"],
                             keep_stat_result=True)
    except sd.ShipDesignsError as exc:
        raise ShipRankError(f"{mine.tag}: {exc}") from exc
    rows = sec["designs"]
    if not rows:
        why = "; ".join(u["value"] for u in sec["unresolved"])
        raise ShipRankError(f"{mine.tag}: no {hull} design at {req['date']} (assume_technologies may be needed) {why}")
    sim, _ = nm._sim()
    ship, _ = load_designer("ship")
    items, rejected = anc._naval_items(ship, sim, rows, "mine")
    if not items:
        raise ShipRankError(f"no {hull} design is accepted by the designer's naval-combat adapter (UNRESOLVED)")
    groups = {}
    for x in items:  # rows keep the ship_designs order, so the first item is its default-ranking top
        groups.setdefault(json.dumps({k: v for k, v in asdict(x["sim"]).items() if k != "design_id"},
                                     sort_keys=True, default=str), []).append(x)
    unique = [g[0] for g in groups.values()]
    same = {g[0]["id"]: [x["id"] for x in g[1:]] for g in groups.values()}
    naive = items[0]

    def sized(x):
        ships = int(math.floor(budget / x["ic"] + 1e-9))
        ratio = bg.ratio(ships * x["ic"], budget)
        return ships, ratio, 1 <= ships <= nl.MAX_SHIPS and bg.within(ratio, gap)

    fits = [x for x in unique if sized(x)[2]]
    picked = anc.screen(fits, naive if sized(naive)[2] else fits[0], opt["candidates"]) if fits else []
    if not sized(naive)[2]:
        picked = [*picked, naive]  # the ship_designs default top is always reported, ranked or not

    ranked, unranked = [], []
    for x in picked:
        design = _exact(x["row"]["design"])
        ships, ratio, fit = sized(x)
        base = {"design_id": x["id"], "design": design, "ic_each": x["ic"], "ships": ships,
                "role_ic": ships * x["ic"], "budget_ratio": ratio, "max_budget_gap": gap,
                "equivalent_designs": same.get(x["id"], []), "ship_designs_default_top": x["id"] == naive["id"]}
        if not fit:
            cap = f"only whole ships are bought (1 to {nl.MAX_SHIPS})"
            unranked.append({**base, "reason": "UNRANKED: " + bg.reason(ratio, gap, cap)})
            continue
        scenario = _scenario(req, fixed, design, ships, enemy)
        rep = nl.build_report(zf, scenario)
        ranked.append({**base, **metrics(rep), "naval_lab_scenario": scenario})
    if not ranked:
        raise ShipRankError("no candidate fits the role budget: " + "; ".join(u["reason"] for u in unranked))
    for r in ranked:
        r["dominated_by"] = [o["design_id"] for o in ranked if dominates(o, r)]
        r["pareto"] = not r["dominated_by"]
    ranked.sort(key=lambda r: (not r["pareto"], -(r["ic_exchange"] if r["ic_exchange"] is not None else math.inf),
                               r["role_ic"], r["design_id"]))
    for i, r in enumerate(ranked, 1):
        r["rank"] = i
    top = next((r for r in ranked if r["ship_designs_default_top"]), None)
    unresolved = [u["value"] for u in sec["unresolved"]] + list(nl.UNRESOLVED_ALWAYS) + [
        "only the screened candidates were fought; a design outside the screen could dominate them",
        "one deterministic expected-value battle per candidate against one enemy fleet; no convoy, escort, mission or "
        "production-time value of a design is counted",
        "leftover budget from whole-ship rounding is not spent"]
    if rejected:
        unresolved.append(f"{len(rejected)} designs rejected by the designer's naval-combat adapter (not ranked)")
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "name": req.get("name"),
        "tag": mine.tag, "enemy": req["enemy"]["tag"], "date": req["date"], "hull": hull,
        "request": tagged(dict(req), "APPROXIMATED", "user inputs"),
        "search": tagged({"budget_ic": budget, **opt, "pareto_designs": len(rows),
                          "distinct_combat_stats": len(unique), "fit_budget": len(fits), "fought": len(ranked),
                          "candidate_screen": "ship_designs default top plus best per stat (absolute and per IC)"},
                         "APPROXIMATED", "bounded candidate list"),
        "metric": tagged(METRIC_NOTE, "APPROXIMATED", nm.SIM_NOTE),
        "fixed_fleet": fixed, "enemy_fleet": enemy,
        "ranked": ranked, "unranked": unranked,
        "ship_designs_default_top": None if top is None else {"rank": top["rank"], "pareto": top["pareto"]},
        "unresolved": [tagged(u, "UNRESOLVED") for u in unresolved],
    }


def _modules(design):
    return f"{design['hull_id']} " + ", ".join(f"{k}={v}" for k, v in sorted(design["modules"].items()))


def _fleet_text(entries):
    return "; ".join(f"{e['quantity']} x {e.get('name') or e['design']['hull_id']} ({_modules(e['design'])})"
                     for e in entries) or "none"


def _head(rep):
    s = rep["search"]["value"]
    return [f"{rep['classification']} {rep['hull']} ranking for {rep['tag']} vs {rep['enemy']} at {rep['date']} "
            f"(not exactness evidence; schema {rep['schema']})",
            f"role budget {s['budget_ic']:g} IC; Pareto designs {s['pareto_designs']}, distinct combat stats "
            f"{s['distinct_combat_stats']}, fit the budget {s['fit_budget']}, fought {s['fought']} (bound {s['candidates']}); generation limit "
            f"{s['limit']} a hull, {s['max_hulls']} hull(s)",
            f"fixed fleet: {_fleet_text(rep['fixed_fleet'])}", f"enemy fleet: {_fleet_text(rep['enemy_fleet'])}"]


def _rows(rep):
    for r in rep["ranked"]:
        exchange = "n/a" if r["ic_exchange"] is None else f"{r['ic_exchange']:.3f}"
        mark = "PARETO" if r["pareto"] else "dominated"
        if r["ship_designs_default_top"]:
            mark += ", ship_designs default top"
        yield [str(r["rank"]), mark, str(r["ships"]), f"{r['ic_each']:.0f}", f"{r['budget_ratio']:.3f}",
               f"{r['enemy_ic_damage']:.0f}", f"{r['replacement_ic']:.0f}", f"{r['hp_lost_fraction']:.3f}", exchange,
               _modules(r["design"]) + (f" (+{len(r['equivalent_designs'])} with identical combat stats)"
                                        if r["equivalent_designs"] else "")]


HEADER = ["rank", "set", "ships", "IC each", "spend/budget", "enemy IC damage", "replacement IC", "HP lost",
          "IC exchange", "design"]


def render_text(rep):
    L = _head(rep) + ["  " + " | ".join(HEADER)] + ["  " + " | ".join(r) for r in _rows(rep)]
    L += [f"  {_modules(u['design'])}: {u['reason']}" for u in rep["unranked"]]
    L.append(f"  {rep['metric']['value']}")
    return "\n".join(L + [f"  [UNRESOLVED] {u['value']}" for u in rep["unresolved"]])


def render_markdown(rep):
    L = [f"# {rep['name'] or 'Ship ranking'}", ""] + [x + "  " for x in _head(rep)] + [""]
    L += ["| " + " | ".join(HEADER) + " |", "|" + "---|" * len(HEADER)]
    L += ["| " + " | ".join(r) + " |" for r in _rows(rep)]
    L += [""] + [f"- {_modules(u['design'])}: {u['reason']}" for u in rep["unranked"]]
    L += [rep["metric"]["value"] + ".", "", "## Not modelled", ""] + [f"- {u['value']}" for u in rep["unresolved"]]
    return "\n".join(L)


def scenario_files(rep):
    """{file name: naval_lab scenario} for every ranked design."""
    stem = f"ship_rank_{rep['hull']}_{rep['tag']}_vs_{rep['enemy']}_{rep['date']}".replace(".", "_")
    return {f"{stem}_rank{r['rank']}.json": r["naval_lab_scenario"] for r in rep["ranked"]}


def emit_scenarios(rep, directory):
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    for name, sc in scenario_files(rep).items():
        (out / name).write_text(json.dumps(sc, indent=1) + "\n", encoding="utf-8")
    return sorted(scenario_files(rep))


def example_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_request(arg):
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise ShipRankError(f"request {arg!r} not found (file or example name; examples: {example_names()})")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ShipRankError(f"request {arg!r} is not valid JSON: {exc}") from exc


def main(argv=None):
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.tech_at_date import TechAtDateError
    ap = argparse.ArgumentParser(description="Rank ship designs inside a fixed fleet with the naval_lab evaluator "
                                             "(PLANNING_APPROXIMATION)")
    ap.add_argument("request", nargs="?", help="request JSON file or bundled example name")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="text")
    ap.add_argument("--emit-scenarios", default=None, help="write each ranked design's naval_lab scenario here")
    ap.add_argument("--list-examples", action="store_true")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    if a.list_examples:
        print("\n".join(example_names()))
        return 0
    try:
        if not a.request:
            raise ShipRankError("give a request file or example name")
        req = validate_request(load_request(a.request))
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, req)
        if a.emit_scenarios:
            try:
                emit_scenarios(rep, a.emit_scenarios)
            except OSError as exc:
                raise ShipRankError(f"cannot write --emit-scenarios {a.emit_scenarios}: {exc}") from exc
    except (nm.NavalMatchupError, DesignerBridgeError, TechAtDateError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "result": "UNRESOLVED",
                          "error": str(exc)}))
        return 2
    render = {"json": lambda r: json.dumps(r, indent=1, default=str), "text": render_text,
              "markdown": render_markdown}
    print(render[a.format](rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
