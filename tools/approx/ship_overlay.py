"""Submarine reliability and IC-composition overlay on Ship Designer outputs (PLANNING_APPROXIMATION; X076, ship fix 2/3).

A post-designer overlay for the two X040 contradictions: the frozen Ship Designer is never changed and its outputs
are reported unchanged beside the overlaid values. Never exactness evidence.

  * **reliability:** the hull's value is read directly from ``common/units/equipment/ship_hull_*.txt`` (own, else
    ``parent`` chain, else archetype) and traced to file and line. When no module of the design adds, multiplies or
    averages reliability and the designer value differs, the overlay uses the file value. When a module does touch
    reliability, the comparison needs an undocumented stacking rule: the overlaid value is UNRESOLVED and the
    designer value is kept.
  * **IC composition:** both candidates are computed from the game files: the designer's (hull + modules) x
    (1 + engine factor) and the compendium-reproducing hull x (1 + engine factor) + modules. The designer IC is
    used unless ``--ic-composition compendium`` is given. A design whose designer IC the first candidate does not
    reproduce has no traceable composition: UNRESOLVED, designer IC kept. Which composition HOI4 uses stays
    UNRESOLVED: no cited source settles it.
"""
from __future__ import annotations

import copy
import re

from tools.approx import ship_stat_check as ssc
from tools.approx.clausewitz import parse_text, read_member
from tools.approx.tech_index import tagged

IC_COMPOSITIONS = ("designer", "compendium")
DEFAULT_IC_COMPOSITION = "designer"
EMPTY = "empty"
SIMPLIFICATIONS = [
    "Reliability: the hull file value replaces the designer value only when no module of the design touches "
    "reliability; hull inheritance order (own > parent chain > archetype) is not documented.",
    "IC: which composition HOI4 uses is UNRESOLVED; the compendium composition (hull x (1 + engine factor) + modules) "
    "is applied only on request.",
    "Only the designer's Pareto set is re-ranked: it was pruned on designer values, so a design the designer pruned "
    "is not reconsidered.",
]


def reliability_lines(zf):
    """{hull id: (file, [line numbers of its own ``reliability =``])} by brace depth inside ``equipments``."""
    out = {}
    for name in sorted(n for n in zf.namelist() if re.fullmatch(ssc.HULL_FILE_RE, n)):
        depth, current = 0, None
        for number, line in enumerate(read_member(zf, name).splitlines(), 1):
            code = line.split("#", 1)[0]
            if depth == 1:
                m = re.match(r"\s*(\w+)\s*=\s*\{", code)
                if m:
                    current = m.group(1)
            if depth == 2 and current and re.match(r"\s*reliability\s*=", code):
                out.setdefault(current, (name, []))[1].append(number)
            depth += code.count("{") - code.count("}")
    return out


def default_modules(zf):
    """{hull id: {slot: module}} for hulls that carry a ``default_modules`` block."""
    out = {}
    for name in sorted(n for n in zf.namelist() if re.fullmatch(ssc.HULL_FILE_RE, n)):
        root, _ = parse_text(read_member(zf, name))
        for top in root:
            if top["key"] != "equipments" or not isinstance(top["value"], list):
                continue
            for e in top["value"]:
                block = ssc._sub(e["value"], "default_modules") if isinstance(e["value"], list) else None
                if block is not None:
                    out[e["key"]] = {f["key"]: f["value"] for f in block if isinstance(f["value"], str)}
    return out


class Source:
    """Game-file hulls, modules and reliability line numbers, read once."""

    def __init__(self, zf):
        self.hulls, self.modules = ssc.read_hulls(zf), ssc.read_modules(zf)
        self.lines = reliability_lines(zf)
        self.defaults = default_modules(zf)

    def effective_modules(self, hull_id, chosen):
        """Module ids of a design: the nearest ``default_modules`` of the hull chain, overridden by the design's own
        slots (an explicit ``empty`` removes the default). APPROXIMATED reading, guarded by the IC reproduction."""
        _, chain = ssc.hull_base(hull_id, self.hulls)
        slots = dict(next((self.defaults[h] for h in chain if h in self.defaults), {}))
        slots.update(chosen)
        return [m for m in slots.values() if m != EMPTY]

    def hull_reliability(self, hull_id):
        """(value, citation) from the first hull of the inheritance chain that sets reliability, else (None, why)."""
        _, chain = ssc.hull_base(hull_id, self.hulls)
        for h in chain:
            if self.hulls[h].get("reliability") is not None:
                if h not in self.lines:
                    return None, f"reliability of {h} could not be traced to a line"
                name, numbers = self.lines[h]
                return self.hulls[h]["reliability"], f"{name}:{','.join(map(str, numbers))} ({h})"
        return None, f"no reliability found for {hull_id} or its parents"


