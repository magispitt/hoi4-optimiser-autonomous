"""Doctrine / MIO modifier overlay on design rankings (PLANNING_APPROXIMATION, X063).

``--modifiers FILE`` on tank_designs, air_designs, ship_designs and division_designs. FILE is the JSON of
``python -m tools.approx.stat_modifiers`` (its ``modifiers`` list). The designer's outputs stay as they are
(SOURCE_DERIVED); this adds a separate ``modifier_overlay`` section (APPROXIMATED). An empty list adds nothing.

Guardrail (R015): FILE's recorded ``tag`` and ``date`` must fit the run's ``--tag`` and ``--date``. A different tag,
a later file date, or a missing/invalid tag or date fails closed. An earlier file date is allowed and noted.
``--modifiers-what-if`` allows a different tag or later date and labels the section WHAT_IF.

Named assumptions:
  * additive stacking: overlaid = designer value x (1 + sum of the matching modifier values);
  * tank / air / ship: only equipment-scoped stat bonuses whose stat the designer reports are applied;
  * division templates: only soft_attack, hard_attack, defense, breakthrough, air_attack and ap_attack are
    applied, each modifier weighted by the share of the template's sub-units it matches;
  * everything else (country, organization, production, terrain, flat-or-factor sub-unit stats) is listed
    unapplied.
A single-stat objective is re-evaluated on every Pareto candidate and re-ranked. The combat objective is NOT
re-fought with overlaid stats: its overlaid order is UNRESOLVED and only the listed designs' stats are shown.
Never modifies the frozen designers; never exactness evidence.
"""
from __future__ import annotations

import json

from tools.approx import stat_modifiers as sm
from tools.approx.tech_index import tagged
from tools.approx.tech_schedule import ScheduleError, date_to_day

DIVISION_FACTOR_STATS = ("soft_attack", "hard_attack", "defense", "breakthrough", "air_attack", "ap_attack")
EQUIPMENT_KINDS = ("equipment", "equipment_stat")
ALL_ROWS = 10 ** 9
FIELDS = ("source", "id", "stat", "value", "scope_kind", "scope")


class ModifierOverlayError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def add_argument(ap):
    ap.add_argument("--modifiers", default=None, metavar="FILE",
                    help="stat_modifiers JSON; adds an APPROXIMATED overlay and re-ranking (X063)")
    ap.add_argument("--modifiers-what-if", action="store_true",
                    help="apply a --modifiers file of another tag or a later date; output is labelled WHAT_IF")


class Modifiers(list):
    """The file's modifier list plus its recorded tag/date and the notes ``check`` adds to the section."""

    def __init__(self, items, tag, date):
        super().__init__(items)
        self.tag, self.date, self.context = tag, date, {}


def _day(value, what):
    if isinstance(value, str) and sm.DATE.match(value):
        try:
            return date_to_day(value)
        except ScheduleError:
            pass
    raise ModifierOverlayError(f"--modifiers: {what} must be a Y.M.D date, got {value!r}")


def check(mods, run_tag, run_date, what_if=False):
    """Compare the file's tag/date with the run's; fail closed on a mismatch unless ``what_if``."""
    tag = run_tag.strip().upper()
    file_day, run_day = _day(mods.date, "file date"), _day(run_date, "--date")
    mismatch = []
    if mods.tag != tag:
        mismatch.append(f"file tag {mods.tag} differs from run tag {tag}")
    if file_day > run_day:
        mismatch.append(f"file date {mods.date} is after run date {run_date}")
    if mismatch and not what_if:
        raise ModifierOverlayError(f"--modifiers: {'; '.join(mismatch)} (--modifiers-what-if to apply anyway)")
    context = {}
    if mismatch:
        context["label"] = "WHAT_IF"
        context["mismatch"] = mismatch
    if mismatch or file_day < run_day:
        context["file"] = {"tag": mods.tag, "date": mods.date}
        context["run"] = {"tag": tag, "date": run_date}
    if file_day < run_day:
        context["date_note"] = f"file date {mods.date} is earlier than run date {run_date}"
    mods.context = context
    return mods


def load_for_run(path, run_tag, run_date, what_if=False):
    """``--modifiers`` for one designer run: [] without a file, else the checked ``Modifiers``."""
    if not path:
        if what_if:
            raise ModifierOverlayError("--modifiers-what-if needs --modifiers FILE")
        return []
    return check(load(path), run_tag, run_date, what_if)


def wanted(mods):
    """Whether a section is printed: any modifier, or a WHAT_IF label / date note that must be shown."""
    return bool(mods) or bool(getattr(mods, "context", None))


def load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise ModifierOverlayError(f"--modifiers: {exc}") from exc
    mods = data.get("modifiers") if isinstance(data, dict) else None
    if not isinstance(mods, list) or not all(
            isinstance(m, dict) and all(k in m for k in FIELDS) and isinstance(m["scope"], list) for m in mods):
        raise ModifierOverlayError(f"--modifiers: expected a 'modifiers' list with {list(FIELDS)}")
    tag, date = data.get("tag"), data.get("date")
    if not isinstance(tag, str) or not tag.strip():
        raise ModifierOverlayError(f"--modifiers: file records no country 'tag', got {tag!r}")
    _day(date, "file 'date'")
    return Modifiers(mods, tag.strip().upper(), date)


