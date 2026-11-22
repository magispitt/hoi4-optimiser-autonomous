from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

GAME_VERSION = "1.19.2"
RESEARCH_DATE_TURN_SCHEMA_VERSION = 2
RESEARCH_DATE_TURN_VERSION = "0.2.0-candidate"
DATE_TURN_PHASE = "DATE_TURN_BATCH"
POST_TURN_PHASE = "POST_TURN_HOUSEKEEPING"
AOT_ALREADY_INCLUDED = "ALREADY_REFLECTED_IN_SAVED_EFFECTIVE_POINTS"

# Cross-owner transition-result vocabulary.  Promotion to BOUNDED_ROOT_EXACT is
# reserved for authoritative v0.89 real-save integration with zero mismatches.
STATUS_APPLIED = "APPLIED"
STATUS_BLOCKED = "BLOCKED"
STATUS_BOUNDARY = "BOUNDARY"
EXACTNESS_BOUNDED_CANDIDATE = "BOUNDED_EXECUTABLE_CANDIDATE"
EXACTNESS_FAIL_CLOSED = "FAIL_CLOSED_UNRESOLVED"

UNSUPPORTED_RESEARCH_PROFILE = "UNSUPPORTED_RESEARCH_PROFILE"
RADAR_BASIC_RESEARCH_BINDING_UNRESOLVED = "RADAR_BASIC_RESEARCH_BINDING_UNRESOLVED"
LIMITED_USE_BONUS_SEMANTICS_UNRESOLVED = "LIMITED_USE_BONUS_SEMANTICS_UNRESOLVED"
NONZERO_IDLE_RESEARCH_CARRY_UNSUPPORTED = "NONZERO_IDLE_RESEARCH_CARRY_UNSUPPORTED"
RESEARCH_COMPLETION_BOUNDARY = "RESEARCH_COMPLETION_BOUNDARY"

SUPPORTED_CURRENT_ROOT_TECHNOLOGIES = frozenset(
    {
        "fire_control_methods_3",
        "tech_logistics_company2",
        "magnetic_detonator",
        "mechanised_infantry",
    }
)


class ResearchDateTurnError(ValueError):
    """Malformed/internally inconsistent owner inputs, not expected gameplay blockers."""


def _dec(value: Any, field: str) -> Decimal:
    if isinstance(value, bool):
        raise ResearchDateTurnError(f"{field} must be finite numeric")
    try:
        out = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ResearchDateTurnError(f"{field} must be finite numeric") from exc
    if not out.is_finite():
        raise ResearchDateTurnError(f"{field} must be finite numeric")
    return out


def _nonnegative(value: Any, field: str) -> Decimal:
    out = _dec(value, field)
    if out < 0:
        raise ResearchDateTurnError(f"{field} must be nonnegative")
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
class ActiveResearchDateTurnInput:
    """One already-active save-root research slot at the observed date-turn batch.

    `saved_effective_daily_points` is the save's points_factor and is already
    effective for this bounded root.  Generic research-speed/ahead-of-time
    arithmetic must not be applied again here.
    """

    slot: int
    technology_id: str
    progress_points_before: Any
    metadata_research_points_before: Any
    saved_idle_research_days: Any = 0
    saved_effective_daily_points: Any = 0
    mio_organization_id: str | None = None
    mio_daily_points_addition: Any = 0
    research_points_per_mio_before: Any | None = None
    research_points_from_design_team_before: Any | None = None
    design_team_bookkeeping_rate: Any = 0
    use_experience: bool = False
    xp_research_bonus_points: Any = 0
    ahead_of_time_semantics: str = AOT_ALREADY_INCLUDED
    limited_use_bonus_ids: tuple[int, ...] = ()
    limited_use_bonus_saved_bonus: Any = 0
    is_special_project_technology: bool = False
    locked_design_team_before: str | None = None
    completion_threshold_points: Any | None = None
    game_version: str = GAME_VERSION


@dataclass(frozen=True, slots=True)
class ActiveResearchDateTurnResult:
    # Normalized cross-owner result envelope.
    status: str
    exactness_class: str
    mutations: tuple[Mapping[str, Any], ...]
    events: tuple[Mapping[str, Any], ...]
    blocker_reason: str | None

    # Owner-specific audit payload.
    schema_version: int
    model_version: str
    phase: str
    slot: int
    technology_id: str
    progress_points_before: Decimal
    saved_effective_daily_points: Decimal
    mio_daily_points_addition: Decimal
    xp_research_bonus_points: Decimal
    effective_progress_delta: Decimal
    progress_points_after: Decimal | None
    metadata_research_points_after: Decimal | None
    mio_organization_id: str | None
    research_points_per_mio_after: Decimal | None
    research_points_from_design_team_after: Decimal | None
    locked_design_team_after: str | None
    ahead_of_time_semantics: str

    @property
    def execution_continues(self) -> bool:
        return self.status == STATUS_APPLIED

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))


