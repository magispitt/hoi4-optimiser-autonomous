

from __future__ import annotations

from dataclasses import dataclass, asdict
from itertools import product
from typing import Any, Mapping, Sequence
import math

FIGHTER_ALLOCATION_VERSION = "0.1.0"
FIGHTER_ALLOCATION_STATUS = "CONTINGENT_MULTI_ZONE_FIGHTER_ALLOCATION_EXPECTED_VALUE"
FIGHTER_ALLOCATION_BOUNDARY = "AIR_COMBAT_V2_4_ONLY_NO_LAND_AIR_EFFECT_COUPLING"
FIGHTER_OPPONENT_STATUS = "BOUNDED_ZONE_FOCUS_RESPONSE_GENERATOR_NOT_OPTIMIZING_ADVERSARY"
AIR_BRANCH_STATUS = "GROUND_OBSERVATION_BRANCH_WEIGHTS_AS_EXPLICIT_INPUTS"


class OperationalAirModelError(ValueError):
    pass


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise OperationalAirModelError(f"{name} must be numeric")
    out = float(value)
    if not math.isfinite(out):
        raise OperationalAirModelError(f"{name} must be finite")
    return out


def _fraction(value: Any, name: str) -> float:
    out = _finite(value, name)
    if not 0.0 <= out <= 1.0:
        raise OperationalAirModelError(f"{name} must be between 0 and 1")
    return out


