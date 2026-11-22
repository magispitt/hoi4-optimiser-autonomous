

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any, Iterable, Mapping, Sequence
import math

from .fieldability import StartingForceBaseline
from .model import CampaignModelError, fingerprint, parse_date

FORCE_LEDGER_VERSION = "0.3.0"
FORCE_LEDGER_STATUS = "RESUMABLE_CONTINUOUS_MANPOWER_TRAINING_REPLACEMENT_WITH_EXACT_MACRO_FLOW_HANDOFF"
FORCE_LEDGER_CONTINUATION_VERSION = "0.1.0"
FORCE_LEDGER_CONTINUATION_STATUS = "EXACT_NEXT_DAY_RESUMABLE_FORCE_STATE"
POPULATION_STATUS = "SOURCE_DEFINE_DAILY_EQUIVALENT_OF_YEARLY_GROWTH_EXECUTABLE_VALIDATION_PENDING"
MOBILIZATION_STATUS = "SOURCE_DEFINE_TARGET_POOL_MOBILIZATION_INTERPRETATION_EXECUTABLE_VALIDATION_PENDING"
TRAINING_LEDGER_STATUS = "SOURCE_BASE_DEPLOYMENT_TRAINING_WITH_MIN_FILL_SCALING_EXECUTABLE_VALIDATION_PENDING"
REPLACEMENT_STATUS = "EXPLICIT_DEMAND_EVENTS_REPLACEMENTS_FIRST_POLICY"


def _finite_nonnegative(value: float, name: str) -> float:
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise CampaignModelError(f"{name} must be finite and nonnegative")
    return value


@dataclass(frozen=True, slots=True)
class ManpowerPolicyChange:
    date: str
    conscription_law: str
    conscription_fraction: float
    conscription_addition: float = 0.0
    conscription_factor_modifier: float = 0.0
    monthly_population_factor: float = 0.0
    weekly_manpower: float = 0.0
    mobilization_speed_factor: float = 0.0

    def effective_recruitable_fraction(self) -> float:
        return max(
            0.0,
            (float(self.conscription_fraction) + float(self.conscription_addition))
            * max(0.0, 1.0 + float(self.conscription_factor_modifier)),
        )


@dataclass(frozen=True, slots=True)
class EquipmentFlow:
    date: str
    equipment_id: str
    quantity: float
    source: str = "production"


@dataclass(frozen=True, slots=True)
class TrainingOrder:
    order_id: str
    start_date: str
    quantity: int
    manpower_per_force: float
    equipment_per_force: tuple[tuple[str, float], ...]
    training_time_days: float
    deployment_training_fraction: float = 1.0
    priority: int = 0

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "TrainingOrder":
        eq = raw.get("equipment_per_force", {}) or {}
        if isinstance(eq, Mapping):
            eq = tuple(sorted((str(k), float(v)) for k, v in eq.items()))
        return cls(
            str(raw["order_id"]),
            str(raw["start_date"]),
            int(raw["quantity"]),
            float(raw["manpower_per_force"]),
            tuple(eq),
            float(raw["training_time_days"]),
            float(raw.get("deployment_training_fraction", 1.0)),
            int(raw.get("priority", 0)),
        )


@dataclass(frozen=True, slots=True)
class ForceDemandEvent:
    event_id: str
    date: str
    kind: str
    manpower: float = 0.0
    equipment: tuple[tuple[str, float], ...] = ()
    note: str | None = None

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "ForceDemandEvent":
        eq = raw.get("equipment", {}) or {}
        if isinstance(eq, Mapping):
            eq = tuple(sorted((str(k), float(v)) for k, v in eq.items()))
        return cls(
            str(raw["event_id"]),
            str(raw["date"]),
            str(raw.get("kind", "replacement")),
            float(raw.get("manpower", 0.0)),
            tuple(eq),
            None if raw.get("note") is None else str(raw.get("note")),
        )


@dataclass(slots=True)
class _TrainingUnit:
    order_id: str
    index: int
    start_date: date
    manpower_target: float
    equipment_target: dict[str, float]
    training_required_days: float
    priority: int = 0
    manpower_assigned: float = 0.0
    equipment_assigned: dict[str, float] = field(default_factory=dict)
    training_progress_days: float = 0.0
    deployed_date: str | None = None

    @property
    def unit_id(self) -> str:
        return f"{self.order_id}#{self.index + 1}"

    def manpower_fill(self) -> float:
        return min(1.0, self.manpower_assigned / self.manpower_target) if self.manpower_target > 0 else 1.0

    def equipment_fill(self) -> float:
        if not self.equipment_target:
            return 1.0
        return min(
            min(1.0, self.equipment_assigned.get(k, 0.0) / v) if v > 0 else 1.0
            for k, v in self.equipment_target.items()
        )


