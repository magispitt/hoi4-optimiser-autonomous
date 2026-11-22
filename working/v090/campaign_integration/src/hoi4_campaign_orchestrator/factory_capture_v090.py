from __future__ import annotations

"""Bounded import of 15/50 factory owner evidence from an already held raw save.

Data movement only. No Macro equation. Construction takes a freshly verified pinned
Rakaly receipt, never a numerical reconstruction of missing slots from a report.
"""

from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Mapping

from .binary_save_import import (
    RakalyHoi4BinaryDecoder, RAKALY_0_8_19_LINUX_MUSL_PROVENANCE,
)
from .date_turn_v089 import (
    V089BoundedDateTurnRoot, ACCEPTED_ROOT_RAW_SAVE_SHA256,
)
from .save_rooted_playalong import build_save_rooted_playalong_owner

EVIDENCE_AUTHORITATIVE = "AUTHORITATIVE_PINNED_DECODER_SAVE"
EVIDENCE_TEST_PARTIAL = "TEST_FIXTURE_PARTIAL"
EXPECTED_LINES = 15
EXPECTED_ACTIVE_MILS = 50
EXPECTED_SLOTS_PER_LINE = 150
_AUTHORITATIVE_CAPTURE_MARKER = object()

class FactoryCaptureError(ValueError):
    pass


def validate_complete_midnight_lines(lines: Any, root: V089BoundedDateTurnRoot) -> tuple[dict[str, Any], ...]:
    """Check completeness/line identity; Macro owns all meaning of efficiencies."""
    if not isinstance(lines, (list, tuple)) or len(lines) != EXPECTED_LINES:
        raise FactoryCaptureError("FACTORY_OWNER_INCOMPLETE_15_LINES")
    expected = {int(row["line_id"]): row for row in root.military_inputs}
    seen: set[int] = set()
    out: list[dict[str, Any]] = []
    total = 0
    for item in lines:
        if not isinstance(item, Mapping):
            raise FactoryCaptureError("FACTORY_OWNER_LINE_NOT_MAPPING")
        row = deepcopy(dict(item))
        ident = row.get("line_id")
        if type(ident) is not int or ident not in expected or ident in seen:
            raise FactoryCaptureError("FACTORY_OWNER_DUPLICATE_OR_UNRECOGNIZED_LINE")
        seen.add(ident)
        baseline = expected[ident]
        if row.get("equipment_id", row.get("equipment_model_id")) != int(baseline["equipment_model_id"]):
            raise FactoryCaptureError("FACTORY_OWNER_MODEL_DRIFT")
        count = row.get("active_factories")
        if type(count) is not int or count != int(baseline["active_factories"]):
            raise FactoryCaptureError("FACTORY_OWNER_ACTIVE_ASSIGNMENT_DRIFT")
        requested, queued = row.get("requested_factories"), row.get("queued_factories")
        if type(requested) is not int or type(queued) is not int or requested != count + queued:
            raise FactoryCaptureError("FACTORY_OWNER_REQUESTED_QUEUED_ASSIGNMENT_INVALID")
        for key, baseline_key in (("produced_progress","progress_before"),( "speed", "saved_speed_before"),("cost","saved_cost_before")):
            if key not in row or abs(float(row[key]) - float(baseline[baseline_key])) > 1e-5:
                raise FactoryCaptureError("FACTORY_OWNER_BASELINE_FIELD_DRIFT:"+key)
        slots = row.get("factory_efficiencies")
        if not isinstance(slots, (list, tuple)) or len(slots) != EXPECTED_SLOTS_PER_LINE:
            raise FactoryCaptureError("FACTORY_OWNER_INCOMPLETE_150_SLOTS")
        if any(type(v) not in (float,int,str) or not _valid_slot(v) for v in slots):
            raise FactoryCaptureError("FACTORY_OWNER_BAD_SLOT_VALUE")
        total += count
        out.append(row)
    if set(expected) != seen or total != EXPECTED_ACTIVE_MILS:
        raise FactoryCaptureError("FACTORY_OWNER_INCOMPLETE_50_ACTIVE_MILS")
    return tuple(out)


def _valid_slot(value: Any) -> bool:
    from decimal import Decimal, InvalidOperation
    try:
        decimal = Decimal(str(value))
        return decimal.is_finite() and decimal >= 0
    except (ValueError, InvalidOperation):
        return False


