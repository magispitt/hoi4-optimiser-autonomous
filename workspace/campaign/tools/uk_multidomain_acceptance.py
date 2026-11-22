

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Mapping
import argparse
import gc
import itertools
import json
import time

from hoi4_campaign_orchestrator import CampaignEvaluator, Plan, SearchMetric, pareto_metric_rows
from hoi4_campaign_orchestrator.model import canonical_json, parse_date
from hoi4_campaign_orchestrator.project_bridge import ProjectOracleBridge
from hoi4_campaign_orchestrator.shared_bridge import SharedInfrastructureBridge


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _line_ic_totals(macro: Mapping[str, Any]) -> dict[str, float]:
    out: dict[str, float] = {}
    for row in macro.get("history", ()) or ():
        values = row.get("line_ic_output", ()) or ()
        if isinstance(values, Mapping):
            values = values.items()
        for item in values:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                key, value = item
            elif isinstance(item, Mapping):
                key = item.get("line_id", item.get("id"))
                value = item.get("ic_output", item.get("value", 0.0))
            else:
                continue
            if key is not None:
                out[str(key)] = out.get(str(key), 0.0) + float(value or 0.0)
    return out


def _completed_research(prefix_eval) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for segment in prefix_eval.research_results:
        rows.extend(dict(x) for x in segment.get("completed_research", ()) or ())
    rows.sort(key=lambda x: (x.get("completion_date", ""), x.get("technology_id", "")))
    return rows


