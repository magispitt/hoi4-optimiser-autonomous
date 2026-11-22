from __future__ import annotations

"""Source-bound operational air-wing formation and deployment readiness.

This owner deliberately stops before mission simulation, automatic reinforcement,
and pilot-exercise arithmetic.  It owns only the exact state needed to prove that
finished aircraft and service manpower were allocated once to an accessible base,
that base capacity was respected, and that the source-defined deployment delay has
elapsed.  Air Designer remains the authority for the immutable aircraft model,
Macro/Force remain the authorities for stock and manpower, and Air Combat remains
the authority for mission results.
"""

from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from hashlib import sha256
import json
import math
from typing import Any, Iterable, Mapping, Sequence

from .checkpoint_conditioned_replan import CheckpointReplanAction
from .finished_models import FinishedProductionModel
from .force_ledger import ForceLedgerContinuation
from .model import canonical_json, parse_date


OPERATIONAL_AIR_OWNER_SCHEMA = 1
OPERATIONAL_AIR_ACTION_SCHEMA = 1
OPERATIONAL_AIR_VERSION = "0.1.0"
OPERATIONAL_AIR_STATUS = "SOURCE_BACKED_OPERATIONAL_AIR_DEPLOYMENT_OWNER"
OPERATIONAL_AIR_BOUNDARY = (
    "EXACT owner identity, finished-model binding, stock/manpower reservation, base occupancy, "
    "and dated deployment transition; BOUNDED formation counts and at-or-under-capacity policy; "
    "automatic reinforcement, model switching, transfer, mission efficiency, combat, pilot-exercise "
    "attrition and exercise-XP prediction are unsupported and fail closed"
)


class OperationalAirReadinessError(ValueError):
    pass


def _require(condition: Any, message: str) -> None:
    if not condition:
        raise OperationalAirReadinessError(message)


def _digest(value: Any) -> str:
    return sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _finite(value: Any, field_name: str, *, nonnegative: bool = True) -> float:
    _require(type(value) in (int, float), f"{field_name} must be numeric")
    out = float(value)
    _require(math.isfinite(out), f"{field_name} must be finite")
    if nonnegative:
        _require(out >= 0, f"{field_name} must be nonnegative")
    return out


def _canonical_tag(value: Any, field_name: str) -> str:
    out = str(value)
    _require(len(out) == 3 and out == out.upper(), f"{field_name} must be a canonical country tag")
    return out


def _base_row(raw: Mapping[str, Any], *, capacity_multiplier: int) -> dict[str, Any]:
    row = deepcopy(dict(raw))
    required = {
        "base_id", "state_id", "owner_tag", "controller_tag", "level", "capacity",
        "starting_occupied_aircraft", "access_status", "source_path", "source_sha256",
    }
    _require(set(row) == required, "airbase has unknown or missing fields")
    row["base_id"] = str(row["base_id"])
    _require(bool(row["base_id"]), "airbase base_id is required")
    row["state_id"] = int(row["state_id"])
    row["owner_tag"] = _canonical_tag(row["owner_tag"], "airbase owner_tag")
    row["controller_tag"] = _canonical_tag(row["controller_tag"], "airbase controller_tag")
    row["level"] = int(row["level"])
    row["capacity"] = int(row["capacity"])
    row["starting_occupied_aircraft"] = int(row["starting_occupied_aircraft"])
    _require(row["level"] > 0, "airbase level must be positive")
    _require(row["capacity"] == row["level"] * capacity_multiplier,
             "airbase capacity differs from source level multiplier")
    _require(0 <= row["starting_occupied_aircraft"] <= row["capacity"],
             "starting airbase occupancy is outside capacity")
    _require(row["access_status"] == "owned_and_controlled",
             "only owned-and-controlled source airbases are supported")
    _require(bool(str(row["source_path"])) and len(str(row["source_sha256"])) == 64,
             "airbase source provenance is incomplete")
    row["source_path"] = str(row["source_path"])
    row["source_sha256"] = str(row["source_sha256"])
    return row


def _model_payload(raw: Mapping[str, Any]) -> tuple[FinishedProductionModel, dict[str, Any]]:
    payload = deepcopy(dict(raw))
    model = FinishedProductionModel.from_mapping(payload)
    body = model.to_dict()
    _require(body["domain"] == "air", "operational air requires an Air Designer finished model")
    return model, body


