from __future__ import annotations

"""
HOI4 1.19.2 v0.90 Macro / Industry candidate owner — hardened interface.

Mechanics are intentionally unchanged from the provisionally accepted candidate:
- per-factory-slot MIL efficiency state;
- bounded candidate active-slot efficiency gain;
- source-backed unused-slot daily loss;
- observed ordinary-unused post-turn restoration / queued-slot non-restoration;
- factory-capacity fail-closed boundary;
- evidence-gated future reassignment only;
- planning-only delayed speed-cache diagnostic;
- explicit NO_MODEL_SWITCH boundary.

This revision hardens identity, complete-owner coverage, and evidence binding.
It does not modify Campaign chronology/formulas or Shared planning Macro.
"""

from dataclasses import asdict, dataclass, replace
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from typing import Any, Mapping, Sequence

GAME_VERSION = "1.19.2"
MODEL_VERSION = "0.90.0-candidate-hardened"
OWNER_SCHEMA_VERSION = 1
DATE_TURN_PHASE = "DATE_TURN_BATCH"
POST_TURN_PHASE = "POST_TURN_HOUSEKEEPING"

STATUS_EXECUTED = "EXECUTED"
STATUS_BLOCKED = "UNRESOLVED_DEPENDENCY"
STATUS_MALFORMED = "ILLEGAL_OR_MALFORMED_INPUT"
STATUS_TEST_FIXTURE_EXECUTED = "TEST_FIXTURE_EXECUTED"

EXACTNESS_CANDIDATE = "BOUNDED_EXECUTABLE_CANDIDATE"
EXACTNESS_PLANNING = "EMPIRICALLY_RECONCILED_PLANNING"
EXACTNESS_FAIL_CLOSED = "UNRESOLVED_FAIL_CLOSED"
EXACTNESS_TEST_FIXTURE = "TEST_FIXTURE_PARTIAL_SCOPE"

SCOPE_CAMPAIGN_FULL = "CAMPAIGN_FULL"
SCOPE_TEST_FIXTURE_PARTIAL = "TEST_FIXTURE_PARTIAL"

SLOTS_PER_MIL_LINE = 150
SOURCE_BASE_EFFICIENCY_GAIN = Decimal("1")
SOURCE_UNUSED_EFFICIENCY_LOSS = Decimal("1")
GAIN_SCALE = Decimal("0.001")

STALE_OWNER_STATE = "STALE_OWNER_STATE"
MALFORMED_FACTORY_STATE = "MALFORMED_FACTORY_STATE"
INCOMPLETE_PRODUCTION_OWNER = "INCOMPLETE_PRODUCTION_OWNER"
FACTORY_CAPACITY_UNRESOLVED = "FACTORY_CAPACITY_UNRESOLVED"
FACTORY_REASSIGNMENT_EVIDENCE_REQUIRED = "FACTORY_REASSIGNMENT_EVIDENCE_REQUIRED"
FACTORY_REASSIGNMENT_CAPACITY_UNRESOLVED = "FACTORY_REASSIGNMENT_CAPACITY_UNRESOLVED"
FACTORY_REASSIGNMENT_SEMANTICS_UNRESOLVED = "FACTORY_REASSIGNMENT_SEMANTICS_UNRESOLVED"
FACTORY_REASSIGNMENT_EVIDENCE_STATE_MISMATCH = "FACTORY_REASSIGNMENT_EVIDENCE_STATE_MISMATCH"
MODEL_SWITCH_UNSUPPORTED = "MODEL_SWITCH_UNSUPPORTED"
EFFICIENCY_GAIN_INPUT_UNRESOLVED = "EFFICIENCY_GAIN_INPUT_UNRESOLVED"
SPEED_CACHE_RECOMPUTE_UNRESOLVED = "SPEED_CACHE_RECOMPUTE_UNRESOLVED"
SAME_TURN_MODIFIER_CHANGE_UNRESOLVED = "SAME_TURN_MODIFIER_CHANGE_UNRESOLVED"


def _d(value: Any, field: str) -> Decimal:
    if isinstance(value, bool):
        raise ValueError(f"{field} must be finite numeric")
    try:
        out = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be finite numeric") from exc
    if not out.is_finite():
        raise ValueError(f"{field} must be finite numeric")
    return out


def _canon_dec(value: Decimal) -> str:
    """Canonical finite Decimal string independent of textual scale (25 == 25.0)."""
    if not value.is_finite():
        raise ValueError("canonical decimal must be finite")
    if value == 0:
        return "0"
    normalized = value.normalize()
    rendered = format(normalized, "f")
    if "." in rendered:
        rendered = rendered.rstrip("0").rstrip(".")
    return rendered


def _ser(value: Any) -> Any:
    if isinstance(value, Decimal):
        return _canon_dec(value)
    if isinstance(value, tuple):
        return [_ser(x) for x in value]
    if isinstance(value, list):
        return [_ser(x) for x in value]
    if isinstance(value, dict):
        return {str(k): _ser(v) for k, v in value.items()}
    return value


