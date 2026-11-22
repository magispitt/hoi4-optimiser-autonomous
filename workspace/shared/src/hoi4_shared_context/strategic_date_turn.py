from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

GAME_VERSION = "1.19.2"
STRATEGIC_DATE_TURN_VERSION = "0.2.0-candidate"
DATE_TURN_PHASE = "DATE_TURN_BATCH"

STATUS_APPLIED = "APPLIED"
STATUS_BLOCKED = "BLOCKED"
STATUS_BOUNDARY = "BOUNDARY"
EXACTNESS_BOUNDED_CANDIDATE = "BOUNDED_EXECUTABLE_CANDIDATE"
EXACTNESS_FAIL_CLOSED = "FAIL_CLOSED_UNRESOLVED"

UNSUPPORTED_FOCUS_PROFILE = "UNSUPPORTED_FOCUS_PROFILE"
PAUSED_FOCUS_UNSUPPORTED = "PAUSED_FOCUS_UNSUPPORTED"
FOCUS_COMPLETION_BOUNDARY = "FOCUS_COMPLETION_BOUNDARY"
POLITICAL_POWER_TRANSITION_UNRESOLVED = "POLITICAL_POWER_TRANSITION_UNRESOLVED"
COUNTRY_XP_TRANSITION_UNRESOLVED = "COUNTRY_XP_TRANSITION_UNRESOLVED"

SUPPORTED_CURRENT_ROOT_FOCUS = "tizard_mission_focus"


class StrategicDateTurnError(ValueError):
    """Malformed/internally inconsistent owner inputs, not expected gameplay blockers."""


def _dec(value: Any, field: str) -> Decimal:
    if isinstance(value, bool):
        raise StrategicDateTurnError(f"{field} must be finite numeric")
    try:
        out = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise StrategicDateTurnError(f"{field} must be finite numeric") from exc
    if not out.is_finite():
        raise StrategicDateTurnError(f"{field} must be finite numeric")
    return out


def _serialize(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, tuple):
        return [_serialize(v) for v in value]
    if isinstance(value, list):
        return [_serialize(v) for v in value]
    if isinstance(value, dict):
        return {k: _serialize(v) for k, v in value.items()}
    return value


@dataclass(frozen=True, slots=True)
class ActiveFocusDateTurnInput:
    focus_id: str
    progress_before: Any
    paused: bool
    at_war: bool
    source_focus_progress_peace: Any
    source_focus_progress_war: Any
    completion_threshold: Any | None = None
    game_version: str = GAME_VERSION


@dataclass(frozen=True, slots=True)
class ActiveFocusDateTurnResult:
    # Normalized cross-owner result envelope.
    status: str
    exactness_class: str
    mutations: tuple[Mapping[str, Any], ...]
    events: tuple[Mapping[str, Any], ...]
    blocker_reason: str | None

    # Owner-specific audit payload.
    model_version: str
    phase: str
    focus_id: str
    progress_before: Decimal
    progress_delta: Decimal
    progress_after: Decimal | None
    paused: bool

    @property
    def execution_continues(self) -> bool:
        return self.status == STATUS_APPLIED

    def to_dict(self):
        return _serialize(asdict(self))


def _blocked_focus_result(
    inp: ActiveFocusDateTurnInput,
    *,
    reason: str,
    before: Decimal,
    delta: Decimal,
    event: Mapping[str, Any] | None = None,
    status: str = STATUS_BLOCKED,
) -> ActiveFocusDateTurnResult:
    return ActiveFocusDateTurnResult(
        status=status,
        exactness_class=EXACTNESS_BOUNDED_CANDIDATE,
        mutations=(),
        events=(() if event is None else (event,)),
        blocker_reason=reason,
        model_version=STRATEGIC_DATE_TURN_VERSION,
        phase=DATE_TURN_PHASE,
        focus_id=inp.focus_id,
        progress_before=before,
        progress_delta=delta,
        progress_after=None,
        paused=inp.paused,
    )


