

from __future__ import annotations
from dataclasses import asdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
from typing import Any,Mapping
import json,sys,math

from .fieldability import ForceBaselineCompiler, template_training_time_from_candidate, fieldable_force_quantity
from .force_ledger import ContinuousForceLedger, TrainingOrder, EquipmentFlow, ForceDemandEvent, ManpowerPolicyChange, equipment_flows_from_macro_history, FORCE_LEDGER_VERSION
from .operational import OperationalTheatreEngine, OPERATIONAL_VERSION, OPERATIONAL_STATUS, MOVEMENT_STATUS, LOGISTICS_STATUS, STATE_CARRYOVER_STATUS, PersistentTheatreEngine, PERSISTENT_THEATRE_VERSION, PERSISTENT_THEATRE_STATUS, TERRITORIAL_STATUS, REINFORCEMENT_STATUS, CARRYOVER_STATUS, SUPPLY_ROUTE_STATUS, REPLACEMENT_HANDOFF_STATUS, OperationalPolicySearchEngine, POLICY_SEARCH_VERSION, POLICY_SEARCH_STATUS, POLICY_SEARCH_BOUNDARY, OperationalRollingHorizonSearch, ACTION_SEARCH_VERSION, ACTION_SEARCH_STATUS, ACTION_SEARCH_BOUNDARY, ACTION_GENERATION_STATUS, FUTURE_SIGNATURE_STATUS, RETREAT_STATUS, ContingentOperationalPolicySearchEngine, CONTINGENT_SEARCH_VERSION, CONTINGENT_SEARCH_STATUS, CONTINGENT_SEARCH_BOUNDARY, CONDITIONAL_POLICY_STATUS, OPPONENT_RESPONSE_STATUS

from .operational_air import ContingentFighterAllocationSearchEngine, FIGHTER_ALLOCATION_VERSION, FIGHTER_ALLOCATION_STATUS, FIGHTER_ALLOCATION_BOUNDARY, FIGHTER_OPPONENT_STATUS, AIR_BRANCH_STATUS
from .cas_land import apply_cas_result_to_land_battle, CAS_LAND_BRIDGE_VERSION, CAS_LAND_BRIDGE_STATUS, CAS_TARGET_DISTRIBUTION_STATUS
from .synchronized_cas_land import simulate_synchronized_cas_land, SYNC_CAS_LAND_VERSION, SYNC_CAS_LAND_STATUS, SYNC_INTERVAL_STATUS, LAND_CONTINUATION_STATUS
from .land_air import LandAirCouplingAdapter, LandAirDefines, LandAirModifierResolver, LandAirPressureScenario, LAND_AIR_COUPLING_VERSION, LAND_AIR_COUPLING_STATUS, LAND_AIR_PRESSURE_STATUS, LAND_AIR_AA_STATUS, LAND_AIR_SPEED_STATUS, LAND_AIR_MODIFIER_STATUS, LAND_AIR_ROBUSTNESS_STATUS
from .materialize import ProjectMaterializer
from .model import CampaignModelError, BoundaryRecord, SpecialistEvaluation
from .registry import SpecialistOracleRegistry
from .version import EXPECTED_SOURCE_SET_SHA256

