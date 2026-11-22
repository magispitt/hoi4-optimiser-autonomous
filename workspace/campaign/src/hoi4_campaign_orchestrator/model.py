

from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import date
from hashlib import sha256
from typing import Any, Mapping, Sequence
import json, math

from .version import SCHEMA_VERSION, GAME_VERSION

class CampaignModelError(ValueError): pass

SUPPORTED_ACTION_KINDS = frozenset({'research_schedule','macro_strategy','state_assumption','specialist_evaluation','milestone','focus','political_action','strategic_state','progression_action'})

def parse_date(v: Any) -> date:
    if isinstance(v, date): return v
    s = str(v).replace('.', '-')
    p = [int(x) for x in s.split('-')]
    if len(p) == 1: return date(p[0],1,1)
    if len(p) == 2: return date(p[0],p[1],1)
    return date(*p[:3])

def canonical_json(v: Any) -> str:
    return json.dumps(v, sort_keys=True, separators=(',', ':'), ensure_ascii=False)

def fingerprint(prefix: str, v: Any) -> str:
    return f"{prefix}-" + sha256(canonical_json(v).encode()).hexdigest()[:24]

def _mapping(v: Any, name: str) -> Mapping[str, Any]:
    if not isinstance(v, Mapping): raise CampaignModelError(f"{name} must be an object")
    return v

def _seq(v: Any, name: str) -> Sequence[Any]:
    if isinstance(v,(str,bytes)) or not isinstance(v,Sequence): raise CampaignModelError(f"{name} must be an array")
    return v

def _finite(v: Any, name: str) -> float:
    if isinstance(v,bool) or not isinstance(v,(int,float)): raise CampaignModelError(f"{name} must be numeric")
    x=float(v)
    if not math.isfinite(x): raise CampaignModelError(f"{name} must be finite")
    return x

@dataclass(frozen=True, slots=True)
class CampaignAction:
    action_id: str
    date: date
    kind: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    note: str | None = None
    provenance: str = "explicit_plan"

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "CampaignAction":
        aid=str(raw.get('action_id','')).strip(); kind=str(raw.get('kind','')).strip()
        if not aid: raise CampaignModelError('action_id must be nonblank')
        if not kind: raise CampaignModelError(f'{aid}: kind must be nonblank')
        if kind not in SUPPORTED_ACTION_KINDS: raise CampaignModelError(f'{aid}: unsupported action kind {kind}')
        return cls(aid, parse_date(raw.get('date','1936-01-01')), kind,
                   dict(_mapping(raw.get('payload',{}),f'{aid}.payload')),
                   None if raw.get('note') is None else str(raw.get('note')),
                   str(raw.get('provenance','explicit_plan')))
    def to_dict(self):
        return {'action_id':self.action_id,'date':self.date.isoformat(),'kind':self.kind,
                'payload':dict(self.payload),'note':self.note,'provenance':self.provenance}

@dataclass(frozen=True, slots=True)
class Scenario:
    scenario_id: str
    country_tag: str
    start_date: date
    end_date: date
    country_request: Mapping[str, Any]
    snapshot_dates: tuple[date,...] = ()
    assumptions: tuple[str,...] = ()

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "Scenario":
        sid=str(raw.get('scenario_id','')).strip(); tag=str(raw.get('country_tag','')).upper().strip()
        if not sid or not tag: raise CampaignModelError('scenario_id and country_tag are required')
        start=parse_date(raw.get('start_date','1936-01-01')); end=parse_date(raw.get('end_date',start))
        if end < start: raise CampaignModelError('scenario end_date precedes start_date')
        req=dict(_mapping(raw.get('country_request',{'country_tag':tag,'target_date':start.isoformat()}),'country_request'))
        req.setdefault('country_tag',tag); req.setdefault('target_date',start.isoformat()); req.setdefault('scenario_start',start.isoformat())
        snaps=tuple(sorted(set(parse_date(x) for x in raw.get('snapshot_dates',()))))
        if any(x<start or x>end for x in snaps): raise CampaignModelError('snapshot date outside scenario horizon')
        return cls(sid,tag,start,end,req,snaps,tuple(map(str,raw.get('assumptions',()) or ())))
    def to_dict(self):
        return {'scenario_id':self.scenario_id,'country_tag':self.country_tag,'start_date':self.start_date.isoformat(),
                'end_date':self.end_date.isoformat(),'country_request':dict(self.country_request),
                'snapshot_dates':[x.isoformat() for x in self.snapshot_dates],'assumptions':list(self.assumptions)}

