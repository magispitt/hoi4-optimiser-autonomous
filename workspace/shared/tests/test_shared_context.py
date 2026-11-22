import json,tempfile,unittest,zipfile
from pathlib import Path
from hoi4_shared_context import CountryStateCompiler, CountryStateRequest, ContextCompilerError
from hoi4_shared_context.compiler import DlcConditionEvaluator
from hoi4_shared_context.clausewitz import ClausewitzParser

HISTORY='''
capital = 1
oob = "TST_1936"
set_variable = { test_dyn_value = -0.2 }
add_dynamic_modifier = { modifier = test_dynamic }
add_dynamic_modifier = { modifier = test_unresolved_dynamic }
2 = { add_dynamic_modifier = { modifier = test_state_dynamic } }
set_research_slots = 2
set_technology = { base_tech = 1 old_tech = 1 }
add_ideas = { base_idea }
set_grand_doctrine = grand_a
complete_special_project = { project = sp:sp_start }
if = { limit = { has_dlc = "DLC A" } set_technology = { dlc_tech = 1 } else = { set_technology = { legacy_tech = 1 } } }
1939.1.1 = { set_research_slots = 4 set_technology = { future_tech = 1 } add_ideas = future_idea complete_national_focus = focus_a }
'''
FOCUS='''focus_tree = { id = test focus = { id = focus_a cost = 10 prerequisite = { focus = root } completion_reward = { add_ideas = focus_idea add_research_slot = 1 add_tech_bonus = { category = industry bonus = 1 } } } }'''
PROJECT='''projects = { sp_test_project = { specialization = specialization_air } }'''
IDEA='''ideas = { country = { test_idea = { picture = foo modifier = { production_speed_buildings_factor = 0.1 } } } }'''
DYNAMIC='''test_dynamic = { icon = x enable = { always = yes } production_speed_buildings_factor = test_dyn_value }
test_state_dynamic = { icon = x enable = { always = yes } local_resources_factor = -0.2 }
test_unresolved_dynamic = { icon = x enable = { always = yes } army_attack_factor = missing_runtime_variable }'''

def fixture(tmp):
    z=Path(tmp)/'src.zip'
    with zipfile.ZipFile(z,'w') as q:
        q.writestr('history/countries/TST - Test.txt',HISTORY)
        q.writestr('common/national_focus/test.txt',FOCUS)
        q.writestr('common/special_projects/test.txt',PROJECT)
        q.writestr('common/ideas/test.txt',IDEA)
        q.writestr('common/dynamic_modifiers/test.txt',DYNAMIC)
        q.writestr('common/country_tags/00_countries.txt','TST = "countries/Test.txt"')
    c=Path(tmp)/'compiled.json'
    c.write_text(json.dumps({'provenance':{'target_game_version':'1.19.2','source_set_sha256':'gamesha'},'records':{'technology':[{'id':'base_tech','data':{'start_year':1936}},{'id':'old_tech','data':{'start_year':1936}},{'id':'dlc_tech','data':{'start_year':1938}},{'id':'legacy_tech','data':{'start_year':1936}},{'id':'future_tech','data':{'start_year':1939}},{'id':'new_tech','data':{'start_year':1940}}]}}))
    return z,c

