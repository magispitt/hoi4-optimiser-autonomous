

from __future__ import annotations
from dataclasses import replace
from copy import deepcopy
from datetime import date
from pathlib import Path
from typing import Any, Mapping
import json, sys, zipfile, csv, re, inspect

from .materialize import ProjectMaterializer, MaterializationError
from .model import CampaignModelError, BoundaryRecord, parse_date, canonical_json
from .version import GAME_VERSION, EXPECTED_SOURCE_SET_SHA256, EXPECTED_CONTEXT_SOURCE_SHA256

class SharedInfrastructureBridge:
    def __init__(self,*,compact_path:str|Path,hoi4_source:str|Path,shared_bundle:str|Path|None=None,shared_src:str|Path|None=None):
        self.compact_path=Path(compact_path); self.hoi4_source=Path(hoi4_source); self.materializer=ProjectMaterializer()
        if shared_src is not None: src=Path(shared_src)
        elif shared_bundle is not None:
            root=self.materializer.materialize(shared_bundle,'shared'); src=self.materializer.find_src(root,'hoi4_shared_context')
        else: src=None
        if src is not None and str(src) not in sys.path: sys.path.insert(0,str(src))
        try:
            import hoi4_shared_context as _shared_pkg
            from hoi4_shared_context import CountryStateCompiler, CountryStateRequest, CountryState
            from hoi4_shared_context.country_events import CountryEventRuntime
            from hoi4_shared_context.timeline import TechnologyCatalog, ResearchTimelineOracle, TimelineRequest
            from hoi4_shared_context.macro import load_macro_constants,load_buildings,load_state_economies,country_snapshot,simulate_macro,simulate_macro_dynamic,macro_modifiers_from_country_state,normalized_macro_modifiers_from_country_state,MacroStrategy,ConstructionOrder,ProductionLineInput,TradeImportInput,CountryEconomySnapshot,MacroEconomyEvent
            from hoi4_shared_context.clausewitz import ClausewitzParser, Block, Assignment, Bare, scalar
        except Exception as exc: raise CampaignModelError(f'cannot import Shared Context v0.12: {exc}') from exc
        if not str(getattr(_shared_pkg,'__version__','')).startswith('0.12'):
            raise CampaignModelError(f'expected Shared Context v0.12.x, got {getattr(_shared_pkg,"__version__",None)!r}')
        self.CountryStateCompiler=CountryStateCompiler; self.CountryStateRequest=CountryStateRequest; self.CountryState=CountryState; self.CountryEventRuntime=CountryEventRuntime
        self.TechnologyCatalog=TechnologyCatalog; self.ResearchTimelineOracle=ResearchTimelineOracle; self.TimelineRequest=TimelineRequest
        self._macro=dict(load_macro_constants=load_macro_constants,load_buildings=load_buildings,load_state_economies=load_state_economies,country_snapshot=country_snapshot,simulate_macro=simulate_macro,simulate_macro_dynamic=simulate_macro_dynamic,macro_modifiers_from_country_state=macro_modifiers_from_country_state,normalized_macro_modifiers_from_country_state=normalized_macro_modifiers_from_country_state,MacroStrategy=MacroStrategy,ConstructionOrder=ConstructionOrder,ProductionLineInput=ProductionLineInput,TradeImportInput=TradeImportInput,CountryEconomySnapshot=CountryEconomySnapshot,MacroEconomyEvent=MacroEconomyEvent)
        self._cw=dict(ClausewitzParser=ClausewitzParser,Block=Block,Assignment=Assignment,Bare=Bare,scalar=scalar)
        self.compact=json.loads(self.compact_path.read_text(encoding='utf-8'))
        got=str(self.compact.get('provenance',{}).get('source_set_sha256',''))
        if got!=EXPECTED_SOURCE_SET_SHA256: raise CampaignModelError(f'compiled source-set mismatch: {got}')
        self.timeline=ResearchTimelineOracle(TechnologyCatalog(self.compact))
        self.country_compiler=CountryStateCompiler(self.hoi4_source,self.compact_path)
        self.country_event_runtime=CountryEventRuntime(self.country_compiler)
        self._raw_root=None; self._macro_catalog=None; self._country_compile_cache={}
    def close(self):
        self.materializer.close()
        self._macro_catalog=None
        self._raw_root=None
        self._country_compile_cache={}
        self.timeline=None
        self.compact=None
    def __enter__(self): return self
    def __exit__(self,*args): self.close()
    def compile_country(self,request:Mapping[str,Any])->dict[str,Any]:
        key=canonical_json(request)
        cached=self._country_compile_cache.get(key)
        if cached is not None:
            return deepcopy(cached)
        state=self.country_compiler.compile(self.CountryStateRequest.from_dict(request))
        out=state.to_dict()
        if out['source_set_sha256']!=EXPECTED_CONTEXT_SOURCE_SHA256: raise CampaignModelError('country-state context-source hash mismatch')
        self._country_compile_cache[key]=deepcopy(out)
        return deepcopy(out)
    def compile_strategy_state(self,base_request:Mapping[str,Any],*,target_date:date,completed_focuses=(),add_ideas=(),remove_ideas=(),focus_effect_policy:str='apply_supported'):
        req=deepcopy(dict(base_request))
        req["target_date"]=target_date.isoformat()
        req["focus_effect_policy"]=str(focus_effect_policy)
        ov=deepcopy(dict(req.get("overlay",{}) or {}))
        ov["complete_focuses"]=list(dict.fromkeys([*map(str,ov.get("complete_focuses",()) or ()),*map(str,completed_focuses)]))
        ov["add_ideas"]=sorted(set(map(str,ov.get("add_ideas",()) or ()))|set(map(str,add_ideas)))
        ov["remove_ideas"]=sorted(set(map(str,ov.get("remove_ideas",()) or ()))|set(map(str,remove_ideas)))
        req["overlay"]=ov
        return self.compile_country(req)
    def recompile_overlay_state(self,base_request:Mapping[str,Any],state:Mapping[str,Any],at:date)->dict[str,Any]:
        """Recompile a dated CountryState after organic capability changes.

        This is the bridge used after Research/strategic transitions so typed
        modifier ledgers are regenerated from the authoritative Shared resolver
        instead of mutating a stale pre-transition ledger.
        """
        req=deepcopy(dict(base_request)); req['target_date']=at.isoformat(); req['focus_effect_policy']='record_only'
        ov=deepcopy(dict(req.get('overlay',{}) or {}))
        ov['complete_focuses']=list(map(str,state.get('completed_focuses',()) or ()))
        ov['add_technologies']=sorted(set(map(str,state.get('technologies',()) or ())))
        ov['add_ideas']=sorted(set(map(str,state.get('ideas',()) or ())))
        ov['complete_special_projects']=sorted(set(map(str,state.get('special_projects',()) or ())))
        ov['add_grand_doctrines']=sorted(set(map(str,state.get('grand_doctrines',()) or ())))
        ov['add_subdoctrines']=sorted(set(map(str,state.get('subdoctrines',()) or ())))
        ov['doctrine_mastery']=deepcopy(dict(state.get('doctrine_mastery',{}) or {}))
        ov['set_research_slots']=int(state.get('research_slots',0) or 0)
        if state.get('mio_selection') is not None: ov['mio_selection']=deepcopy(state.get('mio_selection'))
        for k in ('equipment_stat_factors','equipment_add_stats','resource_additions'):
            if state.get(k): ov[k]=deepcopy(dict(state.get(k) or {}))
        req['overlay']=ov
        out=self.compile_country(req)
        # Preserve campaign-ledger fields that are not strategy-overlay inputs.
        for k in ('stability','war_support','political_power','command_power','convoys','flags','variables'):
            if k in state: out[k]=deepcopy(state[k])
        for k in ('scheduled_country_events','timed_ideas','event_schedule_sequence'):
            if k in state and bool(state[k]): out[k]=deepcopy(state[k])
        return out
    def research(self,state:Mapping[str,Any],payload:Mapping[str,Any])->dict[str,Any]:
        return self.timeline.simulate(state,self.TimelineRequest.from_dict(payload))
    def research_dynamic(self,state_schedule,payload:Mapping[str,Any],continuation=None)->dict[str,Any]:
        return self.timeline.simulate_dynamic(state_schedule,self.TimelineRequest.from_dict(payload),continuation)
    def _materialize_raw(self)->Path:
        if self._raw_root is not None:return self._raw_root
        if self.hoi4_source.is_dir():
            self._raw_root=self.hoi4_source
        elif zipfile.is_zipfile(self.hoi4_source):
            # Macro v0.2 needs only defines, building definitions and state
            # histories. Selective extraction avoids expanding the entire HOI4
            # source archive for every campaign-evaluation process.
            root=self.materializer.temp_dir('raw-macro')
            wanted_exact={'common/defines/00_defines.lua','common/buildings/00_buildings.txt','map/definition.csv'}
            with zipfile.ZipFile(self.hoi4_source) as z:
                names=[]
                for name in z.namelist():
                    clean=name.lstrip('./')
                    if clean in wanted_exact or clean.startswith('history/states/') or clean.startswith('common/state_category/'):
                        names.append(name)
                if not any(n.lstrip('./')=='common/defines/00_defines.lua' for n in names):
                    raise CampaignModelError('raw source ZIP missing common/defines/00_defines.lua')
                if not any(n.lstrip('./')=='common/buildings/00_buildings.txt' for n in names):
                    raise CampaignModelError('raw source ZIP missing common/buildings/00_buildings.txt')
                for name in names:
                    z.extract(name,root)
            # Handle archives whose members carry a leading ./ by locating the
            # common/history root actually produced.
            hits=list(root.rglob('common/defines/00_defines.lua'))
            if len(hits)!=1: raise CampaignModelError('could not resolve selectively extracted HOI4 raw root')
            self._raw_root=hits[0].parents[2]
        else: raise CampaignModelError('macro requires HOI4 raw directory or ZIP')
        return self._raw_root
    def raw_source_root(self)->Path:
        """Return the selectively materialized HOI4 raw-source root.

        The bridge remains the only Project layer that knows how the authoritative
        source ZIP is laid out.  Consumers may inspect source-backed campaign
        legality data without requiring a second full extraction.
        """
        return self._materialize_raw()

    def construction_site_catalog(self,country_tag:str,*,core_only:bool=True)->tuple[dict[str,Any],...]:
        """Compile source-backed state construction-site facts.

        This intentionally exposes only facts needed by the Orchestrator's
        placement generator: baseline ownership/core, category shared slots,
        baseline shared-slot buildings, infrastructure, province-coastal status,
        and exact per-building state maxima/coastal requirements.  Dynamic
        campaign slot changes remain explicit caller events rather than guessed.
        """
        root=self._materialize_raw(); cw=self._cw; P=cw['ClausewitzParser']; Block=cw['Block']; Assignment=cw['Assignment']; Bare=cw['Bare']; scalar=cw['scalar']
        tag=str(country_tag).upper().strip()
        if not tag: raise CampaignModelError('construction_site_catalog requires country tag')
        # State-category shared-slot caps.
        categories={}
        cat_dir=root/'common/state_category'
        if not cat_dir.exists(): raise CampaignModelError('raw source missing common/state_category')
        for path in sorted(cat_dir.glob('*.txt')):
            try: rr=P().parse(path.read_text(encoding='utf-8-sig',errors='replace'))
            except Exception as exc: raise CampaignModelError(f'cannot parse state category {path.name}: {exc}') from exc
            group=rr.getone('state_categories')
            if not isinstance(group,Block): continue
            for a in group.assignments():
                if isinstance(a.value,Block):
                    v=scalar(a.value.getone('local_building_slots'),None)
                    if isinstance(v,(int,float)) and not isinstance(v,bool): categories[str(a.key)]=int(v)
        if not categories: raise CampaignModelError('no state categories compiled')
        constants,buildings,_=self.macro_catalog()
        shared_ids={k for k,v in buildings.items() if bool(v.shares_slots)}
        # Province coastal flag from the authoritative map definition table.
        coastal={}
        def_path=root/'map/definition.csv'
        if not def_path.exists(): raise CampaignModelError('raw source missing map/definition.csv')
        with def_path.open(encoding='utf-8-sig',errors='replace',newline='') as fh:
            for row in csv.reader(fh,delimiter=';'):
                if len(row)>=6 and str(row[0]).isdigit(): coastal[int(row[0])]=str(row[5]).strip().lower()=='true'
        def baseline(block):
            return Block(tuple(x for x in block.items if not (isinstance(x,Assignment) and re.fullmatch(r'\d{4}\.\d{1,2}\.\d{1,2}',str(x.key)))))
        out=[]
        for path in sorted((root/'history/states').glob('*.txt')):
            try: rr=P().parse(path.read_text(encoding='utf-8-sig',errors='replace'))
            except Exception: continue
            st=rr.getone('state')
            if not isinstance(st,Block): continue
            sid=scalar(st.getone('id'),None); cat=scalar(st.getone('state_category'),None)
            if not isinstance(sid,(int,float)) or isinstance(sid,bool) or not isinstance(cat,str): continue
            hist=st.getone('history'); owner=None; is_core=False; infra=0; levels={}; extra_slots=0
            if isinstance(hist,Block):
                h=baseline(hist); owner=scalar(h.getone('owner'),None)
                for a in h.assignments():
                    if a.key=='add_core_of' and str(scalar(a.value,''))==tag: is_core=True
                    elif a.key=='add_extra_state_shared_building_slots':
                        v=scalar(a.value,0)
                        if isinstance(v,(int,float)) and not isinstance(v,bool): extra_slots+=int(v)
                bb=h.getone('buildings')
                if isinstance(bb,Block):
                    for a in bb.assignments():
                        v=scalar(a.value,None)
                        if isinstance(v,(int,float)) and not isinstance(v,bool):
                            if a.key=='infrastructure': infra=int(v)
                            else: levels[str(a.key)]=int(v)
            if str(owner or '')!=tag: continue
            if core_only and not is_core: continue
            prov=st.getone('provinces'); province_ids=[]
            if isinstance(prov,Block):
                for item in prov.items:
                    if isinstance(item,Bare):
                        v=scalar(item.value,None)
                        if isinstance(v,(int,float)) and not isinstance(v,bool): province_ids.append(int(v))
            shared_cap=int(categories.get(str(cat),0))+int(extra_slots)
            shared_used=sum(max(0,int(levels.get(k,0))) for k in shared_ids)
            build_caps={}
            for bid in ('industrial_complex','arms_factory','dockyard'):
                spec=buildings.get(bid)
                if spec is None: continue
                build_caps[bid]={'state_max':None if spec.state_max is None else int(spec.state_max),'only_coastal':bool(spec.only_coastal),'shares_slots':bool(spec.shares_slots),'current_level':int(levels.get(bid,0))}
            out.append({
                'state_id':int(sid),'source_file':path.name,'state_category':str(cat),'owner':tag,'is_core':bool(is_core),
                'infrastructure_level':int(infra),'shared_slots':shared_cap,'shared_slots_used':shared_used,
                'free_shared_slots':max(0,shared_cap-shared_used),'coastal':any(bool(coastal.get(x,False)) for x in province_ids),
                'province_count':len(province_ids),'coastal_province_count':sum(1 for x in province_ids if coastal.get(x,False)),
                'building_levels':dict(sorted(levels.items())),'building_caps':build_caps,
                'slot_source':'state_category.local_building_slots + baseline add_extra_state_shared_building_slots',
                'coastal_source':'map/definition.csv province coastal flag',
            })
        return tuple(sorted(out,key=lambda x:int(x['state_id'])))

    def macro_catalog(self):
        if self._macro_catalog is not None:return self._macro_catalog
        root=self._materialize_raw(); m=self._macro
        constants=m['load_macro_constants'](root/'common/defines/00_defines.lua')
        buildings=m['load_buildings'](root/'common/buildings/00_buildings.txt')
        states=m['load_state_economies'](root/'history/states')
        self._macro_catalog=(constants,buildings,states); return self._macro_catalog
    def initial_economy(self,country_tag:str):
        constants,buildings,states=self.macro_catalog(); snapshot=self._macro['country_snapshot']
        if len(inspect.signature(snapshot).parameters)>=4:
            return snapshot(states,country_tag,constants,buildings)
        return snapshot(states,country_tag,constants)
    def parse_macro_strategy(self,p:Mapping[str,Any]):
        C=self._macro['ConstructionOrder']; P=self._macro['ProductionLineInput']; T=self._macro['TradeImportInput']; S=self._macro['MacroStrategy']
        cons=[]
        for x in p.get('construction',()) or ():
            cons.append(C(str(x['order_id']),str(x['building_id']),int(x.get('quantity',1)),int(x.get('infrastructure_level',0)),parse_date(x['start_date']) if x.get('start_date') else None))
        lines=[]
        for x in p.get('production_lines',()) or ():
            r=x.get('resources_per_unit',{}) or {}; rp=tuple(sorted((str(k),float(v)) for k,v in dict(r).items()))
            lines.append(P(str(x['line_id']),str(x['equipment_id']),float(x['unit_ic']),int(x['factories']),None if x.get('efficiency') is None else float(x['efficiency']),rp,parse_date(x['start_date']) if x.get('start_date') else None,str(x.get('factory_type','mil')),float(x.get('availability_factor',1.0)),None if x.get('mio_organization_id') is None else str(x.get('mio_organization_id'))))
        trades=[]
        for x in p.get('trade_imports',()) or ():
            trades.append(T(str(x['trade_id']),str(x['resource']),int(x.get('civilian_factories',0)),None if x.get('requested_amount') is None else float(x.get('requested_amount')),float(x.get('delivery_factor',1.0)),parse_date(x['start_date']) if x.get('start_date') else None,parse_date(x['end_date']) if x.get('end_date') else None,None if x.get('partner') is None else str(x.get('partner'))))
        stock=tuple(sorted((str(k),float(v)) for k,v in dict(p.get('stockpiles',{}) or {}).items()))
        return S(start_date=parse_date(p['start_date']),end_date=parse_date(p['end_date']),consumer_goods_ratio=float(p['consumer_goods_ratio']),trade_factory_cost=int(p.get('trade_factory_cost',0)),construction=tuple(cons),production_lines=tuple(lines),stockpiles=stock,fuel=None if p.get('fuel') is None else float(p['fuel']),oil_for_fuel=float(p.get('oil_for_fuel',0.0)),fuel_consumption_per_day=float(p.get('fuel_consumption_per_day',0.0)),trade_imports=tuple(trades),trade_factory_income=int(p.get('trade_factory_income',0)))
    def macro(self,state:Mapping[str,Any],payload:Mapping[str,Any])->dict[str,Any]:
        """Evaluate one Macro segment through the dynamic v0.5 engine.

        The legacy static Shared ``simulate_macro`` surface predates dated
        source consumer-goods/fuel/resource modifiers.  Routing the bridge
        through one-row ``macro_dynamic`` keeps direct callers on the same
        authoritative arithmetic used by CampaignEvaluator.
        """
        at=parse_date(payload['start_date'])
        return self.macro_dynamic([(at,state)],payload,None,())
    def macro_dynamic(self,state_schedule,payload:Mapping[str,Any],continuation=None,economy_events=())->dict[str,Any]:
        if not state_schedule: raise CampaignModelError('macro_dynamic requires at least one dated state')
        constants,buildings,_=self.macro_catalog(); initial=self.initial_economy(str(state_schedule[0][1]['country_tag']))
        strategy=self.parse_macro_strategy(payload)
        rows=[]; unsupported=set()
        fixed=dict(payload.get('fixed_macro_modifiers',{}) or {})
        accepted={'construction_speed_factor','construction_speed_industrial_complex_factor','construction_speed_arms_factory_factor','construction_speed_dockyard_factor','construction_speed_powered_factor','industrial_capacity_factory','industrial_capacity_dockyard','industrial_capacity_factory_powered','industrial_capacity_dockyard_powered','factory_energy_consumption','energy_gain_factor','out_of_power_impact_factor','production_efficiency_cap_factor','production_efficiency_gain_factor','production_start_efficiency_factor','consumer_goods_ratio','consumer_goods_factor','fuel_gain_factor','fuel_gain_factor_from_states','max_fuel_factor','export_fraction','local_resources_factor'}
        for k in fixed:
            if k not in accepted: raise CampaignModelError(f'unsupported fixed macro modifier {k}')
        for d,state in state_schedule:
            mods,bad=self._macro['normalized_macro_modifiers_from_country_state'](state); unsupported.update(bad)
            for k,v in fixed.items(): mods[k]=float(v)
            rows.append((d,mods))
        events=[self._macro['MacroEconomyEvent'](parse_date(x['date']),str(x['building_id']),int(x['delta']),str(x.get('source','campaign')),str(x.get('placement_status','unspecified'))) if isinstance(x,Mapping) else x for x in (economy_events or ())]
        out=self._macro['simulate_macro_dynamic'](initial,strategy,buildings,rows,constants=constants,continuation_state=continuation,economy_events=events).to_dict()
        out['unsupported_macro_modifier_keys']=sorted(set(out.get('unsupported_macro_modifier_keys',()))|unsupported)
        return out

