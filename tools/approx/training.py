"""Division training time: divisions ready by the war date (X086, PLANNING_APPROXIMATION).

Extends the X035 field-a-force count (``production_plan.field_force``) with training. Read from the pinned game
files, read-only (SOURCE_DERIVED, cited file:line):

* ``training_time`` of every sub-unit (battalion and support company) of the template, in ``common/units/*.txt``;
* the training defines of ``common/defines/00_defines.lua`` that bear on division training
  (``BASE_DEPLOYMENT_TRAINING``, ``MIN_DIVISION_DEPLOYMENT_TRAINING``, ``TRAINING_MAX_LEVEL``). They are cited and
  reported, but none is applied: the source does not say how they convert ``training_time`` into days (UNRESOLVED).

Named rule (APPROXIMATED, ``READINESS_RULE``): training starts only once the division's equipment and manpower are
allocated; the division's training time is the longest ``training_time`` of its sub-units (the game's combining rule
is not stated in the files read); training runs at full speed from the start. Divisions ready by the war date are
therefore the divisions fielded (equipment and manpower) ``training_time`` days earlier; the latest date training
may start is the war date minus the training time. Day zero (M016): when that date is the start date itself, the
divisions equipped from the start (or save) stockpile alone, and manned, are ready; no production exists yet.
Partial-equipment training, training experience effects and
manpower reserved for training are UNRESOLVED. A war date before the start date plus the training time gives no
ready new divisions.

Never writes to or feeds back into certified v0.89, frozen designers/simulators, exact owners, evidence or audits;
never exactness evidence. Land-derived values stay EXPERIMENTAL (Land Designer goldens unrecoverable,
HAR-2026-11-30-X014-LAND-GOLDENS, CLOSED_UNRECOVERABLE). Country-general; no gameplay captures.

CLI:  python -m tools.approx.production_plan --tag ROM --war-date 1939.9.1 --allocation JSON --field infantry_7_2
          --training          (also ``force_for_date --training [--field TEMPLATE]``)
"""
from __future__ import annotations

import re

from tools.approx.clausewitz import entries, first_scalar, parse_text, read_member
from tools.approx.manpower_check import UNITS_DIR, _count_template
from tools.approx.tech_index import CLASSIFICATION, tagged
from tools.approx.tech_schedule import ScheduleError, date_to_day, day_to_date

SCHEMA = "training/1"
START = "1936.1.1"
DEFINES = "common/defines/00_defines.lua"
DEFINE_KEYS = ("BASE_DEPLOYMENT_TRAINING", "MIN_DIVISION_DEPLOYMENT_TRAINING", "TRAINING_MAX_LEVEL")
READINESS_RULE = ("training starts only once the division's equipment and manpower are allocated and runs at full "
                  "speed; the division's training time is the longest training_time of its sub-units; divisions "
                  "ready by the war date are the divisions fielded (equipment and manpower) training_time days "
                  "earlier")
UNRESOLVED_NOTES = [
    ("partial-equipment training", "training that begins with part of the equipment is not modelled"),
    ("training experience effects", "experience gained in training and the training defines' effect on the days "
                                    "are not modelled"),
    ("manpower held in training", "manpower of divisions in training is counted as available as for fielded "
                                  "divisions"),
    ("existing divisions and their training", "start order-of-battle divisions are not counted as ready or in "
                                              "training"),
]


class TrainingError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def read_training_times(zf):
    """sub-unit id -> {training_time, file_line} from common/units/*.txt (same files and order as manpower_check)."""
    out = {}
    for name in sorted(n for n in zf.namelist()
                       if n.startswith(UNITS_DIR) and n.endswith(".txt") and "/" not in n[len(UNITS_DIR):]):
        block, _ = parse_text(read_member(zf, name))
        for top in entries(block, "sub_units"):
            if not isinstance(top["value"], list):
                continue
            for su in top["value"]:
                if su["key"] is None or not isinstance(su["value"], list) or su["key"] in out:
                    continue
                tt = first_scalar(su["value"], "training_time")
                out[su["key"]] = {"training_time": float(tt) if tt is not None else None,
                                  "file_line": f"{name}:{su['line']}"}
    return out


def read_defines(zf):
    """key -> {value, file_line} tagged; a key that is missing or defined more than once is UNRESOLVED."""
    lines = read_member(zf, DEFINES).splitlines()
    out = {}
    for key in DEFINE_KEYS:
        hits = []
        pat = re.compile(rf"^\s*{key}\s*=\s*(-?[\d.]+)")
        for i, ln in enumerate(lines, 1):
            m = pat.match(ln)
            if m:
                hits.append((float(m.group(1)), i))
        if len(hits) == 1:
            out[key] = tagged(hits[0][0], "SOURCE_DERIVED", f"{DEFINES}:{hits[0][1]}")
        else:
            out[key] = tagged(None, "UNRESOLVED", f"{DEFINES} has {len(hits)} '{key}' definitions")
    return out


def template_training(zf, template_data, times=None):
    """Training time of every sub-unit of a count template and of the division (longest sub-unit)."""
    name, line, support = _count_template(template_data)
    counts = dict(line)
    for s in support:
        counts[s] = counts.get(s, 0) + 1
    times = times if times is not None else read_training_times(zf)
    rows = []
    for sub, n in counts.items():
        u = times.get(sub)
        if u is None:
            raise TrainingError(f"sub-unit {sub!r} is UNRESOLVED: no common/units sub_units entry")
        if u["training_time"] is None:
            raise TrainingError(f"sub-unit {sub!r} has no training_time in {u['file_line']} (UNRESOLVED)")
        rows.append({"sub_unit": sub, "count": n, "training_time": u["training_time"], "file_line": u["file_line"]})
    longest = max(r["training_time"] for r in rows)
    return {"name": name,
            "sub_units": tagged(rows, "SOURCE_DERIVED", "common/units training_time of each sub-unit"),
            "division_training_days": tagged(longest, "APPROXIMATED",
                                             "longest training_time of the template's sub-units")}


