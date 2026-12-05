"""Opponent-aware scoring of a fielded force for ``production_plan --optimise vs-enemy`` (PLANNING_APPROXIMATION, X044).

A production split is scored by the force it fields at the war date (X035 ``field_force`` divisions of the user's
count template) fought against an enemy estimate through the X026/X032 matchup core
(``division_matchup.matchup``: certified Land Designer v0.14 stats, Designer Combat Adapter v1.0, Land Combat
Simulator v2.9; nothing recomputed here).

Score of a split (APPROXIMATED, named, deterministic): the tuple ``(cell_score, net_loss_fraction_exchange)``
  * ``cell_score``: X032 definition (expected engine +1 win / -1 loss / 0 otherwise; stochastic engine
    P(win) - P(enemy win));
  * ``net_loss_fraction_exchange``: enemy manpower lost minus your manpower lost from the same simulator output (means for
    the stochastic engine); it only separates splits that tie on the coarse cell score;
  * a split that fields no division scores ``(-1.0, 0.0)`` (APPROXIMATED: no force loses); with an empty enemy
    (``--enemy-divisions 0``) every split scores ``(0.0, 0.0)`` so the search reduces to the X024 objective.
The X024 objective (weighted units) is the final tie-break, then the share vector.

Enemy estimate (APPROXIMATED): either a user template, or the enemy's top-ranked ``land_force_design`` template
accepted by the certified adapter (the X032 assumption: same research targets, its own best template; AI behaviour
UNRESOLVED). Enemy divisions: user count, or as many as fit in the terrain's base combat width.

Not modelled / UNRESOLVED: naval (X036) and air (X037) lines are not scored here -- they are searched on the plain
weighted-units objective only (X068 `vs_domains` scores them when `--air-candidates` / `--ship-candidates` are given); enemy production, stockpiles, existing divisions, generals, doctrine, air and supply.
Land-derived values stay EXPERIMENTAL because the Land Designer goldens are unrecoverable
(HAR-2026-11-30-X014-LAND-GOLDENS, CLOSED_UNRECOVERABLE). Read-only on the pinned game files; never feeds certified
v0.89, frozen designers/simulators, exact owners, evidence or audits; never exactness evidence; country-general.
"""
from __future__ import annotations

from tools.approx.tech_index import tagged

MAX_FIELDED_DIVISIONS = 100  # APPROXIMATED bound on divisions put into one simulated battle
MAX_DISTINCT_BATTLES = 150   # bound on distinct fielded-division counts simulated per search
ENGINES = ("expected", "stochastic")
SCORE_NOTE = ("APPROXIMATED: (cell score, net loss-fraction exchange) of the certified Land Combat Simulator v2.9 on a "
              "neutral APPROXIMATED battle; not a combat-effectiveness claim")
LAND_STATUS = ("EXPERIMENTAL: Land Designer goldens unrecoverable (HAR-2026-11-30-X014-LAND-GOLDENS, "
               "CLOSED_UNRECOVERABLE)")
UNRESOLVED_NOTES = (
    "naval (X036) and air (X037) lines are not scored against the enemy; they use the plain weighted-units objective",
    "enemy production, stockpiles, existing divisions, research choices and AI behaviour are not modelled",
)


class VsEnemyError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def exchange_and_score(view, engine, my_total, enemy_total):
    """(cell_score, net loss-fraction exchange) from a ``division_matchup`` side view.

    The exchange is (enemy manpower lost / enemy starting manpower) - (your manpower lost / your starting
    manpower), so fielding more divisions is not penalised merely for having more men to lose."""
    if engine == "expected":
        e = view["expected"]
        cell = 1.0 if e["my_win"] else (-1.0 if e["enemy_win"] else 0.0)
        mine, theirs = float(e["my_manpower_lost"]), float(e["enemy_manpower_lost"])
    else:
        s = view["stochastic"]
        cell = float(s["my_win_probability"]) - float(s["enemy_win_probability"])
        mine, theirs = float(s["my_manpower_lost_mean"]), float(s["enemy_manpower_lost_mean"])
    if my_total <= 0 or enemy_total <= 0:
        raise VsEnemyError("a template has no manpower in the simulator stats; exchange UNRESOLVED")
    return cell, theirs / enemy_total - mine / my_total


class Scorer:
    """Callable ``score(divisions) -> (cell_score, exchange)``; battles are cached per fielded-division count."""

    def __init__(self, fight, enemy_divisions, info, max_battles=MAX_DISTINCT_BATTLES):
        self._fight, self.enemy_divisions, self.info, self.max_battles = fight, enemy_divisions, info, max_battles
        self.cache = {}

    def score(self, divisions):
        if self.enemy_divisions == 0:
            return (0.0, 0.0)
        if divisions is None:
            raise VsEnemyError("fielded divisions UNRESOLVED for a split; vs-enemy cannot score it")
        n = min(int(divisions), MAX_FIELDED_DIVISIONS)
        if n <= 0:
            return (-1.0, 0.0)
        if n not in self.cache:
            if len(self.cache) >= self.max_battles:
                raise VsEnemyError(f"more than {self.max_battles} distinct fielded-division counts to simulate; use a "
                                   "coarser --grid-step or fewer candidates")
            self.cache[n] = self._fight(n)
        return self.cache[n]

    def describe(self):
        d = dict(self.info)
        d["distinct_battles_simulated"] = len(self.cache)
        return d


