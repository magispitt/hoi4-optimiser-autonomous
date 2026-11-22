"""Real-source UK Macro scenario: two legal builds, unused MIL evidence, joint allocations.

BOUNDED owner acceptance with fixed January country modifiers; not a live campaign
claim. The campaign's one-active-construction policy is not widened by this test.
"""
import argparse
from copy import deepcopy
from dataclasses import replace
from datetime import date
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hoi4_campaign_orchestrator import AutonomousSimpleCountryPolicyEngine, SharedInfrastructureBridge, SimpleCountryPolicyRequest
from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import canonical, digest, read_json
from hoi4_campaign_orchestrator.pending_mil_allocations import record_unused_mil_capacity, joint_mil_options, allocate_joint_mil_production, source_ground_mil_options


def acceptance(shared):
    request = SimpleCountryPolicyRequest.from_dict(read_json(ROOT / "examples/V077_YEAR_END_REQUEST.json"))
    country = shared.compile_country(request.country_request())
    engine = AutonomousSimpleCountryPolicyEngine(shared)
    economy = shared.initial_economy("ENG")
    options = source_ground_mil_options(engine, request, country)
    first_line = {**deepcopy(options[0].payload), "factories": economy.military_factories}
    production = dict(production_bundle_schema=1, production_lines=[first_line], pending_new_mil_factories=0,
                      allocation_audit=[], modeled_mil_factories=economy.military_factories)
    broad = replace(request, bounds=replace(request.bounds, max_construction_choices=256))
    builds = [x for x in engine._construction_options(broad, shared.construction_site_catalog("ENG"))
              if x.payload["building_id"] == "arms_factory"][:2]
    assert len(builds) == 2 and len({x.payload["state_id"] for x in builds}) == 2
    def macro(start, end, lines, continuation=None, construction=()):
        return shared.macro_dynamic([(date.fromisoformat(start), country)],
                dict(start_date=start, end_date=end, consumer_goods_ratio=0.0,
                     construction=list(construction), production_lines=lines), continuation)
    before = macro("1936-01-01", "1936-01-01", production["production_lines"])["continuation_state"]
    construction = [{**deepcopy(x.payload), "start_date": "1936-01-02"} for x in builds]
    built = macro("1936-01-02", "1936-12-01", production["production_lines"], before, construction)
    assert built["final_mil"] == before["mil"] + 2
    assert all(value == 0 for value in built["continuation_state"]["construction_remaining"].values())
    pending = record_unused_mil_capacity(production, before, built)
    state = SimpleNamespace(production=pending, macro_continuation=built["continuation_state"], checkpoint_date="1936-12-02")
    menu = joint_mil_options(state, options)
    rows = []
    original = canonical(state.macro_continuation)
    for choice in menu:
        allocation = allocate_joint_mil_production(pending, state.macro_continuation, state.checkpoint_date, choice)
        result = macro("1936-12-02", "1936-12-31", allocation["production_lines"], state.macro_continuation)
        first = macro("1936-12-02", "1936-12-15", allocation["production_lines"], state.macro_continuation)
        second = macro("1936-12-16", "1936-12-31", allocation["production_lines"], first["continuation_state"])
        assert canonical(result["continuation_state"]) == canonical(second["continuation_state"])
        assert canonical(state.macro_continuation) == original
        assert sum(dict(result["history"][-1]["line_factories_used"]).values()) == built["final_mil"]
        assert result["continuation_state"]["production_lines"][first_line["line_id"]]["efficiency"] >= state.macro_continuation["production_lines"][first_line["line_id"]]["efficiency"]
        rows.append({"choice": choice.to_dict(), "production": allocation,
                     "terminal_macro": result["continuation_state"], "macro_chunking_equal": True})
    # Equipment switching remains an owner-level fail-closed boundary.
    switched = deepcopy(production["production_lines"])
    switched[0]["equipment_id"] = options[1].payload["equipment_id"]
    try:
        macro("1936-12-02", "1936-12-03", switched, state.macro_continuation)
    except ValueError as exc:
        assert "exact switch retention not implemented" in str(exc)
    else:
        raise AssertionError("Macro silently accepted unsupported equipment switching")
    result = {"status": "PASS", "boundary": __doc__, "country_fingerprint": country["fingerprint"],
              "construction_choices": [x.to_dict() for x in builds], "pending_production": pending,
              "capacity_before": before["mil"], "capacity_after": built["final_mil"],
              "joint_choices": rows, "model_switch_fails_closed": True}
    result["fingerprint"] = "jointpendingmil-" + digest(result)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ("project-root", "shared-src", "hoi4-source", "output"):
        ap.add_argument("--"+key, type=Path, required=True)
    args = ap.parse_args()
    with SharedInfrastructureBridge(compact_path=args.project_root / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
                                    hoi4_source=args.hoi4_source, shared_src=args.shared_src) as shared:
        result = acceptance(shared)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n", encoding="utf-8")
        print(json.dumps({"status": result["status"], "fingerprint": result["fingerprint"],
                          "choice_count": len(result["joint_choices"]), "birth_dates": sorted({x["available_from"] for x in result["pending_production"]["pending_new_mil_evidence"]["factories"]})}), flush=True)


if __name__ == "__main__":
    main()
    sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
