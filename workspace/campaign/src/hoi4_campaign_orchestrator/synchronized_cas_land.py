

from __future__ import annotations

"""Synchronized Air v2.7 opposed-CAS -> Land v2.9 stepping.

This module owns only timeline synchronization and state handoff.  Air Combat
owns fighter/CAS losses, disruption and CAS mission effects.  Land Combat owns
all ground-combat arithmetic.  Each Air sortie advances the air-wing state,
then its delivered CAS values are held constant over one declared Land interval;
the Land terminal organization/strength state is carried into the next interval.
"""

from dataclasses import asdict, dataclass
import copy
from typing import Any

from .cas_land import apply_cas_result_to_land_battle

SYNC_CAS_LAND_VERSION = "0.1.0"
SYNC_CAS_LAND_STATUS = "STATEFUL_SORTIE_SYNCHRONIZED_AIR_V2_7_TO_LAND_V2_9"
SYNC_INTERVAL_STATUS = "ONE_AIR_SORTIE_THEN_DECLARED_LAND_INTERVAL_EXECUTABLE_TIMING_VALIDATION_PENDING"
LAND_CONTINUATION_STATUS = "LAND_STARTING_ORG_STRENGTH_CONTINUATION_AGGREGATE_DESTROYED_DISTRIBUTION"

class SynchronizedCASLandError(ValueError):
    pass

@dataclass(frozen=True, slots=True)
class SynchronizedCASLandResult:
    status: str
    model_version: str
    interval_hours: int
    intervals_run: int
    outcome: str
    hours: float
    attacker_manpower_lost: float
    defender_manpower_lost: float
    attacker_equipment_ic_lost: float
    defender_equipment_ic_lost: float
    attacker_remaining_org_fraction: float
    defender_remaining_org_fraction: float
    attacker_remaining_strength_fraction: float
    defender_remaining_strength_fraction: float
    ending_cas: float
    ending_escorts: float
    ending_interceptors: float
    cas_losses_to_fighters: float
    cas_losses_to_ground_aa: float
    escort_losses: float
    interceptor_losses: float
    average_effective_ground_mission_cas: float
    average_disrupted_fraction: float
    average_air_support_bonus: float
    average_pre_aa_str_damage_per_hour: float
    average_pre_aa_org_damage_per_hour: float
    history: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _reduce_groups(groups: list[Any], destroyed: float) -> None:
    """Deterministically remove whole destroyed divisions from group quantities.

    Land expected mode normally terminates before a homogeneous side can both
    lose whole divisions and continue for many more intervals.  This keeps the
    generic boundary fail-safe for any such case without inventing fractional
    divisions.
    """
    left=max(0,int(round(float(destroyed))))
    for group in groups:
        if left <= 0:
            break
        take=min(int(group.quantity),left)
        group.quantity-=take
        left-=take


def _active_quantity(army: Any) -> int:
    return sum(max(0,int(g.quantity)) for g in army.groups)


