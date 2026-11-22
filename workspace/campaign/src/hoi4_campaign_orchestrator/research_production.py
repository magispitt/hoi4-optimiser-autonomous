

from __future__ import annotations

"""Joint research -> dated production programme search.

This layer closes the v0.28 boundary where equipment unlock dates were caller-
supplied.  Research Timeline remains the owner of research arithmetic; the
existing dated-production layer remains the owner of Macro/force handoff and
robust programme valuation.  This module owns only capability binding,
research-result validation, programme materialisation sequencing and the
combined audit surface.
"""

from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any, Callable, Mapping, Sequence

from .dated_production import (
    DatedProductionProgram, DatedProductionError,
    MacroIntegratedProductionSearchEngine,
)
from .fixed_budget import RobustMetric, robust_pareto
from .model import CampaignModelError, fingerprint, parse_date

RESEARCH_PRODUCTION_VERSION = "0.1.0"
RESEARCH_PRODUCTION_STATUS = "1936_START_JOINT_RESEARCH_PRODUCTION_SEARCH"
RESEARCH_PRODUCTION_BOUNDARY = "DECLARED_RESEARCH_AND_PRODUCTION_POLICY_UNIVERSE_WITH_RESEARCH_DERIVED_UNLOCKS"


class ResearchProductionError(CampaignModelError):
    pass


@dataclass(frozen=True, slots=True)
class ProductionUnlockBinding:
    """Bind one produced equipment identity to a dated research capability.

    `capability_kind` is one of Research Timeline's capability maps:
    technology, equipment, module, doctrine, or special_project.
    `start_offset_days=1` models a line that begins the day after completion;
    zero is available when same-day start is intended by a caller.
    """
    equipment_id: str
    capability_kind: str
    capability_id: str
    start_offset_days: int = 1

    def __post_init__(self):
        if not self.equipment_id or not self.capability_id:
            raise ResearchProductionError("unlock binding IDs must be nonblank")
        if self.capability_kind not in {"technology","equipment","module","doctrine","special_project"}:
            raise ResearchProductionError(f"unsupported capability_kind {self.capability_kind!r}")
        if not isinstance(self.start_offset_days, int) or self.start_offset_days < 0:
            raise ResearchProductionError("start_offset_days must be a nonnegative integer")


@dataclass(frozen=True, slots=True)
class ResearchProductionProgram:
    program_id: str
    research_payload: Mapping[str, Any]
    unlock_bindings: tuple[ProductionUnlockBinding, ...] = ()
    production_policy: Mapping[str, Any] = field(default_factory=dict)
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not isinstance(self.program_id, str) or not self.program_id.strip():
            raise ResearchProductionError("program_id must be nonblank")
        if not isinstance(self.research_payload, Mapping):
            raise ResearchProductionError("research_payload must be a mapping")
        if not isinstance(self.production_policy, Mapping):
            raise ResearchProductionError("production_policy must be a mapping")
        seen=set()
        for b in self.unlock_bindings:
            if b.equipment_id in seen:
                raise ResearchProductionError(f"duplicate unlock binding for {b.equipment_id!r}")
            seen.add(b.equipment_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "program_id": self.program_id,
            "research_payload": dict(self.research_payload),
            "unlock_bindings": [asdict(x) for x in self.unlock_bindings],
            "production_policy": dict(self.production_policy),
            "metadata": dict(self.metadata),
        }


def _capability_map(result: Mapping[str, Any], kind: str) -> Mapping[str, Any]:
    caps=result.get("capability_unlocks",{}) or {}
    if not isinstance(caps, Mapping):
        raise ResearchProductionError("research result capability_unlocks must be a mapping")
    key={"technology":"technologies","equipment":"equipment","module":"modules","doctrine":"doctrines","special_project":"special_projects"}[kind]
    out=caps.get(key,{}) or {}
    if not isinstance(out, Mapping):
        raise ResearchProductionError(f"research capability map {key!r} must be a mapping")
    return out


def resolve_production_unlocks(
    program: ResearchProductionProgram,
    research_result: Mapping[str, Any],
) -> dict[str, str]:
    """Resolve production-line legal start dates from Research Timeline output."""
    out: dict[str,str]={}
    for b in program.unlock_bindings:
        m=_capability_map(research_result,b.capability_kind)
        raw=m.get(b.capability_id)
        if raw is None:
            raise ResearchProductionError(
                f"program {program.program_id!r}: research did not unlock "
                f"{b.capability_kind}:{b.capability_id!r} required by {b.equipment_id!r}"
            )
        d=parse_date(raw)+timedelta(days=b.start_offset_days)
        out[b.equipment_id]=d.isoformat()
    return out


