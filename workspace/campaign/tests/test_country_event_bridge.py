

from __future__ import annotations
import os
from pathlib import Path
import pytest

from hoi4_campaign_orchestrator import SharedInfrastructureBridge, SourceCountryEventBridge

ROOT=Path(os.environ.get('HOI4_PROJECT_ROOT','')) if os.environ.get('HOI4_PROJECT_ROOT') else None
pytestmark=pytest.mark.skipif(ROOT is None or not ROOT.exists(),reason='set HOI4_PROJECT_ROOT to run Shared country-event bridge integration')
ALL_DLCS=[
    'Man the Guns','Arms Against Tyranny','No Compromise, No Surrender','La Resistance',
    'By Blood Alone','No Step Back','Gotterdammerung','Battle for the Bosporus',
    'Thunder at Our Gates','Graveyard of Empires','Trial of Allegiance','Together for Victory',
    'Waking the Tiger','Peace For Our Time','Death or Dishonor','Poland: United and Ready',
]

def test_romania_country_event_chain_interleaves_in_campaign_coordinator():
    with SharedInfrastructureBridge(
        compact_path=ROOT/'04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt',
        hoi4_source=ROOT/'HOI4 basic information.zip',
        shared_bundle=ROOT/'12_Shared_Context_Compiler_v0.12_COMPLETE_SOURCE.txt',
    ) as shared:
        rom=shared.compile_country({'country_tag':'ROM','enabled_dlcs':ALL_DLCS})
        bridge=SourceCountryEventBridge(shared,scenario_seed=7,option_policy={'DOD_romania.81':'DOD_romania.81.b'})
        result=bridge.run(country_state=rom,start_date='1936-01-01',end_date='1936-04-30')
        final=result.final_state['country_state']
        audit=result.final_state['country_event_audit']
        scripts=[x.get('script_event_id') for x in audit if x['kind']=='country_event']
        assert scripts[:2]==['DOD_romania.81','DOD_romania.80']
        assert final['political_power']==rom['political_power']-90
        assert 'ROM_king_carol_ii_paid_with_pp' not in final['ideas']
        assert 'ROM_king_carol_ii_paid_with_pp' not in final['timed_ideas']
        assert any(x['kind']=='timed_idea_expiry' for x in audit)
        pending=[x for x in final['scheduled_country_events'] if x['event_id'].startswith('DOD_romania.')]
        assert len(pending)==1
        assert pending[0]['days']==160 and pending[0]['random_days']==30