def _aircraft_manpower(model: Mapping[str, Any]) -> float:
    try:
        value = model["owner_evidence"]["result"]["stats"]["manpower"]
    except Exception as exc:
        raise OperationalAirReadinessError(
            "finished aircraft lacks source-backed per-aircraft service manpower"
        ) from exc
    return _finite(value, "aircraft manpower")


@dataclass(frozen=True, slots=True)
class OperationalAirOwnerState:
    country_tag: str
    as_of_date: str
    source_set_sha256: str
    deployment_days: int
    airbase_capacity_multiplier: int
    airbases: tuple[Mapping[str, Any], ...]
    wings: tuple[Mapping[str, Any], ...] = ()
    transactions: tuple[Mapping[str, Any], ...] = ()
    schema_version: int = OPERATIONAL_AIR_OWNER_SCHEMA
    version: str = OPERATIONAL_AIR_VERSION
    status: str = OPERATIONAL_AIR_STATUS
    boundary: str = OPERATIONAL_AIR_BOUNDARY
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "country_tag", _canonical_tag(self.country_tag, "country_tag"))
        object.__setattr__(self, "as_of_date", parse_date(self.as_of_date).isoformat())
        _require(len(self.source_set_sha256) == 64, "source_set_sha256 must be a SHA-256")
        _require(type(self.deployment_days) is int and self.deployment_days >= 0,
                 "deployment_days must be a nonnegative integer")
        _require(type(self.airbase_capacity_multiplier) is int and self.airbase_capacity_multiplier > 0,
                 "airbase capacity multiplier must be positive")
        bases = tuple(sorted(
            (_base_row(x, capacity_multiplier=self.airbase_capacity_multiplier) for x in self.airbases),
            key=lambda x: x["base_id"],
        ))
        _require(len({x["base_id"] for x in bases}) == len(bases), "airbase IDs must be unique")
        for base in bases:
            _require(base["owner_tag"] == self.country_tag and base["controller_tag"] == self.country_tag,
                     "airbase country differs from operational owner")
        object.__setattr__(self, "airbases", bases)

        base_by_id = {x["base_id"]: x for x in bases}
        seen_wings: set[str] = set()
        occupied: dict[str, int] = {x["base_id"]: int(x["starting_occupied_aircraft"]) for x in bases}
        wings: list[dict[str, Any]] = []
        now = parse_date(self.as_of_date)
        for index, raw in enumerate(self.wings):
            wing = deepcopy(dict(raw))
            required = {
                "wing_id", "formation_action_id", "model_id", "finished_model_fingerprint",
                "finished_model", "mission_role", "sub_unit", "aircraft_count", "target_size",
                "manpower_per_aircraft", "service_manpower", "airbase_id", "formation_date",
                "ready_date", "lifecycle_status", "training_status", "reinforcement_policy",
                "wing_size_source_path", "wing_size_source_sha256",
            }
            _require(set(wing) == required, f"wing[{index}] has unknown or missing fields")
            wing_id = str(wing["wing_id"])
            _require(bool(wing_id) and wing_id not in seen_wings, "wing IDs must be nonempty and unique")
            seen_wings.add(wing_id)
            model, model_raw = _model_payload(wing["finished_model"])
            _require(str(wing["model_id"]) == model.model_id, "wing model identity changed")
            _require(str(wing["finished_model_fingerprint"]) == model.fingerprint,
                     "wing finished-model fingerprint changed")
            role = str(wing["mission_role"])
            _require(role in model_raw["roles"], "wing mission is unsupported by its aircraft model")
            count = int(wing["aircraft_count"]); target = int(wing["target_size"])
            _require(0 < count <= target <= 1000, "wing aircraft/target count is invalid")
            manpower = _aircraft_manpower(model_raw)
            _require(_finite(wing["manpower_per_aircraft"], "wing manpower per aircraft") == manpower,
                     "wing service-manpower rate differs from immutable aircraft model")
            _require(_finite(wing["service_manpower"], "wing service manpower") == manpower * count,
                     "wing service manpower differs from aircraft count")
            base_id = str(wing["airbase_id"])
            _require(base_id in base_by_id, "wing references an unknown airbase")
            formation = parse_date(wing["formation_date"])
            ready = parse_date(wing["ready_date"])
            _require(ready == formation + timedelta(days=self.deployment_days),
                     "wing ready date differs from source deployment delay")
            expected = "deploying" if now < ready else "operational_untrained"
            _require(str(wing["lifecycle_status"]) == expected,
                     "wing lifecycle status is inconsistent with owner date")
            _require(str(wing["training_status"]) == "not_started",
                     "exercise continuation requires explicit observed outcomes and is unsupported")
            _require(str(wing["reinforcement_policy"]) == "same_model_only_no_automatic_reinforcement",
                     "automatic reinforcement or model switching is unsupported")
            _require(bool(str(wing["wing_size_source_path"])) and len(str(wing["wing_size_source_sha256"])) == 64,
                     "wing-size source provenance is incomplete")
            wing.update({
                "wing_id": wing_id, "formation_action_id": str(wing["formation_action_id"]),
                "model_id": model.model_id, "finished_model_fingerprint": model.fingerprint,
                "finished_model": model_raw, "mission_role": role, "sub_unit": str(wing["sub_unit"]),
                "aircraft_count": count, "target_size": target,
                "manpower_per_aircraft": manpower, "service_manpower": manpower * count,
                "airbase_id": base_id, "formation_date": formation.isoformat(),
                "ready_date": ready.isoformat(), "lifecycle_status": expected,
                "wing_size_source_path": str(wing["wing_size_source_path"]),
                "wing_size_source_sha256": str(wing["wing_size_source_sha256"]),
            })
            occupied[base_id] += count
            wings.append(wing)
        for base_id, count in occupied.items():
            _require(count <= int(base_by_id[base_id]["capacity"]),
                     "represented airbase occupancy exceeds source capacity")
        object.__setattr__(self, "wings", tuple(sorted(wings, key=lambda x: x["wing_id"])))

        transactions = tuple(deepcopy(dict(x)) for x in self.transactions)
        ids = [str(x.get("action_id", "")) for x in transactions]
        _require(all(ids) and len(ids) == len(set(ids)), "operational-air transaction IDs must be unique")
        _require({x["formation_action_id"] for x in wings}.issubset(set(ids)),
                 "wing lacks its formation transaction")
        object.__setattr__(self, "transactions", transactions)

    @classmethod
    def initial(
        cls, *, country_tag: str, as_of_date: str | date, source_set_sha256: str,
        deployment_days: int, airbase_capacity_multiplier: int,
        airbases: Sequence[Mapping[str, Any]],
    ) -> "OperationalAirOwnerState":
        return cls(
            country_tag=country_tag, as_of_date=str(as_of_date),
            source_set_sha256=source_set_sha256, deployment_days=deployment_days,
            airbase_capacity_multiplier=airbase_capacity_multiplier,
            airbases=tuple(deepcopy(dict(x)) for x in airbases),
        )

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = "operationalairowner-" + _digest(self.to_dict(include_fingerprint=False))[:24]
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    @property
    def operational_ready_wing_ids(self) -> tuple[str, ...]:
        return tuple(x["wing_id"] for x in self.wings if x["lifecycle_status"] == "operational_untrained")

    def advance_to(self, target_date: str | date) -> "OperationalAirOwnerState":
        target = parse_date(target_date)
        current = parse_date(self.as_of_date)
        _require(target >= current, "operational-air owner cannot run backwards")
        if target == current:
            return self
        _require(all(x["training_status"] == "not_started" for x in self.wings),
                 "pilot exercises require observed losses/XP before dated continuation")
        changed = []
        for wing in self.wings:
            row = deepcopy(dict(wing))
            row["lifecycle_status"] = (
                "operational_untrained" if target >= parse_date(row["ready_date"]) else "deploying"
            )
            changed.append(row)
        return replace(self, as_of_date=target.isoformat(), wings=tuple(changed))

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version, "version": self.version,
            "status": self.status, "boundary": self.boundary,
            "country_tag": self.country_tag, "as_of_date": self.as_of_date,
            "source_set_sha256": self.source_set_sha256,
            "deployment_days": self.deployment_days,
            "airbase_capacity_multiplier": self.airbase_capacity_multiplier,
            "airbases": [deepcopy(dict(x)) for x in self.airbases],
            "wings": [deepcopy(dict(x)) for x in self.wings],
            "transactions": [deepcopy(dict(x)) for x in self.transactions],
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "OperationalAirOwnerState":
        _require(int(raw.get("schema_version", -1)) == OPERATIONAL_AIR_OWNER_SCHEMA,
                 "unsupported operational-air owner schema")
        owner = cls(
            country_tag=str(raw["country_tag"]), as_of_date=str(raw["as_of_date"]),
            source_set_sha256=str(raw["source_set_sha256"]),
            deployment_days=int(raw["deployment_days"]),
            airbase_capacity_multiplier=int(raw["airbase_capacity_multiplier"]),
            airbases=tuple(deepcopy(dict(x)) for x in raw.get("airbases", ()) or ()),
            wings=tuple(deepcopy(dict(x)) for x in raw.get("wings", ()) or ()),
            transactions=tuple(deepcopy(dict(x)) for x in raw.get("transactions", ()) or ()),
            version=str(raw.get("version", OPERATIONAL_AIR_VERSION)),
            status=str(raw.get("status", OPERATIONAL_AIR_STATUS)),
            boundary=str(raw.get("boundary", OPERATIONAL_AIR_BOUNDARY)),
        )
        claimed = raw.get("fingerprint")
        _require(claimed is None or str(claimed) == owner.fingerprint,
                 "operational-air owner fingerprint mismatch")
        return owner


