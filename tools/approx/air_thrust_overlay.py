"""Excess-thrust agility overlay on Air Designer outputs (PLANNING_APPROXIMATION; X073, air fix 2/3).

A post-designer overlay: the frozen Air Designer is never changed and its outputs are reported unchanged.
The rule is taken only from the two cited sources: the compendium (section 2.8, "Excess thrust above weight
adds agility") and ``THRUST_WEIGHT_AGILITY_FACTOR`` in ``common/defines/00_defines.lua``, whose comment states
"additive agility bonus per point of thrust exceeding weight":

    overlaid agility = designer agility + factor x max(0, thrust - weight)

If either statement is not found, the overlay is UNRESOLVED and is not applied. Where the bonus enters the
game's stat pipeline is not documented, so adding it to the designer's final agility is APPROXIMATED.
Never exactness evidence.
"""
from __future__ import annotations

import copy
import re
import zipfile

from tools.approx.clausewitz import REPO_ROOT, read_member
from tools.approx.tech_index import tagged

DEFINES = "common/defines/00_defines.lua"
DEFINE = "THRUST_WEIGHT_AGILITY_FACTOR"
DEFINE_STATEMENT = "additive agility bonus per point of thrust exceeding weight"
COMPENDIUM_BUNDLE = "baseline/v089/project/HOI4_1.19.2_Complete_Strategy_Compendium_bundle.zip"
COMPENDIUM_MD = "HOI4_1.19.2_Complete_Strategy_Compendium.md"
COMPENDIUM_STATEMENT = "Excess thrust above weight adds agility"
STAT = "air_agility"
SIMPLIFICATIONS = [
    "Bonus = factor x max(0, thrust - weight), added to the designer's final agility; its position relative to "
    "agility multipliers is not documented.",
    "Thrust and weight are the designer's global stats; the same bonus is added to every mission view (mission "
    "payload weight is not subtracted).",
    "Only the designer's Pareto set is re-ranked: it was pruned on designer agility, so a design the designer "
    "pruned is not reconsidered.",
]


def read_rule(zf, compendium_text=None):
    """The cited rule, or an UNRESOLVED record when either source does not state it."""
    if compendium_text is None:
        with zipfile.ZipFile(REPO_ROOT / COMPENDIUM_BUNDLE) as z:
            compendium_text = z.read(COMPENDIUM_MD).decode("utf-8")
    hit = None
    for number, line in enumerate(read_member(zf, DEFINES).splitlines(), 1):
        m = re.match(rf"\s*{DEFINE}\s*=\s*([0-9.]+)\s*,?\s*--(.*)", line)
        if m:
            hit = (float(m.group(1)), number, m.group(2).strip())
    if hit is None or DEFINE_STATEMENT not in hit[2] or COMPENDIUM_STATEMENT not in compendium_text:
        return tagged(None, "UNRESOLVED", "the cited sources do not state the excess-thrust rule; not applied")
    return tagged({"factor": hit[0], "define_citation": f"{DEFINES}:{hit[1]} {DEFINE} ({hit[2]})",
                   "compendium_citation": f"{COMPENDIUM_MD} section 2.8: {COMPENDIUM_STATEMENT!r}"},
                  "SOURCE_DERIVED", "rule as stated by the two sources")


def bonus(factor, thrust, weight):
    return factor * max(0.0, thrust - weight)


def overlay_row(row, factor):
    """(overlaid copy of an air_designs row, side-by-side record); ``row`` is not modified."""
    stats = row["stats"]
    if any(stats.get(k) is None for k in ("thrust", "weight", STAT)):
        return copy.deepcopy(row), {"design_id": row["design_id"], "overlaid_agility":
                                    tagged(None, "UNRESOLVED", "designer reports no thrust, weight or agility")}
    thrust, weight = float(stats["thrust"]), float(stats["weight"])
    add = bonus(factor, thrust, weight)
    out = copy.deepcopy(row)
    out["stats"][STAT] = float(stats[STAT]) + add
    for view in (out.get("mission_stats") or {}).values():
        if view.get(STAT) is not None:
            view[STAT] = float(view[STAT]) + add
    return out, {"design_id": row["design_id"], "thrust_surplus": thrust - weight,
                 "designer_agility": tagged(float(stats[STAT]), "SOURCE_DERIVED", "certified Air Designer v0.8"),
                 "overlaid_agility": tagged(out["stats"][STAT], "APPROXIMATED", SIMPLIFICATIONS[0])}


