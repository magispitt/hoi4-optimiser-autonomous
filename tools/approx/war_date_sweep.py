"""War-date sweep for ``force_for_date`` (X051, PLANNING_APPROXIMATION).

Runs the unchanged single-date pipeline (``force_for_date.build_report``) once per war date and tabulates, per
date, factories, technologies, recommended designs, the production split and the objective score, plus the
earliest swept date at which each user-named threshold is met. Each row carries the full single-date report,
equal to a direct run with the same arguments.

Thresholds are user planning scores, not combat predictions. The earliest date is the earliest *swept* date, not
an interpolated day. Never exactness evidence; nothing is specific to a country. Used through
``python -m tools.approx.force_for_date --war-date-sweep ... | --sweep-every N --until D``.
"""
from __future__ import annotations

import math

from tools.approx.tech_index import CLASSIFICATION, tagged
from tools.approx.tech_schedule import MONTH_DAYS, ScheduleError, date_to_day

SCHEMA = "war_date_sweep/1"
MAX_DATES = 24
METRICS = ("divisions_fielded", "military_factories", "civilian_factories", "technologies", "objective_score",
           "units:<equipment_id>")


class SweepError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def _day(date):
    try:
        return date_to_day(date)
    except ScheduleError as exc:
        raise SweepError(str(exc)) from None


def _checked(dates):
    if not dates:
        raise SweepError("the sweep needs at least one date")
    if len(dates) > MAX_DATES:
        raise SweepError(f"{len(dates)} sweep dates > {MAX_DATES}; use fewer dates or a longer step")
    by_day = {}
    for d in dates:
        day = _day(d)
        if day in by_day:
            raise SweepError(f"sweep date {d} is given twice")
        by_day[day] = d
    return [by_day[k] for k in sorted(by_day)]


def parse_dates(raw):
    """``D1,D2,...`` -> the dates in chronological order."""
    return _checked([x.strip() for x in str(raw).split(",") if x.strip()])


def every_n_months(first, months, until):
    """``first``, then every ``months`` months up to and including ``until`` (day clamped to the month length)."""
    if months < 1:
        raise SweepError("--sweep-every must be a positive number of months")
    end = _day(until)
    if _day(first) > end:
        raise SweepError(f"--until {until} is before the first sweep date {first}")
    y, m, d = (int(x) for x in first.split("."))
    out, k = [], 0
    while True:
        yy, mm = divmod(y * 12 + m - 1 + k * months, 12)
        date = f"{yy}.{mm + 1}.{min(d, MONTH_DAYS[mm])}"
        if _day(date) > end:
            break
        out.append(date)
        if len(out) > MAX_DATES:
            raise SweepError(f"more than {MAX_DATES} sweep dates; use a longer step or an earlier --until")
        k += 1
    return _checked(out)


def parse_thresholds(raw, has_template):
    """``METRIC=VALUE`` strings -> [(metric, value)]; unknown metrics and bad values fail closed."""
    out = []
    for item in raw or []:
        metric, sep, value = str(item).partition("=")
        try:
            number = float(value)
        except ValueError:
            number = math.nan
        if not sep or not math.isfinite(number):
            raise SweepError(f"--threshold {item!r}: expected METRIC=NUMBER")
        if not (metric in METRICS[:-1] or (metric.startswith("units:") and len(metric) > len("units:"))):
            raise SweepError(f"unknown threshold metric {metric!r}; allowed {list(METRICS)}")
        if metric == "divisions_fielded" and not has_template:
            raise SweepError("threshold divisions_fielded needs --field TEMPLATE")
        out.append((metric, int(number) if number == int(number) else number))
    return out


def objective_score(report):
    """The force_for_date objective applied to the report's military lines (also with a user allocation)."""
    p = report["parameters"]["value"]
    weights = (p.get("user_objective") or {}).get("equipment_weights") or {}
    total = 0.0
    for ln in report["production"]["lines"]:
        if ln["kind"] != "military":
            continue
        if p["objective"] == "ic":
            total += ln["ic_produced"]["value"]
        elif ln["units"]["value"] is None:
            return tagged(None, "UNRESOLVED", f"units of {ln['equipment']} are UNRESOLVED")
        else:
            total += weights.get(ln["equipment"], 1.0) * ln["units"]["value"]
    return tagged(round(total, 6), "APPROXIMATED", f"{p['objective']} over the military lines; a user planning "
                                                   "score, not a combat prediction")


def row(date, report, fielded=None):
    s = report["summary"]
    out = {"war_date": date,
           "factories": s["factories_on_war_date"],
           "technologies": s["technologies_on_war_date"],
           "designs": {k: s[k] for k in ("division_templates", "tank_designs", "air_designs", "ship_designs")},
           "production_split": tagged(s["production_lines"], "APPROXIMATED", "production_plan lines"),
           "candidates": report["production"]["candidates"],
           "objective_score": objective_score(report)}
    if fielded is not None:
        out["divisions_fielded"] = fielded
    out["report"] = report
    return out