def _whole_nonnegative(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise OperationalAirModelError(f"{name} must be a nonnegative integer")
    return value


def _allocation(total: int, zone_ids: Sequence[str], focus_zone: str | None, focus_fraction: float) -> dict[str, int]:
    if not zone_ids:
        raise OperationalAirModelError("at least one air zone is required")
    if len(zone_ids) == 1:
        return {zone_ids[0]: total}
    if focus_zone is None:
        base = total // len(zone_ids)
        out = {z: base for z in zone_ids}
        for z in zone_ids[: total - base * len(zone_ids)]:
            out[z] += 1
        return out
    if focus_zone not in zone_ids:
        raise OperationalAirModelError(f"unknown focus zone {focus_zone!r}")
    focused = int(round(total * focus_fraction))
    focused = max(0, min(total, focused))
    remainder = total - focused
    others = [z for z in zone_ids if z != focus_zone]
    base = remainder // len(others)
    out = {z: base for z in others}
    for z in others[: remainder - base * len(others)]:
        out[z] += 1
    out[focus_zone] = focused
    return {z: out[z] for z in zone_ids}


def _dominates(a: Mapping[str, Any], b: Mapping[str, Any]) -> bool:
    # Default fighter-allocation Pareto semantics. These are reporting/search
    # objectives only; no HOI4 combat arithmetic lives here.
    senses = {
        "priority_air_balance": "maximize",
        "enemy_air_ic_lost": "maximize",
        "friendly_air_ic_lost": "minimize",
    }
    strict = False
    for key, sense in senses.items():
        x = float(a[key]); y = float(b[key])
        if sense == "maximize":
            if x < y - 1e-12:
                return False
            strict = strict or x > y + 1e-12
        else:
            if x > y + 1e-12:
                return False
            strict = strict or x < y - 1e-12
    return strict


@dataclass(frozen=True, slots=True)
class FighterAllocationSearchResult:
    status: str
    search_id: str
    policies_evaluated: int
    opponent_variants: tuple[str, ...]
    allocation_options: tuple[str, ...]
    all_policies: tuple[dict[str, Any], ...]
    pareto_frontier: tuple[dict[str, Any], ...]
    boundaries: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class FighterAllocationOpponentResponseGenerator:
    """Generate a small bounded set of enemy fighter-allocation responses.

    The generator intentionally does not model HOI4 AI.  It creates one focus
    response per declared zone from a finite enemy aircraft pool, so robust
    allocation can be tested without hand-authoring every response row.
    """

    @staticmethod
    def generate(*, zone_ids: Sequence[str], total_planes: int, focus_fraction: float) -> tuple[dict[str, Any], ...]:
        total_planes = _whole_nonnegative(total_planes, "enemy_total_planes")
        focus_fraction = _fraction(focus_fraction, "enemy_focus_fraction")
        if len(zone_ids) < 2:
            return ({"variant_id": "enemy_all", "allocations": _allocation(total_planes, zone_ids, zone_ids[0], 1.0)},)
        rows = []
        for zone in zone_ids:
            rows.append({
                "variant_id": f"enemy_focus_{zone}",
                "allocations": _allocation(total_planes, zone_ids, zone, focus_fraction),
            })
        return tuple(rows)


class ContingentFighterAllocationSearchEngine:
    """Bounded multi-zone fighter allocation conditional on ground observations.

    Ground outcomes are represented only by explicit branch weights supplied by
    the caller.  Air Combat v2.7 owns every fighter-combat/campaign equation.
    This layer allocates a finite aircraft pool, dispatches each zone to Air
    Combat, aggregates branch-weighted results, and robustly compares generated
    enemy allocation variants.

    It deliberately does *not* convert air outcomes into Land combat modifiers.
    """

    def __init__(self, air_combat_module: Any):
        if air_combat_module is None:
            raise OperationalAirModelError("Air Combat v2.7 module is required")
        for name in ("aircraft_from_mapping", "AirCampaignSide", "AirCampaignScenario", "simulate_campaign"):
            if not hasattr(air_combat_module, name):
                raise OperationalAirModelError(f"Air Combat module lacks {name}")
        self.air = air_combat_module

    def evaluate_search(self, payload: Mapping[str, Any]) -> FighterAllocationSearchResult:
        search_id = str(payload.get("search_id") or "fighter-allocation-search")
        zones_raw = payload.get("zones")
        if not isinstance(zones_raw, Sequence) or isinstance(zones_raw, (str, bytes)) or not zones_raw:
            raise OperationalAirModelError("zones must be a non-empty sequence")
        zones: list[dict[str, Any]] = []
        zone_ids: list[str] = []
        for i, raw in enumerate(zones_raw):
            if not isinstance(raw, Mapping):
                raise OperationalAirModelError(f"zones[{i}] must be an object")
            zid = str(raw.get("zone_id") or "").strip()
            if not zid or zid in zone_ids:
                raise OperationalAirModelError("zone_id values must be unique and nonblank")
            zone_ids.append(zid)
            zones.append({
                "zone_id": zid,
                "horizon_days": int(raw.get("horizon_days", 14)),
                "combats_per_day": int(raw.get("combats_per_day", 3)),
                "mission_efficiency_a": _fraction(raw.get("mission_efficiency_a", 1.0), f"zones[{i}].mission_efficiency_a"),
                "mission_efficiency_b": _fraction(raw.get("mission_efficiency_b", 1.0), f"zones[{i}].mission_efficiency_b"),
                "detection_a": _fraction(raw.get("detection_a", 1.0), f"zones[{i}].detection_a"),
                "detection_b": _fraction(raw.get("detection_b", 1.0), f"zones[{i}].detection_b"),
            })
        friendly_raw = payload.get("friendly_aircraft")
        enemy_raw = payload.get("enemy_aircraft")
        if not isinstance(friendly_raw, Mapping) or not isinstance(enemy_raw, Mapping):
            raise OperationalAirModelError("friendly_aircraft and enemy_aircraft are required")
        friendly = self.air.aircraft_from_mapping(dict(friendly_raw))
        enemy = self.air.aircraft_from_mapping(dict(enemy_raw))
        friendly_total = _whole_nonnegative(payload.get("friendly_total_planes"), "friendly_total_planes")

        branches_raw = payload.get("observation_branches")
        if not isinstance(branches_raw, Sequence) or isinstance(branches_raw, (str, bytes)) or not branches_raw:
            raise OperationalAirModelError("observation_branches must be a non-empty sequence")
        branches: list[dict[str, Any]] = []
        weight_sum = 0.0
        for i, raw in enumerate(branches_raw):
            if not isinstance(raw, Mapping):
                raise OperationalAirModelError(f"observation_branches[{i}] must be an object")
            bid = str(raw.get("branch_id") or "").strip()
            weight = _fraction(raw.get("weight"), f"observation_branches[{i}].weight")
            priority = str(raw.get("priority_zone") or "").strip()
            if not bid or priority not in zone_ids:
                raise OperationalAirModelError(f"invalid branch {bid!r} priority_zone {priority!r}")
            branches.append({"branch_id": bid, "weight": weight, "priority_zone": priority})
            weight_sum += weight
        if abs(weight_sum - 1.0) > 1e-9:
            raise OperationalAirModelError(f"branch weights must sum to 1.0, got {weight_sum}")

        gen = payload.get("allocation_generation") or {}
        if not isinstance(gen, Mapping):
            raise OperationalAirModelError("allocation_generation must be an object")
        focus_fraction = _fraction(gen.get("focus_fraction", 0.75), "allocation_generation.focus_fraction")
        options: dict[str, dict[str, int]] = {}
        if bool(gen.get("include_balanced", True)):
            options["balanced"] = _allocation(friendly_total, zone_ids, None, focus_fraction)
        for zone in zone_ids:
            options[f"focus_{zone}"] = _allocation(friendly_total, zone_ids, zone, focus_fraction)
        if not options:
            raise OperationalAirModelError("no friendly allocation options generated")

        variants_raw = payload.get("opponent_variants")
        if variants_raw is None:
            opp_gen = payload.get("opponent_response_generation") or {}
            if not isinstance(opp_gen, Mapping):
                raise OperationalAirModelError("opponent_response_generation must be an object")
            variants_raw = FighterAllocationOpponentResponseGenerator.generate(
                zone_ids=zone_ids,
                total_planes=_whole_nonnegative(opp_gen.get("enemy_total_planes"), "enemy_total_planes"),
                focus_fraction=_fraction(opp_gen.get("focus_fraction", 0.72), "enemy_focus_fraction"),
            )
        if not isinstance(variants_raw, Sequence) or isinstance(variants_raw, (str, bytes)) or not variants_raw:
            raise OperationalAirModelError("opponent_variants must be a non-empty sequence")
        variants: list[dict[str, Any]] = []
        for i, raw in enumerate(variants_raw):
            if not isinstance(raw, Mapping):
                raise OperationalAirModelError(f"opponent_variants[{i}] must be an object")
            vid = str(raw.get("variant_id") or f"variant-{i}")
            alloc = raw.get("allocations")
            if not isinstance(alloc, Mapping):
                raise OperationalAirModelError(f"opponent variant {vid!r} requires allocations")
            vals = {z: _whole_nonnegative(alloc.get(z, 0), f"opponent.{vid}.{z}") for z in zone_ids}
            variants.append({"variant_id": vid, "allocations": vals})

        campaign_cache: dict[tuple[Any, ...], Any] = {}
        def campaign(friendly_planes: int, enemy_planes: int, zone: Mapping[str, Any]):
            key = (
                friendly_planes, enemy_planes, zone["zone_id"], zone["horizon_days"], zone["combats_per_day"],
                zone["mission_efficiency_a"], zone["mission_efficiency_b"], zone["detection_a"], zone["detection_b"],
            )
            if key not in campaign_cache:
                scenario = self.air.AirCampaignScenario(
                    self.air.AirCampaignSide(
                        friendly, friendly_planes,
                        mission_efficiency=zone["mission_efficiency_a"],
                        enemy_detection=zone["detection_a"],
                    ),
                    self.air.AirCampaignSide(
                        enemy, enemy_planes,
                        mission_efficiency=zone["mission_efficiency_b"],
                        enemy_detection=zone["detection_b"],
                    ),
                    horizon_days=zone["horizon_days"], combats_per_day=zone["combats_per_day"],
                )
                campaign_cache[key] = self.air.simulate_campaign(scenario, include_history=False)
            return campaign_cache[key]

        rows: list[dict[str, Any]] = []
        option_names = tuple(sorted(options))
        for combo in product(option_names, repeat=len(branches)):
            branch_choices = {branches[i]["branch_id"]: combo[i] for i in range(len(branches))}
            policy_id = "|".join(f"{b['branch_id']}={branch_choices[b['branch_id']]}" for b in branches)
            variant_rows = []
            for variant in variants:
                weighted_priority_balance = 0.0
                friendly_losses = enemy_losses = 0.0
                friendly_ic_lost = enemy_ic_lost = 0.0
                weighted_priority_friendly_remaining = 0.0
                weighted_priority_enemy_remaining = 0.0
                branch_details = []
                for b in branches:
                    allocation_id = branch_choices[b["branch_id"]]
                    f_alloc = options[allocation_id]
                    zone_details = []
                    for zone in zones:
                        zid = zone["zone_id"]
                        res = campaign(f_alloc[zid], variant["allocations"][zid], zone)
                        zone_details.append({
                            "zone_id": zid,
                            "friendly_planes": f_alloc[zid],
                            "enemy_planes": variant["allocations"][zid],
                            "friendly_remaining": float(res.a_remaining),
                            "enemy_remaining": float(res.b_remaining),
                            "friendly_losses": float(res.a_combat_losses),
                            "enemy_losses": float(res.b_combat_losses),
                            "friendly_ic_lost": float(res.a_ic_lost),
                            "enemy_ic_lost": float(res.b_ic_lost),
                            "friendly_ic_exchange": None if res.a_ic_exchange_ratio is None else float(res.a_ic_exchange_ratio),
                        })
                        friendly_losses += b["weight"] * float(res.a_combat_losses)
                        enemy_losses += b["weight"] * float(res.b_combat_losses)
                        friendly_ic_lost += b["weight"] * float(res.a_ic_lost)
                        enemy_ic_lost += b["weight"] * float(res.b_ic_lost)
                        if zid == b["priority_zone"]:
                            fr = float(res.a_remaining) * float(getattr(friendly, "air_superiority", 1.0))
                            er = float(res.b_remaining) * float(getattr(enemy, "air_superiority", 1.0))
                            weighted_priority_balance += b["weight"] * (fr - er)
                            weighted_priority_friendly_remaining += b["weight"] * fr
                            weighted_priority_enemy_remaining += b["weight"] * er
                    branch_details.append({
                        "branch_id": b["branch_id"], "weight": b["weight"], "priority_zone": b["priority_zone"],
                        "allocation_id": allocation_id, "friendly_allocations": dict(f_alloc), "zones": zone_details,
                    })
                metrics = {
                    "priority_air_balance": weighted_priority_balance,
                    "priority_friendly_air_superiority": weighted_priority_friendly_remaining,
                    "priority_enemy_air_superiority": weighted_priority_enemy_remaining,
                    "friendly_air_losses": friendly_losses,
                    "enemy_air_losses": enemy_losses,
                    "friendly_air_ic_lost": friendly_ic_lost,
                    "enemy_air_ic_lost": enemy_ic_lost,
                }
                variant_rows.append({"variant_id": variant["variant_id"], "metrics": metrics, "branches": branch_details})
            robust = {
                "priority_air_balance": min(v["metrics"]["priority_air_balance"] for v in variant_rows),
                "priority_friendly_air_superiority": min(v["metrics"]["priority_friendly_air_superiority"] for v in variant_rows),
                "priority_enemy_air_superiority": max(v["metrics"]["priority_enemy_air_superiority"] for v in variant_rows),
                "friendly_air_losses": max(v["metrics"]["friendly_air_losses"] for v in variant_rows),
                "enemy_air_losses": min(v["metrics"]["enemy_air_losses"] for v in variant_rows),
                "friendly_air_ic_lost": max(v["metrics"]["friendly_air_ic_lost"] for v in variant_rows),
                "enemy_air_ic_lost": min(v["metrics"]["enemy_air_ic_lost"] for v in variant_rows),
            }
            rows.append({
                "policy_id": policy_id,
                "branch_choices": branch_choices,
                "robust_metrics": robust,
                "variants": variant_rows,
            })

        frontier = [row for i, row in enumerate(rows) if not any(i != j and _dominates(other["robust_metrics"], row["robust_metrics"]) for j, other in enumerate(rows))]
        rows.sort(key=lambda r: r["policy_id"])
        frontier.sort(key=lambda r: r["policy_id"])
        return FighterAllocationSearchResult(
            status=FIGHTER_ALLOCATION_STATUS,
            search_id=search_id,
            policies_evaluated=len(rows),
            opponent_variants=tuple(v["variant_id"] for v in variants),
            allocation_options=option_names,
            all_policies=tuple(rows),
            pareto_frontier=tuple(frontier),
            boundaries=(FIGHTER_ALLOCATION_BOUNDARY, FIGHTER_OPPONENT_STATUS, AIR_BRANCH_STATUS),
        )

