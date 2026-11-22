from __future__ import annotations

"""Durable root-granularity decomposition of the v0.76 continuation search.

EXACT persistence and execution coverage; PARETO-EXACT terminal reduction inside
a BOUNDED caller-declared universe. No prefix or intermediate-state dominance is
inferred. Receipts are integrity-checked records of trusted engine execution, not
cryptographic attestations of HOI4 arithmetic. Interrupted roots are retried; only
completed roots are committed. The historical ISSUE-0036 cache is never used.
"""

from dataclasses import dataclass
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import platform
import tempfile
import time
from typing import Any, Callable, Mapping, Sequence

from .checkpoint_conditioned_replan import CheckpointConditionedActionGenerator
from .checkpoint_recursive_replan_search import (
    ExactRecursiveCheckpointReplanSearchEngine,
    RECURSIVE_PLAYER_DECISION_SEARCH_VERSION,
    RECURSIVE_PLAYER_DECISION_SEARCH_STATUS,
    RECURSIVE_PLAYER_DECISION_SEARCH_BOUNDARY,
)
from .country_policy import SimpleCountryPolicyRequest
from .model import parse_date
from .playalong_owner_checkpoint import PlayalongOwnerState
from .version import GAME_VERSION, EXPECTED_SOURCE_SET_SHA256, EXPECTED_CONTEXT_SOURCE_SHA256

SCHEMA = 1
BOUNDARY = (
    "EXACT root persistence and coverage; PARETO-EXACT terminal merge within the "
    "declared BOUNDED continuation universe; prefix completeness is caller-declared; "
    "no HEURISTIC pruning; completed-root resume only; ISSUE-0036 cache disabled"
)
DEFAULT_SETTINGS = {
    "end_date": "1936-12-31", "max_replan_depth": 32,
    "max_portfolios_per_boundary": 4096, "max_segment_evaluations": 20000,
    "include_political_noop": True, "max_focus_choices": 5,
    "max_research_choices_per_slot": 3, "political_candidates": [],
    "boundary_mode": "player_decisions", "research_assignment_mode": "bounded_schedules",
}
OPTIONAL_SETTINGS = {
    "allow_pending_mil_defer",
    "allow_existing_mil_reassignment",
    "max_existing_mil_reassignment_choices",
}


class CheckpointArtifactError(ValueError):
    pass


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(value: Any) -> str:
    return sha256(canonical(value).encode("utf-8")).hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise CheckpointArtifactError(message)


def _keys(raw: Mapping[str, Any], expected: Sequence[str], label: str) -> None:
    _require(set(raw) == set(expected), f"{label}: unexpected or missing fields")


def _positive(value: Any, label: str, minimum: int = 1) -> None:
    _require(type(value) is int and value >= minimum, f"{label}: invalid integer")


def _fingerprint(raw: Mapping[str, Any], prefix: str, *, key: str = "fingerprint", full: bool = False) -> None:
    expected = prefix + digest({k: v for k, v in raw.items() if k != key})[:64 if full else 24]
    _require(raw.get(key) == expected, f"{prefix} fingerprint mismatch")


def _seal(kind: str, body: Mapping[str, Any]) -> dict[str, Any]:
    out = {"kind": kind, "schema_version": SCHEMA, **body}
    out["fingerprint"] = "checkpointartifact-" + digest(out)
    return out


def _envelope(raw: Mapping[str, Any], kind: str, fields: Sequence[str]) -> None:
    _keys(raw, ["kind", "schema_version", "fingerprint", *fields], kind)
    _require(raw["kind"] == kind and type(raw["schema_version"]) is int and raw["schema_version"] == SCHEMA,
             "unsupported artifact kind/schema")
    _fingerprint(raw, "checkpointartifact-", full=True)


def _no_duplicate_keys(pairs):
    out = {}
    for key, value in pairs:
        _require(key not in out, f"duplicate JSON key: {key}")
        out[key] = value
    return out


