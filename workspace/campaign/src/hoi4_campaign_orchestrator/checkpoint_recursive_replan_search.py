from __future__ import annotations

"""Exact recursive checkpoint-conditioned replanning at future construction boundaries.

v0.73 composes three already-owned layers:

* v0.70 regenerates the *current* legal action universe from a self-contained
  :class:`PlayalongOwnerState`;
* v0.72 converts one current-date portfolio into a serializable
  :class:`UnifiedCountryBranchNode` and applies any exact one-new-MIL root choice;
* the existing Unified suffix owner advances Strategic/Research/Macro/Force chronology.

The only new control-flow responsibility here is to stop the Unified suffix when a
represented construction completes, capture the next-day exact owner state, regenerate
that state's action universe, and recurse.  Exact owner-state fingerprints are cache
keys: if two histories reach the same complete future-relevant checkpoint state, their
remaining subtree is evaluated once and reused for both path prefixes.

No weighted score, owner arithmetic, production formula, or state approximation is
introduced by this module.
"""

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date
from hashlib import sha256
from typing import Any, Iterable, Mapping, Sequence

from .checkpoint_conditioned_replan import (
    CheckpointConditionedActionGenerator,
    CheckpointConditionedActionUniverse,
    RESEARCH_ASSIGNMENT_MODES,
)
from .checkpoint_conditioned_suffix_search import (
    CheckpointConditionedSuffixSearchEngine,
    CheckpointSuffixPortfolio,
)
from .country_policy import CountryPolicyObjective, SimpleCountryPolicyRequest
from .model import canonical_json, parse_date
from .playalong_owner_checkpoint import PlayalongOwnerState
from .production_choice_country_search import ExactIncrementalMilProductionChoiceSearchEngine
from .unified_country_search import UnifiedCountryBranchCandidate, UnifiedCountryBranchNode

RECURSIVE_CHECKPOINT_SEARCH_SCHEMA = 1
RECURSIVE_CHECKPOINT_SEARCH_VERSION = "0.1.0"
RECURSIVE_CHECKPOINT_SEARCH_STATUS = "EXACT_RECURSIVE_CHECKPOINT_REPLAN_WITH_STATE_REUSE"
RECURSIVE_CHECKPOINT_SEARCH_BOUNDARY = (
    "EXACT WITHIN EACH REGENERATED CHECKPOINT ACTION UNIVERSE; FUTURE REPRESENTED "
    "CONSTRUCTION COMPLETIONS BECOME NEXT-DAY FRESH-REPLAN BOUNDARIES; EXACTLY ONE "
    "PENDING NEW MIL MAY BRANCH THROUGH THE EXISTING V0.58 OWNER; COMPLETE "
    "PLAYALONGOWNERSTATE FINGERPRINTS ARE REUSED AS EXACT SUBTREE CACHE KEYS; "
    "SIMULTANEOUS EARLIER START-OF-DAY FOCUS DECISIONS FAIL CLOSED; DOCKYARD "
    "ALLOCATION RETAINS THE EXISTING PRODUCTION-AWARE OWNER BOUNDARY"
)
RECURSIVE_PLAYER_DECISION_SEARCH_VERSION = "0.2.0"
RECURSIVE_PLAYER_DECISION_SEARCH_STATUS = "EXACT_RECURSIVE_PLAYER_DECISION_REPLAN_WITH_STATE_REUSE"
RECURSIVE_PLAYER_DECISION_SEARCH_BOUNDARY = (
    "EXACT WITHIN EACH REGENERATED CHECKPOINT ACTION UNIVERSE; THE SUFFIX STOPS AT THE "
    "EARLIEST REPRESENTED PLAYER DECISION: FOCUS COMPLETION AT START OF DAY OR RESEARCH/"
    "CONSTRUCTION COMPLETION AT END OF DAY, WITH SAME-DAY END-OF-DAY EVENTS COALESCED "
    "INTO ONE NEXT-DAY CHECKPOINT. CALLER-BOUNDED POLITICAL CANDIDATES THAT ARE NOT "
    "CURRENTLY LEGAL ALSO CREATE A START-OF-DAY BOUNDARY WHEN THE AUTHORITATIVE STRATEGIC "
    "OWNER FIRST ACCEPTS THEM; A NO-OP DECLINES THAT FIRST-AVAILABILITY OPPORTUNITY FOR THE "
    "REMAINING MODELED HORIZON. V0.74 EXACT ACTION-PREPARATION CACHES ARE REUSED."
)


class RecursiveCheckpointReplanSearchError(ValueError):
    pass


def _hash_id(prefix: str, payload: Any) -> str:
    return prefix + sha256(canonical_json(payload).encode()).hexdigest()[:24]


