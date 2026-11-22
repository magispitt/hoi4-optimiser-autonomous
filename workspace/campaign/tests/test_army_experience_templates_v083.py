from dataclasses import replace
from copy import deepcopy

import pytest

from hoi4_campaign_orchestrator.army_experience_templates import (
    ArmyExperienceOwnerState, ArmyExperienceTemplateError,
    TemplateAvailabilityOwnerState, TemplateEditCampaignAction,
    apply_template_edit_to_owner_state, build_template_edit_action,
)
from hoi4_campaign_orchestrator.checkpoint_conditioned_suffix_search import (
    CheckpointConditionedSuffixSearchEngine,
)
from hoi4_campaign_orchestrator.ordinary_force_portfolio import (
    DeploymentTrainingPolicy, ExactTrainingPortfolioSpace,
    OrdinaryForcePortfolioError, SourceTrainingTemplate,
    TemplateEditFactorizedCheckpointPortfolioSpace,
)
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState

from test_checkpoint_conditioned_suffix_search_v071 import FakeCoordinator, state, universe


SOURCE_SET = "d4ca903ff9f9d655d3d78cce321fa5f072ce40c91269dac5ba91d9e8a852d150"


def template(template_id, fp, designer_fp, manpower=6000.0, rifles=600.0):
    return SourceTrainingTemplate(
        template_id, template_id, fp, manpower,
        (("infantry_equipment_1", rifles),), 90.0,
        "history/units/ENG_1936.txt", "exact campaign availability",
        {"candidate": {"stats": {"template_fingerprint": designer_fp}}},
    ).to_dict()


def edited(template_id, fp, designer_fp, cost):
    row = template(template_id, fp, designer_fp, manpower=7000.0, rifles=700.0)
    row["specialist_payload"].update({
        "legality_context": {"technologies": ["infantry_weapons"], "enabled_dlcs": ["By Blood Alone"]},
        "army_xp_edit_cost": cost,
    })
    return row


def candidate(designer_fp, cost):
    return {
        "stats": {"template_fingerprint": designer_fp},
        "legality": {
            "is_legal": True, "context_fingerprint": "legality-context-v083",
            "source_set_sha256": SOURCE_SET, "game_version": "1.19.2",
            "army_xp_edit": {"total": float(cost), "available": None,
                             "affordable": None, "items": []},
        },
    }


def owners(balance=5.0):
    army = ArmyExperienceOwnerState.initial(
        balance, 500.0,
        "EXACT absent starting value in history/countries/ENG - Britain.txt; engine default zero",
    )
    source = (
        template("eng-source-infantry", "source-infantry", "designer-infantry", 9000, 900),
        template("eng-source-colonial", "source-colonial", "designer-colonial"),
    )
    availability = TemplateAvailabilityOwnerState.initial(
        source, "EXACT history/units/ENG_1936.txt starting templates",
    )
    base = state()
    strategic = deepcopy(dict(base.strategic_continuation))
    strategic["army_experience_owner"] = army.to_dict()
    country = deepcopy(dict(base.strategic_country)); country["army_experience"] = balance
    return replace(
        base, strategic_continuation=strategic, strategic_country=country,
        template_availability_owner=availability.to_dict(),
    ), army, availability, source


def action_for(owner, army, availability, source, *, which=0, cost=5.0):
    result = edited(f"eng-edit-{which}", f"edited-{which}", f"designer-edited-{which}", cost)
    return build_template_edit_action(
        decision_date=owner.checkpoint_date, source_template=source[which],
        resulting_template=result, candidate=candidate(f"designer-edited-{which}", cost),
        army_xp_owner=army, template_owner=availability, action_label=f"edit-{which}",
    )


def policies():
    return (
        DeploymentTrainingPolicy("source_minimum", .2, "source define", "minimum"),
        DeploymentTrainingPolicy("full_queue_training", 1.0, "Force owner", "full"),
    )


def test_army_xp_grants_cap_losses_and_split_resume_are_exact():
    zero = ArmyExperienceOwnerState.initial(0, 500, "source default")
    granted = zero.apply_delta(5, date="1936-05-20", event_id="service-focus:L1", source="uk.txt")
    assert granted.balance == 5
    assert ArmyExperienceOwnerState.from_mapping(granted.to_dict()).fingerprint == granted.fingerprint
    split = ArmyExperienceOwnerState.from_mapping(granted.to_dict()).apply_delta(
        600, date="1936-06-01", event_id="cap-test", source="source fixture"
    )
    assert split.balance == 500 and split.transactions[-1]["discarded_above_cap"] == 105
    with pytest.raises(ArmyExperienceTemplateError, match="already applied"):
        granted.apply_delta(5, date="1936-05-20", event_id="service-focus:L1", source="uk.txt")


def test_exact_cost_edit_spends_once_replaces_template_and_survives_owner_roundtrip():
    owner, army, availability, source = owners()
    action = action_for(owner, army, availability, source)
    changed = apply_template_edit_to_owner_state(owner, action.to_checkpoint_action())
    xp = ArmyExperienceOwnerState.from_mapping(changed.strategic_continuation["army_experience_owner"])
    templates = TemplateAvailabilityOwnerState.from_mapping(changed.template_availability_owner)
    assert xp.balance == changed.strategic_country["army_experience"] == 0
    assert "source-infantry" not in templates.fingerprint_set
    assert "edited-0" in templates.fingerprint_set
    assert PlayalongOwnerState.from_mapping(changed.to_dict()).fingerprint == changed.fingerprint
    with pytest.raises(ArmyExperienceTemplateError, match="stale Army XP owner"):
        apply_template_edit_to_owner_state(changed, action.to_checkpoint_action())


