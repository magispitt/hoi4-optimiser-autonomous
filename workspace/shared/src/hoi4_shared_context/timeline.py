from __future__ import annotations
from dataclasses import dataclass, asdict
from copy import deepcopy
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
import json, math

TIMELINE_VERSION='0.4.0'
TIMELINE_SCHEMA_VERSION=1
GAME_VERSION='1.19.2'
RESEARCH_ARITHMETIC_STATUS='SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING'
PATH_PREREQUISITE_STATUS='SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING'
TECHNOLOGY_CATALOG_PROVENANCE_SCHEMA='hoi4_shared_context.technology_catalog_provenance'
TECHNOLOGY_CATALOG_PROVENANCE_VERSION='0.1.0'
TECHNOLOGY_CATALOG_AUTHORITATIVE='AUTHORITATIVE_COMPILED_GAME_DATA'
TECHNOLOGY_CATALOG_TEST_FIXTURE='EXPLICIT_TEST_FIXTURE'
TECHNOLOGY_CATALOG_UNBOUND='UNBOUND_SYNTHETIC'

class TimelineError(ValueError): pass

def _date(v:Any)->date:
    if isinstance(v,date): return v
    s=str(v).replace('.','-'); p=[int(x) for x in s.split('-')]
    if len(p)==1:return date(p[0],1,1)
    if len(p)==2:return date(p[0],p[1],1)
    return date(*p[:3])

def _num(v:Any, *, field:str)->float:
    if isinstance(v,list):
        vals=[_num(x,field=field) for x in v]
        if not vals: raise TimelineError(f'{field}: empty numeric list')
        if max(vals)-min(vals)>1e-12: raise TimelineError(f'{field}: repeated values disagree: {vals}')
        return vals[0]
    if isinstance(v,bool) or not isinstance(v,(int,float)): raise TimelineError(f'{field} must be numeric')
    x=float(v)
    if not math.isfinite(x): raise TimelineError(f'{field} must be finite')
    return x

def _fingerprint(prefix:str,obj:Any)->str:
    raw=json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False)
    return prefix+'-'+sha256(raw.encode()).hexdigest()[:24]

def _flatten_paths(v:Any):
    if isinstance(v,list):
        for x in v: yield from _flatten_paths(x)
    elif isinstance(v,Mapping): yield v

@dataclass(frozen=True,slots=True)
class TechnologyRecord:
    id:str; research_cost:float; start_year:int|None; categories:tuple[str,...]
    enables_equipment:tuple[str,...]; enables_modules:tuple[str,...]
    prerequisite_all:tuple[str,...]=(); prerequisite_any:tuple[str,...]=()
    research_speed_factor:float=0.0
    source:str=''
    def to_dict(self): return asdict(self)

