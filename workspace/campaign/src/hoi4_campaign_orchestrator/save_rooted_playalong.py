from __future__ import annotations

"""First real save-rooted Playalong owner and bounded continuation.

The importer in :mod:`binary_save_import` remains the frozen v0.85 observed-state
receipt.  This module is a companion mapping layer: it reads the same deterministic
melt, binds every current value needed by the first supported vertical slice, and
places that material in an optional ``PlayalongOwnerState`` component.

The search below is intentionally narrow.  Its complete action universe contains
only retaining the imported orders for one represented hour.  Research,
construction, and production counters advance from save-reported rates using exact
decimal arithmetic.  Strategic, Force, manpower, and operational-air state are
carried as timestamped observations; unsupported automatic transitions are excluded
from this first slice and remain explicit.  Thus PARETO-EXACT refers to complete
enumeration of this declared BOUNDED universe, not executable parity for omitted
HOI4 systems.
"""

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal, getcontext
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any, Callable, Iterable, Mapping, Sequence

from hoi4_shared_context.clausewitz import Block, ClausewitzParser, scalar, to_python

from .binary_save_import import (
    BinarySaveImportError,
    IronmanSaveImportReceipt,
    ObservedOperationalAirOwnerState,
    StaleObservedOwnerError,
    _as_block,
    _equipment_amounts,
    _equipment_registry,
    _extract_melted,
    _finite,
    _id_value,
    _value,
)
from .playalong_owner_checkpoint import PlayalongOwnerState
from .save_state_foundation import Hoi4SerializedClock


getcontext().prec = 34

SAVE_ROOT_SCHEMA = 1
SAVE_ROOT_VERSION = "0.1.0"
SAVE_ROOT_STATUS = "OBSERVED_EXACT_REAL_SAVE_ROOTED_PLAYALONG_OWNER"
SAVE_ROOT_BOUNDARY = (
    "BYTE/DECODE/OBSERVED-EXACT v0.85 receipt binding; DERIVED-EXACT canonical "
    "owner projections; BOUNDED first slice uses save-reported constant rates; "
    "unsupported automatic future transitions remain excluded and fail closed"
)
SLICE_SCHEMA = 1
SLICE_VERSION = "0.1.0"
SLICE_STATUS = "PARETO_EXACT_BOUNDED_REAL_SAVE_ROOTED_CONTINUATION"


class SaveRootedPlayalongError(ValueError):
    pass


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _digest(value: Any) -> str:
    return sha256(_canonical(value).encode("utf-8")).hexdigest()


def _require(condition: Any, message: str) -> None:
    if not condition:
        raise SaveRootedPlayalongError(message)


def _decimal(value: Any, field_name: str) -> Decimal:
    if isinstance(value, bool):
        raise SaveRootedPlayalongError(f"{field_name} must be numeric")
    try:
        out = Decimal(str(value))
    except Exception as exc:
        raise SaveRootedPlayalongError(f"{field_name} must be numeric") from exc
    _require(out.is_finite(), f"{field_name} must be finite")
    return out


