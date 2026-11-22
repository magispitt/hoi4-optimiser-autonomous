from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path

from hoi4_campaign_orchestrator import (
    AutonomousSimpleCountryPolicyEngine,
    CheckpointConditionedActionGenerator,
    CountryPolicyBounds,
    CountryPolicyObjective,
    ExactIncrementalMilProductionChoiceSearchEngine,
    PlayalongOwnerState,
    SharedInfrastructureBridge,
    SimpleCountryPolicyRequest,
    UnifiedRollingCountryCoordinator,
)
from hoi4_campaign_orchestrator.model import canonical_json


def _request() -> SimpleCountryPolicyRequest:
    return SimpleCountryPolicyRequest(
        "ENG", "1936-01-01", "1937-01-01",
        (
            CountryPolicyObjective("mil_ic", "mil_production_ic", "maximize"),
            CountryPolicyObjective("civ", "final_civilian_factories", "maximize"),
            CountryPolicyObjective("pp", "final_political_power", "maximize"),
        ),
        CountryPolicyBounds(
            max_focus_choices=2, max_research_schedules=2, max_law_choices=2,
            max_construction_choices=3, max_production_choices=2, max_policies=48,
            max_research_ahead_years=0,
        ),
    )


def _semantics(universe) -> dict:
    return {
        "focus": [x.to_dict() for x in universe.focus_actions],
        "research": [x.to_dict() for x in universe.research_actions],
        "construction": [x.to_dict() for x in universe.construction_actions],
        "production": [x.to_dict() for x in universe.production_actions],
        "political": [x.to_dict() for x in universe.political_actions],
        "axis_status": dict(universe.axis_status),
    }


def _fingerprint(prefix: str, payload) -> str:
    return prefix + sha256(canonical_json(payload).encode()).hexdigest()[:24]


def build(compact: Path, source: Path, shared_src: Path) -> dict:
    request = _request()
    with SharedInfrastructureBridge(compact_path=compact, hoi4_source=source, shared_src=shared_src) as shared:
        coordinator = UnifiedRollingCountryCoordinator(shared, AutonomousSimpleCountryPolicyEngine(shared))
        branch = ExactIncrementalMilProductionChoiceSearchEngine(coordinator)
        root = branch.build_first_construction_node(request, max_focus_choices=2, max_construction_choices=3)
        mil_first = [x for x in root.decision_menu if ":arms_factory:" in x]
        if len(mil_first) != 1:
            raise RuntimeError("expected exactly one bounded first MIL choice")
        production_node = branch.advance_construction_choice_to_next_node(
            request, root, mil_first[0], max_focus_choices=2,
            max_research_choices_per_slot=3, max_construction_choices=3,
        )
        state_a = PlayalongOwnerState.from_branch_node(production_node, include_replan_dependencies=True)
        if int(dict(state_a.production).get("pending_new_mil_factories", 0)) != 1:
            raise RuntimeError("source node does not have one pending new MIL")
        production_b = deepcopy(dict(state_a.production))
        production_b.setdefault("allocation_audit", []).append({"v074_cache_probe": "unrelated_provenance_only"})
        state_b = replace(state_a, production=production_b)

        kwargs = dict(
            max_focus_choices=2, max_research_choices_per_slot=3,
            pending_unassigned_military_factories=1, political_candidates=(),
        )
        enabled = CheckpointConditionedActionGenerator(coordinator, enable_preparation_cache=True)
        e_a = enabled.generate(request, state_a, **kwargs)
        e_b = enabled.generate(request, state_b, **kwargs)
        disabled = CheckpointConditionedActionGenerator(coordinator, enable_preparation_cache=False)
        d_a = disabled.generate(request, state_a, **kwargs)
        d_b = disabled.generate(request, state_b, **kwargs)

        sem_ea, sem_eb = _semantics(e_a), _semantics(e_b)
        sem_da, sem_db = _semantics(d_a), _semantics(d_b)
        if not (canonical_json(sem_ea) == canonical_json(sem_eb) == canonical_json(sem_da) == canonical_json(sem_db)):
            raise RuntimeError("cache-enabled/disabled action semantics differ")

        return {
            "game_version": "1.19.2",
            "status": "SOURCE_BACKED_EXACT_ACTION_PREPARATION_FACTORIZATION_ACCEPTANCE",
            "boundary": "TWO DISTINCT FULL OWNER STATES DIFFER ONLY IN IRRELEVANT PRODUCTION PROVENANCE; CACHE REUSE IS PER COMPLETE DIRECT MENU DEPENDENCY PAYLOAD; NO STATE SYMMETRY OR HEURISTIC PRUNING",
            "source_root_node_fingerprint": root.fingerprint,
            "pending_mil_node_fingerprint": production_node.fingerprint,
            "checkpoint_date": state_a.checkpoint_date,
            "state_a_fingerprint": state_a.fingerprint,
            "state_b_fingerprint": state_b.fingerprint,
            "states_are_distinct": state_a.fingerprint != state_b.fingerprint,
            "pending_new_mil_factories": 1,
            "semantic_action_universe_fingerprint": _fingerprint("v074actionsemantics-", sem_ea),
            "production_option_ids": [x.option_id for x in e_a.production_actions],
            "enabled_cache_audit": enabled.preparation_cache_audit(),
            "disabled_cache_audit": disabled.preparation_cache_audit(),
            "assertions": {
                "cache_on_off_semantics_identical": True,
                "distinct_full_states_share_combined_country_preparation": enabled.preparation_cache_audit()["stages"]["combined_country"]["hits"] == 1,
                "distinct_full_states_share_production_option_discovery": enabled.preparation_cache_audit()["stages"]["production"]["hits"] == 1,
                "uncached_oracle_executes_production_discovery_twice": disabled.preparation_cache_audit()["stages"]["production"]["bypasses"] == 2,
            },
        }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--compact", type=Path, required=True)
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--shared-src", type=Path, required=True)
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    result = build(args.compact, args.source, args.shared_src)
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
