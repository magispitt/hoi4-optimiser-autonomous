

from __future__ import annotations

"""Bounded policy search above the dated campaign-event coordinator.

This layer owns enumeration, exact metric extraction, deterministic audit rows and
strict Pareto dominance only.  The supplied evaluator remains responsible for
running the actual campaign chronology through source-owned Strategic/Research/
Macro/Force components.
"""

from copy import deepcopy
from dataclasses import asdict, dataclass
from hashlib import sha256
from typing import Any, Callable, Mapping, Sequence
import math
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context

from .fixed_budget import RobustMetric
from .metrics import get_path
from .model import CampaignModelError, canonical_json

EVENT_POLICY_SEARCH_VERSION = "0.3.0"
EVENT_POLICY_SEARCH_STATUS = "BOUNDED_EVENT_DRIVEN_POLICY_PARETO_SEARCH_WITH_ISOLATED_BATCH_EXECUTION"
EVENT_POLICY_SEARCH_BOUNDARY = "DECLARED_POLICY_UNIVERSE_NO_WEIGHTED_POWER_SCORE"


class EventPolicySearchError(CampaignModelError):
    pass


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EventPolicySearchError(f"{name} must be numeric")
    out = float(value)
    if not math.isfinite(out):
        raise EventPolicySearchError(f"{name} must be finite")
    return out


@dataclass(frozen=True, slots=True)
class CampaignPolicyVariant:
    policy_id: str
    decisions: Mapping[str, Any]
    note: str | None = None

    def __post_init__(self):
        if not isinstance(self.policy_id, str) or not self.policy_id.strip():
            raise EventPolicySearchError("policy_id must be nonblank")
        if not isinstance(self.decisions, Mapping):
            raise EventPolicySearchError(f"{self.policy_id}: decisions must be a mapping")

    def to_dict(self) -> dict[str, Any]:
        return {"policy_id": self.policy_id, "decisions": deepcopy(dict(self.decisions)), "note": self.note}


@dataclass(frozen=True, slots=True)
class CampaignPolicyAxis:
    axis_id: str
    choices: tuple[tuple[str, Any], ...]

    def __post_init__(self):
        if not isinstance(self.axis_id, str) or not self.axis_id.strip():
            raise EventPolicySearchError("axis_id must be nonblank")
        if not self.choices:
            raise EventPolicySearchError(f"{self.axis_id}: choices must be nonempty")
        ids=[str(k) for k,_ in self.choices]
        if any(not x for x in ids) or len(ids)!=len(set(ids)):
            raise EventPolicySearchError(f"{self.axis_id}: choice IDs must be unique and nonblank")


def cartesian_policy_variants(
    axes: Sequence[CampaignPolicyAxis], *, policy_prefix: str = "policy", max_variants: int = 10_000
) -> tuple[CampaignPolicyVariant, ...]:
    """Generate a deterministic bounded Cartesian policy universe.

    This is search scaffolding only: choices remain opaque values interpreted by
    the caller's subsystem-owned evaluator. The explicit ``max_variants`` guard
    prevents an accidental unbounded cross-product.
    """
    from itertools import product
    axes=tuple(axes)
    if not axes:
        raise EventPolicySearchError("policy-axis generation requires at least one axis")
    if len({x.axis_id for x in axes}) != len(axes):
        raise EventPolicySearchError("policy axis IDs must be unique")
    if isinstance(max_variants,bool) or not isinstance(max_variants,int) or max_variants<1:
        raise EventPolicySearchError("max_variants must be a positive integer")
    count=1
    for axis in axes:
        count *= len(axis.choices)
        if count > max_variants:
            raise EventPolicySearchError(f"policy Cartesian product {count} exceeds max_variants={max_variants}")
    out=[]
    for combo in product(*(axis.choices for axis in axes)):
        ids=[str(x[0]) for x in combo]
        decisions={axis.axis_id: deepcopy(value) for axis,(_,value) in zip(axes,combo)}
        out.append(CampaignPolicyVariant(f"{policy_prefix}__"+"__".join(ids),decisions))
    return tuple(out)




@dataclass(frozen=True, slots=True)
class IsolatedPolicyTask:
    task_id: str
    payload: Any

    def __post_init__(self):
        if not isinstance(self.task_id, str) or not self.task_id.strip():
            raise EventPolicySearchError("isolated policy task_id must be nonblank")


@dataclass(frozen=True, slots=True)
class IsolatedPolicyBatchResult:
    status: str
    task_count: int
    worker_count: int
    rows: tuple[dict[str, Any], ...]
    boundary: str = "FRESH_PROCESS_PER_TASK_GROUP_NO_SHARED_MUTABLE_EVALUATOR_STATE"

    def to_dict(self) -> dict[str, Any]:
        out=asdict(self)
        out["fingerprint"]="isolatedpolicy-"+sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out


