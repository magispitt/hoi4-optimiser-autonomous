from copy import deepcopy
from itertools import product
import pytest
from hoi4_campaign_orchestrator.streaming_mil_allocations import ExistingMilAllocationSpace, iter_factory_count_vectors
from hoi4_campaign_orchestrator.existing_mil_reassignments import existing_mil_reassignment_options, apply_existing_mil_reassignment
from test_existing_mil_reassignments_v079 import state,line,_macro


@pytest.mark.parametrize('total,lines',[(0,2),(1,3),(4,3),(5,4)])
def test_lazy_vectors_match_independent_labelled_factory_bruteforce(total,lines):
    expected={tuple(labels.count(i) for i in range(lines)) for labels in product(range(lines),repeat=total)}
    actual=list(iter_factory_count_vectors(total,lines))
    assert len(actual)==len(set(actual)) and set(actual)==expected


@pytest.mark.parametrize('n,count',[(2,15),(3,120),(4,680),(5,3060),(6,11628)])
def test_uk_fourteen_mil_complete_counts_without_flat_menu(n,count):
    space=ExistingMilAllocationSpace(state(*(line(f'l{i}',14 if i==0 else 0) for i in range(n))))
    assert space.count==count
    seen=0; unchanged=0
    for action in space.options():
        assert sum(action.payload['line_factories'].values())==14
        seen+=1; unchanged+=action.payload['is_no_change']
    assert seen==count and unchanged==1


def test_streamed_action_payloads_and_complete_macro_results_equal_legacy():
    s=state(line('a',2,efficiency=.41,resources={'steel':2}),line('b',1,efficiency=.21),line('c',0,efficiency=.12))
    before=deepcopy(s.production)
    def evaluate(p,m,at): return _macro(m,p['production_lines'],at,'1936-06-03')['continuation_state']
    expected={}
    actions=existing_mil_reassignment_options(s)
    for a in actions:
        expected[a.option_id]=evaluate(apply_existing_mil_reassignment(s.production,s.macro_continuation,s.checkpoint_date,a),s.macro_continuation,s.checkpoint_date)
    space=ExistingMilAllocationSpace(s)
    assert {x.option_id:x.to_dict() for x in space.options()}=={x.option_id:x.to_dict() for x in actions}
    rows=[]; receipt=space.evaluate(evaluate,rows.append)
    assert {x['action_id']:x['result'] for x in rows}==expected
    assert receipt['assignment_count']==len(expected) and receipt['status']=='COMPLETE'
    assert space.evaluate(evaluate,lambda row:None)==receipt
    assert s.production==before


def test_snapshot_and_consumer_mutations_do_not_change_later_assignments():
    s=state(line('a',2),line('b',1)); space=ExistingMilAllocationSpace(s)
    expected=[x.to_dict() for x in space.options()]
    s.production['production_lines'][0]['factories']=999
    iterator=space.options(); action=next(iterator); action.payload['evidence']['capacity']=999
    assert [x.to_dict() for x in iterator]==expected[1:]
    assert [x.to_dict() for x in space.options()]==expected


def test_evaluation_failure_does_not_return_false_complete_receipt():
    space=ExistingMilAllocationSpace(state(line('a',2),line('b',1)))
    rows=[]
    def failed(*args): raise RuntimeError('owner failed')
    with pytest.raises(RuntimeError,match='owner failed'): space.evaluate(failed,rows.append)
    assert rows==[]
