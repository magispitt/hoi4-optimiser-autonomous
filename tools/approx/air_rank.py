"""Aircraft Optimizer: rank aircraft designs for a mission by Air Combat Laboratory campaigns (O03a).

PLANNING_APPROXIMATION. A request (keys and defaults: ``air_rank_schema.json``) names a tag, a date, a mission and an
enemy design set. The tag's Pareto designs (``air_designs``) are ranked in two bounded, printed stages:

  1. screen: every Pareto design gets one equal-IC combat against each enemy design, summarised by the certified
     simulator's own ``build_equal_ic_matrix``; the best ``candidates`` go on (with the best candidate per stat);
  2. campaign: each of those fights every enemy design in the equal-IC day-by-day campaign that ``air_lab`` runs
     (``air_lab.engage``), ranked by the geometric mean IC exchange, then the worst matchup.

Nothing here computes a combat formula. Each recommendation carries the ``air_lab`` scenario that reproduces its
campaigns. Missions without a certified kernel (CAS, naval strike, bombing) fail closed. Never exactness evidence.

CLI:  python -m tools.approx.air_rank <request.json | example name> [--format json|text|markdown]
          [--emit-scenarios DIR] | --list-examples
      python -m tools.approx.air_designs --tag T --date D --mission fighter|heavy --objective campaign --enemy E
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from tools.approx import air_lab as al
from tools.approx import air_matchup as am
from tools.approx import budget_guard as bg
from tools.approx import air_naval_combat as anc
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "air_rank/1"
REQUEST_SCHEMA = "air_rank_request/1"
HERE = Path(__file__).resolve().parent
SPEC = json.loads((HERE / "air_rank_schema.json").read_text(encoding="utf-8"))
EXAMPLES_DIR = HERE / "air_rank_requests"
METRIC = ("geometric mean over the enemy design set of the campaign IC exchange ratio (enemy IC lost / own IC lost), "
          "then the worst matchup; the aggregation of the certified build_equal_ic_matrix")
NOT_ASKED = object()
TIE_TOLERANCE = 0.02  # a mean exchange within 2% of the baseline's is a tie (APPROXIMATED choice)
NO_HISTORICAL = ("best-by-static-stat design (highest air_attack): the Country and Save Inspector (start_oob) lists start "
                 "aircraft counts by equipment, not module designs")


class AirRankError(al.AirLabError):
    """Fail-closed error (CLI exit 2)."""


def _default(section, key):
    return SPEC[section][key].get("default")


def _section(data, name, where):
    if not isinstance(data, dict):
        raise AirRankError(f"{where} must be a JSON object")
    for key in data:
        if key not in SPEC[name]:
            why = al.NOT_SUPPORTED.get(key)
            raise AirRankError(f"{where}: unsupported key {key!r}" + (f": {why}" if why else "")
                               + f"; supported keys: {sorted(SPEC[name])}")
    missing = [k for k, v in SPEC[name].items() if v.get("required") and k not in data]
    if missing:
        raise AirRankError(f"{where}: missing required key(s) {missing}")
    return data


def validate_request(req):
    """Structural check against ``air_rank_schema.json``; returns the request with defaults filled in."""
    _section(req, "top", "request")
    if req["schema"] != REQUEST_SCHEMA:
        raise AirRankError(f"request schema must be {REQUEST_SCHEMA!r}")
    r = {k: v["default"] for k, v in SPEC["top"].items() if "default" in v}
    r.update(req)
    if r["mission"] not in am.SIM_MISSIONS:
        raise AirRankError(f"mission {r['mission']!r} is UNRESOLVED: the certified fighter kernel covers "
                           f"{list(am.SIM_MISSIONS)} only; CAS, naval strike and bombing are not ranked")
    if r["designer_mission"] not in am.DESIGNER_MISSIONS:
        raise AirRankError(f"designer_mission must be one of {list(am.DESIGNER_MISSIONS)}")
    enemy = _section(r["enemy"], "enemy", "enemy")
    for who, obj in (("", r), ("enemy.", enemy)):
        if not isinstance(obj["tag"], str):
            raise AirRankError(f"{who}tag must be a country tag")
        al._names(obj.get("assume_technologies", []), f"{who}assume_technologies")
    al._names(r["dlc"], "dlc")
    al._number(r["budget_ic"], "budget_ic", 1.0, 1e9)
    if not bg.valid_gap(r["max_budget_gap"]):
        raise AirRankError("max_budget_gap must be a number from 0 to below 1")
    for key, high in (("horizon_days", 180), ("combats_per_day", 8), ("candidates", 2000), ("top", 20),
                      ("limit", al.MAX_LIMIT)):
        al._int(r[key], key, 1, high)
    if "designs" in enemy:
        designs = enemy["designs"]
        if not isinstance(designs, list) or not 1 <= len(designs) <= al.MAX_WINGS:
            raise AirRankError(f"enemy.designs must be a list of 1 to {al.MAX_WINGS} designs")
        for i, d in enumerate(designs):
            al._check_design(d, f"enemy.designs[{i}]")
    return r


def aggregate(values):
    """``build_equal_ic_matrix``'s row statistics over exchange ratios; None (no own IC lost) is left out, as there."""
    known = [v for v in values if v is not None]
    if not known:
        return None
    geom = 0.0 if min(known) <= 0 else math.exp(sum(math.log(v) for v in known) / len(known))
    return {"geometric_mean_ic_exchange": geom, "worst_matchup": min(known), "best_matchup": max(known),
            "win_rate": sum(v > 1.0 for v in known) / len(known)}


