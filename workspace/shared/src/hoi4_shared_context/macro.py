from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Mapping, Iterable, Sequence
import json, math, re
from .clausewitz import ClausewitzParser, Block, Assignment, Scalar, scalar

MACRO_ORACLE_VERSION='0.6.0'
MACRO_ARITHMETIC_STATUS='SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING'
ENERGY_ARITHMETIC_STATUS='SOURCE_BACKED_HOI4_1_19_2_ENERGY_CAPACITY'

@dataclass(frozen=True, slots=True)
class MacroConstants:
    max_civ_factories_per_line:int=15
    max_mil_factories_per_line:int=150
    default_max_nav_factories_per_line:int=10
    base_factory_speed:float=4.0
    base_factory_speed_mil:float=3.5
    base_factory_speed_nav:float=2.0
    powered_factory_speed:float=5.0
    powered_factory_speed_mil:float=4.5
    powered_factory_speed_nav:float=2.5
    resource_to_energy_coefficient:float=9.0
    base_country_energy_production:float=10.0
    energy_scaling_cost_by_factory_count:float=0.0225
    base_energy_cost:float=0.25
    energy_cost_cap:float=6.6
    energy_scale_per_trade_factory_export:float=0.25
    base_factory_start_efficiency:float=0.10
    base_factory_max_efficiency:float=0.50
    base_factory_efficiency_gain:float=1.0
    line_change_variant_factor:float=0.90
    line_change_parent_factor:float=0.30
    line_change_family_factor:float=0.70
    line_change_archetype_factor:float=0.20
    resource_lack_penalty_per_factory:float=-0.05
    min_consumer_goods_value:int=1
    min_consumer_goods_percent:float=0.10
    infrastructure_resource_bonus:float=0.15
    base_fuel_gain_per_oil_hourly:float=2.0
    base_fuel_gain_hourly:float=2.0
    base_fuel_capacity:float=50000.0
    starting_fuel_ratio:float=0.25
    resources_per_trade_factory:float=8.0

@dataclass(frozen=True, slots=True)
class BuildingSpec:
    id:str; base_cost:float; conversion_cost:float|None=None; state_max:int|None=None; province_max:int|None=None
    shares_slots:bool=False; only_coastal:bool=False; infrastructure_effect:bool=False
    local_factory_energy_consumption:float=0.0; local_factory_energy_consumption_per_infrastructure:float=0.0

@dataclass(frozen=True, slots=True)
class StateEconomy:
    state_id:int; owner:str|None; infrastructure:int; buildings:tuple[tuple[str,int],...]; resources:tuple[tuple[str,float],...]
    def building(self,k): return dict(self.buildings).get(k,0)
    def resource(self,k): return dict(self.resources).get(k,0.0)

@dataclass(frozen=True, slots=True)
class CountryEconomySnapshot:
    country_tag:str; civilian_factories:int; military_factories:int; dockyards:int; infrastructure_levels:int
    resources:tuple[tuple[str,float],...]; state_count:int; unresolved_local_energy_modifiers:tuple[str,...]=()

@dataclass(frozen=True, slots=True)
class FactoryEnergyBalance:
    arithmetic_status:str; factory_count:int; scaling_factory_count:float; coal_available:float; coal_used:float
    energy_per_coal:float; energy_per_factory:float; energy_demand:float; maximum_energy_generated:float
    energy_generated:float; energy_ratio:float; effective_power_ratio:float
    civilian_factory_speed:float; military_factory_speed:float; dockyard_speed:float
    def to_dict(self): return asdict(self)

@dataclass(frozen=True, slots=True)
class ProductionLineInput:
    line_id:str; equipment_id:str; unit_ic:float; factories:int; efficiency:float|None=None
    resources_per_unit:tuple[tuple[str,float],...]=(); start_date:date|None=None; factory_type:str='mil'; availability_factor:float=1.0
    mio_organization_id:str|None=None

@dataclass(frozen=True, slots=True)
class ConstructionOrder:
    order_id:str; building_id:str; quantity:int=1; infrastructure_level:int=0; start_date:date|None=None

@dataclass(frozen=True, slots=True)
class TradeImportInput:
    trade_id:str; resource:str; civilian_factories:int; requested_amount:float|None=None
    delivery_factor:float=1.0; start_date:date|None=None; end_date:date|None=None; partner:str|None=None

@dataclass(frozen=True, slots=True)
class MacroStrategy:
    start_date:date; end_date:date; consumer_goods_ratio:float; trade_factory_cost:int=0
    construction:tuple[ConstructionOrder,...]=(); production_lines:tuple[ProductionLineInput,...]=()
    stockpiles:tuple[tuple[str,float],...]=(); fuel:float|None=None; oil_for_fuel:float=0.0; fuel_consumption_per_day:float=0.0
    trade_imports:tuple[TradeImportInput,...]=(); trade_factory_income:int=0

@dataclass(slots=True)
class ProductionLineState:
    line_id:str; equipment_id:str; unit_ic:float; factories:int; efficiency:float; resources_per_unit:dict[str,float]; factory_type:str='mil'; availability_factor:float=1.0; produced:float=0.0
    mio_organization_id:str|None=None

@dataclass(frozen=True, slots=True)
class MacroDay:
    date:str; civ:int; mil:int; dockyards:int; consumer_goods:int; construction_civs:int; construction_progress:tuple[tuple[str,float],...]; production:tuple[tuple[str,float],...]; stockpiles:tuple[tuple[str,float],...]; fuel:float
    line_ic_output:tuple[tuple[str,float],...]=(); mio_ic_output:tuple[tuple[str,float],...]=()
    trade_factory_cost:int=0; trade_factory_income:int=0
    resource_available:tuple[tuple[str,float],...]=(); resource_used:tuple[tuple[str,float],...]=(); resource_shortage:tuple[tuple[str,float],...]=()
    imports:tuple[tuple[str,float],...]=(); exports_reserved:tuple[tuple[str,float],...]=(); line_resource_factor:tuple[tuple[str,float],...]=(); line_factories_used:tuple[tuple[str,int],...]=()
    energy:Mapping[str,Any]=field(default_factory=dict)