def _reliability(source, hull_id, mids, designer):
    value, why = source.hull_reliability(hull_id)
    if designer is None or value is None:
        return designer, tagged(None, "UNRESOLVED", why if value is None else "designer reports no reliability")
    touching = [m for m in mids if any("reliability" in source.modules[m][k] for k in ("add", "multiply", "average"))]
    if touching:
        return designer, tagged(None, "UNRESOLVED", f"module(s) {touching} change reliability; stacking is not "
                                f"documented (hull file value {value}, {why}); designer value kept")
    if abs(value - designer) <= ssc.TOL:
        return designer, tagged(designer, "SOURCE_DERIVED", f"designer value equals the game file: {why}")
    return value, tagged(value, "APPROXIMATED", f"game file {why} contradicts the designer value {designer}")


def _ic(source, hull_id, mids, designer):
    base, _ = ssc.hull_base(hull_id, source.hulls)
    c = ssc.ic_candidates(base, source.modules, mids)
    if designer is None or abs(c["whole_design_factor"] - designer) > ssc.TOL * max(1.0, abs(designer)):
        why = ("the game-file whole-design composition does not reproduce the designer IC "
               f"({c['whole_design_factor']} against {designer})")
        return None, tagged(None, "UNRESOLVED", why)
    return c["hull_only_factor"], tagged(c["hull_only_factor"], "APPROXIMATED",
                                         "hull x (1 + engine factor) + modules, from the game files")


def overlay_row(source, row, ic_composition=DEFAULT_IC_COMPOSITION):
    """(overlaid copy of a ship_designs row, side-by-side record); ``row`` is not modified."""
    if ic_composition not in IC_COMPOSITIONS:
        raise ValueError(f"unknown IC composition {ic_composition!r}; known: {IC_COMPOSITIONS}")
    out = copy.deepcopy(row)
    hull_id, stats = row["hull_id"], row["stats"]
    mids = source.effective_modules(hull_id, row["design"]["modules"])
    record = {"design_id": row["design_id"], "hull_id": hull_id}
    missing = [m for m in mids if m not in source.modules]
    if hull_id not in source.hulls or missing:
        why = tagged(None, "UNRESOLVED", f"hull or module(s) {missing} not found in the pinned game files")
        return out, {**record, "reliability": why, "compendium_ic": why}
    rel, rel_tag = _reliability(source, hull_id, mids, stats.get("reliability"))
    designer_ic = stats.get("build_cost_ic")
    comp_ic, comp_tag = _ic(source, hull_id, mids, designer_ic)
    use_comp = ic_composition == "compendium" and comp_ic is not None
    changes = {}
    if rel is not None and rel != stats.get("reliability"):
        changes["reliability"] = rel
    if use_comp:
        changes["build_cost_ic"] = comp_ic
    for target in [out] + ([out["stat_result"]] if "stat_result" in out else []):
        target["stats"].update(changes)
        if "build_cost_ic" in changes and "ic_cost" in target.get("aliases", {}):
            target["aliases"]["ic_cost"] = changes["build_cost_ic"]
    if use_comp:
        out["build_cost_ic"] = comp_ic
    record.update({
        "designer_reliability": tagged(stats.get("reliability"), "SOURCE_DERIVED", "certified Ship Designer v0.5"),
        "reliability": rel_tag,
        "designer_ic": tagged(designer_ic, "SOURCE_DERIVED", "certified Ship Designer v0.5"),
        "compendium_ic": comp_tag,
        "ic_used": "compendium" if use_comp else "designer",
    })
    return out, record


def _order(rows, stat, per_ic):
    from tools.approx.ship_designs import objective_value

    def key(r):
        v = objective_value(r, stat, per_ic)
        ic = r["build_cost_ic"] if r["build_cost_ic"] is not None else float("inf")
        return (v is None, -(v or 0.0), ic, r["design_id"])
    return [r["design_id"] for r in sorted(rows, key=key)]