@dataclass(frozen=True, slots=True)
class AirWingFormationAction:
    action_id: str
    decision_date: str
    source_playalong_owner_fingerprint: str
    source_operational_air_owner_fingerprint: str
    source_force_continuation_fingerprint: str
    finished_model: Mapping[str, Any]
    mission_role: str
    sub_unit: str
    aircraft_count: int
    target_size: int
    airbase_id: str
    manpower_per_aircraft: float
    stock_before: float
    free_manpower_before: float
    ready_date: str
    wing_size_source_path: str
    wing_size_source_sha256: str
    schema_version: int = OPERATIONAL_AIR_ACTION_SCHEMA
    version: str = OPERATIONAL_AIR_VERSION
    status: str = "BOUNDED_SOURCE_LEGAL_AIR_WING_FORMATION_ACTION"
    boundary: str = OPERATIONAL_AIR_BOUNDARY
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        _require(bool(self.action_id), "air-wing action_id is required")
        decision = parse_date(self.decision_date)
        object.__setattr__(self, "decision_date", decision.isoformat())
        _require(bool(self.source_playalong_owner_fingerprint), "source checkpoint fingerprint is required")
        _require(bool(self.source_operational_air_owner_fingerprint), "source air-owner fingerprint is required")
        _require(bool(self.source_force_continuation_fingerprint), "source Force fingerprint is required")
        model, model_raw = _model_payload(self.finished_model)
        object.__setattr__(self, "finished_model", model_raw)
        _require(self.mission_role in model_raw["roles"], "air-wing role is unsupported by model")
        _require(type(self.aircraft_count) is int and type(self.target_size) is int,
                 "aircraft and target counts must be integers")
        _require(0 < self.aircraft_count <= self.target_size <= 1000,
                 "aircraft and target counts are invalid")
        mp = _aircraft_manpower(model_raw)
        _require(_finite(self.manpower_per_aircraft, "action manpower per aircraft") == mp,
                 "action manpower rate differs from finished model")
        _require(_finite(self.stock_before, "action stock before") >= self.aircraft_count,
                 "formation action exceeds bound aircraft stock")
        _require(_finite(self.free_manpower_before, "action free manpower before") >= mp * self.aircraft_count,
                 "formation action exceeds bound free manpower")
        _require(parse_date(self.ready_date) >= decision, "ready date precedes decision")
        _require(bool(self.sub_unit), "air-wing sub_unit is required")
        _require(bool(self.airbase_id), "air-wing airbase_id is required")
        _require(bool(self.wing_size_source_path) and len(self.wing_size_source_sha256) == 64,
                 "wing-size source provenance is incomplete")

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = "airwingformation-" + _digest(self.to_dict(include_fingerprint=False))[:24]
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    @property
    def model(self) -> FinishedProductionModel:
        return FinishedProductionModel.from_mapping(self.finished_model)

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version, "version": self.version,
            "status": self.status, "boundary": self.boundary,
            "action_id": self.action_id, "decision_date": self.decision_date,
            "source_playalong_owner_fingerprint": self.source_playalong_owner_fingerprint,
            "source_operational_air_owner_fingerprint": self.source_operational_air_owner_fingerprint,
            "source_force_continuation_fingerprint": self.source_force_continuation_fingerprint,
            "finished_model": deepcopy(dict(self.finished_model)),
            "mission_role": self.mission_role, "sub_unit": self.sub_unit,
            "aircraft_count": self.aircraft_count, "target_size": self.target_size,
            "airbase_id": self.airbase_id,
            "manpower_per_aircraft": self.manpower_per_aircraft,
            "stock_before": self.stock_before, "free_manpower_before": self.free_manpower_before,
            "ready_date": self.ready_date,
            "wing_size_source_path": self.wing_size_source_path,
            "wing_size_source_sha256": self.wing_size_source_sha256,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "AirWingFormationAction":
        _require(int(raw.get("schema_version", -1)) == OPERATIONAL_AIR_ACTION_SCHEMA,
                 "unsupported air-wing formation action schema")
        action = cls(
            action_id=str(raw["action_id"]), decision_date=str(raw["decision_date"]),
            source_playalong_owner_fingerprint=str(raw["source_playalong_owner_fingerprint"]),
            source_operational_air_owner_fingerprint=str(raw["source_operational_air_owner_fingerprint"]),
            source_force_continuation_fingerprint=str(raw["source_force_continuation_fingerprint"]),
            finished_model=deepcopy(dict(raw["finished_model"])),
            mission_role=str(raw["mission_role"]), sub_unit=str(raw["sub_unit"]),
            aircraft_count=int(raw["aircraft_count"]), target_size=int(raw["target_size"]),
            airbase_id=str(raw["airbase_id"]),
            manpower_per_aircraft=float(raw["manpower_per_aircraft"]),
            stock_before=float(raw["stock_before"]),
            free_manpower_before=float(raw["free_manpower_before"]),
            ready_date=str(raw["ready_date"]),
            wing_size_source_path=str(raw["wing_size_source_path"]),
            wing_size_source_sha256=str(raw["wing_size_source_sha256"]),
            version=str(raw.get("version", OPERATIONAL_AIR_VERSION)),
            status=str(raw.get("status", "BOUNDED_SOURCE_LEGAL_AIR_WING_FORMATION_ACTION")),
            boundary=str(raw.get("boundary", OPERATIONAL_AIR_BOUNDARY)),
        )
        claimed = raw.get("fingerprint")
        _require(claimed is None or str(claimed) == action.fingerprint,
                 "air-wing formation action fingerprint mismatch")
        return action

    def to_checkpoint_action(self) -> CheckpointReplanAction:
        return CheckpointReplanAction(
            "operational_air", "operational_air:" + self.fingerprint,
            {"operational_air_action_schema": OPERATIONAL_AIR_ACTION_SCHEMA,
             "action": self.to_dict()},
            "Air Designer finished model + Macro/Force owner + source airbase/unit/define evidence",
            OPERATIONAL_AIR_BOUNDARY,
        )


