from copy import deepcopy
import json
from pathlib import Path

import pytest

import hoi4_campaign_orchestrator.checkpoint_frontier_artifacts as artifacts
from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import (
    CheckpointArtifactError, CheckpointFrontierPlan, canonical, digest, execute_shard,
    merge_checkpoint_shards, publish_json, read_json, root_receipt, shard_spec,
    validate_root_receipt, validate_shard, validate_merged_frontier,
)
from hoi4_campaign_orchestrator.checkpoint_recursive_replan_search import (
    RECURSIVE_PLAYER_DECISION_SEARCH_VERSION, RECURSIVE_PLAYER_DECISION_SEARCH_STATUS,
    RECURSIVE_PLAYER_DECISION_SEARCH_BOUNDARY,
)
from hoi4_campaign_orchestrator.country_policy import SimpleCountryPolicyRequest
from hoi4_campaign_orchestrator.version import GAME_VERSION, EXPECTED_SOURCE_SET_SHA256, EXPECTED_CONTEXT_SOURCE_SHA256

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def corpus():
    roots = read_json(ROOT / "reference/V076_SEP2_CHECKPOINT_ROOTS_1.19.2.json")
    frozen = read_json(ROOT / "reference/V076_SEP2_MULTIROOT_YEAR_END_ACCEPTANCE_1.19.2.json")["result"]
    req = SimpleCountryPolicyRequest.from_dict(read_json(ROOT / "examples/V077_YEAR_END_REQUEST.json"))
    identity = {
        "game_version": GAME_VERSION, "common_source_set_sha256": EXPECTED_SOURCE_SET_SHA256,
        "context_source_set_sha256": EXPECTED_CONTEXT_SOURCE_SHA256,
        "compact_sha256": "a"*64, "raw_source_sha256": "b"*64, "shared_python_sha256": "c"*64,
        "orchestrator_python_sha256": "d"*64, "python": "fixture", "owner_transition_cache": "DISABLED_HOI4_ISSUE_0036",
    }
    settings = read_json(ROOT / "examples/V077_YEAR_END_SETTINGS.json")
    plan = CheckpointFrontierPlan.create(req, roots["states"], execution=identity, settings=settings,
                       prefix_provenance={k: v for k, v in roots.items() if k != "states"})
    results = {}
    for summary in frozen["roots"]:
        fp = summary["root_owner_state_fingerprint"]
        rows = [row for row in frozen["candidates"] if row["steps"][0]["owner_state_fingerprint"] == fp]
        result = {"schema_version": 1, "version": RECURSIVE_PLAYER_DECISION_SEARCH_VERSION,
                  "status": RECURSIVE_PLAYER_DECISION_SEARCH_STATUS, "boundary": RECURSIVE_PLAYER_DECISION_SEARCH_BOUNDARY,
                  "candidates": rows, "frontier": rows, "audit": summary["audit"]}
        result["fingerprint"] = "recursivecheckpointsearch-" + digest(result)[:24]
        assert result["fingerprint"] == summary["recursive_result_fingerprint"]
        results[fp] = result
    return plan, results, frozen


def evaluator(results, calls):
    def evaluate(request, root, settings):
        calls.append(root.fingerprint)
        return deepcopy(results[root.fingerprint])
    return evaluate


def run(plan, results, store, *, index=0, count=1, limit=None, calls=None):
    return execute_shard(plan, shard_spec(plan, index, count), store=store,
                         execution=plan.to_dict()["execution"], evaluate_root=evaluator(results, calls if calls is not None else []),
                         max_new_roots=limit)


def test_plan_roundtrip_is_order_independent_and_preserves_frozen_roots(corpus):
    plan, _, _ = corpus
    body = plan.to_dict()
    assert body["root_set_sha256"] == "4de1a2eed86deced66b163b1a478b1970ba5bd7563c1010b1c102d186b525672"
    clone = CheckpointFrontierPlan.create(SimpleCountryPolicyRequest.from_dict(body["request"]), list(reversed(body["roots"])),
                      settings=body["settings"], execution=body["execution"], prefix_provenance=body["prefix_provenance"])
    assert clone == plan == CheckpointFrontierPlan.from_dict(body)
    body["roots"][0]["production"]["mutated"] = True
    assert "mutated" not in plan.to_dict()["roots"][0]["production"]


