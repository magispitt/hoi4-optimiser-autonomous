

from __future__ import annotations

import argparse
import json
from pathlib import Path

from hoi4_campaign_orchestrator import (
    AutonomousSimpleCountryPolicyEngine,
    CountryPolicyBounds,
    CountryPolicyObjective,
    SharedInfrastructureBridge,
    SimpleCountryPolicyRequest,
    UnifiedRollingCountryCoordinator,
)


def request() -> SimpleCountryPolicyRequest:
    return SimpleCountryPolicyRequest(
        "ENG", "1936-01-01", "1937-01-01",
        (
            CountryPolicyObjective("equipment", "total_produced_equipment", "maximize"),
            CountryPolicyObjective("civ", "final_civilian_factories", "maximize"),
            CountryPolicyObjective("pp", "final_political_power", "maximize"),
        ),
        CountryPolicyBounds(
            max_focus_choices=2,
            max_research_schedules=2,
            max_law_choices=2,
            max_construction_choices=3,
            max_production_choices=2,
            max_policies=48,
            max_research_ahead_years=0,
        ),
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--compact", required=True, type=Path)
    ap.add_argument("--source", required=True, type=Path)
    ap.add_argument("--shared-src", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path)
    args = ap.parse_args()

    with SharedInfrastructureBridge(
        compact_path=args.compact,
        hoi4_source=args.source,
        shared_src=args.shared_src,
    ) as shared:
        base = AutonomousSimpleCountryPolicyEngine(shared)
        proof = UnifiedRollingCountryCoordinator(shared, base).prove_unified_calendar(
            request(),
            focus_completions=3,
            research_decision_batches=2,
            construction_completions=2,
            max_focus_choices=5,
            max_research_choices_per_slot=3,
            max_construction_choices=5,
        )
    payload = {
        "game_version": "1.19.2",
        "acceptance": "ENG_1936_UNIFIED_DATED_ROLLING_COUNTRY",
        "proof": proof.to_dict(),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

