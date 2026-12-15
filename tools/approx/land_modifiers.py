"""Doctrine / MIO stat modifiers on a ``land_lab`` side (L01g, PLANNING_APPROXIMATION).

A side's optional ``stat_modifiers`` block is either a selection ``{"doctrines": [...], "mio": [...]}`` (ids exactly
as ``stat_modifiers`` accepts them) or a path to ``stat_modifiers`` JSON output. The index, the matching and the
named stacking rule are those of ``stat_modifiers`` (X062) and ``modifier_overlay`` (X063, including the R015
tag/date guardrail), imported unmodified: division stat x (1 + sum of each matching value x the share of the
template's sub-units it matches), for ``DIVISION_FACTOR_STATS`` only. Everything else is listed unapplied. The
certified designer's result is copied, never changed in place.
"""
from __future__ import annotations

import copy
from pathlib import Path

from tools.approx import modifier_overlay as mo
from tools.approx import stat_modifiers as sm
from tools.approx.design_techs import design_parts
from tools.approx.tech_index import tagged

NOTE = ("APPROXIMATED additive stacking (modifier_overlay, X063): division stat x (1 + sum of value x share of the "
        "template's sub-units matched, by count); only " + ", ".join(mo.DIVISION_FACTOR_STATS) + " are applied")
LIMITS = ("stat_modifiers: availability, triggers, exclusivity, mastery and XP of the selection are not evaluated; "
          "only direct combat stats are applied (no organisation, strength, width, speed, terrain-specific, "
          "country-wide or production modifiers), and the share is by sub-unit count, not by each sub-unit's stat")
SELECTION_KEYS = ("doctrines", "mio")


def resolve(zf, block, tag, date, base_dir, cache, where, error):
    """(modifier list, source description) for one side's block; ``error`` is the caller's fail-closed class."""
    if isinstance(block, str):
        local = base_dir / block
        path = local if local.is_file() else Path(block)
        try:
            mods = mo.check(mo.load(path), tag, date)
        except mo.ModifierOverlayError as exc:
            raise error(f"{where}: {exc}") from exc
        source = {"file": block, "file_tag": mods.tag, "file_date": mods.date}
        if "date_note" in mods.context:
            source["date_note"] = mods.context["date_note"]
        return list(mods), source
    if not isinstance(block, dict):
        raise error(f"{where} must be an object with {list(SELECTION_KEYS)} or a path to stat_modifiers JSON output")
    unknown = sorted(set(block) - set(SELECTION_KEYS))
    if unknown:
        raise error(f"{where}: unsupported key(s) {unknown}; supported keys: {list(SELECTION_KEYS)}")
    picked = {k: block.get(k, []) for k in SELECTION_KEYS}
    for k, v in picked.items():
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise error(f"{where}.{k} must be a list of ids")
    source = {"selection": picked}
    if not any(picked.values()):
        return [], source
    try:
        rep = cache.get("stat_modifiers", [tag, date, picked],
                        lambda: sm.build_report(zf, tag, date, picked["doctrines"], picked["mio"]))
    except sm.StatModifierError as exc:
        raise error(f"{where}: {exc}") from exc
    return rep["modifiers"], source


def composition(template):
    """{sub_unit: count} of a designer ``DivisionTemplate`` dict (line battalions and support companies)."""
    units = [b.get("unit", {}) for col in template.get("regiments", []) for b in col.get("battalions", [])]
    units += [s.get("unit", {}) for s in template.get("support_companies", [])]
    out = {}
    for u in units:
        design_parts({"support_companies": [{"unit": u}]}, "division")  # fails closed on a unit without an id
        out[u["battalion"]] = out.get(u["battalion"], 0) + 1
    return out


def _numbers(stats):
    return {k: float(stats[k]) for k in mo.DIVISION_FACTOR_STATS if k in stats}


def apply(evaluation, mods, scopes):
    """(evaluation with overlaid designer stats, per-template report). The input is not modified."""
    comp = composition(evaluation["template"])
    factors, used = mo.division_factors(mods, comp, scopes)
    before = evaluation["designer_raw"]["stat_result"]["stats"]
    factors = {k: v for k, v in factors.items() if k in before}
    matched = []
    for i in used:
        m = mods[i]
        if m["stat"] not in factors:
            continue
        hit = {u: n for u, n in comp.items() if sm.matches(m, *scopes.unit(u))}
        matched.append({"id": m["id"], "stat": m["stat"], "value": m["value"], "sub_units": hit,
                        "share": sum(hit.values()) / sum(comp.values()), "file": m.get("file"),
                        "line": m.get("line")})
    applied = {(m["id"], m["stat"], m["file"], m["line"]) for m in matched}
    unapplied = [{k: m.get(k) for k in ("id", "stat", "value", "scope_kind", "scope", "file", "line", "condition")
                  if m.get(k) is not None}
                 for m in mods if (m["id"], m["stat"], m.get("file"), m.get("line")) not in applied]
    out = evaluation
    if factors:
        out = copy.deepcopy(evaluation)
        stats = out["designer_raw"]["stat_result"]["stats"]
        for k, v in factors.items():
            stats[k] = float(stats[k]) * (1.0 + v)
    after = out["designer_raw"]["stat_result"]["stats"]
    return out, {"composition": comp, "factors": factors, "matched": matched, "unapplied": unapplied,
                 "designer_stats": _numbers(before), "overlaid_stats": _numbers(after)}


def side_section(source, groups):
    return tagged({"source": source, "templates": groups}, "APPROXIMATED", NOTE)


def lines(side, section):
    """Text / markdown lines of one side's section."""
    value = section["value"]
    out = []
    for row in value["templates"]:
        changed = ", ".join(f"{k} {row['designer_stats'][k]:.3f}->{row['overlaid_stats'][k]:.3f}"
                            for k in row["factors"]) or "no stat changed"
        out.append(f"{side} {row['template']} stat modifiers [APPROXIMATED]: {changed}; "
                   f"{len(row['unapplied'])} selected entries not applied")
        out += [f"  {m['id']}: {m['stat']} {m['value']} x share {m['share']:.3f} "
                f"({'/'.join(sorted(m['sub_units']))}) {m['file']}:{m['line']}" for m in row["matched"]]
    return out
