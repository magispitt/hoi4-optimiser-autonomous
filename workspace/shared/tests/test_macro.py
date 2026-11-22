import unittest, tempfile
from pathlib import Path
import os
REPO_ROOT=Path(__file__).resolve().parents[3]
RAW=Path(os.environ.get('HOI4_RAW_SOURCE', str(REPO_ROOT/'references/game_source')))
from datetime import date
from hoi4_shared_context.macro import *
class MacroTests(unittest.TestCase):
 def test_constants(self):
  c=load_macro_constants(RAW/'common/defines/00_defines.lua'); self.assertEqual(c.max_civ_factories_per_line,15); self.assertEqual(c.base_factory_speed_mil,3.5); self.assertAlmostEqual(c.base_factory_start_efficiency,.1)
  self.assertEqual(c.resource_to_energy_coefficient,9.0); self.assertEqual(c.base_country_energy_production,10.0); self.assertEqual(c.energy_scaling_cost_by_factory_count,.0225); self.assertEqual(c.base_energy_cost,.25); self.assertEqual(c.energy_cost_cap,6.6); self.assertEqual(c.energy_scale_per_trade_factory_export,.25)
  self.assertEqual((c.powered_factory_speed,c.powered_factory_speed_mil,c.powered_factory_speed_nav),(5.0,4.5,2.5))
 def test_buildings(self):
  b=load_buildings(RAW/'common/buildings/00_buildings.txt'); self.assertEqual(b['industrial_complex'].base_cost,10800); self.assertEqual(b['arms_factory'].base_cost,7200); self.assertEqual(b['dockyard'].base_cost,6400)
 def test_state_parse(self):
  s=load_state_economies(RAW/'history/states'); self.assertEqual(len(s),1081); london=next(x for x in s if x.state_id==126); self.assertEqual(london.owner,'ENG'); self.assertEqual(london.building('industrial_complex'),3)
 def test_country_snapshot(self):
  s=load_state_economies(RAW/'history/states'); e=country_snapshot(s,'ENG'); self.assertGreater(e.civilian_factories,0); self.assertGreater(e.military_factories,0); self.assertGreater(e.dockyards,0)
 def test_consumer_goods_minimum(self):
  self.assertEqual(consumer_goods_factories(10,10,0,MacroConstants()),2)
 def test_construction(self):
  b={'arms_factory':BuildingSpec('arms_factory',7200, infrastructure_effect=True)}; init=CountryEconomySnapshot('X',15,0,0,0,(),1); st=MacroStrategy(date(1936,1,1),date(1936,5,31),.1,construction=(ConstructionOrder('m','arms_factory',1,5),)); r=simulate_macro(init,st,b); self.assertEqual(r.final_mil,1)
 def test_production(self):
  init=CountryEconomySnapshot('X',10,10,0,0,(),1); st=MacroStrategy(date(1936,1,1),date(1936,1,10),.1,production_lines=(ProductionLineInput('rifles','infantry_equipment_1',.5,5),)); r=simulate_macro(init,st,{}); self.assertGreater(dict(r.stockpiles)['infantry_equipment_1'],0)
 def test_efficiency_grows(self):
  from hoi4_shared_context.macro import _eff_gain; c=MacroConstants(); self.assertGreater(_eff_gain(.1,.5,c),0)
 def test_macro_patch_filter(self):
  d={'modifier_patches':[{'consumer':'macro_oracle','operation':'add','key':'industrial_capacity_factory','value':.1},{'consumer':'land_oracle','operation':'add','key':'x','value':1}]}; self.assertEqual(macro_modifiers_from_country_state(d),{'industrial_capacity_factory':.1})
 def test_end_date_validation(self):
  with self.assertRaises(ValueError): simulate_macro(CountryEconomySnapshot('X',1,0,0,0,(),1),MacroStrategy(date(1936,2,1),date(1936,1,1),.1),{})

 def test_dockyard_line(self):
  init=CountryEconomySnapshot('X',10,0,5,0,(),1); st=MacroStrategy(date(1936,1,1),date(1936,1,10),.1,production_lines=(ProductionLineInput('dd','destroyer',1000,5,factory_type='dockyard'),)); r=simulate_macro(init,st,{}); self.assertGreater(dict(r.stockpiles)['destroyer'],0)
 def test_fuel_accumulates(self):
  init=CountryEconomySnapshot('X',1,0,0,0,(),1); st=MacroStrategy(date(1936,1,1),date(1936,1,2),.1,fuel=0,oil_for_fuel=1); r=simulate_macro(init,st,{}); self.assertGreater(r.history[-1].fuel,0)


 def test_normalized_macro_modifier_aliases(self):
  d={'modifier_patches':[{'consumer':'macro_oracle','operation':'add','key':'production_speed_buildings_factor','value':.1},{'consumer':'macro_oracle','operation':'add','key':'production_factory_max_efficiency_factor','value':.2},{'consumer':'macro_oracle','operation':'add','key':'consumer_goods_factor','value':-.1}]}
  mods,unsupported=normalized_macro_modifiers_from_country_state(d)
  self.assertEqual(mods['construction_speed_factor'],.1); self.assertEqual(mods['production_efficiency_cap_factor'],.2); self.assertEqual(mods['consumer_goods_factor'],-.1); self.assertEqual(unsupported,())
 def test_dynamic_macro_preserves_construction_progress(self):
  b={'arms_factory':BuildingSpec('arms_factory',7200, infrastructure_effect=True)}; init=CountryEconomySnapshot('X',15,0,0,0,(),1); st=MacroStrategy(date(1936,1,1),date(1936,4,30),.1,construction=(ConstructionOrder('m','arms_factory',1,5),))
  r0=simulate_macro_dynamic(init,st,b,[(date(1936,1,1),{}),(date(1936,3,1),{'construction_speed_factor':1.0})]).to_dict()
  r1=simulate_macro(init,st,b).to_dict()
  self.assertEqual(r0['continuity_status'],'CONTINUOUS_CONSTRUCTION_AND_PRODUCTION_STATE'); self.assertGreaterEqual(r0['final_mil'],r1['final_mil'])
 def test_dynamic_macro_preserves_line_efficiency(self):
  init=CountryEconomySnapshot('X',10,10,0,0,(),1); st=MacroStrategy(date(1936,1,1),date(1936,1,20),.1,production_lines=(ProductionLineInput('rifles','rifle',1,5),))
  r=simulate_macro_dynamic(init,st,{},[(date(1936,1,1),{}),(date(1936,1,11),{'industrial_capacity_factory':.5})]).to_dict()
  self.assertGreater(dict(r['stockpiles'])['rifle'],0)

 def test_dynamic_economy_event_adds_instant_factories(self):
  init=CountryEconomySnapshot('X',10,0,0,0,(),1); st=MacroStrategy(date(1936,1,1),date(1936,1,3),.1)
  r=simulate_macro_dynamic(init,st,{},[(date(1936,1,1),{})],economy_events=[MacroEconomyEvent(date(1936,1,2),'industrial_complex',4,'focus:test','AGGREGATE_EXACT_LOCATION_UNKNOWN')]).to_dict()
  self.assertEqual(r['final_civ'],14); self.assertEqual(r['economy_event_log'][0]['delta'],4)

 def test_dynamic_macro_continuation_allows_reallocation_without_efficiency_reset(self):
  init=CountryEconomySnapshot('X',10,10,0,0,(),1)
  a=MacroStrategy(date(1936,1,1),date(1936,1,10),.1,production_lines=(ProductionLineInput('rifles','rifle',1,5,mio_organization_id='mio_x'),))
  r1=simulate_macro_dynamic(init,a,{},[(date(1936,1,1),{})])
  eff1=r1.to_dict()['continuation_state']['production_lines']['rifles']['efficiency']
  b=MacroStrategy(date(1936,1,11),date(1936,1,20),.1,production_lines=(ProductionLineInput('rifles','rifle',1,8,mio_organization_id='mio_x'),))
  r2=simulate_macro_dynamic(init,b,{},[(date(1936,1,11),{})],continuation_state=r1.to_dict()['continuation_state'])
  self.assertGreaterEqual(r2.to_dict()['continuation_state']['production_lines']['rifles']['efficiency'],eff1)
  self.assertGreater(dict(r2.result.stockpiles)['rifle'],dict(r1.result.stockpiles)['rifle'])

 def test_macro_reports_mio_ic_output(self):
  init=CountryEconomySnapshot('X',10,10,0,0,(),1); st=MacroStrategy(date(1936,1,1),date(1936,1,1),.1,production_lines=(ProductionLineInput('rifles','rifle',1,5,mio_organization_id='mio_x'),))
  r=simulate_macro_dynamic(init,st,{},[(date(1936,1,1),{})]).to_dict(); self.assertGreater(dict(r['history'][0]['mio_ic_output'])['mio_x'],0)

 def test_v04_economy_law_modifier_surface(self):
  d={'modifier_patches':[
   {'consumer':'macro_oracle','operation':'add','key':'consumer_goods_expected_value','value':.25},
   {'consumer':'macro_oracle','operation':'add','key':'production_speed_arms_factory_factor','value':.10},
   {'consumer':'macro_oracle','operation':'add','key':'fuel_gain_factor','value':-.10},
  ]}
  mods,unsupported=normalized_macro_modifiers_from_country_state(d)
  self.assertEqual(mods['consumer_goods_ratio'],.25); self.assertEqual(mods['construction_speed_arms_factory_factor'],.10); self.assertEqual(mods['fuel_gain_factor'],-.10); self.assertEqual(unsupported,())

 def test_v04_dynamic_consumer_goods_source_ratio_overrides_strategy_fallback(self):
  init=CountryEconomySnapshot('X',20,20,0,0,(),1); st=MacroStrategy(date(1936,1,1),date(1936,1,1),.35)
  civ=simulate_macro_dynamic(init,st,{},[(date(1936,1,1),{'consumer_goods_ratio':.35})]).to_dict()['history'][0]
  partial=simulate_macro_dynamic(init,st,{},[(date(1936,1,1),{'consumer_goods_ratio':.25})]).to_dict()['history'][0]
  self.assertEqual(civ['consumer_goods'],14); self.assertEqual(partial['consumer_goods'],10); self.assertGreater(partial['construction_civs'],civ['construction_civs'])

 def test_v04_building_specific_construction_speed(self):
  init=CountryEconomySnapshot('X',15,0,0,0,(),1); buildings={'arms_factory':BuildingSpec('arms_factory',7200)}
  st=MacroStrategy(date(1936,1,1),date(1936,5,31),.1,construction=(ConstructionOrder('m','arms_factory',1),))
  slow=simulate_macro_dynamic(init,st,buildings,[(date(1936,1,1),{'construction_speed_arms_factory_factor':-.30})]).to_dict()
  fast=simulate_macro_dynamic(init,st,buildings,[(date(1936,1,1),{'construction_speed_arms_factory_factor':.10})]).to_dict()
  self.assertLess(slow['final_mil'],fast['final_mil'])

 def test_v04_fuel_modifiers_apply(self):
  init=CountryEconomySnapshot('X',1,0,0,0,(),1); st=MacroStrategy(date(1936,1,1),date(1936,1,1),.1,fuel=0,oil_for_fuel=1)
  base=simulate_macro_dynamic(init,st,{},[(date(1936,1,1),{})]).to_dict()['history'][0]['fuel']
  cut=simulate_macro_dynamic(init,st,{},[(date(1936,1,1),{'fuel_gain_factor':-.5,'max_fuel_factor':-.25})]).to_dict()['history'][0]['fuel']
  self.assertAlmostEqual(cut,base*.5)

 def test_v04_consumer_goods_factor_multiplies_expected_value(self):
  init=CountryEconomySnapshot('X',20,20,0,0,(),1); st=MacroStrategy(date(1936,1,1),date(1936,1,1),.35)
  base=simulate_macro_dynamic(init,st,{},[(date(1936,1,1),{'consumer_goods_ratio':.35})]).to_dict()['history'][0]
  austerity=simulate_macro_dynamic(init,st,{},[(date(1936,1,1),{'consumer_goods_ratio':.35,'consumer_goods_factor':-.15})]).to_dict()['history'][0]
  self.assertEqual(base['consumer_goods'],14); self.assertEqual(austerity['consumer_goods'],12)

 def test_v05_export_fraction_creates_resource_shortage_penalty(self):
  init=CountryEconomySnapshot('X',20,20,0,0,(('aluminium',30.0),),1)
  line=ProductionLineInput('fighters','fighter',20,10,resources_per_unit=(('aluminium',3.0),))
  st=MacroStrategy(date(1936,1,1),date(1936,1,1),.1,production_lines=(line,))
  full=simulate_macro_dynamic(init,st,{},[(date(1936,1,1),{'export_fraction':0.0})]).to_dict()['history'][0]
  half=simulate_macro_dynamic(init,st,{},[(date(1936,1,1),{'export_fraction':0.5})]).to_dict()['history'][0]
  self.assertAlmostEqual(dict(full['line_resource_factor'])['fighters'],1.0)
  self.assertAlmostEqual(dict(half['line_resource_factor'])['fighters'],0.75)
  self.assertAlmostEqual(dict(half['exports_reserved'])['aluminium'],15.0)
  self.assertAlmostEqual(dict(half['resource_shortage'])['aluminium'],15.0)
  self.assertLess(dict(half['line_ic_output'])['fighters'],dict(full['line_ic_output'])['fighters'])

 def test_v05_explicit_trade_import_restores_resources_and_costs_civs(self):
  init=CountryEconomySnapshot('X',20,20,0,0,(('aluminium',30.0),),1)
  line=ProductionLineInput('fighters','fighter',20,10,resources_per_unit=(('aluminium',3.0),))
  trade=TradeImportInput('alu-import','aluminium',2,16.0,1.0)
  st=MacroStrategy(date(1936,1,1),date(1936,1,1),.1,production_lines=(line,),trade_imports=(trade,))
  day=simulate_macro_dynamic(init,st,{},[(date(1936,1,1),{'export_fraction':0.5})]).to_dict()['history'][0]
  self.assertEqual(day['trade_factory_cost'],2)
  self.assertAlmostEqual(dict(day['imports'])['aluminium'],16.0)
  self.assertAlmostEqual(dict(day['line_resource_factor'])['fighters'],1.0)
  self.assertEqual(day['construction_civs'],14)

 def test_v05_trade_delivery_factor_and_civ_cap(self):
  init=CountryEconomySnapshot('X',5,0,0,0,(),1)
  trades=(TradeImportInput('a','rubber',3,24.0,.5),TradeImportInput('b','steel',3,24.0,1.0))
  st=MacroStrategy(date(1936,1,1),date(1936,1,1),0.0,trade_imports=trades)
  day=simulate_macro_dynamic(init,st,{},[(date(1936,1,1),{})]).to_dict()['history'][0]
  # Minimum consumer goods takes one CIV, leaving four for trade: 3 to a, 1 to b.
  self.assertEqual(day['trade_factory_cost'],4)
  self.assertAlmostEqual(dict(day['imports'])['rubber'],12.0)
  self.assertAlmostEqual(dict(day['imports'])['steel'],8.0)

 def test_v05_line_priority_allocates_resources_in_declared_order(self):
  init=CountryEconomySnapshot('X',10,20,0,0,(('steel',10.0),),1)
  a=ProductionLineInput('a','a',1,5,resources_per_unit=(('steel',2.0),))
  b=ProductionLineInput('b','b',1,5,resources_per_unit=(('steel',2.0),))
  st=MacroStrategy(date(1936,1,1),date(1936,1,1),.1,production_lines=(a,b))
  day=simulate_macro_dynamic(init,st,{},[(date(1936,1,1),{})]).to_dict()['history'][0]
  factors=dict(day['line_resource_factor'])
  self.assertAlmostEqual(factors['a'],1.0); self.assertAlmostEqual(factors['b'],0.75)

 def test_v05_macro_modifier_surface_trade_resources(self):
  d={'modifier_patches':[
   {'consumer':'macro_oracle','operation':'add','key':'min_export','value':.5},
   {'consumer':'macro_oracle','operation':'add','key':'local_resources_factor','value':.1},
   {'consumer':'macro_oracle','operation':'add','key':'fuel_gain_factor_from_states','value':.2},
  ]}
  mods,unsupported=normalized_macro_modifiers_from_country_state(d)
  self.assertEqual(mods['export_fraction'],.5); self.assertEqual(mods['local_resources_factor'],.1); self.assertEqual(mods['fuel_gain_factor_from_states'],.2); self.assertEqual(unsupported,())

 def test_v05_dynamic_factory_targets_cannot_exceed_owned_capacity(self):
  init=CountryEconomySnapshot('X',10,5,0,0,(),1)
  a=ProductionLineInput('a','a',1,4); b=ProductionLineInput('b','b',1,4)
  st=MacroStrategy(date(1936,1,1),date(1936,1,1),.1,production_lines=(a,b))
  day=simulate_macro_dynamic(init,st,{},[(date(1936,1,1),{})]).to_dict()['history'][0]
  used=dict(day['line_factories_used']); self.assertEqual(used['a'],4); self.assertEqual(used['b'],1)
  self.assertIn('production lines assign 8 MIL > available 5',' '.join(simulate_macro_dynamic(init,st,{},[(date(1936,1,1),{})]).to_dict()['warnings']))

 def test_v06_energy_shortage_hand_fixture_interpolates_factory_speeds(self):
  # 100 factories, no coal: demand = 100 * (0.25 + 100 * 0.0225) = 250;
  # base generation is 10, so power ratio is exactly 0.04.
  e=factory_energy_balance(99,1,0,0.0,{},MacroConstants())
  self.assertAlmostEqual(e.energy_per_factory,2.5); self.assertAlmostEqual(e.energy_demand,250.0)
  self.assertAlmostEqual(e.maximum_energy_generated,10.0); self.assertAlmostEqual(e.energy_ratio,.04)
  self.assertAlmostEqual(e.civilian_factory_speed,4.04); self.assertAlmostEqual(e.military_factory_speed,3.54); self.assertAlmostEqual(e.dockyard_speed,2.02)

 def test_v06_energy_cap_modifier_trade_scale_and_zero_demand_are_hand_checkable(self):
  capped=factory_energy_balance(1000,0,0,1000.0,{'factory_energy_consumption':.5},MacroConstants(),trade_factory_income=40)
  self.assertEqual(capped.scaling_factory_count,1010.0); self.assertEqual(capped.energy_per_factory,6.6)
  zero=factory_energy_balance(10,10,10,0.0,{'factory_energy_consumption':-1.0},MacroConstants())
  self.assertEqual(zero.energy_demand,0.0); self.assertEqual(zero.energy_ratio,1.0); self.assertEqual(zero.effective_power_ratio,1.0)

 def test_v06_out_of_power_mitigation_reduces_only_unfulfilled_share(self):
  e=factory_energy_balance(99,1,0,0.0,{'out_of_power_impact_factor':.25},MacroConstants())
  self.assertAlmostEqual(e.energy_ratio,.04); self.assertAlmostEqual(e.effective_power_ratio,.28)

 def test_v06_source_backed_ire_energy_is_fully_powered_under_both_frontier_trade_laws(self):
  c=load_macro_constants(RAW/'common/defines/00_defines.lua'); b=load_buildings(RAW/'common/buildings/00_buildings.txt')
  ire=country_snapshot(load_state_economies(RAW/'history/states'),'IRE',c,b)
  self.assertAlmostEqual(dict(ire.resources)['coal'],3.05); self.assertEqual(ire.unresolved_local_energy_modifiers,())
  for export_fraction in (.5,.8):
   coal=dict(ire.resources)['coal']*(1.0-export_fraction)
   e=factory_energy_balance(ire.civilian_factories,ire.military_factories,ire.dockyards,coal,{'factory_energy_consumption':-.3},c)
   self.assertAlmostEqual(e.energy_per_factory,.31675); self.assertEqual(e.energy_ratio,1.0)
   self.assertEqual((e.civilian_factory_speed,e.military_factory_speed,e.dockyard_speed),(5.0,4.5,2.5))

 def test_v06_energy_modifiers_are_owned_by_normalized_macro_surface(self):
  d={'modifier_patches':[
   {'consumer':'macro_oracle','operation':'add','key':'factory_energy_consumption','value':-.3},
   {'consumer':'macro_oracle','operation':'add','key':'energy_gain_factor','value':.15},
   {'consumer':'macro_oracle','operation':'add','key':'out_of_power_impact_factor','value':.1},
  ]}
  mods,unsupported=normalized_macro_modifiers_from_country_state(d)
  self.assertEqual(mods,{'factory_energy_consumption':-.3,'energy_gain_factor':.15,'out_of_power_impact_factor':.1}); self.assertEqual(unsupported,())

 def test_v06_state_local_energy_modifiers_fail_closed(self):
  states=(StateEconomy(1,'X',3,(('industrial_complex',2),('energy_infrastructure',1)),()),)
  buildings={'energy_infrastructure':BuildingSpec('energy_infrastructure',1000,local_factory_energy_consumption=-.5)}
  init=country_snapshot(states,'X',MacroConstants(),buildings)
  self.assertTrue(init.unresolved_local_energy_modifiers)
  with self.assertRaisesRegex(ValueError,'state-local factory energy arithmetic'):
   simulate_macro_dynamic(init,MacroStrategy(date(1936,1,1),date(1936,1,1),.1),buildings,[(date(1936,1,1),{})])

if __name__=='__main__': unittest.main()
