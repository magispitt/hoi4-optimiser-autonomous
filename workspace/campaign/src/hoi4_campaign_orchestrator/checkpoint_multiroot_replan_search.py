from __future__ import annotations

"""Pareto-exact continuation search across an exact checkpoint root set.

This module is a decomposition/sharding layer above the v0.75 recursive player-decision
search.  It does not replay or approximate the history before the checkpoint.  Callers
supply complete :class:`PlayalongOwnerState` roots captured at one common country/date;
each root is searched exactly inside the declared bounded action universe, its local exact
Pareto frontier is retained, and those local frontiers are merged into one exact global
frontier.  A candidate strictly dominated within one root can never become globally
nondominated because all roots use the same absolute final objective metrics.
"""

from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any, Callable, Mapping, Sequence

from .checkpoint_conditioned_replan import CheckpointConditionedActionGenerator
from .checkpoint_recursive_replan_search import (
    ExactRecursiveCheckpointReplanSearchEngine,
    RecursiveCheckpointCandidate,
    RecursiveCheckpointSearchAudit,
    exact_recursive_checkpoint_pareto,
)
from .country_policy import SimpleCountryPolicyRequest
from .model import canonical_json, parse_date
from .playalong_owner_checkpoint import PlayalongOwnerState

MULTIROOT_CHECKPOINT_SEARCH_SCHEMA = 1
MULTIROOT_CHECKPOINT_SEARCH_VERSION = "0.1.0"
MULTIROOT_CHECKPOINT_SEARCH_STATUS = "PARETO_EXACT_MULTIROOT_CHECKPOINT_CONTINUATION"
MULTIROOT_CHECKPOINT_SEARCH_BOUNDARY = (
    "PARETO-EXACT ACROSS A CALLER-SUPPLIED SET OF COMPLETE PLAYALONGOWNERSTATE ROOTS "
    "CAPTURED FOR ONE COUNTRY ON ONE CHECKPOINT DATE; EACH ROOT USES THE EXACT V0.75 "
    "PLAYER-DECISION REPLAN SEARCH INSIDE THE DECLARED BOUNDED ACTION UNIVERSE; ONLY "
    "COMPLETE LOCALLY DOMINATED TERMINAL SUFFIXES ARE OMITTED BEFORE THE CROSS-ROOT "
    "MERGE; PRE-CHECKPOINT PATH HISTORY IS NOT RECONSTRUCTED BY THIS CONTINUATION LAYER"
)


class MultiRootCheckpointSearchError(ValueError):
    pass


def _hash_id(prefix: str, payload: Any) -> str:
    return prefix + sha256(canonical_json(payload).encode()).hexdigest()[:24]


