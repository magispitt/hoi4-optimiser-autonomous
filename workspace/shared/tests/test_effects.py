import json, tempfile, unittest, zipfile
from pathlib import Path

from hoi4_shared_context import CountryStateCompiler, ScriptedEffectModifierResolver, StateConditionEvaluator
from hoi4_shared_context.clausewitz import ClausewitzParser

HISTORY='''
capital = 1
set_technology = { base_tech = 1 }
add_ideas = { test_idea }
complete_special_project = { project = sp:sp_test }
set_grand_doctrine = grand_test
'''
IDEAS='''ideas = { country = {
 test_idea = {
   allowed = { always = no }
   modifier = { consumer_goods_factor = -0.10 army_attack_factor = 0.05 army_bonus_air_superiority_factor = 0.10 enemy_army_bonus_air_superiority_factor = -0.15 }
   research_bonus = { industry = 0.15 }
   equipment_bonus = { infantry_equipment = { soft_attack = 0.10 instant = yes } }
   rule = { can_create_factions = yes }
 }
 conditional_idea = { allowed = { always = no } modifier = { research_speed_factor = 0.05 } }
} }'''
FOCUS='''focus_tree = { id = t
 focus = { id = f_test cost = 10 completion_reward = {
   add_tech_bonus = { bonus = 0.5 uses = 2 category = industry ahead_reduction = 1 }
   if = { limit = { has_tech = base_tech } add_stability = 0.1 else = { add_war_support = 0.2 } }
   random_owned_state = { add_building_construction = { type = industrial_complex level = 1 instant_build = yes } }
 } }
}'''
PROJECT='''sp_test = { specialization = specialization_air project_tags = sp_tag_aircraft prototype_time = 1 complexity = 1
 project_output = { country_effects = { custom_override_tooltip = { tooltip = foo set_technology = { project_tech = 1 popup = no } } } }
}'''


def build_fixture(tmp):
    z=Path(tmp)/'src.zip'
    with zipfile.ZipFile(z,'w') as q:
        q.writestr('history/countries/TST - Test.txt',HISTORY)
        q.writestr('common/ideas/test.txt',IDEAS)
        q.writestr('common/national_focus/test.txt',FOCUS)
        q.writestr('common/special_projects/projects/test.txt',PROJECT)
        q.writestr('common/country_tags/00.txt','TST = "countries/Test.txt"')
    compiled={
      'provenance':{'target_game_version':'1.19.2','source_set_sha256':'gamesha'},
      'defines':{'NCountry':{'BASE_RESEARCH_SLOTS':2},'NDoctrines':{'DEFAULT_REWARD_MASTERY':100}},
      'records':{
        'technology':[
          {'id':'base_tech','kind':'technology','source':'common/technologies/test.txt','data':{'start_year':1936,'research_speed_factor':0.03,'infantry':{'soft_attack':0.05}}},
          {'id':'project_tech','kind':'technology','source':'common/technologies/test.txt','data':{'start_year':1937,'industrial_capacity_factory':0.10}},
        ],
        'doctrine_grand':[
          {'id':'grand_test','kind':'doctrine_grand','source':'common/doctrines/test.txt','data':{'folder':'land','xp_cost':100,'max_planning':0.1,'milestones':[{'land_reinforce_rate':0.2}]}}
        ],
        'doctrine_sub':[{'id':'sub_test','kind':'doctrine_sub','source':'common/doctrines/test.txt','data':{'track':'infantry','xp_cost':100,'xp_type':'army','soft_attack_factor':0.05,'rewards':{'reward_one':{'infantry':{'defense':0.10}},'reward_two':{'infantry':{'soft_attack':0.20}}}}}],
        'mio_organization':[
          {'id':'generic_mio','kind':'mio_organization','source':'common/mio.txt','data':{
             'initial_trait':{'organization_modifier':{'military_industrial_organization_research_bonus':0.05},'production_bonus':{'production_capacity_factor':0.03}},
             'trait':[{'token':'trait_a','equipment_bonus':{'reliability':0.05},'production_bonus':{'production_efficiency_gain_factor':0.1}}]
          }},
          {'id':'country_mio','kind':'mio_organization','source':'common/mio.txt','data':{'include':'generic_mio','add_trait':{'token':'trait_b','equipment_bonus':{'soft_attack':0.02}}}},
        ],
        'mio_policy':[
          {'id':'policy_a','kind':'mio_policy','source':'common/policy.txt','data':{'production_bonus':{'same_as_mio':{'production_resource_need_factor':-0.1}},'equipment_bonus':{'same_as_mio':{'reliability':0.02}}}}
        ],
      }
    }
    c=Path(tmp)/'compiled.json'; c.write_text(json.dumps(compiled))
    return z,c