@dataclass(frozen=True, slots=True)
class ForceTrainingUnitState:
    order_id: str
    index: int
    start_date: str
    manpower_target: float
    equipment_target: tuple[tuple[str, float], ...]
    training_required_days: float
    priority: int
    manpower_assigned: float
    equipment_assigned: tuple[tuple[str, float], ...]
    training_progress_days: float
    deployed_date: str | None

    @classmethod
    def from_unit(cls, unit: _TrainingUnit) -> "ForceTrainingUnitState":
        return cls(
            unit.order_id,
            int(unit.index),
            unit.start_date.isoformat(),
            float(unit.manpower_target),
            tuple(sorted((str(k), float(v)) for k, v in unit.equipment_target.items())),
            float(unit.training_required_days),
            int(unit.priority),
            float(unit.manpower_assigned),
            tuple(sorted((str(k), float(v)) for k, v in unit.equipment_assigned.items())),
            float(unit.training_progress_days),
            unit.deployed_date,
        )

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "ForceTrainingUnitState":
        return cls(
            order_id=str(raw["order_id"]),
            index=int(raw["index"]),
            start_date=parse_date(raw["start_date"]).isoformat(),
            manpower_target=float(raw["manpower_target"]),
            equipment_target=tuple(sorted((str(k), float(v)) for k, v in dict(raw.get("equipment_target", {}) or raw.get("equipment_target_items", {}) or {}).items()))
                if isinstance(raw.get("equipment_target", ()), Mapping)
                else tuple((str(k), float(v)) for k, v in raw.get("equipment_target", ())),
            training_required_days=float(raw["training_required_days"]),
            priority=int(raw.get("priority", 0)),
            manpower_assigned=float(raw.get("manpower_assigned", 0.0)),
            equipment_assigned=tuple(sorted((str(k), float(v)) for k, v in dict(raw.get("equipment_assigned", {}) or {}).items()))
                if isinstance(raw.get("equipment_assigned", ()), Mapping)
                else tuple((str(k), float(v)) for k, v in raw.get("equipment_assigned", ())),
            training_progress_days=float(raw.get("training_progress_days", 0.0)),
            deployed_date=None if raw.get("deployed_date") is None else parse_date(raw.get("deployed_date")).isoformat(),
        )

    def to_unit(self) -> _TrainingUnit:
        return _TrainingUnit(
            self.order_id,
            self.index,
            parse_date(self.start_date),
            float(self.manpower_target),
            dict(self.equipment_target),
            float(self.training_required_days),
            int(self.priority),
            float(self.manpower_assigned),
            dict(self.equipment_assigned),
            float(self.training_progress_days),
            self.deployed_date,
        )

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["equipment_target"] = dict(self.equipment_target)
        out["equipment_assigned"] = dict(self.equipment_assigned)
        return out


