from __future__ import annotations

"""HOI4 1.19.2 Save & State Foundation v0.88.

Campaign-owned observed-save serialization, chronology and evidence metadata only.
No Research, Strategic, Macro, Force, Air, combat or search mechanics live here.
"""

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from hashlib import sha256
import json
import re
from typing import Any, Mapping

FOUNDATION_SCHEMA = 2
FOUNDATION_VERSION = "0.88.0"
FOUNDATION_STATUS = "SAVE_STATE_FOUNDATION_V088"
CLOCK_SCHEMA = 2
CLOCK_VERSION = "0.2.0"
CLOCK_MODE = "HOI4_1_19_2_SERIALIZED_ONE_BASED_HOUR_1_24"
LEGACY_CLOCK_ADAPTER = "V087_SCHEMA1_DATE_HOUR_ADAPTER"
XP_OBSERVATION_SCHEMA = 1
IMPORT_ENVELOPE_SCHEMA = 2
ROOT_ENVELOPE_SCHEMA = 2
SLICE_ENVELOPE_SCHEMA = 2
HORIZON_SCHEMA = 1

PRESENT_ZERO = "PRESENT_ZERO"
PRESENT_NONZERO = "PRESENT_NONZERO"
ABSENT = "ABSENT"
XP_PRESENCE_STATES = frozenset({PRESENT_ZERO, PRESENT_NONZERO, ABSENT})

HOURLY_PRE_ROLLOVER = "HOURLY_PRE_ROLLOVER"
DATE_TURN_BATCH = "DATE_TURN_BATCH"
POST_TURN_HOUSEKEEPING = "POST_TURN_HOUSEKEEPING"
OBSERVATION_PHASES = frozenset({HOURLY_PRE_ROLLOVER, DATE_TURN_BATCH, POST_TURN_HOUSEKEEPING})


class SaveStateFoundationError(ValueError):
    pass


def _require(condition: Any, message: str) -> None:
    if not condition:
        raise SaveStateFoundationError(message)


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _digest(value: Any) -> str:
    return sha256(_canonical(value).encode("utf-8")).hexdigest()


def _hex64(value: Any, name: str) -> str:
    text = str(value)
    _require(re.fullmatch(r"[0-9a-f]{64}", text) is not None, f"invalid {name} SHA-256")
    return text


