

from __future__ import annotations

from dataclasses import dataclass, field, asdict, replace
from datetime import date, timedelta
from copy import deepcopy
from hashlib import sha256
from typing import Any, Mapping, Sequence, Iterable
import json
import math

from .model import (
    CampaignAction, CampaignModelError, Plan, PlanEvaluation, Objective, CampaignSnapshot, BoundaryRecord,
    parse_date, canonical_json,
)
from .metrics import get_path
from .strategic import StrategicTransitionEngine, StrategicConditionEvaluator
from .progression import ProgressionTransitionEngine

SEARCH_VERSION = "0.12.0"
SEARCH_STATUS = "CANDIDATE_SPECIFIC_PRODUCTION_PORTFOLIO_PARETO_SEARCH"


class SearchError(CampaignModelError):
    pass


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SearchError(f"{name} must be numeric")
    out = float(value)
    if not math.isfinite(out):
        raise SearchError(f"{name} must be finite")
    return out


def _snapshot_at_or_before(ev: PlanEvaluation, at: date):
    hit = None
    for snap in ev.snapshots:
        d = parse_date(snap.date)
        if d <= at:
            hit = snap
        else:
            break
    if hit is None:
        raise SearchError(f"evaluation has no snapshot at or before {at.isoformat()}")
    return hit


def _objective_values(ev: PlanEvaluation) -> dict[str, float]:
    out: dict[str, float] = {}
    for row in ev.objective_results:
        if row.rule not in {"maximize", "minimize"}:
            continue
        out[row.item_id] = _finite(row.value, f"objective {row.item_id}")
    return out


def _objective_senses(plan: Plan) -> dict[str, str]:
    out = {o.objective_id: o.sense for o in plan.objectives if o.sense in {"maximize", "minimize"}}
    if not out:
        raise SearchError("search requires at least one numeric maximize/minimize Objective on the base plan")
    return out


@dataclass(frozen=True, slots=True)
class SearchMetric:
    metric_id: str
    path: str
    sense: str
    partial_default: float | None = None

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "SearchMetric":
        mid=str(raw.get("metric_id","")).strip(); path=str(raw.get("path","")).strip(); sense=str(raw.get("sense","")).strip()
        if not mid or not path or sense not in {"maximize","minimize"}:
            raise SearchError("search metric requires metric_id, path and sense maximize/minimize")
        pd=raw.get("partial_default")
        if pd is not None: pd=_finite(pd,f"search metric {mid} partial_default")
        return cls(mid,path,sense,pd)

    def to_dict(self): return asdict(self)


def _search_metric_root(ev: PlanEvaluation) -> dict[str, Any]:
    final = ev.snapshots[-1].to_dict() if ev.snapshots else {}
    econ_counts: dict[str,float] = {}
    for row in (ev.strategic_result or {}).get("economic_events",()) or ():
        bid=str(row.get("building_id", row.get("building", "unknown")))
        qty=float(row.get("delta", row.get("quantity", row.get("count", 0.0))) or 0.0)
        econ_counts[bid]=econ_counts.get(bid,0.0)+qty
    completed = {}
    for segment in ev.research_results:
        for row in segment.get("completed_research", ()) or ():
            tid=str(row.get("technology_id", ""))
            if tid:
                completed[tid]=1.0
    stockpiles={}
    line_ic_output_totals={}
    mio_ic_output_totals={}
    if ev.macro_result is not None:
        raw_stock=ev.macro_result.get("stockpiles", ()) or ()
        if isinstance(raw_stock, Mapping): stockpiles={str(k):float(v) for k,v in raw_stock.items()}
        else:
            for row in raw_stock:
                if isinstance(row,(list,tuple)) and len(row)==2: stockpiles[str(row[0])]=float(row[1])
                elif isinstance(row,Mapping): stockpiles[str(row.get("equipment_id",row.get("id")))]=float(row.get("quantity",row.get("value",0.0)) or 0.0)
        for day in ev.macro_result.get("history", ()) or ():
            for key, target in (("line_ic_output", line_ic_output_totals), ("mio_ic_output", mio_ic_output_totals)):
                raw=day.get(key, ()) or () if isinstance(day, Mapping) else ()
                items=raw.items() if isinstance(raw, Mapping) else raw
                for row in items:
                    if isinstance(row,(list,tuple)) and len(row)==2:
                        rid,val=row
                    elif isinstance(row,Mapping):
                        rid=row.get("line_id",row.get("mio_organization_id",row.get("id")))
                        val=row.get("ic_output",row.get("value",0.0))
                    else:
                        continue
                    if rid is not None:
                        target[str(rid)]=target.get(str(rid),0.0)+float(val or 0.0)
    return {
        "final": final,
        "research": {"segments": [dict(x) for x in ev.research_results]},
        "strategic": {} if ev.strategic_result is None else dict(ev.strategic_result),
        "macro": {} if ev.macro_result is None else dict(ev.macro_result),
        "progression": {} if ev.progression_result is None else dict(ev.progression_result),
        "specialist": {x.action_id: dict(x.result) for x in ev.specialist_results},
        "derived": {"economic_grants": econ_counts, "research_completed": completed, "research_completion_count": float(len(completed)), "stockpiles": stockpiles, "line_ic_output_totals": line_ic_output_totals, "mio_ic_output_totals": mio_ic_output_totals, "boundary_count": len(ev.boundaries)},
    }


def _search_metric_values(ev: PlanEvaluation, metrics: Sequence[SearchMetric]) -> dict[str,float]:
    root=_search_metric_root(ev); out={}
    for m in metrics:
        try:
            value=get_path(root,m.path)
        except CampaignModelError:
            if m.partial_default is not None:
                value=m.partial_default
            elif m.path.startswith("derived.economic_grants."):
                value=0.0
            else:
                raise
        out[m.metric_id]=_finite(value,f"search metric {m.metric_id}")
    return out


@dataclass(frozen=True, slots=True)
class RobustVariant:
    """A bounded scenario variant applied to every searched plan.

    Variants never mutate mechanics. They may override payload keys on named
    fixed/base actions and/or append explicit scenario actions. The same search
    choices must be legal in every variant for a robust candidate to survive.
    """

    variant_id: str
    action_payload_overrides: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    extra_actions: tuple[CampaignAction, ...] = ()
    note: str | None = None

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "RobustVariant":
        vid = str(raw.get("variant_id", "")).strip()
        if not vid:
            raise SearchError("robust variant_id must be nonblank")
        ovs = raw.get("action_payload_overrides", {}) or {}
        if not isinstance(ovs, Mapping):
            raise SearchError(f"{vid}: action_payload_overrides must be an object")
        norm = {}
        for aid, payload in ovs.items():
            if not isinstance(payload, Mapping):
                raise SearchError(f"{vid}: override for {aid} must be an object")
            norm[str(aid)] = dict(payload)
        extra = tuple(CampaignAction.from_dict(x) for x in (raw.get("extra_actions", ()) or ()))
        return cls(vid, norm, extra, None if raw.get("note") is None else str(raw.get("note")))

    def to_dict(self) -> dict[str, Any]:
        return {
            "variant_id": self.variant_id,
            "action_payload_overrides": {k: dict(v) for k, v in self.action_payload_overrides.items()},
            "extra_actions": [x.to_dict() for x in self.extra_actions],
            "note": self.note,
        }