@dataclass(frozen=True, slots=True)
class MacroEconomyEvent:
    date:date; building_id:str; delta:int; source:str='explicit_economy_event'; placement_status:str='EXACT'
    @classmethod
    def from_dict(cls,d):
        dt=d.get('date'); dt=dt if isinstance(dt,date) else date.fromisoformat(str(dt))
        return cls(dt,str(d['building_id']),int(d['delta']),str(d.get('source','explicit_economy_event')),str(d.get('placement_status','EXACT')))
    def to_dict(self): return {'date':self.date.isoformat(),'building_id':self.building_id,'delta':self.delta,'source':self.source,'placement_status':self.placement_status}

@dataclass(frozen=True, slots=True)
class MacroResult:
    oracle_version:str; arithmetic_status:str; start_date:str; end_date:str; initial_civ:int; initial_mil:int; initial_dockyards:int
    final_civ:int; final_mil:int; final_dockyards:int; stockpiles:tuple[tuple[str,float],...]; history:tuple[MacroDay,...]; warnings:tuple[str,...]
    def to_dict(self): return asdict(self)

_DEFINE_MAP={
'MAX_CIV_FACTORIES_PER_LINE':'max_civ_factories_per_line','MAX_MIL_FACTORIES_PER_LINE':'max_mil_factories_per_line','DEFAULT_MAX_NAV_FACTORIES_PER_LINE':'default_max_nav_factories_per_line',
'BASE_FACTORY_SPEED':'base_factory_speed','BASE_FACTORY_SPEED_MIL':'base_factory_speed_mil','BASE_FACTORY_SPEED_NAV':'base_factory_speed_nav','POWERED_FACTORY_SPEED':'powered_factory_speed','POWERED_FACTORY_SPEED_MIL':'powered_factory_speed_mil','POWERED_FACTORY_SPEED_NAV':'powered_factory_speed_nav','RESOURCE_TO_ENERGY_COEFFICIENT':'resource_to_energy_coefficient','BASE_COUNTRY_ENERGY_PRODUCTION':'base_country_energy_production','ENERGY_SCALING_COST_BY_FACTORY_COUNT':'energy_scaling_cost_by_factory_count','BASE_ENERGY_COST':'base_energy_cost','ENERGY_COST_CAP':'energy_cost_cap','ENERGY_SCALE_PER_TRADE_FACTORY_EXPORT':'energy_scale_per_trade_factory_export','BASE_FACTORY_START_EFFICIENCY_FACTOR':'base_factory_start_efficiency','BASE_FACTORY_MAX_EFFICIENCY_FACTOR':'base_factory_max_efficiency','BASE_FACTORY_EFFICIENCY_GAIN':'base_factory_efficiency_gain','BASE_FACTORY_EFFICIENCY_VARIANT_CHANGE_FACTOR':'line_change_variant_factor','BASE_FACTORY_EFFICIENCY_PARENT_CHANGE_FACTOR':'line_change_parent_factor','BASE_FACTORY_EFFICIENCY_FAMILY_CHANGE_FACTOR':'line_change_family_factor','BASE_FACTORY_EFFICIENCY_ARCHETYPE_CHANGE_FACTOR':'line_change_archetype_factor','PRODUCTION_RESOURCE_LACK_PENALTY':'resource_lack_penalty_per_factory','MINIMUM_NUMBER_OF_FACTORIES_TAKEN_BY_CONSUMER_GOODS_VALUE':'min_consumer_goods_value','MINIMUM_NUMBER_OF_FACTORIES_TAKEN_BY_CONSUMER_GOODS_PERCENT':'min_consumer_goods_percent','INFRASTRUCTURE_RESOURCE_BONUS':'infrastructure_resource_bonus','BASE_FUEL_GAIN_PER_OIL':'base_fuel_gain_per_oil_hourly','BASE_FUEL_GAIN':'base_fuel_gain_hourly','BASE_FUEL_CAPACITY':'base_fuel_capacity','STARTING_FUEL_RATIO':'starting_fuel_ratio'}
_PERCENT={'BASE_FACTORY_START_EFFICIENCY_FACTOR','BASE_FACTORY_MAX_EFFICIENCY_FACTOR','BASE_FACTORY_EFFICIENCY_VARIANT_CHANGE_FACTOR','BASE_FACTORY_EFFICIENCY_PARENT_CHANGE_FACTOR','BASE_FACTORY_EFFICIENCY_FAMILY_CHANGE_FACTOR','BASE_FACTORY_EFFICIENCY_ARCHETYPE_CHANGE_FACTOR'}

def load_macro_constants(defines_path:Path)->MacroConstants:
    text=defines_path.read_text(encoding='utf-8-sig',errors='replace'); vals={}
    for key,field in _DEFINE_MAP.items():
        m=re.search(rf'\b{re.escape(key)}\s*=\s*([-+]?\d+(?:\.\d+)?)',text)
        if not m: continue
        v=float(m.group(1));
        if key in _PERCENT: v/=100.0
        if field in {'max_civ_factories_per_line','max_mil_factories_per_line','default_max_nav_factories_per_line','min_consumer_goods_value'}: v=int(v)
        vals[field]=v
    return MacroConstants(**vals)

def _num(v,default=0.0):
    x=scalar(v,None)
    return float(x) if isinstance(x,(int,float)) and not isinstance(x,bool) else default

def load_buildings(path:Path)->dict[str,BuildingSpec]:
    root=ClausewitzParser().parse(path.read_text(encoding='utf-8-sig',errors='replace')); b=root.getone('buildings'); out={}
    if not isinstance(b,Block): return out
    for a in b.assignments():
        if not isinstance(a.value,Block): continue
        q=a.value; cap=q.getone('level_cap'); state_max=province_max=None; shares=False
        if isinstance(cap,Block):
            state_max=int(_num(cap.getone('state_max'),0)) or None; province_max=int(_num(cap.getone('province_max'),0)) or None; shares=bool(scalar(cap.getone('shares_slots'),False))
        state_modifiers=q.getone('state_modifiers'); local_energy=local_energy_per_infra=0.0
        if isinstance(state_modifiers,Block):
            local_energy=_num(state_modifiers.getone('local_factory_energy_consumption'),0.0)
            local_energy_per_infra=_num(state_modifiers.getone('local_factory_energy_consumption_per_infrastructure'),0.0)
        out[a.key]=BuildingSpec(a.key,_num(q.getone('base_cost')), _num(q.getone('base_cost_conversion'),0) or None,state_max,province_max,shares,bool(scalar(q.getone('only_costal'),False)),bool(scalar(q.getone('infrastructure_construction_effect'),False)),local_energy,local_energy_per_infra)
    return out