def _wing(sim, row, mission, label):
    """An ``air_lab`` wing with the schema's default inputs."""
    return {"aircraft": am.aircraft_stats(sim, row, mission, label), "mission_efficiency": 1.0,
            "enemy_detection": 1.0, "modifiers": sim.AircraftCombatModifiers(), "combat_damage_modifier": 0.0,
            "reinforcements_per_day": 0.0, "combat_availability": 1.0, "planes": None}


def _spec(design):
    """The ``air_lab`` exact-design object for a designer design dict."""
    return {"airframe_id": design["airframe_id"],
            "modules": {k: v for k, v in design["modules"].items() if v is not None}}


def _designs(zf, req, tag, assume):
    from tools.approx import air_designs as ad
    try:
        return ad.build_report(zf, tag, req["date"], req["designer_mission"],
                               ad.MISSIONS[req["designer_mission"]][2], anc.ALL, req["limit"], (), assume,
                               tuple(req["dlc"]), req["start"])
    except ad.AirDesignsError as exc:
        raise AirRankError(f"{tag}: {exc}") from exc


def _enemy_set(sim, zf, req):
    """[(wing, design spec, why it is in the set)] for the enemy design set, and the truncated airframes."""
    enemy, mission = req["enemy"], req["mission"]
    out, truncated = [], []
    if "designs" in enemy:
        sc = {"sides": {"enemy": enemy}, "date": req["date"], "start": req["start"], "dlc": req["dlc"]}
        source = al._Designs(zf, sc, "enemy")
        for i, d in enumerate(enemy["designs"]):
            row, info = source.row(d, f"enemy.designs[{i}]")
            out.append((_wing(sim, row, mission, "enemy"), _spec(info["design"]), "stated in the request"))
        return out, truncated
    rep = _designs(zf, req, enemy["tag"], enemy.get("assume_technologies", []))
    pool = rep["designs"]
    refs = anc.reference_indices(
        [{"row": r, "ic": r["build_cost_ic"], "id": r["design_id"]} for r in pool], anc.AIR_REFERENCE_STATS,
        lambda x, st: x["row"]["mission_stats"].get(mission, {}).get(st))
    if not refs:
        raise AirRankError(f"enemy {enemy['tag']}: no buildable design at {req['date']} (UNRESOLVED; "
                           "enemy.assume_technologies may be needed)")
    for i, stats in refs.items():
        out.append((_wing(sim, pool[i], mission, "enemy"), _spec(pool[i]["design"]),
                    f"enemy's best {' and '.join(stats)}"))
    return out, rep["search_bounds"]["value"]["truncated_airframes"]


