from __future__ import annotations

"""Bounded save-root Macro date-turn owner for HOI4 1.19.2 v0.89.

This module deliberately uses authoritative saved pre-gain speed/cost counters. It
is separate from the planning MacroOracle and does not reconstruct factory output,
production efficiency, allocation, routing, or stockpile changes.
"""

from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation, ROUND_FLOOR
from typing import Any, Mapping

from .owner_transition import (
    STATUS_EXECUTED,
    STATUS_UNRESOLVED_DEPENDENCY,
    STATUS_ILLEGAL_OR_MALFORMED_INPUT,
    STATUS_COMPLETION_OR_BOUNDARY,
    EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE,
    EXACTNESS_UNRESOLVED_FAIL_CLOSED,
)

GAME_VERSION = "1.19.2"
MACRO_DATE_TURN_VERSION = "0.1.0-candidate"
DATE_TURN_PHASE = "DATE_TURN_BATCH"
POST_TURN_PHASE = "POST_TURN_HOUSEKEEPING"

# Compatibility names used by owner-focused tests and sibling candidate owners.
STATUS_APPLIED = STATUS_EXECUTED
STATUS_BLOCKED = STATUS_UNRESOLVED_DEPENDENCY
STATUS_BOUNDARY = STATUS_COMPLETION_OR_BOUNDARY
EXACTNESS_BOUNDED_CANDIDATE = EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE
EXACTNESS_FAIL_CLOSED = EXACTNESS_UNRESOLVED_FAIL_CLOSED

CONSTRUCTION_COMPLETION_BOUNDARY = "CONSTRUCTION_COMPLETION_BOUNDARY"
SHIP_COMPLETION_BOUNDARY = "SHIP_COMPLETION_BOUNDARY"
AUTOMATIC_DOCKYARD_ALLOCATION_UNRESOLVED = "AUTOMATIC_DOCKYARD_ALLOCATION_UNRESOLVED"
MALFORMED_MACRO_DATE_TURN_STATE = "MALFORMED_MACRO_DATE_TURN_STATE"
UNSUPPORTED_CONSTRUCTION_PROFILE = "UNSUPPORTED_CONSTRUCTION_PROFILE"
UNSUPPORTED_MILITARY_PRODUCTION_PROFILE = "UNSUPPORTED_MILITARY_PRODUCTION_PROFILE"
UNSUPPORTED_NAVAL_PRODUCTION_PROFILE = "UNSUPPORTED_NAVAL_PRODUCTION_PROFILE"

SUPPORTED_CONSTRUCTION_LINES = frozenset({2696, 3136, 3137})
SUPPORTED_MILITARY_LINES = frozenset({9, 706, 11, 10, 13, 12, 14, 1630, 15, 16, 334, 363, 364, 380, 1629})
SUPPORTED_NAVAL_LINES = frozenset({718, 972, 1199})


def _dec(value: Any, field: str) -> Decimal:
    if isinstance(value, bool):
        raise ValueError(f"{field} must be finite numeric")
    try:
        out = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{field} must be finite numeric") from exc
    if not out.is_finite():
        raise ValueError(f"{field} must be finite numeric")
    return out


def _serialize(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, tuple):
        return [_serialize(x) for x in value]
    if isinstance(value, list):
        return [_serialize(x) for x in value]
    if isinstance(value, dict):
        return {k: _serialize(v) for k, v in value.items()}
    return value


@dataclass(frozen=True, slots=True)
class MacroDateTurnResult:
    status: str
    exactness_class: str
    mutations: tuple[Mapping[str, Any], ...]
    events: tuple[Mapping[str, Any], ...]
    blocker_reason: str | None
    model_version: str
    phase: str
    line_kind: str
    line_id: int
    progress_before: Decimal | None
    saved_speed_before: Decimal | None
    progress_after: Decimal | None
    completed_units: int = 0

    @property
    def execution_continues(self) -> bool:
        return self.status == STATUS_EXECUTED

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))


def _blocked(kind: str, line_id: int, reason: str, *, before: Decimal | None = None,
             speed: Decimal | None = None, status: str = STATUS_UNRESOLVED_DEPENDENCY,
             events: tuple[Mapping[str, Any], ...] = ()) -> MacroDateTurnResult:
    return MacroDateTurnResult(status, EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE, (), events,
                               reason, MACRO_DATE_TURN_VERSION, DATE_TURN_PHASE, kind,
                               line_id, before, speed, None, 0)