def _hash(prefix: str, payload: Mapping[str, Any]) -> str:
    raw = json.dumps(_ser(payload), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return prefix + sha256(raw).hexdigest()


@dataclass(frozen=True, slots=True)
class FactoryCapacityState:
    healthy_state_mil: int
    healthy_state_civ: int
    healthy_state_dockyards: int
    assigned_mil: int
    assigned_civ: int
    assigned_dockyards: int
    visible_owned_mil: int | None = None
    visible_subject_mil: int | None = None
    visible_owned_civ: int | None = None
    visible_subject_civ: int | None = None
    authoritative_usable_mil: int | None = None
    authoritative_usable_civ: int | None = None
    authoritative_usable_dockyards: int | None = None
    reconciled: bool = False
    evidence_id: str | None = None
    expected_mil_line_ids: tuple[int, ...] | None = None
    production_owner_provenance_id: str | None = None

    def validate(self) -> None:
        core = (
            self.healthy_state_mil, self.healthy_state_civ, self.healthy_state_dockyards,
            self.assigned_mil, self.assigned_civ, self.assigned_dockyards,
        )
        if any(isinstance(x, bool) or not isinstance(x, int) or x < 0 for x in core):
            raise ValueError("factory counts must be nonnegative integers")
        optional = (
            self.visible_owned_mil, self.visible_subject_mil,
            self.visible_owned_civ, self.visible_subject_civ,
            self.authoritative_usable_mil, self.authoritative_usable_civ,
            self.authoritative_usable_dockyards,
        )
        for value in optional:
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
                raise ValueError("optional factory counts must be nonnegative integers")
        if self.expected_mil_line_ids is not None:
            if any(isinstance(x, bool) or not isinstance(x, int) for x in self.expected_mil_line_ids):
                raise ValueError("expected MIL line IDs must be integers")
            if len(set(self.expected_mil_line_ids)) != len(self.expected_mil_line_ids):
                raise ValueError("expected MIL line IDs must be unique")
        if self.reconciled:
            if not self.evidence_id:
                raise ValueError("reconciled capacity requires evidence_id")
            if None in (
                self.authoritative_usable_mil,
                self.authoritative_usable_civ,
                self.authoritative_usable_dockyards,
            ):
                raise ValueError("reconciled capacity requires authoritative usable totals")
            if self.assigned_mil > int(self.authoritative_usable_mil):
                raise ValueError("assigned MIL exceeds authoritative usable MIL")

    def audit(self) -> tuple[Mapping[str, Any], ...]:
        explained_mil = (
            None if self.visible_owned_mil is None or self.visible_subject_mil is None
            else self.visible_owned_mil + self.visible_subject_mil
        )
        explained_civ = (
            None if self.visible_owned_civ is None or self.visible_subject_civ is None
            else self.visible_owned_civ + self.visible_subject_civ
        )
        return ({
            "type": "FACTORY_CAPACITY_AUDIT",
            "reconciled": self.reconciled,
            "healthy_state_mil": self.healthy_state_mil,
            "healthy_state_civ": self.healthy_state_civ,
            "healthy_state_dockyards": self.healthy_state_dockyards,
            "assigned_mil": self.assigned_mil,
            "assigned_civ": self.assigned_civ,
            "assigned_dockyards": self.assigned_dockyards,
            "visible_explained_mil": explained_mil,
            "visible_explained_civ": explained_civ,
            "mil_residual_vs_assigned": None if explained_mil is None else self.assigned_mil - explained_mil,
            "civ_residual_vs_assigned": None if explained_civ is None else self.assigned_civ - explained_civ,
            "authoritative_usable_mil": self.authoritative_usable_mil,
            "authoritative_usable_civ": self.authoritative_usable_civ,
            "authoritative_usable_dockyards": self.authoritative_usable_dockyards,
            "expected_mil_line_ids": None if self.expected_mil_line_ids is None else tuple(sorted(self.expected_mil_line_ids)),
            "evidence_id": self.evidence_id,
            "production_owner_provenance_id": self.production_owner_provenance_id,
        },)


@dataclass(frozen=True, slots=True)
class EfficiencyLineState:
    line_id: int
    equipment_model_id: int
    efficiencies: tuple[Decimal, ...]
    active_factories: int
    requested_factories: int
    efficiency_cap_percent: Decimal
    efficiency_gain_factor: Decimal
    start_efficiency_percent: Decimal
    saved_speed_before: Decimal | None = None
    equipment_identity: str | None = None
    line_provenance_id: str | None = None

    @classmethod
    def from_values(
        cls,
        line_id: int,
        equipment_model_id: int,
        efficiencies: Sequence[Any],
        active_factories: int,
        requested_factories: int,
        efficiency_cap_percent: Any,
        efficiency_gain_factor: Any,
        start_efficiency_percent: Any,
        saved_speed_before: Any | None = None,
        equipment_identity: str | None = None,
        line_provenance_id: str | None = None,
    ) -> "EfficiencyLineState":
        return cls(
            line_id=line_id,
            equipment_model_id=equipment_model_id,
            efficiencies=tuple(_d(x, "efficiency") for x in efficiencies),
            active_factories=active_factories,
            requested_factories=requested_factories,
            efficiency_cap_percent=_d(efficiency_cap_percent, "efficiency_cap_percent"),
            efficiency_gain_factor=_d(efficiency_gain_factor, "efficiency_gain_factor"),
            start_efficiency_percent=_d(start_efficiency_percent, "start_efficiency_percent"),
            saved_speed_before=None if saved_speed_before is None else _d(saved_speed_before, "saved_speed_before"),
            equipment_identity=equipment_identity,
            line_provenance_id=line_provenance_id,
        )

    def validate(self) -> None:
        if isinstance(self.line_id, bool) or not isinstance(self.line_id, int):
            raise ValueError("line_id must be integer")
        if isinstance(self.equipment_model_id, bool) or not isinstance(self.equipment_model_id, int):
            raise ValueError("equipment_model_id must be integer")
        if len(self.efficiencies) != SLOTS_PER_MIL_LINE:
            raise ValueError(f"military production line must carry exactly {SLOTS_PER_MIL_LINE} efficiency slots")
        if any(x < 0 for x in self.efficiencies):
            raise ValueError("efficiency slots must be nonnegative")
        if any(isinstance(x, bool) or not isinstance(x, int) for x in (self.active_factories, self.requested_factories)):
            raise ValueError("factory counts must be integers")
        if not (0 <= self.active_factories <= self.requested_factories <= SLOTS_PER_MIL_LINE):
            raise ValueError("require 0 <= active <= requested <= 150")
        if self.efficiency_cap_percent <= 0:
            raise ValueError("efficiency cap must be positive")
        if self.start_efficiency_percent < 0:
            raise ValueError("start efficiency must be nonnegative")
        if self.efficiency_gain_factor <= Decimal("-1"):
            raise ValueError("efficiency gain factor must keep (1+factor) positive")
        if self.saved_speed_before is not None and self.saved_speed_before < 0:
            raise ValueError("saved speed must be nonnegative")


@dataclass(frozen=True, slots=True)
class ReassignmentEvidence:
    evidence_id: str
    capacity_evidence_id: str
    pre_transition_owner_fingerprint: str
    pre_transition_capacity_fingerprint: str
    source_line_id: int
    destination_line_id: int
    source_active_before: int
    source_active_after: int
    destination_active_before: int
    destination_active_after: int
    gain_factory_count_semantics: str
    slot_transfer_semantics: str
    evidence_class: str = "CONTROLLED_REAL_SAVE"

    def validate(self) -> None:
        if not self.evidence_id or not self.capacity_evidence_id:
            raise ValueError("reassignment evidence IDs are required")
        if not self.pre_transition_owner_fingerprint or not self.pre_transition_capacity_fingerprint:
            raise ValueError("reassignment evidence must bind pre-transition state")
        if self.evidence_class != "CONTROLLED_REAL_SAVE":
            raise ValueError("only controlled real-save reassignment evidence is admissible")
        if self.gain_factory_count_semantics not in {"PRE_ASSIGNMENT", "POST_ASSIGNMENT"}:
            raise ValueError("gain factory-count semantics unresolved")
        if self.slot_transfer_semantics != "LINE_LOCAL_PREFIX_NO_TRANSFER":
            raise ValueError("slot-transfer semantics unresolved")
        if self.source_active_before - self.source_active_after != self.destination_active_after - self.destination_active_before:
            raise ValueError("reassignment must conserve factory count")
        if self.source_active_after < 0 or self.destination_active_after < 0:
            raise ValueError("reassignment counts must be nonnegative")


@dataclass(frozen=True, slots=True)
class MacroFactoryTransitionResult:
    status: str
    exactness_class: str
    phase: str
    scope_mode: str
    mutations: tuple[Mapping[str, Any], ...]
    events: tuple[Mapping[str, Any], ...]
    blocker_reason: str | None
    lines_after: tuple[EfficiencyLineState, ...]
    capacity_after: FactoryCapacityState
    owner_state_fingerprint_before: str
    owner_state_fingerprint_after: str
    capacity_fingerprint_before: str
    model_version: str = MODEL_VERSION

    @property
    def execution_continues(self) -> bool:
        return self.status in {STATUS_EXECUTED, STATUS_TEST_FIXTURE_EXECUTED}

    @property
    def campaign_capable(self) -> bool:
        return self.scope_mode == SCOPE_CAMPAIGN_FULL and self.status == STATUS_EXECUTED

    def to_dict(self) -> dict[str, Any]:
        payload = _ser(asdict(self))
        payload["result_fingerprint"] = _hash("macrov090result-", payload)
        return payload


def _capacity_payload(capacity: FactoryCapacityState) -> Mapping[str, Any]:
    capacity.validate()
    return {
        "healthy_state_mil": capacity.healthy_state_mil,
        "healthy_state_civ": capacity.healthy_state_civ,
        "healthy_state_dockyards": capacity.healthy_state_dockyards,
        "assigned_mil": capacity.assigned_mil,
        "assigned_civ": capacity.assigned_civ,
        "assigned_dockyards": capacity.assigned_dockyards,
        "visible_owned_mil": capacity.visible_owned_mil,
        "visible_subject_mil": capacity.visible_subject_mil,
        "visible_owned_civ": capacity.visible_owned_civ,
        "visible_subject_civ": capacity.visible_subject_civ,
        "authoritative_usable_mil": capacity.authoritative_usable_mil,
        "authoritative_usable_civ": capacity.authoritative_usable_civ,
        "authoritative_usable_dockyards": capacity.authoritative_usable_dockyards,
        "reconciled": capacity.reconciled,
        "evidence_id": capacity.evidence_id,
        "expected_mil_line_ids": (
            None if capacity.expected_mil_line_ids is None
            else sorted(capacity.expected_mil_line_ids)
        ),
        "production_owner_provenance_id": capacity.production_owner_provenance_id,
    }


def canonical_capacity_identity(capacity: FactoryCapacityState, *, game_version: str = GAME_VERSION) -> str:
    return _hash(
        "macrofactorycapacity-",
        {
            "schema_version": OWNER_SCHEMA_VERSION,
            "game_version": game_version,
            "capacity": _capacity_payload(capacity),
        },
    )


def _line_payload(line: EfficiencyLineState) -> Mapping[str, Any]:
    line.validate()
    return {
        "line_id": line.line_id,
        "equipment_model_id": line.equipment_model_id,
        "equipment_identity": line.equipment_identity,
        "line_provenance_id": line.line_provenance_id,
        "efficiencies": [_canon_dec(x) for x in line.efficiencies],
        "active_factories": line.active_factories,
        "requested_factories": line.requested_factories,
        "efficiency_cap_percent": _canon_dec(line.efficiency_cap_percent),
        "efficiency_gain_factor": _canon_dec(line.efficiency_gain_factor),
        "start_efficiency_percent": _canon_dec(line.start_efficiency_percent),
        "saved_speed_before": (
            None if line.saved_speed_before is None else _canon_dec(line.saved_speed_before)
        ),
    }


def canonical_macro_factory_owner_payload(
    lines: Sequence[EfficiencyLineState],
    capacity: FactoryCapacityState,
    *,
    game_version: str = GAME_VERSION,
    scope_mode: str = SCOPE_CAMPAIGN_FULL,
) -> Mapping[str, Any]:
    if scope_mode not in {SCOPE_CAMPAIGN_FULL, SCOPE_TEST_FIXTURE_PARTIAL}:
        raise ValueError("unsupported owner scope mode")
    capacity.validate()
    line_payloads = []
    seen: set[int] = set()
    for line in sorted(lines, key=lambda x: x.line_id):
        if line.line_id in seen:
            raise ValueError("duplicate line_id")
        seen.add(line.line_id)
        line_payloads.append(_line_payload(line))
    return {
        "schema_version": OWNER_SCHEMA_VERSION,
        "owner_kind": "MACRO_FACTORY_OWNER",
        "game_version": game_version,
        "scope_mode": scope_mode,
        "capacity": _capacity_payload(capacity),
        "lines": line_payloads,
    }


def canonical_macro_factory_owner_identity(
    lines: Sequence[EfficiencyLineState],
    capacity: FactoryCapacityState,
    *,
    game_version: str = GAME_VERSION,
    scope_mode: str = SCOPE_CAMPAIGN_FULL,
) -> str:
    return _hash(
        "macrofactoryowner-",
        canonical_macro_factory_owner_payload(
            lines, capacity, game_version=game_version, scope_mode=scope_mode
        ),
    )


def _coverage_error(lines: Sequence[EfficiencyLineState], capacity: FactoryCapacityState) -> str | None:
    """Campaign-capable completeness gate; requested counts remain independent."""
    if capacity.expected_mil_line_ids is None:
        return INCOMPLETE_PRODUCTION_OWNER
    actual_ids = tuple(sorted(line.line_id for line in lines))
    expected_ids = tuple(sorted(capacity.expected_mil_line_ids))
    if actual_ids != expected_ids:
        return INCOMPLETE_PRODUCTION_OWNER
    if sum(line.active_factories for line in lines) != capacity.assigned_mil:
        return INCOMPLETE_PRODUCTION_OWNER
    return None


def _validate(
    *,
    owner_state_fingerprint: str,
    expected_owner_state_fingerprint: str | None,
    game_version: str,
    lines: Sequence[EfficiencyLineState],
    capacity: FactoryCapacityState,
    scope_mode: str,
) -> tuple[str | None, str | None, str | None]:
    """Authenticate the actual body, then enforce Campaign completeness."""
    if game_version != GAME_VERSION:
        return MALFORMED_FACTORY_STATE, None, None
    try:
        actual_owner = canonical_macro_factory_owner_identity(
            lines, capacity, game_version=game_version, scope_mode=scope_mode
        )
        actual_capacity = canonical_capacity_identity(capacity, game_version=game_version)
    except ValueError:
        return MALFORMED_FACTORY_STATE, None, None

    # The claimed/expected token never authenticates by equality with another caller string.
    # Both, when present, must equal the fingerprint recomputed from this exact body.
    if not owner_state_fingerprint or owner_state_fingerprint != actual_owner:
        return STALE_OWNER_STATE, actual_owner, actual_capacity
    if expected_owner_state_fingerprint is not None and expected_owner_state_fingerprint != actual_owner:
        return STALE_OWNER_STATE, actual_owner, actual_capacity

    if scope_mode == SCOPE_CAMPAIGN_FULL:
        coverage = _coverage_error(lines, capacity)
        if coverage:
            return coverage, actual_owner, actual_capacity
    return None, actual_owner, actual_capacity


def _blocked(
    phase: str,
    lines: Sequence[EfficiencyLineState],
    capacity: FactoryCapacityState,
    reason: str,
    *,
    scope_mode: str,
    owner_before: str,
    capacity_before: str,
    malformed: bool = False,
) -> MacroFactoryTransitionResult:
    return MacroFactoryTransitionResult(
        status=STATUS_MALFORMED if malformed else STATUS_BLOCKED,
        exactness_class=EXACTNESS_FAIL_CLOSED,
        phase=phase,
        scope_mode=scope_mode,
        mutations=(),
        events=capacity.audit(),
        blocker_reason=reason,
        lines_after=tuple(lines),
        capacity_after=capacity,
        owner_state_fingerprint_before=owner_before,
        owner_state_fingerprint_after=owner_before,
        capacity_fingerprint_before=capacity_before,
    )


def _gain(before: Decimal, cap: Decimal, factor: Decimal) -> Decimal:
    # Provisionally accepted v0.90 candidate equation — intentionally unchanged.
    if before >= cap:
        return Decimal("0")
    if before <= 0:
        raise ValueError("zero/negative active efficiency requires controlled evidence")
    return (
        GAIN_SCALE
        * SOURCE_BASE_EFFICIENCY_GAIN
        * (Decimal("1") + factor)
        * cap
        * cap
        / before
    )


def _apply_efficiency_date_turn(
    *,
    owner_state_fingerprint: str,
    expected_owner_state_fingerprint: str | None,
    lines: Sequence[EfficiencyLineState],
    capacity: FactoryCapacityState,
    game_version: str,
    modifier_state_stable: bool,
    target_active_factories: Mapping[int, int] | None,
    reassignment_evidence: ReassignmentEvidence | None,
    scope_mode: str,
) -> MacroFactoryTransitionResult:
    bad, actual_owner, actual_capacity = _validate(
        owner_state_fingerprint=owner_state_fingerprint,
        expected_owner_state_fingerprint=expected_owner_state_fingerprint,
        game_version=game_version,
        lines=lines,
        capacity=capacity,
        scope_mode=scope_mode,
    )
    owner_before = actual_owner or "UNAVAILABLE"
    capacity_before = actual_capacity or "UNAVAILABLE"
    if bad:
        return _blocked(
            DATE_TURN_PHASE, lines, capacity, bad,
            scope_mode=scope_mode, owner_before=owner_before,
            capacity_before=capacity_before, malformed=True,
        )
    if not modifier_state_stable:
        return _blocked(
            DATE_TURN_PHASE, lines, capacity, SAME_TURN_MODIFIER_CHANGE_UNRESOLVED,
            scope_mode=scope_mode, owner_before=owner_before,
            capacity_before=capacity_before,
        )

    by_id = {x.line_id: x for x in lines}
    target = {x.line_id: x.active_factories for x in lines}
    if target_active_factories:
        for lid, count in target_active_factories.items():
            if (
                lid not in by_id
                or isinstance(count, bool)
                or not isinstance(count, int)
                or count < 0
                or count > by_id[lid].requested_factories
            ):
                return _blocked(
                    DATE_TURN_PHASE, lines, capacity, MALFORMED_FACTORY_STATE,
                    scope_mode=scope_mode, owner_before=owner_before,
                    capacity_before=capacity_before, malformed=True,
                )
            target[lid] = count

    changed = {
        lid: (by_id[lid].active_factories, count)
        for lid, count in target.items()
        if by_id[lid].active_factories != count
    }

    count_semantics = "UNCHANGED_ASSIGNMENT"
    if changed:
        if scope_mode != SCOPE_CAMPAIGN_FULL:
            return _blocked(
                DATE_TURN_PHASE, lines, capacity, FACTORY_REASSIGNMENT_SEMANTICS_UNRESOLVED,
                scope_mode=scope_mode, owner_before=owner_before,
                capacity_before=capacity_before,
            )
        if not capacity.reconciled:
            return _blocked(
                DATE_TURN_PHASE, lines, capacity, FACTORY_REASSIGNMENT_CAPACITY_UNRESOLVED,
                scope_mode=scope_mode, owner_before=owner_before,
                capacity_before=capacity_before,
            )
        if reassignment_evidence is None:
            return _blocked(
                DATE_TURN_PHASE, lines, capacity, FACTORY_REASSIGNMENT_EVIDENCE_REQUIRED,
                scope_mode=scope_mode, owner_before=owner_before,
                capacity_before=capacity_before,
            )
        try:
            reassignment_evidence.validate()
        except ValueError:
            return _blocked(
                DATE_TURN_PHASE, lines, capacity, FACTORY_REASSIGNMENT_SEMANTICS_UNRESOLVED,
                scope_mode=scope_mode, owner_before=owner_before,
                capacity_before=capacity_before,
            )

        # Evidence must be captured against this exact pre-transition owner/capacity body.
        if (
            reassignment_evidence.pre_transition_owner_fingerprint != owner_before
            or reassignment_evidence.pre_transition_capacity_fingerprint != capacity_before
            or reassignment_evidence.capacity_evidence_id != capacity.evidence_id
        ):
            return _blocked(
                DATE_TURN_PHASE, lines, capacity, FACTORY_REASSIGNMENT_EVIDENCE_STATE_MISMATCH,
                scope_mode=scope_mode, owner_before=owner_before,
                capacity_before=capacity_before,
            )

        expected = {
            reassignment_evidence.source_line_id: (
                reassignment_evidence.source_active_before,
                reassignment_evidence.source_active_after,
            ),
            reassignment_evidence.destination_line_id: (
                reassignment_evidence.destination_active_before,
                reassignment_evidence.destination_active_after,
            ),
        }
        if changed != expected:
            return _blocked(
                DATE_TURN_PHASE, lines, capacity, FACTORY_REASSIGNMENT_SEMANTICS_UNRESOLVED,
                scope_mode=scope_mode, owner_before=owner_before,
                capacity_before=capacity_before,
            )
        if sum(target.values()) > int(capacity.authoritative_usable_mil or 0):
            return _blocked(
                DATE_TURN_PHASE, lines, capacity, FACTORY_REASSIGNMENT_CAPACITY_UNRESOLVED,
                scope_mode=scope_mode, owner_before=owner_before,
                capacity_before=capacity_before,
            )
        count_semantics = reassignment_evidence.gain_factory_count_semantics

    mutations: list[Mapping[str, Any]] = []
    events: list[Mapping[str, Any]] = list(capacity.audit())
    out_lines: list[EfficiencyLineState] = []

    for line in sorted(lines, key=lambda x: x.line_id):
        active_for_gain = line.active_factories
        final_active = target[line.line_id]
        if changed and count_semantics == "POST_ASSIGNMENT":
            active_for_gain = final_active

        vals = list(line.efficiencies)
        for i, before in enumerate(vals):
            if i < active_for_gain:
                try:
                    delta = _gain(
                        before, line.efficiency_cap_percent, line.efficiency_gain_factor
                    )
                except ValueError:
                    return _blocked(
                        DATE_TURN_PHASE, lines, capacity, EFFICIENCY_GAIN_INPUT_UNRESOLVED,
                        scope_mode=scope_mode, owner_before=owner_before,
                        capacity_before=capacity_before,
                    )
                after = min(line.efficiency_cap_percent, before + delta)
                slot_class = "ACTIVE_GAIN" if after != before else "ACTIVE_CAPPED"
            else:
                after = max(Decimal("0"), before - SOURCE_UNUSED_EFFICIENCY_LOSS)
                slot_class = (
                    "QUEUED_UNUSED_LOSS"
                    if i < line.requested_factories
                    else "ORDINARY_UNUSED_LOSS"
                )
            if after != before:
                mutations.append({
                    "field": "factory_efficiency",
                    "line_id": line.line_id,
                    "slot_index": i,
                    "slot_class": slot_class,
                    "before": before,
                    "after": after,
                })
            vals[i] = after

        if final_active != line.active_factories:
            mutations.append({
                "field": "active_factories",
                "line_id": line.line_id,
                "before": line.active_factories,
                "after": final_active,
                "evidence_id": (
                    reassignment_evidence.evidence_id if reassignment_evidence else None
                ),
            })

        out_lines.append(
            replace(line, efficiencies=tuple(vals), active_factories=final_active)
        )
        events.append({
            "type": "MIL_EFFICIENCY_DATE_TURN",
            "line_id": line.line_id,
            "active_for_gain": active_for_gain,
            "active_after": final_active,
            "requested_factories": line.requested_factories,
            "cap_percent": line.efficiency_cap_percent,
            "gain_factor": line.efficiency_gain_factor,
            "assignment_semantics": count_semantics,
        })

    out_lines_tuple = tuple(out_lines)
    owner_after = canonical_macro_factory_owner_identity(
        out_lines_tuple, capacity, game_version=game_version, scope_mode=scope_mode
    )
    status = (
        STATUS_EXECUTED
        if scope_mode == SCOPE_CAMPAIGN_FULL
        else STATUS_TEST_FIXTURE_EXECUTED
    )
    exactness = (
        EXACTNESS_CANDIDATE
        if scope_mode == SCOPE_CAMPAIGN_FULL
        else EXACTNESS_TEST_FIXTURE
    )
    return MacroFactoryTransitionResult(
        status, exactness, DATE_TURN_PHASE, scope_mode,
        tuple(mutations), tuple(events), None, out_lines_tuple, capacity,
        owner_before, owner_after, capacity_before,
    )


def apply_efficiency_date_turn(
    *,
    owner_state_fingerprint: str,
    expected_owner_state_fingerprint: str | None,
    lines: Sequence[EfficiencyLineState],
    capacity: FactoryCapacityState,
    game_version: str = GAME_VERSION,
    modifier_state_stable: bool = True,
    target_active_factories: Mapping[int, int] | None = None,
    reassignment_evidence: ReassignmentEvidence | None = None,
) -> MacroFactoryTransitionResult:
    """Campaign-capable production integration API.

    Always enforces canonical body authentication and complete MIL owner coverage.
    Partial synthetic state is rejected here.
    """
    return _apply_efficiency_date_turn(
        owner_state_fingerprint=owner_state_fingerprint,
        expected_owner_state_fingerprint=expected_owner_state_fingerprint,
        lines=lines,
        capacity=capacity,
        game_version=game_version,
        modifier_state_stable=modifier_state_stable,
        target_active_factories=target_active_factories,
        reassignment_evidence=reassignment_evidence,
        scope_mode=SCOPE_CAMPAIGN_FULL,
    )


def apply_test_fixture_efficiency_date_turn(
    *,
    owner_state_fingerprint: str,
    lines: Sequence[EfficiencyLineState],
    capacity: FactoryCapacityState,
    game_version: str = GAME_VERSION,
    modifier_state_stable: bool = True,
) -> MacroFactoryTransitionResult:
    """Explicit partial-scope unit-test path.

    It cannot execute reassignment and never returns ordinary EXECUTED or
    BOUNDED_EXECUTABLE_CANDIDATE, so Campaign cannot confuse it with production.
    """
    return _apply_efficiency_date_turn(
        owner_state_fingerprint=owner_state_fingerprint,
        expected_owner_state_fingerprint=None,
        lines=lines,
        capacity=capacity,
        game_version=game_version,
        modifier_state_stable=modifier_state_stable,
        target_active_factories=None,
        reassignment_evidence=None,
        scope_mode=SCOPE_TEST_FIXTURE_PARTIAL,
    )


def _apply_efficiency_post_turn_housekeeping(
    *,
    owner_state_fingerprint: str,
    expected_owner_state_fingerprint: str | None,
    lines: Sequence[EfficiencyLineState],
    capacity: FactoryCapacityState,
    game_version: str,
    scope_mode: str,
) -> MacroFactoryTransitionResult:
    bad, actual_owner, actual_capacity = _validate(
        owner_state_fingerprint=owner_state_fingerprint,
        expected_owner_state_fingerprint=expected_owner_state_fingerprint,
        game_version=game_version,
        lines=lines,
        capacity=capacity,
        scope_mode=scope_mode,
    )
    owner_before = actual_owner or "UNAVAILABLE"
    capacity_before = actual_capacity or "UNAVAILABLE"
    if bad:
        return _blocked(
            POST_TURN_PHASE, lines, capacity, bad,
            scope_mode=scope_mode, owner_before=owner_before,
            capacity_before=capacity_before, malformed=True,
        )

    mutations: list[Mapping[str, Any]] = []
    events: list[Mapping[str, Any]] = list(capacity.audit())
    out_lines: list[EfficiencyLineState] = []

    for line in sorted(lines, key=lambda x: x.line_id):
        vals = list(line.efficiencies)
        restored = 0
        queued_held = 0
        for i, before in enumerate(vals):
            if i < line.active_factories:
                continue
            if i < line.requested_factories:
                queued_held += 1
                continue
            after = max(before, line.start_efficiency_percent)
            if after != before:
                vals[i] = after
                restored += 1
                mutations.append({
                    "field": "factory_efficiency",
                    "line_id": line.line_id,
                    "slot_index": i,
                    "slot_class": "ORDINARY_UNUSED_RESTORE_TO_START",
                    "before": before,
                    "after": after,
                })
        out_lines.append(replace(line, efficiencies=tuple(vals)))
        events.append({
            "type": "MIL_EFFICIENCY_POST_TURN_HOUSEKEEPING",
            "line_id": line.line_id,
            "ordinary_slots_restored": restored,
            "queued_slots_not_restored": queued_held,
            "start_efficiency_percent": line.start_efficiency_percent,
        })

    out_lines_tuple = tuple(out_lines)
    owner_after = canonical_macro_factory_owner_identity(
        out_lines_tuple, capacity, game_version=game_version, scope_mode=scope_mode
    )
    status = (
        STATUS_EXECUTED
        if scope_mode == SCOPE_CAMPAIGN_FULL
        else STATUS_TEST_FIXTURE_EXECUTED
    )
    exactness = (
        EXACTNESS_CANDIDATE
        if scope_mode == SCOPE_CAMPAIGN_FULL
        else EXACTNESS_TEST_FIXTURE
    )
    return MacroFactoryTransitionResult(
        status, exactness, POST_TURN_PHASE, scope_mode,
        tuple(mutations), tuple(events), None, out_lines_tuple, capacity,
        owner_before, owner_after, capacity_before,
    )


def apply_efficiency_post_turn_housekeeping(
    *,
    owner_state_fingerprint: str,
    expected_owner_state_fingerprint: str | None,
    lines: Sequence[EfficiencyLineState],
    capacity: FactoryCapacityState,
    game_version: str = GAME_VERSION,
) -> MacroFactoryTransitionResult:
    """Campaign-capable post-turn integration API; complete owner required."""
    return _apply_efficiency_post_turn_housekeeping(
        owner_state_fingerprint=owner_state_fingerprint,
        expected_owner_state_fingerprint=expected_owner_state_fingerprint,
        lines=lines,
        capacity=capacity,
        game_version=game_version,
        scope_mode=SCOPE_CAMPAIGN_FULL,
    )


def apply_test_fixture_efficiency_post_turn_housekeeping(
    *,
    owner_state_fingerprint: str,
    lines: Sequence[EfficiencyLineState],
    capacity: FactoryCapacityState,
    game_version: str = GAME_VERSION,
) -> MacroFactoryTransitionResult:
    return _apply_efficiency_post_turn_housekeeping(
        owner_state_fingerprint=owner_state_fingerprint,
        expected_owner_state_fingerprint=None,
        lines=lines,
        capacity=capacity,
        game_version=game_version,
        scope_mode=SCOPE_TEST_FIXTURE_PARTIAL,
    )


def speed_cache_ratio_diagnostic(
    before: EfficiencyLineState,
    after: EfficiencyLineState,
    *,
    output_modifier_signature_before: str,
    output_modifier_signature_after: str,
) -> Mapping[str, Any]:
    """Planning-only diagnostic; never an executable speed mutation."""
    before.validate()
    after.validate()
    if before.line_id != after.line_id or before.active_factories != after.active_factories:
        return {
            "status": STATUS_BLOCKED,
            "exactness_class": EXACTNESS_FAIL_CLOSED,
            "blocker_reason": SPEED_CACHE_RECOMPUTE_UNRESOLVED,
            "reason": "line identity or active factory count changed",
        }
    if output_modifier_signature_before != output_modifier_signature_after:
        return {
            "status": STATUS_BLOCKED,
            "exactness_class": EXACTNESS_FAIL_CLOSED,
            "blocker_reason": SPEED_CACHE_RECOMPUTE_UNRESOLVED,
            "reason": "resource/energy/output modifier signature changed",
        }
    if before.saved_speed_before is None:
        return {
            "status": STATUS_BLOCKED,
            "exactness_class": EXACTNESS_FAIL_CLOSED,
            "blocker_reason": SPEED_CACHE_RECOMPUTE_UNRESOLVED,
            "reason": "no authoritative saved speed",
        }
    sb = sum(before.efficiencies[:before.active_factories], Decimal("0"))
    sa = sum(after.efficiencies[:after.active_factories], Decimal("0"))
    if sb <= 0:
        return {
            "status": STATUS_BLOCKED,
            "exactness_class": EXACTNESS_FAIL_CLOSED,
            "blocker_reason": SPEED_CACHE_RECOMPUTE_UNRESOLVED,
            "reason": "zero active-efficiency sum",
        }
    predicted = before.saved_speed_before * sa / sb
    return {
        "status": "DIAGNOSTIC_ONLY",
        "exactness_class": EXACTNESS_PLANNING,
        "blocker_reason": SPEED_CACHE_RECOMPUTE_UNRESOLVED,
        "line_id": before.line_id,
        "saved_speed_before": before.saved_speed_before,
        "active_efficiency_sum_before": sb,
        "active_efficiency_sum_after": sa,
        "predicted_speed_after": predicted,
        "campaign_must_not_apply_as_exact": True,
    }


def capacity_reassignment_contract(capacity: FactoryCapacityState) -> Mapping[str, Any]:
    """Explicit current legality surface for Campaign/search."""
    try:
        capacity.validate()
    except ValueError as exc:
        return {
            "status": STATUS_MALFORMED,
            "exactness_class": EXACTNESS_FAIL_CLOSED,
            "blocker_reason": MALFORMED_FACTORY_STATE,
            "message": str(exc),
        }
    if not capacity.reconciled:
        return {
            "status": STATUS_BLOCKED,
            "exactness_class": EXACTNESS_FAIL_CLOSED,
            "blocker_reason": FACTORY_CAPACITY_UNRESOLVED,
            "events": list(capacity.audit()),
            "general_reassignment_exposed": False,
        }
    return {
        "status": "CAPACITY_RECONCILED_REASSIGNMENT_STILL_EVIDENCE_BOUND",
        "exactness_class": EXACTNESS_CANDIDATE,
        "blocker_reason": FACTORY_REASSIGNMENT_EVIDENCE_REQUIRED,
        "events": list(capacity.audit()),
        "general_reassignment_exposed": False,
    }


def model_switch_contract() -> Mapping[str, Any]:
    return {
        "status": STATUS_BLOCKED,
        "exactness_class": EXACTNESS_FAIL_CLOSED,
        "blocker_reason": MODEL_SWITCH_UNSUPPORTED,
        "campaign_must_not": "change equipment/model identity or apply retention factors",
    }
# ---------------------------------------------------------------------------
# HUB v0.90 owner-side observation import and canonical checkpoint interface.
# Additive interface layer; the accepted mechanics implementations above remain
# unchanged.  In particular this code never computes absolute speed caches.
# ---------------------------------------------------------------------------

import re
from .macro import MacroConstants as _MacroConstants
from .macro_date_turn import SUPPORTED_MILITARY_LINES as _ACCEPTED_MIDNIGHT_MIL_IDS

FACTORY_OWNER_IMPORT_VERSION = "0.90.0-shared-hub-interface"
FACTORY_MODIFIER_PROVENANCE_UNRESOLVED = "FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED"
FACTORY_CAPACITY_PROVENANCE_UNRESOLVED = "FACTORY_CAPACITY_PROVENANCE_UNRESOLVED"
FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED = "FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED"
FACTORY_PRODUCTION_MANIFEST_UNRESOLVED = "FACTORY_PRODUCTION_MANIFEST_UNRESOLVED"
FACTORY_OBSERVATION_PROVENANCE_UNRESOLVED = "FACTORY_OBSERVATION_PROVENANCE_UNRESOLVED"
FACTORY_OWNER_IMPORT_INVALID = "MALFORMED_FACTORY_OBSERVATION"

# Bound source root is not a generic claim of cap/gain provenance.  These
# constants protect the already accepted v0.89 fixture/manifest only.
ACCEPTED_MIDNIGHT_RAW_SHA256 = "9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3"
ACCEPTED_MIDNIGHT_ROOT_FINGERPRINT = "v089root-c4adae098e248ab9a4268427"
PINNED_RAKALY_0_8_19_LINUX_MUSL_EXECUTABLE_SHA256 = "ac5c51bbca8881fef47c37b0c98407329ea5d08dbf5b1f6f3d6d9cd1aa167a5e"

# Frozen v0.89 authoritative midnight MIL identity/count manifest, not an
# inference from a caller-supplied post-state. Unchanged-assignment only.
ACCEPTED_MIDNIGHT_MIL_MANIFEST = {
    9: (5245, 1), 706: (5249, 4), 11: (5246, 1),
    10: (5180, 1), 13: (5353, 3), 12: (5133, 1),
    14: (1377, 1), 1630: (5233, 13), 15: (5231, 1),
    16: (5031, 1), 334: (5259, 7), 363: (5258, 1),
    364: (5135, 3), 380: (5137, 1), 1629: (5232, 11),
}
assert set(ACCEPTED_MIDNIGHT_MIL_MANIFEST) == set(_ACCEPTED_MIDNIGHT_MIL_IDS)


class _OwnerImportBlock(ValueError):
    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code


def _require_mapping(v: Any, code: str, path: str) -> Mapping[str, Any]:
    if not isinstance(v, Mapping):
        raise _OwnerImportBlock(code, f"{path} must be a mapping")
    return v


def _exact_int(v: Any, path: str, code: str = FACTORY_OWNER_IMPORT_INVALID) -> int:
    if type(v) is not int or v < 0:
        raise _OwnerImportBlock(code, f"{path} must be nonnegative integer")
    return v


def _required_nonblank(v: Any, code: str, path: str) -> str:
    if not isinstance(v, str) or not v.strip():
        raise _OwnerImportBlock(code, f"{path} needs source provenance")
    return v.strip()


def _required_decimal(v: Any, path: str, code: str) -> Decimal:
    try:
        return _d(v, path)
    except ValueError as exc:
        raise _OwnerImportBlock(code, str(exc)) from exc


@dataclass(frozen=True, slots=True)
class MacroFactoryOwnerState:
    """Complete, immutable, body-bound Campaign checkpoint state.

    Its fingerprint is the *accepted* macrofactoryowner identity computed by
    canonical_macro_factory_owner_identity, not a newly invented hash scheme.
    The additional source_provenance is bound through capacity's existing
    production_owner_provenance_id field.
    """
    lines: tuple[EfficiencyLineState, ...]
    capacity: FactoryCapacityState
    source_provenance: Mapping[str, Any]
    fingerprint: str
    game_version: str = GAME_VERSION
    scope_mode: str = SCOPE_CAMPAIGN_FULL

    def to_dict(self) -> dict[str, Any]:
        body = dict(canonical_macro_factory_owner_payload(
            self.lines, self.capacity, game_version=self.game_version,
            scope_mode=self.scope_mode))
        body["source_provenance"] = _ser(dict(self.source_provenance))
        body["fingerprint"] = self.fingerprint
        return body


@dataclass(frozen=True, slots=True)
class FactoryOwnerImportResult:
    status: str
    exactness_class: str
    owner_state: MacroFactoryOwnerState | None
    blocker_reason: str | None
    events: tuple[Mapping[str, Any], ...] = ()
    module_version: str = FACTORY_OWNER_IMPORT_VERSION

    @property
    def fingerprint(self) -> str | None:
        return None if self.owner_state is None else self.owner_state.fingerprint

    @property
    def execution_continues(self) -> bool:
        return self.status == STATUS_EXECUTED and self.owner_state is not None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "exactness_class": self.exactness_class,
            "owner_state": None if self.owner_state is None else self.owner_state.to_dict(),
            "blocker_reason": self.blocker_reason,
            "events": _ser(list(self.events)),
            "module_version": self.module_version,
        }


