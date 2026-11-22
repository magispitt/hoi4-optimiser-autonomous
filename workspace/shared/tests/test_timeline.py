import json, tempfile, unittest
from datetime import date
from pathlib import Path
import os
REPO_ROOT=Path(__file__).resolve().parents[3]
COMPILED=Path(os.environ.get('HOI4_COMPILED_GAME_DATA', str(REPO_ROOT/'data/HOI4_1.19.2_Compiled_Game_Data_Compact.json')))
from hoi4_shared_context.timeline import TechnologyCatalog,ResearchTimelineOracle,TimelineRequest,TimelineError,TECHNOLOGY_CATALOG_AUTHORITATIVE,TECHNOLOGY_CATALOG_TEST_FIXTURE,TECHNOLOGY_CATALOG_UNBOUND

class TimelineTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.compact=json.load(open(COMPILED))
  cls.cat=TechnologyCatalog(cls.compact); cls.o=ResearchTimelineOracle(cls.cat)
 def test_frozen_metadata_matches_v04_runtime_contract(self):
  meta=json.loads((Path(__file__).resolve().parents[1]/'TIMELINE_VALIDATION_1.19.2.json').read_text())
  self.assertEqual(meta['shared_context_version'],'0.12.0')
  self.assertEqual(meta['timeline_version'],'0.4.0')
  self.assertEqual(meta['continuity'],'EXACT_ACTIVE_TASK_PROGRESS_SAVED_DAYS_AND_BONUS_STATE')
 def state(self,**kw):
  d={'game_version':'1.19.2','country_tag':'TST','target_date':'1936-01-01','research_slots':1,'technologies':[],'modifier_patches':[],'research_bonus_patches':[],'fingerprint':'fixture'}; d.update(kw); return d
 def test_catalog_constants(self): self.assertEqual(self.cat.base_cost,110); self.assertEqual(self.cat.saved_cap,30); self.assertEqual(self.cat.ahead_factor,2)
 def test_catalog_provenance_binds_source_records_and_research_constants(self):
  p=self.cat.provenance
  self.assertEqual(p.binding_kind,TECHNOLOGY_CATALOG_AUTHORITATIVE)
  self.assertEqual(p.game_version,'1.19.2'); self.assertEqual(len(p.source_set_sha256),64)
  self.assertEqual(p.technology_record_count,len(self.cat.records)); self.assertTrue(p.research_constants_source_backed)
  self.assertEqual(p.to_dict(),type(p).from_dict(p.to_dict()).to_dict())
 def test_synthetic_catalog_is_unbound_unless_explicitly_named_as_fixture(self):
  compact={'provenance':{'target_game_version':'1.19.2'},'defines':{'NTechnology':{}},'records':{'technology':[]}}
  self.assertEqual(TechnologyCatalog(compact).provenance.binding_kind,TECHNOLOGY_CATALOG_UNBOUND)
  fixture=TechnologyCatalog(compact,test_fixture_id='timeline-unit-fixture').provenance
  self.assertEqual(fixture.binding_kind,TECHNOLOGY_CATALOG_TEST_FIXTURE); self.assertEqual(fixture.test_fixture_id,'timeline-unit-fixture')
 def test_basic_cost_110_days(self):
  r=self.o.simulate(self.state(),TimelineRequest.from_dict({'end_date':'1936-06-01','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':0}]})); self.assertEqual(r['completed_research'][0]['completion_date'],'1936-04-19')
 def test_two_slots_parallel(self):
  r=self.o.simulate(self.state(research_slots=2,technologies=['iw_small_airframe']),TimelineRequest.from_dict({'end_date':'1936-09-15','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':0},{'technology_id':'basic_small_airframe','slot':1}]})); self.assertEqual(len(r['completed_research']),2)
 def test_research_speed_tech_accelerates_next(self):
  req={'end_date':'1937-03-01','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':0},{'technology_id':'mechanical_computing','slot':0}]}
  r=self.o.simulate(self.state(),TimelineRequest.from_dict(req)); self.assertEqual([x['technology_id'] for x in r['completed_research']],['electronic_mechanical_engineering','mechanical_computing'])
 def test_saved_days_cap(self):
  r=self.o.simulate(self.state(),TimelineRequest.from_dict({'end_date':'1936-06-01','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':0,'not_before':'1936-02-15'}]})); self.assertEqual(r['completed_research'][0]['saved_days_used'],30)
 def test_bonus_category_and_consumption(self):
  st=self.state(research_bonus_patches=[{'patch_id':'b1','categories':['electronics'],'bonus':1.0,'uses':1}])
  r=self.o.simulate(st,TimelineRequest.from_dict({'end_date':'1936-04-01','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':0,'bonus_patch_id':'b1'}]})); self.assertIn('b1',r['consumed_bonus_patch_ids'])
 def test_bad_bonus_category_fails(self):
  st=self.state(research_bonus_patches=[{'patch_id':'b1','categories':['industry'],'bonus':1.0,'uses':1}])
  with self.assertRaises(TimelineError): self.o.simulate(st,TimelineRequest.from_dict({'end_date':'1936-04-01','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':0,'bonus_patch_id':'b1'}]}))
 def test_prerequisite_waits(self):
  # mechanical computing has an incoming path from electronic mechanical engineering
  r=self.o.simulate(self.state(),TimelineRequest.from_dict({'end_date':'1936-05-01','tasks':[{'technology_id':'mechanical_computing','slot':0}]})); self.assertEqual(len(r['completed_research']),0); self.assertTrue(r['blocked_tasks'][0]['missing_all'])
 def test_capability_unlock(self):
  r=self.o.simulate(self.state(technologies=['iw_small_airframe']),TimelineRequest.from_dict({'end_date':'1936-09-01','tasks':[{'technology_id':'basic_small_airframe','slot':0}]})); self.assertIn('small_plane_airframe_1',r['capability_unlocks']['equipment'])
 def test_dated_doctrine_project_events(self):
  r=self.o.simulate(self.state(),TimelineRequest.from_dict({'end_date':'1936-12-31','events':[{'kind':'subdoctrine','id':'x','completion_date':'1936-05-01'},{'kind':'special_project','id':'sp_x','completion_date':'1936-07-01'}]})); self.assertEqual(r['capability_unlocks']['doctrines']['x'],'1936-05-01'); self.assertEqual(r['capability_unlocks']['special_projects']['sp_x'],'1936-07-01')

 def test_dynamic_modifier_change_preserves_progress(self):
  st0=self.state()
  st1=self.state(target_date='1936-02-01',modifier_patches=[{'consumer':'research_oracle','key':'research_speed_factor','value':1.0}])
  req=TimelineRequest.from_dict({'end_date':'1936-05-01','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':0}]})
  r=self.o.simulate_dynamic([('1936-01-01',st0),('1936-02-01',st1)],req)
  self.assertEqual(r['continuity_status'],'EXACT_ACTIVE_TASK_PROGRESS_SAVED_DAYS_AND_BONUS_STATE')
  self.assertLess(r['completed_research'][0]['completion_date'],'1936-04-19')
 def test_dynamic_new_slot_does_not_preaccumulate_saved_days(self):
  st0=self.state(research_slots=1)
  st1=self.state(target_date='1936-02-01',research_slots=2)
  req=TimelineRequest.from_dict({'end_date':'1936-06-01','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':1,'not_before':'1936-02-01'}]})
  r=self.o.simulate_dynamic([('1936-01-01',st0),('1936-02-01',st1)],req)
  self.assertEqual(r['completed_research'][0]['saved_days_used'],0.0)


 def test_dynamic_continuation_carries_saved_days(self):
  st=self.state()
  r1=self.o.simulate_dynamic([('1936-01-01',st)],TimelineRequest.from_dict({'end_date':'1936-01-20','tasks':[]}))
  st2=self.state(target_date='1936-01-21')
  r2=self.o.simulate_dynamic([('1936-01-21',st2)],TimelineRequest.from_dict({'end_date':'1936-05-01','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':0}]}),r1['continuation_state'])
  self.assertEqual(r2['completed_research'][0]['saved_days_used'],20.0)

 def test_dynamic_does_not_double_count_starting_technology_speed_patch(self):
  st=self.state(technologies=['electronic_mechanical_engineering'],modifier_patches=[{'consumer':'research_oracle','key':'research_speed_factor','value':0.03,'origin_kind':'technology','origin_id':'electronic_mechanical_engineering'}])
  req=TimelineRequest.from_dict({'end_date':'1936-12-31','tasks':[{'technology_id':'mechanical_computing','slot':0}]})
  dyn=self.o.simulate_dynamic([('1936-01-01',st)],req)
  # Legacy single-state simulation counts the source patch once. Dynamic mode
  # must produce the same date rather than counting the starting tech twice.
  leg=self.o.simulate(st,req)
  self.assertEqual(dyn['completed_research'][0]['completion_date'],leg['completed_research'][0]['completion_date'])

 def test_task_level_research_speed_and_mio_metadata(self):
  req=TimelineRequest.from_dict({'end_date':'1936-04-30','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':0,'research_speed_factor_addition':0.05,'mio_organization_id':'test_mio'}]})
  r=self.o.simulate_dynamic([('1936-01-01',self.state())],req)
  row=r['completed_research'][0]
  self.assertEqual(row['mio_organization_id'],'test_mio'); self.assertAlmostEqual(row['task_research_speed_factor_addition'],0.05)
  base=self.o.simulate_dynamic([('1936-01-01',self.state())],TimelineRequest.from_dict({'end_date':'1936-04-30','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':0}]}))
  self.assertLess(row['completion_date'],base['completed_research'][0]['completion_date'])

 def test_dynamic_active_task_resume_matches_one_shot(self):
  st=self.state()
  full_req=TimelineRequest.from_dict({'end_date':'1936-05-01','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':0}]})
  full=self.o.simulate_dynamic([('1936-01-01',st)],full_req)
  first=self.o.simulate_dynamic([('1936-01-01',st)],TimelineRequest.from_dict({'end_date':'1936-02-15','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':0}]}))
  self.assertIn('0',first['continuation_state']['active_tasks'])
  st2=self.state(target_date='1936-02-16')
  resumed=self.o.simulate_dynamic([('1936-02-16',st2)],full_req,first['continuation_state'])
  self.assertEqual(resumed['completed_research'][0]['completion_date'],full['completed_research'][0]['completion_date'])
  self.assertEqual(resumed['capability_unlocks'],full['capability_unlocks'])
  self.assertEqual(resumed['continuation_state']['researched_technologies'],full['continuation_state']['researched_technologies'])

 def test_dynamic_active_task_resume_across_modifier_change_matches_one_shot(self):
  st0=self.state()
  st1=self.state(target_date='1936-02-01',modifier_patches=[{'consumer':'research_oracle','key':'research_speed_factor','value':0.25,'origin_kind':'idea','origin_id':'speed'}])
  req=TimelineRequest.from_dict({'end_date':'1936-05-01','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':0}]})
  full=self.o.simulate_dynamic([('1936-01-01',st0),('1936-02-01',st1)],req)
  first=self.o.simulate_dynamic([('1936-01-01',st0)],TimelineRequest.from_dict({'end_date':'1936-01-31','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':0}]}))
  resumed=self.o.simulate_dynamic([('1936-02-01',st1)],req,first['continuation_state'])
  self.assertEqual(resumed['completed_research'][0]['completion_date'],full['completed_research'][0]['completion_date'])
  self.assertAlmostEqual(resumed['continuation_state']['dynamic_research_speed_factor'],full['continuation_state']['dynamic_research_speed_factor'])

 def test_dynamic_multiuse_bonus_consumption_survives_split(self):
  st=self.state(research_bonus_patches=[{'patch_id':'b2','categories':['electronics'],'bonus':1.0,'uses':2}])
  tasks=[{'technology_id':'electronic_mechanical_engineering','slot':0,'bonus_patch_id':'b2'},{'technology_id':'mechanical_computing','slot':0,'bonus_patch_id':'b2'}]
  full=self.o.simulate_dynamic([('1936-01-01',st)],TimelineRequest.from_dict({'end_date':'1936-12-31','tasks':tasks}))
  first=self.o.simulate_dynamic([('1936-01-01',st)],TimelineRequest.from_dict({'end_date':'1936-03-01','tasks':tasks}))
  st2=self.state(target_date='1936-03-02',research_bonus_patches=[{'patch_id':'b2','categories':['electronics'],'bonus':1.0,'uses':2}])
  resumed=self.o.simulate_dynamic([('1936-03-02',st2)],TimelineRequest.from_dict({'end_date':'1936-12-31','tasks':tasks}),first['continuation_state'])
  self.assertEqual([x['completion_date'] for x in resumed['completed_research']],[x['completion_date'] for x in full['completed_research'] if x['completion_date']>='1936-03-02'])
  self.assertEqual(resumed['continuation_state']['bonus_use_counts'].get('b2'),2)
  self.assertIn('b2',resumed['consumed_bonus_patch_ids'])

 def test_dynamic_resume_rejects_active_task_replacement(self):
  st=self.state()
  first=self.o.simulate_dynamic([('1936-01-01',st)],TimelineRequest.from_dict({'end_date':'1936-02-01','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':0}]}))
  st2=self.state(target_date='1936-02-02')
  with self.assertRaises(TimelineError):
   self.o.simulate_dynamic([('1936-02-02',st2)],TimelineRequest.from_dict({'end_date':'1936-05-01','tasks':[{'technology_id':'basic_machine_tools','slot':0}]}),first['continuation_state'])

if __name__=='__main__': unittest.main()
