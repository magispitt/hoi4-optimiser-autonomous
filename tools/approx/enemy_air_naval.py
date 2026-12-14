"""Enemy air and naval estimate at the war date (PLANNING_APPROXIMATION; X067, ``enemy_force --air-naval``).

The estimate is the enemy's start air wings and ships (``start_oob``, X065) plus what a fixed production split adds
between 1936.1.1 and the war date:

  * output per line is the ``production_plan`` simulation (construction_plan "mil-only" military factories, constant
    start dockyards, start production modifiers), run with a unit cost of 1 to obtain the IC of each line;
  * on 1936.1.1 and each later 1 January the enemy's technologies at that date (same research targets and asserted
    technologies) select each line's design: the top row of the ``air_designs`` / ``ship_designs`` single-stat
    ranking. Earlier periods never change when the war date moves later, so counts never fall;
  * a design's units are floor(IC of the periods that chose it / its designer build cost).

Read-only on the pinned game files; never exactness evidence; nothing is specific to a country.
"""
from __future__ import annotations

import json
import math
import os

from tools.approx.tech_index import tagged

PRODUCTION_START = "1936.1.1"
AIR_LINES = ("fighter", "cas", "naval", "heavy")
SHIP_LINES = ("destroyer", "light_cruiser", "heavy_cruiser", "battleship", "carrier", "submarine")
LINES = {"air": AIR_LINES, "naval": SHIP_LINES}
DEFAULT_SPLIT_NAME = "default_split_v1"
DEFAULT_SPLIT = {"air": {"fighter": 0.2, "cas": 0.1, "naval": 0.1}, "naval": {"destroyer": 0.5, "submarine": 0.5}}
BOUNDS = {"air_limit": 20_000, "ship_limit": 50, "max_hulls": 1}
SPLIT_NOTE = ("APPROXIMATED production split: air shares are of all military factories (the rest is not counted "
              "here), naval shares are of dockyards; AI production behaviour is UNRESOLVED")
SIMPLIFICATIONS = [
    "Designs are re-chosen on 1936.1.1 and each later 1 January from the technologies at that date; switching a "
    "line's design costs no efficiency.",
    "Each line's design is the top row of the designer's default single-stat ranking (not a combat ranking).",
    "Military factories follow construction_plan 'mil-only'; dockyards stay at the start count.",
    "A period with no buildable design makes nothing for that line; its IC is reported and not redistributed.",
    "Designer DLC sets are the air_designs / ship_designs defaults, whatever --dlc declares for the start units.",
    "Start units and produced units are added as counts; no losses, upgrades, refits or scrapping.",
]
UNRESOLVED = (
    "enemy AI production behaviour (the split is assumed)",
    "enemy AI design choice: common/ai_equipment preferences are not converted into designs",
    "resource shortages, trade, fuel, training and air base capacity",
    "dockyard construction; ships still building at the start of the game",
    "start equipment stockpiles (aircraft not in a wing)",
)


class EnemyAirNavalError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def parse_enemy_allocation(raw):
    """``{"air": {line: share}, "naval": {hull: share}}`` (inline JSON, file path or dict) -> (split, name).

    A pool that is not given keeps the default split. Each share is in [0, 1]; each pool sums to at most 1."""
    split = {k: dict(v) for k, v in DEFAULT_SPLIT.items()}
    if raw is None:
        return split, DEFAULT_SPLIT_NAME
    data = raw
    if not isinstance(raw, dict):
        text = raw
        if not raw.lstrip().startswith("{") and os.path.exists(raw):
            with open(raw, encoding="utf-8") as fh:
                text = fh.read()
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise EnemyAirNavalError(f"--enemy-allocation is not valid JSON: {exc}") from None
    if not isinstance(data, dict) or not data or set(data) - set(LINES):
        raise EnemyAirNavalError('--enemy-allocation must be {"air": {line: share}, "naval": {hull: share}}')
    for pool, shares in data.items():
        if not isinstance(shares, dict) or set(shares) - set(LINES[pool]):
            raise EnemyAirNavalError(f"--enemy-allocation {pool}: lines must be among {list(LINES[pool])}")
        for k, v in shares.items():
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= 1:
                raise EnemyAirNavalError(f"--enemy-allocation {pool}.{k}: share must be in [0, 1], got {v!r}")
        if sum(shares.values()) > 1 + 1e-9:
            raise EnemyAirNavalError(f"--enemy-allocation {pool} shares sum to {sum(shares.values())} > 1")
        split[pool] = {k: float(v) for k, v in shares.items()}
    return split, "user (--enemy-allocation; a pool not given keeps " + DEFAULT_SPLIT_NAME + ")"