@dataclass(frozen=True, slots=True)
class ForceLedgerContinuation:
    """Exact state at the boundary immediately before ``next_date``.

    Every day strictly before ``next_date`` has been processed exactly once.
    Resuming therefore begins on ``next_date`` and never replays a population,
    weekly-manpower, production-flow, replacement, or training tick.
    """

    start_date: str
    next_date: str
    day_index: int
    initial_population: float
    initial_target_recruitable_manpower: float
    population: float
    mobilized_recruitable_manpower: float
    free_manpower: float
    fielded_manpower: float
    current_policy: ManpowerPolicyChange
    stockpile: tuple[tuple[str, float], ...]
    replacement_manpower_outstanding: float
    replacement_equipment_outstanding: tuple[tuple[str, float], ...]
    replacement_manpower_filled: float
    replacement_equipment_filled: tuple[tuple[str, float], ...]
    units: tuple[ForceTrainingUnitState, ...]
    deployment_log: tuple[dict[str, Any], ...]
    demand_log: tuple[dict[str, Any], ...]
    milestones: tuple[dict[str, Any], ...]
    policy_changes: tuple[dict[str, Any], ...]
    last_deployed: int
    replacements_first: bool
    baseline_fingerprint: str
    engine_fingerprint: str
    continuation_version: str = FORCE_LEDGER_CONTINUATION_VERSION
    continuation_status: str = FORCE_LEDGER_CONTINUATION_STATUS

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "ForceLedgerContinuation":
        policy_raw = raw.get("current_policy")
        if isinstance(policy_raw, ManpowerPolicyChange):
            policy = policy_raw
        elif isinstance(policy_raw, Mapping):
            policy = ManpowerPolicyChange(**dict(policy_raw))
        else:
            raise CampaignModelError("force-ledger continuation is missing current_policy")
        units = tuple(
            x if isinstance(x, ForceTrainingUnitState) else ForceTrainingUnitState.from_mapping(x)
            for x in (raw.get("units", ()) or ())
        )

        def pairs(name: str) -> tuple[tuple[str, float], ...]:
            val = raw.get(name, ()) or ()
            if isinstance(val, Mapping):
                return tuple(sorted((str(k), float(v)) for k, v in val.items()))
            return tuple((str(k), float(v)) for k, v in val)

        return cls(
            start_date=parse_date(raw["start_date"]).isoformat(),
            next_date=parse_date(raw["next_date"]).isoformat(),
            day_index=int(raw["day_index"]),
            initial_population=float(raw["initial_population"]),
            initial_target_recruitable_manpower=float(raw["initial_target_recruitable_manpower"]),
            population=float(raw["population"]),
            mobilized_recruitable_manpower=float(raw["mobilized_recruitable_manpower"]),
            free_manpower=float(raw["free_manpower"]),
            fielded_manpower=float(raw["fielded_manpower"]),
            current_policy=policy,
            stockpile=pairs("stockpile"),
            replacement_manpower_outstanding=float(raw.get("replacement_manpower_outstanding", 0.0)),
            replacement_equipment_outstanding=pairs("replacement_equipment_outstanding"),
            replacement_manpower_filled=float(raw.get("replacement_manpower_filled", 0.0)),
            replacement_equipment_filled=pairs("replacement_equipment_filled"),
            units=units,
            deployment_log=tuple(dict(x) for x in (raw.get("deployment_log", ()) or ())),
            demand_log=tuple(dict(x) for x in (raw.get("demand_log", ()) or ())),
            milestones=tuple(dict(x) for x in (raw.get("milestones", ()) or ())),
            policy_changes=tuple(dict(x) for x in (raw.get("policy_changes", ()) or ())),
            last_deployed=int(raw.get("last_deployed", len(raw.get("deployment_log", ()) or ()))),
            replacements_first=bool(raw.get("replacements_first", True)),
            baseline_fingerprint=str(raw["baseline_fingerprint"]),
            engine_fingerprint=str(raw["engine_fingerprint"]),
            continuation_version=str(raw.get("continuation_version", FORCE_LEDGER_CONTINUATION_VERSION)),
            continuation_status=str(raw.get("continuation_status", FORCE_LEDGER_CONTINUATION_STATUS)),
        )

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = asdict(self)
        out["current_policy"] = asdict(self.current_policy)
        for k in (
            "stockpile",
            "replacement_equipment_outstanding",
            "replacement_equipment_filled",
        ):
            out[k] = dict(getattr(self, k))
        out["units"] = [x.to_dict() for x in self.units]
        if include_fingerprint:
            out["fingerprint"] = fingerprint("forcecontinuation", out)
        return out

    def future_state_dict(self) -> dict[str, Any]:
        """Canonical full continuation state for exact future-equivalence keys."""
        return self.to_dict(include_fingerprint=False)


@dataclass(frozen=True, slots=True)
class ForceLedgerResult:
    start_date: str
    end_date: str
    initial_population: float
    final_population: float
    initial_target_recruitable_manpower: float
    final_target_recruitable_manpower: float
    final_mobilized_recruitable_manpower: float
    final_free_manpower: float
    final_fielded_manpower: float
    final_training_manpower: float
    deployed_forces: int
    queued_forces: int
    unstarted_forces: int
    replacement_manpower_filled: float
    replacement_manpower_outstanding: float
    replacement_equipment_filled: tuple[tuple[str, float], ...]
    replacement_equipment_outstanding: tuple[tuple[str, float], ...]
    final_stockpile: tuple[tuple[str, float], ...]
    deployment_log: tuple[dict[str, Any], ...]
    demand_log: tuple[dict[str, Any], ...]
    milestones: tuple[dict[str, Any], ...]
    policy_changes: tuple[dict[str, Any], ...]
    status: str = FORCE_LEDGER_STATUS

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        for k in ("replacement_equipment_filled", "replacement_equipment_outstanding", "final_stockpile"):
            d[k] = dict(d[k])
        d["fingerprint"] = fingerprint("forceledger", d)
        return d


