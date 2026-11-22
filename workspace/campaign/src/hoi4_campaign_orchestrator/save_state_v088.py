from __future__ import annotations

"""v0.88 clock-bound wrapper over the frozen v0.87 observed one-hour engine."""

from copy import deepcopy
from pathlib import Path
import re
from typing import Any, Mapping

from .binary_save_import import IronmanSaveImportReceipt, parse_melted_hoi4_save, StaleObservedOwnerError
from .observed_executable_validation import ExactObservedTickAlignedSliceEngine
from .playalong_owner_checkpoint import PlayalongOwnerState
from .save_state_foundation import (
    FOUNDATION_VERSION, FOUNDATION_STATUS, Hoi4SerializedClock, XpObservation,
    FoundationImportReceipt, FoundationSaveRoot, FoundationActionHorizon, FoundationSliceState,
    xp_observations_from_state,
)


def _raw_date_label(melted_path: str | Path) -> str:
    with Path(melted_path).open("r", encoding="utf-8", newline="") as handle:
        if handle.readline().rstrip("\r\n") != "HOI4txt":
            raise ValueError("melted save has wrong magic")
        for _ in range(64):
            line = handle.readline()
            if not line:
                break
            match = re.match(r"^date=(.*)$", line.rstrip("\r\n"))
            if match:
                return match.group(1).strip().strip('"')
    raise ValueError("melted save lacks raw date label")


def build_foundation_import_receipt(
    receipt_value: IronmanSaveImportReceipt | Mapping[str, Any], melted_path: str | Path,
) -> FoundationImportReceipt:
    receipt = receipt_value if isinstance(receipt_value, IronmanSaveImportReceipt) else IronmanSaveImportReceipt.from_mapping(receipt_value)
    legacy = receipt.to_dict()
    clock = Hoi4SerializedClock.from_raw_label(_raw_date_label(melted_path))
    return FoundationImportReceipt(legacy_receipt=legacy, clock=clock,
                                   xp_observations=xp_observations_from_state(receipt.observed_state))


def build_foundation_save_root(
    owner_value: PlayalongOwnerState | Mapping[str, Any], import_receipt: FoundationImportReceipt,
    *, observation_phase: str | None = None,
) -> FoundationSaveRoot:
    owner = owner_value if isinstance(owner_value, PlayalongOwnerState) else PlayalongOwnerState.from_mapping(owner_value)
    if owner.save_root_owner is None:
        raise ValueError("Playalong owner has no observed save root")
    root = deepcopy(dict(owner.save_root_owner))
    if str(root.get("receipt_fingerprint")) != import_receipt.legacy_fingerprint:
        raise ValueError("save root belongs to a different import receipt")
    return FoundationSaveRoot(legacy_root=root, import_fingerprint=import_receipt.fingerprint,
                              clock=import_receipt.clock, xp_observations=import_receipt.xp_observations,
                              observation_phase=observation_phase)