@dataclass(frozen=True, slots=True)
class ResearchProductionSearchResult:
    status: str
    model_version: str
    program_count: int
    scenario_count: int
    metrics: tuple[dict[str, Any], ...]
    rows: tuple[dict[str, Any], ...]
    pareto_frontier: tuple[dict[str, Any], ...]
    boundary: str = RESEARCH_PRODUCTION_BOUNDARY

    def to_dict(self) -> dict[str, Any]:
        out=asdict(self)
        out["fingerprint"]=fingerprint("researchproduction",out)
        return out


class ResearchIntegratedProductionSearchEngine:
    """Evaluate declared research policies through dated production and force state.

    Callbacks deliberately preserve domain ownership:
    - research_runner -> Shared Research Timeline;
    - production_builder -> designer/profile and allocation policy materialisation;
    - macro_runner/force_runner -> v0.28 dated-production owners;
    - evaluator -> specialist combat/campaign metrics.
    """
    def __init__(self, metrics: Sequence[RobustMetric]):
        self.metrics=tuple(metrics)
        if not self.metrics:
            raise ResearchProductionError("at least one metric is required")

    def run(
        self,
        *,
        programs: Sequence[ResearchProductionProgram],
        scenario_ids: Sequence[str],
        research_runner: Callable[[ResearchProductionProgram], Mapping[str, Any]],
        production_builder: Callable[[ResearchProductionProgram, Mapping[str, Any], Mapping[str, str]], DatedProductionProgram],
        macro_runner: Callable[[DatedProductionProgram], Mapping[str, Any]],
        force_runner: Callable[[DatedProductionProgram, Mapping[str, Any]], Mapping[str, Any]],
        evaluator: Callable[[ResearchProductionProgram, str, Mapping[str, Any], DatedProductionProgram, Mapping[str, Any], Mapping[str, Any]], Mapping[str, Any]],
    ) -> ResearchProductionSearchResult:
        ps=tuple(programs)
        if not ps:
            raise ResearchProductionError("programs must not be empty")
        ids=[p.program_id for p in ps]
        if len(ids)!=len(set(ids)):
            raise ResearchProductionError("program_id values must be unique")
        research_by_id: dict[str,dict[str,Any]]={}
        dated: list[DatedProductionProgram]=[]
        original={p.program_id:p for p in ps}
        for p in ps:
            rr=dict(research_runner(p))
            if "capability_unlocks" not in rr:
                raise ResearchProductionError(f"program {p.program_id!r}: research result has no capability_unlocks")
            unlocks=resolve_production_unlocks(p,rr)
            dp=production_builder(p,rr,unlocks)
            if not isinstance(dp,DatedProductionProgram):
                raise ResearchProductionError("production_builder must return DatedProductionProgram")
            if dp.program_id!=p.program_id:
                raise ResearchProductionError("production_builder must preserve program_id")
            # Every research-derived binding must reach the dated legality gate.
            declared=dict(dp.unlock_dates)
            for eid,d in unlocks.items():
                if declared.get(eid)!=d:
                    raise ResearchProductionError(
                        f"program {p.program_id!r}: production builder did not preserve research-derived unlock for {eid!r}"
                    )
            research_by_id[p.program_id]=rr
            dated.append(dp)

        def wrapped_eval(dp,sid,macro,force):
            p=original[dp.program_id]
            return evaluator(p,sid,research_by_id[p.program_id],dp,macro,force)

        base=MacroIntegratedProductionSearchEngine(self.metrics).run(
            programs=dated,scenario_ids=scenario_ids,macro_runner=macro_runner,
            force_runner=force_runner,evaluator=wrapped_eval,
        )
        rows=[]
        for row in base.rows:
            pid=row["program_id"]; rr=research_by_id[pid]
            completed=list(rr.get("completed_research",()) or ())
            blocked=list(rr.get("blocked_tasks",()) or ())
            decorated=dict(row)
            decorated["research_program"]=original[pid].to_dict()
            decorated["research_summary"]={
                "start_date":rr.get("start_date"),"end_date":rr.get("end_date"),
                "completed_count":len(completed),"completed_research":completed,
                "blocked_tasks":blocked,"capability_unlocks":dict(rr.get("capability_unlocks",{}) or {}),
                "research_fingerprint":rr.get("fingerprint"),
                "research_arithmetic_status":rr.get("research_arithmetic_status"),
            }
            rows.append(decorated)
        frontier=robust_pareto(rows,self.metrics)
        return ResearchProductionSearchResult(
            RESEARCH_PRODUCTION_STATUS,RESEARCH_PRODUCTION_VERSION,len(ps),len(tuple(scenario_ids)),
            tuple(asdict(x) for x in self.metrics),tuple(rows),frontier,
        )