def test_reassignment_settings_are_opt_in_and_change_only_the_new_plan_identity(corpus):
    plan, _, _ = corpus
    body = plan.to_dict()
    settings = {**body["settings"], "allow_existing_mil_reassignment": True,
                "max_existing_mil_reassignment_choices": 64}
    widened = CheckpointFrontierPlan.create(
        SimpleCountryPolicyRequest.from_dict(body["request"]), body["roots"],
        settings=settings, execution=body["execution"],
        prefix_provenance=body["prefix_provenance"],
    )
    assert "allow_existing_mil_reassignment" not in body["settings"]
    assert widened.to_dict()["settings"]["allow_existing_mil_reassignment"] is True
    assert widened.to_dict()["settings"]["max_existing_mil_reassignment_choices"] == 64
    assert widened.fingerprint != plan.fingerprint


@pytest.mark.parametrize("count", [1, 2, 3, 6])
def test_independent_shards_merge_to_frozen_frontier_in_any_order(corpus, tmp_path, count):
    plan, results, frozen = corpus
    shards = [run(plan, results, tmp_path / str(i), index=i, count=count)[0] for i in range(count)]
    merged = merge_checkpoint_shards(plan, shards)
    assert canonical(merged["candidates"]) == canonical(frozen["candidates"])
    assert canonical(merged["frontier"]) == canonical(frozen["frontier"])
    assert merged["audit"]["segment_evaluations"] == 514
    assert merged["audit"]["local_frontier_count"] == 64
    assert merged["audit"]["combined_frontier_count"] == 24
    assert canonical(merged) == canonical(merge_checkpoint_shards(plan, list(reversed(shards))))
    one = run(plan, results, tmp_path / "single")[0]
    assert canonical(merged) == canonical(merge_checkpoint_shards(plan, [one]))
    validate_merged_frontier(plan, shards, merged)


def test_interruption_commits_previous_roots_and_resume_skips_them(corpus, tmp_path):
    plan, results, _ = corpus
    calls = []
    def interrupted(request, state, settings):
        calls.append(state.fingerprint)
        if len(calls) == 3:
            raise RuntimeError("simulated interrupted third root")
        return results[state.fingerprint]
    with pytest.raises(RuntimeError, match="interrupted"):
        execute_shard(plan, shard_spec(plan, 0, 1), store=tmp_path, execution=plan.to_dict()["execution"], evaluate_root=interrupted)
    assert len(list((tmp_path / plan.fingerprint).glob("root-*.json"))) == 2
    (tmp_path / plan.fingerprint / ".checkpoint-interrupted.tmp").write_text("partial json")
    resumed_calls = []
    resumed, stats = run(plan, results, tmp_path, calls=resumed_calls)
    assert stats == {"reused_roots": 2, "evaluated_roots": 4}
    assert not set(calls[:2]) & set(resumed_calls)
    final, stats = run(plan, results, tmp_path, calls=resumed_calls)
    assert stats == {"reused_roots": 6, "evaluated_roots": 0}
    assert canonical(final) == canonical(resumed)


def test_bounded_work_budget_yields_explicit_partial_then_resumes(corpus, tmp_path):
    plan, results, _ = corpus
    shard, stats = run(plan, results, tmp_path, limit=2)
    assert shard["status"] == "PARTIAL" and shard["missing_root_indices"] == [2, 3, 4, 5]
    with pytest.raises(CheckpointArtifactError, match="incomplete"):
        merge_checkpoint_shards(plan, [shard])
    complete, stats = run(plan, results, tmp_path)
    assert complete["status"] == "COMPLETE" and stats == {"reused_roots": 2, "evaluated_roots": 4}


def test_merge_rejects_gap_overlap_wrong_plan_and_false_complete(corpus, tmp_path):
    plan, results, _ = corpus
    shard = run(plan, results, tmp_path, count=2)[0]
    with pytest.raises(CheckpointArtifactError, match="missing root"):
        merge_checkpoint_shards(plan, [shard])
    with pytest.raises(CheckpointArtifactError, match="overlapping"):
        merge_checkpoint_shards(plan, [shard, shard])
    changed = plan.to_dict()
    changed["request"]["scenario_seed"] += 1
    other = CheckpointFrontierPlan.create(SimpleCountryPolicyRequest.from_dict(changed["request"]), changed["roots"],
        execution=changed["execution"], settings=changed["settings"], prefix_provenance=changed["prefix_provenance"])
    with pytest.raises(CheckpointArtifactError, match="another plan"):
        validate_shard(other, shard)
    partial = run(plan, results, tmp_path / "partial", limit=0)[0]
    partial["status"] = "COMPLETE"
    partial = artifacts._seal("shard", {k: v for k, v in partial.items() if k not in {"kind", "schema_version", "fingerprint"}})
    with pytest.raises(CheckpointArtifactError, match="coverage/status"):
        validate_shard(plan, partial)


