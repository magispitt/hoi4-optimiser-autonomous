

from __future__ import annotations

"""Factorized source-generated strategic -> research/capital continuation search.

v0.40 deliberately does not duplicate HOI4 political, research, construction,
production, training, or combat arithmetic.  It owns only the search product:
source-generated strategic prefixes are evaluated once, then each retained
strategic state is paired with a bounded downstream continuation callback.  The
callback may run Research Timeline plus the rolling-capital engine under the
strategic state's dated CountryState/economic-event schedule.
"""

from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import date
from hashlib import sha256
from typing import Any, Callable, Mapping, Sequence

from .fixed_budget import RobustMetric, robust_pareto
from .model import CampaignModelError, Plan, canonical_json
from .search import (
    GeneratedSearchAction,
    LegalActionGenerator,
    SearchCandidate,
    SearchPolicy,
    StrategicScreenEvaluator,
    _append_action,
    _candidate_future_signature,
)

STRATEGIC_CAPITAL_VERSION = "0.1.0"
STRATEGIC_CAPITAL_STATUS = "FACTORIZED_SOURCE_STRATEGIC_X_BOUNDED_RESEARCH_ROLLING_CAPITAL_SEARCH"
STRATEGIC_CAPITAL_BOUNDARY = (
    "SEARCH_OPTIMALITY_CONDITIONAL_ON_SOURCE_ACTION_ALLOWLIST_DEPTH_HORIZON_RESEARCH_CAPITAL_CONTINUATIONS_AND_SCENARIOS"
)


class StrategicCapitalError(CampaignModelError):
    pass


@dataclass(frozen=True, slots=True)
class StrategicCapitalNode:
    node_id: str
    continuation_id: str
    plan: Plan
    decision_date: date
    depth: int
    search_action_ids: tuple[str, ...]
    search_generator_ids: tuple[str, ...]
    future_signature: str
    robust_metrics: tuple[tuple[str, float], ...]
    continuation_row: Mapping[str, Any]
    strategic_evaluation_fingerprint: str

    @property
    def metric_map(self) -> dict[str, float]:
        return dict(self.robust_metrics)

    def to_dict(self, *, include_continuation_row: bool = True) -> dict[str, Any]:
        out = {
            "node_id": self.node_id,
            "continuation_id": self.continuation_id,
            "plan_id": self.plan.plan_id,
            "plan_fingerprint": self.plan.fingerprint,
            "decision_date": self.decision_date.isoformat(),
            "depth": self.depth,
            "search_action_ids": list(self.search_action_ids),
            "search_generator_ids": list(self.search_generator_ids),
            "future_signature": self.future_signature,
            "robust_metrics": dict(self.robust_metrics),
            "strategic_evaluation_fingerprint": self.strategic_evaluation_fingerprint,
        }
        if include_continuation_row:
            out["continuation_row"] = deepcopy(dict(self.continuation_row))
        return out


@dataclass(frozen=True, slots=True)
class StrategicCapitalDepthAudit:
    depth: int
    strategic_parents: int
    generated_actions: int
    evaluated_strategic_children: int
    illegal_strategic_children: int
    downstream_evaluations: int
    safe_intermediate_nodes: int
    archive_nodes: int


@dataclass(frozen=True, slots=True)
class StrategicCapitalSearchResult:
    status: str
    version: str
    metrics: tuple[dict[str, Any], ...]
    continuation_ids: tuple[str, ...]
    frontier: tuple[StrategicCapitalNode, ...]
    archive: tuple[StrategicCapitalNode, ...]
    depth_audit: tuple[StrategicCapitalDepthAudit, ...]
    strategic_expansions: int
    downstream_evaluations: int
    cache_hits: int
    completeness: str
    boundaries: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        out = {
            "status": self.status,
            "version": self.version,
            "metrics": list(self.metrics),
            "continuation_ids": list(self.continuation_ids),
            "frontier": [x.to_dict() for x in self.frontier],
            "archive": [x.to_dict(include_continuation_row=False) for x in self.archive],
            "depth_audit": [asdict(x) for x in self.depth_audit],
            "strategic_expansions": self.strategic_expansions,
            "downstream_evaluations": self.downstream_evaluations,
            "cache_hits": self.cache_hits,
            "completeness": self.completeness,
            "boundaries": list(self.boundaries),
        }
        out["fingerprint"] = "stratcapital-" + sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out


