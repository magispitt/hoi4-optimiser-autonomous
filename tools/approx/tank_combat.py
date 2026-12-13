"""Combat-evaluated ranking of tank designs inside a reference armoured division (PLANNING_APPROXIMATION, R003).

Library behind ``--objective combat`` of ``tank_designs`` (no command line of its own). Each candidate design is
placed, unchanged, in the same reference armoured template (``TANK_BATTALIONS`` battalions of the sub-unit that
needs the design's archetype plus ``COMPANION_BATTALIONS`` motorized, or infantry when motorized is not legal at
the date), and that division is fought by R001's metric and matchup path (``division_combat``: certified Land
Designer v0.14, Designer Combat Adapter v1.0 and Land Combat Simulator v2.9, all unmodified) against the same
opponent set. Never exactness evidence.
"""
from __future__ import annotations

import json

from tools.approx import division_combat as dc
from tools.approx.tech_index import tagged

TANK_BATTALIONS = 6
COMPANION_BATTALIONS = 4
COMPANIONS = ("motorized", "infantry")  # first one legal and equippable for the technology set is used
SCREEN_STATS = ("soft_attack", "hard_attack", "breakthrough", "defense", "armor_value", "ap_attack")
SCREEN_NOTE = ("at most the screen cap of distinct-stat designs (best of each of soft/hard attack, breakthrough, "
               "defence, armour and piercing per IC and absolute, in turn) fight every cell once in the "
               "deterministic expected-value engine; the best N by the same metric (plus the naive "
               "soft_attack_per_ic top) are then ranked with the stochastic engine")


def tank_battalion(bcat, archetype):
    """The line sub-unit (never a support or HQ one) whose only need is the design's archetype, else None."""
    found = sorted(k for k, v in bcat.battalions.items()
                   if not v.is_support and not k.startswith("hq_") and set(v.need_map) == {archetype})
    return found[0] if found else None


class Reference:
    """Builds the reference armoured division around one designer row."""

    def __init__(self, technologies, dlcs, stat_context, land, combat=None):
        mod, _, full = land
        self.techs = sorted(set(technologies))
        self.dlcs, self.stat_context, self.land = tuple(dlcs), stat_context, land
        self.sim, self.adapter = dc._engine(combat)
        self.bcat = mod.BattalionCatalog.from_compiled(full)
        self.rules = mod.DivisionRulesCatalog.from_compiled(full)
        self.calc = mod.TankStatCalculator.from_compiled(full)
        self.ctx = mod.TankDesignContext.from_dict({"game_version": "1.19.2", "country_tag": None,
                                                    "enabled_dlcs": list(self.dlcs), "technologies": self.techs})
        self.companion = next((c for c in COMPANIONS if self._legal({c: COMPANION_BATTALIONS}, {})), None)

    def _legal(self, line, profiles):
        """(evaluation, simulator stats) when the template is legal and adapter-accepted, else None."""
        from tools.approx import division_eval as de
        mod, _, full = self.land
        tpl = de.build_count_template(mod, (self.bcat, self.rules, full),
                                      {"name": "reference armoured", "line": line}, self.techs, profiles)[0]
        if tpl is None:
            return None
        data = tpl.to_dict()
        if not de.evaluate(data, self.techs, self.dlcs, self.stat_context, self.land)["legality"]["is_legal"]:
            return None
        return dc.accept(data, self.techs, self.dlcs, self.stat_context, self.land, self.sim, self.adapter)

    def division(self, row):
        """-> (template line counts, (evaluation, simulator stats)) or (None, reason)."""
        mod = self.land[0]
        if self.companion is None:
            return None, f"no companion battalion {list(COMPANIONS)} is legal with this technology set"
        result = self.calc.calculate(mod.TankDesign.from_dict(row["design"]), self.ctx)
        profile = mod.EquipmentProfile.from_tank_result(result)
        unit = tank_battalion(self.bcat, profile.archetype_id)
        if unit is None:
            return None, f"no line sub-unit needs archetype {profile.archetype_id}"
        line = {unit: TANK_BATTALIONS, self.companion: COMPANION_BATTALIONS}
        mine = self._legal(line, {profile.archetype_id: profile})
        if mine is None:
            return None, f"reference template with {unit} is not legal or not accepted by the combat adapter"
        return line, mine


def screen_rows(rows, cap=dc.MAX_SCREEN):
    """Distinct-stat designer rows, at most ``cap``: the next best of every screening stat order in turn."""
    unique = {}
    for r in sorted(rows, key=lambda r: r["design_id"]):
        unique.setdefault(json.dumps([r["resolved_role"], r["chassis_id"], r["stats"]], sort_keys=True), r)
    pool = list(unique.values())
    if len(pool) <= cap:
        return pool
    orders = [sorted(pool, key=lambda r: (-(r["stats"].get(s, 0.0) / ((r["build_cost_ic"] or 1.0) if per_ic else 1.0)),
                                          r["design_id"]))
              for s in SCREEN_STATS for per_ic in (True, False)]
    picked, i = {}, 0
    while len(picked) < cap and i < len(pool):
        for order in orders:
            if len(picked) < cap:
                picked.setdefault(order[i]["design_id"], order[i])
        i += 1
    return list(picked.values())