def _malformed(kind: str, line_id: int, message: str) -> MacroDateTurnResult:
    return MacroDateTurnResult(
        STATUS_ILLEGAL_OR_MALFORMED_INPUT,
        EXACTNESS_UNRESOLVED_FAIL_CLOSED,
        (),
        ({"type": MALFORMED_MACRO_DATE_TURN_STATE, "line_kind": kind, "line_id": line_id, "message": message},),
        MALFORMED_MACRO_DATE_TURN_STATE,
        MACRO_DATE_TURN_VERSION,
        DATE_TURN_PHASE,
        kind,
        line_id,
        None,
        None,
        None,
        0,
    )


@dataclass(frozen=True, slots=True)
class ConstructionDateTurnInput:
    line_id: int
    progress_before: Any
    saved_speed_before: Any
    saved_cost_before: Any
    active_factories: int
    remaining_quantity: int
    game_version: str = GAME_VERSION


def apply_construction_date_turn(inp: ConstructionDateTurnInput) -> MacroDateTurnResult:
    if inp.game_version != GAME_VERSION:
        return _malformed("construction", inp.line_id, f"game version mismatch: expected {GAME_VERSION}")
    if inp.line_id not in SUPPORTED_CONSTRUCTION_LINES:
        return _blocked("construction", inp.line_id, UNSUPPORTED_CONSTRUCTION_PROFILE)
    try:
        before = _dec(inp.progress_before, "progress_before")
        speed = _dec(inp.saved_speed_before, "saved_speed_before")
        cost = _dec(inp.saved_cost_before, "saved_cost_before")
    except ValueError as exc:
        return _malformed("construction", inp.line_id, str(exc))
    if before < 0 or speed < 0 or cost <= 0 or isinstance(inp.active_factories, bool) or inp.active_factories <= 0:
        return _malformed("construction", inp.line_id, "construction progress/speed/cost/factories are invalid")
    if isinstance(inp.remaining_quantity, bool) or inp.remaining_quantity <= 0:
        return _malformed("construction", inp.line_id, "remaining_quantity must be positive integer")
    after = before + speed
    if after >= cost:
        event = ({"type": CONSTRUCTION_COMPLETION_BOUNDARY, "line_id": inp.line_id,
                  "progress_before": before, "applied_delta": speed, "threshold": cost},)
        return _blocked("construction", inp.line_id, CONSTRUCTION_COMPLETION_BOUNDARY,
                        before=before, speed=speed, status=STATUS_COMPLETION_OR_BOUNDARY, events=event)
    return MacroDateTurnResult(
        STATUS_EXECUTED, EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE,
        ({"field": "produced_progress", "line_kind": "construction", "line_id": inp.line_id,
          "before": before, "after": after},),
        ({"type": "CONSTRUCTION_DATE_TURN_OUTPUT", "line_id": inp.line_id, "applied_saved_speed": speed},),
        None, MACRO_DATE_TURN_VERSION, DATE_TURN_PHASE, "construction", inp.line_id,
        before, speed, after, 0,
    )


@dataclass(frozen=True, slots=True)
class MilitaryProductionDateTurnInput:
    line_id: int
    equipment_model_id: int
    progress_before: Any
    saved_speed_before: Any
    saved_cost_before: Any
    active_factories: int
    game_version: str = GAME_VERSION


def apply_military_production_date_turn(inp: MilitaryProductionDateTurnInput) -> MacroDateTurnResult:
    if inp.game_version != GAME_VERSION:
        return _malformed("military", inp.line_id, f"game version mismatch: expected {GAME_VERSION}")
    if inp.line_id not in SUPPORTED_MILITARY_LINES:
        return _blocked("military", inp.line_id, UNSUPPORTED_MILITARY_PRODUCTION_PROFILE)
    try:
        before = _dec(inp.progress_before, "progress_before")
        speed = _dec(inp.saved_speed_before, "saved_speed_before")
        cost = _dec(inp.saved_cost_before, "saved_cost_before")
    except ValueError as exc:
        return _malformed("military", inp.line_id, str(exc))
    if before < 0 or speed < 0 or cost <= 0:
        return _malformed("military", inp.line_id, "military progress/speed/cost are invalid")
    if isinstance(inp.active_factories, bool) or not isinstance(inp.active_factories, int) or inp.active_factories <= 0:
        return _malformed("military", inp.line_id, "active_factories must be positive integer")
    total = before + speed
    completed = int((total / cost).to_integral_value(rounding=ROUND_FLOOR))
    after = total - Decimal(completed) * cost
    if completed < 0 or after < 0 or after >= cost:
        return _malformed("military", inp.line_id, "retained remainder invariant failed")
    consumed = Decimal(completed) * cost
    event = {
        "type": "GROSS_MILITARY_PRODUCTION_COMPLETION",
        "line_id": inp.line_id,
        "equipment_model_id": inp.equipment_model_id,
        "completed_units": completed,
        "saved_unit_cost": cost,
        "consumed_progress": consumed,
        "stockpile_mutated": False,
    }
    return MacroDateTurnResult(
        STATUS_EXECUTED, EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE,
        ({"field": "produced_progress", "line_kind": "military", "line_id": inp.line_id,
          "before": before, "after": after},),
        (event,), None, MACRO_DATE_TURN_VERSION, DATE_TURN_PHASE, "military", inp.line_id,
        before, speed, after, completed,
    )


