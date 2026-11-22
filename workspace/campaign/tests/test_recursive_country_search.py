

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256

from hoi4_campaign_orchestrator import (
    CountryPolicyBounds,
    CountryPolicyObjective,
    ExactRecursiveCountryBranchSearchEngine,
    RecursiveCountryLeafCandidate,
    SimpleCountryPolicyRequest,
    UnifiedCountryBranchCandidate,
    UnifiedCountryBranchNode,
    exact_recursive_branch_pareto,
    unified_branch_node_future_state_sha256,
)
from hoi4_campaign_orchestrator.model import canonical_json


def _request():
    return SimpleCountryPolicyRequest(
        'ENG','1936-01-01','1937-01-01',
        (CountryPolicyObjective('civ','final_civilian_factories','maximize'),),
        CountryPolicyBounds(max_focus_choices=1,max_research_schedules=1,max_law_choices=1,
                            max_construction_choices=2,max_production_choices=1,max_policies=2),
    )


def _request_fp(req):
    return 'countryrequest-'+sha256(canonical_json(req.to_dict()).encode()).hexdigest()[:24]


def _node(req, *, event='1936-04-22', decision='1936-04-23', suffix='root', menu=('civ','mil')):
    opts=[]
    for bid in menu:
        oid=f'construction:{bid}:state120'
        opts.append({'axis':'construction','option_id':oid,'payload':{'building_id':bid,'state_id':120,'quantity':1,'infrastructure_level':5},'source':'fixture','legality':'fixture'})
    return UnifiedCountryBranchNode(
        country_tag='ENG',request_fingerprint=_request_fp(req),universe_fingerprint='universe-fixture',
        baseline_fingerprint='baseline-fixture',event_date=event,decision_date=decision,decision_kind='construction',
        decision_menu=tuple(x['option_id'] for x in opts),decision_options=tuple(opts),baseline_payload={'fingerprint':'baseline-fixture'},
        strategic_country={'country_tag':'ENG','target_date':decision,'marker':suffix},
        strategic_continuation={'next_date':decision,'marker':suffix},
        research_continuation={'next_date':decision},research_tasks=(),
        macro_continuation={'as_of_date':event,'marker':suffix},
        force_continuation={'next_date':decision},sites=(),production={},focus_history=('a','b'),
        declared_research_tasks=(),declared_construction=(),prefix_batches=({'audit':suffix},),
    )


def _leaf(node, choice_id, civ):
    c=UnifiedCountryBranchCandidate(
        choice_id=choice_id,choice_payload={'building_id':choice_id},branch_node_fingerprint=node.fingerprint,
        end_date='1937-01-01',metrics=(('civ',float(civ)),),focus_history=('a','b'),research_history=(),construction_history=(),
        strategic_continuation_sha256='s'+str(civ),research_continuation_sha256='r',macro_continuation_sha256='m'+str(civ),
        force_continuation_sha256='f',future_state_sha256='future-'+str(civ),suffix_batches=(),
    )
    return c


def test_recursive_node_future_hash_ignores_audit_only_but_tracks_future_state():
    req=_request(); a=_node(req)
    raw=a.to_dict(include_fingerprint=False); raw['prefix_batches']=[{'different':'audit'}]
    b=UnifiedCountryBranchNode.from_dict(raw)
    assert unified_branch_node_future_state_sha256(a)==unified_branch_node_future_state_sha256(b)
    raw2=a.to_dict(include_fingerprint=False); raw2['strategic_continuation']['marker']='changed'
    c=UnifiedCountryBranchNode.from_dict(raw2)
    assert unified_branch_node_future_state_sha256(a)!=unified_branch_node_future_state_sha256(c)