def reproduction_scenario(req, spec, enemies, design_id):
    """The ``air_lab`` scenario whose engagements are the campaigns behind one recommendation."""
    def side(tag, assume, wings):
        return {"tag": tag, "assume_technologies": list(assume), "wings": wings}
    gap = req.get("max_budget_gap", bg.DEFAULT_MAX_BUDGET_GAP)
    return {
        "schema": al.SCENARIO_SCHEMA,
        "name": f"{req['tag']} {design_id} vs {req['enemy']['tag']} design set, {req['date']}",
        "date": req["date"], "start": req["start"], "dlc": list(req["dlc"]), "mission": req["mission"],
        "sides": {
            "mine": side(req["tag"], req.get("assume_technologies", []),
                         [{"name": "candidate", "design": spec}]),
            "enemy": side(req["enemy"]["tag"], req["enemy"].get("assume_technologies", []),
                          [{"name": f"enemy design {i}", "design": e[1]} for i, e in enumerate(enemies, 1)])},
        "sizing": {"mode": "equal_ic", "budget": req["budget_ic"],
                   **({} if gap == bg.DEFAULT_MAX_BUDGET_GAP else {"max_budget_gap": gap})},
        "engine": {"type": "campaign", "horizon_days": req["horizon_days"],
                   "combats_per_day": req["combats_per_day"]},
    }


def verdict(mine, base, tolerance=TIE_TOLERANCE):
    """BEATS / TIES / LOSES on the geometric mean IC exchange; NOT_COMPARABLE when either has none."""
    if mine is None or base is None or base <= 0:
        return "NOT_COMPARABLE"
    q = mine / base
    return "TIES" if abs(q - 1.0) <= tolerance else "BEATS" if q > 1.0 else "LOSES"