class TestContext(unittest.TestCase):
    def test_dlc_eval(self):
        p=ClausewitzParser(); e=DlcConditionEvaluator({'DLC A'})
        self.assertTrue(e.eval(p.parse('has_dlc = "DLC A"')))
        self.assertFalse(e.eval(p.parse('NOT = { has_dlc = "DLC A" }')))
        self.assertIsNone(e.eval(p.parse('has_war = yes')))
    def test_starting_only_and_dlc(self):
        with tempfile.TemporaryDirectory() as t:
            z,c=fixture(t); cc=CountryStateCompiler(z,c)
            s=cc.compile(CountryStateRequest.from_dict({'country_tag':'TST','target_date':'1940-01-01','enabled_dlcs':['DLC A']}))
            self.assertIn('dlc_tech',s.technologies); self.assertNotIn('legacy_tech',s.technologies)
            self.assertNotIn('future_tech',s.technologies); self.assertEqual(s.research_slots,2)
            self.assertIn('sp_start',s.special_projects); self.assertEqual(s.technology_years['dlc_tech'],1938)
    def test_legacy_branch(self):
        with tempfile.TemporaryDirectory() as t:
            z,c=fixture(t); s=CountryStateCompiler(z,c).compile({'country_tag':'TST'})
            self.assertIn('legacy_tech',s.technologies); self.assertNotIn('dlc_tech',s.technologies)
    def test_scripted_bookmark(self):
        with tempfile.TemporaryDirectory() as t:
            z,c=fixture(t); s=CountryStateCompiler(z,c).compile({'country_tag':'TST','target_date':'1939-01-01','history_policy':'scripted_bookmark'})
            self.assertIn('future_tech',s.technologies); self.assertEqual(s.research_slots,4); self.assertIn('focus_a',s.completed_focuses)
    def test_overlay_and_focus_apply(self):
        with tempfile.TemporaryDirectory() as t:
            z,c=fixture(t); s=CountryStateCompiler(z,c).compile({'country_tag':'TST','focus_effect_policy':'apply_supported','overlay':{'add_technologies':['new_tech'],'remove_technologies':['old_tech'],'complete_focuses':['focus_a'],'add_ideas':['manual']}})
            self.assertIn('new_tech',s.technologies); self.assertNotIn('old_tech',s.technologies)
            self.assertIn('focus_idea',s.ideas); self.assertIn('manual',s.ideas); self.assertEqual(s.research_slots,3)
            self.assertTrue(any(x['key']=='add_tech_bonus' for x in s.unresolved_effects))
    def test_exports(self):
        with tempfile.TemporaryDirectory() as t:
            z,c=fixture(t); s=CountryStateCompiler(z,c).compile({'country_tag':'TST','enabled_dlcs':['DLC A'],'overlay':{'mio_selection':{'organization_id':'mio_x','traits':['t1'],'policies':['p1']},'equipment_stat_factors':{'air_attack':0.1}}})
            self.assertEqual(s.air_designer_context()['mio_organization_id'],'mio_x')
            self.assertIn('base_idea',s.tank_designer_context()['ideas'])
            self.assertIn('grand_a',s.land_battalion_context()['doctrines'])
            self.assertIn('DLC A',s.division_legality_context()['enabled_dlcs'])
    def test_fingerprint_deterministic(self):
        with tempfile.TemporaryDirectory() as t:
            z,c=fixture(t); cc=CountryStateCompiler(z,c); a=cc.compile({'country_tag':'TST'}); b=cc.compile({'country_tag':'TST'})
            self.assertEqual(a.fingerprint,b.fingerprint)
    def test_unknown_country(self):
        with tempfile.TemporaryDirectory() as t:
            z,c=fixture(t); cc=CountryStateCompiler(z,c)
            with self.assertRaises(ContextCompilerError):cc.compile({'country_tag':'XXX'})
    def test_unknown_focus_warning(self):
        with tempfile.TemporaryDirectory() as t:
            z,c=fixture(t); s=CountryStateCompiler(z,c).compile({'country_tag':'TST','overlay':{'complete_focuses':['missing']}})
            self.assertTrue(any('unknown focus' in x for x in s.warnings))
    def test_oob_variable_and_dynamic_modifier_initialization(self):
        with tempfile.TemporaryDirectory() as t:
            z,c=fixture(t); s=CountryStateCompiler(z,c).compile({'country_tag':'TST'})
            self.assertEqual(s.oob_refs['set_oob'],'TST_1936')
            self.assertEqual(s.variables['test_dyn_value'],-0.2)
            self.assertIn('test_dynamic',s.dynamic_modifiers)
            self.assertEqual(s.state_dynamic_modifiers[2],{'test_state_dynamic'})
            rows={(x['origin_id'],tuple(x['scope']),x['key']):x['value'] for x in s.modifier_patches}
            self.assertEqual(rows[('test_dynamic',(),'production_speed_buildings_factor')],-0.2)
            self.assertEqual(rows[('test_state_dynamic',('state','2'),'local_resources_factor')],-0.2)
            self.assertTrue(any(x.get('origin_id')=='test_unresolved_dynamic' and x.get('key')=='army_attack_factor' and x.get('reason')=='dynamic_modifier_variable_or_expression_unresolved' for x in s.resolver_unresolved_effects))

    def test_effect_form_set_capital(self):
        with tempfile.TemporaryDirectory() as t:
            z,c=fixture(t)
            with zipfile.ZipFile(z,'a') as q:
                q.writestr('history/countries/CAP - CapitalTest.txt','set_capital = { state = 77 }')
            s=CountryStateCompiler(z,c).compile({'country_tag':'CAP'})
            self.assertEqual(s.capital,77)

    def test_source_hash_changes(self):
        with tempfile.TemporaryDirectory() as t:
            z,c=fixture(t); a=CountryStateCompiler(z,c).context_source_sha
            with zipfile.ZipFile(z,'a') as q:q.writestr('common/ideas/extra.txt','ideas = { country = { x = { picture = x } } }')
            b=CountryStateCompiler(z,c).context_source_sha; self.assertNotEqual(a,b)

if __name__=='__main__':unittest.main()
