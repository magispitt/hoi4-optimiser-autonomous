

from __future__ import annotations
from types import SimpleNamespace
import pytest

from hoi4_campaign_orchestrator.operational_air import (
    ContingentFighterAllocationSearchEngine,
    FighterAllocationOpponentResponseGenerator,
    OperationalAirModelError,
)


class FakeAircraft:
    def __init__(self, raw):
        self.design_id = str(raw.get('design_id','x'))
        self.ic_cost = float(raw.get('ic_cost',20.0))
        self.air_superiority = float(raw.get('air_superiority',1.0))


class FakeAirCampaignSide:
    def __init__(self, aircraft, starting_planes, **kwargs):
        self.aircraft=aircraft; self.starting_planes=starting_planes


class FakeAirCampaignScenario:
    def __init__(self, side_a, side_b, horizon_days=14, combats_per_day=3):
        self.side_a=side_a; self.side_b=side_b; self.horizon_days=horizon_days; self.combats_per_day=combats_per_day


class FakeAir:
    AirCampaignSide=FakeAirCampaignSide
    AirCampaignScenario=FakeAirCampaignScenario
    @staticmethod
    def aircraft_from_mapping(raw): return FakeAircraft(raw)
    @staticmethod
    def simulate_campaign(scenario, include_history=False):
        a=float(scenario.side_a.starting_planes); b=float(scenario.side_b.starting_planes)
        a_loss=min(a,b*0.08); b_loss=min(b,a*0.12)
        return SimpleNamespace(
            a_remaining=a-a_loss,b_remaining=b-b_loss,
            a_combat_losses=a_loss,b_combat_losses=b_loss,
            a_ic_lost=a_loss*scenario.side_a.aircraft.ic_cost,
            b_ic_lost=b_loss*scenario.side_b.aircraft.ic_cost,
            a_ic_exchange_ratio=(b_loss*scenario.side_b.aircraft.ic_cost)/(a_loss*scenario.side_a.aircraft.ic_cost) if a_loss else None,
        )


def payload():
    return {
        'search_id':'test-air',
        'friendly_aircraft':{'design_id':'a','ic_cost':20,'air_superiority':1},
        'enemy_aircraft':{'design_id':'b','ic_cost':20,'air_superiority':1},
        'friendly_total_planes':480,
        'zones':[{'zone_id':'front'},{'zone_id':'home'}],
        'observation_branches':[
            {'branch_id':'fast','weight':0.4,'priority_zone':'front'},
            {'branch_id':'slow','weight':0.6,'priority_zone':'home'},
        ],
        'allocation_generation':{'include_balanced':True,'focus_fraction':0.75},
        'opponent_response_generation':{'enemy_total_planes':500,'focus_fraction':0.72},
    }


def test_generated_allocation_universe_and_opponents():
    out=ContingentFighterAllocationSearchEngine(FakeAir()).evaluate_search(payload()).to_dict()
    assert out['policies_evaluated']==9
    assert set(out['allocation_options'])=={'balanced','focus_front','focus_home'}
    assert set(out['opponent_variants'])=={'enemy_focus_front','enemy_focus_home'}
    assert out['pareto_frontier']
    for row in out['all_policies']:
        assert set(row['branch_choices'])=={'fast','slow'}
        assert len(row['variants'])==2


def test_response_generator_preserves_total():
    rows=FighterAllocationOpponentResponseGenerator.generate(zone_ids=['a','b'],total_planes=500,focus_fraction=.72)
    assert len(rows)==2
    assert all(sum(r['allocations'].values())==500 for r in rows)
    assert rows[0]['allocations']['a']==360


def test_branch_weights_must_sum_to_one():
    p=payload(); p['observation_branches'][1]['weight']=.5
    with pytest.raises(OperationalAirModelError):
        ContingentFighterAllocationSearchEngine(FakeAir()).evaluate_search(p)