@dataclass(frozen=True, slots=True)
class MultiRootCheckpointRootSummary:
    root_owner_state_fingerprint: str
    recursive_result_fingerprint: str
    local_frontier_count: int
    audit: RecursiveCheckpointSearchAudit

    def to_dict(self) -> dict[str, Any]:
        return {
            "root_owner_state_fingerprint": self.root_owner_state_fingerprint,
            "recursive_result_fingerprint": self.recursive_result_fingerprint,
            "local_frontier_count": self.local_frontier_count,
            "audit": self.audit.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class MultiRootCheckpointSearchAudit:
    root_checkpoint_date: str
    input_root_count: int
    unique_root_count: int
    total_segment_evaluations: int
    total_portfolios_enumerated: int
    total_unique_expanded_owner_states_sum: int
    total_dominated_suffix_fragments_pruned: int
    local_frontier_candidate_count: int
    combined_frontier_count: int
    unique_local_frontier_future_states: int
    all_roots_roundtrip: bool | None
    action_preparation_cache: Mapping[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "root_checkpoint_date": self.root_checkpoint_date,
            "input_root_count": self.input_root_count,
            "unique_root_count": self.unique_root_count,
            "total_segment_evaluations": self.total_segment_evaluations,
            "total_portfolios_enumerated": self.total_portfolios_enumerated,
            "total_unique_expanded_owner_states_sum": self.total_unique_expanded_owner_states_sum,
            "total_dominated_suffix_fragments_pruned": self.total_dominated_suffix_fragments_pruned,
            "local_frontier_candidate_count": self.local_frontier_candidate_count,
            "combined_frontier_count": self.combined_frontier_count,
            "unique_local_frontier_future_states": self.unique_local_frontier_future_states,
            "all_roots_roundtrip": self.all_roots_roundtrip,
            "action_preparation_cache": dict(self.action_preparation_cache),
        }


@dataclass(frozen=True, slots=True)
class MultiRootCheckpointSearchResult:
    roots: tuple[MultiRootCheckpointRootSummary, ...]
    candidates: tuple[RecursiveCheckpointCandidate, ...]
    frontier: tuple[RecursiveCheckpointCandidate, ...]
    audit: MultiRootCheckpointSearchAudit
    schema_version: int = MULTIROOT_CHECKPOINT_SEARCH_SCHEMA
    version: str = MULTIROOT_CHECKPOINT_SEARCH_VERSION
    status: str = MULTIROOT_CHECKPOINT_SEARCH_STATUS
    boundary: str = MULTIROOT_CHECKPOINT_SEARCH_BOUNDARY
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = _hash_id("multirootcheckpointsearch-", self.to_dict(include_fingerprint=False))
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version,
            "version": self.version,
            "status": self.status,
            "boundary": self.boundary,
            "roots": [x.to_dict() for x in self.roots],
            "candidates": [x.to_dict() for x in self.candidates],
            "frontier": [x.to_dict() for x in self.frontier],
            "audit": self.audit.to_dict(),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


class ExactMultiRootCheckpointContinuationSearchEngine:
    """Search a same-date exact checkpoint root set and merge local Pareto frontiers."""

    def __init__(
        self,
        coordinator: Any,
        *,
        action_generator: Any | None = None,
        validate_node_roundtrips: bool = True,
        recursive_engine_factory: Callable[[], ExactRecursiveCheckpointReplanSearchEngine] | None = None,
    ) -> None:
        self.coordinator = coordinator
        self.action_generator = action_generator or CheckpointConditionedActionGenerator(coordinator)
        self.validate_node_roundtrips = bool(validate_node_roundtrips)
        self.recursive_engine_factory = recursive_engine_factory

    def _engine(self) -> ExactRecursiveCheckpointReplanSearchEngine:
        if self.recursive_engine_factory is not None:
            return self.recursive_engine_factory()
        return ExactRecursiveCheckpointReplanSearchEngine(
            self.coordinator,
            action_generator=self.action_generator,
            validate_node_roundtrips=self.validate_node_roundtrips,
            retain_only_pareto_suffixes=True,
        )

    def search(
        self,
        request: SimpleCountryPolicyRequest,
        owner_states: Sequence[PlayalongOwnerState | Mapping[str, Any]],
        *,
        end_date: str,
        max_replan_depth: int = 32,
        max_portfolios_per_boundary: int = 4096,
        max_segment_evaluations_per_root: int = 20000,
        include_political_noop: bool = True,
        max_focus_choices: int = 5,
        max_research_choices_per_slot: int = 3,
        political_candidates: Sequence[Mapping[str, Any]] = (),
        research_assignment_mode: str = "bounded_schedules",
    ) -> MultiRootCheckpointSearchResult:
        if not owner_states:
            raise MultiRootCheckpointSearchError("owner_states must be nonempty")
        normalized = tuple(
            x if isinstance(x, PlayalongOwnerState) else PlayalongOwnerState.from_mapping(x)
            for x in owner_states
        )
        input_count = len(normalized)
        unique_by_fp = {x.fingerprint: x for x in normalized}
        roots = tuple(unique_by_fp[k] for k in sorted(unique_by_fp))
        countries = {x.country_tag for x in roots}
        dates = {x.checkpoint_date for x in roots}
        if countries != {request.country_tag}:
            raise MultiRootCheckpointSearchError("all roots must match the request country")
        if len(dates) != 1:
            raise MultiRootCheckpointSearchError("all roots must share one checkpoint date")
        checkpoint_date = next(iter(dates))
        if parse_date(end_date) < parse_date(checkpoint_date):
            raise MultiRootCheckpointSearchError("end_date lies before checkpoint roots")

        summaries: list[MultiRootCheckpointRootSummary] = []
        local_frontiers: list[RecursiveCheckpointCandidate] = []
        audits: list[RecursiveCheckpointSearchAudit] = []
        for state in roots:
            result = self._engine().search(
                request,
                state,
                end_date=end_date,
                max_replan_depth=max_replan_depth,
                max_portfolios_per_boundary=max_portfolios_per_boundary,
                max_segment_evaluations=max_segment_evaluations_per_root,
                include_political_noop=include_political_noop,
                max_focus_choices=max_focus_choices,
                max_research_choices_per_slot=max_research_choices_per_slot,
                political_candidates=political_candidates,
                boundary_mode="player_decisions",
                research_assignment_mode=research_assignment_mode,
            )
            audits.append(result.audit)
            summaries.append(MultiRootCheckpointRootSummary(
                state.fingerprint, result.fingerprint, len(result.frontier), result.audit
            ))
            local_frontiers.extend(result.frontier)

        candidates = tuple(sorted(local_frontiers, key=lambda x: x.path_id))
        frontier = exact_recursive_checkpoint_pareto(candidates, request.objectives)
        roundtrip_values = [x.all_nodes_roundtrip for x in audits]
        if any(x is None for x in roundtrip_values):
            all_roundtrip: bool | None = None
        else:
            all_roundtrip = all(bool(x) for x in roundtrip_values)
        cache_audit_fn = getattr(self.action_generator, "preparation_cache_audit", None)
        cache_audit = dict(cache_audit_fn()) if callable(cache_audit_fn) else {
            "enabled": False, "status": "ACTION_GENERATOR_DOES_NOT_EXPOSE_PREPARATION_CACHE"
        }
        audit = MultiRootCheckpointSearchAudit(
            root_checkpoint_date=checkpoint_date,
            input_root_count=input_count,
            unique_root_count=len(roots),
            total_segment_evaluations=sum(x.segment_evaluations for x in audits),
            total_portfolios_enumerated=sum(x.portfolios_enumerated for x in audits),
            total_unique_expanded_owner_states_sum=sum(x.unique_expanded_owner_states for x in audits),
            total_dominated_suffix_fragments_pruned=sum(x.dominated_suffix_fragments_pruned for x in audits),
            local_frontier_candidate_count=len(candidates),
            combined_frontier_count=len(frontier),
            unique_local_frontier_future_states=len({x.future_state_sha256 for x in candidates}),
            all_roots_roundtrip=all_roundtrip,
            action_preparation_cache=cache_audit,
        )
        return MultiRootCheckpointSearchResult(tuple(summaries), candidates, frontier, audit)


__all__ = [
    "MULTIROOT_CHECKPOINT_SEARCH_SCHEMA", "MULTIROOT_CHECKPOINT_SEARCH_VERSION",
    "MULTIROOT_CHECKPOINT_SEARCH_STATUS", "MULTIROOT_CHECKPOINT_SEARCH_BOUNDARY",
    "MultiRootCheckpointSearchError", "MultiRootCheckpointRootSummary",
    "MultiRootCheckpointSearchAudit", "MultiRootCheckpointSearchResult",
    "ExactMultiRootCheckpointContinuationSearchEngine",
]
