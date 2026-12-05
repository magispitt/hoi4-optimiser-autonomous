"""Air and naval lines in ``production_plan --optimise vs-enemy`` (PLANNING_APPROXIMATION; X068, closes the X044 gap).

``--air-candidates`` adds one military line per air mission (the top ``air_designs`` single-stat design at the war
date) and ``--ship-candidates`` one dockyard line per ship class (top ``ship_designs`` design). The lines are scored
against the X067 enemy estimate at the war date with the certified simulators, unmodified:

  * air: produced fighters fight the enemy fighters in a ``AIR_DAYS``-day X036 campaign; score = your remaining
    fraction minus the enemy's;
  * naval: produced ships fight the enemy ships in the X037 battle; score = enemy HP fraction lost minus yours;
  * land: the X044 score unchanged.

Combined score = weighted mean of the domain scores (objective-file ``domain_weights``; default equal). A planning
score with named weights, not a combat prediction. A domain with weight 0 is not searched at all.
"""
from __future__ import annotations

import math

from tools.approx.tech_index import tagged

DOMAINS = ("land", "air", "naval")
DEFAULT_WEIGHTS = {"land": 1.0, "air": 1.0, "naval": 1.0}
AIR_DAYS = 30
AIR_COMBATS_PER_DAY = 3
NAVAL_HOURS = 72
AIR_MISSIONS = ("fighter", "heavy")  # the certified fighter kernel
SHIP_CLASS = {"destroyer": "destroyer", "light_cruiser": "light_cruiser", "heavy_cruiser": "heavy_cruiser",
              "battle_cruiser": "battleship", "battleship": "battleship", "carrier": "carrier",
              "submarine": "submarine"}
MAX_SHIPS = 500
MAX_DISTINCT_BATTLES = 150
NOTES = [
    "Domain scores are in [-1, 1]; the combined score is their weighted mean (named weights).",
    f"Air: a {AIR_DAYS}-day, {AIR_COMBATS_PER_DAY} combats/day air_superiority campaign at full efficiency and "
    "detection; only fighter and heavy_fighter lines fight. With several air lines the score is the mean, weighted "
    "by aircraft share, of each design fighting with your whole aircraft count.",
    f"Naval: one {NAVAL_HOURS} h battle, neutral settings; every enemy ship of a class uses the enemy's top design "
    "of that class at the war date; battle cruisers fight as battleships; at most 500 ships per class.",
    "Your side is only what the lines produce by the war date; your start air wings and ships are not counted, "
    "while the enemy estimate includes its start units.",
    "With enemy units and no unit of yours the score is -1; with no enemy units it is 0 (the simulators' "
    "no-engagement result).",
]


class VsDomainsError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def domain_weights(given=None):
    """(weights, name). ``given`` is the objective file's ``domain_weights`` (missing domains keep 1)."""
    if not given:
        return dict(DEFAULT_WEIGHTS), "default_equal"
    return {**DEFAULT_WEIGHTS, **given}, "user (--objective-file domain_weights; a domain not given is 1)"


def air_score(sim, mine, enemy, planes, enemy_planes):
    """X036 campaign score from your side; ``mine``/``enemy`` are simulator AircraftStats."""
    if enemy_planes <= 0:
        return 0.0
    if planes <= 0:
        return -1.0
    from tools.approx import air_matchup as am
    res = am.run_matchup(sim, mine, enemy, planes, enemy_planes, days=AIR_DAYS, cpd=AIR_COMBATS_PER_DAY)["campaign"]
    return res["a_remaining"] / planes - res["b_remaining"] / enemy_planes


def naval_score(sim, mine, enemy):
    """X037 battle score from your side; ``mine``/``enemy`` are [(ShipStats, ships)] (ships > 0)."""
    if not enemy:
        return 0.0
    if not mine:
        return -1.0
    from tools.approx import naval_matchup as nm
    s = nm.summary(nm.run_matchup(sim, mine, enemy, NAVAL_HOURS))
    return s["enemy_hp"]["lost_fraction"] - s["my_hp"]["lost_fraction"]


