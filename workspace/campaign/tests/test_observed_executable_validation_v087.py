from hashlib import sha256
import json
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator.binary_save_import import StaleObservedOwnerError
from hoi4_campaign_orchestrator.observed_executable_validation import (
    ExactObservedTickAlignedSliceEngine,
    compare_terminal_to_observation,
    exact_tick_aligned_split_resume_check,
)
from hoi4_campaign_orchestrator.observed_save_differential import ObservedSaveDifferential
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState
from hoi4_campaign_orchestrator.save_rooted_playalong import ExactSaveRootedSliceEngine


ROOT = Path(__file__).resolve().parents[1]
ACCEPTANCE = ROOT / "reference/V087_THREE_POINT_EXECUTABLE_ACCEPTANCE_1.19.2.json"


def _acceptance():
    return json.loads(ACCEPTANCE.read_text(encoding="utf-8"))


def test_three_point_acceptance_is_canonical_and_round_trips_owners():
    raw = _acceptance()
    body = dict(raw)
    fingerprint = body.pop("fingerprint")
    expected = "v087threepointacceptance-" + sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    assert fingerprint == expected == "v087threepointacceptance-34a59dfe009d603a0dc99e9b68acf446d26fb814e6cefcd496a6106ea77b3c59"
    assert raw["status"] == "OBSERVED_EXECUTABLE_DIFFERENTIAL_VALIDATED"
    plus1 = raw["fixtures"]["plus1"]
    assert plus1["raw"]["sha256"] == "f3638b52ea731701e4f2175ff4410d80ada2e20133eaf80a713ca5d1f256b730"
    assert plus1["melt"]["sha256"] == "799cce1450138f05db6d5d5c568b45e224f2652a371de93ab28f26307b547181"
    assert PlayalongOwnerState.from_mapping(plus1["root_owner"]).to_dict() == plus1["root_owner"]
    assert all(value["status"] == "SAME_CAMPAIGN_CONCLUSIVE" for value in raw["same_campaign_sequence"].values())


def test_v086_failure_is_preserved_and_v087_endpoint_matches_observation():
    raw = _acceptance()
    baseline = json.loads(
        (ROOT / "reference/V086_REAL_SAVE_ROOTED_PLAYALONG_ACCEPTANCE_1.19.2.json")
        .read_text(encoding="utf-8")
    )
    parent = PlayalongOwnerState.from_mapping(baseline["root_owner"])
    child_root = raw["fixtures"]["plus1"]["root_owner"]["save_root_owner"]
    old = ExactSaveRootedSliceEngine().search(parent, expected_owner_fingerprint=parent.fingerprint)
    old_mismatch = compare_terminal_to_observation(old["pareto_survivors"][0]["terminal"], child_root)
    assert old_mismatch == raw["v086_prediction_diagnostic"]["mismatches"]
    assert sum(len(rows) for rows in old_mismatch.values()) == 25

    corrected = ExactObservedTickAlignedSliceEngine().search(
        parent, expected_owner_fingerprint=parent.fingerprint
    )
    assert corrected == raw["corrected_one_hour_acceptance"]["search"]
    assert compare_terminal_to_observation(corrected["pareto_survivors"][0]["terminal"], child_root) == {}
    assert corrected["evaluated_continuations"] == 1
    assert len(corrected["pareto_survivors"]) == 1


def test_tick_aligned_split_resume_and_stale_owner_guard():
    raw = _acceptance()
    baseline = json.loads(
        (ROOT / "reference/V086_REAL_SAVE_ROOTED_PLAYALONG_ACCEPTANCE_1.19.2.json")
        .read_text(encoding="utf-8")
    )
    parent = PlayalongOwnerState.from_mapping(baseline["root_owner"])
    assert exact_tick_aligned_split_resume_check(parent) == raw["corrected_one_hour_acceptance"]["split_resume"]
    with pytest.raises(StaleObservedOwnerError):
        ExactObservedTickAlignedSliceEngine().enumerate_legal_actions(
            parent, expected_owner_fingerprint="stale-owner"
        )


def test_split_interval_artifacts_are_complete_and_canonical():
    raw = _acceptance()
    expected = {
        "baseline_to_plus1": (9692, 9614, 42, 29, 2),
        "plus1_to_plus25": (9696, 9454, 29, 142, 54),
    }
    for name, values in expected.items():
        metadata = raw["interval_differentials"][name]
        path = ROOT / "reference" / metadata["filename"]
        data = path.read_bytes()
        assert len(data) == metadata["bytes"]
        assert sha256(data).hexdigest() == metadata["sha256"]
        diff = ObservedSaveDifferential.from_mapping(json.loads(data))
        assert diff.to_dict() == json.loads(data)
        rows, identical, automatic, continuous, rates = values
        assert len(diff.rows) == rows
        assert diff.counts["IDENTICAL"] == identical
        assert diff.counts["AUTOMATIC_DISCRETE_CHANGE"] == automatic
        assert diff.counts["CONTINUOUS_NUMERIC_PROGRESSION"] == continuous
        assert diff.counts["RATE_OR_FACTOR_CHANGE"] == rates
        assert diff.counts["APPARENT_PLAYER_ACTION_INCONSISTENT_WITH_DECLARATION"] == 0


def test_plus1_factory_save_observation_keeps_reallocation_fail_closed():
    raw = _acceptance()
    observation = raw["plus1_factory_save_observation"]
    assert observation["raw_owned_state_totals"] == {
        "military_level": 38,
        "military_healthy": 38,
        "civilian_level": 43,
        "civilian_healthy": 43,
        "dockyard_level": 22,
        "dockyard_healthy": 22,
    }
    assert observation["controlled_not_owned_healthy"] == {
        "military": 0, "civilian": 0, "dockyard": 0,
    }
    assert observation["damage"] == {"military": 0, "civilian": 0, "dockyard": 0}
    assert raw["factory_reallocation"] == {
        "legal": False,
        "action_menu": [],
        "reason": "assignable factory capacity is not exactly reconciled",
    }
