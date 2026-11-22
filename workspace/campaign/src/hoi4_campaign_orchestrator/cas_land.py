

from __future__ import annotations

"""Thin Air-CAS -> Land Combat translation boundary.

No CAS or Land formula belongs here.  The Air Combat v2.7 CAS kernel returns
mission-level support/damage values; Land Combat v2.9 already exposes auditable
SideModifiers fields for those values.  This module only copies fields and
fails closed on an accidental double application.
"""

from dataclasses import dataclass
from typing import Any, Mapping

CAS_LAND_BRIDGE_VERSION = "0.2.0"
CAS_LAND_BRIDGE_STATUS = "THIN_AIR_V2_7_TO_LAND_V2_9_TRANSLATION"
CAS_TARGET_DISTRIBUTION_STATUS = "LAND_V2_9_EVEN_ENGAGED_TARGET_DISTRIBUTION_EXECUTABLE_VALIDATION_PENDING"


class CASLandBridgeError(ValueError):
    pass


def _mapping(result: Any) -> Mapping[str, Any]:
    if isinstance(result, Mapping):
        return result
    if hasattr(result, "to_dict") and callable(result.to_dict):
        out = result.to_dict()
        if isinstance(out, Mapping):
            return out
    raise CASLandBridgeError("CAS result must be a mapping or expose to_dict()")


def apply_cas_result_to_land_battle(
    battle: Any,
    cas_result: Any,
    *,
    cas_side: str = "attacker",
    reject_existing: bool = True,
) -> Any:
    if cas_side not in {"attacker", "defender"}:
        raise CASLandBridgeError("cas_side must be attacker or defender")
    data = _mapping(cas_result)
    source = getattr(battle, cas_side, None)
    target = getattr(battle, "defender" if cas_side == "attacker" else "attacker", None)
    if source is None or target is None or not hasattr(source, "modifiers") or not hasattr(target, "modifiers"):
        raise CASLandBridgeError("battle must expose attacker/defender modifiers")
    s = source.modifiers
    t = target.modifiers
    fields = {
        "air_support": float(data["air_support_bonus"]),
        "cas_hp_damage_per_hour": float(data["pre_aa_str_damage_per_hour"]),
        "cas_org_damage_per_hour": float(data["pre_aa_org_damage_per_hour"]),
    }
    target_reduction = float(data["target_aa_damage_reduction"])
    if reject_existing:
        existing = [
            abs(float(getattr(s, key, 0.0))) > 1e-12 for key in fields
        ] + [abs(float(getattr(t, "enemy_cas_damage_reduction", 0.0))) > 1e-12]
        if any(existing):
            raise CASLandBridgeError(
                "battle already contains CAS support/damage/reduction; refusing to double apply"
            )
    for key, value in fields.items():
        setattr(s, key, value)
    setattr(t, "enemy_cas_damage_reduction", target_reduction)
    return battle

