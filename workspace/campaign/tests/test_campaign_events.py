

from datetime import date
import json
from pathlib import Path
import sys

REPO_ROOT=Path(__file__).resolve().parents[3]
SHARED_SRC=REPO_ROOT/'components/shared_context/src'
COMPACT=REPO_ROOT/'data/HOI4_1.19.2_Compiled_Game_Data_Compact.json'

from hoi4_campaign_orchestrator.campaign_events import (
    BoundedResearchChoiceGenerator, CampaignEventError, DatedCampaignEvent,
    DatedCampaignEventCoordinator, ResearchChoicePolicy,
)


def test_research_generator_filters_prerequisites_active_slots_and_ahead_years():
    sys.path.insert(0, str(SHARED_SRC))
    from hoi4_shared_context.timeline import TechnologyCatalog
    compact=json.loads(COMPACT.read_text())
    cat=TechnologyCatalog(compact)
    policy=ResearchChoicePolicy(('mechanical_computing','basic_machine_tools','basic_medium_tank_chassis'),max_ahead_years=0)
    gen=BoundedResearchChoiceGenerator(cat,policy)
    st={'research_slots':2,'technologies':['electronic_mechanical_engineering']}
    cont={'researched_technologies':['electronic_mechanical_engineering'],'active_tasks':{'0':{'technology_id':'basic_machine_tools'}}}
    rows=gen.generate(st,at_date='1936-01-01',continuation=cont)
    assert {x.slot for x in rows}=={1}
    assert {x.technology_id for x in rows}=={'mechanical_computing'}


def test_research_generator_new_slot_becomes_available():
    sys.path.insert(0, str(SHARED_SRC))
    from hoi4_shared_context.timeline import TechnologyCatalog
    compact=json.loads(COMPACT.read_text())
    cat=TechnologyCatalog(compact)
    gen=BoundedResearchChoiceGenerator(cat,ResearchChoicePolicy(('range_improvements',),max_ahead_years=0))
    techs=['engines_1']
    c4=gen.generate({'research_slots':4,'technologies':techs},at_date='1936-10-07',continuation={'active_tasks':{str(i):{'technology_id':f'x{i}'} for i in range(4)}})
    assert not c4
    c5=gen.generate({'research_slots':5,'technologies':techs},at_date='1936-10-07',continuation={'active_tasks':{str(i):{'technology_id':f'x{i}'} for i in range(4)}})
    assert len(c5)==1 and c5[0].slot==4 and c5[0].technology_id=='range_improvements'


def test_event_coordinator_orders_start_and_end_of_day_without_double_advance():
    coord=DatedCampaignEventCoordinator()
    initial={'pending':['focus','research'],'advanced':[],'applied':[]}
    def predict(st,processed,end):
        out=[]
        if 'focus' in st['pending']:
            out.append(DatedCampaignEvent.from_values('f','focus','1936-01-05','start_of_day'))
        if 'research' in st['pending']:
            out.append(DatedCampaignEvent.from_values('r','research','1936-01-05','end_of_day'))
        return out
    def advance(st,a,b):
        st=dict(st); st['advanced']=list(st['advanced'])+[(a.isoformat(),b.isoformat())]; return st
    def apply(st,events):
        st=dict(st); st['pending']=list(st['pending']); st['applied']=list(st['applied'])
        for e in events:
            st['pending'].remove(e.kind); st['applied'].append((e.kind,e.phase))
        return st
    res=coord.run(start_date='1936-01-01',end_date='1936-01-06',initial_state=initial,predictor=predict,advance=advance,apply=apply)
    assert res.final_state['applied']==[('focus','start_of_day'),('research','end_of_day')]
    assert res.final_state['advanced']==[('1936-01-01','1936-01-04'),('1936-01-05','1936-01-05'),('1936-01-06','1936-01-06')]


def test_event_coordinator_can_schedule_same_day_start_event_after_decision():
    coord=DatedCampaignEventCoordinator()
    initial={'pending':['focus'],'applied':[],'law_scheduled':False}
    def predict(st,processed,end):
        out=[]
        if 'focus' in st['pending']:
            out.append(DatedCampaignEvent.from_values('focus','focus','1936-01-03','start_of_day'))
        if st['law_scheduled'] and 'law' not in st['applied']:
            out.append(DatedCampaignEvent.from_values('law','law','1936-01-03','start_of_day'))
        return out
    def advance(st,a,b): return dict(st)
    def apply(st,events):
        st=dict(st); st['pending']=list(st['pending']); st['applied']=list(st['applied'])
        for e in events:
            if e.kind=='focus': st['pending'].remove('focus')
            st['applied'].append(e.kind)
        return st
    def decide(st,d,phase):
        st=dict(st)
        if 'focus' in st['applied']: st['law_scheduled']=True
        return st
    res=coord.run(start_date='1936-01-01',end_date='1936-01-04',initial_state=initial,predictor=predict,advance=advance,apply=apply,decide=decide)
    assert res.final_state['applied']==['focus','law']
    assert [x.event_date for x in res.batches]==['1936-01-03','1936-01-03']