@dataclass(frozen=True, slots=True)
class MacroFactoryOwnerTransition:
    """Unmodified hardened calculation plus complete canonical after-state."""
    status: str
    exactness_class: str
    phase: str
    blocker_reason: str | None
    owner_state_after: MacroFactoryOwnerState | None
    mutations: tuple[Mapping[str, Any], ...]
    events: tuple[Mapping[str, Any], ...]
    owner_state_fingerprint_before: str
    owner_state_fingerprint_after: str
    model_version: str = MODEL_VERSION

    def to_dict(self) -> dict[str, Any]:
        return _ser({
            "status": self.status, "exactness_class": self.exactness_class,
            "phase": self.phase, "blocker_reason": self.blocker_reason,
            "owner_state_after": None if self.owner_state_after is None else self.owner_state_after.to_dict(),
            "mutations": self.mutations, "events": self.events,
            "owner_state_fingerprint_before": self.owner_state_fingerprint_before,
            "owner_state_fingerprint_after": self.owner_state_fingerprint_after,
            "model_version": self.model_version,
        })


def _verify_source_provenance(raw: Any) -> Mapping[str, Any]:
    src = _require_mapping(raw, FACTORY_OBSERVATION_PROVENANCE_UNRESOLVED, "source_provenance")
    if str(src.get("game_version", GAME_VERSION)) != GAME_VERSION or src.get("country_tag") != "ENG":
        raise _OwnerImportBlock(FACTORY_OBSERVATION_PROVENANCE_UNRESOLVED, "accepted pre-midnight profile is ENG 1.19.2")
    if src.get("raw_save_sha256") != ACCEPTED_MIDNIGHT_RAW_SHA256 or src.get("root_fingerprint") != ACCEPTED_MIDNIGHT_ROOT_FINGERPRINT:
        raise _OwnerImportBlock(FACTORY_OBSERVATION_PROVENANCE_UNRESOLVED, "raw save/root not accepted v0.89 midnight identity")
    receipt_fp = _required_nonblank(src.get("source_receipt_fingerprint"),
                                    FACTORY_OBSERVATION_PROVENANCE_UNRESOLVED,
                                    "source_receipt_fingerprint")
    if not re.fullmatch(r"ironmansaveimport-[0-9a-f]{24}", receipt_fp):
        raise _OwnerImportBlock(FACTORY_OBSERVATION_PROVENANCE_UNRESOLVED,
                                "source receipt has no canonical real-save import identity")
    if src.get("raw_label") != "1940.3.8.24":
        raise _OwnerImportBlock(FACTORY_OBSERVATION_PROVENANCE_UNRESOLVED, "unexpected source clock")
    if src.get("evidence_class") != "AUTHORITATIVE_PINNED_DECODER_SAVE":
        raise _OwnerImportBlock(FACTORY_OBSERVATION_PROVENANCE_UNRESOLVED,
                                "only the pinned-decoder real-save evidence class is Campaign-capable")
    if src.get("decoder_provenance_id") != PINNED_RAKALY_0_8_19_LINUX_MUSL_EXECUTABLE_SHA256:
        raise _OwnerImportBlock(FACTORY_OBSERVATION_PROVENANCE_UNRESOLVED,
                                "source decode is not pinned Rakaly 0.8.19 Linux-musl")
    # Source/receipt identity is not proof that a complete efficiency-modifier
    # ledger exists. It is checked independently below.
    return dict(src)


