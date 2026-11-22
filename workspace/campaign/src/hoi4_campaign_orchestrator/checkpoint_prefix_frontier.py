"""Capture every distinct exact owner at a common cut in a bounded prefix search.

These are continuation roots, not an endpoint Pareto frontier. Owner hashes and
histories remain intact. No mechanical equivalence is inferred from scores.
"""
from datetime import timedelta
from typing import Mapping

from .checkpoint_frontier_artifacts import (
    _envelope, _require, _seal, _settings, canonical, digest,
)
from .model import parse_date
from .playalong_owner_checkpoint import PlayalongOwnerState

BOUNDARY = (
    "EXACT distinct complete owner states after every terminal path in the declared "
    "BOUNDED prefix universe; no intermediate Pareto pruning; no HEURISTIC pruning; "
    "earlier root provenance remains caller-declared; ISSUE-0036 cache disabled"
)


def capture_checkpoint_prefix(engine, request, root, *, settings, execution, provenance):
    """Trusted exact engine; publish only after the entire prefix completes."""
    _require(engine.validate_node_roundtrips and not engine.retain_only_pareto_suffixes,
             "prefix capture requires full round trips and all exact candidates")
    root = root if isinstance(root, PlayalongOwnerState) else PlayalongOwnerState.from_mapping(root)
    normalized = _settings(request, settings)
    states = {}
    result = engine.search(request, root, **normalized, terminal_owner_states=states)
    checkpoint = (parse_date(normalized["end_date"]) + timedelta(days=1)).isoformat()
    _require(bool(states), "prefix capture returned no terminal owners")
    rows = [states[key].to_dict() for key in sorted(states)]
    for row in rows:
        state = PlayalongOwnerState.from_mapping(row)
        _require(state.checkpoint_date == checkpoint and state.exact_replan_dependencies_complete,
                 "terminal owner is not a complete common-date checkpoint")
    artifact = _seal("prefix_frontier", {
        "boundary": BOUNDARY, "checkpoint_date": checkpoint,
        "request": request.to_dict(), "settings": normalized,
        "execution": dict(execution), "prefix_provenance": dict(provenance),
        "input_root": root.to_dict(), "states": rows, "root_set_sha256": digest(rows),
        "prefix_result": result.to_dict(),
    })
    return validate_prefix_frontier(artifact)


def validate_prefix_frontier(raw: Mapping):
    _envelope(raw, "prefix_frontier", ["boundary", "checkpoint_date", "request", "settings", "execution",
              "prefix_provenance", "input_root", "states", "root_set_sha256", "prefix_result"])
    _require(raw["boundary"] == BOUNDARY, "prefix boundary mismatch")
    root = PlayalongOwnerState.from_mapping(raw["input_root"])
    rows = raw["states"]
    _require(bool(rows) and digest(rows) == raw["root_set_sha256"], "prefix root-set mismatch")
    fps = []
    for row in rows:
        state = PlayalongOwnerState.from_mapping(row)
        _require(canonical(state.to_dict()) == canonical(row), "noncanonical terminal owner")
        _require(state.exact_replan_dependencies_complete and state.country_tag == root.country_tag
                 and state.checkpoint_date == raw["checkpoint_date"], "incompatible terminal owner")
        fps.append(state.fingerprint)
    _require(fps == sorted(set(fps)), "prefix owners must be unique and canonical")
    from .country_policy import SimpleCountryPolicyRequest
    request = SimpleCountryPolicyRequest.from_dict(raw["request"])
    settings = _settings(request, raw["settings"])
    _require(canonical(settings) == canonical(raw["settings"]), "noncanonical prefix settings")
    _require(raw["checkpoint_date"] == (parse_date(settings["end_date"]) + timedelta(days=1)).isoformat(),
             "prefix cut date mismatch")
    result = raw["prefix_result"]
    _require(result["fingerprint"] == "recursivecheckpointsearch-" + digest({k:v for k,v in result.items() if k != "fingerprint"})[:24],
             "prefix result fingerprint mismatch")
    audit = result["audit"]
    _require(audit["all_nodes_roundtrip"] is True and audit.get("candidate_retention_mode", "all_exact_candidates") == "all_exact_candidates"
             and audit.get("dominated_suffix_fragments_pruned", 0) == 0, "prefix requires unpruned complete execution")
    _require(audit["root_checkpoint_date"] == root.checkpoint_date and audit["final_horizon"] == settings["end_date"],
             "prefix audit horizon mismatch")
    _require(len(result["candidates"]) >= len(rows), "more terminal owners than completed paths")
    # Every captured owner must match a terminal candidate's four authoritative
    # continuations, and vice versa. Hashes are integrity evidence, not a proof
    # against a malicious producer who fabricates both engine results and states.
    names = ("strategic_continuation", "research_continuation", "macro_continuation", "force_continuation")
    owner_keys = {tuple(row["owner_hashes"][name] for name in names) for row in rows}
    leaf_keys = set()
    for candidate in result["candidates"]:
        leaf = candidate["leaf"]
        _require(leaf["end_date"] == settings["end_date"], "prefix leaf horizon mismatch")
        _require(candidate["steps"][0]["owner_state_fingerprint"] == root.fingerprint, "prefix path root mismatch")
        leaf_keys.add(tuple(leaf[name + "_sha256"] for name in names))
    _require(owner_keys == leaf_keys, "terminal owner coverage differs from prefix leaves")
    return dict(raw)