class Scopes:
    """Which modifiers match a design or a sub-unit, from the pinned files."""

    def __init__(self, zf):
        errors = []
        self.units = sm.unit_index(zf, errors)
        self.equip, self.modules, self.groups = sm.equipment_index(zf, errors)

    def design(self, design, kind):
        _kind, unit_tokens, equipment, _missing = sm.design_scope(design, kind, self.units, self.equip,
                                                                  self.modules, self.groups)
        return unit_tokens, equipment

    def unit(self, uid):
        one = {"regiments": [{"battalions": [{"unit": {"battalion": uid}}]}]}
        return self.design(one, "division")


def _numeric(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def equipment_factors(mods, unit_tokens, equipment):
    """{stat: summed bonus}, [indices used] for one equipment design."""
    total, used = {}, []
    for i, m in enumerate(mods):
        if (m["scope_kind"] in EQUIPMENT_KINDS and _numeric(m["value"]) and not m.get("condition")
                and sm.matches(m, unit_tokens, equipment)):
            total[m["stat"]] = total.get(m["stat"], 0.0) + m["value"]
            used.append(i)
    return total, used


def division_factors(mods, composition, scopes):
    """{stat: summed share-weighted bonus}, [indices used] for one template."""
    count = sum(composition.values())
    total, used = {}, []
    tokens = {u: scopes.unit(u) for u in composition}
    for i, m in enumerate(mods):
        if (m["stat"] not in DIVISION_FACTOR_STATS or not _numeric(m["value"]) or m.get("condition")
                or m["scope_kind"] not in ("sub_unit",) + EQUIPMENT_KINDS):
            continue
        hit = sum(n for u, n in composition.items() if sm.matches(m, *tokens[u]))
        if hit:
            total[m["stat"]] = total.get(m["stat"], 0.0) + m["value"] * hit / count
            used.append(i)
    return total, used


def scale(stats, factors):
    """New dict with only the factored numeric stats changed; the input is not modified."""
    return {k: v * (1.0 + factors[k]) if k in factors and _numeric(v) else v for k, v in stats.items()}


def _objective(row):
    o = row["objective"]
    return o["value"] if isinstance(o, dict) else o


def section(mods, rows, id_key, factors_of, overlaid_of, top, rerank):
    """The overlay section. ``rows`` are the designer's rows in designer order (all Pareto candidates when
    ``rerank``). ``factors_of(row) -> (factors, used)``; ``overlaid_of(row, factors) -> (stats, objective, ic)``."""
    out, applied = [], set()
    for rank, row in enumerate(rows, 1):
        factors, used = factors_of(row)
        stats, objective, ic = overlaid_of(row, factors)
        applied.update(used)
        out.append({"id": row[id_key], "designer_rank": rank, "designer_objective": _objective(row),
                    "overlaid_objective": objective if rerank else None,
                    "factors": {k: v for k, v in factors.items() if k in stats},
                    "designer_stats": row["stats"], "overlaid_stats": stats, "_ic": ic})
    unreported = sorted({k for r in out for k in r["factors"]})
    unapplied = [m for i, m in enumerate(mods) if i not in applied or m["stat"] not in unreported]
    if rerank:
        before = [r["id"] for r in out[:top]]
        out.sort(key=lambda r: (r["overlaid_objective"] is None, -(r["overlaid_objective"] or 0.0),
                                r["_ic"] if r["_ic"] is not None else float("inf")))  # stable: designer order
        changed = tagged(before != [r["id"] for r in out[:top]], "APPROXIMATED", "top-N order under the overlay")
    else:
        changed = tagged(None, "UNRESOLVED", "combat objective is not re-fought with overlaid stats; designer order "
                                             "kept (name a stat with --objective to re-rank)")
    for rank, r in enumerate(out, 1):
        r["overlaid_rank"] = rank if rerank else None
        del r["_ic"]
    return {"status": "APPROXIMATED", "note": "additive stacking: designer value x (1 + sum); see "
                                               "tools/approx/modifier_overlay.py for the named assumptions",
            "reranked": rerank, "top_n_order_changed": changed, "rows": out[:top],
            "modifiers_given": len(mods), "unapplied": unapplied, **getattr(mods, "context", {})}


def text_lines(sec):
    c = sec["top_n_order_changed"]
    label = f" {sec['label']}" if "label" in sec else ""
    out = [f"  modifier overlay{label} [APPROXIMATED]: {sec['note']}"]
    if "file" in sec:
        f, r = sec["file"], sec["run"]
        out.append(f"   {label} modifier file {f['tag']} {f['date']}; run {r['tag']} {r['date']}")
    out += [f"   {label} mismatch: {m}" for m in sec.get("mismatch", [])]
    if "date_note" in sec:
        out.append(f"    note: {sec['date_note']}")
    out.append(f"  top-N order changed: {c['value'] if c['value'] is not None else 'UNRESOLVED'}")
    for i, r in enumerate(sec["rows"], 1):
        changed = ", ".join(f"{k} {r['designer_stats'][k]:.3f}->{r['overlaid_stats'][k]:.3f}" for k in r["factors"])
        out.append(f"    {i}. (designer rank {r['designer_rank']}) {r['id']} objective "
                   f"{r['designer_objective']}->{r['overlaid_objective']} {changed or 'no stat changed'}")
    out += [f"    unapplied: {m['id']} {m['stat']} {m['value']}" for m in sec["unapplied"]]
    return out