def simulate_synchronized_cas_land(
    *,
    land: Any,
    air_opposition: Any,
    air_scenario: Any,
    battle: Any,
    cas_side: str = "attacker",
    interval_hours: int = 8,
    mode: str = "expected",
    seed: int = 1,
    include_history: bool = True,
    reject_existing_cas: bool = True,
) -> SynchronizedCASLandResult:
    if cas_side not in {"attacker","defender"}:
        raise SynchronizedCASLandError("cas_side must be attacker or defender")
    if isinstance(interval_hours,bool) or not isinstance(interval_hours,int) or interval_hours <= 0:
        raise SynchronizedCASLandError("interval_hours must be a positive integer")
    if mode not in {"expected","stochastic"}:
        raise SynchronizedCASLandError("mode must be expected or stochastic")
    max_total=int(battle.max_hours)
    if max_total <= 0:
        raise SynchronizedCASLandError("battle.max_hours must be positive")
    # v0.26 deliberately fails closed on Land mechanics whose internal clocks
    # cannot yet be resumed safely across separate v2.9 calls.
    if str(getattr(battle,"tactics","disabled")) != "disabled":
        raise SynchronizedCASLandError("synchronized CAS/Land currently requires tactics=disabled")
    if bool(getattr(battle,"fort_damage_enabled",False)):
        raise SynchronizedCASLandError("synchronized CAS/Land currently requires fort_damage_enabled=false")
    if getattr(battle,"invasion_progress_per_hour",None) is not None:
        raise SynchronizedCASLandError("synchronized CAS/Land does not yet resume invasion-progress clocks")

    # The mutable continuation template retains all original non-CAS settings.
    current=copy.deepcopy(battle)
    for side in (current.attacker,current.defender):
        # Refuse to hide a double application at the synchronization boundary.
        if reject_existing_cas and (
            abs(float(side.modifiers.air_support))>1e-12 or
            abs(float(side.modifiers.cas_hp_damage_per_hour))>1e-12 or
            abs(float(side.modifiers.cas_org_damage_per_hour))>1e-12 or
            abs(float(side.modifiers.enemy_cas_damage_reduction))>1e-12
        ):
            raise SynchronizedCASLandError("battle already contains CAS fields")

    att_org=float(current.attacker.modifiers.starting_organization)
    def_org=float(current.defender.modifiers.starting_organization)
    att_str=float(current.attacker.modifiers.starting_strength)
    def_str=float(current.defender.modifiers.starting_strength)
    elapsed=0.0
    air_state=None
    intervals=0
    outcome="Time limit"
    total_amp=total_dmp=total_aic=total_dic=0.0
    total_cas_fighter=total_cas_aa=total_escort_loss=total_interceptor_loss=0.0
    w_ground=w_disrupt=w_support=w_str=w_org=0.0
    weight=0.0
    hist=[]

    while elapsed < max_total - 1e-12:
        if _active_quantity(current.attacker) <= 0:
            outcome="Defender wins"; break
        if _active_quantity(current.defender) <= 0:
            outcome="Attacker wins"; break
        air_result,air_state=air_opposition.simulate_cas_opposition_sorties(
            air_scenario,1,state=air_state,include_history=True
        )
        step_hours=min(interval_hours,int(max_total-elapsed))
        interval=copy.deepcopy(current)
        interval.max_hours=max(1,step_hours)
        # Preserve absolute day/night phase and planning decay across interval
        # restarts rather than restarting those clocks at hour zero.
        interval.daylight_start_hour=(int(getattr(battle,"daylight_start_hour",6))-int(elapsed))%24
        for original_side, interval_side in ((battle.attacker,interval.attacker),(battle.defender,interval.defender)):
            base_planning=float(getattr(original_side.modifiers,"planning",0.0))
            decay=float(getattr(original_side.modifiers,"planning_decay_per_day",0.01))
            interval_side.modifiers.planning=max(0.0,base_planning-(elapsed/24.0)*decay)
        interval.attacker.modifiers.starting_organization=att_org
        interval.attacker.modifiers.starting_strength=att_str
        interval.defender.modifiers.starting_organization=def_org
        interval.defender.modifiers.starting_strength=def_str
        # Reset all CAS fields before applying this sortie's values.
        for side in (interval.attacker,interval.defender):
            side.modifiers.air_support=0.0
            side.modifiers.cas_hp_damage_per_hour=0.0
            side.modifiers.cas_org_damage_per_hour=0.0
            side.modifiers.enemy_cas_damage_reduction=0.0
        handed={
            "air_support_bonus":air_result.average_air_support_bonus,
            "pre_aa_str_damage_per_hour":air_result.average_pre_aa_str_damage_per_hour,
            "pre_aa_org_damage_per_hour":air_result.average_pre_aa_org_damage_per_hour,
            "target_aa_damage_reduction":air_result.target_aa_damage_reduction,
        }
        apply_cas_result_to_land_battle(interval,handed,cas_side=cas_side,reject_existing=False)
        if mode == "expected":
            land_result=land.simulate_expected(interval,include_history=False)
        else:
            land_result=land.simulate_stochastic(interval,seed=seed+intervals,include_history=False)
        actual_hours=float(land_result.hours)
        elapsed+=actual_hours
        intervals+=1
        total_amp+=float(land_result.attacker_manpower_lost)
        total_dmp+=float(land_result.defender_manpower_lost)
        total_aic+=float(land_result.attacker_equipment_ic_lost)
        total_dic+=float(land_result.defender_equipment_ic_lost)
        total_cas_fighter+=float(air_result.cas_losses_to_fighters)
        total_cas_aa+=float(air_result.cas_losses_to_ground_aa)
        total_escort_loss+=float(air_result.escort_losses)
        total_interceptor_loss+=float(air_result.interceptor_losses)
        # Weight by ground hours actually exposed to this sortie's delivered CAS.
        weight+=actual_hours
        w_ground+=actual_hours*float(air_result.average_effective_ground_mission_cas)
        w_disrupt+=actual_hours*float(air_result.average_disrupted_fraction)
        w_support+=actual_hours*float(air_result.average_air_support_bonus)
        w_str+=actual_hours*float(air_result.average_pre_aa_str_damage_per_hour)
        w_org+=actual_hours*float(air_result.average_pre_aa_org_damage_per_hour)

        att_org=max(0.0,min(1.0,float(land_result.attacker_all_surviving_org_fraction)))
        def_org=max(0.0,min(1.0,float(land_result.defender_all_surviving_org_fraction)))
        att_str=max(0.0,min(1.0,float(land_result.attacker_all_surviving_strength_fraction)))
        def_str=max(0.0,min(1.0,float(land_result.defender_all_surviving_strength_fraction)))
        _reduce_groups(current.attacker.groups,float(land_result.attacker_destroyed_divisions))
        _reduce_groups(current.defender.groups,float(land_result.defender_destroyed_divisions))
        if include_history:
            sortie=air_result.sorties[0] if air_result.sorties else None
            hist.append({
                "interval":intervals,"start_hour":elapsed-actual_hours,"end_hour":elapsed,
                "land_outcome":str(land_result.outcome),
                "attacker_org_fraction":att_org,"defender_org_fraction":def_org,
                "attacker_strength_fraction":att_str,"defender_strength_fraction":def_str,
                "effective_cas":float(air_result.average_effective_ground_mission_cas),
                "disrupted_fraction":float(air_result.average_disrupted_fraction),
                "air_support_bonus":float(air_result.average_air_support_bonus),
                "cas":float(air_state.cas),"escorts":float(air_state.escorts),"interceptors":float(air_state.interceptors),
                "sortie":int(sortie.sortie) if sortie is not None else intervals,
            })
        outcome=str(land_result.outcome)
        if outcome != "Time limit":
            break
        if actual_hours <= 0:
            raise SynchronizedCASLandError("Land interval made no time progress")

    if air_state is None:
        air_state=air_opposition.CASOppositionState(
            float(air_scenario.starting_cas),float(air_scenario.starting_escorts),float(air_scenario.starting_interceptors),0
        )
    den=weight if weight>0 else 1.0
    return SynchronizedCASLandResult(
        SYNC_CAS_LAND_STATUS,SYNC_CAS_LAND_VERSION,interval_hours,intervals,outcome,elapsed,
        total_amp,total_dmp,total_aic,total_dic,att_org,def_org,att_str,def_str,
        float(air_state.cas),float(air_state.escorts),float(air_state.interceptors),
        total_cas_fighter,total_cas_aa,total_escort_loss,total_interceptor_loss,
        w_ground/den,w_disrupt/den,w_support/den,w_str/den,w_org/den,tuple(hist),
    )

