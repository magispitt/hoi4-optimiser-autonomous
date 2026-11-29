"""Research-slot schedule for a tech route (PLANNING_APPROXIMATION).

Schedules the dependency-first route from ``tools.approx.tech_path`` across N parallel
research slots from a start date, applying an ahead-of-time penalty built from
``NTechnology.BASE_YEAR_AHEAD_PENALTY_FACTOR``. Read-only; never exactness evidence.

Named simplifications (all APPROXIMATED):
  * list scheduling: technologies are taken in route order; each goes to the slot that
    is free earliest and starts once its prerequisites are complete (all in-route
    dependencies; any one parent, as in tech_path);
  * no research-speed bonuses (ideas, advisors, tech sharing, design teams, ...) are
    applied — base speed is one point per day, so base days = research_cost x
    NTechnology.BASE_TECH_COST;
  * 365-day calendar years (no leap days).

Ahead-of-time penalty — UNRESOLVED form, reported as two bounds:
  The define comment says BASE_TECH_COST is "multiplied with tech cost and ahead of time
  penalties" and BASE_YEAR_AHEAD_PENALTY_FACTOR is the "Base year ahead penalty"; the
  exact time measure is not stated in source. With F = that factor and
  y(t) = max(0, years from day t to 1 January of start_year):
  * lower bound: the penalty is re-evaluated continuously — progress per day is
    1 / (1 + F * y(t));
  * upper bound: the multiplier 1 + F * ceil(y(start)) is fixed at research start; the
    scheduler may delay a start to a later year boundary when that completes earlier.
  Without any ahead-of-time research both bounds equal the base-day schedule.
"""
from __future__ import annotations

import math

from tools.approx.tech_index import tagged

MONTH_DAYS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
YEAR_DAYS = 365
BOUNDS = ("lower", "upper")


class ScheduleError(ValueError):
    pass


def date_to_day(date):
    """Day number of a Y.M.D date in a 365-day calendar."""
    try:
        y, m, d = (int(x) for x in date.split("."))
    except ValueError:
        raise ScheduleError(f"invalid date {date!r}; expected YYYY.M.D") from None
    if not (1 <= m <= 12 and 1 <= d <= MONTH_DAYS[m - 1]):
        raise ScheduleError(f"invalid date {date!r}")
    return y * YEAR_DAYS + sum(MONTH_DAYS[:m - 1]) + (d - 1)


def day_to_date(day):
    day = int(math.floor(day + 1e-9))
    y, rem = divmod(day, YEAR_DAYS)
    m = 0
    while rem >= MONTH_DAYS[m]:
        rem -= MONTH_DAYS[m]
        m += 1
    return f"{y}.{m + 1}.{rem + 1}"


def _years_ahead(t, start_year):
    return max(0.0, (start_year * YEAR_DAYS - t) / YEAR_DAYS)


def completion_lower(start, base_days, start_year, factor):
    """Continuous penalty: integrate progress 1/(1+F*y(t)) until base_days reached."""
    if start_year is None or factor == 0:
        return start + base_days
    boundary = start_year * YEAR_DAYS
    if start >= boundary:
        return start + base_days
    # progress gained between start and boundary: ∫ dt / (1 + F*(B - t)/365)
    a = YEAR_DAYS / factor

    def progress(t0, t1):  # both <= boundary
        return a * math.log((1 + factor * (boundary - t0) / YEAR_DAYS) /
                            (1 + factor * (boundary - t1) / YEAR_DAYS))
    full = progress(start, boundary)
    if full >= base_days:
        # solve progress(start, t) = base_days for t
        k = (1 + factor * (boundary - start) / YEAR_DAYS) / math.exp(base_days / a)
        return boundary - (k - 1) * YEAR_DAYS / factor
    return boundary + (base_days - full)


