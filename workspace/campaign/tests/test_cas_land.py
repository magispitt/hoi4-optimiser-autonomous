

from types import SimpleNamespace
import pytest

from hoi4_campaign_orchestrator.cas_land import (
    CASLandBridgeError,
    apply_cas_result_to_land_battle,
)


def battle():
    sm=lambda: SimpleNamespace(air_support=0.0,cas_hp_damage_per_hour=0.0,cas_org_damage_per_hour=0.0,enemy_cas_damage_reduction=0.0)
    return SimpleNamespace(attacker=SimpleNamespace(modifiers=sm()),defender=SimpleNamespace(modifiers=sm()))


def cas():
    return {
        'air_support_bonus':0.125,
        'pre_aa_str_damage_per_hour':0.4,
        'pre_aa_org_damage_per_hour':0.8,
        'target_aa_damage_reduction':0.6,
    }


def test_cas_land_bridge_maps_air_outputs_without_formula():
    b=battle(); apply_cas_result_to_land_battle(b,cas())
    assert b.attacker.modifiers.air_support==0.125
    assert b.attacker.modifiers.cas_hp_damage_per_hour==0.4
    assert b.attacker.modifiers.cas_org_damage_per_hour==0.8
    assert b.defender.modifiers.enemy_cas_damage_reduction==0.6


def test_cas_land_bridge_supports_defender_cas():
    b=battle(); apply_cas_result_to_land_battle(b,cas(),cas_side='defender')
    assert b.defender.modifiers.air_support==0.125
    assert b.attacker.modifiers.enemy_cas_damage_reduction==0.6


def test_cas_land_bridge_refuses_double_application():
    b=battle(); b.attacker.modifiers.air_support=.1
    with pytest.raises(CASLandBridgeError): apply_cas_result_to_land_battle(b,cas())