@dataclass(frozen=True, slots=True)
class Objective:
    objective_id: str
    metric: str
    sense: str
    date: date | None = None
    target: float | bool | str | None = None
    note: str | None = None
    @classmethod
    def from_dict(cls, raw: Mapping[str,Any]) -> "Objective":
        oid=str(raw.get('objective_id','')).strip(); metric=str(raw.get('metric','')).strip(); sense=str(raw.get('sense','report')).strip()
        if not oid or not metric: raise CampaignModelError('objective_id and metric are required')
        if sense not in {'report','maximize','minimize','at_least','at_most','equals','true','false'}: raise CampaignModelError(f'{oid}: unsupported sense {sense}')
        return cls(oid,metric,sense,parse_date(raw['date']) if raw.get('date') else None,raw.get('target'),None if raw.get('note') is None else str(raw.get('note')))
    def to_dict(self): return {'objective_id':self.objective_id,'metric':self.metric,'sense':self.sense,'date':None if self.date is None else self.date.isoformat(),'target':self.target,'note':self.note}

@dataclass(frozen=True, slots=True)
class Constraint:
    constraint_id: str
    metric: str
    operator: str
    value: float | bool | str
    date: date | None = None
    note: str | None = None
    @classmethod
    def from_dict(cls, raw: Mapping[str,Any]) -> "Constraint":
        cid=str(raw.get('constraint_id','')).strip(); metric=str(raw.get('metric','')).strip(); op=str(raw.get('operator','')).strip()
        if not cid or not metric or op not in {'>=','<=','>','<','==','!=','true','false'}: raise CampaignModelError(f'invalid constraint {cid or "<missing>"}')
        if 'value' not in raw and op not in {'true','false'}: raise CampaignModelError(f'{cid}: value required')
        return cls(cid,metric,op,raw.get('value',True if op=='true' else False),parse_date(raw['date']) if raw.get('date') else None,None if raw.get('note') is None else str(raw.get('note')))
    def to_dict(self): return {'constraint_id':self.constraint_id,'metric':self.metric,'operator':self.operator,'value':self.value,'date':None if self.date is None else self.date.isoformat(),'note':self.note}

@dataclass(frozen=True, slots=True)
class Plan:
    plan_id: str
    scenario: Scenario
    actions: tuple[CampaignAction,...]
    objectives: tuple[Objective,...] = ()
    constraints: tuple[Constraint,...] = ()
    metadata: Mapping[str,Any] = field(default_factory=dict)
    schema_version: int = SCHEMA_VERSION

    @classmethod
    def from_dict(cls, raw: Mapping[str,Any]) -> "Plan":
        if int(raw.get('schema_version',SCHEMA_VERSION)) != SCHEMA_VERSION: raise CampaignModelError('unsupported plan schema_version')
        pid=str(raw.get('plan_id','')).strip()
        if not pid: raise CampaignModelError('plan_id must be nonblank')
        scenario=Scenario.from_dict(_mapping(raw.get('scenario',{}),'scenario'))
        actions=tuple(CampaignAction.from_dict(x) for x in _seq(raw.get('actions',()),'actions'))
        ids=[x.action_id for x in actions]
        if len(ids)!=len(set(ids)): raise CampaignModelError('action IDs must be unique')
        for a in actions:
            if not scenario.start_date <= a.date <= scenario.end_date: raise CampaignModelError(f'{a.action_id}: action date outside scenario')
        actions=tuple(sorted(actions,key=lambda x:(x.date,x.action_id)))
        objectives=tuple(Objective.from_dict(x) for x in raw.get('objectives',()) or ())
        constraints=tuple(Constraint.from_dict(x) for x in raw.get('constraints',()) or ())
        return cls(pid,scenario,actions,objectives,constraints,dict(_mapping(raw.get('metadata',{}),'metadata')))
    @property
    def fingerprint(self): return fingerprint('plan',self.to_dict(include_fingerprint=False))
    def to_dict(self, include_fingerprint=True):
        out={'schema_version':self.schema_version,'plan_id':self.plan_id,'scenario':self.scenario.to_dict(),
             'actions':[x.to_dict() for x in self.actions],'objectives':[x.to_dict() for x in self.objectives],
             'constraints':[x.to_dict() for x in self.constraints],'metadata':dict(self.metadata)}
        if include_fingerprint: out['fingerprint']=self.fingerprint
        return out

