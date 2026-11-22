

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Mapping, Sequence
from itertools import combinations
import hashlib
import json
import math
import statistics

OPERATIONAL_VERSION = "0.1.0"
OPERATIONAL_STATUS = "BOUNDED_BREAKTHROUGH_CORRIDOR_MONTE_CARLO"
MOVEMENT_STATUS = "EXPLICIT_ROUTE_DISTANCE_OVER_DIVISION_SPEED_MODEL_EXECUTABLE_VALIDATION_PENDING"
LOGISTICS_STATUS = "EXPLICIT_CORRIDOR_CAPACITY_GATE_NOT_FULL_HOI4_LOGISTICS"
STATE_CARRYOVER_STATUS = "BREACH_LOSSES_REPORTED_EXPLOITATION_RESERVE_UNWORN_NO_MULTI_BATTLE_CARRYOVER"


class OperationalModelError(ValueError):
    pass


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise OperationalModelError(f"{name} must be numeric")
    value = float(value)
    if not math.isfinite(value):
        raise OperationalModelError(f"{name} must be finite")
    return value


def _nonnegative(value: Any, name: str) -> float:
    value = _finite(value, name)
    if value < 0:
        raise OperationalModelError(f"{name} must be nonnegative")
    return value


def _positive_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise OperationalModelError(f"{name} must be a positive integer")
    return value


def _percentile(values: Sequence[float], p: float) -> float:
    if not values:
        return math.nan
    xs = sorted(float(x) for x in values)
    pos = (len(xs) - 1) * p
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return xs[lo]
    f = pos - lo
    return xs[lo] * (1 - f) + xs[hi] * f


def _stats(group: Mapping[str, Any], context: str) -> Mapping[str, Any]:
    raw = group.get("stats")
    if not isinstance(raw, Mapping):
        raise OperationalModelError(f"{context}.stats must be a mapping")
    return raw


def _quantity(group: Mapping[str, Any], context: str) -> int:
    return _positive_int(group.get("quantity"), f"{context}.quantity")


def _group_sum(groups: Sequence[Mapping[str, Any]], stat_name: str) -> float:
    total = 0.0
    for i, group in enumerate(groups):
        stats = _stats(group, f"groups[{i}]")
        total += _nonnegative(stats.get(stat_name, 0.0), f"groups[{i}].stats.{stat_name}") * _quantity(group, f"groups[{i}]")
    return total


def _group_slowest_speed(groups: Sequence[Mapping[str, Any]]) -> float:
    speeds: list[float] = []
    for i, group in enumerate(groups):
        stats = _stats(group, f"groups[{i}]")
        speed = _finite(stats.get("speed", 0.0), f"groups[{i}].stats.speed")
        if speed <= 0:
            raise OperationalModelError(f"groups[{i}].stats.speed must be positive")
        speeds.append(speed)
    if not speeds:
        raise OperationalModelError("at least one exploitation group is required")
    return min(speeds)


@dataclass(frozen=True, slots=True)
class OperationalBreakthroughResult:
    status: str
    plan_id: str
    runs: int
    seed_start: int
    horizon_hours: float
    objective_depth_km: float
    breach_win_probability: float
    objective_success_probability: float
    breach_hours_mean: float
    breach_hours_median: float
    breach_hours_p05: float
    breach_hours_p95: float
    exploitation_speed_kph: float
    exploitation_movement_hours: float
    exploitation_supply_demand: float
    exploitation_fuel_per_day: float
    exploitation_fuel_for_movement: float
    logistics_feasible: bool
    arrival_hours_mean_on_success: float | None
    arrival_hours_median_on_success: float | None
    arrival_hours_p05_on_success: float | None
    arrival_hours_p95_on_success: float | None
    attacker_manpower_loss_mean: float
    attacker_equipment_ic_loss_mean: float
    defender_manpower_loss_mean: float
    defender_equipment_ic_loss_mean: float
    boundaries: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class OperationalTheatreEngine:
    """First bounded operational layer above Land Combat v2.9.

    The engine does not reproduce tactical combat.  It delegates the breach battle
    to the supplied Land Combat module, then evaluates a declared exploitation
    reserve moving along a declared route toward a declared objective.

    This first stage intentionally models one defended front segment and one
    exploitation corridor.  It is an acceptance boundary for operational value,
    not a province-by-province HOI4 simulation.
    """

    def __init__(self, land_combat_module: Any):
        if land_combat_module is None:
            raise OperationalModelError("Land Combat module is required")
        for name in ("battle_from_dict", "simulate_stochastic"):
            if not callable(getattr(land_combat_module, name, None)):
                raise OperationalModelError(f"Land Combat module lacks {name}")
        self.land = land_combat_module

    def evaluate_breakthrough_corridor(self, payload: Mapping[str, Any]) -> OperationalBreakthroughResult:
        plan_id = str(payload.get("plan_id") or "operational-plan")
        breach_groups = payload.get("breach_groups")
        exploitation_groups = payload.get("exploitation_groups")
        defender_groups = payload.get("defender_groups")
        if not isinstance(breach_groups, Sequence) or isinstance(breach_groups, (str, bytes)) or not breach_groups:
            raise OperationalModelError("breach_groups must be a non-empty sequence")
        if not isinstance(exploitation_groups, Sequence) or isinstance(exploitation_groups, (str, bytes)) or not exploitation_groups:
            raise OperationalModelError("exploitation_groups must be a non-empty sequence")
        if not isinstance(defender_groups, Sequence) or isinstance(defender_groups, (str, bytes)) or not defender_groups:
            raise OperationalModelError("defender_groups must be a non-empty sequence")

        runs = _positive_int(payload.get("runs", 32), "runs")
        seed = int(payload.get("seed", 1))
        if seed < 0:
            raise OperationalModelError("seed must be nonnegative")
        horizon = _nonnegative(payload.get("horizon_hours", 240.0), "horizon_hours")
        depth = _nonnegative(payload.get("objective_depth_km", 0.0), "objective_depth_km")
        route_factor = _finite(payload.get("route_movement_factor", 1.0), "route_movement_factor")
        if route_factor <= 0:
            raise OperationalModelError("route_movement_factor must be positive")
        terrain = str(payload.get("terrain", "Plains"))
        max_battle_hours = int(payload.get("max_battle_hours", max(1, math.ceil(horizon))))
        if max_battle_hours <= 0:
            raise OperationalModelError("max_battle_hours must be positive")

        raw_speed = _group_slowest_speed(exploitation_groups)
        exploit_speed = raw_speed * route_factor
        movement_hours = depth / exploit_speed if depth > 0 else 0.0
        supply_demand = _group_sum(exploitation_groups, "supply")
        fuel_per_day = _group_sum(exploitation_groups, "fuel")
        fuel_for_movement = fuel_per_day * movement_hours / 24.0

        supply_cap_raw = payload.get("exploitation_supply_capacity")
        fuel_cap_raw = payload.get("exploitation_fuel_available")
        supply_ok = True if supply_cap_raw is None else supply_demand <= _nonnegative(supply_cap_raw, "exploitation_supply_capacity") + 1e-12
        fuel_ok = True if fuel_cap_raw is None else fuel_for_movement <= _nonnegative(fuel_cap_raw, "exploitation_fuel_available") + 1e-12
        logistics_feasible = bool(supply_ok and fuel_ok)

        battle = {
            "attacker": {
                "name": str(payload.get("attacker_name", "Breakthrough Force")),
                "groups": [dict(x) for x in breach_groups],
            },
            "defender": {
                "name": str(payload.get("defender_name", "Defensive Belt")),
                "groups": [dict(x) for x in defender_groups],
            },
            "terrain": terrain,
            "max_hours": max_battle_hours,
        }
        for key, value in dict(payload.get("battle_overrides", {}) or {}).items():
            battle[key] = value
        parsed = self.land.battle_from_dict(battle)

        breach_hours: list[float] = []
        arrival_success: list[float] = []
        attacker_mp_losses: list[float] = []
        attacker_ic_losses: list[float] = []
        defender_mp_losses: list[float] = []
        defender_ic_losses: list[float] = []
        breach_wins = 0

        for run_seed in range(seed, seed + runs):
            result = self.land.simulate_stochastic(parsed, run_seed, include_history=False)
            hours = float(result.hours)
            breach_hours.append(hours)
            attacker_mp_losses.append(float(result.attacker_manpower_lost))
            attacker_ic_losses.append(float(result.attacker_equipment_ic_lost))
            defender_mp_losses.append(float(result.defender_manpower_lost))
            defender_ic_losses.append(float(result.defender_equipment_ic_lost))
            if str(result.outcome) == "Attacker wins":
                breach_wins += 1
                arrival = hours + movement_hours
                if logistics_feasible and arrival <= horizon + 1e-12:
                    arrival_success.append(arrival)

        def avg(xs: Sequence[float]) -> float:
            return statistics.fmean(xs) if xs else 0.0

        if arrival_success:
            arrival_mean: float | None = statistics.fmean(arrival_success)
            arrival_median: float | None = statistics.median(arrival_success)
            arrival_p05: float | None = _percentile(arrival_success, 0.05)
            arrival_p95: float | None = _percentile(arrival_success, 0.95)
        else:
            arrival_mean = arrival_median = arrival_p05 = arrival_p95 = None

        boundaries = (
            MOVEMENT_STATUS,
            LOGISTICS_STATUS,
            STATE_CARRYOVER_STATUS,
            "ONE_DEFENDED_FRONT_SEGMENT_PLUS_ONE_EXPLOITATION_CORRIDOR",
            "NO_ENEMY_OPERATIONAL_RESERVE_REACTION_OR_TERRITORIAL_CONTROL_SIMULATION",
        )
        return OperationalBreakthroughResult(
            status=OPERATIONAL_STATUS,
            plan_id=plan_id,
            runs=runs,
            seed_start=seed,
            horizon_hours=horizon,
            objective_depth_km=depth,
            breach_win_probability=breach_wins / runs,
            objective_success_probability=len(arrival_success) / runs,
            breach_hours_mean=avg(breach_hours),
            breach_hours_median=statistics.median(breach_hours),
            breach_hours_p05=_percentile(breach_hours, 0.05),
            breach_hours_p95=_percentile(breach_hours, 0.95),
            exploitation_speed_kph=exploit_speed,
            exploitation_movement_hours=movement_hours,
            exploitation_supply_demand=supply_demand,
            exploitation_fuel_per_day=fuel_per_day,
            exploitation_fuel_for_movement=fuel_for_movement,
            logistics_feasible=logistics_feasible,
            arrival_hours_mean_on_success=arrival_mean,
            arrival_hours_median_on_success=arrival_median,
            arrival_hours_p05_on_success=arrival_p05,
            arrival_hours_p95_on_success=arrival_p95,
            attacker_manpower_loss_mean=avg(attacker_mp_losses),
            attacker_equipment_ic_loss_mean=avg(attacker_ic_losses),
            defender_manpower_loss_mean=avg(defender_mp_losses),
            defender_equipment_ic_loss_mean=avg(defender_ic_losses),
            boundaries=boundaries,
        )

# ============================================================================
# v0.17 persistent multi-segment theatre layer
# ============================================================================