def _source_provenance_id(src: Mapping[str, Any]) -> str:
    return _hash("macrofactoryprovenance-", dict(src))


def _resolve_effective_modifier_values(
    line_ids: Sequence[int], evidence: Any, src: Mapping[str, Any]
) -> dict[int, tuple[Decimal, Decimal, Decimal]]:
    """Compute, in Shared, from an independent complete PRE-state effect ledger.

    No saved after-efficiency, speed cache, or resulting efficiency may enter the
    resolution.  Unknown/incomplete national/tech/MIO/line contributions block.
    """
    code = FACTORY_MODIFIER_PROVENANCE_UNRESOLVED
    ledger = _require_mapping(evidence, code, "authoritative_modifier_ledger")
    if ledger.get("source_root_fingerprint") != src["root_fingerprint"]:
        raise _OwnerImportBlock(code, "modifier ledger is not bound to the source root")
    _required_nonblank(ledger.get("evidence_id"), code, "modifier_ledger.evidence_id")
    source_set = _required_nonblank(ledger.get("source_set_sha256"), code, "modifier_ledger.source_set_sha256")
    if not re.fullmatch(r"[0-9a-f]{64}", source_set):
        raise _OwnerImportBlock(code, "source set hash is invalid")
    if ledger.get("origin_kind") != "COMPLETE_AUTHORITATIVE_PRE_TURN_EFFECT_LEDGER":
        raise _OwnerImportBlock(code, "modifier ledger is not independently identified as complete pre-state evidence")
    # Completeness requires named owner domains, not omitted=zero inference.
    domains = ("country", "technology", "laws_ideas", "dynamic_modifiers", "mio", "line_specific")
    completeness = _require_mapping(ledger.get("coverage"), code, "modifier_ledger.coverage")
    if any(completeness.get(domain) is not True for domain in domains):
        raise _OwnerImportBlock(code, "a Macro modifier contributor domain is unverified")
    if ledger.get("unresolved_effects") != []:
        raise _OwnerImportBlock(code, "unresolved effects could change cap/gain/start")
    global_rows = ledger.get("global_patches")
    line_rows = ledger.get("per_line_patches")
    if not isinstance(global_rows, list) or not isinstance(line_rows, list):
        raise _OwnerImportBlock(code, "explicit, fully enumerated patch lists required")
    allowed = {
        "production_factory_max_efficiency_factor": 0,
        "production_factory_efficiency_gain_factor": 1,
        "production_factory_start_efficiency_factor": 2,
    }
    accum_global = [Decimal(0), Decimal(0), Decimal(0)]
    accum_lines = {lid: [Decimal(0), Decimal(0), Decimal(0)] for lid in line_ids}
    for i, patch in enumerate([*global_rows, *line_rows]):
        p = _require_mapping(patch, code, f"modifier_patch[{i}]")
        key = p.get("key")
        if key not in allowed or p.get("operation") != "add":
            raise _OwnerImportBlock(code, "unknown modifier or non-additive modification may affect efficient production")
        _required_nonblank(p.get("origin_id"), code, "modifier_patch.origin_id")
        _required_nonblank(p.get("source"), code, "modifier_patch.source")
        factor = _required_decimal(p.get("value"), f"modifier_patch[{i}].value", code)
        target = accum_global if i < len(global_rows) else accum_lines.get(p.get("line_id"))
        if target is None or (i >= len(global_rows) and type(p.get("line_id")) is not int):
            raise _OwnerImportBlock(code, "per-line modifier must name an observed MIL line")
        target[allowed[key]] += factor
    base = _MacroConstants()
    results = {}
    for lid in line_ids:
        modifiers = [accum_global[k] + accum_lines[lid][k] for k in range(3)]
        cap = Decimal(100) * (_d(base.base_factory_max_efficiency, "base_factory_max_efficiency") + modifiers[0])
        gain = modifiers[1]
        start = Decimal(100) * (_d(base.base_factory_start_efficiency, "base_factory_start_efficiency") + modifiers[2])
        if not (cap > 0 and start >= 0 and start <= cap and gain > -1):
            raise _OwnerImportBlock(code, "derived cap/gain/start violates required bounds")
        results[lid] = (cap, gain, start)
    return results


