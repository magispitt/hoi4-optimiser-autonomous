

from __future__ import annotations

"""Exact dynamic programming over dated campaign decision states.

The engine in this module is intentionally country-agnostic.  It owns only:

* bounded action expansion supplied by a caller;
* exact future-state signatures supplied by a caller (or the standard helper);
* deterministic merging of histories that reach an identical future state;
* path-multiplicity audit; and
* optional terminal Pareto evaluation without a weighted power score.

It does not calculate focus, research, construction, production, training, or
combat mechanics.  Those remain owned by their existing subsystem callbacks.
"""

from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace
from hashlib import sha256
from typing import Any, Callable, Mapping, Sequence
import math

from .fixed_budget import RobustMetric, robust_pareto
from .metrics import get_path
from .model import CampaignModelError, canonical_json
from .rolling_capital import (
    normalize_force_continuation_for_future,
    normalize_macro_continuation_for_future,
    rolling_capital_site_state_tokens,
)

EVENT_STATE_DP_VERSION = "0.2.0"
EVENT_STATE_DP_STATUS = "EXACT_DATED_CAMPAIGN_FUTURE_STATE_DP_WITH_TERMINAL_FRONTIER_COMPOSITION"
EVENT_STATE_DP_BOUNDARY = (
    "CALLER_OWNS_ACTION_LEGALITY_AND_SUBSYSTEM_ARITHMETIC_EXACT_SIGNATURE_ONLY_NO_STATE_SYMMETRY"
)
EVENT_STATE_SIGNATURE_VERSION = "0.2.0"
EVENT_STATE_SIGNATURE_STATUS = "EXACT_STRATEGIC_RESEARCH_MACRO_FORCE_SITE_FUTURE_STATE"


class EventStateDPError(CampaignModelError):
    pass


def _norm(v: Any) -> Any:
    if isinstance(v, Mapping):
        return {str(k): _norm(x) for k, x in sorted(v.items(), key=lambda kv: str(kv[0]))}
    if isinstance(v, (tuple, list)):
        return [_norm(x) for x in v]
    return v


def normalize_research_continuation_for_future(continuation: Mapping[str, Any] | None) -> Mapping[str, Any] | None:
    """Conservatively normalize Shared Research v0.4 continuation state.

    Research v0.4's continuation is already a compact future state.  Nothing is
    dropped here: active-task progress, saved days, bonus-use counts, researched
    technologies, dynamic research speed and capability unlocks all remain.
    Unknown fields are preserved fail-safe.
    """
    if continuation is None:
        return None
    raw = deepcopy(dict(continuation))
    if raw.get("next_date") is None and raw.get("as_of_date") is None:
        raise EventStateDPError("research continuation requires next_date or as_of_date")
    return _norm(raw)


def exact_campaign_future_state_payload(
    state: Mapping[str, Any],
    *,
    context_fingerprint: str = "",
    audit_only_fields: Sequence[str] = (),
) -> Mapping[str, Any]:
    """Build a fail-safe exact future-state payload for the common campaign state.

    The helper recognizes the standard continuation/site keys and canonicalizes
    them with their owning subsystem's existing future-state helpers.  Every
    other top-level key is retained unless the caller *explicitly* declares it
    audit-only.  This makes the helper reusable for other countries without
    silently losing future legality variables introduced later.
    """
    if not isinstance(state, Mapping):
        raise EventStateDPError("campaign state must be a mapping")
    audit = {str(x) for x in audit_only_fields}
    raw = deepcopy(dict(state))

    research = normalize_research_continuation_for_future(raw.pop("research_continuation", None))
    macro = normalize_macro_continuation_for_future(raw.pop("macro_continuation", None))
    force = normalize_force_continuation_for_future(raw.pop("force_continuation", None))

    sites_raw = raw.pop("sites", None)
    if sites_raw is None:
        site_tokens = None
    elif isinstance(sites_raw, Mapping):
        site_tokens = rolling_capital_site_state_tokens(tuple(dict(x) for _, x in sorted(sites_raw.items(), key=lambda kv: int(kv[0]))))
    elif isinstance(sites_raw, Sequence) and not isinstance(sites_raw, (str, bytes)):
        site_tokens = rolling_capital_site_state_tokens(tuple(dict(x) for x in sites_raw))
    else:
        raise EventStateDPError("sites must be a mapping, sequence, or None")

    extras = {str(k): _norm(v) for k, v in raw.items() if str(k) not in audit}
    return {
        "signature_version": EVENT_STATE_SIGNATURE_VERSION,
        "context_fingerprint": str(context_fingerprint or ""),
        "research": research,
        "macro": macro,
        "force": force,
        "site_state_tokens": None if site_tokens is None else list(site_tokens),
        "opaque_future_state": extras,
    }