PERSISTENT_THEATRE_VERSION = "0.3.0"
PERSISTENT_THEATRE_STATUS = "PERSISTENT_MULTI_SEGMENT_CONTINGENT_THEATRE_MONTE_CARLO"
TERRITORIAL_STATUS = "DECLARED_SEGMENT_GRAPH_CONTROL_STATE_NOT_PROVINCE_MAP"
REINFORCEMENT_STATUS = "PRE_BATTLE_AND_RACE_ARRIVAL_TIMING_NO_MID_BATTLE_OPERATIONAL_REINFORCEMENT"
CARRYOVER_STATUS = "PER_RUN_AGGREGATE_GROUP_ORG_STRENGTH_AND_DESTROYED_DIVISION_CARRYOVER"
SUPPLY_ROUTE_STATUS = "DECLARED_EDGE_CAPACITY_AND_CAPTURED_HUB_STATE_NOT_FULL_HOI4_SUPPLY_NETWORK"
REPLACEMENT_HANDOFF_STATUS = "COMBAT_LOSSES_EMITTED_AS_FORCE_LEDGER_DEMAND_NO_INTRA_OPERATION_REPLACEMENT"


@dataclass(slots=True)
class _TheatreGroupState:
    group_id: str
    side: str
    stats: dict[str, Any]
    quantity: int
    location: str
    organization_fraction: float = 1.0
    strength_fraction: float = 1.0
    available_at: float = 0.0
    active: bool = True
    encircled: bool = False

    def clone(self) -> "_TheatreGroupState":
        return _TheatreGroupState(
            self.group_id,
            self.side,
            dict(self.stats),
            int(self.quantity),
            self.location,
            float(self.organization_fraction),
            float(self.strength_fraction),
            float(self.available_at),
            bool(self.active),
            bool(self.encircled),
        )

    @property
    def speed(self) -> float:
        value = _finite(self.stats.get("speed", 0.0), f"{self.group_id}.stats.speed")
        if value <= 0:
            raise OperationalModelError(f"{self.group_id}.stats.speed must be positive")
        return value

    @property
    def supply(self) -> float:
        return _nonnegative(self.stats.get("supply", 0.0), f"{self.group_id}.stats.supply") * self.quantity

    @property
    def fuel(self) -> float:
        return _nonnegative(self.stats.get("fuel", 0.0), f"{self.group_id}.stats.fuel") * self.quantity


@dataclass(frozen=True, slots=True)
class PersistentTheatreResult:
    status: str
    plan_id: str
    runs: int
    seed_start: int
    objective_segment: str
    objective_control_probability: float
    objective_by_horizon_probability: float
    all_objectives_control_probability: float
    mean_objective_value_controlled: float
    mean_completion_hour_on_success: float | None
    mean_attacker_manpower_loss: float
    mean_attacker_equipment_ic_loss: float
    mean_defender_manpower_loss: float
    mean_defender_equipment_ic_loss: float
    mean_surviving_attacker_divisions: float
    mean_attacker_org_fraction: float
    mean_attacker_strength_fraction: float
    segment_control_probability: dict[str, float]
    supply_hub_control_probability: dict[str, float]
    action_success_probability: dict[str, float]
    action_applicable_probability: dict[str, float]
    mean_action_end_hour: dict[str, float]
    race_attacker_first_probability: dict[str, float]
    race_defender_first_probability: dict[str, float]
    replacement_demand_mean: dict[str, float]
    boundaries: tuple[str, ...]
    terminal_state_distribution: tuple[dict[str, Any], ...] | None = None

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        if self.terminal_state_distribution is None:
            out.pop("terminal_state_distribution", None)
        return out


