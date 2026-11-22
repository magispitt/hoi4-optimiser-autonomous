
from __future__ import annotations

import pytest

from hoi4_campaign_orchestrator.playalong_recovery import PlayalongRecoveryError, recover_playalong_checkpoint

ADVISOR_FP = "playalongadvisor-a4f88bff55d69208b837c3e8"
FRONTIER_FP = "integratedplayalongsearch-7e9ac2d667c9c22bf8118f20"
SELECTED = "construction:arms_factory:state120|law:limited_conscription|production:infantry_equipment_1"


def candidate(first, law, prod, deployed, last, training=0.4857629905755751):
    path = f"{first}|{law}|{prod or 'production:auto'}"
    dates = {"construction_1": "1936-04-23", "law": "1936-05-30"}
    if ":arms_factory:" in first:
        dates["production"] = "1936-07-16"
        dates["construction_2"] = "1936-07-16"
    elif ":dockyard:" in first:
        dates["construction_2"] = "1936-06-18"
    else:
        dates["construction_2"] = "1936-08-26"
    return {
        "path_id": path,
        "first_construction_choice_id": first,
        "law_choice_id": law,
        "production_choice_id": prod,
        "second_construction_choice_id": "construction:industrial_complex:state121",
        "decision_dates": dates,
        "fieldable_metrics": {
            "deployed_forces": deployed,
            "last_deployment_date": last,
            "queued_forces": 13 if deployed == 11 else 23,
            "limiting_dimensions": ["training"] if deployed == 11 else ["manpower"],
            "next_unit_training_fill": training,
            "next_unit_equipment_fill": 1.0,
            "next_unit_manpower_fill": 1.0 if deployed == 11 else 0.3090237709266815,
            "final_free_manpower": 110924.3803348275 if deployed == 11 else 0.0,
        },
    }


def frontier():
    arms = "construction:arms_factory:state120"
    civ = "construction:industrial_complex:state120"
    dock = "construction:dockyard:state120"
    limited = "law:limited_conscription"
    volunteer = "law:volunteer_only"
    rows = []
    for prod in ("production:artillery_equipment_1", "production:infantry_equipment_1", "production:support_equipment_1"):
        rows.append(candidate(arms, limited, prod, 11, "1936-08-27" if prod.endswith("infantry_equipment_1") else "1936-08-29", 0.6388838018331003 if prod.endswith("infantry_equipment_1") else 0.4857629905755751))
        rows.append(candidate(arms, volunteer, prod, 1, "1936-04-08", 0.9507869924373534))
    rows += [
        candidate(civ, limited, None, 11, "1936-08-29"),
        candidate(civ, volunteer, None, 1, "1936-04-08", 0.95),
        candidate(dock, limited, None, 11, "1936-08-29"),
        candidate(dock, volunteer, None, 1, "1936-04-08", 0.95),
    ]
    return {"fingerprint": FRONTIER_FP, "candidates": rows}


def advisor():
    return {
        "fingerprint": ADVISOR_FP,
        "country_tag": "ENG",
        "source_frontier_fingerprint": FRONTIER_FP,
        "selected_path_id": SELECTED,
        "validated_through": "1936-09-01",
        "actions": [
            {"date":"1936-02-05","category":"focus","action_id":"focus:ENG_home_defence","instruction":"Start Home Defence."},
            {"date":"1936-06-02","category":"research","action_id":"research:refill:1936-06-02","instruction":"Refill research."},
            {"date":"1936-07-16","category":"production","action_id":"production:infantry_equipment_1","instruction":"Assign MIL."},
        ],
    }


def observed(date="1936-04-23", **kwargs):
    raw = {"country_tag":"ENG", "date":date, "source_advisor_fingerprint":ADVISOR_FP}
    raw.update(kwargs)
    return raw


def test_before_first_branch_reoptimises_to_original_unique_winner():
    r = recover_playalong_checkpoint(advisor(), frontier(), observed("1936-04-22"))
    assert r.classification == "REPRESENTED_BRANCH_REOPTIMISATION"
    assert r.recommended_path_id == SELECTED
    assert [x.action_id for x in r.remaining_branch_actions] == [
        "construction:arms_factory:state120",
        "law:limited_conscription",
        "construction:industrial_complex:state121",
        "production:infantry_equipment_1",
    ]