def engine_settings(engine):
    """Alternative campaign settings the verdict is re-checked under (half/double horizon, 1 and 8 combats a day)."""
    days, combats = engine["horizon_days"], engine["combats_per_day"]
    out = [{**engine, "horizon_days": d} for d in (max(1, days // 2), min(180, days * 2)) if d != days]
    return out + [{**engine, "combats_per_day": c} for c in (1, 8) if c != combats]


def _compare_baseline(sim, best, base, enemies, sizing, engine):
    """Verdict of the recommendation against the baseline, with its spread over pairings and engine settings."""
    def mean(x, eng):
        fights = [al.engage(sim, x["wing"], e[0], sizing, eng) for e in enemies]
        if not all(v["within_budget_tolerance"] for v in fights):
            return None  # not like for like
        stats = aggregate([v["outcomes"]["mine"]["ic_exchange_ratio"] for v in fights])
        return None if stats is None else stats["geometric_mean_ic_exchange"]

    rows = []
    for eng in [engine, *engine_settings(engine)]:
        a, b = mean(best, eng), mean(base, eng)
        rows.append({"horizon_days": eng["horizon_days"], "combats_per_day": eng["combats_per_day"],
                     "recommendation": a, "baseline": b, "verdict": verdict(a, b)})
    by_enemy = [None if not (p["ic_exchange_ratio"] is not None and q["ic_exchange_ratio"]) else
                p["ic_exchange_ratio"] / q["ic_exchange_ratio"]
                for p, q in zip(best["pairings"], base["pairings"])]
    first = rows[0]
    return {"verdict": first["verdict"],
            "mean_exchange_ratio_to_baseline": None if first["verdict"] == "NOT_COMPARABLE"
            else first["recommendation"] / first["baseline"],
            "tie_tolerance": TIE_TOLERANCE,
            "holds_under_all_settings": len({r["verdict"] for r in rows}) == 1,
            "exchange_ratio_to_baseline_by_enemy_design": by_enemy,
            "run_to_run_spread": "none: the campaign kernel is deterministic, a repeated run gives the same figures",
            "settings": rows}


def build_report(zf, request):
    req = validate_request(request)
    mission, budget = req["mission"], float(req["budget_ic"])
    gap = req["max_budget_gap"]
    sizing = {"mode": "equal_ic", "budget": budget, "max_budget_gap": gap}
    engine = {"type": "campaign", "horizon_days": req["horizon_days"], "combats_per_day": req["combats_per_day"]}
    sim, sreport = am._sim()
    try:
        enemies, enemy_truncated = _enemy_set(sim, zf, req)
        mine = _designs(zf, req, req["tag"], req.get("assume_technologies", []))
        if not mine["designs"]:
            raise AirRankError(f"{req['tag']}: no buildable design at {req['date']} (UNRESOLVED; "
                               "assume_technologies may be needed)")
        opponents = [e[0]["aircraft"] for e in enemies]
        # two identical enemy designs would collide as matrix keys
        opponents = [sim.AircraftStats(**{**{f: getattr(a, f) for f in a.__dataclass_fields__},
                                          "design_id": f"enemy{i}:{a.design_id}"})
                     for i, a in enumerate(opponents, 1)]
        items, screened, unranked = [], [], []
        for row in mine["designs"]:
            try:
                wing = _wing(sim, row, mission, "mine")
            except am.AirMatchupError:
                continue
            if int(budget / wing["aircraft"].ic_cost) < 1:
                continue
            items.append({"row": row, "wing": wing, "ic": wing["aircraft"].ic_cost, "id": row["design_id"]})
        for x in items:
            matrix, _ = sim.build_equal_ic_matrix([x["wing"]["aircraft"], *opponents], budget_per_side=budget)
            values, ratios = [], []
            for o in opponents:
                a, ic_a, ic_b = x["wing"]["aircraft"], x["wing"]["aircraft"].ic_cost, o.ic_cost
                k = al.equal_ic_scale(ic_a, ic_b, budget, gap)
                q = bg.ratio(math.floor(k * budget / ic_a + 1e-9) * ic_a, math.floor(k * budget / ic_b + 1e-9) * ic_b)
                ratios.append(q)
                if not bg.within(q, gap):
                    continue
                m = matrix if k == 1 else sim.build_equal_ic_matrix([a, o], budget_per_side=k * budget)[0]
                values.append(m[(a.design_id, o.design_id)])
            x["screen"] = aggregate(values)
            if not any(bg.within(q, gap) for q in ratios):
                unranked.append({"design_id": x["id"], "design": _spec(x["row"]["design"]), "reason":
                                 "UNRANKED: every matchup is excluded; "
                                 + "; ".join(f"vs enemy design {i}: {bg.reason(q, gap, al.CAP_REASON)}"
                                             for i, q in enumerate(ratios, 1))})
        order = sorted((x for x in items if x["screen"]), key=lambda x: (
            -x["screen"]["geometric_mean_ic_exchange"], -x["screen"]["worst_matchup"], x["ic"], x["id"]))
        for rank, x in enumerate(order, 1):
            x["screen_rank"] = rank
        naive_stat = "air_attack"
        refs = anc.reference_indices(items, anc.AIR_REFERENCE_STATS,
                                     lambda x, st: x["row"]["mission_stats"][mission].get(st))
        picked = {}
        for x in order[:req["candidates"]] + [items[i] for i in refs]:
            picked.setdefault(x["id"], x)
        for x in picked.values():
            vals = [al.engage(sim, x["wing"], e[0], sizing, engine) for e in enemies]
            fair = [v for v in vals if v["within_budget_tolerance"]]
            ratios = [v["outcomes"]["mine"]["ic_exchange_ratio"] for v in fair]
            stats = aggregate(ratios)
            x["unbounded"] = sum(v["outcomes"]["mine"]["ic_lost"] == 0 and v["outcomes"]["enemy"]["ic_lost"] > 0
                                 for v in fair)
            x["excluded"] = len(vals) - len(fair)
            x["pairings"] = [{"enemy_design": i, "planes": v["planes"], "scale": v["scale"],
                              **{k: v[k] for k in ("budget_ratio", "within_budget_tolerance", "max_budget_gap")},
                              **({} if v["within_budget_tolerance"] else
                                 {"excluded_reason": bg.reason(v["budget_ratio"], gap, al.CAP_REASON)}),
                              "ic_exchange_ratio": v["outcomes"]["mine"]["ic_exchange_ratio"],
                              "ic_lost": v["outcomes"]["mine"]["ic_lost"],
                              "enemy_ic_lost": v["outcomes"]["enemy"]["ic_lost"]}
                             for i, v in enumerate(vals, 1)]
            x["campaign"] = stats
            if stats:
                screened.append(x)
    except sim.AirCombatError as exc:
        raise AirRankError(f"rejected by the certified simulator: {exc}") from exc
    if not screened:
        raise AirRankError("no candidate could be ranked: no engagement gave an IC exchange (UNRESOLVED)")
    screened.sort(key=lambda x: (-x["campaign"]["geometric_mean_ic_exchange"], -x["campaign"]["worst_matchup"],
                                 x["ic"], x["id"]))
    naive_id = min(items, key=lambda x: (-(x["row"]["mission_stats"][mission].get(naive_stat) or 0),
                                         x["ic"], x["id"]))["id"]

    def entry(rank, x):
        spec = _spec(x["row"]["design"])
        return {"rank": rank, "design_id": x["id"], "design": spec, "build_cost_ic": x["ic"],
                **x["campaign"], "screen_rank": x.get("screen_rank"), "unbounded_pairings": x["unbounded"],
                "excluded_pairings": x["excluded"],
                "pairings": x["pairings"],
                "air_lab_scenario": reproduction_scenario(req, spec, enemies, x["id"])}

    groups = {}  # designs with identical simulator stats fight identically: one rank, the others listed with it
    for x in screened:
        ac = x["wing"]["aircraft"]
        key = tuple(getattr(ac, f) for f in ac.__dataclass_fields__ if f not in ("design_id", "name"))
        groups.setdefault(key, []).append(x)
    ranked = [{**entry(i, g[0]), "equivalent_designs": [_spec(x["row"]["design"]) for x in g[1:]]}
              for i, g in enumerate(groups.values(), 1)]
    naive = next((r for r, g in zip(ranked, groups.values()) if any(x["id"] == naive_id for x in g)), None)
    truncated = mine["search_bounds"]["value"]["truncated_airframes"]
    base = next(x for x in items if x["id"] == naive_id)
    try:
        if "pairings" not in base:  # the baseline was not among the campaign candidates
            vals = [al.engage(sim, base["wing"], e[0], sizing, engine) for e in enemies]
            base["pairings"] = [{"ic_exchange_ratio": v["outcomes"]["mine"]["ic_exchange_ratio"]} for v in vals]
        compared = _compare_baseline(sim, screened[0], base, enemies, sizing, engine)
    except sim.AirCombatError as exc:
        raise AirRankError(f"rejected by the certified simulator: {exc}") from exc
    baseline = {"kind": NO_HISTORICAL, "design_id": naive_id, "design": _spec(base["row"]["design"]),
                "build_cost_ic": base["ic"], "recommendation_design_id": screened[0]["id"], **compared}
    unresolved = [tagged(u, "UNRESOLVED") for u in al.UNRESOLVED_ALWAYS]
    unresolved.append(tagged("which designs the enemy actually builds is unknown; the enemy design set is an "
                             "assumption", "UNRESOLVED"))
    unresolved.append(tagged("production resources, research cost and MIO bonuses do not enter the ranking",
                             "UNRESOLVED"))
    for who, names in (("own", truncated), ("enemy", enemy_truncated)):
        if names:
            unresolved.append(tagged(f"{who} designs are incompletely searched: generation stopped at limit "
                                     f"{req['limit']} for {', '.join(names)}", "APPROXIMATED"))
    if any(r["unbounded_pairings"] for r in ranked[:req["top"]]):
        unresolved.append(tagged("a recommendation lost no IC in some pairing: that pairing has no finite exchange "
                                 "and is left out of its mean", "UNRESOLVED"))
    if any(r["excluded_pairings"] for r in ranked[:req["top"]]):
        unresolved.append(tagged("a recommendation has pairings outside the budget tolerance: its mean covers only "
                                 "the other pairings and is not like for like with designs that kept all of them",
                                 "APPROXIMATED"))
    return {
        "label": bg.NOT_VALIDATED, "unranked": unranked,
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "name": req.get("name"), "tag": req["tag"], "enemy": req["enemy"]["tag"], "date": req["date"],
        "mission": tagged(mission, "APPROXIMATED", "user choice"),
        "request": tagged(req, "APPROXIMATED", "user inputs and schema defaults"),
        "metric": tagged(METRIC, "APPROXIMATED", am.SIM_NOTE),
        "enemy_design_set": tagged([{"design": e[1], "why": e[2], "build_cost_ic": e[0]["aircraft"].ic_cost}
                                    for e in enemies], "APPROXIMATED", "which designs the enemy flies is assumed"),
        "bounds": tagged({"pareto_size": mine["pareto_size"], "screened": len(items),
                          "campaign_candidates_bound": req["candidates"], "campaign_fought": len(picked),
                          "ranked": len(screened), "distinct_stat_ranks": len(ranked), "not_campaign_fought": len(items) - len(picked),
                          "truncated_airframes": truncated}, "APPROXIMATED",
                         "designs outside the screen were not fought in campaigns"),
        "naive_top_air_attack": None if naive is None else {
            "design_id": naive_id, **{k: naive[k] for k in ("rank", "geometric_mean_ic_exchange", "worst_matchup")}},
        "naive_design_id": naive_id,
        "baseline": tagged(baseline, "APPROXIMATED", "comparison of two designs under the documented model only"),
        "recommendations": ranked[:req["top"]],
        "simulator": sreport, "unresolved": unresolved,
    }


def _head(rep):
    b, r = rep["bounds"]["value"], rep["request"]["value"]
    return [f"{rep['classification']} {rep['tag']} vs {rep['enemy']} {rep['mission']['value']} at {rep['date']} "
            f"(not exactness evidence; {bg.NOT_VALIDATED}; schema {rep['schema']})",
            f"equal IC {r['budget_ic']:g}, {r['horizon_days']} days, {r['combats_per_day']} combats/day; "
            f"{len(rep['enemy_design_set']['value'])} enemy designs",
            f"Pareto designs {b['pareto_size']}; screened {b['screened']}; campaign-fought {b['campaign_fought']} "
            f"(bound {b['campaign_candidates_bound']} plus per-stat best); not campaign-fought "
            f"{b['not_campaign_fought']}; incompletely searched airframes: {b['truncated_airframes'] or 'none'}"]


def _design_text(d):
    return f"{d['airframe_id']} " + ", ".join(f"{k}={v}" for k, v in sorted(d["modules"].items()))


def _lines(rep):
    for i, e in enumerate(rep["enemy_design_set"]["value"], 1):
        yield f"enemy design {i} ({e['why']}, IC {e['build_cost_ic']:g}): {_design_text(e['design'])}"
    for r in rep["recommendations"]:
        yield (f"{r['rank']}. exchange {r['geometric_mean_ic_exchange']:.3f} (worst {r['worst_matchup']:.3f}, "
               f"wins {r['win_rate']:.0%}), IC {r['build_cost_ic']:g}: {_design_text(r['design'])}"
               + "; IC ratio " + " ".join(bg.cell(p) for p in r["pairings"])
               + (f" (+{len(r['equivalent_designs'])} with identical combat stats)" if r["equivalent_designs"] else ""))
    for u in rep["unranked"]:
        yield f"{_design_text(u['design'])}: {u['reason']}"
    n = rep["naive_top_air_attack"]
    if n:
        yield (f"single-stat top air_attack design ranks {n['rank']}: exchange "
               f"{n['geometric_mean_ic_exchange']:.3f} (worst {n['worst_matchup']:.3f})")
    b = rep["baseline"]["value"]
    ratio = b["mean_exchange_ratio_to_baseline"]
    yield (f"baseline: {b['kind']}: {_design_text(b['design'])}")
    yield (f"verdict: recommendation {b['verdict']} the baseline"
           + ("" if ratio is None else f" (mean exchange x{ratio:.3f}, tie within {b['tie_tolerance']:.0%})")
           + ("; same verdict under every setting below" if b["holds_under_all_settings"]
              else "; the verdict CHANGES across the settings below"))
    yield ("spread by enemy design (recommendation / baseline): "
           + " ".join("n/a" if q is None else f"{q:.3f}" for q in b["exchange_ratio_to_baseline_by_enemy_design"]))
    for s in b["settings"]:
        cell = " vs ".join("n/a" if s[k] is None else f"{s[k]:.3f}" for k in ("recommendation", "baseline"))
        yield f"  {s['horizon_days']} days, {s['combats_per_day']} combats/day: {cell} {s['verdict']}"
    yield f"run-to-run spread: {b['run_to_run_spread']}"


def render_text(rep):
    return "\n".join(_head(rep) + [f"  {x}" for x in _lines(rep)]
                     + [f"  [{u['status']}] {u['value']}" for u in rep["unresolved"]])


def render_markdown(rep):
    head = _head(rep)
    return "\n".join([f"# {rep['name'] or 'Aircraft ranking'}", ""] + [x + "  " for x in head] + [""]
                     + [f"- {x}" for x in _lines(rep)] + ["", "## Not modelled", ""]
                     + [f"- {u['value']}" for u in rep["unresolved"]])


def scenario_files(rep):
    """{file name: scenario} for the recommendations."""
    stem = f"air_rank_{rep['tag']}_vs_{rep['enemy']}_{rep['date']}".replace(".", "_")
    return {f"{stem}_rank{r['rank']}.json": r["air_lab_scenario"] for r in rep["recommendations"]}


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
        raise AirRankError(f"request {arg!r} not found (file or example name; examples: {example_names()})")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AirRankError(f"request {arg!r} is not valid JSON: {exc}") from exc


def run_cli(request, fmt, directory=None, zip_path=None, max_budget_gap=None):
    """Run one request and print it; returns the exit code. Fail-closed errors exit 2."""
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.tech_at_date import TechAtDateError
    try:
        req = request() if callable(request) else request
        if max_budget_gap is not None and isinstance(req, dict):
            req = {**req, "max_budget_gap": max_budget_gap}
        req = validate_request(req)
        with open_pinned(zip_path) as zf:
            rep = build_report(zf, req)
    except (am.AirMatchupError, DesignerBridgeError, TechAtDateError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    if directory:
        emit_scenarios(rep, directory)
    render = {"json": lambda r: json.dumps(r, indent=1), "text": render_text, "markdown": render_markdown}
    print(render[fmt](rep))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Rank aircraft designs by equal-IC campaigns (PLANNING_APPROXIMATION)")
    ap.add_argument("request", nargs="?", help="request JSON file or bundled example name")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="text")
    ap.add_argument("--emit-scenarios", default=None, help="write each recommendation's air_lab scenario here")
    ap.add_argument("--list-examples", action="store_true")
    ap.add_argument("--max-budget-gap", type=float, default=None)
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    if a.list_examples:
        print("\n".join(example_names()))
        return 0
    if not a.request:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED",
                          "error": "give a request file or example name"}))
        return 2
    return run_cli(lambda: load_request(a.request), a.format, a.emit_scenarios, a.zip, a.max_budget_gap)


if __name__ == "__main__":
    sys.exit(main())
