from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import os
import json
from pathlib import Path

import pytest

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

ROOT = Path(os.environ.get("HOI4_PROJECT_ROOT", "")) if os.environ.get("HOI4_PROJECT_ROOT") else None
SOURCE = Path(os.environ.get("HOI4_EXTRACTED_SOURCE", "")) if os.environ.get("HOI4_EXTRACTED_SOURCE") else None
SHARED_SRC = Path(os.environ.get("HOI4_SHARED_SRC", "")) if os.environ.get("HOI4_SHARED_SRC") else None
EXPECTED = Path(__file__).resolve().parents[1] / "reference" / "V074_ACTION_PREPARATION_CACHE_SOURCE_ACCEPTANCE_1.19.2.json"
pytestmark = pytest.mark.skipif(
    ROOT is None or not ROOT.exists() or SHARED_SRC is None or not SHARED_SRC.exists(),
    reason="set HOI4_PROJECT_ROOT and HOI4_SHARED_SRC to run v0.74 source cache acceptance",
)


def _request():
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


def _source_path():
    if SOURCE is not None and SOURCE.exists():
        return SOURCE
    return ROOT / "HOI4 basic information.zip"


def _semantics(universe):
    return canonical_json({
        "focus": [x.to_dict() for x in universe.focus_actions],
        "research": [x.to_dict() for x in universe.research_actions],
        "construction": [x.to_dict() for x in universe.construction_actions],
        "production": [x.to_dict() for x in universe.production_actions],
        "political": [x.to_dict() for x in universe.political_actions],
        "axis_status": dict(universe.axis_status),
    })


def test_source_backed_pending_mil_menu_factorizes_across_unrelated_production_provenance():
    request = _request()
    with SharedInfrastructureBridge(
        compact_path=ROOT / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
        hoi4_source=_source_path(),
        shared_src=SHARED_SRC,
    ) as shared:
        coordinator = UnifiedRollingCountryCoordinator(shared, AutonomousSimpleCountryPolicyEngine(shared))
        branch = ExactIncrementalMilProductionChoiceSearchEngine(coordinator)
        root = branch.build_first_construction_node(request, max_focus_choices=2, max_construction_choices=3)
        mil_first = [x for x in root.decision_menu if ":arms_factory:" in x]
        assert len(mil_first) == 1
        production_node = branch.advance_construction_choice_to_next_node(
            request, root, mil_first[0], max_focus_choices=2,
            max_research_choices_per_slot=3, max_construction_choices=3,
        )
        state1 = PlayalongOwnerState.from_branch_node(production_node, include_replan_dependencies=True)
        assert int(dict(state1.production).get("pending_new_mil_factories", 0)) == 1
        prod2 = deepcopy(dict(state1.production))
        prod2.setdefault("allocation_audit", []).append({"v074_cache_probe": "unrelated_provenance_only"})
        state2 = replace(state1, production=prod2)
        assert state1.fingerprint != state2.fingerprint

        kwargs = dict(
            max_focus_choices=2,
            max_research_choices_per_slot=3,
            pending_unassigned_military_factories=1,
            political_candidates=(),
        )
        enabled = CheckpointConditionedActionGenerator(coordinator, enable_preparation_cache=True)
        e1 = enabled.generate(request, state1, **kwargs)
        e2 = enabled.generate(request, state2, **kwargs)
        assert _semantics(e1) == _semantics(e2)
        ea = enabled.preparation_cache_audit()
        assert ea["stages"]["production"]["misses"] == 1
        assert ea["stages"]["production"]["hits"] == 1
        assert ea["stages"]["combined_country"]["hits"] == 1

        disabled = CheckpointConditionedActionGenerator(coordinator, enable_preparation_cache=False)
        d1 = disabled.generate(request, state1, **kwargs)
        d2 = disabled.generate(request, state2, **kwargs)
        assert _semantics(e1) == _semantics(d1)
        assert _semantics(e2) == _semantics(d2)
        da = disabled.preparation_cache_audit()
        assert da["stages"]["production"]["bypasses"] == 2

        expected = json.loads(EXPECTED.read_text(encoding="utf-8"))
        assert root.fingerprint == expected["source_root_node_fingerprint"]
        assert production_node.fingerprint == expected["pending_mil_node_fingerprint"]
        assert state1.fingerprint == expected["state_a_fingerprint"]
        assert enabled.preparation_cache_audit() == expected["enabled_cache_audit"]
        assert disabled.preparation_cache_audit() == expected["disabled_cache_audit"]
        assert [x.option_id for x in e1.production_actions] == expected["production_option_ids"]