def test_mil_observed_before_law_still_selects_limited_and_infantry():
    r = recover_playalong_checkpoint(advisor(), frontier(), observed(
        "1936-05-01", first_construction_choice_id="construction:arms_factory:state120"))
    assert r.recommended_path_id == SELECTED
    assert len(r.compatible_path_ids) == 6


def test_civ_divergence_reoptimises_to_civ_limited_branch():
    r = recover_playalong_checkpoint(advisor(), frontier(), observed(
        "1936-05-01", first_construction_choice_id="construction:industrial_complex:state120"))
    assert r.classification == "REPRESENTED_BRANCH_REOPTIMISATION"
    assert r.recommended_path_id == "construction:industrial_complex:state120|law:limited_conscription|production:auto"


def test_volunteer_only_on_mil_path_leaves_three_equal_fieldability_continuations():
    r = recover_playalong_checkpoint(advisor(), frontier(), observed(
        "1936-06-01",
        first_construction_choice_id="construction:arms_factory:state120",
        law_choice_id="law:volunteer_only"))
    assert r.classification == "REPRESENTED_BRANCH_TIE_NO_HIDDEN_TIEBREAK"
    assert r.recommended_path_id is None
    assert len(r.fieldability_best_path_ids) == 3


def test_forced_support_production_matches_one_represented_history():
    r = recover_playalong_checkpoint(advisor(), frontier(), observed(
        "1936-07-20",
        first_construction_choice_id="construction:arms_factory:state120",
        law_choice_id="law:limited_conscription",
        production_choice_id="production:support_equipment_1"))
    assert r.recommended_path_id.endswith("production:support_equipment_1")
    assert len(r.compatible_path_ids) == 1


def test_exact_horizon_checkpoint_matches_selected_candidate():
    r = recover_playalong_checkpoint(advisor(), frontier(), observed(
        "1936-09-01",
        first_construction_choice_id="construction:arms_factory:state120",
        law_choice_id="law:limited_conscription",
        production_choice_id="production:infantry_equipment_1",
        deployed_target_forces=11,
        last_target_deployment_date="1936-08-27",
        queued_target_forces=13,
        limiting_dimensions=["training"],
        next_unit_training_fill=0.6388838018331003,
        next_unit_equipment_fill=1.0,
        next_unit_manpower_fill=1.0,
        final_free_manpower=110924.3803348275,
    ))
    assert r.classification == "EXACT_REPRESENTED_HORIZON_MATCH"
    assert r.recommended_path_id == SELECTED
    assert r.replay_request is None


def test_numeric_horizon_divergence_fails_closed_to_replay():
    r = recover_playalong_checkpoint(advisor(), frontier(), observed(
        "1936-09-01",
        first_construction_choice_id="construction:arms_factory:state120",
        law_choice_id="law:limited_conscription",
        production_choice_id="production:infantry_equipment_1",
        deployed_target_forces=10,
    ))
    assert r.classification == "REPLAY_REQUIRED_NUMERIC_DIVERGENCE"
    assert r.recommended_path_id is None
    assert r.replay_request is not None
    assert r.state_differences[0].field == "deployed_target_forces"


def test_intermediate_numeric_state_fails_closed_because_v063_has_no_intermediate_numeric_golden():
    r = recover_playalong_checkpoint(advisor(), frontier(), observed(
        "1936-07-20",
        first_construction_choice_id="construction:arms_factory:state120",
        law_choice_id="law:limited_conscription",
        production_choice_id="production:infantry_equipment_1",
        deployed_target_forces=7,
    ))
    assert r.classification == "REPLAY_REQUIRED_INTERMEDIATE_NUMERIC_STATE"
    assert r.replay_request is not None


def test_unsupported_branch_fails_closed():
    r = recover_playalong_checkpoint(advisor(), frontier(), observed(
        "1936-05-01", first_construction_choice_id="construction:synthetic_refinery:state120"))
    assert r.classification == "FAIL_CLOSED_UNSUPPORTED_DIVERGENCE"
    assert r.replay_request is not None