@dataclass(frozen=True, slots=True)
class ResearchPostTurnInput:
    slot: int
    technology_id: str
    mio_organization_id: str | None
    locked_design_team_before: str | None


@dataclass(frozen=True, slots=True)
class ResearchPostTurnResult:
    status: str
    exactness_class: str
    mutations: tuple[Mapping[str, Any], ...]
    events: tuple[Mapping[str, Any], ...]
    blocker_reason: str | None
    phase: str
    slot: int
    technology_id: str
    locked_design_team_after: str | None

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))


def _blocked_result(
    inp: ActiveResearchDateTurnInput,
    *,
    reason: str,
    progress: Decimal,
    metadata: Decimal,
    saved_effective: Decimal,
    mio_add: Decimal,
    xp_add: Decimal,
    event: Mapping[str, Any] | None = None,
    status: str = STATUS_BLOCKED,
) -> ActiveResearchDateTurnResult:
    return ActiveResearchDateTurnResult(
        status=status,
        exactness_class=EXACTNESS_BOUNDED_CANDIDATE,
        mutations=(),
        events=(() if event is None else (event,)),
        blocker_reason=reason,
        schema_version=RESEARCH_DATE_TURN_SCHEMA_VERSION,
        model_version=RESEARCH_DATE_TURN_VERSION,
        phase=DATE_TURN_PHASE,
        slot=inp.slot,
        technology_id=inp.technology_id,
        progress_points_before=progress,
        saved_effective_daily_points=saved_effective,
        mio_daily_points_addition=mio_add,
        xp_research_bonus_points=xp_add,
        effective_progress_delta=saved_effective + mio_add + xp_add,
        progress_points_after=None,
        metadata_research_points_after=None,
        mio_organization_id=inp.mio_organization_id,
        research_points_per_mio_after=None,
        research_points_from_design_team_after=None,
        locked_design_team_after=inp.locked_design_team_before,
        ahead_of_time_semantics=inp.ahead_of_time_semantics,
    )