def empty_scorer():
    """Empty enemy: every split ties on the matchup term (reduces to the X024 objective)."""
    return Scorer(None, 0, {"enemy": None, "enemy_divisions": 0,
                            "note": "empty enemy (--enemy-divisions 0): matchup term constant"})


def build_scorer(zf, tag, enemy, date, template_data, enemy_template_data=None, *, terrain="plains",
                 attacker="mine", enemy_divisions=None, engine="expected", runs=50, seed=1, start="1936.1.1",
                 assume=(), enemy_assume=(), pool=30):
    from tools.approx import division_matchup as dm
    from tools.approx import land_force_design as lfd
    from tools.approx.division_eval import DivisionEvalError, _land, evaluate
    from tools.approx.enemy_force import DEFAULTS, accepted_candidates, candidates
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    from tools.approx.war_triggers import TAG_RE, known_tags

    if engine not in ENGINES:
        raise VsEnemyError(f"--engine must be one of {ENGINES}")
    if enemy_divisions is not None and not (isinstance(enemy_divisions, int) and enemy_divisions >= 0):
        raise VsEnemyError("--enemy-divisions must be a whole number >= 0")
    if enemy_divisions == 0:
        return empty_scorer()
    tags = known_tags(zf)
    tag, enemy = str(tag).strip().upper(), str(enemy or "").strip().upper()
    for t, name in ((tag, "--tag"), (enemy, "--enemy")):
        if not TAG_RE.match(t) or t not in tags:
            raise VsEnemyError(f"{name} {t!r} is not a country tag in common/country_tags (vs-enemy needs --enemy)")
    if tag == enemy:
        raise VsEnemyError("--enemy must differ from --tag")
    if template_data is None:
        raise VsEnemyError("vs-enemy needs --field TEMPLATE (the template your fielded divisions are counted in)")
    land = _land()
    sim, adapter, creport = dm._combat()
    try:
        tname = dm.terrain_name(sim, terrain)
        techs = {}
        for side, t, extra in (("mine", tag, assume), ("enemy", enemy, enemy_assume)):
            tr = tech_report(zf, t, date, (), start)
            base = list(tr["technologies"]["value"])
            techs[side] = base + [x for x in dict.fromkeys(extra) if x not in base]
        my_eval = evaluate(template_data, techs["mine"], (), "date", land, raw=True)
        _, my_stats = dm.adapt_side(adapter, sim, my_eval, f"{tag} (field template)")
        if enemy_template_data is not None:
            en_eval = evaluate(enemy_template_data, techs["enemy"], (), "date", land, raw=True)
            source = tagged("user-supplied enemy template", "APPROXIMATED", "user choice")
            en_label = str(enemy_template_data.get("name") or "enemy template")
        else:
            p = DEFAULTS
            rep = lfd.build_report(zf, enemy, date, width=p["width"], tank_roles=p["tank_roles"],
                                   division_roles=p["division_roles"], top=pool, tank_limit=p["tank_limit"],
                                   division_limit=p["division_limit"], max_support=p["max_support"],
                                   division_objective="soft_attack_per_ic", targets=(), assume=enemy_assume, start=start, land=land)
            kept, rejected = accepted_candidates(candidates(rep, pool), 1, list(rep["technologies"]["assumed"]["value"]),
                                                 list(rep["enabled_dlcs"]["value"]), land, sim, adapter, enemy)
            if not kept:
                raise VsEnemyError(f"no enemy template at {date} accepted by the certified combat adapter among the "
                                   f"top {pool} ({len(rejected)} rejected); give --enemy-template; matchup UNRESOLVED")
            en_eval, en_label = kept[0]["evaluation"], kept[0]["template_id"]
            source = tagged({"template_id": en_label, "rejected_before_it": len(rejected)}, "APPROXIMATED",
                            "enemy's top land_force_design template accepted by the adapter (X032 assumption; AI "
                            "behaviour UNRESOLVED)")
        _, en_stats = dm.adapt_side(adapter, sim, en_eval, f"{enemy} ({en_label})")
    except (TechAtDateError, DivisionEvalError, dm.MatchupError, lfd.LandForceDesignError) as exc:
        raise VsEnemyError(str(exc)) from exc
    n_en = enemy_divisions if enemy_divisions is not None else dm.default_count(sim, tname, en_stats.width)

    def fight(n):
        try:
            _, _, view, _ = dm.matchup(sim, adapter, my_eval, en_eval, tname, attacker, n, n_en, "None", 0, None,
                                       engine, runs, seed, my_label=f"{tag} ({n} fielded)",
                                       enemy_label=f"{enemy} ({en_label})")
        except dm.MatchupError as exc:
            raise VsEnemyError(str(exc)) from exc
        return exchange_and_score(view, engine, n * my_stats.manpower, n_en * en_stats.manpower)

    info = {"enemy": enemy, "enemy_template": source, "terrain": tname, "attacker": attacker, "engine": engine,
            "runs": runs if engine == "stochastic" else None, "seed": seed,
            "enemy_divisions": n_en,
            "enemy_divisions_source": "user choice" if enemy_divisions is not None else
            "default: as many divisions as fit in the terrain's base combat width",
            "my_divisions_cap": MAX_FIELDED_DIVISIONS, "score": SCORE_NOTE, "land_status": LAND_STATUS,
            "sources": creport, "unresolved": list(UNRESOLVED_NOTES)}
    return Scorer(fight, n_en, info)
