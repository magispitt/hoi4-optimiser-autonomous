"""Naval matchup with the certified Naval Combat Simulator (PLANNING_APPROXIMATION, X037).

Against the expected enemy (naval): a fleet built from your ship designs at your date versus an enemy
tag's fleet at the same date, fought by the certified Naval Combat Simulator v2.2 (0-72 h workbook timeline).

Pipeline:
  1. technology sets for both tags at the date from ``tools.approx.tech_at_date`` (X013), plus any
     user-asserted technologies per side (APPROXIMATED, listed);
  2. for every hull in a side's fleet composition, that side's designs from ``tools.approx.ship_designs``
     (X020: certified Ship Designer v0.5 through the byte-verified bridge, Pareto-pruned, class-resolved and
     ranked by the hull's named objective); the design at ``--rank`` (default 1) is used;
  3. each chosen design is converted by the certified Ship Designer's **own** naval-combat adapter
     (``adapt_ship_stat_result`` -> ``to_simulator_ship_stats``, which also checks the simulator source
     sha256 it is locked to); nothing here maps or recomputes a stat;
  4. the certified simulator, reconstructed byte-verified and imported unmodified through
     ``tools.approx.designer_bridge`` (``naval_combat``), runs ``simulate_battle`` with fleet A = yours.

Value tags:
  * design stats and the designer -> simulator conversion: SOURCE_DERIVED (certified designer + adapter);
  * technology availability, which design each side builds (rank by a named objective; AI design choice
    is UNRESOLVED), fleet composition (user input, or the labelled default: the enemy mirrors yours),
    battle duration, weather and night fraction: APPROXIMATED and printed;
  * outcome metrics: APPROXIMATED - exact outputs of the certified simulator on an APPROXIMATED setup;
  * AI fleet behaviour, target choice, retreat, doctrines, admirals, MIO/refits, country/idea modifiers,
    carrier air wings and naval-supremacy/geography: UNRESOLVED (not applied).

Never writes to or feeds back into certified v0.89, frozen designers/simulators, exact owners, evidence
or audits; never exactness evidence. Nothing here is specific to a country.

CLI:  python -m tools.approx.naval_matchup --tag <TAG> --enemy <TAG> --date <YYYY.M.D>
          --fleet '{"destroyer": 12, "light_cruiser": 4}' [--enemy-fleet JSON]
          [--rank 1] [--limit K] [--max-hulls H] [--hours 72] [--weather 1.0] [--night 0.0]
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

SCHEMA = "naval_matchup/1"
DEFAULT_LIMIT = 50
DEFAULT_MAX_HULLS = 1
MAX_SHIPS_PER_HULL = 500
SIM_NOTE = "exact output of the certified Naval Combat Simulator v2.2 on the APPROXIMATED setup"
UNRESOLVED_ALWAYS = (
    "AI fleet behaviour, target choice, retreat/reinforcement and mission assignment are not modelled "
    "(the simulator's expected-value workbook timeline is used)",
    "doctrines, admirals, MIO/refits, country and idea modifiers are not applied (side settings neutral)",
    "carrier air wings, naval supremacy, strategic-region geography and spotting are not applied",
    "which designs the enemy actually builds and its fleet composition are unknown; the enemy's top-ranked "
    "design per hull and the stated composition are assumptions",
    "conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them with "
    "--assume-technologies / --enemy-assume-technologies if wanted",
)


class NavalMatchupError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def _sim():
    from tools.approx.designer_bridge import load_simulator
    return load_simulator("naval_combat")


def parse_fleet(spec, label):
    """Fleet composition {hull: ships}; hulls are ship_designs.HULLS keys."""
    from tools.approx.ship_designs import HULLS
    if isinstance(spec, str):
        try:
            spec = json.loads(spec)
        except json.JSONDecodeError as exc:
            raise NavalMatchupError(f"{label} fleet is not valid JSON: {exc}") from exc
    if not isinstance(spec, dict) or not spec:
        raise NavalMatchupError(f"{label} fleet must be a non-empty object {{hull: ships}}")
    out = {}
    for hull, n in spec.items():
        if hull not in HULLS:
            raise NavalMatchupError(f"{label} fleet hull {hull!r} is UNRESOLVED: supported {sorted(HULLS)}")
        if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= MAX_SHIPS_PER_HULL:
            raise NavalMatchupError(f"{label} fleet {hull}: ship count must be a whole number 1..{MAX_SHIPS_PER_HULL}")
        out[hull] = n
    return out


def ship_stats(ship, sim, row, label):
    """The certified Ship Designer's own adapter: designer stat result -> simulator ShipStats."""
    res = row.get("stat_result")
    if res is None:
        raise NavalMatchupError(f"{label} design {row.get('design_id')} has no designer stat result (UNRESOLVED)")
    try:
        spec = ship.adapt_ship_stat_result(res)
        return spec.to_simulator_ship_stats(sim, require_exact_source=True), spec
    except (ship.ShipCombatAdapterError, sim.NavalCombatError) as exc:
        raise NavalMatchupError(f"{label} design {row.get('design_id')} rejected by the adapter/simulator: {exc}") from exc


