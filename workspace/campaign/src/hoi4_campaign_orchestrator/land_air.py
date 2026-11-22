

from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Mapping, Sequence
import json, math

LAND_AIR_COUPLING_VERSION = "0.2.0"
LAND_AIR_COUPLING_STATUS = "SOURCE_RESOLVED_LAND_AIR_EFFECT_ROBUST_PRESSURE_ENVELOPE"
LAND_AIR_PRESSURE_STATUS = "EXPLICIT_PRESSURE_AUTHORITATIVE_SCORE_DEFICIT_SENSITIVITY_EXECUTABLE_VALIDATION_PENDING"
LAND_AIR_AA_STATUS = "SOURCE_COMMENT_AA_DIMINISHING_RETURN_CURVE_DEFENSE_BREAKTHROUGH"
LAND_AIR_SPEED_STATUS = "SOURCE_BACKED_MAX_SPEED_IMPACT_NO_AA_COUNTER_IN_COMBAT_LOCALIZATION"
LAND_AIR_MODIFIER_STATUS = "SOURCE_TYPED_COUNTRY_DOCTRINE_TERRAIN_ADDITIVE_FACTOR_STACK_EXECUTABLE_VALIDATION_PENDING"
LAND_AIR_ROBUSTNESS_STATUS = "DECLARED_SCORE_TO_PRESSURE_SENSITIVITY_ENVELOPE_NOT_EXECUTABLE_IDENTIFICATION"


class LandAirCouplingError(ValueError):
    pass


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise LandAirCouplingError(f"{name} must be numeric")
    out = float(value)
    if not math.isfinite(out):
        raise LandAirCouplingError(f"{name} must be finite")
    return out


def _fraction(value: Any, name: str) -> float:
    out = _finite(value, name)
    if not 0.0 <= out <= 1.0:
        raise LandAirCouplingError(f"{name} must be between 0 and 1")
    return out


@dataclass(frozen=True, slots=True)
class LandAirDefines:
    enemy_air_superiority_impact: float
    enemy_air_superiority_defense: float
    enemy_air_superiority_defense_steepness: float
    enemy_air_superiority_speed_impact: float
    aa_exponent: float = 1.5
    game_version: str = "1.19.2"

    @classmethod
    def from_compact_mapping(cls, compiled: Mapping[str, Any]) -> "LandAirDefines":
        try:
            military = compiled["defines"]["NMilitary"]
        except Exception as exc:
            raise LandAirCouplingError("compiled game data lacks defines.NMilitary") from exc
        return cls(
            enemy_air_superiority_impact=_finite(military["ENEMY_AIR_SUPERIORITY_IMPACT"], "ENEMY_AIR_SUPERIORITY_IMPACT"),
            enemy_air_superiority_defense=_finite(military["ENEMY_AIR_SUPERIORITY_DEFENSE"], "ENEMY_AIR_SUPERIORITY_DEFENSE"),
            enemy_air_superiority_defense_steepness=_finite(military["ENEMY_AIR_SUPERIORITY_DEFENSE_STEEPNESS"], "ENEMY_AIR_SUPERIORITY_DEFENSE_STEEPNESS"),
            enemy_air_superiority_speed_impact=_finite(military["ENEMY_AIR_SUPERIORITY_SPEED_IMPACT"], "ENEMY_AIR_SUPERIORITY_SPEED_IMPACT"),
        )

    @classmethod
    def from_compact_path(cls, path: Path | str) -> "LandAirDefines":
        return cls.from_compact_mapping(json.loads(Path(path).read_text(encoding="utf-8")))


@dataclass(frozen=True, slots=True)
class LandAirModifierComponent:
    source_kind: str
    source_id: str
    key: str
    value: float
    source: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class LandAirModifierResolution:
    terrain_id: str
    air_dominant_army_bonus: float
    pressured_country_enemy_bonus: float
    terrain_enemy_bonus: float
    additive_factor_total: float
    effect_multiplier: float
    components: tuple[LandAirModifierComponent, ...]
    stacking_semantics: str = LAND_AIR_MODIFIER_STATUS

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["components"] = [x.to_dict() for x in self.components]
        return out


