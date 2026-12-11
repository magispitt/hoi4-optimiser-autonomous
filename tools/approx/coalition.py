"""Several enemies at once (PLANNING_APPROXIMATION; X071).

``--enemy A,B,...`` estimates each enemy independently with the existing single-enemy code and combines the results by
the named aggregations below. A list of one is the single-enemy path, unchanged (the callers never come here).

  * fielded force: the sum of the per-enemy forces; a sum with an UNRESOLVED term is UNRESOLVED;
  * land grid (``enemy_force``): your templates against the union of every enemy's candidate templates, each enemy's
    cells weighted by that enemy's start division count (shared equally among its candidates);
  * land search (``production_plan --optimise vs-enemy``): the split is fought against each enemy separately; the
    score is the mean of the per-enemy scores weighted by that enemy's divisions in the battle;
  * air: your fighters meet the summed enemy fighters, scored per enemy design and weighted by its fighter share;
  * naval: your ships meet every enemy's ships in one battle.

Coordination between enemies, fronts and the theatre split are UNRESOLVED. Read-only on the pinned game files; never
exactness evidence; nothing is specific to a country.
"""
from __future__ import annotations

from tools.approx.tech_index import tagged

LAND_GRID = "union_weighted_by_start_divisions_v1"
LAND_SEARCH = "mean_weighted_by_battle_divisions_v1"
FORCE_SUM = "sum_of_fielded_forces_v1"
UNRESOLVED_NOTE = "coordination between enemies, fronts and the theatre split are not modelled"


class CoalitionError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def split_list(raw):
    """The tags of ``--enemy``: ``[]`` for no value, otherwise the comma-separated items (upper case)."""
    if raw is None:
        return []
    return [x.strip().upper() for x in str(raw).split(",")]


def is_list(raw):
    return raw is not None and "," in str(raw)


def parse_list(zf, raw, own_tag):
    """Validated tags of a comma-separated list: known, not repeated, not your own, none empty."""
    from tools.approx.war_triggers import TAG_RE, known_tags
    tags, own, out = known_tags(zf), str(own_tag).strip().upper(), []
    for t in split_list(raw):
        if not TAG_RE.match(t) or t not in tags:
            raise CoalitionError(f"--enemy {t!r} is not a country tag in common/country_tags")
        if t == own:
            raise CoalitionError("--enemy must not contain --tag")
        if t in out:
            raise CoalitionError(f"--enemy lists {t} more than once")
        out.append(t)
    return out


def summed(values, note):
    """Sum of tagged values; UNRESOLVED when any term is."""
    nums = [v["value"] for v in values]
    if any(n is None for n in nums):
        return tagged(None, "UNRESOLVED", f"{note}; at least one enemy's value is UNRESOLVED")
    return tagged(sum(nums), "APPROXIMATED", f"{FORCE_SUM}: {note}")


def unresolved_item():
    return tagged(UNRESOLVED_NOTE, "UNRESOLVED")


# -- enemy_force ------------------------------------------------------------------------------------------------------

def combine_grid(reports, weights, mine_ids):
    """Ranking of your templates over the union of the enemies' cells (``weights``: {enemy: divisions})."""
    total = sum(weights.values())
    if total <= 0:
        raise CoalitionError("the listed enemies have no start divisions; the land weighting is UNRESOLVED")
    rows = []
    for tid in sorted(mine_ids):
        mean, worst, cells = 0.0, None, 0
        for enemy, rep in reports.items():
            scores = [c["score"]["value"] for c in rep["grid"] if c["mine"] == tid]
            if not weights[enemy]:
                continue
            mean += weights[enemy] / total * (sum(scores) / len(scores))
            worst = min(scores) if worst is None else min(worst, min(scores))
            cells += len(scores)
        rows.append({"template_id": tid, "worst_case": worst, "mean": mean, "cells": cells})
    rows.sort(key=lambda r: (-r["worst_case"], -round(r["mean"], 12), r["template_id"]))
    return rows


