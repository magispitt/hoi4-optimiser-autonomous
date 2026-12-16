"""Air Combat Laboratory: run a user-written air scenario in the certified Air Combat Simulator (L02a).

PLANNING_APPROXIMATION. A JSON scenario file (keys, units, defaults and provenance: ``air_lab_schema.json``) gives a
date, a mission, two sides (tag, assumed technologies, one or more wings), how the wings are sized (explicit counts,
equal planes, equal IC) and the engine (one expected-value combat or a day-by-day campaign). A wing's design is
either one of the ``air_designs`` designs for the side's tag (by rank or design id) or an exact airframe + modules,
checked for legality and calculated by the certified Air Designer v0.8. The certified Air Combat Simulator v2.7 is
imported unmodified through ``designer_bridge``; nothing here recomputes a combat formula. Unknown keys, unsupported
missions and unsupported inputs fail closed (exit 2).

The kernel fights one wing against one wing: with several wings, every mine wing meets every enemy wing as a separate
engagement, and no combined outcome is claimed. Never exactness evidence.

Reports (L02b) give each engagement's outcome per side and, for a campaign, the kernel's daily trajectory (``--csv``
writes it). ``--batch`` compares scenarios or a parameter grid with a sensitivity table (``air_lab_batch``).

CLI:  python -m tools.approx.air_lab <scenario.json | example name> [--format json|text|markdown] [--csv out.csv]
      python -m tools.approx.air_lab --batch <batch.json | bundled name> [--format ...] [--csv out.csv]
      python -m tools.approx.air_lab --list-examples | --list-batches
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from dataclasses import asdict
from pathlib import Path

from tools.approx import air_matchup as am
from tools.approx import budget_guard as bg
from tools.approx import research_feed as rf
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "air_lab/1"
SCENARIO_SCHEMA = "air_lab_scenario/1"
HERE = Path(__file__).resolve().parent
EXAMPLES_DIR = HERE / "air_scenarios"
SPEC = json.loads((HERE / "air_lab_schema.json").read_text(encoding="utf-8"))
SIDES = ("mine", "enemy")
SIZING_MODES = ("explicit", "equal_planes", "equal_ic")
ENGINES = ("combat", "campaign")
CAMPAIGN_ONLY = ("reinforcements_per_day", "combat_availability")
MAX_WINGS, MAX_PLANES, MAX_LIMIT = 10, 100_000, 20_000
_NO = "not in the certified fighter kernel (UNRESOLVED)"
NOT_SUPPORTED = {
    "range": f"range and geography are {_NO}; give mission_efficiency",
    "airbase": f"airbases are {_NO}", "airbases": f"airbases are {_NO}",
    "fuel": f"fuel is {_NO}", "weather": f"weather is {_NO}", "night": f"night is {_NO}",
    "radar": f"radar is {_NO}; give enemy_detection", "aces": f"aces are {_NO}",
    "doctrine": f"air doctrines are {_NO}; give the effect as wing modifiers",
    "mio": f"MIO effects are {_NO}; give the effect as wing modifiers",
}
UNRESOLVED_ALWAYS = (
    "range, airbases, strategic-region coverage and fuel are not simulated (mission efficiency is a user input)",
    "radar, weather, night, accidents/reliability attrition and carrier combat are not simulated",
    "aces, air doctrines, MIO, country and idea modifiers are applied only as typed-in wing modifiers",
    "only air_superiority and interception are covered: CAS, naval strike and bombing are not fought here",
    "the certified kernel has no mixed-wing combat: several wings are separate pairwise engagements",
    "which designs a country or its AI actually builds is unknown; each wing's design is an assumption",
    "conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them in "
    "assume_technologies if wanted",
)
SIM_NOTE = am.SIM_NOTE
OUTCOME_NOTE = ("campaign: the certified simulator's own totals; one combat: its expected losses per combat (capped at "
                "the planes present), remaining = planes - losses, IC lost = losses x design IC, no reinforcements")
DAY_FIELDS = ("start", "losses", "reinforcements", "end", "ic_lost")
_DAY_SOURCE = {"start": "start", "losses": "losses_day", "reinforcements": "reinforcements", "end": "end",
               "ic_lost": "ic_lost"}
TRAJECTORY_COLUMNS = ("engagement", "mine_wing", "enemy_wing", "day") + tuple(
    f"{side}_{field}" for side in SIDES for field in DAY_FIELDS)


def _outcomes(result, planes, costs, campaign):
    """Per-side outcome of one engagement, read from the simulator result (side a = mine, b = enemy)."""
    out = {}
    for i, (side, x) in enumerate(zip(SIDES, ("a", "b"))):
        if campaign:
            losses, ic_lost = result[f"{x}_combat_losses"], result[f"{x}_ic_lost"]
            remaining, received = result[f"{x}_remaining"], result[f"{x}_reinforcements_received"]
            ratio, exchange = result[f"{x}_kill_loss_ratio"], result[f"{x}_ic_exchange_ratio"]
        else:
            losses = min(float(planes[i]), result[f"{x}_losses_per_combat"])
            ic_lost, remaining, received = losses * costs[i], planes[i] - losses, 0.0
            ratio, exchange = result[f"kill_loss_ratio_{x}"], result[f"ic_exchange_{x}"]
        out[side] = {"planes": planes[i], "remaining": remaining, "combat_losses": losses,
                     "reinforcements_received": received, "ic_lost": ic_lost, "kill_loss_ratio": ratio,
                     "ic_exchange_ratio": exchange}
    return out


def _trajectory(days):
    """The kernel's ``AirCampaignDay`` rows with mine/enemy names."""
    return [{"day": d["day"], **{f"{side}_{field}": d[f"{x}_{_DAY_SOURCE[field]}"]
                                 for side, x in zip(SIDES, ("a", "b")) for field in DAY_FIELDS}} for d in days]


