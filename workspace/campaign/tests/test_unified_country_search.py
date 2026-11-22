

from __future__ import annotations

from copy import deepcopy

import pytest

from hoi4_campaign_orchestrator import (
    CountryPolicyBounds,
    CountryPolicyObjective,
    ExactUnifiedCountryBranchSearchEngine,
    SimpleCountryPolicyRequest,
    UnifiedCountryBranchCandidate,
    UnifiedCountryBranchError,
    UnifiedCountryBranchNode,
    exact_unified_branch_pareto,
    unified_focus_token,
)


def _request():
    return SimpleCountryPolicyRequest(
        'ENG','1936-01-01','1936-12-31',
        (CountryPolicyObjective('civ','final_civilian_factories','maximize'),),
        CountryPolicyBounds(max_focus_choices=1,max_research_schedules=1,max_law_choices=1,
                            max_construction_choices=3,max_production_choices=1,max_policies=3),
    )


def _node():
    opts=[]
    for bid in ('industrial_complex','arms_factory','dockyard'):
        oid=f'construction:{bid}:state120'
        opts.append({'axis':'construction','option_id':oid,'payload':{'building_id':bid,'state_id':120,'quantity':1,'infrastructure_level':5},'source':'fixture','legality':'fixture'})
    return UnifiedCountryBranchNode(
        country_tag='ENG',request_fingerprint='countryrequest-fixture',universe_fingerprint='universe-fixture',
        baseline_fingerprint='baseline-fixture',event_date='1936-04-22',decision_date='1936-04-23',decision_kind='construction',
        decision_menu=tuple(x['option_id'] for x in opts),decision_options=tuple(opts),baseline_payload={'fingerprint':'baseline-fixture'},
        strategic_country={'country_tag':'ENG','target_date':'1936-04-23'},
        strategic_continuation={'next_date':'1936-04-23'},
        research_continuation={'next_date':'1936-04-23'},research_tasks=(),
        macro_continuation={'as_of_date':'1936-04-22'},
        force_continuation={'next_date':'1936-04-23'},sites=(),production={},focus_history=('a','b'),
        declared_research_tasks=(),declared_construction=(),prefix_batches=(),
    )


def _candidate(choice_id: str, civ: float):
    return UnifiedCountryBranchCandidate(
        choice_id=choice_id,choice_payload={'building_id':choice_id},branch_node_fingerprint='node',end_date='1936-08-25',
        metrics=(('civ',civ),),focus_history=('a',),research_history=(),construction_history=(),
        strategic_continuation_sha256='s',research_continuation_sha256='r',macro_continuation_sha256='m'+choice_id,
        force_continuation_sha256='f',future_state_sha256='future-'+choice_id,suffix_batches=(),
    )


def test_focus_token_depends_on_focus_depth_not_unrelated_calendar_batches():
    assert unified_focus_token(('a',)) == 'f02'
    assert unified_focus_token(('a','b')) == 'f03'
    # There is deliberately no batch/event-count input to the token contract.
    assert unified_focus_token(('a','b')) == unified_focus_token(tuple(['a','b']))


def test_branch_node_roundtrip_recomputes_identity_and_rejects_tamper():
    node=_node()
    clone=UnifiedCountryBranchNode.from_dict(node.to_dict())
    assert clone.fingerprint == node.fingerprint
    assert clone.to_dict() == node.to_dict()
    raw=node.to_dict(); raw['strategic_country']['target_date']='1936-04-24'
    with pytest.raises(UnifiedCountryBranchError, match='fingerprint mismatch'):
        UnifiedCountryBranchNode.from_dict(raw)


def test_exact_branch_pareto_uses_declared_objectives_without_weighted_score():
    req=_request()
    rows=(_candidate('civ',34),_candidate('mil',33),_candidate('dock',33))
    frontier=exact_unified_branch_pareto(rows,req.objectives)
    assert [x.choice_id for x in frontier] == ['civ']