def enemy_force_report(zf, tag, raw, date, dlcs_declared=None, **kwargs):
    from tools.approx import ai_enemy
    from tools.approx import enemy_force as ef
    from tools.approx import division_matchup as dm
    from tools.approx.division_eval import _land
    enemies = parse_list(zf, raw, tag)
    starts = {e: ai_enemy.start_divisions(zf, e, dlcs_declared) for e in enemies}
    bad = [e for e in enemies if starts[e]["divisions"]["value"] is None]
    if bad:  # fail before the slow land stages
        raise CoalitionError(f"start divisions of {bad} are UNRESOLVED, so the enemies cannot be weighted; declare "
                             "the DLC set with --dlc (names, 'none' or 'all')")
    kwargs["combat"] = kwargs.get("combat") or dm._combat()
    kwargs["land"] = kwargs.get("land") or _land()
    air_naval = bool(kwargs.get("air_naval") or kwargs.get("enemy_allocation") is not None)
    uses_dlcs = air_naval or kwargs.get("enemy_model") in (None, "ai-files", *ef.OOB_MODELS)
    reports = {e: ef.build_report(zf, tag, e, date, dlcs_declared=dlcs_declared if uses_dlcs else None, **kwargs)
               for e in enemies}
    first = reports[enemies[0]]
    weights = {e: starts[e]["divisions"]["value"] for e in enemies}
    ranking = combine_grid(reports, weights, [t["template_id"] for t in first["mine"]["templates"]["value"]])
    fielded = {"divisions": summed([starts[e]["divisions"] for e in enemies],
                                   "start divisions (history/units, X065), not divisions at the war date")}
    if air_naval:
        for pool, noun in (("air", "aircraft"), ("naval", "ships")):
            fielded[noun] = summed([reports[e]["enemy_air_naval"][pool]["estimate"] for e in enemies],
                                   f"X067 {noun} estimates")
    return {
        "schema": "enemy_force_coalition/1", "classification": first["classification"], "exactness_evidence": False,
        "tag": first["tag"], "enemies": enemies, "date": first["date"], "land_status": first["land_status"],
        "per_enemy": {e: {**reports[e], "start_divisions": starts[e]} for e in enemies},
        "combined": {
            "aggregation": tagged({"land_grid": LAND_GRID, "fielded_force": FORCE_SUM}, "APPROXIMATED",
                                  "union of candidate templates; each enemy weighted by its start division count"),
            "weights": tagged(weights, "APPROXIMATED", "start division count of each enemy (history/units)"),
            "fielded_force": fielded,
            "ranking": tagged(ranking, "APPROXIMATED",
                              "worst cell of any weighted enemy, then weighted mean, then template_id; "
                              + ef.SCORE_NOTE),
        },
        "unresolved": [unresolved_item()],
    }


def render_enemy_force(rep, markdown=False):
    from tools.approx import enemy_force as ef
    b = "- " if markdown else "  "
    head = (f"# Enemy coalition: {rep['tag']} vs {' + '.join(rep['enemies'])}, {rep['date']}" if markdown else
            f"{rep['classification']} enemy coalition: {rep['tag']} vs {' + '.join(rep['enemies'])} at {rep['date']}")
    c = rep["combined"]
    L = [head, f"{b}{rep['classification']}, not exactness evidence; land values {rep['land_status']}",
         f"{b}combined [APPROXIMATED]: {LAND_GRID}; weights {c['weights']['value']}"]
    L += [f"{b}combined enemy {k}: {v['value']} [{v['status']}]" for k, v in c["fielded_force"].items()]
    L += [f"{b}combined rank: {r['template_id']} worst={r['worst_case']:+.3f} mean={r['mean']:+.3f} "
          f"({r['cells']} cells) [APPROXIMATED]" for r in c["ranking"]["value"]]
    L += [f"{b}UNRESOLVED: {u['value']}" for u in rep["unresolved"]]
    for e in rep["enemies"]:
        L += ["", f"{'## ' if markdown else ''}Per enemy: {e}", ef.render_text(rep["per_enemy"][e], markdown)]
    return "\n".join(L)


# -- production_plan --optimise vs-enemy --------------------------------------------------------------------------------