class PersistentTheatreEngine:
    """Bounded persistent theatre state above Land Combat v2.9.

    A theatre is a declared graph of named segments and movement connections.
    Each stochastic run carries force quantity, organization, strength,
    availability time, location, and segment control from one action to the next.

    The engine intentionally does not recreate HOI4's province AI or logistics.
    It exists to test whether operational persistence changes the value of force
    packages before a later map/logistics implementation is attempted.
    """

    def __init__(self, land_combat_module: Any):
        if land_combat_module is None:
            raise OperationalModelError("Land Combat module is required")
        for name in ("battle_from_dict", "simulate_stochastic"):
            if not callable(getattr(land_combat_module, name, None)):
                raise OperationalModelError(f"Land Combat module lacks {name}")
        self.land = land_combat_module

    @staticmethod
    def _parse_segments(raw: Any) -> dict[str, dict[str, Any]]:
        if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)) or not raw:
            raise OperationalModelError("segments must be a non-empty sequence")
        out: dict[str, dict[str, Any]] = {}
        for i, item in enumerate(raw):
            if not isinstance(item, Mapping):
                raise OperationalModelError(f"segments[{i}] must be an object")
            sid = str(item.get("segment_id", "")).strip()
            if not sid or sid in out:
                raise OperationalModelError(f"segments[{i}].segment_id must be unique and nonblank")
            controller = str(item.get("controller", "neutral"))
            if controller not in {"attacker", "defender", "neutral"}:
                raise OperationalModelError(f"segments[{i}].controller invalid")
            terrain = str(item.get("terrain", "Plains"))
            objective_value = _nonnegative(item.get("objective_value", 0.0), f"segments[{i}].objective_value")
            hub_capacity = _nonnegative(item.get("supply_hub_capacity", 0.0), f"segments[{i}].supply_hub_capacity")
            out[sid] = {
                "segment_id": sid,
                "controller": controller,
                "terrain": terrain,
                "objective_value": objective_value,
                "supply_hub_capacity": hub_capacity,
                "attacker_side_modifiers": dict(item.get("attacker_side_modifiers", {}) or {}),
                "defender_side_modifiers": dict(item.get("defender_side_modifiers", {}) or {}),
            }
        return out

    @staticmethod
    def _parse_connections(raw: Any, segments: Mapping[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
        if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
            raise OperationalModelError("connections must be a sequence")
        out: dict[tuple[str, str], dict[str, Any]] = {}
        for i, item in enumerate(raw):
            if not isinstance(item, Mapping):
                raise OperationalModelError(f"connections[{i}] must be an object")
            a = str(item.get("from", "")).strip(); b = str(item.get("to", "")).strip()
            if a not in segments or b not in segments or a == b:
                raise OperationalModelError(f"connections[{i}] references invalid segments")
            distance = _nonnegative(item.get("distance_km", 0.0), f"connections[{i}].distance_km")
            if distance <= 0:
                raise OperationalModelError(f"connections[{i}].distance_km must be positive")
            factor = _finite(item.get("movement_factor", 1.0), f"connections[{i}].movement_factor")
            if factor <= 0:
                raise OperationalModelError(f"connections[{i}].movement_factor must be positive")
            cap_raw = item.get("supply_capacity")
            cap = None if cap_raw is None else _nonnegative(cap_raw, f"connections[{i}].supply_capacity")
            rec = {
                "from": a, "to": b, "distance_km": distance, "movement_factor": factor, "supply_capacity": cap,
                "attacker_speed_multiplier": _finite(item.get("attacker_speed_multiplier", 1.0), f"connections[{i}].attacker_speed_multiplier"),
                "defender_speed_multiplier": _finite(item.get("defender_speed_multiplier", 1.0), f"connections[{i}].defender_speed_multiplier"),
            }
            if rec["attacker_speed_multiplier"] <= 0 or rec["defender_speed_multiplier"] <= 0:
                raise OperationalModelError(f"connections[{i}] side speed multipliers must be positive")
            out[(a, b)] = rec
            if bool(item.get("bidirectional", True)):
                out[(b, a)] = {**rec, "from": b, "to": a}
        return out

    @staticmethod
    def _parse_groups(raw: Any, segments: Mapping[str, Any]) -> dict[str, _TheatreGroupState]:
        if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)) or not raw:
            raise OperationalModelError("force_groups must be a non-empty sequence")
        out: dict[str, _TheatreGroupState] = {}
        for i, item in enumerate(raw):
            if not isinstance(item, Mapping):
                raise OperationalModelError(f"force_groups[{i}] must be an object")
            gid = str(item.get("group_id", "")).strip()
            if not gid or gid in out:
                raise OperationalModelError(f"force_groups[{i}].group_id must be unique and nonblank")
            side = str(item.get("side", ""))
            if side not in {"attacker", "defender"}:
                raise OperationalModelError(f"force_groups[{i}].side must be attacker or defender")
            loc = str(item.get("location", ""))
            if loc not in segments:
                raise OperationalModelError(f"force_groups[{i}].location invalid")
            stats = item.get("stats")
            if not isinstance(stats, Mapping):
                raise OperationalModelError(f"force_groups[{i}].stats must be a mapping")
            quantity = _positive_int(item.get("quantity"), f"force_groups[{i}].quantity")
            org = _finite(item.get("organization_fraction", 1.0), f"force_groups[{i}].organization_fraction")
            strength = _finite(item.get("strength_fraction", 1.0), f"force_groups[{i}].strength_fraction")
            if not 0 <= org <= 1 or not 0 <= strength <= 1:
                raise OperationalModelError("group organization/strength fractions must be in [0,1]")
            available = _nonnegative(item.get("available_at", 0.0), f"force_groups[{i}].available_at")
            out[gid] = _TheatreGroupState(gid, side, dict(stats), quantity, loc, org, strength, available, True, bool(item.get("encircled", False)))
        return out

    @staticmethod
    def _weighted_fraction(groups: Sequence[_TheatreGroupState], field: str, weight_stat: str) -> float:
        denom = 0.0; numer = 0.0
        for g in groups:
            if not g.active or g.quantity <= 0:
                continue
            w = _nonnegative(g.stats.get(weight_stat, 0.0), f"{g.group_id}.stats.{weight_stat}") * g.quantity
            denom += w; numer += w * float(getattr(g, field))
        return numer / denom if denom > 1e-12 else 0.0

    @staticmethod
    def _movement(groups: Sequence[_TheatreGroupState], connection: Mapping[str, Any], start: float, hub_bonus: float = 0.0, speed_multiplier: float = 1.0) -> tuple[float, bool, float, float]:
        if not groups:
            raise OperationalModelError("movement requires at least one active group")
        strategic_side = groups[0].side
        if any(g.side != strategic_side for g in groups):
            raise OperationalModelError("movement groups must share one strategic side")
        side_air = _finite(connection.get(f"{strategic_side}_speed_multiplier", 1.0), f"connection.{strategic_side}_speed_multiplier")
        explicit = _finite(speed_multiplier, "movement.speed_multiplier")
        if side_air <= 0 or explicit <= 0:
            raise OperationalModelError("movement speed multipliers must be positive")
        speed = min(g.speed for g in groups) * float(connection.get("movement_factor", 1.0)) * side_air * explicit
        hours = float(connection["distance_km"]) / speed
        supply = sum(g.supply for g in groups)
        fuel = sum(g.fuel for g in groups) * hours / 24.0
        cap = connection.get("supply_capacity")
        effective_cap = None if cap is None else float(cap) + float(hub_bonus)
        feasible = effective_cap is None or supply <= effective_cap + 1e-12
        departure = max([start] + [g.available_at for g in groups])
        return departure + hours, feasible, supply, fuel

    @staticmethod
    def _distribute_destroyed(groups: Sequence[_TheatreGroupState], destroyed: int) -> None:
        left = max(0, int(destroyed))
        for g in sorted(groups, key=lambda x: x.group_id):
            if left <= 0:
                break
            take = min(g.quantity, left)
            g.quantity -= take
            left -= take
            if g.quantity <= 0:
                g.quantity = 0; g.active = False; g.organization_fraction = 0.0; g.strength_fraction = 0.0

    def _battle(
        self,
        *,
        attackers: Sequence[_TheatreGroupState],
        defenders: Sequence[_TheatreGroupState],
        segment: Mapping[str, Any],
        start_hour: float,
        seed: int,
        max_hours: int,
        battle_overrides: Mapping[str, Any] | None = None,
    ) -> tuple[Any, float]:
        a = [g for g in attackers if g.active and g.quantity > 0]
        d = [g for g in defenders if g.active and g.quantity > 0]
        if not a or not d:
            raise OperationalModelError("battle requires active attackers and defenders")
        a_org = self._weighted_fraction(a, "organization_fraction", "organization")
        a_str = self._weighted_fraction(a, "strength_fraction", "hp")
        d_org = self._weighted_fraction(d, "organization_fraction", "organization")
        d_str = self._weighted_fraction(d, "strength_fraction", "hp")
        a_side = a[0].side
        d_side = d[0].side
        a_modifiers = {"starting_organization": a_org, "starting_strength": a_str}
        d_modifiers = {"starting_organization": d_org, "starting_strength": d_str}
        # Strategic-side modifier patches let an upstream Air/Land coupling layer
        # pass final Land Combat SideModifiers without duplicating combat math here.
        for key, value in dict(segment.get(f"{a_side}_side_modifiers", {}) or {}).items():
            a_modifiers[str(key)] = value
        for key, value in dict(segment.get(f"{d_side}_side_modifiers", {}) or {}).items():
            d_modifiers[str(key)] = value
        payload = {
            "attacker": {
                "name": "Operational attacker",
                "groups": [{"stats": dict(g.stats), "quantity": g.quantity} for g in a],
                "modifiers": a_modifiers,
            },
            "defender": {
                "name": "Operational defender",
                "groups": [{"stats": dict(g.stats), "quantity": g.quantity} for g in d],
                "modifiers": d_modifiers,
            },
            "terrain": str(segment.get("terrain", "Plains")),
            "max_hours": int(max_hours),
        }
        for key, value in dict(battle_overrides or {}).items():
            payload[key] = value
        result = self.land.simulate_stochastic(self.land.battle_from_dict(payload), seed, include_history=False)
        end_hour = start_hour + float(result.hours)

        # Carry the exact simulator's side-level terminal averages forward inside
        # this stochastic trajectory.  This is exact for homogeneous participating
        # groups and an explicitly aggregate approximation for heterogeneous groups.
        self._distribute_destroyed(a, int(round(float(result.attacker_destroyed_divisions))))
        self._distribute_destroyed(d, int(round(float(result.defender_destroyed_divisions))))
        for g in a:
            if g.active:
                g.organization_fraction = max(0.0, min(1.0, float(result.attacker_all_surviving_org_fraction)))
                g.strength_fraction = max(0.0, min(1.0, float(result.attacker_all_surviving_strength_fraction)))
                g.available_at = end_hour
        for g in d:
            if g.active:
                g.organization_fraction = max(0.0, min(1.0, float(result.defender_all_surviving_org_fraction)))
                g.strength_fraction = max(0.0, min(1.0, float(result.defender_all_surviving_strength_fraction)))
                g.available_at = end_hour
        return result, end_hour

    @staticmethod
    def _terminal_state_record(clock: float, segments: Mapping[str, Mapping[str, Any]], groups: Mapping[str, _TheatreGroupState]) -> dict[str, Any]:
        return {
            "clock_hour": round(float(clock), 9),
            "segments": {sid: str(seg.get("controller", "neutral")) for sid, seg in sorted(segments.items())},
            "groups": {
                gid: {
                    "side": g.side,
                    "location": g.location,
                    "quantity": int(g.quantity),
                    "organization_fraction": round(float(g.organization_fraction), 9),
                    "strength_fraction": round(float(g.strength_fraction), 9),
                    "available_at": round(float(g.available_at), 9),
                    "active": bool(g.active),
                    "encircled": bool(g.encircled),
                }
                for gid, g in sorted(groups.items())
            },
        }

    @staticmethod
    def _retreat_after_loss(
        *,
        defenders: Sequence[_TheatreGroupState],
        target: str,
        attacker_origin: str | None,
        segments: Mapping[str, Mapping[str, Any]],
        connections: Mapping[tuple[str, str], Mapping[str, Any]],
        end_hour: float,
    ) -> str | None:
        """First bounded retreat-state transition used only when explicitly requested.

        Choose a connected defender-controlled segment, preferring the shortest
        declared route and then lexical ID.  If no route exists, surviving groups
        are marked encircled in place; they are not automatically destroyed.
        """
        candidates=[]
        for (src,dst), conn in connections.items():
            if src != target or dst == attacker_origin:
                continue
            if str(segments.get(dst,{}).get("controller")) != "defender":
                continue
            candidates.append((float(conn.get("distance_km",0.0)), str(dst), conn))
        if not candidates:
            for g in defenders:
                if g.active and g.quantity>0:
                    g.encircled=True; g.available_at=max(g.available_at,end_hour)
            return None
        _,dst,conn=sorted(candidates,key=lambda x:(x[0],x[1]))[0]
        gs=[g for g in defenders if g.active and g.quantity>0]
        if not gs:
            return dst
        speed=min(g.speed for g in gs)*float(conn.get("movement_factor",1.0))
        move_hours=float(conn.get("distance_km",0.0))/speed if speed>0 else 0.0
        arrival=end_hour+move_hours
        for g in gs:
            g.location=dst; g.available_at=arrival; g.encircled=False
        return dst


    @staticmethod
    def _compare_condition(value: Any, operator: str, expected: Any, name: str) -> bool:
        op=str(operator or "eq").lower()
        if op in {"eq","=="}: return value == expected
        if op in {"ne","!="}: return value != expected
        if op in {"lt","<"}: return float(value) < float(expected)
        if op in {"le","<="}: return float(value) <= float(expected)
        if op in {"gt",">"}: return float(value) > float(expected)
        if op in {"ge",">="}: return float(value) >= float(expected)
        if op == "in": return value in expected
        if op == "not_in": return value not in expected
        raise OperationalModelError(f"unsupported condition operator {operator!r} for {name}")

    @classmethod
    def _condition_matches(cls, condition: Any, *, clock: float, segments: Mapping[str, Mapping[str, Any]], groups: Mapping[str, _TheatreGroupState], history: Mapping[str, Mapping[str, Any]]) -> bool:
        """Evaluate a small fail-closed operational observation predicate.

        Conditions are scenario/search policy, not hidden combat arithmetic.  They
        allow a later order to depend on observed theatre state from the same
        stochastic trajectory.
        """
        if condition is None: return True
        if not isinstance(condition, Mapping):
            raise OperationalModelError("action when condition must be a mapping")
        if "all" in condition:
            raw=condition["all"]
            if not isinstance(raw, Sequence) or isinstance(raw,(str,bytes)):
                raise OperationalModelError("condition all must be a sequence")
            return all(cls._condition_matches(x,clock=clock,segments=segments,groups=groups,history=history) for x in raw)
        if "any" in condition:
            raw=condition["any"]
            if not isinstance(raw, Sequence) or isinstance(raw,(str,bytes)):
                raise OperationalModelError("condition any must be a sequence")
            return any(cls._condition_matches(x,clock=clock,segments=segments,groups=groups,history=history) for x in raw)
        if "not" in condition:
            return not cls._condition_matches(condition["not"],clock=clock,segments=segments,groups=groups,history=history)
        kind=str(condition.get("kind","")).strip()
        op=str(condition.get("operator","eq"))
        expected=condition.get("value")
        if kind == "clock_hour": value=float(clock)
        elif kind == "segment_controller":
            sid=str(condition.get("segment_id", ""));
            if sid not in segments: raise OperationalModelError(f"condition references unknown segment {sid!r}")
            value=str(segments[sid].get("controller"))
        elif kind in {"group_location","group_org","group_strength","group_quantity","group_active","group_encircled","group_available_at"}:
            gid=str(condition.get("group_id", ""));
            if gid not in groups: raise OperationalModelError(f"condition references unknown group {gid!r}")
            g=groups[gid]
            value={"group_location":g.location,"group_org":g.organization_fraction,"group_strength":g.strength_fraction,"group_quantity":g.quantity,"group_active":g.active,"group_encircled":g.encircled,"group_available_at":g.available_at}[kind]
        elif kind in {"action_success","action_attempted","action_end_hour"}:
            aid=str(condition.get("action_id", "")); rec=history.get(aid)
            if rec is None:
                value=False if kind in {"action_success","action_attempted"} else math.inf
            else:
                value={"action_success":bool(rec.get("success",False)),"action_attempted":bool(rec.get("attempted",False)),"action_end_hour":float(rec.get("end_hour",math.inf))}[kind]
        else:
            raise OperationalModelError(f"unsupported operational condition kind {kind!r}")
        return cls._compare_condition(value,op,expected,kind)

    def evaluate_plan(self, payload: Mapping[str, Any]) -> PersistentTheatreResult:
        plan_id = str(payload.get("plan_id") or "persistent-theatre-plan")
        segments0 = self._parse_segments(payload.get("segments"))
        connections = self._parse_connections(payload.get("connections", ()), segments0)
        groups0 = self._parse_groups(payload.get("force_groups"), segments0)
        actions = payload.get("actions")
        if not isinstance(actions, Sequence) or isinstance(actions, (str, bytes)) or not actions:
            raise OperationalModelError("actions must be a non-empty sequence")
        runs = _positive_int(payload.get("runs", 32), "runs")
        seed_start = int(payload.get("seed", 1))
        if seed_start < 0:
            raise OperationalModelError("seed must be nonnegative")
        objective_segment = str(payload.get("objective_segment", "")).strip()
        horizon_raw = payload.get("horizon_hours")
        horizon_hours = None if horizon_raw is None else _nonnegative(horizon_raw, "horizon_hours")
        if objective_segment not in segments0:
            raise OperationalModelError("objective_segment must name a declared segment")
        objective_segments = tuple(str(x) for x in (payload.get("objective_segments") or [objective_segment]))
        for sid in objective_segments:
            if sid not in segments0:
                raise OperationalModelError(f"objective_segments contains unknown segment {sid!r}")

        segment_wins = {sid: 0 for sid in segments0}
        hub_wins = {sid: 0 for sid, s in segments0.items() if float(s.get("supply_hub_capacity", 0.0)) > 0}
        action_success = {str(a.get("action_id") or f"action-{i}"): 0 for i, a in enumerate(actions)}
        action_attempted = {k: 0 for k in action_success}
        action_end_samples: dict[str, list[float]] = {k: [] for k in action_success}
        race_ids = [str(a.get("action_id") or f"action-{i}") for i, a in enumerate(actions) if isinstance(a, Mapping) and str(a.get("kind", "")) == "race"]
        race_attacker_first = {k: 0 for k in race_ids}
        race_defender_first = {k: 0 for k in race_ids}
        completion_hours: list[float] = []
        objective_values: list[float] = []
        atk_mp: list[float] = []; atk_ic: list[float] = []; def_mp: list[float] = []; def_ic: list[float] = []
        surviving_atk: list[float] = []; atk_org: list[float] = []; atk_str: list[float] = []
        objective_successes = 0; objective_horizon_successes = 0; all_objective_successes = 0
        capture_terminal = bool(payload.get("include_terminal_state_distribution", False))
        terminal_counts: dict[str, tuple[dict[str, Any], int]] = {}

        for run_i in range(runs):
            run_seed = seed_start + run_i
            segments = {k: dict(v) for k, v in segments0.items()}
            groups = {k: v.clone() for k, v in groups0.items()}
            clock = 0.0
            objective_capture_hour: float | None = (0.0 if segments[objective_segment]["controller"] == "attacker" else None)
            run_atk_mp = run_atk_ic = run_def_mp = run_def_ic = 0.0
            history: dict[str, dict[str, Any]] = {}

            def active(ids: Sequence[str], side: str | None = None) -> list[_TheatreGroupState]:
                out = []
                for gid in ids:
                    if gid not in groups:
                        raise OperationalModelError(f"action references unknown group {gid!r}")
                    g = groups[gid]
                    if side is not None and g.side != side:
                        raise OperationalModelError(f"group {gid!r} is not {side}")
                    if g.active and g.quantity > 0:
                        out.append(g)
                return out

            for ai, raw_action in enumerate(actions):
                if not isinstance(raw_action, Mapping):
                    raise OperationalModelError(f"actions[{ai}] must be an object")
                action = dict(raw_action)
                aid = str(action.get("action_id") or f"action-{ai}")
                kind = str(action.get("kind", ""))
                success = False
                if not self._condition_matches(action.get("when"), clock=clock, segments=segments, groups=groups, history=history):
                    history[aid] = {"attempted": False, "success": False, "end_hour": clock}
                    continue
                action_attempted[aid] += 1

                if kind == "move":
                    ids = [str(x) for x in action.get("group_ids", ())]
                    gs = active(ids)
                    if gs:
                        src = str(action.get("from") or gs[0].location); dst = str(action.get("to", ""))
                        conn = connections.get((src, dst))
                        if conn is None or any(g.location != src for g in gs):
                            success = False
                        else:
                            hub_bonus = float(segments[src].get("supply_hub_capacity", 0.0)) if segments[src]["controller"] == gs[0].side else 0.0
                            arrival, feasible, _, _ = self._movement(gs, conn, clock, hub_bonus)
                            if feasible:
                                for g in gs: g.location = dst; g.available_at = arrival
                                if bool(action.get("capture_neutral_on_move", False)) and segments[dst]["controller"] == "neutral":
                                    segments[dst]["controller"] = gs[0].side
                                clock = max(clock, arrival); success = True

                elif kind == "attack":
                    ids = [str(x) for x in action.get("attacker_group_ids", ())]
                    attackers = active(ids, "attacker") if str(action.get("side", "attacker")) == "attacker" else active(ids, "defender")
                    if not attackers:
                        success = False
                    else:
                        attacking_side = attackers[0].side
                        defending_side = "defender" if attacking_side == "attacker" else "attacker"
                        target = str(action.get("target_segment", ""))
                        if target not in segments:
                            raise OperationalModelError(f"attack {aid} target_segment invalid")
                        defender_ids = action.get("defender_group_ids")
                        if defender_ids is None:
                            defenders = [g for g in groups.values() if g.active and g.side == defending_side and g.location == target and g.available_at <= max(clock, max(x.available_at for x in attackers)) + 1e-12]
                        else:
                            defenders = [g for g in active([str(x) for x in defender_ids], defending_side) if g.location == target]
                        attacker_origin = attackers[0].location
                        start = max([clock] + [g.available_at for g in attackers] + [g.available_at for g in defenders])
                        if bool(action.get("include_approach_movement", False)) and any(g.location != target for g in attackers):
                            if any(g.location != attacker_origin for g in attackers):
                                success = False
                                if bool(action.get("stop_on_failure", True)):
                                    action_end_samples[aid].append(clock)
                                    break
                                continue
                            conn = connections.get((attacker_origin, target))
                            if conn is None:
                                success = False
                                if bool(action.get("stop_on_failure", True)):
                                    action_end_samples[aid].append(clock)
                                    break
                                continue
                            hub_bonus = float(segments[attacker_origin].get("supply_hub_capacity", 0.0)) if segments[attacker_origin]["controller"] == attacking_side else 0.0
                            arrival, feasible, _, _ = self._movement(attackers, conn, start, hub_bonus)
                            if not feasible:
                                success = False
                                if bool(action.get("stop_on_failure", True)):
                                    action_end_samples[aid].append(clock)
                                    break
                                continue
                            start = max(arrival, max([g.available_at for g in defenders] or [arrival]))
                        if not defenders:
                            segments[target]["controller"] = attacking_side
                            for g in attackers: g.location = target; g.available_at = start
                            clock = max(clock, start); success = True
                        else:
                            result, end = self._battle(
                                attackers=attackers, defenders=defenders, segment=segments[target], start_hour=start,
                                seed=run_seed * 1000 + ai, max_hours=int(action.get("max_battle_hours", 480)),
                                battle_overrides=action.get("battle_overrides", {}),
                            )
                            if attacking_side == "attacker":
                                run_atk_mp += float(result.attacker_manpower_lost); run_atk_ic += float(result.attacker_equipment_ic_lost)
                                run_def_mp += float(result.defender_manpower_lost); run_def_ic += float(result.defender_equipment_ic_lost)
                            else:
                                run_def_mp += float(result.attacker_manpower_lost); run_def_ic += float(result.attacker_equipment_ic_lost)
                                run_atk_mp += float(result.defender_manpower_lost); run_atk_ic += float(result.defender_equipment_ic_lost)
                            if str(result.outcome) == "Attacker wins":
                                segments[target]["controller"] = attacking_side
                                for g in attackers:
                                    if g.active:
                                        g.location = target; g.available_at = end
                                if bool(action.get("auto_retreat", False)):
                                    self._retreat_after_loss(
                                        defenders=defenders, target=target, attacker_origin=attacker_origin,
                                        segments=segments, connections=connections, end_hour=end,
                                    )
                                success = True
                            else:
                                for g in attackers:
                                    if g.active: g.available_at = end
                            clock = max(clock, end)

                elif kind == "race":
                    target = str(action.get("target_segment", ""))
                    if target not in segments:
                        raise OperationalModelError(f"race {aid} target_segment invalid")
                    friendly = active([str(x) for x in action.get("attacker_group_ids", ())], "attacker")
                    enemy = active([str(x) for x in action.get("defender_group_ids", ())], "defender")
                    if not friendly:
                        success = False
                    else:
                        fsrc = str(action.get("attacker_from") or friendly[0].location)
                        esrc = str(action.get("defender_from") or (enemy[0].location if enemy else target))
                        fc = connections.get((fsrc, target)); ec = connections.get((esrc, target)) if enemy else None
                        if fc is None or any(g.location != fsrc for g in friendly):
                            success = False
                        else:
                            f_arr, f_ok, _, _ = self._movement(friendly, fc, clock, float(segments[fsrc].get("supply_hub_capacity", 0.0)) if segments[fsrc]["controller"] == "attacker" else 0.0)
                            delay = _nonnegative(action.get("defender_response_delay_hours", 0.0), f"{aid}.defender_response_delay_hours")
                            if enemy and ec is not None and all(g.location == esrc for g in enemy):
                                e_arr, e_ok, _, _ = self._movement(enemy, ec, clock + delay, float(segments[esrc].get("supply_hub_capacity", 0.0)) if segments[esrc]["controller"] == "defender" else 0.0)
                            else:
                                e_arr, e_ok = math.inf, True
                            if not f_ok:
                                success = False
                            elif not enemy or not e_ok:
                                for g in friendly: g.location = target; g.available_at = f_arr
                                segments[target]["controller"] = "attacker"; clock = max(clock, f_arr); success = True
                            elif f_arr < e_arr:
                                race_attacker_first[aid] += 1
                                # Attacker arrives first and becomes the defender of an enemy counterattack.
                                for g in friendly: g.location = target; g.available_at = f_arr
                                segments[target]["controller"] = "attacker"
                                for g in enemy: g.location = target; g.available_at = e_arr
                                result, end = self._battle(
                                    attackers=enemy, defenders=friendly, segment=segments[target], start_hour=e_arr,
                                    seed=run_seed * 1000 + ai, max_hours=int(action.get("max_battle_hours", 480)), battle_overrides=action.get("battle_overrides", {}),
                                )
                                run_def_mp += float(result.attacker_manpower_lost); run_def_ic += float(result.attacker_equipment_ic_lost)
                                run_atk_mp += float(result.defender_manpower_lost); run_atk_ic += float(result.defender_equipment_ic_lost)
                                if str(result.outcome) == "Attacker wins": segments[target]["controller"] = "defender"
                                success = segments[target]["controller"] == "attacker"
                                clock = max(clock, end)
                            else:
                                race_defender_first[aid] += 1
                                # Enemy reserve establishes first; friendly exploitation must attack it.
                                for g in enemy: g.location = target; g.available_at = e_arr
                                segments[target]["controller"] = "defender"
                                for g in friendly: g.location = target; g.available_at = f_arr
                                result, end = self._battle(
                                    attackers=friendly, defenders=enemy, segment=segments[target], start_hour=f_arr,
                                    seed=run_seed * 1000 + ai, max_hours=int(action.get("max_battle_hours", 480)), battle_overrides=action.get("battle_overrides", {}),
                                )
                                run_atk_mp += float(result.attacker_manpower_lost); run_atk_ic += float(result.attacker_equipment_ic_lost)
                                run_def_mp += float(result.defender_manpower_lost); run_def_ic += float(result.defender_equipment_ic_lost)
                                if str(result.outcome) == "Attacker wins": segments[target]["controller"] = "attacker"
                                success = segments[target]["controller"] == "attacker"
                                clock = max(clock, end)
                else:
                    raise OperationalModelError(f"unsupported theatre action kind {kind!r}")

                if objective_capture_hour is None and segments[objective_segment]["controller"] == "attacker":
                    objective_capture_hour = clock
                if success:
                    action_success[aid] += 1
                action_end_samples[aid].append(clock)
                history[aid] = {"attempted": True, "success": bool(success), "end_hour": float(clock)}
                if bool(action.get("stop_on_failure", True)) and not success:
                    break

            if segments[objective_segment]["controller"] == "attacker":
                objective_successes += 1
                completion_hours.append(objective_capture_hour if objective_capture_hour is not None else clock)
                if horizon_hours is None or (objective_capture_hour is not None and objective_capture_hour <= horizon_hours + 1e-12):
                    objective_horizon_successes += 1
            if all(segments[s]["controller"] == "attacker" for s in objective_segments):
                all_objective_successes += 1
            objective_values.append(sum(float(s["objective_value"]) for s in segments.values() if s["controller"] == "attacker"))
            for sid, s in segments.items():
                if s["controller"] == "attacker": segment_wins[sid] += 1
            for sid in hub_wins:
                if segments[sid]["controller"] == "attacker": hub_wins[sid] += 1
            atk_mp.append(run_atk_mp); atk_ic.append(run_atk_ic); def_mp.append(run_def_mp); def_ic.append(run_def_ic)
            friendly = [g for g in groups.values() if g.side == "attacker" and g.active and g.quantity > 0]
            surviving_atk.append(sum(g.quantity for g in friendly))
            if friendly:
                atk_org.append(self._weighted_fraction(friendly, "organization_fraction", "organization"))
                atk_str.append(self._weighted_fraction(friendly, "strength_fraction", "hp"))
            else:
                atk_org.append(0.0); atk_str.append(0.0)
            if capture_terminal:
                rec=self._terminal_state_record(clock,segments,groups)
                key=json.dumps(rec,sort_keys=True,separators=(",",":"))
                if key in terminal_counts:
                    prior,count=terminal_counts[key]; terminal_counts[key]=(prior,count+1)
                else:
                    terminal_counts[key]=(rec,1)

        avg = lambda xs: statistics.fmean(xs) if xs else 0.0
        return PersistentTheatreResult(
            status=PERSISTENT_THEATRE_STATUS,
            plan_id=plan_id,
            runs=runs,
            seed_start=seed_start,
            objective_segment=objective_segment,
            objective_control_probability=objective_successes / runs,
            objective_by_horizon_probability=objective_horizon_successes / runs,
            all_objectives_control_probability=all_objective_successes / runs,
            mean_objective_value_controlled=avg(objective_values),
            mean_completion_hour_on_success=(avg(completion_hours) if completion_hours else None),
            mean_attacker_manpower_loss=avg(atk_mp),
            mean_attacker_equipment_ic_loss=avg(atk_ic),
            mean_defender_manpower_loss=avg(def_mp),
            mean_defender_equipment_ic_loss=avg(def_ic),
            mean_surviving_attacker_divisions=avg(surviving_atk),
            mean_attacker_org_fraction=avg(atk_org),
            mean_attacker_strength_fraction=avg(atk_str),
            segment_control_probability={k: v / runs for k, v in sorted(segment_wins.items())},
            supply_hub_control_probability={k: v / runs for k, v in sorted(hub_wins.items())},
            action_success_probability={k: v / runs for k, v in action_success.items()},
            action_applicable_probability={k: v / runs for k, v in action_attempted.items()},
            mean_action_end_hour={k: avg(v) for k, v in action_end_samples.items()},
            race_attacker_first_probability={k: v / runs for k, v in race_attacker_first.items()},
            race_defender_first_probability={k: v / runs for k, v in race_defender_first.items()},
            replacement_demand_mean={
                "attacker_manpower": avg(atk_mp),
                "attacker_equipment_ic": avg(atk_ic),
                "defender_manpower": avg(def_mp),
                "defender_equipment_ic": avg(def_ic),
            },
            terminal_state_distribution=(
                tuple({"probability":count/runs,"state":rec} for rec,count in sorted(terminal_counts.values(),key=lambda x:json.dumps(x[0],sort_keys=True)))
                if capture_terminal else None
            ),
            boundaries=(
                TERRITORIAL_STATUS,
                REINFORCEMENT_STATUS,
                CARRYOVER_STATUS,
                SUPPLY_ROUTE_STATUS,
                REPLACEMENT_HANDOFF_STATUS,
                "CONDITIONAL_ACTIONS_USE_OBSERVED_SAME_TRAJECTORY_STATE_WITH_FAIL_CLOSED_PREDICATES",
                "HETEROGENEOUS_BATTLE_CARRYOVER_USES_SIDE_LEVEL_SURVIVOR_AVERAGES",
                "NO_ORG_RECOVERY_BETWEEN_ACTIONS_UNLESS_ENCODED_BY_FUTURE_EXTENSION",
            ),
        )