def metric_value(r, metric):
    """Value of ``metric`` in a sweep row; None means UNRESOLVED at that date (never zero)."""
    if metric.startswith("units:"):
        eid = metric[len("units:"):]
        # several lines can make one equipment (a carried save line and a new one, X056)
        units = [ln["units"] for ln in r["production_split"]["value"] if ln["equipment"] == eid]
        return None if not units or None in units else sum(units)
    if metric == "technologies":
        return r["technologies"]["value"]
    if metric in ("objective_score", "divisions_fielded"):
        return r[metric]["value"]
    return r["factories"]["value"].get(metric)


def evaluate_thresholds(rows, thresholds):
    out = []
    for metric, value in thresholds:
        values = [(r["war_date"], metric_value(r, metric)) for r in rows]
        met = next((d for d, v in values if v is not None and v >= value), None)
        unknown = [d for d, v in values if v is None and (met is None or _day(d) < _day(met))]
        if met is None:
            earliest = tagged(None, "UNRESOLVED", "not met at any swept date with a resolved value")
        else:
            earliest = tagged(met, "APPROXIMATED", "earliest swept date meeting the user threshold; days between "
                                                   "swept dates are not evaluated")
        entry = {"metric": metric, "at_least": value, "kind": "user planning score", "earliest_date": earliest,
                 "values": [{"war_date": d, "value": v} for d, v in values]}
        if unknown:
            entry["unresolved_dates"] = unknown  # an unknown value is not a miss
        out.append(entry)
    return out


def build_sweep(zf, tag, dates, kwargs, template=None, thresholds=()):
    """``kwargs``: the keyword arguments of ``force_for_date.build_report`` shared by every date."""
    from tools.approx import force_for_date as ffd
    from tools.approx import production_plan as pp
    start = (kwargs.get("save_start") or {}).get("date", ffd.START)
    for d in dates:  # every date is checked before the first (expensive) run
        if _day(d) <= _day(start):
            raise SweepError(f"sweep date {d} must be after the start {start}")
    rows = []
    for d in dates:
        report = ffd.build_report(zf, tag, d, **kwargs)
        fielded = None
        if template is not None:
            try:
                fielded = pp.field_force(zf, tag, report["production"], template)["divisions_fielded"]
            except pp.ProductionPlanError as exc:
                raise SweepError(str(exc)) from exc
        rows.append(row(d, report, fielded))
    caveats = [tagged("each date is an independent run: without --allocation the production candidates and split "
                      "are searched again per date, so unit counts and scores need not rise with a later date",
                      "APPROXIMATED")]
    if template is not None:
        caveats.append(tagged("divisions_fielded counts planned military production and start manpower only "
                              "(no existing divisions; stockpiles only from a --save start; tank lines not matched)", "APPROXIMATED"))
    return {"schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
            "tag": rows[0]["report"]["tag"], "dates": dates, "rows": rows,
            "thresholds": evaluate_thresholds(rows, list(thresholds)), "caveats": caveats}


def _table(rep):
    head = ["war date", "civ", "mil", "technologies", "production split (share: units)", "score"]
    fielded = any("divisions_fielded" in r for r in rep["rows"])
    if fielded:
        head.append("divisions fielded")
    body = []
    for r in rep["rows"]:
        f = r["factories"]["value"]
        split = "; ".join(f"{ln['equipment']} {ln['share']:g}: {ln['units']}" for ln in r["production_split"]["value"])
        cells = [r["war_date"], f.get("civilian_factories"), f.get("military_factories"), r["technologies"]["value"],
                 split, r["objective_score"]["value"]]
        if fielded:
            cells.append(r["divisions_fielded"]["value"])
        body.append(["UNRESOLVED" if c is None else str(c) for c in cells])
    return head, body


def _extra_lines(rep):
    out = []
    for r in rep["rows"]:
        d = r["designs"]
        # air/ship rows are {design_id, ...}; division rows are compositions and tank rows chassis ids
        names = [f"{kind.split('_')[0]} {group}: "
                 f"{[x['design_id'] for x in v] if kind in ('air_designs', 'ship_designs') else v}"
                 for kind in ("division_templates", "tank_designs", "air_designs", "ship_designs")
                 for group, v in d[kind].items()]
        out.append(("Recommended designs", f"{r['war_date']}: " + "; ".join(names)))
    for t in rep["thresholds"]:
        e = t["earliest_date"]
        line = f"{t['metric']} >= {t['at_least']} (user planning score): earliest {e['value']} [{e['status']}]"
        if t.get("unresolved_dates"):
            line += f"; unresolved at {t['unresolved_dates']}"
        out.append(("Thresholds", line))
    out += [("Caveats", f"{c['value']} [{c['status']}]") for c in rep["caveats"]]
    return out


def render(rep, fmt="markdown"):
    head, body = _table(rep)
    md = fmt == "markdown"
    title = f"War-date sweep: {rep['tag']}"
    note = f"{rep['classification']}, not exactness evidence (schema {rep['schema']}); values are APPROXIMATED."
    if md:
        out = [f"# {title}", "", note, "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        out += ["| " + " | ".join(c.replace("|", "/") for c in cells) + " |" for cells in body]
    else:
        out = [title, note] + ["  " + "; ".join(f"{h}: {c}" for h, c in zip(head, cells)) for cells in body]
    last = None
    for section, line in _extra_lines(rep):
        if section != last:
            out += ["", f"## {section}", ""] if md else [f"{section}:"]
            last = section
        out.append(f"- {line}" if md else f"  {line}")
    return "\n".join(out)