@dataclass(frozen=True, slots=True)
class SearchActionTemplate:
    """Finite caller-supplied action option for combinatorial action families.

    This is deliberately the search boundary for production/construction
    allocations and other huge spaces. The template is still validated by the
    normal CampaignEvaluator after insertion; the search layer does not invent
    legality or arithmetic.
    """

    template_id: str
    kind: str
    payload: Mapping[str, Any]
    earliest_date: date | None = None
    latest_date: date | None = None
    advance_days: int = 0
    once: bool = True
    provenance: str = "bounded_search_template"
    choice_group: str | None = None
    requires_groups: tuple[str, ...] = ()
    bundle_actions: tuple[CampaignAction, ...] = ()

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "SearchActionTemplate":
        tid = str(raw.get("template_id", "")).strip()
        kind = str(raw.get("kind", "")).strip()
        if not tid or not kind:
            raise SearchError("search action template requires template_id and kind")
        payload = raw.get("payload", {}) or {}
        if not isinstance(payload, Mapping):
            raise SearchError(f"{tid}: payload must be an object")
        advance = int(raw.get("advance_days", 0) or 0)
        if advance < 0:
            raise SearchError(f"{tid}: advance_days must be nonnegative")
        bundle_raw = raw.get("actions", ()) or ()
        if isinstance(bundle_raw, (str, bytes)) or not isinstance(bundle_raw, Sequence):
            raise SearchError(f"{tid}: actions must be an array")
        bundle = tuple(CampaignAction.from_dict(x) for x in bundle_raw)
        if bundle and kind != "action_bundle":
            raise SearchError(f"{tid}: templates with actions[] must use kind=action_bundle")
        return cls(
            tid, kind, dict(payload),
            parse_date(raw["earliest_date"]) if raw.get("earliest_date") else None,
            parse_date(raw["latest_date"]) if raw.get("latest_date") else None,
            advance, bool(raw.get("once", True)), str(raw.get("provenance", "bounded_search_template")),
            None if raw.get("choice_group") is None else str(raw.get("choice_group")),
            tuple(map(str, raw.get("requires_groups", ()) or ())), bundle,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "template_id": self.template_id,
            "kind": self.kind,
            "payload": dict(self.payload),
            "earliest_date": None if self.earliest_date is None else self.earliest_date.isoformat(),
            "latest_date": None if self.latest_date is None else self.latest_date.isoformat(),
            "advance_days": self.advance_days,
            "once": self.once,
            "provenance": self.provenance,
            "choice_group": self.choice_group,
            "requires_groups": list(self.requires_groups),
            "actions": [x.to_dict() for x in self.bundle_actions],
        }


@dataclass(frozen=True, slots=True)
class SearchPolicy:
    max_depth: int = 4
    max_expansions: int = 1000
    max_frontier: int | None = None
    focus_sources: tuple[str, ...] = ()
    focus_ids: tuple[str, ...] = ()
    exclude_focus_ids: tuple[str, ...] = ()
    allow_unknown_focus_gates: bool = False
    include_focus_actions: bool = True
    action_templates: tuple[SearchActionTemplate, ...] = ()
    pareto_epsilon: float = 0.0
    require_all_variants_legal: bool = True
    required_choice_groups: tuple[str, ...] = ()
    compact_evaluations: bool = False
    include_law_actions: bool = False
    law_ids: tuple[str, ...] = ()
    include_advisor_actions: bool = False
    advisor_ids: tuple[str, ...] = ()
    include_decision_actions: bool = False
    decision_ids: tuple[str, ...] = ()
    allow_unknown_political_gates: bool = False
    political_advance_days: int = 0
    decision_advance_days: int = 0
    wait_days: tuple[int, ...] = ()
    include_mio_initialize_actions: bool = False
    include_mio_size_up_actions: bool = False
    mio_ids: tuple[str, ...] = ()
    progression_advance_days: int = 0

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any] | None) -> "SearchPolicy":
        raw = dict(raw or {})
        max_depth = int(raw.get("max_depth", 4))
        max_expansions = int(raw.get("max_expansions", 1000))
        if max_depth < 0 or max_expansions <= 0:
            raise SearchError("max_depth must be >=0 and max_expansions must be >0")
        mf = raw.get("max_frontier")
        if mf is not None:
            mf = int(mf)
            if mf <= 0:
                raise SearchError("max_frontier must be positive when supplied")
        eps = _finite(raw.get("pareto_epsilon", 0.0), "pareto_epsilon")
        if eps < 0:
            raise SearchError("pareto_epsilon must be nonnegative")
        political_advance_days=int(raw.get("political_advance_days",0) or 0)
        decision_advance_days=int(raw.get("decision_advance_days",0) or 0)
        progression_advance_days=int(raw.get("progression_advance_days",0) or 0)
        wait_days=tuple(sorted(set(int(x) for x in (raw.get("wait_days",()) or ()))))
        if political_advance_days < 0 or decision_advance_days < 0 or progression_advance_days < 0 or any(x <= 0 for x in wait_days):
            raise SearchError("political/decision/progression advance days must be nonnegative and wait_days must be positive")
        include_advisors=bool(raw.get("include_advisor_actions",False)); advisor_ids=tuple(map(str,raw.get("advisor_ids",()) or ()))
        include_decisions=bool(raw.get("include_decision_actions",False)); decision_ids=tuple(map(str,raw.get("decision_ids",()) or ()))
        include_mio_init=bool(raw.get("include_mio_initialize_actions",False)); include_mio_size=bool(raw.get("include_mio_size_up_actions",False)); mio_ids=tuple(map(str,raw.get("mio_ids",()) or ()))
        if include_advisors and not advisor_ids:
            raise SearchError("include_advisor_actions requires a bounded advisor_ids allowlist")
        if include_decisions and not decision_ids:
            raise SearchError("include_decision_actions requires a bounded decision_ids allowlist")
        if include_mio_size:
            raise SearchError("include_mio_size_up_actions is not released in v0.8: organic MIO income must be integrated chronologically before full-plan replay can spend earned funds")
        if include_mio_init and not mio_ids:
            raise SearchError("source MIO initialization search requires a bounded mio_ids allowlist")
        return cls(
            max_depth=max_depth,
            max_expansions=max_expansions,
            max_frontier=mf,
            focus_sources=tuple(map(str, raw.get("focus_sources", ()) or ())),
            focus_ids=tuple(map(str, raw.get("focus_ids", ()) or ())),
            exclude_focus_ids=tuple(map(str, raw.get("exclude_focus_ids", ()) or ())),
            allow_unknown_focus_gates=bool(raw.get("allow_unknown_focus_gates", False)),
            include_focus_actions=bool(raw.get("include_focus_actions", True)),
            action_templates=tuple(SearchActionTemplate.from_dict(x) for x in (raw.get("action_templates", ()) or ())),
            pareto_epsilon=eps,
            require_all_variants_legal=bool(raw.get("require_all_variants_legal", True)),
            required_choice_groups=tuple(map(str, raw.get("required_choice_groups", ()) or ())),
            compact_evaluations=bool(raw.get("compact_evaluations", False)),
            include_law_actions=bool(raw.get("include_law_actions",False)),
            law_ids=tuple(map(str,raw.get("law_ids",()) or ())),
            include_advisor_actions=include_advisors,
            advisor_ids=advisor_ids,
            include_decision_actions=include_decisions,
            decision_ids=decision_ids,
            allow_unknown_political_gates=bool(raw.get("allow_unknown_political_gates",False)),
            political_advance_days=political_advance_days,
            decision_advance_days=decision_advance_days,
            wait_days=wait_days,
            include_mio_initialize_actions=include_mio_init,
            include_mio_size_up_actions=include_mio_size,
            mio_ids=mio_ids,
            progression_advance_days=progression_advance_days,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_depth": self.max_depth,
            "max_expansions": self.max_expansions,
            "max_frontier": self.max_frontier,
            "focus_sources": list(self.focus_sources),
            "focus_ids": list(self.focus_ids),
            "exclude_focus_ids": list(self.exclude_focus_ids),
            "allow_unknown_focus_gates": self.allow_unknown_focus_gates,
            "include_focus_actions": self.include_focus_actions,
            "action_templates": [x.to_dict() for x in self.action_templates],
            "pareto_epsilon": self.pareto_epsilon,
            "require_all_variants_legal": self.require_all_variants_legal,
            "required_choice_groups": list(self.required_choice_groups),
            "compact_evaluations": self.compact_evaluations,
            "include_law_actions": self.include_law_actions,
            "law_ids": list(self.law_ids),
            "include_advisor_actions": self.include_advisor_actions,
            "advisor_ids": list(self.advisor_ids),
            "include_decision_actions": self.include_decision_actions,
            "decision_ids": list(self.decision_ids),
            "allow_unknown_political_gates": self.allow_unknown_political_gates,
            "political_advance_days": self.political_advance_days,
            "decision_advance_days": self.decision_advance_days,
            "wait_days": list(self.wait_days),
            "include_mio_initialize_actions": self.include_mio_initialize_actions,
            "include_mio_size_up_actions": self.include_mio_size_up_actions,
            "mio_ids": list(self.mio_ids),
            "progression_advance_days": self.progression_advance_days,
        }