def build_air_wing_formation_action(
    owner_state: Any, *, finished_model: Mapping[str, Any] | FinishedProductionModel,
    mission_role: str, sub_unit: str, aircraft_count: int, target_size: int,
    airbase_id: str, wing_size_source_path: str, wing_size_source_sha256: str,
    action_label: str,
) -> AirWingFormationAction:
    raw_air = getattr(owner_state, "operational_air_owner", None)
    _require(isinstance(raw_air, Mapping), "checkpoint is missing the operational-air owner")
    air = OperationalAirOwnerState.from_mapping(raw_air)
    _require(air.as_of_date == str(owner_state.checkpoint_date),
             "operational-air owner is not anchored to the checkpoint")
    model = finished_model if isinstance(finished_model, FinishedProductionModel) else FinishedProductionModel.from_mapping(finished_model)
    model_raw = model.to_dict()
    manpower = _aircraft_manpower(model_raw)
    force = ForceLedgerContinuation.from_mapping(owner_state.force_continuation)
    stock = dict(force.stockpile)
    stock_before = float(stock.get(model.model_id, 0.0))
    base = next((x for x in air.airbases if x["base_id"] == airbase_id), None)
    _require(base is not None, "formation airbase is absent from operational owner")
    occupied = int(base["starting_occupied_aircraft"]) + sum(
        int(x["aircraft_count"]) for x in air.wings if x["airbase_id"] == airbase_id
    )
    _require(occupied + aircraft_count <= int(base["capacity"]),
             "formation exceeds the bounded at-or-under-capacity policy")
    _require(stock_before >= aircraft_count, "formation exceeds exact aircraft stock")
    _require(force.free_manpower >= manpower * aircraft_count,
             "formation exceeds exact free service manpower")
    ready = parse_date(owner_state.checkpoint_date) + timedelta(days=air.deployment_days)
    identity = {
        "label": str(action_label), "date": str(owner_state.checkpoint_date),
        "owner": owner_state.fingerprint, "air_owner": air.fingerprint,
        "force": force.to_dict().get("fingerprint"), "model": model.fingerprint,
        "role": mission_role, "sub_unit": sub_unit, "count": aircraft_count,
        "target": target_size, "base": airbase_id,
    }
    return AirWingFormationAction(
        action_id="campaign-air-wing-" + _digest(identity)[:24],
        decision_date=str(owner_state.checkpoint_date),
        source_playalong_owner_fingerprint=str(owner_state.fingerprint),
        source_operational_air_owner_fingerprint=air.fingerprint,
        source_force_continuation_fingerprint=str(force.to_dict().get("fingerprint")),
        finished_model=model_raw, mission_role=str(mission_role), sub_unit=str(sub_unit),
        aircraft_count=int(aircraft_count), target_size=int(target_size), airbase_id=str(airbase_id),
        manpower_per_aircraft=manpower, stock_before=stock_before,
        free_manpower_before=float(force.free_manpower), ready_date=ready.isoformat(),
        wing_size_source_path=str(wing_size_source_path),
        wing_size_source_sha256=str(wing_size_source_sha256),
    )


