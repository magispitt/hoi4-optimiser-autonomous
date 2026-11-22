from datetime import date
from copy import deepcopy
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState
from test_player_decision_boundaries_v075 import _BoundaryEngine, _install_force_fakes, _node, _req


def test_explicit_cut_preserves_active_work_all_owner_dates_and_default_leaf(monkeypatch):
    _install_force_fakes(monkeypatch)
    engine = _BoundaryEngine(construction_date=date(1936, 5, 10))
    active = {"focus_id": "focus_a", "completion_date": "1936-05-09"}
    node = _node(active_focus=active)
    capture = {"stale": True}
    leaf = engine.evaluate_construction_suffix(_req(), node, node.decision_menu[0],
                    end_date="1936-05-03", stop_at_next_player_decision_boundary=True,
                    terminal_owner_capture=capture)
    unchanged = engine.evaluate_construction_suffix(_req(), node, node.decision_menu[0],
                    end_date="1936-05-03", stop_at_next_player_decision_boundary=True)
    assert leaf.to_dict() == unchanged.to_dict()
    state = PlayalongOwnerState.from_mapping(capture)
    assert state.exact_replan_dependencies_complete
    assert state.checkpoint_date == "1936-05-04"
    assert state.macro_continuation["as_of_date"] == "1936-05-03"
    assert state.strategic_continuation["next_date"] == "1936-05-04"
    assert state.research_continuation["next_date"] == "1936-05-04"
    assert state.force_continuation["next_date"] == "1936-05-04"
    assert state.strategic_continuation["active_focus"] == active
    assert state.current_construction["building_id"] == "arms_factory"
    assert len(state.declared_construction) == 1
    assert state.production == node.production
    assert state.force_baseline_payload == node.baseline_payload
    assert PlayalongOwnerState.from_mapping(state.to_dict()).to_dict() == capture


def test_natural_boundary_uses_boundary_capture_without_false_terminal_owner(monkeypatch):
    _install_force_fakes(monkeypatch)
    engine = _BoundaryEngine(construction_date=date(1936, 5, 5))
    node = _node()
    terminal, boundary = {"stale": True}, {}
    engine.evaluate_construction_suffix(_req(), node, node.decision_menu[0],
                    end_date="1936-05-05", stop_at_next_player_decision_boundary=True,
                    terminal_owner_capture=terminal, owner_boundary_capture=boundary)
    assert terminal == {}
    state = PlayalongOwnerState.from_mapping(boundary["owner_state"])
    assert state.checkpoint_date == "1936-05-06"
    assert state.current_construction == {}
    assert state.production["pending_new_mil_factories"] == 1


def frozen_prefix():
    from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import read_json
    return read_json(Path(__file__).resolve().parents[1] / "reference/V078_SEP1_PREFIX_FRONTIER_1.19.2.json")


def reseal(raw):
    from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import _seal
    return _seal("prefix_frontier", {k:v for k,v in raw.items() if k not in {"kind","schema_version","fingerprint"}})


def test_frozen_common_date_frontier_contains_all_24_owners_including_endpoint_dominated_paths():
    from hoi4_campaign_orchestrator.checkpoint_prefix_frontier import validate_prefix_frontier
    raw = frozen_prefix()
    assert validate_prefix_frontier(raw) == raw
    assert len(raw["states"]) == len(raw["prefix_result"]["candidates"]) == 24
    assert len(raw["prefix_result"]["frontier"]) < 24
    assert raw["prefix_result"]["audit"]["segment_evaluations"] == 46
    assert all(x["checkpoint_date"] == "1936-09-01" for x in raw["states"])
    assert raw["root_set_sha256"] == "fb45095f694ddfc77f4001e9ac2f144f68da0b85d637612a230e1677135718d9"


@pytest.mark.parametrize("mutation", ["remove_owner","duplicate_owner","change_cut","change_state","partial_result","wrong_root"])
def test_prefix_artifact_rejects_missing_corrupt_or_incompatible_evidence(mutation):
    from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import digest
    from hoi4_campaign_orchestrator.checkpoint_prefix_frontier import validate_prefix_frontier
    raw = frozen_prefix()
    if mutation == "remove_owner": raw["states"].pop()
    elif mutation == "duplicate_owner": raw["states"].append(deepcopy(raw["states"][0]))
    elif mutation == "change_cut": raw["checkpoint_date"] = "1936-09-02"
    elif mutation == "change_state": raw["states"][0]["current_construction"] = None
    elif mutation == "partial_result":
        raw["prefix_result"]["audit"]["candidate_retention_mode"] = "pareto_exact_frontier_only"
        result = raw["prefix_result"]
        result["fingerprint"] = "recursivecheckpointsearch-" + digest({k:v for k,v in result.items() if k != "fingerprint"})[:24]
    elif mutation == "wrong_root": raw["input_root"] = deepcopy(raw["states"][0])
    raw["root_set_sha256"] = digest(raw["states"])
    with pytest.raises(ValueError):
        validate_prefix_frontier(reseal(raw))


@pytest.mark.parametrize("roundtrip,pareto", [(False,False),(True,True)])
def test_prefix_capture_rejects_partial_validation_or_pareto_only_retention(roundtrip,pareto):
    from types import SimpleNamespace
    from hoi4_campaign_orchestrator.checkpoint_prefix_frontier import capture_checkpoint_prefix
    engine = SimpleNamespace(validate_node_roundtrips=roundtrip, retain_only_pareto_suffixes=pareto)
    with pytest.raises(ValueError, match="full round trips and all exact candidates"):
        capture_checkpoint_prefix(engine,None,None,settings={},execution={},provenance={})