@pytest.mark.parametrize("field", ["raw_source_sha256", "shared_python_sha256", "orchestrator_python_sha256", "compact_sha256", "python", "owner_transition_cache"])
def test_incompatible_execution_rejected_before_any_search(corpus, tmp_path, field):
    plan, results, _ = corpus
    identity = plan.to_dict()["execution"]
    identity[field] = "changed"
    calls = []
    with pytest.raises(CheckpointArtifactError, match="execution/source identity"):
        execute_shard(plan, shard_spec(plan, 0, 1), store=tmp_path, execution=identity, evaluate_root=evaluator(results, calls))
    assert not calls


def test_nested_tamper_rejected_even_if_receipt_rehashed(corpus):
    plan, results, _ = corpus
    first = plan.to_dict()["roots"][0]
    receipt = root_receipt(plan, 0, results[first["fingerprint"]])
    receipt["result"]["candidates"][0]["leaf"]["metrics"]["pp"] += 1
    receipt = artifacts._seal("root_result", {k: v for k, v in receipt.items() if k not in {"kind", "schema_version", "fingerprint"}})
    with pytest.raises(CheckpointArtifactError, match="fingerprint mismatch"):
        validate_root_receipt(plan, receipt)


def test_rehashed_root_transplant_and_frontier_omission_rejected(corpus):
    plan, results, _ = corpus
    roots = plan.to_dict()["roots"]
    with pytest.raises(CheckpointArtifactError, match="transplanted"):
        root_receipt(plan, 1, results[roots[0]["fingerprint"]])
    raw = deepcopy(results[roots[0]["fingerprint"]])
    raw["frontier"] = raw["frontier"][1:]
    raw["fingerprint"] = "recursivecheckpointsearch-" + digest({k: v for k, v in raw.items() if k != "fingerprint"})[:24]
    with pytest.raises(CheckpointArtifactError, match="incorrect local Pareto"):
        root_receipt(plan, 0, raw)


def test_corrupt_saved_root_fails_closed_without_recomputation(corpus, tmp_path):
    plan, results, _ = corpus
    run(plan, results, tmp_path, limit=1)
    (tmp_path / plan.fingerprint / "root-000000.json").write_text('{"truncated":')
    calls = []
    with pytest.raises(ValueError):
        run(plan, results, tmp_path, calls=calls)
    assert not calls


def test_atomic_publish_conflict_and_duplicate_json_fail_closed(tmp_path):
    path = tmp_path / "one.json"
    publish_json(path, {"a": 1})
    publish_json(path, {"a": 1})
    with pytest.raises(CheckpointArtifactError, match="conflicting existing"):
        publish_json(path, {"a": 2})
    assert read_json(path) == {"a": 1}
    path.write_text('{"a":1,"a":2}')
    with pytest.raises(CheckpointArtifactError, match="duplicate JSON"):
        read_json(path)
    path.write_text('{"a":NaN}')
    with pytest.raises(CheckpointArtifactError, match="non-finite"):
        read_json(path)


def test_duplicate_root_and_missing_replan_dependency_rejected(corpus):
    plan, _, _ = corpus
    body = plan.to_dict()
    kwargs = dict(execution=body["execution"], settings=body["settings"], prefix_provenance=body["prefix_provenance"])
    req = SimpleCountryPolicyRequest.from_dict(body["request"])
    with pytest.raises(CheckpointArtifactError, match="duplicate root"):
        CheckpointFrontierPlan.create(req, [body["roots"][0]]*2, **kwargs)
    state = artifacts.PlayalongOwnerState.from_mapping(body["roots"][0])
    from dataclasses import replace
    with pytest.raises(CheckpointArtifactError, match="replan dependencies"):
        CheckpointFrontierPlan.create(req, [replace(state, force_baseline_payload=None)], **kwargs)