# ============================================================================
# v0.18 bounded operational-policy search
# ============================================================================

POLICY_SEARCH_VERSION = "0.3.0"
POLICY_SEARCH_STATUS = "BOUNDED_OPERATIONAL_POLICY_PARETO_SEARCH"
POLICY_SEARCH_BOUNDARY = "COMPLETE_WITHIN_DECLARED_OPERATIONAL_POLICY_UNIVERSE"


def _policy_path(root: Mapping[str, Any], path: str) -> Any:
    cur: Any = root
    for part in str(path).split('.'):
        if isinstance(cur, Mapping) and part in cur:
            cur = cur[part]
        else:
            raise OperationalModelError(f"policy metric/constraint path {path!r} is missing at {part!r}")
    return cur


@dataclass(frozen=True, slots=True)
class OperationalPolicyMetric:
    metric_id: str
    path: str
    sense: str
    precision: int | None = None
    null_value: float | None = None

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "OperationalPolicyMetric":
        mid = str(raw.get("metric_id", "")).strip()
        path = str(raw.get("path", "")).strip()
        sense = str(raw.get("sense", "")).strip()
        if not mid or not path or sense not in {"maximize", "minimize"}:
            raise OperationalModelError("operational policy metric requires metric_id, path, and sense maximize/minimize")
        precision_raw = raw.get("precision")
        precision = None if precision_raw is None else int(precision_raw)
        if precision is not None and precision < 0:
            raise OperationalModelError(f"policy metric {mid}.precision must be nonnegative")
        null_raw = raw.get("null_value")
        null_value = None if null_raw is None else _finite(null_raw, f"policy metric {mid}.null_value")
        return cls(mid, path, sense, precision, null_value)

    def value(self, result: Mapping[str, Any]) -> float:
        raw = _policy_path(result, self.path)
        if raw is None:
            if self.null_value is None:
                raise OperationalModelError(f"policy metric {self.metric_id} resolved to null without null_value")
            value = self.null_value
        else:
            value = _finite(raw, f"policy metric {self.metric_id}")
        return round(value, self.precision) if self.precision is not None else value

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class OperationalPolicyConstraint:
    constraint_id: str
    path: str
    operator: str
    value: float

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "OperationalPolicyConstraint":
        cid = str(raw.get("constraint_id", "")).strip()
        path = str(raw.get("path", "")).strip()
        op = str(raw.get("operator", "")).strip().lower()
        if not cid or not path or op not in {"ge", "gt", "le", "lt", "eq"}:
            raise OperationalModelError("operational policy constraint requires constraint_id, path, and operator ge/gt/le/lt/eq")
        return cls(cid, path, op, _finite(raw.get("value"), f"policy constraint {cid}.value"))

    def satisfied(self, result: Mapping[str, Any]) -> bool:
        raw = _policy_path(result, self.path)
        if raw is None:
            return False
        actual = _finite(raw, f"policy constraint {self.constraint_id}")
        if self.operator == "ge": return actual >= self.value
        if self.operator == "gt": return actual > self.value
        if self.operator == "le": return actual <= self.value
        if self.operator == "lt": return actual < self.value
        return math.isclose(actual, self.value, rel_tol=0.0, abs_tol=1e-12)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class OperationalPolicySearchResult:
    status: str
    search_id: str
    policies_evaluated: int
    feasible_policies: int
    frontier_policy_ids: tuple[str, ...]
    rows: tuple[dict[str, Any], ...]
    metrics: tuple[dict[str, Any], ...]
    constraints: tuple[dict[str, Any], ...]
    completeness: str
    boundaries: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class OperationalPolicySearchEngine:
    """Pareto-search a finite declared universe of persistent-theatre policies.

    The search layer does no combat, movement, or logistics arithmetic. Every
    complete candidate policy is passed to ``PersistentTheatreEngine``. It then
    applies declared hard constraints and Pareto dominance to the resulting
    theatre metrics. This is intentionally a bounded policy optimiser rather
    than a free-form operational AI.
    """

    def __init__(self, land_combat_module: Any):
        self.theatre = PersistentTheatreEngine(land_combat_module)

    @staticmethod
    def _dominates(a: Mapping[str, float], b: Mapping[str, float], metrics: Sequence[OperationalPolicyMetric], eps: float) -> bool:
        strict = False
        for metric in metrics:
            x = float(a[metric.metric_id]); y = float(b[metric.metric_id])
            if metric.sense == "maximize":
                if x + eps < y: return False
                if x > y + eps: strict = True
            else:
                if x - eps > y: return False
                if x < y - eps: strict = True
        return strict

    def evaluate_search(self, payload: Mapping[str, Any]) -> OperationalPolicySearchResult:
        import copy

        search_id = str(payload.get("search_id") or "operational-policy-search")
        base = payload.get("base_theatre")
        policies = payload.get("policies")
        if not isinstance(base, Mapping):
            raise OperationalModelError("operational policy search requires base_theatre mapping")
        if not isinstance(policies, Sequence) or isinstance(policies, (str, bytes)) or not policies:
            raise OperationalModelError("operational policy search requires a non-empty policies sequence")

        metrics_raw = payload.get("metrics") or (
            {"metric_id":"objective_by_horizon","path":"objective_by_horizon_probability","sense":"maximize","precision":3},
            {"metric_id":"objective_value","path":"mean_objective_value_controlled","sense":"maximize","precision":3},
            {"metric_id":"manpower_loss","path":"mean_attacker_manpower_loss","sense":"minimize","precision":1},
            {"metric_id":"equipment_ic_loss","path":"mean_attacker_equipment_ic_loss","sense":"minimize","precision":1},
        )
        metrics = tuple(OperationalPolicyMetric.from_mapping(x) for x in metrics_raw)
        if len({m.metric_id for m in metrics}) != len(metrics):
            raise OperationalModelError("operational policy metric IDs must be unique")
        constraints = tuple(OperationalPolicyConstraint.from_mapping(x) for x in (payload.get("constraints") or ()))
        if len({c.constraint_id for c in constraints}) != len(constraints):
            raise OperationalModelError("operational policy constraint IDs must be unique")
        eps = _nonnegative(payload.get("pareto_epsilon", 0.0), "pareto_epsilon")

        rows: list[dict[str, Any]] = []
        seen: set[str] = set()
        for i, raw in enumerate(policies):
            if not isinstance(raw, Mapping):
                raise OperationalModelError(f"policies[{i}] must be an object")
            pid = str(raw.get("policy_id", "")).strip()
            if not pid or pid in seen:
                raise OperationalModelError(f"policies[{i}].policy_id must be unique and nonblank")
            seen.add(pid)
            theatre_payload = copy.deepcopy(dict(base))
            overrides = raw.get("overrides", {}) or {}
            if not isinstance(overrides, Mapping):
                raise OperationalModelError(f"policy {pid}.overrides must be an object")
            for key, value in overrides.items():
                theatre_payload[str(key)] = copy.deepcopy(value)
            if raw.get("actions") is not None:
                theatre_payload["actions"] = copy.deepcopy(raw.get("actions"))
            theatre_payload["plan_id"] = pid
            result = self.theatre.evaluate_plan(theatre_payload).to_dict()
            values = {m.metric_id: m.value(result) for m in metrics}
            failed = [c.constraint_id for c in constraints if not c.satisfied(result)]
            rows.append({
                "policy_id": pid,
                "choices": dict(raw.get("choices", {}) or {}),
                "metadata": dict(raw.get("metadata", {}) or {}),
                "feasible": not failed,
                "failed_constraints": failed,
                "metrics": values,
                "result": result,
            })

        feasible = [row for row in rows if row["feasible"]]
        frontier: list[dict[str, Any]] = []
        for i, row in enumerate(feasible):
            if any(i != j and self._dominates(other["metrics"], row["metrics"], metrics, eps) for j, other in enumerate(feasible)):
                continue
            frontier.append(row)
        frontier.sort(key=lambda x: x["policy_id"])

        return OperationalPolicySearchResult(
            status=POLICY_SEARCH_STATUS,
            search_id=search_id,
            policies_evaluated=len(rows),
            feasible_policies=len(feasible),
            frontier_policy_ids=tuple(row["policy_id"] for row in frontier),
            rows=tuple(rows),
            metrics=tuple(m.to_dict() for m in metrics),
            constraints=tuple(c.to_dict() for c in constraints),
            completeness=POLICY_SEARCH_BOUNDARY,
            boundaries=(
                "Every declared complete policy is evaluated through PersistentTheatreEngine; no theatre arithmetic is approximated by the search layer.",
                "Optimality/Pareto claims are conditional on the explicit policy universe, hard constraints, theatre abstraction, metric set, and Monte Carlo seeds.",
                "The search does not yet generate arbitrary legal operational actions from state; candidate policies are caller-declared complete action sequences.",
            ),
        )