def test_sequential_source_grants_then_distinct_template_purchases_resume_exactly():
    owner, zero, availability, source = owners(balance=0)
    first_grant = zero.apply_delta(
        5, date='1936-05-20', event_id='source-grant-1', source='focus source',
    )
    strategic = deepcopy(dict(owner.strategic_continuation))
    strategic['army_experience_owner'] = first_grant.to_dict()
    country = deepcopy(dict(owner.strategic_country)); country['army_experience'] = 5.0
    owner = replace(owner, strategic_continuation=strategic, strategic_country=country)
    first = apply_template_edit_to_owner_state(
        owner, action_for(owner, first_grant, availability, source, which=0).to_checkpoint_action(),
    )
    spent = ArmyExperienceOwnerState.from_mapping(
        first.strategic_continuation['army_experience_owner']
    )
    second_grant = spent.apply_delta(
        5, date='1936-06-20', event_id='source-grant-2', source='focus source',
    )
    strategic = deepcopy(dict(first.strategic_continuation))
    strategic['army_experience_owner'] = second_grant.to_dict()
    country = deepcopy(dict(first.strategic_country)); country['army_experience'] = 5.0
    resumed = replace(first, strategic_continuation=strategic, strategic_country=country)
    available = TemplateAvailabilityOwnerState.from_mapping(
        resumed.template_availability_owner
    )
    second = apply_template_edit_to_owner_state(
        resumed,
        action_for(resumed, second_grant, available, source, which=1).to_checkpoint_action(),
    )
    final = ArmyExperienceOwnerState.from_mapping(
        second.strategic_continuation['army_experience_owner']
    )
    assert final.balance == 0.0
    assert [x['kind'] for x in final.transactions] == [
        'source_effect', 'template_edit_spend', 'source_effect', 'template_edit_spend',
    ]
    assert PlayalongOwnerState.from_mapping(second.to_dict()).fingerprint == second.fingerprint


def test_insufficient_xp_tampered_cost_and_unavailable_baseline_fail_closed():
    owner, army, availability, source = owners(balance=4)
    with pytest.raises(ArmyExperienceTemplateError, match="not affordable"):
        action_for(owner, army, availability, source)
    owner, army, availability, source = owners()
    action = action_for(owner, army, availability, source)
    raw = action.to_dict(); raw["exact_army_xp_cost"] = 4
    with pytest.raises(ArmyExperienceTemplateError, match="differs"):
        TemplateEditCampaignAction.from_mapping(raw)
    missing = TemplateAvailabilityOwnerState.initial((source[1],), "other branch")
    with pytest.raises(ArmyExperienceTemplateError, match="not available"):
        build_template_edit_action(
            decision_date=owner.checkpoint_date, source_template=source[0],
            resulting_template=edited("e", "e", "de", 5), candidate=candidate("de", 5),
            army_xp_owner=army, template_owner=missing, action_label="missing",
        )


def test_two_edits_compete_for_five_xp_and_branch_specific_training_is_factorized():
    owner, army, availability, source = owners()
    actions = tuple(action_for(owner, army, availability, source, which=i).to_checkpoint_action()
                    for i in range(2))
    coordinator = FakeCoordinator(); action_universe = universe(coordinator, owner)
    engine = CheckpointConditionedSuffixSearchEngine(coordinator, object())

    def force_space(branch_owner, _edit):
        available = TemplateAvailabilityOwnerState.from_mapping(
            branch_owner.template_availability_owner
        )
        templates = tuple(SourceTrainingTemplate.from_mapping(x) for x in available.templates)
        return ExactTrainingPortfolioSpace(
            branch_owner.checkpoint_date, templates, policies(), max_new_formations=1,
            template_availability_owner=available.to_dict(),
        )

    space = TemplateEditFactorizedCheckpointPortfolioSpace(
        engine, action_universe, owner, template_edit_actions=actions,
        force_space_factory=force_space, max_nonproduction_portfolios=32,
    )
    rows = tuple(space.iter_portfolios())
    assert space.count == len(rows) == 16 * 15
    assert all(row.template_edit_action is None or row.template_edit_action in actions for row in rows)
    assert not any(isinstance(row.template_edit_action, (tuple, list)) for row in rows)
    receipt = space.stream_receipt()
    assert receipt["distinct_template_edit_actions"] == 2
    assert receipt["branch_force_counts"] == [5, 5, 5]
    assert receipt["peak_materialized_action_count"] == 16


def test_training_space_rejects_a_future_or_stale_template():
    owner, _, availability, source = owners()
    future = SourceTrainingTemplate.from_mapping(edited("future", "future", "future-d", 5))
    with pytest.raises(OrdinaryForcePortfolioError, match="absent"):
        ExactTrainingPortfolioSpace(
            owner.checkpoint_date, (future,), policies(), max_new_formations=1,
            template_availability_owner=availability.to_dict(),
        )


def test_optional_owner_fields_leave_predecessor_serialization_unchanged():
    predecessor = state()
    assert "template_availability_owner" not in predecessor.to_dict()
    assert "army_experience_owner" not in predecessor.strategic_continuation
    clone = PlayalongOwnerState.from_mapping(predecessor.to_dict())
    assert clone.fingerprint == predecessor.fingerprint