class AirLabError(am.AirMatchupError):
    """Fail-closed error (CLI exit 2)."""


def _section(data, name, where):
    """``data`` must be an object using only the keys of the schema section ``name``."""
    if not isinstance(data, dict):
        raise AirLabError(f"{where} must be a JSON object")
    spec = SPEC[name]
    for key in data:
        if key not in spec:
            why = NOT_SUPPORTED.get(key)
            raise AirLabError(f"{where}: unsupported key {key!r}" + (f": {why}" if why else "")
                              + f"; supported keys: {sorted(spec)}")
    missing = [k for k, v in spec.items() if v.get("required") and k not in data]
    if missing:
        raise AirLabError(f"{where}: missing required key(s) {missing}")
    return data


def _int(value, where, low=1, high=MAX_PLANES):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise AirLabError(f"{where} must be an integer from {low} to {high}")
    return value


def _number(value, where, low, high=None):
    if (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
            or value < low or (high is not None and value > high)):
        raise AirLabError(f"{where} must be a number " + (f"from {low} to {high}" if high is not None else f">= {low}"))
    return float(value)


def _names(value, where):
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise AirLabError(f"{where} must be a list of names")
    return value


def _check_design(design, where):
    _section(design, "design", where)
    exact = "airframe_id" in design
    if not exact and "modules" in design:
        raise AirLabError(f"{where}.modules needs airframe_id")
    if exact:
        extra = sorted(set(design) - {"airframe_id", "modules"})
        if extra:
            raise AirLabError(f"{where}: airframe_id takes only 'modules', not {extra}")
        mods = design.get("modules", {})
        if not isinstance(design["airframe_id"], str) or not isinstance(mods, dict) \
                or not all(isinstance(v, str) for v in mods.values()):
            raise AirLabError(f"{where}: airframe_id is a name and modules is an object of slot: module names")
        return
    if "rank" in design and "design_id" in design:
        raise AirLabError(f"{where}: give rank or design_id, not both")
    _int(design.get("rank", 1), f"{where}.rank", 1, MAX_LIMIT)
    _int(design.get("limit", am.DEFAULT_LIMIT), f"{where}.limit", 1, MAX_LIMIT)
    if design.get("designer_mission", "fighter") not in am.DESIGNER_MISSIONS:
        raise AirLabError(f"{where}.designer_mission must be one of {list(am.DESIGNER_MISSIONS)}")
    for key in ("design_id", "objective"):
        if key in design and not isinstance(design[key], str):
            raise AirLabError(f"{where}.{key} must be a name")