def whole_units(results, key):
    u = results[key]["units"]
    if u is None:
        raise VsDomainsError(f"line {key}: units UNRESOLVED; the split cannot be scored")
    return math.floor(u + 1e-9)


def cached(fn, cache):
    def run(key):
        if key not in cache:
            if len(cache) >= MAX_DISTINCT_BATTLES:
                raise VsDomainsError(f"more than {MAX_DISTINCT_BATTLES} distinct battles; use a coarser --grid-step")
            cache[key] = fn(key)
        return cache[key]
    return run


def rank_splits(rows, weights):
    """Order evaluated splits. Each row: {allocation, objective, scores {domain: score}, land_exchange}.

    Key: combined score desc, land exchange desc, weighted units desc, share vector (descending, candidate order)."""
    for r in rows:
        total = sum(weights[d] for d in r["scores"])
        r["combined"] = sum(weights[d] * s for d, s in r["scores"].items()) / total if total else 0.0
    rows.sort(key=lambda r: (-round(r["combined"], 9), -round(r.get("land_exchange", 0.0), 6),
                             -round(r["objective"], 9), [-r["allocation"][c] for c in sorted(r["allocation"])]))
    return rows


class Domains:
    """Prepared lines and scorers for one search. ``air`` / ``naval`` are None when not searched."""

    def __init__(self, weights, weights_name, air=None, naval=None, estimate=None, unresolved=()):
        self.weights, self.weights_name = weights, weights_name
        self.air, self.naval, self.estimate, self.unresolved = air, naval, estimate, list(unresolved)

    @property
    def military_keys(self):
        return list(self.air["tags"]) if self.air else []

    @property
    def naval_keys(self):
        return list(self.naval["tags"]) if self.naval else []

    @property
    def tags(self):
        return {**(self.air["tags"] if self.air else {}), **(self.naval["tags"] if self.naval else {})}

    def scores(self, pool, results):
        """{domain: score} of the air or naval lines of one pool's simulated split."""
        if pool == "military" and self.air:
            planes = {k: whole_units(results, k) for k in self.air["tags"]}
            return {"air": self.air["score"](planes)}
        if pool == "naval" and self.naval:
            ships = {k: whole_units(results, k) for k in self.naval["tags"]}
            return {"naval": self.naval["score"](ships)}
        return {}

    def describe(self):
        return {"weights": self.weights, "weights_name": self.weights_name, "notes": NOTES,
                "enemy_estimate": self.estimate,
                "lines": {k: v for part in (self.air, self.naval) if part for k, v in part["lines"].items()},
                "unresolved": self.unresolved}


def enemy_ship_classes(zf, files, dlcs):
    """{class: ships} of the start order of battle, from each ship's ``definition``."""
    from tools.approx import country_start as cs
    from tools.approx import start_oob
    acc = {"templates": {}, "divisions": [], "ships": [], "wings": [], "unresolved": []}
    ctx = cs.make_context(zf, dlcs, None)
    for member in files:
        start_oob.read_unit_file(zf, member, ctx, acc)
    out = {}
    for s in acc["ships"]:
        cls = SHIP_CLASS.get(s["definition"], "UNRESOLVED")
        out[cls] = out.get(cls, 0) + 1
    return out


def _line_tag(row):
    return tagged(row["build_cost_ic"], "SOURCE_DERIVED", "certified designer build cost")


