

from dataclasses import dataclass

from hoi4_campaign_orchestrator.operational import (
    PersistentTheatreEngine,
    OperationalActionGenerator,
    OperationalRollingHorizonSearch,
    ACTION_SEARCH_STATUS,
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


def stats(speed=4.0, supply=0.5):
    return {
        "name":"unit","soft_attack":10.0,"hard_attack":1.0,"defense":20.0,
        "breakthrough":10.0,"armor":0.0,"piercing":1.0,"hardness":0.0,
        "organization":50.0,"hp":100.0,"width":20.0,"manpower":1000.0,
        "supply":supply,"fuel":0.0,"speed":speed,"ic_cost":100.0,
    }


def theatre():
    return {
        "runs":1,"seed":19,"horizon_hours":200.0,"objective_segment":"deep",
        "objective_segments":["front","junction","deep"],
        "segments":[
            {"segment_id":"start","controller":"attacker","terrain":"Plains"},
            {"segment_id":"front","controller":"defender","terrain":"Plains","objective_value":1},
            {"segment_id":"junction","controller":"neutral","terrain":"Plains","objective_value":2},
            {"segment_id":"reserve","controller":"defender","terrain":"Plains"},
            {"segment_id":"deep","controller":"defender","terrain":"Plains","objective_value":5},
        ],
        "connections":[
            {"from":"start","to":"front","distance_km":20,"supply_capacity":5},
            {"from":"front","to":"junction","distance_km":40,"supply_capacity":5},
            {"from":"junction","to":"deep","distance_km":30,"supply_capacity":5,"bidirectional":False},
        ],
        "force_groups":[
            {"group_id":"line","side":"attacker","stats":stats(),"quantity":2,"location":"start"},
            {"group_id":"mobile","side":"attacker","stats":stats(speed=6.0),"quantity":1,"location":"start"},
            {"group_id":"front_def","side":"defender","stats":stats(),"quantity":1,"location":"front"},
            {"group_id":"reserve_def","side":"defender","stats":stats(),"quantity":1,"location":"reserve"},
            {"group_id":"deep_def","side":"defender","stats":stats(),"quantity":1,"location":"deep"},
        ],
    }


def gen_policy():
    return {
        "controlled_group_ids":["line","mobile"],
        "group_roles":{"line":"line","mobile":"mobile"},
        "allowed_target_segments":["front","junction","deep"],
        "progress_only":True,
        "enemy_response_delay_hours":5.0,
        "auto_retreat":True,
    }


def test_terminal_state_distribution_is_optional_and_stateful():
    raw=theatre()
    raw["actions"]=[{
        "action_id":"breach","kind":"attack","attacker_group_ids":["line"],
        "target_segment":"front","include_approach_movement":True,"auto_retreat":True,
    }]
    result=PersistentTheatreEngine(FakeCombat()).evaluate_plan(raw).to_dict()
    assert "terminal_state_distribution" not in result
    raw["include_terminal_state_distribution"]=True
    result=PersistentTheatreEngine(FakeCombat()).evaluate_plan(raw).to_dict()
    dist=result["terminal_state_distribution"]
    assert len(dist)==1 and dist[0]["probability"]==1.0
    state=dist[0]["state"]
    assert state["segments"]["front"]=="attacker"
    assert state["groups"]["line"]["location"]=="front"
    assert state["groups"]["mobile"]["location"]=="start"


def test_action_generator_discovers_hold_and_commit_breach_from_state():
    base=theatre()
    dist=OperationalRollingHorizonSearch._initial_distribution(base)
    actions=OperationalActionGenerator(base,gen_policy()).generate(dist,depth=1,min_support=1.0)
    attack_sets={tuple(x.action.get("attacker_group_ids",())) for x in actions if x.action["kind"]=="attack"}
    assert ("line",) in attack_sets
    assert ("line","mobile") in attack_sets
    assert all(x.support_probability==1.0 for x in actions)


def test_rolling_search_generates_actions_and_reaches_deep_objective():
    out=OperationalRollingHorizonSearch(FakeCombat()).evaluate_search({
        "search_id":"unit-roll",
        "base_theatre":theatre(),
        "max_depth":4,
        "min_final_depth":1,
        "min_action_support":1.0,
        "action_generation":gen_policy(),
        "metrics":[
            {"metric_id":"value","path":"mean_objective_value_controlled","sense":"maximize"},
            {"metric_id":"loss","path":"mean_attacker_manpower_loss","sense":"minimize"},
        ],
    })
    assert out.status==ACTION_SEARCH_STATUS
    assert out.nodes_evaluated>0
    assert out.generated_actions>=out.nodes_evaluated
    assert any(float(x["result"]["mean_objective_value_controlled"])>=8.0 for x in out.frontier)
    assert all(x["future_signature"] for x in out.frontier)


def test_auto_retreat_marks_encircled_if_no_defender_route():
    raw=theatre()
    # Remove defender reserve connection and deep; front defender then has no
    # defender-controlled connected retreat segment when front falls.
    raw["connections"]=[raw["connections"][0]]
    raw["actions"]=[{
        "action_id":"breach","kind":"attack","attacker_group_ids":["line"],
        "target_segment":"front","include_approach_movement":True,"auto_retreat":True,
    }]
    raw["include_terminal_state_distribution"]=True
    out=PersistentTheatreEngine(FakeCombat()).evaluate_plan(raw).to_dict()
    rec=out["terminal_state_distribution"][0]["state"]["groups"]["front_def"]
    assert rec["encircled"] is True