class StrategicResearchCapitalSearchEngine:
    """Generate strategic actions and value them through arbitrary exact continuations.

    ``downstream_evaluator`` is the ownership boundary.  It receives the source-
    evaluated strategic plan/result plus one bounded continuation ID and returns
    a mapping containing ``robust_metrics``.  In v0.40 the authoritative UK
    acceptance uses that callback to run Research Timeline and the exact rolling-
    capital Macro/Force continuation through war entry.

    Strategic and downstream caches are factorized.  Intermediate dominance is
    permitted only inside an exact future-strategic-signature + continuation
    bucket; different future legal actions are never compared away.
    """

    def __init__(self, shared, metrics: Sequence[RobustMetric], *, screen_evaluator=None, action_generator_factory=None):
        self.shared = shared
        self.metrics = tuple(metrics)
        if not self.metrics:
            raise StrategicCapitalError("at least one RobustMetric is required")
        self.screen = screen_evaluator or StrategicScreenEvaluator(shared)
        self._action_generator_factory = action_generator_factory
        self._strategic_cache: dict[str, Any] = {}
        self._downstream_cache: dict[tuple[str, str], Mapping[str, Any] | Exception] = {}
        self.cache_hits = 0

    def _screen_candidate(self, plan: Plan, *, decision_date: date, depth: int, action_ids: Sequence[str], generator_ids: Sequence[str]) -> SearchCandidate:
        if decision_date < plan.scenario.start_date or decision_date > plan.scenario.end_date:
            raise StrategicCapitalError("decision date is outside scenario horizon")
        hit = self._strategic_cache.get(plan.fingerprint)
        if hit is None:
            hit = self.screen.evaluate(plan)
            self._strategic_cache[plan.fingerprint] = hit
        else:
            self.cache_hits += 1
        sig = _candidate_future_signature((("base", hit),), decision_date, generator_ids)
        cid = "strategic-" + sha256(canonical_json({
            "plan": plan.fingerprint,
            "date": decision_date.isoformat(),
            "generators": list(generator_ids),
        }).encode()).hexdigest()[:20]
        return SearchCandidate(cid, plan, decision_date, tuple(action_ids), tuple(generator_ids), (("base", hit),), (), (), sig, True, depth)

    def _evaluate_downstream(self, candidate: SearchCandidate, continuation_id: str, downstream_evaluator: Callable[[Plan, Mapping[str, Any], str], Mapping[str, Any]]) -> StrategicCapitalNode:
        key = (candidate.plan.fingerprint, str(continuation_id))
        cached = self._downstream_cache.get(key)
        if cached is None:
            sr = candidate.evaluations[0][1].strategic_result
            if not isinstance(sr, Mapping):
                raise StrategicCapitalError("strategic screen did not return strategic_result")
            try:
                row = downstream_evaluator(candidate.plan, sr, str(continuation_id))
                if not isinstance(row, Mapping):
                    raise StrategicCapitalError("downstream_evaluator must return a mapping")
                cached = deepcopy(dict(row))
                self._downstream_cache[key] = cached
            except Exception as exc:
                self._downstream_cache[key] = exc
                raise
        elif isinstance(cached, Exception):
            self.cache_hits += 1
            raise cached
        else:
            self.cache_hits += 1
        row = deepcopy(dict(cached))
        robust = row.get("robust_metrics")
        if not isinstance(robust, Mapping):
            raise StrategicCapitalError("downstream row lacks robust_metrics")
        values = []
        for metric in self.metrics:
            if metric.metric_id not in robust:
                raise StrategicCapitalError(f"downstream row lacks metric {metric.metric_id!r}")
            values.append((metric.metric_id, float(robust[metric.metric_id])))
        nid = "stratcapital-" + sha256(canonical_json({
            "plan": candidate.plan.fingerprint,
            "continuation": str(continuation_id),
            "date": candidate.decision_date.isoformat(),
            "generators": list(candidate.search_generator_ids),
        }).encode()).hexdigest()[:20]
        return StrategicCapitalNode(
            nid, str(continuation_id), candidate.plan, candidate.decision_date, candidate.depth,
            candidate.search_action_ids, candidate.search_generator_ids,
            candidate.future_signature + "|continuation=" + str(continuation_id),
            tuple(values), row, candidate.evaluations[0][1].fingerprint,
        )

    def _safe_nodes(self, nodes: Sequence[StrategicCapitalNode]) -> tuple[StrategicCapitalNode, ...]:
        by_key: dict[tuple[str, str], list[StrategicCapitalNode]] = {}
        for n in nodes:
            by_key.setdefault((n.future_signature, n.continuation_id), []).append(n)
        out: list[StrategicCapitalNode] = []
        for key in sorted(by_key):
            group = by_key[key]
            rows = [{"node_id": n.node_id, **n.metric_map} for n in group]
            lookup = {n.node_id: n for n in group}
            out.extend(lookup[str(x["node_id"])] for x in robust_pareto(rows, self.metrics))
        return tuple(sorted(out, key=lambda x: (x.plan.fingerprint, x.continuation_id, x.node_id)))

    def _global_frontier(self, nodes: Sequence[StrategicCapitalNode]) -> tuple[StrategicCapitalNode, ...]:
        rows = [{"node_id": n.node_id, **n.metric_map} for n in nodes]
        lookup = {n.node_id: n for n in nodes}
        return tuple(sorted((lookup[str(x["node_id"])] for x in robust_pareto(rows, self.metrics)), key=lambda n: (n.depth, n.plan.fingerprint, n.continuation_id)))

    def run(self, *, base_plan: Plan, policy: SearchPolicy, continuation_ids: Sequence[str], downstream_evaluator: Callable[[Plan, Mapping[str, Any], str], Mapping[str, Any]], evaluate_from_depth: int = 0) -> StrategicCapitalSearchResult:
        continuations = tuple(map(str, continuation_ids))
        if isinstance(evaluate_from_depth, bool) or not isinstance(evaluate_from_depth, int) or evaluate_from_depth < 0 or evaluate_from_depth > policy.max_depth:
            raise StrategicCapitalError("evaluate_from_depth must be an integer within 0..policy.max_depth")
        if not continuations or len(set(continuations)) != len(continuations):
            raise StrategicCapitalError("continuation_ids must be unique and nonempty")
        generator = self._action_generator_factory(policy) if self._action_generator_factory is not None else LegalActionGenerator(self.screen.engine, policy)
        root = self._screen_candidate(base_plan, decision_date=base_plan.scenario.start_date, depth=0, action_ids=(), generator_ids=())
        archive: list[StrategicCapitalNode] = []
        downstream_evals = 0
        strategic_frontier = {root.plan.fingerprint: root}
        if evaluate_from_depth == 0:
            for cid in continuations:
                archive.append(self._evaluate_downstream(root, cid, downstream_evaluator)); downstream_evals += 1
        audits: list[StrategicCapitalDepthAudit] = []
        expansions = 0
        completeness = "COMPLETE_WITHIN_DECLARED_BOUNDS"
        for depth in range(1, policy.max_depth + 1):
            parent_count = len(strategic_frontier)
            child_candidates: dict[str, SearchCandidate] = {}
            generated = illegal = 0
            stop = False
            for parent in sorted(strategic_frontier.values(), key=lambda x: x.plan.fingerprint):
                for opt in generator.generate(parent):
                    generated += 1
                    if expansions >= policy.max_expansions:
                        completeness = "INCOMPLETE_MAX_EXPANSIONS_REACHED"; stop = True; break
                    expansions += 1
                    try:
                        child_plan = _append_action(parent.plan, opt, f"{depth:02d}-{opt.generator_id.replace(':','-')}")
                        child = self._screen_candidate(child_plan, decision_date=opt.next_decision_date, depth=depth,
                            action_ids=(*parent.search_action_ids, opt.action.action_id), generator_ids=(*parent.search_generator_ids, opt.generator_id))
                    except Exception:
                        illegal += 1; continue
                    child_candidates[child.plan.fingerprint] = child
                if stop:
                    break
            if not child_candidates:
                audits.append(StrategicCapitalDepthAudit(depth, parent_count, generated, 0, illegal, 0, 0, len(archive)))
                break
            nodes: list[StrategicCapitalNode] = []
            if depth >= evaluate_from_depth:
                for child in child_candidates.values():
                    for cid in continuations:
                        try:
                            node = self._evaluate_downstream(child, cid, downstream_evaluator)
                        except Exception:
                            illegal += 1; continue
                        nodes.append(node); downstream_evals += 1
                safe = self._safe_nodes(nodes)
                archive.extend(nodes)
                surviving_plan_ids = {n.plan.fingerprint for n in safe}
                strategic_frontier = {pid: child_candidates[pid] for pid in surviving_plan_ids if pid in child_candidates}
            else:
                safe = ()
                strategic_frontier = dict(child_candidates)
            audits.append(StrategicCapitalDepthAudit(depth, parent_count, generated, len(child_candidates), illegal, len(nodes), len(safe), len(archive)))
            if policy.max_frontier is not None and len(strategic_frontier) > policy.max_frontier:
                completeness = "INCOMPLETE_FRONTIER_CAP_WOULD_DISCARD_NONDOMINATED_STATES"; break
            if stop:
                break
        frontier = self._global_frontier(archive) if archive else ()
        boundaries = (
            STRATEGIC_CAPITAL_BOUNDARY,
            "STRATEGIC_ACTIONS_ARE_SOURCE_GENERATED_AND_FAIL_CLOSED_ON_UNPROVABLE_GATES_UNLESS_EXPLICITLY_ALLOWED",
            "DOWNSTREAM_RESEARCH_CAPITAL_ARITHMETIC_REMAINS_OWNED_BY_SHARED_RESEARCH_MACRO_FORCE_COMPONENTS",
            "STRATEGIC_PREFIX_AND_DOWNSTREAM_CONTINUATION_CACHES_ARE_FACTORIZED_BY_EXACT_PLAN_FINGERPRINT",
            "NO_WEIGHTED_MILITARY_POWER_SCALAR_PARETO_ONLY",
        )
        return StrategicCapitalSearchResult(
            STRATEGIC_CAPITAL_STATUS, STRATEGIC_CAPITAL_VERSION, tuple(asdict(x) for x in self.metrics), continuations,
            frontier, tuple(archive), tuple(audits), expansions, downstream_evals, self.cache_hits, completeness, boundaries,
        )

