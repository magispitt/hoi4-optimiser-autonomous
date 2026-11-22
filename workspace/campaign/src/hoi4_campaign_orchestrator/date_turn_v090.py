from __future__ import annotations

"""v0.90 Campaign-owned chronology and trusted Shared factory-owner handoff.

The v0.89 date-turn output owner stays byte-identical when this feature is
switched off. No efficiency, capacity, reassignment or speed-cache formulas.
"""

from copy import deepcopy
from dataclasses import dataclass, replace
from decimal import Decimal
from hashlib import sha256
import json
from typing import Any, Mapping

from hoi4_shared_context.owner_transition import (
    EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE,
    EXACTNESS_UNRESOLVED_FAIL_CLOSED, STATUS_EXECUTED, normalize_owner_status,
)
from .date_turn_v089 import (
    BoundedPhaseAwareDateTurnEngine, V089BoundedDateTurnRoot,
    V089BoundedTransitionState,
    PHASE_PRE_DATE_TURN, PHASE_DATE_TURN_COMPLETE, PHASE_POST_TURN_COMPLETE,
)
from .factory_capture_v090 import (
    CapturedFactoryRoot, EVIDENCE_AUTHORITATIVE, EVIDENCE_TEST_PARTIAL,
    validate_complete_midnight_lines,
)
from .macro_factory_bridge_v090 import MacroFactoryBridge, MacroFactoryAPIUnavailable

V090_VERSION = "0.90.0-CAMPAIGN-INTEGRATION-REVISION"
V090_SCHEMA = 2
FACTORY_API_UNAVAILABLE = "MACRO_FACTORY_SHARED_API_UNAVAILABLE"
FACTORY_EVIDENCE_INCOMPLETE = "FACTORY_OWNER_AUTHORITATIVE_EVIDENCE_UNAVAILABLE"
FACTORY_MODIFIER_PROVENANCE_UNRESOLVED = "FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED"
FACTORY_CAPACITY_UNRESOLVED = "FACTORY_CAPACITY_UNRESOLVED"
FACTORY_REASSIGNMENT_UNRESOLVED = "FACTORY_REASSIGNMENT_SEMANTICS_UNRESOLVED"
MODEL_SWITCH_UNRESOLVED = "NO_MODEL_SWITCH"
SPEED_CACHE_UNRESOLVED = "PRODUCTION_SPEED_CACHE_RECOMPUTATION_UNRESOLVED"
NEW_FACTORY_ACTIVATION_UNRESOLVED = "NEW_FACTORY_ACTIVATION_UNRESOLVED"
AUTOMATIC_MIL_ALLOCATION_UNRESOLVED = "AUTOMATIC_MIL_ALLOCATION_UNRESOLVED"
STOCK_ROUTING_UNRESOLVED = "STOCK_ROUTING_UNRESOLVED"
FACTORY_OWNER_UNCHANGED_ACTION = "continue:factory-unchanged-assignment:date-turn"
FACTORY_SUPPORTED_PHASE = "MACRO_FACTORY_EFFICIENCY_DATE_TURN"
EXACTNESS_ROOT = "BOUNDED_ROOT_EXACT"


class V090IntegrationError(ValueError):
    pass


def _hash(payload: Mapping[str, Any]) -> str:
    return sha256(json.dumps(_json_copy(payload), sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False).encode()).hexdigest()