@dataclass(frozen=True, slots=True)
class Hoi4SerializedClock:
    """Canonical observed-save clock.

    Source hours are exactly 1..24 and are one-based within the serialized date.
    Conventional hour is therefore source_hour - 1: raw hour 1 is 00:00 and raw
    hour 24 is 23:00 on the same source date.  All chronology uses ``serial_hour``;
    conventional timestamps never contain T24.
    """

    source_date: str
    source_hour: int
    raw_label: str
    schema_version: int = CLOCK_SCHEMA
    version: str = CLOCK_VERSION
    mode: str = CLOCK_MODE
    epoch_diagnostics: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        _require(self.schema_version == CLOCK_SCHEMA, "unsupported HOI4 clock schema")
        _require(self.version == CLOCK_VERSION, "unsupported HOI4 clock version")
        _require(self.mode == CLOCK_MODE, "unsupported HOI4 clock mode")
        try:
            parsed = date.fromisoformat(self.source_date)
        except Exception as exc:
            raise SaveStateFoundationError("invalid HOI4 source date") from exc
        _require(isinstance(self.source_hour, int) and not isinstance(self.source_hour, bool), "HOI4 source hour must be an integer")
        _require(1 <= self.source_hour <= 24, "HOI4 serialized hour must be in 1..24")
        raw = str(self.raw_label).strip().strip('"')
        parts = raw.split(".")
        _require(len(parts) == 4 and all(part.isdigit() for part in parts), "invalid raw HOI4 date/hour label")
        y, m, d, h = map(int, parts)
        _require((y, m, d) == (parsed.year, parsed.month, parsed.day), "raw HOI4 date label disagrees with source date")
        _require(h == self.source_hour, "raw HOI4 hour label disagrees with source hour")
        if self.epoch_diagnostics is not None:
            _require(isinstance(self.epoch_diagnostics, Mapping), "epoch diagnostics must be a mapping")

    @classmethod
    def from_raw_label(cls, raw: str, *, epoch_diagnostics: Mapping[str, Any] | None = None) -> "Hoi4SerializedClock":
        label = str(raw).strip().strip('"')
        parts = label.split(".")
        _require(len(parts) == 4 and all(part.isdigit() for part in parts), "unrecognized HOI4 save date/hour label")
        year, month, day, hour = map(int, parts)
        try:
            source_date = date(year, month, day).isoformat()
        except Exception as exc:
            raise SaveStateFoundationError("invalid HOI4 source date") from exc
        return cls(source_date=source_date, source_hour=hour, raw_label=label,
                   epoch_diagnostics=None if epoch_diagnostics is None else deepcopy(dict(epoch_diagnostics)))

    @classmethod
    def from_legacy_schema1(cls, source_date: str, source_hour: int) -> "Hoi4SerializedClock":
        """Explicit adapter for frozen v0.87 schema-1 artifacts.

        Historical artifacts did not retain a raw label or clock schema.  The
        adapter is intentionally limited to hours 1..23 actually representable
        without ambiguity under both the historical convention and v0.88 mode.
        """
        try:
            parsed = date.fromisoformat(str(source_date))
        except Exception as exc:
            raise SaveStateFoundationError("invalid legacy schema-1 date") from exc
        _require(1 <= int(source_hour) <= 23, "legacy schema-1 clock cannot unambiguously adapt this hour")
        label = f"{parsed.year}.{parsed.month}.{parsed.day}.{int(source_hour)}"
        return cls(source_date=parsed.isoformat(), source_hour=int(source_hour), raw_label=label,
                   epoch_diagnostics={"adapter": LEGACY_CLOCK_ADAPTER, "evidence_status": "LEGACY_RECONSTRUCTED_LABEL"})

    @property
    def source_date_value(self) -> date:
        return date.fromisoformat(self.source_date)

    @property
    def normalized_datetime(self) -> datetime:
        return datetime.combine(self.source_date_value, time(hour=self.source_hour - 1))

    @property
    def normalized_timestamp(self) -> str:
        return self.normalized_datetime.isoformat()

    @property
    def serial_hour(self) -> int:
        return self.source_date_value.toordinal() * 24 + (self.source_hour - 1)

    @property
    def fingerprint(self) -> str:
        return "hoi4clock-" + _digest(self.to_dict(include_fingerprint=False))[:24]

    def elapsed_hours_to(self, child: "Hoi4SerializedClock") -> int:
        _require(self.schema_version == child.schema_version and self.version == child.version and self.mode == child.mode,
                 "mixed clock schema/version/mode")
        delta = child.serial_hour - self.serial_hour
        _require(delta > 0, "observation chronology must advance by at least one serialized hour")
        return delta

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version, "version": self.version, "mode": self.mode,
            "raw_label": self.raw_label, "source_date": self.source_date, "source_hour": self.source_hour,
            "normalized_timestamp": self.normalized_timestamp, "serial_hour": self.serial_hour,
        }
        if self.epoch_diagnostics is not None:
            out["epoch_diagnostics"] = deepcopy(dict(self.epoch_diagnostics))
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "Hoi4SerializedClock":
        _require(int(raw.get("schema_version", -1)) == CLOCK_SCHEMA, "unsupported HOI4 clock schema")
        clock = cls(source_date=str(raw["source_date"]), source_hour=int(raw["source_hour"]), raw_label=str(raw["raw_label"]),
                    schema_version=int(raw["schema_version"]), version=str(raw.get("version", "")), mode=str(raw.get("mode", "")),
                    epoch_diagnostics=None if raw.get("epoch_diagnostics") is None else deepcopy(dict(raw["epoch_diagnostics"])))
        _require(raw.get("normalized_timestamp") in (None, clock.normalized_timestamp), "HOI4 clock normalized timestamp mismatch")
        _require(raw.get("serial_hour") in (None, clock.serial_hour), "HOI4 clock serial-hour mismatch")
        _require(raw.get("fingerprint") in (None, clock.fingerprint), "HOI4 clock fingerprint mismatch")
        return clock