def _decimal_text(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _nested_id(value: Any, field_name: str) -> int:
    return _id_value(value, field_name)


def _nested_tagged_value(parent: Block, key: str) -> float:
    outer = _as_block(parent.getone(key), key)
    value = _as_block(outer.getone("value"), f"{key}.value")
    return _finite(_value(value, "value"), f"{key}.value.value")


def _block_records(path: Path, top_key: str, child_pattern: re.Pattern[str]) -> Iterable[tuple[str, str]]:
    """Stream direct child blocks from one large top-level save section."""
    current_top = ""
    active_key: str | None = None
    active_lines: list[str] = []
    depth = 0
    with path.open("r", encoding="utf-8", errors="strict", newline="") as handle:
        for line in handle:
            stripped = line.rstrip("\r\n")
            indent = len(stripped) - len(stripped.lstrip("\t"))
            if indent == 0:
                match = re.match(r"^([^=\s]+)=\{$", stripped)
                if match:
                    current_top = match.group(1)
            if active_key is None and current_top == top_key and indent == 1:
                match = child_pattern.fullmatch(stripped)
                if match:
                    active_key = match.group(1)
                    active_lines = [line]
                    depth = _brace_delta(line)
                    continue
            if active_key is not None:
                active_lines.append(line)
                depth += _brace_delta(line)
                if depth == 0:
                    yield active_key, "".join(active_lines)
                    active_key = None
                    active_lines = []
    _require(active_key is None, f"truncated {top_key} child block")


def _brace_delta(line: str) -> int:
    quoted = False
    escaped = False
    delta = 0
    for char in line:
        if escaped:
            escaped = False
        elif char == "\\" and quoted:
            escaped = True
        elif char == '"':
            quoted = not quoted
        elif not quoted and char == "{":
            delta += 1
        elif not quoted and char == "}":
            delta -= 1
    return delta


def _single_block(text: str, field_name: str) -> tuple[str, Block]:
    root = ClausewitzParser().parse(text)
    rows = root.assignments()
    _require(len(rows) == 1 and isinstance(rows[0].value, Block), f"{field_name} is malformed")
    return rows[0].key, rows[0].value


def _normal_equipment(block: Block | None) -> list[dict[str, Any]]:
    if block is None:
        return []
    return [dict(row) for row in _equipment_amounts(block)]


def _normal_line(raw: Any, kind: str) -> dict[str, Any]:
    line = _as_block(raw, f"{kind} line")
    result: dict[str, Any] = {
        "line_id": _nested_id(line.getone("id"), f"{kind}.id"),
        "kind": kind,
        "priority": int(_value(line, "priority", 0)),
        "amount": int(_value(line, "amount", -1)),
        "active_factories": int(_value(line, "active_factories", 0)),
        "queued_factories": int(_value(line, "queued_factories", 0)),
        "requested_factories": int(_value(line, "requested_factories", 0)),
        "produced_progress": _finite(_value(line, "produced", 0.0), f"{kind}.produced"),
        "speed": _finite(_value(line, "speed", 0.0), f"{kind}.speed"),
        "cost": _finite(_value(line, "cost"), f"{kind}.cost"),
        "equipment_id": _nested_id(line.getone("equipment_variant_index"), f"{kind}.equipment"),
        "factory_efficiencies": [
            _finite(scalar(x), f"{kind}.factory_efficiency")
            for x in _as_block(line.getone("factory_efficiencies"), "factory_efficiencies").bare_values()
        ],
    }
    manufacturer = line.getone("industrial_manufacturer")
    if isinstance(manufacturer, Block):
        result["industrial_manufacturer"] = to_python(manufacturer)
    resources = line.getone("resources")
    if isinstance(resources, Block):
        result["resources"] = to_python(resources)
    return result


def _normal_construction(raw: Any) -> dict[str, Any]:
    row = _as_block(raw, "construction line")
    target = _as_block(row.getone("building"), "construction target")
    return {
        "line_id": _nested_id(row.getone("id"), "construction.id"),
        "building_id": str(_value(target, "template")),
        "location": int(_value(target, "location")),
        "priority": int(_value(row, "priority", 0)),
        "remaining_quantity": int(_value(row, "amount", 0)),
        "produced_progress": _finite(_value(row, "produced", 0.0), "construction.produced"),
        "active_factories": int(_value(row, "active_factories", 0)),
        "speed": _finite(_value(row, "speed", 0.0), "construction.speed"),
        "unit_cost": _finite(_value(row, "cost"), "construction.cost"),
        "created_date": str(_value(row, "created_date", "")),
        "allied_build": bool(_value(row, "allied_build", False)),
    }


def _normal_division(raw: Any) -> dict[str, Any]:
    row = _as_block(raw, "division")
    manpower = _as_block(row.getone("army_manpower"), "division.army_manpower")
    equipment = _normal_equipment(
        _as_block(row.getone("equipment"), "division.equipment")
        if isinstance(row.getone("equipment"), Block) else None
    )
    result = {
        "division_id": _nested_id(row.getone("id"), "division.id"),
        "logical_country": str(_value(row, "logical_country", "")),
        "location": int(_value(row, "location", 0)),
        "template_id": _nested_id(row.getone("division_template_id"), "division.template_id"),
        "manpower_current": _nested_tagged_value(manpower, "army_manpower_value"),
        "manpower_need": _nested_tagged_value(manpower, "army_manpower_need"),
        "organisation": _finite(_value(row, "organisation", 0.0), "division.organisation"),
        "strength": _finite(_value(row, "strength", 0.0), "division.strength"),
        "experience": _finite(_value(row, "experience", 0.0), "division.experience"),
        "equipment": equipment,
    }
    for key in ("fuel", "fuel_requested", "army_current_supply_ratio", "movement_progress"):
        value = _value(row, key)
        if value is not None:
            result[key] = _finite(value, f"division.{key}")
    return result


def _normal_deployment(raw: Any) -> dict[str, Any]:
    row = _as_block(raw, "deployment conveyor")
    lines: list[dict[str, Any]] = []
    for raw_line in row.getall("military_deployment_line"):
        line = _as_block(raw_line, "deployment line")
        state = _as_block(line.getone("military_deployment"), "military_deployment")
        lines.append({
            "line_id": _nested_id(line.getone("id"), "deployment.line_id"),
            "amount": int(_value(line, "amount", 0)),
            "training": _finite(_value(state, "training", 0.0), "deployment.training"),
            "max_training": _finite(_value(state, "max_training", 0.0), "deployment.max_training"),
            "halting_reason": _value(state, "halting_reason"),
            "manpower_current": _nested_tagged_value(state, "army_manpower_value"),
            "manpower_need": _nested_tagged_value(state, "army_manpower_need"),
            "max_manpower": _finite(_value(state, "max_manpower", 0.0), "deployment.max_manpower"),
            "equipment": _normal_equipment(
                _as_block(state.getone("equipment"), "deployment.equipment")
                if isinstance(state.getone("equipment"), Block) else None
            ),
        })
    return {
        "conveyor_id": _nested_id(row.getone("id"), "deployment.conveyor_id"),
        "template_id": _nested_id(row.getone("division_template_id"), "deployment.template_id"),
        "name": str(_value(row, "name", "")),
        "amount": int(_value(row, "amount", 0)),
        "location": int(_value(row, "location", 0)),
        "priority": int(_value(row, "priority", 0)),
        "opaque_role_token": str(_value(row, "role", "")),
        "closed": bool(_value(row, "closed", False)),
        "lines": lines,
    }


def _template_shape(template_id: int, raw: Block) -> dict[str, Any]:
    def placements(key: str) -> list[dict[str, Any]]:
        group = raw.getone(key)
        if not isinstance(group, Block):
            return []
        out: list[dict[str, Any]] = []
        for assignment in group.assignments():
            if isinstance(assignment.value, Block):
                out.append({
                    "subunit": assignment.key,
                    "x": int(_value(assignment.value, "x", 0)),
                    "y": int(_value(assignment.value, "y", 0)),
                })
        return out
    return {
        "template_id": template_id,
        "name": str(_value(raw, "name", "")),
        "country": str(_value(raw, "country", "")),
        "original_tag": str(_value(raw, "original_tag", "")),
        "is_locked": bool(_value(raw, "is_locked", False)),
        "obsolete": bool(_value(raw, "obsolete", False)),
        "allow_new_equipment": bool(_value(raw, "allow_new_equipment", False)),
        "allow_foreign_equipment": bool(_value(raw, "allow_foreign_equipment", False)),
        "regiments": placements("regiments"),
        "support": placements("support"),
        "mapping_status": (
            "OBSERVED-EXACT save template identity/structure; full-strength design "
            "statistics remain Land Designer-owned"
        ),
    }


def _state_shape(state_id: int, raw: Block, country_tag: str) -> dict[str, Any] | None:
    owner = str(_value(raw, "owner", ""))
    controller_raw = _value(raw, "controller")
    controller = owner if controller_raw is None else str(controller_raw)
    if owner != country_tag and controller != country_tag:
        return None
    buildings_raw = raw.getone("buildings")
    buildings = to_python(buildings_raw) if isinstance(buildings_raw, Block) else {}
    manpower_raw = raw.getone("manpower_pool")
    manpower_pool = to_python(manpower_raw) if isinstance(manpower_raw, Block) else {}
    resources_raw = raw.getone("resources")
    resources = to_python(resources_raw) if isinstance(resources_raw, Block) else {}
    return {
        "state_id": state_id,
        "owner": owner,
        "controller": controller,
        "state_category": str(_value(raw, "state_category", "")),
        "buildings": buildings,
        "manpower_pool": manpower_pool,
        "resources": resources,
    }


def _factory_level(site: Mapping[str, Any], building_id: str) -> int:
    raw = dict(site.get("buildings", {}) or {}).get(building_id, {})
    if not isinstance(raw, Mapping):
        return 0
    value = raw.get("healthy_levels", raw.get("level", 0))
    return max(0, int(value or 0))


def _token_dispositions(country_text: str) -> tuple[dict[str, Any], ...]:
    required = {
        "0x0000": ("role=__unknown_0x0", 2),
        "0x3f75": ("__unknown_0x3f75={", 1),
        "0x49d0": ("__unknown_0x49d0=0.06666", 1),
    }
    for token, (needle, count) in required.items():
        _require(country_text.count(needle) == count, f"{token} real-save structural context changed")
    return (
        {
            "token_id": "0x0000", "resolved_name": None,
            "status": "UNRESOLVED_NAME_PROVEN_IMMATERIAL_TO_BOUNDED_SLICE",
            "path": "countries/ENG/deployment/military_deployment_conveyor/role",
            "occurrences_in_eng": 2, "value": "__unknown_0x0",
            "neighbors": ["priority", "closed", "military_deployment_line"],
            "proof": "opaque role is identity-preserved; the declared slice neither branches on nor mutates deployment roles",
            "provenance": "pinned Rakaly 0.8.19 and librakaly 0.12.7 token maps both lack this ID",
        },
        {
            "token_id": "0x3f75", "resolved_name": None,
            "status": "UNRESOLVED_NAME_PROVEN_IMMATERIAL_TO_BOUNDED_SLICE",
            "path": "countries/ENG/tokens/<opaque-key>/GER",
            "occurrences_in_eng": 1,
            "value": ["token_airforce", "token_army", "token_civilian", "token_navy"],
            "neighbors": ["intel_source", "preferred_tactic"],
            "proof": "identity-preserved opaque intelligence-token collection is not read by any declared first-slice action",
            "provenance": "pinned Rakaly 0.8.19 and librakaly 0.12.7 token maps both lack this ID",
        },
        {
            "token_id": "0x49d0", "resolved_name": None,
            "status": "UNRESOLVED_NAME_PROVEN_IMMATERIAL_TO_BOUNDED_SLICE",
            "path": "countries/ENG/<opaque-scalar-after-research_slot>",
            "occurrences_in_eng": 1, "value": 0.06666,
            "neighbors": ["research_slot", "buildings"],
            "proof": "identity-preserved scalar is bypassed only inside the one-hour constant-rate envelope whose Research and Macro rates are observed directly",
            "provenance": "pinned Rakaly 0.8.19 and librakaly 0.12.7 token maps both lack this ID",
        },
    )


@dataclass(frozen=True, slots=True)
class SaveRootedObservedOwnerState:
    receipt_fingerprint: str
    raw_save_sha256: str
    melted_sha256: str
    country_tag: str
    save_date: str
    save_hour: int
    token_dispositions: tuple[Mapping[str, Any], ...]
    strategic_owner: Mapping[str, Any]
    research_owner: Mapping[str, Any]
    macro_owner: Mapping[str, Any]
    force_owner: Mapping[str, Any]
    manpower_owner: Mapping[str, Any]
    operational_air_owner: Mapping[str, Any]
    resolved_material_paths: tuple[str, ...]
    excluded_future_transitions: tuple[str, ...]
    schema_version: int = SAVE_ROOT_SCHEMA
    version: str = SAVE_ROOT_VERSION
    status: str = SAVE_ROOT_STATUS
    boundary: str = SAVE_ROOT_BOUNDARY
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        _require(self.country_tag == self.country_tag.upper() and len(self.country_tag) == 3,
                 "invalid save-root country")
        try:
            date.fromisoformat(self.save_date)
        except Exception as exc:
            raise SaveRootedPlayalongError("invalid save-root date") from exc
        _require(1 <= int(self.save_hour) <= 24, "invalid save-root hour")
        _require(re.fullmatch(r"[0-9a-f]{64}", self.raw_save_sha256) is not None,
                 "invalid save-root raw hash")
        _require(re.fullmatch(r"[0-9a-f]{64}", self.melted_sha256) is not None,
                 "invalid save-root melt hash")
        token_ids = tuple(str(x.get("token_id")) for x in self.token_dispositions)
        _require(token_ids == ("0x0000", "0x3f75", "0x49d0"),
                 "save-root token dispositions are incomplete or unordered")
        _require(all("PROVEN_IMMATERIAL" in str(x.get("status")) for x in self.token_dispositions),
                 "save-root contains a material unresolved token")
        _require(float(self.manpower_owner.get("free_manpower", -1)) >= 0,
                 "save-root free manpower is absent")
        _require(int(self.force_owner.get("division_count", -1)) == len(self.force_owner.get("divisions", ())),
                 "save-root division count differs from records")
        _require(not self.material_search_blockers, "save-root has unresolved first-slice blockers")

    @property
    def material_search_blockers(self) -> tuple[str, ...]:
        required = {
            "countries/ENG/manpower/ratio_semantics",
            "countries/ENG/units_to_force_owner",
            "countries/ENG/deployment_to_force_owner",
            "countries/ENG/construction_and_factory_owner",
            "decoder/0x0000", "decoder/0x3f75", "decoder/0x49d0",
            "future_transitions/operational_air/reinforcement_exercise_accidents_transfer",
        }
        return tuple(sorted(required - set(self.resolved_material_paths)))

    @property
    def clock(self) -> Hoi4SerializedClock:
        return Hoi4SerializedClock.from_legacy_schema1(self.save_date, int(self.save_hour))

    @property
    def normalized_timestamp(self) -> str:
        # Frozen schema-1/v0.87 artifact convention: historical save-root timestamps
        # treated save_hour as a conventional 0..23-style display hour.  Preserve it
        # byte-semantically for predecessor engines; schema-2 Foundation chronology
        # uses ``clock`` / ``serial_hour`` and the corrected one-based H-1 mapping.
        _require(1 <= int(self.save_hour) <= 23, "legacy schema-1 timestamp cannot render hour 24")
        return datetime.combine(date.fromisoformat(self.save_date), time(hour=int(self.save_hour))).isoformat()

    @property
    def serial_hour(self) -> int:
        return self.clock.serial_hour

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = "saverootedowner-" + _digest(self.to_dict(include_fingerprint=False))[:24]
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version, "version": self.version,
            "status": self.status, "boundary": self.boundary,
            "receipt_fingerprint": self.receipt_fingerprint,
            "raw_save_sha256": self.raw_save_sha256, "melted_sha256": self.melted_sha256,
            "country_tag": self.country_tag, "save_date": self.save_date,
            "save_hour": self.save_hour,
            "token_dispositions": [deepcopy(dict(x)) for x in self.token_dispositions],
            "strategic_owner": deepcopy(dict(self.strategic_owner)),
            "research_owner": deepcopy(dict(self.research_owner)),
            "macro_owner": deepcopy(dict(self.macro_owner)),
            "force_owner": deepcopy(dict(self.force_owner)),
            "manpower_owner": deepcopy(dict(self.manpower_owner)),
            "operational_air_owner": deepcopy(dict(self.operational_air_owner)),
            "resolved_material_paths": list(self.resolved_material_paths),
            "excluded_future_transitions": list(self.excluded_future_transitions),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "SaveRootedObservedOwnerState":
        _require(int(raw.get("schema_version", -1)) == SAVE_ROOT_SCHEMA,
                 "unsupported save-root schema")
        result = cls(
            receipt_fingerprint=str(raw["receipt_fingerprint"]),
            raw_save_sha256=str(raw["raw_save_sha256"]),
            melted_sha256=str(raw["melted_sha256"]),
            country_tag=str(raw["country_tag"]), save_date=str(raw["save_date"]),
            save_hour=int(raw["save_hour"]),
            token_dispositions=tuple(deepcopy(dict(x)) for x in raw.get("token_dispositions", ())),
            strategic_owner=deepcopy(dict(raw["strategic_owner"])),
            research_owner=deepcopy(dict(raw["research_owner"])),
            macro_owner=deepcopy(dict(raw["macro_owner"])),
            force_owner=deepcopy(dict(raw["force_owner"])),
            manpower_owner=deepcopy(dict(raw["manpower_owner"])),
            operational_air_owner=deepcopy(dict(raw["operational_air_owner"])),
            resolved_material_paths=tuple(map(str, raw.get("resolved_material_paths", ()))),
            excluded_future_transitions=tuple(map(str, raw.get("excluded_future_transitions", ()))),
            version=str(raw.get("version", SAVE_ROOT_VERSION)),
            status=str(raw.get("status", SAVE_ROOT_STATUS)),
            boundary=str(raw.get("boundary", SAVE_ROOT_BOUNDARY)),
        )
        _require(raw.get("fingerprint") in (None, result.fingerprint),
                 "save-root fingerprint mismatch")
        return result


def build_save_rooted_playalong_owner(
    receipt_value: IronmanSaveImportReceipt | Mapping[str, Any],
    melted_path: str | Path,
) -> PlayalongOwnerState:
    """Build the v0.86 canonical owner from the v0.85 receipt and its exact melt."""
    receipt = receipt_value if isinstance(receipt_value, IronmanSaveImportReceipt) else IronmanSaveImportReceipt.from_mapping(receipt_value)
    path = Path(melted_path)
    _require(path.is_file(), "melted save is absent")
    _require(path.stat().st_size == receipt.melted_bytes, "melted save byte count differs from v0.85 receipt")
    melt_sha = sha256(path.read_bytes()).hexdigest()
    _require(melt_sha == receipt.melted_sha256, "melted save hash differs from v0.85 receipt")
    extract = _extract_melted(path, receipt.country_tag)
    _, country = _single_block(extract.country_text, "country")

    technology = _as_block(country.getone("technology"), "technology")
    slot_block = _as_block(technology.getone("slots"), "technology.slots")
    active_by_tech = {
        str(x["technology"]): deepcopy(dict(x))
        for x in receipt.observed_state["research"]["active"]
    }
    research_slots: list[dict[str, Any]] = []
    for slot_index, assignment in enumerate(slot_block.assignments()):
        row = active_by_tech.get(assignment.key)
        if row is None:
            continue
        research_slots.append({
            "slot": slot_index,
            "slot_identity_status": "DERIVED-EXACT canonical save-order index",
            "technology_id": assignment.key,
            "current_progress": float(row["research_points"]),
            "effective_daily_points": float(row["points_factor"]),
            "save_metadata": row,
        })
    _require(len(research_slots) == len(active_by_tech) == 5,
             "active research slots did not map one-to-one")

    production = _as_block(country.getone("production"), "production")
    construction = [_normal_construction(x) for x in _as_block(
        production.getone("general_lines"), "production.general_lines"
    ).getall("building")]
    military = [_normal_line(x, "military") for x in production.getall("military_lines")]
    naval = [_normal_line(x, "naval") for x in production.getall("naval_lines")]

    units = _as_block(country.getone("units"), "units")
    divisions = [_normal_division(x) for x in units.getall("division")]
    deployment_block = _as_block(country.getone("deployment"), "deployment")
    deployments = [_normal_deployment(x) for x in deployment_block.getall("military_deployment_conveyor")]
    template_ids = {
        int(x["template_id"]) for x in divisions
    } | {int(x["template_id"]) for x in deployments}
    equipment_ids = {
        int(e["equipment_id"]) for x in divisions for e in x["equipment"]
    } | {
        int(e["equipment_id"]) for x in deployments for line in x["lines"] for e in line["equipment"]
    } | {
        int(x["equipment_id"]) for x in military + naval
    } | {
        int(x["equipment_id"]) for x in receipt.observed_state["economy"]["equipment_stockpile"]
    }

    templates: list[dict[str, Any]] = []
    for _, text in _block_records(path, "division_templates", re.compile(r"\t(division_template)=\{")):
        _, raw_template = _single_block(text, "division_template")
        template_id = _nested_id(raw_template.getone("id"), "template.id")
        if template_id in template_ids:
            templates.append(_template_shape(template_id, raw_template))
    templates.sort(key=lambda x: int(x["template_id"]))
    _require({int(x["template_id"]) for x in templates} == template_ids,
             "one or more referenced division templates are absent")

    sites: list[dict[str, Any]] = []
    for key, text in _block_records(path, "states", re.compile(r"\t(\d+)=\{")):
        _, raw_state = _single_block(text, "state")
        site = _state_shape(int(key), raw_state, receipt.country_tag)
        if site is not None:
            sites.append(site)
    sites.sort(key=lambda x: int(x["state_id"]))

    registry = _equipment_registry(_as_block(
        ClausewitzParser().parse(extract.equipment_text).getone("equipments"), "equipments"
    ))
    missing_equipment = sorted(equipment_ids - set(registry))
    _require(not missing_equipment, f"referenced equipment models are absent: {missing_equipment}")
    equipment_models = {str(i): deepcopy(dict(registry[i])) for i in sorted(equipment_ids)}

    free_manpower = float(receipt.observed_state["manpower"]["raw_ratio"])
    fielded_manpower = sum(float(x["manpower_current"]) for x in divisions)
    fielded_need = sum(float(x["manpower_need"]) for x in divisions)
    queued_manpower = sum(float(line["manpower_current"]) for x in deployments for line in x["lines"])
    queued_need = sum(float(line["manpower_need"]) for x in deployments for line in x["lines"])
    manpower_owner = {
        "free_manpower": free_manpower,
        "fielded_manpower": fielded_manpower,
        "fielded_manpower_need": fielded_need,
        "deployment_manpower": queued_manpower,
        "deployment_manpower_need": queued_need,
        "total_represented_service_and_free": free_manpower + fielded_manpower + queued_manpower,
        "interpretation": (
            "DERIVED-EXACT: countries/ENG/manpower is the country free-pool object; "
            "its sole ratio scalar is count-valued (175000), while fielded and queued "
            "service manpower remain separately serialized in unit/deployment owners"
        ),
        "evidence": [
            "outer save path countries/ENG/manpower",
            "single nested scalar ratio=175000",
            "distinct per-division and deployment army_manpower_value/need fields",
            "magnitude is a person count and is not a unit interval ratio",
        ],
    }

    controlled = [x for x in sites if x["controller"] == receipt.country_tag]
    factory_counts = {
        "civilian_healthy_controlled": sum(_factory_level(x, "industrial_complex") for x in controlled),
        "military_healthy_controlled": sum(_factory_level(x, "arms_factory") for x in controlled),
        "dockyard_healthy_controlled": sum(_factory_level(x, "dockyard") for x in controlled),
        "civilian_assigned_construction": sum(int(x["active_factories"]) for x in construction),
        "military_assigned_production": sum(int(x["active_factories"]) for x in military),
        "dockyard_assigned_production": sum(int(x["active_factories"]) for x in naval),
    }
    token_dispositions = _token_dispositions(extract.country_text)
    resolved = tuple(sorted(receipt.unsupported_material_paths))
    excluded_future = (
        "operational_air:auto_reinforcement/transfer/exercise/accidents/combat",
        "force:deployment_training/reinforcement/combat",
        "strategic:future_event/decision/random-effect execution",
        "macro:model_switch (ISSUE-0042 NO_MODEL_SWITCH)",
    )
    strategic_owner = {
        "as_of_date": receipt.save_date, "as_of_hour": receipt.save_hour,
        "political_power": receipt.observed_state["politics"]["political_power"],
        "stability": receipt.observed_state["public_support"]["stability"],
        "war_support": receipt.observed_state["public_support"]["war_support"],
        "ruling_party": receipt.observed_state["politics"]["ruling_party"],
        "active_ideas": list(receipt.observed_state["politics"]["ideas"]),
        "completed_focuses": list(receipt.observed_state["focus"]["completed"]),
        "active_focus": deepcopy(dict(receipt.observed_state["focus"])),
        "experience": deepcopy(dict(receipt.observed_state["experience"])),
        "mapping_status": "OBSERVED-EXACT current strategic values; no 1936 replay/backfill",
    }
    research_owner = {
        "as_of_date": receipt.save_date, "as_of_hour": receipt.save_hour,
        "research_slots": int(receipt.observed_state["research"]["research_slots"]),
        "original_research_slots": int(receipt.observed_state["research"]["original_research_slots"]),
        "completed": deepcopy(list(receipt.observed_state["research"]["completed"])),
        "active_slots": research_slots,
        "transition_envelope": "DERIVED-EXACT save-reported effective_daily_points; one represented hour",
    }
    macro_owner = {
        "as_of_date": receipt.save_date, "as_of_hour": receipt.save_hour,
        "sites": sites, "factory_counts": factory_counts,
        "construction_lines": construction,
        "military_production_lines": military,
        "naval_production_lines": naval,
        "stockpile": deepcopy(list(receipt.observed_state["economy"]["equipment_stockpile"])),
        "equipment_models": equipment_models,
        "transition_envelope": (
            "DERIVED-EXACT save-reported current speed for one represented hour; "
            "NO_MODEL_SWITCH; efficiency arrays remain identity-owned"
        ),
    }
    force_owner = {
        "as_of_date": receipt.save_date, "as_of_hour": receipt.save_hour,
        "division_count": len(divisions), "fleet_count": len(units.getall("fleet")),
        "deployment_conveyor_count": len(deployments),
        "divisions": divisions, "deployments": deployments, "templates": templates,
        "equipment_models": equipment_models,
        "transition_envelope": "OBSERVED-EXACT current Force state; future automatic Force mutation excluded",
    }
    air_owner = ObservedOperationalAirOwnerState.from_mapping(receipt.observed_air_owner).to_dict()
    root = SaveRootedObservedOwnerState(
        receipt_fingerprint=receipt.fingerprint,
        raw_save_sha256=receipt.raw_save_sha256, melted_sha256=receipt.melted_sha256,
        country_tag=receipt.country_tag, save_date=receipt.save_date, save_hour=receipt.save_hour,
        token_dispositions=token_dispositions, strategic_owner=strategic_owner,
        research_owner=research_owner, macro_owner=macro_owner,
        force_owner=force_owner, manpower_owner=manpower_owner,
        operational_air_owner=air_owner, resolved_material_paths=resolved,
        excluded_future_transitions=excluded_future,
    )

    strategic_country = {
        "schema_version": 5, "game_version": "1.19.2", "country_tag": receipt.country_tag,
        "target_date": receipt.save_date,
        "technologies": sorted(active_by_tech.keys() | {
            str(x["technology"]) for x in receipt.observed_state["research"]["completed"]
        }),
        "ideas": list(strategic_owner["active_ideas"]),
        "completed_focuses": list(strategic_owner["completed_focuses"]),
        "research_slots": research_owner["research_slots"],
        "stability": strategic_owner["stability"], "war_support": strategic_owner["war_support"],
        "political_power": strategic_owner["political_power"],
        "observed_save_root_fingerprint": root.fingerprint,
    }
    strategic_continuation = {
        "schema_version": 1, "next_date": receipt.save_date, "phase": "observed_hour",
        "as_of_hour": receipt.save_hour, "political_power": strategic_owner["political_power"],
        "completed_focuses": list(strategic_owner["completed_focuses"]),
        "active_focus": deepcopy(strategic_owner["active_focus"]),
        "active_laws": {}, "active_advisors": [],
        "active_ideas": list(strategic_owner["active_ideas"]),
        "leader_traits": [], "world": {}, "country_overrides": {},
        "scheduled_effects": [], "observed_save_root_fingerprint": root.fingerprint,
    }
    research_continuation = {
        "schema_version": 2, "next_date": receipt.save_date, "as_of_hour": receipt.save_hour,
        "slots": deepcopy(research_slots), "observed_save_root_fingerprint": root.fingerprint,
    }
    macro_continuation = {
        "schema_version": 3, "as_of_date": receipt.save_date, "as_of_hour": receipt.save_hour,
        **deepcopy(macro_owner), "observed_save_root_fingerprint": root.fingerprint,
    }
    force_continuation = {
        "continuation_schema": 1, "next_date": receipt.save_date,
        "as_of_hour": receipt.save_hour, "free_manpower": free_manpower,
        "fielded_manpower": fielded_manpower, "deployment_manpower": queued_manpower,
        "divisions": deepcopy(divisions), "deployments": deepcopy(deployments),
        "observed_save_root_fingerprint": root.fingerprint,
    }
    production_bundle = {
        "production_bundle_schema": 2,
        "military_lines": deepcopy(military), "naval_lines": deepcopy(naval),
        "equipment_models": deepcopy(equipment_models),
        "model_switch_status": "NO_MODEL_SWITCH",
    }
    return PlayalongOwnerState.from_components(
        country_tag=receipt.country_tag, checkpoint_date=receipt.save_date,
        strategic_country=strategic_country, strategic_continuation=strategic_continuation,
        research_continuation=research_continuation, research_tasks=research_slots,
        macro_continuation=macro_continuation, force_continuation=force_continuation,
        sites=sites, production=production_bundle,
        focus_history=receipt.observed_state["focus"]["completed"],
        declared_research_tasks=(), declared_construction=construction,
        force_baseline_payload={"fingerprint": root.fingerprint, **deepcopy(force_owner)},
        current_construction=deepcopy(construction[0]) if construction else {},
        save_root_owner=root.to_dict(),
    )


@dataclass(frozen=True, slots=True)
class SaveRootedSliceState:
    root_owner_fingerprint: str
    root_save_fingerprint: str
    start_timestamp: str
    current_timestamp: str
    elapsed_hours: str
    research_progress: Mapping[str, str]
    construction_progress: Mapping[str, str]
    production_progress: Mapping[str, str]
    action_path: tuple[str, ...] = ()
    schema_version: int = SLICE_SCHEMA
    version: str = SLICE_VERSION
    status: str = SLICE_STATUS

    def __post_init__(self) -> None:
        try:
            start = datetime.fromisoformat(self.start_timestamp)
            current = datetime.fromisoformat(self.current_timestamp)
        except Exception as exc:
            raise SaveRootedPlayalongError("slice timestamps must be valid ISO datetimes") from exc
        _require(current >= start, "slice current timestamp precedes start timestamp")
        _require(_decimal(self.elapsed_hours, "elapsed_hours") >= 0, "slice elapsed hours must be nonnegative")

    @property
    def fingerprint(self) -> str:
        return "saverootedslice-" + _digest(self.to_dict(include_fingerprint=False))[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version, "version": self.version,
            "status": self.status, "root_owner_fingerprint": self.root_owner_fingerprint,
            "root_save_fingerprint": self.root_save_fingerprint,
            "start_timestamp": self.start_timestamp, "current_timestamp": self.current_timestamp,
            "elapsed_hours": self.elapsed_hours,
            "research_progress": dict(sorted(self.research_progress.items())),
            "construction_progress": dict(sorted(self.construction_progress.items())),
            "production_progress": dict(sorted(self.production_progress.items())),
            "action_path": list(self.action_path),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "SaveRootedSliceState":
        _require(int(raw.get("schema_version", -1)) == SLICE_SCHEMA,
                 "unsupported slice-state schema")
        result = cls(
            root_owner_fingerprint=str(raw["root_owner_fingerprint"]),
            root_save_fingerprint=str(raw["root_save_fingerprint"]),
            start_timestamp=str(raw["start_timestamp"]), current_timestamp=str(raw["current_timestamp"]),
            elapsed_hours=str(raw["elapsed_hours"]),
            research_progress={str(k): str(v) for k, v in dict(raw.get("research_progress", {})).items()},
            construction_progress={str(k): str(v) for k, v in dict(raw.get("construction_progress", {})).items()},
            production_progress={str(k): str(v) for k, v in dict(raw.get("production_progress", {})).items()},
            action_path=tuple(map(str, raw.get("action_path", ()))),
            version=str(raw.get("version", SLICE_VERSION)),
            status=str(raw.get("status", SLICE_STATUS)),
        )
        _require(raw.get("fingerprint") in (None, result.fingerprint), "slice-state fingerprint mismatch")
        return result


class ExactSaveRootedSliceEngine:
    """Complete enumeration for the one-action, one-hour v0.86 proof slice."""

    ACTION_ID = "continue:retain-observed-orders:one-hour"

    @staticmethod
    def _root(owner_value: PlayalongOwnerState | Mapping[str, Any]) -> tuple[PlayalongOwnerState, SaveRootedObservedOwnerState]:
        owner = owner_value if isinstance(owner_value, PlayalongOwnerState) else PlayalongOwnerState.from_mapping(owner_value)
        _require(owner.save_root_owner is not None, "Playalong owner has no observed save root")
        return owner, SaveRootedObservedOwnerState.from_mapping(owner.save_root_owner)

    def initial_state(self, owner_value: PlayalongOwnerState | Mapping[str, Any]) -> SaveRootedSliceState:
        owner, root = self._root(owner_value)
        stamp = root.normalized_timestamp
        research = {
            str(x["technology_id"]): _decimal_text(_decimal(x["current_progress"], "research progress"))
            for x in root.research_owner["active_slots"]
        }
        construction = {
            str(x["line_id"]): _decimal_text(_decimal(x["produced_progress"], "construction progress"))
            for x in root.macro_owner["construction_lines"]
        }
        production = {
            f"{x['kind']}:{x['line_id']}": _decimal_text(_decimal(x["produced_progress"], "production progress"))
            for x in list(root.macro_owner["military_production_lines"]) + list(root.macro_owner["naval_production_lines"])
        }
        return SaveRootedSliceState(
            root_owner_fingerprint=owner.fingerprint, root_save_fingerprint=root.fingerprint,
            start_timestamp=stamp, current_timestamp=stamp, elapsed_hours="0",
            research_progress=research, construction_progress=construction,
            production_progress=production,
        )

    def enumerate_legal_actions(
        self, owner_value: PlayalongOwnerState | Mapping[str, Any], *, expected_owner_fingerprint: str,
    ) -> tuple[dict[str, Any], ...]:
        owner, root = self._root(owner_value)
        if expected_owner_fingerprint != owner.fingerprint:
            raise StaleObservedOwnerError("expected owner/advice is stale for save-rooted action enumeration")
        start = datetime.fromisoformat(root.normalized_timestamp)
        return ({
            "action_id": self.ACTION_ID,
            "decision_timestamp": start.isoformat(),
            "next_boundary": (start + timedelta(hours=1)).isoformat(),
            "instruction": "Keep the five research projects and current construction/production allocations unchanged for one in-game hour.",
            "status": "LEGAL_IN_DECLARED_BOUNDED_UNIVERSE",
            "universe_status": "BOUNDED_COMPLETE_ENUMERATION_ONE_OF_ONE",
            "excluded_transitions": list(root.excluded_future_transitions),
        },)

    def advance(
        self, owner_value: PlayalongOwnerState | Mapping[str, Any],
        state_value: SaveRootedSliceState | Mapping[str, Any], *, action_id: str,
        hours: Any = 1,
    ) -> SaveRootedSliceState:
        owner, root = self._root(owner_value)
        state = state_value if isinstance(state_value, SaveRootedSliceState) else SaveRootedSliceState.from_mapping(state_value)
        _require(state.root_owner_fingerprint == owner.fingerprint and state.root_save_fingerprint == root.fingerprint,
                 "slice state belongs to a different save-root owner")
        _require(action_id == self.ACTION_ID, "unsupported save-rooted action")
        delta = _decimal(hours, "hours")
        _require(delta > 0 and _decimal(state.elapsed_hours, "elapsed_hours") + delta <= Decimal("1"),
                 "v0.86 slice can advance only within its one-hour envelope")
        elapsed = _decimal(state.elapsed_hours, "elapsed_hours") + delta
        # Recompute from the immutable observed root and total elapsed time.  This
        # avoids decimal path dependence and makes split/resume byte-identical.
        fraction = elapsed / Decimal(24)
        research: dict[str, Decimal] = {}
        for row in root.research_owner["active_slots"]:
            key = str(row["technology_id"])
            research[key] = (
                _decimal(row["current_progress"], f"research progress {key}")
                + _decimal(row["effective_daily_points"], f"research rate {key}") * fraction
            )
        construction: dict[str, Decimal] = {}
        for row in root.macro_owner["construction_lines"]:
            key = str(row["line_id"])
            construction[key] = (
                _decimal(row["produced_progress"], f"construction progress {key}")
                + _decimal(row["speed"], f"construction rate {key}") * fraction
            )
        production: dict[str, Decimal] = {}
        for row in list(root.macro_owner["military_production_lines"]) + list(root.macro_owner["naval_production_lines"]):
            key = f"{row['kind']}:{row['line_id']}"
            cost = _decimal(row["cost"], f"production cost {key}")
            base = _decimal(row["produced_progress"], f"production progress {key}")
            production[key] = (
                base if cost <= 0 else
                base + _decimal(row["speed"], f"production rate {key}") * fraction / cost
            )
        stamp = datetime.fromisoformat(state.start_timestamp) + timedelta(seconds=float(elapsed * Decimal(3600)))
        return SaveRootedSliceState(
            root_owner_fingerprint=state.root_owner_fingerprint,
            root_save_fingerprint=state.root_save_fingerprint,
            start_timestamp=state.start_timestamp, current_timestamp=stamp.isoformat(),
            elapsed_hours=_decimal_text(elapsed),
            research_progress={k: _decimal_text(v) for k, v in research.items()},
            construction_progress={k: _decimal_text(v) for k, v in construction.items()},
            production_progress={k: _decimal_text(v) for k, v in production.items()},
            action_path=state.action_path + ((action_id,) if not state.action_path else ()),
        )

    def search(
        self, owner_value: PlayalongOwnerState | Mapping[str, Any], *, expected_owner_fingerprint: str,
    ) -> dict[str, Any]:
        owner, root = self._root(owner_value)
        actions = self.enumerate_legal_actions(owner, expected_owner_fingerprint=expected_owner_fingerprint)
        initial = self.initial_state(owner)
        terminal = self.advance(owner, initial, action_id=actions[0]["action_id"], hours=1)
        body = {
            "schema_version": SLICE_SCHEMA, "version": SLICE_VERSION,
            "status": SLICE_STATUS,
            "exactness": {
                "root": "BYTE/DECODE/OBSERVED-EXACT plus labeled DERIVED-EXACT mappings",
                "search": "PARETO-EXACT complete enumeration of one declared BOUNDED action",
                "transition": "DERIVED-EXACT constant save-reported rates for one represented hour",
                "heuristic": "NONE",
            },
            "root_owner_fingerprint": owner.fingerprint,
            "save_root_fingerprint": root.fingerprint,
            "action_universe": list(actions), "evaluated_continuations": 1,
            "pareto_survivors": [{"action_id": actions[0]["action_id"], "terminal": terminal.to_dict()}],
            "recommendation": {
                "at": actions[0]["decision_timestamp"],
                "action_id": actions[0]["action_id"],
                "instruction": actions[0]["instruction"],
                "valid_until": actions[0]["next_boundary"],
            },
            "open_future_transitions": list(root.excluded_future_transitions),
        }
        body["fingerprint"] = "saverootedsearch-" + _digest(body)
        return body


def exact_split_resume_check(
    owner_value: PlayalongOwnerState | Mapping[str, Any],
) -> dict[str, Any]:
    engine = ExactSaveRootedSliceEngine()
    owner = owner_value if isinstance(owner_value, PlayalongOwnerState) else PlayalongOwnerState.from_mapping(owner_value)
    initial = engine.initial_state(owner)
    direct = engine.advance(owner, initial, action_id=engine.ACTION_ID, hours=1)
    half = engine.advance(owner, initial, action_id=engine.ACTION_ID, hours="0.5")
    resumed = SaveRootedSliceState.from_mapping(half.to_dict())
    split = engine.advance(owner, resumed, action_id=engine.ACTION_ID, hours="0.5")
    _require(direct.to_dict() == split.to_dict(), "save-rooted split/resume diverged")
    return {
        "status": "PASS", "split_hours": "0.5", "terminal_fingerprint": direct.fingerprint,
        "terminal_timestamp": direct.current_timestamp,
    }


__all__ = [
    "SAVE_ROOT_SCHEMA", "SAVE_ROOT_VERSION", "SAVE_ROOT_STATUS", "SAVE_ROOT_BOUNDARY",
    "SLICE_SCHEMA", "SLICE_VERSION", "SLICE_STATUS", "SaveRootedPlayalongError",
    "SaveRootedObservedOwnerState", "SaveRootedSliceState",
    "build_save_rooted_playalong_owner", "ExactSaveRootedSliceEngine",
    "exact_split_resume_check",
]