def validate_scenario(sc):
    """Structural check against ``air_lab_schema.json``; returns the scenario unchanged."""
    _section(sc, "top", "scenario")
    if sc["schema"] != SCENARIO_SCHEMA:
        raise AirLabError(f"scenario schema must be {SCENARIO_SCHEMA!r}")
    mission = sc.get("mission", "air_superiority")
    if mission not in am.SIM_MISSIONS:
        raise AirLabError(f"mission {mission!r} is UNRESOLVED: the certified fighter kernel covers "
                          f"{list(am.SIM_MISSIONS)} only; no substitute mission is used")
    _names(sc.get("dlc", []), "dlc")
    sizing = _section(sc.get("sizing", {}), "sizing", "sizing")
    engine = _section(sc.get("engine", {}), "engine", "engine")
    mode = sizing.get("mode", "explicit")
    if mode not in SIZING_MODES:
        raise AirLabError(f"sizing.mode must be one of {SIZING_MODES}")
    etype = engine.get("type", "combat")
    if etype not in ENGINES:
        raise AirLabError(f"engine.type must be one of {ENGINES}")
    if etype == "combat":
        given = [k for k in ("horizon_days", "combats_per_day") if k in engine]
        if given:
            raise AirLabError(f"engine.type 'combat' takes no {given}; use type 'campaign'")
    _int(engine.get("horizon_days", 30), "engine.horizon_days", 1, 180)
    _int(engine.get("combats_per_day", 3), "engine.combats_per_day", 0, 8)

    allowed = {"explicit": (), "equal_planes": ("planes",), "equal_ic": ("budget", "reference_side", "max_budget_gap")}[mode]
    extra = [k for k in sizing if k != "mode" and k not in allowed]
    if extra:
        raise AirLabError(f"sizing.mode {mode!r} takes no {extra}")
    if not bg.valid_gap(sizing.get("max_budget_gap", bg.DEFAULT_MAX_BUDGET_GAP)):
        raise AirLabError("sizing.max_budget_gap must be a number from 0 to below 1")
    ref = None
    if mode == "equal_planes":
        if "planes" not in sizing:
            raise AirLabError("sizing.mode 'equal_planes' needs sizing.planes")
        _int(sizing["planes"], "sizing.planes")
    if mode == "equal_ic":
        given = [k for k in ("budget", "reference_side") if k in sizing]
        if len(given) != 1:
            raise AirLabError("sizing.mode 'equal_ic' needs exactly one of budget or reference_side")
        if "budget" in sizing:
            _number(sizing["budget"], "sizing.budget", 1.0, 1e9)
        else:
            ref = sizing["reference_side"]
            if ref not in SIDES:
                raise AirLabError(f"sizing.reference_side must be one of {SIDES}")

    sides = sc["sides"]
    if not isinstance(sides, dict) or set(sides) != set(SIDES):
        raise AirLabError("sides must be an object with exactly the keys 'mine' and 'enemy'")
    for side in SIDES:
        s = _section(sides[side], "side", f"sides.{side}")
        if not isinstance(s["tag"], str):
            raise AirLabError(f"sides.{side}.tag must be a country tag")
        _names(s.get("assume_technologies", []), f"sides.{side}.assume_technologies")
        if rf.KEY in s and (not isinstance(s[rf.KEY], str) or not s[rf.KEY]):
            raise AirLabError(f"sides.{side}.{rf.KEY} must be a research_lab schedule file path or example name")
        wings = s["wings"]
        if not isinstance(wings, list) or not 1 <= len(wings) <= MAX_WINGS:
            raise AirLabError(f"sides.{side}.wings must be a list of 1 to {MAX_WINGS} wings")
        if ref == side and len(wings) != 1:
            raise AirLabError(f"sizing.reference_side {side!r} needs exactly one wing on that side")
        for i, w in enumerate(wings):
            where = f"sides.{side}.wings[{i}]"
            _section(w, "wing", where)
            _check_design(w.get("design", {}), f"{where}.design")
            needs_planes = mode == "explicit" or ref == side
            if needs_planes and "planes" not in w:
                raise AirLabError(f"{where}.planes is required with this sizing")
            if not needs_planes and "planes" in w:
                raise AirLabError(f"{where}.planes is set by sizing.mode {mode!r}; remove it")
            if "planes" in w:
                _int(w["planes"], f"{where}.planes")
            for key in ("mission_efficiency", "enemy_detection", "combat_availability"):
                _number(w.get(key, 1.0), f"{where}.{key}", 0.0, 1.0)
            _number(w.get("reinforcements_per_day", 0.0), f"{where}.reinforcements_per_day", 0.0, MAX_PLANES)
            _number(w.get("combat_damage_modifier", 0.0), f"{where}.combat_damage_modifier", -1.0, 10.0)
            for key, value in _section(w.get("modifiers", {}), "modifiers", f"{where}.modifiers").items():
                _number(value, f"{where}.modifiers.{key}", -1.0, 10.0)
            if etype == "combat":
                given = [k for k in CAMPAIGN_ONLY if k in w]
                if given:
                    raise AirLabError(f"{where}: {given} apply to engine.type 'campaign' only")
                if mode != "explicit" and w.get("combat_damage_modifier", 0.0):
                    raise AirLabError(f"{where}.combat_damage_modifier: the certified {mode} comparison has no such "
                                      "input; use sizing.mode 'explicit' or engine.type 'campaign'")
    return sc