def _stat_order(rows, view, stat, per_ic):
    from tools.approx.air_designs import objective_value

    def key(r):
        v = objective_value({"mission_stats": {k: {"stats": s} for k, s in r["mission_stats"].items()}},
                            view, stat, per_ic)
        ic = r["build_cost_ic"] if r["build_cost_ic"] is not None else float("inf")
        return (v is None, -(float(v) if v is not None else 0.0), ic, r["design_id"])
    return [r["design_id"] for r in sorted(rows, key=key)]


def _combat_order(rows, pool, naive_stat):
    from tools.approx import air_naval_combat as anc
    ranked, _, _ = anc.air_combat_rank(rows, pool, naive_stat)
    return None if not ranked else [r["design_id"] for r in ranked]


def section(zf, mission, technologies, dlcs, objective, top, limit, enemy_techs=None):
    """Side-by-side agility and ranking of the whole Pareto set, designer against overlay."""
    from tools.approx import air_designs as ad
    from tools.approx import air_matchup as am
    from tools.approx import air_naval_combat as anc
    rule = read_rule(zf)
    out = {"rule": rule, "simplifications": tagged(SIMPLIFICATIONS, "APPROXIMATED"), "applied": False}
    if rule["value"] is None:
        return out
    factor = rule["value"]["factor"]
    rows = ad.designs_for(mission, technologies, dlcs, None, anc.ALL, limit)["designs"]
    pairs = [overlay_row(r, factor) for r in rows]
    over = [p[0] for p in pairs]
    by_id = {p[1]["design_id"]: p[1] for p in pairs}
    before = after = None
    if objective in (None, ad.COMBAT_OBJECTIVE):
        if mission in am.DESIGNER_MISSIONS and rows:
            pool, pool_over = rows, over
            if enemy_techs is not None:
                pool = ad.designs_for(mission, enemy_techs, dlcs, None, anc.ALL, limit)["designs"]
                pool_over = [overlay_row(r, factor)[0] for r in pool]
            stat = ad.MISSIONS[mission][2]
            before, after = _combat_order(rows, pool, stat), _combat_order(over, pool_over, stat)
    else:
        stat, per_ic = ad.parse_objective(objective, mission)
        view = ad.MISSIONS[mission][1]
        before, after = _stat_order(rows, view, stat, per_ic), _stat_order(over, view, stat, per_ic)
    if not before or not after:
        ranking = tagged(None, "UNRESOLVED", "no ranking could be computed for this mission and objective")
    else:
        ranking = tagged({"changed": before != after, "designs_ranked": len(before),
                          "designer_top": before[:top], "overlaid_top": after[:top]}, "APPROXIMATED",
                         "overlay applied to both sides in combat ranking")
    shown = list(dict.fromkeys((before or [])[:top] + (after or [])[:top])) or list(by_id)[:top]
    return {**out, "applied": True, "designs": [by_id[i] for i in shown], "ranking": ranking}


def text_lines(sec):
    if not sec["applied"]:
        return [f"  thrust-agility overlay [UNRESOLVED]: {sec['rule']['note']}"]
    L = [f"  thrust-agility overlay [APPROXIMATED]: factor {sec['rule']['value']['factor']}"]
    for d in sec["designs"]:
        L.append(f"    {d['design_id']}: designer agility {d.get('designer_agility', {}).get('value')} "
                 f"[SOURCE_DERIVED], overlaid {d['overlaid_agility']['value']}")
    r = sec["ranking"]["value"]
    L.append("    ranking: UNRESOLVED" if r is None else
             f"    ranking changes: {r['changed']} ({r['designs_ranked']} designs)")
    return L
