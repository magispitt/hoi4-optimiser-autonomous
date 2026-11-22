

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from typing import Any, Mapping
import argparse, hashlib, itertools, json, time

from hoi4_campaign_orchestrator import (
    CampaignEvaluator,
    Plan,
    ProjectOracleBridge,
    SearchMetric,
    SharedInfrastructureBridge,
    combine_materializations,
    materialize_candidate_production,
    pareto_metric_rows,
)
from hoi4_campaign_orchestrator.model import canonical_json, parse_date
from hoi4_campaign_orchestrator.strategic import StrategicTransitionEngine


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def templates(req: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    return {str(x["template_id"]): x for x in req["policy"]["action_templates"]}


def plan_with(req: Mapping[str, Any], ids: tuple[str, ...], plan_id: str) -> Plan:
    tm = templates(req)
    raw = deepcopy(req["base_plan"])
    raw["plan_id"] = plan_id
    actions = list(raw.get("actions", ()) or ())
    for tid in ids:
        actions.extend(deepcopy(list(tm[tid].get("actions", ()) or ())))
    raw["actions"] = actions
    return Plan.from_dict(raw)


def slice_schedule(rows, start, end):
    prior = None
    out = []
    for d, state in rows:
        if d <= start:
            prior = state
        if start < d <= end:
            out.append((d, state))
    if prior is None:
        raise ValueError(f"no state at or before {start}")
    return [(start, prior), *out]


def merge_macro(results: list[Mapping[str, Any]]) -> dict[str, Any]:
    first, last = results[0], results[-1]
    out = deepcopy(dict(last))
    history = []
    warnings = []
    mod_dates = []
    event_log = []
    for row in results:
        history.extend(row.get("history", ()) or ())
        warnings.extend(row.get("warnings", ()) or ())
        mod_dates.extend(row.get("modifier_change_dates", ()) or ())
        event_log.extend(row.get("economy_event_log", ()) or ())
    out.update(
        {
            "start_date": first.get("start_date"),
            "initial_civ": first.get("initial_civ"),
            "initial_mil": first.get("initial_mil"),
            "initial_dockyards": first.get("initial_dockyards"),
            "history": history,
            "warnings": list(dict.fromkeys(map(str, warnings))),
            "modifier_change_dates": list(dict.fromkeys(map(str, mod_dates))),
            "economy_event_log": event_log,
            "strategy_segments": len(results),
        }
    )
    return out


def resource_metrics(macro: Mapping[str, Any]) -> dict[str, float]:
    trade_civ_days = 0.0
    shortage_unit_days = 0.0
    shortage_days = 0
    min_factor = 1.0
    for row in macro.get("history", ()) or ():
        trade_civ_days += float(row.get("trade_factory_cost", 0) or 0)
        raw = row.get("resource_shortage", ()) or ()
        shortage = dict(raw) if not isinstance(raw, Mapping) else dict(raw)
        total = sum(max(0.0, float(v)) for v in shortage.values())
        shortage_unit_days += total
        if total > 1e-9:
            shortage_days += 1
        factors = row.get("line_resource_factor", ()) or ()
        factors = factors.values() if isinstance(factors, Mapping) else (x[1] for x in factors)
        for value in factors:
            min_factor = min(min_factor, float(value))
    return {
        "trade_civ_days": trade_civ_days,
        "resource_shortage_unit_days": shortage_unit_days,
        "resource_shortage_days": float(shortage_days),
        "minimum_line_resource_factor": min_factor,
    }


def land_generation_request(project: ProjectOracleBridge) -> dict[str, Any]:
    base = json.loads(project.m.find_file(project.paths["land_designer"], "request_small_infantry.json").read_text(encoding="utf-8"))
    base["line_candidates"] = [base["line_candidates"][1]]
    base["min_line_battalions"] = 9
    base["max_line_battalions"] = 9
    base["min_regiment_columns"] = 2
    base["max_regiment_columns"] = 2
    base["min_support_companies"] = 1
    base["max_support_companies"] = 2
    base["include_divisional_support"] = True
    base["include_regimental_support"] = False
    base["stat_bounds"] = [
        {"stat": "combat_width", "min": 18.0, "max": 18.0},
        {"stat": "equipment_ic", "max": 850.0},
        {"stat": "organization", "min": 40.0},
    ]
    base["max_templates"] = 8
    return base


def air_generation_request() -> dict[str, Any]:
    return {
        "airframe_ids": ["small_plane_airframe_1"],
        "roles": ["fighter"],
        "per_slot_allow": {
            "fixed_main_weapon_slot": ["light_mg_2x", "light_mg_4x"],
            "fixed_auxiliary_weapon_slot_1": ["light_mg_2x"],
            "engine_type_slot": ["engine_1_1x", "engine_2_1x"],
            "special_type_slot_1": ["drop_tanks"],
            "special_type_slot_2": ["armor_plate_small"],
        },
        "include_empty_optional": True,
        "output_limit": 80,
    }


def naval_generation_request() -> dict[str, Any]:
    return {
        "hull_ids": ["ship_hull_light_1"],
        "allow_modules": [
            "light_ship_engine_1",
            "ship_light_battery_1",
            "ship_torpedo_1",
            "ship_depth_charge_1",
            "ship_anti_air_1",
        ],
        "include_empty_optional": True,
        "output_limit": 32,
    }


def reference_land() -> dict[str, Any]:
    return {
        "name": "9/1 reference",
        "soft_attack": 97.0,
        "hard_attack": 13.2,
        "defense": 238.2,
        "breakthrough": 41.1,
        "armor": 0.0,
        "piercing": 4.5,
        "hardness": 0.0,
        "organization": 46.666666666666664,
        "hp": 227.8,
        "width": 21.0,
        "manpower": 10100.0,
        "supply": 0.93,
        "fuel": 0.0,
        "speed": 4.0,
        "ic_cost": 701.0,
        "initiative": 0.0,
        "recon": 0.0,
        "artillery_ratio": 1 / 6,
        "unit_types": ["artillery", "artillery_brigade", "engineer", "infantry"],
        "engineer_tactics": True,
        "flame_tactics": False,
        "casualty_trickleback": 0.0,
        "post_combat_equipment_recovery": 0.0,
        "terrain_attack": {"Forest": -0.02, "Jungle": -0.025, "Marsh": -0.02},
        "terrain_defense": {"Forest": 0.25, "Hills": 0.1, "Jungle": 0.25, "Marsh": 0.25},
        "river_attack": -0.02,
        "river_defense": 0.25,
        "fort_attack": 0.11,
        "fort_defense": 0.25,
        "amphibious_attack": 0.11,
        "amphibious_defense": 0.0,
        "support_regular_attack": 0.0,
        "support_regular_defense": 0.0,
        "support_river_attack": 0.0,
        "support_river_defense": 0.0,
        "support_fort_attack": 0.0,
        "support_fort_defense": 0.0,
        "experience_attack": 0.0,
        "experience_defense": 0.0,
        "multiple_combat_penalty": 0.0,
        "paradrop_penalty": 0.0,
    }


def reference_air() -> dict[str, Any]:
    return {
        "design_id": "basic-ref",
        "name": "Basic Fighter reference",
        "role": "fighter",
        "ic_cost": 19.2,
        "air_attack": 10.0,
        "air_defence": 9.0,
        "agility": 40.0,
        "max_speed": 425.0,
        "range_km": 550.0,
        "reliability": 0.775,
        "air_superiority": 1.0,
        "fuel_use": 0.21,
    }


def run(args):
    started = time.time()
    req = load(args.request)
    tm = templates(req)
    focus_id = "focus_industry_first"
    research_id = "research_industry"
    politics_id = "politics_mobilize"
    trade_id = "trade_free_trade"
    economy_id = "economy_civ_balanced"
    ids = (focus_id, research_id, politics_id, trade_id)

    shared = SharedInfrastructureBridge(compact_path=args.compact, hoi4_source=args.hoi4_source, shared_bundle=args.shared_bundle)
    project = ProjectOracleBridge(
        compact_path=args.compact,
        compact_data=shared.compact,
        land_designer_bundle=args.land_designer,
        land_adapter_source=args.land_adapter,
        land_combat_source=args.land_combat,
        air_designer_bundle=args.air_designer,
        air_combat_bundle=args.air_combat,
        ship_designer_bundle=args.ship_designer,
        naval_combat_bundle=args.naval_combat,
    )
    try:
        evaluator = CampaignEvaluator(shared, project.registry())
        initial = evaluator._initial_country(req["base_plan"]["scenario"]["country_request"])
        base_plan = plan_with(req, ids, "uk-v011-fixed-strategic-research")
        strategic = StrategicTransitionEngine(shared).run(plan=base_plan, initial_country=initial)
        research_payload = next(dict(x["payload"]) for x in tm[research_id]["actions"] if x["kind"] == "research_schedule")
        research_schedule = evaluator._dated_state_schedule(
            base_plan,
            initial,
            [],
            [],
            base_plan.scenario.start_date,
            base_plan.scenario.end_date,
            strategic,
            None,
            recompile_ledger=True,
        )
        print("[v011] strategic ready", flush=True); research = shared.research_dynamic(research_schedule, research_payload, None); print("[v011] research ready", flush=True)
        state_schedule = evaluator._dated_state_schedule(
            base_plan,
            initial,
            [research],
            [],
            base_plan.scenario.start_date,
            base_plan.scenario.end_date,
            strategic,
            None,
            recompile_ledger=True,
        )

        economy_actions = [deepcopy(dict(x["payload"])) for x in tm[economy_id]["actions"] if x["kind"] == "macro_strategy"]
        economy_actions.sort(key=lambda x: x["start_date"])
        economy_actions[2]["end_date"] = "1938-12-31"
        for trade in economy_actions[2].get("trade_imports", ()) or ():
            trade["end_date"] = "1938-12-31"
        macro_results = []
        continuation = None
        econ_events = list(strategic.get("economic_events", ()) or ())
        for payload in economy_actions:
            a = parse_date(payload["start_date"])
            b = parse_date(payload["end_date"])
            schedule = slice_schedule(state_schedule, a, b)
            seg_events = [x for x in econ_events if a <= parse_date(x["date"]) <= b]
            result = shared.macro_dynamic(schedule, payload, continuation, seg_events)
            continuation = result.get("continuation_state")
            macro_results.append(result)
        macro_1938 = merge_macro(macro_results); print("[v011] macro pre-1939 ready", flush=True)

        snapshot_plan = base_plan
        snap_1938 = evaluator._snapshot(snapshot_plan, initial, [research], macro_1938, [], parse_date("1938-12-31"), strategic, None).to_dict()
        final_base_snapshot = evaluator._snapshot(snapshot_plan, initial, [research], None, [], parse_date("1939-09-03"), strategic, None).to_dict()
        registry = project.registry()

        land_req = land_generation_request(project)
        air_req = air_generation_request()
        naval_req = naval_generation_request()
        print("[v011] land gen start", flush=True); land_gen = registry.evaluate("land-gen", "land", "generate_pareto", {"generation_request": land_req, "include_production_profiles": True}, snap_1938).result
        print("[v011] land gen done", flush=True); print("[v011] air gen start", flush=True); air_gen = registry.evaluate("air-gen", "air", "generate_pareto", {"generation_request": air_req, "include_production_profiles": True}, snap_1938).result
        print("[v011] air gen done", flush=True); print("[v011] naval gen start", flush=True); naval_gen = registry.evaluate("naval-gen", "naval", "generate_pareto", {"generation_request": naval_req, "include_production_profiles": True}, snap_1938).result; print(f"[v011] candidates land={len(land_gen['production_profiles'])} air={len(air_gen['production_profiles'])} naval={len(naval_gen['production_profiles'])}", flush=True)
        land_profiles = sorted(land_gen["production_profiles"], key=lambda x: x["template_id"])[:2]
        air_profiles = sorted(air_gen["production_profiles"], key=lambda x: x["design_id"])[:2]
        naval_profiles = sorted(naval_gen["production_profiles"], key=lambda x: x["design_id"])[:2]
        if min(len(land_profiles), len(air_profiles), len(naval_profiles)) < 2:
            raise RuntimeError("v0.11 acceptance requires at least two bounded candidates in each domain")

        fleet_a, fleet_b = project.naval_combat.demo_fleets()
        reference_ship = fleet_b[0].ship
        reference_fleet = [{"ship": asdict(reference_ship), "quantity": 1}]
        naval_settings = asdict(project.naval_combat.BattleSettings(duration_hours=72))

        allocation_policies = {
            "land_heavy": (16, 10),
            "balanced": (13, 13),
            "air_heavy": (10, 16),
        }
        rows = []
        counts = {"candidate_macro_runs": 0, "land_combat_evaluations": 0, "air_campaign_evaluations": 0, "naval_battle_evaluations": 0}
        final_start = parse_date("1939-01-01")
        final_end = parse_date("1939-09-03")
        final_schedule = slice_schedule(state_schedule, final_start, final_end)
        final_econ_events = [x for x in econ_events if final_start <= parse_date(x["date"]) <= final_end]
        construction = deepcopy(economy_actions[2].get("construction", []))

        # Phase 1: every declared portfolio receives its own exact Macro continuation.
        # Specialist combat is deliberately deferred and deduplicated by the exact
        # force-relevant stockpile state below.
        for land_profile, air_profile, naval_profile, (alloc_id, (land_mil, air_mil)) in itertools.product(
            land_profiles, air_profiles, naval_profiles, allocation_policies.items()
        ):
            land_mat = materialize_candidate_production(land_profile, factory_budget=land_mil, start_date="1939-01-01", line_prefix=f"{alloc_id}-land")
            air_mat = materialize_candidate_production(air_profile, factory_budget=air_mil, start_date="1939-01-01", line_prefix=f"{alloc_id}-air")
            naval_mat = materialize_candidate_production(naval_profile, factory_budget=10, start_date="1939-01-01", line_prefix=f"{alloc_id}-naval")
            lines = combine_materializations(land_mat, air_mat, naval_mat)
            candidate_payload = {
                "start_date": "1939-01-01",
                "end_date": "1939-09-03",
                "consumer_goods_ratio": economy_actions[2].get("consumer_goods_ratio", 0.2),
                "construction": construction,
                "production_lines": list(lines),
                "stockpiles": {},
                "oil_for_fuel": 0.0,
                "fuel_consumption_per_day": 0.0,
                "trade_imports": [
                    {"trade_id": "v011-aluminium", "resource": "aluminium", "civilian_factories": 2, "requested_amount": 16.0, "delivery_factor": 1.0, "start_date": "1939-01-01", "end_date": "1939-09-03", "partner": "EXPLICIT_SCENARIO_MARKET"},
                    {"trade_id": "v011-tungsten", "resource": "tungsten", "civilian_factories": 1, "requested_amount": 8.0, "delivery_factor": 1.0, "start_date": "1939-01-01", "end_date": "1939-09-03", "partner": "EXPLICIT_SCENARIO_MARKET"},
                ],
            }
            macro_final = shared.macro_dynamic(final_schedule, candidate_payload, continuation, final_econ_events)
            counts["candidate_macro_runs"] += 1
            print(f"[v011] macro {counts['candidate_macro_runs']}/24", flush=True)
            macro_all = merge_macro([*macro_results, macro_final])
            snapshot = deepcopy(final_base_snapshot)
            snapshot["economy"] = evaluator._economy_at(macro_all, final_end)
            rm = resource_metrics(macro_final)
            econ = snapshot["economy"] or {}
            portfolio_id = "|".join((land_profile["template_id"], air_profile["design_id"], naval_profile["design_id"], alloc_id))
            rows.append(
                {
                    "portfolio_id": portfolio_id,
                    "land_template_id": land_profile["template_id"],
                    "air_design_id": air_profile["design_id"],
                    "naval_design_id": naval_profile["design_id"],
                    "allocation_policy": alloc_id,
                    "factory_allocation": {"land_mil": land_mil, "air_mil": air_mil, "dockyards": 10},
                    "materialized_production": {"land": land_mat.to_dict(), "air": air_mat.to_dict(), "naval": naval_mat.to_dict()},
                    "resource_diagnostics": rm,
                    "stockpile": dict(econ.get("stockpiles", {}) or {}),
                    "_economy": snapshot["economy"],
                }
            )

        if args.checkpoint is not None:
            checkpoint={
                "schema_version":1,
                "game_version":"1.19.2",
                "orchestrator_version":"0.11.0",
                "status":"CANDIDATE_SPECIFIC_1939_PRODUCTION_PREPARED",
                "final_base_snapshot":final_base_snapshot,
                "land_generation_request":land_req,
                "air_generation_request":air_req,
                "naval_generation_request":naval_req,
                "land_profiles":land_profiles,
                "air_profiles":air_profiles,
                "naval_profiles":naval_profiles,
                "reference_fleet":reference_fleet,
                "naval_settings":naval_settings,
                "rows":rows,
            }
            args.checkpoint.write_text(json.dumps(checkpoint,indent=2,sort_keys=True)+"\n",encoding="utf-8")
            print(f"[v011] checkpoint {args.checkpoint}",flush=True)
            if args.prepare_only:
                return {"status":checkpoint["status"],"prepared_portfolios":len(rows),"checkpoint":str(args.checkpoint),"elapsed_seconds_observed":time.time()-started}

        # Phase 2: deduplicate expensive specialist calls by the force-relevant
        # stockpile state. This changes no portfolio vector; it only avoids
        # recomputing identical combat evaluations.
        land_equipment_ids = {
            p["template_id"]: tuple(sorted(str(x["equipment_id"]) for x in p["equipment_requirements"]))
            for p in land_profiles
        }
        land_cache = {}
        air_cache = {}
        naval_cache = {}
        for row in rows:
            stock = row["stockpile"]
            land_id = row["land_template_id"]
            air_id = row["air_design_id"]
            naval_id = row["naval_design_id"]
            land_key = (land_id, tuple((eid, round(float(stock.get(eid, 0.0)), 9)) for eid in land_equipment_ids[land_id]))
            air_key = (air_id, round(float(stock.get(air_id, 0.0)), 9))
            naval_key = (naval_id, round(float(stock.get(naval_id, 0.0)), 9))
            snapshot = deepcopy(final_base_snapshot); snapshot["economy"] = row["_economy"]
            if land_key not in land_cache:
                land_cache[land_key] = registry.evaluate(
                    "land-score", "land", "optimize_stockpile_vs_reference",
                    {"generation_request": land_req, "candidate_template_ids": [land_id], "reference_division": reference_land(), "reference_quantity": 6, "role": "defender", "battle_overrides": {"terrain": "Plains", "max_hours": 168}, "selection_metrics": [{"metric": "enemy_remaining_org_fraction", "direction": "min"}, {"metric": "own_remaining_org_fraction", "direction": "max"}]},
                    snapshot,
                ).result["best"]
                counts["land_combat_evaluations"] += 1
            if air_key not in air_cache:
                air_cache[air_key] = registry.evaluate(
                    "air-score", "air", "optimize_stockpile_campaign_vs_reference",
                    {"generation_request": air_req, "candidate_design_ids": [air_id], "reference_aircraft": reference_air(), "reference_starting_planes": 350, "mission_type": "air_superiority", "minimum_range_km": 0.0, "horizon_days": 30, "combats_per_day": 3, "mission_efficiency": 1.0, "common_detection": 0.8},
                    snapshot,
                ).result["best"]
                counts["air_campaign_evaluations"] += 1
            if naval_key not in naval_cache:
                naval_cache[naval_key] = registry.evaluate(
                    "naval-score", "naval", "optimize_stockpile_vs_reference",
                    {"generation_request": naval_req, "candidate_design_ids": [naval_id], "reference_fleet": reference_fleet, "settings": naval_settings},
                    snapshot,
                ).result["best"]
                counts["naval_battle_evaluations"] += 1
            land_eval = land_cache[land_key]
            air_eval = air_cache[air_key]
            naval_eval = naval_cache[naval_key]
            row["land_result"] = land_eval
            row["air_result"] = air_eval
            row["naval_result"] = naval_eval
            row["metrics"] = {
                "land_divisions": float(land_eval["own_force_quantity"]),
                "land_enemy_org_fraction": float(land_eval["enemy_remaining_org_fraction"]),
                "aircraft": float(air_eval["own_starting_planes"]),
                "air_enemy_remaining": float(air_eval["enemy_remaining"]),
                "naval_ships": float(naval_eval["own_ship_quantity"]),
                "naval_enemy_ic_damage": float(naval_eval["enemy_ic_damage_taken"]),
                "resource_shortage_unit_days": row["resource_diagnostics"]["resource_shortage_unit_days"],
                "trade_civ_days": row["resource_diagnostics"]["trade_civ_days"],
            }
            row.pop("_economy", None)
        print(f"[v011] specialist unique land={len(land_cache)} air={len(air_cache)} naval={len(naval_cache)}", flush=True)

        metric_defs = (
            SearchMetric("land_divisions", "land_divisions", "maximize"),
            SearchMetric("land_enemy_org_fraction", "land_enemy_org_fraction", "minimize"),
            SearchMetric("aircraft", "aircraft", "maximize"),
            SearchMetric("air_enemy_remaining", "air_enemy_remaining", "minimize"),
            SearchMetric("naval_ships", "naval_ships", "maximize"),
            SearchMetric("naval_enemy_ic_damage", "naval_enemy_ic_damage", "maximize"),
            SearchMetric("resource_shortage_unit_days", "resource_shortage_unit_days", "minimize"),
            SearchMetric("trade_civ_days", "trade_civ_days", "minimize"),
        )
        frontier = list(pareto_metric_rows(rows, metric_defs))
        frontier.sort(key=lambda x: x["portfolio_id"])

        result = {
            "schema_version": 1,
            "game_version": "1.19.2",
            "orchestrator_version": "0.11.0",
            "status": "CANDIDATE_SPECIFIC_1939_PRODUCTION_PORTFOLIO_PARETO_SEARCH",
            "decision_window": {"candidate_state_date": "1938-12-31", "production_start": "1939-01-01", "war_entry": "1939-09-03"},
            "fixed_prewar_policy": {"focus": focus_id, "research": research_id, "politics": politics_id, "trade_law": trade_id, "construction_baseline": economy_id},
            "candidate_universe": {
                "land": [x["template_id"] for x in land_profiles],
                "air": [x["design_id"] for x in air_profiles],
                "naval": [x["design_id"] for x in naval_profiles],
                "allocations": list(allocation_policies),
                "complete_portfolios": len(rows),
            },
            "factorized_execution": counts,
            "metrics": [x.to_dict() for x in metric_defs],
            "all_portfolios": rows,
            "pareto_frontier": frontier,
            "pareto_count": len(frontier),
            "candidate_frontier_cache_entries": len(project._frontier_cache),
            "confidence": {
                "candidate_generation": "SOURCE_BACKED_DESIGNER_PARETO_FRONTIERS_AT_1938_12_31_STATE",
                "production_materialization": "DETERMINISTIC_SEARCH_HEURISTIC; LAND FACTORIES APPORTIONED BY PER_DIVISION_EQUIPMENT_IC; AIR/NAVAL SINGLE-DESIGN LINES",
                "production_resources_stockpiles": "MACRO_V0.5_SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING",
                "trade": "EXPLICIT_3_CIV_IMPORT_BUNDLE; NO_WORLD_MARKET_OR_CONVOY_ROUTE_OPTIMIZER",
                "force_buildability": "EXACT_EQUIPMENT_OR_DESIGN_ID_STOCKPILE_MATCH_WITHIN_DECLARED_CANDIDATE",
                "operational_boundary": "MANPOWER_TRAINING_EXISTING_FIELD_EQUIPMENT_AND_THEATRE_OPERATIONS_NOT_YET_ORGANIC",
            },
            "elapsed_seconds_observed": time.time() - started,
        }
        fp = deepcopy(result)
        fp.pop("elapsed_seconds_observed", None)
        result["fingerprint"] = "candprod-" + hashlib.sha256(canonical_json(fp).encode()).hexdigest()[:20]
        return result
    finally:
        project.close()
        shared.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--request", type=Path, default=Path(__file__).resolve().parents[1] / "examples" / "UK_1936_WAR_ENTRY_RESOURCE_SEARCH_REQUEST.json")
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--checkpoint", type=Path, default=None)
    ap.add_argument("--prepare-only", action="store_true")
    ap.add_argument("--compact", type=Path, default=Path("/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt"))
    ap.add_argument("--hoi4-source", type=Path, default=Path("/mnt/data/HOI4 basic information.zip"))
    ap.add_argument("--shared-bundle", type=Path, default=Path("/mnt/data/12_Shared_Context_Compiler_v0.8_COMPLETE_SOURCE.txt"))
    ap.add_argument("--land-designer", type=Path, default=Path("/mnt/data/03_Land_Designer_v0.14_COMPLETE_SOURCE.txt"))
    ap.add_argument("--land-adapter", type=Path, default=Path("/mnt/data/02_Designer_Combat_Adapter_v1.0_SOURCE.txt"))
    ap.add_argument("--land-combat", type=Path, default=Path("/mnt/data/01_Land_Combat_Simulator_v2.9_SOURCE.txt"))
    ap.add_argument("--air-designer", type=Path, default=Path("/mnt/data/11_Air_Designer_v0.5_COMPLETE_SOURCE.txt"))
    ap.add_argument("--air-combat", type=Path, default=Path("/mnt/data/10_Air_Combat_Simulator_v2.4_SOURCE.txt"))
    ap.add_argument("--ship-designer", type=Path, default=Path("/mnt/data/15_Ship_Designer_v0.5_COMPLETE_SOURCE.txt"))
    ap.add_argument("--naval-combat", type=Path, default=Path("/mnt/data/14_Naval_Combat_Simulator_v2.2_SOURCE.txt"))
    args = ap.parse_args()
    result = run(args)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.prepare_only:
        print(json.dumps(result,indent=2))
    else:
        print(json.dumps({"status": result["status"], "portfolios": len(result["all_portfolios"]), "pareto": result["pareto_count"], "fingerprint": result["fingerprint"], "cache_entries": result["candidate_frontier_cache_entries"], "elapsed_seconds_observed": result["elapsed_seconds_observed"]}, indent=2))


if __name__ == "__main__":
    main()