def apply_operational_air_to_owner_state(owner_state: Any, raw_action: Any) -> Any:
    if isinstance(raw_action, CheckpointReplanAction):
        _require(raw_action.axis == "operational_air", "operational-air action uses the wrong axis")
        _require(raw_action.payload.get("operational_air_action_schema") == OPERATIONAL_AIR_ACTION_SCHEMA,
                 "unsupported operational-air checkpoint payload")
        raw_action = raw_action.payload.get("action")
    action = raw_action if isinstance(raw_action, AirWingFormationAction) else AirWingFormationAction.from_mapping(raw_action)
    _require(str(owner_state.checkpoint_date) == action.decision_date,
             "air-wing formation date differs from checkpoint date")
    _require(str(owner_state.fingerprint) == action.source_playalong_owner_fingerprint,
             "air-wing formation is bound to a stale checkpoint owner")
    raw_air = getattr(owner_state, "operational_air_owner", None)
    _require(isinstance(raw_air, Mapping), "checkpoint is missing the operational-air owner")
    air = OperationalAirOwnerState.from_mapping(raw_air)
    _require(air.fingerprint == action.source_operational_air_owner_fingerprint,
             "air-wing formation is bound to a stale operational-air owner")
    _require(action.action_id not in {str(x.get("action_id")) for x in air.transactions},
             "air-wing formation action was already applied")
    force = ForceLedgerContinuation.from_mapping(owner_state.force_continuation)
    _require(force.to_dict().get("fingerprint") == action.source_force_continuation_fingerprint,
             "air-wing formation is bound to a stale Force continuation")
    model = action.model
    stock = dict(force.stockpile)
    current_stock = float(stock.get(model.model_id, 0.0))
    _require(current_stock == action.stock_before, "aircraft stock changed after action generation")
    _require(float(force.free_manpower) == action.free_manpower_before,
             "free manpower changed after action generation")
    _require(current_stock >= action.aircraft_count, "aircraft stock is insufficient")
    service_manpower = action.manpower_per_aircraft * action.aircraft_count
    _require(force.free_manpower >= service_manpower, "service manpower is insufficient")
    stock[model.model_id] = current_stock - action.aircraft_count
    if abs(stock[model.model_id]) <= 1e-12:
        stock.pop(model.model_id)
    updated_force = replace(
        force, free_manpower=float(force.free_manpower) - service_manpower,
        fielded_manpower=float(force.fielded_manpower) + service_manpower,
        stockpile=tuple(sorted((str(k), float(v)) for k, v in stock.items())),
    )
    wing = {
        "wing_id": "air-wing-" + action.fingerprint.split("-", 1)[1],
        "formation_action_id": action.action_id,
        "model_id": model.model_id,
        "finished_model_fingerprint": model.fingerprint,
        "finished_model": model.to_dict(),
        "mission_role": action.mission_role, "sub_unit": action.sub_unit,
        "aircraft_count": action.aircraft_count, "target_size": action.target_size,
        "manpower_per_aircraft": action.manpower_per_aircraft,
        "service_manpower": service_manpower, "airbase_id": action.airbase_id,
        "formation_date": action.decision_date, "ready_date": action.ready_date,
        "lifecycle_status": (
            "operational_untrained" if parse_date(air.as_of_date) >= parse_date(action.ready_date)
            else "deploying"
        ),
        "training_status": "not_started",
        "reinforcement_policy": "same_model_only_no_automatic_reinforcement",
        "wing_size_source_path": action.wing_size_source_path,
        "wing_size_source_sha256": action.wing_size_source_sha256,
    }
    transaction = {
        "action_id": action.action_id, "date": action.decision_date,
        "kind": "form_air_wing", "model_id": model.model_id,
        "aircraft_reserved": action.aircraft_count,
        "service_manpower_reserved": service_manpower,
        "airbase_id": action.airbase_id, "ready_date": action.ready_date,
    }
    updated_air = replace(air, wings=(*air.wings, wing), transactions=(*air.transactions, transaction))
    return replace(
        owner_state, force_continuation=updated_force.to_dict(),
        operational_air_owner=updated_air.to_dict(),
    )