@dataclass(frozen=True, slots=True)
class CampaignState:
    """Immutable canonical campaign-state payload at one instant.

    v0.1 composes this from Shared CountryState + Research capability overlays +
    explicit assumptions + an optional Macro daily row. CampaignSnapshot adds the
    date and applied-assumption audit trail without changing these state fields.
    """
    country: Mapping[str,Any]
    economy: Mapping[str,Any] | None
    capabilities: Mapping[str,Any]
    markers: Mapping[str,Any] = field(default_factory=dict)
    progression: Mapping[str,Any] = field(default_factory=dict)
    @property
    def fingerprint(self): return fingerprint('campaignstate',self.to_dict(include_fingerprint=False))
    def to_dict(self,include_fingerprint=True):
        d={'country':dict(self.country),'economy':None if self.economy is None else dict(self.economy),
           'capabilities':dict(self.capabilities),'markers':dict(self.markers),'progression':dict(self.progression)}
        if include_fingerprint:d['fingerprint']=self.fingerprint
        return d

@dataclass(frozen=True, slots=True)
class CampaignSnapshot:
    date: str
    country: Mapping[str,Any]
    economy: Mapping[str,Any] | None
    capabilities: Mapping[str,Any]
    markers: Mapping[str,Any]
    applied_assumptions: tuple[str,...]
    progression: Mapping[str,Any] = field(default_factory=dict)
    @property
    def state(self)->CampaignState: return CampaignState(self.country,self.economy,self.capabilities,self.markers,self.progression)
    @property
    def fingerprint(self): return fingerprint('snapshot',self.to_dict(include_fingerprint=False))
    def to_dict(self,include_fingerprint=True):
        d={'date':self.date,'country':dict(self.country),'economy':None if self.economy is None else dict(self.economy),
           'capabilities':dict(self.capabilities),'markers':dict(self.markers),'applied_assumptions':list(self.applied_assumptions),'progression':dict(self.progression)}
        if include_fingerprint:d['fingerprint']=self.fingerprint
        return d

@dataclass(frozen=True, slots=True)
class BoundaryRecord:
    boundary_id: str
    category: str
    status: str
    detail: str
    action_id: str | None = None
    source: str | None = None
    def to_dict(self): return asdict(self)

@dataclass(frozen=True, slots=True)
class SpecialistEvaluation:
    action_id: str
    domain: str
    operation: str
    status: str
    result: Mapping[str,Any]
    provenance: Mapping[str,Any] = field(default_factory=dict)
    boundaries: tuple[BoundaryRecord,...] = ()
    def to_dict(self): return {'action_id':self.action_id,'domain':self.domain,'operation':self.operation,'status':self.status,'result':dict(self.result),'provenance':dict(self.provenance),'boundaries':[x.to_dict() for x in self.boundaries]}

@dataclass(frozen=True, slots=True)
class MetricResult:
    item_id: str
    metric: str
    date: str
    value: Any
    passed: bool | None
    rule: str
    target: Any = None
    note: str | None = None
    def to_dict(self): return asdict(self)

@dataclass(frozen=True, slots=True)
class PlanEvaluation:
    plan_id: str
    plan_fingerprint: str
    game_version: str
    source_set_sha256: str
    initial_country_fingerprint: str | None
    snapshots: tuple[CampaignSnapshot,...]
    research_results: tuple[Mapping[str,Any],...]
    macro_result: Mapping[str,Any] | None
    strategic_result: Mapping[str,Any] | None
    specialist_results: tuple[SpecialistEvaluation,...]
    objective_results: tuple[MetricResult,...]
    constraint_results: tuple[MetricResult,...]
    boundaries: tuple[BoundaryRecord,...]
    warnings: tuple[str,...]
    status: str = "EVALUATED"
    progression_result: Mapping[str,Any] | None = None
    @property
    def fingerprint(self): return fingerprint('planeval',self.to_dict(include_fingerprint=False))
    def to_dict(self,include_fingerprint=True):
        d={'schema_version':SCHEMA_VERSION,'plan_id':self.plan_id,'plan_fingerprint':self.plan_fingerprint,'game_version':self.game_version,
           'source_set_sha256':self.source_set_sha256,'initial_country_fingerprint':self.initial_country_fingerprint,
           'snapshots':[x.to_dict() for x in self.snapshots],'research_results':[dict(x) for x in self.research_results],
           'macro_result':None if self.macro_result is None else dict(self.macro_result),'strategic_result':None if self.strategic_result is None else dict(self.strategic_result),'specialist_results':[x.to_dict() for x in self.specialist_results],
           'objective_results':[x.to_dict() for x in self.objective_results],'constraint_results':[x.to_dict() for x in self.constraint_results],
           'boundaries':[x.to_dict() for x in self.boundaries],'warnings':list(self.warnings),'status':self.status,'progression_result':None if self.progression_result is None else dict(self.progression_result)}
        if include_fingerprint:d['fingerprint']=self.fingerprint
        return d

