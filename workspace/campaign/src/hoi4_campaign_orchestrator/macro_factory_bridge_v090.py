from __future__ import annotations

"""The sole Campaign -> accepted Shared v0.90 factory-owner API adapter.

This layer contains structural/provenance checks only. All factory arithmetic and
owner fingerprint construction are delegated to hoi4_shared_context.
"""

from dataclasses import dataclass
from importlib import import_module
from typing import Any, Mapping

MODULE = "hoi4_shared_context.macro_factory_owner"
CONSTRUCT = "create_factory_owner_state"
IMPORT = "import_decoded_midnight_factory_observation"
ADVANCE = "advance_unchanged_assignment_date_turn"
HOUSEKEEPING = "advance_post_turn_factory_housekeeping"
SUCCESS = "EXECUTED"
CANDIDATE = "BOUNDED_EXECUTABLE_CANDIDATE"


class MacroFactoryAPIUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class FactoryImport:
    status: str
    exactness_class: str
    owner_state: Mapping[str, Any] | None
    owner_fingerprint: str | None
    blocker_reason: str | None
    events: tuple[Mapping[str, Any], ...] = ()


@dataclass(frozen=True)
class FactoryStep:
    status: str
    exactness_class: str
    owner_state_after: Mapping[str, Any] | None
    owner_fingerprint_after: str | None
    mutations: tuple[Mapping[str, Any], ...] = ()
    events: tuple[Mapping[str, Any], ...] = ()
    blocker_reason: str | None = None
    owner_fingerprint_before: str | None = None
    phase: str | None = None