@dataclass(frozen=True, slots=True)
class NavalProductionDateTurnInput:
    line_id: int
    equipment_model_id: int
    progress_before: Any
    saved_speed_before: Any
    saved_cost_before: Any
    active_dockyards: int
    queued_dockyards: int
    game_version: str = GAME_VERSION


def apply_naval_production_date_turn(inp: NavalProductionDateTurnInput) -> MacroDateTurnResult:
    if inp.game_version != GAME_VERSION:
        return _malformed("naval", inp.line_id, f"game version mismatch: expected {GAME_VERSION}")
    if inp.line_id not in SUPPORTED_NAVAL_LINES:
        return _blocked("naval", inp.line_id, UNSUPPORTED_NAVAL_PRODUCTION_PROFILE)
    try:
        before = _dec(inp.progress_before, "progress_before")
        speed = _dec(inp.saved_speed_before, "saved_speed_before")
        cost = _dec(inp.saved_cost_before, "saved_cost_before")
    except ValueError as exc:
        return _malformed("naval", inp.line_id, str(exc))
    if before < 0 or speed < 0 or cost <= 0:
        return _malformed("naval", inp.line_id, "naval progress/speed/cost are invalid")
    if any(isinstance(x, bool) or not isinstance(x, int) or x < 0 for x in (inp.active_dockyards, inp.queued_dockyards)):
        return _malformed("naval", inp.line_id, "dockyard counts must be nonnegative integers")
    if inp.active_dockyards == 0:
        if speed != 0:
            return _malformed("naval", inp.line_id, "zero-active naval line has nonzero saved speed")
        return MacroDateTurnResult(
            STATUS_EXECUTED, EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE, (),
            ({"type": "NAVAL_DATE_TURN_INACTIVE_NO_PROGRESS", "line_id": inp.line_id,
              "active_dockyards": 0, "queued_dockyards": inp.queued_dockyards},),
            None, MACRO_DATE_TURN_VERSION, DATE_TURN_PHASE, "naval", inp.line_id,
            before, speed, before, 0,
        )
    after = before + speed
    if after >= cost:
        event = ({"type": SHIP_COMPLETION_BOUNDARY, "line_id": inp.line_id,
                  "equipment_model_id": inp.equipment_model_id, "progress_before": before,
                  "applied_delta": speed, "threshold": cost},)
        return _blocked("naval", inp.line_id, SHIP_COMPLETION_BOUNDARY, before=before,
                        speed=speed, status=STATUS_COMPLETION_OR_BOUNDARY, events=event)
    return MacroDateTurnResult(
        STATUS_EXECUTED, EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE,
        ({"field": "produced_progress", "line_kind": "naval", "line_id": inp.line_id,
          "before": before, "after": after},),
        ({"type": "NAVAL_DATE_TURN_OUTPUT", "line_id": inp.line_id,
          "equipment_model_id": inp.equipment_model_id, "applied_saved_speed": speed},),
        None, MACRO_DATE_TURN_VERSION, DATE_TURN_PHASE, "naval", inp.line_id,
        before, speed, after, 0,
    )


def post_turn_automatic_dockyard_allocation_contract() -> Mapping[str, Any]:
    return {
        "status": STATUS_UNRESOLVED_DEPENDENCY,
        "exactness_class": EXACTNESS_UNRESOLVED_FAIL_CLOSED,
        "mutations": [],
        "events": [],
        "blocker_reason": AUTOMATIC_DOCKYARD_ALLOCATION_UNRESOLVED,
        "observed_current_root": "line 1199 changes 0 active/15 queued -> 1 active/14 queued only in 1->2; selection/allocation rule unresolved",
        "campaign_must_not": "activate queued dockyards or recompute line speed",
    }
