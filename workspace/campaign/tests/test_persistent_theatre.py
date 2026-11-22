

from dataclasses import dataclass

from hoi4_campaign_orchestrator import PersistentTheatreEngine, PERSISTENT_THEATRE_STATUS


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
    def __init__(self):
        self.battles = []

    def battle_from_dict(self, raw):
        self.battles.append(raw)
        return raw

    def simulate_stochastic(self, battle, seed, include_history=False):
        return FakeResult("Attacker wins")


def stats(speed=4.0, supply=0.5, fuel=0.0):
    return {
        "name": "unit", "soft_attack": 10.0, "hard_attack": 1.0, "defense": 20.0,
        "breakthrough": 10.0, "armor": 0.0, "piercing": 1.0, "hardness": 0.0,
        "organization": 50.0, "hp": 100.0, "width": 20.0, "manpower": 1000.0,
        "supply": supply, "fuel": fuel, "speed": speed, "ic_cost": 100.0,
    }


def two_battle_payload():
    return {
        "plan_id": "persistent",
        "runs": 1,
        "seed": 5,
        "objective_segment": "deep",
        "objective_segments": ["front", "deep"],
        "segments": [
            {"segment_id": "start", "controller": "attacker", "terrain": "Plains"},
            {"segment_id": "front", "controller": "defender", "terrain": "Plains", "objective_value": 1},
            {"segment_id": "deep", "controller": "defender", "terrain": "Plains", "objective_value": 2, "supply_hub_capacity": 1},
        ],
        "connections": [
            {"from": "start", "to": "front", "distance_km": 20, "supply_capacity": 5},
            {"from": "front", "to": "deep", "distance_km": 20, "supply_capacity": 5},
        ],
        "force_groups": [
            {"group_id": "a", "side": "attacker", "stats": stats(), "quantity": 2, "location": "start"},
            {"group_id": "d1", "side": "defender", "stats": stats(), "quantity": 1, "location": "front"},
            {"group_id": "d2", "side": "defender", "stats": stats(), "quantity": 1, "location": "deep"},
        ],
        "actions": [
            {"action_id": "front", "kind": "attack", "attacker_group_ids": ["a"], "target_segment": "front"},
            {"action_id": "move", "kind": "move", "group_ids": ["a"], "from": "front", "to": "deep"},
            {"action_id": "deep", "kind": "attack", "attacker_group_ids": ["a"], "target_segment": "deep"},
        ],
    }


def test_persistent_theatre_carries_state_between_battles():
    combat = FakeCombat()
    result = PersistentTheatreEngine(combat).evaluate_plan(two_battle_payload())
    assert result.status == PERSISTENT_THEATRE_STATUS
    assert result.objective_control_probability == 1.0
    assert result.all_objectives_control_probability == 1.0
    assert len(combat.battles) == 2
    # Second battle starts with the survivor state from the first battle.
    assert combat.battles[1]["attacker"]["modifiers"]["starting_organization"] == 0.8
    assert combat.battles[1]["attacker"]["modifiers"]["starting_strength"] == 0.9
    assert result.mean_attacker_manpower_loss == 200.0
    assert result.replacement_demand_mean["attacker_manpower"] == 200.0


def test_persistent_theatre_supply_gate_can_stop_move():
    raw = two_battle_payload()
    raw["connections"][1]["supply_capacity"] = 0.5  # two divisions demand 1.0
    result = PersistentTheatreEngine(FakeCombat()).evaluate_plan(raw)
    assert result.objective_control_probability == 0.0
    assert result.action_success_probability["move"] == 0.0
    assert result.action_success_probability["deep"] == 0.0


def test_persistent_theatre_tracks_hub_and_objective_value():
    result = PersistentTheatreEngine(FakeCombat()).evaluate_plan(two_battle_payload())
    assert result.segment_control_probability["front"] == 1.0
    assert result.segment_control_probability["deep"] == 1.0
    assert result.supply_hub_control_probability["deep"] == 1.0
    assert result.mean_objective_value_controlled == 3.0