@dataclass(frozen=True, slots=True)
class LandAirPressureScenario:
    scenario_id: str
    proxy_scale: float

    def __post_init__(self):
        if not str(self.scenario_id).strip():
            raise LandAirCouplingError("scenario_id must be nonblank")
        if _finite(self.proxy_scale, "proxy_scale") < 0:
            raise LandAirCouplingError("proxy_scale must be nonnegative")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class LandAirEffect:
    enemy_air_pressure: float
    division_air_attack: float
    effect_multiplier: float
    defense_breakthrough_penalty_before_aa: float
    aa_penalty_reduction_fraction: float
    enemy_air_defense_penalty: float
    speed_penalty: float
    speed_multiplier: float
    pressure_semantics: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def land_side_modifier_patch(self) -> dict[str, float]:
        return {"enemy_air_defense_penalty": self.enemy_air_defense_penalty}


@dataclass(frozen=True, slots=True)
class LandAirRobustEnvelope:
    base_score_deficit_proxy: float
    modifier_resolution: LandAirModifierResolution
    scenarios: tuple[dict[str, Any], ...]
    min_defense_breakthrough_penalty: float
    max_defense_breakthrough_penalty: float
    min_speed_penalty: float
    max_speed_penalty: float
    robustness_status: str = LAND_AIR_ROBUSTNESS_STATUS

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["modifier_resolution"] = self.modifier_resolution.to_dict()
        out["scenarios"] = [dict(x) for x in self.scenarios]
        return out


