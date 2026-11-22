import json
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator.observed_save_differential import (
    ObservedSaveDifferential,
    ObservedSaveDifferentialError,
    compare_mapped_save_roots,
    read_campaign_identity,
    validate_same_campaign,
)


def _campaign(*, date="1940-03-07", hour=14, session=10, melt="a" * 64, uid="campaign-id"):
    return {
        "player": "ENG",
        "date": date,
        "hour": hour,
        "version": "Operation Postern v1.19.2.0.a729 (d245)",
        "save_version": 19,
        "minor_save_version": 2,
        "dlcs": 31,
        "session": session,
        "game_unique_seed": 1737147840,
        "game_unique_id": uid,
        "campaign_fingerprint": "campaign-stable",
        "source_melted_sha256": melt,
    }


def _root(*, date="1940-03-07", hour=14, melt="a" * 64, suffix="p", payload=None):
    return {
        "country_tag": "ENG",
        "save_date": date,
        "save_hour": hour,
        "melted_sha256": melt,
        "raw_save_sha256": suffix * 64,
        "receipt_fingerprint": f"receipt-{suffix}",
        "fingerprint": f"owner-{suffix}",
        "payload": payload or {},
    }


def _compare(parent_payload, child_payload, *, no_actions=True):
    parent_campaign = _campaign()
    child_campaign = _campaign(date="1940-03-08", hour=15, session=11, melt="b" * 64)
    return compare_mapped_save_roots(
        _root(payload=parent_payload),
        _root(date="1940-03-08", hour=15, melt="b" * 64, suffix="c", payload=child_payload),
        parent_campaign=parent_campaign,
        child_campaign=child_campaign,
        declared_no_player_actions=no_actions,
        procedure="portable deterministic fixture",
    )


def test_campaign_header_identity_and_same_campaign_proof(tmp_path: Path):
    melt = tmp_path / "fixture.hoi4"
    melt.write_text(
        "HOI4txt\n"
        "player=\"ENG\"\n"
        "date=\"1940.3.7.14\"\n"
        "version=\"Operation Postern v1.19.2.0.a729 (d245)\"\n"
        "save_version=19\nminor_save_version=2\ndlcs=31\nsession=48578\n"
        "game_unique_seed=1737147840\n"
        "game_unique_id=\"d874a282-a95c-46d9-88d6-48ba00c2a80e\"\n",
        encoding="utf-8",
        newline="\n",
    )
    identity = read_campaign_identity(melt)
    assert identity["player"] == "ENG"
    assert identity["date"] == "1940-03-07"
    assert identity["hour"] == 14
    assert identity["campaign_fingerprint"].startswith("campaign-")
    child = dict(identity, date="1940-03-08", hour=15, session=48796)
    proof = validate_same_campaign(identity, child)
    assert proof["status"] == "SAME_CAMPAIGN_CONCLUSIVE"
    assert proof["elapsed_hours"] == 25
    assert proof["session_increased"] is True


def test_same_campaign_rejects_identity_mismatch_and_nonpositive_time():
    parent = _campaign()
    with pytest.raises(ObservedSaveDifferentialError, match="different campaign identity"):
        validate_same_campaign(parent, dict(_campaign(date="1940-03-08"), game_unique_id="other"))
    with pytest.raises(ObservedSaveDifferentialError, match="chronology"):
        validate_same_campaign(parent, dict(parent))


