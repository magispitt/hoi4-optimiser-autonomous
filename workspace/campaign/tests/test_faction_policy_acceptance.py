

from __future__ import annotations

from copy import deepcopy
from datetime import date
import json
import os
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator import (
    ExactFactionPolicySearchEngine,
    FactionMemberContinuation,
    FactionPolicyCheckpoint,
    FactionPolicyFrontier,
    FactionPolicyRequest,
    FactionState,
)
from hoi4_campaign_orchestrator.model import canonical_json
from hoi4_campaign_orchestrator.version import (
    EXPECTED_CONTEXT_SOURCE_SHA256, EXPECTED_SOURCE_SET_SHA256, GAME_VERSION,
)
from hoi4_shared_context import (
    CountryStateCompiler, CountryStateRequest, ResearchTimelineOracle,
    StartingRelationshipCompiler, TechnologyCatalog,
)


ROOT = Path(os.environ.get("HOI4_PROJECT_ROOT", "")) if os.environ.get("HOI4_PROJECT_ROOT") else None
WORKSPACE = Path(__file__).resolve().parents[3]
VALIDATION = WORKSPACE / "components" / "campaign_orchestrator" / "reference" / "FACTION_POLICY_FRONTIER_V03_VALIDATION_1.19.2.json"
pytestmark = pytest.mark.skipif(
    ROOT is None or not ROOT.exists(),
    reason="set HOI4_PROJECT_ROOT to run ENG/CAN FactionPolicyFrontier acceptance",
)


def _country_states() -> dict[str, dict]:
    compiler = CountryStateCompiler(
        ROOT / "HOI4 basic information.zip",
        ROOT / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
    )
    return {
        tag: compiler.compile(CountryStateRequest(
            tag, date(1936, 1, 1), date(1936, 1, 1), ("Together for Victory",),
        )).to_dict()
        for tag in ("CAN", "ENG")
    }


def _member(country: dict) -> FactionMemberContinuation:
    tag = country["country_tag"]
    continuation = {
        "continuation_version": "0.1.0", "next_date": "1936-01-01",
        "country_state": deepcopy(country), "country_markers": {},
        "commander_profiles": deepcopy(country.get("commander_profiles", [])),
        "oob_refs": deepcopy(country.get("oob_refs", {})),
        "source_event_state": {"country_state": deepcopy(country), "country_event_audit": [],
                               "processed_through": "1935-12-31"},
        "research_continuation": {}, "macro_continuation": {}, "force_continuation": {},
        "construction_sites": [], "policy_option_ids": {},
    }
    return FactionMemberContinuation.from_continuation(
        country_tag=tag, continuation_state=continuation,
        scenario_start_date="1936-01-01", scenario_end_date="1936-01-01", scenario_seed=7,
        game_version=GAME_VERSION, source_set_sha256=EXPECTED_SOURCE_SET_SHA256,
        context_source_sha256=EXPECTED_CONTEXT_SOURCE_SHA256, country_policy_version="0.1.0",
        origin_frontier_fingerprint=f"source-starting-state-{country['fingerprint']}",
        origin_candidate_fingerprint=f"source-country-state-{country['fingerprint']}",
    )


def _base(states: dict[str, dict], reverse: bool = False) -> FactionState:
    tags = ("ENG", "CAN") if reverse else ("CAN", "ENG")
    return FactionState.compose(
        faction_id="faction_template_allies",
        scenario_id="eng-can-commonwealth-research-1936-01-01",
        members=tuple(_member(states[tag]) for tag in tags),
    )