def _template_map(request: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    return {str(x["template_id"]): x for x in request["policy"]["action_templates"]}


def _plan_from_templates(request: Mapping[str, Any], template_ids: tuple[str, ...], plan_id: str) -> Plan:
    templates = _template_map(request)
    raw = deepcopy(request["base_plan"])
    raw["plan_id"] = plan_id
    actions = list(raw.get("actions", ()) or ())
    for tid in template_ids:
        actions.extend(deepcopy(list(templates[tid].get("actions", ()) or ())))
    raw["actions"] = actions
    return Plan.from_dict(raw)


def _macro_payload(template: Mapping[str, Any]) -> dict[str, Any]:
    actions = template.get("actions", ()) or ()
    row = next((x for x in actions if x.get("kind") == "macro_strategy"), None)
    if row is None:
        raise ValueError(f"{template['template_id']} has no macro_strategy action")
    return deepcopy(dict(row["payload"]))


def _fighter_request(template: Mapping[str, Any]) -> dict[str, Any]:
    actions = template.get("actions", ()) or ()
    row = next((x for x in actions if x.get("action_id") == "fighter-score"), None)
    if row is None:
        raise ValueError(f"{template['template_id']} has no fighter-score action")
    return deepcopy(dict(row["payload"]["request"]))


def run(args: argparse.Namespace) -> dict[str, Any]:
    request = _load(args.request)
    templates = _template_map(request)
    focus_ids = tuple(x for x in templates if x.startswith("focus_"))
    research_ids = tuple(x for x in templates if x.startswith("research_"))
    economy_ids = tuple(x for x in templates if x.startswith("economy_"))
    if (len(focus_ids), len(research_ids), len(economy_ids)) != (3, 3, 4):
        raise ValueError(f"acceptance fixture expected 3x3x4 templates; got {len(focus_ids)}x{len(research_ids)}x{len(economy_ids)}")

    metric_ids = (
        "research_slots", "political_power", "final_civ", "final_mil",
        "fighter_line_ic", "infantry_line_ic", "fighter_600km_exchange", "research_completed",
    )
    root = args.root
    started = time.time()
    prefix_count = macro_count = air_count = full_rescore_count = 0
    rows: list[dict[str, Any]] = []
    prefix_audit: list[dict[str, Any]] = []

    shared = SharedInfrastructureBridge(
        compact_path=root / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
        hoi4_source=root / "HOI4 basic information.zip",
        shared_bundle=root / "12_Shared_Context_Compiler_v0.8_COMPLETE_SOURCE.txt",
    )
    bridge = ProjectOracleBridge(
        compact_path=root / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
        compact_data=shared.compact,
        air_designer_bundle=args.air_designer,
        air_combat_bundle=args.air_combat,
    )
    registry = bridge.registry()
    evaluator = CampaignEvaluator(shared, registry)

    # The materialized/shared source graph is immutable for this audit. Freeze it
    # out of cyclic-GC traversal; plan-local objects remain collectible normally.
    gc.collect()
    freeze_available = hasattr(gc, "freeze") and hasattr(gc, "unfreeze")
    if freeze_available:
        gc.freeze()

    try:
        for f_id, r_id in itertools.product(focus_ids, research_ids):
            prefix_plan = _plan_from_templates(request, (f_id, r_id), f"prefix-{f_id}-{r_id}")
            t0 = time.time()
            prefix_eval = evaluator.evaluate(prefix_plan)
            prefix_count += 1
            final_snapshot = prefix_eval.snapshots[-1]
            final_country = final_snapshot.country
            research_rows = _completed_research(prefix_eval)

            # The final fighter design state depends on focus/research/MIO state,
            # not on which of the four Macro allocation portfolios is chosen.
            fighter_payload = _fighter_request(templates[economy_ids[0]])
            fighter_eval = registry.evaluate(
                "fighter-score", "air", "optimize_equal_ic_vs_reference",
                fighter_payload, final_snapshot.to_dict(),
            )
            air_count += 1

            initial = evaluator._initial_country(prefix_plan.scenario.country_request)
            schedule = evaluator._dated_state_schedule(
                prefix_plan, initial, prefix_eval.research_results, [],
                prefix_plan.scenario.start_date, prefix_plan.scenario.end_date,
                prefix_eval.strategic_result, prefix_eval.progression_result,
                recompile_ledger=True,
            )
            economic_events = []
            if prefix_eval.strategic_result:
                for event in prefix_eval.strategic_result.get("economic_events", ()) or ():
                    d = parse_date(event["date"])
                    if prefix_plan.scenario.start_date <= d <= prefix_plan.scenario.end_date:
                        economic_events.append(event)

            prefix_audit.append({
                "focus_policy": f_id,
                "research_policy": r_id,
                "research_slots": int(final_country.get("research_slots", 0) or 0),
                "political_power": float(final_country.get("political_power", 0.0) or 0.0),
                "research_completed": research_rows,
                "fighter_score": dict(fighter_eval.result),
                "final_country_fingerprint": final_country.get("fingerprint"),
            })

            for e_id in economy_ids:
                macro = shared.macro_dynamic(schedule, _macro_payload(templates[e_id]), None, economic_events)
                macro_count += 1
                line_totals = _line_ic_totals(macro)
                values = {
                    "research_slots": float(final_country.get("research_slots", 0) or 0),
                    "political_power": float(final_country.get("political_power", 0.0) or 0.0),
                    "final_civ": float(macro.get("final_civ", 0) or 0),
                    "final_mil": float(macro.get("final_mil", 0) or 0),
                    "fighter_line_ic": float(line_totals.get("fighter", 0.0)),
                    "infantry_line_ic": float(line_totals.get("infantry", 0.0)),
                    "fighter_600km_exchange": float(fighter_eval.result.get("best_ic_exchange", 0.0) or 0.0),
                    "research_completed": float(len(research_rows)),
                }
                rows.append({
                    "portfolio_id": f"{f_id}|{r_id}|{e_id}",
                    "focus_policy": f_id,
                    "research_policy": r_id,
                    "economy_force_policy": e_id,
                    "metrics": values,
                    "macro": {
                        "final_civ": macro.get("final_civ"),
                        "final_mil": macro.get("final_mil"),
                        "final_dockyards": macro.get("final_dockyards"),
                        "line_ic_output_totals": line_totals,
                        "unsupported_macro_modifier_keys": macro.get("unsupported_macro_modifier_keys", []),
                    },
                    "fighter_score": dict(fighter_eval.result),
                    "research_completed_rows": research_rows,
                })
            # Collect only plan-local cycles between prefix groups.
            gc.collect()

        frontier = list(pareto_metric_rows(rows, tuple(SearchMetric(mid, mid, "maximize") for mid in metric_ids)))
        frontier.sort(key=lambda x: tuple([-float(x["metrics"][k]) for k in metric_ids] + [x["portfolio_id"]]))

        # Authoritative barrier: rebuild only the screened Pareto survivors as
        # ordinary complete Plans and verify all objective metrics against the
        # un-factored CampaignEvaluator path.
        rescored: list[dict[str, Any]] = []
        for row in frontier:
            ids = (row["focus_policy"], row["research_policy"], row["economy_force_policy"])
            plan = _plan_from_templates(request, ids, f"full-rescore-{len(rescored)+1:02d}")
            pe = evaluator.evaluate(plan)
            full_rescore_count += 1
            specialist = next(x for x in pe.specialist_results if x.action_id == "fighter-score")
            line_totals = _line_ic_totals(pe.macro_result or {})
            full_metrics = {
                "research_slots": float(pe.snapshots[-1].country.get("research_slots", 0) or 0),
                "political_power": float(pe.snapshots[-1].country.get("political_power", 0.0) or 0.0),
                "final_civ": float((pe.macro_result or {}).get("final_civ", 0) or 0),
                "final_mil": float((pe.macro_result or {}).get("final_mil", 0) or 0),
                "fighter_line_ic": float(line_totals.get("fighter", 0.0)),
                "infantry_line_ic": float(line_totals.get("infantry", 0.0)),
                "fighter_600km_exchange": float(specialist.result.get("best_ic_exchange", 0.0) or 0.0),
                "research_completed": float(len(_completed_research(pe))),
            }
            mismatches = {
                key: {"screen": row["metrics"][key], "full": full_metrics[key]}
                for key in metric_ids
                if abs(float(row["metrics"][key]) - float(full_metrics[key])) > 1e-9
            }
            rescored.append({
                "portfolio_id": row["portfolio_id"],
                "plan_fingerprint": pe.fingerprint,
                "status": pe.status,
                "screen_metrics": row["metrics"],
                "full_metrics": full_metrics,
                "metric_mismatches": mismatches,
                "all_metrics_match": not mismatches,
                "boundary_count": len(pe.boundaries),
                "fighter_score": dict(specialist.result),
            })
            gc.collect()

        result = {
            "schema_version": 1,
            "game_version": "1.19.2",
            "orchestrator_version": "0.6.0",
            "status": "COMPLETE_WITHIN_DECLARED_MULTIDOMAIN_PORTFOLIO_BOUNDS",
            "search_id": request.get("search_id"),
            "declared_universe": {
                "focus_policies": list(focus_ids),
                "research_policies": list(research_ids),
                "economy_force_policies": list(economy_ids),
                "complete_portfolios": len(rows),
            },
            "factorized_execution": {
                "prefix_evaluations": prefix_count,
                "air_frontier_evaluations": air_count,
                "macro_continuations": macro_count,
                "full_rescores": full_rescore_count,
                "note": "All 36 declared portfolio vectors are evaluated exactly; repeated prefix and fighter-state work is memoized/factorized before full rescore of Pareto survivors.",
            },
            "metrics": list(metric_ids),
            "all_portfolios": rows,
            "pareto_frontier": frontier,
            "pareto_count": len(frontier),
            "full_rescore": rescored,
            "full_rescore_all_match": all(x["all_metrics_match"] and x["status"] == "EVALUATED" for x in rescored),
            "prefix_audit": prefix_audit,
            "elapsed_seconds_observed": time.time() - started,
            "confidence": {
                "research_arithmetic": "SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING",
                "macro_arithmetic": "SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING",
                "fighter_design": "AIRCRAFT_DESIGNER_V0.5_SOURCE_BACKED_WITH_DOCUMENTED_AVERAGE_STAT_BOUNDARY",
                "fighter_combat": "AIR_COMBAT_V2.4_MODEL_PARITY",
                "search_completeness": "COMPLETE_ONLY_WITHIN_DECLARED_3x3x4_PORTFOLIO_UNIVERSE",
            },
        }
        fp_payload = deepcopy(result)
        fp_payload.pop("elapsed_seconds_observed", None)
        result["fingerprint"] = "multisearch-" + __import__("hashlib").sha256(canonical_json(fp_payload).encode("utf-8")).hexdigest()[:20]
        return result
    finally:
        if freeze_available:
            gc.unfreeze()
        # Materialized persistent Air directories do not need teardown. The
        # bridge may still own tiny temp objects; leave process-exit cleanup to
        # the caller to prevent archival cleanup time from polluting audit time.


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--request", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--root", type=Path, default=Path("/mnt/data"))
    ap.add_argument("--air-designer", type=Path, default=Path("/mnt/data/materialized_air_v05"))
    ap.add_argument("--air-combat", type=Path, default=Path("/mnt/data/materialized_air_combat_v24"))
    args = ap.parse_args()
    result = run(args)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": result["status"],
        "portfolio_count": len(result["all_portfolios"]),
        "pareto_count": result["pareto_count"],
        "full_rescore_all_match": result["full_rescore_all_match"],
        "fingerprint": result["fingerprint"],
        "elapsed_seconds_observed": result["elapsed_seconds_observed"],
    }, indent=2))
    for i, row in enumerate(result["pareto_frontier"], 1):
        print(i, row["portfolio_id"], row["metrics"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