class _Designs:
    """Certified designer results for one side, cached per request."""

    def __init__(self, zf, sc, side):
        s = sc["sides"][side]
        self.zf, self.side, self.tag = zf, side, s["tag"]
        self.date, self.start = sc["date"], sc.get("start", "1936.1.1")
        self.assume = s.get("assume_technologies", [])
        self.dlcs = sc.get("dlc")
        self._lists, self._exact_context = {}, None

    def row(self, design, where):
        from tools.approx import air_designs as ad
        dlcs = ad.DEFAULT_DLCS if self.dlcs is None else tuple(self.dlcs)
        if "airframe_id" in design:
            return self._exact(design, dlcs, where)
        mission = design.get("designer_mission", "fighter")
        objective = design.get("objective") or ad.MISSIONS[mission][2]
        if objective == ad.COMBAT_OBJECTIVE:
            raise AirLabError(f"{where}.objective must be a mission-view stat, not 'combat'")
        limit = design.get("limit", am.DEFAULT_LIMIT)
        key = (mission, objective, limit)
        if key not in self._lists:
            try:
                self._lists[key] = ad.build_report(self.zf, self.tag, self.date, mission, objective, limit, limit,
                                                   (), self.assume, dlcs, self.start)
            except ad.AirDesignsError as exc:
                raise AirLabError(f"{where} ({self.tag}): {exc}") from exc
        rows = self._lists[key]["designs"]
        if "design_id" in design:
            found = [(i, r) for i, r in enumerate(rows, 1) if r["design_id"] == design["design_id"]]
            if not found:
                raise AirLabError(f"{where}: design_id {design['design_id']!r} is not among the {len(rows)} designs "
                                  f"of {self.tag} at {self.date} (designer_mission {mission}, limit {limit})")
            rank, row = found[0]
        else:
            rank = design.get("rank", 1)
            if len(rows) < rank:
                raise AirLabError(f"{where} ({self.tag}): no design at rank {rank} ({len(rows)} buildable at "
                                  f"{self.date}; assume_technologies may be needed)")
            row = rows[rank - 1]
        return row, {"source": "air_designs", "designer_mission": mission, "objective": objective, "rank": rank,
                     "limit": limit, "pareto_size": len(rows), "design": row["design"]}

    def _context(self, dlcs, air):
        if self._exact_context is None:
            from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
            try:
                tr = tech_report(self.zf, self.tag, self.date, (), self.start)
            except TechAtDateError as exc:
                raise AirLabError(f"sides.{self.side} ({self.tag}): {exc}") from exc
            techs = sorted(set(tr["technologies"]["value"]) | set(self.assume))
            self._exact_context = air.AircraftDesignContext.from_dict(
                {"game_version": "1.19.2", "enabled_dlcs": list(dlcs), "technologies": techs})
        return self._exact_context

    def _exact(self, design, dlcs, where):
        from tools.approx.designer_bridge import load_compiled, load_designer
        air, _ = load_designer("air")
        compiled, _ = load_compiled()
        try:
            d = air.AircraftDesign.create(design["airframe_id"], design.get("modules", {}))
            res = air.AircraftStatCalculator.from_compiled(compiled).calculate(d, self._context(dlcs, air))
        except AirLabError:
            raise
        except Exception as exc:  # the certified designer's own error types
            legality = getattr(exc, "legality", None)
            why = "; ".join(f"{i.code}: {i.message}" for i in getattr(legality, "issues", ()))
            raise AirLabError(f"{where}: the certified Air Designer rejects this design for {self.tag} at "
                              f"{self.date}: {exc}" + (f" [{why}]" if why else "")) from exc
        out = res.to_dict(include_trace=False)
        if not res.buildable:
            why = "; ".join(f"{i.code}: {i.message}" for i in res.issues)
            raise AirLabError(f"{where}: design is not buildable (weight margin {res.weight_margin}) {why}".rstrip())
        row = {"design_id": out["design_id"], "resolved_role": out["resolved_role"],
               "mission_stats": {k: v["stats"] for k, v in out["mission_stats"].items()}}
        return row, {"source": "airframe + modules", "design": d.to_dict()}