def test_eng_can_exact_two_by_two_faction_policy_frontier_acceptance():
    expected = json.loads(VALIDATION.read_text(encoding="utf-8"))
    compact = ROOT / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt"
    source = ROOT / "HOI4 basic information.zip"
    states = _country_states()
    relationship_compiler = StartingRelationshipCompiler(source, compact)
    relationship = relationship_compiler.compile(
        ("ENG", "CAN"), enabled_dlcs=("Together for Victory",),
        technology_sharing_group_ids=("commonwealth_research",),
    )
    formula = relationship_compiler.technology_sharing_formula("commonwealth_research")
    catalog = TechnologyCatalog.from_file(compact)
    engine = ExactFactionPolicySearchEngine(ResearchTimelineOracle(catalog))
    request = FactionPolicyRequest()
    base = _base(states)

    full = engine.search(
        request, base_faction=base, relationship_snapshot=relationship, formula=formula,
    )
    checkpoint = engine.checkpoint(
        request, after=2, base_faction=base, relationship_snapshot=relationship, formula=formula,
    )
    resumed = engine.resume(
        FactionPolicyCheckpoint.from_dict(json.loads(json.dumps(checkpoint.to_dict()))),
        base_faction=base, relationship_snapshot=relationship, formula=formula,
    )
    reversed_result = engine.search(
        request, base_faction=_base(states, reverse=True),
        relationship_snapshot=relationship, formula=formula,
    )
    round_trip = FactionPolicyFrontier.from_dict(json.loads(json.dumps(full.to_dict())))
    assert canonical_json(full.to_dict()) == canonical_json(resumed.to_dict())
    assert canonical_json(full.to_dict()) == canonical_json(reversed_result.to_dict())
    assert canonical_json(full.to_dict()) == canonical_json(round_trip.to_dict())

    axes = {tag: [row.technology_id for row in options] for tag, options in full.universe.axes}
    assert axes == expected["generated_choices"] == {
        "CAN": ["basic_fortification_tech", "electronic_mechanical_engineering"],
        "ENG": ["basic_fortification_tech", "basic_machine_tools"],
    }
    for tag, options in full.universe.axes:
        held = set(states[tag]["technologies"])
        for option in options:
            record = catalog.records[option.technology_id]
            assert option.source in {
                "common/technologies/industry.txt",
                "common/technologies/electronic_mechanical_engineering.txt",
            }
            assert record.start_year is None or record.start_year <= 1936
            assert option.technology_id not in held
            assert all(item in held for item in record.prerequisite_all)
            assert not record.prerequisite_any or any(item in held for item in record.prerequisite_any)

    assert "electronic_mechanical_engineering" in states["ENG"]["technologies"]
    assert "basic_fortification_tech" not in states["ENG"]["technologies"]
    assert relationship.technology_sharing_eligibility("CAN", "commonwealth_research").eligible
    assert len(full.universe.production_option_tuples) == 4
    assert full.universe.production_option_tuples == full.universe.independent_option_tuples
    assert len(full.candidates) == 4
    assert full.production_enumerator_sha256 == full.independent_enumerator_sha256

    metric_rows = []
    for row in sorted(full.candidates, key=lambda item: item.option_ids):
        metric_rows.append({"options": dict(row.option_ids), "metrics": row.metric_map,
                            "sharing": row.sharing_evaluation["provider_state"]})
        can_option = dict(row.option_ids)["CAN"]
        if can_option.endswith("electronic_mechanical_engineering"):
            assert row.sharing_evaluation["provider_state"] == "PROVEN_POSITIVE"
            assert row.sharing_evaluation["qualifying_member_tags"] == ["ENG"]
            assert row.metric_map["CAN_one_day_progress"] == 1.1
            assert row.sharing_evaluation["causal_progress_delta"] == pytest.approx(0.1)
        else:
            assert row.sharing_evaluation["provider_state"] == "PROVEN_ZERO"
            assert row.sharing_evaluation["qualifying_member_tags"] == []
            assert row.metric_map["CAN_one_day_progress"] == 1.0
            assert row.sharing_evaluation["causal_progress_delta"] == 0.0
        assert row.sharing_evaluation["no_sharing_result"]["continuation_state"]["active_tasks"]["0"]["progress"] == 1.0
        assert row.metric_map["ENG_one_day_progress"] == 1.03
    assert metric_rows == expected["candidate_metrics"]

    def dominates(a, b):
        return all(a.metric_map[key] >= b.metric_map[key] for key in a.metric_map) and any(
            a.metric_map[key] > b.metric_map[key] for key in a.metric_map
        )
    independent_frontier = tuple(sorted(
        (row for row in full.candidates if not any(
            other.policy_id != row.policy_id and dominates(other, row) for other in full.candidates
        )), key=lambda row: row.policy_id,
    ))
    assert full.frontier == independent_frontier
    assert [row.policy_id for row in full.frontier] == expected["frontier_policy_ids"]
    assert full.universe.universe_sha256 == expected["universe_sha256"]
    assert full.universe.fingerprint == expected["universe_fingerprint"]
    assert checkpoint.fingerprint == expected["halfway_checkpoint_fingerprint"]
    assert full.fingerprint == expected["frontier_fingerprint"]
    assert expected["faction_state_v01_frozen_fingerprint"] == "factionstate-6151bdd7e977ef979e1bb86a"
    assert expected["faction_research_sharing_v02_frozen_fingerprint"] == "factionstatev02-44185ad7a16dfe7f57a302e3"

