

from dataclasses import dataclass

from hoi4_campaign_orchestrator import (
    OperationalPolicySearchEngine,
    POLICY_SEARCH_STATUS,
)


@dataclass
class FakeResult:
    outcome: str
    hours: int = 10
    attacker_manpower_lost: float = 100.0
    defender_manpower_lost: float = 200.0
    attacker_equipment_ic_lost: float = 10.0
    defender_equipment_ic_lost: float = 20.0
    attacker_destroyed_divisions: float = 0.0
    defender_destroyed_divisions: float = 0.0
    attacker_all_surviving_org_fraction: float = 0.8
    defender_all_surviving_org_fraction: float = 0.4
    attacker_all_surviving_strength_fraction: float = 0.9
    defender_all_surviving_strength_fraction: float = 0.7


class FakeCombat:
    def battle_from_dict(self, raw):
        return raw
    def simulate_stochastic(self, battle, seed, include_history=False):
        return FakeResult("Attacker wins")


def stats():
    return {
        "name":"unit","soft_attack":10.0,"hard_attack":1.0,"defense":20.0,
        "breakthrough":10.0,"armor":0.0,"piercing":1.0,"hardness":0.0,
        "organization":50.0,"hp":100.0,"width":20.0,"manpower":1000.0,
        "supply":0.5,"fuel":0.0,"speed":4.0,"ic_cost":100.0,
    }


def base_theatre():
    return {
        "runs":1,"seed":9,"horizon_hours":100.0,"objective_segment":"deep",
        "objective_segments":["front","deep"],
        "segments":[
            {"segment_id":"start","controller":"attacker","terrain":"Plains"},
            {"segment_id":"front","controller":"defender","terrain":"Plains","objective_value":1},
            {"segment_id":"deep","controller":"defender","terrain":"Plains","objective_value":2},
        ],
        "connections":[
            {"from":"start","to":"front","distance_km":20,"supply_capacity":5},
            {"from":"front","to":"deep","distance_km":20,"supply_capacity":5},
        ],
        "force_groups":[
            {"group_id":"a","side":"attacker","stats":stats(),"quantity":2,"location":"start"},
            {"group_id":"d1","side":"defender","stats":stats(),"quantity":1,"location":"front"},
            {"group_id":"d2","side":"defender","stats":stats(),"quantity":1,"location":"deep"},
        ],
    }


def test_policy_search_evaluates_every_policy_and_pareto_prunes():
    push=[
        {"action_id":"front","kind":"attack","attacker_group_ids":["a"],"target_segment":"front"},
        {"action_id":"move","kind":"move","group_ids":["a"],"from":"front","to":"deep"},
        {"action_id":"deep","kind":"attack","attacker_group_ids":["a"],"target_segment":"deep"},
    ]
    halt=[{"action_id":"front","kind":"attack","attacker_group_ids":["a"],"target_segment":"front"}]
    out=OperationalPolicySearchEngine(FakeCombat()).evaluate_search({
        "search_id":"unit",
        "base_theatre":base_theatre(),
        "policies":[
            {"policy_id":"push","actions":push,"choices":{"continuation":"push"}},
            {"policy_id":"halt","actions":halt,"choices":{"continuation":"halt"}},
        ],
        "metrics":[
            {"metric_id":"value","path":"mean_objective_value_controlled","sense":"maximize"},
            {"metric_id":"loss","path":"mean_attacker_manpower_loss","sense":"minimize"},
        ],
    })
    assert out.status==POLICY_SEARCH_STATUS
    assert out.policies_evaluated==2
    # Push controls more objective value but incurs more losses; both are nondominated.
    assert set(out.frontier_policy_ids)=={"push","halt"}


def test_policy_search_hard_constraint_filters_halt():
    push=[
        {"action_id":"front","kind":"attack","attacker_group_ids":["a"],"target_segment":"front"},
        {"action_id":"move","kind":"move","group_ids":["a"],"from":"front","to":"deep"},
        {"action_id":"deep","kind":"attack","attacker_group_ids":["a"],"target_segment":"deep"},
    ]
    halt=[{"action_id":"front","kind":"attack","attacker_group_ids":["a"],"target_segment":"front"}]
    out=OperationalPolicySearchEngine(FakeCombat()).evaluate_search({
        "base_theatre":base_theatre(),
        "policies":[{"policy_id":"push","actions":push},{"policy_id":"halt","actions":halt}],
        "metrics":[{"metric_id":"loss","path":"mean_attacker_manpower_loss","sense":"minimize"}],
        "constraints":[{"constraint_id":"must_take_deep","path":"objective_control_probability","operator":"ge","value":1.0}],
    })
    assert out.feasible_policies==1
    assert out.frontier_policy_ids==("push",)
    halt_row=next(x for x in out.rows if x['policy_id']=='halt')
    assert halt_row['failed_constraints']==['must_take_deep']