def exact_campaign_future_state_signature(
    state: Mapping[str, Any],
    *,
    context_fingerprint: str = "",
    audit_only_fields: Sequence[str] = (),
) -> str:
    payload = exact_campaign_future_state_payload(
        state, context_fingerprint=context_fingerprint, audit_only_fields=audit_only_fields
    )
    return "eventfuture-" + sha256(canonical_json(payload).encode()).hexdigest()[:24]


@dataclass(frozen=True, slots=True)
class EventStateTransition:
    action_id: str
    state: Mapping[str, Any]
    decision_date: str
    event_kind: str = "decision"
    action_payload: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not isinstance(self.action_id, str) or not self.action_id.strip():
            raise EventStateDPError("action_id must be nonblank")
        if not isinstance(self.decision_date, str) or not self.decision_date.strip():
            raise EventStateDPError("decision_date must be a nonblank ISO date string")
        if not isinstance(self.state, Mapping):
            raise EventStateDPError("transition state must be a mapping")
        if not isinstance(self.action_payload, Mapping):
            raise EventStateDPError("action_payload must be a mapping")


@dataclass(frozen=True, slots=True)
class EventStateDPNode:
    node_id: str
    depth: int
    decision_date: str
    state: Mapping[str, Any]
    action_history: tuple[Mapping[str, Any], ...] = ()
    equivalent_path_count: int = 1
    future_state_signature: str = ""


@dataclass(frozen=True, slots=True)
class EventStateDPDepthAudit:
    depth: int
    parents: int
    candidate_transitions: int
    materialized_transitions: int
    unique_states: int
    merged_equivalent_transitions: int
    represented_paths: int


@dataclass(frozen=True, slots=True)
class EventStateDPSearchResult:
    status: str
    version: str
    depth_audit: tuple[EventStateDPDepthAudit, ...]
    frontier_nodes: tuple[EventStateDPNode, ...]
    terminal_rows: tuple[Mapping[str, Any], ...] = ()
    pareto_frontier: tuple[Mapping[str, Any], ...] = ()
    signature_version: str = EVENT_STATE_SIGNATURE_VERSION
    signature_status: str = EVENT_STATE_SIGNATURE_STATUS
    boundary: str = EVENT_STATE_DP_BOUNDARY

    def to_dict(self) -> dict[str, Any]:
        out = {
            "status": self.status,
            "version": self.version,
            "depth_audit": [asdict(x) for x in self.depth_audit],
            "frontier_nodes": [
                {
                    "node_id": n.node_id,
                    "depth": n.depth,
                    "decision_date": n.decision_date,
                    "equivalent_path_count": n.equivalent_path_count,
                    "future_state_signature": n.future_state_signature,
                    "action_history": [deepcopy(dict(x)) for x in n.action_history],
                }
                for n in self.frontier_nodes
            ],
            "terminal_rows": [deepcopy(dict(x)) for x in self.terminal_rows],
            "pareto_frontier": [deepcopy(dict(x)) for x in self.pareto_frontier],
            "signature_version": self.signature_version,
            "signature_status": self.signature_status,
            "boundary": self.boundary,
        }
        out["fingerprint"] = "eventdp-" + sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out