def apply_active_focus_date_turn(inp: ActiveFocusDateTurnInput) -> ActiveFocusDateTurnResult:
    if inp.game_version != GAME_VERSION:
        raise StrategicDateTurnError(f"game version mismatch: expected {GAME_VERSION}")
    if not isinstance(inp.focus_id, str) or not inp.focus_id.strip():
        raise StrategicDateTurnError("focus_id must be nonblank")
    if not isinstance(inp.paused, bool) or not isinstance(inp.at_war, bool):
        raise StrategicDateTurnError("paused and at_war must be boolean")

    before = _dec(inp.progress_before, "progress_before")
    if before < 0:
        raise StrategicDateTurnError("progress_before must be nonnegative")
    peace = _dec(inp.source_focus_progress_peace, "source_focus_progress_peace")
    war = _dec(inp.source_focus_progress_war, "source_focus_progress_war")
    if peace < 0 or war < 0:
        raise StrategicDateTurnError("focus progress constants must be nonnegative")
    delta = war if inp.at_war else peace

    if inp.focus_id != SUPPORTED_CURRENT_ROOT_FOCUS:
        return _blocked_focus_result(inp, reason=UNSUPPORTED_FOCUS_PROFILE, before=before, delta=delta)
    if inp.paused:
        return _blocked_focus_result(inp, reason=PAUSED_FOCUS_UNSUPPORTED, before=before, delta=delta)

    after = before + delta
    if inp.completion_threshold is not None:
        threshold = _dec(inp.completion_threshold, "completion_threshold")
        if threshold < 0:
            raise StrategicDateTurnError("completion_threshold must be nonnegative")
        if before < threshold <= after:
            return _blocked_focus_result(
                inp,
                reason=FOCUS_COMPLETION_BOUNDARY,
                before=before,
                delta=delta,
                status=STATUS_BOUNDARY,
                event={
                    "type": FOCUS_COMPLETION_BOUNDARY,
                    "focus_id": inp.focus_id,
                    "progress_before": before,
                    "applied_delta": delta,
                    "threshold": threshold,
                },
            )

    return ActiveFocusDateTurnResult(
        status=STATUS_APPLIED,
        exactness_class=EXACTNESS_BOUNDED_CANDIDATE,
        mutations=(
            {"field": "focus_progress", "focus_id": inp.focus_id, "before": before, "after": after},
        ),
        events=(
            {
                "type": "FOCUS_DATE_TURN_APPLIED",
                "focus_id": inp.focus_id,
                "applied_delta": delta,
            },
        ),
        blocker_reason=None,
        model_version=STRATEGIC_DATE_TURN_VERSION,
        phase=DATE_TURN_PHASE,
        focus_id=inp.focus_id,
        progress_before=before,
        progress_delta=delta,
        progress_after=after,
        paused=False,
    )


def political_power_interface_contract() -> Mapping[str, Any]:
    return {
        "status": STATUS_BLOCKED,
        "exactness_class": EXACTNESS_FAIL_CLOSED,
        "mutations": [],
        "events": [],
        "blocker_reason": POLITICAL_POWER_TRANSITION_UNRESOLVED,
        "required_inputs": [
            "political_power_before",
            "source-backed tick/base semantics",
            "complete active additive/factor modifier ledger from ideas/laws/advisors/leader/focus/state",
            "all recurring PP costs/gains active for the phase",
            "cap/floor/rounding semantics",
        ],
        "forbidden_shortcut": "do not infer a 0.58 factor or hard-code the observed +1.16",
    }


def country_xp_interface_contract() -> Mapping[str, Any]:
    return {
        "status": STATUS_BLOCKED,
        "exactness_class": EXACTNESS_FAIL_CLOSED,
        "mutations": [],
        "events": [],
        "blocker_reason": COUNTRY_XP_TRANSITION_UNRESOLVED,
        "strategic_owner_role": "aggregate already-resolved country-level contributors without deriving operational Force/Naval/Air activity mechanics",
        "required_inputs": {
            "army": "before value + complete Shared/Strategic passive contributors + Force-owned training/activity contribution",
            "navy": "before value + complete Shared/Strategic passive contributors + Naval-owned mission/training/activity contribution",
            "air": "before value + complete Shared/Strategic passive contributors + Air-owned mission/training/activity contribution",
        },
        "absence_rule": "absent serialized daily-XP field is unknown/not-serialized, never numeric zero",
        "forbidden_shortcut": "do not hard-code observed +0.52564/+0.29999/+0.30328 or derive operational mechanics here",
    }


def focus_completion_interface_contract() -> Mapping[str, Any]:
    return {
        "status": STATUS_BOUNDARY,
        "exactness_class": EXACTNESS_FAIL_CLOSED,
        "mutations": [],
        "events": [],
        "blocker_reason": FOCUS_COMPLETION_BOUNDARY,
        "strategic_owner_output_required": "completed focus id plus exact source effects and any continuing/next-focus state",
        "campaign_must_not": "apply focus effects or select the next focus independently of Strategic owner output",
    }
