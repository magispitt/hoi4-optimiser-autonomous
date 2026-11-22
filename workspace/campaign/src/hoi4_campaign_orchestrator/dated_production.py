

from __future__ import annotations

"""Dated Macro-integrated production-program search.

This layer composes, but does not duplicate, existing owners:
- Research/strategy supplies dated unlock legality.
- Macro v0.5 owns construction/production/resources/trade arithmetic.
- ContinuousForceLedger owns manpower/training/replacement state.
- specialist combat oracles own combat valuation.

The search layer owns only declared-program validation, exact Macro-history ->
force-ledger handoff, robust scenario aggregation and Pareto pruning.
"""

from dataclasses import asdict, dataclass, field
from datetime import date
from math import isfinite
from typing import Any, Callable, Mapping, Sequence

from .fixed_budget import RobustMetric, aggregate_robust_metrics, robust_pareto
from .force_ledger import (
    ContinuousForceLedger, EquipmentFlow, ForceDemandEvent, ManpowerPolicyChange,
    TrainingOrder, equipment_flows_from_macro_history,
)
from .fieldability import StartingForceBaseline
from .model import CampaignModelError, parse_date, fingerprint

DATED_PRODUCTION_VERSION = "0.1.0"
DATED_PRODUCTION_STATUS = "DATED_MACRO_INTEGRATED_CROSS_DOMAIN_PRODUCTION_SEARCH"
DATED_PRODUCTION_BOUNDARY = "DECLARED_PROGRAM_UNIVERSE_WITH_EXACT_MACRO_DAILY_FLOW_HANDOFF"


class DatedProductionError(CampaignModelError):
    pass


