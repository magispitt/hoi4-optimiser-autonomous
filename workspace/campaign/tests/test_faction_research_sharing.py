

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from datetime import date
import json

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
    AutonomyStateProvenance,
    CountryStartingRelationship,
    FactionMembershipProvenance,
    RelationshipSourceReference,
    ResearchTimelineOracle,
    StartingRelationshipSnapshot,
    SubjectAutonomyProvenance,
    TechnologyCatalog,
    TechnologySharingCondition,
    TechnologySharingFormulaProvenance,
    TechnologySharingGroupProvenance,
    TechnologySharingMembershipProvenance,
)


REF = RelationshipSourceReference("fixture.txt", 1, "b" * 64)


def _continuation(tag: str, technologies: tuple[str, ...]) -> dict:
    return {
        "continuation_version": "0.1.0",
        "next_date": "1936-01-01",
        "country_state": {
            "country_tag": tag,
            "game_version": GAME_VERSION,
            "source_set_sha256": EXPECTED_CONTEXT_SOURCE_SHA256,
            "target_date": "1936-01-01",
            "research_slots": 3,
            "technologies": list(technologies),
            "modifier_patches": [],
        },
        "country_markers": {"sentinel": tag},
        "commander_profiles": [],
        "oob_refs": {},
        "source_event_state": {"country_state": {"country_tag": tag}, "country_event_audit": []},
        "research_continuation": {},
        "macro_continuation": {"sentinel": tag},
        "force_continuation": {"sentinel": tag},
        "construction_sites": [{"sentinel": tag}],
        "policy_option_ids": {"fixture": tag},
    }


def _member(tag: str, technologies: tuple[str, ...]) -> FactionMemberContinuation:
    return FactionMemberContinuation.from_continuation(
        country_tag=tag,
        continuation_state=_continuation(tag, technologies),
        scenario_start_date="1936-01-01", scenario_end_date="1936-01-01", scenario_seed=7,
        game_version=GAME_VERSION, source_set_sha256=EXPECTED_SOURCE_SET_SHA256,
        context_source_sha256=EXPECTED_CONTEXT_SOURCE_SHA256, country_policy_version="0.1.0",
        origin_frontier_fingerprint=f"source-frontier-{tag}",
        origin_candidate_fingerprint=f"source-candidate-{tag}",
    )


def _faction(reverse: bool = False, *, can_techs: tuple[str, ...] = (),
             eng_techs: tuple[str, ...] = ("electronic_mechanical_engineering",),
             extra_members: tuple[tuple[str, tuple[str, ...]], ...] = ()) -> FactionState:
    rows = tuple(sorted(
        (_member("CAN", can_techs), _member("ENG", eng_techs),
         *(_member(tag, technologies) for tag, technologies in extra_members)),
        key=lambda row: row.country_tag,
    ))
    if reverse:
        rows = tuple(reversed(rows))
    return FactionState.compose(
        faction_id="allies", scenario_id="eng-can-sharing-1936-01-01", members=rows,
    )