def _baseline_block(history:Block)->Block:
    items=[]
    for x in history.items:
        if isinstance(x,Assignment) and re.fullmatch(r'\d{4}\.\d{1,2}\.\d{1,2}',x.key): continue
        items.append(x)
    return Block(tuple(items))

def load_state_economies(states_dir:Path)->list[StateEconomy]:
    out=[]
    for p in sorted(states_dir.glob('*.txt')):
        try: root=ClausewitzParser().parse(p.read_text(encoding='utf-8-sig',errors='replace'))
        except Exception: continue
        s=root.getone('state');
        if not isinstance(s,Block): continue
        sid=int(_num(s.getone('id'),0)); hist=s.getone('history'); owner=None; infra=0; buildings={}; resources={}
        if isinstance(hist,Block):
            h=_baseline_block(hist); owner=scalar(h.getone('owner'),None); bb=h.getone('buildings')
            if isinstance(bb,Block):
                for a in bb.assignments():
                    if isinstance(a.value,Scalar) and isinstance(a.value.value,(int,float)):
                        if a.key=='infrastructure': infra=int(a.value.value)
                        else: buildings[a.key]=int(a.value.value)
        rr=s.getone('resources')
        if isinstance(rr,Block):
            for a in rr.assignments():
                if isinstance(a.value,Scalar) and isinstance(a.value.value,(int,float)): resources[a.key]=float(a.value.value)
        out.append(StateEconomy(sid,str(owner) if owner else None,infra,tuple(sorted(buildings.items())),tuple(sorted(resources.items()))))
    return out

def country_snapshot(states:Iterable[StateEconomy],tag:str, constants:MacroConstants=MacroConstants(),buildings:Mapping[str,BuildingSpec]|None=None)->CountryEconomySnapshot:
    xs=[s for s in states if s.owner==tag.upper()]; res={}; local=[]
    for s in xs:
        factor=1.0+constants.infrastructure_resource_bonus*s.infrastructure
        for k,v in s.resources: res[k]=res.get(k,0.0)+v*factor
        for bid,level in s.buildings:
            spec=(buildings or {}).get(bid)
            if level>0 and spec and (abs(spec.local_factory_energy_consumption)>1e-12 or abs(spec.local_factory_energy_consumption_per_infrastructure)>1e-12):
                local.append(f'state={s.state_id}:building={bid}:level={level}')
    return CountryEconomySnapshot(tag.upper(),sum(s.building('industrial_complex') for s in xs),sum(s.building('arms_factory') for s in xs),sum(s.building('dockyard') for s in xs),sum(s.infrastructure for s in xs),tuple(sorted(res.items())),len(xs),tuple(sorted(local)))

def consumer_goods_factories(civ:int,mil:int,ratio:float,c:MacroConstants)->int:
    total=civ+mil
    if total<=0:return 0
    raw=math.ceil(total*max(0.0,ratio)-1e-12)
    minimum=max(c.min_consumer_goods_value,math.ceil(total*c.min_consumer_goods_percent-1e-12))
    return min(civ,max(raw,minimum))

def factory_energy_balance(civ:int,mil:int,dockyards:int,coal_available:float,mods:Mapping[str,float],constants:MacroConstants=MacroConstants(),*,trade_factory_income:int=0)->FactoryEnergyBalance:
    """Resolve the source-backed national energy ratio and effective factory speeds.

    HOI4 1.19.2 defines make every owned CIV/MIL/dockyard consume the same
    per-factory energy amount.  That amount scales with total factory count
    (trade-export income contributes only the defined fractional scale), is
    multiplied by ``factory_energy_consumption``, and is finally capped.
    Available coal generates energy after ``energy_gain_factor``.  The official
    UI describes shortage as a continuous fulfillment ratio, so each factory's
    capacity is the linear interpolation from its unpowered base to its fully
    powered, modifier-bearing output. ``out_of_power_impact_factor`` reduces
    only the unfulfilled share.
    """
    counts=(int(civ),int(mil),int(dockyards))
    if any(x<0 for x in counts): raise ValueError('factory counts must be nonnegative')
    if trade_factory_income<0: raise ValueError('trade_factory_income must be nonnegative')
    coal=max(0.0,float(coal_available)); factory_count=sum(counts)
    scaling_count=float(factory_count)+float(trade_factory_income)*constants.energy_scale_per_trade_factory_export
    consumption_factor=max(0.0,1.0+float(mods.get('factory_energy_consumption',0.0)))
    uncapped=(constants.base_energy_cost+constants.energy_scaling_cost_by_factory_count*scaling_count)*consumption_factor
    per_factory=max(0.0,min(constants.energy_cost_cap,uncapped))
    demand=float(factory_count)*per_factory
    energy_per_coal=max(0.0,constants.resource_to_energy_coefficient*(1.0+float(mods.get('energy_gain_factor',0.0))))
    base_generation=max(0.0,constants.base_country_energy_production)
    maximum=base_generation+coal*energy_per_coal
    generated=min(demand,maximum) if demand>0.0 else 0.0
    ratio=1.0 if demand<=1e-12 else max(0.0,min(1.0,generated/demand))
    mitigation=max(0.0,min(1.0,float(mods.get('out_of_power_impact_factor',0.0))))
    effective=1.0-(1.0-ratio)*(1.0-mitigation)
    if energy_per_coal<=1e-12 or generated<=base_generation:
        coal_used=0.0
    else:
        coal_used=min(coal,max(0.0,(generated-base_generation)/energy_per_coal))
    return FactoryEnergyBalance(
        ENERGY_ARITHMETIC_STATUS,factory_count,scaling_count,coal,coal_used,energy_per_coal,per_factory,demand,maximum,generated,ratio,effective,
        constants.base_factory_speed+effective*(constants.powered_factory_speed-constants.base_factory_speed),
        constants.base_factory_speed_mil+effective*(constants.powered_factory_speed_mil-constants.base_factory_speed_mil),
        constants.base_factory_speed_nav+effective*(constants.powered_factory_speed_nav-constants.base_factory_speed_nav),
    )

def _powered_output_per_factory(base_speed:float,powered_speed:float,effective_power_ratio:float,full_power_modifier:float)->float:
    full=max(0.0,powered_speed*(1.0+full_power_modifier))
    return max(0.0,base_speed+effective_power_ratio*(full-base_speed))