def completion_upper(earliest, base_days, start_year, factor):
    """Multiplier fixed at start (whole years ahead, rounded up); may wait for a year boundary."""
    def at(s):
        y = math.ceil(_years_ahead(s, start_year) - 1e-9) if start_year is not None else 0
        return s + base_days * (1 + factor * y), s, y
    cands = [at(earliest)]
    if start_year is not None:
        k = math.ceil(_years_ahead(earliest, start_year) - 1e-9)
        for j in range(k):
            s = start_year * YEAR_DAYS - j * YEAR_DAYS
            if s >= earliest:
                cands.append(at(s))
    return min(cands)


def schedule(index, route_ids, granted, slots, start_date):
    techs = index["technologies"]
    factor_t = index["defines"]["BASE_YEAR_AHEAD_PENALTY_FACTOR"]
    if factor_t["status"] != "SOURCE_DERIVED":
        raise ScheduleError("NTechnology.BASE_YEAR_AHEAD_PENALTY_FACTOR unresolved")
    factor = factor_t["value"]
    if slots < 1:
        raise ScheduleError("--slots must be >= 1")
    t0 = date_to_day(start_date)
    route = set(route_ids)
    owned = set(granted)
    out = {}
    for bound in BOUNDS:
        free = [t0] * slots
        done = {}
        rows = []
        for tid in route_ids:
            t = techs[tid]
            bd = t["base_days"]["value"]
            if bd is None:
                raise ScheduleError(f"base days unresolved for {tid!r}")
            deps = [d for d in t["dependencies"] if isinstance(d, str) and d in route]
            ready = max([t0] + [done[d] for d in deps])
            parents = t["parents"]
            if parents and not any(p in owned for p in parents):
                pdone = [done[p] for p in parents if p in done]
                if not pdone:
                    raise ScheduleError(f"no scheduled parent for {tid!r}")
                ready = max(ready, min(pdone))
            slot = min(range(slots), key=lambda i: (free[i], i))
            earliest = max(ready, free[slot])
            sy = t["start_year"]["value"]
            if bound == "lower":
                start = earliest
                end = completion_lower(start, bd, sy, factor)
                ahead_years = _years_ahead(start, sy) if sy is not None else 0
            else:
                end, start, ahead_years = completion_upper(earliest, bd, sy, factor)
            free[slot] = end
            done[tid] = end
            rows.append({"id": tid, "slot": slot + 1, "start_day": round(start - t0, 3),
                         "end_day": round(end - t0, 3), "start": day_to_date(start),
                         "complete": day_to_date(math.ceil(end - 1e-9)),
                         "duration_days": round(end - start, 3), "base_days": bd,
                         "years_ahead_at_start": round(ahead_years, 4)})
        makespan = max([r["end_day"] for r in rows], default=0)
        out[bound] = {"rows": rows, "total_days": round(makespan, 3),
                      "completion_date": day_to_date(t0 + math.ceil(makespan - 1e-9))}
    return {
        "slots": slots,
        "start": start_date,
        "heuristic": tagged("list scheduling in route order onto the earliest-free slot", "APPROXIMATED"),
        "research_speed_bonuses": tagged(None, "UNRESOLVED",
                                         "no research-speed bonuses applied (none supplied as source-resolved inputs)"),
        "ahead_of_time_penalty": tagged(
            {"factor": factor, "lower": "progress/day = 1/(1 + F*y(t)), y re-evaluated continuously",
             "upper": "duration = base_days*(1 + F*ceil(y(start))), start may wait for a year boundary"},
            "UNRESOLVED",
            "NTechnology.BASE_YEAR_AHEAD_PENALTY_FACTOR (SOURCE_DERIVED) and BASE_TECH_COST comment "
            "'multiplied with tech cost and ahead of time penalties'; time measure not stated in source, "
            "so both bounds are reported"),
        "calendar": tagged("365-day years, no leap days", "APPROXIMATED"),
        "lower": out["lower"],
        "upper": out["upper"],
    }