def test_partial_shard_snapshot_can_be_replaced_on_resume(corpus, tmp_path):
    plan, results, _ = corpus
    output = tmp_path / "shard.json"
    partial = run(plan, results, tmp_path / "store", count=3, limit=1)[0]
    publish_json(output, partial, replace_snapshot=True)
    complete = run(plan, results, tmp_path / "store", count=3)[0]
    publish_json(output, complete, replace_snapshot=True)
    assert read_json(output) == complete and complete["status"] == "COMPLETE"
    with pytest.raises(CheckpointArtifactError, match="only shard snapshots"):
        publish_json(tmp_path / "plan.json", plan.to_dict(), replace_snapshot=True)


def test_mixed_objective_directions_and_ties_match_independent_full_comparison():
    objectives = [{"objective_id": "benefit", "sense": "maximize"}, {"objective_id": "cost", "sense": "minimize"}]
    rows = [{"path_id": str(i), "metrics": {"benefit": a, "cost": b}} for i, (a, b) in
            enumerate([(9, 5), (9, 5), (8, 6), (10, 7), (7, 2), (0, 10)])]
    expected = [row for row in rows if not any(
        other["metrics"]["benefit"] >= row["metrics"]["benefit"] and other["metrics"]["cost"] <= row["metrics"]["cost"]
        and other["metrics"] != row["metrics"] for other in rows)]
    assert artifacts._pareto(list(reversed(rows)), objectives) == expected
    assert [row["path_id"] for row in expected] == ["0", "1", "3", "4"]


@pytest.mark.parametrize("alteration", ["horizon", "metrics", "validation"])
def test_rehashed_result_inconsistent_fields_rejected(corpus, alteration):
    plan, results, _ = corpus
    raw = deepcopy(results[plan.to_dict()["roots"][0]["fingerprint"]])
    if alteration == "validation":
        raw["audit"]["all_nodes_roundtrip"] = False
        pattern = "round-trip"
    else:
        row = raw["candidates"][0]
        if alteration == "horizon":
            row["leaf"]["end_date"] = "1937-01-01"
            row["leaf"]["fingerprint"] = "unifiedbranchcandidate-" + digest({k: v for k, v in row["leaf"].items() if k != "fingerprint"})[:24]
            pattern = "horizon"
        else:
            row["metrics"]["pp"] += 1
            pattern = "metric mismatch"
        row["fingerprint"] = "recursivecheckpointcandidate-" + digest({k: v for k, v in row.items() if k != "fingerprint"})[:24]
    raw["fingerprint"] = "recursivecheckpointsearch-" + digest({k: v for k, v in raw.items() if k != "fingerprint"})[:24]
    with pytest.raises(CheckpointArtifactError, match=pattern):
        root_receipt(plan, 0, raw)


def test_shipped_artifacts_merge_without_game_source_or_execution():
    directory = ROOT / "reference/v077_artifacts"
    plan = CheckpointFrontierPlan.load(directory / "plan.json")
    shards = [read_json(directory / f"shard-{i}.json") for i in range(3)]
    merged = read_json(directory / "merged.json")
    validate_merged_frontier(plan, list(reversed(shards)), merged)
    expected = read_json(ROOT / "reference/V077_FRONTIER_ARTIFACT_ACCEPTANCE_1.19.2.json")
    assert merged["semantic_fingerprint"] == expected["semantic_fingerprint"]


def test_defer_setting_is_opt_in_identity_bound_and_roundtrips(corpus):
    plan,_,_=corpus
    body=plan.to_dict()
    assert 'allow_pending_mil_defer' not in body['settings']
    req=SimpleCountryPolicyRequest.from_dict(body['request'])
    enabled=CheckpointFrontierPlan.create(req,body['roots'],execution=body['execution'],
        settings={**body['settings'],'allow_pending_mil_defer':True},prefix_provenance=body['prefix_provenance'])
    assert enabled.to_dict()!=body
    assert enabled.to_dict()['settings']['allow_pending_mil_defer'] is True
    # Parsing uses the same full integrity validation as a recovered worker plan.
    clone=CheckpointFrontierPlan.from_dict(enabled.to_dict())
    assert clone.to_dict()==enabled.to_dict()
    with pytest.raises(CheckpointArtifactError,match='boolean'):
        CheckpointFrontierPlan.create(req,body['roots'],execution=body['execution'],
            settings={**body['settings'],'allow_pending_mil_defer':1},prefix_provenance=body['prefix_provenance'])