class ContinuousForceLedger:
    """Dated manpower/training/replacement ledger with exact next-day resumption.

    Formula ownership is deliberately narrow. The engine consumes source-derived
    population/manpower parameters plus explicit production/loss flows. It does
    not calculate combat losses, production, or strategic law legality.
    """

    def __init__(
        self,
        *,
        population_yearly_growth_base: float = 0.015,
        base_mobilization_speed: float = 0.01,
        min_training_manpower: float = 100000.0,
        field_to_training_ratio: float = 0.75,
        base_deployment_training: float = 1.0,
    ):
        self.population_yearly_growth_base = _finite_nonnegative(population_yearly_growth_base, "population_yearly_growth_base")
        self.base_mobilization_speed = _finite_nonnegative(base_mobilization_speed, "base_mobilization_speed")
        self.min_training_manpower = _finite_nonnegative(min_training_manpower, "min_training_manpower")
        self.field_to_training_ratio = _finite_nonnegative(field_to_training_ratio, "field_to_training_ratio")
        self.base_deployment_training = _finite_nonnegative(base_deployment_training, "base_deployment_training")

    @classmethod
    def from_compact(cls, compact: Mapping[str, Any]) -> "ContinuousForceLedger":
        defines = compact.get("defines", {}) or {}
        nc = defines.get("NCountry", {}) or {}
        nm = defines.get("NMilitary", {}) or {}
        nd = defines.get("NDeployment", {}) or {}
        return cls(
            population_yearly_growth_base=float(nc.get("POPULATION_YEARLY_GROWTH_BASE", 0.015)),
            base_mobilization_speed=float(nc.get("BASE_MOBILIZATION_SPEED", 0.01)),
            min_training_manpower=float(nm.get("MIN_POSSIBLE_TRAINING_MANPOWER", 100000.0)),
            field_to_training_ratio=float(nm.get("MIN_FIELD_TO_TRAINING_MANPOWER_RATIO", 0.75)),
            base_deployment_training=float(nd.get("BASE_DEPLOYMENT_TRAINING", 1.0)),
        )

    @staticmethod
    def policy_from_baseline(b: StartingForceBaseline, at: str | date) -> ManpowerPolicyChange:
        return ManpowerPolicyChange(
            parse_date(at).isoformat(),
            b.conscription_law,
            b.conscription_factor,
            b.conscription_addition,
            b.conscription_factor_modifier,
            b.monthly_population_factor,
            b.weekly_manpower,
            b.mobilization_speed_factor,
        )

    def _engine_fingerprint(self) -> str:
        return fingerprint(
            "forceengine",
            {
                "population_yearly_growth_base": self.population_yearly_growth_base,
                "base_mobilization_speed": self.base_mobilization_speed,
                "min_training_manpower": self.min_training_manpower,
                "field_to_training_ratio": self.field_to_training_ratio,
                "base_deployment_training": self.base_deployment_training,
            },
        )

    @staticmethod
    def _baseline_fingerprint(baseline: StartingForceBaseline) -> str:
        raw = baseline.to_dict() if hasattr(baseline, "to_dict") else asdict(baseline)
        raw = dict(raw)
        raw.pop("fingerprint", None)
        return fingerprint("forcebaseline", raw)

    @staticmethod
    def _validate_order(order: TrainingOrder) -> None:
        if order.quantity < 0 or order.manpower_per_force <= 0 or order.training_time_days <= 0 or not 0 < order.deployment_training_fraction <= 1:
            raise CampaignModelError(f"invalid training order {order.order_id}")

    @classmethod
    def _units_from_orders(cls, orders: Sequence[TrainingOrder]) -> list[_TrainingUnit]:
        seen_orders: set[str] = set()
        units: list[_TrainingUnit] = []
        for order in orders:
            cls._validate_order(order)
            if not order.order_id or order.order_id in seen_orders:
                raise CampaignModelError("training order IDs must be unique and nonblank")
            seen_orders.add(order.order_id)
            for i in range(order.quantity):
                units.append(
                    _TrainingUnit(
                        order.order_id,
                        i,
                        parse_date(order.start_date),
                        float(order.manpower_per_force),
                        dict(order.equipment_per_force),
                        float(order.training_time_days) * float(order.deployment_training_fraction),
                        int(order.priority),
                    )
                )
        units.sort(key=lambda u: (u.priority, u.start_date, u.order_id, u.index))
        return units

    def initialize(
        self,
        *,
        baseline: StartingForceBaseline,
        start_date: str | date,
        training_orders: Sequence[TrainingOrder | Mapping[str, Any]] = (),
        initial_stockpile: Mapping[str, float] | None = None,
        replacements_first: bool = True,
    ) -> ForceLedgerContinuation:
        start = parse_date(start_date)
        orders = [x if isinstance(x, TrainingOrder) else TrainingOrder.from_mapping(x) for x in training_orders]
        units = self._units_from_orders(orders)
        population = float(baseline.core_population + baseline.noncore_population)
        current = self.policy_from_baseline(baseline, start)
        initial_target = self._target_recruitable(population, current, baseline)
        mobilized = initial_target
        fielded = float(baseline.total_starting_committed_manpower)
        free = max(0.0, mobilized - fielded)
        stock = {str(k): _finite_nonnegative(v, f"initial stockpile {k}") for k, v in (initial_stockpile or {}).items()}
        return ForceLedgerContinuation(
            start_date=start.isoformat(),
            next_date=start.isoformat(),
            day_index=0,
            initial_population=population,
            initial_target_recruitable_manpower=initial_target,
            population=population,
            mobilized_recruitable_manpower=mobilized,
            free_manpower=free,
            fielded_manpower=fielded,
            current_policy=current,
            stockpile=tuple(sorted(stock.items())),
            replacement_manpower_outstanding=0.0,
            replacement_equipment_outstanding=(),
            replacement_manpower_filled=0.0,
            replacement_equipment_filled=(),
            units=tuple(ForceTrainingUnitState.from_unit(x) for x in units),
            deployment_log=(),
            demand_log=(),
            milestones=(),
            policy_changes=(),
            last_deployed=0,
            replacements_first=bool(replacements_first),
            baseline_fingerprint=self._baseline_fingerprint(baseline),
            engine_fingerprint=self._engine_fingerprint(),
        )

    @staticmethod
    def _target_recruitable(population: float, policy: ManpowerPolicyChange, baseline: StartingForceBaseline) -> float:
        total0 = float(baseline.core_population + baseline.noncore_population)
        core_share = float(baseline.core_population / total0) if total0 > 0 else 0.0
        noncore_share = 1.0 - core_share
        core = population * core_share
        noncore = population * noncore_share
        frac = policy.effective_recruitable_fraction()
        return core * frac + noncore * float(baseline.noncore_access_factor) * frac

    def _validate_continuation(self, continuation: ForceLedgerContinuation, baseline: StartingForceBaseline) -> None:
        if continuation.continuation_version != FORCE_LEDGER_CONTINUATION_VERSION:
            raise CampaignModelError(
                f"unsupported force-ledger continuation version {continuation.continuation_version!r}; expected {FORCE_LEDGER_CONTINUATION_VERSION!r}"
            )
        if continuation.baseline_fingerprint != self._baseline_fingerprint(baseline):
            raise CampaignModelError("force-ledger continuation baseline fingerprint mismatch")
        if continuation.engine_fingerprint != self._engine_fingerprint():
            raise CampaignModelError("force-ledger continuation engine fingerprint mismatch")
        if continuation.day_index < 0:
            raise CampaignModelError("force-ledger continuation day_index must be nonnegative")
        if parse_date(continuation.next_date) != parse_date(continuation.start_date) + timedelta(days=int(continuation.day_index)):
            raise CampaignModelError("force-ledger continuation next_date/day_index mismatch")

    @staticmethod
    def _coerce_flows(values: Sequence[EquipmentFlow | Mapping[str, Any]]) -> list[EquipmentFlow]:
        out = []
        for x in values:
            item = x if isinstance(x, EquipmentFlow) else EquipmentFlow(str(x["date"]), str(x["equipment_id"]), float(x["quantity"]), str(x.get("source", "production")))
            _finite_nonnegative(item.quantity, "equipment flow quantity")
            out.append(item)
        return out

    @staticmethod
    def _coerce_demands(values: Sequence[ForceDemandEvent | Mapping[str, Any]]) -> list[ForceDemandEvent]:
        out = []
        for x in values:
            item = x if isinstance(x, ForceDemandEvent) else ForceDemandEvent.from_mapping(x)
            _finite_nonnegative(item.manpower, "demand manpower")
            for k, v in item.equipment:
                _finite_nonnegative(v, f"demand equipment {k}")
            out.append(item)
        return out

    @staticmethod
    def _coerce_policies(values: Sequence[ManpowerPolicyChange | Mapping[str, Any]]) -> list[ManpowerPolicyChange]:
        return [x if isinstance(x, ManpowerPolicyChange) else ManpowerPolicyChange(**x) for x in values]

    def advance(
        self,
        continuation: ForceLedgerContinuation | Mapping[str, Any],
        *,
        baseline: StartingForceBaseline,
        end_date: str | date,
        equipment_flows: Sequence[EquipmentFlow | Mapping[str, Any]] = (),
        demand_events: Sequence[ForceDemandEvent | Mapping[str, Any]] = (),
        policy_changes: Sequence[ManpowerPolicyChange | Mapping[str, Any]] = (),
        new_training_orders: Sequence[TrainingOrder | Mapping[str, Any]] = (),
    ) -> ForceLedgerContinuation:
        state = continuation if isinstance(continuation, ForceLedgerContinuation) else ForceLedgerContinuation.from_mapping(continuation)
        self._validate_continuation(state, baseline)
        start = parse_date(state.next_date)
        end = parse_date(end_date)
        if end < start:
            return state

        units = [x.to_unit() for x in state.units]
        existing_order_ids = {x.order_id for x in units}
        if new_training_orders:
            orders = [x if isinstance(x, TrainingOrder) else TrainingOrder.from_mapping(x) for x in new_training_orders]
            for order in orders:
                if order.order_id in existing_order_ids:
                    raise CampaignModelError(f"duplicate resumed training order ID {order.order_id!r}")
                if parse_date(order.start_date) < start:
                    raise CampaignModelError(f"new resumed training order {order.order_id!r} starts before continuation next_date")
            units.extend(self._units_from_orders(orders))
            units.sort(key=lambda u: (u.priority, u.start_date, u.order_id, u.index))

        flows = self._coerce_flows(equipment_flows)
        demands = self._coerce_demands(demand_events)
        policies = self._coerce_policies(policy_changes)
        # Preserve v0.2 one-shot semantics on the first processed day: when no
        # explicit policy exists on/before start, the baseline policy appears in
        # the policy log at start. Resumed segments never synthesize it again.
        if state.day_index == 0:
            policies_sorted = sorted(policies, key=lambda x: parse_date(x.date))
            if not policies_sorted or parse_date(policies_sorted[0].date) > start:
                policies.append(self.policy_from_baseline(baseline, start))

        flow_by: dict[date, list[EquipmentFlow]] = {}
        demand_by: dict[date, list[ForceDemandEvent]] = {}
        policy_by: dict[date, list[ManpowerPolicyChange]] = {}
        for x in flows:
            dx = parse_date(x.date)
            if start <= dx <= end:
                flow_by.setdefault(dx, []).append(x)
        for x in demands:
            dx = parse_date(x.date)
            if start <= dx <= end:
                demand_by.setdefault(dx, []).append(x)
        for x in policies:
            dx = parse_date(x.date)
            if start <= dx <= end:
                policy_by.setdefault(dx, []).append(x)

        population = float(state.population)
        mobilized = float(state.mobilized_recruitable_manpower)
        free = float(state.free_manpower)
        fielded = float(state.fielded_manpower)
        current = state.current_policy
        stock = dict(state.stockpile)
        repl_mp = float(state.replacement_manpower_outstanding)
        repl_eq = dict(state.replacement_equipment_outstanding)
        repl_mp_filled = float(state.replacement_manpower_filled)
        repl_eq_filled = dict(state.replacement_equipment_filled)
        deployment_log = [dict(x) for x in state.deployment_log]
        demand_log = [dict(x) for x in state.demand_log]
        milestones = [dict(x) for x in state.milestones]
        policy_log = [dict(x) for x in state.policy_changes]
        last_deployed = int(state.last_deployed)
        day_index = int(state.day_index)
        d = start

        while d <= end:
            if d in policy_by:
                current = policy_by[d][-1]
                policy_log.append(
                    {
                        "date": d.isoformat(),
                        "conscription_law": current.conscription_law,
                        "effective_recruitable_fraction": current.effective_recruitable_fraction(),
                        "mobilization_speed_factor": current.mobilization_speed_factor,
                    }
                )
            daily_growth = self.population_yearly_growth_base * max(0.0, 1.0 + float(current.monthly_population_factor)) / 365.0
            population *= 1.0 + daily_growth
            tgt = self._target_recruitable(population, current, baseline)
            if mobilized < tgt:
                newly_mobilized = min(
                    tgt - mobilized,
                    tgt * self.base_mobilization_speed * max(0.0, 1.0 + float(current.mobilization_speed_factor)),
                )
                mobilized += newly_mobilized
                free += newly_mobilized
            if day_index % 7 == 0 and current.weekly_manpower:
                free = max(0.0, free + float(current.weekly_manpower))
                mobilized += float(current.weekly_manpower)

            for flow in flow_by.get(d, ()):
                stock[flow.equipment_id] = stock.get(flow.equipment_id, 0.0) + float(flow.quantity)
            for ev in demand_by.get(d, ()):
                repl_mp += float(ev.manpower)
                for k, v in ev.equipment:
                    repl_eq[k] = repl_eq.get(k, 0.0) + float(v)
                fielded = max(0.0, fielded - float(ev.manpower))
                demand_log.append(
                    {
                        "event_id": ev.event_id,
                        "date": d.isoformat(),
                        "kind": ev.kind,
                        "manpower": ev.manpower,
                        "equipment": dict(ev.equipment),
                        "note": ev.note,
                    }
                )

            def fulfill_replacements() -> None:
                nonlocal free, repl_mp, repl_mp_filled, fielded
                if repl_mp > 0 and free > 0:
                    q = min(repl_mp, free)
                    repl_mp -= q
                    free -= q
                    repl_mp_filled += q
                    fielded += q
                for k in list(repl_eq):
                    if repl_eq[k] <= 0:
                        continue
                    q = min(repl_eq[k], stock.get(k, 0.0))
                    repl_eq[k] -= q
                    stock[k] = stock.get(k, 0.0) - q
                    repl_eq_filled[k] = repl_eq_filled.get(k, 0.0) + q

            if state.replacements_first:
                fulfill_replacements()
            training_capacity = max(self.min_training_manpower, self.field_to_training_ratio * fielded)
            training_assigned = sum(u.manpower_assigned for u in units if u.deployed_date is None)
            for unit in units:
                if unit.deployed_date is not None or d < unit.start_date:
                    continue
                capacity_left = max(0.0, training_capacity - training_assigned)
                mp_need = max(0.0, unit.manpower_target - unit.manpower_assigned)
                if mp_need and free and capacity_left:
                    q = min(mp_need, free, capacity_left)
                    unit.manpower_assigned += q
                    free -= q
                    training_assigned += q
                for k, v in unit.equipment_target.items():
                    need = max(0.0, v - unit.equipment_assigned.get(k, 0.0))
                    if need and stock.get(k, 0.0) > 0:
                        q = min(need, stock.get(k, 0.0))
                        unit.equipment_assigned[k] = unit.equipment_assigned.get(k, 0.0) + q
                        stock[k] -= q
                fill = min(unit.manpower_fill(), unit.equipment_fill())
                unit.training_progress_days += self.base_deployment_training * fill
                if (
                    unit.training_progress_days + 1e-12 >= unit.training_required_days
                    and unit.manpower_fill() >= 1 - 1e-9
                    and unit.equipment_fill() >= 1 - 1e-9
                ):
                    unit.deployed_date = d.isoformat()
                    fielded += unit.manpower_assigned
                    training_assigned -= unit.manpower_assigned
                    deployment_log.append(
                        {
                            "unit_id": unit.unit_id,
                            "order_id": unit.order_id,
                            "date": d.isoformat(),
                            "training_progress_days": unit.training_progress_days,
                            "manpower": unit.manpower_assigned,
                            "equipment": dict(unit.equipment_assigned),
                        }
                    )
            if not state.replacements_first:
                fulfill_replacements()
            deployed = len(deployment_log)
            if deployed != last_deployed:
                milestones.append(
                    {
                        "date": d.isoformat(),
                        "deployed_forces": deployed,
                        "free_manpower": free,
                        "fielded_manpower": fielded,
                        "training_manpower": sum(u.manpower_assigned for u in units if u.deployed_date is None),
                    }
                )
                last_deployed = deployed
            d += timedelta(days=1)
            day_index += 1

        return ForceLedgerContinuation(
            start_date=state.start_date,
            next_date=d.isoformat(),
            day_index=day_index,
            initial_population=state.initial_population,
            initial_target_recruitable_manpower=state.initial_target_recruitable_manpower,
            population=population,
            mobilized_recruitable_manpower=mobilized,
            free_manpower=free,
            fielded_manpower=fielded,
            current_policy=current,
            stockpile=tuple(sorted((str(k), float(v)) for k, v in stock.items() if abs(float(v)) > 1e-12)),
            replacement_manpower_outstanding=repl_mp,
            replacement_equipment_outstanding=tuple(sorted((str(k), max(0.0, float(v))) for k, v in repl_eq.items() if float(v) > 1e-9)),
            replacement_manpower_filled=repl_mp_filled,
            replacement_equipment_filled=tuple(sorted((str(k), float(v)) for k, v in repl_eq_filled.items())),
            units=tuple(ForceTrainingUnitState.from_unit(x) for x in units),
            deployment_log=tuple(deployment_log),
            demand_log=tuple(demand_log),
            milestones=tuple(milestones),
            policy_changes=tuple(policy_log),
            last_deployed=last_deployed,
            replacements_first=state.replacements_first,
            baseline_fingerprint=state.baseline_fingerprint,
            engine_fingerprint=state.engine_fingerprint,
        )

    def result(self, continuation: ForceLedgerContinuation | Mapping[str, Any], *, baseline: StartingForceBaseline) -> ForceLedgerResult:
        state = continuation if isinstance(continuation, ForceLedgerContinuation) else ForceLedgerContinuation.from_mapping(continuation)
        self._validate_continuation(state, baseline)
        if state.day_index <= 0:
            raise CampaignModelError("cannot materialize force-ledger result before any day has been processed")
        units = [x.to_unit() for x in state.units]
        final_training = sum(u.manpower_assigned for u in units if u.deployed_date is None)
        final_target = self._target_recruitable(float(state.population), state.current_policy, baseline)
        started = sum(1 for u in units if u.manpower_assigned > 0 or u.equipment_assigned)
        deployed = len(state.deployment_log)
        end = parse_date(state.next_date) - timedelta(days=1)
        return ForceLedgerResult(
            state.start_date,
            end.isoformat(),
            state.initial_population,
            state.population,
            state.initial_target_recruitable_manpower,
            final_target,
            state.mobilized_recruitable_manpower,
            state.free_manpower,
            state.fielded_manpower,
            final_training,
            deployed,
            started - deployed,
            len(units) - started,
            state.replacement_manpower_filled,
            state.replacement_manpower_outstanding,
            state.replacement_equipment_filled,
            state.replacement_equipment_outstanding,
            state.stockpile,
            state.deployment_log,
            state.demand_log,
            state.milestones,
            state.policy_changes,
        )

    def run(
        self,
        *,
        baseline: StartingForceBaseline,
        start_date: str | date,
        end_date: str | date,
        training_orders: Sequence[TrainingOrder | Mapping[str, Any]] = (),
        equipment_flows: Sequence[EquipmentFlow | Mapping[str, Any]] = (),
        demand_events: Sequence[ForceDemandEvent | Mapping[str, Any]] = (),
        policy_changes: Sequence[ManpowerPolicyChange | Mapping[str, Any]] = (),
        initial_stockpile: Mapping[str, float] | None = None,
        replacements_first: bool = True,
    ) -> ForceLedgerResult:
        start = parse_date(start_date)
        end = parse_date(end_date)
        if end < start:
            raise CampaignModelError("force ledger end_date precedes start_date")
        state = self.initialize(
            baseline=baseline,
            start_date=start,
            training_orders=training_orders,
            initial_stockpile=initial_stockpile,
            replacements_first=replacements_first,
        )
        state = self.advance(
            state,
            baseline=baseline,
            end_date=end,
            equipment_flows=equipment_flows,
            demand_events=demand_events,
            policy_changes=policy_changes,
        )
        return self.result(state, baseline=baseline)