def period_starts(date):
    """1936.1.1 and every later 1 January before ``date``; empty when no time has elapsed."""
    from tools.approx.tech_schedule import ScheduleError, date_to_day
    try:
        start, end = date_to_day(PRODUCTION_START), date_to_day(date)
    except ScheduleError as exc:
        raise EnemyAirNavalError(str(exc)) from exc
    if end < start:
        raise EnemyAirNavalError(f"--air-naval needs a date on or after {PRODUCTION_START}, got {date}")
    out, year = [], 1936
    while date_to_day(f"{year}.1.1") < end:
        out.append(f"{year}.1.1")
        year += 1
    return out


def cumulative_ic(zf, tag, date, split):
    """{pool: {line: IC produced from 1936.1.1 up to date}} from production_plan (unit cost 1)."""
    from tools.approx import production_plan as pp
    args = {}
    for pool, key in (("air", "allocation"), ("naval", "naval_allocation")):
        args[key] = {k: {"share": v, "build_cost_ic": 1.0} for k, v in split[pool].items() if v > 0} or None
    out = {pool: {k: 0.0 for k in split[pool]} for pool in split}
    if not any(args.values()):
        return out
    try:
        rep = pp.build_report(zf, tag, date, args["allocation"], naval_allocation=args["naval_allocation"])
    except pp.ProductionPlanError as exc:
        raise EnemyAirNavalError(f"enemy production ({tag}): {exc}") from exc
    for ln in rep["lines"]:
        out["air" if ln["kind"] == "military" else "naval"][ln["equipment"]] = ln["ic_produced"]["value"]
    return out


def top_design(pool, line, technologies, bounds):
    """The line's top-ranked design for a technology set, or None."""
    if pool == "air":
        from tools.approx import air_designs as ad
        rows = ad.designs_for(line, technologies, top=1, limit=bounds["air_limit"])["designs"]
    else:
        from tools.approx import ship_designs as sd
        rows = sd.designs_for(line, technologies, top=1, limit=bounds["ship_limit"],
                              max_hulls=bounds["max_hulls"])["designs"]
    if not rows or not rows[0]["build_cost_ic"]:
        return None
    r = rows[0]
    return {"design_id": r["design_id"], "design": r["design"], "build_cost_ic": r["build_cost_ic"]}


def produce(starts, date, split, ic_at, design_at):
    """Pure period accounting. ``ic_at(date)`` -> cumulative IC; ``design_at(pool, line, date)`` -> design or None.

    Returns (rows per pool, missing-design periods)."""
    previous = {pool: {k: 0.0 for k in split[pool]} for pool in split}
    rows, missing = {pool: {} for pool in split}, []
    for i, begin in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else date
        total = ic_at(end)
        for pool in split:
            for line, share in split[pool].items():
                if share <= 0:
                    continue
                ic = total[pool][line] - previous[pool][line]
                design = design_at(pool, line, begin)
                if design is None:
                    missing.append({"pool": pool, "line": line, "from": begin, "to": end, "ic": round(ic, 6)})
                    continue
                row = rows[pool].setdefault((line, design["design_id"]), {"line": line, "from": begin, "ic": 0.0,
                                                                          **design})
                row["ic"] += ic
        previous = total
    out = {}
    for pool, by_key in rows.items():
        out[pool] = [{**r, "to": date, "ic": round(r["ic"], 6),
                      "units": math.floor(r["ic"] / r["build_cost_ic"] + 1e-9)}
                     for _, r in sorted(by_key.items())]
    return out, missing


def _pool(start_total, start_detail, produced, count_key):
    made = sum(r["units"] for r in produced)
    value = None if start_total["value"] is None else start_total["value"] + made
    return {
        "start": start_total, count_key: start_detail,
        "produced": tagged(produced, "APPROXIMATED", "designs and unit counts of the fixed split; each design's "
                                                     "stats and build cost are the certified designer's"),
        "produced_units": tagged(made, "APPROXIMATED"),
        "estimate": tagged(value, "APPROXIMATED" if value is not None else "UNRESOLVED",
                           "start units (start_oob) plus produced units" if value is not None else
                           "the start total is UNRESOLVED (see start); produced units are listed"),
    }


