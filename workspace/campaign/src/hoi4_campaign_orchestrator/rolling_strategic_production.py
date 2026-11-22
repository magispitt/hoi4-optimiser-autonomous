

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import date
from hashlib import sha256
from typing import Any, Callable, Mapping, Sequence

from .fixed_budget import RobustMetric, robust_pareto
from .model import CampaignModelError, Plan, canonical_json, parse_date
from .search import (
    GeneratedSearchAction,
    LegalActionGenerator,
    SearchCandidate,
    SearchPolicy,
    StrategicScreenEvaluator,
    _append_action,
    _candidate_future_signature,
)
from .strategic_production import (
    StrategicResearchProductionProgram,
    StrategicResearchProductionSearchEngine,
)

ROLLING_STRATEGIC_PRODUCTION_VERSION = "0.1.0"
ROLLING_STRATEGIC_PRODUCTION_STATUS = "SOURCE_GENERATED_ROLLING_STRATEGIC_RESEARCH_PRODUCTION_SEARCH"
ROLLING_STRATEGIC_PRODUCTION_BOUNDARY = (
    "SEARCH_OPTIMALITY_CONDITIONAL_ON_SOURCE_ACTION_ALLOWLIST_DEPTH_HORIZON_CONTINUATIONS_AND_SCENARIOS"
)


class RollingStrategicProductionError(CampaignModelError):
    pass


def _node_id(plan: Plan, continuation_id: str, decision_date: date, generator_ids: Sequence[str]) -> str:
    raw = {
        "plan": plan.fingerprint,
        "continuation_id": continuation_id,
        "decision_date": decision_date.isoformat(),
        "generator_ids": list(generator_ids),
    }
    return "rollstrat-" + sha256(canonical_json(raw).encode()).hexdigest()[:20]


@dataclass(frozen=True, slots=True)
class RollingStrategicProductionNode:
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

    def metric_row(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "continuation_id": self.continuation_id,
            "future_signature": self.future_signature,
            **self.metric_map,
        }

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
class RollingStrategicDepthAudit:
    depth: int
    strategic_parents: int
    generated_actions: int
    evaluated_strategic_children: int
    illegal_strategic_children: int
    continuation_evaluations: int
    safe_intermediate_nodes: int
    archive_nodes: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class RollingStrategicProductionSearchResult:
    status: str
    version: str
    metrics: tuple[dict[str, Any], ...]
    continuation_ids: tuple[str, ...]
    scenario_ids: tuple[str, ...]
    frontier: tuple[RollingStrategicProductionNode, ...]
    archive: tuple[RollingStrategicProductionNode, ...]
    depth_audit: tuple[RollingStrategicDepthAudit, ...]
    strategic_expansions: int
    continuation_evaluations: int
    cache_hits: int
    completeness: str
    boundaries: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        out = {
            "status": self.status,
            "version": self.version,
            "metrics": list(self.metrics),
            "continuation_ids": list(self.continuation_ids),
            "scenario_ids": list(self.scenario_ids),
            "frontier": [x.to_dict() for x in self.frontier],
            "archive": [x.to_dict(include_continuation_row=False) for x in self.archive],
            "depth_audit": [x.to_dict() for x in self.depth_audit],
            "strategic_expansions": self.strategic_expansions,
            "continuation_evaluations": self.continuation_evaluations,
            "cache_hits": self.cache_hits,
            "completeness": self.completeness,
            "boundaries": list(self.boundaries),
        }
        out["fingerprint"] = "rollstratprod-" + sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out