@dataclass(frozen=True, slots=True)
class XpObservation:
    field: str
    presence: str
    value: float | None
    schema_version: int = XP_OBSERVATION_SCHEMA

    def __post_init__(self) -> None:
        _require(self.presence in XP_PRESENCE_STATES, "invalid XP observation presence state")
        if self.presence == ABSENT:
            _require(self.value is None, "ABSENT XP observation must not carry a value")
        elif self.presence == PRESENT_ZERO:
            _require(self.value is not None and float(self.value) == 0.0, "PRESENT_ZERO XP observation must equal zero")
        else:
            _require(self.value is not None and float(self.value) != 0.0, "PRESENT_NONZERO XP observation must be nonzero")

    @classmethod
    def from_value(cls, field: str, value: Any) -> "XpObservation":
        if value is None:
            return cls(field=field, presence=ABSENT, value=None)
        number = float(value)
        return cls(field=field, presence=PRESENT_ZERO if number == 0.0 else PRESENT_NONZERO, value=number)

    def to_dict(self) -> dict[str, Any]:
        return {"schema_version": self.schema_version, "field": self.field, "presence": self.presence, "value": self.value}

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "XpObservation":
        _require(int(raw.get("schema_version", -1)) == XP_OBSERVATION_SCHEMA, "unsupported XP observation schema")
        return cls(field=str(raw["field"]), presence=str(raw["presence"]), value=None if raw.get("value") is None else float(raw["value"]))


def xp_observations_from_state(observed_state: Mapping[str, Any]) -> tuple[XpObservation, ...]:
    xp = dict(observed_state.get("experience", {}))
    keys = ("army_daily_training", "navy_daily", "air_daily")
    return tuple(XpObservation.from_value(key, xp.get(key)) for key in keys)