def section(zf, hull, technologies, dlcs, objective, top, limit, max_hulls, ic_composition=DEFAULT_IC_COMPOSITION,
            enemy_techs=None, combat_candidates=None):
    """Side-by-side values and ranking of the whole Pareto set, designer against overlay."""
    from tools.approx import air_naval_combat as anc
    from tools.approx import ship_designs as sd
    if ic_composition not in IC_COMPOSITIONS:
        raise sd.ShipDesignsError(f"unknown IC composition {ic_composition!r}; known: {IC_COMPOSITIONS}")
    source = Source(zf)
    combat = objective in (None, sd.COMBAT_OBJECTIVE)

    def pool_of(techs):
        return sd.designs_for(hull, techs, dlcs, None, anc.ALL, limit, max_hulls, keep_stat_result=combat)["designs"]

    rows = pool_of(technologies)
    pairs = [overlay_row(source, r, ic_composition) for r in rows]
    over = [p[0] for p in pairs]
    by_id = {p[1]["design_id"]: p[1] for p in pairs}
    before = after = None
    if combat:
        if rows:
            pool, pool_over = rows, over
            if enemy_techs is not None:
                pool = pool_of(enemy_techs)
                pool_over = [overlay_row(source, r, ic_composition)[0] for r in pool]
            cap = anc.DEFAULT_NAVAL_CANDIDATES if combat_candidates is None else combat_candidates

            def order(mine, theirs):
                ranked, _, _ = anc.naval_combat_rank(mine, theirs, sd.HULLS[hull][2], cap)
                return None if not ranked else [r["design_id"] for r in ranked]
            before, after = order(rows, pool), order(over, pool_over)
    else:
        per_ic = objective.endswith("/ic")
        stat = objective[:-3] if per_ic else objective
        before, after = _order(rows, stat, per_ic), _order(over, stat, per_ic)
    if not before or not after:
        ranking = tagged(None, "UNRESOLVED", "no ranking could be computed for this hull and objective")
    else:
        ranking = tagged({"changed": before != after, "designs_ranked": len(before),
                          "designer_top": before[:top], "overlaid_top": after[:top]}, "APPROXIMATED",
                         "overlay applied to both sides in combat ranking")
    shown = list(dict.fromkeys((before or [])[:top] + (after or [])[:top])) or list(by_id)[:top]
    unresolved_counts = {k: sum(r[k]["status"] == "UNRESOLVED" for r in by_id.values())
                         for k in ("reliability", "compendium_ic")}
    return {"ic_composition": ic_composition, "simplifications": tagged(SIMPLIFICATIONS, "APPROXIMATED"),
            "which_composition_hoi4_uses": tagged(None, "UNRESOLVED", "no cited source settles it"),
            "pareto_designs": len(rows), "unresolved_designs": unresolved_counts,
            "designs": [by_id[i] for i in shown], "ranking": ranking}


def text_lines(sec):
    L = [f"  ship overlay [APPROXIMATED]: IC composition used: {sec['ic_composition']} (which one HOI4 uses: "
         f"UNRESOLVED); {sec['pareto_designs']} Pareto designs; UNRESOLVED per field {sec['unresolved_designs']}"]
    for d in sec["designs"]:
        if "designer_ic" not in d:
            L.append(f"    {d['hull_id']} {d['design_id']}: UNRESOLVED ({d['reliability']['note']})")
            continue
        L.append(f"    {d['hull_id']} {d['design_id']}: reliability designer {d['designer_reliability']['value']} "
                 f"overlay {d['reliability']['value']} [{d['reliability']['status']}]; IC designer "
                 f"{d['designer_ic']['value']} compendium {d['compendium_ic']['value']} "
                 f"[{d['compendium_ic']['status']}]; used {d['ic_used']}")
    r = sec["ranking"]
    if r["value"] is None:
        L.append("    ranking: UNRESOLVED")
    else:
        v = r["value"]
        L.append(f"    ranking changed: {v['changed']} over {v['designs_ranked']} designs; designer top "
                 f"{v['designer_top']}; overlaid top {v['overlaid_top']}")
    return L