class ExactObservedClockBoundSliceEngine:
    """Foundation-only wrapper. Domain transition remains owned by v0.87 engine."""
    ACTION_ID = ExactObservedTickAlignedSliceEngine.ACTION_ID

    def __init__(self, foundation_root: FoundationSaveRoot):
        self.foundation_root = foundation_root
        self._legacy = ExactObservedTickAlignedSliceEngine()

    def _owner(self, owner_value: PlayalongOwnerState | Mapping[str, Any]) -> PlayalongOwnerState:
        owner = owner_value if isinstance(owner_value, PlayalongOwnerState) else PlayalongOwnerState.from_mapping(owner_value)
        if owner.save_root_owner is None or str(owner.save_root_owner.get("fingerprint")) != self.foundation_root.legacy_fingerprint:
            raise StaleObservedOwnerError("foundation root is stale for supplied Playalong owner")
        return owner

    def initial_state(self, owner_value: PlayalongOwnerState | Mapping[str, Any]) -> FoundationSliceState:
        owner = self._owner(owner_value)
        legacy = self._legacy.initial_state(owner)
        horizon = FoundationActionHorizon(root_fingerprint=self.foundation_root.fingerprint,
                                          clock_fingerprint=self.foundation_root.clock.fingerprint,
                                          start_serial_hour=self.foundation_root.clock.serial_hour)
        return FoundationSliceState(legacy_slice=legacy.to_dict(), foundation_root_fingerprint=self.foundation_root.fingerprint,
                                    start_clock=self.foundation_root.clock, current_serial_hour=self.foundation_root.clock.serial_hour,
                                    horizon=horizon)

    def enumerate_legal_actions(self, owner_value: PlayalongOwnerState | Mapping[str, Any], *, expected_owner_fingerprint: str):
        owner = self._owner(owner_value)
        legacy = self._legacy.enumerate_legal_actions(owner, expected_owner_fingerprint=expected_owner_fingerprint)[0]
        horizon = FoundationActionHorizon(root_fingerprint=self.foundation_root.fingerprint,
                                          clock_fingerprint=self.foundation_root.clock.fingerprint,
                                          start_serial_hour=self.foundation_root.clock.serial_hour)
        row = deepcopy(dict(legacy))
        row["foundation_root_fingerprint"] = self.foundation_root.fingerprint
        row["clock"] = self.foundation_root.clock.to_dict()
        row["action_horizon"] = horizon.to_dict()
        row["exact_prediction_horizon_hours"] = 1
        return (row,)

    def advance(self, owner_value: PlayalongOwnerState | Mapping[str, Any], state_value: FoundationSliceState | Mapping[str, Any], *, action_id: str, hours: Any = 1) -> FoundationSliceState:
        owner = self._owner(owner_value)
        state = state_value if isinstance(state_value, FoundationSliceState) else FoundationSliceState.from_mapping(state_value)
        if state.foundation_root_fingerprint != self.foundation_root.fingerprint:
            raise StaleObservedOwnerError("foundation slice belongs to a different or stale save root")
        from .save_rooted_playalong import SaveRootedSliceState
        legacy_state = SaveRootedSliceState.from_mapping(state.legacy_slice)
        advanced = self._legacy.advance(owner, legacy_state, action_id=action_id, hours=hours)
        elapsed = float(advanced.elapsed_hours)
        # v0.87 engine permits split sub-hour checkpoints.  Chronology identity is exact
        # at the observed hour boundaries; sub-hour export/resume retains start serial hour.
        current_serial = self.foundation_root.clock.serial_hour + (1 if elapsed == 1.0 else 0)
        return FoundationSliceState(legacy_slice=advanced.to_dict(), foundation_root_fingerprint=self.foundation_root.fingerprint,
                                    start_clock=self.foundation_root.clock, current_serial_hour=current_serial, horizon=state.horizon)

    def search(self, owner_value: PlayalongOwnerState | Mapping[str, Any], *, expected_owner_fingerprint: str) -> dict[str, Any]:
        owner = self._owner(owner_value)
        action = self.enumerate_legal_actions(owner, expected_owner_fingerprint=expected_owner_fingerprint)[0]
        terminal = self.advance(owner, self.initial_state(owner), action_id=self.ACTION_ID, hours=1)
        body = {
            "schema_version": 2, "version": FOUNDATION_VERSION, "status": FOUNDATION_STATUS,
            "foundation_root_fingerprint": self.foundation_root.fingerprint,
            "legacy_root_fingerprint": self.foundation_root.legacy_fingerprint,
            "clock_fingerprint": self.foundation_root.clock.fingerprint,
            "action_universe": [action], "evaluated_continuations": 1,
            "pareto_survivors": [{"action_id": self.ACTION_ID, "terminal": terminal.to_dict()}],
            "exactness": {
                "foundation": "EXACT serialization/chronology/identity over bound observed root",
                "transition": "delegated unchanged to frozen v0.87 OBSERVED-EXACT one-hour endpoint",
                "phase_evidence": "OBSERVATION_ONLY_NO_TRANSITION_EFFECT",
                "future_daily_mechanics": "UNRESOLVED_FAIL_CLOSED",
                "exact_prediction_horizon_hours": 1,
            },
            "recommendation": {"at": action["decision_timestamp"], "action_id": self.ACTION_ID,
                               "instruction": action["instruction"], "valid_until": action["next_boundary"]},
        }
        from hashlib import sha256
        import json
        body["fingerprint"] = "foundationsearch-" + sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()[:24]
        return body


def foundation_split_resume_check(owner_value: PlayalongOwnerState | Mapping[str, Any], root: FoundationSaveRoot) -> dict[str, Any]:
    engine = ExactObservedClockBoundSliceEngine(root)
    owner = owner_value if isinstance(owner_value, PlayalongOwnerState) else PlayalongOwnerState.from_mapping(owner_value)
    initial = engine.initial_state(owner)
    direct = engine.advance(owner, initial, action_id=engine.ACTION_ID, hours=1)
    half = engine.advance(owner, initial, action_id=engine.ACTION_ID, hours="0.5")
    resumed = FoundationSliceState.from_mapping(half.to_dict())
    split = engine.advance(owner, resumed, action_id=engine.ACTION_ID, hours="0.5")
    if direct.legacy_slice != split.legacy_slice or direct.current_serial_hour != split.current_serial_hour:
        raise ValueError("foundation split/resume diverged")
    return {"status": "PASS", "terminal_fingerprint": direct.fingerprint,
            "legacy_terminal_fingerprint": direct.legacy_slice.get("fingerprint"),
            "clock_fingerprint": root.clock.fingerprint, "terminal_serial_hour": direct.current_serial_hour}


__all__ = ["build_foundation_import_receipt", "build_foundation_save_root", "ExactObservedClockBoundSliceEngine", "foundation_split_resume_check"]
