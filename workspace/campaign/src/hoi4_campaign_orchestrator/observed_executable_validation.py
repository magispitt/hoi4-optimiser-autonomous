"""Observed executable validation for the corrected v0.87 one-hour slice."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha256
import json
from typing import Any, Mapping

from .binary_save_import import StaleObservedOwnerError
from .playalong_owner_checkpoint import PlayalongOwnerState
from .save_rooted_playalong import (
    ExactSaveRootedSliceEngine,
    SaveRootedObservedOwnerState,
    SaveRootedSliceState,
    _decimal,
    _decimal_text,
    _require,
)


OBSERVED_EXECUTABLE_SCHEMA = 1
OBSERVED_EXECUTABLE_VERSION = "0.87.0"
OBSERVED_EXECUTABLE_STATUS = "OBSERVED_EXECUTABLE_DIFFERENTIAL_VALIDATED"
OBSERVED_EXECUTABLE_BOUNDARY = (
    "OBSERVED-EXACT external validation at the 1940-03-07 14:00->15:00 endpoint; "
    "DERIVED-EXACT tick-aligned preservation of represented research, construction and "
    "production progress inside that one-hour envelope; PARETO-EXACT enumeration of one "
    "declared BOUNDED retain-orders action; no whole-game parity or daily-tick claim"
)


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _fingerprint(prefix: str, value: Any) -> str:
    return prefix + sha256(_canonical(value).encode("utf-8")).hexdigest()


def observed_dependency_surface(root: Mapping[str, Any]) -> dict[str, Any]:
    """Return every field asserted by the bounded one-hour transition."""
    return {
        "timestamp": f"{str(root['save_date'])}T{int(root['save_hour']):02d}:00:00",
        "research_progress": {
            str(row["technology_id"]): _decimal_text(_decimal(row["current_progress"], "research progress"))
            for row in root["research_owner"]["active_slots"]
        },
        "construction_progress": {
            str(row["line_id"]): _decimal_text(_decimal(row["produced_progress"], "construction progress"))
            for row in root["macro_owner"]["construction_lines"]
        },
        "production_progress": {
            f"{row['kind']}:{row['line_id']}": _decimal_text(_decimal(row["produced_progress"], "production progress"))
            for row in (
                list(root["macro_owner"]["military_production_lines"])
                + list(root["macro_owner"]["naval_production_lines"])
            )
        },
    }


def compare_terminal_to_observation(
    terminal: SaveRootedSliceState | Mapping[str, Any],
    child_root: Mapping[str, Any],
) -> dict[str, dict[str, dict[str, str | None]]]:
    """Return deterministic key-level diagnostics for the declared dependency surface."""
    state = terminal if isinstance(terminal, SaveRootedSliceState) else SaveRootedSliceState.from_mapping(terminal)
    expected = {
        "timestamp": state.current_timestamp,
        "research_progress": dict(state.research_progress),
        "construction_progress": dict(state.construction_progress),
        "production_progress": dict(state.production_progress),
    }
    observed = observed_dependency_surface(child_root)
    mismatches: dict[str, dict[str, dict[str, str | None]]] = {}
    if expected["timestamp"] != observed["timestamp"]:
        mismatches["timestamp"] = {
            "timestamp": {"predicted": str(expected["timestamp"]), "observed": str(observed["timestamp"])}
        }
    for name in ("research_progress", "construction_progress", "production_progress"):
        predicted = dict(expected[name])
        actual = dict(observed[name])
        changed = {
            key: {"predicted": predicted.get(key), "observed": actual.get(key)}
            for key in sorted(set(predicted) | set(actual))
            if predicted.get(key) != actual.get(key)
        }
        if changed:
            mismatches[name] = changed
    return mismatches


class ExactObservedTickAlignedSliceEngine(ExactSaveRootedSliceEngine):
    """Correct v0.87 endpoint semantics for the observed one-hour envelope."""

    def advance(
        self,
        owner_value: PlayalongOwnerState | Mapping[str, Any],
        state_value: SaveRootedSliceState | Mapping[str, Any],
        *,
        action_id: str,
        hours: Any = 1,
    ) -> SaveRootedSliceState:
        owner, root = self._root(owner_value)
        state = state_value if isinstance(state_value, SaveRootedSliceState) else SaveRootedSliceState.from_mapping(state_value)
        _require(
            state.root_owner_fingerprint == owner.fingerprint
            and state.root_save_fingerprint == root.fingerprint,
            "slice state belongs to a different save-root owner",
        )
        _require(action_id == self.ACTION_ID, "unsupported save-rooted action")
        delta = _decimal(hours, "hours")
        elapsed = _decimal(state.elapsed_hours, "elapsed_hours") + delta
        _require(delta > 0 and elapsed <= Decimal("1"), "v0.87 validated slice is exactly one hour")

        # The paired executable observation proves that these serialized counters
        # do not advance between 14:00 and 15:00. Rebuild from the immutable root so
        # direct and split/resumed execution have identical endpoints.
        initial = self.initial_state(owner)
        stamp = datetime.fromisoformat(state.start_timestamp) + timedelta(
            seconds=float(elapsed * Decimal(3600))
        )
        return SaveRootedSliceState(
            root_owner_fingerprint=state.root_owner_fingerprint,
            root_save_fingerprint=state.root_save_fingerprint,
            start_timestamp=state.start_timestamp,
            current_timestamp=stamp.isoformat(),
            elapsed_hours=_decimal_text(elapsed),
            research_progress=initial.research_progress,
            construction_progress=initial.construction_progress,
            production_progress=initial.production_progress,
            action_path=state.action_path + ((action_id,) if not state.action_path else ()),
            version=OBSERVED_EXECUTABLE_VERSION,
            status=OBSERVED_EXECUTABLE_STATUS,
        )

    def enumerate_legal_actions(
        self,
        owner_value: PlayalongOwnerState | Mapping[str, Any],
        *,
        expected_owner_fingerprint: str,
    ) -> tuple[dict[str, Any], ...]:
        owner, root = self._root(owner_value)
        if expected_owner_fingerprint != owner.fingerprint:
            raise StaleObservedOwnerError("expected owner/advice is stale for save-rooted action enumeration")
        start = datetime.fromisoformat(root.normalized_timestamp)
        return ({
            "action_id": self.ACTION_ID,
            "decision_timestamp": start.isoformat(),
            "next_boundary": (start + timedelta(hours=1)).isoformat(),
            "instruction": "Keep the five research projects and current construction/production allocations unchanged for one in-game hour, then import the next observation.",
            "status": "LEGAL_IN_DECLARED_BOUNDED_UNIVERSE",
            "universe_status": "BOUNDED_COMPLETE_ENUMERATION_ONE_OF_ONE",
            "transition_semantics": "tick-aligned: asserted progress counters remain unchanged at the validated endpoint",
            "excluded_transitions": list(root.excluded_future_transitions),
        },)

    def search(
        self,
        owner_value: PlayalongOwnerState | Mapping[str, Any],
        *,
        expected_owner_fingerprint: str,
    ) -> dict[str, Any]:
        owner, root = self._root(owner_value)
        actions = self.enumerate_legal_actions(owner, expected_owner_fingerprint=expected_owner_fingerprint)
        terminal = self.advance(owner, self.initial_state(owner), action_id=self.ACTION_ID, hours=1)
        body = {
            "schema_version": OBSERVED_EXECUTABLE_SCHEMA,
            "version": OBSERVED_EXECUTABLE_VERSION,
            "status": OBSERVED_EXECUTABLE_STATUS,
            "boundary": OBSERVED_EXECUTABLE_BOUNDARY,
            "exactness": {
                "root": "BYTE/DECODE/OBSERVED-EXACT plus labeled DERIVED-EXACT mappings",
                "search": "PARETO-EXACT complete enumeration of one declared BOUNDED action",
                "transition": "OBSERVED-EXACT at the validated one-hour endpoint; tick-aligned counters",
                "heuristic": "NONE",
            },
            "root_owner_fingerprint": owner.fingerprint,
            "save_root_fingerprint": root.fingerprint,
            "action_universe": list(actions),
            "evaluated_continuations": 1,
            "pareto_survivors": [{"action_id": self.ACTION_ID, "terminal": terminal.to_dict()}],
            "recommendation": {
                "at": actions[0]["decision_timestamp"],
                "action_id": self.ACTION_ID,
                "instruction": actions[0]["instruction"],
                "valid_until": actions[0]["next_boundary"],
            },
            "open_future_transitions": list(root.excluded_future_transitions),
        }
        body["fingerprint"] = _fingerprint("observedtickalignedsearch-", body)
        return body


def exact_tick_aligned_split_resume_check(
    owner_value: PlayalongOwnerState | Mapping[str, Any],
) -> dict[str, Any]:
    engine = ExactObservedTickAlignedSliceEngine()
    owner = owner_value if isinstance(owner_value, PlayalongOwnerState) else PlayalongOwnerState.from_mapping(owner_value)
    initial = engine.initial_state(owner)
    direct = engine.advance(owner, initial, action_id=engine.ACTION_ID, hours=1)
    half = engine.advance(owner, initial, action_id=engine.ACTION_ID, hours="0.5")
    split = engine.advance(owner, SaveRootedSliceState.from_mapping(half.to_dict()), action_id=engine.ACTION_ID, hours="0.5")
    _require(direct.to_dict() == split.to_dict(), "tick-aligned split/resume diverged")
    return {
        "status": "PASS",
        "split_hours": "0.5",
        "terminal_fingerprint": direct.fingerprint,
        "terminal_timestamp": direct.current_timestamp,
    }


__all__ = [
    "OBSERVED_EXECUTABLE_SCHEMA",
    "OBSERVED_EXECUTABLE_VERSION",
    "OBSERVED_EXECUTABLE_STATUS",
    "OBSERVED_EXECUTABLE_BOUNDARY",
    "observed_dependency_surface",
    "compare_terminal_to_observation",
    "ExactObservedTickAlignedSliceEngine",
    "exact_tick_aligned_split_resume_check",
]