def _mapping(value: Any, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise DatedProductionError(f"{name} must be a mapping")
    return value


def _seq(value: Any, name: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise DatedProductionError(f"{name} must be a sequence")
    return value


@dataclass(frozen=True, slots=True)
class DatedProductionProgram:
    program_id: str
    macro_payload: Mapping[str, Any]
    training_orders: tuple[Mapping[str, Any], ...] = ()
    unlock_dates: tuple[tuple[str, str], ...] = ()
    tracked_equipment_ids: tuple[str, ...] = ()
    initial_stockpile: tuple[tuple[str, float], ...] = ()
    policy_changes: tuple[Mapping[str, Any], ...] = ()
    demand_events: tuple[Mapping[str, Any], ...] = ()
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not isinstance(self.program_id, str) or not self.program_id.strip():
            raise DatedProductionError("program_id must be nonblank")
        payload = _mapping(self.macro_payload, "macro_payload")
        start = parse_date(payload.get("start_date"))
        end = parse_date(payload.get("end_date"))
        if end < start:
            raise DatedProductionError("macro end_date precedes start_date")
        unlock = {str(k): parse_date(v) for k, v in self.unlock_dates}
        if len(unlock) != len(self.unlock_dates):
            raise DatedProductionError("unlock_dates contains duplicate equipment IDs")
        seen_lines: set[str] = set()
        for i, raw in enumerate(_seq(payload.get("production_lines", ()) or (), "production_lines")):
            line = _mapping(raw, f"production_lines[{i}]")
            line_id = str(line.get("line_id", "")).strip()
            equipment_id = str(line.get("equipment_id", "")).strip()
            if not line_id or not equipment_id:
                raise DatedProductionError(f"production_lines[{i}] requires line_id/equipment_id")
            if line_id in seen_lines:
                raise DatedProductionError(f"duplicate production line_id {line_id!r}")
            seen_lines.add(line_id)
            line_start = parse_date(line.get("start_date") or start)
            if line_start < start or line_start > end:
                raise DatedProductionError(f"production line {line_id!r} starts outside Macro window")
            if equipment_id in unlock and line_start < unlock[equipment_id]:
                raise DatedProductionError(
                    f"production line {line_id!r} starts {line_start} before {equipment_id!r} unlock {unlock[equipment_id]}"
                )
        for i, raw in enumerate(self.training_orders):
            order = _mapping(raw, f"training_orders[{i}]")
            d = parse_date(order.get("start_date"))
            if d > end:
                raise DatedProductionError(f"training order {order.get('order_id', i)!r} begins after evaluation window")
        for k, v in self.initial_stockpile:
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not isfinite(float(v)) or float(v) < 0:
                raise DatedProductionError(f"initial_stockpile[{k!r}] must be finite and nonnegative")

    @property
    def start_date(self) -> date:
        return parse_date(self.macro_payload["start_date"])

    @property
    def end_date(self) -> date:
        return parse_date(self.macro_payload["end_date"])

    @property
    def unlock_map(self) -> dict[str, str]:
        return dict(self.unlock_dates)

    def to_dict(self) -> dict[str, Any]:
        return {
            "program_id": self.program_id,
            "macro_payload": dict(self.macro_payload),
            "training_orders": [dict(x) for x in self.training_orders],
            "unlock_dates": dict(self.unlock_dates),
            "tracked_equipment_ids": list(self.tracked_equipment_ids),
            "initial_stockpile": dict(self.initial_stockpile),
            "policy_changes": [dict(x) for x in self.policy_changes],
            "demand_events": [dict(x) for x in self.demand_events],
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class DatedProductionSearchResult:
    status: str
    model_version: str
    program_count: int
    scenario_count: int
    metrics: tuple[dict[str, Any], ...]
    rows: tuple[dict[str, Any], ...]
    pareto_frontier: tuple[dict[str, Any], ...]
    boundary: str = DATED_PRODUCTION_BOUNDARY

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["fingerprint"] = fingerprint("datedproduction", out)
        return out


def macro_resource_diagnostics(macro_result: Mapping[str, Any]) -> dict[str, float]:
    shortage_days = 0.0
    shortage_unit_days = 0.0
    trade_civ_days = 0.0
    min_factor = 1.0
    for i, raw in enumerate(macro_result.get("history", ()) or ()):
        row = _mapping(raw, f"macro history[{i}]")
        shortage = dict(row.get("resource_shortage", ()) or ())
        amount = sum(max(0.0, float(v)) for v in shortage.values())
        if amount > 1e-12:
            shortage_days += 1.0
            shortage_unit_days += amount
        factors = dict(row.get("line_resource_factor", ()) or ())
        if factors:
            min_factor = min(min_factor, *(float(v) for v in factors.values()))
        trade_civ_days += float(row.get("trade_factory_cost", 0.0) or 0.0)
    return {
        "resource_shortage_days": shortage_days,
        "resource_shortage_unit_days": shortage_unit_days,
        "trade_civ_days": trade_civ_days,
        "minimum_line_resource_factor": min_factor,
    }


def force_ledger_from_macro(
    program: DatedProductionProgram,
    macro_result: Mapping[str, Any],
    *,
    baseline: StartingForceBaseline,
    compact: Mapping[str, Any],
    ledger_start_date: str | date | None = None,
    carry_stockpile_as_flow_date: str | date | None = None,
) -> dict[str, Any]:
    """Consume exact Macro daily production in the force ledger without smoothing."""
    flows = list(equipment_flows_from_macro_history(
        macro_result.get("history", ()) or (),
        equipment_ids=program.tracked_equipment_ids or None,
        source="macro-v0.5-daily-history",
    ))
    if carry_stockpile_as_flow_date is not None:
        d = parse_date(carry_stockpile_as_flow_date).isoformat()
        for k, v in program.initial_stockpile:
            if float(v) > 0:
                flows.append(EquipmentFlow(d, str(k), float(v), "pre-window-macro-stockpile-carry"))
        initial_stockpile: Mapping[str, float] = {}
    else:
        initial_stockpile = dict(program.initial_stockpile)
    engine = ContinuousForceLedger.from_compact(compact)
    result = engine.run(
        baseline=baseline,
        start_date=ledger_start_date or program.start_date,
        end_date=program.end_date,
        training_orders=[TrainingOrder.from_mapping(x) for x in program.training_orders],
        equipment_flows=flows,
        demand_events=[ForceDemandEvent.from_mapping(x) for x in program.demand_events],
        policy_changes=[ManpowerPolicyChange(**x) for x in program.policy_changes],
        initial_stockpile=initial_stockpile,
    )
    return result.to_dict()


class MacroIntegratedProductionSearchEngine:
    """Evaluate every declared dated production program through Macro and force state."""

    def __init__(self, metrics: Sequence[RobustMetric]):
        self.metrics = tuple(metrics)
        if not self.metrics:
            raise DatedProductionError("at least one metric is required")

    def run(
        self,
        *,
        programs: Sequence[DatedProductionProgram],
        scenario_ids: Sequence[str],
        macro_runner: Callable[[DatedProductionProgram], Mapping[str, Any]],
        force_runner: Callable[[DatedProductionProgram, Mapping[str, Any]], Mapping[str, Any]],
        evaluator: Callable[[DatedProductionProgram, str, Mapping[str, Any], Mapping[str, Any]], Mapping[str, Any]],
    ) -> DatedProductionSearchResult:
        ps = tuple(programs)
        if not ps:
            raise DatedProductionError("programs must not be empty")
        ids = [p.program_id for p in ps]
        if len(ids) != len(set(ids)):
            raise DatedProductionError("program_id values must be unique")
        sids = tuple(str(x) for x in scenario_ids)
        if not sids or len(sids) != len(set(sids)):
            raise DatedProductionError("scenario_ids must be unique and nonempty")
        rows: list[dict[str, Any]] = []
        for p in ps:
            macro = dict(macro_runner(p))
            if not macro.get("history"):
                raise DatedProductionError(f"program {p.program_id!r} Macro result has no daily history")
            force = dict(force_runner(p, macro))
            variants = []
            for sid in sids:
                raw = dict(evaluator(p, sid, macro, force))
                raw["scenario_id"] = sid
                variants.append(raw)
            robust = aggregate_robust_metrics(variants, self.metrics)
            row = {
                "program_id": p.program_id,
                "program": p.to_dict(),
                "macro_summary": {
                    "start_date": macro.get("start_date"), "end_date": macro.get("end_date"),
                    "final_civ": macro.get("final_civ"), "final_mil": macro.get("final_mil"),
                    "final_dockyards": macro.get("final_dockyards"),
                    "stockpiles": dict(macro.get("stockpiles", ()) or ()),
                    **macro_resource_diagnostics(macro),
                },
                "force_result": force,
                "variants": variants,
                "robust_metrics": dict(robust),
                **robust,
            }
            rows.append(row)
        frontier = robust_pareto(rows, self.metrics)
        return DatedProductionSearchResult(
            DATED_PRODUCTION_STATUS, DATED_PRODUCTION_VERSION, len(ps), len(sids),
            tuple(asdict(x) for x in self.metrics), tuple(rows), frontier,
        )

