from __future__ import annotations

"""Source-backed v0.75 player-decision boundary acceptance worker.

This helper intentionally terminates with ``os._exit`` after flushing its small
status artifact.  Parsing the full HOI4 source creates a very large object graph;
normal interpreter shutdown can spend a long time garbage-collecting that graph
after the acceptance result has already been produced.  Explicit process exit is
a test-harness optimization only and does not change optimiser semantics.
"""

import argparse
import json
import os
from pathlib import Path
import sys
import traceback

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE_ROOT / "src"))

from hoi4_campaign_orchestrator import (  # noqa: E402
    AutonomousSimpleCountryPolicyEngine,
    CountryPolicyBounds,
    CountryPolicyObjective,
    ExactIncrementalMilProductionChoiceSearchEngine,
    SharedInfrastructureBridge,
    SimpleCountryPolicyRequest,
    UnifiedRollingCountryCoordinator,
)
from hoi4_campaign_orchestrator.checkpoint_recursive_replan_search import (  # noqa: E402
    ExactRecursiveCheckpointReplanSearchEngine,
)
from hoi4_campaign_orchestrator.model import canonical_json  # noqa: E402
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState  # noqa: E402


def _request() -> SimpleCountryPolicyRequest:
    return SimpleCountryPolicyRequest(
        "ENG", "1936-01-01", "1937-01-01",
        (
            CountryPolicyObjective("mil_ic", "mil_production_ic", "maximize"),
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


def _predecessor_request() -> SimpleCountryPolicyRequest:
    # Exact source-backed request recovered from the frozen v0.73 acceptance.
    # Keep this explicit: changing these breadth limits changes request/action-universe
    # fingerprints even when the resulting mechanics happen to be the same.
    return SimpleCountryPolicyRequest(
        "ENG", "1936-01-01", "1937-01-01",
        (
            CountryPolicyObjective("mil", "final_military_factories", "maximize"),
            CountryPolicyObjective("civ", "final_civilian_factories", "maximize"),
            CountryPolicyObjective("pp", "final_political_power", "maximize"),
        ),
        CountryPolicyBounds(
            max_focus_choices=2,
            max_research_schedules=2,
            max_law_choices=2,
            max_construction_choices=2,
            max_production_choices=2,
            max_policies=128,
            max_research_ahead_years=0,
        ),
    )


def _write_status(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True)
        fh.write("\n")
        fh.flush()
        os.fsync(fh.fileno())


def run(args: argparse.Namespace) -> dict:
    request = _request()
    expected = json.loads(args.expected.read_text(encoding="utf-8"))
    predecessor_expected_path = PACKAGE_ROOT / "reference" / "V073_RECURSIVE_CHECKPOINT_SOURCE_ACCEPTANCE_1.19.2.json"
    predecessor_expected = json.loads(predecessor_expected_path.read_text(encoding="utf-8"))
    source = args.hoi4_source if args.hoi4_source is not None else args.project_root / "HOI4 basic information.zip"
    with SharedInfrastructureBridge(
        compact_path=args.project_root / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
        hoi4_source=source,
        shared_src=args.shared_src,
    ) as shared:
        coordinator = UnifiedRollingCountryCoordinator(shared, AutonomousSimpleCountryPolicyEngine(shared))

        # v0.75 player-decision acceptance.
        branch = ExactIncrementalMilProductionChoiceSearchEngine(coordinator)
        root = branch.build_first_construction_node(
            request, max_focus_choices=2, max_construction_choices=3
        )
        state = PlayalongOwnerState.from_branch_node(root, include_replan_dependencies=True)
        engine = ExactRecursiveCheckpointReplanSearchEngine(coordinator)
        result = engine.search(
            request,
            state,
            end_date="1936-07-01",
            max_replan_depth=12,
            max_portfolios_per_boundary=64,
            max_segment_evaluations=4096,
            include_political_noop=True,
            max_focus_choices=1,
            max_research_choices_per_slot=2,
            political_candidates=(),
            boundary_mode="player_decisions",
        )
        actual = result.to_dict()
        if canonical_json(actual) != canonical_json(expected):
            raise AssertionError(
                f"source acceptance drift: actual={result.fingerprint} expected={expected.get('fingerprint')}"
            )
        kinds = {
            kind
            for candidate in result.candidates
            for step in candidate.steps
            for kind in step.boundary_event_kinds
        }
        if not {"research", "construction", "focus"}.issubset(kinds):
            raise AssertionError(f"missing expected player-decision boundary kinds: {sorted(kinds)}")
        for candidate in result.candidates:
            for step in candidate.steps:
                techs = [str(x.payload.get("technology_id")) for x in step.portfolio.research_actions]
                if len(techs) != len(set(techs)):
                    raise AssertionError(f"duplicate technology in one research portfolio: {techs}")

        # Exact v0.73/v0.74 construction-only predecessor guard, in the same parsed
        # source session so the release barrier does not pay a second source-load cost.
        predecessor_request = _predecessor_request()
        predecessor_branch = ExactIncrementalMilProductionChoiceSearchEngine(coordinator)
        predecessor_root = predecessor_branch.build_first_construction_node(
            predecessor_request, max_focus_choices=2, max_construction_choices=2
        )
        predecessor_state = PlayalongOwnerState.from_branch_node(
            predecessor_root, include_replan_dependencies=True
        )
        predecessor_engine = ExactRecursiveCheckpointReplanSearchEngine(coordinator)
        predecessor = predecessor_engine.search(
            predecessor_request, predecessor_state,
            end_date="1936-09-01",
            max_replan_depth=1,
            max_portfolios_per_boundary=4096,
            max_segment_evaluations=20000,
            include_political_noop=True,
            max_focus_choices=2,
            max_research_choices_per_slot=1,
            political_candidates=(),
            boundary_mode="construction_only",
        )
        if canonical_json(predecessor.to_dict()) != canonical_json(predecessor_expected):
            raise AssertionError(
                f"v0.73 predecessor drift: actual={predecessor.fingerprint} "
                f"expected={predecessor_expected.get('fingerprint')}"
            )

        return {
            "status": "PASS",
            "fingerprint": result.fingerprint,
            "boundary_event_kinds": sorted(kinds),
            "audit": result.audit.to_dict(),
            "predecessor_fingerprint": predecessor.fingerprint,
            "predecessor_byte_exact": True,
        }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project-root", type=Path, required=True)
    ap.add_argument("--shared-src", type=Path, required=True)
    ap.add_argument("--hoi4-source", type=Path, default=None)
    ap.add_argument("--expected", type=Path, required=True)
    ap.add_argument("--status-output", type=Path, required=True)
    args = ap.parse_args()
    code = 0
    try:
        payload = run(args)
    except BaseException as exc:  # capture failure before explicit process exit
        code = 1
        payload = {
            "status": "FAIL",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
    _write_status(args.status_output, payload)
    sys.stdout.write(json.dumps(payload, sort_keys=True) + "\n")
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


if __name__ == "__main__":
    main()
