

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Mapping, Sequence
import math

from .model import CampaignModelError

PRODUCTION_PLANNER_VERSION = "0.1.0"
PRODUCTION_PLANNER_STATUS = "CANDIDATE_SPECIFIC_MACRO_LINE_MATERIALIZATION"


def _finite_nonnegative(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CampaignModelError(f"{name} must be numeric")
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise CampaignModelError(f"{name} must be finite and nonnegative")
    return value


def _positive_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise CampaignModelError(f"{name} must be a positive integer")
    return value


def _clean_resources(raw: Mapping[str, Any] | None, name: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for key, value in dict(raw or {}).items():
        num = _finite_nonnegative(value, f"{name}.{key}")
        if num > 0:
            out[str(key)] = num
    return dict(sorted(out.items()))


@dataclass(frozen=True, slots=True)
class MaterializedProductionLine:
    line_id: str
    equipment_id: str
    unit_ic: float
    factories: int
    resources_per_unit: tuple[tuple[str, float], ...]
    factory_type: str = "mil"
    start_date: str | None = None
    mio_organization_id: str | None = None

    def to_macro_dict(self) -> dict[str, Any]:
        out = {
            "line_id": self.line_id,
            "equipment_id": self.equipment_id,
            "unit_ic": self.unit_ic,
            "factories": self.factories,
            "resources_per_unit": dict(self.resources_per_unit),
            "factory_type": self.factory_type,
        }
        if self.start_date is not None:
            out["start_date"] = self.start_date
        if self.mio_organization_id is not None:
            out["mio_organization_id"] = self.mio_organization_id
        return out


@dataclass(frozen=True, slots=True)
class CandidateProductionMaterialization:
    domain: str
    candidate_id: str
    factory_type: str
    factory_budget: int
    allocation_method: str
    lines: tuple[MaterializedProductionLine, ...]
    per_force_equipment_ic: tuple[tuple[str, float], ...] = ()

    @property
    def allocated_factories(self) -> int:
        return sum(x.factories for x in self.lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "planner_version": PRODUCTION_PLANNER_VERSION,
            "planner_status": PRODUCTION_PLANNER_STATUS,
            "domain": self.domain,
            "candidate_id": self.candidate_id,
            "factory_type": self.factory_type,
            "factory_budget": self.factory_budget,
            "allocated_factories": self.allocated_factories,
            "allocation_method": self.allocation_method,
            "per_force_equipment_ic": dict(self.per_force_equipment_ic),
            "production_lines": [x.to_macro_dict() for x in self.lines],
        }


def _hamilton_allocation(weights: Sequence[float], total: int, *, minimum_each: int = 1) -> list[int]:
    """Deterministically allocate whole factories in proportion to positive weights.

    Each equipment type receives ``minimum_each`` factories first. The remainder
    is apportioned by Hamilton/largest-remainder. This is a planning heuristic,
    not HOI4 arithmetic; Macro remains the production owner.
    """
    if total < minimum_each * len(weights):
        raise CampaignModelError(
            f"factory budget {total} is too small for {len(weights)} required lines with minimum_each={minimum_each}"
        )
    if any((not math.isfinite(float(w)) or float(w) <= 0) for w in weights):
        raise CampaignModelError("factory-allocation weights must be finite and positive")
    result = [minimum_each] * len(weights)
    remaining = total - minimum_each * len(weights)
    if remaining <= 0:
        return result
    total_weight = sum(float(w) for w in weights)
    quotas = [remaining * float(w) / total_weight for w in weights]
    floors = [math.floor(x + 1e-12) for x in quotas]
    for i, n in enumerate(floors):
        result[i] += int(n)
    left = remaining - sum(floors)
    order = sorted(range(len(weights)), key=lambda i: (-(quotas[i] - floors[i]), i))
    for i in order[:left]:
        result[i] += 1
    return result


def materialize_candidate_production(
    profile: Mapping[str, Any],
    *,
    factory_budget: int,
    start_date: str | None = None,
    line_prefix: str = "candidate",
    mio_organization_id: str | None = None,
) -> CandidateProductionMaterialization:
    """Translate a v0.10 Designer production profile into exact Macro line inputs.

    Air/Naval profiles contain one equipment/design line. Land profiles contain
    the complete equipment bill per division. Land factory allocation is an
    explicit deterministic IC-share planning heuristic; its output is then fed
    into Macro, which owns all actual production/resource arithmetic.
    """
    factories = _positive_int(factory_budget, "factory_budget")
    if not isinstance(profile, Mapping):
        raise CampaignModelError("candidate production profile must be an object")

    if "equipment_requirements" in profile:
        domain = "land"
        candidate_id = str(profile.get("template_id") or "").strip()
        if not candidate_id:
            raise CampaignModelError("land production profile requires template_id")
        raw_reqs = profile.get("equipment_requirements")
        if isinstance(raw_reqs, (str, bytes)) or not isinstance(raw_reqs, Sequence) or not raw_reqs:
            raise CampaignModelError("land production profile requires non-empty equipment_requirements")
        parsed = []
        for index, raw in enumerate(raw_reqs):
            if not isinstance(raw, Mapping):
                raise CampaignModelError(f"equipment_requirements[{index}] must be an object")
            equipment_id = str(raw.get("equipment_id") or "").strip()
            if not equipment_id:
                raise CampaignModelError(f"equipment_requirements[{index}].equipment_id is required")
            qty = _finite_nonnegative(raw.get("quantity_per_division"), f"equipment_requirements[{index}].quantity_per_division")
            unit_ic = _finite_nonnegative(raw.get("unit_ic"), f"equipment_requirements[{index}].unit_ic")
            if qty <= 0 or unit_ic <= 0:
                raise CampaignModelError("land equipment quantities and IC must be positive")
            resources = _clean_resources(raw.get("resources_per_factory"), f"equipment_requirements[{index}].resources_per_factory")
            parsed.append((equipment_id, qty, unit_ic, resources))
        parsed.sort(key=lambda x: x[0])
        weights = [qty * unit_ic for _, qty, unit_ic, _ in parsed]
        allocation = _hamilton_allocation(weights, factories, minimum_each=1)
        lines = tuple(
            MaterializedProductionLine(
                line_id=f"{line_prefix}-{i+1}-{equipment_id}",
                equipment_id=equipment_id,
                unit_ic=unit_ic,
                factories=allocation[i],
                resources_per_unit=tuple(resources.items()),
                factory_type="mil",
                start_date=start_date,
                mio_organization_id=mio_organization_id,
            )
            for i, (equipment_id, _qty, unit_ic, resources) in enumerate(parsed)
        )
        return CandidateProductionMaterialization(
            domain,
            candidate_id,
            "mil",
            factories,
            "land_per_division_equipment_ic_hamilton",
            lines,
            tuple(sorted((equipment_id, qty * unit_ic) for equipment_id, qty, unit_ic, _ in parsed)),
        )

    candidate_id = str(profile.get("design_id") or profile.get("equipment_id") or "").strip()
    if not candidate_id:
        raise CampaignModelError("air/naval production profile requires design_id/equipment_id")
    factory_type = str(profile.get("factory_type") or "mil").strip()
    if factory_type not in {"mil", "dockyard"}:
        raise CampaignModelError("production profile factory_type must be mil or dockyard")
    domain = "naval" if factory_type == "dockyard" else "air"
    unit_ic = _finite_nonnegative(profile.get("unit_ic"), "unit_ic")
    if unit_ic <= 0:
        raise CampaignModelError("unit_ic must be positive")
    resources = _clean_resources(profile.get("resources_per_factory"), "resources_per_factory")
    line = MaterializedProductionLine(
        line_id=f"{line_prefix}-{candidate_id}",
        equipment_id=str(profile.get("equipment_id") or candidate_id),
        unit_ic=unit_ic,
        factories=factories,
        resources_per_unit=tuple(resources.items()),
        factory_type=factory_type,
        start_date=start_date,
        mio_organization_id=mio_organization_id,
    )
    return CandidateProductionMaterialization(
        domain,
        candidate_id,
        factory_type,
        factories,
        "single_design_full_factory_budget",
        (line,),
        ((line.equipment_id, unit_ic),),
    )


def combine_materializations(*items: CandidateProductionMaterialization) -> tuple[dict[str, Any], ...]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for item in items:
        for line in item.lines:
            if line.line_id in seen:
                raise CampaignModelError(f"duplicate materialized production line_id {line.line_id!r}")
            seen.add(line.line_id)
            out.append(line.to_macro_dict())
    return tuple(out)

