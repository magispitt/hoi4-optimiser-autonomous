
from __future__ import annotations

"""Generic dated play-along boundary capture utilities.

This module does not advance HOI4 mechanics.  It determines when a caller-owned
campaign loop must stop to expose an explicit player action, preserves the exact owner
continuations already held by that loop, and only later binds the snapshot to finalized
frontier/adviser provenance.
"""

from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json
from typing import Any, Mapping, Sequence

from .playalong_owner_checkpoint import PlayalongOwnerState, PlayalongReplayCheckpoint

EVENT_BOUNDARY_SCHEMA = 1
EVENT_BOUNDARY_VERSION = "0.3.0"
EVENT_BOUNDARY_STATUS = "GENERIC_EXPLICIT_PLAYER_EVENT_BOUNDARY_CHECKPOINT"
CAPTURED_BOUNDARY_STATUS = "UNBOUND_EXACT_OWNER_BOUNDARY_AWAITING_FINAL_RESULT_PROVENANCE"


def _canonical(v: Any) -> str:
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _iso(v: str | date) -> str:
    return v.isoformat() if isinstance(v, date) else date.fromisoformat(str(v)).isoformat()


def next_explicit_player_boundary(
    cursor: str | date,
    *,
    owner_event_dates: Sequence[str | date | None] = (),
    political_action_dates: Sequence[str | date] = (),
    manpower_policy_dates: Sequence[str | date] = (),
) -> str | None:
    """Return the earliest represented owner or player-action boundary on/after cursor.

    A scheduled player action is a real chronology boundary; it must not be swallowed
    inside a longer owner advance merely because no focus, research, or construction
    completes that day.
    """
    c = date.fromisoformat(_iso(cursor))
    vals: list[date] = []
    for raw in owner_event_dates:
        if raw is None:
            continue
        d = date.fromisoformat(_iso(raw))
        if d >= c:
            vals.append(d)
    for raw in (*political_action_dates, *manpower_policy_dates):
        d = date.fromisoformat(_iso(raw))
        if d >= c:
            vals.append(d)
    return None if not vals else min(vals).isoformat()