def _eff_gain(eff:float,cap:float,c:MacroConstants,gain_factor:float=0.0)->float:
    # Widely used HOI4 source-inferred daily form; executable golden still pending.
    if eff>=cap:return 0.0
    return 0.001*c.base_factory_efficiency_gain*(1+gain_factor)*((1+cap/max(eff,0.01))**2)

def simulate_macro(initial:CountryEconomySnapshot,strategy:MacroStrategy,buildings:Mapping[str,BuildingSpec],*,constants:MacroConstants=MacroConstants(),construction_speed_factor:float=0.0,industrial_capacity_factory:float=0.0,industrial_capacity_dockyard:float=0.0,production_efficiency_cap_factor:float=0.0,production_efficiency_gain_factor:float=0.0,production_start_efficiency_factor:float=0.0)->MacroResult:
    if strategy.end_date<strategy.start_date: raise ValueError('end before start')
    if initial.unresolved_local_energy_modifiers: raise ValueError(f'state-local factory energy arithmetic is not represented: {list(initial.unresolved_local_energy_modifiers)}')
    civ,mil,dock=initial.civilian_factories,initial.military_factories,initial.dockyards
    stock=dict(strategy.stockpiles); warnings=[]; progress={o.order_id:0.0 for o in strategy.construction}; remain={o.order_id:o.quantity for o in strategy.construction}
    lines=[]; base_start=min(1.0,constants.base_factory_start_efficiency+production_start_efficiency_factor); cap=min(1.0,constants.base_factory_max_efficiency+production_efficiency_cap_factor)
    for x in strategy.production_lines:
        lines.append(ProductionLineState(x.line_id,x.equipment_id,x.unit_ic,x.factories,x.efficiency if x.efficiency is not None else base_start,dict(x.resources_per_unit),x.factory_type,float(x.availability_factor),mio_organization_id=x.mio_organization_id))
    fuel=strategy.fuel if strategy.fuel is not None else constants.base_fuel_capacity*constants.starting_fuel_ratio
    hist=[]; d=strategy.start_date
    while d<=strategy.end_date:
        energy=factory_energy_balance(civ,mil,dock,dict(initial.resources).get('coal',0.0),{},constants,trade_factory_income=strategy.trade_factory_income)
        cg=consumer_goods_factories(civ,mil,strategy.consumer_goods_ratio,constants); available=max(0,civ-cg-strategy.trade_factory_cost)
        active=[o for o in strategy.construction if remain[o.order_id]>0 and (o.start_date is None or o.start_date<=d)]
        civ_left=available
        for o in active:
            if civ_left<=0: break
            spec=buildings.get(o.building_id)
            if not spec: raise ValueError(f'unknown building {o.building_id}')
            assigned=min(constants.max_civ_factories_per_line,civ_left); civ_left-=assigned
            infra=max(0,min(5,o.infrastructure_level)); infra_mult=1.0
            if spec.infrastructure_effect: infra_mult=1.0+infra*0.2
            construction_output=_powered_output_per_factory(constants.base_factory_speed,constants.powered_factory_speed,energy.effective_power_ratio,construction_speed_factor)
            daily=assigned*construction_output*infra_mult
            progress[o.order_id]+=daily
            while remain[o.order_id]>0 and progress[o.order_id]+1e-9>=spec.base_cost:
                progress[o.order_id]-=spec.base_cost; remain[o.order_id]-=1
                if o.building_id=='industrial_complex': civ+=1
                elif o.building_id=='arms_factory': mil+=1
                elif o.building_id=='dockyard': dock+=1
        energy=factory_energy_balance(civ,mil,dock,dict(initial.resources).get('coal',0.0),{},constants,trade_factory_income=strategy.trade_factory_income)
        prod_today={}; line_ic_today={}; mio_ic_today={}
        mil_line_fact=sum(x.factories for x in lines if x.factory_type=='mil'); nav_line_fact=sum(x.factories for x in lines if x.factory_type=='dockyard')
        if mil_line_fact>mil: warnings.append(f'{d}: production lines assign {mil_line_fact} MIL > available {mil}')
        if nav_line_fact>dock: warnings.append(f'{d}: naval lines assign {nav_line_fact} dockyards > available {dock}')
        for line in lines:
            if line.factories<=0 or line.unit_ic<=0: continue
            if line.factory_type not in {'mil','dockyard'}: raise ValueError(f'unknown factory_type {line.factory_type}')
            capmod=industrial_capacity_factory if line.factory_type=='mil' else industrial_capacity_dockyard
            if line.factory_type=='mil':
                speed=_powered_output_per_factory(constants.base_factory_speed_mil,constants.powered_factory_speed_mil,energy.effective_power_ratio,capmod)
            else:
                speed=_powered_output_per_factory(constants.base_factory_speed_nav,constants.powered_factory_speed_nav,energy.effective_power_ratio,capmod)
            out_ic=line.factories*speed*line.efficiency*max(0.0,min(1.0,line.availability_factor))
            units=out_ic/line.unit_ic; line.produced+=units; stock[line.equipment_id]=stock.get(line.equipment_id,0.0)+units; prod_today[line.equipment_id]=prod_today.get(line.equipment_id,0.0)+units
            line_ic_today[line.line_id]=line_ic_today.get(line.line_id,0.0)+out_ic
            if line.mio_organization_id: mio_ic_today[line.mio_organization_id]=mio_ic_today.get(line.mio_organization_id,0.0)+out_ic
            line.efficiency=min(cap,line.efficiency+_eff_gain(line.efficiency,cap,constants,production_efficiency_gain_factor))
        fuel_gain=(constants.base_fuel_gain_hourly + constants.base_fuel_gain_per_oil_hourly*max(0.0,strategy.oil_for_fuel))*24.0
        fuel=max(0.0,min(constants.base_fuel_capacity,fuel+fuel_gain-max(0.0,strategy.fuel_consumption_per_day)))
        hist.append(MacroDay(d.isoformat(),civ,mil,dock,cg,available,tuple(sorted((k,v) for k,v in progress.items() if remain[k]>0)),tuple(sorted(prod_today.items())),tuple(sorted(stock.items())),fuel,tuple(sorted(line_ic_today.items())),tuple(sorted(mio_ic_today.items())),energy=energy.to_dict()))
        d+=timedelta(days=1)
    return MacroResult(MACRO_ORACLE_VERSION,MACRO_ARITHMETIC_STATUS,strategy.start_date.isoformat(),strategy.end_date.isoformat(),initial.civilian_factories,initial.military_factories,initial.dockyards,civ,mil,dock,tuple(sorted(stock.items())),tuple(hist),tuple(dict.fromkeys(warnings)))