# ============================================================================
# v0.19 state-generated operational rolling-horizon search
# ============================================================================

ACTION_SEARCH_VERSION = "0.4.0"
ACTION_SEARCH_STATUS = "STATE_GENERATED_OPERATIONAL_ROLLING_HORIZON_PARETO_SEARCH"
ACTION_SEARCH_BOUNDARY = "COMPLETE_WITHIN_GENERATED_ACTIONS_AND_DECLARED_DEPTH"
ACTION_GENERATION_STATUS = "TERMINAL_STATE_ENSEMBLE_SUPPORTED_ACTION_GENERATION"
FUTURE_SIGNATURE_STATUS = "FULL_QUANTIZED_TERMINAL_STATE_DISTRIBUTION_FUTURE_OPPORTUNITY_SIGNATURE"
RETREAT_STATUS = "OPTIONAL_POST_WIN_ADJACENT_DEFENDER_CONTROLLED_RETREAT_ELSE_ENCIRCLED_STATE"


@dataclass(frozen=True, slots=True)
class GeneratedOperationalAction:
    action_id: str
    action: dict[str, Any]
    support_probability: float
    source_states: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class OperationalSearchNode:
    node_id: str
    parent_id: str | None
    depth: int
    actions: tuple[dict[str, Any], ...]
    last_action_support: float
    metrics: dict[str, float]
    result: dict[str, Any]
    future_signature: str
    feasible: bool
    failed_constraints: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class OperationalRollingSearchResult:
    status: str
    search_id: str
    max_depth: int
    nodes_evaluated: int
    nodes_by_depth: dict[int, int]
    generated_actions: int
    feasible_nodes: int
    frontier_node_ids: tuple[str, ...]
    frontier: tuple[dict[str, Any], ...]
    metrics: tuple[dict[str, Any], ...]
    constraints: tuple[dict[str, Any], ...]
    completeness: str
    boundaries: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class OperationalActionGenerator:
    """Generate bounded legal attacker actions from a terminal-state ensemble.

    This is intentionally not a free-form HOI4 AI.  The caller declares which
    groups are controlled, their operational roles, allowed targets, and action
    families.  Within those bounds, actions are derived from actual terminal
    control/location/readiness states rather than enumerated as complete plans.
    """

    def __init__(self, base_theatre: Mapping[str, Any], policy: Mapping[str, Any] | None = None):
        self.base = dict(base_theatre)
        self.policy = dict(policy or {})
        self.segments = PersistentTheatreEngine._parse_segments(self.base.get("segments"))
        self.connections = PersistentTheatreEngine._parse_connections(self.base.get("connections", ()), self.segments)
        groups = PersistentTheatreEngine._parse_groups(self.base.get("force_groups"), self.segments)
        self.group_stats = {gid: dict(g.stats) for gid, g in groups.items()}
        self.group_side = {gid: g.side for gid, g in groups.items()}
        controlled = self.policy.get("controlled_group_ids") or [gid for gid, g in groups.items() if g.side == "attacker"]
        self.controlled = tuple(str(x) for x in controlled)
        unknown = [x for x in self.controlled if x not in groups]
        if unknown:
            raise OperationalModelError(f"action generator controlled_group_ids unknown: {unknown}")
        self.roles = {str(k): str(v) for k, v in dict(self.policy.get("group_roles", {}) or {}).items()}
        self.allowed_targets = set(str(x) for x in (self.policy.get("allowed_target_segments") or self.segments.keys()))
        unknown_targets = self.allowed_targets - set(self.segments)
        if unknown_targets:
            raise OperationalModelError(f"action generator allowed targets unknown: {sorted(unknown_targets)}")
        self.progress_only = bool(self.policy.get("progress_only", True))
        self.allow_mobile_join = bool(self.policy.get("allow_mobile_join_attack", True))
        self.allow_move = bool(self.policy.get("allow_move", True))
        self.allow_attack = bool(self.policy.get("allow_attack", True))
        self.allow_race = bool(self.policy.get("allow_race", True))
        self.mobile_attack_targets = set(str(x) for x in (self.policy.get("mobile_attack_targets") or ()))
        self.include_approach = bool(self.policy.get("include_approach_movement", True))
        self.auto_retreat = bool(self.policy.get("auto_retreat", True))
        self.enemy_delay = _nonnegative(self.policy.get("enemy_response_delay_hours", 0.0), "enemy_response_delay_hours")
        self.max_battle_hours = int(self.policy.get("max_battle_hours", 480))
        if self.max_battle_hours <= 0:
            raise OperationalModelError("action generator max_battle_hours must be positive")

    @staticmethod
    def _state_records(distribution: Sequence[Mapping[str, Any]]) -> list[tuple[float, Mapping[str, Any]]]:
        out=[]
        for i, raw in enumerate(distribution):
            if not isinstance(raw, Mapping) or not isinstance(raw.get("state"), Mapping):
                raise OperationalModelError(f"terminal_state_distribution[{i}] invalid")
            p=_nonnegative(raw.get("probability",0.0), f"terminal_state_distribution[{i}].probability")
            out.append((p, raw["state"]))
        if not out:
            raise OperationalModelError("action generation requires terminal state distribution")
        total=sum(p for p,_ in out)
        if total <= 0:
            raise OperationalModelError("terminal state distribution has zero probability")
        return [(p/total,s) for p,s in out]

    def _objective_value(self, sid: str) -> float:
        return float(self.segments[sid].get("objective_value",0.0))

    def _progress_ok(self, src: str, dst: str) -> bool:
        if not self.progress_only:
            return True
        return self._objective_value(dst) > self._objective_value(src) + 1e-12

    def _connected_defender_reserves(self, target: str, state: Mapping[str, Any]) -> tuple[str, ...]:
        gstate=dict(state.get("groups",{}) or {})
        candidates=[]
        for gid, rec in gstate.items():
            if str(rec.get("side")) != "defender" or not bool(rec.get("active",False)) or bool(rec.get("encircled",False)) or int(rec.get("quantity",0))<=0:
                continue
            src=str(rec.get("location",""))
            conn=self.connections.get((src,target))
            if conn is not None:
                candidates.append((float(conn.get("distance_km",0.0)),gid))
        if not candidates:
            return ()
        best=min(x[0] for x in candidates)
        return tuple(sorted(gid for dist,gid in candidates if abs(dist-best)<=1e-12))

    def _actions_for_state(self, state: Mapping[str, Any]) -> list[dict[str, Any]]:
        seg_control={str(k):str(v) for k,v in dict(state.get("segments",{}) or {}).items()}
        gstate=dict(state.get("groups",{}) or {})
        # active controlled groups grouped by source
        by_src: dict[str,list[str]]={}
        for gid in self.controlled:
            rec=gstate.get(gid)
            if not isinstance(rec,Mapping) or not bool(rec.get("active",False)) or int(rec.get("quantity",0))<=0:
                continue
            by_src.setdefault(str(rec.get("location","")),[]).append(gid)
        actions=[]
        for src,gids in sorted(by_src.items()):
            line=sorted(g for g in gids if self.roles.get(g,"line") == "line")
            mobile=sorted(g for g in gids if self.roles.get(g,"line") == "mobile")
            for (a,b), conn in sorted(self.connections.items()):
                if a != src or b not in self.allowed_targets or not self._progress_ok(src,b):
                    continue
                ctrl=seg_control.get(b,"neutral")
                if ctrl == "attacker":
                    if self.allow_move and mobile:
                        actions.append({"kind":"move","group_ids":mobile,"from":src,"to":b,"capture_neutral_on_move":True,"stop_on_failure":True})
                    continue
                if ctrl == "defender" and self.allow_attack:
                    attack_sets=[]
                    if line:
                        attack_sets.append(tuple(line))
                        if self.allow_mobile_join and mobile:
                            attack_sets.append(tuple(line+mobile))
                    elif mobile and (not self.mobile_attack_targets or b in self.mobile_attack_targets):
                        attack_sets.append(tuple(mobile))
                    for ids in attack_sets:
                        actions.append({
                            "kind":"attack","side":"attacker","attacker_group_ids":list(ids),"target_segment":b,
                            "include_approach_movement":self.include_approach,"auto_retreat":self.auto_retreat,
                            "max_battle_hours":self.max_battle_hours,"stop_on_failure":True,
                        })
                    continue
                if ctrl == "neutral" and mobile:
                    reserves=self._connected_defender_reserves(b,state)
                    if self.allow_race and reserves:
                        actions.append({
                            "kind":"race","attacker_group_ids":mobile,"defender_group_ids":list(reserves),
                            "attacker_from":src,"target_segment":b,
                            "defender_response_delay_hours":self.enemy_delay,"max_battle_hours":self.max_battle_hours,
                            "stop_on_failure":True,
                        })
                    elif self.allow_move:
                        actions.append({"kind":"move","group_ids":mobile,"from":src,"to":b,"capture_neutral_on_move":True,"stop_on_failure":True})
        # deterministic de-duplication
        dedup={json.dumps(x,sort_keys=True,separators=(",",":")):x for x in actions}
        return [dedup[k] for k in sorted(dedup)]

    def generate(self, distribution: Sequence[Mapping[str, Any]], *, depth: int, min_support: float = 1.0, prior_actions: Sequence[Mapping[str, Any]] = ()) -> tuple[GeneratedOperationalAction, ...]:
        threshold=_finite(min_support,"min_action_support")
        if not 0 < threshold <= 1:
            raise OperationalModelError("min_action_support must be in (0,1]")
        prior_keys=set()
        for prior in prior_actions:
            x=dict(prior); x.pop("action_id",None)
            prior_keys.add(json.dumps(x,sort_keys=True,separators=(",",":")))
        support: dict[str,float]={}; states_seen: dict[str,int]={}; payloads: dict[str,dict[str,Any]]={}
        records=self._state_records(distribution)
        for probability,state in records:
            for action in self._actions_for_state(state):
                key=json.dumps(action,sort_keys=True,separators=(",",":"))
                if key in prior_keys:
                    continue
                support[key]=support.get(key,0.0)+probability
                states_seen[key]=states_seen.get(key,0)+1
                payloads[key]=action
        out=[]
        for key in sorted(payloads):
            p=support[key]
            if p + 1e-12 < threshold:
                continue
            action=dict(payloads[key])
            aid=f"auto-d{depth}-"+hashlib.sha256(key.encode()).hexdigest()[:10]
            action["action_id"]=aid
            out.append(GeneratedOperationalAction(aid,action,p,states_seen[key]))
        return tuple(out)


