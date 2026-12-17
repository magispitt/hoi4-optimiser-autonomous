"""Aircraft Optimizer 3: rank CAS designs by equal-IC ``land_lab`` battles (O03c).

PLANNING_APPROXIMATION. A request (``cas_rank_schema.json``) holds one ``land_lab`` battle without CAS and an IC
budget. The CAS owner's Pareto designs (``air_designs``) are flown in that battle with ``planes = floor(budget/IC)``
under both committed CAS hit models and ranked by the laboratory's IC exchange (then win probability), over several
seeds. The committed CAS block reads only a design's ground attack and the plane count, so a design with no lower IC
and no higher ground attack than another can never do better: only the (IC, ground attack) frontier is fought.

No CAS or land formula is written here. CAS aircraft losses are not simulated and aircraft IC is not part of the
reported IC exchange. Naval bombers are not ranked (``NAVAL_UNRESOLVED``). Never exactness evidence.

CLI:  python -m tools.approx.cas_rank <request.json | example name> [--format json|text|markdown]
          [--emit-scenarios DIR] [--jobs N] | --list-examples
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import sys
from pathlib import Path

from tools.approx import air_designs as ad
from tools.approx import air_rank as ar
from tools.approx import land_cas
from tools.approx import land_lab as ll
from tools.approx import land_lab_batch as lb
from tools.approx.clausewitz import open_pinned
from tools.approx.designer_bridge import DesignerBridgeError
from tools.approx.division_matchup import MatchupError
from tools.approx.tech_at_date import TechAtDateError
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "cas_rank/1"
REQUEST_SCHEMA = "cas_rank_request/1"
HERE = Path(__file__).resolve().parent
SPEC = json.loads((HERE / "cas_rank_schema.json").read_text(encoding="utf-8"))["top"]
EXAMPLES_DIR = HERE / "cas_rank_requests"
MAX_CANDIDATES = 12
BASELINE = ("best-by-static-stat design (highest air_ground_attack, cheapest on ties): the save inspector lists start "
            "aircraft counts by equipment, not module designs")
NAVAL_UNRESOLVED = ("naval bomber designs are not ranked: no certified evaluator turns an aircraft design into damage "
                    "on ships. The naval simulator only accepts a typed carrier_air_pre_aa_str_damage number. Missing: "
                    "a naval-strike kernel (sorties, targeting and hit chance from naval_strike_attack and "
                    "naval_strike_targeting, reduction by ship anti-air, aircraft losses)")
METRIC = "IC exchange (enemy replacement IC / own replacement IC of the ground forces), then win probability; seed means"


class CasRankError(MatchupError):
    """Fail-closed error (CLI exit 2)."""


def validate_request(req):
    if not isinstance(req, dict):
        raise CasRankError("request must be a JSON object")
    unknown = sorted(set(req) - set(SPEC))
    if unknown:
        raise CasRankError(f"unsupported key(s) {unknown}; supported: {sorted(SPEC)}")
    missing = [k for k, v in SPEC.items() if v.get("required") and k not in req]
    if missing:
        raise CasRankError(f"missing required key(s) {missing}")
    r = {k: copy.deepcopy(v["default"]) for k, v in SPEC.items() if "default" in v}
    r.update(copy.deepcopy(req))
    if r["schema"] != REQUEST_SCHEMA:
        raise CasRankError(f"schema must be {REQUEST_SCHEMA!r}")
    budget = r["budget_ic"]
    if isinstance(budget, bool) or not isinstance(budget, (int, float)) or not 0 < budget <= 1e7:
        raise CasRankError("budget_ic must be a positive number up to 1e7")
    for key in ("night_fraction", "mission_efficiency"):
        v = r[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1:
            raise CasRankError(f"{key} must be within [0, 1]")
    runs, seeds = r["runs"], r["seeds"]
    if isinstance(runs, bool) or not isinstance(runs, int) or not 1 <= runs <= 500:
        raise CasRankError("runs must be an integer from 1 to 500")
    if (not isinstance(seeds, list) or not 1 <= len(seeds) <= 5 or len(set(map(str, seeds))) != len(seeds)
            or any(isinstance(s, bool) or not isinstance(s, int) or s < 0 for s in seeds)):
        raise CasRankError("seeds must be 1 to 5 distinct non-negative integers")
    sc = r["scenario"]
    if not isinstance(sc, dict):
        raise CasRankError("scenario must be an inline land_lab scenario object")
    ll.validate_scenario(sc)
    if any("cas" in sc["sides"][s] for s in ll.SIDES):
        raise CasRankError("the scenario must not hold a cas block: the ranked designs are fielded there")
    if sc.get("engine"):
        raise CasRankError("the scenario takes no engine section: set runs and seeds in the request")
    return r


def frontier(points):
    """{(ic, ground_attack): n} -> the points no other point matches with less or equal IC and at least equal attack."""
    out, best = [], 0.0
    for ic, ga in sorted(points, key=lambda p: (p[0], -p[1])):
        if ga > best:
            out.append((ic, ga))
            best = ga
    return out


def scenario_for(req, design, hit_model, seed, budget):
    """The ordinary ``land_lab`` scenario that flies one design at ``budget`` IC."""
    sc = copy.deepcopy(req["scenario"])
    sc["name"] = f"{design['design_id']} | {hit_model} | {budget:g} IC | seed {seed}"
    sc["sides"]["mine"]["cas"] = {
        "planes": math.floor(budget / design["build_cost_ic"] + 1e-9), "ground_attack": design["ground_attack"],
        "night_fraction": req["night_fraction"], "mission_efficiency": req["mission_efficiency"],
        "hit_model": hit_model}
    sc["engine"] = {"engine": "stochastic", "runs": req["runs"], "seed": seed}
    return sc


def _mean(values):
    known = [v for v in values if v is not None]
    return sum(known) / len(known) if known else None


def summarise_seeds(rows):
    """Means and min-max spread over the seeds of one (design, hit model, budget)."""
    out = {}
    for key in ("ic_exchange", "mine_victory_probability", "mine_replacement_ic", "enemy_replacement_ic"):
        vals = [r[key] for r in rows if r.get(key) is not None]
        out[key] = _mean(vals)
        out[key + "_range"] = [min(vals), max(vals)] if vals else None
    return out


def candidate_designs(zf, req):
    sc = req["scenario"]
    mine = sc["sides"]["mine"]
    try:
        rep = ad.build_report(zf, mine["tag"], sc["date"], "cas", "air_ground_attack", 10 ** 9, ad.DEFAULT_LIMIT, (),
                              tuple(mine.get("assume_technologies", [])), ad.DEFAULT_DLCS, sc.get("start", "1936.1.1"))
    except ad.AirDesignsError as exc:
        raise CasRankError(str(exc)) from exc
    points = {}
    for row in rep["designs"]:
        stats = row["mission_stats"].get("cas", {})
        ic, ga = row["build_cost_ic"], stats.get("air_ground_attack")
        if ic and ga:
            points.setdefault((float(ic), float(ga)), []).append(row)
    if not points:
        raise CasRankError(f"{mine['tag']}: no buildable CAS design at {sc['date']} (UNRESOLVED; "
                           "sides.mine.assume_technologies may be needed)")
    front = frontier(points)
    if len(front) > MAX_CANDIDATES:
        raise CasRankError(f"{len(front)} frontier designs exceed the bound of {MAX_CANDIDATES}")
    designs = []
    for ic, ga in front:
        rows = sorted(points[(ic, ga)], key=lambda r: r["design_id"])
        designs.append({"design_id": rows[0]["design_id"], "design": rows[0]["design"], "build_cost_ic": ic,
                        "ground_attack": ga, "resources": rows[0]["resources"], "equivalent_designs": len(rows) - 1})
    meta = {"pareto_size": rep["pareto_size"], "distinct_ic_attack_points": len(points), "fought": len(designs),
            "truncated_airframes": rep["search_bounds"]["value"]["truncated_airframes"]}
    return rep["tag"], designs, meta


def _fight(zf, req, keys, jobs, zip_path):
    """{(design id, hit model, budget): seed summary} through ``land_lab_batch``."""
    designs = {d["design_id"]: d for d, _, _ in keys}
    scenarios, index = [], []
    for design, hit, budget in keys:
        if math.floor(budget / design["build_cost_ic"] + 1e-9) < 1:
            continue
        for seed in req["seeds"]:
            scenarios.append(scenario_for(req, design, hit, seed, budget))
            index.append((design["design_id"], hit, budget))
    if not designs or not scenarios:
        raise CasRankError("budget_ic buys no plane of any candidate design")
    batch = {"schema": lb.BATCH_SCHEMA, "name": req.get("name"), "scenarios": scenarios}
    breport = lb.build_batch_report(batch, HERE, jobs=jobs, zip_path=zip_path,
                                    env=None if jobs != 1 else (zf, None, None))
    grouped = {}
    for key, row in zip(index, breport["rows"]):
        if row["status"] != "OK":
            raise CasRankError(f"{key[0]} ({key[1]}): {row['error']}")
        grouped.setdefault(key, []).append(row)
    return {key: summarise_seeds(rows) for key, rows in grouped.items()}


def _order(design, s):
    exchange = s["ic_exchange"]
    return (exchange is None, -(exchange or 0.0), -(s["mine_victory_probability"] or 0.0), design["build_cost_ic"],
            design["design_id"])


def build_report(zf, request, jobs=1, zip_path=None):
    req = validate_request(request)
    budget = float(req["budget_ic"])
    tag, designs, meta = candidate_designs(zf, req)
    baseline = min(designs, key=lambda d: (-d["ground_attack"], d["build_cost_ic"], d["design_id"]))
    hits = list(land_cas.HIT_MODELS)
    fought = _fight(zf, req, [(d, h, budget) for d in designs for h in hits], jobs, zip_path)
    results = {}
    for hit in hits:
        ranked = sorted((d for d in designs if (d["design_id"], hit, budget) in fought),
                        key=lambda d: _order(d, fought[(d["design_id"], hit, budget)]))
        if not any(d is baseline for d in ranked):
            raise CasRankError("budget_ic buys no plane of the baseline design; raise it")
        best = ranked[0]
        other = [b for b in (budget / 2, budget * 2) if math.floor(b / baseline["build_cost_ic"] + 1e-9) >= 1]
        extra = _fight(zf, req, [(d, hit, b) for d in {best["design_id"]: best, baseline["design_id"]: baseline}
                                 .values() for b in other], jobs, zip_path) if other else {}
        settings = []
        for b in [budget, *other]:
            table = fought if b == budget else extra
            a, z = table[(best["design_id"], hit, b)], table[(baseline["design_id"], hit, b)]
            settings.append({"budget_ic": b, "recommendation": a["ic_exchange"], "baseline": z["ic_exchange"],
                             "verdict": ar.verdict(a["ic_exchange"], z["ic_exchange"])})
        results[hit] = {
            "recommendation_design_id": best["design_id"],
            "same_design_as_baseline": best is baseline,
            "verdict": settings[0]["verdict"],
            "holds_under_all_budgets": len({s["verdict"] for s in settings}) == 1,
            "budgets": settings,
            "ranking": [{"rank": i, "design_id": d["design_id"],
                         "planes": math.floor(budget / d["build_cost_ic"] + 1e-9),
                         **fought[(d["design_id"], hit, budget)],
                         "land_lab_scenarios": [scenario_for(req, d, hit, s, budget) for s in req["seeds"]]}
                        for i, d in enumerate(ranked, 1)]}
    unresolved = [tagged(u, "UNRESOLVED") for u in (
        "CAS aircraft losses (ground AA, fighters), air superiority, weather and sorties are not "
        "simulated, so air defence, agility, speed, range and reliability do not enter the ranking",
        "CAS aircraft IC, resources and research cost are not part of the reported IC exchange",
        "the CAS hit chance is unverified: both committed hit models are reported",
        "enemy fighters and the enemy's own CAS are absent", NAVAL_UNRESOLVED)]
    if meta["truncated_airframes"]:
        unresolved.append(tagged(f"incompletely searched airframes: {meta['truncated_airframes']}", "APPROXIMATED"))
    return {"schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "name": req.get("name"),
            "tag": tag, "enemy": req["scenario"]["sides"]["enemy"]["tag"], "date": req["scenario"]["date"],
            "request": tagged(req, "APPROXIMATED", "user inputs and schema defaults"),
            "metric": tagged(METRIC, "APPROXIMATED", "land_lab batch columns"),
            "bounds": tagged(meta, "APPROXIMATED", "only the (IC, ground attack) frontier can rank first"),
            "designs": tagged(designs, "SOURCE_DERIVED", "certified Air Designer v0.8"),
            "baseline": tagged({"kind": BASELINE, "design_id": baseline["design_id"]}, "APPROXIMATED"),
            "results": tagged(results, "APPROXIMATED", land_cas.__name__ + " and land_lab, unmodified"),
            "unresolved": unresolved}


def scenario_files(rep):
    """{file name: scenario}: the recommendation of each hit model, one file per seed."""
    stem = f"cas_rank_{rep['tag']}_vs_{rep['enemy']}_{rep['date']}".replace(".", "_")
    return {f"{stem}_{hit}_seed{sc['engine']['seed']}.json": sc
            for hit, r in rep["results"]["value"].items() for sc in r["ranking"][0]["land_lab_scenarios"]}


def emit_scenarios(rep, directory):
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    for name, sc in scenario_files(rep).items():
        (out / name).write_text(json.dumps(sc, indent=1) + "\n", encoding="utf-8")
    return sorted(scenario_files(rep))


def _num(v):
    return "n/a" if v is None else f"{v:.3f}"


def _lines(rep):
    b, req = rep["bounds"]["value"], rep["request"]["value"]
    designs = {d["design_id"]: d for d in rep["designs"]["value"]}
    yield (f"{rep['tag']} vs {rep['enemy']} CAS at {rep['date']}: {req['budget_ic']:g} IC of planes, {req['runs']} "
           f"runs x seeds {req['seeds']}; {b['pareto_size']} Pareto designs, {b['fought']} on the (IC, ground attack) "
           "frontier fought")
    for d in designs.values():
        mods = ", ".join(f"{k}={v}" for k, v in sorted(d["design"]["modules"].items()) if v)
        yield (f"design {d['design_id']}: IC {d['build_cost_ic']:g}, ground attack {d['ground_attack']:g}: "
               f"{d['design']['airframe_id']} {mods} (+{d['equivalent_designs']} with the same IC and attack)")
    yield f"baseline: {rep['baseline']['value']['kind']}: {rep['baseline']['value']['design_id']}"
    for hit, r in rep["results"]["value"].items():
        yield f"hit model {hit}:"
        for x in r["ranking"]:
            lo_hi = x["ic_exchange_range"]
            spread = "n/a" if lo_hi is None else f"{lo_hi[0]:.3f}-{lo_hi[1]:.3f}"
            yield (f"  {x['rank']}. {x['design_id']}: {x['planes']} planes, IC exchange {_num(x['ic_exchange'])} "
                   f"(seeds {spread}), P(win) {_num(x['mine_victory_probability'])}")
        yield (f"  verdict: recommendation {r['verdict']} the baseline"
               + (" (it is the same design)" if r["same_design_as_baseline"] else "")
               + ("; same verdict at half and double budget" if r["holds_under_all_budgets"]
                  else "; the verdict changes with the budget"))
        for s in r["budgets"]:
            yield (f"    {s['budget_ic']:g} IC: {_num(s['recommendation'])} vs {_num(s['baseline'])} {s['verdict']}")


def render_text(rep):
    return "\n".join([f"{rep['classification']} cas_rank (not exactness evidence; schema {rep['schema']})"]
                     + [f"  {x}" for x in _lines(rep)] + [f"  [{u['status']}] {u['value']}" for u in rep["unresolved"]])


def render_markdown(rep):
    return "\n".join([f"# {rep['name'] or 'CAS design ranking'}", "",
                      f"{rep['classification']}: not exactness evidence.", ""]
                     + [f"- {x.strip()}" for x in _lines(rep)] + ["", "## Not modelled", ""]
                     + [f"- {u['value']}" for u in rep["unresolved"]])


def example_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_request(arg):
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise CasRankError(f"request {arg!r} not found (file or example name; examples: {example_names()})")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CasRankError(f"request {arg!r} is not valid JSON: {exc}") from exc


def main(argv=None):
    ap = argparse.ArgumentParser(description="Rank CAS designs by equal-IC land_lab battles (PLANNING_APPROXIMATION)")
    ap.add_argument("request", nargs="?", help="request JSON file or bundled example name")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="text")
    ap.add_argument("--emit-scenarios", default=None, help="write the recommendations' land_lab scenarios here")
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--list-examples", action="store_true")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        if a.list_examples:
            print("\n".join(example_names()))
            return 0
        if not a.request:
            raise CasRankError("give a request file or example name")
        req = validate_request(load_request(a.request))
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, req, a.jobs, a.zip)
        if a.emit_scenarios:
            emit_scenarios(rep, a.emit_scenarios)
    except (MatchupError, DesignerBridgeError, TechAtDateError, ad.AirDesignsError, OSError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    render = {"json": lambda r: json.dumps(r, indent=1), "text": render_text, "markdown": render_markdown}
    print(render[a.format](rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
