
from __future__ import annotations

"""Stateful live-play controller for a HOI4 play-along adviser.

This layer owns *workflow*, not HOI4 mechanics.  It combines:
- the v0.63 dated advisor/frontier,
- v0.64 observed-checkpoint classification,
- v0.68 exact machine-owned owner checkpoints,
- injected owner replay / re-optimisation callbacks.

A critical safety rule is enforced: once a live report diverges in timing or numeric
state from the frozen frontier, stale future instructions are suppressed until an
owner-state replay and (where required) a fresh integrated re-optimisation certify them.
"""

from dataclasses import dataclass
from hashlib import sha256
import json
from typing import Any, Callable, Mapping, Sequence

from .playalong_recovery import (
    ObservedPlayalongCheckpoint,
    PlayalongRecoveryResult,
    RecoveryAction,
    recover_playalong_checkpoint,
)
from .playalong_owner_checkpoint import (
    PlayalongOwnerState,
    PlayalongReplayCheckpoint,
)

LIVE_SESSION_SCHEMA = 1
LIVE_SESSION_VERSION = "0.1.0"
LIVE_SESSION_STATUS = "CONTINUOUS_PLAYALONG_RECOVERY_CONTROLLER"
LIVE_SESSION_BOUNDARY = (
    "WORKFLOW_ONLY; NO_HOI4_ARITHMETIC; FROZEN_FRONTIER_INSTRUCTIONS_ARE_USED_ONLY_WHILE_LIVE_HISTORY_REMAINS_"
    "REPRESENTED; TIMING_OR_NUMERIC_DIVERGENCE_SUPPRESSES_STALE_FUTURE_INSTRUCTIONS_UNTIL_EXACT_OWNER_REPLAY_"
    "AND_FRESH_REOPTIMISATION_CERTIFY_THE_SUFFIX"
)


class PlayalongLiveSessionError(ValueError):
    pass


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _action_from_choice(choice_id: str, when: str) -> RecoveryAction:
    cid = str(choice_id)
    if cid.startswith("law:"):
        return RecoveryAction(when, "law", cid, f"Change conscription law to {cid.split(':',1)[1].replace('_',' ').title()}.")
    if cid.startswith("construction:"):
        return RecoveryAction(when, "construction", cid, f"Take construction action {cid}.")
    if cid.startswith("production:"):
        return RecoveryAction(when, "production", cid, f"Take production action {cid}.")
    if cid.startswith("focus:"):
        return RecoveryAction(when, "focus", cid, f"Take focus action {cid}.")
    if cid.startswith("research:"):
        return RecoveryAction(when, "research", cid, f"Take research action {cid}.")
    return RecoveryAction(when, "decision", cid, f"Take {cid}.")


@dataclass(frozen=True, slots=True)
class LiveReplayOutcome:
    """Exact owner replay result at the user's observed date.

    ``decision_menu`` is what the authoritative replay engine proves is available now.
    ``recommended_choice_id`` may be supplied only by a search/re-optimisation owner;
    the live-session controller never invents a tie-break.
    """

    observed_date: str
    owner_state: PlayalongOwnerState
    decision_kind: str
    decision_menu: tuple[str, ...]
    recommended_choice_id: str | None = None
    rationale: str | None = None
    provenance: str = "EXACT_OWNER_REPLAY"

    def __post_init__(self) -> None:
        if self.owner_state.checkpoint_date != self.observed_date:
            raise PlayalongLiveSessionError("replayed owner state is not anchored to observed_date")
        if not self.decision_kind or not self.decision_menu:
            raise PlayalongLiveSessionError("live replay outcome requires a nonempty current decision menu")
        if self.recommended_choice_id is not None and self.recommended_choice_id not in self.decision_menu:
            raise PlayalongLiveSessionError("recommended replay choice is outside current decision menu")

    def to_dict(self) -> dict[str, Any]:
        return {
            "observed_date": self.observed_date,
            "owner_state": self.owner_state.to_dict(),
            "decision_kind": self.decision_kind,
            "decision_menu": list(self.decision_menu),
            "recommended_choice_id": self.recommended_choice_id,
            "rationale": self.rationale,
            "provenance": self.provenance,
        }