@dataclass(frozen=True, slots=True)
class SearchRequest:
    base_plan: Plan
    policy: SearchPolicy
    variants: tuple[RobustVariant, ...] = ()
    search_id: str = "search"
    metrics: tuple[SearchMetric, ...] = ()

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "SearchRequest":
        sid = str(raw.get("search_id", "search")).strip() or "search"
        base = raw.get("base_plan")
        if not isinstance(base, Mapping):
            raise SearchError("search request requires base_plan")
        variants = tuple(RobustVariant.from_dict(x) for x in (raw.get("variants", ()) or ()))
        ids = [x.variant_id for x in variants]
        if len(ids) != len(set(ids)):
            raise SearchError("robust variant IDs must be unique")
        metrics=tuple(SearchMetric.from_dict(x) for x in (raw.get("metrics",()) or ()))
        mids=[x.metric_id for x in metrics]
        if len(mids)!=len(set(mids)): raise SearchError("search metric IDs must be unique")
        return cls(Plan.from_dict(base), SearchPolicy.from_dict(raw.get("policy")), variants, sid, metrics)

    def to_dict(self) -> dict[str, Any]:
        return {
            "search_id": self.search_id,
            "base_plan": self.base_plan.to_dict(),
            "policy": self.policy.to_dict(),
            "variants": [x.to_dict() for x in self.variants],
            "metrics": [x.to_dict() for x in self.metrics],
        }


@dataclass(frozen=True, slots=True)
class GeneratedSearchAction:
    generator_id: str
    action: CampaignAction
    next_decision_date: date
    source: str
    detail: str
    bundle_actions: tuple[CampaignAction, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "generator_id": self.generator_id,
            "action": self.action.to_dict(),
            "next_decision_date": self.next_decision_date.isoformat(),
            "source": self.source,
            "detail": self.detail,
            "bundle_actions": [x.to_dict() for x in self.bundle_actions],
        }


@dataclass(frozen=True, slots=True)
class SearchCandidate:
    candidate_id: str
    plan: Plan
    decision_date: date
    search_action_ids: tuple[str, ...]
    search_generator_ids: tuple[str, ...]
    evaluations: tuple[tuple[str, PlanEvaluation], ...]
    robust_objectives: tuple[tuple[str, float], ...]
    per_variant_objectives: tuple[tuple[str, tuple[tuple[str, float], ...]], ...]
    future_signature: str
    feasible: bool
    depth: int

    @property
    def objective_map(self) -> dict[str, float]:
        return dict(self.robust_objectives)

    def to_dict(self, *, include_evaluations: bool = False) -> dict[str, Any]:
        d = {
            "candidate_id": self.candidate_id,
            "plan_id": self.plan.plan_id,
            "plan_fingerprint": self.plan.fingerprint,
            "decision_date": self.decision_date.isoformat(),
            "search_action_ids": list(self.search_action_ids),
            "search_generator_ids": list(self.search_generator_ids),
            "robust_objectives": dict(self.robust_objectives),
            "per_variant_objectives": {vid: dict(vals) for vid, vals in self.per_variant_objectives},
            "future_signature": self.future_signature,
            "feasible": self.feasible,
            "depth": self.depth,
            "plan": self.plan.to_dict(),
        }
        if include_evaluations:
            d["evaluations"] = {vid: ev.to_dict() for vid, ev in self.evaluations}
        else:
            d["evaluation_fingerprints"] = {vid: ev.fingerprint for vid, ev in self.evaluations}
            d["evaluation_statuses"] = {vid: ev.status for vid, ev in self.evaluations}
        return d


@dataclass(frozen=True, slots=True)
class SearchDepthAudit:
    depth: int
    input_frontier: int
    generated_actions: int
    evaluated_children: int
    illegal_children: int
    constraint_failed_children: int
    pareto_survivors: int
    global_archive_size: int

    def to_dict(self):
        return asdict(self)


@dataclass(frozen=True, slots=True)
class SearchResult:
    search_id: str
    status: str
    objective_senses: tuple[tuple[str, str], ...]
    variants: tuple[str, ...]
    frontier: tuple[SearchCandidate, ...]
    archive: tuple[SearchCandidate, ...]
    depth_audit: tuple[SearchDepthAudit, ...]
    evaluated_candidates: int
    expansions_attempted: int
    illegal_candidates: int
    constraint_failed_candidates: int
    cache_hits: int
    completeness: str
    boundaries: tuple[str, ...] = ()
    version: str = SEARCH_VERSION

    @property
    def fingerprint(self) -> str:
        raw = self.to_dict(include_candidate_evaluations=False, include_fingerprint=False)
        return "searchres-" + sha256(canonical_json(raw).encode()).hexdigest()[:24]

    def to_dict(self, *, include_candidate_evaluations: bool = False, include_fingerprint: bool = True) -> dict[str, Any]:
        d = {
            "version": self.version,
            "search_id": self.search_id,
            "status": self.status,
            "objective_senses": dict(self.objective_senses),
            "variants": list(self.variants),
            "frontier": [x.to_dict(include_evaluations=include_candidate_evaluations) for x in self.frontier],
            "archive": [x.to_dict(include_evaluations=False) for x in self.archive],
            "depth_audit": [x.to_dict() for x in self.depth_audit],
            "evaluated_candidates": self.evaluated_candidates,
            "expansions_attempted": self.expansions_attempted,
            "illegal_candidates": self.illegal_candidates,
            "constraint_failed_candidates": self.constraint_failed_candidates,
            "cache_hits": self.cache_hits,
            "completeness": self.completeness,
            "boundaries": list(self.boundaries),
        }
        if include_fingerprint:
            d["fingerprint"] = self.fingerprint
        return d


