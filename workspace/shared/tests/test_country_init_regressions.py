import os, unittest
from pathlib import Path
from hoi4_shared_context import CountryStateCompiler

REPO_ROOT=Path(__file__).resolve().parents[3]
RAW=Path(os.environ.get('HOI4_RAW_SOURCE',str(REPO_ROOT/'references/game_source')))
COMPILED=Path(os.environ.get('HOI4_COMPILED_GAME_DATA',str(REPO_ROOT/'data/HOI4_1.19.2_Compiled_Game_Data_Compact.json')))
ALL_DLCS=[
    'Man the Guns','Arms Against Tyranny','No Compromise, No Surrender','La Resistance',
    'By Blood Alone','No Step Back','Gotterdammerung','Battle for the Bosporus',
    'Thunder at Our Gates','Graveyard of Empires','Trial of Allegiance','Together for Victory',
    'Waking the Tiger','Peace For Our Time','Death or Dishonor','Poland: United and Ready',
]

@unittest.skipUnless(RAW.exists() and COMPILED.exists(),'full 1.19.2 Project source not mounted')
class CountryInitRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compiler=CountryStateCompiler(RAW,COMPILED)
    def compile(self,tag):
        return self.compiler.compile({'country_tag':tag,'enabled_dlcs':ALL_DLCS})
    def test_bhu_bare_oob_reference(self):
        s=self.compile('BHU')
        self.assertEqual(s.oob_refs.get('set_oob'),'BHU_1936')
    def test_cze_pfot_branch(self):
        s=self.compile('CZE')
        self.assertAlmostEqual(s.stability,0.56)
        self.assertEqual(s.oob_refs.get('set_oob'),'CZE_1936_nsb_mun')
    def test_prc_set_capital_and_oob(self):
        s=self.compile('PRC')
        self.assertEqual(s.capital,622)
        self.assertEqual(s.oob_refs.get('set_oob'),'PRC_1936_TSR')
    def test_prc_variable_backed_dynamic_modifiers(self):
        s=self.compile('PRC')
        self.assertIn('PRC_agrarian_society',s.dynamic_modifiers)
        self.assertIn('PRC_central_committee',s.dynamic_modifiers)
        self.assertIn('PRC_the_chinese_red_army',s.dynamic_modifiers)
        rows={(x['origin_id'],tuple(x['scope']),x['key']):x['value'] for x in s.modifier_patches}
        self.assertEqual(rows[('PRC_agrarian_society',(),'production_speed_buildings_factor')],-0.1)
        self.assertEqual(rows[('PRC_agrarian_society',(),'research_speed_factor')],-0.15)
        self.assertEqual(rows[('PRC_agrarian_society',(),'industrial_capacity_factory')],-0.1)
        self.assertEqual(rows[('PRC_central_committee',(),'justify_war_goal_time')],0.5)
        self.assertEqual(rows[('PRC_the_chinese_red_army',(),'training_time_factor')],0.1)
        self.assertEqual(rows[('PRC_the_chinese_red_army',(),'army_org_factor')],-0.1)
        self.assertEqual(rows[('PRC_the_chinese_red_army',(),'experience_gain_army_factor')],-0.15)
        self.assertEqual(rows[('PRC_the_chinese_red_army',(),'army_attack_factor')],-0.1)
        self.assertEqual(rows[('PRC_the_chinese_red_army',(),'max_planning_factor')],-0.05)
        self.assertEqual(rows[('PRC_the_chinese_red_army',(),'attrition')],-0.05)
    def test_prc_yulin_state_dynamic_modifier(self):
        s=self.compile('PRC')
        self.assertIn('PRC_the_yulin_garrison',s.state_dynamic_modifiers.get(1046,set()))
        rows={(x['origin_id'],tuple(x['scope']),x['key']):x['value'] for x in s.modifier_patches}
        for key in ('state_production_speed_buildings_factor','local_manpower','local_supplies','local_resources_factor'):
            self.assertEqual(rows[('PRC_the_yulin_garrison',('state','1046'),key)],-0.2)

if __name__=='__main__': unittest.main()