def battle_settings(sim, hours=72, weather=1.0, night=0.0):
    try:
        st = sim.BattleSettings(duration_hours=hours, weather_naval_hit_factor=weather, night_combat_fraction=night)
        st.validate()
    except (sim.NavalCombatError, TypeError) as exc:
        raise NavalMatchupError(f"battle setup rejected by the simulator: {exc}") from exc
    return st


def run_matchup(sim, mine, enemy, hours=72, weather=1.0, night=0.0):
    """Run the certified simulator. ``mine``/``enemy``: sequences of (ShipStats, quantity); fleet A = mine."""
    st = battle_settings(sim, hours, weather, night)
    fa = tuple(sim.FleetEntry(s, q) for s, q in mine)
    fb = tuple(sim.FleetEntry(s, q) for s, q in enemy)
    try:
        return sim.simulate_battle(fa, fb, st)
    except sim.NavalCombatError as exc:
        raise NavalMatchupError(f"simulator rejected the battle: {exc}") from exc


def summary(result):
    """Outcome metrics from your side (fleet A), read off the simulator's timeline."""
    h0, hN = result.timeline[0], result.final
    my_lost, en_lost = h0.a_total_hp - hN.a_total_hp, h0.b_total_hp - hN.b_total_hp
    my_ic, en_ic = hN.a_ic_equivalent_str_damage, hN.b_ic_equivalent_str_damage
    return {
        "hours": hN.hour,
        "my_hp": {"start": h0.a_total_hp, "end": hN.a_total_hp, "lost_fraction": my_lost / h0.a_total_hp if h0.a_total_hp else None},
        "enemy_hp": {"start": h0.b_total_hp, "end": hN.b_total_hp, "lost_fraction": en_lost / h0.b_total_hp if h0.b_total_hp else None},
        "my_full_hp_ship_equivalents": {"start": h0.a_full_hp_ship_equivalents, "end": hN.a_full_hp_ship_equivalents},
        "enemy_full_hp_ship_equivalents": {"start": h0.b_full_hp_ship_equivalents, "end": hN.b_full_hp_ship_equivalents},
        "my_ic_equivalent_damage_taken": my_ic, "enemy_ic_equivalent_damage_taken": en_ic,
        "ic_exchange": (en_ic / my_ic) if my_ic else None,
    }


def side_fleet(zf, tag, date, fleet, rank, limit, max_hulls, assume, dlcs, start, ship, sim, label):
    from tools.approx import ship_designs as sd
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    try:
        tr = tech_report(zf, tag, date, (), start)
    except TechAtDateError as exc:
        raise NavalMatchupError(f"{label} ({tag}): {exc}") from exc
    techs = list(tr["technologies"]["value"])
    assumed = [t for t in dict.fromkeys(assume) if t not in techs]
    entries, designs = [], {}
    for hull, n in fleet.items():
        sec = sd.designs_for(hull, techs + assumed, dlcs, None, rank, limit, max_hulls, keep_stat_result=True)
        if len(sec["designs"]) < rank:
            raise NavalMatchupError(f"{label} ({tr['tag']}): no {hull} design at rank {rank} "
                                    f"({len(sec['designs'])} listed; UNRESOLVED)")
        row = sec["designs"][rank - 1]
        stats, spec = ship_stats(ship, sim, row, f"{label} {hull}")
        entries.append((stats, n))
        designs[hull] = {
            "ships": n,
            "design": tagged({"design_id": row["design_id"], "hull_id": row["hull_id"], "design": row["design"],
                              "rank": rank, "objective": sec["objective"]["value"],
                              "search_bounds": sec["search_bounds"]["value"]},
                             "APPROXIMATED", "which design is built: rank by a named objective, not AI behaviour"),
            "simulator_ship": tagged(asdict(stats), "SOURCE_DERIVED",
                                     "certified Ship Designer v0.5 stats via its own naval-combat adapter"),
            "adapter_warnings": list(spec.warnings),
        }
    return {"tag": tr["tag"],
            "technologies": tagged(len(techs), "APPROXIMATED", "count of tech_at_date (X013) set"),
            "assumed_technologies": tagged(assumed, "APPROXIMATED", "user-asserted, not derived") if assumed else None,
            "fleet": designs}, entries