def apply_active_research_date_turn(inp: ActiveResearchDateTurnInput) -> ActiveResearchDateTurnResult:
    if inp.game_version != GAME_VERSION:
        raise ResearchDateTurnError(f"game version mismatch: expected {GAME_VERSION}")
    if isinstance(inp.slot, bool) or not isinstance(inp.slot, int) or inp.slot < 0:
        raise ResearchDateTurnError("slot must be a nonnegative integer")
    if not isinstance(inp.technology_id, str) or not inp.technology_id.strip():
        raise ResearchDateTurnError("technology_id must be nonblank")
    if not isinstance(inp.use_experience, bool):
        raise ResearchDateTurnError("use_experience must be boolean")

    progress = _nonnegative(inp.progress_points_before, "progress_points_before")
    metadata = _nonnegative(inp.metadata_research_points_before, "metadata_research_points_before")
    if progress != metadata:
        raise ResearchDateTurnError(
            "canonical progress and saved metadata research_points disagree at owner boundary"
        )
    saved_idle = _nonnegative(inp.saved_idle_research_days, "saved_idle_research_days")
    saved_effective = _nonnegative(inp.saved_effective_daily_points, "saved_effective_daily_points")
    mio_add = _nonnegative(inp.mio_daily_points_addition, "mio_daily_points_addition")
    xp_add = _nonnegative(inp.xp_research_bonus_points, "xp_research_bonus_points")
    bookkeeping_rate = _nonnegative(inp.design_team_bookkeeping_rate, "design_team_bookkeeping_rate")
    limited_saved_bonus = _nonnegative(inp.limited_use_bonus_saved_bonus, "limited_use_bonus_saved_bonus")

    # Expected fail-closed gameplay/profile boundaries are returned, not raised.
    if inp.technology_id == "centimetric_radar":
        return _blocked_result(
            inp,
            reason=RADAR_BASIC_RESEARCH_BINDING_UNRESOLVED,
            progress=progress,
            metadata=metadata,
            saved_effective=saved_effective,
            mio_add=mio_add,
            xp_add=xp_add,
            event={
                "type": "RESEARCH_PROFILE_BLOCKED",
                "slot": inp.slot,
                "technology_id": inp.technology_id,
                "evidence_hypothesis": "research_cost 1.25 * scientist Basic-Research factor 0.02 = 0.025; active facility/scientist binding and aggregation unresolved",
            },
        )
    if inp.limited_use_bonus_ids or limited_saved_bonus != 0:
        return _blocked_result(
            inp,
            reason=LIMITED_USE_BONUS_SEMANTICS_UNRESOLVED,
            progress=progress,
            metadata=metadata,
            saved_effective=saved_effective,
            mio_add=mio_add,
            xp_add=xp_add,
        )
    if inp.is_special_project_technology:
        return _blocked_result(
            inp,
            reason=UNSUPPORTED_RESEARCH_PROFILE,
            progress=progress,
            metadata=metadata,
            saved_effective=saved_effective,
            mio_add=mio_add,
            xp_add=xp_add,
        )
    if inp.technology_id not in SUPPORTED_CURRENT_ROOT_TECHNOLOGIES:
        return _blocked_result(
            inp,
            reason=UNSUPPORTED_RESEARCH_PROFILE,
            progress=progress,
            metadata=metadata,
            saved_effective=saved_effective,
            mio_add=mio_add,
            xp_add=xp_add,
        )
    if inp.ahead_of_time_semantics != AOT_ALREADY_INCLUDED:
        return _blocked_result(
            inp,
            reason=UNSUPPORTED_RESEARCH_PROFILE,
            progress=progress,
            metadata=metadata,
            saved_effective=saved_effective,
            mio_add=mio_add,
            xp_add=xp_add,
        )
    if saved_idle != 0:
        return _blocked_result(
            inp,
            reason=NONZERO_IDLE_RESEARCH_CARRY_UNSUPPORTED,
            progress=progress,
            metadata=metadata,
            saved_effective=saved_effective,
            mio_add=mio_add,
            xp_add=xp_add,
        )

    if inp.mio_organization_id is None:
        if mio_add != 0 or bookkeeping_rate != 0:
            raise ResearchDateTurnError("MIO contribution/bookkeeping supplied without MIO organization")
        if inp.research_points_per_mio_before is not None or inp.research_points_from_design_team_before is not None:
            raise ResearchDateTurnError("MIO bookkeeping state supplied without MIO organization")
    else:
        if not inp.mio_organization_id.strip():
            raise ResearchDateTurnError("mio_organization_id must be nonblank")
        if inp.research_points_per_mio_before is None or inp.research_points_from_design_team_before is None:
            raise ResearchDateTurnError("MIO-backed active research requires both bookkeeping counters")
        if inp.locked_design_team_before not in {None, "", "none"}:
            return _blocked_result(
                inp,
                reason=UNSUPPORTED_RESEARCH_PROFILE,
                progress=progress,
                metadata=metadata,
                saved_effective=saved_effective,
                mio_add=mio_add,
                xp_add=xp_add,
            )

    if inp.use_experience:
        if xp_add <= 0:
            raise ResearchDateTurnError("use_experience=true requires a positive source-backed xp_research_bonus")
    elif xp_add != 0:
        raise ResearchDateTurnError("XP research bonus supplied while use_experience=false")

    delta = saved_effective + mio_add + xp_add
    progress_after = progress + delta
    metadata_after = metadata + delta

    # Completion is an explicit owner boundary/event, never a generic arithmetic failure.
    if inp.completion_threshold_points is not None:
        threshold = _nonnegative(inp.completion_threshold_points, "completion_threshold_points")
        if progress < threshold <= progress_after:
            return _blocked_result(
                inp,
                reason=RESEARCH_COMPLETION_BOUNDARY,
                progress=progress,
                metadata=metadata,
                saved_effective=saved_effective,
                mio_add=mio_add,
                xp_add=xp_add,
                status=STATUS_BOUNDARY,
                event={
                    "type": RESEARCH_COMPLETION_BOUNDARY,
                    "slot": inp.slot,
                    "technology_id": inp.technology_id,
                    "progress_before": progress,
                    "applied_delta": delta,
                    "threshold": threshold,
                },
            )

    per_mio_after: Decimal | None = None
    from_team_after: Decimal | None = None
    locked_after: str | None = None
    mutations: list[Mapping[str, Any]] = [
        {"field": "current_progress", "before": progress, "after": progress_after},
        {"field": "research_points", "before": metadata, "after": metadata_after},
    ]
    if inp.mio_organization_id is not None:
        per_mio_before = _nonnegative(inp.research_points_per_mio_before, "research_points_per_mio_before")
        from_team_before = _nonnegative(
            inp.research_points_from_design_team_before, "research_points_from_design_team_before"
        )
        per_mio_after = per_mio_before + delta
        from_team_after = from_team_before + bookkeeping_rate * delta
        locked_after = inp.mio_organization_id
        mutations.extend(
            [
                {
                    "field": "research_points_per_mio",
                    "organization_id": inp.mio_organization_id,
                    "before": per_mio_before,
                    "after": per_mio_after,
                },
                {
                    "field": "research_points_from_design_team",
                    "before": from_team_before,
                    "after": from_team_after,
                },
                {
                    "field": "locked_design_team",
                    "before": inp.locked_design_team_before,
                    "after": locked_after,
                },
            ]
        )

    return ActiveResearchDateTurnResult(
        status=STATUS_APPLIED,
        exactness_class=EXACTNESS_BOUNDED_CANDIDATE,
        mutations=tuple(mutations),
        events=(
            {
                "type": "RESEARCH_DATE_TURN_APPLIED",
                "slot": inp.slot,
                "technology_id": inp.technology_id,
                "components": {
                    "saved_effective_daily_points": saved_effective,
                    "mio_daily_points_addition": mio_add,
                    "xp_research_bonus_points": xp_add,
                },
                "applied_delta": delta,
            },
        ),
        blocker_reason=None,
        schema_version=RESEARCH_DATE_TURN_SCHEMA_VERSION,
        model_version=RESEARCH_DATE_TURN_VERSION,
        phase=DATE_TURN_PHASE,
        slot=inp.slot,
        technology_id=inp.technology_id,
        progress_points_before=progress,
        saved_effective_daily_points=saved_effective,
        mio_daily_points_addition=mio_add,
        xp_research_bonus_points=xp_add,
        effective_progress_delta=delta,
        progress_points_after=progress_after,
        metadata_research_points_after=metadata_after,
        mio_organization_id=inp.mio_organization_id,
        research_points_per_mio_after=per_mio_after,
        research_points_from_design_team_after=from_team_after,
        locked_design_team_after=locked_after,
        ahead_of_time_semantics=inp.ahead_of_time_semantics,
    )