def _build_air(zf, missions, my_techs, enemy_techs, estimate, bounds, unresolved):
    from tools.approx import air_designs as ad
    from tools.approx import air_matchup as am
    sim, sreport = am._sim()

    def design(mission, techs, label):
        rows = ad.designs_for(mission, techs, top=1, limit=bounds["air_limit"])["designs"]
        if not rows or not rows[0]["build_cost_ic"]:
            raise VsDomainsError(f"{label}: no buildable {mission} design at the war date; the air line is UNRESOLVED")
        return rows[0], am.aircraft_stats(sim, rows[0], "air_superiority", label)

    air = estimate["air"]
    if air["start"]["value"] is None:
        raise VsDomainsError("enemy start aircraft UNRESOLVED; declare the DLC set with --dlc (names, 'none' or 'all')")
    fighters, other = 0, {}
    for eq, row in air["start_by_equipment"]["value"].items():
        if "_airframe" in eq:
            raise VsDomainsError(f"enemy start aircraft {eq}: its role is UNRESOLVED (airframe variant); the enemy "
                                 "fighter count cannot be established")
        if eq.startswith(("fighter_equipment", "heavy_fighter_equipment")):
            fighters += row["aircraft"]
        else:
            other[eq] = row["aircraft"]
    fighters += sum(r["units"] for r in air["produced"]["value"] if r["line"] in AIR_MISSIONS)
    if other:
        unresolved.append(tagged(other, "UNRESOLVED", "enemy start aircraft that are not land-based fighters are not "
                                                      "fought"))
    mine, lines, tags = {}, {}, {}
    for mission in missions:
        row, stats = design(mission, my_techs, "your side")
        key = f"air:{mission}:{row['design_id']}"
        mine[key], tags[key] = stats, _line_tag(row)
        lines[key] = tagged({"design": row["design"]}, "APPROXIMATED", "top single-stat air_designs row")
    enemy_row = enemy_stats = None
    if fighters:
        enemy_row, enemy_stats = design("fighter", enemy_techs, "enemy")
    battles = {}

    def score(planes):
        total = sum(planes.values())
        if fighters <= 0 or total <= 0:
            return air_score(sim, None, None, total, fighters)
        # aircraft-share-weighted mean of each design fighting with your whole aircraft count (NOTES)
        out = 0.0
        for key, n in sorted(planes.items()):
            if n:
                run = cached(lambda k: air_score(sim, mine[k[0]], enemy_stats, k[1], fighters), battles)
                out += n / total * run((key, total))
        return out

    def fight(key, planes, enemy_planes):
        return air_score(sim, mine[key], enemy_stats, planes, enemy_planes)

    return {"tags": tags, "lines": lines, "score": score, "fight": fight, "enemy_fighters": fighters,
            "simulator": sreport,
            "enemy_design_id": enemy_row["design_id"] if enemy_row else None}


def _build_naval(zf, classes, my_techs, enemy_techs, estimate, dlcs, bounds, unresolved):
    from tools.approx import naval_matchup as nm
    from tools.approx import ship_designs as sd
    from tools.approx.designer_bridge import load_designer
    sim, sreport = nm._sim()
    ship, _ = load_designer("ship")

    def design(cls, techs):
        rows = sd.designs_for(cls, techs, sd.DEFAULT_DLCS, None, 1, bounds["ship_limit"], bounds["max_hulls"],
                              keep_stat_result=True)["designs"]
        return rows[0] if rows and rows[0]["build_cost_ic"] else None

    naval = estimate["naval"]
    if naval["start"]["value"] is None:
        raise VsDomainsError("enemy start ships UNRESOLVED; declare the DLC set with --dlc (names, 'none' or 'all')")
    counts = enemy_ship_classes(zf, naval["files_read"], dlcs)
    for r in naval["produced"]["value"]:
        counts[r["line"]] = counts.get(r["line"], 0) + r["units"]
    enemy, fought, left_out = [], {}, {}
    for cls, n in sorted(counts.items()):
        if n <= 0:
            continue
        row = design(cls, enemy_techs) if cls != "UNRESOLVED" else None
        if row is None:
            left_out[cls] = n
            continue
        fought[cls] = min(n, MAX_SHIPS)
        enemy.append((nm.ship_stats(ship, sim, row, f"enemy {cls}")[0], fought[cls]))
    if left_out:
        if not enemy:
            raise VsDomainsError(f"no enemy ship class has a design at the war date ({left_out}); UNRESOLVED")
        unresolved.append(tagged(left_out, "UNRESOLVED", "enemy ships with no class or no buildable design at the "
                                                         "war date are not fought"))
    mine, lines, tags = {}, {}, {}
    for cls in classes:
        row = design(cls, my_techs)
        if row is None:
            raise VsDomainsError(f"your side: no buildable {cls} design at the war date; the ship line is UNRESOLVED")
        key = f"ship:{cls}:{row['design_id']}"
        mine[key], tags[key] = nm.ship_stats(ship, sim, row, f"your {cls}")[0], _line_tag(row)
        lines[key] = tagged({"design": row["design"], "hull_id": row["hull_id"]}, "APPROXIMATED",
                            "top single-stat ship_designs row")
    def fight(ships, enemy_rows):
        return naval_score(sim, [(mine[k], min(n, MAX_SHIPS)) for k, n in ships if n], enemy_rows)

    battles = {}
    run = cached(lambda ships: fight(ships, enemy), battles)

    return {"tags": tags, "lines": lines, "score": lambda ships: run(tuple(sorted(ships.items()))),
            "enemy_fleet": fought, "enemy": enemy, "fight": fight, "simulator": sreport}