def test_exact_recursive_pareto_uses_leaf_metrics_only_at_common_horizon():
    req=_request(); root=_node(req); n1=_node(req,event='1936-08-01',decision='1936-08-02',suffix='one')
    rows=(
        RecursiveCountryLeafCandidate(('construction:civ:state120','construction:civ:state120'),('1936-04-23','1936-08-02'),root.fingerprint,n1.fingerprint,_leaf(n1,'construction:civ:state120',12)),
        RecursiveCountryLeafCandidate(('construction:mil:state120','construction:civ:state120'),('1936-04-23','1936-08-02'),root.fingerprint,n1.fingerprint,_leaf(n1,'construction:civ:state120',15)),
    )
    frontier=exact_recursive_branch_pareto(rows,req.objectives)
    assert [x.metric_map['civ'] for x in frontier]==[15.0]


class _FakeRecursive(ExactRecursiveCountryBranchSearchEngine):
    def __init__(self):
        self.coordinator=None; self.shared=None; self.country_engine=None; self.cross=None
        self.prefix_builds=0; self.suffix_evaluations=0; self._prepared_cache={}
        self.second_node_transitions=0; self.recursive_leaf_evaluations=0

    def build_first_construction_node(self, request, **kwargs):
        self.prefix_builds += 1
        return _node(request)

    def advance_construction_choice_to_next_node(self, request, node, choice_id, **kwargs):
        self.second_node_transitions += 1
        if ':civ:' in choice_id:
            return _node(request,event='1936-08-01',decision='1936-08-02',suffix='civ-child')
        return _node(request,event='1936-07-15',decision='1936-07-16',suffix='mil-child')

    def evaluate_construction_suffix(self, request, node, choice_id, **kwargs):
        self.suffix_evaluations += 1
        # The first-level MIL child wins only after its second decision.  A search
        # that pruned first-level children before expansion could not recover this.
        base=20 if node.strategic_country['marker']=='mil-child' else 10
        bonus=2 if ':civ:' in choice_id else 0
        return _leaf(node,choice_id,base+bonus)


def test_recursive_search_expands_all_first_children_before_final_pareto():
    req=_request(); eng=_FakeRecursive()
    result=eng.search_two_construction_decisions(req,end_date='1937-01-01',max_choices=2)
    assert result.audit.shared_prefix_builds==1
    assert result.audit.first_level_branch_count==2
    assert result.audit.second_level_transition_evaluations==2
    assert result.audit.leaf_evaluations==4
    assert result.audit.declared_leaf_count==4
    assert result.audit.premature_endpoint_pruning is False
    assert len(result.leaves)==4
    assert result.recommended_path is not None
    assert ':mil:' in result.recommended_path[0]
    assert ':civ:' in result.recommended_path[1]


def test_frozen_v056_recursive_source_artifact_has_complete_two_decision_tree():
    import json
    from pathlib import Path
    raw=json.loads((Path(__file__).resolve().parents[1]/"reference"/"UK_1936_RECURSIVE_BRANCH_SEARCH_V056_VALIDATION_1.19.2.json").read_text())
    result=raw["result"]
    assert result["fingerprint"] == "recursivebranchsearch-b532d9024ad1a31c4f09908c"
    assert result["root_node"]["fingerprint"] == "unifiedbranchnode-06722995df8069fa8d421abb"
    assert result["audit"]["shared_prefix_builds"] == 1
    assert result["audit"]["first_level_branch_count"] == 3
    assert result["audit"]["second_level_transition_evaluations"] == 3
    assert result["audit"]["declared_leaf_count"] == result["audit"]["leaf_evaluations"] == 9
    assert result["audit"]["premature_endpoint_pruning"] is False
    assert len(result["second_nodes"]) == 3
    assert len(result["leaves"]) == 9
    assert len(result["frontier"]) == 4
    assert result["recommended_path"] is None


def test_v055_prefix_builder_uses_focus_depth_stable_token_not_calendar_batch_token():
    import inspect
    from hoi4_campaign_orchestrator import ExactUnifiedCountryBranchSearchEngine
    source=inspect.getsource(ExactUnifiedCountryBranchSearchEngine.build_first_construction_node)
    assert 'unified_focus_token(tuple(focus_history))' in source
    assert 'focus_token = f"b{batch:02d}"' not in source