def apply_research_post_turn_housekeeping(inp: ResearchPostTurnInput) -> ResearchPostTurnResult:
    """Clear the transient MIO lock at the observed post-turn phase; no progress arithmetic."""
    if isinstance(inp.slot, bool) or not isinstance(inp.slot, int) or inp.slot < 0:
        raise ResearchDateTurnError("slot must be a nonnegative integer")
    if not isinstance(inp.technology_id, str) or not inp.technology_id.strip():
        raise ResearchDateTurnError("technology_id must be nonblank")
    if inp.technology_id not in SUPPORTED_CURRENT_ROOT_TECHNOLOGIES:
        return ResearchPostTurnResult(
            STATUS_BLOCKED,
            EXACTNESS_BOUNDED_CANDIDATE,
            (),
            (),
            UNSUPPORTED_RESEARCH_PROFILE,
            POST_TURN_PHASE,
            inp.slot,
            inp.technology_id,
            inp.locked_design_team_before,
        )
    if inp.mio_organization_id is None:
        if inp.locked_design_team_before not in {None, "none", ""}:
            raise ResearchDateTurnError("non-MIO research has unexpected design-team lock")
        return ResearchPostTurnResult(
            STATUS_APPLIED,
            EXACTNESS_BOUNDED_CANDIDATE,
            (),
            ({"type": "RESEARCH_POST_TURN_NOOP", "slot": inp.slot, "technology_id": inp.technology_id},),
            None,
            POST_TURN_PHASE,
            inp.slot,
            inp.technology_id,
            None,
        )
    if inp.locked_design_team_before != inp.mio_organization_id:
        raise ResearchDateTurnError("post-turn MIO lock does not match active research organization")
    return ResearchPostTurnResult(
        STATUS_APPLIED,
        EXACTNESS_BOUNDED_CANDIDATE,
        ({"field": "locked_design_team", "before": inp.locked_design_team_before, "after": None},),
        ({"type": "RESEARCH_MIO_LOCK_CLEARED", "slot": inp.slot, "technology_id": inp.technology_id},),
        None,
        POST_TURN_PHASE,
        inp.slot,
        inp.technology_id,
        None,
    )


def completion_interface_contract() -> Mapping[str, Any]:
    return {
        "status": STATUS_BOUNDARY,
        "exactness_class": EXACTNESS_FAIL_CLOSED,
        "mutations": [],
        "events": [],
        "blocker_reason": RESEARCH_COMPLETION_BOUNDARY,
        "research_owner_output_required": "completed technology id, exact remainder/wrapping semantics, consumed bonus/XP/MIO state, and new slot state",
        "campaign_must_not": "infer completion, refill a slot, consume a limited bonus, or spend XP without owner output",
    }