class MacroFactoryBridge:
    def __init__(self, module: Any = None):
        if module is None:
            try:
                module = import_module(MODULE)
            except (ImportError, ModuleNotFoundError) as exc:
                raise MacroFactoryAPIUnavailable(f"MACRO_FACTORY_SHARED_API_UNAVAILABLE:{MODULE}") from exc
        for func in (CONSTRUCT, IMPORT, ADVANCE, HOUSEKEEPING):
            if not callable(getattr(module, func, None)):
                raise MacroFactoryAPIUnavailable(f"MACRO_FACTORY_SHARED_API_UNBOUND:{MODULE}.{func}")
        self.api = module

    @staticmethod
    def _owner(result: Any) -> tuple[dict[str, Any] | None, str | None]:
        if result is None:
            return None, None
        if not callable(getattr(result, "to_dict", None)):
            raise MacroFactoryAPIUnavailable("MACRO_FACTORY_OWNER_SERIALIZER_UNBOUND")
        payload = result.to_dict()
        fingerprint = getattr(result, "fingerprint", None)
        if not isinstance(payload, Mapping) or not isinstance(fingerprint, str) or not fingerprint.startswith("macrofactoryowner-"):
            raise MacroFactoryAPIUnavailable("MACRO_FACTORY_OWNER_FINGERPRINT_UNBOUND")
        if payload.get("fingerprint") != fingerprint:
            raise MacroFactoryAPIUnavailable("MACRO_FACTORY_OWNER_SERIALIZATION_INCONSISTENT")
        return dict(payload), fingerprint

    def import_observation(self, observation: Mapping[str, Any], *,
                           trusted_modifier_ledger: Mapping[str, Any] | None = None) -> FactoryImport:
        """Returns Shared's own blocker unchanged; no fallback/substitute owner."""
        result = getattr(self.api, IMPORT)(
            observation, authoritative_modifier_ledger=trusted_modifier_ledger)
        status = str(result.status)
        owner, fingerprint = self._owner(getattr(result, "owner_state", None))
        if status == SUCCESS and owner is None:
            raise MacroFactoryAPIUnavailable("MACRO_FACTORY_SUCCESS_WITHOUT_OWNER")
        if status != SUCCESS and owner is not None:
            raise MacroFactoryAPIUnavailable("MACRO_FACTORY_BLOCKED_WITH_OWNER")
        return FactoryImport(status, str(result.exactness_class), owner, fingerprint,
                             getattr(result, "blocker_reason", None),
                             tuple(getattr(result, "events", ())))

    def canonicalize(self, payload: Mapping[str, Any]) -> tuple[dict[str, Any], str]:
        """Verify a Shared canonical checkpoint; NEVER authenticate its origin."""
        result = getattr(self.api, CONSTRUCT)(payload)
        if str(result.status) != SUCCESS or getattr(result, "owner_state", None) is None:
            raise ValueError("MACRO_FACTORY_OWNER_CANONICAL_REIMPORT_BLOCKED:" +
                             str(getattr(result, "blocker_reason", "UNKNOWN")))
        owner, fingerprint = self._owner(result.owner_state)
        if owner != dict(payload):
            raise ValueError("MACRO_FACTORY_OWNER_CANONICAL_BODY_DRIFT")
        return owner, fingerprint

    @staticmethod
    def _assignment_inventory(payload: Mapping[str, Any]) -> tuple[tuple[int, int, int, int], ...]:
        """Coverage/unchanged identity only, not factory capacity arithmetic."""
        lines = payload.get("lines")
        if not isinstance(lines, (list, tuple)) or len(lines) != 15:
            raise ValueError("MACRO_FACTORY_OWNER_15_LINE_COVERAGE_MISSING")
        inventory = []
        for row in lines:
            if not isinstance(row, Mapping):
                raise ValueError("MACRO_FACTORY_OWNER_INVALID_LINE")
            lid, model = row.get("line_id"), row.get("equipment_model_id")
            active, requested = row.get("active_factories"), row.get("requested_factories")
            if any(type(v) is not int for v in (lid, model, active, requested)):
                raise ValueError("MACRO_FACTORY_OWNER_ASSIGNMENT_NOT_TYPED")
            if not isinstance(row.get("efficiencies"), (tuple, list)) or len(row["efficiencies"]) != 150:
                raise ValueError("MACRO_FACTORY_OWNER_150_SLOT_COVERAGE_MISSING")
            if active < 0 or requested < active:
                raise ValueError("MACRO_FACTORY_OWNER_ASSIGNMENT_INVALID")
            inventory.append((lid, model, active, requested))
        if len({row[0] for row in inventory}) != 15 or sum(row[2] for row in inventory) != 50:
            raise ValueError("MACRO_FACTORY_OWNER_50_ACTIVE_MIL_COVERAGE_MISSING")
        return tuple(sorted(inventory))

    def _transition(self, payload: Mapping[str, Any], expected_fingerprint: str, *,
                    phase: str) -> FactoryStep:
        canonical, actual = self.canonicalize(payload)
        if actual != expected_fingerprint:
            raise ValueError("MACRO_FACTORY_OWNER_HANDOFF_FINGERPRINT_MISMATCH")
        before_inventory = self._assignment_inventory(canonical)
        # Shared's validated canonical owner is the only valid typed input.
        import_result = getattr(self.api, CONSTRUCT)(canonical)
        func = ADVANCE if phase == "DATE_TURN_BATCH" else HOUSEKEEPING
        result = getattr(self.api, func)(import_result.owner_state)
        after, after_fp = self._owner(getattr(result, "owner_state_after", None))
        reported_before = getattr(result, "owner_state_fingerprint_before", None)
        reported_after = getattr(result, "owner_state_fingerprint_after", None)
        if reported_before != actual:
            raise ValueError("MACRO_FACTORY_OWNER_TRANSITION_BEFORE_FINGERPRINT_MISMATCH")
        if str(result.status) == SUCCESS:
            if after is None or after_fp != reported_after:
                raise ValueError("MACRO_FACTORY_OWNER_TRANSITION_AFTER_FINGERPRINT_MISMATCH")
            self.canonicalize(after)
            if self._assignment_inventory(after) != before_inventory:
                raise ValueError("MACRO_FACTORY_UNCHANGED_ASSIGNMENT_DRIFT")
        elif after is not None:
            raise ValueError("MACRO_FACTORY_BLOCKED_TRANSITION_MUTATED_OWNER")
        return FactoryStep(str(result.status), str(result.exactness_class), after, after_fp,
                           tuple(getattr(result, "mutations", ())),
                           tuple(getattr(result, "events", ())),
                           getattr(result, "blocker_reason", None),
                           reported_before, getattr(result, "phase", None))

    def step_unchanged(self, payload: Mapping[str, Any], expected_fingerprint: str) -> FactoryStep:
        return self._transition(payload, expected_fingerprint, phase="DATE_TURN_BATCH")

    def step_housekeeping(self, payload: Mapping[str, Any], expected_fingerprint: str) -> FactoryStep:
        return self._transition(payload, expected_fingerprint, phase="POST_TURN_HOUSEKEEPING")
