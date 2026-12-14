"""Air matchup with the certified Air Combat Simulator (PLANNING_APPROXIMATION, X036).

Against the expected enemy (air): your best air design at your date versus an enemy tag's best design
at the same date, fought by the certified Air Combat Simulator v2.7 fighter kernel.

Pipeline:
  1. technology sets for both tags at the date from ``tools.approx.tech_at_date`` (X013), plus any
     user-asserted technologies per side (APPROXIMATED, listed);
  2. each side's designs from ``tools.approx.air_designs`` (X019: certified Air Designer v0.8 through the
     byte-verified bridge, Pareto-pruned and ranked by a named objective); the design at ``--rank``
     (default 1) is used per side;
  3. the designer's mission-view stats for the chosen mission (``air_superiority`` or ``interception``)
     are mapped field-for-field into the simulator's ``AircraftStats``;
  4. the certified simulator, reconstructed byte-verified and imported unmodified through
     ``tools.approx.designer_bridge`` (``air_combat``), runs: one expected-value combat at the chosen wing
     sizes (``simulate_combat``), the equal-IC comparison at your wing's IC (``compare_equal_ic``) and,
     with ``--days``, its sequential campaign (``simulate_campaign``). Nothing here recomputes a formula.

Value tags:
  * design stats: SOURCE_DERIVED (certified Air Designer outputs);
  * the stat mapping designer -> simulator: SOURCE_DERIVED field renames (named in the report);
  * technology availability, which design each side builds (rank by a named objective; AI design choice
    is UNRESOLVED), wing sizes, mission efficiency, detection, campaign horizon and combats/day:
    APPROXIMATED and printed;
  * outcome metrics: APPROXIMATED - exact outputs of the certified simulator on an APPROXIMATED setup;
  * missions the fighter kernel does not cover (CAS, naval strike, bombing), range/geography, weather,
    radar, aces, doctrines, MIO and country modifiers: UNRESOLVED (not applied; unsupported missions
    fail closed, exit 2).

Never writes to or feeds back into certified v0.89, frozen designers/simulators, exact owners, evidence
or audits; never exactness evidence. Nothing here is specific to a country.

CLI:  python -m tools.approx.air_matchup --tag <TAG> --enemy <TAG> --date <YYYY.M.D>
          [--mission air_superiority|interception] [--designer-mission fighter|heavy] [--objective STAT]
          [--rank 1] [--limit K] [--planes 100] [--enemy-planes N]
          [--efficiency 1.0] [--enemy-efficiency 1.0] [--detection 1.0] [--enemy-detection 1.0]
          [--days 0] [--combats-per-day 3]
          [--assume-technologies ID ...] [--enemy-assume-technologies ID ...] [--dlc NAME ...]
          [--start 1936.1.1] [--format json|text]
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict

from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "air_matchup/1"
SIM_MISSIONS = ("air_superiority", "interception")
DESIGNER_MISSIONS = ("fighter", "heavy")
DEFAULT_LIMIT = 20_000  # per airframe, as air_designs.DEFAULT_LIMIT: a smaller bound ranks only a biased prefix
SIM_NOTE = "exact output of the certified Air Combat Simulator v2.7 on the APPROXIMATED setup"
# simulator AircraftStats field <- designer mission-view stat (renames only; no arithmetic)
STAT_MAP = {
    "ic_cost": "build_cost_ic", "air_attack": "air_attack", "air_defence": "air_defence",
    "agility": "air_agility", "max_speed": "maximum_speed", "range_km": "air_range",
    "reliability": "reliability", "air_superiority": "air_superiority", "fuel_use": "fuel_consumption",
    "air_ground_attack": "air_ground_attack",
}
UNRESOLVED_ALWAYS = (
    "range, airbase geography and strategic-region coverage are not applied (mission efficiency is a user input)",
    "radar, weather, night, accidents/reliability attrition and carrier combat are not applied",
    "aces, air doctrines, MIO/design-company, country and idea modifiers are not applied",
    "which design the enemy AI actually builds is unknown; the enemy's top-ranked design is an assumption",
    "conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them with "
    "--assume-technologies / --enemy-assume-technologies if wanted",
)


class AirMatchupError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def _sim():
    from tools.approx.designer_bridge import load_simulator
    return load_simulator("air_combat")


def aircraft_stats(sim, row, mission, label):
    """Map one air_designs row's ``mission`` view into the simulator's AircraftStats (renames only)."""
    if mission not in SIM_MISSIONS:
        raise AirMatchupError(f"mission {mission!r} is UNRESOLVED: the certified fighter kernel covers "
                              f"{list(SIM_MISSIONS)} only; no substitute mission is used")
    view = (row.get("mission_stats") or {}).get(mission)
    if not view:
        raise AirMatchupError(f"{label} design {row.get('design_id')} has no {mission!r} mission view (UNRESOLVED)")
    missing = [s for s in STAT_MAP.values() if s not in view]
    if missing:
        raise AirMatchupError(f"{label} design {row.get('design_id')} lacks stats {missing} (UNRESOLVED)")
    kw = {f: float(view[s]) for f, s in STAT_MAP.items()}
    ac = sim.AircraftStats(design_id=f"{label}:{row['design_id']}", name=str(row["design_id"]),
                           role=row.get("resolved_role") or "fighter", **kw)
    try:
        ac.validate()
    except sim.AirCombatError as exc:
        raise AirMatchupError(f"{label} design rejected by the simulator: {exc}") from exc
    return ac


def _check_setup(planes, enemy_planes, eff, enemy_eff, det, enemy_det, days, cpd):
    for name, v in (("--planes", planes), ("--enemy-planes", enemy_planes)):
        if not isinstance(v, int) or isinstance(v, bool) or v < 1:
            raise AirMatchupError(f"{name} must be a positive whole number")
    for name, v in (("--efficiency", eff), ("--enemy-efficiency", enemy_eff), ("--detection", det),
                    ("--enemy-detection", enemy_det)):
        if not 0.0 <= v <= 1.0:
            raise AirMatchupError(f"{name} must be within [0, 1]")
    if not isinstance(days, int) or not 0 <= days <= 180:
        raise AirMatchupError("--days must be a whole number from 0 to 180")
    if not isinstance(cpd, int) or not 0 <= cpd <= 8:
        raise AirMatchupError("--combats-per-day must be a whole number from 0 to 8")


def run_matchup(sim, mine, enemy, planes=100, enemy_planes=None, eff=1.0, enemy_eff=1.0, det=1.0,
                enemy_det=1.0, days=0, cpd=3):
    """Run the certified simulator on two AircraftStats. Side A is always 'mine'."""
    enemy_planes = planes if enemy_planes is None else enemy_planes
    _check_setup(planes, enemy_planes, eff, enemy_eff, det, enemy_det, days, cpd)
    a = sim.AirWing(aircraft=mine, planes=planes, mission_efficiency=eff, enemy_detection=det)
    b = sim.AirWing(aircraft=enemy, planes=enemy_planes, mission_efficiency=enemy_eff, enemy_detection=enemy_det)
    out = {"combat": sim.simulate_combat(a, b).to_dict(),
           "equal_ic": asdict(sim.compare_equal_ic(mine, enemy, budget_per_side=planes * mine.ic_cost,
                                                   mission_efficiency_a=eff, mission_efficiency_b=enemy_eff,
                                                   detection_a=det, detection_b=enemy_det))}
    if days:
        scen = sim.AirCampaignScenario(
            side_a=sim.AirCampaignSide(aircraft=mine, starting_planes=planes, mission_efficiency=eff, enemy_detection=det),
            side_b=sim.AirCampaignSide(aircraft=enemy, starting_planes=enemy_planes, mission_efficiency=enemy_eff,
                                       enemy_detection=enemy_det),
            horizon_days=days, combats_per_day=cpd)
        out["campaign"] = {k: v for k, v in sim.simulate_campaign(scen, include_history=False).to_dict().items()
                           if k != "days"}
    return out


def summary(res):
    c = res["combat"]
    s = {"my_losses_per_combat": c["a_losses_per_combat"], "enemy_losses_per_combat": c["b_losses_per_combat"],
         "kill_loss_ratio": c["kill_loss_ratio_a"], "ic_exchange": c["ic_exchange_a"],
         "no_engagement": c["no_engagement"],
         "equal_ic": {"my_planes": res["equal_ic"]["side_a_planes"], "enemy_planes": res["equal_ic"]["side_b_planes"],
                      "kill_loss_ratio": res["equal_ic"]["combat"]["kill_loss_ratio_a"],
                      "ic_exchange": res["equal_ic"]["combat"]["ic_exchange_a"]}}
    if "campaign" in res:
        k = res["campaign"]
        s["campaign"] = {"my_remaining": k["a_remaining"], "enemy_remaining": k["b_remaining"],
                         "my_ic_lost": k["a_ic_lost"], "enemy_ic_lost": k["b_ic_lost"],
                         "kill_loss_ratio": k["a_kill_loss_ratio"], "ic_exchange": k["a_ic_exchange_ratio"]}
    return s


def _pick(sec, rank, label):
    rows = sec["designs"]
    if len(rows) < rank:
        raise AirMatchupError(f"{label}: no design at rank {rank} ({len(rows)} listed; UNRESOLVED)")
    return rows[rank - 1]


def build_report(zf, tag, enemy, date, mission="air_superiority", designer_mission="fighter", objective=None,
                 rank=1, limit=DEFAULT_LIMIT, planes=100, enemy_planes=None, eff=1.0, enemy_eff=1.0, det=1.0,
                 enemy_det=1.0, days=0, cpd=3, assume=(), enemy_assume=(), dlcs=None, start="1936.1.1"):
    from tools.approx import air_designs as ad
    if mission not in SIM_MISSIONS:
        aircraft_stats(None, {}, mission, "mine")  # raises before the slow schedule
    if designer_mission not in DESIGNER_MISSIONS:
        raise AirMatchupError(f"--designer-mission must be one of {list(DESIGNER_MISSIONS)}")
    if not isinstance(rank, int) or rank < 1:
        raise AirMatchupError("--rank must be a positive integer")
    _check_setup(planes, planes if enemy_planes is None else enemy_planes, eff, enemy_eff, det, enemy_det, days, cpd)
    dlcs = ad.DEFAULT_DLCS if dlcs is None else tuple(dlcs)
    sim, sreport = _sim()
    sides = {}
    for label, t, asm in (("mine", tag, assume), ("enemy", enemy, enemy_assume)):
        try:
            rep = ad.build_report(zf, t, date, designer_mission, objective or ad.MISSIONS[designer_mission][2], rank, limit, (), asm, dlcs, start)
        except ad.AirDesignsError as exc:
            raise AirMatchupError(f"{label} ({t}): {exc}") from exc
        row = _pick(rep, rank, f"{label} ({t})")
        sides[label] = {"tag": rep["tag"], "report": rep, "row": row,
                        "aircraft": aircraft_stats(sim, row, mission, label)}
    res = run_matchup(sim, sides["mine"]["aircraft"], sides["enemy"]["aircraft"], planes, enemy_planes, eff,
                      enemy_eff, det, enemy_det, days, cpd)
    en = planes if enemy_planes is None else enemy_planes
    out_sides = {}
    for label, s in sides.items():
        rep, row = s["report"], s["row"]
        out_sides[label] = {
            "tag": s["tag"],
            "technologies": tagged(len(rep["technologies"]["value"]), "APPROXIMATED", "count of tech_at_date (X013) set"),
            "assumed_technologies": rep["assumed_technologies"],
            "design": tagged({"design_id": row["design_id"], "design": row["design"], "rank": rank,
                              "objective": rep["objective"]["value"], "pareto_size": rep["pareto_size"],
                              "stopped_by_limit": rep["search_bounds"]["value"]["stopped_by_limit"]},
                             "APPROXIMATED", "which design is built: rank by a named objective, not AI behaviour"),
            "simulator_aircraft": tagged(asdict(s["aircraft"]), "SOURCE_DERIVED",
                                         f"certified Air Designer {mission!r} mission-view stats, renamed per stat_map"),
        }
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "date": date, "mission": tagged(mission, "APPROXIMATED", "user choice; fighter-v-fighter kernel"),
        "designer_mission": tagged(designer_mission, "APPROXIMATED", "air_designs mission used to generate designs"),
        "enabled_dlcs": tagged(list(dlcs), "APPROXIMATED", "user assumption (default By Blood Alone)"),
        "stat_map": tagged(STAT_MAP, "SOURCE_DERIVED", "simulator field <- designer stat; renames only"),
        "setup": tagged({"planes": {"mine": planes, "enemy": en}, "mission_efficiency": {"mine": eff, "enemy": enemy_eff},
                         "enemy_detection": {"mine": det, "enemy": enemy_det},
                         "equal_ic_budget": planes * sides["mine"]["aircraft"].ic_cost,
                         "campaign": {"days": days, "combats_per_day": cpd} if days else None, "mode": "Normal"},
                        "APPROXIMATED", "user inputs / defaults; no geography, radar or weather"),
        "sides": out_sides,
        "simulator": sreport,
        "results": tagged(res, "APPROXIMATED", SIM_NOTE),
        "summary": tagged(summary(res), "APPROXIMATED", SIM_NOTE + "; from your side"),
        "unresolved": [tagged(u, "UNRESOLVED") for u in UNRESOLVED_ALWAYS],
    }


def render_text(rep):
    s, st = rep["summary"]["value"], rep["setup"]["value"]
    L = [f"{rep['classification']} air matchup {rep['sides']['mine']['tag']} vs {rep['sides']['enemy']['tag']} "
         f"at {rep['date']} ({rep['mission']['value']}; not exactness evidence; schema {rep['schema']})"]
    for label in ("mine", "enemy"):
        d, a = rep["sides"][label]["design"]["value"], rep["sides"][label]["simulator_aircraft"]["value"]
        L.append(f"  {label}: {d['design_id']} atk={a['air_attack']} def={a['air_defence']} agi={a['agility']} "
                 f"spd={a['max_speed']} IC={a['ic_cost']} [stats SOURCE_DERIVED; design choice APPROXIMATED]")
    L.append(f"  setup [APPROXIMATED]: planes {st['planes']}, efficiency {st['mission_efficiency']}, "
             f"detection {st['enemy_detection']}")
    L.append(f"  one combat [APPROXIMATED]: my losses {s['my_losses_per_combat']:.4f}, enemy losses "
             f"{s['enemy_losses_per_combat']:.4f}, K/L {s['kill_loss_ratio']}, IC exchange {s['ic_exchange']}")
    e = s["equal_ic"]
    L.append(f"  equal IC [APPROXIMATED]: {e['my_planes']} vs {e['enemy_planes']} planes, K/L {e['kill_loss_ratio']}, "
             f"IC exchange {e['ic_exchange']}")
    if "campaign" in s:
        c = s["campaign"]
        L.append(f"  campaign [APPROXIMATED]: remaining {c['my_remaining']:.1f} vs {c['enemy_remaining']:.1f}, "
                 f"IC lost {c['my_ic_lost']:.1f} vs {c['enemy_ic_lost']:.1f}")
    for u in rep["unresolved"]:
        L.append(f"  [{u['status']}] {u['value']}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Air matchup with the certified Air Combat Simulator (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--enemy", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--mission", default="air_superiority")
    ap.add_argument("--designer-mission", default="fighter")
    ap.add_argument("--objective", default=None)
    ap.add_argument("--rank", type=int, default=1)
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    ap.add_argument("--planes", type=int, default=100)
    ap.add_argument("--enemy-planes", type=int, default=None)
    ap.add_argument("--efficiency", type=float, default=1.0)
    ap.add_argument("--enemy-efficiency", type=float, default=1.0)
    ap.add_argument("--detection", type=float, default=1.0)
    ap.add_argument("--enemy-detection", type=float, default=1.0)
    ap.add_argument("--days", type=int, default=0)
    ap.add_argument("--combats-per-day", type=int, default=3)
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--enemy-assume-technologies", nargs="*", default=[])
    ap.add_argument("--dlc", nargs="*", default=None)
    ap.add_argument("--start", default="1936.1.1")
    ap.add_argument("--format", choices=("json", "text"), default="json")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.tech_at_date import TechAtDateError
    try:
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.enemy, a.date, a.mission, a.designer_mission, a.objective, a.rank,
                               a.limit, a.planes, a.enemy_planes, a.efficiency, a.enemy_efficiency, a.detection,
                               a.enemy_detection, a.days, a.combats_per_day, a.assume_technologies,
                               a.enemy_assume_technologies, a.dlc, a.start)
    except (AirMatchupError, DesignerBridgeError, TechAtDateError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED",
                          "tag": "UNRESOLVED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