class RollingStrategicResearchProductionSearchEngine:
    """Generate strategic actions one decision at a time and value each state downstream.

    Strategic action legality comes from :class:`LegalActionGenerator` and
    :class:`StrategicTransitionEngine`.  Research, production, force deployment,
    and specialist valuation remain owned by v0.30's
    :class:`StrategicResearchProductionSearchEngine` and its callbacks.

    Every retained strategic node is paired with each declared continuation
    family.  Intermediate Pareto dominance is permitted only inside an exact
    ``(future strategic signature, continuation family)`` bucket.  This avoids
    discarding a currently weaker node that has different future legal actions.
    """

    def __init__(self, shared, metrics: Sequence[RobustMetric], *, screen_evaluator=None, action_generator_factory=None):
        self.shared = shared
        self.metrics = tuple(metrics)
        if not self.metrics:
            raise RollingStrategicProductionError("at least one RobustMetric is required")
        self.screen = screen_evaluator or StrategicScreenEvaluator(shared)
        self._action_generator_factory = action_generator_factory
        self._strategic_cache: dict[str, Any] = {}
        self._continuation_cache: dict[tuple[str, str], Mapping[str, Any] | Exception] = {}
        self.cache_hits = 0

    def _screen_candidate(
        self,
        plan: Plan,
        *,
        decision_date: date,
        depth: int,
        action_ids: Sequence[str],
        generator_ids: Sequence[str],
    ) -> SearchCandidate:
        if decision_date < plan.scenario.start_date or decision_date > plan.scenario.end_date:
            raise RollingStrategicProductionError("decision date is outside scenario horizon")
        hit = self._strategic_cache.get(plan.fingerprint)
        if hit is None:
            hit = self.screen.evaluate(plan)
            self._strategic_cache[plan.fingerprint] = hit
        else:
            self.cache_hits += 1
        sig = _candidate_future_signature((("base", hit),), decision_date, generator_ids)
        cid = "strategic-" + sha256(
            canonical_json({"plan": plan.fingerprint, "date": decision_date.isoformat(), "generators": list(generator_ids)}).encode()
        ).hexdigest()[:20]
        return SearchCandidate(
            cid, plan, decision_date, tuple(action_ids), tuple(generator_ids), (("base", hit),),
            (), (), sig, True, depth,
        )

    def _evaluate_continuation(
        self,
        strategic_candidate: SearchCandidate,
        continuation_id: str,
        *,
        scenario_ids: Sequence[str],
        program_factory: Callable[[Plan, Mapping[str, Any], str], StrategicResearchProductionProgram],
        strategic_runner: Callable[[StrategicResearchProductionProgram], Mapping[str, Any]],
        research_runner: Callable[[StrategicResearchProductionProgram, Mapping[str, Any]], Mapping[str, Any]],
        production_builder: Callable[..., Any],
        macro_runner: Callable[..., Mapping[str, Any]],
        force_runner: Callable[..., Mapping[str, Any]],
        evaluator: Callable[..., Mapping[str, Any]],
    ) -> RollingStrategicProductionNode:
        key = (strategic_candidate.plan.fingerprint, str(continuation_id))
        cached = self._continuation_cache.get(key)
        if cached is None:
            sr = strategic_candidate.evaluations[0][1].strategic_result
            if not isinstance(sr, Mapping):
                raise RollingStrategicProductionError("strategic screen did not return strategic_result")
            program = program_factory(strategic_candidate.plan, sr, str(continuation_id))
            if not isinstance(program, StrategicResearchProductionProgram):
                raise RollingStrategicProductionError("program_factory must return StrategicResearchProductionProgram")
            if program.strategic_plan.fingerprint != strategic_candidate.plan.fingerprint:
                raise RollingStrategicProductionError("program_factory must preserve the searched strategic plan")
            try:
                result = StrategicResearchProductionSearchEngine(self.metrics).run(
                    programs=(program,), scenario_ids=tuple(map(str, scenario_ids)),
                    strategic_runner=strategic_runner, research_runner=research_runner,
                    production_builder=production_builder, macro_runner=macro_runner,
                    force_runner=force_runner, evaluator=evaluator,
                )
                if len(result.rows) != 1:
                    raise RollingStrategicProductionError("single continuation evaluation returned !=1 row")
                cached = deepcopy(dict(result.rows[0]))
                self._continuation_cache[key] = cached
            except Exception as exc:
                self._continuation_cache[key] = exc
                raise
        elif isinstance(cached, Exception):
            self.cache_hits += 1
            raise cached
        else:
            self.cache_hits += 1
        row = deepcopy(dict(cached))
        robust = row.get("robust_metrics")
        if not isinstance(robust, Mapping):
            raise RollingStrategicProductionError("continuation row lacks robust_metrics")
        values=[]
        for metric in self.metrics:
            if metric.metric_id not in robust:
                raise RollingStrategicProductionError(f"continuation row lacks metric {metric.metric_id!r}")
            values.append((metric.metric_id, float(robust[metric.metric_id])))
        future = strategic_candidate.future_signature + "|continuation=" + str(continuation_id)
        return RollingStrategicProductionNode(
            _node_id(strategic_candidate.plan, str(continuation_id), strategic_candidate.decision_date, strategic_candidate.search_generator_ids),
            str(continuation_id), strategic_candidate.plan, strategic_candidate.decision_date,
            strategic_candidate.depth, strategic_candidate.search_action_ids,
            strategic_candidate.search_generator_ids, future, tuple(values), row,
            strategic_candidate.evaluations[0][1].fingerprint,
        )

    def _safe_nodes(self, nodes: Sequence[RollingStrategicProductionNode]) -> tuple[RollingStrategicProductionNode, ...]:
        by_key: dict[tuple[str, str], list[RollingStrategicProductionNode]] = {}
        for n in nodes:
            by_key.setdefault((n.future_signature, n.continuation_id), []).append(n)
        out=[]
        for key in sorted(by_key):
            group=by_key[key]
            rows=[]
            lookup={}
            for n in group:
                mr={"node_id":n.node_id, **n.metric_map}
                rows.append(mr); lookup[n.node_id]=n
            keep=robust_pareto(rows,self.metrics)
            out.extend(lookup[str(x["node_id"])] for x in keep)
        return tuple(sorted(out,key=lambda x:(x.plan.fingerprint,x.continuation_id,x.node_id)))

    def _global_frontier(self, nodes: Sequence[RollingStrategicProductionNode]) -> tuple[RollingStrategicProductionNode, ...]:
        rows=[]; lookup={}
        for n in nodes:
            mr={"node_id":n.node_id, **n.metric_map}; rows.append(mr); lookup[n.node_id]=n
        keep=robust_pareto(rows,self.metrics)
        return tuple(sorted((lookup[str(x["node_id"])] for x in keep), key=lambda n:(n.depth,n.plan.fingerprint,n.continuation_id)))

    def run(
        self,
        *,
        base_plan: Plan,
        policy: SearchPolicy,
        continuation_ids: Sequence[str],
        scenario_ids: Sequence[str],
        program_factory: Callable[[Plan, Mapping[str, Any], str], StrategicResearchProductionProgram],
        strategic_runner: Callable[[StrategicResearchProductionProgram], Mapping[str, Any]],
        research_runner: Callable[[StrategicResearchProductionProgram, Mapping[str, Any]], Mapping[str, Any]],
        production_builder: Callable[..., Any],
        macro_runner: Callable[..., Mapping[str, Any]],
        force_runner: Callable[..., Mapping[str, Any]],
        evaluator: Callable[..., Mapping[str, Any]],
    ) -> RollingStrategicProductionSearchResult:
        continuations=tuple(map(str,continuation_ids)); scenarios=tuple(map(str,scenario_ids))
        if not continuations or len(set(continuations)) != len(continuations):
            raise RollingStrategicProductionError("continuation_ids must be unique and nonempty")
        if not scenarios or len(set(scenarios)) != len(scenarios):
            raise RollingStrategicProductionError("scenario_ids must be unique and nonempty")
        generator=self._action_generator_factory(policy) if self._action_generator_factory is not None else LegalActionGenerator(self.screen.engine,policy)
        root=self._screen_candidate(base_plan,decision_date=base_plan.scenario.start_date,depth=0,action_ids=(),generator_ids=())
        continuation_evals=0
        root_nodes=[]
        for cid in continuations:
            root_nodes.append(self._evaluate_continuation(root,cid,scenario_ids=scenarios,program_factory=program_factory,
                strategic_runner=strategic_runner,research_runner=research_runner,production_builder=production_builder,
                macro_runner=macro_runner,force_runner=force_runner,evaluator=evaluator)); continuation_evals+=1
        frontier_nodes=self._safe_nodes(root_nodes)
        archive=list(root_nodes)
        audits=[]; expansions=0; completeness="COMPLETE_WITHIN_DECLARED_BOUNDS"
        strategic_frontier={root.plan.fingerprint:root}
        for depth in range(1,policy.max_depth+1):
            parent_count=len(strategic_frontier)
            child_candidates={}; generated=0; illegal=0
            stop=False
            for parent in sorted(strategic_frontier.values(),key=lambda x:x.plan.fingerprint):
                for opt in generator.generate(parent):
                    generated+=1
                    if expansions>=policy.max_expansions:
                        completeness="INCOMPLETE_MAX_EXPANSIONS_REACHED"; stop=True; break
                    expansions+=1
                    try:
                        child_plan=_append_action(parent.plan,opt,f"{depth:02d}-{opt.generator_id.replace(':','-')}")
                        child=self._screen_candidate(child_plan,decision_date=opt.next_decision_date,depth=depth,
                            action_ids=(*parent.search_action_ids,opt.action.action_id),generator_ids=(*parent.search_generator_ids,opt.generator_id))
                    except Exception:
                        illegal+=1; continue
                    child_candidates[child.plan.fingerprint]=child
                if stop: break
            if not child_candidates:
                audits.append(RollingStrategicDepthAudit(depth,parent_count,generated,0,illegal,0,0,len(archive)))
                break
            nodes=[]
            for child in child_candidates.values():
                for cid in continuations:
                    try:
                        node=self._evaluate_continuation(child,cid,scenario_ids=scenarios,program_factory=program_factory,
                            strategic_runner=strategic_runner,research_runner=research_runner,production_builder=production_builder,
                            macro_runner=macro_runner,force_runner=force_runner,evaluator=evaluator)
                    except Exception:
                        illegal+=1; continue
                    nodes.append(node); continuation_evals+=1
            safe=self._safe_nodes(nodes)
            archive.extend(nodes)
            surviving_plan_ids={n.plan.fingerprint for n in safe}
            strategic_frontier={pid:child_candidates[pid] for pid in surviving_plan_ids if pid in child_candidates}
            audits.append(RollingStrategicDepthAudit(depth,parent_count,generated,len(child_candidates),illegal,len(nodes),len(safe),len(archive)))
            if policy.max_frontier is not None and len(strategic_frontier)>policy.max_frontier:
                completeness="INCOMPLETE_FRONTIER_CAP_WOULD_DISCARD_NONDOMINATED_STATES"; break
            if stop: break
        frontier=self._global_frontier(archive)
        boundaries=(
            ROLLING_STRATEGIC_PRODUCTION_BOUNDARY,
            "SOURCE_GENERATED_FOCUS_LAW_ADVISOR_DECISION_ACTIONS_ARE_FAIL_CLOSED_ON_UNPROVABLE_GATES_UNLESS_EXPLICITLY_ALLOWED",
            "WAIT_ACTIONS_ADVANCE_STRATEGIC_CHRONOLOGY_WITHOUT_STATE_MUTATION",
            "INTERMEDIATE_DOMINANCE_REQUIRES_IDENTICAL_FUTURE_STRATEGIC_SIGNATURE_AND_CONTINUATION_FAMILY",
            "NO_WEIGHTED_SCALAR_SCORE_PARETO_DOMINANCE_ONLY",
        )
        return RollingStrategicProductionSearchResult(
            ROLLING_STRATEGIC_PRODUCTION_STATUS,ROLLING_STRATEGIC_PRODUCTION_VERSION,
            tuple(asdict(x) for x in self.metrics),continuations,scenarios,frontier,tuple(archive),tuple(audits),
            expansions,continuation_evals,self.cache_hits,completeness,boundaries,
        )