def build_report(zf, tag, enemy, date, fleet, enemy_fleet=None, rank=1, limit=DEFAULT_LIMIT,
                 max_hulls=DEFAULT_MAX_HULLS, hours=72, weather=1.0, night=0.0, assume=(), enemy_assume=(),
                 dlcs=None, start="1936.1.1"):
    from tools.approx import ship_designs as sd
    from tools.approx.designer_bridge import load_designer
    mine_fleet = parse_fleet(fleet, "your")
    mirrored = enemy_fleet is None
    en_fleet = dict(mine_fleet) if mirrored else parse_fleet(enemy_fleet, "enemy")
    for name, v in (("--rank", rank), ("--limit", limit), ("--max-hulls", max_hulls)):
        if not isinstance(v, int) or isinstance(v, bool) or v < 1:
            raise NavalMatchupError(f"{name} must be a positive integer")
    dlcs = sd.DEFAULT_DLCS if dlcs is None else tuple(dlcs)
    sim, sreport = _sim()
    battle_settings(sim, hours, weather, night)  # fail closed before the design searches
    ship, _ = load_designer("ship")
    sides, entries = {}, {}
    for label, t, fl, asm in (("mine", tag, mine_fleet, assume), ("enemy", enemy, en_fleet, enemy_assume)):
        sides[label], entries[label] = side_fleet(zf, t, date, fl, rank, limit, max_hulls, asm, dlcs, start,
                                                  ship, sim, label)
    result = run_matchup(sim, entries["mine"], entries["enemy"], hours, weather, night)
    res = result.to_dict()
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "date": date,
        "enabled_dlcs": tagged(list(dlcs), "APPROXIMATED", "user assumption (default Man the Guns)"),
        "setup": tagged({"fleet": {"mine": mine_fleet, "enemy": en_fleet},
                         "enemy_fleet_source": "default: mirrors your composition" if mirrored else "user input",
                         "duration_hours": hours, "weather_naval_hit_factor": weather,
                         "night_combat_fraction": night, "side_settings": "simulator defaults (neutral)"},
                        "APPROXIMATED", "user inputs / labelled defaults; fleet A = yours"),
        "sides": sides,
        "simulator": sreport,
        "results": tagged({"final": res["timeline"][-1], "hour_0": res["timeline"][0],
                           "model_status": res["model_status"],
                           "workbook_formula_sha256": res["workbook_formula_sha256"]}, "APPROXIMATED", SIM_NOTE),
        "summary": tagged(summary(result), "APPROXIMATED", SIM_NOTE + "; from your side"),
        "unresolved": [tagged(u, "UNRESOLVED") for u in UNRESOLVED_ALWAYS],
    }


def render_text(rep):
    s, st = rep["summary"]["value"], rep["setup"]["value"]
    L = [f"{rep['classification']} naval matchup {rep['sides']['mine']['tag']} vs {rep['sides']['enemy']['tag']} "
         f"at {rep['date']} (not exactness evidence; schema {rep['schema']})"]
    for label in ("mine", "enemy"):
        for hull, f in rep["sides"][label]["fleet"].items():
            d, sh = f["design"]["value"], f["simulator_ship"]["value"]
            L.append(f"  {label}: {f['ships']} x {hull} {d['hull_id']} {d['design_id']} hp={sh['max_hp']} "
                     f"la={sh['light_attack']} ha={sh['heavy_attack']} torp={sh['torpedo_attack']} "
                     f"armor={sh['armor']} IC={sh['ic_cost']} [stats SOURCE_DERIVED; design choice APPROXIMATED]")
    L.append(f"  setup [APPROXIMATED]: {st['duration_hours']} h, weather {st['weather_naval_hit_factor']}, "
             f"night {st['night_combat_fraction']}; enemy fleet {st['enemy_fleet_source']}")
    L.append(f"  after {s['hours']} h [APPROXIMATED]: my HP lost {s['my_hp']['lost_fraction']:.4f}, enemy HP lost "
             f"{s['enemy_hp']['lost_fraction']:.4f}; IC-equivalent damage taken {s['my_ic_equivalent_damage_taken']:.1f}"
             f" vs {s['enemy_ic_equivalent_damage_taken']:.1f} (IC exchange {s['ic_exchange']})")
    for u in rep["unresolved"]:
        L.append(f"  [{u['status']}] {u['value']}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Naval matchup with the certified Naval Combat Simulator (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--enemy", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--fleet", required=True, help='JSON {hull: ships}, e.g. {"destroyer": 12}')
    ap.add_argument("--enemy-fleet", default=None, help="JSON {hull: ships}; default mirrors --fleet (APPROXIMATED)")
    ap.add_argument("--rank", type=int, default=1)
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    ap.add_argument("--max-hulls", type=int, default=DEFAULT_MAX_HULLS)
    ap.add_argument("--hours", type=int, default=72)
    ap.add_argument("--weather", type=float, default=1.0)
    ap.add_argument("--night", type=float, default=0.0)
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--enemy-assume-technologies", nargs="*", default=[])
    ap.add_argument("--dlc", nargs="*", default=None)
    ap.add_argument("--start", default="1936.1.1")
    ap.add_argument("--format", choices=("json", "text"), default="json")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.ship_designs import ShipDesignsError
    from tools.approx.tech_at_date import TechAtDateError
    try:
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.enemy, a.date, a.fleet, a.enemy_fleet, a.rank, a.limit, a.max_hulls,
                               a.hours, a.weather, a.night, a.assume_technologies, a.enemy_assume_technologies,
                               a.dlc, a.start)
    except (NavalMatchupError, DesignerBridgeError, ShipDesignsError, TechAtDateError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED",
                          "tag": "UNRESOLVED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