def _wings(sim, zf, sc, side, mission):
    designs = _Designs(zf, sc, side)
    out = []
    for i, w in enumerate(sc["sides"][side]["wings"]):
        where = f"sides.{side}.wings[{i}].design"
        row, info = designs.row(w.get("design", {}), where)
        out.append({
            "name": w.get("name") or f"{side} wing {i + 1}",
            "aircraft": am.aircraft_stats(sim, row, mission, side),
            "info": info,
            "planes": w.get("planes"),
            "mission_efficiency": float(w.get("mission_efficiency", 1.0)),
            "enemy_detection": float(w.get("enemy_detection", 1.0)),
            "modifiers": sim.AircraftCombatModifiers(**{k: float(v) for k, v in w.get("modifiers", {}).items()}),
            "combat_damage_modifier": float(w.get("combat_damage_modifier", 0.0)),
            "reinforcements_per_day": float(w.get("reinforcements_per_day", 0.0)),
            "combat_availability": float(w.get("combat_availability", 1.0)),
        })
    return out


CAP_REASON = f"no budget multiple up to {bg.MAX_SCALE} within {MAX_PLANES} planes brings it inside"


def equal_ic_scale(a_ic, b_ic, budget, gap):
    """Budget multiple used for an equal-IC pairing (1 unless whole planes leave it unfair at 1)."""
    def trial(k):
        n, m = int(math.floor(k * budget / a_ic + 1e-9)), int(math.floor(k * budget / b_ic + 1e-9))
        if min(n, m) < 1 and k == 1:
            return None
        return None if max(n, m) > MAX_PLANES else bg.ratio(n * a_ic, m * b_ic)
    return bg.smallest_scale(trial, gap)


def engage(sim, a, b, sizing, engine):
    """One wing against one wing: a call of the certified simulator, chosen by sizing mode and engine."""
    mode = sizing.get("mode", "explicit")
    pair = dict(mission_efficiency_a=a["mission_efficiency"], mission_efficiency_b=b["mission_efficiency"],
                detection_a=a["enemy_detection"], detection_b=b["enemy_detection"],
                modifiers_a=a["modifiers"], modifiers_b=b["modifiers"])
    budget, combat, scale = None, None, 1
    gap = sizing.get("max_budget_gap", bg.DEFAULT_MAX_BUDGET_GAP)
    if mode == "equal_ic":
        ref = sizing.get("reference_side")
        w = {"mine": a, "enemy": b}.get(ref)
        budget = float(sizing["budget"]) if ref is None else w["planes"] * w["aircraft"].ic_cost
        scale = equal_ic_scale(a["aircraft"].ic_cost, b["aircraft"].ic_cost, budget, gap)
        budget *= scale
        res = sim.compare_equal_ic(a["aircraft"], b["aircraft"], budget_per_side=budget, **pair)
        planes, combat = (res.side_a_planes, res.side_b_planes), res.combat
        if min(planes) < 1:
            raise AirLabError(f"sizing: an IC budget of {budget:g} buys {planes[0]} vs {planes[1]} planes; raise it")
    elif mode == "equal_planes":
        n = sizing["planes"]
        planes = (n, n)
        combat = sim.compare_equal_planes(a["aircraft"], b["aircraft"], planes_per_side=n, **pair).combat
    else:
        planes = (a["planes"], b["planes"])
    days = []
    campaign = engine.get("type", "combat") == "campaign"
    if not campaign:
        if mode == "explicit":
            wa, wb = (sim.AirWing(aircraft=w["aircraft"], planes=n, mission_efficiency=w["mission_efficiency"],
                                  enemy_detection=w["enemy_detection"], modifiers=w["modifiers"],
                                  combat_damage_modifier=w["combat_damage_modifier"])
                      for w, n in zip((a, b), planes))
            combat = sim.simulate_combat(wa, wb)
        result = combat.to_dict()
    else:
        sa, sb = (sim.AirCampaignSide(
            aircraft=w["aircraft"], starting_planes=n, reinforcements_per_day=w["reinforcements_per_day"],
            mission_efficiency=w["mission_efficiency"], combat_availability=w["combat_availability"],
            enemy_detection=w["enemy_detection"], modifiers=w["modifiers"],
            extra_combat_damage_modifier=w["combat_damage_modifier"]) for w, n in zip((a, b), planes))
        scen = sim.AirCampaignScenario(side_a=sa, side_b=sb, horizon_days=engine.get("horizon_days", 30),
                                       combats_per_day=engine.get("combats_per_day", 3))
        result = sim.simulate_campaign(scen).to_dict()
        days = _trajectory(result.pop("days"))
    costs = (a["aircraft"].ic_cost, b["aircraft"].ic_cost)
    return {"planes": {"mine": planes[0], "enemy": planes[1]}, "equal_ic_budget": budget,
            "ic_fielded": {"mine": planes[0] * costs[0], "enemy": planes[1] * costs[1]}, "scale": scale,
            **bg.fields(planes[0] * costs[0], planes[1] * costs[1], gap, mode == "equal_ic"),
            "result": result, "outcomes": _outcomes(result, planes, costs, campaign), "trajectory": days}


