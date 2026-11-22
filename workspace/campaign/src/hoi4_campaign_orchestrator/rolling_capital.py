

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace
from datetime import date, timedelta
from hashlib import sha256
from typing import Any, Mapping, Sequence
import math

from .capital_allocation import CapitalAllocationError
from .cross_domain import CrossDomainComponentSpec, build_cross_domain_program
from .fixed_budget import RobustMetric, robust_pareto
from .model import canonical_json, parse_date
from .fieldability import StartingForceBaseline
from .force_ledger import (
    ContinuousForceLedger, ForceLedgerContinuation, TrainingOrder, ForceDemandEvent,
    ManpowerPolicyChange, equipment_flows_from_macro_history,
    FORCE_LEDGER_CONTINUATION_STATUS, FORCE_LEDGER_CONTINUATION_VERSION,
)

ROLLING_CAPITAL_VERSION = "0.8.0"
ROLLING_CAPITAL_STATUS = "EXACT_SHARDABLE_FRONTIER_ROLLING_SEARCH"
ROLLING_CAPITAL_BOUNDARY = (
    "EXACT_RESUMABLE_FORCE_AND_CANONICAL_STREAMING_SITE_STATE_DYNAMIC_PROGRAMMING"
)
FUTURE_STATE_SIGNATURE_VERSION = "0.5.0"
FUTURE_STATE_SIGNATURE_STATUS = "SHARD_STABLE_CANONICAL_STREAMING_SITE_STATE_EXACT_EQUIVALENCE"


class RollingCapitalError(CapitalAllocationError):
    pass


@dataclass(frozen=True, slots=True)
class RollingForceLedgerConfig:
    baseline: StartingForceBaseline
    compact: Mapping[str, Any]
    training_orders: tuple[TrainingOrder | Mapping[str, Any], ...] = ()
    demand_events: tuple[ForceDemandEvent | Mapping[str, Any], ...] = ()
    policy_changes: tuple[ManpowerPolicyChange | Mapping[str, Any], ...] = ()
    initial_stockpile: tuple[tuple[str, float], ...] = ()
    tracked_equipment_ids: tuple[str, ...] = ()
    replacements_first: bool = True

    def __post_init__(self):
        ids=tuple(str(x) for x in self.tracked_equipment_ids)
        if len(ids)!=len(set(ids)):
            raise RollingCapitalError("tracked_equipment_ids must be unique")
        for k,v in self.initial_stockpile:
            if float(v)<0:
                raise RollingCapitalError(f"negative force initial stockpile for {k!r}")

    def engine(self) -> ContinuousForceLedger:
        return ContinuousForceLedger.from_compact(self.compact)

    def initial_continuation(self, start_date: str | date) -> ForceLedgerContinuation:
        return self.engine().initialize(
            baseline=self.baseline, start_date=start_date, training_orders=self.training_orders,
            initial_stockpile=dict(self.initial_stockpile), replacements_first=self.replacements_first,
        )

    def advance_rows(self, continuation: ForceLedgerContinuation | Mapping[str, Any], rows: Sequence[Mapping[str, Any]], end_date: str | date) -> ForceLedgerContinuation:
        flows=equipment_flows_from_macro_history(
            rows, equipment_ids=self.tracked_equipment_ids or None, source="macro-v0.5-resumable-daily-history"
        )
        return self.engine().advance(
            continuation, baseline=self.baseline, end_date=end_date, equipment_flows=flows,
            demand_events=self.demand_events, policy_changes=self.policy_changes,
        )

    def materialize_result(self, continuation: ForceLedgerContinuation | Mapping[str, Any]) -> Mapping[str, Any]:
        return self.engine().result(continuation, baseline=self.baseline).to_dict()

    def context_payload(self) -> Mapping[str, Any]:
        baseline=self.baseline.to_dict() if hasattr(self.baseline,"to_dict") else asdict(self.baseline)
        baseline=dict(baseline); baseline.pop("fingerprint",None)
        def norm_order(x):
            o=x if isinstance(x,TrainingOrder) else TrainingOrder.from_mapping(x)
            return asdict(o)
        def norm_demand(x):
            d=x if isinstance(x,ForceDemandEvent) else ForceDemandEvent.from_mapping(x)
            return asdict(d)
        def norm_policy(x):
            q=x if isinstance(x,ManpowerPolicyChange) else ManpowerPolicyChange(**x)
            return asdict(q)
        return {
            "baseline": baseline,
            "training_orders": [norm_order(x) for x in self.training_orders],
            "demand_events": [norm_demand(x) for x in self.demand_events],
            "policy_changes": [norm_policy(x) for x in self.policy_changes],
            "initial_stockpile": dict(self.initial_stockpile),
            "tracked_equipment_ids": list(self.tracked_equipment_ids),
            "replacements_first": self.replacements_first,
            "continuation_version": FORCE_LEDGER_CONTINUATION_VERSION,
        }


@dataclass(frozen=True, slots=True)
class ProductionAllocationChoice:
    allocation_id: str
    allocations: tuple[tuple[str, int], ...]
    capacity_mode: str = "fixed"

    def __post_init__(self):
        if not isinstance(self.allocation_id, str) or not self.allocation_id.strip():
            raise RollingCapitalError("allocation_id must be nonblank")
        if self.capacity_mode not in {"fixed", "proportional"}:
            raise RollingCapitalError("capacity_mode must be 'fixed' or 'proportional'")
        seen: set[str] = set()
        positive = 0
        for cid, factories in self.allocations:
            cid = str(cid)
            if not cid or cid in seen:
                raise RollingCapitalError("allocation entries require unique nonblank component IDs")
            seen.add(cid)
            if isinstance(factories, bool) or not isinstance(factories, int) or factories < 0:
                raise RollingCapitalError("allocation factory counts/weights must be nonnegative integers")
            positive += int(factories > 0)
        if self.capacity_mode == "proportional" and positive == 0:
            raise RollingCapitalError("proportional allocation requires at least one positive weight")

    @property
    def allocation_map(self) -> dict[str, int]:
        """Legacy/fixed allocation mapping.

        In ``proportional`` mode the integers are weights, not factory counts;
        callers that need actual factory counts must use the rolling engine's
        capacity-aware resolver.
        """
        return {str(k): int(v) for k, v in self.allocations}


@dataclass(frozen=True, slots=True)
class RollingCapitalAction:
    action_id: str
    building_id: str
    state_id: int
    allocation_id: str
    infrastructure_level: int

    def __post_init__(self):
        if self.building_id not in {"industrial_complex", "arms_factory", "dockyard"}:
            raise RollingCapitalError(f"unsupported rolling construction building {self.building_id!r}")
        if isinstance(self.state_id, bool) or not isinstance(self.state_id, int) or self.state_id <= 0:
            raise RollingCapitalError("rolling construction state_id must be positive integer")
        if not isinstance(self.allocation_id, str) or not self.allocation_id:
            raise RollingCapitalError("rolling action allocation_id must be nonblank")
        if isinstance(self.infrastructure_level, bool) or not isinstance(self.infrastructure_level, int) or not 0 <= self.infrastructure_level <= 5:
            raise RollingCapitalError("rolling action infrastructure level must be 0..5")


@dataclass(frozen=True, slots=True)
class RollingCapitalPolicy:
    policy_id: str
    start_date: str
    end_date: str
    max_completed_buildings: int
    candidate_state_ids: tuple[int, ...]
    building_ids: tuple[str, ...]
    allocation_choices: tuple[ProductionAllocationChoice, ...]
    initial_allocation_id: str
    reallocation_depths: tuple[int, ...] = ()
    chunk_days: int = 31
    max_nodes: int = 10_000

    def __post_init__(self):
        if not isinstance(self.policy_id, str) or not self.policy_id.strip():
            raise RollingCapitalError("policy_id must be nonblank")
        start, end = parse_date(self.start_date), parse_date(self.end_date)
        if end < start:
            raise RollingCapitalError("rolling capital end_date precedes start_date")
        if isinstance(self.max_completed_buildings, bool) or not isinstance(self.max_completed_buildings, int) or self.max_completed_buildings < 1:
            raise RollingCapitalError("max_completed_buildings must be positive integer")
        if not self.candidate_state_ids or len(set(self.candidate_state_ids)) != len(self.candidate_state_ids):
            raise RollingCapitalError("candidate_state_ids must be unique and nonempty")
        if not self.building_ids or len(set(self.building_ids)) != len(self.building_ids):
            raise RollingCapitalError("building_ids must be unique and nonempty")
        bad = sorted(set(self.building_ids) - {"industrial_complex", "arms_factory", "dockyard"})
        if bad:
            raise RollingCapitalError(f"unsupported rolling building IDs: {bad}")
        if not self.allocation_choices or len({x.allocation_id for x in self.allocation_choices}) != len(self.allocation_choices):
            raise RollingCapitalError("allocation choices must be unique and nonempty")
        if self.initial_allocation_id not in {x.allocation_id for x in self.allocation_choices}:
            raise RollingCapitalError("initial_allocation_id is not declared")
        if any((isinstance(x, bool) or not isinstance(x, int) or x < 0 or x >= self.max_completed_buildings) for x in self.reallocation_depths):
            raise RollingCapitalError("reallocation depths must fall within the rolling depth")
        if self.chunk_days < 1 or self.chunk_days > 366:
            raise RollingCapitalError("chunk_days must be 1..366")
        if self.max_nodes < 1:
            raise RollingCapitalError("max_nodes must be positive")