@dataclass(frozen=True,slots=True)
class TechnologyCatalogProvenance:
    game_version:str
    source_set_sha256:str
    binding_kind:str
    test_fixture_id:str|None
    catalog_content_sha256:str
    technology_record_count:int
    base_tech_cost:float
    saved_research_points_cap:float
    year_ahead_penalty_factor:float
    minimum_research_speed:float
    research_constants_source_backed:bool
    schema:str=TECHNOLOGY_CATALOG_PROVENANCE_SCHEMA
    version:str=TECHNOLOGY_CATALOG_PROVENANCE_VERSION
    def __post_init__(self):
        if self.schema!=TECHNOLOGY_CATALOG_PROVENANCE_SCHEMA or self.version!=TECHNOLOGY_CATALOG_PROVENANCE_VERSION:
            raise TimelineError('unsupported technology catalog provenance schema/version')
        if self.binding_kind not in {TECHNOLOGY_CATALOG_AUTHORITATIVE,TECHNOLOGY_CATALOG_TEST_FIXTURE,TECHNOLOGY_CATALOG_UNBOUND}:
            raise TimelineError('unsupported technology catalog provenance binding')
        if len(self.catalog_content_sha256)!=64 or any(c not in '0123456789abcdef' for c in self.catalog_content_sha256):
            raise TimelineError('technology catalog content fingerprint is malformed')
        if isinstance(self.technology_record_count,bool) or self.technology_record_count<0:
            raise TimelineError('technology catalog record count is malformed')
        if not isinstance(self.research_constants_source_backed,bool):
            raise TimelineError('technology catalog Research-constant provenance is malformed')
        nums=(self.base_tech_cost,self.saved_research_points_cap,self.year_ahead_penalty_factor,self.minimum_research_speed)
        if any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(float(x)) for x in nums):
            raise TimelineError('technology catalog Research constants are malformed')
        if self.binding_kind==TECHNOLOGY_CATALOG_AUTHORITATIVE:
            if self.game_version!=GAME_VERSION or len(self.source_set_sha256)!=64 or any(c not in '0123456789abcdef' for c in self.source_set_sha256):
                raise TimelineError('authoritative technology catalog source provenance is malformed')
            if self.test_fixture_id is not None or not self.research_constants_source_backed:
                raise TimelineError('authoritative technology catalog is not fully source-backed')
        elif self.binding_kind==TECHNOLOGY_CATALOG_TEST_FIXTURE:
            if not self.test_fixture_id or self.source_set_sha256:
                raise TimelineError('technology catalog test-fixture provenance is malformed')
        elif self.source_set_sha256 or self.test_fixture_id is not None:
            raise TimelineError('unbound technology catalog provenance is inconsistent')
    def identity_dict(self):
        return {'schema':self.schema,'version':self.version,'game_version':self.game_version,
                'source_set_sha256':self.source_set_sha256,'binding_kind':self.binding_kind,
                'test_fixture_id':self.test_fixture_id,'catalog_content_sha256':self.catalog_content_sha256,
                'technology_record_count':self.technology_record_count,
                'research_constants':{'base_tech_cost':self.base_tech_cost,
                    'saved_research_points_cap':self.saved_research_points_cap,
                    'year_ahead_penalty_factor':self.year_ahead_penalty_factor,
                    'minimum_research_speed':self.minimum_research_speed},
                'research_constants_source_backed':self.research_constants_source_backed}
    @property
    def fingerprint(self): return _fingerprint('techcatalog',self.identity_dict())
    def to_dict(self): return {**self.identity_dict(),'fingerprint':self.fingerprint}
    @classmethod
    def from_dict(cls,raw):
        if not isinstance(raw,Mapping): raise TimelineError('technology catalog provenance must be a mapping')
        try:
            constants=raw['research_constants']
            source_backed=raw['research_constants_source_backed']
            if not isinstance(source_backed,bool): raise TimelineError('technology catalog Research-constant provenance is malformed')
            out=cls(str(raw.get('game_version','')),str(raw.get('source_set_sha256','')),
                    str(raw.get('binding_kind','')),str(raw['test_fixture_id']) if raw.get('test_fixture_id') is not None else None,
                    str(raw.get('catalog_content_sha256','')),int(raw['technology_record_count']),
                    float(constants['base_tech_cost']),float(constants['saved_research_points_cap']),
                    float(constants['year_ahead_penalty_factor']),float(constants['minimum_research_speed']),
                    source_backed,str(raw.get('schema','')),str(raw.get('version','')))
        except (KeyError,TypeError,ValueError) as exc: raise TimelineError('malformed technology catalog provenance') from exc
        if raw.get('fingerprint') not in {None,out.fingerprint}: raise TimelineError('technology catalog provenance fingerprint mismatch')
        return out