def read_json(path: str | Path) -> Any:
    def invalid(token):
        raise CheckpointArtifactError(f"non-finite JSON value: {token}")
    return json.loads(Path(path).read_text(encoding="utf-8"),
                      object_pairs_hook=_no_duplicate_keys, parse_constant=invalid)


def publish_json(path: str | Path, value: Any, *, replace_snapshot: bool = False) -> None:
    """Publish immutable JSON atomically; concurrent identical retries are safe.

    The temporary file is flushed before its hard link becomes visible. This needs
    a local filesystem supporting atomic hard links (NTFS/POSIX); errors fail closed.
    Leftover .tmp files from process interruption are never interpreted as receipts.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (canonical(value) + "\n").encode("utf-8")
    fd, temporary = tempfile.mkstemp(prefix=".checkpoint-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if replace_snapshot:
            # Only a regenerable shard progress view may be replaced; authoritative
            # plans and completed root receipts remain immutable.
            _require(isinstance(value, dict) and value.get("kind") == "shard", "only shard snapshots may be replaced")
            os.replace(temporary, path)
        else:
            try:
                os.link(temporary, path)
            except FileExistsError:
                _require(path.read_bytes() == payload, f"conflicting existing artifact: {path}")
    finally:
        Path(temporary).unlink(missing_ok=True)


def _tree_digest(path: str | Path, pattern: str = "*") -> str:
    path = Path(path)
    _require(path.exists(), f"missing execution dependency: {path}")
    if path.is_file():
        return sha256(path.read_bytes()).hexdigest()
    entries = [(p.relative_to(path).as_posix(), sha256(p.read_bytes()).hexdigest())
               for p in sorted(path.rglob(pattern)) if p.is_file() and "__pycache__" not in p.parts]
    _require(bool(entries), f"empty execution dependency: {path}")
    return digest(entries)


def execution_identity(*, compact_path: str | Path, hoi4_source: str | Path,
                       shared_src: str | Path) -> dict[str, str]:
    """Content identity, independent of paths, mtimes and worker placement.

    An archive and its extracted tree intentionally have distinct raw-source IDs.
    All workers must use the same representation; this conservative rule avoids
    assuming equivalence between differently materialized source sets.
    """
    return {
        "game_version": GAME_VERSION,
        "common_source_set_sha256": EXPECTED_SOURCE_SET_SHA256,
        "context_source_set_sha256": EXPECTED_CONTEXT_SOURCE_SHA256,
        "compact_sha256": _tree_digest(compact_path),
        "raw_source_sha256": _tree_digest(hoi4_source),
        "shared_python_sha256": _tree_digest(Path(shared_src) / "hoi4_shared_context", "*.py"),
        "orchestrator_python_sha256": _tree_digest(Path(__file__).parent, "*.py"),
        "python": platform.python_implementation() + " " + platform.python_version(),
        "owner_transition_cache": "DISABLED_HOI4_ISSUE_0036",
    }


def _settings(request: SimpleCountryPolicyRequest, raw: Mapping[str, Any]) -> dict[str, Any]:
    _require(set(raw) <= set(DEFAULT_SETTINGS) | OPTIONAL_SETTINGS, "unknown search settings")
    out = {**DEFAULT_SETTINGS, **raw}
    out = json.loads(canonical(out))
    for key in ("max_replan_depth", "max_portfolios_per_boundary", "max_segment_evaluations",
                "max_focus_choices", "max_research_choices_per_slot"):
        _positive(out[key], key, 0 if key == "max_replan_depth" else 1)
    _require(type(out["include_political_noop"]) is bool, "include_political_noop must be boolean")
    _require(out["boundary_mode"] == "player_decisions", "artifacts require player_decisions")
    _require(out["research_assignment_mode"] == "bounded_schedules", "artifacts require bounded_schedules")
    _require(isinstance(out["political_candidates"], list) and all(isinstance(x, dict) for x in out["political_candidates"]),
             "political_candidates must be an explicit list")
    if "allow_pending_mil_defer" in out:
        _require(type(out["allow_pending_mil_defer"]) is bool, "allow_pending_mil_defer must be boolean")
    if "allow_existing_mil_reassignment" in out:
        _require(type(out["allow_existing_mil_reassignment"]) is bool,
                 "allow_existing_mil_reassignment must be boolean")
    if "max_existing_mil_reassignment_choices" in out:
        _positive(out["max_existing_mil_reassignment_choices"],
                  "max_existing_mil_reassignment_choices")
    out["end_date"] = parse_date(out["end_date"]).isoformat()
    _require(parse_date(out["end_date"]) <= request.end_date, "horizon exceeds request")
    return out


@dataclass(frozen=True, slots=True)
class CheckpointFrontierPlan:
    # Canonical text avoids shallow-frozen objects retaining mutable nested state.
    _json: str

    @property
    def fingerprint(self) -> str:
        return self.to_dict()["fingerprint"]

    def to_dict(self) -> dict[str, Any]:
        return json.loads(self._json)

    @classmethod
    def create(cls, request: SimpleCountryPolicyRequest,
               owner_states: Sequence[PlayalongOwnerState | Mapping[str, Any]], *,
               execution: Mapping[str, str], prefix_provenance: Mapping[str, Any],
               settings: Mapping[str, Any] | None = None) -> "CheckpointFrontierPlan":
        rows = []
        for state in owner_states:
            raw = state.to_dict() if isinstance(state, PlayalongOwnerState) else dict(state)
            fresh = PlayalongOwnerState.from_mapping(raw)
            _require(canonical(fresh.to_dict()) == canonical(raw), "root must be a complete canonical owner-state payload")
            _require(fresh.force_baseline_payload is not None and fresh.current_construction is not None,
                     "root lacks exact replan dependencies")
            rows.append(fresh.to_dict())
        rows.sort(key=lambda row: row["fingerprint"])
        _require(bool(rows), "root frontier must be nonempty")
        _require(len({r["fingerprint"] for r in rows}) == len(rows), "duplicate root")
        _require({r["country_tag"] for r in rows} == {request.country_tag}, "root country mismatch")
        _require(len({r["checkpoint_date"] for r in rows}) == 1, "roots must share one checkpoint date")
        config = _settings(request, settings or {})
        root_date = parse_date(rows[0]["checkpoint_date"])
        _require(request.start_date <= root_date <= parse_date(config["end_date"]), "root date outside request/horizon")
        _keys(execution, ["game_version", "common_source_set_sha256", "context_source_set_sha256", "compact_sha256",
                          "raw_source_sha256", "shared_python_sha256", "orchestrator_python_sha256", "python", "owner_transition_cache"],
              "execution identity")
        _require(execution["game_version"] == GAME_VERSION and execution["common_source_set_sha256"] == EXPECTED_SOURCE_SET_SHA256
                 and execution["context_source_set_sha256"] == EXPECTED_CONTEXT_SOURCE_SHA256, "source version mismatch")
        _require(execution["owner_transition_cache"] == "DISABLED_HOI4_ISSUE_0036", "ISSUE-0036 cache must remain disabled")
        for key, value in execution.items():
            _require(isinstance(value, str) and bool(value), "invalid execution identity")
            if key.endswith("sha256"):
                _require(len(value) == 64 and all(c in "0123456789abcdef" for c in value), f"invalid {key}")
        _require(bool(prefix_provenance), "explicit prefix provenance is required")
        body = _seal("plan", {
            "boundary": BOUNDARY, "request": request.to_dict(), "settings": config,
            "execution": dict(execution), "prefix_provenance": dict(prefix_provenance),
            "root_set_sha256": digest(rows), "roots": rows,
        })
        return cls(canonical(body))

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "CheckpointFrontierPlan":
        _envelope(raw, "plan", ["boundary", "request", "settings", "execution", "prefix_provenance", "root_set_sha256", "roots"])
        fresh = cls.create(SimpleCountryPolicyRequest.from_dict(raw["request"]), raw["roots"],
                           execution=raw["execution"], prefix_provenance=raw["prefix_provenance"], settings=raw["settings"])
        _require(fresh._json == canonical(raw), "plan is not canonical or contains inconsistent derived fields")
        return fresh

    @classmethod
    def load(cls, path: str | Path) -> "CheckpointFrontierPlan":
        return cls.from_dict(read_json(path))


def shard_spec(plan: CheckpointFrontierPlan, index: int, count: int) -> dict[str, Any]:
    """Balanced contiguous intervals over sorted root fingerprints; no empty shards."""
    n = len(plan.to_dict()["roots"])
    _positive(count, "shard count")
    _positive(index, "shard index", 0)
    _require(index < count <= n, "invalid shard index/count")
    return {"plan_fingerprint": plan.fingerprint, "start": n * index // count, "stop": n * (index + 1) // count}


def _validate_spec(plan: CheckpointFrontierPlan, spec: Mapping[str, Any]) -> None:
    _keys(spec, ["plan_fingerprint", "start", "stop"], "shard spec")
    _require(spec["plan_fingerprint"] == plan.fingerprint, "shard belongs to another plan")
    _positive(spec["start"], "start", 0)
    _positive(spec["stop"], "stop")
    _require(spec["start"] < spec["stop"] <= len(plan.to_dict()["roots"]), "invalid shard interval")


def _pareto(rows: Sequence[Mapping[str, Any]], objectives: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    def dominates(a, b):
        values = [(a["metrics"][obj["objective_id"]], b["metrics"][obj["objective_id"]], obj["sense"]) for obj in objectives]
        return all(x >= y if sense == "maximize" else x <= y for x, y, sense in values) and any(x != y for x, y, _ in values)
    survivors = []
    for row in sorted(rows, key=lambda x: x["path_id"]):
        if any(dominates(other, row) for other in survivors):
            continue
        survivors = [other for other in survivors if not dominates(row, other)]
        survivors.append(dict(row))
    return survivors


def _validate_candidate(row: Mapping[str, Any], root: Mapping[str, Any], body: Mapping[str, Any]) -> None:
    _keys(row, ["path_id", "steps", "leaf", "metrics", "fingerprint"], "candidate")
    _fingerprint(row, "recursivecheckpointcandidate-")
    _require(row["path_id"] == "recursivecheckpointpath-" + digest(row["steps"])[:24], "path identity mismatch")
    leaf = row["leaf"]
    _keys(leaf, ["choice_id", "choice_payload", "branch_node_fingerprint", "end_date", "metrics", "focus_history",
                  "research_history", "construction_history", "strategic_continuation_sha256", "research_continuation_sha256",
                  "macro_continuation_sha256", "force_continuation_sha256", "future_state_sha256", "suffix_batches", "fingerprint"], "leaf")
    _fingerprint(leaf, "unifiedbranchcandidate-")
    _require(leaf["end_date"] == body["settings"]["end_date"], "candidate horizon mismatch")
    _require(row["metrics"] == leaf["metrics"], "candidate/leaf metric mismatch")
    _require(set(row["metrics"]) == {x["objective_id"] for x in body["request"]["objectives"]}, "objective metric mismatch")
    _require(all(type(v) in (int, float) and math.isfinite(v) for v in row["metrics"].values()), "non-finite metric")
    steps = row["steps"]
    _require(isinstance(steps, list) and bool(steps), "candidate has no steps")
    _require(steps[0]["owner_state_fingerprint"] == root["fingerprint"] and steps[0]["checkpoint_date"] == root["checkpoint_date"],
             "candidate transplanted from another root")
    for i, step in enumerate(steps):
        _require(set(step) <= {"checkpoint_date", "owner_state_fingerprint", "action_universe_fingerprint", "portfolio",
                              "boundary_after", "boundary_phase", "boundary_event_kinds"}, "unknown step fields")
        portfolio = step["portfolio"]
        _keys(portfolio, ["focus_action", "research_actions", "construction_action", "production_action", "political_action", "portfolio_id"], "portfolio")
        _fingerprint(portfolio, "checkpointportfolio-", key="portfolio_id")
        _require(parse_date(root["checkpoint_date"]) <= parse_date(step["checkpoint_date"]) <= parse_date(leaf["end_date"]),
                 "step outside root/horizon")
        if i:
            _require(steps[i-1]["boundary_after"] == step["checkpoint_date"], "broken step boundary chain")
            _require(parse_date(step["checkpoint_date"]) >= parse_date(steps[i-1]["checkpoint_date"]), "backwards step chronology")
        research = portfolio["research_actions"]
        technologies = [x["payload"]["technology_id"] for x in research if x["payload"].get("technology_id")]
        _require(len(technologies) == len(set(technologies)), "duplicate research technology")


def _validate_result(result: Mapping[str, Any], root: Mapping[str, Any], body: Mapping[str, Any]) -> None:
    _keys(result, ["schema_version", "version", "status", "boundary", "candidates", "frontier", "audit", "fingerprint"], "recursive result")
    _fingerprint(result, "recursivecheckpointsearch-")
    _require(type(result["schema_version"]) is int and result["schema_version"] == 1 and result["version"] == RECURSIVE_PLAYER_DECISION_SEARCH_VERSION
             and result["status"] == RECURSIVE_PLAYER_DECISION_SEARCH_STATUS and result["boundary"] == RECURSIVE_PLAYER_DECISION_SEARCH_BOUNDARY,
             "unsupported recursive result contract")
    rows = result["candidates"]
    _require(bool(rows), "empty completed root result")
    ids = [row["path_id"] for row in rows]
    _require(ids == sorted(set(ids)), "duplicate or noncanonical candidate order")
    for row in rows:
        _validate_candidate(row, root, body)
    frontier = _pareto(rows, body["request"]["objectives"])
    _require(canonical(frontier) == canonical(result["frontier"]), "incorrect local Pareto frontier")
    _require(canonical(rows) == canonical(frontier), "artifact worker must retain only Pareto-exact suffixes")
    audit = result["audit"]
    _require(audit["root_checkpoint_date"] == root["checkpoint_date"] and audit["final_horizon"] == body["settings"]["end_date"],
             "audit root/horizon mismatch")
    _require(audit["all_nodes_roundtrip"] is True and audit.get("node_roundtrip_validation_mode", "full") == "full",
             "full node round-trip validation is required")
    _require(audit["candidate_retention_mode"] == "pareto_exact_frontier_only", "incorrect retention mode")
    groups = {}
    for row in rows:
        groups.setdefault(row["leaf"]["future_state_sha256"], []).append(row["path_id"])
    _require(audit["final_merge_groups"] == groups and audit["final_future_state_count"] == len(groups), "future-state audit mismatch")
    for key in ("portfolios_enumerated", "segment_evaluations", "fresh_replan_boundaries", "unique_expanded_owner_states",
                "exact_state_cache_hits", "exact_state_cache_misses", "exact_boundary_state_count",
                "maximum_replan_depth_reached", "dominated_suffix_fragments_pruned"):
        _positive(audit[key], key, 0)
    _require(0 < audit["segment_evaluations"] <= body["settings"]["max_segment_evaluations"], "segment budget mismatch")
    _require(audit["maximum_replan_depth_reached"] <= body["settings"]["max_replan_depth"], "depth budget mismatch")


def root_receipt(plan: CheckpointFrontierPlan, index: int, result: Mapping[str, Any]) -> dict[str, Any]:
    body = plan.to_dict()
    _positive(index, "root index", 0)
    _require(index < len(body["roots"]), "root index out of range")
    _validate_result(result, body["roots"][index], body)
    return _seal("root_result", {"plan_fingerprint": plan.fingerprint, "root_index": index,
                                "root_fingerprint": body["roots"][index]["fingerprint"], "result": result})


def validate_root_receipt(plan: CheckpointFrontierPlan, raw: Mapping[str, Any]) -> dict[str, Any]:
    _envelope(raw, "root_result", ["plan_fingerprint", "root_index", "root_fingerprint", "result"])
    _require(raw["plan_fingerprint"] == plan.fingerprint, "root result belongs to another plan")
    fresh = root_receipt(plan, raw["root_index"], raw["result"])
    _require(canonical(fresh) == canonical(raw), "root result binding mismatch")
    return fresh


def _make_shard(plan: CheckpointFrontierPlan, spec: Mapping[str, Any], receipts: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    _validate_spec(plan, spec)
    rows = sorted((validate_root_receipt(plan, row) for row in receipts), key=lambda x: x["root_index"])
    indices = [x["root_index"] for x in rows]
    _require(len(indices) == len(set(indices)) and all(spec["start"] <= i < spec["stop"] for i in indices), "duplicate or out-of-shard root")
    missing = sorted(set(range(spec["start"], spec["stop"])) - set(indices))
    return _seal("shard", {"spec": spec, "status": "PARTIAL" if missing else "COMPLETE",
                           "missing_root_indices": missing, "roots": rows})


def validate_shard(plan: CheckpointFrontierPlan, raw: Mapping[str, Any]) -> dict[str, Any]:
    _envelope(raw, "shard", ["spec", "status", "missing_root_indices", "roots"])
    fresh = _make_shard(plan, raw["spec"], raw["roots"])
    _require(canonical(fresh) == canonical(raw), "shard coverage/status mismatch")
    return fresh


def execute_shard(plan: CheckpointFrontierPlan, spec: Mapping[str, Any], *, store: str | Path,
                  execution: Mapping[str, str], evaluate_root: Callable,
                  max_new_roots: int | None = None) -> tuple[dict[str, Any], dict[str, int]]:
    """Persist trusted complete root evaluations; validate before reuse or execution.

    evaluate_root(request, owner_state, settings) is a trusted execution dependency.
    Production callers should use run_checkpoint_shard, which fixes that evaluator.
    """
    plan = CheckpointFrontierPlan.from_dict(plan.to_dict())
    _validate_spec(plan, spec)
    body = plan.to_dict()
    _require(canonical(execution) == canonical(body["execution"]), "execution/source identity mismatch; create a new plan")
    if max_new_roots is not None:
        _positive(max_new_roots, "max_new_roots", 0)
    directory = Path(store) / plan.fingerprint
    publish_json(directory / "plan.json", body)
    receipts = []
    pending = []
    for index in range(spec["start"], spec["stop"]):
        path = directory / f"root-{index:06d}.json"
        if path.exists():
            row = validate_root_receipt(plan, read_json(path))
            _require(row["root_index"] == index, "receipt stored under wrong root index")
            receipts.append(row)
        else:
            pending.append(index)
    reused = len(receipts)
    for index in pending[:max_new_roots]:
        result = evaluate_root(SimpleCountryPolicyRequest.from_dict(body["request"]),
                               PlayalongOwnerState.from_mapping(body["roots"][index]), dict(body["settings"]))
        result = result.to_dict() if hasattr(result, "to_dict") else result
        row = root_receipt(plan, index, result)
        publish_json(directory / f"root-{index:06d}.json", row)
        receipts.append(row)
    return _make_shard(plan, spec, receipts), {"reused_roots": reused, "evaluated_roots": len(receipts) - reused}


def run_checkpoint_shard(plan: CheckpointFrontierPlan, spec: Mapping[str, Any], *, store: str | Path,
                         compact_path: str | Path, hoi4_source: str | Path, shared_src: str | Path,
                         max_new_roots: int | None = None,
                         diagnostics: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, int]]:
    """Production worker. Construct only the direct Shared bridge; never the old proxy."""
    from .shared_bridge import SharedInfrastructureBridge
    from .country_policy import AutonomousSimpleCountryPolicyEngine
    from .rolling_country_coordinator import UnifiedRollingCountryCoordinator
    started = time.perf_counter()
    identity = execution_identity(compact_path=compact_path, hoi4_source=hoi4_source, shared_src=shared_src)
    if diagnostics is not None:
        diagnostics.clear()
        diagnostics.update(identity_seconds=time.perf_counter()-started, setup_seconds=0.0, roots=[])
    bridge = None
    engine = None
    def evaluate(request, state, settings):
        nonlocal bridge, engine
        if engine is None:
            setup_started = time.perf_counter()
            bridge = SharedInfrastructureBridge(compact_path=compact_path, hoi4_source=hoi4_source, shared_src=shared_src)
            coordinator = UnifiedRollingCountryCoordinator(bridge, AutonomousSimpleCountryPolicyEngine(bridge))
            generator = CheckpointConditionedActionGenerator(coordinator)
            engine = ExactRecursiveCheckpointReplanSearchEngine(coordinator, action_generator=generator,
                       validate_node_roundtrips=True, retain_only_pareto_suffixes=True)
            # Materialize the authoritative Macro catalog separately from root
            # execution so cold source parsing is not charged to the first root.
            bridge.macro_catalog()
            if diagnostics is not None:
                diagnostics["setup_seconds"] = time.perf_counter()-setup_started
        root_started = time.perf_counter()
        result = engine.search(request, state, **settings)
        if diagnostics is not None:
            diagnostics["roots"].append({"root_fingerprint": state.fingerprint,
                "seconds": time.perf_counter()-root_started, "segment_evaluations": result.audit.segment_evaluations,
                "local_frontier_count": len(result.frontier)})
        return result
    try:
        return execute_shard(plan, spec, store=store, execution=identity, evaluate_root=evaluate, max_new_roots=max_new_roots)
    finally:
        if diagnostics is not None:
            diagnostics["total_seconds"] = time.perf_counter()-started
        if bridge is not None:
            bridge.close()


def merge_checkpoint_shards(plan: CheckpointFrontierPlan, shards: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Fail closed on gaps, overlaps, partial shards or incompatible dependencies."""
    plan = CheckpointFrontierPlan.from_dict(plan.to_dict())
    body = plan.to_dict()
    roots = {}
    for raw in shards:
        shard = validate_shard(plan, raw)
        _require(shard["status"] == "COMPLETE", "cannot merge an incomplete shard")
        for row in shard["roots"]:
            index = row["root_index"]
            _require(index not in roots, "overlapping shard root coverage")
            roots[index] = row
    _require(set(roots) == set(range(len(body["roots"]))), "missing root coverage")
    ordered = [roots[index] for index in sorted(roots)]
    candidates = sorted([candidate for row in ordered for candidate in row["result"]["frontier"]], key=lambda x: x["path_id"])
    _require(len({x["path_id"] for x in candidates}) == len(candidates), "duplicate cross-root path identity")
    frontier = _pareto(candidates, body["request"]["objectives"])
    semantic = {"request": body["request"], "settings": body["settings"], "root_set_sha256": body["root_set_sha256"],
                "candidates": candidates, "frontier": frontier}
    return _seal("merged_frontier", {
        "boundary": BOUNDARY, "plan_fingerprint": plan.fingerprint,
        "semantic_fingerprint": "checkpointfrontier-" + digest(semantic),
        "root_result_fingerprints": [row["result"]["fingerprint"] for row in ordered],
        "candidates": candidates, "frontier": frontier,
        "audit": {"complete_root_count": len(ordered), "segment_evaluations": sum(row["result"]["audit"]["segment_evaluations"] for row in ordered),
                  "local_frontier_count": len(candidates), "combined_frontier_count": len(frontier),
                  "all_nodes_roundtrip": True, "owner_transition_cache": "DISABLED_HOI4_ISSUE_0036"},
    })


def validate_merged_frontier(plan: CheckpointFrontierPlan, shards: Sequence[Mapping[str, Any]], raw: Mapping[str, Any]) -> None:
    _require(canonical(merge_checkpoint_shards(plan, shards)) == canonical(raw), "merged frontier differs from complete root evidence")