@dataclass(frozen=True)
class CapturedFactoryRoot:
    lines: tuple[Mapping[str, Any], ...]
    root_fingerprint: str
    source_receipt_fingerprint: str
    raw_save_sha256: str
    evidence_class: str
    equipment_models: Mapping[str, Any] = field(default_factory=dict)
    factory_counts: Mapping[str, Any] = field(default_factory=dict)
    raw_label: str = "1940.3.8.24"
    decoder_sha256: str = RAKALY_0_8_19_LINUX_MUSL_PROVENANCE["executable_sha256"]
    _verification_marker: object | None = field(default=None, repr=False, compare=False)

    @property
    def independently_verified(self) -> bool:
        return self._verification_marker is _AUTHORITATIVE_CAPTURE_MARKER

    def macro_payload(self) -> dict[str, Any]:
        return {
            "source_provenance": {
                "game_version": "1.19.2", "country_tag": "ENG",
                "raw_label": self.raw_label, "raw_save_sha256": self.raw_save_sha256,
                "root_fingerprint": self.root_fingerprint,
                "source_receipt_fingerprint": self.source_receipt_fingerprint,
                "decoder_provenance_id": self.decoder_sha256,
                "evidence_class": self.evidence_class,
            },
            "lines": deepcopy(list(self.lines)),
            "equipment_models": deepcopy(dict(self.equipment_models)),
            "factory_counts": deepcopy(dict(self.factory_counts)),
        }


def capture_existing_midnight_save(
    *, raw_save: str | Path, pinned_decoder: str | Path,
    root: V089BoundedDateTurnRoot,
) -> CapturedFactoryRoot:
    """Full existing-file verification; never requests new captures.

    Pinned decoder must be supplied. No fallback guessed slot data is allowed.
    """
    if not root.accepted_root_eligible:
        raise FactoryCaptureError("FACTORY_OWNER_UNACCEPTED_V089_ROOT")
    decoder = RakalyHoi4BinaryDecoder(pinned_decoder, provenance=RAKALY_0_8_19_LINUX_MUSL_PROVENANCE)
    with TemporaryDirectory(prefix="hoi4-v090-melt-") as temp:
        melt_path = Path(temp) / "verified_midnight_melt.hoi4"
        receipt = decoder.import_save(
            raw_save, expected_sha256=ACCEPTED_ROOT_RAW_SAVE_SHA256,
            expected_country="ENG", persist_melt_path=melt_path)
        if receipt.clock.raw_label != root.start_clock.raw_label:
            raise FactoryCaptureError("FACTORY_OWNER_WRONG_SOURCE_CLOCK")
        # The preexisting certified Save & State owner supplies state-level factory
        # counts and authoritative equipment records. Campaign must not recreate
        # capacity/equipment provenance by inference from the GUI or slot arrays.
        certified = build_save_rooted_playalong_owner(receipt, melt_path)
        source = certified.save_root_owner
        if not isinstance(source, Mapping) or source.get("receipt_fingerprint") != receipt.fingerprint:
            raise FactoryCaptureError("FACTORY_OWNER_VERIFIED_SOURCE_RECEIPT_MISMATCH")
        if source.get("raw_save_sha256") != root.raw_save_sha256:
            raise FactoryCaptureError("FACTORY_OWNER_VERIFIED_ROOT_SHA_MISMATCH")
        macro = source.get("macro_owner")
        if not isinstance(macro, Mapping):
            raise FactoryCaptureError("FACTORY_OWNER_VERIFIED_MACRO_MISSING")
        lines = validate_complete_midnight_lines(
            receipt.observed_state["economy"]["military_production_lines"], root)
        source_lines = macro.get("military_production_lines")
        if not isinstance(source_lines, (list, tuple)) or {
            int(x["line_id"]) for x in source_lines
        } != {int(x["line_id"]) for x in lines}:
            raise FactoryCaptureError("FACTORY_OWNER_VERIFIED_LINE_SET_MISMATCH")
        return CapturedFactoryRoot(
            lines=lines, root_fingerprint=root.fingerprint,
            source_receipt_fingerprint=receipt.fingerprint, raw_save_sha256=receipt.raw_save_sha256,
            evidence_class=EVIDENCE_AUTHORITATIVE,
            equipment_models=deepcopy(dict(macro["equipment_models"])),
            factory_counts=deepcopy(dict(macro["factory_counts"])),
            raw_label=receipt.clock.raw_label,
            decoder_sha256=receipt.decoder_provenance["executable_sha256"],
            _verification_marker=_AUTHORITATIVE_CAPTURE_MARKER)


def partial_fixture_for_tests(lines: Any, root: V089BoundedDateTurnRoot,
                              *, equipment_models: Mapping[str, Any] | None = None,
                              factory_counts: Mapping[str, Any] | None = None) -> CapturedFactoryRoot:
    """Coverage test fixtures are always marked non-executable; no backdoor flag."""
    return CapturedFactoryRoot(lines=validate_complete_midnight_lines(lines, root),
        root_fingerprint=root.fingerprint, source_receipt_fingerprint="TEST_FIXTURE_PARTIAL",
        raw_save_sha256=root.raw_save_sha256, evidence_class=EVIDENCE_TEST_PARTIAL,
        equipment_models=deepcopy(dict(equipment_models or {})),
        factory_counts=deepcopy(dict(factory_counts or {})))