class IsolatedPolicyBatchExecutor:
    """Evaluate expensive independent policy tails in isolated worker processes.

    The worker callback must be process-picklable and must return a mapping.  This
    layer owns only deterministic dispatch/result ordering and fail-closed error
    propagation.  It does not merge or approximate campaign state, and it never
    shares mutable Shared/Macro/Force runtime objects across policy tasks.
    """

    STATUS="ISOLATED_PROCESS_POLICY_BATCH"

    def __init__(self, max_workers: int | None = None):
        if max_workers is not None and (isinstance(max_workers,bool) or not isinstance(max_workers,int) or max_workers<1):
            raise EventPolicySearchError("max_workers must be a positive integer or None")
        self.max_workers=max_workers

    def evaluate(self, tasks: Sequence[IsolatedPolicyTask], worker: Callable[[Any], Mapping[str, Any]]) -> IsolatedPolicyBatchResult:
        tasks=tuple(tasks)
        if not tasks:
            raise EventPolicySearchError("isolated policy batch requires at least one task")
        ids=[x.task_id for x in tasks]
        if len(ids)!=len(set(ids)):
            raise EventPolicySearchError("isolated policy task IDs must be unique")
        workers=min(len(tasks), self.max_workers or len(tasks))
        rows=[]
        try:
            with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as pool:
                futures={pool.submit(worker, task.payload):task for task in tasks}
                for fut in as_completed(futures):
                    task=futures[fut]
                    try:
                        raw=fut.result()
                    except Exception as exc:
                        raise EventPolicySearchError(f"isolated policy task {task.task_id!r} failed: {exc}") from exc
                    if not isinstance(raw, Mapping):
                        raise EventPolicySearchError(f"isolated policy task {task.task_id!r} must return a mapping")
                    rows.append({"task_id":task.task_id,"result":deepcopy(dict(raw))})
        except EventPolicySearchError:
            raise
        except Exception as exc:
            raise EventPolicySearchError(f"isolated policy batch failed: {exc}") from exc
        rows.sort(key=lambda x:x["task_id"])
        return IsolatedPolicyBatchResult(self.STATUS,len(tasks),workers,tuple(rows))


@dataclass(frozen=True, slots=True)
class EventPolicySearchResult:
    status: str
    version: str
    policy_count: int
    evaluated_count: int
    metrics: tuple[dict[str, Any], ...]
    rows: tuple[dict[str, Any], ...]
    pareto_frontier: tuple[dict[str, Any], ...]
    boundary: str = EVENT_POLICY_SEARCH_BOUNDARY

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["fingerprint"] = "eventpolicy-" + sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out


class BoundedCampaignEventPolicySearchEngine:
    def __init__(self, metrics: Sequence[RobustMetric]):
        self.metrics = tuple(metrics)
        if not self.metrics:
            raise EventPolicySearchError("event policy search requires at least one metric")
        ids = [x.metric_id for x in self.metrics]
        if len(ids) != len(set(ids)):
            raise EventPolicySearchError("event policy search metric IDs must be unique")

    @staticmethod
    def _metric_value(result: Mapping[str, Any], metric: RobustMetric) -> float:
        path = metric.source_key or metric.metric_id
        try:
            value = get_path(result, path)
        except CampaignModelError as exc:
            raise EventPolicySearchError(f"metric {metric.metric_id!r} cannot read path {path!r}") from exc
        out = _finite(value, f"metric {metric.metric_id}")
        if metric.precision is not None:
            out = round(out, int(metric.precision))
        return out

    @staticmethod
    def _dominates(a: Mapping[str, float], b: Mapping[str, float], metrics: Sequence[RobustMetric]) -> bool:
        strict = False
        for m in metrics:
            av = float(a[m.metric_id]); bv = float(b[m.metric_id])
            if m.direction == "maximize":
                if av < bv: return False
                strict = strict or av > bv
            else:
                if av > bv: return False
                strict = strict or av < bv
        return strict

    def search(
        self,
        variants: Sequence[CampaignPolicyVariant],
        evaluator: Callable[[CampaignPolicyVariant], Mapping[str, Any]],
    ) -> EventPolicySearchResult:
        variants = tuple(variants)
        if not variants:
            raise EventPolicySearchError("event policy search requires at least one policy variant")
        ids = [x.policy_id for x in variants]
        if len(ids) != len(set(ids)):
            raise EventPolicySearchError("policy IDs must be unique")

        rows = []
        for variant in sorted(variants, key=lambda x: x.policy_id):
            raw = evaluator(variant)
            if not isinstance(raw, Mapping):
                raise EventPolicySearchError(f"{variant.policy_id}: evaluator must return a mapping")
            result = deepcopy(dict(raw))
            metric_values = {m.metric_id: self._metric_value(result, m) for m in self.metrics}
            rows.append({
                "policy_id": variant.policy_id,
                "decisions": deepcopy(dict(variant.decisions)),
                "note": variant.note,
                "metrics": metric_values,
                "result": result,
            })

        frontier = []
        for row in rows:
            dominators = [x for x in rows if x is not row and self._dominates(x["metrics"], row["metrics"], self.metrics)]
            if not dominators:
                frontier.append(deepcopy(row))
            else:
                row["dominated_by"] = tuple(sorted(x["policy_id"] for x in dominators))

        return EventPolicySearchResult(
            EVENT_POLICY_SEARCH_STATUS, EVENT_POLICY_SEARCH_VERSION,
            len(variants), len(rows), tuple(asdict(x) for x in self.metrics),
            tuple(deepcopy(rows)), tuple(frontier),
        )