class TestEffects(unittest.TestCase):
    def compile(self, overlay=None, focus=False):
        self.tmp=tempfile.TemporaryDirectory(); z,c=build_fixture(self.tmp.name)
        req={'country_tag':'TST','overlay':overlay or {}}
        if focus:
            req['overlay']=dict(req['overlay']); req['overlay']['complete_focuses']=['f_test']; req['focus_effect_policy']='apply_supported'
        return CountryStateCompiler(z,c).compile(req)

    def tearDown(self):
        if hasattr(self,'tmp'): self.tmp.cleanup()

    def test_idea_country_modifier_classification(self):
        s=self.compile()
        p={(x['key'],x['family'],x['consumer']) for x in s.modifier_patches if x['origin_id']=='test_idea'}
        self.assertIn(('consumer_goods_factor','consumer_goods','macro_oracle'),p)
        self.assertIn(('army_attack_factor','land_combat','land_oracle'),p)
        self.assertIn(('army_bonus_air_superiority_factor','land_air_superiority','land_oracle'),p)
        self.assertIn(('enemy_army_bonus_air_superiority_factor','land_air_superiority','land_oracle'),p)

    def test_idea_persistent_research_bonus(self):
        s=self.compile()
        rows=[x for x in s.research_bonus_patches if x['origin_id']=='test_idea']
        self.assertEqual(rows[0]['kind'],'persistent_category_factor'); self.assertEqual(rows[0]['bonus'],0.15)
        self.assertEqual(rows[0]['categories'],['industry'])

    def test_idea_equipment_bonus_designer_owned(self):
        s=self.compile()
        rows=[x for x in s.modifier_patches if x['origin_id']=='test_idea' and x['family']=='equipment']
        self.assertEqual(len(rows),1); self.assertEqual(rows[0]['key'],'soft_attack'); self.assertEqual(rows[0]['consumer'],'designer_oracle')

    def test_technology_and_doctrine_modifiers(self):
        s=self.compile()
        keys={(x['origin_id'],x['key']) for x in s.modifier_patches}
        self.assertIn(('base_tech','research_speed_factor'),keys)
        self.assertIn(('base_tech','soft_attack'),keys)
        self.assertIn(('grand_test','max_planning'),keys)
        self.assertNotIn(('grand_test','land_reinforce_rate'),keys)  # milestone state not implied by grand-doctrine selection

    def test_subdoctrine_mastery_rewards_project_from_explicit_state(self):
        s=self.compile({'add_subdoctrines':['sub_test'],'doctrine_mastery':{'sub_test':150}})
        rows=[x for x in s.modifier_patches if x['origin_kind']=='doctrine_reward']
        self.assertTrue(any(x['origin_id']=='sub_test:reward_one' and x['key']=='defense' for x in rows))
        self.assertFalse(any(x['origin_id']=='sub_test:reward_two' for x in rows))
        s2=self.compile({'add_subdoctrines':['sub_test'],'doctrine_mastery':{'sub_test':250}})
        rows2=[x for x in s2.modifier_patches if x['origin_kind']=='doctrine_reward']
        self.assertTrue(any(x['origin_id']=='sub_test:reward_two' and x['key']=='soft_attack' for x in rows2))

    def test_project_output_reaches_capability_fixed_point(self):
        s=self.compile()
        self.assertIn('project_tech',s.technologies)
        self.assertIn('project_tech',s.technology_years)
        self.assertTrue(any(x['origin_id']=='sp_test' and x['effect']=='set_technology' for x in s.state_effect_patches))
        self.assertTrue(any(x['origin_id']=='project_tech' and x['key']=='industrial_capacity_factory' for x in s.modifier_patches))

    def test_focus_consumable_bonus_and_known_condition(self):
        s=self.compile(focus=True)
        row=next(x for x in s.research_bonus_patches if x['origin_id']=='f_test')
        self.assertEqual(row['uses'],2); self.assertEqual(row['ahead_reduction'],1.0)
        self.assertEqual(row['consumption_state'],'unknown_without_research_timeline')
        self.assertTrue(any(x['origin_id']=='f_test' and x['effect']=='add_stability' for x in s.state_effect_patches))

    def test_focus_random_state_stays_unresolved(self):
        s=self.compile(focus=True)
        self.assertTrue(any(x['origin_id']=='f_test' and x['key']=='random_owned_state' and x['reason']=='scope_or_random_state_required' for x in s.resolver_unresolved_effects))

    def test_state_condition_evaluator(self):
        s=self.compile(); p=ClausewitzParser(); e=StateConditionEvaluator(s)
        self.assertTrue(e.eval(p.parse('has_tech = base_tech')))
        self.assertTrue(e.eval(p.parse('has_idea = test_idea')))
        self.assertFalse(e.eval(p.parse('NOT = { has_tech = base_tech }')))
        self.assertIsNone(e.eval(p.parse('has_war = yes')))

    def test_mio_ownership_split(self):
        s=self.compile({'mio_selection':{'organization_id':'country_mio','traits':['trait_a','trait_b'],'policies':['policy_a']}})
        mio=[x for x in s.modifier_patches if x['origin_kind'].startswith('mio_')]
        self.assertTrue(any(x['family']=='equipment' and x['consumer']=='designer_oracle' and x['key']=='reliability' for x in mio))
        self.assertTrue(any(x['family']=='production' and x['consumer']=='macro_oracle' for x in mio))
        self.assertTrue(any(x['family']=='research' and x['consumer']=='research_oracle' for x in mio))

    def test_effect_ledger_is_fingerprint_stable(self):
        with tempfile.TemporaryDirectory() as t:
            z,c=build_fixture(t); cc=CountryStateCompiler(z,c); a=cc.compile({'country_tag':'TST'}); b=cc.compile({'country_tag':'TST'})
            self.assertEqual(a.fingerprint,b.fingerprint); self.assertEqual(a.modifier_patches,b.modifier_patches)

def test_frozen_land_air_modifier_validation_reference():
    ref=Path(__file__).resolve().parents[1]/'reference/LAND_AIR_MODIFIER_VALIDATION_1.19.2.json'
    data=json.loads(ref.read_text())
    assert data['shared_context_version']=='0.10.0'
    for case in data['cases'].values():
        for patch in case['patches']:
            assert patch['family']=='land_air_superiority'
            assert patch['consumer']=='land_oracle'

if __name__=='__main__': unittest.main()