def _build_capacity(observation: Mapping[str, Any], lines: Sequence[EfficiencyLineState], src: Mapping[str, Any]) -> FactoryCapacityState:
    """Resolve the certified raw Save & State count names inside Shared.

    `factory_counts` comes from the decoded state/site aggregator, not a Campaign
    calculated usable-factory total. The current capacity remains unreconciled.
    """
    code = FACTORY_CAPACITY_PROVENANCE_UNRESOLVED
    raw = observation.get("factory_counts")
    if raw is not None:
        counts = _require_mapping(raw, code, "factory_counts")
        raw_aliases = {
            "healthy_state_mil": "military_healthy_controlled",
            "healthy_state_civ": "civilian_healthy_controlled",
            "healthy_state_dockyards": "dockyard_healthy_controlled",
            "assigned_civ": "civilian_assigned_construction",
            "assigned_dockyards": "dockyard_assigned_production",
            "assigned_mil": "military_assigned_production",
        }
        if any(field not in counts for field in raw_aliases.values()):
            raise _OwnerImportBlock(code, "decoded factory_counts are incomplete")
        normalized_counts = {field: counts[source_key] for field, source_key in raw_aliases.items()}
        normalized_counts["evidence_id"] = _hash("macrofactorycapacityobservation-", {
            "source_receipt_fingerprint": src["source_receipt_fingerprint"],
            "source_root_fingerprint": src["root_fingerprint"],
            "factory_counts": dict(counts),
        })
        normalized_counts.update(_require_mapping(
            observation.get("visible_factory_categories", {}), code,
            "visible_factory_categories"))
        counts = normalized_counts
    else:
        counts = _require_mapping(observation.get("factory_capacity_observation"), code, "factory_capacity_observation")
        _required_nonblank(counts.get("evidence_id"), code, "capacity.evidence_id")
        if counts.get("source_root_fingerprint") != src["root_fingerprint"]:
            raise _OwnerImportBlock(code, "capacity not bound to accepted root")
    required_counts = ("healthy_state_mil", "healthy_state_civ", "healthy_state_dockyards", "assigned_civ", "assigned_dockyards")
    kw = {key: _exact_int(counts.get(key), "capacity." + key, code) for key in required_counts}
    assigned = sum(x.active_factories for x in lines)
    if "assigned_mil" in counts and counts["assigned_mil"] != assigned:
        raise _OwnerImportBlock(code, "capacity assigned MIL mismatches complete line manifest")
    # This exact manifest belongs to the certified 1940.3.8.24 15-line root;
    # it is not inferred from the lines being offered by the caller.
    manifest = tuple(sorted(_ACCEPTED_MIDNIGHT_MIL_IDS))
    observed_manifest = observation.get("expected_mil_line_ids")
    if observed_manifest is not None and (
        not isinstance(observed_manifest, (list, tuple))
        or any(type(x) is not int for x in observed_manifest)
        or len(set(observed_manifest)) != len(observed_manifest)
        or set(observed_manifest) != set(manifest)
    ):
        raise _OwnerImportBlock(FACTORY_PRODUCTION_MANIFEST_UNRESOLVED,
                                "claimed root manifest differs from the accepted source manifest")
    if set(x.line_id for x in lines) != set(manifest):
        raise _OwnerImportBlock(INCOMPLETE_PRODUCTION_OWNER, "decoded line body does not cover root manifest")
    if assigned != 50:
        raise _OwnerImportBlock(INCOMPLETE_PRODUCTION_OWNER, "accepted midnight root must assign 50 active MIL")
    extra = {}
    for key in ("visible_owned_mil", "visible_subject_mil", "visible_owned_civ", "visible_subject_civ",
                "authoritative_usable_mil", "authoritative_usable_civ", "authoritative_usable_dockyards"):
        v = counts.get(key)
        extra[key] = None if v is None else _exact_int(v, "capacity." + key, code)
    # The five-unexplained-MIL residual is not solved, so no caller bool can
    # authorize capacity reconciliation or reassignment.
    cap = FactoryCapacityState(
        **kw, assigned_mil=assigned, expected_mil_line_ids=manifest,
        reconciled=False, evidence_id=str(counts["evidence_id"]),
        production_owner_provenance_id=_source_provenance_id(src), **extra,
    )
    cap.validate()
    return cap


