

from __future__ import annotations

from copy import deepcopy
from datetime import date
import json
import os
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator import (
    FactionMemberContinuation,
    FactionResearchSharingError,
    FactionResearchSharingState,
    FactionResearchSharingTransition,
    FactionState,
)
from hoi4_campaign_orchestrator.version import (
    EXPECTED_CONTEXT_SOURCE_SHA256,
    EXPECTED_SOURCE_SET_SHA256,
    GAME_VERSION,
)
from hoi4_shared_context import (
    CountryStateCompiler,
    CountryStateRequest,
    ResearchTimelineOracle,
    StartingRelationshipCompiler,
    TechnologyCatalog,
)


ROOT = Path(os.environ.get("HOI4_PROJECT_ROOT", "")) if os.environ.get("HOI4_PROJECT_ROOT") else None
WORKSPACE = Path(__file__).resolve().parents[3]
VALIDATION = WORKSPACE / "components" / "campaign_orchestrator" / "reference" / "FACTION_RESEARCH_SHARING_V02_VALIDATION_1.19.2.json"
pytestmark = pytest.mark.skipif(
    ROOT is None or not ROOT.exists(),
    reason="set HOI4_PROJECT_ROOT to run ENG/CAN research-sharing acceptance",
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
        "continuation_version": "0.1.0",
        "next_date": "1936-01-01",
        "country_state": deepcopy(country),
        "country_markers": {},
        "commander_profiles": deepcopy(country.get("commander_profiles", [])),
        "oob_refs": deepcopy(country.get("oob_refs", {})),
        "source_event_state": {
            "country_state": deepcopy(country),
            "country_event_audit": [],
            "processed_through": "1935-12-31",
        },
        "research_continuation": {},
        "macro_continuation": {},
        "force_continuation": {},
        "construction_sites": [],
        "policy_option_ids": {},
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
    members = tuple(_member(states[tag]) for tag in (("ENG", "CAN") if reverse else ("CAN", "ENG")))
    return FactionState.compose(
        faction_id="faction_template_allies",
        scenario_id="eng-can-commonwealth-research-1936-01-01",
        members=members,
    )


def test_eng_can_one_day_source_backed_research_sharing_acceptance():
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
    transition = FactionResearchSharingTransition(ResearchTimelineOracle(catalog))
    base = _base(states)
    before = deepcopy(base.to_dict())

    technology = catalog.records["electronic_mechanical_engineering"]
    assert technology.source == "common/technologies/electronic_mechanical_engineering.txt"
    assert technology.categories == ("electronics",)
    assert technology.prerequisite_all == technology.prerequisite_any == ()
    assert "electronic_mechanical_engineering" in states["ENG"]["technologies"]
    assert "electronic_mechanical_engineering" not in states["CAN"]["technologies"]
    assert relationship.technology_sharing_eligibility("CAN", "commonwealth_research").eligible

    result = transition.apply(
        base_faction=base, relationship_snapshot=relationship, formula=formula,
        recipient_tag="CAN", technology_id="electronic_mechanical_engineering", slot=0,
    )
    repeated = transition.apply(
        base_faction=base, relationship_snapshot=relationship, formula=formula,
        recipient_tag="CAN", technology_id="electronic_mechanical_engineering", slot=0,
    )
    reversed_result = transition.apply(
        base_faction=_base(states, reverse=True), relationship_snapshot=relationship, formula=formula,
        recipient_tag="CAN", technology_id="electronic_mechanical_engineering", slot=0,
    )
    resumed_base = FactionState.from_dict(json.loads(json.dumps(base.to_dict(), sort_keys=True)))
    resumed_result = transition.apply(
        base_faction=resumed_base, relationship_snapshot=relationship, formula=formula,
        recipient_tag="CAN", technology_id="electronic_mechanical_engineering", slot=0,
    )
    round_trip = FactionResearchSharingState.from_dict(
        json.loads(json.dumps(result.to_dict(), sort_keys=True))
    )

    no_active = result.no_sharing_result["continuation_state"]["active_tasks"]["0"]
    sharing_active = result.sharing_result["continuation_state"]["active_tasks"]["0"]
    assert result.qualifying_member_tags == ("ENG",)
    assert result.applied_bonus == 0.1
    assert no_active["progress"] == expected["no_sharing_progress"] == 1.0
    assert sharing_active["progress"] == expected["sharing_progress"] == 1.1
    assert sharing_active["research_speed_factor_addition"] == 0.1
    assert result.to_dict() == repeated.to_dict() == reversed_result.to_dict()
    assert result.to_dict() == resumed_result.to_dict() == round_trip.to_dict()
    assert base.to_dict() == before == result.base_faction.to_dict()
    assert result.formula.fingerprint == expected["formula_fingerprint"]
    assert result.technology_catalog_provenance.fingerprint == expected["technology_catalog_fingerprint"]
    assert result.technology_catalog_provenance.catalog_content_sha256 == expected["technology_catalog_content_sha256"]
    assert result.technology_catalog_provenance.source_set_sha256 == EXPECTED_SOURCE_SET_SHA256
    assert result.technology_research_cost == expected["technology_research_cost"]
    assert result.technology_start_year == expected["technology_start_year"]
    assert base.fingerprint == expected["base_faction_fingerprint"]
    assert result.fingerprint == expected["faction_state_v02_fingerprint"]
    assert result.no_sharing_result["fingerprint"] == expected["no_sharing_timeline_fingerprint"]
    assert result.sharing_result["fingerprint"] == expected["sharing_timeline_fingerprint"]


def test_source_acceptance_missing_tfv_provenance_fails_closed():
    compact = ROOT / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt"
    source = ROOT / "HOI4 basic information.zip"
    states = _country_states()
    compiler = StartingRelationshipCompiler(source, compact)
    relationship = compiler.compile(
        ("ENG", "CAN"), technology_sharing_group_ids=("commonwealth_research",),
    )
    transition = FactionResearchSharingTransition(
        ResearchTimelineOracle(TechnologyCatalog.from_file(compact))
    )
    with pytest.raises(FactionResearchSharingError, match="eligibility is unproven"):
        transition.apply(
            base_faction=_base(states), relationship_snapshot=relationship,
            formula=compiler.technology_sharing_formula("commonwealth_research"),
            recipient_tag="CAN", technology_id="electronic_mechanical_engineering",
        )