class LandAirModifierResolver:
    """Resolve the source-side factor modifiers that scale ground air-superiority effects.

    Shared Context owns country/doctrine effect discovery.  This resolver consumes
    only its typed ``modifier_patches`` plus the compact source terrain record.

    For air superiority exerted by country A on country B in terrain T, the
    relevant factor modifiers are:
      * A: ``army_bonus_air_superiority_factor``;
      * B: ``enemy_army_bonus_air_superiority_factor``;
      * T: ``enemy_army_bonus_air_superiority_factor``.

    HOI4's general ``*_factor`` convention strongly indicates additive factor
    stacking, so v0.23 uses ``1 + sum(factors)`` and clips at zero.  The supplied
    scripts do not expose the executable stacking implementation for this exact
    modifier family, so that final arithmetic remains explicitly validation-pending.
    """

    def __init__(self, compiled: Mapping[str, Any]):
        self.compiled = compiled
        self._terrain = {}
        for row in compiled.get("records", {}).get("terrain", ()) or ():
            if isinstance(row, Mapping) and row.get("id") is not None:
                self._terrain[str(row["id"]).lower()] = row

    @staticmethod
    def _country_patches(state_or_patches: Mapping[str, Any] | Sequence[Mapping[str, Any]] | None) -> list[Mapping[str, Any]]:
        if state_or_patches is None:
            return []
        if isinstance(state_or_patches, Mapping):
            # Campaign snapshots sometimes wrap the CountryState under ``country``;
            # frozen state schedules store the CountryState directly.
            raw = state_or_patches.get("country", state_or_patches)
            if isinstance(raw, Mapping):
                patches = raw.get("modifier_patches", ()) or ()
                return [x for x in patches if isinstance(x, Mapping)]
            return []
        return [x for x in state_or_patches if isinstance(x, Mapping)]

    @staticmethod
    def _sum_patch_key(patches: Sequence[Mapping[str, Any]], key: str, role: str) -> tuple[float, list[LandAirModifierComponent]]:
        total = 0.0
        components: list[LandAirModifierComponent] = []
        for p in patches:
            if str(p.get("key", "")) != key:
                continue
            # v0.23 consumes only typed Shared patches owned by land_oracle.  Older
            # states may lack the new family label but can still be accepted if the
            # consumer is already land_oracle.
            consumer = str(p.get("consumer", ""))
            family = str(p.get("family", ""))
            if consumer and consumer != "land_oracle":
                continue
            if family and family not in {"land_air_superiority", "land_combat"}:
                continue
            val = _finite(p.get("value", 0.0), f"{role}.{key}")
            if str(p.get("operation", "add")) not in {"add", "factor"}:
                raise LandAirCouplingError(f"unsupported {key} operation {p.get('operation')!r}")
            total += val
            components.append(LandAirModifierComponent(
                source_kind=str(p.get("origin_kind", role)),
                source_id=str(p.get("origin_id", "unknown")),
                key=key,
                value=val,
                source=None if p.get("source") is None else str(p.get("source")),
            ))
        return total, components

    def terrain_enemy_bonus(self, terrain_id: str) -> tuple[float, LandAirModifierComponent | None]:
        tid = str(terrain_id).strip().lower()
        if not tid:
            raise LandAirCouplingError("terrain_id must be nonblank")
        row = self._terrain.get(tid)
        if row is None:
            raise LandAirCouplingError(f"unknown terrain_id {terrain_id!r}")
        data = row.get("data", {}) if isinstance(row, Mapping) else {}
        raw = data.get("enemy_army_bonus_air_superiority_factor", 0.0) if isinstance(data, Mapping) else 0.0
        val = _finite(raw, f"terrain.{tid}.enemy_army_bonus_air_superiority_factor")
        comp = None
        if abs(val) > 0:
            comp = LandAirModifierComponent("terrain", tid, "enemy_army_bonus_air_superiority_factor", val, str(row.get("source", "")))
        return val, comp

    def resolve(
        self,
        *,
        terrain_id: str,
        air_dominant_state: Mapping[str, Any] | Sequence[Mapping[str, Any]] | None = None,
        pressured_state: Mapping[str, Any] | Sequence[Mapping[str, Any]] | None = None,
        explicit_factor_additions: Sequence[float] = (),
    ) -> LandAirModifierResolution:
        dominant_patches = self._country_patches(air_dominant_state)
        pressured_patches = self._country_patches(pressured_state)
        dominant, comps_a = self._sum_patch_key(dominant_patches, "army_bonus_air_superiority_factor", "air_dominant")
        pressured, comps_b = self._sum_patch_key(pressured_patches, "enemy_army_bonus_air_superiority_factor", "pressured")
        terrain, comp_t = self.terrain_enemy_bonus(terrain_id)
        explicit = sum(_finite(x, "explicit_factor_addition") for x in explicit_factor_additions)
        comps = [*comps_a, *comps_b]
        if comp_t is not None:
            comps.append(comp_t)
        if abs(explicit) > 0:
            comps.append(LandAirModifierComponent("scenario", "explicit_factor_additions", "air_superiority_effect_factor", explicit, None))
        total = dominant + pressured + terrain + explicit
        return LandAirModifierResolution(
            terrain_id=str(terrain_id).lower(),
            air_dominant_army_bonus=dominant,
            pressured_country_enemy_bonus=pressured,
            terrain_enemy_bonus=terrain,
            additive_factor_total=total,
            effect_multiplier=max(0.0, 1.0 + total),
            components=tuple(comps),
        )


