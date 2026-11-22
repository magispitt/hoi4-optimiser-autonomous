

import pytest
from hoi4_campaign_orchestrator import RobustMetric
from hoi4_campaign_orchestrator.event_policy_search import (
    CampaignPolicyVariant, BoundedCampaignEventPolicySearchEngine,
    EventPolicySearchError, EVENT_POLICY_SEARCH_VERSION,
)


def test_event_policy_search_version_and_strict_dominance():
    assert EVENT_POLICY_SEARCH_VERSION == '0.3.0'
    eng=BoundedCampaignEventPolicySearchEngine((RobustMetric('fighters','maximize'),RobustMetric('shortage','minimize')))
    variants=(CampaignPolicyVariant('a',{'x':1}),CampaignPolicyVariant('b',{'x':2}))
    rows={'a':{'fighters':100.0,'shortage':2.0},'b':{'fighters':90.0,'shortage':3.0}}
    out=eng.search(variants,lambda v: rows[v.policy_id])
    assert [x['policy_id'] for x in out.pareto_frontier] == ['a']
    b=next(x for x in out.rows if x['policy_id']=='b')
    assert b['dominated_by']==('a',)


def test_event_policy_search_retains_real_tradeoff_without_weighted_score():
    eng=BoundedCampaignEventPolicySearchEngine((RobustMetric('fighters','maximize'),RobustMetric('tanks','maximize')))
    variants=(CampaignPolicyVariant('air',{}),CampaignPolicyVariant('armour',{}))
    vals={'air':{'fighters':120,'tanks':40},'armour':{'fighters':90,'tanks':70}}
    out=eng.search(variants,lambda v: vals[v.policy_id])
    assert {x['policy_id'] for x in out.pareto_frontier} == {'air','armour'}


def test_event_policy_search_supports_dotted_metric_path_and_precision():
    eng=BoundedCampaignEventPolicySearchEngine((RobustMetric('f','maximize','force.fighters',2),))
    out=eng.search((CampaignPolicyVariant('x',{}),),lambda v:{'force':{'fighters':12.3456}})
    assert out.rows[0]['metrics']['f']==12.35


def test_event_policy_search_rejects_duplicate_policy_ids():
    eng=BoundedCampaignEventPolicySearchEngine((RobustMetric('x','maximize'),))
    with pytest.raises(EventPolicySearchError):
        eng.search((CampaignPolicyVariant('dup',{}),CampaignPolicyVariant('dup',{})),lambda v:{'x':1})


def test_v044_cartesian_policy_axes_are_deterministic_and_bounded():
    from hoi4_campaign_orchestrator.event_policy_search import CampaignPolicyAxis, cartesian_policy_variants
    axes=(
        CampaignPolicyAxis('focus',(('slot','slot'),('royal','royal'))),
        CampaignPolicyAxis('law',(('free','free_trade'),('export','export_focus'))),
        CampaignPolicyAxis('research',(('construction','construction'),('tools','machine_tools'))),
    )
    rows=cartesian_policy_variants(axes,policy_prefix='uk',max_variants=8)
    assert len(rows)==8
    assert rows[0].policy_id=='uk__slot__free__construction'
    assert rows[-1].policy_id=='uk__royal__export__tools'
    assert rows[0].decisions=={'focus':'slot','law':'free_trade','research':'construction'}


def test_v044_cartesian_policy_axes_fail_closed_on_excess_product():
    import pytest
    from hoi4_campaign_orchestrator.event_policy_search import CampaignPolicyAxis, cartesian_policy_variants, EventPolicySearchError
    axes=(CampaignPolicyAxis('a',(('x',1),('y',2))),CampaignPolicyAxis('b',(('x',1),('y',2))))
    with pytest.raises(EventPolicySearchError):
        cartesian_policy_variants(axes,max_variants=3)


def test_v045_isolated_policy_batch_executor_uses_fresh_processes_and_deterministic_order():
    from hoi4_campaign_orchestrator.event_policy_search import IsolatedPolicyTask, IsolatedPolicyBatchExecutor
    tasks=(IsolatedPolicyTask('b',(('value',2),)),IsolatedPolicyTask('a',(('value',1),)))
    out=IsolatedPolicyBatchExecutor(max_workers=2).evaluate(tasks,dict)
    assert out.status=='ISOLATED_PROCESS_POLICY_BATCH'
    assert out.task_count==2 and out.worker_count==2
    assert [x['task_id'] for x in out.rows]==['a','b']
    assert [x['result']['value'] for x in out.rows]==[1,2]
    assert out.to_dict()['fingerprint'].startswith('isolatedpolicy-')