def _parse_observation_lines(observation: Mapping[str, Any], src: Mapping[str, Any], modifier_values: Mapping[int, tuple[Decimal, Decimal, Decimal]]) -> tuple[EfficiencyLineState, ...]:
    raw_lines = observation.get("lines")
    if not isinstance(raw_lines, (list, tuple)) or len(raw_lines) != 15:
        raise _OwnerImportBlock(INCOMPLETE_PRODUCTION_OWNER, "15 authoritative MIL lines required")
    models = observation.get("equipment_models")
    # The certified Save & State decoder exposes equipment_models as a mapping
    # keyed by decimal equipment-ID strings; also accept an ordered record list.
    if isinstance(models, Mapping):
        model_items = []
        for key, value in models.items():
            model = dict(_require_mapping(value, FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED, "equipment_model"))
            try:
                from_key = int(key)
            except (TypeError, ValueError) as exc:
                raise _OwnerImportBlock(FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED,
                                        "invalid equipment registry key") from exc
            if "equipment_id" in model and model["equipment_id"] != from_key:
                raise _OwnerImportBlock(FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED,
                                        "equipment registry key and internal ID disagree")
            model["equipment_model_id"] = from_key
            model_items.append(model)
    elif isinstance(models, (list, tuple)):
        model_items = list(models)
    else:
        raise _OwnerImportBlock(FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED, "authoritative equipment model manifest missing")
    models_by_id: dict[int, Mapping[str, Any]] = {}
    for x in model_items:
        x = _require_mapping(x, FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED, "equipment_model")
        ident = _exact_int(x.get("equipment_model_id", x.get("equipment_id")),
                           "equipment_model.equipment_model_id", FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED)
        if ident in models_by_id:
            raise _OwnerImportBlock(FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED, "duplicate model identity")
        # A decoded model's source fields, rather than a Campaign-supplied string,
        # determine equipment identity. Unknown registry structure blocks.
        archetype = _required_nonblank(x.get("archetype"), FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED,
                                       "equipment_model.archetype")
        if "name" not in x and "version" not in x:
            raise _OwnerImportBlock(FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED,
                                    "model has no source name/version identity")
        model_payload = {
            "equipment_model_id": ident,
            "archetype": archetype,
            "name": x.get("name"),
            "creator": x.get("creator"),
            "version": x.get("version"),
            "parent_version": x.get("parent_version"),
            "modules": x.get("modules", {}),
        }
        try:
            canonical_identity = _hash("macroequipmentmodel-", model_payload)
        except (ValueError, TypeError) as exc:
            raise _OwnerImportBlock(FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED,
                                    "equipment model contains unsupported non-JSON source data") from exc
        models_by_id[ident] = {**dict(x), "__normalized_equipment_identity": canonical_identity}
    lines = []
    seen = set()
    for i, row in enumerate(raw_lines):
        r = _require_mapping(row, FACTORY_OWNER_IMPORT_INVALID, f"lines[{i}]")
        lid = _exact_int(r.get("line_id"), "line_id")
        model_id = _exact_int(r.get("equipment_id", r.get("equipment_model_id")), "equipment_id", FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED)
        if lid in seen or lid not in modifier_values:
            raise _OwnerImportBlock(INCOMPLETE_PRODUCTION_OWNER, "duplicate/unknown MIL line")
        if model_id != ACCEPTED_MIDNIGHT_MIL_MANIFEST[lid][0]:
            raise _OwnerImportBlock(FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED,
                                    "model ID differs from accepted midnight line identity")
        seen.add(lid)
        model = models_by_id.get(model_id)
        if model is None:
            raise _OwnerImportBlock(FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED, "referenced model absent from authoritative model manifest")
        if "equipment_identity" in r and r["equipment_identity"] != model["__normalized_equipment_identity"]:
            raise _OwnerImportBlock(FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED, "line/model equipment identity disagreement")
        active = _exact_int(r.get("active_factories"), "active_factories")
        if active != ACCEPTED_MIDNIGHT_MIL_MANIFEST[lid][1]:
            raise _OwnerImportBlock(INCOMPLETE_PRODUCTION_OWNER,
                                    "line assignment differs from accepted midnight source")
        queued = r.get("queued_factories")
        requested = r.get("requested_factories")
        if queued is None and requested is None:
            raise _OwnerImportBlock(FACTORY_OWNER_IMPORT_INVALID, "requested/queued count unobserved")
        if queued is not None:
            queued = _exact_int(queued, "queued_factories")
        if requested is not None:
            requested = _exact_int(requested, "requested_factories")
        if requested is None:
            requested = active + queued
        if queued is not None and requested != active + queued:
            raise _OwnerImportBlock(FACTORY_OWNER_IMPORT_INVALID, "active/queued/requested count disagreement")
        efficiencies = r.get("factory_efficiencies", r.get("efficiencies"))
        if not isinstance(efficiencies, (list, tuple)) or len(efficiencies) != 150:
            raise _OwnerImportBlock(INCOMPLETE_PRODUCTION_OWNER, "every MIL line must preserve all 150 ordered slots")
        cap, gain, start = modifier_values[lid]
        # Derived entirely inside the Macro owner from verified root/receipt and
        # source line/model IDs. No Campaign-created provenance token is needed.
        provenance = _hash("macrofactoryline-", {
            "root_fingerprint": src["root_fingerprint"],
            "source_receipt_fingerprint": src["source_receipt_fingerprint"],
            "line_id": lid, "equipment_model_id": model_id,
        })
        if "line_provenance_id" in r and r["line_provenance_id"] != provenance:
            raise _OwnerImportBlock(FACTORY_OBSERVATION_PROVENANCE_UNRESOLVED,
                                    "caller line provenance does not match source-bound owner resolution")
        line = EfficiencyLineState.from_values(
            lid, model_id, efficiencies, active, requested, cap, gain, start,
            r.get("speed", r.get("saved_speed_before")),
            equipment_identity=str(model["__normalized_equipment_identity"]),
            line_provenance_id=provenance,
        )
        line.validate()
        lines.append(line)
    return tuple(sorted(lines, key=lambda x: x.line_id))