class LandAirCouplingAdapter:
    """Translate enemy-air pressure into source-backed Land effects."""

    def __init__(self, defines: LandAirDefines):
        self.defines = defines

    @staticmethod
    def score_deficit_proxy(*, friendly_superiority: float, enemy_superiority: float) -> float:
        friendly = max(0.0, _finite(friendly_superiority, "friendly_superiority"))
        enemy = max(0.0, _finite(enemy_superiority, "enemy_superiority"))
        if enemy <= 0.0 or friendly >= enemy:
            return 0.0
        return min(1.0, max(0.0, (enemy - friendly) / enemy))

    def aa_penalty_reduction(self, division_air_attack: float) -> float:
        aa = max(0.0, _finite(division_air_attack, "division_air_attack"))
        xp = aa ** self.defines.aa_exponent
        denom = xp + self.defines.enemy_air_superiority_defense_steepness
        if denom <= 0.0:
            return 0.0
        return max(0.0, min(1.0, self.defines.enemy_air_superiority_defense * xp / denom))

    def effect(
        self,
        *,
        enemy_air_pressure: float,
        division_air_attack: float,
        effect_multiplier: float = 1.0,
        pressure_semantics: str = "EXPLICIT_SCENARIO_INPUT",
    ) -> LandAirEffect:
        pressure = _fraction(enemy_air_pressure, "enemy_air_pressure")
        aa = max(0.0, _finite(division_air_attack, "division_air_attack"))
        multiplier = max(0.0, _finite(effect_multiplier, "effect_multiplier"))
        base_def = abs(self.defines.enemy_air_superiority_impact) * pressure * multiplier
        aa_help = self.aa_penalty_reduction(aa)
        final_def = max(0.0, min(1.0, base_def * (1.0 - aa_help)))
        speed_penalty = max(0.0, min(1.0, abs(self.defines.enemy_air_superiority_speed_impact) * pressure * multiplier))
        return LandAirEffect(
            enemy_air_pressure=pressure,
            division_air_attack=aa,
            effect_multiplier=multiplier,
            defense_breakthrough_penalty_before_aa=base_def,
            aa_penalty_reduction_fraction=aa_help,
            enemy_air_defense_penalty=final_def,
            speed_penalty=speed_penalty,
            speed_multiplier=max(0.0, 1.0 - speed_penalty),
            pressure_semantics=str(pressure_semantics),
        )

    def effect_from_score_proxy(
        self,
        *,
        friendly_superiority: float,
        enemy_superiority: float,
        division_air_attack: float,
        effect_multiplier: float = 1.0,
    ) -> LandAirEffect:
        return self.effect(
            enemy_air_pressure=self.score_deficit_proxy(
                friendly_superiority=friendly_superiority,
                enemy_superiority=enemy_superiority,
            ),
            division_air_attack=division_air_attack,
            effect_multiplier=effect_multiplier,
            pressure_semantics="NORMALIZED_SCORE_DEFICIT_PROXY_EXECUTABLE_VALIDATION_PENDING",
        )

    def robust_score_envelope(
        self,
        *,
        friendly_superiority: float,
        enemy_superiority: float,
        division_air_attack: float,
        modifier_resolution: LandAirModifierResolution,
        pressure_scenarios: Sequence[LandAirPressureScenario] | None = None,
    ) -> LandAirRobustEnvelope:
        base = self.score_deficit_proxy(friendly_superiority=friendly_superiority, enemy_superiority=enemy_superiority)
        scenarios = tuple(pressure_scenarios or (
            LandAirPressureScenario("half_proxy", 0.5),
            LandAirPressureScenario("base_proxy", 1.0),
            LandAirPressureScenario("one_and_half_proxy", 1.5),
        ))
        rows=[]
        for scenario in scenarios:
            pressure=max(0.0,min(1.0,base*scenario.proxy_scale))
            effect=self.effect(
                enemy_air_pressure=pressure,
                division_air_attack=division_air_attack,
                effect_multiplier=modifier_resolution.effect_multiplier,
                pressure_semantics=f"SCORE_DEFICIT_PROXY_X_{scenario.proxy_scale:g}_EXECUTABLE_VALIDATION_PENDING",
            )
            rows.append({"scenario":scenario.to_dict(),"effect":effect.to_dict(),"land_side_modifiers":effect.land_side_modifier_patch()})
        defs=[x["effect"]["enemy_air_defense_penalty"] for x in rows]
        speeds=[x["effect"]["speed_penalty"] for x in rows]
        return LandAirRobustEnvelope(
            base_score_deficit_proxy=base,
            modifier_resolution=modifier_resolution,
            scenarios=tuple(rows),
            min_defense_breakthrough_penalty=min(defs) if defs else 0.0,
            max_defense_breakthrough_penalty=max(defs) if defs else 0.0,
            min_speed_penalty=min(speeds) if speeds else 0.0,
            max_speed_penalty=max(speeds) if speeds else 0.0,
        )

