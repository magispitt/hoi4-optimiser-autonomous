"""Real-source UK dated existing-MIL reassignment through authoritative Macro.

PARETO ranking is not asserted here. The acceptance is EXACT for Shared Macro's
represented existing-line count-change semantics inside a BOUNDED two-line menu.
Equipment switching remains excluded and fails closed.
"""
import argparse
from copy import deepcopy
from datetime import date
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hoi4_campaign_orchestrator import (
    AutonomousSimpleCountryPolicyEngine,
    SharedInfrastructureBridge,
    SimpleCountryPolicyRequest,
)
from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import canonical, digest, read_json
from hoi4_campaign_orchestrator.existing_mil_reassignments import (
    apply_existing_mil_reassignment,
    existing_mil_reassignment_options,
)
from hoi4_campaign_orchestrator.pending_mil_allocations import source_ground_mil_options


def acceptance(shared):
    request = SimpleCountryPolicyRequest.from_dict(read_json(ROOT / "examples/V077_YEAR_END_REQUEST.json"))
    country = shared.compile_country(request.country_request())
    economy = shared.initial_economy("ENG")
    options = source_ground_mil_options(AutonomousSimpleCountryPolicyEngine(shared), request, country)
    assert len(options) >= 2 and economy.military_factories >= 4

    first_count = economy.military_factories - 4
    declared = []
    for index, (option, factories, start) in enumerate((
        (options[0], first_count, "1936-01-01"),
        (options[1], 4, "1936-05-20"),
    )):
        row = deepcopy(dict(option.payload))
        row.update(line_id=f"v079-existing-line-{index}", factories=factories, start_date=start)
        declared.append(row)
    production = {
        "production_bundle_schema": 1,
        "production_lines": declared,
        "allocation_audit": [],
        "modeled_mil_factories": economy.military_factories,
        "pending_new_mil_factories": 0,
    }

    def macro(start, end, lines, continuation=None):
        return shared.macro_dynamic(
            [(date.fromisoformat(start), country)],
            {"start_date": start, "end_date": end, "consumer_goods_ratio": 0.0,
             "production_lines": lines},
            continuation,
        )

    before = macro("1936-01-01", "1936-05-31", declared)
    continuation = before["continuation_state"]
    line_ids = sorted(continuation["production_lines"])
    efficiencies = {key: continuation["production_lines"][key]["efficiency"] for key in line_ids}
    assert efficiencies[line_ids[0]] != efficiencies[line_ids[1]]

    state = SimpleNamespace(
        country_tag="ENG", checkpoint_date="1936-06-01",
        production=production, macro_continuation=continuation,
    )
    menu = existing_mil_reassignment_options(state, max_choices=economy.military_factories + 1)
    assert len(menu) == economy.military_factories + 1
    assert sum(x.payload["is_no_change"] for x in menu) == 1
    target = {line_ids[0]: 6, line_ids[1]: economy.military_factories - 6}
    choice = next(x for x in menu if x.payload["line_factories"] == target)
    changed = apply_existing_mil_reassignment(production, continuation, state.checkpoint_date, choice)
    assert all(
        next(x for x in changed["production_lines"] if x["line_id"] == key)["equipment_id"]
        == continuation["production_lines"][key]["equipment_id"]
        for key in line_ids
    )

    fixed = macro("1936-06-01", "1936-06-30", production["production_lines"], continuation)
    whole = macro("1936-06-01", "1936-08-31", changed["production_lines"], continuation)
    first = macro("1936-06-01", "1936-07-15", changed["production_lines"], continuation)
    second = macro("1936-07-16", "1936-08-31", changed["production_lines"], first["continuation_state"])
    assert canonical(whole["continuation_state"]) == canonical(second["continuation_state"])
    assert canonical(continuation) == canonical(before["continuation_state"])
    assert dict(whole["history"][0]["line_factories_used"]) == target
    assert dict(fixed["history"][0]["line_factories_used"]) != target
    for key in line_ids:
        assert whole["continuation_state"]["production_lines"][key]["equipment_id"] == continuation["production_lines"][key]["equipment_id"]
        assert whole["continuation_state"]["production_lines"][key]["unit_ic"] == continuation["production_lines"][key]["unit_ic"]
        assert whole["continuation_state"]["production_lines"][key]["efficiency"] >= continuation["production_lines"][key]["efficiency"]

    switched = deepcopy(changed["production_lines"])
    switched[0]["equipment_id"] = options[1].payload["equipment_id"]
    try:
        macro("1936-06-01", "1936-06-02", switched, continuation)
    except ValueError as exc:
        assert "exact switch retention not implemented" in str(exc)
    else:
        raise AssertionError("Macro silently accepted equipment-model switching")

    result = {
        "status": "PASS",
        "boundary": __doc__,
        "country": "ENG",
        "checkpoint_date": state.checkpoint_date,
        "validated_horizon": "1936-08-31",
        "country_fingerprint": country["fingerprint"],
        "source_equipment_options": [options[0].to_dict(), options[1].to_dict()],
        "initial_production": production,
        "macro_before": continuation,
        "line_efficiencies_before": efficiencies,
        "menu_choice_count": len(menu),
        "no_change_choice_count": sum(x.payload["is_no_change"] for x in menu),
        "selected_choice": choice.to_dict(),
        "reassigned_production": changed,
        "fixed_first_day": fixed["history"][0],
        "reassigned_first_day": whole["history"][0],
        "terminal_macro": whole["continuation_state"],
        "macro_chunking_equal": True,
        "model_switch_fails_closed": True,
        "claim": "EXACT Macro continuation; BOUNDED complete two-line existing-MIL assignment menu; NO_MODEL_SWITCH",
    }
    result["fingerprint"] = "existingmilreassignment-" + digest(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("project-root", "shared-src", "hoi4-source", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    with SharedInfrastructureBridge(
        compact_path=args.project_root / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
        hoi4_source=args.hoi4_source,
        shared_src=args.shared_src,
    ) as shared:
        result = acceptance(shared)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps({
            "status": result["status"], "fingerprint": result["fingerprint"],
            "menu_choice_count": result["menu_choice_count"],
            "checkpoint_date": result["checkpoint_date"],
        }), flush=True)


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)