def test_path_complete_deterministic_round_trip_and_classifications():
    parent = {
        "same": 1,
        "progress": 1.0,
        "efficiency": 0.4,
        "active_focus": {"current": "focus_a"},
        "active_slots": [{"slot": 0, "technology_id": "tech_a", "progress": 9}],
        "lines": [
            {"line_id": 1, "requested_factories": 3, "produced": 10},
            {"line_id": 2, "requested_factories": 2, "produced": 4},
        ],
        "scalar_order": ["a", "b"],
        "opaque_tokens": [{"token_id": "0x49d0", "count": 1}],
        "source_sha256": "1" * 64,
        "discrete": "old",
    }
    child = {
        "same": 1,
        "progress": 2.5,
        "efficiency": 0.5,
        "active_focus": {"current": "focus_b"},
        "active_slots": [],
        "lines": [
            {"line_id": 2, "requested_factories": 2, "produced": 5},
            {"line_id": 1, "requested_factories": 4, "produced": 11},
            {"line_id": 3, "requested_factories": 1, "produced": 0},
        ],
        "scalar_order": ["b", "a"],
        "opaque_tokens": [{"token_id": "0x49d0", "count": 2}],
        "source_sha256": "2" * 64,
        "discrete": "new",
    }
    first = _compare(parent, child)
    second = _compare(parent, child)
    assert first.to_dict() == second.to_dict()
    assert ObservedSaveDifferential.from_mapping(first.to_dict()).to_dict() == first.to_dict()
    assert first.fingerprint == second.fingerprint
    assert len(first.rows) == sum(first.counts.values())
    assert first.counts["IDENTICAL"] > 0
    assert first.counts["CONTINUOUS_NUMERIC_PROGRESSION"] > 0
    assert first.counts["RATE_OR_FACTOR_CHANGE"] > 0
    assert first.counts["APPARENT_PLAYER_ACTION_INCONSISTENT_WITH_DECLARATION"] == 2
    assert first.counts["COMPLETION"] == 1
    assert first.counts["CREATION"] == 1
    assert first.counts["ORDERING_CHANGE"] == 1
    assert first.counts["UNSUPPORTED_OR_UNRESOLVED"] == 1
    assert first.counts["STRUCTURALLY_EQUAL_IDENTIFIER_OR_PROVENANCE_CHANGED"] >= 1
    discrete = [row for row in first.rows if row.path.endswith("/payload/discrete")]
    assert len(discrete) == 1
    assert discrete[0].classification == "AUTOMATIC_DISCRETE_CHANGE"


def test_player_action_classification_is_conditioned_on_declared_experiment():
    parent = {"production": [{"line_id": 1, "requested_factories": 3}]}
    child = {"production": [{"line_id": 1, "requested_factories": 4}]}
    declared = _compare(parent, child, no_actions=True)
    permitted = _compare(parent, child, no_actions=False)
    assert declared.counts["APPARENT_PLAYER_ACTION_INCONSISTENT_WITH_DECLARATION"] == 1
    requested = [row for row in permitted.rows if row.path.endswith("/requested_factories")]
    assert len(requested) == 1
    assert requested[0].classification == "CONTINUOUS_NUMERIC_PROGRESSION"


def test_executing_mission_is_runtime_activity_not_a_player_order():
    parent = {"air": {"mission": {"type": 1, "executing_mission": "air_superiority"}}}
    child = {"air": {"mission": {"type": 1, "executing_mission": None}}}
    diff = _compare(parent, child, no_actions=True)
    row = next(row for row in diff.rows if row.path.endswith("/executing_mission"))
    assert row.classification == "AUTOMATIC_DISCRETE_CHANGE"
    assert diff.counts["APPARENT_PLAYER_ACTION_INCONSISTENT_WITH_DECLARATION"] == 0


def test_mapped_root_timestamp_and_melt_provenance_must_match_campaign():
    parent_campaign = _campaign()
    child_campaign = _campaign(date="1940-03-08", hour=15, session=11, melt="b" * 64)
    with pytest.raises(ObservedSaveDifferentialError, match="parent root/campaign timestamp"):
        compare_mapped_save_roots(
            _root(date="1940-03-06"),
            _root(date="1940-03-08", hour=15, melt="b" * 64, suffix="c"),
            parent_campaign=parent_campaign,
            child_campaign=child_campaign,
            declared_no_player_actions=True,
            procedure="bad fixture",
        )