def _from_canonical_checkpoint(payload: Mapping[str, Any]) -> MacroFactoryOwnerState:
    code = FACTORY_OWNER_IMPORT_INVALID
    if payload.get("schema_version") != OWNER_SCHEMA_VERSION or payload.get("owner_kind") != "MACRO_FACTORY_OWNER" or payload.get("scope_mode") != SCOPE_CAMPAIGN_FULL or payload.get("game_version") != GAME_VERSION:
        raise _OwnerImportBlock(code, "unknown canonical factory owner schema/game/scope")
    src = _verify_source_provenance(payload.get("source_provenance"))
    cap_raw = _require_mapping(payload.get("capacity"), code, "capacity")
    cap_kw = dict(cap_raw)
    if "expected_mil_line_ids" in cap_kw and cap_kw["expected_mil_line_ids"] is not None:
        cap_kw["expected_mil_line_ids"] = tuple(cap_kw["expected_mil_line_ids"])
    try:
        cap = FactoryCapacityState(**cap_kw)
        cap.validate()
    except (TypeError, ValueError) as exc:
        raise _OwnerImportBlock(code, f"bad capacity schema: {exc}") from exc
    if cap.production_owner_provenance_id != _source_provenance_id(src):
        raise _OwnerImportBlock(FACTORY_OBSERVATION_PROVENANCE_UNRESOLVED, "canonical capacity provenance not bound to source")
    raw_lines = payload.get("lines")
    if not isinstance(raw_lines, (list, tuple)):
        raise _OwnerImportBlock(INCOMPLETE_PRODUCTION_OWNER, "missing canonical lines")
    lines = []
    for row in raw_lines:
        r = _require_mapping(row, code, "canonical line")
        try:
            line = EfficiencyLineState.from_values(
                r["line_id"], r["equipment_model_id"], r["efficiencies"],
                r["active_factories"], r["requested_factories"],
                r["efficiency_cap_percent"], r["efficiency_gain_factor"],
                r["start_efficiency_percent"], r.get("saved_speed_before"),
                r.get("equipment_identity"), r.get("line_provenance_id"),
            )
            line.validate()
        except (ValueError, KeyError, TypeError) as exc:
            raise _OwnerImportBlock(code, f"bad canonical line: {exc}") from exc
        lines.append(line)
    if _coverage_error(lines, cap):
        raise _OwnerImportBlock(INCOMPLETE_PRODUCTION_OWNER, "checkpoint lacks complete MIL body")
    fingerprint = canonical_macro_factory_owner_identity(lines, cap)
    if payload.get("fingerprint") != fingerprint:
        raise _OwnerImportBlock(STALE_OWNER_STATE, "checkpoint fingerprint doesn't match its canonical body")
    return MacroFactoryOwnerState(tuple(sorted(lines, key=lambda x: x.line_id)), cap, src, fingerprint)