class LegalActionGenerator:
    """Generate bounded actions from the current evaluated node.

    Focuses are enumerated from the source catalogue and pre-checked with the
    same conservative legality function used by StrategicTransitionEngine.
    Other action families are finite caller-supplied templates and are finally
    legality-checked by CampaignEvaluator when the child plan is evaluated.
    """

    def __init__(self, strategic_engine: StrategicTransitionEngine, policy: SearchPolicy):
        self.engine = strategic_engine
        self.policy = policy
        self._focus_allow = set(policy.focus_ids)
        self._focus_exclude = set(policy.exclude_focus_ids)
        self._progression_engine = ProgressionTransitionEngine(strategic_engine.shared) if (policy.include_mio_initialize_actions or policy.include_mio_size_up_actions) else None

    def _source_allowed(self, source: str) -> bool:
        if not self.policy.focus_sources:
            return True
        return any(source == x or source.startswith(x) for x in self.policy.focus_sources)

    def _focus_actions(self, candidate: SearchCandidate) -> list[GeneratedSearchAction]:
        if not self.policy.include_focus_actions:
            return []
        primary = candidate.evaluations[0][1]
        snap = _snapshot_at_or_before(primary, candidate.decision_date)
        if snap.markers.get("active_focus"):
            return []
        completed = set(map(str, snap.country.get("completed_focuses", ()) or ()))
        out = []
        from hoi4_shared_context.compiler import scalar
        for fid, fd in sorted(self.engine.catalog.focuses.items()):
            if fid in completed or fid in self._focus_exclude:
                continue
            if self._focus_allow and fid not in self._focus_allow:
                continue
            if not self._source_allowed(fd.source):
                continue
            ok, reason = self.engine._check_focus(fd, snap.country, snap.markers, self.policy.allow_unknown_focus_gates)
            if ok is not True:
                continue
            cost = scalar(fd.block.getone("cost"), None)
            if not isinstance(cost, (int, float)) or isinstance(cost, bool):
                continue
            days = int(round(float(cost) * self.engine.catalog.focus_point_days))
            finish = candidate.decision_date + timedelta(days=days)
            if finish > candidate.plan.scenario.end_date:
                continue
            depth = candidate.depth + 1
            aid = f"search-d{depth:02d}-focus-{fid}"
            action = CampaignAction(
                aid, candidate.decision_date, "focus",
                {"focus_id": fid, "expected_completion_date": finish.isoformat(),
                 **({"allow_unknown_availability": True} if self.policy.allow_unknown_focus_gates and "unknown" in reason else {})},
                note="source-generated focus candidate", provenance="source_generated_search",
            )
            out.append(GeneratedSearchAction(f"focus:{fid}", action, finish, fd.source, reason))
        return out

    def _political_actions(self, candidate: SearchCandidate) -> list[GeneratedSearchAction]:
        if not (self.policy.include_law_actions or self.policy.include_advisor_actions or self.policy.include_decision_actions):
            return []
        primary=candidate.evaluations[0][1]
        snap=_snapshot_at_or_before(primary,candidate.decision_date)
        country=snap.country; world=snap.markers
        pp=float(country.get("political_power",0.0) or 0.0)
        used=set(candidate.search_generator_ids)
        out=[]
        political_next=candidate.decision_date+timedelta(days=self.policy.political_advance_days)
        if self.policy.include_law_actions and political_next <= candidate.plan.scenario.end_date:
            ids=self.policy.law_ids or tuple(sorted(self.engine.catalog.laws))
            active=dict(world.get("active_laws",{}) or {})
            for item in sorted(set(map(str,ids))):
                gid=f"law:{item}"
                if gid in used: continue
                spec=self.engine.catalog.laws.get(item)
                if spec is None or active.get(spec.group)==item or spec.cost is None: continue
                ev=StrategicConditionEvaluator(country=country,world=world,shared=self.engine.shared)
                avail=spec.block.getone("available")
                z=ev.eval(avail) if avail is not None else True
                if z is False or (z is None and not self.policy.allow_unknown_political_gates): continue
                cost=float(spec.cost)
                if pp+1e-9 < cost: continue
                aid=f"search-d{candidate.depth+1:02d}-law-{item}"
                payload={"action_type":"law","id":item}
                if z is None: payload["allow_unknown_availability"]=True
                action=CampaignAction(aid,candidate.decision_date,"political_action",payload,note="source-generated law candidate",provenance="source_generated_search")
                detail="availability proven" if z is True else "availability explicitly allowed despite unknown gate"
                out.append(GeneratedSearchAction(gid,action,political_next,spec.source,detail))
        if self.policy.include_advisor_actions and political_next <= candidate.plan.scenario.end_date:
            active=set(map(str,world.get("active_advisors",()) or ()))
            from hoi4_shared_context.compiler import scalar
            leader_traits=tuple(map(str,world.get("leader_traits",()) or ()))
            for item in sorted(set(self.policy.advisor_ids)):
                gid=f"advisor:{item}"
                if gid in used or item in active: continue
                try: row,z=self.engine._advisor_candidate(item,country,world)
                except CampaignModelError: continue
                if z is False or (z is None and not self.policy.allow_unknown_political_gates): continue
                raw=scalar(row["block"].getone("cost"),None)
                base=float(raw if isinstance(raw,(int,float)) and not isinstance(raw,bool) else self.engine.catalog.default_advisor_cost)
                factor=self.engine.catalog.leader_modifier(leader_traits,"political_advisor_cost_factor")+self.engine._country_modifier(country,"political_advisor_cost_factor")
                cost=base*max(0.0,1.0+factor)
                if pp+1e-9 < cost: continue
                aid=f"search-d{candidate.depth+1:02d}-advisor-{item}"
                payload={"action_type":"advisor","id":item}
                if z is None: payload["allow_unknown_availability"]=True
                action=CampaignAction(aid,candidate.decision_date,"political_action",payload,note="source-generated advisor candidate",provenance="source_generated_search")
                detail="availability proven" if z is True else "availability explicitly allowed despite unknown gate"
                out.append(GeneratedSearchAction(gid,action,political_next,str(row.get("source","character source")),detail))
        if self.policy.include_decision_actions:
            decision_next=candidate.decision_date+timedelta(days=self.policy.decision_advance_days)
            if decision_next <= candidate.plan.scenario.end_date:
                for item in sorted(set(self.policy.decision_ids)):
                    gid=f"decision:{item}"
                    if gid in used: continue
                    spec=self.engine.catalog.decisions.get(item)
                    if spec is None: continue
                    ev=StrategicConditionEvaluator(country=country,world=world,shared=self.engine.shared)
                    checks=[]
                    for key in ("visible","available"):
                        block=spec.block.getone(key)
                        if block is not None: checks.append(ev.eval(block))
                    z=StrategicConditionEvaluator._and(checks)
                    if z is False or (z is None and not self.policy.allow_unknown_political_gates): continue
                    if pp+1e-9 < float(spec.cost): continue
                    aid=f"search-d{candidate.depth+1:02d}-decision-{item}"
                    payload={"action_type":"decision","id":item}
                    if z is None: payload["allow_unknown_availability"]=True
                    action=CampaignAction(aid,candidate.decision_date,"political_action",payload,note="source-generated decision candidate",provenance="source_generated_search")
                    detail="visible/availability proven" if z is True else "decision gate explicitly allowed despite unknown condition"
                    out.append(GeneratedSearchAction(gid,action,decision_next,spec.source,detail))
        return out

    def _wait_actions(self, candidate: SearchCandidate) -> list[GeneratedSearchAction]:
        out=[]
        for days in self.policy.wait_days:
            nxt=candidate.decision_date+timedelta(days=int(days))
            if nxt > candidate.plan.scenario.end_date:
                continue
            gid=f"wait:{nxt.isoformat()}:{int(days)}"
            aid=f"search-d{candidate.depth+1:02d}-wait-{int(days)}d-{nxt.strftime('%Y%m%d')}"
            action=CampaignAction(
                aid,nxt,"strategic_wait",{},
                note=f"source-search explicit wait of {int(days)} days",provenance="source_generated_search",
            )
            out.append(GeneratedSearchAction(gid,action,nxt,"orchestrator strategic chronology","explicit no-action interval; PP and timed source effects continue normally"))
        return out

    def _mio_actions(self, candidate: SearchCandidate) -> list[GeneratedSearchAction]:
        if self._progression_engine is None:
            return []
        primary=candidate.evaluations[0][1]
        snap=_snapshot_at_or_before(primary,candidate.decision_date)
        pstate=dict(snap.progression or {})
        mios=dict(pstate.get("mios",{}) or {})
        used=set(candidate.search_generator_ids)
        next_date=candidate.decision_date+timedelta(days=self.policy.progression_advance_days)
        if next_date > candidate.plan.scenario.end_date:
            return []
        out=[]
        for oid in sorted(set(self.policy.mio_ids)):
            try: org=self._progression_engine.catalog.resolve_mio(oid)
            except CampaignModelError: continue
            mio=mios.get(oid)
            if self.policy.include_mio_initialize_actions and mio is None:
                gid=f"mio-init:{oid}"
                if gid not in used:
                    aid=f"search-d{candidate.depth+1:02d}-mio-init-{oid}"
                    action=CampaignAction(aid,candidate.decision_date,"progression_action",{"action_type":"mio_initialize","id":oid},note="source-generated MIO initialization candidate",provenance="source_generated_search")
                    out.append(GeneratedSearchAction(gid,action,next_date,str(org.get("source","MIO source")),"source-backed organization initialization"))
                continue
            if self.policy.include_mio_size_up_actions and mio is not None:
                gid=f"mio-size:{oid}:{int(mio.get('size',0))}"
                if gid in used: continue
                cost=self._progression_engine.catalog.mio_size_up_cost(int(mio.get("size",0)))
                if float(mio.get("funds",0.0) or 0.0)+1e-9 < cost: continue
                aid=f"search-d{candidate.depth+1:02d}-mio-size-{oid}-{int(mio.get('size',0))+1}"
                action=CampaignAction(aid,candidate.decision_date,"progression_action",{"action_type":"mio_size_up","id":oid},note="source-generated MIO size-up candidate",provenance="source_generated_search")
                out.append(GeneratedSearchAction(gid,action,next_date,str(org.get("source","MIO source")),f"funds gate proven: {float(mio.get('funds',0.0)):.3f} >= {cost:.3f}"))
        return out

    def _template_actions(self, candidate: SearchCandidate) -> list[GeneratedSearchAction]:
        used = set(candidate.search_generator_ids)
        template_by_gid = {f"template:{x.template_id}": x for x in self.policy.action_templates}
        used_groups = {template_by_gid[g].choice_group for g in used if g in template_by_gid and template_by_gid[g].choice_group}
        out = []
        for t in sorted(self.policy.action_templates, key=lambda x: x.template_id):
            gid = f"template:{t.template_id}"
            if t.once and gid in used:
                continue
            if t.choice_group and t.choice_group in used_groups:
                continue
            if any(group not in used_groups for group in t.requires_groups):
                continue
            if t.earliest_date and candidate.decision_date < t.earliest_date:
                continue
            if t.latest_date and candidate.decision_date > t.latest_date:
                continue
            nxt = candidate.decision_date + timedelta(days=t.advance_days)
            if nxt > candidate.plan.scenario.end_date:
                continue
            aid = f"search-d{candidate.depth+1:02d}-template-{t.template_id}"
            if t.bundle_actions:
                action = CampaignAction(aid, candidate.decision_date, "milestone", {"search_bundle": t.template_id},
                                        note=f"atomic bounded search bundle {t.template_id}", provenance=t.provenance)
                bundle=[]
                for inner in t.bundle_actions:
                    # Bundle-internal IDs are intentionally stable across alternatives so
                    # metrics may address downstream specialist results by a fixed path.
                    # Normal Plan validation still rejects any collision with fixed/other bundle actions.
                    bundle.append(inner)
                out.append(GeneratedSearchAction(gid, action, nxt, "search_request.policy.action_templates", "finite caller-supplied atomic action bundle", tuple(bundle)))
            else:
                action = CampaignAction(aid, candidate.decision_date, t.kind, deepcopy(dict(t.payload)),
                                        note=f"bounded search template {t.template_id}", provenance=t.provenance)
                out.append(GeneratedSearchAction(gid, action, nxt, "search_request.policy.action_templates", "finite caller-supplied action template"))
        return out

    def generate(self, candidate: SearchCandidate) -> tuple[GeneratedSearchAction, ...]:
        rows = self._focus_actions(candidate) + self._political_actions(candidate) + self._wait_actions(candidate) + self._mio_actions(candidate) + self._template_actions(candidate)
        rows.sort(key=lambda x: (x.next_decision_date, x.generator_id, x.action.action_id))
        return tuple(rows)