def outcome_class(rep):
    """Per engagement, which side the certified IC exchange favours (mine / enemy / even / no_ic_exchange)."""
    out = []
    for f in rep["engagements"]["value"]:
        x = f["outcomes"]["mine"]["ic_exchange_ratio"]
        out.append("no_ic_exchange" if x is None else "mine_favoured" if x > 1 else
                   "enemy_favoured" if x < 1 else "even")
    return out


def _research_columns(rep):
    return {"outcome": ", ".join(outcome_class(rep)),
            "ic_lost": {side: sum(f["outcomes"][side]["ic_lost"] for f in rep["engagements"]["value"])
                        for side in SIDES}}


RESEARCH_COLUMNS = tuple((f"{side} IC lost", lambda r, side=side: f"{r['ic_lost'][side]:.1f}") for side in SIDES)


def build_report(zf, scenario, base_dir=None):
    sc = validate_scenario(scenario)
    if rf.uses_schedule(sc):  # L06c: one plain run per research completion estimate
        from tools.approx.designer_bridge import DesignerBridgeError
        from tools.approx.tech_at_date import TechAtDateError
        return rf.run(zf, sc, base_dir or EXAMPLES_DIR, lambda v: build_report(zf, v), _research_columns, AirLabError,
                      (am.AirMatchupError, DesignerBridgeError, TechAtDateError))
    mission = sc.get("mission", "air_superiority")
    sizing = sc.get("sizing", {})
    engine = sc.get("engine", {})
    etype = engine.get("type", "combat")
    sim, sreport = am._sim()
    try:
        wings = {side: _wings(sim, zf, sc, side, mission) for side in SIDES}
        fights = [{"mine_wing": a["name"], "enemy_wing": b["name"],
                   **engage(sim, a, b, sizing, engine)} for a in wings["mine"] for b in wings["enemy"]]
    except sim.AirCombatError as exc:
        raise AirLabError(f"rejected by the certified simulator: {exc}") from exc
    trajectory = [{"engagement": i, "mine_wing": f["mine_wing"], "enemy_wing": f["enemy_wing"], **day}
                  for i, f in enumerate(fights, 1) for day in f.pop("trajectory")]
    setup = {"sizing": {"mode": "explicit", **sizing}, "engine": {"type": etype}}
    if etype == "campaign":
        setup["engine"].update(horizon_days=engine.get("horizon_days", 30),
                               combats_per_day=engine.get("combats_per_day", 3), mode="Normal")
    sides = {}
    for side in SIDES:
        s = sc["sides"][side]
        sides[side] = {"tag": s["tag"], "assume_technologies": tagged(list(s.get("assume_technologies", [])),
                                                                      "APPROXIMATED", "user assertion"),
                       "wings": []}
        for w in wings[side]:
            keys = ("planes", "mission_efficiency", "enemy_detection", "combat_damage_modifier")
            keys += CAMPAIGN_ONLY if etype == "campaign" else ()
            inputs = {k: w[k] for k in keys}
            inputs["modifiers"] = asdict(w["modifiers"])
            sides[side]["wings"].append({
                "name": w["name"],
                "design": tagged(w["info"], "APPROXIMATED", "which design is flown is a user choice"),
                "aircraft": tagged(asdict(w["aircraft"]), "SOURCE_DERIVED",
                                   f"certified Air Designer {mission!r} mission-view stats, renamed per stat_map"),
                "inputs": tagged(inputs, "APPROXIMATED", "user inputs and schema defaults"),
            })
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "name": sc.get("name"), "date": sc["date"], "mission": tagged(mission, "APPROXIMATED", "user choice"),
        "enabled_dlcs": tagged(sc.get("dlc", SPEC["top"]["dlc"]["default"]), "APPROXIMATED", "user assumption"),
        "stat_map": tagged(am.STAT_MAP, "SOURCE_DERIVED", "simulator field <- designer stat; renames only"),
        "setup": tagged(setup, "APPROXIMATED", "user inputs and schema defaults"),
        "sides": sides, "simulator": sreport,
        "engagements": tagged(fights, "APPROXIMATED", SIM_NOTE),
        "outcome_note": tagged(OUTCOME_NOTE, "APPROXIMATED", SIM_NOTE),
        "trajectory": tagged(trajectory, "APPROXIMATED", "one row per engagement and campaign day (empty for one "
                             "combat); " + SIM_NOTE),
        "unresolved": [tagged(u, "UNRESOLVED") for u in UNRESOLVED_ALWAYS],
    }