def create_factory_owner_state(
    payload: Mapping[str, Any], *, authoritative_modifier_ledger: Mapping[str, Any] | None = None
) -> FactoryOwnerImportResult:
    """Shared owns the complete decoded-observation -> canonical-owner boundary.

    `payload` may be a canonical checkpoint (revalidated by body hash) or a
    decoded pre-midnight observation (with source/root/capacity/model evidence).
    The optional ledger MUST come from independent pre-turn source/effect
    resolution.  Absent or incomplete provenance blocks: no endpoint fitting.
    """
    try:
        raw = _require_mapping(payload, FACTORY_OWNER_IMPORT_INVALID, "payload")
        if raw.get("owner_kind") == "MACRO_FACTORY_OWNER":
            state = _from_canonical_checkpoint(raw)
        else:
            src = _verify_source_provenance(raw.get("source_provenance"))
            lines_raw = raw.get("lines")
            if not isinstance(lines_raw, (list, tuple)) or len(lines_raw) != 15:
                raise _OwnerImportBlock(INCOMPLETE_PRODUCTION_OWNER, "observed MIL line coverage incomplete")
            lids = []
            for r in lines_raw:
                r = _require_mapping(r, FACTORY_OWNER_IMPORT_INVALID, "observed MIL line")
                lids.append(_exact_int(r.get("line_id"), "line_id"))
            if len(set(lids)) != 15:
                raise _OwnerImportBlock(INCOMPLETE_PRODUCTION_OWNER, "duplicate observed line")
            modifiers = _resolve_effective_modifier_values(lids, authoritative_modifier_ledger, src)
            # Bind the exact independent pre-turn effect-source ledger into the
            # canonical owner fingerprint via its existing capacity provenance.
            ledger_identity = _hash("macrofactoryeffects-", dict(authoritative_modifier_ledger))
            if src.get("resolved_macro_effect_ledger_identity", ledger_identity) != ledger_identity:
                raise _OwnerImportBlock(FACTORY_MODIFIER_PROVENANCE_UNRESOLVED,
                                        "claimed effect ledger identity disagrees with source evidence")
            src = {**src, "resolved_macro_effect_ledger_identity": ledger_identity}
            lines = _parse_observation_lines(raw, src, modifiers)
            capacity = _build_capacity(raw, lines, src)
            fingerprint = canonical_macro_factory_owner_identity(lines, capacity)
            state = MacroFactoryOwnerState(lines, capacity, src, fingerprint)
        return FactoryOwnerImportResult(STATUS_EXECUTED, "OBSERVED_EXACT", state, None)
    except _OwnerImportBlock as exc:
        return FactoryOwnerImportResult(STATUS_BLOCKED, EXACTNESS_FAIL_CLOSED, None,
                                        exc.code, ({"type": exc.code, "detail": str(exc)},))
    except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
        return FactoryOwnerImportResult(STATUS_MALFORMED, EXACTNESS_FAIL_CLOSED, None,
                                        FACTORY_OWNER_IMPORT_INVALID,
                                        ({"type": FACTORY_OWNER_IMPORT_INVALID, "detail": str(exc)},))


def import_decoded_midnight_factory_observation(
    observation: Mapping[str, Any], *, authoritative_modifier_ledger: Mapping[str, Any] | None = None
) -> FactoryOwnerImportResult:
    """Descriptive alias for observation import, never a save decoder."""
    return create_factory_owner_state(observation, authoritative_modifier_ledger=authoritative_modifier_ledger)


def _transition_owner(owner: MacroFactoryOwnerState, *, phase: str) -> MacroFactoryOwnerTransition:
    if not isinstance(owner, MacroFactoryOwnerState):
        return MacroFactoryOwnerTransition(
            STATUS_MALFORMED, EXACTNESS_FAIL_CLOSED, phase, FACTORY_OWNER_IMPORT_INVALID,
            None, (), (), "UNAVAILABLE", "UNAVAILABLE")
    if phase == DATE_TURN_PHASE:
        raw = apply_efficiency_date_turn(
            owner_state_fingerprint=owner.fingerprint,
            expected_owner_state_fingerprint=owner.fingerprint,
            lines=owner.lines, capacity=owner.capacity, game_version=owner.game_version,
            modifier_state_stable=True,
        )
    elif phase == POST_TURN_PHASE:
        raw = apply_efficiency_post_turn_housekeeping(
            owner_state_fingerprint=owner.fingerprint,
            expected_owner_state_fingerprint=owner.fingerprint,
            lines=owner.lines, capacity=owner.capacity, game_version=owner.game_version,
        )
    else:
        raise ValueError("unsupported factory owner phase")
    next_state = (
        MacroFactoryOwnerState(
            raw.lines_after, raw.capacity_after, owner.source_provenance,
            raw.owner_state_fingerprint_after, owner.game_version, owner.scope_mode)
        if raw.status == STATUS_EXECUTED else None
    )
    return MacroFactoryOwnerTransition(
        raw.status, raw.exactness_class, phase, raw.blocker_reason,
        next_state, raw.mutations, raw.events,
        raw.owner_state_fingerprint_before, raw.owner_state_fingerprint_after,
    )


def advance_unchanged_assignment_date_turn(owner: MacroFactoryOwnerState) -> MacroFactoryOwnerTransition:
    """v0.90 bounded candidate; certified v0.89 gross production remains separate."""
    return _transition_owner(owner, phase=DATE_TURN_PHASE)


def advance_post_turn_factory_housekeeping(owner: MacroFactoryOwnerState) -> MacroFactoryOwnerTransition:
    """Restore ordinary-unused; hold queued slots. No speed-cache reconstruction."""
    return _transition_owner(owner, phase=POST_TURN_PHASE)