def _variant_plan(plan: Plan, variant: RobustVariant | None) -> Plan:
    if variant is None:
        return plan
    raw = plan.to_dict(include_fingerprint=False)
    actions = []
    ids = set()
    for a in raw["actions"]:
        aid = str(a["action_id"])
        ids.add(aid)
        if aid in variant.action_payload_overrides:
            p = dict(a.get("payload", {}) or {})
            p.update(deepcopy(dict(variant.action_payload_overrides[aid])))
            a = deepcopy(a); a["payload"] = p
        actions.append(a)
    for x in variant.extra_actions:
        if x.action_id in ids:
            raise SearchError(f"variant {variant.variant_id}: duplicate extra action ID {x.action_id}")
        actions.append(x.to_dict()); ids.add(x.action_id)
    raw["actions"] = actions
    raw["plan_id"] = f"{plan.plan_id}__variant__{variant.variant_id}"
    return Plan.from_dict(raw)


def _append_action(plan: Plan, generated: GeneratedSearchAction, suffix: str) -> Plan:
    raw = plan.to_dict(include_fingerprint=False)
    raw["plan_id"] = f"{plan.plan_id}__{suffix}"
    if generated.bundle_actions:
        raw["actions"].extend(x.to_dict() for x in generated.bundle_actions)
    else:
        raw["actions"].append(generated.action.to_dict())
    return Plan.from_dict(raw)