class ProjectOracleBridge:
    """Thin dispatcher into the existing Project designers/combat oracles.

    It owns source materialization, explicit input translation, and provenance only.
    It intentionally contains no design or combat formula.
    """
    def __init__(self,*,compact_path:str|Path,compact_data:Mapping[str,Any]|None=None,
                 land_designer_bundle:str|Path|None=None,land_adapter_source:str|Path|None=None,land_combat_source:str|Path|None=None,
                 air_designer_bundle:str|Path|None=None,air_combat_bundle:str|Path|None=None,
                 ship_designer_bundle:str|Path|None=None,naval_combat_bundle:str|Path|None=None,
                 hoi4_source:str|Path|None=None):
        self.compact_path=Path(compact_path)
        self.compact=dict(compact_data) if compact_data is not None else json.loads(self.compact_path.read_text(encoding='utf-8'))
        self.force_baseline_compiler=ForceBaselineCompiler(hoi4_source,self.compact) if hoi4_source is not None else None
        if str(self.compact.get('provenance',{}).get('source_set_sha256',''))!=EXPECTED_SOURCE_SET_SHA256: raise CampaignModelError('project bridge compact source mismatch')
        self.m=ProjectMaterializer(); self.paths={}; self.designer_srcs={}; self._inserted_sys_paths=[]; self._frontier_cache={}
        for key,path,pkg in [('land_designer',land_designer_bundle,'hoi4_land_designer'),('air_designer',air_designer_bundle,'hoi4_air_designer'),('ship_designer',ship_designer_bundle,'hoi4_ship_designer')]:
            if path:
                root=self.m.materialize(path,key); src=self.m.find_src(root,pkg); self.paths[key]=root; self.designer_srcs[key]=src
        # IMPORTANT: do not prepend Designer source trees here. Shared/Research/Macro
        # may still import their own dependencies during campaign evaluation. A
        # specialist path is activated lazily only when that specialist is called.
        self.land_adapter=self._load_combat(land_adapter_source,'land_adapter','land_combat_adapter.py') if land_adapter_source else None
        if self.land_adapter is not None and not str(getattr(self.land_adapter,'ADAPTER_VERSION','')).startswith('1.0'):
            raise CampaignModelError('land adapter version mismatch: expected 1.0.x')
        self.land_combat=self._load_combat(land_combat_source,'land_combat','land_combat_simulator.py') if land_combat_source else None
        self.air_combat=self._load_combat(air_combat_bundle,'air_combat','air_combat_simulator.py') if air_combat_bundle else None
        self.air_cas=self._load_air_cas_module() if self.air_combat is not None else None
        self.air_cas_opposition=self._load_air_cas_opposition_module() if self.air_combat is not None else None
        self.naval_combat=self._load_combat(naval_combat_bundle,'naval_combat','naval_combat_simulator.py') if naval_combat_bundle else None
    def _ensure_designer_path(self,key:str)->None:
        src=self.designer_srcs.get(key)
        if src is None: raise CampaignModelError(f'{key} is not configured')
        value=str(src)
        if value not in sys.path:
            sys.path.insert(0,value); self._inserted_sys_paths.append(value)

    def close(self):
        if self.force_baseline_compiler is not None:
            self.force_baseline_compiler.close(); self.force_baseline_compiler=None
        self.m.close()
        for p in self._inserted_sys_paths:
            while p in sys.path: sys.path.remove(p)
        self._inserted_sys_paths.clear()
        self.compact=None
    def _load_combat(self,path,key,name):
        p=Path(path)
        # Direct single-Python source (Land) can be loaded without bundle extraction.
        txt=p.read_text(encoding='utf-8',errors='replace') if p.is_file() else ''
        if p.is_file() and 'BEGIN FILE:' not in txt and ('def ' in txt or 'class ' in txt):
            # Project-compatible Python sources often carry a .txt extension.
            # importlib's file loader will not infer Python semantics from that
            # suffix, so materialize a byte-identical temporary .py file.
            root=self.m.temp_dir(key)
            target=root/name
            target.write_text(txt,encoding='utf-8')
        else:
            root=self.m.materialize(p,key); target=self.m.find_file(root,name)
        if str(target.parent) not in sys.path:
            sys.path.insert(0,str(target.parent))
        spec=spec_from_file_location(f'_hoi4_{key}',target)
        if spec is None or spec.loader is None: raise CampaignModelError(f'cannot load {target}')
        mod=module_from_spec(spec); sys.modules[spec.name]=mod; spec.loader.exec_module(mod)
        expected={'land_combat':'2.9','air_combat':'2.7','naval_combat':'2.2'}.get(key)
        if expected and not str(getattr(mod,'__version__','')).startswith(expected):
            raise CampaignModelError(f'{key} version mismatch: expected {expected}.x, got {getattr(mod,"__version__",None)!r}')
        return mod

    def _load_air_cas_module(self):
        target=Path(getattr(self.air_combat,'__file__','')).resolve().parent/'air_cas.py'
        if not target.is_file():
            raise CampaignModelError(f'Air Combat v2.7 bundle lacks required CAS kernel: {target}')
        spec=spec_from_file_location('_hoi4_air_cas',target)
        if spec is None or spec.loader is None:
            raise CampaignModelError(f'cannot load {target}')
        mod=module_from_spec(spec); sys.modules[spec.name]=mod; spec.loader.exec_module(mod)
        return mod

    def _load_air_cas_opposition_module(self):
        target=Path(getattr(self.air_combat,'__file__','')).resolve().parent/'air_cas_opposition.py'
        if not target.is_file():
            raise CampaignModelError(f'Air Combat v2.7 bundle lacks required CAS opposition kernel: {target}')
        spec=spec_from_file_location('_hoi4_air_cas_opposition',target)
        if spec is None or spec.loader is None:
            raise CampaignModelError(f'cannot load {target}')
        mod=module_from_spec(spec); sys.modules[spec.name]=mod; spec.loader.exec_module(mod)
        return mod

    @staticmethod
    def _frontier_cache_key(domain:str,context:Mapping[str,Any],request:Mapping[str,Any],extra:Mapping[str,Any]|None=None)->str:
        payload={'domain':domain,'context':dict(context),'request':dict(request),'extra':dict(extra or {})}
        return json.dumps(payload,sort_keys=True,separators=(',',':'))

    @staticmethod
    def _air_context(country:Mapping[str,Any],overrides:Mapping[str,Any]|None=None):
        m=country.get('mio_selection') or {}; out={'game_version':'1.19.2','enabled_dlcs':country.get('enabled_dlcs',[]),'technologies':country.get('technologies',[]),'completed_special_projects':country.get('special_projects',[]),'explicitly_unlocked_modules':[],'explicitly_unlocked_airframes':[],'mio_organization_id':m.get('organization_id'),'mio_traits':m.get('traits',[]),'mio_policies':m.get('policies',[]),'equipment_stat_factors':country.get('equipment_stat_factors',{}),'equipment_add_stats':country.get('equipment_add_stats',{}),'resource_additions':country.get('resource_additions',{})}; out.update(dict(overrides or {})); return out
    @staticmethod
    def _ship_context(country:Mapping[str,Any],overrides:Mapping[str,Any]|None=None):
        m=country.get('mio_selection') or {}; out={'game_version':'1.19.2','enabled_dlcs':country.get('enabled_dlcs',[]),'technologies':country.get('technologies',[]),'ideas':country.get('ideas',[]),'completed_special_projects':country.get('special_projects',[]),'explicitly_unlocked_modules':[],'explicitly_unlocked_hulls':[],'mio_organization_id':m.get('organization_id'),'mio_traits':m.get('traits',[]),'mio_policies':m.get('policies',[]),'equipment_stat_factors':country.get('equipment_stat_factors',{}),'equipment_add_stats':country.get('equipment_add_stats',{}),'resource_additions':country.get('resource_additions',{})}; out.update(dict(overrides or {})); return out
    @staticmethod
    def _land_context(country:Mapping[str,Any],overrides:Mapping[str,Any]|None=None):
        batt={'game_version':'1.19.2','technologies':country.get('technologies',[]),'doctrines':sorted(set(country.get('grand_doctrines',[]))|set(country.get('subdoctrines',[]))),'direct_stat_additions':{},'equipment_stat_factors':country.get('equipment_stat_factors',{}),'division_stat_modifiers':{},'terrain_modifiers':{}}
        out={'game_version':'1.19.2','battalion_context':batt,'stat_additions':{},'stat_factors':{},'terrain_modifiers':{}}; out.update(dict(overrides or {})); return out
    @staticmethod
    def _land_legality(country:Mapping[str,Any],overrides:Mapping[str,Any]|None=None):
        out={'technologies':country.get('technologies',[]),'enabled_dlcs':country.get('enabled_dlcs',[]),'enabled_subunits':[],'disabled_subunits':[]}; out.update(dict(overrides or {})); return out
    def registry(self)->SpecialistOracleRegistry:
        r=SpecialistOracleRegistry()
        if 'air_designer' in self.paths:
            r.register('air','generate_pareto',self._air_generate_pareto)
            if self.air_combat:
                r.register('air','optimize_equal_ic_vs_reference',self._air_optimize_equal_ic_vs_reference)
                r.register('air','optimize_budget_campaign_vs_reference',self._air_optimize_budget_campaign_vs_reference)
                r.register('air','optimize_stockpile_campaign_vs_reference',self._air_optimize_stockpile_campaign_vs_reference)
        if 'ship_designer' in self.paths:
            r.register('naval','generate_pareto',self._ship_generate_pareto)
            if self.naval_combat:
                r.register('naval','optimize_budget_vs_reference',self._naval_optimize_budget_vs_reference)
                r.register('naval','optimize_stockpile_vs_reference',self._naval_optimize_stockpile_vs_reference)
        if 'land_designer' in self.paths:
            r.register('land','generate_pareto',self._land_generate_pareto)
            if self.land_combat and self.land_adapter:
                r.register('land','optimize_budget_vs_reference',self._land_optimize_budget_vs_reference)
                r.register('land','optimize_stockpile_vs_reference',self._land_optimize_stockpile_vs_reference)
                r.register('land','optimize_fieldable_vs_reference',self._land_optimize_fieldable_vs_reference)
        if self.air_combat:
            r.register('air','equal_ic',self._air_equal_ic)
            if self.air_cas is not None:
                r.register('air','cas_mission',self._air_cas_mission)
                if self.air_cas_opposition is not None:
                    r.register('air','cas_opposition_campaign',self._air_cas_opposition_campaign)
                if self.land_combat is not None:
                    r.register('operational','cas_land_battle',self._operational_cas_land_battle)
                    if self.air_cas_opposition is not None:
                        r.register('operational','cas_opposed_land_battle',self._operational_cas_opposed_land_battle)
                        r.register('operational','cas_synchronized_land_battle',self._operational_cas_synchronized_land_battle)
            r.register('operational','search_fighter_allocations',self._operational_search_fighter_allocations)
        if self.land_combat:r.register('land','combat',self._land_combat)
        if self.land_combat:
            r.register('operational','breakthrough_corridor',self._operational_breakthrough_corridor)
            r.register('operational','persistent_theatre',self._operational_persistent_theatre)
            r.register('operational','search_policies',self._operational_search_policies)
            r.register('operational','search_actions',self._operational_search_actions)
            r.register('operational','search_contingent',self._operational_search_contingent)
        r.register('operational','air_superiority_land_effect',self._operational_air_superiority_land_effect)
        r.register('operational','air_superiority_land_effect_robust',self._operational_air_superiority_land_effect_robust)
        if self.naval_combat:r.register('naval','battle',self._naval_battle)
        if self.force_baseline_compiler is not None:
            r.register('force','continuous_ledger',self._force_continuous_ledger)
            r.register('force','continuous_ledger_resume',self._force_continuous_ledger_resume)
        return r
    @staticmethod
    def _summary_result(action_id,domain,op,result,prov,boundaries=()):return SpecialistEvaluation(action_id,domain,op,'MODEL_RESULT',result,prov,tuple(boundaries))
    def _force_continuous_ledger(self,action_id,payload,snapshot):
        if isinstance(payload.get('force_baseline'),Mapping):
            from .fieldability import StartingForceBaseline
            raw=dict(payload['force_baseline']); raw.pop('fingerprint',None); baseline=StartingForceBaseline(**raw)
        else:
            if self.force_baseline_compiler is None: raise CampaignModelError('force continuous ledger requires hoi4_source or explicit force_baseline')
            baseline=self.force_baseline_compiler.compile(snapshot['country'],snapshot.get('markers',{}))
        engine=ContinuousForceLedger.from_compact(self.compact)
        explicit_flows=[EquipmentFlow(str(x['date']),str(x['equipment_id']),float(x['quantity']),str(x.get('source','production'))) if isinstance(x,Mapping) else x for x in (payload.get('equipment_flows',()) or ())]
        macro_history=payload.get('macro_history',()) or ()
        macro_ids=payload.get('macro_equipment_ids')
        if macro_history:
            explicit_flows.extend(equipment_flows_from_macro_history(macro_history,equipment_ids=macro_ids))
        out=engine.run(
            baseline=baseline,
            start_date=payload.get('start_date',snapshot.get('date')),
            end_date=payload.get('end_date',snapshot.get('date')),
            training_orders=[TrainingOrder.from_mapping(x) if isinstance(x,Mapping) else x for x in (payload.get('training_orders',()) or ())],
            equipment_flows=explicit_flows,
            demand_events=[ForceDemandEvent.from_mapping(x) if isinstance(x,Mapping) else x for x in (payload.get('demand_events',()) or ())],
            policy_changes=[ManpowerPolicyChange(**x) if isinstance(x,Mapping) else x for x in (payload.get('policy_changes',()) or ())],
            initial_stockpile=payload.get('initial_stockpile',{}),
            replacements_first=bool(payload.get('replacements_first',True)),
        )
        return self._summary_result(action_id,'force','continuous_ledger',out.to_dict(),{'force_ledger_version':FORCE_LEDGER_VERSION,'source_set_sha256':EXPECTED_SOURCE_SET_SHA256},(
            BoundaryRecord('force-population-growth','model_boundary','SOURCE_DEFINE_DAILY_EQUIVALENT_EXECUTABLE_VALIDATION_PENDING','Population growth uses the source yearly base as a daily-equivalent continuous rate; executable monthly tick semantics remain unvalidated.',action_id),
            BoundaryRecord('force-mobilization','model_boundary','SOURCE_DEFINE_TARGET_POOL_INTERPRETATION_EXECUTABLE_VALIDATION_PENDING','BASE_MOBILIZATION_SPEED is applied to the target recruitable pool per day; exact executable mobilization semantics remain unvalidated.',action_id),
            BoundaryRecord('force-macro-flow-handoff','model_boundary','EXACT_MACRO_DAILY_PRODUCTION_TRANSLATION','When macro_history is supplied, daily equipment quantities are consumed exactly as already calculated by Macro; the Orchestrator performs no production smoothing or arithmetic.',action_id),
            BoundaryRecord('force-training-ledger','model_boundary','SOURCE_BASE_DEPLOYMENT_TRAINING_MIN_FILL_SCALING_EXECUTABLE_VALIDATION_PENDING','Training progresses continuously from source BASE_DEPLOYMENT_TRAINING and is scaled by the minimum manpower/equipment fill ratio; exact executable queue semantics remain unvalidated.',action_id),
            BoundaryRecord('force-replacements','scenario_assumption','EXPLICIT_DEMAND_EVENTS_REPLACEMENTS_FIRST','Combat/attrition/upgrade demand must be supplied explicitly; the ledger gives replacement demand priority over new training by default.',action_id),
        ))

    def _force_continuous_ledger_resume(self,action_id,payload,snapshot):
        if isinstance(payload.get('force_baseline'),Mapping):
            from .fieldability import StartingForceBaseline
            raw=dict(payload['force_baseline']); raw.pop('fingerprint',None); baseline=StartingForceBaseline(**raw)
        else:
            if self.force_baseline_compiler is None: raise CampaignModelError('force resumable ledger requires hoi4_source or explicit force_baseline')
            baseline=self.force_baseline_compiler.compile(snapshot['country'],snapshot.get('markers',{}))
        engine=ContinuousForceLedger.from_compact(self.compact)
        explicit_flows=[EquipmentFlow(str(x['date']),str(x['equipment_id']),float(x['quantity']),str(x.get('source','production'))) if isinstance(x,Mapping) else x for x in (payload.get('equipment_flows',()) or ())]
        macro_history=payload.get('macro_history',()) or ()
        if macro_history:
            explicit_flows.extend(equipment_flows_from_macro_history(macro_history,equipment_ids=payload.get('macro_equipment_ids')))
        if isinstance(payload.get('continuation_state'),Mapping):
            continuation=payload['continuation_state']
            new_orders=[TrainingOrder.from_mapping(x) if isinstance(x,Mapping) else x for x in (payload.get('training_orders',()) or ())]
        else:
            continuation=engine.initialize(
                baseline=baseline,start_date=payload.get('start_date',snapshot.get('date')),
                training_orders=[TrainingOrder.from_mapping(x) if isinstance(x,Mapping) else x for x in (payload.get('training_orders',()) or ())],
                initial_stockpile=payload.get('initial_stockpile',{}),replacements_first=bool(payload.get('replacements_first',True)),
            )
            new_orders=[]
        continuation=engine.advance(
            continuation,baseline=baseline,end_date=payload.get('end_date',snapshot.get('date')),
            equipment_flows=explicit_flows,
            demand_events=[ForceDemandEvent.from_mapping(x) if isinstance(x,Mapping) else x for x in (payload.get('demand_events',()) or ())],
            policy_changes=[ManpowerPolicyChange(**x) if isinstance(x,Mapping) else x for x in (payload.get('policy_changes',()) or ())],
            new_training_orders=new_orders,
        )
        result=engine.result(continuation,baseline=baseline)
        body={'result':result.to_dict(),'continuation_state':continuation.to_dict()}
        return self._summary_result(action_id,'force','continuous_ledger_resume',body,{'force_ledger_version':FORCE_LEDGER_VERSION,'source_set_sha256':EXPECTED_SOURCE_SET_SHA256},(
            BoundaryRecord('force-resume','model_boundary','EXACT_NEXT_DAY_RESUMABLE_FORCE_STATE','The continuation begins on the first unprocessed date and preserves the seven-day manpower phase, training fill/progress, replacement backlog, deployed state and stockpile without replaying prior days.',action_id),
            BoundaryRecord('force-training-ledger','model_boundary','SOURCE_BASE_DEPLOYMENT_TRAINING_MIN_FILL_SCALING_EXECUTABLE_VALIDATION_PENDING','Resumption is exact within the Force Ledger model; the underlying training equation remains executable-validation pending.',action_id),
        ))



    def _cas_aircraft_from_payload(self,payload):
        if isinstance(payload.get('designer_stat_result'),Mapping):
            if 'air_designer' not in self.paths:
                raise CampaignModelError('designer_stat_result CAS input requires Air Designer v0.8')
            self._ensure_designer_path('air_designer')
            from hoi4_air_designer import adapt_aircraft_stat_result
            spec=adapt_aircraft_stat_result(payload['designer_stat_result'],mission_type='cas',name=payload.get('aircraft_name'))
            return spec.to_simulator_aircraft_stats(self.air_combat), {'designer_version':'0.8.0','design_id':spec.provenance.source_design_id}
        raw=payload.get('aircraft')
        if not isinstance(raw,Mapping):
            raise CampaignModelError('CAS operation requires aircraft or designer_stat_result')
        return self.air_combat.aircraft_from_mapping(dict(raw)), {'input':'explicit_aircraft'}

    def _air_cas_mission(self,action_id,payload,snapshot):
        if self.air_cas is None:
            raise CampaignModelError('CAS mission requires Air Combat v2.7 CAS kernel')
        aircraft,source_prov=self._cas_aircraft_from_payload(payload)
        mission=self.air_cas.CASMissionInput(
            aircraft=aircraft,
            planes=int(payload.get('planes',0)),
            enemy_combat_width=float(payload['enemy_combat_width']),
            mission_efficiency=float(payload.get('mission_efficiency',1.0)),
            night_fraction=float(payload.get('night_fraction',0.0)),
            ground_support_factor=float(payload.get('ground_support_factor',0.0)),
            air_ground_attack_factor=float(payload.get('air_ground_attack_factor',0.0)),
            target_average_air_attack=float(payload.get('target_average_air_attack',0.0)),
        )
        out=self.air_cas.simulate_cas_mission(mission)
        boundaries=(
            BoundaryRecord('cas-packet','model_boundary',getattr(self.air_cas,'CAS_ATTACK_PACKET_STATUS','EXECUTABLE_VALIDATION_PENDING'),'CAS ground-attack packet conversion uses the Air Combat v2.7 source-inferred undefended land-roll mapping; executable validation is still pending.',action_id),
            BoundaryRecord('cas-sortie-interval','model_boundary',getattr(self.air_cas,'CAS_SORTIE_INTERVAL_STATUS','EXECUTABLE_VALIDATION_PENDING'),'Hourly CAS damage uses the v2.5-origin effective sortie interval inferred from 2*HOURS_DELAY_AFTER_EACH_COMBAT; executable timing validation remains pending.',action_id),
            BoundaryRecord('cas-aa-losses','model_boundary',getattr(self.air_cas,'CAS_AA_PLANE_LOSS_STATUS','EXECUTABLE_VALIDATION_PENDING'),'Divisional-AA direct damage reduction is source-derived; the reported CAS aircraft-loss expectation remains provisional and is not a repeated-wing attrition law.',action_id),
        )
        prov={'orchestrator_version':'0.26.0','air_combat_version':getattr(self.air_combat,'__version__','unknown'),'cas_model_status':getattr(self.air_cas,'CAS_MODEL_STATUS','unknown'),**source_prov}
        return self._summary_result(action_id,'air','cas_mission',out.to_dict(),prov,boundaries)

    def _operational_cas_land_battle(self,action_id,payload,snapshot):
        if self.air_cas is None or self.land_combat is None:
            raise CampaignModelError('CAS Land battle requires Air Combat v2.7 and Land Combat v2.9')
        import copy
        L=self.land_combat
        if payload.get('use_workbook_example'):
            battle=L.workbook_example()
        else:
            raw=payload.get('battle')
            if not isinstance(raw,Mapping):
                raise CampaignModelError('CAS Land battle requires battle or use_workbook_example')
            battle=L.battle_from_dict(raw)
        aircraft,source_prov=self._cas_aircraft_from_payload(payload)
        mission=self.air_cas.CASMissionInput(
            aircraft=aircraft,
            planes=int(payload.get('planes',0)),
            enemy_combat_width=float(payload['enemy_combat_width']),
            mission_efficiency=float(payload.get('mission_efficiency',1.0)),
            night_fraction=float(payload.get('night_fraction',0.0)),
            ground_support_factor=float(payload.get('ground_support_factor',0.0)),
            air_ground_attack_factor=float(payload.get('air_ground_attack_factor',0.0)),
            target_average_air_attack=float(payload.get('target_average_air_attack',0.0)),
        )
        cas=self.air_cas.simulate_cas_mission(mission)
        baseline_battle=copy.deepcopy(battle); coupled_battle=copy.deepcopy(battle)
        apply_cas_result_to_land_battle(coupled_battle,cas,cas_side=str(payload.get('cas_side','attacker')),reject_existing=bool(payload.get('reject_existing_cas',True)))
        mode=str(payload.get('mode','expected'))
        include_history=bool(payload.get('include_history',False))
        seed=int(payload.get('seed',1))
        if mode=='expected':
            baseline=L.simulate_expected(baseline_battle,include_history=include_history); coupled=L.simulate_expected(coupled_battle,include_history=include_history)
        elif mode=='stochastic':
            baseline=L.simulate_stochastic(baseline_battle,seed=seed,include_history=include_history); coupled=L.simulate_stochastic(coupled_battle,seed=seed,include_history=include_history)
        else:
            raise CampaignModelError(f'unsupported CAS Land combat mode {mode}')
        def rp(x): return L._result_payload(x,include_history) if hasattr(L,'_result_payload') else asdict(x)
        br=rp(baseline); cr=rp(coupled)
        result={'cas':cas.to_dict(),'baseline':br,'with_cas':cr,'delta':{
            'hours':float(cr.get('hours',0))-float(br.get('hours',0)),
            'attacker_manpower_lost':float(cr.get('attacker_manpower_lost',0))-float(br.get('attacker_manpower_lost',0)),
            'defender_manpower_lost':float(cr.get('defender_manpower_lost',0))-float(br.get('defender_manpower_lost',0)),
        }}
        boundaries=(
            BoundaryRecord('cas-land-bridge','model_boundary',CAS_LAND_BRIDGE_STATUS,'The Orchestrator copies Air Combat v2.7 CAS outputs into existing Land Combat v2.9 SideModifiers without recalculating CAS or land formulas.',action_id),
            BoundaryRecord('cas-target-distribution','model_boundary',CAS_TARGET_DISTRIBUTION_STATUS,'Land Combat v2.9 spreads final CAS damage evenly across currently engaged targets; exact HOI4 target-selection/distribution remains executable-validation pending, so heterogeneous-target rankings need caution.',action_id),
            BoundaryRecord('cas-packet','model_boundary',getattr(self.air_cas,'CAS_ATTACK_PACKET_STATUS','EXECUTABLE_VALIDATION_PENDING'),'Direct CAS packet conversion remains executable-validation pending.',action_id),
            BoundaryRecord('cas-interception','missing_mechanic','NOT_IMPLEMENTED','Fighter escort/interception/disruption of CAS and repeated CAS wing depletion are not modeled in this coupled battle.',action_id),
        )
        prov={'orchestrator_version':'0.26.0','air_combat_version':getattr(self.air_combat,'__version__','unknown'),'land_combat_version':getattr(L,'__version__','unknown'),'cas_land_bridge_version':CAS_LAND_BRIDGE_VERSION,**source_prov}
        return self._summary_result(action_id,'operational','cas_land_battle',result,prov,boundaries)

    def _fighter_aircraft_from_payload(self,payload,prefix,mission_type):
        stat_key=f'{prefix}_designer_stat_result'
        aircraft_key=f'{prefix}_aircraft'
        if isinstance(payload.get(stat_key),Mapping):
            if 'air_designer' not in self.paths:
                raise CampaignModelError(f'{stat_key} requires Air Designer v0.8')
            self._ensure_designer_path('air_designer')
            from hoi4_air_designer import adapt_aircraft_stat_result
            spec=adapt_aircraft_stat_result(payload[stat_key],mission_type=mission_type,name=payload.get(f'{prefix}_aircraft_name'))
            return spec.to_simulator_aircraft_stats(self.air_combat), {'designer_version':'0.8.0','design_id':spec.provenance.source_design_id}
        raw=payload.get(aircraft_key)
        if raw is None:
            return None, {'input':'none'}
        if not isinstance(raw,Mapping):
            raise CampaignModelError(f'{aircraft_key} must be a mapping')
        return self.air_combat.aircraft_from_mapping(dict(raw)), {'input':'explicit_aircraft','design_id':raw.get('design_id')}

    def _cas_opposition_from_payload(self,payload):
        if self.air_cas_opposition is None:
            raise CampaignModelError('CAS opposition requires Air Combat v2.7 opposition kernel')
        cas,cas_prov=self._cas_aircraft_from_payload(payload)
        escort,escort_prov=self._fighter_aircraft_from_payload(payload,'escort','air_superiority')
        interceptor,interceptor_prov=self._fighter_aircraft_from_payload(payload,'interceptor','interception')
        O=self.air_cas_opposition
        scenario=O.CASOppositionScenario(
            cas_aircraft=cas,
            starting_cas=float(payload.get('planes',payload.get('starting_cas',0))),
            enemy_combat_width=float(payload['enemy_combat_width']),
            horizon_days=int(payload.get('horizon_days',7)),
            sorties_per_day=int(payload.get('sorties_per_day',3)),
            cas_mission_efficiency=float(payload.get('mission_efficiency',payload.get('cas_mission_efficiency',1.0))),
            night_fraction=float(payload.get('night_fraction',0.0)),
            target_average_air_attack=float(payload.get('target_average_air_attack',0.0)),
            escorts_aircraft=escort,
            starting_escorts=float(payload.get('starting_escorts',0.0)),
            escort_mission_efficiency=float(payload.get('escort_mission_efficiency',1.0)),
            interceptors_aircraft=interceptor,
            starting_interceptors=float(payload.get('starting_interceptors',0.0)),
            interceptor_mission_efficiency=float(payload.get('interceptor_mission_efficiency',1.0)),
            interceptor_detection=float(payload.get('interceptor_detection',1.0)),
            cas_detection_by_interceptors=float(payload.get('cas_detection_by_interceptors',1.0)),
            escort_detection_by_interceptors=float(payload.get('escort_detection_by_interceptors',1.0)),
            interceptor_detection_by_escorts=float(payload.get('interceptor_detection_by_escorts',1.0)),
            disruption_scale=float(payload.get('disruption_scale',1.0)),
        )
        out=O.simulate_cas_opposition_campaign(scenario,include_history=bool(payload.get('include_air_history',False)))
        return out, {'cas':cas_prov,'escort':escort_prov,'interceptor':interceptor_prov}

    def _air_cas_opposition_campaign(self,action_id,payload,snapshot):
        out,source_prov=self._cas_opposition_from_payload(payload)
        O=self.air_cas_opposition
        boundaries=(
            BoundaryRecord('cas-disruption','model_boundary',getattr(O,'DISRUPTION_MODEL_STATUS','EXECUTABLE_VALIDATION_PENDING'),'CAS disruption uses the source-weighted v2.7 reconstruction; the exact executable normalization remains validation-pending.',action_id),
            BoundaryRecord('cas-engagement-allocation','model_boundary',getattr(O,'ENGAGEMENT_ALLOCATION_STATUS','EXECUTABLE_VALIDATION_PENDING'),'Escorts meet interceptors first, then surviving interceptors engage CAS; exact executable target-priority/order remains validation-pending.',action_id),
            BoundaryRecord('cas-aa-losses','model_boundary',getattr(self.air_cas,'CAS_AA_PLANE_LOSS_STATUS','EXECUTABLE_VALIDATION_PENDING'),'Persistent divisional-AA CAS depletion inherits the provisional direct-CAS expected aircraft-loss distribution.',action_id),
        )
        prov={'orchestrator_version':'0.26.0','air_combat_version':getattr(self.air_combat,'__version__','unknown'),'cas_opposition_version':getattr(O,'__version__','unknown'),**source_prov}
        return self._summary_result(action_id,'air','cas_opposition_campaign',out.to_dict(),prov,boundaries)

    def _operational_cas_opposed_land_battle(self,action_id,payload,snapshot):
        if self.air_cas_opposition is None or self.land_combat is None:
            raise CampaignModelError('opposed CAS Land battle requires Air Combat v2.7 and Land Combat v2.9')
        import copy
        L=self.land_combat
        raw=payload.get('battle')
        if payload.get('use_workbook_example'):
            battle=L.workbook_example()
        elif isinstance(raw,Mapping):
            battle=L.battle_from_dict(raw)
        else:
            raise CampaignModelError('opposed CAS Land battle requires battle or use_workbook_example')
        air,source_prov=self._cas_opposition_from_payload(payload)
        averaged={
            'air_support_bonus':air.average_air_support_bonus,
            'pre_aa_str_damage_per_hour':air.average_pre_aa_str_damage_per_hour,
            'pre_aa_org_damage_per_hour':air.average_pre_aa_org_damage_per_hour,
            'target_aa_damage_reduction':air.target_aa_damage_reduction,
        }
        baseline_battle=copy.deepcopy(battle); coupled_battle=copy.deepcopy(battle)
        apply_cas_result_to_land_battle(coupled_battle,averaged,cas_side=str(payload.get('cas_side','attacker')),reject_existing=bool(payload.get('reject_existing_cas',True)))
        mode=str(payload.get('mode','expected')); include_history=bool(payload.get('include_history',False)); seed=int(payload.get('seed',1))
        if mode=='expected':
            baseline=L.simulate_expected(baseline_battle,include_history=include_history); coupled=L.simulate_expected(coupled_battle,include_history=include_history)
        elif mode=='stochastic':
            baseline=L.simulate_stochastic(baseline_battle,seed=seed,include_history=include_history); coupled=L.simulate_stochastic(coupled_battle,seed=seed,include_history=include_history)
        else: raise CampaignModelError(f'unsupported opposed CAS Land combat mode {mode}')
        def rp(x): return L._result_payload(x,include_history) if hasattr(L,'_result_payload') else asdict(x)
        br=rp(baseline); cr=rp(coupled)
        result={'air_campaign':air.to_dict(),'land_handoff':averaged,'baseline':br,'with_cas':cr,'delta':{
            'hours':float(cr.get('hours',0))-float(br.get('hours',0)),
            'attacker_manpower_lost':float(cr.get('attacker_manpower_lost',0))-float(br.get('attacker_manpower_lost',0)),
            'defender_manpower_lost':float(cr.get('defender_manpower_lost',0))-float(br.get('defender_manpower_lost',0)),
        }}
        boundaries=(
            BoundaryRecord('cas-opposed-land-bridge','model_boundary','AIR_V2_7_CAMPAIGN_AVERAGE_TO_LAND_V2_9','Air v2.7 campaign-average support/damage is held constant over the Land battle; dynamic sortie-by-sortie Land feedback is not yet modeled.',action_id),
            BoundaryRecord('cas-disruption','model_boundary',getattr(self.air_cas_opposition,'DISRUPTION_MODEL_STATUS','EXECUTABLE_VALIDATION_PENDING'),'The v2.7 disruption normalization remains executable-validation pending.',action_id),
            BoundaryRecord('cas-engagement-allocation','model_boundary',getattr(self.air_cas_opposition,'ENGAGEMENT_ALLOCATION_STATUS','EXECUTABLE_VALIDATION_PENDING'),'Escort/interceptor target allocation is the bounded v2.7 escort-first model.',action_id),
            BoundaryRecord('cas-target-distribution','model_boundary',CAS_TARGET_DISTRIBUTION_STATUS,'Land v2.9 still spreads CAS damage evenly across engaged targets; heterogeneous target selection remains validation-pending.',action_id),
        )
        prov={'orchestrator_version':'0.26.0','air_combat_version':getattr(self.air_combat,'__version__','unknown'),'land_combat_version':getattr(L,'__version__','unknown'),'cas_land_bridge_version':CAS_LAND_BRIDGE_VERSION,**source_prov}
        return self._summary_result(action_id,'operational','cas_opposed_land_battle',result,prov,boundaries)

    def _operational_cas_synchronized_land_battle(self,action_id,payload,snapshot):
        if self.air_cas_opposition is None or self.land_combat is None:
            raise CampaignModelError('synchronized CAS Land battle requires Air Combat v2.7 and Land Combat v2.9')
        L=self.land_combat
        raw=payload.get('battle')
        if payload.get('use_workbook_example'):
            battle=L.workbook_example()
        elif isinstance(raw,Mapping):
            battle=L.battle_from_dict(raw)
        else:
            raise CampaignModelError('synchronized CAS Land battle requires battle or use_workbook_example')
        # Construct the Air scenario but do not pre-run the campaign.  The
        # synchronization layer advances it one sortie at a time.
        cas,cas_prov=self._cas_aircraft_from_payload(payload)
        escort,escort_prov=self._fighter_aircraft_from_payload(payload,'escort','air_superiority')
        interceptor,interceptor_prov=self._fighter_aircraft_from_payload(payload,'interceptor','interception')
        O=self.air_cas_opposition
        scenario=O.CASOppositionScenario(
            cas_aircraft=cas,starting_cas=float(payload.get('planes',payload.get('starting_cas',0))),
            enemy_combat_width=float(payload['enemy_combat_width']),horizon_days=max(1,int(payload.get('horizon_days',7))),
            sorties_per_day=int(payload.get('sorties_per_day',3)),
            cas_mission_efficiency=float(payload.get('mission_efficiency',payload.get('cas_mission_efficiency',1.0))),
            night_fraction=float(payload.get('night_fraction',0.0)),target_average_air_attack=float(payload.get('target_average_air_attack',0.0)),
            escorts_aircraft=escort,starting_escorts=float(payload.get('starting_escorts',0.0)),escort_mission_efficiency=float(payload.get('escort_mission_efficiency',1.0)),
            interceptors_aircraft=interceptor,starting_interceptors=float(payload.get('starting_interceptors',0.0)),interceptor_mission_efficiency=float(payload.get('interceptor_mission_efficiency',1.0)),
            interceptor_detection=float(payload.get('interceptor_detection',1.0)),cas_detection_by_interceptors=float(payload.get('cas_detection_by_interceptors',1.0)),
            escort_detection_by_interceptors=float(payload.get('escort_detection_by_interceptors',1.0)),interceptor_detection_by_escorts=float(payload.get('interceptor_detection_by_escorts',1.0)),
            disruption_scale=float(payload.get('disruption_scale',1.0)),
        )
        result=simulate_synchronized_cas_land(
            land=L,air_opposition=O,air_scenario=scenario,battle=battle,
            cas_side=str(payload.get('cas_side','attacker')),interval_hours=int(payload.get('interval_hours',8)),
            mode=str(payload.get('mode','expected')),seed=int(payload.get('seed',1)),
            include_history=bool(payload.get('include_history',True)),reject_existing_cas=bool(payload.get('reject_existing_cas',True)),
        )
        boundaries=(
            BoundaryRecord('cas-synchronized-air-land','model_boundary',SYNC_CAS_LAND_STATUS,'Air v2.7 state is advanced one sortie at a time and each delivered CAS result is applied to the following Land v2.9 interval; no combat formula is duplicated in the Orchestrator.',action_id),
            BoundaryRecord('cas-sync-interval','model_boundary',SYNC_INTERVAL_STATUS,'The synchronization order is air sortie then a declared Land interval (default 8h). Exact executable intra-day ordering remains validation-pending.',action_id),
            BoundaryRecord('cas-land-continuation','model_boundary',LAND_CONTINUATION_STATUS,'Land terminal side-level organization/strength fractions are carried into the next interval through Land v2.9 starting-state modifiers; heterogeneous within-side state remains aggregate.',action_id),
            BoundaryRecord('cas-disruption','model_boundary',getattr(O,'DISRUPTION_MODEL_STATUS','EXECUTABLE_VALIDATION_PENDING'),'The Air v2.7 disruption normalization remains executable-validation pending; disruption_scale is an explicit sensitivity parameter.',action_id),
            BoundaryRecord('cas-target-distribution','model_boundary',CAS_TARGET_DISTRIBUTION_STATUS,'Land v2.9 spreads CAS damage evenly across engaged targets; heterogeneous target selection remains validation-pending.',action_id),
        )
        prov={'orchestrator_version':'0.26.0','air_combat_version':getattr(self.air_combat,'__version__','unknown'),'air_designer_version':'0.8.0','land_combat_version':getattr(L,'__version__','unknown'),'synchronized_cas_land_version':SYNC_CAS_LAND_VERSION,'cas':cas_prov,'escort':escort_prov,'interceptor':interceptor_prov}
        return self._summary_result(action_id,'operational','cas_synchronized_land_battle',result.to_dict(),prov,boundaries)

    def _operational_air_superiority_land_effect(self,action_id,payload,snapshot):
        adapter=LandAirCouplingAdapter(LandAirDefines.from_compact_mapping(self.compact))
        if 'enemy_air_pressure' in payload:
            effect=adapter.effect(
                enemy_air_pressure=payload.get('enemy_air_pressure',0.0),
                division_air_attack=payload.get('division_air_attack',0.0),
                effect_multiplier=payload.get('effect_multiplier',1.0),
                pressure_semantics=str(payload.get('pressure_semantics','EXPLICIT_SCENARIO_INPUT')),
            )
        else:
            effect=adapter.effect_from_score_proxy(
                friendly_superiority=payload.get('friendly_superiority',0.0),
                enemy_superiority=payload.get('enemy_superiority',0.0),
                division_air_attack=payload.get('division_air_attack',0.0),
                effect_multiplier=payload.get('effect_multiplier',1.0),
            )
        result=effect.to_dict()
        result['land_side_modifiers']=effect.land_side_modifier_patch()
        boundaries=(
            BoundaryRecord('land-air-pressure','model_boundary',LAND_AIR_PRESSURE_STATUS,'The source-backed coupling accepts an explicit 0..1 enemy-air pressure. If only friendly/enemy superiority scores are supplied, v0.22 uses a normalized score-deficit proxy; that score-to-pressure mapping is not claimed to match the executable.',action_id),
            BoundaryRecord('land-air-aa','model_boundary',LAND_AIR_AA_STATUS,'Division AA mitigation uses the exact 1.19.2 define constants and source-comment diminishing-return curve for the defense/breakthrough penalty.',action_id),
            BoundaryRecord('land-air-speed','model_boundary',LAND_AIR_SPEED_STATUS,'The maximum enemy-air speed impact is source-backed. Combat localization explicitly documents AA countering defense/breakthrough; v0.22 therefore does not apply the AA curve to speed.',action_id),
            BoundaryRecord('land-air-modifier-stack','scenario_assumption',LAND_AIR_MODIFIER_STATUS,'Doctrine/terrain/country air-superiority effect modifiers are not re-stacked here; callers may supply an already-resolved net effect_multiplier.',action_id),
        )
        return self._summary_result(action_id,'operational','air_superiority_land_effect',result,{'orchestrator_version':'0.23.0','land_air_coupling_version':LAND_AIR_COUPLING_VERSION,'source_set_sha256':EXPECTED_SOURCE_SET_SHA256},boundaries)

    def _operational_air_superiority_land_effect_robust(self,action_id,payload,snapshot):
        adapter=LandAirCouplingAdapter(LandAirDefines.from_compact_mapping(self.compact))
        resolver=LandAirModifierResolver(self.compact)
        pressured_state=payload.get('pressured_state')
        if pressured_state is None:
            pressured_state=snapshot.get('country',snapshot) if isinstance(snapshot,Mapping) else {}
        dominant_state=payload.get('air_dominant_state',{})
        resolution=resolver.resolve(
            terrain_id=str(payload.get('terrain_id','plains')),
            air_dominant_state=dominant_state,
            pressured_state=pressured_state,
            explicit_factor_additions=payload.get('explicit_factor_additions',()) or (),
        )
        raw_scenarios=payload.get('pressure_scenarios')
        scenarios=None
        if raw_scenarios is not None:
            scenarios=tuple(LandAirPressureScenario(str(x['scenario_id']),float(x['proxy_scale'])) for x in raw_scenarios)
        envelope=adapter.robust_score_envelope(
            friendly_superiority=payload.get('friendly_superiority',0.0),
            enemy_superiority=payload.get('enemy_superiority',0.0),
            division_air_attack=payload.get('division_air_attack',0.0),
            modifier_resolution=resolution,
            pressure_scenarios=scenarios,
        )
        boundaries=(
            BoundaryRecord('land-air-pressure-robustness','scenario_assumption',LAND_AIR_ROBUSTNESS_STATUS,'The executable regional-score to ground-pressure mapping is still unknown. v0.23 evaluates a declared family of score-deficit proxy scales and reports the complete envelope rather than choosing one as truth.',action_id),
            BoundaryRecord('land-air-modifier-stack','model_boundary',LAND_AIR_MODIFIER_STATUS,'Country/doctrine modifier discovery is owned by Shared Context and terrain values come from the compact source. v0.23 combines the relevant factor modifiers additively as 1+sum(factors); exact executable stacking for this modifier family remains validation-pending.',action_id),
            BoundaryRecord('land-air-aa','model_boundary',LAND_AIR_AA_STATUS,'Division AA mitigation uses the exact 1.19.2 define constants and source-comment diminishing-return curve for the defense/breakthrough penalty.',action_id),
            BoundaryRecord('land-air-speed','model_boundary',LAND_AIR_SPEED_STATUS,'The maximum enemy-air speed impact is source-backed; AA is not applied to speed because supplied combat localization documents AA countering defense/breakthrough only.',action_id),
        )
        return self._summary_result(action_id,'operational','air_superiority_land_effect_robust',envelope.to_dict(),{'orchestrator_version':'0.23.0','land_air_coupling_version':LAND_AIR_COUPLING_VERSION,'source_set_sha256':EXPECTED_SOURCE_SET_SHA256},boundaries)

    def _operational_search_fighter_allocations(self,action_id,payload,snapshot):
        if self.air_combat is None:
            raise CampaignModelError('operational fighter allocation search requires Air Combat v2.7')
        result=ContingentFighterAllocationSearchEngine(self.air_combat).evaluate_search(payload)
        boundaries=(
            BoundaryRecord('operational-fighter-allocation','model_boundary',FIGHTER_ALLOCATION_BOUNDARY,'Fighter allocations are evaluated through Air Combat v2.7 as independent air-zone campaigns; the fighter-allocation search remains an independent Air Combat objective; v0.22 Land coupling is a separate explicit adapter and is never silently applied.',action_id),
            BoundaryRecord('operational-fighter-opponent','scenario_assumption',FIGHTER_OPPONENT_STATUS,'Enemy fighter responses are bounded zone-focus allocations generated from a finite enemy aircraft pool, not an optimizing air AI.',action_id),
            BoundaryRecord('operational-fighter-branches','model_boundary',AIR_BRANCH_STATUS,'Ground observation branch probabilities are explicit inputs derived from the ground operational result; air allocation does not recompute ground branching.',action_id),
        )
        return self._summary_result(action_id,'operational','search_fighter_allocations',result.to_dict(),{'orchestrator_version':'0.23.0','fighter_allocation_version':FIGHTER_ALLOCATION_VERSION,'air_combat_version':getattr(self.air_combat,'__version__','unknown')},boundaries)


    def _operational_search_policies(self,action_id,payload,snapshot):
        if not self.land_combat:
            raise CampaignModelError('operational policy search requires Land Combat v2.9')
        result=OperationalPolicySearchEngine(self.land_combat).evaluate_search(payload)
        boundaries=(
            BoundaryRecord('operational-policy-universe','scenario_assumption',POLICY_SEARCH_BOUNDARY,'Operational optimality is only within the declared complete policy universe and metrics/constraints; the search does not yet generate arbitrary legal theatre actions.',action_id),
            BoundaryRecord('operational-policy-combat','model_boundary',PERSISTENT_THEATRE_STATUS,'Every policy is evaluated by the persistent stochastic theatre engine; its territorial, movement, reinforcement, carryover and logistics boundaries remain unchanged.',action_id),
        )
        return self._summary_result(action_id,'operational','search_policies',result.to_dict(),{'orchestrator_version':'0.23.0','operational_policy_search_version':POLICY_SEARCH_VERSION,'land_combat_version':getattr(self.land_combat,'__version__','unknown')},boundaries)


    def _operational_search_contingent(self,action_id,payload,snapshot):
        if self.land_combat is None:
            raise CampaignModelError('contingent operational search requires Land Combat v2.9')
        result=ContingentOperationalPolicySearchEngine(self.land_combat).evaluate_search(payload)
        boundaries=(
            BoundaryRecord('operational-contingent-policy','model_boundary',CONDITIONAL_POLICY_STATUS,'Later orders can depend on same-trajectory observed clock/control/unit/history predicates; branch decisions are not made from an averaged terminal state.',action_id),
            BoundaryRecord('operational-opponent-response','scenario_assumption',OPPONENT_RESPONSE_STATUS,'Each contingent policy is evaluated against every declared opponent-response variant and robust metrics retain the worst case; the opponent is not yet an optimizing adversary.',action_id),
            BoundaryRecord('operational-contingent-search','scenario_assumption',CONTINGENT_SEARCH_BOUNDARY,'Optimality is conditional on the declared observation branches, branch programs, opponent variants, metrics, constraints and theatre abstraction.',action_id),
        )
        return self._summary_result(action_id,'operational','search_contingent',result.to_dict(),{'orchestrator_version':'0.23.0','contingent_search_version':CONTINGENT_SEARCH_VERSION,'land_combat_version':getattr(self.land_combat,'__version__','unknown')},boundaries)

    def _operational_search_actions(self,action_id,payload,snapshot):
        if not self.land_combat:
            raise CampaignModelError('operational action search requires Land Combat v2.9')
        result=OperationalRollingHorizonSearch(self.land_combat).evaluate_search(payload)
        boundaries=(
            BoundaryRecord('operational-action-generation','model_boundary',ACTION_GENERATION_STATUS,'Legal bounded attacker actions are generated from the terminal-state ensemble rather than supplied as complete policies; actions still remain within declared roles/targets/action families.',action_id),
            BoundaryRecord('operational-future-opportunity','model_boundary',FUTURE_SIGNATURE_STATUS,'Intermediate pruning is restricted to identical terminal-state-distribution signatures so control, positions, readiness and reserve opportunities are preserved.',action_id),
            BoundaryRecord('operational-retreat-state','model_boundary',RETREAT_STATUS,'Generator-created successful attacks may use the first bounded adjacent-retreat rule; defenders without a defender-controlled retreat edge are marked encircled rather than automatically destroyed.',action_id),
            BoundaryRecord('operational-action-search','scenario_assumption',ACTION_SEARCH_BOUNDARY,'Optimality is only within the generated actions permitted by the declared operational roles, targets, support threshold, depth, metrics and theatre abstraction.',action_id),
        )
        return self._summary_result(action_id,'operational','search_actions',result.to_dict(),{'orchestrator_version':'0.23.0','operational_action_search_version':ACTION_SEARCH_VERSION,'land_combat_version':getattr(self.land_combat,'__version__','unknown')},boundaries)

    def _operational_persistent_theatre(self,action_id,payload,snapshot):
        if not self.land_combat:
            raise CampaignModelError('operational persistent theatre requires Land Combat v2.9')
        result=PersistentTheatreEngine(self.land_combat).evaluate_plan(payload)
        boundaries=(
            BoundaryRecord('operational-territory','model_boundary',TERRITORIAL_STATUS,'Territorial control is represented by the declared theatre segment graph rather than the full HOI4 province map.',action_id),
            BoundaryRecord('operational-reinforcement','model_boundary',REINFORCEMENT_STATUS,'Operational reserves can relocate before a battle or race for a segment; reserves arriving during an already-started battle are not yet injected dynamically.',action_id),
            BoundaryRecord('operational-carryover','model_boundary',CARRYOVER_STATUS,'Each stochastic theatre run carries surviving quantity, ORG and strength into subsequent battles; heterogeneous participating groups inherit the simulator side-level survivor average.',action_id),
            BoundaryRecord('operational-supply-route','model_boundary',SUPPLY_ROUTE_STATUS,'Movement uses declared connection capacity plus captured-hub state, not the complete HOI4 railway/hub/truck logistics network.',action_id),
            BoundaryRecord('operational-replacements','model_boundary',REPLACEMENT_HANDOFF_STATUS,'The theatre accumulates manpower/equipment losses as replacement demand for the force ledger; replacements are not injected during the short operation.',action_id),
        )
        return self._summary_result(action_id,'operational','persistent_theatre',result.to_dict(),{'orchestrator_version':'0.23.0','operational_version':PERSISTENT_THEATRE_VERSION,'land_combat_version':getattr(self.land_combat,'__version__','unknown')},boundaries)

    @staticmethod
    def _progression_mio_overrides(payload:Mapping[str,Any],snapshot:Mapping[str,Any],base_key:str='context_overrides')->dict[str,Any]:
        out=dict(payload.get(base_key,{}) or {})
        oid=payload.get('mio_organization_id')
        if oid is None:return out
        mio=(snapshot.get('progression',{}).get('mios',{}) or {}).get(str(oid))
        if mio is None:raise CampaignModelError(f'MIO {oid} is not initialized/unlocked in campaign progression state')
        out['mio_organization_id']=str(oid); out['mio_traits']=list(map(str,mio.get('traits',()) or ())); out['mio_policies']=list(map(str,mio.get('policies',()) or ()))
        return out

    @staticmethod
    def _budget_from_snapshot(payload:Mapping[str,Any],snapshot:Mapping[str,Any],*,default_line_id:str|None=None)->tuple[float,str]:
        if payload.get('budget_ic') is not None:
            budget=float(payload['budget_ic'])
            if budget<0 or not math.isfinite(budget):raise CampaignModelError('budget_ic must be a finite nonnegative number')
            return budget,'explicit_budget_ic'
        econ=snapshot.get('economy') or {}
        totals=dict(econ.get('line_ic_output_cumulative',{}) or {})
        raw_ids=payload.get('production_line_ids')
        if raw_ids is not None:
            if isinstance(raw_ids,(str,bytes)) or not isinstance(raw_ids,(list,tuple)):raise CampaignModelError('production_line_ids must be an array')
            ids=[str(x).strip() for x in raw_ids if str(x).strip()]
            if not ids:raise CampaignModelError('production_line_ids must not be empty')
            missing=[x for x in ids if x not in totals]
            if missing:raise CampaignModelError(f'production lines have no cumulative IC at this campaign snapshot: {missing}')
            budget=sum(float(totals[x]) for x in ids)
            if budget<0 or not math.isfinite(budget):raise CampaignModelError('aggregate production-line cumulative IC is invalid')
            return budget,'campaign_lines:'+','.join(ids)
        line_id=str(payload.get('production_line_id') or default_line_id or '').strip()
        if not line_id:raise CampaignModelError('budgeted force evaluation requires budget_ic, production_line_id, or production_line_ids')
        if line_id not in totals:raise CampaignModelError(f'production line {line_id!r} has no cumulative IC at this campaign snapshot')
        budget=float(totals[line_id])
        if budget<0 or not math.isfinite(budget):raise CampaignModelError(f'production line {line_id!r} cumulative IC is invalid')
        return budget,f'campaign_line:{line_id}'

    @staticmethod
    def _stockpile_from_snapshot(payload:Mapping[str,Any],snapshot:Mapping[str,Any])->tuple[dict[str,float],str]:
        econ=snapshot.get('economy') or {}
        raw=econ.get('stockpiles')
        if not isinstance(raw,Mapping):raise CampaignModelError('stockpile force evaluation requires an economy snapshot with equipment stockpiles')
        stock={str(k):float(v) for k,v in raw.items()}
        for key,value in stock.items():
            if value<0 or not math.isfinite(value):raise CampaignModelError(f'stockpile {key!r} must be finite and nonnegative')
        additions=dict(payload.get('stockpile_additions',{}) or {})
        for key,value in additions.items():
            value=float(value)
            if not math.isfinite(value):raise CampaignModelError(f'stockpile addition {key!r} must be finite')
            stock[str(key)]=max(0.0,stock.get(str(key),0.0)+value)
        return stock,'campaign_equipment_stockpile'+('+explicit_additions' if additions else '')

    @staticmethod
    def _buildable_force_from_stockpile(requirements:Mapping[str,float],stockpile:Mapping[str,float],reserve:Mapping[str,float]|None=None,*,max_quantity:int|None=None)->dict[str,Any]:
        req={str(k):float(v) for k,v in requirements.items() if float(v)>0}
        if not req:raise CampaignModelError('exact stockpile buildability requires at least one positive equipment requirement')
        for key,value in req.items():
            if value<=0 or not math.isfinite(value):raise CampaignModelError(f'equipment requirement {key!r} must be finite and positive')
        reserved={str(k):max(0.0,float(v)) for k,v in dict(reserve or {}).items()}
        usable={k:max(0.0,float(stockpile.get(k,0.0))-reserved.get(k,0.0)) for k in req}
        ratios={k:usable[k]/req[k] for k in req}
        quantity=max(0,min(math.floor(v+1e-12) for v in ratios.values()))
        if max_quantity is not None:
            if int(max_quantity)<0:raise CampaignModelError('max_force_quantity must be nonnegative')
            quantity=min(quantity,int(max_quantity))
        limiting=sorted(k for k,v in ratios.items() if math.floor(v+1e-12)==min(math.floor(x+1e-12) for x in ratios.values()))
        consumed={k:req[k]*quantity for k in req}
        remaining={k:usable[k]-consumed[k] for k in req}
        return {'force_quantity':int(quantity),'requirements_per_force':dict(sorted(req.items())),'stockpile_available':{k:float(stockpile.get(k,0.0)) for k in sorted(req)},'stockpile_reserved':{k:reserved.get(k,0.0) for k in sorted(req)},'stockpile_usable':dict(sorted(usable.items())),'limiting_equipment':limiting,'equipment_consumed':dict(sorted(consumed.items())),'equipment_remaining_after_package':dict(sorted(remaining.items()))}

    @staticmethod
    def _select_rows(rows:list[dict[str,Any]],payload:Mapping[str,Any],default_metrics:list[tuple[str,str]])->tuple[dict[str,Any],list[dict[str,Any]]]:
        if not rows:raise CampaignModelError('force optimization produced no scoreable candidates')
        raw=payload.get('selection_metrics')
        metrics=[]
        if raw is None: metrics=list(default_metrics)
        else:
            if isinstance(raw,(str,bytes)) or not isinstance(raw,(list,tuple)):raise CampaignModelError('selection_metrics must be an array')
            for item in raw:
                if not isinstance(item,Mapping):raise CampaignModelError('selection_metrics entries must be objects')
                metric=str(item.get('metric','')).strip(); direction=str(item.get('direction','max')).strip().lower()
                if not metric or direction not in {'max','min'}:raise CampaignModelError('selection metric requires metric and direction=max|min')
                metrics.append((metric,direction))
        for metric,_ in metrics:
            if any(metric not in row for row in rows):raise CampaignModelError(f'unknown/unavailable selection metric {metric!r}')
        def key(row):
            out=[]
            for metric,direction in metrics:
                value=row[metric]
                if isinstance(value,bool): value=1.0 if value else 0.0
                if value is None: value=-math.inf if direction=='max' else math.inf
                value=float(value)
                out.append(-value if direction=='max' else value)
            out.append(str(row.get('design_id') or row.get('template_id') or ''))
            return tuple(out)
        ordered=sorted(rows,key=key)
        return ordered[0],ordered

    def _air_generate_pareto(self,action_id,payload,snapshot):
        self._ensure_designer_path('air_designer')
        import hoi4_air_designer as _pkg
        if not str(getattr(_pkg,'__version__','')).startswith('0.8'): raise CampaignModelError('Air Designer version mismatch: expected 0.8.x')
        from hoi4_air_designer import AircraftDesignContext,AircraftGenerationRequest,AircraftExhaustiveGenerator,AircraftParetoPruner
        ctx=AircraftDesignContext.from_dict(self._air_context(snapshot['country'],self._progression_mio_overrides(payload,snapshot))); req=AircraftGenerationRequest.from_dict(payload.get('generation_request',payload.get('request',{})))
        gen=AircraftExhaustiveGenerator.from_compiled(self.compact); pr=AircraftParetoPruner.from_compiled(self.compact); out=pr.generate_and_prune(gen,ctx,req)
        res={'generated_stats':gen.last_stats.to_dict(),'pareto_stats':dict(out.stats),'candidate_count':len(out.candidates),'candidate_design_ids':[x.design_id for x in out.candidates]}
        if payload.get('include_candidates'):res['candidates']=[x.to_dict(include_trace=bool(payload.get('include_trace'))) for x in out.candidates]
        if payload.get('include_production_profiles'):
            res['production_profiles']=[{'design_id':x.design_id,'equipment_id':x.design_id,'unit_ic':float(x.stats.stat('build_cost_ic')),'resources_per_factory':dict(x.stats.resources),'factory_type':'mil'} for x in out.candidates]
        return self._summary_result(action_id,'air','generate_pareto',res,{'designer_version':'0.8.0','source_set_sha256':out.source_set_sha256})
    def _air_optimize_equal_ic_vs_reference(self,action_id,payload,snapshot):
        self._ensure_designer_path('air_designer')
        if self.air_combat is None:
            raise CampaignModelError('air optimize_equal_ic_vs_reference requires Air Combat v2.7')
        import hoi4_air_designer as _pkg
        if not str(getattr(_pkg,'__version__','')).startswith('0.8'):
            raise CampaignModelError('Air Designer version mismatch: expected 0.8.x')
        from hoi4_air_designer import (AircraftDesignContext,AircraftGenerationRequest,AircraftExhaustiveGenerator,
                                       AircraftParetoPruner,adapt_pareto_candidate)
        ctx=AircraftDesignContext.from_dict(self._air_context(snapshot['country'],self._progression_mio_overrides(payload,snapshot)))
        req=AircraftGenerationRequest.from_dict(payload.get('generation_request',payload.get('request',{})))
        gen=AircraftExhaustiveGenerator.from_compiled(self.compact); pr=AircraftParetoPruner.from_compiled(self.compact)
        out=pr.generate_and_prune(gen,ctx,req)
        mission=str(payload.get('mission_type','air_superiority'))
        ref_raw=payload.get('reference_aircraft')
        if not isinstance(ref_raw,Mapping): raise CampaignModelError('air optimize_equal_ic_vs_reference requires reference_aircraft')
        ref=self.air_combat.aircraft_from_mapping(ref_raw)
        budget=float(payload.get('budget_per_side',35000.0)); det=float(payload.get('common_detection',0.8))
        me=float(payload.get('mission_efficiency',1.0))
        rows=[]; all_rows=[]; min_range=float(payload.get('minimum_range_km',0.0) or 0.0)
        for cand in out.candidates:
            spec=adapt_pareto_candidate(cand,mission_type=mission)
            aircraft=spec.to_simulator_aircraft_stats(self.air_combat)
            cmp=self.air_combat.compare_equal_ic(aircraft,ref,budget_per_side=budget,mission_efficiency_a=me,mission_efficiency_b=me,detection_a=det,detection_b=det)
            row=(float(cmp.combat.ic_exchange_a),aircraft.design_id,aircraft.ic_cost,dict(spec.aircraft_stats_kwargs))
            all_rows.append(row)
            if float(aircraft.range_km)+1e-12 >= min_range: rows.append(row)
        allow_infeasible=bool(payload.get('allow_infeasible_minimum_range',False))
        if not rows and not allow_infeasible:
            raise CampaignModelError(f'air optimization has no Pareto candidate meeting minimum_range_km={min_range}')
        max_available_range=max((float(x[3].get('range_km',0.0)) for x in all_rows),default=0.0)
        if rows:
            rows.sort(key=lambda x:(-x[0],x[1])); best=rows[0]
            best_exchange,best_id,best_cost,best_stats=best
        else:
            best_exchange,best_id,best_cost,best_stats=0.0,None,0.0,{}
        result={
            'generated_count':int(gen.last_stats.emitted),
            'pareto_count':len(out.candidates),
            'scored_count':len(rows),
            'minimum_range_feasible':bool(rows),
            'max_available_range_km':max_available_range,
            'best_ic_exchange':best_exchange,
            'best_design_id':best_id,
            'best_ic_cost':best_cost,
            'best_aircraft_stats':best_stats,
            'mission_type':mission,'budget_per_side':budget,'common_detection':det,'minimum_range_km':min_range,'best_range_km':float(best_stats.get('range_km',0.0)) if best_stats else 0.0,
            'top_results':[{'ic_exchange':x[0],'design_id':x[1],'ic_cost':x[2]} for x in rows[:int(payload.get('top_n',5))]],
        }
        return self._summary_result(action_id,'air','optimize_equal_ic_vs_reference',result,{'designer_version':'0.8.0','combat_version':getattr(self.air_combat,'__version__','unknown'),'source_set_sha256':out.source_set_sha256})

    def _air_optimize_budget_campaign_vs_reference(self,action_id,payload,snapshot):
        self._ensure_designer_path('air_designer')
        if self.air_combat is None:raise CampaignModelError('air budget campaign optimization requires Air Combat v2.7')
        from hoi4_air_designer import (AircraftDesignContext,AircraftGenerationRequest,AircraftExhaustiveGenerator,AircraftParetoPruner,adapt_pareto_candidate)
        A=self.air_combat
        ctx=AircraftDesignContext.from_dict(self._air_context(snapshot['country'],self._progression_mio_overrides(payload,snapshot)))
        req=AircraftGenerationRequest.from_dict(payload.get('generation_request',payload.get('request',{})))
        gen=AircraftExhaustiveGenerator.from_compiled(self.compact); pr=AircraftParetoPruner.from_compiled(self.compact); out=pr.generate_and_prune(gen,ctx,req)
        budget,budget_source=self._budget_from_snapshot(payload,snapshot)
        ref_raw=payload.get('reference_aircraft')
        if not isinstance(ref_raw,Mapping):raise CampaignModelError('air budget campaign optimization requires reference_aircraft')
        ref=A.aircraft_from_mapping(ref_raw)
        if payload.get('reference_starting_planes') is not None:
            ref_planes=int(payload['reference_starting_planes'])
        else:
            ref_budget=float(payload.get('reference_budget_ic',budget))
            ref_planes=int(max(0.0,ref_budget)/ref.ic_cost)
        if ref_planes<0:raise CampaignModelError('reference_starting_planes must be nonnegative')
        mission=str(payload.get('mission_type','air_superiority')); min_range=float(payload.get('minimum_range_km',0.0) or 0.0)
        horizon=int(payload.get('horizon_days',30)); combats=int(payload.get('combats_per_day',3)); me=float(payload.get('mission_efficiency',1.0)); det=float(payload.get('common_detection',0.8)); availability=float(payload.get('combat_availability',1.0))
        rows=[]
        for cand in out.candidates:
            spec=adapt_pareto_candidate(cand,mission_type=mission); aircraft=spec.to_simulator_aircraft_stats(A)
            if float(aircraft.range_km)+1e-12<min_range:continue
            own_planes=int(budget/aircraft.ic_cost) if aircraft.ic_cost>0 else 0
            scenario=A.AirCampaignScenario(
                side_a=A.AirCampaignSide(aircraft=aircraft,starting_planes=own_planes,mission_efficiency=me,combat_availability=availability,enemy_detection=det),
                side_b=A.AirCampaignSide(aircraft=ref,starting_planes=ref_planes,mission_efficiency=me,combat_availability=availability,enemy_detection=det),
                horizon_days=horizon,combats_per_day=combats)
            result=A.simulate_campaign(scenario,include_history=False)
            rows.append({'design_id':aircraft.design_id,'design_ic_cost':float(aircraft.ic_cost),'budget_ic':budget,'own_starting_planes':own_planes,'reference_starting_planes':ref_planes,
                         'own_remaining':float(result.a_remaining),'enemy_remaining':float(result.b_remaining),'own_losses':float(result.a_combat_losses),'enemy_losses':float(result.b_combat_losses),
                         'own_ic_lost':float(result.a_ic_lost),'enemy_ic_lost':float(result.b_ic_lost),'own_ic_exchange_ratio':None if result.a_ic_exchange_ratio is None else float(result.a_ic_exchange_ratio),
                         'range_km':float(aircraft.range_km)})
        best,ordered=self._select_rows(rows,payload,[('enemy_remaining','min'),('own_remaining','max'),('enemy_ic_lost','max')])
        result={'budget_ic':budget,'budget_source':budget_source,'generated_count':int(gen.last_stats.emitted),'pareto_count':len(out.candidates),'scored_count':len(rows),'minimum_range_km':min_range,
                'reference_starting_planes':ref_planes,'horizon_days':horizon,'combats_per_day':combats,'best':best,'top_results':ordered[:int(payload.get('top_n',5))]}
        return self._summary_result(action_id,'air','optimize_budget_campaign_vs_reference',result,{'designer_version':'0.8.0','combat_version':getattr(A,'__version__','unknown'),'source_set_sha256':out.source_set_sha256},
            (BoundaryRecord('air-force-package','scenario_assumption','BOUNDED_REFERENCE_CAMPAIGN','Budgeted fighter value is conditional on the declared reference aircraft, force size, mission efficiency, detection and campaign horizon.',action_id),))

    def _air_optimize_stockpile_campaign_vs_reference(self,action_id,payload,snapshot):
        self._ensure_designer_path('air_designer')
        if self.air_combat is None:raise CampaignModelError('air stockpile campaign optimization requires Air Combat v2.7')
        from hoi4_air_designer import (AircraftDesignContext,AircraftGenerationRequest,AircraftExhaustiveGenerator,AircraftParetoPruner,adapt_pareto_candidate)
        A=self.air_combat; ctx_raw=self._air_context(snapshot['country'],self._progression_mio_overrides(payload,snapshot)); req_raw=payload.get('generation_request',payload.get('request',{})); ctx=AircraftDesignContext.from_dict(ctx_raw); req=AircraftGenerationRequest.from_dict(req_raw)
        cache_key=self._frontier_cache_key('air',ctx_raw,req_raw); cached=self._frontier_cache.get(cache_key)
        if cached is None:
            gen=AircraftExhaustiveGenerator.from_compiled(self.compact); pr=AircraftParetoPruner.from_compiled(self.compact); out=pr.generate_and_prune(gen,ctx,req); gen_stats=gen.last_stats.to_dict(); self._frontier_cache[cache_key]=(gen_stats,out)
        else: gen_stats,out=cached
        stockpile,stockpile_source=self._stockpile_from_snapshot(payload,snapshot); reserve={str(k):max(0.0,float(v)) for k,v in dict(payload.get('reserve_equipment',{}) or {}).items()}
        ref_raw=payload.get('reference_aircraft')
        if not isinstance(ref_raw,Mapping):raise CampaignModelError('air stockpile campaign optimization requires reference_aircraft')
        ref=A.aircraft_from_mapping(ref_raw); ref_planes=int(payload.get('reference_starting_planes',0))
        if ref_planes<=0:
            ref_budget=float(payload.get('reference_budget_ic',0.0)); ref_planes=int(max(0.0,ref_budget)/ref.ic_cost) if ref_budget>0 else 1
        mission=str(payload.get('mission_type','air_superiority')); min_range=float(payload.get('minimum_range_km',0.0) or 0.0); horizon=int(payload.get('horizon_days',30)); combats=int(payload.get('combats_per_day',3)); me=float(payload.get('mission_efficiency',1.0)); det=float(payload.get('common_detection',0.8)); availability=float(payload.get('combat_availability',1.0)); max_qty=payload.get('max_force_quantity')
        allowed_ids={str(x) for x in (payload.get('candidate_design_ids') or ())}
        rows=[]
        for cand in out.candidates:
            if allowed_ids and cand.design_id not in allowed_ids:continue
            spec=adapt_pareto_candidate(cand,mission_type=mission); aircraft=spec.to_simulator_aircraft_stats(A)
            if float(aircraft.range_km)+1e-12<min_range:continue
            usable=max(0.0,float(stockpile.get(aircraft.design_id,0.0))-reserve.get(aircraft.design_id,0.0)); own_planes=int(math.floor(usable+1e-12))
            if max_qty is not None:own_planes=min(own_planes,int(max_qty))
            if own_planes<=0:continue
            scenario=A.AirCampaignScenario(side_a=A.AirCampaignSide(aircraft=aircraft,starting_planes=own_planes,mission_efficiency=me,combat_availability=availability,enemy_detection=det),side_b=A.AirCampaignSide(aircraft=ref,starting_planes=ref_planes,mission_efficiency=me,combat_availability=availability,enemy_detection=det),horizon_days=horizon,combats_per_day=combats); result=A.simulate_campaign(scenario,include_history=False)
            rows.append({'design_id':aircraft.design_id,'design_ic_cost':float(aircraft.ic_cost),'stockpile_quantity':float(stockpile.get(aircraft.design_id,0.0)),'stockpile_reserved':reserve.get(aircraft.design_id,0.0),'own_starting_planes':own_planes,'reference_starting_planes':ref_planes,'own_remaining':float(result.a_remaining),'enemy_remaining':float(result.b_remaining),'own_losses':float(result.a_combat_losses),'enemy_losses':float(result.b_combat_losses),'own_ic_lost':float(result.a_ic_lost),'enemy_ic_lost':float(result.b_ic_lost),'own_ic_exchange_ratio':None if result.a_ic_exchange_ratio is None else float(result.a_ic_exchange_ratio),'range_km':float(aircraft.range_km),'production_profile':{'equipment_id':aircraft.design_id,'unit_ic':float(cand.stats.stat('build_cost_ic')),'resources_per_factory':dict(cand.stats.resources),'factory_type':'mil'}})
        best,ordered=self._select_rows(rows,payload,[('enemy_remaining','min'),('own_remaining','max'),('enemy_ic_lost','max')])
        result={'stockpile_source':stockpile_source,'generated_count':int(gen_stats.get('emitted',0)),'pareto_count':len(out.candidates),'scored_count':len(rows),'minimum_range_km':min_range,'reference_starting_planes':ref_planes,'horizon_days':horizon,'combats_per_day':combats,'best':best,'top_results':ordered[:int(payload.get('top_n',5))]}
        return self._summary_result(action_id,'air','optimize_stockpile_campaign_vs_reference',result,{'designer_version':'0.8.0','combat_version':getattr(A,'__version__','unknown'),'source_set_sha256':out.source_set_sha256},(BoundaryRecord('air-stockpile-buildability','model_boundary','EXACT_DESIGN_ID_STOCKPILE_QUANTITY','Aircraft quantity is taken from the Macro stockpile under the Designer deterministic design ID. Exactness requires the producing Macro line to use the supplied candidate production profile; training, wing organization and operational basing remain outside this quantity check.',action_id),BoundaryRecord('air-force-package','scenario_assumption','BOUNDED_REFERENCE_CAMPAIGN','Fighter value is conditional on the declared reference aircraft, mission state and campaign horizon.',action_id)))

    def _ship_generate_pareto(self,action_id,payload,snapshot):
        self._ensure_designer_path('ship_designer')
        import hoi4_ship_designer as _pkg
        if not str(getattr(_pkg,'__version__','')).startswith('0.5'): raise CampaignModelError('Ship Designer version mismatch')
        from hoi4_ship_designer import ShipDesignContext,ShipGenerationRequest,ShipExhaustiveGenerator,ShipParetoPruner
        root=self.paths['ship_designer']; unlock=self.m.find_file(root,'naval_designer_unlocks_1.19.2.json'); u=json.loads(unlock.read_text(encoding='utf-8'))
        ctx=ShipDesignContext.from_dict(self._ship_context(snapshot['country'],self._progression_mio_overrides(payload,snapshot))); req=ShipGenerationRequest.from_dict(payload.get('generation_request',payload.get('request',{})))
        gen=ShipExhaustiveGenerator.from_compiled(self.compact,u); pr=ShipParetoPruner.from_compiled(self.compact,u); out=pr.generate_and_prune(gen,ctx,req)
        res={'generated_stats':gen.last_stats.to_dict(),'pareto_stats':dict(out.stats),'candidate_count':len(out.candidates),'candidate_design_ids':[x.design_id for x in out.candidates]}
        if payload.get('include_candidates'):res['candidates']=[x.to_dict(include_trace=bool(payload.get('include_trace'))) for x in out.candidates]
        if payload.get('include_production_profiles'):
            res['production_profiles']=[{'design_id':x.design_id,'equipment_id':x.design_id,'unit_ic':float(x.stats.stat('build_cost_ic')),'resources_per_factory':dict(x.stats.resources),'factory_type':'dockyard'} for x in out.candidates]
        return self._summary_result(action_id,'naval','generate_pareto',res,{'designer_version':'0.5.0','source_set_sha256':out.source_set_sha256})

    def _naval_optimize_budget_vs_reference(self,action_id,payload,snapshot):
        self._ensure_designer_path('ship_designer')
        if self.naval_combat is None:raise CampaignModelError('naval budget optimization requires Naval Combat v2.2')
        from hoi4_ship_designer import ShipDesignContext,ShipGenerationRequest,ShipExhaustiveGenerator,ShipParetoPruner,adapt_pareto_candidate
        N=self.naval_combat; root=self.paths['ship_designer']; unlock=self.m.find_file(root,'naval_designer_unlocks_1.19.2.json'); u=json.loads(unlock.read_text(encoding='utf-8'))
        ctx=ShipDesignContext.from_dict(self._ship_context(snapshot['country'],self._progression_mio_overrides(payload,snapshot))); req=ShipGenerationRequest.from_dict(payload.get('generation_request',payload.get('request',{})))
        gen=ShipExhaustiveGenerator.from_compiled(self.compact,u); pr=ShipParetoPruner.from_compiled(self.compact,u); out=pr.generate_and_prune(gen,ctx,req)
        budget,budget_source=self._budget_from_snapshot(payload,snapshot)
        raw_ref=payload.get('reference_fleet')
        if isinstance(raw_ref,(str,bytes)) or not isinstance(raw_ref,(list,tuple)) or not raw_ref:raise CampaignModelError('naval budget optimization requires nonempty reference_fleet')
        ref=[]
        for i,row in enumerate(raw_ref):
            if not isinstance(row,Mapping) or not isinstance(row.get('ship'),Mapping):raise CampaignModelError(f'reference_fleet[{i}] requires ship mapping')
            ref.append(N.FleetEntry(N.ShipStats(**dict(row['ship'])),int(row.get('quantity',1))))
        raw_settings=dict(payload.get('settings',{}) or {});
        if isinstance(raw_settings.get('side_a'),Mapping):raw_settings['side_a']=N.BattleSideSettings(**dict(raw_settings['side_a']))
        if isinstance(raw_settings.get('side_b'),Mapping):raw_settings['side_b']=N.BattleSideSettings(**dict(raw_settings['side_b']))
        settings=N.BattleSettings(**raw_settings)
        rows=[]
        for cand in out.candidates:
            spec=adapt_pareto_candidate(cand); ship=spec.to_simulator_ship_stats(N); qty=int(budget/ship.ic_cost) if ship.ic_cost>0 else 0
            if qty<=0:continue
            sim=N.simulate_battle((N.FleetEntry(ship,qty),),tuple(ref),settings,include_helpers=False); final=asdict(sim)['timeline'][-1]
            rows.append({'design_id':ship.design_id,'ship_class':ship.ship_class,'design_ic_cost':float(ship.ic_cost),'budget_ic':budget,'own_ship_quantity':qty,
                         'own_total_hp':float(final['a_total_hp']),'enemy_total_hp':float(final['b_total_hp']),'own_full_hp_ship_equivalents':float(final['a_full_hp_ship_equivalents']),'enemy_full_hp_ship_equivalents':float(final['b_full_hp_ship_equivalents']),
                         'own_ic_damage_taken':float(final['a_ic_equivalent_str_damage']),'enemy_ic_damage_taken':float(final['b_ic_equivalent_str_damage']),'hours':int(final['hour'])})
        best,ordered=self._select_rows(rows,payload,[('enemy_total_hp','min'),('own_total_hp','max'),('enemy_ic_damage_taken','max'),('own_ic_damage_taken','min')])
        result={'budget_ic':budget,'budget_source':budget_source,'generated_count':int(gen_stats.get('emitted',0)),'pareto_count':len(out.candidates),'scored_count':len(rows),'best':best,'top_results':ordered[:int(payload.get('top_n',5))]}
        return self._summary_result(action_id,'naval','optimize_budget_vs_reference',result,{'designer_version':'0.5.0','combat_version':getattr(N,'__version__','unknown'),'source_set_sha256':out.source_set_sha256},
            (BoundaryRecord('naval-force-package','model_parity','WORKBOOK_FULL_TIMELINE_PARITY','Budgeted naval value uses the deterministic v1.44 workbook-parity battle model and is conditional on the declared reference fleet/settings.',action_id),))

    def _naval_optimize_stockpile_vs_reference(self,action_id,payload,snapshot):
        self._ensure_designer_path('ship_designer')
        if self.naval_combat is None:raise CampaignModelError('naval stockpile optimization requires Naval Combat v2.2')
        from hoi4_ship_designer import ShipDesignContext,ShipGenerationRequest,ShipExhaustiveGenerator,ShipParetoPruner,adapt_pareto_candidate
        N=self.naval_combat; root=self.paths['ship_designer']; unlock=self.m.find_file(root,'naval_designer_unlocks_1.19.2.json'); u=json.loads(unlock.read_text(encoding='utf-8')); ctx_raw=self._ship_context(snapshot['country'],self._progression_mio_overrides(payload,snapshot)); req_raw=payload.get('generation_request',payload.get('request',{})); ctx=ShipDesignContext.from_dict(ctx_raw); req=ShipGenerationRequest.from_dict(req_raw)
        cache_key=self._frontier_cache_key('naval',ctx_raw,req_raw); cached=self._frontier_cache.get(cache_key)
        if cached is None:
            gen=ShipExhaustiveGenerator.from_compiled(self.compact,u); pr=ShipParetoPruner.from_compiled(self.compact,u); out=pr.generate_and_prune(gen,ctx,req); gen_stats=gen.last_stats.to_dict(); self._frontier_cache[cache_key]=(gen_stats,out)
        else: gen_stats,out=cached
        stockpile,stockpile_source=self._stockpile_from_snapshot(payload,snapshot); reserve={str(k):max(0.0,float(v)) for k,v in dict(payload.get('reserve_equipment',{}) or {}).items()}; max_qty=payload.get('max_force_quantity')
        raw_ref=payload.get('reference_fleet')
        if isinstance(raw_ref,(str,bytes)) or not isinstance(raw_ref,(list,tuple)) or not raw_ref:raise CampaignModelError('naval stockpile optimization requires nonempty reference_fleet')
        ref=[]
        for i,row in enumerate(raw_ref):
            if not isinstance(row,Mapping) or not isinstance(row.get('ship'),Mapping):raise CampaignModelError(f'reference_fleet[{i}] requires ship mapping')
            ref.append(N.FleetEntry(N.ShipStats(**dict(row['ship'])),int(row.get('quantity',1))))
        raw_settings=dict(payload.get('settings',{}) or {})
        if isinstance(raw_settings.get('side_a'),Mapping):raw_settings['side_a']=N.BattleSideSettings(**dict(raw_settings['side_a']))
        if isinstance(raw_settings.get('side_b'),Mapping):raw_settings['side_b']=N.BattleSideSettings(**dict(raw_settings['side_b']))
        settings=N.BattleSettings(**raw_settings); allowed_ids={str(x) for x in (payload.get('candidate_design_ids') or ())}; rows=[]
        for cand in out.candidates:
            if allowed_ids and cand.design_id not in allowed_ids:continue
            spec=adapt_pareto_candidate(cand); ship=spec.to_simulator_ship_stats(N); usable=max(0.0,float(stockpile.get(ship.design_id,0.0))-reserve.get(ship.design_id,0.0)); qty=int(math.floor(usable+1e-12))
            if max_qty is not None:qty=min(qty,int(max_qty))
            if qty<=0:continue
            sim=N.simulate_battle((N.FleetEntry(ship,qty),),tuple(ref),settings,include_helpers=False); final=asdict(sim)['timeline'][-1]
            rows.append({'design_id':ship.design_id,'ship_class':ship.ship_class,'design_ic_cost':float(ship.ic_cost),'stockpile_quantity':float(stockpile.get(ship.design_id,0.0)),'stockpile_reserved':reserve.get(ship.design_id,0.0),'own_ship_quantity':qty,'own_total_hp':float(final['a_total_hp']),'enemy_total_hp':float(final['b_total_hp']),'own_full_hp_ship_equivalents':float(final['a_full_hp_ship_equivalents']),'enemy_full_hp_ship_equivalents':float(final['b_full_hp_ship_equivalents']),'own_ic_damage_taken':float(final['a_ic_equivalent_str_damage']),'enemy_ic_damage_taken':float(final['b_ic_equivalent_str_damage']),'hours':int(final['hour']),'production_profile':{'equipment_id':ship.design_id,'unit_ic':float(cand.stats.stat('build_cost_ic')),'resources_per_factory':dict(cand.stats.resources),'factory_type':'dockyard'}})
        best,ordered=self._select_rows(rows,payload,[('enemy_total_hp','min'),('own_total_hp','max'),('enemy_ic_damage_taken','max'),('own_ic_damage_taken','min')])
        result={'stockpile_source':stockpile_source,'generated_count':int(gen_stats.get('emitted',0)),'pareto_count':len(out.candidates),'scored_count':len(rows),'best':best,'top_results':ordered[:int(payload.get('top_n',5))]}
        return self._summary_result(action_id,'naval','optimize_stockpile_vs_reference',result,{'designer_version':'0.5.0','combat_version':getattr(N,'__version__','unknown'),'source_set_sha256':out.source_set_sha256},(BoundaryRecord('naval-stockpile-buildability','model_boundary','EXACT_DESIGN_ID_STOCKPILE_QUANTITY','Ship quantity is taken from the Macro stockpile under the Designer deterministic design ID. Exactness requires the producing Macro dockyard line to use the supplied candidate production profile; commissioning, repair and basing constraints remain outside this quantity check.',action_id),BoundaryRecord('naval-force-package','model_parity','WORKBOOK_FULL_TIMELINE_PARITY','Naval value uses the deterministic v1.44 workbook-parity battle model and is conditional on the declared reference fleet/settings.',action_id)))

    def _land_generate_pareto(self,action_id,payload,snapshot):
        self._ensure_designer_path('land_designer')
        import hoi4_land_designer as _pkg
        if not str(getattr(_pkg,'__version__','')).startswith('0.14'): raise CampaignModelError('Land Designer version mismatch')
        from hoi4_land_designer import DivisionContext,DivisionLegalityContext,DivisionGenerationRequest,DivisionConstrainedGenerator,DivisionParetoPruner,DivisionParetoPolicy
        dctx=DivisionContext.from_dict(self._land_context(snapshot['country'],payload.get('division_context_overrides'))); lctx=DivisionLegalityContext.from_dict(self._land_legality(snapshot['country'],payload.get('legality_context_overrides'))); req=DivisionGenerationRequest.from_dict(payload.get('generation_request',payload.get('request',{})))
        gen=DivisionConstrainedGenerator.from_compiled(self.compact); gres=gen.generate(lctx,dctx,req)
        policy=DivisionParetoPolicy.from_dict(payload['pareto_policy']) if payload.get('pareto_policy') else None; pr=DivisionParetoPruner.from_compiled(self.compact,policy=policy); out=pr.prune_generated(gres.divisions,lctx,dctx)
        res={'generation_stats':dict(gres.stats),'pareto_stats':dict(out.stats),'candidate_count':len(out.candidates),'candidate_template_ids':[x.template_id for x in out.candidates]}
        if payload.get('include_candidates'):res['candidates']=[x.to_dict() for x in out.candidates]
        if payload.get('include_production_profiles'):
            res['production_profiles']=[{'template_id':x.template_id,'equipment_requirements':[{'equipment_id':r.equipment_id,'quantity_per_division':float(r.quantity),'unit_ic':float(r.unit_ic),'resources_per_factory':dict(r.resources_per_unit)} for r in x.stats.equipment_requirements]} for x in out.candidates]
        return self._summary_result(action_id,'land','generate_pareto',res,{'designer_version':'0.14.0','source_set_sha256':out.source_set_sha256})

    def _land_optimize_budget_vs_reference(self,action_id,payload,snapshot):
        self._ensure_designer_path('land_designer')
        if self.land_combat is None or self.land_adapter is None:raise CampaignModelError('land budget optimization requires Land Designer, Adapter v1.0 and Combat v2.9')
        from hoi4_land_designer import DivisionContext,DivisionLegalityContext,DivisionGenerationRequest,DivisionConstrainedGenerator,DivisionParetoPruner,DivisionParetoPolicy
        L=self.land_combat
        dctx=DivisionContext.from_dict(self._land_context(snapshot['country'],payload.get('division_context_overrides'))); lctx=DivisionLegalityContext.from_dict(self._land_legality(snapshot['country'],payload.get('legality_context_overrides'))); req=DivisionGenerationRequest.from_dict(payload.get('generation_request',payload.get('request',{})))
        gen=DivisionConstrainedGenerator.from_compiled(self.compact); gres=gen.generate(lctx,dctx,req)
        policy=DivisionParetoPolicy.from_dict(payload['pareto_policy']) if payload.get('pareto_policy') else None; pr=DivisionParetoPruner.from_compiled(self.compact,policy=policy); out=pr.prune_generated(gres.divisions,lctx,dctx)
        budget,budget_source=self._budget_from_snapshot(payload,snapshot)
        ref_raw=payload.get('reference_division')
        if not isinstance(ref_raw,Mapping):raise CampaignModelError('land budget optimization requires reference_division simulator stats')
        reference=L.division_stats_from_dict(ref_raw); ref_qty=int(payload.get('reference_quantity',1)); role=str(payload.get('role','attacker')).lower()
        if ref_qty<=0 or role not in {'attacker','defender'}:raise CampaignModelError('reference_quantity must be positive and role must be attacker|defender')
        overrides=dict(payload.get('battle_overrides',{}) or {}); mode=str(payload.get('mode','expected'))
        rows=[]
        for cand in out.candidates:
            spec=self.land_adapter.adapt_division_stat_result(cand.stats,name=str(payload.get('candidate_name') or cand.template_id))
            own=spec.to_simulator_division_stats(L); own_qty=int(budget/own.ic_cost) if own.ic_cost>0 else 0
            if own_qty<=0:continue
            own_group={'stats':asdict(own),'quantity':own_qty}; ref_group={'stats':asdict(reference),'quantity':ref_qty}
            battle={'attacker':{'name':'Candidate' if role=='attacker' else 'Reference','groups':[own_group if role=='attacker' else ref_group]},
                    'defender':{'name':'Candidate' if role=='defender' else 'Reference','groups':[own_group if role=='defender' else ref_group]}}
            battle.update(overrides); b=L.battle_from_dict(battle)
            if mode=='expected':sim=L.simulate_expected(b,include_history=False)
            elif mode=='stochastic':sim=L.simulate_stochastic(b,seed=int(payload.get('seed',1)),include_history=False)
            else:raise CampaignModelError(f'unsupported land force mode {mode}')
            r=L._result_payload(sim,False) if hasattr(L,'_result_payload') else asdict(sim)
            own_prefix='attacker' if role=='attacker' else 'defender'; enemy_prefix='defender' if role=='attacker' else 'attacker'
            outcome=str(r.get('outcome','')); own_wins=outcome.lower().startswith(role)
            rows.append({'template_id':cand.template_id,'design_ic_cost':float(own.ic_cost),'budget_ic':budget,'own_force_quantity':own_qty,'reference_quantity':ref_qty,'own_wins':own_wins,'hours':float(r.get('hours',0)),
                         'own_manpower_lost':float(r[f'{own_prefix}_manpower_lost']),'enemy_manpower_lost':float(r[f'{enemy_prefix}_manpower_lost']),
                         'own_equipment_ic_lost':float(r[f'{own_prefix}_equipment_ic_lost']),'enemy_equipment_ic_lost':float(r[f'{enemy_prefix}_equipment_ic_lost']),
                         'own_remaining_org_fraction':float(r[f'{own_prefix}_all_surviving_org_fraction']),'enemy_remaining_org_fraction':float(r[f'{enemy_prefix}_all_surviving_org_fraction']),
                         'own_routed':float(r[f'{own_prefix}_routed']),'enemy_routed':float(r[f'{enemy_prefix}_routed']),'own_destroyed_divisions':float(r[f'{own_prefix}_destroyed_divisions']),'enemy_destroyed_divisions':float(r[f'{enemy_prefix}_destroyed_divisions'])})
        best,ordered=self._select_rows(rows,payload,[('own_wins','max'),('enemy_routed','max'),('enemy_remaining_org_fraction','min'),('hours','min'),('own_equipment_ic_lost','min')])
        result={'budget_ic':budget,'budget_source':budget_source,'generation_stats':generation_stats,'pareto_count':len(out.candidates),'scored_count':len(rows),'role':role,'reference_quantity':ref_qty,'best':best,'top_results':ordered[:int(payload.get('top_n',5))]}
        return self._summary_result(action_id,'land','optimize_budget_vs_reference',result,{'designer_version':'0.14.0','adapter_version':getattr(self.land_adapter,'ADAPTER_VERSION','unknown'),'combat_version':getattr(L,'__version__','unknown'),'source_set_sha256':out.source_set_sha256},
            (BoundaryRecord('land-force-package','scenario_assumption','BOUNDED_REFERENCE_BATTLE','Budgeted land value is conditional on the declared reference division, force size and battle scenario; operational movement and theatre effects are outside this comparison.',action_id),))

    def _land_optimize_stockpile_vs_reference(self,action_id,payload,snapshot):
        self._ensure_designer_path('land_designer')
        if self.land_combat is None or self.land_adapter is None:raise CampaignModelError('land stockpile optimization requires Land Designer, Adapter v1.0 and Combat v2.9')
        from hoi4_land_designer import DivisionContext,DivisionLegalityContext,DivisionGenerationRequest,DivisionConstrainedGenerator,DivisionParetoPruner,DivisionParetoPolicy
        L=self.land_combat
        dctx_raw=self._land_context(snapshot['country'],payload.get('division_context_overrides')); lctx_raw=self._land_legality(snapshot['country'],payload.get('legality_context_overrides')); req_raw=payload.get('generation_request',payload.get('request',{})); dctx=DivisionContext.from_dict(dctx_raw); lctx=DivisionLegalityContext.from_dict(lctx_raw); req=DivisionGenerationRequest.from_dict(req_raw)
        policy_raw=payload.get('pareto_policy') or {}; cache_key=self._frontier_cache_key('land',{'division':dctx_raw,'legality':lctx_raw},req_raw,policy_raw); cached=self._frontier_cache.get(cache_key)
        if cached is None:
            gen=DivisionConstrainedGenerator.from_compiled(self.compact); gres=gen.generate(lctx,dctx,req); policy=DivisionParetoPolicy.from_dict(payload['pareto_policy']) if payload.get('pareto_policy') else None; pr=DivisionParetoPruner.from_compiled(self.compact,policy=policy); out=pr.prune_generated(gres.divisions,lctx,dctx); generation_stats=dict(gres.stats); self._frontier_cache[cache_key]=(generation_stats,out)
        else: generation_stats,out=cached
        stockpile,stockpile_source=self._stockpile_from_snapshot(payload,snapshot); reserve=dict(payload.get('reserve_equipment',{}) or {}); max_qty=payload.get('max_force_quantity')
        ref_raw=payload.get('reference_division')
        if not isinstance(ref_raw,Mapping):raise CampaignModelError('land stockpile optimization requires reference_division simulator stats')
        reference=L.division_stats_from_dict(ref_raw); ref_qty=int(payload.get('reference_quantity',1)); role=str(payload.get('role','attacker')).lower()
        if ref_qty<=0 or role not in {'attacker','defender'}:raise CampaignModelError('reference_quantity must be positive and role must be attacker|defender')
        overrides=dict(payload.get('battle_overrides',{}) or {}); mode=str(payload.get('mode','expected')); allowed_ids={str(x) for x in (payload.get('candidate_template_ids') or ())}; rows=[]
        for cand in out.candidates:
            if allowed_ids and cand.template_id not in allowed_ids:continue
            spec=self.land_adapter.adapt_division_stat_result(cand.stats,name=str(payload.get('candidate_name') or cand.template_id)); own=spec.to_simulator_division_stats(L)
            requirements={}
            for item in spec.equipment_requirements:
                requirements[item.equipment_id]=requirements.get(item.equipment_id,0.0)+float(item.quantity)
            build=self._buildable_force_from_stockpile(requirements,stockpile,reserve,max_quantity=None if max_qty is None else int(max_qty)); own_qty=int(build['force_quantity'])
            if own_qty<=0:continue
            own_group={'stats':asdict(own),'quantity':own_qty}; ref_group={'stats':asdict(reference),'quantity':ref_qty}
            battle={'attacker':{'name':'Candidate' if role=='attacker' else 'Reference','groups':[own_group if role=='attacker' else ref_group]},'defender':{'name':'Candidate' if role=='defender' else 'Reference','groups':[own_group if role=='defender' else ref_group]}}
            battle.update(overrides); b=L.battle_from_dict(battle)
            if mode=='expected':sim=L.simulate_expected(b,include_history=False)
            elif mode=='stochastic':sim=L.simulate_stochastic(b,seed=int(payload.get('seed',1)),include_history=False)
            else:raise CampaignModelError(f'unsupported land force mode {mode}')
            r=L._result_payload(sim,False) if hasattr(L,'_result_payload') else asdict(sim); own_prefix='attacker' if role=='attacker' else 'defender'; enemy_prefix='defender' if role=='attacker' else 'attacker'; outcome=str(r.get('outcome','')); own_wins=outcome.lower().startswith(role)
            row={'template_id':cand.template_id,'design_ic_cost':float(own.ic_cost),'own_force_quantity':own_qty,'reference_quantity':ref_qty,'own_wins':own_wins,'hours':float(r.get('hours',0)),'own_manpower_lost':float(r[f'{own_prefix}_manpower_lost']),'enemy_manpower_lost':float(r[f'{enemy_prefix}_manpower_lost']),'own_equipment_ic_lost':float(r[f'{own_prefix}_equipment_ic_lost']),'enemy_equipment_ic_lost':float(r[f'{enemy_prefix}_equipment_ic_lost']),'own_remaining_org_fraction':float(r[f'{own_prefix}_all_surviving_org_fraction']),'enemy_remaining_org_fraction':float(r[f'{enemy_prefix}_all_surviving_org_fraction']),'own_routed':float(r[f'{own_prefix}_routed']),'enemy_routed':float(r[f'{enemy_prefix}_routed']),'own_destroyed_divisions':float(r[f'{own_prefix}_destroyed_divisions']),'enemy_destroyed_divisions':float(r[f'{enemy_prefix}_destroyed_divisions'])}
            row.update(build); rows.append(row)
        best,ordered=self._select_rows(rows,payload,[('own_wins','max'),('enemy_routed','max'),('enemy_remaining_org_fraction','min'),('hours','min'),('own_equipment_ic_lost','min')])
        result={'stockpile_source':stockpile_source,'stockpile':dict(sorted(stockpile.items())),'reserve_equipment':dict(sorted((str(k),float(v)) for k,v in reserve.items())),'generation_stats':generation_stats,'pareto_count':len(out.candidates),'scored_count':len(rows),'role':role,'reference_quantity':ref_qty,'best':best,'top_results':ordered[:int(payload.get('top_n',5))]}
        return self._summary_result(action_id,'land','optimize_stockpile_vs_reference',result,{'designer_version':'0.14.0','adapter_version':getattr(self.land_adapter,'ADAPTER_VERSION','unknown'),'combat_version':getattr(L,'__version__','unknown'),'source_set_sha256':out.source_set_sha256},(BoundaryRecord('land-stockpile-buildability','model_boundary','EXACT_EQUIPMENT_STOCKPILE_BUILDABILITY_WITHIN_DECLARED_TEMPLATE','Division quantity is constrained by the Designer candidate exact equipment requirements and Macro campaign stockpile. Manpower, training/deployment time and equipment already committed to other formations remain outside this operation unless represented by explicit reserves/caps.',action_id),BoundaryRecord('land-force-package','scenario_assumption','BOUNDED_REFERENCE_BATTLE','Land value is conditional on the declared reference division, force size and battle scenario; operational movement and theatre effects are outside this comparison.',action_id)))

    def _land_optimize_fieldable_vs_reference(self,action_id,payload,snapshot):
        self._ensure_designer_path('land_designer')
        if self.land_combat is None or self.land_adapter is None:raise CampaignModelError('land fieldable optimization requires Land Designer, Adapter v1.0 and Combat v2.9')
        if self.force_baseline_compiler is None and not isinstance(payload.get('force_baseline'),Mapping):
            raise CampaignModelError('land fieldable optimization requires ProjectOracleBridge hoi4_source or explicit force_baseline')
        from hoi4_land_designer import DivisionContext,DivisionLegalityContext,DivisionGenerationRequest,DivisionConstrainedGenerator,DivisionParetoPruner,DivisionParetoPolicy
        L=self.land_combat
        dctx_raw=self._land_context(snapshot['country'],payload.get('division_context_overrides')); lctx_raw=self._land_legality(snapshot['country'],payload.get('legality_context_overrides')); req_raw=payload.get('generation_request',payload.get('request',{})); dctx=DivisionContext.from_dict(dctx_raw); lctx=DivisionLegalityContext.from_dict(lctx_raw); req=DivisionGenerationRequest.from_dict(req_raw)
        policy_raw=payload.get('pareto_policy') or {}; cache_key=self._frontier_cache_key('land',{'division':dctx_raw,'legality':lctx_raw},req_raw,policy_raw); cached=self._frontier_cache.get(cache_key)
        if cached is None:
            gen=DivisionConstrainedGenerator.from_compiled(self.compact); gres=gen.generate(lctx,dctx,req); policy=DivisionParetoPolicy.from_dict(payload['pareto_policy']) if payload.get('pareto_policy') else None; pr=DivisionParetoPruner.from_compiled(self.compact,policy=policy); out=pr.prune_generated(gres.divisions,lctx,dctx); generation_stats=dict(gres.stats); self._frontier_cache[cache_key]=(generation_stats,out)
        else: generation_stats,out=cached
        stockpile,stockpile_source=self._stockpile_from_snapshot(payload,snapshot); reserve=dict(payload.get('reserve_equipment',{}) or {}); max_qty=payload.get('max_force_quantity')
        if isinstance(payload.get('force_baseline'),Mapping): baseline=dict(payload['force_baseline'])
        else: baseline=self.force_baseline_compiler.compile(snapshot['country'],snapshot.get('markers',{})).to_dict()
        available=float(payload.get('available_manpower_override',baseline.get('baseline_available_manpower',0.0))); training_capacity=float(payload.get('training_capacity_manpower_override',baseline.get('training_capacity_manpower',0.0))); reserved_mp=float(payload.get('reserved_manpower',0.0)); training_start=payload.get('training_start_date',snapshot.get('date')); full_training=bool(payload.get('require_full_deployment_training',False)); min_frac=float(payload.get('minimum_deployment_training_fraction',0.2))
        ref_raw=payload.get('reference_division')
        if not isinstance(ref_raw,Mapping):raise CampaignModelError('land fieldable optimization requires reference_division simulator stats')
        reference=L.division_stats_from_dict(ref_raw); ref_qty=int(payload.get('reference_quantity',1)); role=str(payload.get('role','attacker')).lower()
        if ref_qty<=0 or role not in {'attacker','defender'}:raise CampaignModelError('reference_quantity must be positive and role must be attacker|defender')
        overrides=dict(payload.get('battle_overrides',{}) or {}); mode=str(payload.get('mode','expected')); allowed_ids={str(x) for x in (payload.get('candidate_template_ids') or ())}; rows=[]
        for cand in out.candidates:
            if allowed_ids and cand.template_id not in allowed_ids:continue
            spec=self.land_adapter.adapt_division_stat_result(cand.stats,name=str(payload.get('candidate_name') or cand.template_id)); own=spec.to_simulator_division_stats(L)
            requirements={}
            for item in spec.equipment_requirements: requirements[item.equipment_id]=requirements.get(item.equipment_id,0.0)+float(item.quantity)
            build=self._buildable_force_from_stockpile(requirements,stockpile,reserve,max_quantity=None if max_qty is None else int(max_qty))
            training_time=template_training_time_from_candidate(cand,self.compact)
            field=fieldable_force_quantity(equipment_force_quantity=int(build['force_quantity']),manpower_per_force=float(own.manpower),available_manpower=available,training_capacity_manpower=training_capacity,template_training_time_days=training_time,training_start_date=training_start,evaluation_date=snapshot.get('date'),reserved_manpower=reserved_mp,minimum_deployment_training_fraction=min_frac,require_full_deployment_training=full_training)
            own_qty=int(field.fieldable_force_quantity)
            if own_qty<=0:continue
            own_group={'stats':asdict(own),'quantity':own_qty}; ref_group={'stats':asdict(reference),'quantity':ref_qty}; battle={'attacker':{'name':'Candidate' if role=='attacker' else 'Reference','groups':[own_group if role=='attacker' else ref_group]},'defender':{'name':'Candidate' if role=='defender' else 'Reference','groups':[own_group if role=='defender' else ref_group]}}; battle.update(overrides); b=L.battle_from_dict(battle)
            if mode=='expected':sim=L.simulate_expected(b,include_history=False)
            elif mode=='stochastic':sim=L.simulate_stochastic(b,seed=int(payload.get('seed',1)),include_history=False)
            else:raise CampaignModelError(f'unsupported land force mode {mode}')
            r=L._result_payload(sim,False) if hasattr(L,'_result_payload') else asdict(sim); own_prefix='attacker' if role=='attacker' else 'defender'; enemy_prefix='defender' if role=='attacker' else 'attacker'; outcome=str(r.get('outcome','')); own_wins=outcome.lower().startswith(role)
            row={'template_id':cand.template_id,'design_ic_cost':float(own.ic_cost),'equipment_buildable_quantity':int(build['force_quantity']),'own_force_quantity':own_qty,'reference_quantity':ref_qty,'own_wins':own_wins,'hours':float(r.get('hours',0)),'own_manpower_lost':float(r[f'{own_prefix}_manpower_lost']),'enemy_manpower_lost':float(r[f'{enemy_prefix}_manpower_lost']),'own_equipment_ic_lost':float(r[f'{own_prefix}_equipment_ic_lost']),'enemy_equipment_ic_lost':float(r[f'{enemy_prefix}_equipment_ic_lost']),'own_remaining_org_fraction':float(r[f'{own_prefix}_all_surviving_org_fraction']),'enemy_remaining_org_fraction':float(r[f'{enemy_prefix}_all_surviving_org_fraction']),'own_routed':float(r[f'{own_prefix}_routed']),'enemy_routed':float(r[f'{enemy_prefix}_routed']),'own_destroyed_divisions':float(r[f'{own_prefix}_destroyed_divisions']),'enemy_destroyed_divisions':float(r[f'{enemy_prefix}_destroyed_divisions']),'fieldability':field.to_dict()}
            row.update(build); rows.append(row)
        best,ordered=self._select_rows(rows,payload,[('own_wins','max'),('enemy_routed','max'),('enemy_remaining_org_fraction','min'),('hours','min'),('own_equipment_ic_lost','min')])
        result={'stockpile_source':stockpile_source,'stockpile':dict(sorted(stockpile.items())),'reserve_equipment':dict(sorted((str(k),float(v)) for k,v in reserve.items())),'force_baseline':baseline,'generation_stats':generation_stats,'pareto_count':len(out.candidates),'scored_count':len(rows),'role':role,'reference_quantity':ref_qty,'best':best,'top_results':ordered[:int(payload.get('top_n',5))]}
        return self._summary_result(action_id,'land','optimize_fieldable_vs_reference',result,{'designer_version':'0.14.0','adapter_version':getattr(self.land_adapter,'ADAPTER_VERSION','unknown'),'combat_version':getattr(L,'__version__','unknown'),'source_set_sha256':out.source_set_sha256},(BoundaryRecord('land-fieldable-manpower','model_boundary','SOURCE_BACKED_BASELINE_POPULATION_AND_STARTING_OOB_NO_DYNAMIC_GROWTH','Fieldable quantity subtracts source-backed starting Land/Air/Naval manpower from source-backed recruitable population under the active conscription law. Dynamic population growth, casualties, mobilisation delay and runtime manpower modifiers are not yet continuous.',action_id),BoundaryRecord('land-fieldable-training','model_boundary','SOURCE_INFERRED_TRAINING_COHORT_MODEL_EXECUTABLE_VALIDATION_PENDING','Training time uses the maximum source sub-unit training_time and source deployment/training-cap defines; exact executable queue timing remains unvalidated.',action_id),BoundaryRecord('land-force-package','scenario_assumption','BOUNDED_REFERENCE_BATTLE','Land value is conditional on the declared reference division, force size and battle scenario; operational movement and theatre effects are outside this comparison.',action_id)))

    def _operational_breakthrough_corridor(self,action_id,payload,snapshot):
        if self.land_combat is None:
            raise CampaignModelError('operational breakthrough corridor requires Land Combat v2.9')
        result=OperationalTheatreEngine(self.land_combat).evaluate_breakthrough_corridor(payload)
        boundaries=(
            BoundaryRecord('operational-movement','model_boundary',MOVEMENT_STATUS,'Operational movement is a declared route-distance / division-speed abstraction; province pathing, infrastructure and exact movement ticks are not yet reproduced.',action_id),
            BoundaryRecord('operational-logistics','model_boundary',LOGISTICS_STATUS,'Supply/fuel are reported and may be hard-gated by explicit corridor capacities; this is not yet the full HOI4 logistics network.',action_id),
            BoundaryRecord('operational-state-carryover','model_boundary',STATE_CARRYOVER_STATUS,'The breach force incurs real Land Combat losses, while the declared exploitation reserve is held out of the breach and begins movement unworn; enemy operational reserves and follow-on battles are not yet simulated.',action_id),
        )
        return self._summary_result(action_id,'operational','breakthrough_corridor',result.to_dict(),{'orchestrator_version':'0.16.0','operational_version':OPERATIONAL_VERSION,'land_combat_version':getattr(self.land_combat,'__version__','unknown')},boundaries)

    def _air_equal_ic(self,action_id,payload,snapshot):
        A=self.air_combat; a=A.aircraft_from_mapping(payload['aircraft_a']); b=A.aircraft_from_mapping(payload['aircraft_b'])
        out=A.compare_equal_ic(a,b,budget_per_side=float(payload.get('budget_per_side',payload.get('budget',35000.0))),mission_efficiency_a=float(payload.get('mission_efficiency_a',1.0)),mission_efficiency_b=float(payload.get('mission_efficiency_b',1.0)),detection_a=float(payload.get('detection_a',payload.get('detection_by_a',1.0))),detection_b=float(payload.get('detection_b',payload.get('detection_by_b',1.0))))
        return self._summary_result(action_id,'air','equal_ic',asdict(out),{'combat_version':getattr(A,'__version__','unknown')})
    def _land_combat(self,action_id,payload,snapshot):
        L=self.land_combat
        battle=L.workbook_example() if payload.get('use_workbook_example') else L.battle_from_dict(payload['battle'])
        mode=str(payload.get('mode','expected'))
        if mode=='expected': out=L.simulate_expected(battle,include_history=bool(payload.get('include_history',False)))
        elif mode=='stochastic': out=L.simulate_stochastic(battle,seed=int(payload.get('seed',1)),include_history=bool(payload.get('include_history',False)))
        else: raise CampaignModelError(f'unsupported land combat mode {mode}')
        result=L._result_payload(out,bool(payload.get('include_history',False))) if hasattr(L,'_result_payload') else asdict(out)
        return self._summary_result(action_id,'land','combat',result,{'combat_version':getattr(L,'__version__','unknown')})
    def _naval_battle(self,action_id,payload,snapshot):
        N=self.naval_combat
        def ship(d): return N.ShipStats(**d)
        def fleet(rows): return tuple(N.FleetEntry(ship(x['ship']),int(x['quantity'])) for x in rows)
        if payload.get('use_demo_fleets'):
            fa,fb=N.demo_fleets()
        else:
            fa,fb=fleet(payload['fleet_a']),fleet(payload['fleet_b'])
        raw=dict(payload.get('settings',{}))
        if isinstance(raw.get('side_a'),Mapping): raw['side_a']=N.BattleSideSettings(**dict(raw['side_a']))
        if isinstance(raw.get('side_b'),Mapping): raw['side_b']=N.BattleSideSettings(**dict(raw['side_b']))
        settings=N.BattleSettings(**raw)
        out=N.simulate_battle(fa,fb,settings,include_helpers=bool(payload.get('include_helpers',False)))
        return self._summary_result(action_id,'naval','battle',asdict(out),{'combat_version':getattr(N,'__version__','2.2.0'),'status':getattr(N,'MODEL_STATUS',getattr(N,'STATUS','WORKBOOK_FULL_TIMELINE_PARITY'))},(BoundaryRecord('naval-workbook-parity','model_parity','WORKBOOK_FULL_TIMELINE_PARITY','Naval result is parity with the v1.44 deterministic workbook model, not frame-perfect executable parity.',action_id),))