@dataclass(frozen=True, slots=True)
class RecursiveCheckpointStep:
    checkpoint_date: str
    owner_state_fingerprint: str
    action_universe_fingerprint: str
    portfolio: CheckpointSuffixPortfolio
    boundary_after: str | None
    boundary_phase: str | None = None
    boundary_event_kinds: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        out = {
            "checkpoint_date": self.checkpoint_date,
            "owner_state_fingerprint": self.owner_state_fingerprint,
            "action_universe_fingerprint": self.action_universe_fingerprint,
            "portfolio": self.portfolio.to_dict(),
            "boundary_after": self.boundary_after,
        }
        # Keep legacy construction-only serialization byte-for-byte stable.
        if self.boundary_phase is not None:
            out["boundary_phase"] = self.boundary_phase
        if self.boundary_event_kinds:
            out["boundary_event_kinds"] = list(self.boundary_event_kinds)
        return out


@dataclass(frozen=True, slots=True)
class RecursiveCheckpointCandidate:
    steps: tuple[RecursiveCheckpointStep, ...]
    leaf: UnifiedCountryBranchCandidate
    _path_id_cache: str | None = field(default=None, init=False, repr=False, compare=False)
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    @property
    def path_id(self) -> str:
        cached = self._path_id_cache
        if cached is None:
            cached = _hash_id("recursivecheckpointpath-", [x.to_dict() for x in self.steps])
            object.__setattr__(self, "_path_id_cache", cached)
        return cached

    @property
    def metric_map(self) -> dict[str, float]:
        return self.leaf.metric_map

    @property
    def future_state_sha256(self) -> str:
        return self.leaf.future_state_sha256

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = _hash_id("recursivecheckpointcandidate-", self.to_dict(include_fingerprint=False))
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "path_id": self.path_id,
            "steps": [x.to_dict() for x in self.steps],
            "leaf": self.leaf.to_dict(),
            "metrics": dict(self.leaf.metrics),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class RecursiveCheckpointSearchAudit:
    root_checkpoint_date: str
    final_horizon: str
    portfolios_enumerated: int
    segment_evaluations: int
    fresh_replan_boundaries: int
    unique_expanded_owner_states: int
    exact_state_cache_hits: int
    exact_state_cache_misses: int
    exact_boundary_state_count: int
    maximum_replan_depth_reached: int
    all_nodes_roundtrip: bool | None
    final_future_state_count: int
    final_merge_groups: tuple[tuple[str, tuple[str, ...]], ...]
    node_roundtrip_validation_mode: str = "full"
    candidate_retention_mode: str = "all_exact_candidates"
    dominated_suffix_fragments_pruned: int = 0
    factorized_space_audits: tuple[Mapping[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        out = {
            "root_checkpoint_date": self.root_checkpoint_date,
            "final_horizon": self.final_horizon,
            "portfolios_enumerated": self.portfolios_enumerated,
            "segment_evaluations": self.segment_evaluations,
            "fresh_replan_boundaries": self.fresh_replan_boundaries,
            "unique_expanded_owner_states": self.unique_expanded_owner_states,
            "exact_state_cache_hits": self.exact_state_cache_hits,
            "exact_state_cache_misses": self.exact_state_cache_misses,
            "exact_boundary_state_count": self.exact_boundary_state_count,
            "maximum_replan_depth_reached": self.maximum_replan_depth_reached,
            "all_nodes_roundtrip": self.all_nodes_roundtrip,
            "final_future_state_count": self.final_future_state_count,
            "final_merge_groups": {k: list(v) for k, v in self.final_merge_groups},
        }
        # Preserve predecessor fingerprints in the historical full-validation mode.
        if self.node_roundtrip_validation_mode != "full":
            out["node_roundtrip_validation_mode"] = self.node_roundtrip_validation_mode
        if self.candidate_retention_mode != "all_exact_candidates":
            out["candidate_retention_mode"] = self.candidate_retention_mode
            out["dominated_suffix_fragments_pruned"] = self.dominated_suffix_fragments_pruned
        if self.factorized_space_audits:
            out["factorized_space_audits"] = [deepcopy(dict(x)) for x in self.factorized_space_audits]
        return out


@dataclass(frozen=True, slots=True)
class RecursiveCheckpointSearchResult:
    candidates: tuple[RecursiveCheckpointCandidate, ...]
    frontier: tuple[RecursiveCheckpointCandidate, ...]
    audit: RecursiveCheckpointSearchAudit
    schema_version: int = RECURSIVE_CHECKPOINT_SEARCH_SCHEMA
    version: str = RECURSIVE_CHECKPOINT_SEARCH_VERSION
    status: str = RECURSIVE_CHECKPOINT_SEARCH_STATUS
    boundary: str = RECURSIVE_CHECKPOINT_SEARCH_BOUNDARY
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = _hash_id("recursivecheckpointsearch-", self.to_dict(include_fingerprint=False))
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version,
            "version": self.version,
            "status": self.status,
            "boundary": self.boundary,
            "candidates": [x.to_dict() for x in self.candidates],
            "frontier": [x.to_dict() for x in self.frontier],
            "audit": self.audit.to_dict(),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class _SuffixFragment:
    steps: tuple[RecursiveCheckpointStep, ...]
    leaf: UnifiedCountryBranchCandidate
    # Canonical JSON body of ``steps`` without the surrounding brackets.  Carrying
    # this forward avoids reserializing the entire recursive suffix at every parent
    # solely to recover the same deterministic ordering.
    canonical_steps_body: str

    @property
    def canonical_steps_json(self) -> str:
        return "[" + self.canonical_steps_body + "]"


def _step_canonical_json(step: RecursiveCheckpointStep) -> str:
    return canonical_json(step.to_dict())


def _prepend_fragment(step: RecursiveCheckpointStep, suffix: _SuffixFragment) -> _SuffixFragment:
    head = _step_canonical_json(step)
    body = head if not suffix.canonical_steps_body else head + "," + suffix.canonical_steps_body
    return _SuffixFragment((step, *suffix.steps), suffix.leaf, body)


def _terminal_fragment(step: RecursiveCheckpointStep, leaf: UnifiedCountryBranchCandidate) -> _SuffixFragment:
    return _SuffixFragment((step,), leaf, _step_canonical_json(step))


def _dominates(
    a: RecursiveCheckpointCandidate,
    b: RecursiveCheckpointCandidate,
    objectives: Sequence[CountryPolicyObjective],
) -> bool:
    ma = a.metric_map
    mb = b.metric_map
    strict = False
    for obj in objectives:
        av = ma[obj.objective_id]
        bv = mb[obj.objective_id]
        if obj.sense == "maximize":
            if av < bv:
                return False
            strict = strict or av > bv
        else:
            if av > bv:
                return False
            strict = strict or av < bv
    return strict


def exact_recursive_checkpoint_pareto(
    rows: Iterable[RecursiveCheckpointCandidate],
    objectives: Sequence[CountryPolicyObjective],
) -> tuple[RecursiveCheckpointCandidate, ...]:
    """Return the exact nondominated frontier without an all-pairs materialization.

    The former implementation compared every candidate with every other candidate.
    Maintaining the frontier incrementally is Pareto-exact because strict componentwise
    dominance is transitive: once a row is dominated by a current survivor it can never
    become nondominated after later survivors replace that dominator.  Candidate ordering
    remains deterministic and the final public ordering is still ``path_id``.
    """
    survivors: list[RecursiveCheckpointCandidate] = []
    for x in sorted(tuple(rows), key=lambda row: row.path_id):
        if any(_dominates(y, x, objectives) for y in survivors):
            continue
        survivors = [y for y in survivors if not _dominates(x, y, objectives)]
        survivors.append(x)
    return tuple(sorted(survivors, key=lambda x: x.path_id))


def _exact_fragment_pareto(
    rows: Iterable[_SuffixFragment], objectives: Sequence[CountryPolicyObjective],
) -> tuple[_SuffixFragment, ...]:
    """Pareto-prune complete suffixes from one exact checkpoint.

    Every row begins from the same checkpoint state. Therefore prepending any common
    earlier prefix leaves its absolute final objective metrics unchanged, and a strictly
    dominated complete suffix can never become nondominated upstream. Objective vectors
    are materialized once per row so repeated dominance comparisons do not rebuild metric
    dictionaries in the recursive hot path.
    """
    ordered = sorted(tuple(rows), key=lambda x: x.canonical_steps_json)
    entries: list[tuple[_SuffixFragment, tuple[float, ...]]] = []
    for row in ordered:
        metrics = dict(row.leaf.metrics)
        entries.append((row, tuple(float(metrics[obj.objective_id]) for obj in objectives)))

    senses = tuple(obj.sense for obj in objectives)

    def dominates_vector(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
        strict = False
        for av, bv, sense in zip(a, b, senses):
            if sense == "maximize":
                if av < bv:
                    return False
                strict = strict or av > bv
            else:
                if av > bv:
                    return False
                strict = strict or av < bv
        return strict

    survivors: list[tuple[_SuffixFragment, tuple[float, ...]]] = []
    for row, vector in entries:
        if any(dominates_vector(survivor_vector, vector) for _, survivor_vector in survivors):
            continue
        survivors = [
            (survivor, survivor_vector)
            for survivor, survivor_vector in survivors
            if not dominates_vector(vector, survivor_vector)
        ]
        survivors.append((row, vector))
    return tuple(row for row, _ in survivors)


class ExactRecursiveCheckpointReplanSearchEngine:
    """Recursively re-open exact checkpoint action menus at later build completions."""

    def __init__(
        self,
        coordinator: Any,
        *,
        action_generator: Any | None = None,
        boundary_suffix_engine: Any | None = None,
        enable_action_preparation_cache: bool = True,
        validate_node_roundtrips: bool = True,
        retain_only_pareto_suffixes: bool = False,
    ) -> None:
        self.coordinator = coordinator
        self.action_generator = action_generator or CheckpointConditionedActionGenerator(
            coordinator, enable_preparation_cache=enable_action_preparation_cache
        )
        self.boundary_suffix_engine = boundary_suffix_engine or ExactIncrementalMilProductionChoiceSearchEngine(coordinator)
        self.root_engine = CheckpointConditionedSuffixSearchEngine(coordinator, self.boundary_suffix_engine)
        self._cache: dict[tuple[Any, ...], tuple[_SuffixFragment, ...]] = {}
        self._portfolios = 0
        self._segments = 0
        self._boundaries = 0
        self._cache_hits = 0
        self._cache_misses = 0
        self._max_depth_seen = 0
        self._roundtrip = True
        self._expanded_states: set[str] = set()
        self._boundary_states: set[str] = set()
        self._max_segment_evaluations = 0
        self.validate_node_roundtrips = bool(validate_node_roundtrips)
        self.retain_only_pareto_suffixes = bool(retain_only_pareto_suffixes)
        self._terminal_owner_states = None
        self._dominated_fragments_pruned = 0
        self._portfolio_space_factory = None
        self._portfolio_space_contract = None
        self._max_factorized_portfolios_per_boundary = 0
        self._factorized_space_audits: list[dict[str, Any]] = []
        self._bind_terminal_owner_fingerprints = False


    def clear_action_preparation_cache(self, *, reset_stats: bool = True) -> None:
        clear = getattr(self.action_generator, "clear_preparation_cache", None)
        if callable(clear):
            clear(reset_stats=reset_stats)

    def action_preparation_cache_audit(self) -> Mapping[str, Any]:
        audit = getattr(self.action_generator, "preparation_cache_audit", None)
        if callable(audit):
            return deepcopy(dict(audit()))
        return {"enabled": False, "status": "ACTION_GENERATOR_DOES_NOT_EXPOSE_PREPARATION_CACHE"}

    @staticmethod
    def _pending_mils(state: PlayalongOwnerState) -> int:
        pending = dict(state.production).get("pending_new_mil_factories", 0)
        if type(pending) is not int or pending < 0:
            raise RecursiveCheckpointReplanSearchError(
                "pending new MIL count must be a nonnegative integer"
            )
        if pending > 1:
            from .pending_mil_allocations import validate_pending_mil_evidence
            validate_pending_mil_evidence(state.production, state.macro_continuation, state.checkpoint_date)
        return pending

    @staticmethod
    def _political_key(rows: Sequence[Mapping[str, Any]]) -> str:
        return sha256(canonical_json([dict(x) for x in rows]).encode()).hexdigest()

    def _cache_key(
        self,
        state: PlayalongOwnerState,
        *,
        end: date,
        remaining_depth: int,
        max_portfolios_per_boundary: int,
        include_political_noop: bool,
        max_focus_choices: int,
        max_research_choices_per_slot: int,
        political_candidates: Sequence[Mapping[str, Any]],
        boundary_mode: str,
        research_assignment_mode: str,
        allow_pending_mil_defer: bool,
        allow_existing_mil_reassignment: bool,
        max_existing_mil_reassignment_choices: int,
    ) -> tuple[Any, ...]:
        return (
            state.fingerprint,
            end.isoformat(),
            remaining_depth,
            max_portfolios_per_boundary,
            include_political_noop,
            max_focus_choices,
            max_research_choices_per_slot,
            self._political_key(political_candidates),
            boundary_mode,
            research_assignment_mode,
            allow_pending_mil_defer,
            allow_existing_mil_reassignment,
            max_existing_mil_reassignment_choices,
            self._portfolio_space_contract,
            self._max_factorized_portfolios_per_boundary,
            self._bind_terminal_owner_fingerprints,
        )

    def _tick_segment(self) -> None:
        self._segments += 1
        if self._segments > self._max_segment_evaluations:
            raise RecursiveCheckpointReplanSearchError(
                f"exact recursive search exceeded max_segment_evaluations={self._max_segment_evaluations}; "
                "raise the explicit bound or narrow the checkpoint menus"
            )

    def _universe(
        self,
        request: SimpleCountryPolicyRequest,
        state: PlayalongOwnerState,
        *,
        max_focus_choices: int,
        max_research_choices_per_slot: int,
        political_candidates: Sequence[Mapping[str, Any]],
        research_assignment_mode: str,
        allow_pending_mil_defer: bool,
        allow_existing_mil_reassignment: bool,
        max_existing_mil_reassignment_choices: int,
    ) -> CheckpointConditionedActionUniverse:
        return self.action_generator.generate(
            request,
            state,
            max_focus_choices=max_focus_choices,
            max_research_choices_per_slot=max_research_choices_per_slot,
            research_assignment_mode=research_assignment_mode,
            pending_unassigned_military_factories=self._pending_mils(state),
            allow_pending_mil_defer=allow_pending_mil_defer,
            allow_existing_mil_reassignment=allow_existing_mil_reassignment,
            max_existing_mil_reassignment_choices=max_existing_mil_reassignment_choices,
            political_candidates=political_candidates,
        )

    def _search_state(
        self,
        request: SimpleCountryPolicyRequest,
        state: PlayalongOwnerState,
        *,
        end: date,
        depth: int,
        max_replan_depth: int,
        max_portfolios_per_boundary: int,
        include_political_noop: bool,
        max_focus_choices: int,
        max_research_choices_per_slot: int,
        political_candidates: Sequence[Mapping[str, Any]],
        boundary_mode: str,
        research_assignment_mode: str,
        allow_pending_mil_defer: bool,
        allow_existing_mil_reassignment: bool,
        max_existing_mil_reassignment_choices: int,
    ) -> tuple[_SuffixFragment, ...]:
        self._max_depth_seen = max(self._max_depth_seen, depth)
        checkpoint = parse_date(state.checkpoint_date)
        if checkpoint > end:
            raise RecursiveCheckpointReplanSearchError("checkpoint lies after recursive search horizon")
        remaining = max_replan_depth - depth
        key = self._cache_key(
            state, end=end, remaining_depth=remaining,
            max_portfolios_per_boundary=max_portfolios_per_boundary,
            include_political_noop=include_political_noop,
            max_focus_choices=max_focus_choices,
            max_research_choices_per_slot=max_research_choices_per_slot,
            political_candidates=political_candidates,
            boundary_mode=boundary_mode,
            research_assignment_mode=research_assignment_mode,
            allow_pending_mil_defer=allow_pending_mil_defer,
            allow_existing_mil_reassignment=allow_existing_mil_reassignment,
            max_existing_mil_reassignment_choices=max_existing_mil_reassignment_choices,
        )
        cached = self._cache.get(key)
        if cached is not None:
            self._cache_hits += 1
            return cached
        self._cache_misses += 1
        self._expanded_states.add(state.fingerprint)

        universe = self._universe(
            request, state,
            max_focus_choices=max_focus_choices,
            max_research_choices_per_slot=max_research_choices_per_slot,
            political_candidates=political_candidates,
            research_assignment_mode=research_assignment_mode,
            allow_pending_mil_defer=allow_pending_mil_defer,
            allow_existing_mil_reassignment=allow_existing_mil_reassignment,
            max_existing_mil_reassignment_choices=max_existing_mil_reassignment_choices,
        )
        current_political = {
            (str(x.payload.get("action_type", "")), str(x.payload.get("id", "")))
            for x in universe.political_actions
        }
        future_political_candidates = tuple(
            dict(raw) for raw in political_candidates
            if (str(raw.get("action_type", "")).strip().lower(), str(raw.get("id", "")).strip())
            not in current_political
        )
        factorized_space = None
        if self._portfolio_space_factory is not None:
            factorized_space = self._portfolio_space_factory(state, universe, self.root_engine)
        if factorized_space is None:
            portfolios = self.root_engine.enumerate_portfolios(
                universe,
                owner_state=state,
                max_portfolios=max_portfolios_per_boundary,
                include_political_noop=include_political_noop,
                research_assignment_mode=research_assignment_mode,
            )
            portfolio_count = len(portfolios)
            portfolio_iterator = iter(portfolios)
        else:
            if getattr(factorized_space, "owner_state_fingerprint", None) != state.fingerprint:
                raise RecursiveCheckpointReplanSearchError("factorized portfolio space belongs to a different owner state")
            if getattr(factorized_space, "action_universe_fingerprint", None) != universe.fingerprint:
                raise RecursiveCheckpointReplanSearchError("factorized portfolio space belongs to a different action universe")
            portfolio_count = int(getattr(factorized_space, "count", 0))
            if portfolio_count < 1:
                raise RecursiveCheckpointReplanSearchError("factorized portfolio space is empty")
            if portfolio_count > self._max_factorized_portfolios_per_boundary:
                raise RecursiveCheckpointReplanSearchError(
                    f"exact factorized portfolio universe has {portfolio_count} combinations, above "
                    f"max_factorized_portfolios_per_boundary={self._max_factorized_portfolios_per_boundary}"
                )
            portfolio_iterator = factorized_space.iter_portfolios()
        self._portfolios += portfolio_count
        fragments: list[_SuffixFragment] = []
        streamed = 0
        stream_digest = sha256()
        production_ids: set[str] = set()
        force_ids: set[str] = set()
        for portfolio in portfolio_iterator:
            streamed += 1
            encoded = portfolio.portfolio_id.encode("utf-8")
            stream_digest.update(len(encoded).to_bytes(8, "big")); stream_digest.update(encoded)
            if portfolio.production_action is not None:
                production_ids.add(portfolio.production_action.option_id)
            if portfolio.force_action is not None:
                force_ids.add(portfolio.force_action.option_id)
            node = self.root_engine._node_for_portfolio(request, state, universe, portfolio)
            if self.validate_node_roundtrips:
                clone = UnifiedCountryBranchNode.from_dict(node.to_dict())
                self._roundtrip = bool(self._roundtrip) and canonical_json(clone.to_dict()) == canonical_json(node.to_dict())
            capture: dict[str, Any] = {}
            terminal_owner: dict[str, Any] = {}
            self._tick_segment()
            leaf = self.boundary_suffix_engine.evaluate_construction_suffix(
                request,
                node,
                portfolio.construction_action.option_id,
                end_date=end,
                max_focus_choices=max_focus_choices,
                max_research_choices_per_slot=max_research_choices_per_slot,
                stop_at_next_construction_completion=(boundary_mode == "construction_only"),
                stop_at_next_player_decision_boundary=(boundary_mode == "player_decisions"),
                political_boundary_candidates=(future_political_candidates if boundary_mode == "player_decisions" else ()),
                owner_boundary_capture=capture,
                **({"allow_pending_mil_defer": True} if allow_pending_mil_defer else {}),
                **({"terminal_owner_capture": terminal_owner} if self._terminal_owner_states is not None else {}),
                **({"bind_terminal_owner_fingerprint": True} if self._bind_terminal_owner_fingerprints else {}),
            )
            next_state_raw = capture.get("owner_state")
            boundary_after = None
            if next_state_raw is not None:
                next_state = PlayalongOwnerState.from_mapping(next_state_raw)
                boundary_after = next_state.checkpoint_date
                self._boundaries += 1
                self._boundary_states.add(next_state.fingerprint)
            step = RecursiveCheckpointStep(
                checkpoint_date=state.checkpoint_date,
                owner_state_fingerprint=state.fingerprint,
                action_universe_fingerprint=universe.fingerprint,
                portfolio=portfolio,
                boundary_after=boundary_after,
                boundary_phase=(str(capture.get("phase")) if boundary_mode == "player_decisions" and capture.get("phase") else None),
                boundary_event_kinds=(tuple(map(str, capture.get("event_kinds", ()) or ())) if boundary_mode == "player_decisions" else ()),
            )
            if next_state_raw is None:
                if self._terminal_owner_states is not None:
                    terminal_state = PlayalongOwnerState.from_mapping(terminal_owner)
                    self._terminal_owner_states[terminal_state.fingerprint] = terminal_state
                fragments.append(_terminal_fragment(step, leaf))
                continue
            next_state = PlayalongOwnerState.from_mapping(next_state_raw)
            if parse_date(next_state.checkpoint_date) > end:
                if self._terminal_owner_states is not None:
                    self._terminal_owner_states[next_state.fingerprint] = next_state
                # The build completed on the final modeled day.  The next player choice
                # lies outside the requested horizon, so the boundary leaf is terminal.
                fragments.append(_terminal_fragment(step, leaf))
                continue
            if depth >= max_replan_depth:
                raise RecursiveCheckpointReplanSearchError(
                    f"fresh replan boundary {next_state.checkpoint_date} exceeds max_replan_depth={max_replan_depth}; "
                    "raise the explicit exact-depth bound"
                )
            suffixes = self._search_state(
                request,
                next_state,
                end=end,
                depth=depth + 1,
                max_replan_depth=max_replan_depth,
                max_portfolios_per_boundary=max_portfolios_per_boundary,
                include_political_noop=include_political_noop,
                max_focus_choices=max_focus_choices,
                max_research_choices_per_slot=max_research_choices_per_slot,
                political_candidates=political_candidates,
                boundary_mode=boundary_mode,
                research_assignment_mode=research_assignment_mode,
                allow_pending_mil_defer=allow_pending_mil_defer,
                allow_existing_mil_reassignment=allow_existing_mil_reassignment,
                max_existing_mil_reassignment_choices=max_existing_mil_reassignment_choices,
            )
            for suffix in suffixes:
                fragments.append(_prepend_fragment(step, suffix))

        if streamed != portfolio_count:
            raise RecursiveCheckpointReplanSearchError(
                f"portfolio stream emitted {streamed} rows but declared {portfolio_count}"
            )
        if factorized_space is not None:
            self._factorized_space_audits.append({
                **deepcopy(dict(factorized_space.descriptor)),
                "space_fingerprint": str(factorized_space.fingerprint),
                "portfolio_id_stream_sha256": stream_digest.hexdigest(),
                "evaluated_count": streamed,
                "distinct_production_actions": len(production_ids),
                "distinct_force_actions": len(force_ids),
            })

        if self.retain_only_pareto_suffixes and fragments:
            before = len(fragments)
            out = _exact_fragment_pareto(fragments, request.objectives)
            self._dominated_fragments_pruned += before - len(out)
        else:
            out = tuple(sorted(fragments, key=lambda x: x.canonical_steps_json))
        self._cache[key] = out
        return out

    def search(
        self,
        request: SimpleCountryPolicyRequest,
        owner_state: PlayalongOwnerState | Mapping[str, Any],
        *,
        end_date: str | date,
        max_replan_depth: int = 6,
        max_portfolios_per_boundary: int = 4096,
        max_segment_evaluations: int = 20000,
        include_political_noop: bool = True,
        max_focus_choices: int = 5,
        max_research_choices_per_slot: int = 3,
        political_candidates: Sequence[Mapping[str, Any]] = (),
        boundary_mode: str = "construction_only",
        research_assignment_mode: str = "legacy_per_slot",
        allow_pending_mil_defer: bool = False,
        allow_existing_mil_reassignment: bool = False,
        max_existing_mil_reassignment_choices: int = 4096,
        terminal_owner_states: dict[str, PlayalongOwnerState] | None = None,
        portfolio_space_factory: Any | None = None,
        portfolio_space_contract: str | None = None,
        max_factorized_portfolios_per_boundary: int = 1000000,
        bind_terminal_owner_fingerprints: bool = False,
    ) -> RecursiveCheckpointSearchResult:
        self._terminal_owner_states = terminal_owner_states
        if terminal_owner_states is not None:
            terminal_owner_states.clear()
        if isinstance(max_replan_depth, bool) or max_replan_depth < 0:
            raise RecursiveCheckpointReplanSearchError("max_replan_depth must be a nonnegative integer")
        if isinstance(max_segment_evaluations, bool) or max_segment_evaluations < 1:
            raise RecursiveCheckpointReplanSearchError("max_segment_evaluations must be positive")
        if boundary_mode not in {"construction_only", "player_decisions"}:
            raise RecursiveCheckpointReplanSearchError(
                "boundary_mode must be 'construction_only' or 'player_decisions'"
            )
        if research_assignment_mode not in RESEARCH_ASSIGNMENT_MODES:
            raise RecursiveCheckpointReplanSearchError(
                "research_assignment_mode must be 'legacy_per_slot' or 'bounded_schedules'"
            )
        if type(allow_pending_mil_defer) is not bool:
            raise RecursiveCheckpointReplanSearchError("allow_pending_mil_defer must be boolean")
        if type(allow_existing_mil_reassignment) is not bool:
            raise RecursiveCheckpointReplanSearchError("allow_existing_mil_reassignment must be boolean")
        if (isinstance(max_existing_mil_reassignment_choices, bool)
                or max_existing_mil_reassignment_choices < 1):
            raise RecursiveCheckpointReplanSearchError(
                "max_existing_mil_reassignment_choices must be positive"
            )
        if portfolio_space_factory is not None and not str(portfolio_space_contract or "").strip():
            raise RecursiveCheckpointReplanSearchError(
                "portfolio_space_contract is required with a factorized portfolio-space factory"
            )
        if (isinstance(max_factorized_portfolios_per_boundary, bool)
                or max_factorized_portfolios_per_boundary < 1):
            raise RecursiveCheckpointReplanSearchError(
                "max_factorized_portfolios_per_boundary must be positive"
            )
        if type(bind_terminal_owner_fingerprints) is not bool:
            raise RecursiveCheckpointReplanSearchError("bind_terminal_owner_fingerprints must be boolean")
        state = owner_state if isinstance(owner_state, PlayalongOwnerState) else PlayalongOwnerState.from_mapping(owner_state)
        if state.country_tag != request.country_tag:
            raise RecursiveCheckpointReplanSearchError("checkpoint country does not match request")
        end = parse_date(end_date)
        if end < parse_date(state.checkpoint_date) or end > request.end_date:
            raise RecursiveCheckpointReplanSearchError("recursive horizon lies outside checkpoint/request range")

        self._cache.clear()
        self._portfolios = self._segments = self._boundaries = 0
        self._cache_hits = self._cache_misses = 0
        self._max_depth_seen = 0
        self._dominated_fragments_pruned = 0
        self._roundtrip = True if self.validate_node_roundtrips else None
        self._expanded_states.clear()
        self._boundary_states.clear()
        self._max_segment_evaluations = max_segment_evaluations
        self._portfolio_space_factory = portfolio_space_factory
        self._portfolio_space_contract = (
            None if portfolio_space_factory is None else str(portfolio_space_contract)
        )
        self._max_factorized_portfolios_per_boundary = max_factorized_portfolios_per_boundary
        self._factorized_space_audits = []
        self._bind_terminal_owner_fingerprints = bind_terminal_owner_fingerprints

        fragments = self._search_state(
            request,
            state,
            end=end,
            depth=0,
            max_replan_depth=max_replan_depth,
            max_portfolios_per_boundary=max_portfolios_per_boundary,
            include_political_noop=include_political_noop,
            max_focus_choices=max_focus_choices,
            max_research_choices_per_slot=max_research_choices_per_slot,
            political_candidates=tuple(political_candidates),
            boundary_mode=boundary_mode,
            research_assignment_mode=research_assignment_mode,
            allow_pending_mil_defer=allow_pending_mil_defer,
            allow_existing_mil_reassignment=allow_existing_mil_reassignment,
            max_existing_mil_reassignment_choices=max_existing_mil_reassignment_choices,
        )
        candidates = tuple(sorted(
            (RecursiveCheckpointCandidate(x.steps, x.leaf) for x in fragments),
            key=lambda x: x.path_id,
        ))
        if not candidates:
            raise RecursiveCheckpointReplanSearchError(
                "exact recursive search produced no terminal candidates; bounded action generation must fail closed rather than report empty success"
            )
        frontier = exact_recursive_checkpoint_pareto(candidates, request.objectives)
        groups: dict[str, list[str]] = {}
        for row in candidates:
            groups.setdefault(row.future_state_sha256, []).append(row.path_id)
        merge_groups = tuple(sorted((k, tuple(sorted(v))) for k, v in groups.items()))
        if self.validate_node_roundtrips and not self._roundtrip:
            raise RecursiveCheckpointReplanSearchError("one or more recursive checkpoint nodes failed exact round-trip")
        audit = RecursiveCheckpointSearchAudit(
            root_checkpoint_date=state.checkpoint_date,
            final_horizon=end.isoformat(),
            portfolios_enumerated=self._portfolios,
            segment_evaluations=self._segments,
            fresh_replan_boundaries=self._boundaries,
            unique_expanded_owner_states=len(self._expanded_states),
            exact_state_cache_hits=self._cache_hits,
            exact_state_cache_misses=self._cache_misses,
            exact_boundary_state_count=len(self._boundary_states),
            maximum_replan_depth_reached=self._max_depth_seen,
            all_nodes_roundtrip=self._roundtrip,
            final_future_state_count=len(groups),
            final_merge_groups=merge_groups,
            node_roundtrip_validation_mode=("full" if self.validate_node_roundtrips else "not_performed_execution_fast_mode"),
            candidate_retention_mode=("pareto_exact_frontier_only" if self.retain_only_pareto_suffixes else "all_exact_candidates"),
            dominated_suffix_fragments_pruned=self._dominated_fragments_pruned,
            factorized_space_audits=tuple(sorted(
                self._factorized_space_audits,
                key=lambda x: (str(x.get("owner_state_fingerprint", "")), str(x.get("space_fingerprint", ""))),
            )),
        )
        if boundary_mode == "player_decisions":
            return RecursiveCheckpointSearchResult(
                candidates, frontier, audit,
                version=RECURSIVE_PLAYER_DECISION_SEARCH_VERSION,
                status=RECURSIVE_PLAYER_DECISION_SEARCH_STATUS,
                boundary=RECURSIVE_PLAYER_DECISION_SEARCH_BOUNDARY,
            )
        return RecursiveCheckpointSearchResult(candidates, frontier, audit)


__all__ = [
    "RECURSIVE_CHECKPOINT_SEARCH_SCHEMA", "RECURSIVE_CHECKPOINT_SEARCH_VERSION",
    "RECURSIVE_PLAYER_DECISION_SEARCH_VERSION", "RECURSIVE_PLAYER_DECISION_SEARCH_STATUS",
    "RECURSIVE_PLAYER_DECISION_SEARCH_BOUNDARY",
    "RECURSIVE_CHECKPOINT_SEARCH_STATUS", "RECURSIVE_CHECKPOINT_SEARCH_BOUNDARY",
    "RecursiveCheckpointReplanSearchError", "RecursiveCheckpointStep",
    "RecursiveCheckpointCandidate", "RecursiveCheckpointSearchAudit",
    "RecursiveCheckpointSearchResult", "exact_recursive_checkpoint_pareto",
    "ExactRecursiveCheckpointReplanSearchEngine",
]
