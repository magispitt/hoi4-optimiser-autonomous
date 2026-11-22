

from dataclasses import dataclass

from hoi4_campaign_orchestrator import OperationalTheatreEngine, OPERATIONAL_STATUS


@dataclass
class FakeResult:
    outcome: str
    hours: int
    attacker_manpower_lost: float = 10.0
    defender_manpower_lost: float = 20.0
    attacker_equipment_ic_lost: float = 1.0
    defender_equipment_ic_lost: float = 2.0


class FakeCombat:
    def battle_from_dict(self, raw):
        return raw

    def simulate_stochastic(self, battle, seed, include_history=False):
        # Alternating 100/120-hour successful breaches gives deterministic tests.
        return FakeResult("Attacker wins", 100 if seed % 2 == 0 else 120)


def group(speed=4.0, supply=1.0, fuel=0.0, qty=1):
    return {"stats": {"speed": speed, "supply": supply, "fuel": fuel}, "quantity": qty}


def base_payload():
    return {
        "plan_id": "test",
        "breach_groups": [group(qty=2)],
        "exploitation_groups": [group(speed=4.0, supply=0.5, qty=2)],
        "defender_groups": [group(qty=1)],
        "terrain": "Plains",
        "max_battle_hours": 200,
        "objective_depth_km": 40.0,
        "horizon_hours": 130.0,
        "runs": 4,
        "seed": 10,
    }


def test_operational_movement_and_success():
    r = OperationalTheatreEngine(FakeCombat()).evaluate_breakthrough_corridor(base_payload())
    assert r.status == OPERATIONAL_STATUS
    assert r.exploitation_speed_kph == 4.0
    assert r.exploitation_movement_hours == 10.0
    assert r.breach_win_probability == 1.0
    assert r.objective_success_probability == 1.0
    assert r.arrival_hours_mean_on_success == 120.0


def test_operational_fast_reserve_beats_tight_horizon():
    slow = base_payload()
    slow["objective_depth_km"] = 80.0
    slow["horizon_hours"] = 135.0
    fast = dict(slow)
    fast["exploitation_groups"] = [group(speed=8.0, supply=0.5, qty=2)]
    rs = OperationalTheatreEngine(FakeCombat()).evaluate_breakthrough_corridor(slow)
    rf = OperationalTheatreEngine(FakeCombat()).evaluate_breakthrough_corridor(fast)
    assert rs.objective_success_probability == 0.5
    assert rf.objective_success_probability == 1.0


def test_operational_supply_gate_is_explicit():
    raw = base_payload()
    raw["exploitation_supply_capacity"] = 0.9
    r = OperationalTheatreEngine(FakeCombat()).evaluate_breakthrough_corridor(raw)
    assert r.exploitation_supply_demand == 1.0
    assert r.logistics_feasible is False
    assert r.objective_success_probability == 0.0


def test_operational_fuel_for_movement_is_reported():
    raw = base_payload()
    raw["exploitation_groups"] = [group(speed=4.0, supply=0.5, fuel=12.0, qty=2)]
    raw["objective_depth_km"] = 96.0
    r = OperationalTheatreEngine(FakeCombat()).evaluate_breakthrough_corridor(raw)
    assert r.exploitation_movement_hours == 24.0
    assert r.exploitation_fuel_per_day == 24.0
    assert r.exploitation_fuel_for_movement == 24.0