class TechnologyCatalog:
    def __init__(self, compact:Mapping[str,Any], *, test_fixture_id:str|None=None):
        raw_provenance=compact.get('provenance',{})
        raw_game=str(raw_provenance.get('target_game_version',''))
        if raw_game not in {'1.19.2',''}: raise TimelineError('compiled data game version mismatch')
        raw_source=str(raw_provenance.get('source_set_sha256',''))
        defs=compact.get('defines',{}).get('NTechnology',{})
        self.base_cost=float(defs.get('BASE_TECH_COST',110)); self.saved_cap=float(defs.get('BASE_RESEARCH_POINTS_SAVED',30)); self.ahead_factor=float(defs.get('BASE_YEAR_AHEAD_PENALTY_FACTOR',2)); self.min_speed=float(defs.get('MIN_RESEARCH_SPEED',0.1))
        raw=[r for r in compact.get('records',{}).get('technology',[]) if isinstance(r,Mapping)]
        inbound:dict[str,list[str]]={}
        for r in raw:
            d=r.get('data',{})
            if not isinstance(d,Mapping): continue
            for p in _flatten_paths(d.get('path',[])):
                to=p.get('leads_to_tech')
                if to: inbound.setdefault(str(to),[]).append(str(r.get('id')))
        self.records={}
        for r in raw:
            d=r.get('data',{}); rid=str(r.get('id',''))
            if not rid or not isinstance(d,Mapping) or 'research_cost' not in d: continue
            try: cost=_num(d['research_cost'],field=f'{rid}.research_cost')
            except TimelineError: continue
            sy=d.get('start_year'); start=int(_num(sy,field=f'{rid}.start_year')) if sy is not None else None
            cats=d.get('categories',[]); cats=[cats] if isinstance(cats,str) else cats if isinstance(cats,list) else []
            ee=d.get('enable_equipments',[]); ee=[ee] if isinstance(ee,str) else ee if isinstance(ee,list) else []
            em=d.get('enable_equipment_modules',[]); em=[em] if isinstance(em,str) else em if isinstance(em,list) else []
            deps=d.get('dependencies',[]); deps=[deps] if isinstance(deps,str) else deps if isinstance(deps,list) else []
            incoming=sorted(set(inbound.get(rid,[])))
            all_req=tuple(sorted(set(map(str,deps))))
            any_req=tuple(incoming) if len(incoming)>1 else ()
            if len(incoming)==1: all_req=tuple(sorted(set(all_req+tuple(incoming))))
            rs=d.get('research_speed_factor',0.0)
            try: rsf=_num(rs,field=f'{rid}.research_speed_factor') if rs is not None else 0.0
            except TimelineError: rsf=0.0
            self.records[rid]=TechnologyRecord(rid,cost,start,tuple(sorted(set(map(str,cats)))),tuple(sorted(set(map(str,ee)))),tuple(sorted(set(map(str,em)))),all_req,any_req,rsf,str(r.get('source','')))
        constant_keys={'BASE_TECH_COST','BASE_RESEARCH_POINTS_SAVED','BASE_YEAR_AHEAD_PENALTY_FACTOR','MIN_RESEARCH_SPEED'}
        constants_source_backed=constant_keys.issubset(defs)
        catalog_payload={'records':{rid:self.records[rid].to_dict() for rid in sorted(self.records)},
                         'research_constants':{'base_tech_cost':self.base_cost,'saved_research_points_cap':self.saved_cap,
                            'year_ahead_penalty_factor':self.ahead_factor,'minimum_research_speed':self.min_speed}}
        content_sha=sha256(json.dumps(catalog_payload,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
        source_valid=len(raw_source)==64 and all(c in '0123456789abcdef' for c in raw_source)
        if test_fixture_id is not None:
            binding=TECHNOLOGY_CATALOG_TEST_FIXTURE; bound_source=''
        elif raw_game==GAME_VERSION and source_valid and constants_source_backed:
            binding=TECHNOLOGY_CATALOG_AUTHORITATIVE; bound_source=raw_source
        else:
            binding=TECHNOLOGY_CATALOG_UNBOUND; bound_source=''
        self.provenance=TechnologyCatalogProvenance(
            raw_game,bound_source,binding,test_fixture_id,content_sha,len(self.records),
            self.base_cost,self.saved_cap,self.ahead_factor,self.min_speed,constants_source_backed,
        )
    @classmethod
    def from_file(cls,path:str|Path, *, test_fixture_id:str|None=None): return cls(json.loads(Path(path).read_text(encoding='utf-8')),test_fixture_id=test_fixture_id)

@dataclass(frozen=True,slots=True)
class ResearchTask:
    technology_id:str; slot:int; not_before:date; bonus_patch_id:str|None=None
    research_speed_factor_addition:float=0.0; mio_organization_id:str|None=None
    @classmethod
    def from_dict(cls,d):
        extra=d.get('research_speed_factor_addition',0.0)
        if isinstance(extra,bool) or not isinstance(extra,(int,float)) or not math.isfinite(float(extra)):
            raise TimelineError('research_speed_factor_addition must be finite numeric')
        return cls(str(d['technology_id']),int(d['slot']),_date(d.get('not_before','1936-01-01')),str(d['bonus_patch_id']) if d.get('bonus_patch_id') else None,float(extra),str(d['mio_organization_id']) if d.get('mio_organization_id') else None)
    def to_dict(self): return {'technology_id':self.technology_id,'slot':self.slot,'not_before':self.not_before.isoformat(),'bonus_patch_id':self.bonus_patch_id,'research_speed_factor_addition':self.research_speed_factor_addition,'mio_organization_id':self.mio_organization_id}

@dataclass(frozen=True,slots=True)
class DatedCapabilityEvent:
    kind:str; id:str; completion_date:date; provenance:str='explicit_strategy_event'
    @classmethod
    def from_dict(cls,d): return cls(str(d['kind']),str(d['id']),_date(d['completion_date']),str(d.get('provenance','explicit_strategy_event')))

@dataclass(frozen=True,slots=True)
class TimelineRequest:
    end_date:date; tasks:tuple[ResearchTask,...]; events:tuple[DatedCapabilityEvent,...]=(); enforce_path_prerequisites:bool=True
    @classmethod
    def from_dict(cls,d): return cls(_date(d['end_date']),tuple(ResearchTask.from_dict(x) for x in d.get('tasks',[])),tuple(DatedCapabilityEvent.from_dict(x) for x in d.get('events',[])),bool(d.get('enforce_path_prerequisites',True)))

class ResearchTimelineOracle:
    def __init__(self,catalog:TechnologyCatalog): self.catalog=catalog
    def simulate(self,state:Mapping[str,Any],request:TimelineRequest)->dict[str,Any]:
        if str(state.get('game_version',GAME_VERSION))!=GAME_VERSION: raise TimelineError('country state game version mismatch')
        start=_date(state.get('target_date',state.get('scenario_start','1936-01-01'))); end=request.end_date
        if end<start: raise TimelineError('end_date precedes state date')
        slots=int(state.get('research_slots',0));
        if slots<1: raise TimelineError('research_slots must be positive')
        queues={i:[] for i in range(slots)}
        for t in request.tasks:
            if t.slot not in queues: raise TimelineError(f'task {t.technology_id}: slot {t.slot} outside 0..{slots-1}')
            if t.technology_id not in self.catalog.records: raise TimelineError(f'unknown technology {t.technology_id}')
            queues[t.slot].append(t)
        bonuses={str(x.get('patch_id')):dict(x) for x in state.get('research_bonus_patches',[]) if isinstance(x,Mapping) and x.get('patch_id')}
        consumed:set[str]=set(); researched=set(map(str,state.get('technologies',[])))
        completed=[]; active={}; saved={i:0.0 for i in queues}; idx={i:0 for i in queues}; warnings=[]
        base_rs=sum(float(p.get('value',0)) for p in state.get('modifier_patches',[]) if isinstance(p,Mapping) and p.get('consumer')=='research_oracle' and p.get('key')=='research_speed_factor' and isinstance(p.get('value'),(int,float)))
        dynamic_rs=0.0
        capabilities={'equipment':{},'modules':{},'technologies':{x:start.isoformat() for x in researched},'doctrines':{},'special_projects':{}}
        for ev in sorted(request.events,key=lambda x:x.completion_date):
            if ev.completion_date<start or ev.completion_date>end: continue
            if ev.kind in {'doctrine','subdoctrine'}: capabilities['doctrines'][ev.id]=ev.completion_date.isoformat()
            elif ev.kind=='special_project': capabilities['special_projects'][ev.id]=ev.completion_date.isoformat()
            else: warnings.append(f'event {ev.kind}:{ev.id} preserved but has no capability mapping')
        def prereq_ok(rec:TechnologyRecord):
            if not request.enforce_path_prerequisites:return True
            if any(x not in researched for x in rec.prerequisite_all): return False
            if rec.prerequisite_any and not any(x in researched for x in rec.prerequisite_any): return False
            return True
        def bonus_for(t:ResearchTask,rec:TechnologyRecord):
            if not t.bonus_patch_id:return (0.0,0.0,None)
            if t.bonus_patch_id in consumed: raise TimelineError(f'bonus {t.bonus_patch_id} already consumed')
            b=bonuses.get(t.bonus_patch_id)
            if not b: raise TimelineError(f'unknown research bonus patch {t.bonus_patch_id}')
            cats=set(map(str,b.get('categories',[])))
            if cats and not cats.intersection(rec.categories): raise TimelineError(f'bonus {t.bonus_patch_id} does not match {t.technology_id} categories')
            return float(b.get('bonus',0) or 0),float(b.get('ahead_reduction',0) or 0),b
        day=start
        while day<=end:
            # complete externally dated events are capability-only and do not occupy research slots.
            for s in queues:
                if s not in active:
                    if idx[s] >= len(queues[s]): saved[s]=min(self.catalog.saved_cap,saved[s]+1.0); continue
                    t=queues[s][idx[s]]; rec=self.catalog.records[t.technology_id]
                    if t.technology_id in researched: idx[s]+=1; continue
                    if day<t.not_before or not prereq_ok(rec): saved[s]=min(self.catalog.saved_cap,saved[s]+1.0); continue
                    bonus,ahead,brow=bonus_for(t,rec)
                    active[s]={'task':t,'rec':rec,'progress':0.0,'bonus':bonus,'ahead_reduction':ahead,'start':day,'saved':saved[s],'bonus_row':brow,'task_speed':t.research_speed_factor_addition}
                    saved[s]=0.0
                    # Saved days are integrated at the start-date rate. Exact executable semantics remain validation-pending.
                    if active[s]['saved']>0:
                        active[s]['progress'] += active[s]['saved'] * self._daily_rate(rec,day,base_rs+dynamic_rs+t.research_speed_factor_addition,bonus,ahead)
                if s in active:
                    a=active[s]; rec=a['rec']; a['progress'] += self._daily_rate(rec,day,base_rs+dynamic_rs+a.get('task_speed',0.0),a['bonus'],a['ahead_reduction'])
                    need=self.catalog.base_cost*rec.research_cost
                    if a['progress']+1e-12>=need:
                        researched.add(rec.id); capabilities['technologies'][rec.id]=day.isoformat()
                        for x in rec.enables_equipment: capabilities['equipment'].setdefault(x,day.isoformat())
                        for x in rec.enables_modules: capabilities['modules'].setdefault(x,day.isoformat())
                        completed.append({'technology_id':rec.id,'slot':s,'start_date':a['start'].isoformat(),'completion_date':day.isoformat(),'base_cost_points':need,'saved_days_used':a['saved'],'bonus_patch_id':a['task'].bonus_patch_id,'research_speed_factor_at_completion':base_rs+dynamic_rs+a.get('task_speed',0.0),'task_research_speed_factor_addition':a.get('task_speed',0.0),'mio_organization_id':a['task'].mio_organization_id,'research_cost_factor':rec.research_cost,'start_year':rec.start_year})
                        if a['task'].bonus_patch_id:
                            b=a['bonus_row']; uses=b.get('uses') if b else None
                            # v0.1 timeline handles one-use assignment exactly; multi-use patches stay reusable until uses are exhausted.
                            if uses is None or int(uses)<=1: consumed.add(a['task'].bonus_patch_id)
                            else:
                                # track synthetic per-patch use count
                                cnt=sum(1 for row in completed if row.get('bonus_patch_id')==a['task'].bonus_patch_id)
                                if cnt>=int(uses): consumed.add(a['task'].bonus_patch_id)
                        dynamic_rs += rec.research_speed_factor
                        idx[s]+=1; del active[s]
            day += timedelta(days=1)
        blocked=[]
        for s,q in queues.items():
            for t in q[idx[s]:]:
                if t.technology_id in researched: continue
                rec=self.catalog.records[t.technology_id]
                missing_all=[x for x in rec.prerequisite_all if x not in researched]
                missing_any=list(rec.prerequisite_any) if rec.prerequisite_any and not any(x in researched for x in rec.prerequisite_any) else []
                blocked.append({'technology_id':t.technology_id,'slot':s,'reason':'not_completed_by_end','missing_all':missing_all,'missing_any_of':missing_any})
        out={'schema_version':TIMELINE_SCHEMA_VERSION,'timeline_version':TIMELINE_VERSION,'game_version':GAME_VERSION,'start_date':start.isoformat(),'end_date':end.isoformat(),'country_tag':state.get('country_tag'),'source_state_fingerprint':state.get('fingerprint'),'research_arithmetic_status':RESEARCH_ARITHMETIC_STATUS,'path_prerequisite_status':PATH_PREREQUISITE_STATUS,'base_tech_cost':self.catalog.base_cost,'saved_research_days_cap':self.catalog.saved_cap,'base_year_ahead_penalty_factor':self.catalog.ahead_factor,'completed_research':completed,'blocked_tasks':blocked,'consumed_bonus_patch_ids':sorted(consumed),'capability_unlocks':capabilities,'warnings':warnings}
        out['fingerprint']=_fingerprint('timeline',out)
        return out

    def simulate_dynamic(self, state_schedule: Sequence[tuple[Any, Mapping[str, Any]]], request: TimelineRequest, continuation: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Simulate one continuous research schedule against dated CountryState snapshots.

        v0.4 extends the campaign-continuity contract so callers may stop at an
        arbitrary dated event boundary while one or more technologies are still
        active, then resume on the following day without replaying prior research.
        Active-task progress, task-start bonus/ahead semantics, saved-days use,
        MIO/task speed metadata and multi-use research-bonus consumption counts are
        all carried explicitly in ``continuation_state``.
        """
        rows=[(_date(d), dict(st)) for d,st in state_schedule]
        if not rows: raise TimelineError('state_schedule must be nonempty')
        rows.sort(key=lambda x:x[0])
        if any(str(st.get('game_version',GAME_VERSION))!=GAME_VERSION for _,st in rows): raise TimelineError('country state game version mismatch')
        start=rows[0][0]; end=request.end_date
        if end<start: raise TimelineError('end_date precedes first dynamic state date')
        dates=[d for d,_ in rows]
        if len(set(dates))!=len(dates): raise TimelineError('state_schedule contains duplicate effective dates')
        if any(d<start or d>end for d in dates[1:]): raise TimelineError('dynamic state date outside simulation interval')

        cont=dict(continuation or {})
        if cont:
            raw_next=cont.get('next_date')
            if raw_next is not None and _date(raw_next)!=start:
                raise TimelineError(f'continuation next_date {_date(raw_next)} does not match first dynamic state date {start}')
            raw_asof=cont.get('as_of_date')
            if raw_next is None and raw_asof is not None and _date(raw_asof)+timedelta(days=1)!=start:
                raise TimelineError('continuation must resume on the day after as_of_date')

        max_slots=max(int(st.get('research_slots',0)) for _,st in rows)
        if max_slots<1: raise TimelineError('research_slots must be positive')
        queues={i:[] for i in range(max_slots)}
        for t in request.tasks:
            if t.slot not in queues: raise TimelineError(f'task {t.technology_id}: slot {t.slot} outside 0..{max_slots-1}')
            if t.technology_id not in self.catalog.records: raise TimelineError(f'unknown technology {t.technology_id}')
            queues[t.slot].append(t)

        first=rows[0][1]
        consumed:set[str]=set(map(str,cont.get('consumed_bonus_patch_ids',())))
        researched=set(map(str,cont.get('researched_technologies',()))) | set(map(str,first.get('technologies',[])))
        completed=[]
        saved_raw=dict(cont.get('saved_days_by_slot',{}) or {})
        saved={i:float(saved_raw.get(str(i),saved_raw.get(i,0.0)) or 0.0) for i in queues}
        idx={i:0 for i in queues}
        warnings=[]
        bonus_use_counts={str(k):int(v) for k,v in dict(cont.get('bonus_use_counts',{}) or {}).items()}
        for k,v in bonus_use_counts.items():
            if v<0: raise TimelineError(f'bonus_use_counts[{k!r}] must be nonnegative')

        if 'dynamic_research_speed_factor' in cont:
            dynamic_rs=float(cont.get('dynamic_research_speed_factor',0.0) or 0.0)
        else:
            dynamic_rs=sum(self.catalog.records[x].research_speed_factor for x in researched if x in self.catalog.records)
        capabilities=deepcopy(cont.get('capability_unlocks')) if isinstance(cont.get('capability_unlocks'),Mapping) else {'equipment':{},'modules':{},'technologies':{},'doctrines':{},'special_projects':{}}
        for k in ('equipment','modules','technologies','doctrines','special_projects'): capabilities.setdefault(k,{})
        for x in researched: capabilities['technologies'].setdefault(x,start.isoformat())
        for ev in sorted(request.events,key=lambda x:x.completion_date):
            if ev.completion_date<start or ev.completion_date>end: continue
            if ev.kind in {'doctrine','subdoctrine'}: capabilities['doctrines'][ev.id]=ev.completion_date.isoformat()
            elif ev.kind=='special_project': capabilities['special_projects'][ev.id]=ev.completion_date.isoformat()
            else: warnings.append(f'event {ev.kind}:{ev.id} preserved but has no capability mapping')

        def prereq_ok(rec:TechnologyRecord):
            if not request.enforce_path_prerequisites:return True
            if any(x not in researched for x in rec.prerequisite_all): return False
            if rec.prerequisite_any and not any(x in researched for x in rec.prerequisite_any): return False
            return True
        def bonuses_for(st):
            return {str(x.get('patch_id')):dict(x) for x in st.get('research_bonus_patches',[]) if isinstance(x,Mapping) and x.get('patch_id')}
        def bonus_for(t:ResearchTask,rec:TechnologyRecord,st):
            if not t.bonus_patch_id:return (0.0,0.0,None,None)
            if t.bonus_patch_id in consumed: raise TimelineError(f'bonus {t.bonus_patch_id} already consumed')
            b=bonuses_for(st).get(t.bonus_patch_id)
            if not b: raise TimelineError(f'unknown/unavailable research bonus patch {t.bonus_patch_id} on task start date')
            cats=set(map(str,b.get('categories',[])))
            if cats and not cats.intersection(rec.categories): raise TimelineError(f'bonus {t.bonus_patch_id} does not match {t.technology_id} categories')
            uses=b.get('uses')
            uses_int=None if uses is None else int(uses)
            return float(b.get('bonus',0) or 0),float(b.get('ahead_reduction',0) or 0),b,uses_int

        # Restore active tasks only after queue/researched state is known.  The
        # request must still contain the same active technology in the same slot;
        # silently replacing an in-progress task would invent cancellation rules.
        active={}
        active_in=dict(cont.get('active_tasks',{}) or {})
        for s in queues:
            while idx[s] < len(queues[s]) and queues[s][idx[s]].technology_id in researched:
                idx[s]+=1
            raw=active_in.get(str(s),active_in.get(s))
            if raw is None: continue
            if not isinstance(raw,Mapping): raise TimelineError(f'active_tasks[{s}] must be a mapping')
            tid=str(raw.get('technology_id',''))
            if not tid: raise TimelineError(f'active_tasks[{s}] lacks technology_id')
            if tid in researched: raise TimelineError(f'active task {tid} is already researched')
            if idx[s]>=len(queues[s]) or queues[s][idx[s]].technology_id!=tid:
                raise TimelineError(f'active task {tid} is not the next declared task in slot {s}')
            task=queues[s][idx[s]]; rec=self.catalog.records[tid]
            stored_bonus_id=raw.get('bonus_patch_id')
            if (str(stored_bonus_id) if stored_bonus_id is not None else None) != task.bonus_patch_id:
                raise TimelineError(f'active task {tid} bonus_patch_id disagrees with resumed request')
            stored_task_speed=float(raw.get('research_speed_factor_addition',task.research_speed_factor_addition) or 0.0)
            if abs(stored_task_speed-float(task.research_speed_factor_addition))>1e-12:
                raise TimelineError(f'active task {tid} research_speed_factor_addition disagrees with resumed request')
            stored_mio=raw.get('mio_organization_id')
            if (str(stored_mio) if stored_mio is not None else None) != task.mio_organization_id:
                raise TimelineError(f'active task {tid} MIO organization disagrees with resumed request')
            progress=float(raw.get('progress',0.0) or 0.0)
            if not math.isfinite(progress) or progress<0: raise TimelineError(f'active task {tid} progress must be finite and nonnegative')
            active[s]={
                'task':task,'rec':rec,'progress':progress,
                'bonus':float(raw.get('bonus',0.0) or 0.0),
                'ahead_reduction':float(raw.get('ahead_reduction',0.0) or 0.0),
                'start':_date(raw.get('start_date',start)),
                'saved':float(raw.get('saved_days_used',0.0) or 0.0),
                'bonus_row':None,
                'bonus_uses':None if raw.get('bonus_uses') is None else int(raw.get('bonus_uses')),
                'task_speed':stored_task_speed,
            }

        row_i=0; current_state=rows[0][1]; known_external=set(researched)
        day=start
        while day<=end:
            while row_i+1<len(rows) and rows[row_i+1][0]<=day:
                row_i+=1; current_state=rows[row_i][1]
            slots=int(current_state.get('research_slots',0))
            if slots<1: raise TimelineError(f'{day}: research_slots must be positive')
            external=set(map(str,current_state.get('technologies',[])))
            newly_external=external-known_external
            for tid in sorted(newly_external):
                if any(v['rec'].id==tid for v in active.values()):
                    raise TimelineError(f'{day}: external state granted active research technology {tid}; cancellation/completion semantics are unresolved')
                if tid not in researched:
                    researched.add(tid); capabilities['technologies'][tid]=day.isoformat()
                    rec=self.catalog.records.get(tid)
                    if rec:
                        dynamic_rs += rec.research_speed_factor
                        for x in rec.enables_equipment: capabilities['equipment'].setdefault(x,day.isoformat())
                        for x in rec.enables_modules: capabilities['modules'].setdefault(x,day.isoformat())
                known_external.add(tid)
            base_rs=sum(
                float(p.get('value',0))
                for p in current_state.get('modifier_patches',[])
                if isinstance(p,Mapping)
                and p.get('consumer')=='research_oracle'
                and p.get('key')=='research_speed_factor'
                and isinstance(p.get('value'),(int,float))
                and p.get('origin_kind')!='technology'
            )
            for s in queues:
                if s>=slots:
                    if s in active: raise TimelineError(f'{day}: research slot {s} became unavailable while task {active[s]["rec"].id} was active')
                    continue
                if s not in active:
                    while idx[s] < len(queues[s]) and queues[s][idx[s]].technology_id in researched: idx[s]+=1
                    if idx[s] >= len(queues[s]): saved[s]=min(self.catalog.saved_cap,saved[s]+1.0); continue
                    t=queues[s][idx[s]]; rec=self.catalog.records[t.technology_id]
                    if day<t.not_before or not prereq_ok(rec): saved[s]=min(self.catalog.saved_cap,saved[s]+1.0); continue
                    bonus,ahead,brow,buses=bonus_for(t,rec,current_state)
                    active[s]={'task':t,'rec':rec,'progress':0.0,'bonus':bonus,'ahead_reduction':ahead,'start':day,'saved':saved[s],'bonus_row':brow,'bonus_uses':buses,'task_speed':t.research_speed_factor_addition}
                    saved[s]=0.0
                    if active[s]['saved']>0:
                        active[s]['progress'] += active[s]['saved'] * self._daily_rate(rec,day,base_rs+dynamic_rs+t.research_speed_factor_addition,bonus,ahead)
                if s in active:
                    a=active[s]; rec=a['rec']; a['progress'] += self._daily_rate(rec,day,base_rs+dynamic_rs+a.get('task_speed',0.0),a['bonus'],a['ahead_reduction'])
                    need=self.catalog.base_cost*rec.research_cost
                    if a['progress']+1e-12>=need:
                        researched.add(rec.id); capabilities['technologies'][rec.id]=day.isoformat()
                        for x in rec.enables_equipment: capabilities['equipment'].setdefault(x,day.isoformat())
                        for x in rec.enables_modules: capabilities['modules'].setdefault(x,day.isoformat())
                        completed.append({'technology_id':rec.id,'slot':s,'start_date':a['start'].isoformat(),'completion_date':day.isoformat(),'base_cost_points':need,'saved_days_used':a['saved'],'bonus_patch_id':a['task'].bonus_patch_id,'research_speed_factor_at_completion':base_rs+dynamic_rs+a.get('task_speed',0.0),'task_research_speed_factor_addition':a.get('task_speed',0.0),'mio_organization_id':a['task'].mio_organization_id,'research_cost_factor':rec.research_cost,'start_year':rec.start_year})
                        if a['task'].bonus_patch_id:
                            bid=a['task'].bonus_patch_id
                            bonus_use_counts[bid]=bonus_use_counts.get(bid,0)+1
                            uses=a.get('bonus_uses')
                            if uses is None or uses<=bonus_use_counts[bid]: consumed.add(bid)
                        dynamic_rs += rec.research_speed_factor
                        idx[s]+=1; del active[s]
            day += timedelta(days=1)

        blocked=[]
        for s,q in queues.items():
            for t in q[idx[s]:]:
                if t.technology_id in researched: continue
                rec=self.catalog.records[t.technology_id]
                missing_all=[x for x in rec.prerequisite_all if x not in researched]
                missing_any=list(rec.prerequisite_any) if rec.prerequisite_any and not any(x in researched for x in rec.prerequisite_any) else []
                reason='active_at_end' if s in active and active[s]['rec'].id==t.technology_id else 'not_completed_by_end'
                blocked.append({'technology_id':t.technology_id,'slot':s,'reason':reason,'missing_all':missing_all,'missing_any_of':missing_any})

        active_out={}
        for s,a in sorted(active.items()):
            active_out[str(s)]={
                'technology_id':a['rec'].id,
                'progress':a['progress'],
                'start_date':a['start'].isoformat(),
                'saved_days_used':a['saved'],
                'bonus_patch_id':a['task'].bonus_patch_id,
                'bonus':a['bonus'],
                'ahead_reduction':a['ahead_reduction'],
                'bonus_uses':a.get('bonus_uses'),
                'research_speed_factor_addition':a.get('task_speed',0.0),
                'mio_organization_id':a['task'].mio_organization_id,
            }
        continuation_state={
            'continuation_schema_version':2,
            'as_of_date':end.isoformat(),
            'next_date':(end+timedelta(days=1)).isoformat(),
            'saved_days_by_slot':{str(k):v for k,v in sorted(saved.items())},
            'active_tasks':active_out,
            'consumed_bonus_patch_ids':sorted(consumed),
            'bonus_use_counts':dict(sorted(bonus_use_counts.items())),
            'researched_technologies':sorted(researched),
            'dynamic_research_speed_factor':dynamic_rs,
            'capability_unlocks':deepcopy(capabilities),
        }
        out={'schema_version':TIMELINE_SCHEMA_VERSION,'timeline_version':TIMELINE_VERSION,'game_version':GAME_VERSION,'start_date':start.isoformat(),'end_date':end.isoformat(),'country_tag':first.get('country_tag'),'source_state_fingerprint':first.get('fingerprint'),'research_arithmetic_status':RESEARCH_ARITHMETIC_STATUS,'path_prerequisite_status':PATH_PREREQUISITE_STATUS,'base_tech_cost':self.catalog.base_cost,'saved_research_days_cap':self.catalog.saved_cap,'base_year_ahead_penalty_factor':self.catalog.ahead_factor,'completed_research':completed,'blocked_tasks':blocked,'consumed_bonus_patch_ids':sorted(consumed),'capability_unlocks':capabilities,'warnings':warnings,'dynamic_state_dates':[d.isoformat() for d,_ in rows],'continuity_status':'EXACT_ACTIVE_TASK_PROGRESS_SAVED_DAYS_AND_BONUS_STATE','continuation_state':continuation_state}
        out['fingerprint']=_fingerprint('timeline',out)
        return out

    def _daily_rate(self,rec:TechnologyRecord,day:date,research_speed_factor:float,bonus:float,ahead_reduction_years:float)->float:
        speed=max(self.catalog.min_speed,1.0+research_speed_factor+bonus)
        if rec.start_year is None:return speed
        target=date(rec.start_year,1,1)-timedelta(days=round(365*ahead_reduction_years))
        ahead=max(0,(target-day).days)/365.0
        return speed/(1.0+self.catalog.ahead_factor*ahead)

def simulate_timeline(state_path:str|Path,compact_path:str|Path,request_path:str|Path)->dict[str,Any]:
    state=json.loads(Path(state_path).read_text(encoding='utf-8')); req=TimelineRequest.from_dict(json.loads(Path(request_path).read_text(encoding='utf-8')))
    return ResearchTimelineOracle(TechnologyCatalog.from_file(compact_path)).simulate(state,req)