@dataclass(frozen=True, slots=True)
class RollingCapitalNode:
    node_id: str
    depth: int
    decision_date: str
    allocation_id: str
    sites: tuple[Mapping[str, Any], ...]
    continuation_state: Mapping[str, Any] | None = None
    actions: tuple[RollingCapitalAction, ...] = ()
    completion_dates: tuple[str, ...] = ()
    production_history: tuple[Mapping[str, Any], ...] = ()
    force_continuation: Mapping[str, Any] | None = None
    resource_shortage_unit_days: float = 0.0
    trade_civ_days: float = 0.0
    production_history_fingerprint: str = ""
    national_state_fingerprint: str = ""
    site_state_tokens: tuple[tuple[int, str], ...] = field(default=(), repr=False, compare=False)
    equivalent_path_count: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id, "depth": self.depth, "decision_date": self.decision_date,
            "allocation_id": self.allocation_id, "sites": [deepcopy(dict(x)) for x in self.sites],
            "continuation_state": None if self.continuation_state is None else deepcopy(dict(self.continuation_state)),
            "actions": [asdict(x) for x in self.actions], "completion_dates": list(self.completion_dates),
            "production_history": [deepcopy(dict(x)) for x in self.production_history],
            "force_continuation": None if self.force_continuation is None else deepcopy(dict(self.force_continuation)),
            "resource_shortage_unit_days": self.resource_shortage_unit_days, "trade_civ_days": self.trade_civ_days,
            "production_history_fingerprint": self.production_history_fingerprint,
            "national_state_fingerprint": self.national_state_fingerprint,
            "site_state_tokens": [[int(k), str(v)] for k, v in self.site_state_tokens],
            "equivalent_path_count": self.equivalent_path_count,
        }

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "RollingCapitalNode":
        if not isinstance(raw, Mapping):
            raise RollingCapitalError("rolling capital node payload must be a mapping")
        actions=tuple(RollingCapitalAction(**dict(x)) for x in (raw.get("actions", ()) or ()))
        tokens=tuple((int(x[0]), str(x[1])) for x in (raw.get("site_state_tokens", ()) or ()))
        return cls(
            node_id=str(raw["node_id"]), depth=int(raw["depth"]), decision_date=str(raw["decision_date"]),
            allocation_id=str(raw["allocation_id"]), sites=tuple(deepcopy(dict(x)) for x in raw.get("sites", ()) or ()),
            continuation_state=None if raw.get("continuation_state") is None else deepcopy(dict(raw["continuation_state"])),
            actions=actions, completion_dates=tuple(str(x) for x in raw.get("completion_dates", ()) or ()),
            production_history=tuple(deepcopy(dict(x)) for x in raw.get("production_history", ()) or ()),
            force_continuation=None if raw.get("force_continuation") is None else deepcopy(dict(raw["force_continuation"])),
            resource_shortage_unit_days=float(raw.get("resource_shortage_unit_days", 0.0) or 0.0),
            trade_civ_days=float(raw.get("trade_civ_days", 0.0) or 0.0),
            production_history_fingerprint=str(raw.get("production_history_fingerprint", "") or ""),
            national_state_fingerprint=str(raw.get("national_state_fingerprint", "") or ""),
            site_state_tokens=tokens, equivalent_path_count=int(raw.get("equivalent_path_count", 1) or 1),
        )

    @property
    def site_map(self) -> dict[int, dict[str, Any]]:
        # Public compatibility view. Internal search code treats site mappings as
        # immutable and uses canonical tokens so it does not deep-copy every site
        # merely to inspect one action.
        return {int(x["state_id"]): deepcopy(dict(x)) for x in self.sites}


@dataclass(frozen=True, slots=True)
class RollingCapitalDepthAudit:
    depth: int
    parents: int
    generated_actions: int
    completed_children: int
    horizon_blocked: int
    unique_children: int = 0
    merged_equivalent_children: int = 0
    represented_paths: int = 0
    represented_children: int = 0
    national_completion_simulations: int = 0
    national_completion_reuses: int = 0
    site_state_candidates: int = 0
    site_state_materializations: int = 0
    streaming_site_merges: int = 0


@dataclass(frozen=True, slots=True)
class RollingCapitalFrontierShard:
    shard_id: str
    nodes: tuple[RollingCapitalNode, ...]
    national_state_groups: int
    parent_count: int
    represented_paths: int

    def to_dict(self, *, include_nodes: bool = False) -> dict[str, Any]:
        out={
            "shard_id": self.shard_id, "national_state_groups": self.national_state_groups,
            "parent_count": self.parent_count, "represented_paths": self.represented_paths,
        }
        if include_nodes:
            out["nodes"]=[x.to_dict() for x in self.nodes]
        return out


@dataclass(frozen=True, slots=True)
class RollingCapitalShardMergeAudit:
    shard_count: int
    input_nodes: int
    unique_nodes: int
    cross_shard_merges: int
    represented_paths_before: int
    represented_paths_after: int
    exact_signature_merge: bool = True


@dataclass(frozen=True, slots=True)
class RollingCapitalFrontierExpansionResult:
    frontier_nodes: tuple[RollingCapitalNode, ...]
    horizon_terminal_nodes: tuple[RollingCapitalNode, ...]
    depth_audit: RollingCapitalDepthAudit
    signatures_computed: int
    national_completion_simulations: int
    national_completion_reuses: int
    site_state_candidates: int
    site_state_materializations: int
    streaming_site_merges: int


@dataclass(frozen=True, slots=True)
class RollingCapitalCacheAudit:
    signature_version: str
    signature_status: str
    signatures_computed: int
    equivalent_children_merged: int
    evaluated_completed_children: int
    represented_completed_children: int
    unique_completed_children: int
    represented_terminal_paths: int
    force_chronology_in_signature: bool
    resumable_force_continuation_in_signature: bool
    production_history_digest_in_signature: bool
    completed_construction_metadata_normalized: bool
    production_line_cumulative_produced_normalized: bool
    national_completion_edge_memoization: bool = False
    national_completion_simulations: int = 0
    national_completion_reuses: int = 0
    canonical_site_state_tokens: bool = False
    streaming_site_state_deduplication: bool = False
    site_state_candidates: int = 0
    site_state_materializations: int = 0
    streaming_site_merges: int = 0
    shared_structural_cache: bool = False
    structural_legality_cache_hits: int = 0
    structural_legality_cache_misses: int = 0
    structural_transition_cache_hits: int = 0
    structural_transition_cache_misses: int = 0


@dataclass(frozen=True, slots=True)
class RollingCapitalSearchResult:
    status: str
    version: str
    policy_id: str
    terminal_rows: tuple[Mapping[str, Any], ...]
    pareto_frontier: tuple[Mapping[str, Any], ...]
    depth_audit: tuple[RollingCapitalDepthAudit, ...]
    completeness: str
    cache_audit: RollingCapitalCacheAudit | None = None
    frontier_nodes: tuple[RollingCapitalNode, ...] = field(default=(), repr=False, compare=False)
    boundary: str = ROLLING_CAPITAL_BOUNDARY

    def to_dict(self) -> dict[str, Any]:
        out = {
            "status": self.status,
            "version": self.version,
            "policy_id": self.policy_id,
            "terminal_rows": [deepcopy(dict(x)) for x in self.terminal_rows],
            "pareto_frontier": [deepcopy(dict(x)) for x in self.pareto_frontier],
            "depth_audit": [asdict(x) for x in self.depth_audit],
            "completeness": self.completeness,
            "cache_audit": None if self.cache_audit is None else asdict(self.cache_audit),
            "boundary": self.boundary,
        }
        out["fingerprint"] = "rollingcapital-" + sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out



def _history_seed() -> str:
    return sha256(b"rolling-capital-history-v1").hexdigest()


def extend_production_history_fingerprint(previous: str, rows: Sequence[Mapping[str, Any]]) -> str:
    """Extend a chronology digest one daily production row at a time.

    Row-wise chaining makes the digest invariant to Macro chunk boundaries while
    preserving exact dated equipment-flow chronology. This is retained as a legacy
    fallback for callers that do not supply the v0.37 resumable Force Ledger.
    """
    digest = previous or _history_seed()
    for raw in rows:
        row = {"date": str(raw["date"]), "production": deepcopy(dict(raw.get("production", {}) or {}))}
        digest = sha256((digest + "|" + canonical_json(row)).encode()).hexdigest()
    return digest


def production_history_fingerprint(rows: Sequence[Mapping[str, Any]]) -> str:
    return extend_production_history_fingerprint(_history_seed(), rows)


def normalize_macro_continuation_for_future(continuation: Mapping[str, Any] | None) -> Mapping[str, Any] | None:
    """Canonicalize only state that can affect future Macro arithmetic.

    Completed construction-order bookkeeping is intentionally removed because
    Macro never consults it again once ``construction_remaining`` is zero.
    Production-line cumulative ``produced`` is also audit-only: future output
    depends on the line's identity, factory count, efficiency and modifiers,
    while already-produced equipment is represented by ``stockpiles`` and, when enabled,
    the resumable Force Ledger continuation.

    Any unknown top-level continuation fields are preserved fail-safe so a later
    Shared/Macro version cannot silently introduce a future-relevant field that
    this signature drops.
    """
    if continuation is None:
        return None
    raw = deepcopy(dict(continuation))
    remain = {str(k): int(v) for k, v in dict(raw.get("construction_remaining", {}) or {}).items()}
    progress = dict(raw.get("construction_progress", {}) or {})
    orders = dict(raw.get("construction_orders", {}) or {})
    active_ids = sorted(k for k, v in remain.items() if int(v) > 0)
    active_construction = {
        oid: {
            "remaining": remain[oid],
            "progress": float(progress.get(oid, 0.0) or 0.0),
            "order": deepcopy(dict(orders.get(oid, {}) or {})),
        }
        for oid in active_ids
    }
    lines = {}
    for line_id, line_raw in sorted(dict(raw.get("production_lines", {}) or {}).items()):
        line = deepcopy(dict(line_raw))
        line.pop("produced", None)
        lines[str(line_id)] = line
    known = {
        "as_of_date", "civ", "mil", "dockyards", "stockpiles", "fuel",
        "construction_progress", "construction_remaining", "construction_orders", "production_lines",
    }
    extra = {str(k): deepcopy(v) for k, v in raw.items() if k not in known}
    return {
        "as_of_date": raw.get("as_of_date"),
        "civ": int(raw.get("civ", 0) or 0),
        "mil": int(raw.get("mil", 0) or 0),
        "dockyards": int(raw.get("dockyards", 0) or 0),
        "stockpiles": {str(k): float(v) for k, v in sorted(dict(raw.get("stockpiles", {}) or {}).items())},
        "fuel": float(raw.get("fuel", 0.0) or 0.0),
        "active_construction": active_construction,
        "production_lines": lines,
        "opaque_extra": extra,
    }