def _dominates(a: SearchCandidate, b: SearchCandidate, senses: Mapping[str, str], eps: float) -> bool:
    av, bv = a.objective_map, b.objective_map
    strict = False
    for oid, sense in senses.items():
        x, y = av[oid], bv[oid]
        if sense == "maximize":
            if x + eps < y:
                return False
            if x > y + eps:
                strict = True
        else:
            if x - eps > y:
                return False
            if x < y - eps:
                strict = True
    return strict




def pareto_metric_rows(rows: Sequence[Mapping[str, Any]], metrics: Sequence[SearchMetric], *, values_key: str = "metrics", eps: float = 0.0) -> tuple[Mapping[str, Any], ...]:
    """Pareto-prune already-evaluated portfolio rows using SearchMetric semantics.

    This is the factorized-search boundary for structured product spaces where
    expensive prefix/component results are memoized before constructing the
    complete metric vectors. It performs no HOI4 arithmetic and no scalar
    scoring; it applies exactly the same maximize/minimize dominance rule used
    by SearchCandidate frontiers.
    """
    eps=_finite(eps,"pareto metric-row epsilon")
    if eps < 0:
        raise SearchError("pareto metric-row epsilon must be nonnegative")
    senses={m.metric_id:m.sense for m in metrics}
    if not senses:
        raise SearchError("pareto_metric_rows requires at least one SearchMetric")
    materialized=list(rows)
    vectors=[]
    for index,row in enumerate(materialized):
        raw=row.get(values_key)
        if not isinstance(raw,Mapping):
            raise SearchError(f"portfolio row {index} missing mapping {values_key!r}")
        vec={}
        for mid in senses:
            if mid not in raw:
                raise SearchError(f"portfolio row {index} missing metric {mid}")
            vec[mid]=_finite(raw[mid],f"portfolio row {index} metric {mid}")
        vectors.append(vec)
    def dominates(av,bv):
        strict=False
        for mid,sense in senses.items():
            x,y=av[mid],bv[mid]
            if sense=="maximize":
                if x + eps < y:return False
                if x > y + eps:strict=True
            else:
                if x - eps > y:return False
                if x < y - eps:strict=True
        return strict
    survivors=[]
    for i,row in enumerate(materialized):
        if any(i!=j and dominates(vectors[j],vectors[i]) for j in range(len(materialized))):
            continue
        survivors.append(row)
    return tuple(survivors)
def pareto_frontier(candidates: Iterable[SearchCandidate], senses: Mapping[str, str], eps: float = 0.0) -> tuple[SearchCandidate, ...]:
    rows = sorted(candidates, key=lambda x: (x.depth, x.plan.fingerprint, x.candidate_id))
    survivors: list[SearchCandidate] = []
    for cand in rows:
        if any(_dominates(other, cand, senses, eps) for other in rows if other.candidate_id != cand.candidate_id):
            continue
        survivors.append(cand)
    return tuple(sorted(survivors, key=lambda x: (tuple(x.objective_map[k] for k in sorted(senses)), x.plan.fingerprint)))




def _candidate_future_signature(evals: Sequence[tuple[str, PlanEvaluation]], at: date, generator_ids: Sequence[str]) -> str:
    rows=[]
    for vid,ev in evals:
        snap=_snapshot_at_or_before(ev,at)
        c=snap.country; m=snap.markers
        rows.append({
            "variant":vid,"date":at.isoformat(),
            "completed_focuses":sorted(map(str,c.get("completed_focuses",()) or ())),
            "technologies":sorted(map(str,c.get("technologies",()) or ())),
            "ideas":sorted(map(str,c.get("ideas",()) or ())),
            "research_slots":c.get("research_slots"),
            "special_projects":sorted(map(str,c.get("special_projects",()) or ())),
            "grand_doctrines":sorted(map(str,c.get("grand_doctrines",()) or ())),
            "subdoctrines":sorted(map(str,c.get("subdoctrines",()) or ())),
            "flags":sorted(map(str,c.get("flags",()) or ())),
            "government":m.get("government"),"at_war":m.get("at_war"),
            "world_tension":m.get("world_tension"),"wars_with":sorted(map(str,m.get("wars_with",()) or ())),
            "active_laws":dict(m.get("active_laws",{}) or {}),
            "active_advisors":sorted(map(str,m.get("active_advisors",()) or ())),
            "progression":json.loads(canonical_json(snap.progression or {})),
        })
    raw={"states":rows,"used_generators":sorted(map(str,generator_ids))}
    return "future-"+sha256(canonical_json(raw).encode()).hexdigest()[:24]


def safe_intermediate_frontier(candidates: Iterable[SearchCandidate], senses: Mapping[str,str], eps: float=0.0) -> tuple[SearchCandidate,...]:
    groups={}
    for c in candidates: groups.setdefault(c.future_signature,[]).append(c)
    out=[]
    for sig in sorted(groups): out.extend(pareto_frontier(groups[sig],senses,eps))
    return tuple(sorted(out,key=lambda x:(x.future_signature,x.plan.fingerprint)))


class StrategicScreenEvaluator:
    """Cheap exact-strategic branch evaluator for rolling search.

    It calls the same StrategicTransitionEngine used by CampaignEvaluator but
    deliberately refuses Research/Macro/progression/specialist actions. This
    avoids paying for expensive downstream oracles while a branch is only being
    screened on strategic metrics. Surviving plans can be re-evaluated with the
    full CampaignEvaluator without changing their actions.
    """
    SUPPORTED_KINDS=frozenset({"focus","political_action","strategic_state","strategic_wait","milestone"})

    def __init__(self, shared):
        self.shared=shared
        self.engine=StrategicTransitionEngine(shared)
        self._initial_cache={}

    def evaluate(self, plan: Plan) -> PlanEvaluation:
        bad=sorted({a.kind for a in plan.actions if a.kind not in self.SUPPORTED_KINDS})
        if bad:
            raise SearchError(f"strategic screen cannot evaluate action kinds {bad}; use full CampaignEvaluator")
        if plan.constraints:
            raise SearchError("strategic screen does not evaluate Plan constraints; use search metrics and full-rescore survivors")
        key=canonical_json(plan.scenario.country_request)
        if key not in self._initial_cache:
            self._initial_cache[key]=deepcopy(dict(self.shared.compile_country(plan.scenario.country_request)))
        initial=deepcopy(self._initial_cache[key]); initial['target_date']=plan.scenario.start_date.isoformat()
        sr=self.engine.run(plan=plan,initial_country=initial)
        # Keep the last strategic event on each date. StrategicTransitionEngine
        # orders same-date state -> political -> focus actions explicitly.
        by_date={}
        for row in sr.get('state_events',()) or ():
            by_date[parse_date(row['date'])]=row
        snaps=[]
        for d,row in sorted(by_date.items()):
            snaps.append(CampaignSnapshot(d.isoformat(),deepcopy(dict(row.get('country',{}) or {})),None,{},deepcopy(dict(row.get('markers',{}) or {})),(),{}))
        boundaries=tuple(BoundaryRecord(**x) for x in (sr.get('boundaries',()) or ()))
        return PlanEvaluation(plan.plan_id,plan.fingerprint,'1.19.2',getattr(__import__('hoi4_campaign_orchestrator.version',fromlist=['EXPECTED_SOURCE_SET_SHA256']),'EXPECTED_SOURCE_SET_SHA256'),initial.get('fingerprint'),tuple(snaps),(),None,sr,(),(),(),boundaries,tuple(map(str,initial.get('warnings',()) or ())), 'EVALUATED_STRATEGIC_SCREEN',None)