def _day(date):
    try:
        return date_to_day(date)
    except ScheduleError as exc:
        raise TrainingError(str(exc)) from exc


def fielded_at_start(field):
    """Divisions of a ``field_force`` section that are equipped and manned on day zero: stockpile units only (no
    production exists yet), never above the manpower limit."""
    limits = [int(r.get("stockpile_units", 0) / r["need_per_division"] + 1e-9)
              for r in field["equipment_limit"]["value"] if r["need_per_division"] > 0]
    manned = field["divisions_manned"]["value"]
    if not limits or manned is None:
        return tagged(None, "UNRESOLVED", "equipment or manpower limit on the start date is UNRESOLVED")
    return tagged(min(min(limits), manned), "APPROXIMATED",
                  "day zero: equipped from the stockpile alone (no production yet) and manned")


def build(zf, template_data, war_date, start, field_now, field_at, times=None, defines=None):
    """X086 section. ``field_now`` is the ``field_force`` section at ``war_date``; ``field_at(date)`` returns the
    ``field_force`` section for the same plan evaluated at ``date`` (called once, at the training-start deadline)."""
    tr = template_training(zf, template_data, times)
    days = int(round(tr["division_training_days"]["value"]))
    war_day, start_day = _day(war_date), _day(start)
    deadline_day = war_day - days
    earliest_ready = day_to_date(start_day + days)
    equipped = field_now["divisions_equipped"]
    fielded = field_now["divisions_fielded"]
    unresolved = [tagged(f"{what}", "UNRESOLVED", note) for what, note in UNRESOLVED_NOTES]
    if deadline_day < start_day:
        ready_val, ready_note = 0, (f"war date {war_date} is before the start {start} plus the training time "
                                    f"({days} days); no new division can finish training")
        deadline = day_to_date(deadline_day)
        at_deadline = None
    else:
        deadline = day_to_date(deadline_day)
        at_deadline = (fielded_at_start(field_now) if deadline_day == start_day
                       else field_at(deadline)["divisions_fielded"])
        if at_deadline["value"] is None or fielded["value"] is None:
            ready_val, ready_note = None, "divisions fielded is UNRESOLVED at the deadline or at the war date"
        else:
            ready_val = min(at_deadline["value"], fielded["value"])
            ready_note = f"divisions fielded at the training-start deadline {deadline} (never above those fielded " \
                         f"at the war date)"
    if ready_val is None:
        ready = tagged(None, "UNRESOLVED", ready_note)
        in_training = tagged(None, "UNRESOLVED", ready_note)
    else:
        ready = tagged(ready_val, "APPROXIMATED", ready_note)
        in_training = tagged(fielded["value"] - ready_val, "APPROXIMATED",
                             "fielded at the war date minus ready: equipped and manned, but training cannot "
                             "finish by the war date")
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "trust_status": "EXPERIMENTAL (Land goldens unrecoverable, HAR-2026-11-30-X014-LAND-GOLDENS, "
                        "CLOSED_UNRECOVERABLE)",
        "template": tr["name"],
        "sub_unit_training_time": tr["sub_units"],
        "training_days": tr["division_training_days"],
        "defines": defines if defines is not None else read_defines(zf),
        "rule": tagged(READINESS_RULE, "APPROXIMATED", "named simplification"),
        "war_date": war_date, "start": start,
        "training_start_deadline": tagged(deadline, "APPROXIMATED",
                                          "war date minus training days: the latest date a division's training "
                                          "may start to be ready on the war date"),
        "earliest_ready_date": tagged(earliest_ready, "APPROXIMATED",
                                      "start plus training days: no new division is ready before it"),
        "divisions_equipped": equipped,
        "divisions_fielded": fielded,
        "divisions_ready": ready,
        "divisions_in_training_or_waiting": in_training,
        "divisions_fielded_at_deadline": at_deadline,
        "unresolved": unresolved,
    }


def render_lines(sec):
    L = [f"  training (X086) {sec['template']}: {sec['training_days']['value']:g} days "
         f"[{sec['training_days']['status']}; {sec['training_days']['note']}]"]
    for r in sec["sub_unit_training_time"]["value"]:
        L.append(f"    {r['sub_unit']} x{r['count']}: training_time {r['training_time']:g} "
                 f"[SOURCE_DERIVED {r['file_line']}]")
    for k, v in sec["defines"].items():
        L.append(f"    define {k} = {v['value']} [{v['status']}; {v['note']}] (cited, not applied)")
    L.append(f"    latest training start {sec['training_start_deadline']['value']} "
             f"[APPROXIMATED]; earliest ready date {sec['earliest_ready_date']['value']} [APPROXIMATED]")
    L.append(f"    divisions equipped {sec['divisions_equipped']['value']}, fielded "
             f"{sec['divisions_fielded']['value']}, ready {sec['divisions_ready']['value']} "
             f"[{sec['divisions_ready']['status']}], equipped but not trained "
             f"{sec['divisions_in_training_or_waiting']['value']}")
    L.append(f"    rule [APPROXIMATED]: {READINESS_RULE}")
    for u in sec["unresolved"]:
        L.append(f"    [UNRESOLVED] {u['value']}: {u['note']}")
    return L