@dataclass(frozen=True, slots=True)
class PlayalongEventBoundary:
    boundary_id: str
    boundary_date: str
    phase: str
    event_kinds: tuple[str, ...]
    checkpoint: PlayalongReplayCheckpoint
    schema_version: int = EVENT_BOUNDARY_SCHEMA
    version: str = EVENT_BOUNDARY_VERSION
    status: str = EVENT_BOUNDARY_STATUS

    def __post_init__(self) -> None:
        object.__setattr__(self, "boundary_date", _iso(self.boundary_date))
        if self.boundary_date != self.checkpoint.checkpoint_date:
            raise ValueError("boundary_date must match checkpoint owner-state date")
        if self.phase not in {"start_of_day_pre_action", "start_of_day_post_action", "end_of_day_decision"}:
            raise ValueError("unsupported play-along boundary phase")
        if not self.boundary_id:
            raise ValueError("boundary_id is required")

    @property
    def fingerprint(self) -> str:
        return "playalongeventboundary-" + sha256(
            _canonical(self.to_dict(include_fingerprint=False)).encode()
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version,
            "version": self.version,
            "status": self.status,
            "boundary_id": self.boundary_id,
            "boundary_date": self.boundary_date,
            "phase": self.phase,
            "event_kinds": list(self.event_kinds),
            "checkpoint": self.checkpoint.to_dict(),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class PlayalongCapturedBoundary:
    """Exact in-search owner snapshot before result/adviser fingerprints exist."""
    boundary_id: str
    boundary_date: str
    phase: str
    event_kinds: tuple[str, ...]
    decision_kind: str
    decision_menu: tuple[str, ...]
    owner_state: PlayalongOwnerState
    path_prefix: tuple[str, ...] = ()
    expected_completed_action_ids: tuple[str, ...] = ()
    status: str = CAPTURED_BOUNDARY_STATUS

    def __post_init__(self) -> None:
        object.__setattr__(self, "boundary_date", _iso(self.boundary_date))
        if self.boundary_date != self.owner_state.checkpoint_date:
            raise ValueError("boundary_date must match owner_state checkpoint_date")
        if not self.boundary_id or not self.decision_kind or not self.decision_menu:
            raise ValueError("captured boundary requires id, decision kind, and nonempty menu")

    @property
    def fingerprint(self) -> str:
        return "playalongcapturedboundary-" + sha256(
            _canonical(self.to_dict(include_fingerprint=False)).encode()
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "status": self.status,
            "boundary_id": self.boundary_id,
            "boundary_date": self.boundary_date,
            "phase": self.phase,
            "event_kinds": list(self.event_kinds),
            "decision_kind": self.decision_kind,
            "decision_menu": list(self.decision_menu),
            "owner_state": self.owner_state.to_dict(),
            "path_prefix": list(self.path_prefix),
            "expected_completed_action_ids": list(self.expected_completed_action_ids),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    def bind(self, *, source_advisor_fingerprint: str, source_frontier_fingerprint: str) -> PlayalongEventBoundary:
        cp = PlayalongReplayCheckpoint.from_owner_state(
            self.owner_state,
            source_advisor_fingerprint=source_advisor_fingerprint,
            source_frontier_fingerprint=source_frontier_fingerprint,
            decision_kind=self.decision_kind,
            decision_menu=self.decision_menu,
            path_prefix=self.path_prefix,
            expected_completed_action_ids=self.expected_completed_action_ids,
        )
        return PlayalongEventBoundary(
            boundary_id=self.boundary_id,
            boundary_date=self.boundary_date,
            phase=self.phase,
            event_kinds=self.event_kinds,
            checkpoint=cp,
        )


def capture_owner_boundary(
    *,
    boundary_id: str,
    checkpoint_date: str | date,
    phase: str,
    event_kinds: Sequence[str],
    decision_kind: str,
    decision_menu: Sequence[str],
    country_tag: str,
    strategic_country: Mapping[str, Any],
    strategic_continuation: Mapping[str, Any],
    research_continuation: Mapping[str, Any] | None,
    research_tasks: Sequence[Mapping[str, Any]],
    macro_continuation: Mapping[str, Any] | None,
    force_continuation: Mapping[str, Any],
    sites: Sequence[Mapping[str, Any]],
    production: Mapping[str, Any],
    focus_history: Sequence[str],
    declared_research_tasks: Sequence[Mapping[str, Any]],
    declared_construction: Sequence[Mapping[str, Any]],
    force_baseline_payload: Mapping[str, Any] | None = None,
    current_construction: Mapping[str, Any] | None = None,
    path_prefix: Sequence[str] = (),
    expected_completed_action_ids: Sequence[str] = (),
) -> PlayalongCapturedBoundary:
    state = PlayalongOwnerState.from_components(
        country_tag=country_tag,
        checkpoint_date=checkpoint_date,
        strategic_country=strategic_country,
        strategic_continuation=strategic_continuation,
        research_continuation=research_continuation,
        research_tasks=research_tasks,
        macro_continuation=macro_continuation,
        force_continuation=force_continuation,
        sites=sites,
        production=production,
        focus_history=focus_history,
        declared_research_tasks=declared_research_tasks,
        declared_construction=declared_construction,
        force_baseline_payload=force_baseline_payload,
        current_construction=current_construction,
    )
    return PlayalongCapturedBoundary(
        boundary_id=str(boundary_id), boundary_date=_iso(checkpoint_date), phase=str(phase),
        event_kinds=tuple(map(str,event_kinds)), decision_kind=str(decision_kind),
        decision_menu=tuple(map(str,decision_menu)), owner_state=state,
        path_prefix=tuple(map(str,path_prefix)),
        expected_completed_action_ids=tuple(map(str,expected_completed_action_ids)),
    )


def capture_event_boundary(*, source_advisor_fingerprint: str, source_frontier_fingerprint: str, **kwargs) -> PlayalongEventBoundary:
    """Convenience constructor when finalized result provenance is already known."""
    return capture_owner_boundary(**kwargs).bind(
        source_advisor_fingerprint=source_advisor_fingerprint,
        source_frontier_fingerprint=source_frontier_fingerprint,
    )


__all__ = [
    "EVENT_BOUNDARY_SCHEMA", "EVENT_BOUNDARY_VERSION", "EVENT_BOUNDARY_STATUS",
    "CAPTURED_BOUNDARY_STATUS", "next_explicit_player_boundary", "PlayalongEventBoundary",
    "PlayalongCapturedBoundary", "capture_owner_boundary", "capture_event_boundary",
]