class OperationalRollingHorizonSearch:
    """State-generated rolling-horizon search over persistent theatre prefixes.

    Every node is fully re-evaluated through ``PersistentTheatreEngine`` using
    the common-seed Monte Carlo ensemble.  The terminal-state distribution is
    then used to generate the next legal actions.  Intermediate Pareto pruning
    is allowed only inside an identical future-opportunity signature derived
    from that entire terminal-state distribution.
    """

    def __init__(self, land_combat_module: Any):
        self.theatre=PersistentTheatreEngine(land_combat_module)

    @staticmethod
    def _initial_distribution(base: Mapping[str, Any]) -> tuple[dict[str,Any], ...]:
        segments=PersistentTheatreEngine._parse_segments(base.get("segments"))
        groups=PersistentTheatreEngine._parse_groups(base.get("force_groups"),segments)
        rec=PersistentTheatreEngine._terminal_state_record(0.0,segments,groups)
        return ({"probability":1.0,"state":rec},)

    @staticmethod
    def _future_signature(distribution: Sequence[Mapping[str, Any]], precision: int = 3) -> str:
        normalized=[]
        for raw in distribution:
            p=round(float(raw.get("probability",0.0)),precision)
            state=raw.get("state",{})
            groups={}
            for gid,g in sorted(dict(state.get("groups",{}) or {}).items()):
                groups[gid]={
                    "side":g.get("side"),"location":g.get("location"),"quantity":int(g.get("quantity",0)),
                    "organization_fraction":round(float(g.get("organization_fraction",0.0)),precision),
                    "strength_fraction":round(float(g.get("strength_fraction",0.0)),precision),
                    "available_at":round(float(g.get("available_at",0.0)),precision),
                    "active":bool(g.get("active",False)),"encircled":bool(g.get("encircled",False)),
                }
            normalized.append({"probability":p,"segments":dict(sorted(dict(state.get("segments",{}) or {}).items())),"groups":groups})
        raw=json.dumps(sorted(normalized,key=lambda x:json.dumps(x,sort_keys=True)),sort_keys=True,separators=(",",":"))
        return hashlib.sha256(raw.encode()).hexdigest()

    @staticmethod
    def _dominates(a: Mapping[str,float], b: Mapping[str,float], metrics: Sequence[OperationalPolicyMetric], eps: float) -> bool:
        return OperationalPolicySearchEngine._dominates(a,b,metrics,eps)

    def evaluate_search(self, payload: Mapping[str, Any]) -> OperationalRollingSearchResult:
        import copy
        search_id=str(payload.get("search_id") or "operational-rolling-search")
        base=payload.get("base_theatre")
        if not isinstance(base,Mapping):
            raise OperationalModelError("rolling operational search requires base_theatre")
        max_depth=_positive_int(payload.get("max_depth",5),"max_depth")
        min_depth=int(payload.get("min_final_depth",1))
        if min_depth<1 or min_depth>max_depth:
            raise OperationalModelError("min_final_depth must be within [1,max_depth]")
        min_support=_finite(payload.get("min_action_support",1.0),"min_action_support")
        if not 0<min_support<=1:
            raise OperationalModelError("min_action_support must be in (0,1]")
        eps=_nonnegative(payload.get("pareto_epsilon",0.0),"pareto_epsilon")
        sig_precision=int(payload.get("future_signature_precision",3))
        metrics_raw=payload.get("metrics") or (
            {"metric_id":"objective_by_horizon","path":"objective_by_horizon_probability","sense":"maximize","precision":3},
            {"metric_id":"objective_value","path":"mean_objective_value_controlled","sense":"maximize","precision":3},
            {"metric_id":"manpower_loss","path":"mean_attacker_manpower_loss","sense":"minimize","precision":1},
            {"metric_id":"equipment_ic_loss","path":"mean_attacker_equipment_ic_loss","sense":"minimize","precision":1},
        )
        metrics=tuple(OperationalPolicyMetric.from_mapping(x) for x in metrics_raw)
        constraints=tuple(OperationalPolicyConstraint.from_mapping(x) for x in (payload.get("constraints") or ()))
        generator=OperationalActionGenerator(base,payload.get("action_generation",{}))
        base_payload=copy.deepcopy(dict(base)); base_payload["include_terminal_state_distribution"]=True
        initial_dist=self._initial_distribution(base)

        nodes: list[OperationalSearchNode]=[]
        current=[{"node_id":"root","actions":tuple(),"distribution":initial_dist}]
        nodes_by_depth={}
        generated_actions=0
        for depth in range(1,max_depth+1):
            expanded=[]
            for parent in current:
                gens=generator.generate(parent["distribution"],depth=depth,min_support=min_support,prior_actions=parent["actions"])
                generated_actions+=len(gens)
                for ga in gens:
                    actions=tuple(list(parent["actions"])+[ga.action])
                    theatre_payload=copy.deepcopy(base_payload)
                    theatre_payload["plan_id"]=f"{search_id}|d{depth}|"+hashlib.sha256(json.dumps(actions,sort_keys=True).encode()).hexdigest()[:12]
                    theatre_payload["actions"]=[copy.deepcopy(x) for x in actions]
                    result=self.theatre.evaluate_plan(theatre_payload).to_dict()
                    dist=tuple(result.get("terminal_state_distribution") or ())
                    if not dist:
                        raise OperationalModelError("rolling search node did not return terminal_state_distribution")
                    values={m.metric_id:m.value(result) for m in metrics}
                    failed=tuple(c.constraint_id for c in constraints if not c.satisfied(result))
                    sig=self._future_signature(dist,sig_precision)
                    nid=str(theatre_payload["plan_id"])
                    node=OperationalSearchNode(nid,parent["node_id"],depth,actions,ga.support_probability,values,result,sig,not failed,failed)
                    nodes.append(node)
                    expanded.append({"node_id":nid,"actions":actions,"distribution":dist,"node":node})
            nodes_by_depth[depth]=len(expanded)
            # Future-opportunity-safe pruning: only compare nodes that have the
            # same complete terminal-state distribution signature.
            kept=[]
            by_sig: dict[str,list[dict[str,Any]]]={}
            for x in expanded:
                by_sig.setdefault(x["node"].future_signature,[]).append(x)
            for sig,items in by_sig.items():
                for i,x in enumerate(items):
                    if any(i!=j and self._dominates(y["node"].metrics,x["node"].metrics,metrics,eps) for j,y in enumerate(items)):
                        continue
                    kept.append(x)
            current=kept
            if not current:
                break

        finals=[n for n in nodes if n.depth>=min_depth and n.feasible]
        frontier=[]
        for i,n in enumerate(finals):
            if any(i!=j and self._dominates(o.metrics,n.metrics,metrics,eps) for j,o in enumerate(finals)):
                continue
            frontier.append(n)
        frontier.sort(key=lambda n:n.node_id)
        return OperationalRollingSearchResult(
            status=ACTION_SEARCH_STATUS,search_id=search_id,max_depth=max_depth,nodes_evaluated=len(nodes),
            nodes_by_depth=nodes_by_depth,generated_actions=generated_actions,feasible_nodes=len(finals),
            frontier_node_ids=tuple(n.node_id for n in frontier),frontier=tuple(n.to_dict() for n in frontier),
            metrics=tuple(m.to_dict() for m in metrics),constraints=tuple(c.to_dict() for c in constraints),
            completeness=ACTION_SEARCH_BOUNDARY,
            boundaries=(
                ACTION_GENERATION_STATUS,
                FUTURE_SIGNATURE_STATUS,
                RETREAT_STATUS,
                "Actions are generated from the full terminal-state ensemble and must meet the declared support threshold; the policy is not conditional per individual Monte Carlo trajectory.",
                "Optimality is conditional on the declared group roles, allowed targets/action families, depth, metrics, constraints, theatre abstraction, and common seeds.",
                "Intermediate Pareto pruning occurs only inside an identical quantized terminal-state-distribution signature so current-score dominance cannot erase different future opportunities.",
            ),
        )