def _relationship(*, can_membership: bool = True,
                  extra_memberships: tuple[tuple[str, bool], ...] = ()) -> StartingRelationshipSnapshot:
    faction_can = FactionMembershipProvenance(
        "faction_template_allies", "Allies", "ENG", "CAN", REF, REF, REF,
    )
    faction_eng = replace(faction_can, country_tag="ENG")
    can_memberships = (
        (TechnologySharingMembershipProvenance("CAN", "commonwealth_research", REF),)
        if can_membership else ()
    )
    countries = [
        CountryStartingRelationship(
            "CAN", faction_can,
            SubjectAutonomyProvenance("CAN", "ENG", "autonomy_dominion", 0.4, REF, REF),
            can_memberships,
        ),
        CountryStartingRelationship(
            "ENG", faction_eng, None,
            (TechnologySharingMembershipProvenance("ENG", "commonwealth_research", REF),),
        ),
    ]
    for tag, explicit_member in extra_memberships:
        memberships = (
            (TechnologySharingMembershipProvenance(tag, "commonwealth_research", REF),)
            if explicit_member else ()
        )
        countries.append(CountryStartingRelationship(
            tag, replace(faction_can, country_tag=tag), None, memberships,
        ))
    return StartingRelationshipSnapshot(
        "1936-01-01", ("Together for Victory",), EXPECTED_SOURCE_SET_SHA256,
        EXPECTED_CONTEXT_SOURCE_SHA256, "c" * 64,
        (
            AutonomyStateProvenance("autonomy_dominion", 0.8, REF),
            AutonomyStateProvenance("autonomy_puppet", 0.4, REF),
        ),
        tuple(sorted(countries, key=lambda row: row.country_tag)),
        (TechnologySharingGroupProvenance(
            "commonwealth_research",
            (
                TechnologySharingCondition("is_in_faction_with", "=", "ENG", REF),
                TechnologySharingCondition("compare_autonomy_state", ">", "autonomy_puppet", REF),
            ),
            REF,
        ),),
    )


def _formula(*, categories: tuple[str, ...] = (), per_country_bonus: float = 0.1,
             max_bonus: float = 0.5) -> TechnologySharingFormulaProvenance:
    return TechnologySharingFormulaProvenance(
        "commonwealth_research", per_country_bonus, max_bonus, categories,
        EXPECTED_SOURCE_SET_SHA256, "d" * 64, REF, REF, REF,
    )


def _compact(*, source_set_sha256: str | None = None) -> dict:
    provenance = {"target_game_version": "1.19.2"}
    if source_set_sha256 is not None:
        provenance["source_set_sha256"] = source_set_sha256
    return {
        "provenance": provenance,
        "defines": {"NTechnology": {
            "BASE_TECH_COST": 110, "BASE_RESEARCH_POINTS_SAVED": 30,
            "BASE_YEAR_AHEAD_PENALTY_FACTOR": 2, "MIN_RESEARCH_SPEED": 0.1,
        }},
        "records": {"technology": [{
            "id": "electronic_mechanical_engineering",
            "source": "common/technologies/electronic_mechanical_engineering.txt",
            "data": {"research_cost": 1.0, "start_year": 1936, "categories": ["electronics"]},
        }]},
    }


def _transition() -> FactionResearchSharingTransition:
    catalog = TechnologyCatalog(_compact(), test_fixture_id="portable-faction-research-sharing")
    return FactionResearchSharingTransition(
        ResearchTimelineOracle(catalog), allow_test_fixture_catalog=True,
    )


def _apply(base: FactionState | None = None, relationship: StartingRelationshipSnapshot | None = None,
           formula: TechnologySharingFormulaProvenance | None = None):
    return _transition().apply(
        base_faction=base or _faction(),
        relationship_snapshot=relationship or _relationship(),
        formula=formula or _formula(), recipient_tag="CAN",
        technology_id="electronic_mechanical_engineering", slot=0,
    )


def test_exact_bonus_is_handed_to_shared_research_and_changes_one_day_progress():
    state = _apply()
    no_active = state.no_sharing_result["continuation_state"]["active_tasks"]["0"]
    sharing_active = state.sharing_result["continuation_state"]["active_tasks"]["0"]

    assert state.qualifying_member_tags == ("ENG",)
    assert (state.per_country_bonus, state.uncapped_bonus, state.max_bonus, state.applied_bonus) == (
        0.1, 0.1, 0.5, 0.1,
    )
    assert no_active["progress"] == pytest.approx(1.0)
    assert sharing_active["progress"] == pytest.approx(1.1)
    assert no_active["research_speed_factor_addition"] == 0.0
    assert sharing_active["research_speed_factor_addition"] == 0.1