def normalize_force_continuation_for_future(continuation: Mapping[str, Any] | ForceLedgerContinuation | None) -> Mapping[str, Any] | None:
    if continuation is None:
        return None
    state = continuation if isinstance(continuation, ForceLedgerContinuation) else ForceLedgerContinuation.from_mapping(continuation)
    if state.continuation_status != FORCE_LEDGER_CONTINUATION_STATUS:
        raise RollingCapitalError(f"unexpected force continuation status {state.continuation_status!r}")
    return state.future_state_dict()


def rolling_capital_national_state_fingerprint(node: RollingCapitalNode) -> str:
    """Fingerprint the expensive national continuation once, excluding site placement.

    This is an internal performance boundary only. Exact future-state equivalence still
    combines this national fingerprint with the complete per-state site vector and the
    immutable search-context fingerprint.
    """
    if node.national_state_fingerprint:
        return str(node.national_state_fingerprint)
    force_state = normalize_force_continuation_for_future(node.force_continuation)
    history_fp = None if force_state is not None else (node.production_history_fingerprint or production_history_fingerprint(node.production_history))
    payload = {
        "depth": int(node.depth),
        "decision_date": str(node.decision_date),
        "allocation_id": str(node.allocation_id),
        "macro": normalize_macro_continuation_for_future(node.continuation_state),
        "force": force_state,
        "production_history_fingerprint": history_fp,
        "resource_shortage_unit_days": float(node.resource_shortage_unit_days),
        "trade_civ_days": float(node.trade_civ_days),
    }
    return "capitalnational-" + sha256(canonical_json(payload).encode()).hexdigest()[:24]


def canonical_site_state_token(site: Mapping[str, Any]) -> str:
    """Lossless canonical token for one source-backed rolling construction site.

    The complete site mapping is retained in the token rather than a hand-picked
    subset.  That keeps exact equivalence fail-safe if a later action generator
    begins consulting an already-present site field.  Only the site changed by an
    action needs to be re-canonicalized.
    """
    if "state_id" not in site:
        raise RollingCapitalError("rolling site is missing state_id")
    return canonical_json(deepcopy(dict(site)))


def rolling_capital_site_state_tokens(
    sites: Sequence[Mapping[str, Any]],
) -> tuple[tuple[int, str], ...]:
    rows=[]
    seen=set()
    for raw in sites:
        sid=int(raw["state_id"])
        if sid in seen:
            raise RollingCapitalError(f"duplicate rolling site state_id {sid}")
        seen.add(sid)
        rows.append((sid, canonical_site_state_token(raw)))
    return tuple(sorted(rows))


def _node_site_state_tokens(node: RollingCapitalNode) -> tuple[tuple[int, str], ...]:
    if node.site_state_tokens:
        return tuple(node.site_state_tokens)
    return rolling_capital_site_state_tokens(node.sites)


@dataclass(slots=True)
class RollingCapitalStructuralCache:
    """Exact reusable cache for country-independent rolling site structure.

    The cache key is the lossless canonical site token, so it is safe to reuse
    across different research, law, focus, Macro, or Force continuations. Only
    legality and the deterministic one-building site mutation are cached here;
    national completion dates/arithmetic remain separately keyed by the exact
    national state and are never shared merely because two policies use the
    same sites.
    """

    _legal_buildings: dict[tuple[str, tuple[str, ...]], tuple[str, ...]] = field(default_factory=dict, repr=False)
    _site_transitions: dict[tuple[str, str], tuple[Mapping[str, Any], str]] = field(default_factory=dict, repr=False)
    legality_hits: int = 0
    legality_misses: int = 0
    transition_hits: int = 0
    transition_misses: int = 0

    def snapshot(self) -> tuple[int, int, int, int]:
        return (self.legality_hits, self.legality_misses, self.transition_hits, self.transition_misses)

    def legal_buildings(self, site: Mapping[str, Any], site_token: str, building_ids: Sequence[str]) -> tuple[str, ...]:
        key=(str(site_token), tuple(str(x) for x in building_ids))
        cached=self._legal_buildings.get(key)
        if cached is not None:
            self.legality_hits += 1
            return cached
        self.legality_misses += 1
        out=tuple(str(bid) for bid in building_ids if _site_is_legal(site, str(bid)))
        self._legal_buildings[key]=out
        return out

    def transition(self, site: Mapping[str, Any], site_token: str, building_id: str) -> tuple[Mapping[str, Any], str]:
        key=(str(site_token), str(building_id))
        cached=self._site_transitions.get(key)
        if cached is not None:
            self.transition_hits += 1
            return cached
        self.transition_misses += 1
        changed=apply_completed_building(site, str(building_id))
        token=canonical_site_state_token(changed)
        out=(changed, token)
        self._site_transitions[key]=out
        return out


def _site_transition(
    node: RollingCapitalNode, action: RollingCapitalAction, *, structural_cache: RollingCapitalStructuralCache | None = None,
) -> tuple[tuple[Mapping[str, Any], ...], tuple[tuple[int, str], ...]]:
    """Apply one site mutation while structurally sharing every untouched site.

    This is the v0.39 site-state boundary.  Parent site mappings are never mutated;
    exactly one target mapping is copied and changed.  The canonical token vector is
    updated at the same index, so future-state lookup does not serialize all sites.
    """
    new_sites=[]
    found=False
    new_token=None
    for raw in node.sites:
        sid=int(raw["state_id"])
        if sid == action.state_id:
            parent_token=dict(_node_site_state_tokens(node))[sid]
            if structural_cache is None:
                changed=apply_completed_building(raw, action.building_id)
                new_token=canonical_site_state_token(changed)
            else:
                changed,new_token=structural_cache.transition(raw,parent_token,action.building_id)
            new_sites.append(changed)
            found=True
        else:
            new_sites.append(raw)
    if not found or new_token is None:
        raise RollingCapitalError(f"rolling node is missing target state {action.state_id}")
    token_map=dict(_node_site_state_tokens(node))
    token_map[action.state_id]=new_token
    return tuple(sorted(new_sites, key=lambda x:int(x["state_id"]))), tuple(sorted(token_map.items()))


def _action_history_rank(actions: Sequence[RollingCapitalAction]) -> tuple[tuple[Any, ...], ...]:
    # Deliberately matches the search traversal order.  Sorting parents by this
    # rank means the first history seen for an exact streamed state is already
    # the deterministic representative; duplicate histories never need to
    # materialize a replacement child merely for audit ordering.
    return tuple(
        (str(a.building_id), int(a.infrastructure_level), str(a.allocation_id), int(a.state_id), str(a.action_id))
        for a in actions
    )


def rolling_capital_future_state_signature(
    node: RollingCapitalNode, *, context_fingerprint: str = ""
) -> str:
    """Exact future-equivalence signature used by v0.37 dynamic programming.

    When a resumable Force Ledger continuation is attached, that compact exact
    state replaces the v0.36 dated-production-history digest.  Legacy callers
    without a force continuation retain the conservative digest fallback.
    """
    payload = {
        "signature_version": FUTURE_STATE_SIGNATURE_VERSION,
        "context_fingerprint": str(context_fingerprint or ""),
        "national_state_fingerprint": rolling_capital_national_state_fingerprint(node),
        "site_state_tokens": list(_node_site_state_tokens(node)),
    }
    return "capitalfuture-" + sha256(canonical_json(payload).encode()).hexdigest()[:24]


def deduplicate_future_equivalent_nodes(
    nodes: Sequence[RollingCapitalNode], *, context_fingerprint: str = ""
) -> tuple[tuple[RollingCapitalNode, ...], int]:
    """Merge only nodes with identical exact future-state signatures.

    Audit/action history is not a future variable.  A deterministic
    representative is retained and ``equivalent_path_count`` records how many
    raw paths the state represents.
    """
    groups: dict[str, list[RollingCapitalNode]] = {}
    for node in nodes:
        groups.setdefault(rolling_capital_future_state_signature(node, context_fingerprint=context_fingerprint), []).append(node)
    kept: list[RollingCapitalNode] = []
    merged = 0
    for sig in sorted(groups):
        group = groups[sig]
        group.sort(key=lambda n: (canonical_json([asdict(x) for x in n.actions]), n.node_id))
        rep = group[0]
        count = sum(max(1, int(x.equivalent_path_count)) for x in group)
        merged += max(0, len(group) - 1)
        if count != rep.equivalent_path_count:
            rep = replace(rep, equivalent_path_count=count)
        kept.append(rep)
    kept.sort(key=lambda n: n.node_id)
    return tuple(kept), merged

def factor_frontier_by_national_state(
    nodes: Sequence[RollingCapitalNode], shard_count: int
) -> tuple[RollingCapitalFrontierShard, ...]:
    """Deterministically shard a frontier without splitting national-state reuse groups.

    Parents sharing the same exact national-state fingerprint remain in one shard,
    preserving v0.38+ national-completion memoization. Groups are greedily balanced
    by parent count. This changes execution placement only; it performs no pruning.
    """
    if isinstance(shard_count, bool) or not isinstance(shard_count, int) or shard_count < 1:
        raise RollingCapitalError("shard_count must be a positive integer")
    nodes=tuple(nodes)
    if not nodes:
        return ()
    groups: dict[str, list[RollingCapitalNode]] = {}
    for node in nodes:
        fp=rolling_capital_national_state_fingerprint(node)
        groups.setdefault(fp, []).append(node)
    count=min(shard_count, len(groups))
    bins=[[] for _ in range(count)]
    loads=[0 for _ in range(count)]
    group_counts=[0 for _ in range(count)]
    ordered=sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    for fp, group in ordered:
        idx=min(range(count), key=lambda i: (loads[i], i))
        group=sorted(group, key=lambda n: (_action_history_rank(n.actions), n.node_id))
        bins[idx].extend(group); loads[idx]+=len(group); group_counts[idx]+=1
    out=[]
    for i, raw in enumerate(bins):
        ordered_nodes=tuple(sorted(raw, key=lambda n: (_action_history_rank(n.actions), n.node_id)))
        out.append(RollingCapitalFrontierShard(
            shard_id=f"shard-{i:03d}", nodes=ordered_nodes, national_state_groups=group_counts[i],
            parent_count=len(ordered_nodes),
            represented_paths=sum(max(1,int(x.equivalent_path_count)) for x in ordered_nodes),
        ))
    return tuple(out)