def macro_modifiers_from_country_state(state:Mapping[str,Any])->dict[str,float]:
    out={}
    for p in state.get('modifier_patches',[]):
        if p.get('consumer')!='macro_oracle' or p.get('operation')!='add' or not isinstance(p.get('value'),(int,float)): continue
        out[p['key']]=out.get(p['key'],0.0)+float(p['value'])
    return out

# v0.2 continuity / normalized modifier surface. These aliases are direct HOI4
# modifier-name translations into the existing Macro Oracle argument names; the
# underlying arithmetic retains MACRO_ARITHMETIC_STATUS.
_MACRO_ARG_ALIASES={
    'production_speed_buildings_factor':'construction_speed_factor',
    'production_speed_industrial_complex_factor':'construction_speed_industrial_complex_factor',
    'production_speed_arms_factory_factor':'construction_speed_arms_factory_factor',
    'production_speed_dockyard_factor':'construction_speed_dockyard_factor',
    'consumer_goods_expected_value':'consumer_goods_ratio',
    'consumer_goods_factor':'consumer_goods_factor',
    'fuel_gain_factor':'fuel_gain_factor',
    'fuel_gain_factor_from_states':'fuel_gain_factor_from_states',
    'min_export':'export_fraction',
    'local_resources_factor':'local_resources_factor',
    'max_fuel_factor':'max_fuel_factor',
    'industrial_capacity_factory':'industrial_capacity_factory',
    'industrial_capacity_dockyard':'industrial_capacity_dockyard',
    'production_speed_buildings_powered_factor':'construction_speed_powered_factor',
    'industrial_capacity_factory_powered':'industrial_capacity_factory_powered',
    'industrial_capacity_dockyard_powered':'industrial_capacity_dockyard_powered',
    'factory_energy_consumption':'factory_energy_consumption',
    'energy_gain_factor':'energy_gain_factor',
    'out_of_power_impact_factor':'out_of_power_impact_factor',
    'production_factory_max_efficiency_factor':'production_efficiency_cap_factor',
    'production_factory_efficiency_gain_factor':'production_efficiency_gain_factor',
    'production_factory_start_efficiency_factor':'production_start_efficiency_factor',
}

def normalized_macro_modifiers_from_country_state(state:Mapping[str,Any])->tuple[dict[str,float],tuple[str,...]]:
    raw=macro_modifiers_from_country_state(state); out={}; unsupported=[]
    for key,val in raw.items():
        target=_MACRO_ARG_ALIASES.get(key)
        if target is None:
            unsupported.append(key); continue
        out[target]=out.get(target,0.0)+float(val)
    for patch in state.get('state_effect_patches',()) or ():
        key=str(patch.get('key','')) if isinstance(patch,Mapping) else ''
        if key in {'local_factory_energy_consumption','local_factory_energy_consumption_per_infrastructure'}:
            unsupported.append(f'state_local:{key}')
    return out,tuple(sorted(unsupported))

@dataclass(frozen=True, slots=True)
class MacroDynamicResult:
    result: MacroResult
    modifier_change_dates:tuple[str,...]
    unsupported_macro_modifier_keys:tuple[str,...]=()
    continuity_status:str='CONTINUOUS_CONSTRUCTION_AND_PRODUCTION_STATE'
    continuation_state:Mapping[str,Any]=field(default_factory=dict)
    economy_event_log:tuple[Mapping[str,Any],...]=()
    def to_dict(self):
        d=self.result.to_dict()
        d['modifier_change_dates']=list(self.modifier_change_dates)
        d['unsupported_macro_modifier_keys']=list(self.unsupported_macro_modifier_keys)
        d['continuity_status']=self.continuity_status
        d['continuation_state']=dict(self.continuation_state)
        d['economy_event_log']=[dict(x) for x in self.economy_event_log]
        return d

def _economy_events(rows:Sequence[MacroEconomyEvent|Mapping[str,Any]])->dict[date,list[MacroEconomyEvent]]:
    out:dict[date,list[MacroEconomyEvent]]={}
    for raw in rows:
        ev=raw if isinstance(raw,MacroEconomyEvent) else MacroEconomyEvent.from_dict(raw)
        out.setdefault(ev.date,[]).append(ev)
    return out

def _line_from_cont(raw:Mapping[str,Any])->ProductionLineState:
    return ProductionLineState(
        str(raw['line_id']),str(raw['equipment_id']),float(raw['unit_ic']),int(raw.get('factories',0)),float(raw['efficiency']),
        dict(raw.get('resources_per_unit',{})),str(raw.get('factory_type','mil')),float(raw.get('availability_factor',1.0)),
        float(raw.get('produced',0.0)),str(raw['mio_organization_id']) if raw.get('mio_organization_id') else None,
    )

def _line_to_cont(x:ProductionLineState)->dict[str,Any]:
    return {'line_id':x.line_id,'equipment_id':x.equipment_id,'unit_ic':x.unit_ic,'factories':x.factories,'efficiency':x.efficiency,
            'resources_per_unit':dict(x.resources_per_unit),'factory_type':x.factory_type,'availability_factor':x.availability_factor,
            'produced':x.produced,'mio_organization_id':x.mio_organization_id}

def _active_trade_imports(strategy:MacroStrategy,d:date)->tuple[TradeImportInput,...]:
    return tuple(x for x in strategy.trade_imports if (x.start_date is None or x.start_date<=d) and (x.end_date is None or d<=x.end_date))