def test_unproven_potential_provider_membership_fails_closed():
    technology = ("electronic_mechanical_engineering",)
    with pytest.raises(FactionResearchSharingError, match="potential provider IRE.*membership.*unproven"):
        _apply(
            _faction(extra_members=(("IRE", technology),)),
            _relationship(extra_memberships=(("IRE", False),)),
        )


def test_nonholder_without_membership_does_not_make_proven_zero_unknown():
    evaluation = _transition().evaluate_provider_bonus(
        base_faction=_faction(eng_techs=(), extra_members=(("IRE", ()),)),
        relationship_snapshot=_relationship(extra_memberships=(("IRE", False),)),
        formula=_formula(), recipient_tag="CAN",
        technology_id="electronic_mechanical_engineering",
    )
    assert evaluation.provider_state == "PROVEN_ZERO"
    assert evaluation.qualifying_member_tags == ()
    assert evaluation.applied_bonus == 0.0


def test_multiple_explicit_holders_count_independently():
    technology = ("electronic_mechanical_engineering",)
    state = _apply(
        _faction(extra_members=(("AST", technology),)),
        _relationship(extra_memberships=(("AST", True),)),
    )
    assert state.qualifying_member_tags == ("AST", "ENG")
    assert state.uncapped_bonus == state.applied_bonus == 0.2


def test_source_maximum_technology_sharing_bonus_caps_uncapped_sum():
    technology = ("electronic_mechanical_engineering",)
    state = _apply(
        _faction(extra_members=(("AST", technology), ("NZL", technology))),
        _relationship(extra_memberships=(("AST", True), ("NZL", True))),
        _formula(per_country_bonus=0.2, max_bonus=0.5),
    )
    assert state.qualifying_member_tags == ("AST", "ENG", "NZL")
    assert state.uncapped_bonus == pytest.approx(0.6)
    assert state.applied_bonus == 0.5


def test_transition_is_pure_idempotent_order_invariant_and_round_trips():
    forward_base = _faction()
    original = deepcopy(forward_base.to_dict())
    first = _apply(forward_base)
    second = _apply(forward_base)
    reverse = _apply(_faction(reverse=True))
    resumed = FactionResearchSharingState.from_dict(json.loads(json.dumps(first.to_dict())))

    assert first.to_dict() == second.to_dict() == reverse.to_dict() == resumed.to_dict()
    assert first.fingerprint == second.fingerprint == reverse.fingerprint == resumed.fingerprint
    assert forward_base.to_dict() == original == first.base_faction.to_dict()
    eng_before = next(row for row in forward_base.members if row.country_tag == "ENG")
    eng_after = next(row for row in first.base_faction.members if row.country_tag == "ENG")
    assert eng_before.to_dict() == eng_after.to_dict()


def test_missing_relationship_or_technology_provenance_fails_closed():
    with pytest.raises(FactionResearchSharingError, match="eligibility is unproven"):
        _apply(relationship=_relationship(can_membership=False))
    with pytest.raises(FactionResearchSharingError, match="already holds"):
        _apply(base=_faction(can_techs=("electronic_mechanical_engineering",)))
    with pytest.raises(FactionResearchSharingError, match="no explicit group member"):
        _apply(base=_faction(eng_techs=()))
    with pytest.raises(FactionResearchSharingError, match="outside the sharing group's"):
        _apply(formula=_formula(categories=("industry",)))