class CombinedScorer:
    """The X044 ``Scorer`` interface over several enemies; each enemy keeps its own battles."""

    def __init__(self, scorers):
        self.scorers = dict(scorers)  # {tag: vs_enemy.Scorer}
        self.enemy_divisions = sum(s.enemy_divisions for s in self.scorers.values())

    def score(self, divisions):
        parts = [(s.enemy_divisions, s.score(divisions)) for s in self.scorers.values()]
        return tuple(sum(w * p[i] for w, p in parts) / self.enemy_divisions for i in (0, 1))

    def describe(self):
        per = {e: s.describe() for e, s in self.scorers.items()}
        first = next(iter(per.values()))
        unresolved = list(dict.fromkeys(u for d in per.values() for u in d.get("unresolved", [])))
        return {"enemy": "+".join(per), "terrain": first.get("terrain"), "attacker": first.get("attacker"),
                "engine": first.get("engine"), "enemy_divisions": self.enemy_divisions,
                "enemy_divisions_source": f"{FORCE_SUM}: sum of the per-enemy battle divisions",
                "distinct_battles_simulated": sum(d["distinct_battles_simulated"] for d in per.values()),
                "aggregation": LAND_SEARCH, "per_enemy": per, "land_status": first.get("land_status"),
                "unresolved": unresolved + [UNRESOLVED_NOTE]}


def combine_domains(parts):
    """One ``vs_domains.Domains`` from ``{enemy: Domains}`` built with the same candidates and weights."""
    from tools.approx import vs_domains as vd
    first = next(iter(parts.values()))
    unresolved = [u for d in parts.values() for u in d.unresolved]
    unresolved = [u for i, u in enumerate(unresolved) if u not in unresolved[:i]] + [unresolved_item()]
    air = naval = None
    if first.air:
        airs = [d.air for d in parts.values()]
        fighters = sum(a["enemy_fighters"] for a in airs)
        battles = {}

        def air_score(planes):
            total = sum(planes.values())
            if fighters <= 0 or total <= 0:
                return vd.air_score(None, None, None, total, fighters)
            out = 0.0
            for i, part in enumerate(airs):
                if not part["enemy_fighters"]:
                    continue
                for key, n in sorted(planes.items()):
                    if n:
                        run = vd.cached(lambda k: part["fight"](k[1], k[2], fighters), battles)
                        out += part["enemy_fighters"] / fighters * n / total * run((i, key, total))
            return out

        air = {**first.air, "score": air_score, "enemy_fighters": fighters}
    if first.naval:
        enemy = [row for d in parts.values() for row in d.naval["enemy"]]
        fleet = {}
        for d in parts.values():
            for cls, n in d.naval["enemy_fleet"].items():
                fleet[cls] = fleet.get(cls, 0) + n
        battles = {}
        run = vd.cached(lambda ships: first.naval["fight"](ships, enemy), battles)
        naval = {**first.naval, "score": lambda ships: run(tuple(sorted(ships.items()))), "enemy_fleet": fleet,
                 "enemy": enemy}
    estimate = tagged({"enemies": list(parts), "aggregation": FORCE_SUM,
                       "fighters": air["enemy_fighters"] if air else None,
                       "ships_by_class": naval["enemy_fleet"] if naval else None,
                       "per_enemy": {e: d.estimate for e, d in parts.items()}},
                      "APPROXIMATED", "X067 enemy estimates at the war date, summed")
    return vd.Domains(first.weights, first.weights_name, air, naval, estimate, unresolved)


# -- force_for_date -----------------------------------------------------------------------------------------------------

def war_date_auto(zf, tag, enemies, save_start, resolve):
    """The earliest ``resolve`` (``force_for_date.resolve_war_date``) date over the enemies."""
    from tools.approx.tech_schedule import date_to_day
    per = {e: resolve(zf, tag, "auto", e, save_start) for e in enemies}
    first = min(enemies, key=lambda e: (date_to_day(per[e][0]), enemies.index(e)))
    return per[first][0], {**per[first][1], "enemies": enemies, "per_enemy": {e: per[e][1] for e in enemies},
                           "aggregation": "earliest candidate date over the listed enemies"}


def ai_estimate(per):
    """Combined section of the X066 ``--enemy-model ai-files`` estimates ``{enemy: section}``."""
    starts = [s["start_divisions"]["divisions"] for s in per.values()]
    return {"model": "ai-files", "enemies": list(per), "per_enemy": dict(per),
            "combined": {"aggregation": FORCE_SUM,
                         "start_divisions": summed(starts, "start divisions (history/units, X065)")},
            "unresolved": [unresolved_item()]}