def _resolve_trade_resources(initial:CountryEconomySnapshot,strategy:MacroStrategy,d:date,mods:Mapping[str,float],free_civ:int,constants:MacroConstants)->tuple[int,dict[str,float],dict[str,float],dict[str,float]]:
    """Return trade-CIV cost, imports, export-reserved resources and domestic+import pool.

    The source exposes ``min_export`` and the production resource-lack penalty, but
    the ordinary international price of eight resources per civilian factory is
    executable/UI behaviour rather than a supplied define.  It is therefore kept
    as an explicit Macro constant and remains inside the oracle's existing
    SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING boundary.
    """
    export_fraction=max(0.0,min(1.0,float(mods.get('export_fraction',0.0))))
    local_factor=max(0.0,1.0+float(mods.get('local_resources_factor',0.0)))
    produced={str(k):max(0.0,float(v)*local_factor) for k,v in initial.resources}
    reserved={k:v*export_fraction for k,v in produced.items()}
    pool={k:max(0.0,v-reserved.get(k,0.0)) for k,v in produced.items()}
    imports={}; civ_left=max(0,int(free_civ)); cost=0
    for t in _active_trade_imports(strategy,d):
        if t.civilian_factories<0: raise ValueError(f'{t.trade_id}: civilian_factories must be nonnegative')
        if not 0.0<=float(t.delivery_factor)<=1.0: raise ValueError(f'{t.trade_id}: delivery_factor must be between 0 and 1')
        bought=min(int(t.civilian_factories),civ_left); civ_left-=bought; cost+=bought
        cap=bought*constants.resources_per_trade_factory
        requested=cap if t.requested_amount is None else max(0.0,float(t.requested_amount))
        delivered=min(cap,requested)*float(t.delivery_factor)
        if delivered>0:
            imports[t.resource]=imports.get(t.resource,0.0)+delivered
            pool[t.resource]=pool.get(t.resource,0.0)+delivered
    return cost,imports,reserved,pool

def _effective_factory_allocations(lines:Sequence[tuple[ProductionLineState,ProductionLineInput]],mil:int,dock:int)->dict[str,int]:
    remain={'mil':max(0,int(mil)),'dockyard':max(0,int(dock))}; out={}
    for line,_ in lines:
        if line.factory_type not in remain: raise ValueError(f'unknown factory_type {line.factory_type}')
        use=min(max(0,int(line.factories)),remain[line.factory_type]); remain[line.factory_type]-=use; out[line.line_id]=use
    return out

def _allocate_line_resources(lines:Sequence[tuple[ProductionLineState,ProductionLineInput]],pool:Mapping[str,float],constants:MacroConstants,factory_allocations:Mapping[str,int]|None=None)->tuple[dict[str,float],dict[str,float],dict[str,float],dict[str,float]]:
    """Allocate resources by production-line order and derive per-line output factors.

    ``resources_per_unit`` is the HOI4 equipment resource requirement used per
    assigned factory.  The exact executable distribution/rounding of partial
    shortages is not exposed in supplied script; this implementation uses a
    continuous factory-equivalent shortage and the source
    PRODUCTION_RESOURCE_LACK_PENALTY, preserving a clearly auditable boundary.
    """
    remain={str(k):max(0.0,float(v)) for k,v in pool.items()}; used={}; shortage={}; factors={}
    for line,_ in lines:
        f=max(0,int((factory_allocations or {}).get(line.line_id,line.factories))); req={str(k):max(0.0,float(v)) for k,v in line.resources_per_unit.items() if float(v)>0}
        if f<=0 or not req:
            factors[line.line_id]=1.0; continue
        supported=float(f)
        for r,per_factory in req.items(): supported=min(supported,remain.get(r,0.0)/per_factory)
        supported=max(0.0,min(float(f),supported)); missing=max(0.0,float(f)-supported)
        factors[line.line_id]=max(0.0,min(1.0,1.0+constants.resource_lack_penalty_per_factory*missing))
        for r,per_factory in req.items():
            need=f*per_factory; take=min(remain.get(r,0.0),need); remain[r]=max(0.0,remain.get(r,0.0)-take); used[r]=used.get(r,0.0)+take
            if take+1e-12<need: shortage[r]=shortage.get(r,0.0)+(need-take)
    return factors,used,shortage,remain