def _fmt(v):
    return "n/a" if v is None else f"{v:.3f}"


def _rows(rep):
    """One flat row per engagement, read from the JSON report."""
    campaign = rep["setup"]["value"]["engine"]["type"] == "campaign"
    for f in rep["engagements"]["value"]:
        r, p = f["result"], f["planes"]
        head = [f["mine_wing"], f["enemy_wing"], f"{p['mine']} / {p['enemy']}", bg.cell(f)]
        if campaign:
            yield head + [f"{r['a_remaining']:.1f} / {r['b_remaining']:.1f}",
                          f"{r['a_ic_lost']:.1f} / {r['b_ic_lost']:.1f}", _fmt(r["a_kill_loss_ratio"]),
                          _fmt(r["a_ic_exchange_ratio"])]
        else:
            yield head + [f"{r['a_losses_per_combat']:.3f} / {r['b_losses_per_combat']:.3f}",
                          _fmt(r["kill_loss_ratio_a"]), _fmt(r["ic_exchange_a"])]


def _columns(rep):
    if rep["setup"]["value"]["engine"]["type"] == "campaign":
        return ["mine", "enemy", "planes", "IC ratio", "remaining", "IC lost", "kill/loss", "IC exchange"]
    return ["mine", "enemy", "planes", "IC ratio", "losses per combat", "kill/loss", "IC exchange"]


def _wing_lines(rep):
    for side in SIDES:
        for w in rep["sides"][side]["wings"]:
            a, i = w["aircraft"]["value"], w["inputs"]["value"]
            yield (f"{side} {rep['sides'][side]['tag']} '{w['name']}': {a['design_id'].split(':', 1)[1]} "
                   f"atk={a['air_attack']} def={a['air_defence']} agi={a['agility']} spd={a['max_speed']} "
                   f"IC={a['ic_cost']}; efficiency {i['mission_efficiency']}, detection {i['enemy_detection']}")


def _head(rep):
    st = rep["setup"]["value"]
    e = st["engine"]
    run = "one expected-value combat" if e["type"] == "combat" else \
        f"campaign of {e['horizon_days']} days, {e['combats_per_day']} combats/day"
    return f"mission {rep['mission']['value']}, sizing {st['sizing']['mode']}, {run}"


OUTCOME_COLUMNS = ("engagement", "side", "planes", "remaining", "combat losses", "reinforcements", "IC lost",
                   "kill/loss", "IC exchange")


def _outcome_rows(rep):
    for f in rep["engagements"]["value"]:
        for side in SIDES:
            o = f["outcomes"][side]
            yield [f"{f['mine_wing']} vs {f['enemy_wing']}", side, str(o["planes"])] + [
                f"{o[k]:.1f}" for k in ("remaining", "combat_losses", "reinforcements_received", "ic_lost")
            ] + [_fmt(o["kill_loss_ratio"]), _fmt(o["ic_exchange_ratio"])]


def _day_table(rep):
    header = ["engagement", "day"] + [f"{side} {field.replace('_', ' ')}" for side in SIDES for field in DAY_FIELDS]
    body = [[str(r["engagement"]), str(r["day"])] + [f"{r[c]:.1f}" for c in TRAJECTORY_COLUMNS[4:]]
            for r in rep["trajectory"]["value"]]
    return header, body


def _md_table(header, body):
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)] + [
        "| " + " | ".join(str(c).replace("|", "/") for c in row) + " |" for row in body]


def write_csv(rep, path):
    """The daily trajectory as CSV (campaign engine only)."""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, TRAJECTORY_COLUMNS)
        writer.writeheader()
        writer.writerows(rep["trajectory"]["value"])