def _json_copy(value: Any) -> Any:
    """Canonical JSON transport, not an economic/efficiency calculation."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Mapping):
        return {str(k): _json_copy(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_copy(v) for v in value]
    return value


def combine_exactness(*exactness: str, status: str = STATUS_EXECUTED) -> str:
    """No candidate may gain root exactness through adjacent exact owners."""
    if normalize_owner_status(status) != STATUS_EXECUTED or not exactness:
        return EXACTNESS_UNRESOLVED_FAIL_CLOSED
    if any(x not in (EXACTNESS_ROOT, EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE)
           for x in exactness):
        return EXACTNESS_UNRESOLVED_FAIL_CLOSED
    if EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE in exactness:
        return EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE
    return EXACTNESS_ROOT


def blocker(reason: str, *, owner: str = "Campaign",
            phase: str = FACTORY_SUPPORTED_PHASE, required: bool = True) -> dict[str, Any]:
    return {"owner": owner, "blocker_reason": reason, "phase": phase,
            "exactness_class": EXACTNESS_UNRESOLVED_FAIL_CLOSED,
            "required_dependency": required}


def _append_blocker(rows: list[Mapping[str, Any]], reason: str, *, owner: str = "Macro",
                    required: bool = True) -> None:
    if not any(x.get("blocker_reason") == reason for x in rows):
        rows.append(blocker(reason, owner=owner, required=required))


def _trusted_pre_turn_modifier_ledger(root: V089BoundedDateTurnRoot,
                                      capture: CapturedFactoryRoot) -> Mapping[str, Any] | None:
    """Future separately reviewed resolver-only extension point; intentionally empty.

    No untrusted caller ledger parameter exists on the Campaign production API.
    The current ENG v0.89 source does not certify this complete PRE-TURN ledger.
    Tests may monkeypatch this private function, but cannot turn a partial
    capture into an independently verified real-save capture.
    """
    return None


@dataclass(frozen=True)
class V090State:
    v089: V089BoundedTransitionState
    factory_state: Mapping[str, Any] | None
    factory_fingerprint: str | None
    captured_root_fingerprint: str | None
    source_receipt_fingerprint: str | None
    evidence_class: str
    exactness_class: str  # whole requested Campaign continuation
    factory_slice_exactness: str  # separate implemented Macro factory slice
    factory_audit: tuple[Mapping[str, Any], ...] = ()
    blockers: tuple[Mapping[str, Any], ...] = ()
    schema_version: int = V090_SCHEMA
    version: str = V090_VERSION

    def to_dict(self, include_fingerprint: bool = True) -> dict[str, Any]:
        value = {
            "schema_version": self.schema_version, "version": self.version,
            "v089": self.v089.to_dict(), "factory_state": deepcopy(self.factory_state),
            "factory_fingerprint": self.factory_fingerprint,
            "captured_root_fingerprint": self.captured_root_fingerprint,
            "source_receipt_fingerprint": self.source_receipt_fingerprint,
            "evidence_class": self.evidence_class, "exactness_class": self.exactness_class,
            "factory_slice_exactness": self.factory_slice_exactness,
            "factory_audit": _json_copy(list(self.factory_audit)),
            "blockers": _json_copy(list(self.blockers)),
        }
        if include_fingerprint:
            value["fingerprint"] = self.fingerprint
        return value

    @property
    def fingerprint(self) -> str:
        return "v090campaignstate-" + _hash(self.to_dict(include_fingerprint=False))[:24]

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "V090State":
        if raw.get("schema_version") != V090_SCHEMA or raw.get("version") != V090_VERSION:
            raise V090IntegrationError("V090_STATE_SCHEMA_OR_VERSION_MISMATCH")
        value = cls(
            v089=V089BoundedTransitionState.from_mapping(raw["v089"]),
            factory_state=deepcopy(raw["factory_state"]),
            factory_fingerprint=raw["factory_fingerprint"],
            captured_root_fingerprint=raw["captured_root_fingerprint"],
            source_receipt_fingerprint=raw["source_receipt_fingerprint"],
            evidence_class=raw["evidence_class"],
            exactness_class=raw["exactness_class"],
            factory_slice_exactness=raw["factory_slice_exactness"],
            factory_audit=tuple(deepcopy(raw["factory_audit"])),
            blockers=tuple(deepcopy(raw["blockers"])))
        if raw.get("fingerprint") != value.fingerprint:
            raise V090IntegrationError("V090_STATE_SERIALIZED_FINGERPRINT_MISMATCH")
        return value


class V090FactoryCampaignEngine:
    """Fail-closed factory-slice composition around the frozen v0.89 engine.

    Every checkpoint phase is independently reproduced from a verified capture,
    not merely from the caller's newly recomputed canonical fingerprints.
    """

    def __init__(self, root: V089BoundedDateTurnRoot, *,
                 capture: CapturedFactoryRoot | None = None,
                 bridge: MacroFactoryBridge | None = None):
        if not root.accepted_root_eligible:
            raise V090IntegrationError("V090_UNACCEPTED_V089_ROOT")
        if capture is not None:
            if capture.root_fingerprint != root.fingerprint or capture.raw_save_sha256 != root.raw_save_sha256:
                raise V090IntegrationError("V090_STALE_FACTORY_CAPTURE_ROOT")
            validate_complete_midnight_lines(capture.lines, root)
            if capture.evidence_class not in (EVIDENCE_AUTHORITATIVE, EVIDENCE_TEST_PARTIAL):
                raise V090IntegrationError("V090_UNRECOGNIZED_EVIDENCE_CLASS")
        self.root = root
        self.legacy = BoundedPhaseAwareDateTurnEngine(root)
        # Deep-copy mutable decoded contents without cloning the private receipt
        # verification token (which has identity, not equality, semantics).
        self.capture = (None if capture is None else replace(
            capture, lines=deepcopy(capture.lines),
            equipment_models=deepcopy(capture.equipment_models),
            factory_counts=deepcopy(capture.factory_counts)))
        self.bridge = bridge
        self._capture_identity = None if capture is None else _hash(capture.macro_payload())

    def certified_v089_disabled(self) -> V089BoundedTransitionState:
        """Original certified 30 transitions; not routed through factory owner."""
        return self.legacy.execute_direct()

    def _bridge(self) -> MacroFactoryBridge:
        if self.bridge is None:
            self.bridge = MacroFactoryBridge()
        return self.bridge

    def _is_authoritative(self) -> bool:
        capture = self.capture
        return (capture is not None and capture.independently_verified
                and capture.evidence_class == EVIDENCE_AUTHORITATIVE
                and capture.root_fingerprint == self.root.fingerprint
                and capture.raw_save_sha256 == self.root.raw_save_sha256
                and capture.raw_label == self.root.start_clock.raw_label
                and _hash(capture.macro_payload()) == self._capture_identity)

    def _unchecked_initial(self) -> V090State:
        legacy = self.legacy.initial_state()
        cap = self.capture
        evidence = EVIDENCE_TEST_PARTIAL if cap is None else cap.evidence_class
        payload = None
        fingerprint = None
        slice_exactness = EXACTNESS_UNRESOLVED_FAIL_CLOSED
        errors: list[Mapping[str, Any]] = []
        audit: list[Mapping[str, Any]] = []
        if cap is None:
            _append_blocker(errors, FACTORY_EVIDENCE_INCOMPLETE)
        elif not self._is_authoritative():
            _append_blocker(errors, EVIDENCE_TEST_PARTIAL)
        else:
            try:
                # NO arbitrary caller-supplied ledger: the internal owner resolver
                # returns None until independently accepted pre-turn provenance exists.
                ledger = _trusted_pre_turn_modifier_ledger(self.root, cap)
                if (isinstance(ledger, Mapping) and
                        ("TEST_FIXTURE" in str(ledger.get("evidence_id", "")).upper() or
                         "SYNTHETIC" in str(ledger.get("evidence_id", "")).upper())):
                    # An explicitly synthetic complete ledger may exercise the
                    # API in tests, but cannot authorize the Campaign state.
                    evidence = EVIDENCE_TEST_PARTIAL
                    _append_blocker(errors, EVIDENCE_TEST_PARTIAL)
                outcome = self._bridge().import_observation(
                    cap.macro_payload(), trusted_modifier_ledger=ledger)
                if normalize_owner_status(outcome.status) == STATUS_EXECUTED:
                    payload, fingerprint = outcome.owner_state, outcome.owner_fingerprint
                    if payload is None or fingerprint is None:
                        raise V090IntegrationError("V090_MACRO_IMPORT_OWNER_MISSING")
                    self._bridge()._assignment_inventory(payload)
                    slice_exactness = "OBSERVED_EXACT"
                else:
                    _append_blocker(errors, outcome.blocker_reason or "MACRO_FACTORY_OWNER_IMPORT_BLOCKED")
                audit.append({
                    "owner": "Macro", "phase": "PRE_DATE_TURN_IMPORT", "status": outcome.status,
                    "owner_exactness_class": outcome.exactness_class,
                    "owner_fingerprint_after": outcome.owner_fingerprint,
                    "blocker_reason": outcome.blocker_reason,
                    "events": deepcopy(list(outcome.events)), "mutations": [],
                })
            except (MacroFactoryAPIUnavailable, ValueError, TypeError) as exc:
                _append_blocker(errors, FACTORY_API_UNAVAILABLE + ":" + str(exc))
        for code in (FACTORY_CAPACITY_UNRESOLVED,
                     FACTORY_REASSIGNMENT_UNRESOLVED, MODEL_SWITCH_UNRESOLVED):
            _append_blocker(errors, code, required=False)
        return V090State(
            v089=legacy, factory_state=deepcopy(payload), factory_fingerprint=fingerprint,
            captured_root_fingerprint=None if cap is None else cap.root_fingerprint,
            source_receipt_fingerprint=None if cap is None else cap.source_receipt_fingerprint,
            evidence_class=evidence,
            exactness_class=(EXACTNESS_ROOT if payload is not None and
                             evidence == EVIDENCE_AUTHORITATIVE
                             else EXACTNESS_UNRESOLVED_FAIL_CLOSED),
            factory_slice_exactness=slice_exactness,
            factory_audit=tuple(audit), blockers=tuple(errors))

    def _unchecked_date(self, state: V090State) -> V090State:
        legacy = self.legacy.execute_date_turn_batch(state.v089)
        errors = list(state.blockers)
        audit = list(state.factory_audit)
        payload = deepcopy(state.factory_state)
        fingerprint = state.factory_fingerprint
        slice_exactness = EXACTNESS_UNRESOLVED_FAIL_CLOSED
        if self._is_authoritative() and payload is not None and fingerprint is not None:
            try:
                outcome = self._bridge().step_unchanged(payload, fingerprint)
                if (normalize_owner_status(outcome.status) == STATUS_EXECUTED and
                        outcome.exactness_class == EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE and
                        outcome.phase == "DATE_TURN_BATCH"):
                    payload = deepcopy(outcome.owner_state_after)
                    fingerprint = outcome.owner_fingerprint_after
                    slice_exactness = EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE
                    audit.append({
                        "owner": "Macro", "mechanic": "factory_efficiency_unchanged_assignment",
                        "phase": outcome.phase, "status": outcome.status,
                        "owner_exactness_class": outcome.exactness_class,
                        "owner_fingerprint_before": outcome.owner_fingerprint_before,
                        "owner_fingerprint_after": fingerprint,
                        "mutations": deepcopy(list(outcome.mutations)),
                        "events": deepcopy(list(outcome.events)),
                    })
                else:
                    _append_blocker(errors, outcome.blocker_reason or "MACRO_FACTORY_DATE_TURN_BLOCKED")
            except (MacroFactoryAPIUnavailable, ValueError, TypeError) as exc:
                _append_blocker(errors, "MACRO_FACTORY_API_FAILURE:" + str(exc))
        return V090State(
            v089=legacy, factory_state=payload, factory_fingerprint=fingerprint,
            captured_root_fingerprint=state.captured_root_fingerprint,
            source_receipt_fingerprint=state.source_receipt_fingerprint,
            evidence_class=state.evidence_class,
            exactness_class=(combine_exactness(EXACTNESS_ROOT, slice_exactness)
                             if state.evidence_class == EVIDENCE_AUTHORITATIVE
                             else EXACTNESS_UNRESOLVED_FAIL_CLOSED),
            factory_slice_exactness=slice_exactness,
            factory_audit=tuple(audit), blockers=tuple(errors))

    def _unchecked_housekeeping(self, state: V090State) -> V090State:
        legacy = self.legacy.execute_post_turn_housekeeping(state.v089)
        errors = list(state.blockers)
        audit = list(state.factory_audit)
        payload = deepcopy(state.factory_state)
        fingerprint = state.factory_fingerprint
        slice_exactness = EXACTNESS_UNRESOLVED_FAIL_CLOSED
        if (self._is_authoritative() and payload is not None and fingerprint is not None and
                state.factory_slice_exactness == EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE):
            try:
                outcome = self._bridge().step_housekeeping(payload, fingerprint)
                if (normalize_owner_status(outcome.status) == STATUS_EXECUTED and
                        outcome.exactness_class == EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE and
                        outcome.phase == "POST_TURN_HOUSEKEEPING"):
                    payload = deepcopy(outcome.owner_state_after)
                    fingerprint = outcome.owner_fingerprint_after
                    slice_exactness = EXACTNESS_BOUNDED_EXECUTABLE_CANDIDATE
                    audit.append({
                        "owner": "Macro", "mechanic": "factory_efficiency_post_turn_housekeeping",
                        "phase": outcome.phase, "status": outcome.status,
                        "owner_exactness_class": outcome.exactness_class,
                        "owner_fingerprint_before": outcome.owner_fingerprint_before,
                        "owner_fingerprint_after": fingerprint,
                        "mutations": deepcopy(list(outcome.mutations)),
                        "events": deepcopy(list(outcome.events)),
                    })
                else:
                    _append_blocker(errors, outcome.blocker_reason or "MACRO_FACTORY_HOUSEKEEPING_BLOCKED")
            except (MacroFactoryAPIUnavailable, ValueError, TypeError) as exc:
                _append_blocker(errors, "MACRO_FACTORY_API_FAILURE:" + str(exc))
        for reason in (SPEED_CACHE_UNRESOLVED, NEW_FACTORY_ACTIVATION_UNRESOLVED,
                       AUTOMATIC_MIL_ALLOCATION_UNRESOLVED, STOCK_ROUTING_UNRESOLVED):
            _append_blocker(errors, reason)
        # Successful *owner slice* never authorizes the incomplete full .2 state.
        return V090State(
            v089=legacy, factory_state=payload, factory_fingerprint=fingerprint,
            captured_root_fingerprint=state.captured_root_fingerprint,
            source_receipt_fingerprint=state.source_receipt_fingerprint,
            evidence_class=state.evidence_class,
            exactness_class=EXACTNESS_UNRESOLVED_FAIL_CLOSED,
            factory_slice_exactness=slice_exactness,
            factory_audit=tuple(audit), blockers=tuple(errors))

    def _expected_state(self, phase: str) -> V090State:
        """Replay phase from verified root; never trust caller canonical hash alone."""
        expected = self._unchecked_initial()
        if phase == PHASE_PRE_DATE_TURN:
            return expected
        expected = self._unchecked_date(expected)
        if phase == PHASE_DATE_TURN_COMPLETE:
            return expected
        expected = self._unchecked_housekeeping(expected)
        if phase == PHASE_POST_TURN_COMPLETE:
            return expected
        raise V090IntegrationError("V090_UNKNOWN_PHASE")

    def _validate(self, state: V090State, *, phase: str) -> None:
        self.legacy._validate_state(state.v089)
        if state.v089.phase != phase:
            raise V090IntegrationError("V090_UNEXPECTED_PHASE")
        if not self.root.accepted_root_eligible:
            raise V090IntegrationError("V090_UNACCEPTED_V089_ROOT")
        if self.capture is not None and _hash(self.capture.macro_payload()) != self._capture_identity:
            raise V090IntegrationError("V090_SOURCE_CAPTURE_TAMPERED")
        expected = self._expected_state(phase)
        if state.v089.to_dict() != expected.v089.to_dict():
            raise V090IntegrationError("V090_STALE_OR_TAMPERED_V089_PHASE_HANDOFF")
        if (state.factory_state != expected.factory_state or
                state.factory_fingerprint != expected.factory_fingerprint):
            raise V090IntegrationError("V090_TAMPERED_MACRO_OWNER_HANDOFF_TRUSTED_CHAIN")
        if state.to_dict() != expected.to_dict():
            raise V090IntegrationError("V090_STALE_OR_TAMPERED_CAMPAIGN_PHASE_HANDOFF")

    def initial_state(self) -> V090State:
        return self._expected_state(PHASE_PRE_DATE_TURN)

    def legal_factory_actions(self) -> tuple[str, ...]:
        if not self._is_authoritative():
            return ()
        initial = self._expected_state(PHASE_PRE_DATE_TURN)
        if (initial.evidence_class != EVIDENCE_AUTHORITATIVE or
                initial.factory_state is None or initial.factory_fingerprint is None):
            return ()
        return (FACTORY_OWNER_UNCHANGED_ACTION,)

    def request_factory_action(self, action: str) -> None:
        if action != FACTORY_OWNER_UNCHANGED_ACTION or action not in self.legal_factory_actions():
            reason = (MODEL_SWITCH_UNRESOLVED if "switch" in action or "model" in action
                      else FACTORY_REASSIGNMENT_UNRESOLVED if "reassign" in action
                      else FACTORY_MODIFIER_PROVENANCE_UNRESOLVED)
            raise V090IntegrationError("V090_FACTORY_ACTION_BLOCKED:" + reason + ":" + action)

    def execute_date_turn(self, state_value: V090State | Mapping[str, Any]) -> V090State:
        state = state_value if isinstance(state_value, V090State) else V090State.from_mapping(state_value)
        self._validate(state, phase=PHASE_PRE_DATE_TURN)
        return self._unchecked_date(state)

    def execute_housekeeping(self, state_value: V090State | Mapping[str, Any]) -> V090State:
        state = state_value if isinstance(state_value, V090State) else V090State.from_mapping(state_value)
        self._validate(state, phase=PHASE_DATE_TURN_COMPLETE)
        return self._unchecked_housekeeping(state)

    def execute_direct(self) -> V090State:
        return self.execute_housekeeping(self.execute_date_turn(self.initial_state()))

    def split_resume_equivalence(self) -> dict[str, str]:
        midway = self.execute_date_turn(self.initial_state())
        restored = V090State.from_mapping(midway.to_dict())
        split = self.execute_housekeeping(restored)
        direct = self.execute_direct()
        if split.to_dict() != direct.to_dict():
            raise V090IntegrationError("V090_DIRECT_SPLIT_RESUME_MISMATCH")
        return {"status": "PASS", "direct_fingerprint": direct.fingerprint,
                "split_fingerprint": split.fingerprint,
                "v089_terminal_fingerprint": direct.v089.fingerprint}