def simulate_macro_dynamic(initial:CountryEconomySnapshot,strategy:MacroStrategy,buildings:Mapping[str,BuildingSpec],modifier_schedule:Sequence[tuple[date,Mapping[str,float]]],*,constants:MacroConstants=MacroConstants(),continuation_state:Mapping[str,Any]|None=None,economy_events:Sequence[MacroEconomyEvent|Mapping[str,Any]]=())->MacroDynamicResult:
    """Run a continuous Macro segment with dated modifiers and resumable state.

    v0.3 preserves construction progress, line efficiency, stockpiles, fuel and
    paused line/order state across explicit strategy reallocations. Existing line
    IDs may change factory allocation while retaining efficiency; changing their
    equipment/factory type/unit IC fails closed because exact line-switch retention
    belongs to a later executable-validated layer.

    ``economy_events`` applies deterministic instant national factory-count deltas
    (for example source focus rewards whose state placement is random but whose
    aggregate factory count is fixed). Placement uncertainty remains caller-owned
    provenance; this oracle only owns the economic count transition.
    """
    if strategy.end_date<strategy.start_date: raise ValueError('end before start')
    if initial.unresolved_local_energy_modifiers: raise ValueError(f'state-local factory energy arithmetic is not represented: {list(initial.unresolved_local_energy_modifiers)}')
    rows=[(d if isinstance(d,date) else date.fromisoformat(str(d)),dict(m)) for d,m in modifier_schedule]
    if not rows: rows=[(strategy.start_date,{})]
    rows.sort(key=lambda x:x[0])
    if rows[0][0]>strategy.start_date: rows.insert(0,(strategy.start_date,{}))
    if len({d for d,_ in rows})!=len(rows): raise ValueError('modifier_schedule contains duplicate dates')
    allowed=set(_MACRO_ARG_ALIASES.values())
    for d,m in rows:
        if d<strategy.start_date or d>strategy.end_date: raise ValueError('macro modifier change outside strategy interval')
        bad=sorted(set(m)-allowed)
        if bad: raise ValueError(f'unsupported normalized macro modifier(s): {bad}')
    ev_by_date=_economy_events(economy_events)
    for d in ev_by_date:
        if d<strategy.start_date or d>strategy.end_date: raise ValueError('economy event outside strategy interval')

    row_i=0; mods=rows[0][1]
    base_start=min(1.0,constants.base_factory_start_efficiency+float(mods.get('production_start_efficiency_factor',0.0)))
    warnings=[]; event_log=[]
    if continuation_state:
        prev=date.fromisoformat(str(continuation_state.get('as_of_date')))
        if strategy.start_date != prev+timedelta(days=1): raise ValueError('macro continuation must resume on the day after continuation as_of_date')
        if strategy.stockpiles: raise ValueError('continuing macro segment may not reset stockpiles')
        if strategy.fuel is not None: raise ValueError('continuing macro segment may not reset fuel')
        civ=int(continuation_state['civ']); mil=int(continuation_state['mil']); dock=int(continuation_state['dockyards'])
        stock={str(k):float(v) for k,v in dict(continuation_state.get('stockpiles',{})).items()}; fuel=float(continuation_state['fuel'])
        progress={str(k):float(v) for k,v in dict(continuation_state.get('construction_progress',{})).items()}
        remain={str(k):int(v) for k,v in dict(continuation_state.get('construction_remaining',{})).items()}
        order_meta={str(k):dict(v) for k,v in dict(continuation_state.get('construction_orders',{})).items()}
        line_map={str(k):_line_from_cont(v) for k,v in dict(continuation_state.get('production_lines',{})).items()}
    else:
        civ,mil,dock=initial.civilian_factories,initial.military_factories,initial.dockyards
        stock=dict(strategy.stockpiles); fuel=strategy.fuel if strategy.fuel is not None else constants.base_fuel_capacity*constants.starting_fuel_ratio
        progress={}; remain={}; order_meta={}; line_map={}
    segment_initial=(civ,mil,dock)

    # Merge/validate construction orders. Omitted orders are paused, not deleted.
    for o in strategy.construction:
        if o.order_id in order_meta:
            q=order_meta[o.order_id]
            if str(q.get('building_id'))!=o.building_id or int(q.get('quantity',o.quantity))!=o.quantity:
                raise ValueError(f'construction order {o.order_id} changes identity across continuation')
        else:
            order_meta[o.order_id]={'building_id':o.building_id,'quantity':o.quantity,'infrastructure_level':o.infrastructure_level}
            progress[o.order_id]=0.0; remain[o.order_id]=o.quantity

    # Merge/validate production lines. Existing line identity is immutable; factory
    # counts, availability, resource input and attached manufacturer may change.
    active_lines:dict[str,tuple[ProductionLineState,ProductionLineInput]]={}
    for x in strategy.production_lines:
        if x.line_id in line_map:
            line=line_map[x.line_id]
            if line.equipment_id!=x.equipment_id or abs(line.unit_ic-float(x.unit_ic))>1e-12 or line.factory_type!=x.factory_type:
                raise ValueError(f'production line {x.line_id} changes equipment/unit_ic/factory_type; exact switch retention not implemented')
            if x.efficiency is not None and abs(float(x.efficiency)-line.efficiency)>1e-12:
                raise ValueError(f'production line {x.line_id} cannot override preserved efficiency')
            line.factories=int(x.factories); line.resources_per_unit=dict(x.resources_per_unit); line.availability_factor=float(x.availability_factor); line.mio_organization_id=x.mio_organization_id
        else:
            line=ProductionLineState(x.line_id,x.equipment_id,x.unit_ic,x.factories,x.efficiency if x.efficiency is not None else base_start,dict(x.resources_per_unit),x.factory_type,float(x.availability_factor),mio_organization_id=x.mio_organization_id)
            line_map[x.line_id]=line
        active_lines[x.line_id]=(line,x)

    hist=[]; d=strategy.start_date
    while d<=strategy.end_date:
        while row_i+1<len(rows) and rows[row_i+1][0]<=d:
            row_i+=1; mods=rows[row_i][1]
        for ev in ev_by_date.get(d,()):
            if ev.building_id=='industrial_complex': civ+=ev.delta
            elif ev.building_id=='arms_factory': mil+=ev.delta
            elif ev.building_id=='dockyard': dock+=ev.delta
            else:
                warnings.append(f'{d}: economy event {ev.building_id} is not a Macro factory-count building and was recorded only')
                event_log.append(ev.to_dict()); continue
            if min(civ,mil,dock)<0: raise ValueError(f'{d}: economy event drives factory count below zero')
            event_log.append(ev.to_dict())
        construction_speed_factor=float(mods.get('construction_speed_factor',0.0))
        construction_speed_by_building={
            'industrial_complex':float(mods.get('construction_speed_industrial_complex_factor',0.0)),
            'arms_factory':float(mods.get('construction_speed_arms_factory_factor',0.0)),
            'dockyard':float(mods.get('construction_speed_dockyard_factor',0.0)),
        }
        industrial_capacity_factory=float(mods.get('industrial_capacity_factory',0.0))
        industrial_capacity_dockyard=float(mods.get('industrial_capacity_dockyard',0.0))
        industrial_capacity_factory_powered=float(mods.get('industrial_capacity_factory_powered',0.0))
        industrial_capacity_dockyard_powered=float(mods.get('industrial_capacity_dockyard_powered',0.0))
        production_efficiency_cap_factor=float(mods.get('production_efficiency_cap_factor',0.0))
        production_efficiency_gain_factor=float(mods.get('production_efficiency_gain_factor',0.0))
        cap=min(1.0,constants.base_factory_max_efficiency+production_efficiency_cap_factor)
        # consumer_goods_expected_value is an additive source value whose active
        # patch sum is already resolved by Shared Context.  When present it is the
        # source-backed ratio for this dated state; the strategy ratio remains an
        # explicit fallback for scenarios that do not supply the source modifier.
        cg_ratio=float(mods.get('consumer_goods_ratio',strategy.consumer_goods_ratio))
        cg_ratio*=max(0.0,1.0+float(mods.get('consumer_goods_factor',0.0)))
        cg=consumer_goods_factories(civ,mil,cg_ratio,constants)
        free_owned=max(0,civ-cg)
        trade_cost,imports_today,exports_reserved,resource_pool=_resolve_trade_resources(initial,strategy,d,mods,max(0,free_owned-strategy.trade_factory_cost),constants)
        total_trade_cost=int(strategy.trade_factory_cost)+trade_cost
        construction_income=max(0,int(strategy.trade_factory_income))
        available=max(0,free_owned-total_trade_cost)+construction_income
        energy=factory_energy_balance(civ,mil,dock,resource_pool.get('coal',0.0),mods,constants,trade_factory_income=construction_income)
        active_orders=[o for o in strategy.construction if remain.get(o.order_id,0)>0 and (o.start_date is None or o.start_date<=d)]
        civ_left=available
        for o in active_orders:
            if civ_left<=0: break
            spec=buildings.get(o.building_id)
            if not spec: raise ValueError(f'unknown building {o.building_id}')
            assigned=min(constants.max_civ_factories_per_line,civ_left); civ_left-=assigned
            infra=max(0,min(5,o.infrastructure_level)); infra_mult=1.0
            if spec.infrastructure_effect: infra_mult=1.0+infra*0.2
            full_modifier=construction_speed_factor+construction_speed_by_building.get(o.building_id,0.0)+float(mods.get('construction_speed_powered_factor',0.0))
            construction_output=_powered_output_per_factory(constants.base_factory_speed,constants.powered_factory_speed,energy.effective_power_ratio,full_modifier)
            daily=assigned*construction_output*infra_mult
            progress[o.order_id]=progress.get(o.order_id,0.0)+daily
            while remain[o.order_id]>0 and progress[o.order_id]+1e-9>=spec.base_cost:
                progress[o.order_id]-=spec.base_cost; remain[o.order_id]-=1
                if o.building_id=='industrial_complex': civ+=1
                elif o.building_id=='arms_factory': mil+=1
                elif o.building_id=='dockyard': dock+=1
        energy=factory_energy_balance(civ,mil,dock,resource_pool.get('coal',0.0),mods,constants,trade_factory_income=construction_income)
        prod_today={}; line_ic_today={}; mio_ic_today={}
        live=[(line,x) for line,x in active_lines.values() if x.start_date is None or x.start_date<=d]
        factory_allocations=_effective_factory_allocations(live,mil,dock)
        line_resource_factor,resource_used,resource_shortage,_resource_remainder=_allocate_line_resources(live,resource_pool,constants,factory_allocations)
        mil_line_fact=sum(line.factories for line,_ in live if line.factory_type=='mil'); nav_line_fact=sum(line.factories for line,_ in live if line.factory_type=='dockyard')
        if mil_line_fact>mil: warnings.append(f'{d}: production lines assign {mil_line_fact} MIL > available {mil}')
        if nav_line_fact>dock: warnings.append(f'{d}: naval lines assign {nav_line_fact} dockyards > available {dock}')
        for line,_ in live:
            if line.factories<=0 or line.unit_ic<=0: continue
            if line.factory_type not in {'mil','dockyard'}: raise ValueError(f'unknown factory_type {line.factory_type}')
            capmod=(industrial_capacity_factory+industrial_capacity_factory_powered) if line.factory_type=='mil' else (industrial_capacity_dockyard+industrial_capacity_dockyard_powered)
            used_factories=factory_allocations.get(line.line_id,0)
            if used_factories<=0: continue
            if line.factory_type=='mil':
                speed=_powered_output_per_factory(constants.base_factory_speed_mil,constants.powered_factory_speed_mil,energy.effective_power_ratio,capmod)
            else:
                speed=_powered_output_per_factory(constants.base_factory_speed_nav,constants.powered_factory_speed_nav,energy.effective_power_ratio,capmod)
            out_ic=used_factories*speed*line.efficiency*max(0.0,min(1.0,line.availability_factor))*line_resource_factor.get(line.line_id,1.0)
            units=out_ic/line.unit_ic; line.produced+=units; stock[line.equipment_id]=stock.get(line.equipment_id,0.0)+units; prod_today[line.equipment_id]=prod_today.get(line.equipment_id,0.0)+units
            line_ic_today[line.line_id]=line_ic_today.get(line.line_id,0.0)+out_ic
            if line.mio_organization_id: mio_ic_today[line.mio_organization_id]=mio_ic_today.get(line.mio_organization_id,0.0)+out_ic
            line.efficiency=min(cap,line.efficiency+_eff_gain(line.efficiency,cap,constants,production_efficiency_gain_factor))
        fuel_gain_factor=float(mods.get('fuel_gain_factor',0.0))
        fuel_gain_factor_from_states=float(mods.get('fuel_gain_factor_from_states',0.0))
        max_fuel_factor=float(mods.get('max_fuel_factor',0.0))
        fuel_gain=(constants.base_fuel_gain_hourly + constants.base_fuel_gain_per_oil_hourly*max(0.0,strategy.oil_for_fuel)*max(0.0,1.0+fuel_gain_factor_from_states))*24.0*max(0.0,1.0+fuel_gain_factor)
        fuel_capacity=max(0.0,constants.base_fuel_capacity*(1.0+max_fuel_factor))
        fuel=max(0.0,min(fuel_capacity,fuel+fuel_gain-max(0.0,strategy.fuel_consumption_per_day)))
        hist.append(MacroDay(d.isoformat(),civ,mil,dock,cg,available,tuple(sorted((k,v) for k,v in progress.items() if remain.get(k,0)>0)),tuple(sorted(prod_today.items())),tuple(sorted(stock.items())),fuel,tuple(sorted(line_ic_today.items())),tuple(sorted(mio_ic_today.items())),total_trade_cost,construction_income,tuple(sorted(resource_pool.items())),tuple(sorted(resource_used.items())),tuple(sorted(resource_shortage.items())),tuple(sorted(imports_today.items())),tuple(sorted(exports_reserved.items())),tuple(sorted(line_resource_factor.items())),tuple(sorted(factory_allocations.items())),energy.to_dict()))
        d+=timedelta(days=1)
    cont={'as_of_date':strategy.end_date.isoformat(),'civ':civ,'mil':mil,'dockyards':dock,'stockpiles':dict(sorted(stock.items())),'fuel':fuel,
          'construction_progress':dict(sorted(progress.items())),'construction_remaining':dict(sorted(remain.items())),'construction_orders':dict(sorted(order_meta.items())),
          'production_lines':{k:_line_to_cont(v) for k,v in sorted(line_map.items())},'energy':energy.to_dict()}
    result=MacroResult(MACRO_ORACLE_VERSION,MACRO_ARITHMETIC_STATUS,strategy.start_date.isoformat(),strategy.end_date.isoformat(),segment_initial[0],segment_initial[1],segment_initial[2],civ,mil,dock,tuple(sorted(stock.items())),tuple(hist),tuple(dict.fromkeys(warnings)))
    return MacroDynamicResult(result,tuple(d.isoformat() for d,_ in rows),continuation_state=cont,economy_event_log=tuple(event_log))