def merge_exact_frontier_shards(
    shards: Sequence[Sequence[RollingCapitalNode] | RollingCapitalFrontierShard], *, context_fingerprint: str = ""
) -> tuple[tuple[RollingCapitalNode, ...], RollingCapitalShardMergeAudit]:
    """Compose independently expanded shards by exact future-state equivalence only."""
    flat=[]
    shard_count=0
    for shard in shards:
        shard_count += 1
        rows=shard.nodes if isinstance(shard, RollingCapitalFrontierShard) else tuple(shard)
        flat.extend(rows)
    before=sum(max(1,int(x.equivalent_path_count)) for x in flat)
    unique, merged=deduplicate_future_equivalent_nodes(tuple(flat), context_fingerprint=context_fingerprint) if flat else ((),0)
    after=sum(max(1,int(x.equivalent_path_count)) for x in unique)
    if before != after:
        raise RollingCapitalError("exact shard merge changed represented-path multiplicity")
    return unique, RollingCapitalShardMergeAudit(
        shard_count=shard_count, input_nodes=len(flat), unique_nodes=len(unique), cross_shard_merges=merged,
        represented_paths_before=before, represented_paths_after=after,
    )


def _site_is_legal(site: Mapping[str, Any], building_id: str) -> bool:
    caps = dict(site.get("building_caps", {}) or {}).get(building_id)
    if not isinstance(caps, Mapping):
        return False
    if bool(caps.get("shares_slots", False)) and int(site.get("free_shared_slots", 0) or 0) <= 0:
        return False
    if bool(caps.get("only_coastal", False)) and not bool(site.get("coastal", False)):
        return False
    current = int(dict(site.get("building_levels", {}) or {}).get(building_id, 0) or 0)
    state_max = caps.get("state_max")
    if state_max is not None and current >= int(state_max):
        return False
    return True


def apply_completed_building(site: Mapping[str, Any], building_id: str) -> dict[str, Any]:
    if not _site_is_legal(site, building_id):
        raise RollingCapitalError(f"building {building_id!r} is not legal in state {site.get('state_id')!r}")
    out = deepcopy(dict(site))
    levels = dict(out.get("building_levels", {}) or {})
    levels[building_id] = int(levels.get(building_id, 0) or 0) + 1
    out["building_levels"] = levels
    caps_all = deepcopy(dict(out.get("building_caps", {}) or {}))
    caps = deepcopy(dict(caps_all.get(building_id, {}) or {}))
    caps["current_level"] = levels[building_id]
    caps_all[building_id] = caps
    out["building_caps"] = caps_all
    if bool(caps.get("shares_slots", False)):
        out["shared_slots_used"] = int(out.get("shared_slots_used", 0) or 0) + 1
        out["free_shared_slots"] = max(0, int(out.get("free_shared_slots", 0) or 0) - 1)
    return out


class RollingCapitalActionGenerator:
    def __init__(self, policy: RollingCapitalPolicy, structural_cache: RollingCapitalStructuralCache | None = None):
        self.policy = policy
        self.structural_cache = structural_cache
        self._alloc = {x.allocation_id: x for x in policy.allocation_choices}

    def generate(self, node: RollingCapitalNode) -> tuple[RollingCapitalAction, ...]:
        if node.depth >= self.policy.max_completed_buildings:
            return ()
        sites = {int(x["state_id"]): x for x in node.sites}
        missing = sorted(set(self.policy.candidate_state_ids) - set(sites))
        if missing:
            raise RollingCapitalError(f"node is missing candidate state(s): {missing}")
        alloc_ids = tuple(self._alloc) if node.depth in set(self.policy.reallocation_depths) else (node.allocation_id,)
        actions: list[RollingCapitalAction] = []
        token_map=dict(_node_site_state_tokens(node))
        for sid in self.policy.candidate_state_ids:
            site = sites[sid]
            if self.structural_cache is None:
                legal_buildings=tuple(bid for bid in self.policy.building_ids if _site_is_legal(site,bid))
            else:
                legal_buildings=self.structural_cache.legal_buildings(site,token_map[sid],self.policy.building_ids)
            for bid in legal_buildings:
                for aid in alloc_ids:
                    actions.append(RollingCapitalAction(
                        action_id=f"d{node.depth+1}-{bid}-s{sid}-{aid}",
                        building_id=bid,
                        state_id=sid,
                        allocation_id=aid,
                        infrastructure_level=int(site.get("infrastructure_level", 0) or 0),
                    ))
        return tuple(actions)


