

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
import argparse
import hashlib
import json

from hoi4_campaign_orchestrator import ProjectOracleBridge
from hoi4_campaign_orchestrator.model import canonical_json

ROOT = Path(__file__).resolve().parents[1]

SCENARIOS = (
    {
        "scenario_id": "shallow_60km_180h",
        "objective_depth_km": 60.0,
        "horizon_hours": 180.0,
        "exploitation_supply_capacity": 5.0,
        "interpretation": "Shallow objective with ample corridor capacity; both reserves should normally arrive, so arrival time and logistical burden are the relevant differences.",
    },
    {
        "scenario_id": "deep_240km_rapid_180h",
        "objective_depth_km": 240.0,
        "horizon_hours": 180.0,
        "exploitation_supply_capacity": 5.0,
        "interpretation": "Deep time-critical exploitation with ample corridor capacity; mobility can determine whether the objective is reached before the horizon.",
    },
    {
        "scenario_id": "deep_240km_supply3_220h",
        "objective_depth_km": 240.0,
        "horizon_hours": 220.0,
        "exploitation_supply_capacity": 3.0,
        "interpretation": "Deep but less time-critical exploitation under an explicit hard corridor supply-capacity gate; the three-light-armour reserve exceeds the declared capacity.",
    },
)


def run(args) -> dict:
    inputs = json.loads((ROOT / "reference/V016_INPUT_FORCE_STATS_1.19.2.json").read_text(encoding="utf-8"))
    project = ProjectOracleBridge(
        compact_path=args.compact,
        land_adapter_source=args.land_adapter,
        land_combat_source=args.land_combat,
    )
    try:
        L = project.land_combat
        adapter = project.land_adapter
        infantry = adapter.adapt_division_stat_result(
            inputs["infantry_division_stat_result"], name="UK Infantry"
        ).to_simulator_division_stats(L)
        armour = adapter.adapt_division_stat_result(
            inputs["light_armour_division_stat_result"], name="UK Basic-Light Armour"
        ).to_simulator_division_stats(L)
        defender = L.division_stats_from_dict(inputs["reference_defender_simulator_stats"])
        registry = project.registry()

        plans = {
            "eight_infantry": {
                "force_package": {"infantry": 8, "light_armour": 0},
                "breach_groups": [{"stats": asdict(infantry), "quantity": 5}],
                "exploitation_groups": [{"stats": asdict(infantry), "quantity": 3}],
            },
            "five_infantry_three_light_armour": {
                "force_package": {"infantry": 5, "light_armour": 3},
                "breach_groups": [{"stats": asdict(infantry), "quantity": 5}],
                "exploitation_groups": [{"stats": asdict(armour), "quantity": 3}],
            },
        }

        rows = []
        for scenario in SCENARIOS:
            for plan_id, plan in plans.items():
                payload = {
                    "plan_id": plan_id,
                    "breach_groups": plan["breach_groups"],
                    "exploitation_groups": plan["exploitation_groups"],
                    "defender_groups": [{"stats": asdict(defender), "quantity": 1}],
                    "terrain": "Plains",
                    "max_battle_hours": 480,
                    "objective_depth_km": scenario["objective_depth_km"],
                    "horizon_hours": scenario["horizon_hours"],
                    "exploitation_supply_capacity": scenario["exploitation_supply_capacity"],
                    "runs": 128,
                    "seed": 16000,
                }
                ev = registry.evaluate(
                    f"v016-{scenario['scenario_id']}-{plan_id}",
                    "operational",
                    "breakthrough_corridor",
                    payload,
                    {"country": {}, "date": "1939-09-03", "economy": {}, "progression": {}, "markers": {}},
                )
                rows.append(
                    {
                        "scenario_id": scenario["scenario_id"],
                        "scenario_interpretation": scenario["interpretation"],
                        "plan_id": plan_id,
                        "force_package": plan["force_package"],
                        "result": ev.result,
                        "boundaries": [b.to_dict() for b in ev.boundaries],
                    }
                )

        by_scenario = {}
        for scenario in SCENARIOS:
            subset = [x for x in rows if x["scenario_id"] == scenario["scenario_id"]]
            by_scenario[scenario["scenario_id"]] = {
                "objective_depth_km": scenario["objective_depth_km"],
                "horizon_hours": scenario["horizon_hours"],
                "exploitation_supply_capacity": scenario["exploitation_supply_capacity"],
                "plans": {x["plan_id"]: x["result"] for x in subset},
            }

        infantry_results = {x["scenario_id"]: x["result"] for x in rows if x["plan_id"] == "eight_infantry"}
        armour_results = {x["scenario_id"]: x["result"] for x in rows if x["plan_id"] == "five_infantry_three_light_armour"}

        breach_identity = all(
            infantry_results[s]["breach_win_probability"] == armour_results[s]["breach_win_probability"]
            and infantry_results[s]["breach_hours_mean"] == armour_results[s]["breach_hours_mean"]
            and infantry_results[s]["attacker_manpower_loss_mean"] == armour_results[s]["attacker_manpower_loss_mean"]
            and infantry_results[s]["attacker_equipment_ic_loss_mean"] == armour_results[s]["attacker_equipment_ic_loss_mean"]
            for s in infantry_results
        )

        out = {
            "schema_version": 1,
            "game_version": "1.19.2",
            "orchestrator_version": "0.16.0",
            "status": "BOUNDED_OPERATIONAL_BREAKTHROUGH_CORRIDOR_ACCEPTANCE",
            "source_force_packages": {
                "v015_frontier": ["no_armour|no_armour", "starting_light|armour_push"],
                "operational_allocation_rule": "Five infantry divisions form the breach force in both plans; the remaining three divisions are held as an unworn exploitation reserve.",
                "infantry_template_id": inputs["infantry_division_stat_result"]["template_id"],
                "light_armour_template_id": inputs["light_armour_division_stat_result"]["template_id"],
            },
            "scenario_scope": {
                "front_segments": 1,
                "defender": "one frozen 9/1 reference division",
                "terrain": "Plains",
                "enemy_operational_reserves": "not modelled",
                "territorial_control": "objective-arrival proxy only",
                "route_movement_factor": 1.0,
                "supply_semantics": "explicit hard corridor-capacity gate, not full HOI4 logistics",
                "runs_per_plan_scenario": 128,
                "common_seed_start": 16000,
            },
            "breach_force_identity_verified": breach_identity,
            "rows": rows,
            "scenarios": by_scenario,
            "findings": {
                "shallow": {
                    "infantry_success_probability": infantry_results["shallow_60km_180h"]["objective_success_probability"],
                    "armour_success_probability": armour_results["shallow_60km_180h"]["objective_success_probability"],
                    "infantry_mean_success_arrival_hours": infantry_results["shallow_60km_180h"]["arrival_hours_mean_on_success"],
                    "armour_mean_success_arrival_hours": armour_results["shallow_60km_180h"]["arrival_hours_mean_on_success"],
                },
                "deep_time_critical": {
                    "infantry_success_probability": infantry_results["deep_240km_rapid_180h"]["objective_success_probability"],
                    "armour_success_probability": armour_results["deep_240km_rapid_180h"]["objective_success_probability"],
                },
                "deep_supply_constrained": {
                    "infantry_success_probability": infantry_results["deep_240km_supply3_220h"]["objective_success_probability"],
                    "armour_success_probability": armour_results["deep_240km_supply3_220h"]["objective_success_probability"],
                    "infantry_logistics_feasible": infantry_results["deep_240km_supply3_220h"]["logistics_feasible"],
                    "armour_logistics_feasible": armour_results["deep_240km_supply3_220h"]["logistics_feasible"],
                },
            },
            "confidence": {
                "breach_combat": "LAND_COMBAT_V2.9_STOCHASTIC_MONTE_CARLO",
                "movement": "EXPLICIT_ROUTE_DISTANCE_OVER_DIVISION_SPEED_MODEL_EXECUTABLE_VALIDATION_PENDING",
                "logistics": "EXPLICIT_CORRIDOR_CAPACITY_GATE_NOT_FULL_HOI4_LOGISTICS",
                "state_carryover": "BREACH_FORCE_LOSSES_REPORTED; EXPLOITATION_RESERVE_UNWORN; NO_FOLLOW_ON_COMBAT_STATE_CARRYOVER",
                "optimality": "ACCEPTANCE_COMPARISON_OF_TWO_V015_SURVIVING_FORCE_PACKAGES_ONLY",
            },
        }
        out["fingerprint"] = "operational-" + hashlib.sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out
    finally:
        project.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--compact", type=Path, default=Path("/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt"))
    ap.add_argument("--land-adapter", type=Path, default=Path("/mnt/data/02_Designer_Combat_Adapter_v1.0_SOURCE.txt"))
    ap.add_argument("--land-combat", type=Path, default=Path("/mnt/data/01_Land_Combat_Simulator_v2.9_SOURCE.txt"))
    ap.add_argument("--output", type=Path, default=ROOT / "examples/UK_1939_OPERATIONAL_BREAKTHROUGH_ACCEPTANCE.json")
    args = ap.parse_args()
    out = run(args)
    args.output.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": out["status"], "fingerprint": out["fingerprint"], "findings": out["findings"]}, indent=2))


if __name__ == "__main__":
    main()