def test_missing_irreversible_choice_after_decision_date_is_insufficient():
    r = recover_playalong_checkpoint(advisor(), frontier(), observed("1936-05-01"))
    assert r.classification == "INSUFFICIENT_OBSERVED_HISTORY"


def test_second_construction_outside_fixed_v062_choice_fails_closed():
    r = recover_playalong_checkpoint(advisor(), frontier(), observed(
        "1936-08-01",
        completed_action_ids=[
            "construction:arms_factory:state120",
            "law:limited_conscription",
            "production:infantry_equipment_1",
            "construction:arms_factory:state121",
        ]))
    assert r.classification == "FAIL_CLOSED_UNSUPPORTED_DIVERGENCE"


def test_beyond_horizon_requires_replay():
    r = recover_playalong_checkpoint(advisor(), frontier(), observed(
        "1936-09-02",
        first_construction_choice_id="construction:arms_factory:state120",
        law_choice_id="law:limited_conscription",
        production_choice_id="production:infantry_equipment_1"))
    assert r.classification == "REPLAY_REQUIRED_BEYOND_VALIDATED_HORIZON"


def test_advisor_fingerprint_mismatch_rejected():
    raw = observed("1936-04-22")
    raw["source_advisor_fingerprint"] = "playalongadvisor-wrong"
    with pytest.raises(PlayalongRecoveryError, match="different advisor fingerprint"):
        recover_playalong_checkpoint(advisor(), frontier(), raw)


def test_on_decision_date_missing_choice_is_recommended_not_treated_as_missing_history():
    r = recover_playalong_checkpoint(advisor(), frontier(), observed("1936-04-23"))
    assert r.recommended_path_id == SELECTED
    assert r.remaining_branch_actions[0].action_id == "construction:arms_factory:state120"


def test_same_day_completed_action_is_not_repeated():
    r = recover_playalong_checkpoint(advisor(), frontier(), observed(
        "1936-04-23", completed_action_ids=["construction:arms_factory:state120"]))
    assert all(x.action_id != "construction:arms_factory:state120" for x in r.remaining_branch_actions)


def test_numeric_divergence_points_to_latest_trusted_machine_checkpoint():
    cps = [
        {"fingerprint":"cp-apr","source_advisor_fingerprint":ADVISOR_FP,"source_frontier_fingerprint":FRONTIER_FP,"owner_state":{"checkpoint_date":"1936-04-23"},"decision_kind":"construction","source_branch_node_fingerprint":"node-apr"},
        {"fingerprint":"cp-jul","source_advisor_fingerprint":ADVISOR_FP,"source_frontier_fingerprint":FRONTIER_FP,"owner_state":{"checkpoint_date":"1936-07-16"},"decision_kind":"construction","source_branch_node_fingerprint":"node-jul"},
    ]
    r = recover_playalong_checkpoint(advisor(), frontier(), observed(
        "1936-09-01",
        first_construction_choice_id="construction:arms_factory:state120",
        law_choice_id="law:limited_conscription",
        production_choice_id="production:infantry_equipment_1",
        deployed_target_forces=10,
    ), owner_checkpoints=cps)
    assert r.classification == "REPLAY_REQUIRED_NUMERIC_DIVERGENCE"
    assert r.replay_request["trusted_owner_checkpoint"]["fingerprint"] == "cp-jul"
    assert r.replay_request["trusted_owner_checkpoint"]["checkpoint_date"] == "1936-07-16"


def test_future_machine_checkpoint_is_not_used_for_earlier_live_report():
    cps = [{"fingerprint":"cp-jul","source_advisor_fingerprint":ADVISOR_FP,"source_frontier_fingerprint":FRONTIER_FP,"owner_state":{"checkpoint_date":"1936-07-16"}}]
    r = recover_playalong_checkpoint(advisor(), frontier(), observed(
        "1936-07-01",
        first_construction_choice_id="construction:arms_factory:state120",
        law_choice_id="law:limited_conscription",
        deployed_target_forces=4,
    ), owner_checkpoints=cps)
    assert r.classification == "REPLAY_REQUIRED_INTERMEDIATE_NUMERIC_STATE"
    assert r.replay_request["trusted_owner_checkpoint"] is None