def equipment_flows_from_macro_history(
    history: Sequence[Mapping[str, Any]],
    *,
    equipment_ids: Iterable[str] | None = None,
    source: str = "macro-daily-history",
) -> tuple[EquipmentFlow, ...]:
    """Translate Macro v0.5 daily production rows into exact dated equipment flows."""
    allowed = None if equipment_ids is None else {str(x) for x in equipment_ids}
    out = []
    for i, row in enumerate(history or ()):
        if not isinstance(row, Mapping):
            raise CampaignModelError(f"macro history row {i} must be a mapping")
        d = parse_date(row.get("date"))
        raw = row.get("production", ()) or ()
        items = raw.items() if isinstance(raw, Mapping) else raw
        for pair in items:
            if isinstance(raw, Mapping):
                k, v = pair
            else:
                if isinstance(pair, (str, bytes)) or not isinstance(pair, Sequence) or len(pair) != 2:
                    raise CampaignModelError(f"macro history production row {i} contains malformed entry")
                k, v = pair
            eid = str(k)
            q = _finite_nonnegative(v, f"macro history production {eid}")
            if q <= 0 or (allowed is not None and eid not in allowed):
                continue
            out.append(EquipmentFlow(d.isoformat(), eid, q, source))
    return tuple(out)


def linear_equipment_flows(
    *,
    start_date: str | date,
    end_date: str | date,
    final_quantities: Mapping[str, float],
    source: str = "macro-window-linearized",
) -> tuple[EquipmentFlow, ...]:
    """Convert a known production-window total into daily flows.

    This helper is intentionally labelled linearized and is useful only when a
    Macro daily history is unavailable. Authoritative acceptance should prefer
    exact Macro-history-derived flows.
    """
    a = parse_date(start_date)
    b = parse_date(end_date)
    days = (b - a).days + 1
    if days <= 0:
        raise CampaignModelError("invalid flow window")
    out = []
    for i in range(days):
        d = (a + timedelta(days=i)).isoformat()
        for k, v in final_quantities.items():
            out.append(EquipmentFlow(d, str(k), float(v) / days, source))
    return tuple(out)