class _FakeBranchEngine(ExactUnifiedCountryBranchSearchEngine):
    def __init__(self):
        # Avoid requiring a real coordinator for the orchestration contract test.
        self.coordinator=None; self.shared=None; self.country_engine=None; self.cross=None
        self.prefix_builds=0; self.suffix_evaluations=0; self._prepared_cache={}
        self.node=_node()

    def build_first_construction_node(self, request, *, max_focus_choices=5, max_construction_choices=3):
        self.prefix_builds += 1
        # Rebind the fixture identity to the actual request so serialization is still exact.
        raw=self.node.to_dict(include_fingerprint=False)
        from hashlib import sha256
        from hoi4_campaign_orchestrator.model import canonical_json
        raw['request_fingerprint']='countryrequest-'+sha256(canonical_json(request.to_dict()).encode()).hexdigest()[:24]
        return UnifiedCountryBranchNode.from_dict(raw)

    def evaluate_construction_suffix(self, request, node, choice_id, *, end_date='1936-09-01', **kwargs):
        self.suffix_evaluations += 1
        civ = 34.0 if 'industrial_complex' in choice_id else 33.0
        return _candidate(choice_id,civ)


def test_suffix_only_search_builds_one_production_prefix_and_matches_replay_reference():
    eng=_FakeBranchEngine(); req=_request()
    result=eng.search_first_construction_branches(req,end_date='1936-08-25',max_choices=3,prove_replay_reference=True)
    assert result.audit.shared_prefix_builds == 1
    assert result.audit.suffix_evaluations == 3
    assert result.audit.replay_reference_prefix_builds == 3
    assert result.audit.replay_reference_checked is True
    assert result.audit.replay_reference_equal is True
    assert result.audit.serialized_node_roundtrip_equal is True
    assert result.recommended_choice_id == 'construction:industrial_complex:state120'
    assert len(result.candidates) == 3



def test_frozen_v055_source_artifact_has_expected_branch_contract():
    import json
    from pathlib import Path
    raw=json.loads((Path(__file__).resolve().parents[1]/"reference"/"UK_1936_UNIFIED_BRANCH_SEARCH_V055_VALIDATION_1.19.2.json").read_text())
    result=raw["result"]
    node=UnifiedCountryBranchNode.from_dict(result["branch_node"])
    assert node.fingerprint == "unifiedbranchnode-06722995df8069fa8d421abb"
    assert result["fingerprint"] == "unifiedbranchsearch-35f232174233f239c9711c1b"
    assert result["recommended_choice_id"] == "construction:industrial_complex:state120"
    assert result["audit"]["shared_prefix_builds"] == 1
    assert result["audit"]["suffix_evaluations"] == 3
    assert [x["choice_id"] for x in result["frontier"]] == ["construction:industrial_complex:state120"]



def test_checkpoint_active_construction_materialization_preserves_order_identity_and_progress_key():
    from datetime import date
    from hoi4_campaign_orchestrator.unified_country_search import _materialize_suffix_construction

    active={
        'order_id':'active-uk-civ-1','building_id':'industrial_complex','state_id':120,
        'quantity':1,'infrastructure_level':3,'start_date':'1936-03-15',
        '_checkpoint_continue_existing':True,
    }
    declared=({'order_id':'active-uk-civ-1','building_id':'industrial_complex','state_id':120,
               'quantity':1,'infrastructure_level':3,'start_date':'1936-03-15'},)
    current, history, continued=_materialize_suffix_construction(active,date(1936,5,1),declared)
    assert continued is True
    assert current['order_id']=='active-uk-civ-1'
    assert current['start_date']=='1936-03-15'
    assert '_checkpoint_continue_existing' not in current
    assert history==list(declared)


def test_checkpoint_active_construction_materialization_fails_closed_without_owner_identity():
    from datetime import date
    from hoi4_campaign_orchestrator.unified_country_search import _materialize_suffix_construction

    with pytest.raises(UnifiedCountryBranchError, match='preserved order_id and start_date'):
        _materialize_suffix_construction(
            {'building_id':'industrial_complex','state_id':120,'_checkpoint_continue_existing':True},
            date(1936,5,1),(),
        )