class ExactCampaignEventStateDPEngine:
    """Exact bounded DP over caller-supplied campaign decisions.

    ``expander`` advances subsystem-owned state to the next admitted decision
    and returns zero or more successor states.  ``signature`` must encode every
    variable capable of affecting future legality/arithmetic.  The engine merges
    only identical signatures and sums represented path multiplicity.
    """

    def __init__(self, metrics: Sequence[RobustMetric] = ()):
        self.metrics = tuple(metrics)
        ids = [m.metric_id for m in self.metrics]
        if len(ids) != len(set(ids)):
            raise EventStateDPError("metric IDs must be unique")

    @staticmethod
    def _deterministic_history_key(node: EventStateDPNode) -> str:
        return canonical_json([dict(x) for x in node.action_history])

    @staticmethod
    def _node_id(parent: EventStateDPNode, transition: EventStateTransition, signature: str) -> str:
        raw = f"{parent.node_id}|{transition.action_id}|{transition.decision_date}|{signature}"
        return "eventnode-" + sha256(raw.encode()).hexdigest()[:16]

    @staticmethod
    def _metric_value(row: Mapping[str, Any], metric: RobustMetric) -> float:
        path = metric.source_key or metric.metric_id
        value = get_path(row, path)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise EventStateDPError(f"metric {metric.metric_id!r} at {path!r} must be numeric")
        out = float(value)
        if not math.isfinite(out):
            raise EventStateDPError(f"metric {metric.metric_id!r} must be finite")
        if metric.precision is not None:
            out = round(out, int(metric.precision))
        return out

    def search(
        self,
        *,
        initial_state: Mapping[str, Any],
        initial_date: str,
        max_decisions: int,
        expander: Callable[[EventStateDPNode], Sequence[EventStateTransition]],
        signature: Callable[[Mapping[str, Any]], str],
        terminalizer: Callable[[EventStateDPNode], Mapping[str, Any] | Sequence[Mapping[str, Any]]] | None = None,
    ) -> EventStateDPSearchResult:
        if not isinstance(max_decisions, int) or max_decisions < 0:
            raise EventStateDPError("max_decisions must be a nonnegative integer")
        root_sig = str(signature(initial_state))
        if not root_sig:
            raise EventStateDPError("signature callback returned blank root signature")
        root = EventStateDPNode(
            "eventnode-root", 0, str(initial_date), deepcopy(dict(initial_state)), (), 1, root_sig
        )
        frontier = (root,)
        audits: list[EventStateDPDepthAudit] = []

        for depth in range(1, max_decisions + 1):
            groups: dict[str, list[EventStateDPNode]] = {}
            candidates = materialized = 0
            represented = 0
            for parent in sorted(frontier, key=lambda n: (self._deterministic_history_key(n), n.node_id)):
                transitions = tuple(expander(parent) or ())
                transitions = tuple(sorted(transitions, key=lambda t: (t.decision_date, t.event_kind, t.action_id, canonical_json(t.action_payload))))
                candidates += len(transitions)
                for tr in transitions:
                    sig = str(signature(tr.state))
                    if not sig:
                        raise EventStateDPError(f"transition {tr.action_id!r} produced blank signature")
                    hist = parent.action_history + ({
                        "action_id": tr.action_id,
                        "decision_date": tr.decision_date,
                        "event_kind": tr.event_kind,
                        "action_payload": deepcopy(dict(tr.action_payload)),
                    },)
                    child = EventStateDPNode(
                        self._node_id(parent, tr, sig), depth, tr.decision_date,
                        deepcopy(dict(tr.state)), hist, int(parent.equivalent_path_count), sig,
                    )
                    materialized += 1
                    represented += max(1, int(parent.equivalent_path_count))
                    groups.setdefault(sig, []).append(child)
            if not groups:
                frontier = ()
                audits.append(EventStateDPDepthAudit(depth, len(frontier), candidates, materialized, 0, 0, 0))
                break
            kept: list[EventStateDPNode] = []
            merged = 0
            for sig, group in sorted(groups.items()):
                group.sort(key=lambda n: (self._deterministic_history_key(n), n.node_id))
                rep = group[0]
                count = sum(max(1, int(x.equivalent_path_count)) for x in group)
                merged += max(0, len(group) - 1)
                if count != rep.equivalent_path_count:
                    rep = replace(rep, equivalent_path_count=count)
                kept.append(rep)
            kept.sort(key=lambda n: (n.decision_date, self._deterministic_history_key(n), n.node_id))
            audits.append(EventStateDPDepthAudit(
                depth=depth,
                parents=len(frontier),
                candidate_transitions=candidates,
                materialized_transitions=materialized,
                unique_states=len(kept),
                merged_equivalent_transitions=merged,
                represented_paths=sum(max(1, int(x.equivalent_path_count)) for x in kept),
            ))
            frontier = tuple(kept)

        terminal_rows: list[dict[str, Any]] = []
        pareto_rows: tuple[Mapping[str, Any], ...] = ()
        if terminalizer is not None:
            for node in frontier:
                raw = terminalizer(node)
                if isinstance(raw, Mapping):
                    raws = (raw,)
                elif isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
                    raws = tuple(raw)
                    if any(not isinstance(x, Mapping) for x in raws):
                        raise EventStateDPError("terminalizer sequence entries must be mappings")
                else:
                    raise EventStateDPError("terminalizer must return a mapping or sequence of mappings")
                for terminal_index, item in enumerate(raws):
                    row = deepcopy(dict(item))
                    inner_node_id = row.get("node_id")
                    row["event_node_id"] = node.node_id
                    if inner_node_id is None:
                        row["node_id"] = node.node_id if len(raws) == 1 else f"{node.node_id}/terminal-{terminal_index}"
                    else:
                        row["inner_node_id"] = inner_node_id
                        row["node_id"] = f"{node.node_id}/{inner_node_id}"
                    row.setdefault("equivalent_path_count", int(node.equivalent_path_count))
                    row["event_equivalent_path_count"] = int(node.equivalent_path_count)
                    row.setdefault("future_state_signature", node.future_state_signature)
                    row["event_future_state_signature"] = node.future_state_signature
                    row.setdefault("action_history", [deepcopy(dict(x)) for x in node.action_history])
                    row["event_action_history"] = [deepcopy(dict(x)) for x in node.action_history]
                    terminal_rows.append(row)
            if self.metrics:
                # ``robust_pareto`` already implements strict multi-metric dominance.
                metric_rows=[]
                for row in terminal_rows:
                    mvals={m.metric_id:self._metric_value(row,m) for m in self.metrics}
                    metric_rows.append({"candidate_id":str(row.get("node_id")),"metrics":mvals,"row":row})
                # Small local dominance pass avoids inventing robust-scenario semantics.
                def dominates(a,b):
                    strict=False
                    for m in self.metrics:
                        av=a["metrics"][m.metric_id]; bv=b["metrics"][m.metric_id]
                        if m.direction=="maximize":
                            if av < bv:return False
                            strict = strict or av > bv
                        else:
                            if av > bv:return False
                            strict = strict or av < bv
                    return strict
                pareto_rows=tuple(deepcopy(x["row"]) for x in metric_rows if not any(y is not x and dominates(y,x) for y in metric_rows))

        return EventStateDPSearchResult(
            EVENT_STATE_DP_STATUS, EVENT_STATE_DP_VERSION, tuple(audits), tuple(frontier),
            tuple(terminal_rows), tuple(pareto_rows),
        )