def render_text(rep):
    L = [f"{rep['classification']} air scenario {rep['name'] or ''} at {rep['date']} (not exactness evidence; "
         f"schema {rep['schema']})", f"  setup [APPROXIMATED]: {_head(rep)}"]
    L += [f"  {x}" for x in _wing_lines(rep)]
    cols = _columns(rep)
    for row in _rows(rep):
        L.append(f"  {row[0]} vs {row[1]} [APPROXIMATED]: "
                 + "; ".join(f"{c} {v}" for c, v in zip(cols[2:], row[2:])))
    L += ["  Outcome per side:", "  " + " | ".join(OUTCOME_COLUMNS)]
    L += ["  " + " | ".join(row) for row in _outcome_rows(rep)]
    if rep["trajectory"]["value"]:
        header, body = _day_table(rep)
        L += ["  Daily trajectory:", "  " + " | ".join(header)] + ["  " + " | ".join(row) for row in body]
    L += [f"  {x}" for x in rf.lines(rep, RESEARCH_COLUMNS)]
    L += [f"  [UNRESOLVED] {u['value']}" for u in rep["unresolved"]]
    return "\n".join(L)


def render_markdown(rep):
    cols = _columns(rep)
    L = [f"# {rep['name'] or 'Air scenario'} ({rep['date']})", "",
         f"{rep['classification']}: not exactness evidence.", "", f"Setup: {_head(rep)}.", "", "## Wings", ""]
    L += [f"- {x}" for x in _wing_lines(rep)]
    L += ["", "## Engagements (mine / enemy; ratios from your side)", "",
          "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    L += ["| " + " | ".join(row) + " |" for row in _rows(rep)]
    L += ["", "## Outcome per side", ""] + _md_table(OUTCOME_COLUMNS, _outcome_rows(rep))
    if rep["trajectory"]["value"]:
        L += ["", "## Daily trajectory", ""] + _md_table(*_day_table(rep))
    if rf.KEY in rep:
        L += ["", "## Research schedule", ""] + [f"- {x}" for x in rf.lines(rep, RESEARCH_COLUMNS)]
    L += ["", "## Not modelled", ""] + [f"- {u['value']}" for u in rep["unresolved"]]
    return "\n".join(L)


def example_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_scenario(arg):
    """Scenario object from a file path or a bundled example name."""
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise AirLabError(f"scenario {arg!r} not found (file or example name; examples: {example_names()})")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AirLabError(f"scenario {arg!r} is not valid JSON: {exc}") from exc


def main(argv=None):
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.tech_at_date import TechAtDateError
    ap = argparse.ArgumentParser(description="Air Combat Laboratory: run a scenario file in the certified Air Combat "
                                             "Simulator (PLANNING_APPROXIMATION)")
    ap.add_argument("scenario", nargs="?", help="scenario JSON file or bundled example name")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="text")
    ap.add_argument("--list-examples", action="store_true")
    ap.add_argument("--csv", default=None, help="also write the daily trajectory (or batch rows) to this CSV file")
    ap.add_argument("--batch", default=None, help="batch JSON file or bundled batch name (see --list-batches)")
    ap.add_argument("--list-batches", action="store_true")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    from tools.approx import air_lab_batch as ab
    try:
        if a.list_batches:
            print("\n".join(ab.batch_names()))
            return 0
        if a.batch:
            if a.scenario:
                raise AirLabError("give a scenario or --batch, not both")
            return ab.run_cli(a.batch, a.format, a.csv, a.zip)
        if a.list_examples:
            print("\n".join(example_names()))
            return 0
        if not a.scenario:
            raise AirLabError("give a scenario file or example name")
        scenario = validate_scenario(load_scenario(a.scenario))
        if a.csv and scenario.get("engine", {}).get("type", "combat") != "campaign":
            raise AirLabError("--csv writes daily trajectories and needs engine.type 'campaign'")
        with open_pinned(a.zip) as zf:
            local = Path(a.scenario)
            rep = build_report(zf, scenario, local.parent if local.is_file() else EXAMPLES_DIR)
        if a.csv:
            try:
                write_csv(rep, a.csv)
            except OSError as exc:
                raise AirLabError(f"cannot write --csv {a.csv}: {exc}") from exc
    except (am.AirMatchupError, DesignerBridgeError, TechAtDateError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "result": "UNRESOLVED",
                          "error": str(exc)}))
        return 2
    render = {"json": lambda r: json.dumps(r, indent=1, default=str), "text": render_text,
              "markdown": render_markdown}
    print(render[a.format](rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