# ============================================================================
# v0.20 contingent operational policy + bounded opponent-response search
# ============================================================================

CONTINGENT_SEARCH_VERSION = "0.1.0"
CONTINGENT_SEARCH_STATUS = "CONTINGENT_OPERATIONAL_POLICY_ROBUST_PARETO_SEARCH"
CONTINGENT_SEARCH_BOUNDARY = "COMPLETE_WITHIN_DECLARED_OBSERVATIONS_BRANCH_PROGRAMS_OPPONENT_VARIANTS_AND_METRICS"
CONDITIONAL_POLICY_STATUS = "SAME_TRAJECTORY_OBSERVATION_GUARDED_OPERATIONAL_ACTIONS"
OPPONENT_RESPONSE_STATUS = "BOUNDED_DECLARED_OPPONENT_RESPONSE_VARIANTS_WORST_CASE_AGGREGATION"


@dataclass(frozen=True, slots=True)
class ContingentOperationalPolicySearchResult:
    status: str
    search_id: str
    policies_evaluated: int
    opponent_variants: tuple[str, ...]
    feasible_policies: int
    frontier_policy_ids: tuple[str, ...]
    frontier: tuple[dict[str, Any], ...]
    all_policies: tuple[dict[str, Any], ...]
    metrics: tuple[dict[str, Any], ...]
    constraints: tuple[dict[str, Any], ...]
    completeness: str
    boundaries: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)