class MacroRollingCapitalSearchEngine:
    """Rolling construction + production reallocation over Macro v0.5.

    Exactly one construction order is active per search edge.  Macro is advanced
    in bounded chunks until that order completes; the final chunk is replayed
    only to the exact completion date so its continuation state is an exact
    decision boundary.  The next legal construction menu is then regenerated
    from the updated site state.  No construction-speed equation is reproduced
    in the Orchestrator.
    """

    def __init__(self, metrics: Sequence[RobustMetric]):
        self.metrics = tuple(metrics)
        if not self.metrics:
            raise RollingCapitalError("at least one terminal Pareto metric is required")

    @staticmethod
    def _slice_state_schedule(state_schedule: Sequence[tuple[date, Mapping[str, Any]]], start: date, end: date):
        rows = sorted((parse_date(d), deepcopy(dict(s))) for d, s in state_schedule)
        prior = [x for x in rows if x[0] <= start]
        if not prior:
            raise RollingCapitalError(f"state schedule has no state on/before {start}")
        out = [(start, deepcopy(prior[-1][1]))]
        out.extend((d, deepcopy(s)) for d, s in rows if start < d <= end)
        return tuple(out)

    @staticmethod
    def _slice_events(events: Sequence[Mapping[str, Any]], start: date, end: date):
        return tuple(deepcopy(dict(x)) for x in events if start <= parse_date(x["date"]) <= end)

    @staticmethod
    def _resource_delta(macro: Mapping[str, Any]) -> tuple[float, float]:
        shortage = trade = 0.0
        for row in macro.get("history", ()) or ():
            shortage += sum(max(0.0, float(v)) for v in dict(row.get("resource_shortage", {}) or {}).values())
            trade += float(row.get("trade_factory_cost", 0.0) or 0.0)
        return shortage, trade

    @staticmethod
    def _minimal_production_history(macro: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
        return tuple({"date": str(x["date"]), "production": deepcopy(dict(x.get("production", {}) or {}))} for x in (macro.get("history", ()) or ()))

    @staticmethod
    def _completion_date(history: Sequence[Mapping[str, Any]], order_id: str, *, seen_before: bool = False) -> date | None:
        seen = bool(seen_before)
        for row in history:
            active = set(dict(row.get("construction_progress", {}) or {}).keys())
            if order_id in active:
                seen = True
            elif seen:
                return parse_date(row["date"])
        return None

    @staticmethod
    def _largest_remainder(
        weights: Mapping[str, int], capacity: int, *, minimums: Mapping[str, int] | None = None
    ) -> dict[str, int]:
        """Convert nonnegative integer weights to exact whole-factory counts.

        Positive-weight components may declare minimum factory floors (for
        example a land component with three required equipment lines needs at
        least three MILs so each line can receive one factory). Floors are
        assigned first; the remaining capacity uses deterministic Hamilton /
        largest-remainder allocation. This is an Orchestrator policy operation,
        not a HOI4 arithmetic rule.
        """
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 0:
            raise RollingCapitalError("factory capacity must be a nonnegative integer")
        clean = {str(k): int(v) for k, v in weights.items() if int(v) > 0}
        mins = {str(k): max(0, int(v)) for k, v in dict(minimums or {}).items()}
        out = {str(k): 0 for k in weights}
        if capacity == 0:
            if any(mins.get(cid, 0) > 0 for cid in clean):
                raise RollingCapitalError("zero factory capacity cannot satisfy positive allocation minimums")
            return out
        total = sum(clean.values())
        if total <= 0:
            raise RollingCapitalError("positive factory capacity requires positive allocation weights")
        required = sum(mins.get(cid, 0) for cid in clean)
        if required > capacity:
            raise RollingCapitalError(
                f"factory capacity {capacity} cannot satisfy proportional allocation minimums {required}"
            )
        for cid in clean:
            out[cid] = mins.get(cid, 0)
        remaining = capacity - required
        fractions: list[tuple[int, str]] = []
        assigned = 0
        for cid in sorted(clean):
            numerator = remaining * clean[cid]
            q, r = divmod(numerator, total)
            out[cid] += q
            assigned += q
            fractions.append((r, cid))
        for _, cid in sorted(fractions, key=lambda x: (-x[0], x[1]))[: remaining - assigned]:
            out[cid] += 1
        return out

    @staticmethod
    def _component_min_factories(component: CrossDomainComponentSpec) -> int:
        profile = dict(component.profile)
        req = profile.get("equipment_requirements")
        if isinstance(req, Sequence) and not isinstance(req, (str, bytes)):
            positive = sum(1 for row in req if isinstance(row, Mapping) and float(row.get("quantity_per_division", row.get("quantity", 0.0)) or 0.0) > 0)
            return max(1, positive)
        return 1

    @classmethod
    def _resolve_allocation(
        cls, choice: ProductionAllocationChoice, *, component_catalog: Mapping[str, CrossDomainComponentSpec],
        continuation: Mapping[str, Any] | None,
    ) -> dict[str, int]:
        raw = choice.allocation_map
        unknown = sorted(set(raw) - set(component_catalog))
        if unknown:
            raise RollingCapitalError(f"allocation references unknown component(s): {unknown}")
        if choice.capacity_mode == "fixed":
            return raw
        if continuation is None:
            raise RollingCapitalError("proportional allocation requires an existing Macro continuation with factory capacities")
        mil_weights: dict[str, int] = {}
        dock_weights: dict[str, int] = {}
        for cid, weight in raw.items():
            domain = component_catalog[cid].domain
            if domain == "naval":
                dock_weights[cid] = int(weight)
            else:
                mil_weights[cid] = int(weight)
        out = {cid: 0 for cid in raw}
        mil_capacity = int(continuation.get("mil", 0) or 0)
        dock_capacity = int(continuation.get("dockyards", 0) or 0)
        if mil_weights:
            mil_mins = {cid: cls._component_min_factories(component_catalog[cid]) for cid, w in mil_weights.items() if w > 0}
            out.update(cls._largest_remainder(mil_weights, mil_capacity, minimums=mil_mins))
        elif mil_capacity and any(component_catalog[cid].domain != "naval" for cid in raw):
            raise RollingCapitalError("proportional allocation has MIL components but no positive MIL weights")
        if dock_weights:
            dock_mins = {cid: cls._component_min_factories(component_catalog[cid]) for cid, w in dock_weights.items() if w > 0}
            out.update(cls._largest_remainder(dock_weights, dock_capacity, minimums=dock_mins))
        elif dock_capacity and any(component_catalog[cid].domain == "naval" for cid in raw):
            raise RollingCapitalError("proportional allocation has naval components but no positive dockyard weights")
        return out

    @staticmethod
    def _active_components(
        *, component_catalog: Mapping[str, CrossDomainComponentSpec], allocation: Mapping[str, int],
        unlock_dates: Mapping[str, str], segment_start: date, segment_end: date,
    ) -> tuple[CrossDomainComponentSpec, ...]:
        unknown = sorted(set(allocation) - set(component_catalog))
        if unknown:
            raise RollingCapitalError(f"allocation references unknown component(s): {unknown}")
        active: list[CrossDomainComponentSpec] = []
        for cid, base in component_catalog.items():
            factories = int(allocation.get(cid, 0))
            if factories <= 0:
                continue
            explicit_start = base.start_date
            if base.unlock_equipment_id is not None:
                if base.unlock_equipment_id not in unlock_dates:
                    raise RollingCapitalError(f"missing unlock for {base.unlock_equipment_id!r}")
                unlock = parse_date(unlock_dates[base.unlock_equipment_id])
                if unlock > segment_end:
                    # Not yet producible in this chunk; preserve the line's future
                    # identity by simply not materializing it before its legal date.
                    continue
                explicit_start = max(segment_start, unlock).isoformat()
            elif explicit_start is not None:
                if parse_date(explicit_start) > segment_end:
                    continue
                explicit_start = max(segment_start, parse_date(explicit_start)).isoformat()
            active.append(CrossDomainComponentSpec(
                cid, base.domain, base.profile, factories,
                base.unlock_equipment_id, explicit_start,
            ))
        if not active:
            raise RollingCapitalError("allocation has no active production component in segment")
        return tuple(active)

    def _run_segment(
        self, *, shared, state_schedule, component_catalog, unlock_dates, macro_payload_base,
        economy_events, continuation, allocation, segment_start: date, segment_end: date,
        construction_order: Mapping[str, Any] | None, line_namespace: str,
    ) -> Mapping[str, Any]:
        active = self._active_components(
            component_catalog=component_catalog, allocation=allocation, unlock_dates=unlock_dates,
            segment_start=segment_start, segment_end=segment_end,
        )
        base = deepcopy(dict(macro_payload_base or {}))
        base["construction"] = [] if construction_order is None else [deepcopy(dict(construction_order))]
        build = build_cross_domain_program(
            program_id=f"{line_namespace}-{segment_start.isoformat()}-{segment_end.isoformat()}",
            line_namespace=line_namespace,
            start_date=segment_start.isoformat(), end_date=segment_end.isoformat(),
            components=active, unlock_dates=unlock_dates, training_orders=(),
            macro_payload_base=base, initial_stockpile={}, metadata={"rolling_capital": True},
        )
        return shared.macro_dynamic(
            self._slice_state_schedule(state_schedule, segment_start, segment_end),
            build.program.macro_payload,
            continuation,
            self._slice_events(economy_events, segment_start, segment_end),
        )

    def _advance_to_completion(
        self, *, shared, node: RollingCapitalNode, action: RollingCapitalAction, policy: RollingCapitalPolicy,
        state_schedule, component_catalog, unlock_dates, macro_payload_base, economy_events, allocation_choice,
        force_config: RollingForceLedgerConfig | None = None, structural_cache: RollingCapitalStructuralCache | None = None,
    ) -> RollingCapitalNode | None:
        start = parse_date(node.decision_date)
        horizon = parse_date(policy.end_date)
        if start > horizon:
            return None
        order_id = f"rolling-{node.node_id}-{action.action_id}"
        order = {
            "order_id": order_id,
            "building_id": action.building_id,
            "quantity": 1,
            "infrastructure_level": action.infrastructure_level,
            "start_date": start.isoformat(),
            "state_id": action.state_id,
            "placement_status": "SOURCE_BACKED_ROLLING_STATE_LEGALITY",
        }
        cursor = start
        continuation = deepcopy(node.continuation_state) if node.continuation_state is not None else None
        use_force = force_config is not None
        force_state = None
        if use_force:
            if node.force_continuation is None:
                raise RollingCapitalError("force-configured rolling node is missing force continuation")
            force_state = ForceLedgerContinuation.from_mapping(node.force_continuation)
            if parse_date(force_state.next_date) != cursor:
                raise RollingCapitalError("force continuation next_date does not match rolling decision_date")
        elif node.force_continuation is not None:
            raise RollingCapitalError("rolling node has force continuation but no force_config")
        produced = [] if use_force else list(node.production_history)
        history_fp = "" if use_force else (node.production_history_fingerprint or production_history_fingerprint(node.production_history))
        shortage = float(node.resource_shortage_unit_days)
        trade = float(node.trade_civ_days)
        line_namespace = f"{policy.policy_id}-production"
        resolved_allocation = self._resolve_allocation(
            allocation_choice, component_catalog=component_catalog, continuation=node.continuation_state
        )
        while cursor <= horizon:
            chunk_end = min(horizon, cursor + timedelta(days=policy.chunk_days - 1))
            before = deepcopy(continuation)
            before_force = force_state
            macro = self._run_segment(
                shared=shared, state_schedule=state_schedule, component_catalog=component_catalog,
                unlock_dates=unlock_dates, macro_payload_base=macro_payload_base, economy_events=economy_events,
                continuation=continuation, allocation=resolved_allocation,
                segment_start=cursor, segment_end=chunk_end, construction_order=order,
                line_namespace=line_namespace,
            )
            seen_before = bool(before and int(dict(before.get("construction_remaining", {}) or {}).get(order_id, 0) or 0) > 0)
            completion = self._completion_date(macro.get("history", ()) or (), order_id, seen_before=seen_before)
            if completion is not None:
                exact = self._run_segment(
                    shared=shared, state_schedule=state_schedule, component_catalog=component_catalog,
                    unlock_dates=unlock_dates, macro_payload_base=macro_payload_base, economy_events=economy_events,
                    continuation=before, allocation=resolved_allocation,
                    segment_start=cursor, segment_end=completion, construction_order=order,
                    line_namespace=line_namespace,
                )
                exact_rows = self._minimal_production_history(exact)
                if use_force:
                    assert force_config is not None and before_force is not None
                    force_state = force_config.advance_rows(before_force, exact_rows, completion)
                else:
                    produced.extend(exact_rows)
                    history_fp = extend_production_history_fingerprint(history_fp, exact_rows)
                ds, dt = self._resource_delta(exact)
                shortage += ds
                trade += dt
                continuation = deepcopy(dict(exact.get("continuation_state", {}) or {}))
                child_sites, child_site_tokens = _site_transition(node, action, structural_cache=structural_cache)
                next_date = completion + timedelta(days=1)
                child_id = "node-" + sha256((node.node_id + "|" + action.action_id + "|" + completion.isoformat()).encode()).hexdigest()[:16]
                child = RollingCapitalNode(
                    node_id=child_id, depth=node.depth + 1, decision_date=next_date.isoformat(),
                    allocation_id=action.allocation_id, sites=child_sites,
                    continuation_state=continuation, actions=node.actions + (action,),
                    completion_dates=node.completion_dates + (completion.isoformat(),),
                    production_history=tuple(produced),
                    force_continuation=None if force_state is None else force_state.to_dict(),
                    resource_shortage_unit_days=shortage, trade_civ_days=trade,
                    production_history_fingerprint=history_fp,
                    site_state_tokens=child_site_tokens,
                    equivalent_path_count=node.equivalent_path_count,
                )
                return replace(child, national_state_fingerprint=rolling_capital_national_state_fingerprint(child))
            chunk_rows = self._minimal_production_history(macro)
            if use_force:
                assert force_config is not None and force_state is not None
                force_state = force_config.advance_rows(force_state, chunk_rows, chunk_end)
            else:
                produced.extend(chunk_rows)
                history_fp = extend_production_history_fingerprint(history_fp, chunk_rows)
            ds, dt = self._resource_delta(macro)
            shortage += ds
            trade += dt
            continuation = deepcopy(dict(macro.get("continuation_state", {}) or {}))
            cursor = chunk_end + timedelta(days=1)
        return None

    @staticmethod
    def _national_completion_edge_signature(
        node: RollingCapitalNode, action: RollingCapitalAction, *, context_fingerprint: str, force_configured: bool
    ) -> str:
        """Signature for national completion arithmetic independent of placement state.

        This cache is stricter than site/action equivalence: the decision date, current
        allocation, normalized Macro continuation, exact resumable Force-Ledger state,
        building type, infrastructure and immutable search context must all agree.
        Cross-parent reuse is enabled only with a resumable Force Ledger so no legacy
        production-history append semantics need to be reconstructed.
        """
        payload = {
            "context_fingerprint": str(context_fingerprint),
            "national_state_fingerprint": rolling_capital_national_state_fingerprint(node),
            "allocation_id": str(action.allocation_id),
            "building_id": str(action.building_id),
            "infrastructure_level": int(action.infrastructure_level),
            "force_configured": bool(force_configured),
        }
        return "nationaledge-" + sha256(canonical_json(payload).encode()).hexdigest()[:24]

    @staticmethod
    def _clone_national_completion_for_site(
        *, parent: RollingCapitalNode, representative: RollingCapitalNode, action: RollingCapitalAction,
        representative_parent: RollingCapitalNode | None = None,
        sites_override: tuple[Mapping[str, Any], ...] | None = None,
        site_state_tokens_override: tuple[tuple[int, str], ...] | None = None,
    ) -> RollingCapitalNode:
        """Fan one exact national completion result out to another equivalent site placement.

        Macro v0.5 construction arithmetic in this orchestrator boundary consumes the
        building type and infrastructure level, not the state ID.  Site legality and
        slot/building mutation remain Orchestrator-owned.  Therefore actions from the
        same parent with identical building, infrastructure and allocation have the
        same national Macro/Force-Ledger chronology and differ only in site state/audit
        history.  Reusing the national result is exact within this declared boundary.
        """
        source_parent = representative_parent or parent
        if representative.depth != source_parent.depth + 1 or parent.depth != source_parent.depth:
            raise RollingCapitalError("representative completion depth does not match target/source parent depth")
        if representative.allocation_id != action.allocation_id:
            raise RollingCapitalError("representative allocation does not match cloned action")
        if not representative.completion_dates:
            raise RollingCapitalError("representative completion is missing completion date")
        if sites_override is None or site_state_tokens_override is None:
            child_sites, child_site_tokens = _site_transition(parent, action)
        else:
            child_sites = sites_override
            child_site_tokens = site_state_tokens_override
        completion = representative.completion_dates[-1]
        child_id = "node-" + sha256((parent.node_id + "|" + action.action_id + "|" + completion).encode()).hexdigest()[:16]
        if parent.force_continuation is None and source_parent.node_id != parent.node_id:
            raise RollingCapitalError("cross-parent national completion reuse requires resumable force state")
        shortage_delta = float(representative.resource_shortage_unit_days) - float(source_parent.resource_shortage_unit_days)
        trade_delta = float(representative.trade_civ_days) - float(source_parent.trade_civ_days)
        child = RollingCapitalNode(
            node_id=child_id, depth=parent.depth + 1, decision_date=representative.decision_date,
            allocation_id=action.allocation_id, sites=child_sites,
            # These national continuation objects are immutable snapshots inside
            # the rolling tree.  All mutation-capable consumers already copy or
            # parse them before advancing, so exact site placements can share one
            # national snapshot instead of deep-copying it thousands of times.
            continuation_state=representative.continuation_state,
            actions=parent.actions + (action,), completion_dates=parent.completion_dates + (completion,),
            production_history=representative.production_history,
            force_continuation=representative.force_continuation,
            resource_shortage_unit_days=float(parent.resource_shortage_unit_days) + shortage_delta,
            trade_civ_days=float(parent.trade_civ_days) + trade_delta,
            production_history_fingerprint=str(representative.production_history_fingerprint),
            national_state_fingerprint=str(representative.national_state_fingerprint),
            site_state_tokens=child_site_tokens,
            equivalent_path_count=parent.equivalent_path_count,
        )
        return child

    def _terminal_row(
        self, *, shared, node: RollingCapitalNode, policy: RollingCapitalPolicy, state_schedule,
        component_catalog, unlock_dates, macro_payload_base, economy_events, allocation_choices,
        force_config: RollingForceLedgerConfig | None = None,
    ) -> dict[str, Any]:
        start = parse_date(node.decision_date)
        end = parse_date(policy.end_date)
        continuation = deepcopy(node.continuation_state) if node.continuation_state is not None else None
        use_force = force_config is not None
        force_state = None
        if use_force:
            if node.force_continuation is None:
                raise RollingCapitalError("force-configured terminal node is missing force continuation")
            force_state = ForceLedgerContinuation.from_mapping(node.force_continuation)
            if parse_date(force_state.next_date) != start:
                raise RollingCapitalError("terminal force continuation next_date does not match rolling decision_date")
        produced = [] if use_force else list(node.production_history)
        shortage = float(node.resource_shortage_unit_days)
        trade = float(node.trade_civ_days)
        final_macro: Mapping[str, Any] | None = None
        if start <= end:
            resolved_allocation = self._resolve_allocation(
                allocation_choices[node.allocation_id], component_catalog=component_catalog, continuation=node.continuation_state
            )
            final_macro = self._run_segment(
                shared=shared, state_schedule=state_schedule, component_catalog=component_catalog,
                unlock_dates=unlock_dates, macro_payload_base=macro_payload_base, economy_events=economy_events,
                continuation=continuation, allocation=resolved_allocation,
                segment_start=start, segment_end=end, construction_order=None,
                line_namespace=f"{policy.policy_id}-production",
            )
            final_rows = self._minimal_production_history(final_macro)
            if use_force:
                assert force_config is not None and force_state is not None
                force_state = force_config.advance_rows(force_state, final_rows, end)
            else:
                produced.extend(final_rows)
            ds, dt = self._resource_delta(final_macro)
            shortage += ds
            trade += dt
            continuation = deepcopy(dict(final_macro.get("continuation_state", {}) or {}))
        if continuation is None:
            continuation = {}
        stock = dict((final_macro or {}).get("stockpiles", {}) or continuation.get("stockpiles", {}) or {})
        final_civ = int((final_macro or {}).get("final_civ", continuation.get("civ", 0)) or 0)
        final_mil = int((final_macro or {}).get("final_mil", continuation.get("mil", 0)) or 0)
        final_dock = int((final_macro or {}).get("final_dockyards", continuation.get("dockyards", 0)) or 0)
        actions = [asdict(x) for x in node.actions]
        row = {
            "node_id": node.node_id,
            "depth": node.depth,
            "allocation_id": node.allocation_id,
            "allocation_capacity_mode": allocation_choices[node.allocation_id].capacity_mode,
            "resolved_allocation": self._resolve_allocation(
                allocation_choices[node.allocation_id], component_catalog=component_catalog, continuation=node.continuation_state
            ),
            "equivalent_path_count": int(node.equivalent_path_count),
            "future_state_signature": rolling_capital_future_state_signature(node),
            "decision_date_after_last_completion": node.decision_date,
            "completion_dates": list(node.completion_dates),
            "queue_completion_day": (parse_date(node.completion_dates[-1]) - parse_date(policy.start_date)).days if node.completion_dates else 0,
            "actions": actions,
            "building_sequence": [x["building_id"] for x in actions],
            "state_sequence": [x["state_id"] for x in actions],
            "final_civ": final_civ,
            "final_mil": final_mil,
            "final_dockyards": final_dock,
            "stockpiles": stock,
            "resource_shortage_unit_days": shortage,
            "trade_civ_days": trade,
        }
        if use_force:
            assert force_config is not None and force_state is not None
            row["force_result"] = force_config.materialize_result(force_state)
            row["force_continuation_fingerprint"] = force_state.to_dict().get("fingerprint")
        else:
            row["production_history"] = produced
        row["row_fingerprint"] = "rollingrow-" + sha256(canonical_json({k:v for k,v in row.items() if k != "production_history"}).encode()).hexdigest()[:20]
        return row

    def terminalize_nodes(
        self, *, shared, nodes: Sequence[RollingCapitalNode], policy: RollingCapitalPolicy,
        state_schedule: Sequence[tuple[date, Mapping[str, Any]]], component_catalog: Mapping[str, CrossDomainComponentSpec],
        unlock_dates: Mapping[str, str], macro_payload_base: Mapping[str, Any] | None = None,
        economy_events: Sequence[Mapping[str, Any]] = (), force_config: RollingForceLedgerConfig | None = None,
    ) -> tuple[Mapping[str, Any], ...]:
        """Advance selected compressed frontier nodes to the policy horizon.

        This is the regression-friendly companion to ``run(..., evaluate_terminal_horizon=False)``:
        a large exact construction tree can first be compressed at completion boundaries,
        then only selected representatives need an expensive long-horizon continuation.
        The selected node itself is not mutated.
        """
        allocations = {x.allocation_id: x for x in policy.allocation_choices}
        out = []
        for node in nodes:
            if node.allocation_id not in allocations:
                raise RollingCapitalError(f"node allocation {node.allocation_id!r} is not declared by policy")
            out.append(self._terminal_row(
                shared=shared, node=node, policy=policy, state_schedule=state_schedule,
                component_catalog=component_catalog, unlock_dates=unlock_dates,
                macro_payload_base=macro_payload_base or {}, economy_events=economy_events,
                allocation_choices=allocations, force_config=force_config,
            ))
        return tuple(out)

    @staticmethod
    def context_fingerprint(
        *, policy: RollingCapitalPolicy, state_schedule: Sequence[tuple[date, Mapping[str, Any]]],
        component_catalog: Mapping[str, CrossDomainComponentSpec], unlock_dates: Mapping[str, str],
        economy_events: Sequence[Mapping[str, Any]] = (), force_config: RollingForceLedgerConfig | None = None,
    ) -> str:
        payload = {
            "policy": asdict(policy),
            "state_schedule": [(parse_date(d).isoformat(), deepcopy(dict(st))) for d, st in state_schedule],
            "unlock_dates": {str(k): str(v) for k, v in sorted(unlock_dates.items())},
            "economy_events": [deepcopy(dict(x)) for x in economy_events],
            "component_catalog": {
                str(k): {"domain": v.domain, "profile": deepcopy(dict(v.profile)), "unlock_equipment_id": v.unlock_equipment_id}
                for k, v in sorted(component_catalog.items())
            },
            "force_config": None if force_config is None else force_config.context_payload(),
        }
        return "capitalcontext-" + sha256(canonical_json(payload).encode()).hexdigest()[:24]

    def expand_frontier_one_depth(
        self, *, shared, frontier: Sequence[RollingCapitalNode], policy: RollingCapitalPolicy,
        state_schedule: Sequence[tuple[date, Mapping[str, Any]]], component_catalog: Mapping[str, CrossDomainComponentSpec],
        unlock_dates: Mapping[str, str], macro_payload_base: Mapping[str, Any] | None = None,
        economy_events: Sequence[Mapping[str, Any]] = (), force_config: RollingForceLedgerConfig | None = None,
        retain_horizon_terminal_parents: bool = False, structural_cache: RollingCapitalStructuralCache | None = None,
        national_edge_cache: dict[str, tuple[RollingCapitalNode, RollingCapitalNode | None]] | None = None,
        context_fingerprint: str | None = None, max_materializations: int | None = None,
    ) -> RollingCapitalFrontierExpansionResult:
        """Expand one exact rolling-construction decision depth.

        This is the v0.47 sharding boundary. Any subset of an exact frontier may
        be expanded independently. Correct composition is obtained only through
        :func:`merge_exact_frontier_shards`, which merges identical exact future
        signatures and preserves represented-path multiplicity. No Pareto or
        approximate pruning occurs at this boundary.
        """
        frontier=tuple(frontier)
        if not frontier:
            return RollingCapitalFrontierExpansionResult((),(),RollingCapitalDepthAudit(0,0,0,0,0),0,0,0,0,0,0)
        depths={int(x.depth) for x in frontier}
        if len(depths)!=1:
            raise RollingCapitalError("frontier shard must contain exactly one decision depth")
        parent_depth=next(iter(depths))
        if parent_depth >= policy.max_completed_buildings:
            raise RollingCapitalError("frontier is already at or beyond policy max_completed_buildings")
        allocations={x.allocation_id:x for x in policy.allocation_choices}
        structural_cache=structural_cache or RollingCapitalStructuralCache()
        generator=RollingCapitalActionGenerator(policy,structural_cache=structural_cache)
        edge_cache=national_edge_cache if national_edge_cache is not None else {}
        context_fingerprint=context_fingerprint or self.context_fingerprint(
            policy=policy,state_schedule=state_schedule,component_catalog=component_catalog,unlock_dates=unlock_dates,
            economy_events=economy_events,force_config=force_config,
        )
        limit=policy.max_nodes if max_materializations is None else int(max_materializations)
        if limit < 0:
            raise RollingCapitalError("max_materializations must be nonnegative")
        generated=blocked=0
        depth_national_simulations=depth_national_reuses=0
        depth_site_candidates=depth_site_materializations=depth_streaming_merges=0
        represented_children=0; sig_count=0
        horizon_terminal_nodes=[]
        streamed: dict[tuple[str, tuple[tuple[int, str], ...]], tuple[RollingCapitalNode, tuple[tuple[Any, ...], ...]]] = {}
        for parent in sorted(frontier, key=lambda n: (_action_history_rank(n.actions), n.node_id)):
            acts=generator.generate(parent); generated += len(acts); parent_completed_any=False
            groups: dict[tuple[str,int,str], list[RollingCapitalAction]] = {}
            for action in acts:
                groups.setdefault((action.building_id,int(action.infrastructure_level),action.allocation_id),[]).append(action)
            for group_key in sorted(groups):
                group=sorted(groups[group_key],key=lambda a:(a.state_id,a.action_id))
                representative_action=group[0]
                edge_key=self._national_completion_edge_signature(
                    parent,representative_action,context_fingerprint=context_fingerprint,force_configured=force_config is not None
                )
                cached=edge_cache.get(edge_key) if force_config is not None else None
                if cached is None:
                    source_parent=parent
                    source_child=self._advance_to_completion(
                        shared=shared,node=parent,action=representative_action,policy=policy,state_schedule=state_schedule,
                        component_catalog=component_catalog,unlock_dates=unlock_dates,macro_payload_base=macro_payload_base or {},
                        economy_events=economy_events,allocation_choice=allocations[representative_action.allocation_id],
                        force_config=force_config,structural_cache=structural_cache,
                    )
                    depth_national_simulations += 1
                    if force_config is not None:
                        edge_cache[edge_key]=(source_parent,source_child)
                else:
                    source_parent,source_child=cached
                if source_child is None:
                    blocked += len(group); continue
                parent_completed_any=True
                if cached is not None: depth_national_reuses += len(group)
                else: depth_national_reuses += max(0,len(group)-1)
                for action in group:
                    depth_site_candidates += 1; sig_count += 1
                    weight=max(1,int(parent.equivalent_path_count)); represented_children += weight
                    exact_source_child=(
                        source_parent.node_id==parent.node_id and source_child.actions
                        and source_child.actions[-1].action_id==action.action_id
                    )
                    if exact_source_child:
                        child_sites=source_child.sites; child_tokens=_node_site_state_tokens(source_child)
                    else:
                        child_sites,child_tokens=_site_transition(parent,action,structural_cache=structural_cache)
                    future_key=(str(source_child.national_state_fingerprint),child_tokens)
                    rank=_action_history_rank(parent.actions+(action,))
                    existing=streamed.get(future_key)
                    if existing is None:
                        if exact_source_child:
                            candidate=source_child
                            if candidate.site_state_tokens!=child_tokens:
                                candidate=replace(candidate,site_state_tokens=child_tokens)
                        else:
                            candidate=self._clone_national_completion_for_site(
                                parent=parent,representative=source_child,action=action,representative_parent=source_parent,
                                sites_override=child_sites,site_state_tokens_override=child_tokens,
                            )
                        if int(candidate.equivalent_path_count)!=weight:
                            candidate=replace(candidate,equivalent_path_count=weight)
                        streamed[future_key]=(candidate,rank); depth_site_materializations += 1
                        if depth_site_materializations > limit:
                            raise RollingCapitalError(f"rolling frontier expansion exceeded max_materializations={limit}")
                    else:
                        depth_streaming_merges += 1
                        prior,prior_rank=existing
                        combined=max(1,int(prior.equivalent_path_count))+weight
                        if rank < prior_rank:
                            raise RollingCapitalError("streaming site-state traversal violated deterministic representative order")
                        streamed[future_key]=(replace(prior,equivalent_path_count=combined),prior_rank)
            if retain_horizon_terminal_parents and acts and not parent_completed_any:
                horizon_terminal_nodes.append(parent)
        unique=tuple(sorted((x[0] for x in streamed.values()),key=lambda n:(_action_history_rank(n.actions),n.node_id)))
        merged_equivalent=max(0,represented_children-len(unique))
        represented=sum(max(1,int(x.equivalent_path_count)) for x in unique)
        audit=RollingCapitalDepthAudit(
            parent_depth+1,len(frontier),generated,depth_site_candidates,blocked,unique_children=len(unique),
            merged_equivalent_children=merged_equivalent,represented_paths=represented,represented_children=represented_children,
            national_completion_simulations=depth_national_simulations,national_completion_reuses=depth_national_reuses,
            site_state_candidates=depth_site_candidates,site_state_materializations=depth_site_materializations,
            streaming_site_merges=depth_streaming_merges,
        )
        return RollingCapitalFrontierExpansionResult(
            unique,tuple(horizon_terminal_nodes),audit,sig_count,depth_national_simulations,depth_national_reuses,
            depth_site_candidates,depth_site_materializations,depth_streaming_merges,
        )

    def run(
        self, *, shared, policy: RollingCapitalPolicy, initial_sites: Sequence[Mapping[str, Any]],
        state_schedule: Sequence[tuple[date, Mapping[str, Any]]], component_catalog: Mapping[str, CrossDomainComponentSpec],
        unlock_dates: Mapping[str, str], macro_payload_base: Mapping[str, Any] | None = None,
        economy_events: Sequence[Mapping[str, Any]] = (), initial_continuation: Mapping[str, Any] | None = None,
        force_config: RollingForceLedgerConfig | None = None, initial_force_continuation: Mapping[str, Any] | ForceLedgerContinuation | None = None,
        initial_resource_shortage_unit_days: float = 0.0, initial_trade_civ_days: float = 0.0,
        evaluate_terminal_horizon: bool = True, retain_horizon_terminal_parents: bool = False,
        structural_cache: RollingCapitalStructuralCache | None = None,
    ) -> RollingCapitalSearchResult:
        site_map = {int(x["state_id"]): deepcopy(dict(x)) for x in initial_sites}
        missing = sorted(set(policy.candidate_state_ids) - set(site_map))
        if missing:
            raise RollingCapitalError(f"initial_sites missing candidate state(s): {missing}")
        allocations = {x.allocation_id: x for x in policy.allocation_choices}
        shared_structural_cache = structural_cache is not None
        structural_cache = structural_cache or RollingCapitalStructuralCache()
        structural_cache_start = structural_cache.snapshot()
        generator = RollingCapitalActionGenerator(policy, structural_cache=structural_cache)
        if force_config is None:
            if initial_force_continuation is not None:
                raise RollingCapitalError("initial_force_continuation requires force_config")
            root_force = None
        elif initial_force_continuation is None:
            root_force = force_config.initial_continuation(policy.start_date).to_dict()
        else:
            fstate = initial_force_continuation if isinstance(initial_force_continuation, ForceLedgerContinuation) else ForceLedgerContinuation.from_mapping(initial_force_continuation)
            if parse_date(fstate.next_date) != parse_date(policy.start_date):
                raise RollingCapitalError("initial force continuation next_date does not match rolling policy start_date")
            root_force = fstate.to_dict()
        if not math.isfinite(float(initial_resource_shortage_unit_days)) or float(initial_resource_shortage_unit_days) < 0:
            raise RollingCapitalError("initial_resource_shortage_unit_days must be finite and nonnegative")
        if not math.isfinite(float(initial_trade_civ_days)) or float(initial_trade_civ_days) < 0:
            raise RollingCapitalError("initial_trade_civ_days must be finite and nonnegative")
        root = RollingCapitalNode(
            node_id="root", depth=0, decision_date=policy.start_date,
            allocation_id=policy.initial_allocation_id,
            sites=tuple(site_map[k] for k in sorted(site_map)), continuation_state=deepcopy(initial_continuation),
            force_continuation=root_force,
            resource_shortage_unit_days=float(initial_resource_shortage_unit_days),
            trade_civ_days=float(initial_trade_civ_days),
            site_state_tokens=rolling_capital_site_state_tokens(tuple(site_map[k] for k in sorted(site_map))),
            production_history_fingerprint=_history_seed() if force_config is None else "",
        )
        root = replace(root, national_state_fingerprint=rolling_capital_national_state_fingerprint(root))
        context_payload = {
            "policy": asdict(policy),
            "state_schedule": [(parse_date(d).isoformat(), deepcopy(dict(st))) for d, st in state_schedule],
            "unlock_dates": {str(k): str(v) for k, v in sorted(unlock_dates.items())},
            "economy_events": [deepcopy(dict(x)) for x in economy_events],
            "component_catalog": {
                str(k): {"domain": v.domain, "profile": deepcopy(dict(v.profile)), "unlock_equipment_id": v.unlock_equipment_id}
                for k, v in sorted(component_catalog.items())
            },
            "force_config": None if force_config is None else force_config.context_payload(),
        }
        context_fingerprint = "capitalcontext-" + sha256(canonical_json(context_payload).encode()).hexdigest()[:24]
        # Exact national completion memoization. Site legality/mutation remains separate;
        # only the expensive national Macro + Force-Ledger chronology is shared.
        national_edge_cache: dict[str, tuple[RollingCapitalNode, RollingCapitalNode | None]] = {}
        frontier = [root]; horizon_terminal_nodes: list[RollingCapitalNode] = []; audits: list[RollingCapitalDepthAudit] = []; total_nodes = 1
        horizon_blocked_total = 0
        sig_count = 0; merged_total = 0; evaluated_children_total = 0; represented_children_total = 0; unique_children_total = 0
        national_completion_simulations_total = 0; national_completion_reuses_total = 0
        site_state_candidates_total = 0; site_state_materializations_total = 0; streaming_site_merges_total = 0
        for depth in range(policy.max_completed_buildings):
            generated = blocked = 0
            depth_national_simulations = 0; depth_national_reuses = 0
            depth_site_candidates = 0; depth_site_materializations = 0; depth_streaming_merges = 0
            represented_children = 0
            # v0.39 streams candidate site transitions directly into their exact
            # future-state bucket. A full child (including Macro/Force state copies)
            # is created only for the first/deterministically preferred history that
            # reaches a new exact (national state, canonical site vector).
            streamed: dict[tuple[str, tuple[tuple[int, str], ...]], tuple[RollingCapitalNode, tuple[tuple[Any, ...], ...]]] = {}
            for parent in sorted(frontier, key=lambda n: (_action_history_rank(n.actions), n.node_id)):
                acts = generator.generate(parent); generated += len(acts)
                parent_completed_any = False
                groups: dict[tuple[str, int, str], list[RollingCapitalAction]] = {}
                for action in acts:
                    groups.setdefault((action.building_id, int(action.infrastructure_level), action.allocation_id), []).append(action)
                for group_key in sorted(groups):
                    group = sorted(groups[group_key], key=lambda a: (a.state_id, a.action_id))
                    representative_action = group[0]
                    edge_key = self._national_completion_edge_signature(
                        parent, representative_action, context_fingerprint=context_fingerprint, force_configured=force_config is not None
                    )
                    cached = national_edge_cache.get(edge_key) if force_config is not None else None
                    if cached is None:
                        source_parent = parent
                        source_child = self._advance_to_completion(
                            shared=shared, node=parent, action=representative_action, policy=policy, state_schedule=state_schedule,
                            component_catalog=component_catalog, unlock_dates=unlock_dates,
                            macro_payload_base=macro_payload_base or {}, economy_events=economy_events,
                            allocation_choice=allocations[representative_action.allocation_id], force_config=force_config,
                            structural_cache=structural_cache,
                        )
                        depth_national_simulations += 1
                        if force_config is not None:
                            national_edge_cache[edge_key] = (source_parent, source_child)
                    else:
                        source_parent, source_child = cached
                    if source_child is None:
                        blocked += len(group)
                        continue
                    parent_completed_any = True
                    if cached is not None:
                        depth_national_reuses += len(group)
                    else:
                        depth_national_reuses += max(0, len(group) - 1)

                    for action in group:
                        depth_site_candidates += 1
                        sig_count += 1
                        weight = max(1, int(parent.equivalent_path_count))
                        represented_children += weight
                        exact_source_child = (
                            source_parent.node_id == parent.node_id
                            and source_child.actions
                            and source_child.actions[-1].action_id == action.action_id
                        )
                        if exact_source_child:
                            child_sites = source_child.sites
                            child_tokens = _node_site_state_tokens(source_child)
                        else:
                            child_sites, child_tokens = _site_transition(parent, action, structural_cache=structural_cache)
                        future_key = (str(source_child.national_state_fingerprint), child_tokens)
                        rank = _action_history_rank(parent.actions + (action,))
                        existing = streamed.get(future_key)
                        if existing is None:
                            if exact_source_child:
                                candidate = source_child
                                if candidate.site_state_tokens != child_tokens:
                                    candidate = replace(candidate, site_state_tokens=child_tokens)
                            else:
                                candidate = self._clone_national_completion_for_site(
                                    parent=parent, representative=source_child, action=action, representative_parent=source_parent,
                                    sites_override=child_sites, site_state_tokens_override=child_tokens,
                                )
                            if int(candidate.equivalent_path_count) != weight:
                                candidate = replace(candidate, equivalent_path_count=weight)
                            streamed[future_key] = (candidate, rank)
                            depth_site_materializations += 1
                            total_nodes += 1
                            if total_nodes > policy.max_nodes:
                                raise RollingCapitalError(f"rolling search exceeded max_nodes={policy.max_nodes}")
                        else:
                            depth_streaming_merges += 1
                            prior, prior_rank = existing
                            combined = max(1, int(prior.equivalent_path_count)) + weight
                            if rank < prior_rank:
                                raise RollingCapitalError("streaming site-state traversal violated deterministic representative order")
                            streamed[future_key] = (replace(prior, equivalent_path_count=combined), prior_rank)
                if retain_horizon_terminal_parents and acts and not parent_completed_any:
                    horizon_terminal_nodes.append(parent)

            unique = tuple(sorted((x[0] for x in streamed.values()), key=lambda n: (_action_history_rank(n.actions), n.node_id)))
            completed_candidates = depth_site_candidates
            evaluated_children_total += completed_candidates
            represented_children_total += represented_children
            national_completion_simulations_total += depth_national_simulations
            national_completion_reuses_total += depth_national_reuses
            site_state_candidates_total += depth_site_candidates
            site_state_materializations_total += depth_site_materializations
            streaming_site_merges_total += depth_streaming_merges
            merged_equivalent = max(0, represented_children - len(unique))
            merged_total += merged_equivalent
            unique_children_total += len(unique)
            represented = sum(max(1, int(x.equivalent_path_count)) for x in unique)
            audits.append(RollingCapitalDepthAudit(
                depth + 1, len(frontier), generated, completed_candidates, blocked,
                unique_children=len(unique), merged_equivalent_children=merged_equivalent,
                represented_paths=represented, represented_children=represented_children,
                national_completion_simulations=depth_national_simulations,
                national_completion_reuses=depth_national_reuses,
                site_state_candidates=depth_site_candidates,
                site_state_materializations=depth_site_materializations,
                streaming_site_merges=depth_streaming_merges,
            ))
            horizon_blocked_total += blocked
            frontier = list(unique)
            if not frontier:
                break
        terminal_nodes = list(frontier) + list(horizon_terminal_nodes)
        # Exact-state dedup is safe here because horizon-terminal parents may have
        # converged through different histories while active descendants were expanded.
        if retain_horizon_terminal_parents and terminal_nodes:
            terminal_nodes, _ = deduplicate_future_equivalent_nodes(tuple(terminal_nodes), context_fingerprint=context_fingerprint)
            terminal_nodes = list(terminal_nodes)
        terminals = list(self.terminalize_nodes(
            shared=shared, nodes=terminal_nodes, policy=policy, state_schedule=state_schedule,
            component_catalog=component_catalog, unlock_dates=unlock_dates,
            macro_payload_base=macro_payload_base or {}, economy_events=economy_events, force_config=force_config,
        )) if evaluate_terminal_horizon else []
        pareto = robust_pareto(terminals, self.metrics) if terminals else []
        complete = "COMPLETE_WITHIN_DECLARED_ROLLING_BOUNDS" if frontier and not horizon_blocked_total else "HORIZON_TRUNCATED_WITHIN_DECLARED_ROLLING_BOUNDS"
        cache_audit = RollingCapitalCacheAudit(
            signature_version=FUTURE_STATE_SIGNATURE_VERSION, signature_status=FUTURE_STATE_SIGNATURE_STATUS,
            signatures_computed=sig_count, equivalent_children_merged=merged_total,
            evaluated_completed_children=evaluated_children_total, represented_completed_children=represented_children_total,
            unique_completed_children=unique_children_total,
            represented_terminal_paths=sum(max(1, int(x.equivalent_path_count)) for x in terminal_nodes),
            force_chronology_in_signature=True,
            resumable_force_continuation_in_signature=force_config is not None,
            production_history_digest_in_signature=force_config is None,
            completed_construction_metadata_normalized=True,
            production_line_cumulative_produced_normalized=True,
            national_completion_edge_memoization=True,
            national_completion_simulations=national_completion_simulations_total,
            national_completion_reuses=national_completion_reuses_total,
            canonical_site_state_tokens=True,
            streaming_site_state_deduplication=True,
            site_state_candidates=site_state_candidates_total,
            site_state_materializations=site_state_materializations_total,
            streaming_site_merges=streaming_site_merges_total,
            shared_structural_cache=shared_structural_cache,
            structural_legality_cache_hits=structural_cache.legality_hits-structural_cache_start[0],
            structural_legality_cache_misses=structural_cache.legality_misses-structural_cache_start[1],
            structural_transition_cache_hits=structural_cache.transition_hits-structural_cache_start[2],
            structural_transition_cache_misses=structural_cache.transition_misses-structural_cache_start[3],
        )
        return RollingCapitalSearchResult(
            status=ROLLING_CAPITAL_STATUS, version=ROLLING_CAPITAL_VERSION, policy_id=policy.policy_id,
            terminal_rows=tuple(terminals), pareto_frontier=tuple(pareto), depth_audit=tuple(audits),
            completeness=complete, cache_audit=cache_audit, frontier_nodes=tuple(terminal_nodes),
        )