class ExplicitAirWingFormationActionSpace:
    """Deterministic bounded operational-air action axis, including save-stock."""

    def __init__(self, actions: Sequence[CheckpointReplanAction], *, include_noop: bool = True) -> None:
        rows = tuple(sorted(actions, key=lambda x: x.option_id))
        _require(all(x.axis == "operational_air" for x in rows),
                 "operational-air action space contains a wrong-axis action")
        _require(len({x.option_id for x in rows}) == len(rows),
                 "operational-air action IDs must be unique")
        self.actions = rows
        self.include_noop = bool(include_noop)
        self.count = len(rows) + int(self.include_noop)
        _require(self.count >= 1, "operational-air action space is empty")
        self.descriptor = {
            "schema": 1, "contract": "bounded_operational_air_action_space_v1",
            "boundary": OPERATIONAL_AIR_BOUNDARY,
            "include_noop": self.include_noop,
            "action_ids": [x.option_id for x in rows], "count": self.count,
        }
        self.fingerprint = "operationalairactionspace-" + _digest(self.descriptor)[:24]

    def options(self) -> Iterable[CheckpointReplanAction | None]:
        if self.include_noop:
            yield None
        yield from self.actions


def advance_operational_air_owner(raw: Mapping[str, Any] | None, target_date: str | date) -> dict[str, Any] | None:
    if raw is None:
        return None
    return OperationalAirOwnerState.from_mapping(raw).advance_to(target_date).to_dict()


__all__ = [
    "OPERATIONAL_AIR_OWNER_SCHEMA", "OPERATIONAL_AIR_ACTION_SCHEMA",
    "OPERATIONAL_AIR_VERSION", "OPERATIONAL_AIR_STATUS", "OPERATIONAL_AIR_BOUNDARY",
    "OperationalAirReadinessError", "OperationalAirOwnerState", "AirWingFormationAction",
    "build_air_wing_formation_action", "apply_operational_air_to_owner_state",
    "ExplicitAirWingFormationActionSpace", "advance_operational_air_owner",
]