class OperationalOpponentResponseGenerator:
    """Generate first bounded defender responses from a post-prefix ensemble.

    v0.20 deliberately limits generated responses to HOLD plus one adjacent
    counterattack by a declared defender reserve group into an attacker-held
    allowed segment.  This is sufficient to remove the single-scripted-response
    assumption without claiming an optimizing adversary.
    """
    def __init__(self, base_theatre: Mapping[str, Any], policy: Mapping[str, Any] | None = None):
        self.base=dict(base_theatre); self.policy=dict(policy or {})
        self.segments=PersistentTheatreEngine._parse_segments(self.base.get("segments"))
        self.connections=PersistentTheatreEngine._parse_connections(self.base.get("connections",()),self.segments)
        self.controlled=tuple(str(x) for x in (self.policy.get("controlled_group_ids") or ()))
        if not self.controlled:
            groups=PersistentTheatreEngine._parse_groups(self.base.get("force_groups"),self.segments)
            self.controlled=tuple(sorted(gid for gid,g in groups.items() if g.side=="defender"))
        self.allowed=set(str(x) for x in (self.policy.get("allowed_target_segments") or self.segments.keys()))
        self.max_battle_hours=int(self.policy.get("max_battle_hours",480))
        self.auto_retreat=bool(self.policy.get("auto_retreat",True))

    def generate(self, distribution: Sequence[Mapping[str, Any]], *, min_support: float = 1.0) -> tuple[dict[str, Any], ...]:
        threshold=_finite(min_support,"opponent_min_support")
        if not 0<threshold<=1: raise OperationalModelError("opponent_min_support must be in (0,1]")
        records=OperationalActionGenerator._state_records(distribution)
        support: dict[str,float]={}; payloads: dict[str,dict[str,Any]]={}
        for probability,state in records:
            controls={str(k):str(v) for k,v in dict(state.get("segments",{}) or {}).items()}
            groups=dict(state.get("groups",{}) or {})
            for gid in self.controlled:
                g=groups.get(gid)
                if not isinstance(g,Mapping) or str(g.get("side"))!="defender" or not bool(g.get("active",False)) or bool(g.get("encircled",False)) or int(g.get("quantity",0))<=0:
                    continue
                src=str(g.get("location",""))
                for (a,b),conn in sorted(self.connections.items()):
                    if a!=src or b not in self.allowed or controls.get(b)!="attacker": continue
                    action={
                        "action_id":f"opp-counter-{gid}-{b}","kind":"attack","side":"defender",
                        "attacker_group_ids":[gid],"target_segment":b,"include_approach_movement":True,
                        "auto_retreat":self.auto_retreat,"max_battle_hours":self.max_battle_hours,"stop_on_failure":False,
                        "when":{"all":[
                            {"kind":"segment_controller","segment_id":b,"operator":"eq","value":"attacker"},
                            {"kind":"group_location","group_id":gid,"operator":"eq","value":src},
                        ]},
                    }
                    key=json.dumps(action,sort_keys=True,separators=(",",":")); support[key]=support.get(key,0.0)+probability; payloads[key]=action
        variants=[{"variant_id":"hold","actions":[]}]
        for key in sorted(payloads):
            if support[key]+1e-12<threshold: continue
            action=payloads[key]
            variants.append({"variant_id":str(action["action_id"]),"actions":[action],"support_probability":support[key]})
        return tuple(variants)


class ContingentOperationalPolicySearchEngine:
    """Search one bounded contingent decision layer against opponent variants.

    A policy is a common prefix followed by mutually exclusive observation
    branches.  Each branch selects one declared program.  Program actions are
    automatically guarded by the branch observation, so different Monte Carlo
    trajectories from the *same policy* can execute different later orders.

    Opponent variants are explicit bounded response scenarios.  Every attacker
    policy is evaluated against every variant; maximize metrics use the worst
    (minimum) variant value and minimize metrics use the worst (maximum) value.
    No game arithmetic is duplicated here.
    """

    def __init__(self, land_combat_module: Any):
        self.theatre = PersistentTheatreEngine(land_combat_module)

    @staticmethod
    def _guard(action: Mapping[str, Any], condition: Mapping[str, Any], suffix: str) -> dict[str, Any]:
        out = dict(action)
        existing = out.get("when")
        out["when"] = {"all": [condition, existing]} if existing is not None else dict(condition)
        aid = str(out.get("action_id") or out.get("kind") or "action")
        out["action_id"] = f"{aid}|{suffix}"
        # A branch-inapplicable action is skipped by the theatre engine.  If the
        # branch applies but the action fails, the declared stop rule still owns
        # the within-trajectory continuation.
        return out

    @staticmethod
    def _robust_metric(values: Sequence[float], sense: str) -> float:
        if not values:
            raise OperationalModelError("robust contingent metric has no variant values")
        return min(values) if sense == "maximize" else max(values)

    def evaluate_search(self, payload: Mapping[str, Any]) -> ContingentOperationalPolicySearchResult:
        from itertools import product
        import copy

        search_id = str(payload.get("search_id") or "contingent-operational-search")
        base = payload.get("base_theatre")
        if not isinstance(base, Mapping):
            raise OperationalModelError("contingent search requires base_theatre")
        prefix = payload.get("prefix_actions") or ()
        if not isinstance(prefix, Sequence) or isinstance(prefix, (str, bytes)):
            raise OperationalModelError("prefix_actions must be a sequence")
        branches = payload.get("observation_branches")
        if not isinstance(branches, Sequence) or isinstance(branches, (str, bytes)) or not branches:
            raise OperationalModelError("observation_branches must be a non-empty sequence")
        metrics = tuple(OperationalPolicyMetric.from_mapping(x) for x in (payload.get("metrics") or ()))
        if not metrics:
            raise OperationalModelError("contingent search requires metrics")
        constraints = tuple(OperationalPolicyConstraint.from_mapping(x) for x in (payload.get("constraints") or ()))
        variants_raw = payload.get("opponent_variants")
        if variants_raw is None and payload.get("opponent_response_generation") is not None:
            prefix_payload=copy.deepcopy(dict(base))
            prefix_payload["plan_id"]=f"{search_id}|opponent-generation-prefix"
            prefix_payload["actions"]=[copy.deepcopy(x) for x in prefix]
            prefix_payload["include_terminal_state_distribution"]=True
            prefix_result=self.theatre.evaluate_plan(prefix_payload).to_dict()
            distribution=tuple(prefix_result.get("terminal_state_distribution") or ())
            variants_raw=OperationalOpponentResponseGenerator(base,payload.get("opponent_response_generation") or {}).generate(
                distribution,min_support=float((payload.get("opponent_response_generation") or {}).get("min_support",1.0))
            )
        if variants_raw is None:
            variants_raw=({"variant_id": "baseline", "actions": []},)
        if not isinstance(variants_raw, Sequence) or isinstance(variants_raw, (str, bytes)) or not variants_raw:
            raise OperationalModelError("opponent_variants must be a non-empty sequence")
        variants=[]
        for i, raw in enumerate(variants_raw):
            if not isinstance(raw, Mapping):
                raise OperationalModelError(f"opponent_variants[{i}] must be an object")
            vid=str(raw.get("variant_id") or f"variant-{i}")
            acts=raw.get("actions") or ()
            if not isinstance(acts, Sequence) or isinstance(acts,(str,bytes)):
                raise OperationalModelError(f"opponent_variants[{i}].actions must be a sequence")
            variants.append((vid, tuple(dict(x) for x in acts)))

        branch_specs=[]
        for bi, raw in enumerate(branches):
            if not isinstance(raw, Mapping):
                raise OperationalModelError(f"observation_branches[{bi}] must be an object")
            bid=str(raw.get("branch_id") or f"branch-{bi}")
            when=raw.get("when")
            if not isinstance(when, Mapping):
                raise OperationalModelError(f"observation branch {bid!r} requires when predicate")
            programs=raw.get("programs")
            if not isinstance(programs, Sequence) or isinstance(programs,(str,bytes)) or not programs:
                raise OperationalModelError(f"observation branch {bid!r} requires programs")
            opts=[]
            for pi, prog in enumerate(programs):
                if not isinstance(prog, Mapping):
                    raise OperationalModelError(f"branch {bid!r} program[{pi}] must be an object")
                pid=str(prog.get("program_id") or f"program-{pi}")
                acts=prog.get("actions") or ()
                if not isinstance(acts, Sequence) or isinstance(acts,(str,bytes)):
                    raise OperationalModelError(f"branch {bid!r} program {pid!r} actions must be a sequence")
                opts.append((pid, tuple(dict(x) for x in acts)))
            branch_specs.append((bid, dict(when), tuple(opts)))

        rows=[]
        for combo in product(*[spec[2] for spec in branch_specs]):
            choice_ids=[f"{branch_specs[i][0]}={combo[i][0]}" for i in range(len(combo))]
            policy_id="|".join(choice_ids)
            guarded=[]
            for i,(program_id, acts) in enumerate(combo):
                bid, when, _ = branch_specs[i]
                for ai, action in enumerate(acts):
                    guarded.append(self._guard(action, when, f"{bid}:{program_id}:{ai}"))
            variant_rows=[]
            variant_failed=[]
            for vid, opponent_actions in variants:
                theatre_payload=copy.deepcopy(dict(base))
                theatre_payload["plan_id"]=f"{search_id}|{policy_id}|{vid}"
                theatre_payload["actions"]=[copy.deepcopy(x) for x in prefix] + [copy.deepcopy(x) for x in opponent_actions] + [copy.deepcopy(x) for x in guarded]
                result=self.theatre.evaluate_plan(theatre_payload).to_dict()
                values={m.metric_id:m.value(result) for m in metrics}
                failed=[c.constraint_id for c in constraints if not c.satisfied(result)]
                variant_rows.append({"variant_id":vid,"metrics":values,"failed_constraints":failed,"result":result})
                variant_failed.extend(failed)
            robust={m.metric_id:self._robust_metric([float(v["metrics"][m.metric_id]) for v in variant_rows],m.sense) for m in metrics}
            rows.append({
                "policy_id":policy_id,
                "branch_choices":{branch_specs[i][0]:combo[i][0] for i in range(len(combo))},
                "feasible":not variant_failed,
                "failed_constraints":sorted(set(variant_failed)),
                "robust_metrics":robust,
                "variants":variant_rows,
                "conditional_actions":guarded,
            })

        feasible=[r for r in rows if r["feasible"]]
        eps=_nonnegative(payload.get("pareto_epsilon",0.0),"pareto_epsilon")
        frontier=[]
        for i,row in enumerate(feasible):
            if any(i!=j and OperationalPolicySearchEngine._dominates(other["robust_metrics"],row["robust_metrics"],metrics,eps) for j,other in enumerate(feasible)):
                continue
            frontier.append(row)
        frontier.sort(key=lambda x:x["policy_id"])
        return ContingentOperationalPolicySearchResult(
            status=CONTINGENT_SEARCH_STATUS,
            search_id=search_id,
            policies_evaluated=len(rows),
            opponent_variants=tuple(v[0] for v in variants),
            feasible_policies=len(feasible),
            frontier_policy_ids=tuple(x["policy_id"] for x in frontier),
            frontier=tuple(frontier),
            all_policies=tuple(rows),
            metrics=tuple(m.to_dict() for m in metrics),
            constraints=tuple(c.to_dict() for c in constraints),
            completeness=CONTINGENT_SEARCH_BOUNDARY,
            boundaries=(
                CONDITIONAL_POLICY_STATUS,
                OPPONENT_RESPONSE_STATUS,
                "Observation branches and their candidate programs are declared; the search exhaustively evaluates their Cartesian product but does not yet synthesize arbitrary condition predicates or branch programs.",
                "Opponent responses are bounded declared variants, not an optimizing adversary; robust metrics use the worst variant for each metric independently.",
                "Conditional actions are evaluated inside each stochastic trajectory by PersistentTheatreEngine; no average terminal state is substituted for branch selection.",
            ),
        )

