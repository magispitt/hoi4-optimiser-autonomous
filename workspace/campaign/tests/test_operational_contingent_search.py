

from dataclasses import dataclass
from hoi4_campaign_orchestrator.operational import (
    PersistentTheatreEngine,
    ContingentOperationalPolicySearchEngine,
    OperationalOpponentResponseGenerator,
    CONTINGENT_SEARCH_STATUS,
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
    def battle_from_dict(self, raw): return raw
    def simulate_stochastic(self, battle, seed, include_history=False): return FakeResult("Attacker wins")

def stats(speed=4.0):
    return {"name":"u","soft_attack":10.0,"hard_attack":1.0,"defense":20.0,"breakthrough":10.0,"armor":0.0,"piercing":1.0,"hardness":0.0,"organization":50.0,"hp":100.0,"width":20.0,"manpower":1000.0,"supply":0.5,"fuel":0.0,"speed":speed,"ic_cost":100.0}

def base():
    return {
        "runs":2,"seed":1,"horizon_hours":100,"objective_segment":"deep","objective_segments":["front","deep"],
        "segments":[{"segment_id":"start","controller":"attacker","terrain":"Plains"},{"segment_id":"front","controller":"defender","terrain":"Plains","objective_value":1},{"segment_id":"reserve","controller":"defender","terrain":"Plains"},{"segment_id":"deep","controller":"defender","terrain":"Plains","objective_value":5}],
        "connections":[{"from":"start","to":"front","distance_km":4,"supply_capacity":5},{"from":"reserve","to":"front","distance_km":4,"supply_capacity":5},{"from":"front","to":"deep","distance_km":4,"supply_capacity":5}],
        "force_groups":[{"group_id":"line","side":"attacker","stats":stats(),"quantity":2,"location":"start"},{"group_id":"mobile","side":"attacker","stats":stats(6),"quantity":1,"location":"start"},{"group_id":"front_def","side":"defender","stats":stats(),"quantity":1,"location":"front"},{"group_id":"reserve_def","side":"defender","stats":stats(),"quantity":1,"location":"reserve"},{"group_id":"deep_def","side":"defender","stats":stats(),"quantity":1,"location":"deep"}],
    }

def test_same_plan_can_execute_different_actions_by_observed_history():
    raw=base(); raw["include_terminal_state_distribution"]=True
    raw["actions"]=[
        {"action_id":"breach","kind":"attack","attacker_group_ids":["line"],"target_segment":"front","include_approach_movement":True,"stop_on_failure":False},
        {"action_id":"only_fast","kind":"move","group_ids":["mobile"],"from":"start","to":"front","stop_on_failure":False,"when":{"kind":"action_end_hour","action_id":"breach","operator":"le","value":11}},
        {"action_id":"only_slow","kind":"move","group_ids":["mobile"],"from":"start","to":"front","stop_on_failure":False,"when":{"kind":"action_end_hour","action_id":"breach","operator":"gt","value":11}},
    ]
    out=PersistentTheatreEngine(FakeCombat()).evaluate_plan(raw).to_dict()
    # fake battle is 10h plus 1h approach, so only_fast applies in every run.
    assert out["action_applicable_probability"]["only_fast"]==1.0
    assert out["action_applicable_probability"]["only_slow"]==0.0


def test_opponent_response_generator_discovers_adjacent_counterattack():
    raw=base(); raw["actions"]=[{"action_id":"breach","kind":"attack","attacker_group_ids":["line"],"target_segment":"front","include_approach_movement":True,"stop_on_failure":False}]; raw["include_terminal_state_distribution"]=True
    dist=PersistentTheatreEngine(FakeCombat()).evaluate_plan(raw).to_dict()["terminal_state_distribution"]
    variants=OperationalOpponentResponseGenerator(raw,{"controlled_group_ids":["reserve_def"],"allowed_target_segments":["front"]}).generate(dist,min_support=1.0)
    assert variants[0]["variant_id"]=="hold"
    assert any(v["variant_id"]=="opp-counter-reserve_def-front" for v in variants)


def test_contingent_search_exhausts_branch_product_and_opponent_variants():
    b=base()
    prefix=[{"action_id":"breach","kind":"attack","attacker_group_ids":["line"],"target_segment":"front","include_approach_movement":True,"stop_on_failure":False}]
    attack_deep={"action_id":"deep","kind":"attack","attacker_group_ids":["line"],"target_segment":"deep","include_approach_movement":True,"stop_on_failure":False,"when":{"kind":"segment_controller","segment_id":"front","operator":"eq","value":"attacker"}}
    out=ContingentOperationalPolicySearchEngine(FakeCombat()).evaluate_search({
        "search_id":"contingent-unit","base_theatre":b,"prefix_actions":prefix,
        "observation_branches":[
            {"branch_id":"fast","when":{"kind":"action_end_hour","action_id":"breach","operator":"le","value":11},"programs":[{"program_id":"halt","actions":[]},{"program_id":"push","actions":[attack_deep]}]},
            {"branch_id":"slow","when":{"kind":"action_end_hour","action_id":"breach","operator":"gt","value":11},"programs":[{"program_id":"halt","actions":[]},{"program_id":"push","actions":[attack_deep]}]},
        ],
        "opponent_response_generation":{"controlled_group_ids":["reserve_def"],"allowed_target_segments":["front"],"min_support":1.0},
        "metrics":[{"metric_id":"value","path":"mean_objective_value_controlled","sense":"maximize"},{"metric_id":"loss","path":"mean_attacker_manpower_loss","sense":"minimize"}],
    }).to_dict()
    assert out["status"]==CONTINGENT_SEARCH_STATUS
    assert out["policies_evaluated"]==4
    assert set(out["opponent_variants"])=={"hold","opp-counter-reserve_def-front"}
    assert all(len(r["variants"])==2 for r in out["all_policies"])

