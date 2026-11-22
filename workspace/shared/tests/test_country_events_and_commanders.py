import os, unittest, copy
from datetime import date
from pathlib import Path

from hoi4_shared_context import CountryStateCompiler
from hoi4_shared_context.country_events import CountryEventRuntime, materialized_schedule_date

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
class CountryEventAndCommanderRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compiler=CountryStateCompiler(RAW,COMPILED)
        cls.runtime=CountryEventRuntime(cls.compiler)

    def compile(self,tag):
        return self.compiler.compile({'country_tag':tag,'enabled_dlcs':ALL_DLCS})

    def test_rom_starting_carol_schedule_preserved(self):
        s=self.compile('ROM')
        rows=[x for x in s.scheduled_country_events if x['event_id']=='DOD_romania.81']
        self.assertEqual(len(rows),1)
        row=rows[0]
        self.assertEqual(row['days'],2); self.assertEqual(row['random_days'],20)
        self.assertEqual(row['earliest_date'],'1936-01-03')
        self.assertEqual(row['latest_date'],'1936-01-23')
        d=materialized_schedule_date(row,scenario_seed=7)
        self.assertGreaterEqual(d,date(1936,1,3)); self.assertLessEqual(d,date(1936,1,23))

    def test_rom_carol_pp_and_timed_idea_branches(self):
        base=self.compile('ROM')
        sch=next(x for x in base.scheduled_country_events if x['event_id']=='DOD_romania.81')
        d=materialized_schedule_date(sch,scenario_seed=7)
        a=copy.deepcopy(base); a.scheduled_country_events.remove(next(x for x in a.scheduled_country_events if x['event_id']=='DOD_romania.81'))
        ra=self.runtime.fire(a,'DOD_romania.81',current_date=d,option_name='DOD_romania.81.a',scenario_seed=7)
        self.assertEqual(ra.status,'FIRED')
        self.assertIn('ROM_king_carol_ii_consumer_penalty',a.ideas)
        self.assertEqual(a.timed_ideas['ROM_king_carol_ii_consumer_penalty'],(d.replace() + __import__('datetime').timedelta(days=90)).isoformat())
        self.assertIn('DOD_romania.80',ra.scheduled_event_ids)

        b=copy.deepcopy(base); b.scheduled_country_events.remove(next(x for x in b.scheduled_country_events if x['event_id']=='DOD_romania.81'))
        rb=self.runtime.fire(b,'DOD_romania.81',current_date=d,option_name='DOD_romania.81.b',scenario_seed=7)
        self.assertEqual(rb.status,'FIRED')
        self.assertEqual(b.political_power,base.political_power-90)
        self.assertIn('ROM_king_carol_ii_paid_with_pp',b.ideas)
        self.assertIn('DOD_romania.80',rb.scheduled_event_ids)

    def test_rom_dispatcher_recurs_with_legal_window(self):
        s=self.compile('ROM')
        first=next(x for x in s.scheduled_country_events if x['event_id']=='DOD_romania.81')
        d=materialized_schedule_date(first,scenario_seed=7)
        s.scheduled_country_events.remove(first)
        self.runtime.fire(s,'DOD_romania.81',current_date=d,option_name='DOD_romania.81.a',scenario_seed=7)
        dispatcher=next(x for x in s.scheduled_country_events if x['event_id']=='DOD_romania.80')
        s.scheduled_country_events.remove(dispatcher)
        r=self.runtime.fire(s,'DOD_romania.80',current_date=d,scenario_seed=1)
        self.assertEqual(r.status,'FIRED')
        next_rows=[x for x in s.scheduled_country_events if x['event_id'] in {'DOD_romania.81','DOD_romania.82','DOD_romania.83','DOD_romania.84','DOD_romania.85','DOD_romania.86'}]
        self.assertEqual(len(next_rows),1)
        row=next_rows[0]
        self.assertEqual(row['days'],160); self.assertEqual(row['random_days'],30)
        due=materialized_schedule_date(row,scenario_seed=1)
        self.assertGreaterEqual(due,d+__import__('datetime').timedelta(days=160))
        self.assertLessEqual(due,d+__import__('datetime').timedelta(days=190))

    def test_rom_hedonist_removal_suppresses_lifestyle_event(self):
        s=self.compile('ROM'); s.ideas.discard('ROM_king_carol_ii_hedonist')
        before=(s.political_power,set(s.ideas),set(s.flags),len(s.scheduled_country_events))
        r=self.runtime.fire(s,'DOD_romania.81',current_date=date(1936,1,10),option_name='DOD_romania.81.b',scenario_seed=2)
        self.assertEqual(r.status,'TRIGGER_FALSE')
        self.assertEqual(before,(s.political_power,set(s.ideas),set(s.flags),len(s.scheduled_country_events)))

    def test_eng_major_commander_materialization_and_oob_handoff(self):
        s=self.compile('ENG'); ctx=s.commander_context()
        roles={x['role'] for x in ctx['commanders']}
        self.assertTrue({'corps_commander','field_marshal','navy_leader'} <= roles)
        brooke=next(x for x in ctx['commanders'] if x['character_id']=='ENG_alan_brooke' and x['role']=='field_marshal')
        self.assertEqual((brooke['skill'],brooke['attack_skill'],brooke['defense_skill'],brooke['planning_skill'],brooke['logistics_skill']),(5,3,5,5,3))
        cunningham=next(x for x in ctx['commanders'] if x['character_id']=='ENG_andrew_cunningham' and x['role']=='navy_leader')
        self.assertEqual((cunningham['skill'],cunningham['attack_skill'],cunningham['defense_skill'],cunningham['maneuvering_skill'],cunningham['coordination_skill']),(5,5,4,3,4))
        self.assertEqual(ctx['oob_refs']['set_oob'],'ENG_1936_nsb_LaR')
        self.assertEqual(ctx['oob_refs']['set_naval_oob'],'ENG_1936_Naval')

    def test_simple_country_commander_materialization(self):
        s=self.compile('IRE'); ctx=s.commander_context()
        self.assertEqual(ctx['oob_refs']['set_oob'],'IRE_1936')
        self.assertEqual(len(ctx['commanders']),1)
        self.assertEqual(ctx['commanders'][0]['character_id'],'IRE_michael_costello')
        self.assertEqual(ctx['commanders'][0]['role'],'corps_commander')

    def test_legacy_history_created_commanders_preserved(self):
        s=self.compile('PAK')
        names={x['character_id'] for x in s.commander_profiles}
        self.assertTrue(any('Muhammad Zia-ul-Haq' in x for x in names))
        self.assertEqual(sum(x['role']=='corps_commander' for x in s.commander_profiles),3)

    def test_non_rom_scheduled_country_event_is_generic(self):
        s=self.compile('USA')
        rows={(x['event_id'],x['days'],x['random_days']) for x in s.scheduled_country_events}
        self.assertIn(('usa.50',2,0),rows)
        self.assertIn(('usa.51',2,0),rows)

    def test_ambiguous_commander_instance_fails_closed(self):
        from hoi4_shared_context.clausewitz import Block, Assignment, Scalar
        s=self.compile('IRE'); s.recruited_characters.add('TEST_ambiguous_commander')
        unknown=Block((Assignment('original_tag','=',Scalar('IRE','IRE'),1),))
        self.compiler._military_characters=dict(self.compiler._military_character_catalog())
        self.compiler._military_characters['TEST_ambiguous_commander']=[
            {'profile':{'character_id':'TEST_ambiguous_commander','role':'corps_commander','source':'test','source_line':1,'traits':[],'skill':2},'instance_allowed':unknown},
            {'profile':{'character_id':'TEST_ambiguous_commander','role':'corps_commander','source':'test','source_line':2,'traits':[],'skill':4},'instance_allowed':unknown},
        ]
        self.compiler._materialize_recruited_commanders(s)
        self.assertFalse(any(x['character_id']=='TEST_ambiguous_commander' for x in s.commander_profiles))
        self.assertTrue(any(x.get('reason')=='multiple_commander_instances_not_disambiguated' for x in s.unresolved_effects))

if __name__=='__main__': unittest.main()