def build(zf, tag, enemy, date, air_candidates=(), ship_candidates=(), weights=None, *, assume=(), enemy_assume=(),
          enemy_allocation=None, dlcs=None, start="1936.1.1", bounds=None, empty_enemy=False):
    """Domains for the search, or None when nothing but land is searched (the X044 path is then unchanged)."""
    from tools.approx import enemy_air_naval as ean
    from tools.approx.production_table import ProductionTableError, date_technologies
    air_candidates, ship_candidates = list(dict.fromkeys(air_candidates)), list(dict.fromkeys(ship_candidates))
    bad = [m for m in air_candidates if m not in AIR_MISSIONS]
    if bad:
        raise VsDomainsError(f"--air-candidates {bad}: the certified fighter kernel covers {list(AIR_MISSIONS)} only")
    bad = [c for c in ship_candidates if c not in ean.SHIP_LINES]
    if bad:
        raise VsDomainsError(f"--ship-candidates {bad}: supported {list(ean.SHIP_LINES)}")
    w, name = domain_weights(weights)
    if not any(w.values()):
        raise VsDomainsError("all domain weights are 0")
    air_candidates = air_candidates if w["air"] > 0 else []
    ship_candidates = ship_candidates if w["naval"] > 0 else []
    if not air_candidates and not ship_candidates:
        return None
    if not enemy:
        raise VsDomainsError("--air-candidates / --ship-candidates need --enemy TAG")
    if empty_enemy:
        raise VsDomainsError("--air-candidates / --ship-candidates cannot be combined with --enemy-divisions 0")
    bounds = {**ean.BOUNDS, **(bounds or {})}
    tag, enemy = tag.strip().upper(), enemy.strip().upper()

    def enemy_techs_at(day):
        base = date_technologies(zf, enemy, day, enemy_assume)
        return base

    try:
        section = ean.section(zf, enemy, date, (), enemy_assume, enemy_allocation, dlcs, bounds,
                              technologies_at=enemy_techs_at)
        my_techs = date_technologies(zf, tag, date, assume)
        enemy_techs = enemy_techs_at(date)
    except (ean.EnemyAirNavalError, ProductionTableError) as exc:
        raise VsDomainsError(str(exc)) from exc
    unresolved = list(section["unresolved"])
    air = _build_air(zf, air_candidates, my_techs, enemy_techs, section, bounds, unresolved) if air_candidates else None
    naval = (_build_naval(zf, ship_candidates, my_techs, enemy_techs, section, dlcs, bounds, unresolved)
             if ship_candidates else None)
    estimate = tagged({"enemy": enemy, "split": section["split"]["value"],
                       "fighters": air["enemy_fighters"] if air else None,
                       "ships_by_class": naval["enemy_fleet"] if naval else None},
                      "APPROXIMATED", "X067 enemy estimate at the war date")
    return Domains(w, name, air, naval, estimate, unresolved)