@dataclass(frozen=True, slots=True)
class LiveReplanBundle:
    """Fresh suffix search output produced from a replayed owner state."""

    advisor: Mapping[str, Any]
    frontier: Mapping[str, Any]
    owner_checkpoints: tuple[Mapping[str, Any], ...] = ()
    search_status: str = "FRESH_INTEGRATED_REOPTIMISATION"

    def __post_init__(self) -> None:
        afp = str(self.advisor.get("fingerprint", ""))
        ffp = str(self.frontier.get("fingerprint", ""))
        if not afp or not ffp:
            raise PlayalongLiveSessionError("replan bundle requires advisor/frontier fingerprints")
        if str(self.advisor.get("source_frontier_fingerprint", "")) != ffp:
            raise PlayalongLiveSessionError("replan advisor/frontier provenance mismatch")


@dataclass(frozen=True, slots=True)
class LivePlayalongAdvice:
    session_id: str
    report_index: int
    country_tag: str
    observed_date: str
    classification: str
    confidence: str
    source_advisor_fingerprint: str
    source_frontier_fingerprint: str
    recommended_path_id: str | None
    due_now: tuple[RecoveryAction, ...]
    upcoming: tuple[RecoveryAction, ...]
    replay_checkpoint_fingerprint: str | None = None
    replay_owner_state_fingerprint: str | None = None
    replay_performed: bool = False
    reoptimisation_performed: bool = False
    future_instructions_suppressed: bool = False
    message: str = ""
    schema_version: int = LIVE_SESSION_SCHEMA
    version: str = LIVE_SESSION_VERSION
    status: str = LIVE_SESSION_STATUS
    boundary: str = LIVE_SESSION_BOUNDARY

    @property
    def fingerprint(self) -> str:
        return "liveplayalongadvice-" + sha256(
            _canonical(self.to_dict(include_fingerprint=False)).encode("utf-8")
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version,
            "version": self.version,
            "status": self.status,
            "boundary": self.boundary,
            "session_id": self.session_id,
            "report_index": self.report_index,
            "country_tag": self.country_tag,
            "observed_date": self.observed_date,
            "classification": self.classification,
            "confidence": self.confidence,
            "source_advisor_fingerprint": self.source_advisor_fingerprint,
            "source_frontier_fingerprint": self.source_frontier_fingerprint,
            "recommended_path_id": self.recommended_path_id,
            "due_now": [x.to_dict() for x in self.due_now],
            "upcoming": [x.to_dict() for x in self.upcoming],
            "replay_checkpoint_fingerprint": self.replay_checkpoint_fingerprint,
            "replay_owner_state_fingerprint": self.replay_owner_state_fingerprint,
            "replay_performed": self.replay_performed,
            "reoptimisation_performed": self.reoptimisation_performed,
            "future_instructions_suppressed": self.future_instructions_suppressed,
            "message": self.message,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


ReplayHandler = Callable[[PlayalongReplayCheckpoint, ObservedPlayalongCheckpoint], LiveReplayOutcome]
Reoptimizer = Callable[[LiveReplayOutcome, ObservedPlayalongCheckpoint], LiveReplanBundle]


class PlayalongLiveSession:
    """Persistent workflow state for repeated reports from one live HOI4 campaign.

    Heavy Shared/source catalogs are intentionally *not* stored here.  A production
    integration should keep those immutable caches in the process and inject a fresh
    lightweight replay/search engine per query.
    """

    def __init__(
        self,
        *,
        session_id: str,
        advisor: Mapping[str, Any],
        frontier: Mapping[str, Any],
        owner_checkpoints: Sequence[Mapping[str, Any] | PlayalongReplayCheckpoint] = (),
    ) -> None:
        self.session_id = str(session_id).strip()
        if not self.session_id:
            raise PlayalongLiveSessionError("session_id is required")
        self.advisor = dict(advisor)
        self.frontier = dict(frontier)
        self.report_index = 0
        self._checkpoints: dict[str, PlayalongReplayCheckpoint] = {}
        self._install_checkpoints(owner_checkpoints)
        self._validate_provenance()

    def _validate_provenance(self) -> None:
        afp = str(self.advisor.get("fingerprint", ""))
        ffp = str(self.frontier.get("fingerprint", ""))
        if not afp or not ffp:
            raise PlayalongLiveSessionError("live session requires advisor/frontier fingerprints")
        if str(self.advisor.get("source_frontier_fingerprint", "")) != ffp:
            raise PlayalongLiveSessionError("advisor/frontier provenance mismatch")
        for cp in self._checkpoints.values():
            if cp.source_advisor_fingerprint != afp or cp.source_frontier_fingerprint != ffp:
                raise PlayalongLiveSessionError("owner checkpoint provenance does not match active live-session plan")

    def _install_checkpoints(self, values: Sequence[Mapping[str, Any] | PlayalongReplayCheckpoint]) -> None:
        for raw in values:
            cp = raw if isinstance(raw, PlayalongReplayCheckpoint) else PlayalongReplayCheckpoint.from_mapping(raw)
            if cp.fingerprint in self._checkpoints:
                raise PlayalongLiveSessionError("duplicate owner checkpoint fingerprint")
            self._checkpoints[cp.fingerprint] = cp

    def _recovery_checkpoint_payloads(self) -> tuple[Mapping[str, Any], ...]:
        return tuple(cp.to_dict() for cp in sorted(self._checkpoints.values(), key=lambda x:(x.checkpoint_date,x.fingerprint)))

    @staticmethod
    def _split_due(actions: Sequence[RecoveryAction], observed_date: str) -> tuple[tuple[RecoveryAction, ...], tuple[RecoveryAction, ...]]:
        due = tuple(x for x in actions if x.date == observed_date)
        future = tuple(x for x in actions if x.date > observed_date)
        return due, future

    def _checkpoint_for_recovery(self, recovery: PlayalongRecoveryResult) -> PlayalongReplayCheckpoint | None:
        req = recovery.replay_request
        if not isinstance(req, Mapping):
            return None
        trusted = req.get("trusted_owner_checkpoint")
        if not isinstance(trusted, Mapping):
            return None
        fp = trusted.get("fingerprint")
        if fp is None:
            return None
        return self._checkpoints.get(str(fp))

    def _represented_advice(self, observed: ObservedPlayalongCheckpoint, recovery: PlayalongRecoveryResult) -> LivePlayalongAdvice:
        actions = tuple(recovery.remaining_branch_actions) + tuple(recovery.remaining_common_actions)
        # Preserve deterministic advisor order by date/category/action id after recovery
        # has already applied candidate-specific same-day priority internally.
        actions = tuple(sorted(actions, key=lambda x:(x.date, x.category, x.action_id)))
        due, future = self._split_due(actions, observed.date)
        return LivePlayalongAdvice(
            session_id=self.session_id,
            report_index=self.report_index,
            country_tag=observed.country_tag,
            observed_date=observed.date,
            classification=recovery.classification,
            confidence="EXACT_WITHIN_FROZEN_INTEGRATED_FRONTIER",
            source_advisor_fingerprint=recovery.source_advisor_fingerprint,
            source_frontier_fingerprint=recovery.source_frontier_fingerprint,
            recommended_path_id=recovery.recommended_path_id,
            due_now=due,
            upcoming=future,
            message="Live history remains inside the evaluated v0.62/v0.63 frontier; no owner replay was required.",
        )

    def report(
        self,
        observed_raw: Mapping[str, Any] | ObservedPlayalongCheckpoint,
        *,
        replay_handler: ReplayHandler | None = None,
        reoptimizer: Reoptimizer | None = None,
    ) -> LivePlayalongAdvice:
        self.report_index += 1
        observed = observed_raw if isinstance(observed_raw, ObservedPlayalongCheckpoint) else ObservedPlayalongCheckpoint.from_mapping(observed_raw)
        recovery = recover_playalong_checkpoint(
            self.advisor, self.frontier, observed, self._recovery_checkpoint_payloads(),
        )
        if recovery.replay_request is None:
            return self._represented_advice(observed, recovery)

        cp = self._checkpoint_for_recovery(recovery)
        if cp is None:
            return LivePlayalongAdvice(
                self.session_id, self.report_index, observed.country_tag, observed.date,
                recovery.classification, "FAIL_CLOSED_NO_TRUSTED_OWNER_CHECKPOINT",
                recovery.source_advisor_fingerprint, recovery.source_frontier_fingerprint,
                None, (), (), future_instructions_suppressed=True,
                message="The observed game diverged and no trusted machine-owned checkpoint can replay it. Recompile from observed state before issuing later instructions.",
            )
        if replay_handler is None:
            return LivePlayalongAdvice(
                self.session_id, self.report_index, observed.country_tag, observed.date,
                recovery.classification, "TRUSTED_CHECKPOINT_AVAILABLE_REPLAY_HANDLER_REQUIRED",
                recovery.source_advisor_fingerprint, recovery.source_frontier_fingerprint,
                None, (), (), replay_checkpoint_fingerprint=cp.fingerprint,
                future_instructions_suppressed=True,
                message="A trusted exact checkpoint exists, but owner replay has not been executed; stale future instructions are suppressed.",
            )

        replay = replay_handler(cp, observed)
        if replay.observed_date != observed.date:
            raise PlayalongLiveSessionError("replay handler returned a different observed date")
        if reoptimizer is None:
            due: tuple[RecoveryAction, ...] = ()
            if replay.recommended_choice_id is not None:
                due = (_action_from_choice(replay.recommended_choice_id, observed.date),)
            return LivePlayalongAdvice(
                self.session_id, self.report_index, observed.country_tag, observed.date,
                "EXACT_OWNER_REPLAY_CURRENT_DECISION_REOPTIMISATION_REQUIRED",
                "EXACT_OWNER_REPLAY_ONLY",
                recovery.source_advisor_fingerprint, recovery.source_frontier_fingerprint,
                None, due, (), replay_checkpoint_fingerprint=cp.fingerprint,
                replay_owner_state_fingerprint=replay.owner_state.fingerprint,
                replay_performed=True, future_instructions_suppressed=True,
                message="Exact owner replay reached the live date. The current decision may be shown, but future dated instructions remain suppressed until a fresh integrated suffix search completes.",
            )

        bundle = reoptimizer(replay, observed)
        # Install the fresh plan atomically only after complete provenance checks.
        new_advisor = dict(bundle.advisor)
        new_frontier = dict(bundle.frontier)
        if str(new_advisor.get("source_frontier_fingerprint", "")) != str(new_frontier.get("fingerprint", "")):
            raise PlayalongLiveSessionError("reoptimizer returned mismatched advisor/frontier provenance")
        new_cps: dict[str, PlayalongReplayCheckpoint] = {}
        for raw in bundle.owner_checkpoints:
            newcp = PlayalongReplayCheckpoint.from_mapping(raw)
            if newcp.source_advisor_fingerprint != str(new_advisor.get("fingerprint", "")) or newcp.source_frontier_fingerprint != str(new_frontier.get("fingerprint", "")):
                raise PlayalongLiveSessionError("reoptimizer returned checkpoint bound to wrong plan")
            new_cps[newcp.fingerprint] = newcp
        self.advisor, self.frontier, self._checkpoints = new_advisor, new_frontier, new_cps

        # We cannot assume the player has taken the current recommended choice merely
        # because the search recommends it.  Surface it as due-now; future plan is
        # conditional on that choice and can be shown only if the fresh advisor does so.
        due: tuple[RecoveryAction, ...] = ()
        if replay.recommended_choice_id is not None:
            due = (_action_from_choice(replay.recommended_choice_id, observed.date),)
        future = tuple(
            RecoveryAction(str(x.get("date")), str(x.get("category")), str(x.get("action_id")), str(x.get("instruction")))
            for x in new_advisor.get("actions", ())
            if isinstance(x, Mapping) and str(x.get("date", "")) > observed.date
        )
        return LivePlayalongAdvice(
            self.session_id, self.report_index, observed.country_tag, observed.date,
            "REPLAYED_AND_FRESH_SUFFIX_REOPTIMISED",
            str(bundle.search_status),
            str(new_advisor.get("fingerprint")), str(new_frontier.get("fingerprint")),
            str(new_advisor.get("selected_path_id")) if new_advisor.get("selected_path_id") is not None else None,
            due, future, replay_checkpoint_fingerprint=cp.fingerprint,
            replay_owner_state_fingerprint=replay.owner_state.fingerprint,
            replay_performed=True, reoptimisation_performed=True,
            future_instructions_suppressed=False,
            message="Observed divergence was replayed from exact owner state and the remaining suffix was freshly re-optimised.",
        )


__all__ = [
    "LIVE_SESSION_SCHEMA", "LIVE_SESSION_VERSION", "LIVE_SESSION_STATUS", "LIVE_SESSION_BOUNDARY",
    "PlayalongLiveSessionError", "LiveReplayOutcome", "LiveReplanBundle", "LivePlayalongAdvice",
    "PlayalongLiveSession",
]