def _completed_choice_groups(candidate: SearchCandidate, policy: SearchPolicy) -> frozenset[str]:
    tmap={f"template:{x.template_id}":x for x in policy.action_templates}
    return frozenset(tmap[g].choice_group for g in candidate.search_generator_ids if g in tmap and tmap[g].choice_group)

def _archive_frontier(candidates: Iterable[SearchCandidate], senses: Mapping[str,str], policy: SearchPolicy) -> tuple[SearchCandidate,...]:
    """Pareto archive that cannot let an incomplete required-domain plan erase a complete one."""
    if not policy.required_choice_groups:
        return pareto_frontier(candidates,senses,policy.pareto_epsilon)
    groups={}
    required=set(policy.required_choice_groups)
    for c in candidates:
        sig=tuple(sorted(required & set(_completed_choice_groups(c,policy))))
        groups.setdefault(sig,[]).append(c)
    out=[]
    for sig in sorted(groups): out.extend(pareto_frontier(groups[sig],senses,policy.pareto_epsilon))
    return tuple(out)

_SEARCH_COUNTRY_KEYS = frozenset({
    "game_version","source_set_sha256","context_source_sha256","country_tag","tag","target_date","enabled_dlcs",
    "technologies","ideas","completed_focuses","grand_doctrines","subdoctrines","special_projects","research_slots",
    "stability","war_support","political_power","command_power","convoys","flags","variables","mio_selection",
    "equipment_stat_factors","equipment_add_stats","resource_additions",
})

def _compact_search_evaluation(ev: PlanEvaluation) -> PlanEvaluation:
    """Memory-bounded evaluation view for search only; never an authoritative full rescore."""
    snaps=[]
    for snap in ev.snapshots:
        country={k:deepcopy(v) for k,v in snap.country.items() if k in _SEARCH_COUNTRY_KEYS}
        economy=None
        if snap.economy is not None:
            economy={k:deepcopy(v) for k,v in snap.economy.items() if k in {"civilian_factories","military_factories","dockyards","consumer_goods_factories","construction_civs","stockpiles","fuel","production"}}
        snaps.append(CampaignSnapshot(snap.date,country,economy,deepcopy(dict(snap.capabilities)),deepcopy(dict(snap.markers)),tuple(snap.applied_assumptions),deepcopy(dict(snap.progression))))
    macro=None
    if ev.macro_result is not None:
        keep={"arithmetic_status","start_date","end_date","initial_civ","initial_mil","initial_dockyards","final_civ","final_mil","final_dockyards","stockpiles","strategy_segments","continuity_status","warnings","modifier_change_dates"}
        macro={k:deepcopy(v) for k,v in ev.macro_result.items() if k in keep}
    # Search objective values were extracted before compaction. Keep specialist
    # summaries because terminal force metrics and audit output benefit from them.
    return replace(ev,snapshots=tuple(snaps),research_results=(),macro_result=macro,strategic_result=None,progression_result=None)

