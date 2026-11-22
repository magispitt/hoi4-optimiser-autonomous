from __future__ import annotations

"""Normalized bounded owner-transition result vocabulary for v0.89 integration."""

from dataclasses import asdict, dataclass
from typing import Any, Callable, Mapping

STATUS_EXECUTED = "EXECUTED"
STATUS_UNRESOLVED_DEPENDENCY = "UNRESOLVED_DEPENDENCY"
STATUS_ILLEGAL_OR_MALFORMED_INPUT = "ILLEGAL_OR_MALFORMED_INPUT"
STATUS_COMPLETION_OR_BOUNDARY = "COMPLETION_OR_BOUNDARY"

EXACTNESS_OBSERVED_EXACT = "OBSERVED_EXACT"
EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE = "BOUNDED_EXECUTABLE_CANDIDATE"
EXACTNESS_BOUNDED_ROOT_EXACT = "BOUNDED_ROOT_EXACT"
EXACTNESS_EMPIRICALLY_RECONCILED_PLANNING = "EMPIRICALLY_RECONCILED_PLANNING"
EXACTNESS_UNRESOLVED_FAIL_CLOSED = "UNRESOLVED_FAIL_CLOSED"

MALFORMED_OWNER_INPUT = "MALFORMED_OWNER_INPUT"


@dataclass(frozen=True, slots=True)
class OwnerTransitionResult:
    status: str
    exactness_class: str
    mutations: tuple[Mapping[str, Any], ...] = ()
    events: tuple[Mapping[str, Any], ...] = ()
    blocker_reason: str | None = None
    owner: str | None = None
    phase: str | None = None

    @property
    def execution_continues(self) -> bool:
        return self.status == STATUS_EXECUTED

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def normalize_owner_status(status: str) -> str:
    """Normalize legacy/candidate owner status labels to the v0.89 envelope."""
    return {
        "APPLIED": STATUS_EXECUTED,
        "EXECUTED": STATUS_EXECUTED,
        "BLOCKED": STATUS_UNRESOLVED_DEPENDENCY,
        "UNRESOLVED_DEPENDENCY": STATUS_UNRESOLVED_DEPENDENCY,
        "BOUNDARY": STATUS_COMPLETION_OR_BOUNDARY,
        "COMPLETION_OR_BOUNDARY": STATUS_COMPLETION_OR_BOUNDARY,
        "ILLEGAL_OR_MALFORMED_INPUT": STATUS_ILLEGAL_OR_MALFORMED_INPUT,
    }.get(status, status)


def envelope_from_owner_result(result: Any, *, owner: str, phase: str | None = None) -> OwnerTransitionResult:
    return OwnerTransitionResult(
        status=normalize_owner_status(str(result.status)),
        exactness_class=str(result.exactness_class),
        mutations=tuple(result.mutations),
        events=tuple(result.events),
        blocker_reason=result.blocker_reason,
        owner=owner,
        phase=phase if phase is not None else getattr(result, "phase", None),
    )


def safe_owner_call(call: Callable[..., Any], *args: Any, owner: str, phase: str | None = None, **kwargs: Any) -> OwnerTransitionResult:
    """Convert malformed owner input exceptions into a machine-visible fail-closed result.

    Expected gameplay dependencies/boundaries should already be returned by owners.
    This wrapper exists so Campaign can distinguish malformed input from an unresolved
    gameplay dependency without weakening the underlying owner's validation.
    """
    try:
        result = call(*args, **kwargs)
    except (TypeError, ValueError) as exc:
        return OwnerTransitionResult(
            status=STATUS_ILLEGAL_OR_MALFORMED_INPUT,
            exactness_class=EXACTNESS_UNRESOLVED_FAIL_CLOSED,
            mutations=(),
            events=({"type": MALFORMED_OWNER_INPUT, "message": str(exc)},),
            blocker_reason=MALFORMED_OWNER_INPUT,
            owner=owner,
            phase=phase,
        )
    return envelope_from_owner_result(result, owner=owner, phase=phase)