def section(zf, tag, date, targets=(), assume=(), allocation=None, dlcs=None, bounds=None, technologies_at=None):
    """The enemy's air and naval estimate. ``technologies_at(date)`` gives the technology list at a date."""
    from tools.approx import start_oob
    from tools.approx.force_for_date import trust_status
    split, split_name = parse_enemy_allocation(allocation)
    starts = period_starts(date)
    bounds = {**BOUNDS, **{k: v for k, v in (bounds or {}).items() if v is not None}}
    if any(not isinstance(v, int) or v < 1 for v in bounds.values()):
        raise EnemyAirNavalError("--air-limit, --ship-limit and --max-hulls must be positive integers")
    if starts and technologies_at is None:
        raise EnemyAirNavalError("a technology source is required once time has elapsed")
    oob = start_oob.build_report(zf, tag, dlcs, PRODUCTION_START, evaluate_templates=False)
    ics, techs, designs = {}, {}, {}

    def ic_at(day):
        if day not in ics:
            ics[day] = cumulative_ic(zf, tag, day, split)
        return ics[day]

    def design_at(pool, line, day):
        if day not in techs:
            techs[day] = tuple(sorted(technologies_at(day)))
        key = (pool, line, techs[day])
        if key not in designs:
            designs[key] = top_design(pool, line, list(techs[day]), bounds)
        return designs[key]

    produced, missing = produce(starts, date, split, ic_at, design_at)
    trust = trust_status()
    air, naval = oob["air"], oob["naval"]
    air_out = _pool(air["aircraft"], tagged(air["by_equipment"], air["aircraft"]["status"], "read from the files"),
                    produced.get("air", []), "start_by_equipment")
    air_out["start_wings"] = air["wings"]
    naval_out = _pool(naval["ships"], tagged(naval["by_hull"], naval["ships"]["status"], "read from the files"),
                      produced.get("naval", []), "start_by_hull")
    naval_out["start_fleets"] = tagged(naval["fleets"], naval["ships"]["status"])
    naval_out["files_read"] = oob["files_read"]
    air_out["design_trust"] = trust.get("designer_bridge` / `air_designs", "EXPERIMENTAL (no README row)")
    naval_out["design_trust"] = trust.get("ship_designs", "EXPERIMENTAL (no README row)")
    unresolved = [tagged(u, "UNRESOLVED") for u in UNRESOLVED]
    unresolved += [tagged(m, "UNRESOLVED", "no buildable design in this period; the IC makes no units")
                   for m in missing]
    unresolved += [u for u in oob["unresolved"] if isinstance(u["value"], dict)
                   and set(u["value"].get("kinds", ())) & {"air", "naval"}]
    return {
        "split": tagged({"name": split_name, **split}, "APPROXIMATED", SPLIT_NOTE),
        "bounds": tagged(bounds, "APPROXIMATED", "designer search bounds"),
        "period_starts": tagged(starts, "APPROXIMATED", "design re-selection dates"),
        "simplifications": tagged(SIMPLIFICATIONS, "APPROXIMATED"),
        "air": air_out, "naval": naval_out, "unresolved": unresolved,
    }


def text_lines(sec):
    split = sec["split"]["value"]
    L = [f"enemy production split [APPROXIMATED]: {split['name']}; air {split['air']}; naval {split['naval']}"]
    for pool, noun in (("air", "aircraft"), ("naval", "ships")):
        p = sec[pool]
        L.append(f"enemy {noun}: estimate {p['estimate']['value']} [{p['estimate']['status']}] = start "
                 f"{p['start']['value']} [{p['start']['status']}] + produced {p['produced_units']['value']} "
                 f"[APPROXIMATED]; designs {p['design_trust']}")
        L += [f"enemy {noun} produced [APPROXIMATED]: {r['units']} x {r['line']} {r['design_id']} "
              f"(IC {r['build_cost_ic']}, chosen from {r['from']})" for r in p["produced"]["value"]]
    L += [f"UNRESOLVED (air/naval): {u['value']}" for u in sec["unresolved"]]
    return L