def test_unbound_and_mismatched_catalogs_fail_at_production_coupling_boundary():
    unbound = FactionResearchSharingTransition(
        ResearchTimelineOracle(TechnologyCatalog(_compact())),
    )
    with pytest.raises(FactionResearchSharingError, match="lacks authoritative provenance"):
        unbound.apply(
            base_faction=_faction(), relationship_snapshot=_relationship(), formula=_formula(),
            recipient_tag="CAN", technology_id="electronic_mechanical_engineering",
        )

    mismatched = FactionResearchSharingTransition(
        ResearchTimelineOracle(TechnologyCatalog(_compact(source_set_sha256="e" * 64))),
    )
    with pytest.raises(FactionResearchSharingError, match="source provenance does not match"):
        mismatched.apply(
            base_faction=_faction(), relationship_snapshot=_relationship(), formula=_formula(),
            recipient_tag="CAN", technology_id="electronic_mechanical_engineering",
        )

    fixture_not_permitted = FactionResearchSharingTransition(ResearchTimelineOracle(
        TechnologyCatalog(_compact(), test_fixture_id="not-authorized-at-coupling"),
    ))
    with pytest.raises(FactionResearchSharingError, match="not explicitly permitted"):
        fixture_not_permitted.apply(
            base_faction=_faction(), relationship_snapshot=_relationship(), formula=_formula(),
            recipient_tag="CAN", technology_id="electronic_mechanical_engineering",
        )


def test_active_recipient_task_and_longer_relationship_assumption_fail_closed():
    base = _faction()
    can = next(row for row in base.members if row.country_tag == "CAN")
    raw = can.continuation_state
    raw["research_continuation"] = {
        "next_date": "1936-01-01",
        "active_tasks": {"0": {"technology_id": "some_other_tech"}},
    }
    active_can = _member("CAN", ())
    active_can = FactionMemberContinuation.from_continuation(
        country_tag="CAN", continuation_state=raw,
        scenario_start_date="1936-01-01", scenario_end_date="1936-01-01", scenario_seed=7,
        game_version=GAME_VERSION, source_set_sha256=EXPECTED_SOURCE_SET_SHA256,
        context_source_sha256=EXPECTED_CONTEXT_SOURCE_SHA256, country_policy_version="0.1.0",
        origin_frontier_fingerprint="active-frontier", origin_candidate_fingerprint="active-candidate",
    )
    active_base = FactionState.compose(
        faction_id="allies", scenario_id="eng-can-sharing-1936-01-01",
        members=(active_can, next(row for row in base.members if row.country_tag == "ENG")),
    )
    with pytest.raises(FactionResearchSharingError, match="active recipient tasks"):
        _apply(base=active_base)
    with pytest.raises(FactionResearchSharingError, match="one-day"):
        _transition().apply(
            base_faction=base, relationship_snapshot=_relationship(), formula=_formula(),
            recipient_tag="CAN", technology_id="electronic_mechanical_engineering",
            interval_end=date(1936, 1, 2),
        )


def test_v02_direct_deserialization_cannot_bypass_provenance_or_bonus_invariants():
    state = _apply()
    malformed = state.to_dict()
    malformed.pop("fingerprint")
    malformed["technology_source"] = ""
    with pytest.raises(FactionResearchSharingError, match="technology source provenance"):
        FactionResearchSharingState.from_dict(malformed)

    malformed = state.to_dict()
    malformed.pop("fingerprint")
    malformed["applied_bonus"] = 0.2
    with pytest.raises(FactionResearchSharingError, match="capped research-sharing bonus"):
        FactionResearchSharingState.from_dict(malformed)

    malformed = state.to_dict()
    malformed.pop("fingerprint")
    malformed.pop("technology_catalog_provenance")
    with pytest.raises(FactionResearchSharingError, match="malformed"):
        FactionResearchSharingState.from_dict(malformed)

    changed_compact = _compact()
    changed_compact["records"]["technology"][0]["data"]["research_cost"] = 2.0
    changed_transition = FactionResearchSharingTransition(
        ResearchTimelineOracle(TechnologyCatalog(
            changed_compact, test_fixture_id="portable-faction-research-sharing-changed-cost",
        )),
        allow_test_fixture_catalog=True,
    )
    changed = changed_transition.apply(
        base_faction=_faction(), relationship_snapshot=_relationship(), formula=_formula(),
        recipient_tag="CAN", technology_id="electronic_mechanical_engineering",
    )
    assert changed.fingerprint != state.fingerprint