def naive_top(rows):
    keyed = [(-r["stats"]["soft_attack"] / r["build_cost_ic"], r["build_cost_ic"], r["design_id"], r) for r in rows
             if r["build_cost_ic"] and "soft_attack" in r["stats"]]
    return min(keyed, key=lambda x: x[:3])[3] if keyed else None


def rank(rows, technologies, opponents, opponent_info, *, dlcs=(), stat_context="date", land, combat=None,
         max_candidates=dc.DEFAULT_CANDIDATES, terrains=dc.DEFAULT_TERRAINS, runs=dc.DEFAULT_RUNS,
         seed=dc.DEFAULT_SEED, terrain_weights=None, ic_exact=True):
    """Rank tank designer rows by simulated combat -> (ranked rows with ``combat``, combat report section).

    Both sides hold exactly the same equipment IC by default (M013c); ``ic_exact=False`` keeps the previous comparison,
    which rounds your division count down."""
    dc._positive("--combat-candidates", max_candidates)
    dc._positive("--combat-runs", runs)
    terrain_weights = dc.check_weights(terrain_weights)
    if terrain_weights:
        terrains = tuple(terrain_weights)
    if not terrains:
        raise dc.CombatRankError("at least one terrain is needed")
    ref = Reference(technologies, dlcs, stat_context, land, combat)
    naive = naive_top(rows)
    pool = screen_rows(rows)
    if naive is not None and naive["design_id"] not in {r["design_id"] for r in pool}:
        pool.append(naive)
    screened, skipped = [], {}
    for row in pool:
        line, mine = ref.division(row)
        if line is None:
            skipped[mine] = skipped.get(mine, 0) + 1
            continue
        score = dc.summarise(dc.fight_cells(ref.sim, ref.adapter, mine, opponents, terrains, 1, seed,
                                            "expected", ic_exact=ic_exact), terrain_weights)["score"]
        screened.append((score, row, line, mine))
    screened.sort(key=lambda x: (-x[0], x[3][0]["stats"]["value"][dc.IC_STAT], x[1]["design_id"]))
    picked = screened[:max_candidates]
    if naive is not None and max_candidates > 1 and naive["design_id"] not in {x[1]["design_id"] for x in picked}:
        picked = picked[:max_candidates - 1] + [x for x in screened if x[1]["design_id"] == naive["design_id"]]
    out = []
    for _, row, line, mine in picked:
        cells = dc.fight_cells(ref.sim, ref.adapter, mine, opponents, terrains, runs, seed, ic_exact=ic_exact)
        out.append({**row, "division": {"line": line, "equipment_ic": mine[0]["stats"]["value"][dc.IC_STAT]},
                    "combat": {**dc.summarise(cells, terrain_weights), "cells": cells}})
    out.sort(key=lambda r: (-r["combat"]["score"], r["division"]["equipment_ic"], r["design_id"]))
    info = {"metric": dc.METRIC.replace("template_id", "design_id"),
            "reference_template": {"tank_battalions": TANK_BATTALIONS, "companion": ref.companion,
                                   "companion_battalions": COMPANION_BATTALIONS, "support": []},
            "candidate_cap": max_candidates, "candidates_simulated": len(out), "pareto_size": len(rows),
            "screened": len(screened), "screen_cap": dc.MAX_SCREEN, "screen": SCREEN_NOTE, "skipped": skipped,
            "naive_top_soft_attack_per_ic": naive["design_id"] if naive else None, "opponents": opponent_info,
            "terrains": list(terrains), "engine": "stochastic", "runs": runs, "seed": seed,
            **({"terrain_weights": terrain_weights} if terrain_weights else {}),
            "equal_ic": f"enemy: {dc.DEPTH} x divisions filling the terrain base width; you: "
                        + ("exactly the same total equipment IC, as the weighted mix of the two neighbouring whole "
                           "division counts (M013); when one of your divisions costs more than that whole enemy force, "
                           "you field 1 and the enemy force is scaled up to your IC (M013b)" if ic_exact
                           else "same total equipment IC, rounded down (at least 1)"),
            "not_modelled": list(dc.NOT_MODELLED) + ["tank reliability losses, fuel use and designer resource costs",
                                                     "other armoured template compositions or support companies"]}
    return out, tagged(info, "APPROXIMATED", "simulated by the certified Land Combat Simulator on an APPROXIMATED "
                                             "reference template and battle setup; not a campaign result")