class RollingHorizonParetoSearch:
    """Bounded, deterministic campaign-plan search.

    This v0.8 engine proves a search frontier only within the declared action
    generators, depth, horizon and scenario variants. If a computational cap is
    reached, status becomes explicitly incomplete; Pareto rows are never
    silently discarded to meet a beam width.
    """

    def __init__(self, evaluator, shared, action_generator_factory=None):
        self.evaluator = evaluator
        self.shared = shared
        self._action_generator_factory = action_generator_factory
        self.strategic = None if action_generator_factory is not None else StrategicTransitionEngine(shared)
        self._cache: dict[tuple[str, str], PlanEvaluation | Exception] = {}
        self.cache_hits = 0

    def _eval_one(self, plan: Plan, variant: RobustVariant | None):
        vid = "base" if variant is None else variant.variant_id
        vp = _variant_plan(plan, variant)
        key = (vp.fingerprint, vid)
        if key in self._cache:
            self.cache_hits += 1
            hit = self._cache[key]
            if isinstance(hit, Exception):
                raise hit
            return hit
        try:
            ev = self.evaluator.evaluate(vp)
        except Exception as exc:
            self._cache[key] = exc
            raise
        self._cache[key] = ev
        return ev

    @staticmethod
    def _aggregate_objectives(evals: Sequence[tuple[str, PlanEvaluation]], senses: Mapping[str, str], metrics: Sequence[SearchMetric]):
        per_variant = []
        collected = {oid: [] for oid in senses}
        for vid, ev in evals:
            vals = _search_metric_values(ev, metrics) if metrics else _objective_values(ev)
            missing = set(senses) - set(vals)
            if missing:
                raise SearchError(f"variant {vid}: missing search objectives {sorted(missing)}")
            per_variant.append((vid, tuple(sorted((k, vals[k]) for k in senses))))
            for k in senses:
                collected[k].append(vals[k])
        robust = {}
        for oid, sense in senses.items():
            robust[oid] = min(collected[oid]) if sense == "maximize" else max(collected[oid])
        return tuple(sorted(robust.items())), tuple(per_variant)

    def _candidate(self, plan: Plan, decision_date: date, search_action_ids: Sequence[str], generator_ids: Sequence[str], depth: int, variants: Sequence[RobustVariant], senses: Mapping[str, str], metrics: Sequence[SearchMetric], *, compact_evaluations: bool=False) -> SearchCandidate:
        variant_rows = [("base", None)] if not variants else [(v.variant_id, v) for v in variants]
        evals = []
        feasible = True
        for vid, variant in variant_rows:
            ev = self._eval_one(plan, variant)
            evals.append((vid, ev))
            if ev.status == "CONSTRAINT_FAILED" or any(x.passed is False for x in ev.constraint_results):
                feasible = False
        robust, per = self._aggregate_objectives(evals, senses, metrics)
        future_sig=_candidate_future_signature(evals,decision_date,generator_ids)
        stored_evals=tuple((vid,_compact_search_evaluation(ev)) for vid,ev in evals) if compact_evaluations else tuple(evals)
        if compact_evaluations:
            variant_lookup={"base":None, **{v.variant_id:v for v in variants}}
            for vid,cev in stored_evals:
                vp=_variant_plan(plan,variant_lookup.get(vid))
                self._cache[(vp.fingerprint,vid)]=cev
        cid_raw = {"plan": plan.fingerprint, "decision_date": decision_date.isoformat(), "variants": [x[0] for x in evals]}
        cid = "searchcand-" + sha256(canonical_json(cid_raw).encode()).hexdigest()[:20]
        return SearchCandidate(cid, plan, decision_date, tuple(search_action_ids), tuple(generator_ids), stored_evals, robust, per, future_sig, feasible, depth)

    def run(self, request: SearchRequest) -> SearchResult:
        # The Project's immutable parsed game-data/module graphs are enormous and
        # mostly acyclic. CPython's cyclic-GC traversal can otherwise introduce
        # multi-minute pauses after several full campaign evaluations. Reference
        # counting continues to reclaim ordinary plan-local objects while GC is
        # disabled, and the caller's prior GC state is restored on exit.
        import gc
        was_enabled=gc.isenabled()
        froze=False
        if was_enabled and hasattr(gc,"freeze"):
            # Move the already-loaded immutable Project/source graph out of the
            # cyclic collector, while keeping GC enabled for plan-local cycles.
            gc.freeze(); froze=True
        try:
            return self._run_impl(request)
        finally:
            if froze and hasattr(gc,"unfreeze"):
                gc.unfreeze()

    def _run_impl(self, request: SearchRequest) -> SearchResult:
        plan = request.base_plan
        senses = ({m.metric_id:m.sense for m in request.metrics} if request.metrics else _objective_senses(plan))
        policy = request.policy
        variants = request.variants
        if not policy.require_all_variants_legal:
            raise SearchError("v0.8 robust search requires all declared variants to be legal; partial-variant survival is intentionally unsupported")
        generator = self._action_generator_factory(policy) if self._action_generator_factory is not None else LegalActionGenerator(self.strategic, policy)
        boundaries = [
            "SEARCH_OPTIMALITY_IS_CONDITIONAL_ON_DECLARED_ACTION_GENERATORS_DEPTH_HORIZON_AND_SCENARIO_VARIANTS",
            "NO_WEIGHTED_SCALAR_SCORE_PARETO_DOMINANCE_ONLY",
            "ROBUST_OBJECTIVES_USE_WORST_CASE_ACROSS_DECLARED_VARIANTS",
        ]
        evaluated = expansions = illegal = constraint_failed = 0
        audits = []
        completeness = "COMPLETE_WITHIN_DECLARED_BOUNDS"
        status = SEARCH_STATUS

        # Search-managed action IDs must not collide with fixed actions.
        if any(a.action_id.startswith("search-d") for a in plan.actions):
            raise SearchError("base plan action IDs may not use reserved search-d* prefix")

        try:
            root = self._candidate(plan, plan.scenario.start_date, (), (), 0, variants, senses, request.metrics, compact_evaluations=policy.compact_evaluations)
        except Exception as exc:
            raise SearchError(f"base plan is not evaluable across declared variants: {exc}") from exc
        evaluated += len(root.evaluations)
        if not root.feasible:
            return SearchResult(request.search_id, "BASE_PLAN_CONSTRAINT_FAILED", tuple(sorted(senses.items())), tuple(v.variant_id for v in variants) or ("base",), (), (), (), evaluated, 0, 0, 1, self.cache_hits, "NO_FEASIBLE_ROOT", tuple(boundaries))

        frontier = (root,)
        archive = _archive_frontier((root,), senses, policy)
        depths_completed = 0

        for depth in range(1, policy.max_depth + 1):
            input_frontier_count=len(frontier)
            children: list[SearchCandidate] = []
            generated_actions = evaluated_children = illegal_children = failed_children = 0
            stop = False
            for parent in frontier:
                options = generator.generate(parent)
                generated_actions += len(options)
                for opt in options:
                    if expansions >= policy.max_expansions:
                        completeness = "INCOMPLETE_MAX_EXPANSIONS_REACHED"
                        status = "SEARCH_INCOMPLETE_BOUND_REACHED"
                        stop = True
                        break
                    expansions += 1
                    child_plan = _append_action(parent.plan, opt, f"{depth:02d}-{opt.generator_id.replace(':','-')}")
                    try:
                        child = self._candidate(
                            child_plan, opt.next_decision_date,
                            (*parent.search_action_ids, opt.action.action_id),
                            (*parent.search_generator_ids, opt.generator_id),
                            depth, variants, senses, request.metrics, compact_evaluations=policy.compact_evaluations,
                        )
                        evaluated += len(child.evaluations)
                        evaluated_children += 1
                    except Exception:
                        illegal += 1; illegal_children += 1
                        continue
                    if not child.feasible:
                        constraint_failed += 1; failed_children += 1
                        continue
                    children.append(child)
                if stop:
                    break
            if not children:
                audits.append(SearchDepthAudit(depth, input_frontier_count, generated_actions, evaluated_children, illegal_children, failed_children, 0, len(archive)))
                if stop:
                    break
                depths_completed = depth
                frontier = ()
                break
            frontier = safe_intermediate_frontier(children, senses, policy.pareto_epsilon)
            archive = _archive_frontier((*archive, *children), senses, policy)
            if policy.max_frontier is not None and len(frontier) > policy.max_frontier:
                completeness = "INCOMPLETE_FRONTIER_CAP_WOULD_DISCARD_NONDOMINATED_STATES"
                status = "SEARCH_INCOMPLETE_BOUND_REACHED"
                audits.append(SearchDepthAudit(depth, input_frontier_count, generated_actions, evaluated_children, illegal_children, failed_children, len(frontier), len(archive)))
                break
            audits.append(SearchDepthAudit(depth, input_frontier_count, generated_actions, evaluated_children, illegal_children, failed_children, len(frontier), len(archive)))
            depths_completed = depth
            if stop:
                break

        if policy.required_choice_groups:
            required=set(policy.required_choice_groups)
            complete=tuple(c for c in archive if required <= set(_completed_choice_groups(c,policy)))
            final_frontier=pareto_frontier(complete, senses, policy.pareto_epsilon)
            boundaries.append("FINAL_CANDIDATES_REQUIRE_CHOICE_GROUPS=" + ",".join(sorted(required)))
        else:
            final_frontier = pareto_frontier(archive, senses, policy.pareto_epsilon)
        # Empty-search root is useful for audit but do not call it a discovered
        # action plan when any feasible searched action survived.
        if any(c.depth > 0 for c in final_frontier):
            nonroot = tuple(c for c in final_frontier if c.depth > 0)
            if nonroot:
                final_frontier = nonroot

        boundaries.append(f"SEARCH_DEPTH_COMPLETED={depths_completed}")
        boundaries.append(f"SEARCH_EXPANSIONS_ATTEMPTED={expansions}")
        if variants:
            boundaries.append("ROBUST_VARIANT_LEGALITY_REQUIRES_EVERY_DECLARED_VARIANT")
        return SearchResult(
            request.search_id, status, tuple(sorted(senses.items())),
            tuple(v.variant_id for v in variants) or ("base",),
            tuple(final_frontier), tuple(archive), tuple(audits),
            evaluated, expansions, illegal, constraint_failed, self.cache_hits,
            completeness, tuple(boundaries),
        )

