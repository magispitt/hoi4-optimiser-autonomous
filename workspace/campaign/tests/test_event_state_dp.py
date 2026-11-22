

from copy import deepcopy

from hoi4_campaign_orchestrator import RobustMetric
from hoi4_campaign_orchestrator.event_state_dp import (
    EVENT_STATE_DP_VERSION, ExactCampaignEventStateDPEngine, EventStateTransition,
    exact_campaign_future_state_signature,
)


def _sig(state):
    return exact_campaign_future_state_signature(state, audit_only_fields=("audit",))


def test_event_state_dp_version_and_exact_merge_with_path_multiplicity():
    assert EVENT_STATE_DP_VERSION == "0.2.0"
    initial={"research_continuation":{"next_date":"1936-01-01","active_tasks":{}},"macro_continuation":None,"force_continuation":None,"sites":None,"value":0,"audit":[]}
    def expand(node):
        # Two distinct histories intentionally converge to the same future state.
        a=deepcopy(dict(node.state)); a["value"] += 1; a["audit"]=["a"]
        b=deepcopy(dict(node.state)); b["value"] += 1; b["audit"]=["b"]
        return (EventStateTransition("a",a,"1936-01-02"),EventStateTransition("b",b,"1936-01-02"))
    out=ExactCampaignEventStateDPEngine().search(initial_state=initial,initial_date="1936-01-01",max_decisions=1,expander=expand,signature=_sig)
    assert len(out.frontier_nodes)==1
    assert out.frontier_nodes[0].equivalent_path_count==2
    assert out.depth_audit[0].merged_equivalent_transitions==1


def test_event_state_signature_changes_for_research_macro_force_or_site_state():
    base={
        "research_continuation":{"next_date":"1936-01-02","active_tasks":{"0":{"technology_id":"x","progress":1.0}}},
        "macro_continuation":{"as_of_date":"1936-01-01","civ":1,"mil":1,"dockyards":0,"stockpiles":{},"fuel":0,"construction_progress":{},"construction_remaining":{},"construction_orders":{},"production_lines":{}},
        "force_continuation":None,
        "sites":[{"state_id":1,"free_shared_slots":2}],
        "strategic":{"law":"a"},
    }
    s0=_sig(base)
    for mut in ("research","macro","site","strategic"):
        x=deepcopy(base)
        if mut=="research": x["research_continuation"]["active_tasks"]["0"]["progress"]=2.0
        if mut=="macro": x["macro_continuation"]["mil"]=2
        if mut=="site": x["sites"][0]["free_shared_slots"]=1
        if mut=="strategic": x["strategic"]["law"]="b"
        assert _sig(x)!=s0


def test_event_state_dp_terminal_pareto_has_no_weighted_score():
    initial={"research_continuation":{"next_date":"1936-01-01","active_tasks":{}},"sites":None,"x":0}
    def expand(node):
        a=deepcopy(dict(node.state)); a["x"]=1; a["kind"]="air"
        b=deepcopy(dict(node.state)); b["x"]=2; b["kind"]="tank"
        return (EventStateTransition("air",a,"1936-01-02"),EventStateTransition("tank",b,"1936-01-02"))
    def term(node):
        if node.state["kind"]=="air": return {"fighters":100,"tanks":40}
        return {"fighters":80,"tanks":70}
    eng=ExactCampaignEventStateDPEngine((RobustMetric("fighters","maximize"),RobustMetric("tanks","maximize")))
    out=eng.search(initial_state=initial,initial_date="1936-01-01",max_decisions=1,expander=expand,signature=_sig,terminalizer=term)
    assert len(out.pareto_frontier)==2


def test_v044_terminalizer_can_compose_multiple_terminal_frontier_rows():
    from hoi4_campaign_orchestrator.event_state_dp import ExactCampaignEventStateDPEngine, EventStateTransition
    from hoi4_campaign_orchestrator.fixed_budget import RobustMetric
    engine=ExactCampaignEventStateDPEngine((RobustMetric('score','maximize'),))
    def sig(st): return 'sig-'+str(st['x'])
    def expand(node):
        if node.depth: return ()
        return (EventStateTransition('a',{'x':1},'1936-01-02'),)
    def terminal(node):
        return ({'node_id':'inner-a','score':1.0},{'node_id':'inner-b','score':2.0})
    out=engine.search(initial_state={'x':0},initial_date='1936-01-01',max_decisions=1,expander=expand,signature=sig,terminalizer=terminal)
    assert len(out.terminal_rows)==2
    assert len(out.pareto_frontier)==1
    assert out.pareto_frontier[0]['score']==2.0
    assert {x['inner_node_id'] for x in out.terminal_rows}=={'inner-a','inner-b'}
    assert all(x['event_node_id'].startswith('eventnode-') for x in out.terminal_rows)