@dataclass(frozen=True, slots=True)
class FoundationImportReceipt:
    """v0.88 clock/presence envelope around an immutable v0.87 receipt artifact."""
    legacy_receipt: Mapping[str, Any]
    clock: Hoi4SerializedClock
    xp_observations: tuple[XpObservation, ...]
    schema_version: int = IMPORT_ENVELOPE_SCHEMA
    version: str = FOUNDATION_VERSION
    status: str = FOUNDATION_STATUS

    def __post_init__(self) -> None:
        _require(int(self.legacy_receipt.get("schema_version", -1)) == 1, "foundation import requires frozen schema-1 receipt")
        _require(str(self.legacy_receipt.get("save_date")) == self.clock.source_date and int(self.legacy_receipt.get("save_hour")) == self.clock.source_hour,
                 "receipt and foundation clock disagree")
        _require(len(self.xp_observations) == 3, "foundation import must preserve three daily-XP observations")

    @property
    def legacy_fingerprint(self) -> str:
        return str(self.legacy_receipt.get("fingerprint", ""))

    @property
    def fingerprint(self) -> str:
        return "foundationimport-" + _digest(self.to_dict(include_fingerprint=False))[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {"schema_version": self.schema_version, "version": self.version, "status": self.status,
               "legacy_receipt": deepcopy(dict(self.legacy_receipt)), "clock": self.clock.to_dict(),
               "xp_observations": [x.to_dict() for x in self.xp_observations]}
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "FoundationImportReceipt":
        _require(int(raw.get("schema_version", -1)) == IMPORT_ENVELOPE_SCHEMA, "unsupported foundation import schema")
        result = cls(legacy_receipt=deepcopy(dict(raw["legacy_receipt"])), clock=Hoi4SerializedClock.from_mapping(raw["clock"]),
                     xp_observations=tuple(XpObservation.from_mapping(x) for x in raw.get("xp_observations", ())),
                     version=str(raw.get("version", FOUNDATION_VERSION)), status=str(raw.get("status", FOUNDATION_STATUS)))
        _require(raw.get("fingerprint") in (None, result.fingerprint), "foundation import fingerprint mismatch")
        return result


@dataclass(frozen=True, slots=True)
class FoundationSaveRoot:
    legacy_root: Mapping[str, Any]
    import_fingerprint: str
    clock: Hoi4SerializedClock
    xp_observations: tuple[XpObservation, ...]
    observation_phase: str | None = None
    schema_version: int = ROOT_ENVELOPE_SCHEMA
    version: str = FOUNDATION_VERSION
    status: str = FOUNDATION_STATUS

    def __post_init__(self) -> None:
        _require(int(self.legacy_root.get("schema_version", -1)) == 1, "foundation root requires frozen schema-1 save root")
        _require(str(self.legacy_root.get("save_date")) == self.clock.source_date and int(self.legacy_root.get("save_hour")) == self.clock.source_hour,
                 "save root and foundation clock disagree")
        if self.observation_phase is not None:
            _require(self.observation_phase in OBSERVATION_PHASES, "invalid observation phase")

    @property
    def legacy_fingerprint(self) -> str:
        return str(self.legacy_root.get("fingerprint", ""))

    @property
    def fingerprint(self) -> str:
        return "foundationroot-" + _digest(self.to_dict(include_fingerprint=False))[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {"schema_version": self.schema_version, "version": self.version, "status": self.status,
               "legacy_root": deepcopy(dict(self.legacy_root)), "import_fingerprint": self.import_fingerprint,
               "clock": self.clock.to_dict(), "xp_observations": [x.to_dict() for x in self.xp_observations],
               "phase_semantics": "OBSERVATION_ONLY_NO_TRANSITION_EFFECT"}
        if self.observation_phase is not None:
            out["observation_phase"] = self.observation_phase
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "FoundationSaveRoot":
        _require(int(raw.get("schema_version", -1)) == ROOT_ENVELOPE_SCHEMA, "unsupported foundation root schema")
        result = cls(legacy_root=deepcopy(dict(raw["legacy_root"])), import_fingerprint=str(raw["import_fingerprint"]),
                     clock=Hoi4SerializedClock.from_mapping(raw["clock"]),
                     xp_observations=tuple(XpObservation.from_mapping(x) for x in raw.get("xp_observations", ())),
                     observation_phase=None if raw.get("observation_phase") is None else str(raw["observation_phase"]),
                     version=str(raw.get("version", FOUNDATION_VERSION)), status=str(raw.get("status", FOUNDATION_STATUS)))
        _require(raw.get("fingerprint") in (None, result.fingerprint), "foundation root fingerprint mismatch")
        return result


@dataclass(frozen=True, slots=True)
class FoundationActionHorizon:
    root_fingerprint: str
    clock_fingerprint: str
    start_serial_hour: int
    max_exact_hours: int = 1
    schema_version: int = HORIZON_SCHEMA
    mode: str = "EXTERNALLY_VALIDATED_ONE_HOUR_ONLY"

    def __post_init__(self) -> None:
        _require(self.max_exact_hours == 1, "v0.88 exact horizon must remain one hour")

    @property
    def end_serial_hour(self) -> int:
        return self.start_serial_hour + self.max_exact_hours

    def to_dict(self) -> dict[str, Any]:
        return {"schema_version": self.schema_version, "mode": self.mode, "root_fingerprint": self.root_fingerprint,
                "clock_fingerprint": self.clock_fingerprint, "start_serial_hour": self.start_serial_hour,
                "max_exact_hours": self.max_exact_hours, "end_serial_hour": self.end_serial_hour}


@dataclass(frozen=True, slots=True)
class FoundationSliceState:
    legacy_slice: Mapping[str, Any]
    foundation_root_fingerprint: str
    start_clock: Hoi4SerializedClock
    current_serial_hour: int
    horizon: FoundationActionHorizon
    schema_version: int = SLICE_ENVELOPE_SCHEMA
    version: str = FOUNDATION_VERSION
    status: str = FOUNDATION_STATUS

    def __post_init__(self) -> None:
        _require(int(self.legacy_slice.get("schema_version", -1)) == 1, "foundation slice requires frozen schema-1 slice")
        _require(self.horizon.root_fingerprint == self.foundation_root_fingerprint, "slice horizon/root mismatch")
        _require(self.horizon.clock_fingerprint == self.start_clock.fingerprint, "slice horizon/clock mismatch")
        _require(self.start_clock.serial_hour <= self.current_serial_hour <= self.horizon.end_serial_hour,
                 "slice serial hour lies outside exact horizon")
        _require("T24:" not in str(self.legacy_slice.get("start_timestamp", "")) and "T24:" not in str(self.legacy_slice.get("current_timestamp", "")),
                 "slice contains invalid conventional T24 timestamp")

    @property
    def fingerprint(self) -> str:
        return "foundationslice-" + _digest(self.to_dict(include_fingerprint=False))[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {"schema_version": self.schema_version, "version": self.version, "status": self.status,
               "legacy_slice": deepcopy(dict(self.legacy_slice)), "foundation_root_fingerprint": self.foundation_root_fingerprint,
               "start_clock": self.start_clock.to_dict(), "current_serial_hour": self.current_serial_hour,
               "horizon": self.horizon.to_dict()}
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "FoundationSliceState":
        _require(int(raw.get("schema_version", -1)) == SLICE_ENVELOPE_SCHEMA, "unsupported foundation slice schema")
        horizon_raw = dict(raw["horizon"])
        _require(int(horizon_raw.get("schema_version", -1)) == HORIZON_SCHEMA, "unsupported horizon schema")
        horizon = FoundationActionHorizon(root_fingerprint=str(horizon_raw["root_fingerprint"]),
                                          clock_fingerprint=str(horizon_raw["clock_fingerprint"]),
                                          start_serial_hour=int(horizon_raw["start_serial_hour"]),
                                          max_exact_hours=int(horizon_raw["max_exact_hours"]),
                                          mode=str(horizon_raw.get("mode", "EXTERNALLY_VALIDATED_ONE_HOUR_ONLY")))
        result = cls(legacy_slice=deepcopy(dict(raw["legacy_slice"])), foundation_root_fingerprint=str(raw["foundation_root_fingerprint"]),
                     start_clock=Hoi4SerializedClock.from_mapping(raw["start_clock"]), current_serial_hour=int(raw["current_serial_hour"]),
                     horizon=horizon, version=str(raw.get("version", FOUNDATION_VERSION)), status=str(raw.get("status", FOUNDATION_STATUS)))
        _require(raw.get("fingerprint") in (None, result.fingerprint), "foundation slice fingerprint mismatch")
        return result


@dataclass(frozen=True, slots=True)
class SaveObservationMetadata:
    receipt_fingerprint: str
    campaign_fingerprint: str
    country_tag: str
    clock: Hoi4SerializedClock
    source_melted_sha256: str | None = None
    session: int | None = None
    observation_phase: str | None = None
    epoch_diagnostics: Mapping[str, Any] | None = None
    schema_version: int = FOUNDATION_SCHEMA
    version: str = FOUNDATION_VERSION
    status: str = FOUNDATION_STATUS
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        _require(bool(re.fullmatch(r"ironmansaveimport-[0-9a-f]{24}", self.receipt_fingerprint)), "invalid receipt fingerprint")
        _require(bool(re.fullmatch(r"campaign-[0-9a-f]{24}", self.campaign_fingerprint)), "invalid campaign fingerprint")
        _require(len(self.country_tag) == 3 and self.country_tag == self.country_tag.upper(), "invalid observation country")
        if self.source_melted_sha256 is not None:
            _hex64(self.source_melted_sha256, "observation melt")
        if self.session is not None:
            _require(int(self.session) >= 0, "observation session must be nonnegative")
        if self.observation_phase is not None:
            _require(self.observation_phase in OBSERVATION_PHASES, "invalid observation phase")
        if self.epoch_diagnostics is not None:
            _require(isinstance(self.epoch_diagnostics, Mapping), "observation epoch diagnostics must be a mapping")

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = "saveobservation-" + _digest(self.to_dict(include_fingerprint=False))[:24]
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {"schema_version": self.schema_version, "version": self.version, "status": self.status,
               "receipt_fingerprint": self.receipt_fingerprint, "campaign_fingerprint": self.campaign_fingerprint,
               "country_tag": self.country_tag, "clock": self.clock.to_dict(),
               "phase_semantics": "OBSERVATION_ONLY_NO_TRANSITION_EFFECT"}
        if self.source_melted_sha256 is not None: out["source_melted_sha256"] = self.source_melted_sha256
        if self.session is not None: out["session"] = int(self.session)
        if self.observation_phase is not None: out["observation_phase"] = self.observation_phase
        if self.epoch_diagnostics is not None: out["epoch_diagnostics"] = deepcopy(dict(self.epoch_diagnostics))
        if include_fingerprint: out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "SaveObservationMetadata":
        _require(int(raw.get("schema_version", -1)) == FOUNDATION_SCHEMA, "unsupported observation metadata schema")
        result = cls(receipt_fingerprint=str(raw["receipt_fingerprint"]), campaign_fingerprint=str(raw["campaign_fingerprint"]),
                     country_tag=str(raw["country_tag"]), clock=Hoi4SerializedClock.from_mapping(raw["clock"]),
                     source_melted_sha256=None if raw.get("source_melted_sha256") is None else str(raw["source_melted_sha256"]),
                     session=None if raw.get("session") is None else int(raw["session"]),
                     observation_phase=None if raw.get("observation_phase") is None else str(raw["observation_phase"]),
                     epoch_diagnostics=None if raw.get("epoch_diagnostics") is None else deepcopy(dict(raw["epoch_diagnostics"])),
                     version=str(raw.get("version", FOUNDATION_VERSION)), status=str(raw.get("status", FOUNDATION_STATUS)))
        _require(raw.get("fingerprint") in (None, result.fingerprint), "observation metadata fingerprint mismatch")
        return result


def validate_observation_successor(parent: SaveObservationMetadata, child: SaveObservationMetadata, *, require_session_increase: bool = False) -> dict[str, Any]:
    _require(parent.campaign_fingerprint == child.campaign_fingerprint, "observation campaign identity changed")
    _require(parent.country_tag == child.country_tag, "observation player country changed")
    elapsed = parent.clock.elapsed_hours_to(child.clock)
    if require_session_increase and parent.session is not None and child.session is not None:
        _require(child.session > parent.session, "observation session did not increase")
    return {"status": "SAME_CAMPAIGN_CHRONOLOGY_EXACT", "campaign_fingerprint": parent.campaign_fingerprint,
            "elapsed_hours": elapsed, "parent_serial_hour": parent.clock.serial_hour, "child_serial_hour": child.clock.serial_hour,
            "parent_timestamp": parent.clock.normalized_timestamp, "child_timestamp": child.clock.normalized_timestamp,
            "session_increased": None if parent.session is None or child.session is None else child.session > parent.session}


__all__ = [name for name in globals() if name.isupper()] + [
    "SaveStateFoundationError", "Hoi4SerializedClock", "XpObservation", "xp_observations_from_state",
    "FoundationImportReceipt", "FoundationSaveRoot", "FoundationActionHorizon", "FoundationSliceState",
    "SaveObservationMetadata", "validate_observation_successor",
]
