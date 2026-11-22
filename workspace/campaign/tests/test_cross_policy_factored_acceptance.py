

import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def test_v045_cross_policy_factored_acceptance():
    d=json.load(open(ROOT/'examples/UK_1936_1939_CROSS_POLICY_FACTORED_ACCEPTANCE.json'))
    assert d['orchestrator_version']=='0.45.0'
    assert d['status']=='CROSS_POLICY_FACTORED_BROAD_EVENT_STATE_ACCEPTANCE'
    v=json.load(open(ROOT/'reference/V045_VALIDATION_1.19.2.json'))
    assert d['fingerprint']==v['fingerprint']=='crosspolicyaccept-e63858c5ae71a14f0afe'
    assert d['isolated_policy_batch']['status']=='ISOLATED_PROCESS_POLICY_BATCH'
    assert d['isolated_policy_batch']['task_count']==2
    assert d['isolated_policy_batch']['worker_count']==2
    assert d['terminal_metric_precision']==6
    assert len(d['rows'])==12
    assert {x['research_family'] for x in d['rows']}=={'construction','machine_tools'}
    assert len(d['global_pareto_frontier'])==6
    assert {x['research_family'] for x in d['global_pareto_frontier']}=={'machine_tools'}
    for family in ('construction','machine_tools'):
        a=d['family_search_audit'][family]
        assert a['frontier_state_count']==4401
        assert a['represented_frontier_paths']==6318
        assert a['cache_audit']['national_completion_simulations']==279
        assert a['cache_audit']['national_completion_reuses']==5580
        assert a['cache_audit']['site_state_candidates']==5859
        assert a['cache_audit']['site_state_materializations']==4644
        assert a['cache_audit']['streaming_site_merges']==1215
    by={(x['research_family'],x['diagnostic_id']):x for x in d['rows']}
    for diag in ('triple_civ_balanced','triple_mil_balanced','triple_dock_balanced','mixed_balanced','mil_switch_air','mil_switch_land'):
        c=by[('construction',diag)]; m=by[('machine_tools',diag)]
        assert (c['final_civ'],c['final_mil'],c['final_dockyards'])==(m['final_civ'],m['final_mil'],m['final_dockyards'])
        assert m['fighters']>c['fighters']
        assert m['cas']>c['cas']
        # Air-priority trades armour factories for air, but Machine Tools still
        # improves the same declared allocation relative to Construction.
        assert m['tank_equipment']>c['tank_equipment']
        assert m['destroyers']>c['destroyers']
        assert m['infantry_deployed']>=c['infantry_deployed']


def test_v045_isolated_batch_and_structural_cache_are_country_generic():
    policy=(ROOT/'src/hoi4_campaign_orchestrator/event_policy_search.py').read_text()
    rolling=(ROOT/'src/hoi4_campaign_orchestrator/rolling_capital.py').read_text()
    forbidden=('ENG','Yorkshire','Royal Ordnance','construction2','improved_machine_tools')
    assert not any(x in policy for x in forbidden)
    assert not any(x in rolling for x in forbidden)

