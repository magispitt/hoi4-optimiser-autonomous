from __future__ import annotations

"""Bounded HOI4bin5 import and observed-state reconciliation.

The binary token stream is decoded by a pinned external Rakaly executable.  This
module verifies both executable and save identities, then parses Rakaly's stable
Clausewitz-text output.  Values reported by the save are OBSERVED-EXACT; no past or
future game transition is inferred from them.
"""

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Any, Mapping, Sequence

from hoi4_shared_context.clausewitz import Block, ClausewitzParser, Scalar, scalar, to_python

from .save_state_foundation import Hoi4SerializedClock


SAVE_IMPORT_SCHEMA = 1
SAVE_IMPORT_VERSION = "0.1.0"
SAVE_IMPORT_STATUS = "BOUNDED_HOI4BIN5_1_19_2_OBSERVED_SAVE_IMPORT"
SAVE_IMPORT_BOUNDARY = (
    "BYTE-EXACT raw-save and decoder binding; DECODE-EXACT deterministic syntactic "
    "extraction with unresolved tokens retained; OBSERVED-EXACT mapped current values; "
    "BOUNDED to HOI4bin5/1.19.2 and represented fields; no past-event reconstruction "
    "and no unsupported future transition inference"
)
OBSERVED_AIR_SCHEMA = 1
OBSERVED_AIR_STATUS = "OBSERVED_EXACT_OPERATIONAL_AIR_SAVE_OWNER"
RECONCILIATION_SCHEMA = 1
RECONCILIATION_STATUS = "OBSERVED_SAVE_PLAYALONG_RECONCILIATION_GATE"

RAKALY_0_8_19_PROVENANCE = {
    "decoder": "rakaly",
    "version": "0.8.19",
    "release_url": "https://github.com/rakaly/cli/releases/tag/v0.8.19",
    "source_commit": "9ebef755dca2fcf07c24929eebc7026bd64e46b2",
    "archive_name": "rakaly-0.8.19-x86_64-pc-windows-msvc.zip",
    "archive_sha256": "343e2c33869b1ec82e4ab018d1bb6936cc68b63146f99f426939f4d76106710d",
    "executable_bytes": 6552576,
    "executable_sha256": "e154af990aaed2c2f44284946772188c9749ad3f6b641b41f6c23456a6f1633d",
    "format_knowledge": "reverse-engineered Jomini/Clausewitz binary token stream",
    "token_resolution": "decoder-distributed HOI4 token resolver; unknown IDs stringify and remain explicit",
    "invocation": ["melt", "<save>", "--format", "hoi4", "--unknown-key", "stringify", "--out", "<output>"],
}

# v0.88 source-validation provenance.  Historical v0.85-v0.87 receipts continue to
# use RAKALY_0_8_19_PROVENANCE above and retain their frozen fingerprints.
RAKALY_0_8_19_LINUX_MUSL_PROVENANCE = {
    "decoder": "rakaly",
    "version": "0.8.19",
    "release_url": "https://github.com/rakaly/cli/releases/tag/v0.8.19",
    "source_commit": "9ebef755dca2fcf07c24929eebc7026bd64e46b2",
    "archive_name": "rakaly-0.8.19-x86_64-unknown-linux-musl.tar.gz",
    "archive_bytes": 2278246,
    "archive_sha256": "76920b5bfd149bf2a202101ad6c04b1eb4bd4445ee5190eb47156fd1254c3651",
    "executable_bytes": 6582576,
    "executable_sha256": "ac5c51bbca8881fef47c37b0c98407329ea5d08dbf5b1f6f3d6d9cd1aa167a5e",
    "format_knowledge": "reverse-engineered Jomini/Clausewitz binary token stream",
    "token_resolution": "decoder-distributed HOI4 token resolver; unknown IDs stringify and remain explicit",
    "allowed_exit1_unknown_token_ids": ["0000", "3f75", "49d0"],
    "invocation": ["melt", "<save>", "--format", "hoi4", "--unknown-key", "stringify", "--out", "<output>"],
}


class BinarySaveImportError(ValueError):
    pass


class StaleObservedOwnerError(BinarySaveImportError):
    pass


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _digest(value: Any) -> str:
    return sha256(_canonical(value).encode("utf-8")).hexdigest()


def _file_sha256(path: Path) -> str:
    h = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _require(condition: Any, message: str) -> None:
    if not condition:
        raise BinarySaveImportError(message)


def _finite(value: Any, field_name: str) -> float:
    _require(type(value) in (int, float), f"{field_name} must be numeric")
    out = float(value)
    _require(math.isfinite(out), f"{field_name} must be finite")
    return out


def _optional_finite(value: Any, field_name: str) -> float | None:
    """Preserve source absence distinctly from an explicitly serialized zero."""
    if value is None:
        return None
    return _finite(value, field_name)


def detect_hoi4_save_type(path: str | Path) -> dict[str, Any]:
    """Detect the format from its actual magic; no filename inference is used."""
    source = Path(path)
    _require(source.is_file(), "save path is not a file")
    size = source.stat().st_size
    _require(size >= 8, "save is truncated before the eight-byte HOI4 magic")
    with source.open("rb") as handle:
        magic = handle.read(8)
    if magic == b"HOI4bin5":
        kind = "HOI4BIN5_BINARY"
    elif magic == b"HOI4txt\n" or magic == b"HOI4txt\r":
        kind = "HOI4TXT_PLAINTEXT"
    else:
        raise BinarySaveImportError(f"unsupported HOI4 save magic: {magic!r}")
    return {"magic_ascii": magic.decode("ascii"), "save_type": kind, "bytes": size}


def _as_block(value: Any, field_name: str) -> Block:
    _require(isinstance(value, Block), f"{field_name} must be a Clausewitz block")
    return value


def _value(block: Block, key: str, default: Any = None) -> Any:
    return scalar(block.getone(key), default)


def _id_value(value: Any, field_name: str) -> int:
    block = _as_block(value, field_name)
    raw = _value(block, "id")
    _require(type(raw) is int, f"{field_name}.id is absent or nonnumeric")
    return raw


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


@dataclass(frozen=True, slots=True)
class _MeltedExtract:
    metadata: Mapping[str, str]
    country_text: str
    equipment_text: str
    strategic_air_text: str
    evidence: Mapping[str, Any]
    unknown_tokens: tuple[Mapping[str, Any], ...]


def _extract_melted(path: Path, country_tag: str) -> _MeltedExtract:
    """Stream a large melt once and retain only bounded, structurally selected blocks."""
    metadata: dict[str, str] = {}
    captures: dict[str, list[str]] = {"country": [], "equipments": [], "strategic_air": []}
    starts: dict[str, int] = {}
    ends: dict[str, int] = {}
    depths: dict[str, int] = {}
    current_top = "header"
    unknown: dict[str, dict[str, Any]] = {}

    with path.open("r", encoding="utf-8", errors="strict", newline="") as handle:
        first = handle.readline()
        _require(first.rstrip("\r\n") == "HOI4txt", "decoder output lacks HOI4txt magic")
        for line_number, line in enumerate(handle, 2):
            stripped = line.rstrip("\r\n")
            indent = len(stripped) - len(stripped.lstrip("\t"))
            if indent == 0:
                top_match = re.match(r"^([^=\s]+)=\{$", stripped)
                if top_match:
                    current_top = top_match.group(1)
                scalar_match = re.match(r'^([^=\s]+)=(.*)$', stripped)
                if scalar_match and not scalar_match.group(2).startswith("{"):
                    metadata[scalar_match.group(1)] = scalar_match.group(2)

            if not captures["equipments"] and stripped == "equipments={":
                captures["equipments"].append(line); starts["equipments"] = line_number
                depths["equipments"] = _brace_delta(line)
            elif captures["equipments"] and "equipments" not in ends:
                captures["equipments"].append(line); depths["equipments"] += _brace_delta(line)
                if depths["equipments"] == 0:
                    ends["equipments"] = line_number

            if not captures["strategic_air"] and stripped == "strategic_air={":
                captures["strategic_air"].append(line); starts["strategic_air"] = line_number
                depths["strategic_air"] = _brace_delta(line)
            elif captures["strategic_air"] and "strategic_air" not in ends:
                captures["strategic_air"].append(line); depths["strategic_air"] += _brace_delta(line)
                if depths["strategic_air"] == 0:
                    ends["strategic_air"] = line_number

            if not captures["country"] and stripped == f"\t{country_tag}={{" and current_top == "countries":
                captures["country"].append(line); starts["country"] = line_number
                depths["country"] = _brace_delta(line)
            elif captures["country"] and "country" not in ends:
                captures["country"].append(line); depths["country"] += _brace_delta(line)
                if depths["country"] == 0:
                    ends["country"] = line_number

            for token in re.findall(r"__unknown_0x([0-9a-fA-F]+)", line):
                token = f"{int(token, 16):04x}"
                row = unknown.setdefault(token, {"token_id": "0x" + token, "occurrences": 0, "scopes": {}})
                row["occurrences"] += 1
                scope = f"countries/{country_tag}" if captures["country"] and "country" not in ends else current_top
                row["scopes"][scope] = row["scopes"].get(scope, 0) + 1

    _require(all(captures.values()), "melt is missing country, equipment, or strategic-air blocks")
    _require(all(key in ends for key in captures), "melt contains a truncated selected block")
    evidence: dict[str, Any] = {}
    for key, lines in captures.items():
        raw = "".join(lines)
        evidence[key] = {
            "start_line": starts[key], "end_line": ends[key],
            "bytes_utf8": len(raw.encode("utf-8")),
            "sha256_utf8": sha256(raw.encode("utf-8")).hexdigest(),
        }
    unknown_rows = tuple(
        {"token_id": row["token_id"], "occurrences": row["occurrences"],
         "scopes": dict(sorted(row["scopes"].items()))}
        for row in sorted(unknown.values(), key=lambda x: x["token_id"])
    )
    return _MeltedExtract(
        metadata=dict(metadata), country_text="".join(captures["country"]),
        equipment_text="".join(captures["equipments"]),
        strategic_air_text="".join(captures["strategic_air"]),
        evidence=evidence, unknown_tokens=unknown_rows,
    )


def _parse_version(raw: str) -> dict[str, str]:
    text = raw.strip().strip('"')
    match = re.fullmatch(r"(.+) v(\d+\.\d+\.\d+\.\d+)\.([0-9A-Za-z]+) \(([0-9A-Za-z]+)\)", text)
    _require(match is not None, "unrecognized HOI4 build string")
    return {"raw": text, "release_name": match.group(1), "game_version": match.group(2),
            "build": match.group(3), "checksum": match.group(4)}


def _parse_game_date(raw: str) -> tuple[str, int]:
    try:
        clock = Hoi4SerializedClock.from_raw_label(raw)
    except ValueError as exc:
        raise BinarySaveImportError(str(exc)) from exc
    return clock.source_date, clock.source_hour


def _equipment_registry(block: Block) -> dict[int, dict[str, Any]]:
    result: dict[int, dict[str, Any]] = {}
    for assignment in block.assignments():
        if not isinstance(assignment.value, Block):
            continue
        item = assignment.value
        id_block = item.getone("id")
        if not isinstance(id_block, Block):
            continue
        raw_id = _id_value(id_block, "equipment.id")
        row = {
            "equipment_id": raw_id,
            "archetype": assignment.key,
            "name": _value(item, "name"),
            "creator": _value(item, "creator"),
            "version": _value(item, "version"),
            "obsolete": _value(item, "obsolete"),
            "parent_version": _value(item, "parent_version"),
        }
        modules = item.getone("modules")
        if isinstance(modules, Block):
            row["modules"] = to_python(modules)
        result[raw_id] = {k: v for k, v in row.items() if v is not None}
    return result


def _equipment_amounts(value: Any) -> list[dict[str, Any]]:
    outer = _as_block(value, "equipment amounts")
    rows = []
    for item in outer.getall("equipment"):
        entry = _as_block(item, "equipment entry")
        rows.append({"equipment_id": _id_value(entry.getone("id"), "equipment id"),
                     "amount": _finite(_value(entry, "amount"), "equipment amount")})
    return rows


def _attach_models(rows: Sequence[Mapping[str, Any]], registry: Mapping[int, Mapping[str, Any]]) -> tuple[dict[str, Any], ...]:
    out = []
    for raw in rows:
        row = deepcopy(dict(raw))
        model = registry.get(int(row["equipment_id"]))
        row["model"] = None if model is None else deepcopy(dict(model))
        out.append(row)
    return tuple(out)


def _parse_country(country_text: str) -> tuple[str, dict[str, Any], set[int]]:
    root = ClausewitzParser().parse(country_text)
    assignments = root.assignments()
    _require(len(assignments) == 1 and isinstance(assignments[0].value, Block), "country block is malformed")
    tag = assignments[0].key
    country = assignments[0].value
    politics = _as_block(country.getone("politics"), "politics")
    ideas_value = politics.getone("ideas")
    ideas = tuple(str(scalar(x)) for x in _as_block(ideas_value, "politics.ideas").bare_values())
    focus = _as_block(country.getone("focus"), "focus")
    completed_focuses = tuple(str(scalar(x)) for x in focus.getall("completed"))
    technology = _as_block(country.getone("technology"), "technology")
    techs = _as_block(technology.getone("technologies"), "technology.technologies")
    completed_technologies: list[dict[str, Any]] = []
    active_technologies: list[dict[str, Any]] = []
    for assignment in techs.assignments():
        if not isinstance(assignment.value, Block):
            continue
        raw = to_python(assignment.value)
        row = {"technology": assignment.key, **raw}
        if "level" in raw:
            completed_technologies.append(row)
        elif raw.get("date") == "1.1.1.1":
            active_technologies.append(row)
    slots = _as_block(technology.getone("slots"), "technology.slots")
    slot_factors = {
        assignment.key: _finite(_value(_as_block(assignment.value, "research slot"), "points_factor"), "points_factor")
        for assignment in slots.assignments()
    }
    for row in active_technologies:
        if row["technology"] in slot_factors:
            row["points_factor"] = slot_factors[row["technology"]]

    production = _as_block(country.getone("production"), "production")
    lines: list[dict[str, Any]] = []
    used_ids: set[int] = set()
    for line in production.getall("military_lines"):
        item = _as_block(line, "military production line")
        equipment_id = _id_value(item.getone("equipment_variant_index"), "equipment_variant_index")
        used_ids.add(equipment_id)
        efficiencies = [float(scalar(x)) for x in _as_block(item.getone("factory_efficiencies"), "factory_efficiencies").bare_values()]
        lines.append({
            "line_id": _id_value(item.getone("id"), "military line id"),
            "equipment_id": equipment_id,
            "priority": int(_value(item, "priority")),
            "active_factories": int(_value(item, "active_factories", 0)),
            "queued_factories": int(_value(item, "queued_factories", 0)),
            "requested_factories": int(_value(item, "requested_factories", 0)),
            "produced_progress": _finite(_value(item, "produced"), "line produced progress"),
            "speed": _finite(_value(item, "speed"), "line speed"),
            "cost": _finite(_value(item, "cost"), "line cost"),
            "factory_efficiencies": efficiencies,
        })
    stock_rows = _equipment_amounts(_as_block(production.getone("equipments"), "production.equipments"))
    used_ids.update(int(x["equipment_id"]) for x in stock_rows)
    xp = _as_block(country.getone("experience_status"), "experience_status")
    manpower = _as_block(country.getone("manpower"), "manpower")
    units = _as_block(country.getone("units"), "units")
    deployment = _as_block(country.getone("deployment"), "deployment")
    observed = {
        "politics": {
            "political_power": _finite(_value(politics, "political_power"), "political_power"),
            "ruling_party": str(_value(politics, "ruling_party")),
            "ideas": list(ideas),
        },
        "public_support": {
            "stability": _finite(_value(country, "stability"), "stability"),
            "war_support": _finite(_value(country, "war_support"), "war_support"),
        },
        "manpower": {
            "raw_ratio": _finite(_value(manpower, "ratio"), "manpower.ratio"),
            "semantic_status": "OBSERVED_EXACT_RAW_FIELD; mapping to Force free_manpower is unsupported",
        },
        "focus": {
            "completed": list(completed_focuses),
            "current": str(_value(focus, "current")),
            "progress": _finite(_value(focus, "progress"), "focus.progress"),
            "paused": bool(_value(focus, "paused")),
        },
        "research": {
            "research_slots": int(_value(country, "research_slot")),
            "original_research_slots": int(_value(country, "original_research_slots")),
            "completed": completed_technologies,
            "active": active_technologies,
        },
        "experience": {
            "army": _finite(_value(xp, "army_experience"), "army_experience"),
            "navy": _finite(_value(xp, "navy_experience"), "navy_experience"),
            "air": _finite(_value(xp, "air_experience"), "air_experience"),
            "army_daily_training": _optional_finite(_value(xp, "army_experience_daily_training"), "army daily XP"),
            "navy_daily": _optional_finite(_value(xp, "navy_experience_daily"), "navy daily XP"),
            "air_daily": _optional_finite(_value(xp, "air_experience_daily"), "air daily XP"),
        },
        "forces": {
            "division_record_count": len(units.getall("division")),
            "fleet_record_count": len(units.getall("fleet")),
            "deployment_queue_record_count": len(deployment.getall("military_deployment_conveyor")),
            "mapping_status": "OBSERVED_EXACT counts; division/template/equipment owner mapping remains unsupported",
        },
        "economy": {
            "military_production_lines": lines,
            "equipment_stockpile": stock_rows,
            "country_buildings_raw": to_python(_as_block(country.getone("buildings"), "buildings")),
            "transition_status": "OBSERVED_EXACT current line values; NO_MODEL_SWITCH future transition remains unsupported",
        },
    }
    return tag, observed, used_ids


def _parse_air(strategic_text: str) -> tuple[dict[str, Any], set[int]]:
    root = ClausewitzParser().parse(strategic_text)
    strategic = _as_block(root.getone("strategic_air"), "strategic_air")
    bases: dict[int, dict[str, Any]] = {}
    for raw in strategic.getall("air_base"):
        base = _as_block(raw, "air_base")
        base_id = _id_value(base.getone("id"), "air_base.id")
        state_value = _value(base, "state")
        capacity_value = _value(base, "capacity")
        carrier_value = base.getone("carrier")
        carrier_id = _id_value(carrier_value, "air_base.carrier") if isinstance(carrier_value, Block) else None
        bases[base_id] = {
            "airbase_id": base_id,
            "state_id": None if state_value is None else int(state_value),
            "capacity": None if capacity_value is None else int(capacity_value),
            "is_carrier": carrier_id is not None,
            "carrier_unit_id": carrier_id,
        }
    return {"_strategic": strategic, "_bases": bases}, set()


def _country_air_owner(parsed: Mapping[str, Any], tag: str) -> "ObservedOperationalAirOwnerState":
    strategic = parsed["_strategic"]
    bases = parsed["_bases"]
    country_air = _as_block(strategic.getone(tag), f"strategic_air.{tag}")
    wings: list[dict[str, Any]] = []
    pools: list[dict[str, Any]] = []
    referenced_bases: set[int] = set()
    for pool_index, raw_pool in enumerate(country_air.getall("air_wing_pool")):
        pool = _as_block(raw_pool, "air_wing_pool")
        base_id = _id_value(pool.getone("air_base"), "air_wing_pool.air_base")
        referenced_bases.add(base_id)
        role = str(_value(pool, "definition"))
        pool_wings = pool.getall("air_wings")
        pools.append({"pool_index": pool_index, "role": role, "airbase_id": base_id,
                      "wing_count": len(pool_wings)})
        for raw_wing in pool_wings:
            wing = _as_block(raw_wing, "air_wings")
            mission = _as_block(wing.getone("mission"), "air_wings.mission")
            equipment = tuple(_equipment_amounts(_as_block(wing.getone("equipment"), "air_wings.equipment")))
            rows = [x for x in equipment if float(x["amount"]) != 0.0]
            wing_row = {
                "wing_id": _id_value(wing.getone("id"), "air_wing.id"),
                "name": str(_value(wing, "name")),
                "role": role,
                "airbase_id": base_id,
                "aircraft_count": int(_value(wing, "count")),
                "experience": _finite(_value(wing, "experience"), "air wing experience"),
                "manpower": _finite(_value(wing, "manpower"), "air wing manpower"),
                "reinforcement_setting": int(_value(wing, "reinforcement_setting")),
                "priority": int(_value(wing, "priority")),
                "mission": {
                    "type": _value(mission, "type"),
                    "active": bool(_value(mission, "active")),
                    "executing_mission": _value(mission, "executing_mission"),
                    "effectiveness": _value(mission, "effectiveness"),
                    "effective_planes_count": _value(mission, "effective_planes_count"),
                    "strategic_region": _value(mission, "strategic_region"),
                    "region_change_penalty": _value(mission, "region_change_penalty"),
                    "stop_training_at_max_xp": _value(mission, "stop_training_at_max_xp"),
                },
                "equipment": list(equipment),
                "nonzero_equipment": rows,
            }
            wings.append(wing_row)
    selected_bases = []
    for base_id in sorted(referenced_bases):
        _require(base_id in bases, f"wing pool references missing airbase {base_id}")
        selected_bases.append(deepcopy(bases[base_id]))
    return ObservedOperationalAirOwnerState(
        country_tag=tag, airbases=tuple(selected_bases), pools=tuple(pools), wings=tuple(wings)
    )


@dataclass(frozen=True, slots=True)
class ObservedOperationalAirOwnerState:
    country_tag: str
    airbases: tuple[Mapping[str, Any], ...]
    pools: tuple[Mapping[str, Any], ...]
    wings: tuple[Mapping[str, Any], ...]
    schema_version: int = OBSERVED_AIR_SCHEMA
    status: str = OBSERVED_AIR_STATUS
    boundary: str = (
        "OBSERVED-EXACT current save airbase, wing, equipment, mission, XP, manpower, "
        "priority and reinforcement fields; future transfer, reinforcement, exercise, "
        "accident, readiness and combat transitions are unsupported"
    )
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        _require(len(self.country_tag) == 3 and self.country_tag == self.country_tag.upper(),
                 "observed-air country tag must be canonical")
        _require(len({int(x["airbase_id"]) for x in self.airbases}) == len(self.airbases),
                 "observed-air base IDs must be unique")
        _require(len({int(x["wing_id"]) for x in self.wings}) == len(self.wings),
                 "observed-air wing IDs must be unique")
        _require(sum(int(x["wing_count"]) for x in self.pools) == len(self.wings),
                 "observed-air pool/wing counts disagree")

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = "observedairowner-" + _digest(self.to_dict(include_fingerprint=False))[:24]
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version, "status": self.status, "boundary": self.boundary,
            "country_tag": self.country_tag,
            "airbases": [deepcopy(dict(x)) for x in self.airbases],
            "pools": [deepcopy(dict(x)) for x in self.pools],
            "wings": [deepcopy(dict(x)) for x in self.wings],
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "ObservedOperationalAirOwnerState":
        _require(int(raw.get("schema_version", -1)) == OBSERVED_AIR_SCHEMA, "unsupported observed-air schema")
        owner = cls(
            country_tag=str(raw["country_tag"]),
            airbases=tuple(deepcopy(dict(x)) for x in raw.get("airbases", ())),
            pools=tuple(deepcopy(dict(x)) for x in raw.get("pools", ())),
            wings=tuple(deepcopy(dict(x)) for x in raw.get("wings", ())),
            status=str(raw.get("status", OBSERVED_AIR_STATUS)),
            boundary=str(raw.get("boundary", cls.__dataclass_fields__["boundary"].default)),
        )
        _require(raw.get("fingerprint") in (None, owner.fingerprint), "observed-air fingerprint mismatch")
        return owner


@dataclass(frozen=True, slots=True)
class IronmanSaveImportReceipt:
    raw_save_sha256: str
    raw_save_bytes: int
    raw_magic: str
    external_filename: str
    build: Mapping[str, Any]
    country_tag: str
    save_date: str
    save_hour: int
    decoder_provenance: Mapping[str, Any]
    decoder_exit_code: int
    melted_sha256: str
    melted_bytes: int
    extraction_evidence: Mapping[str, Any]
    observed_state: Mapping[str, Any]
    observed_air_owner: Mapping[str, Any]
    unknown_tokens: tuple[Mapping[str, Any], ...]
    unsupported_material_paths: tuple[str, ...]
    schema_version: int = SAVE_IMPORT_SCHEMA
    version: str = SAVE_IMPORT_VERSION
    status: str = SAVE_IMPORT_STATUS
    boundary: str = SAVE_IMPORT_BOUNDARY
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        _require(re.fullmatch(r"[0-9a-f]{64}", self.raw_save_sha256) is not None, "invalid raw save SHA-256")
        _require(self.raw_save_bytes >= 8 and self.raw_magic == "HOI4bin5", "receipt is not a HOI4bin5 save")
        _require(self.country_tag == self.country_tag.upper() and len(self.country_tag) == 3, "invalid receipt country")
        try:
            date.fromisoformat(self.save_date)
        except Exception as exc:
            raise BinarySaveImportError("invalid receipt save date") from exc
        _require(1 <= self.save_hour <= 24, "invalid receipt save hour")
        _require(str(self.build.get("game_version", "")).startswith("1.19.2."), "receipt is outside HOI4 1.19.2")
        air = ObservedOperationalAirOwnerState.from_mapping(self.observed_air_owner)
        _require(air.country_tag == self.country_tag, "observed-air receipt country differs")

    @property
    def clock(self) -> Hoi4SerializedClock:
        return Hoi4SerializedClock.from_legacy_schema1(self.save_date, self.save_hour)

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = "ironmansaveimport-" + _digest(self.to_dict(include_fingerprint=False))[:24]
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version, "version": self.version,
            "status": self.status, "boundary": self.boundary,
            "raw_save_sha256": self.raw_save_sha256, "raw_save_bytes": self.raw_save_bytes,
            "raw_magic": self.raw_magic, "external_filename": self.external_filename,
            "build": deepcopy(dict(self.build)), "country_tag": self.country_tag,
            "save_date": self.save_date, "save_hour": self.save_hour,
            "decoder_provenance": deepcopy(dict(self.decoder_provenance)),
            "decoder_exit_code": self.decoder_exit_code,
            "melted_sha256": self.melted_sha256, "melted_bytes": self.melted_bytes,
            "extraction_evidence": deepcopy(dict(self.extraction_evidence)),
            "observed_state": deepcopy(dict(self.observed_state)),
            "observed_air_owner": deepcopy(dict(self.observed_air_owner)),
            "unknown_tokens": [deepcopy(dict(x)) for x in self.unknown_tokens],
            "unsupported_material_paths": list(self.unsupported_material_paths),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "IronmanSaveImportReceipt":
        _require(int(raw.get("schema_version", -1)) == SAVE_IMPORT_SCHEMA, "unsupported save-import schema")
        receipt = cls(
            raw_save_sha256=str(raw["raw_save_sha256"]), raw_save_bytes=int(raw["raw_save_bytes"]),
            raw_magic=str(raw["raw_magic"]), external_filename=str(raw["external_filename"]),
            build=deepcopy(dict(raw["build"])), country_tag=str(raw["country_tag"]),
            save_date=str(raw["save_date"]), save_hour=int(raw["save_hour"]),
            decoder_provenance=deepcopy(dict(raw["decoder_provenance"])),
            decoder_exit_code=int(raw["decoder_exit_code"]), melted_sha256=str(raw["melted_sha256"]),
            melted_bytes=int(raw["melted_bytes"]), extraction_evidence=deepcopy(dict(raw["extraction_evidence"])),
            observed_state=deepcopy(dict(raw["observed_state"])),
            observed_air_owner=deepcopy(dict(raw["observed_air_owner"])),
            unknown_tokens=tuple(deepcopy(dict(x)) for x in raw.get("unknown_tokens", ())),
            unsupported_material_paths=tuple(map(str, raw.get("unsupported_material_paths", ()))),
            version=str(raw.get("version", SAVE_IMPORT_VERSION)), status=str(raw.get("status", SAVE_IMPORT_STATUS)),
            boundary=str(raw.get("boundary", SAVE_IMPORT_BOUNDARY)),
        )
        _require(raw.get("fingerprint") in (None, receipt.fingerprint), "save-import fingerprint mismatch")
        return receipt


def parse_melted_hoi4_save(
    melted_path: str | Path, *, raw_save_sha256: str, raw_save_bytes: int,
    external_filename: str, decoder_provenance: Mapping[str, Any], decoder_exit_code: int,
    expected_country: str | None = None, expected_version_prefix: str = "1.19.2.",
) -> IronmanSaveImportReceipt:
    path = Path(melted_path)
    _require(path.is_file(), "melted save is absent")
    metadata_probe: dict[str, str] = {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        _require(handle.readline().rstrip("\r\n") == "HOI4txt", "melted save has wrong magic")
        for _ in range(64):
            line = handle.readline()
            if not line:
                break
            match = re.match(r'^([^=\s]+)=(.*)$', line.rstrip("\r\n"))
            if match and not match.group(2).startswith("{"):
                metadata_probe[match.group(1)] = match.group(2)
    country_tag = metadata_probe.get("player", "").strip('"')
    _require(len(country_tag) == 3 and country_tag == country_tag.upper(), "melted save lacks canonical player country")
    if expected_country is not None:
        _require(country_tag == expected_country, "save country differs from expected country")
    extract = _extract_melted(path, country_tag)
    build = _parse_version(extract.metadata.get("version", ""))
    _require(build["game_version"].startswith(expected_version_prefix), "save game version is unsupported")
    save_date, save_hour = _parse_game_date(extract.metadata.get("date", ""))
    parsed_tag, observed, used_ids = _parse_country(extract.country_text)
    _require(parsed_tag == country_tag, "country block differs from player metadata")
    equipment_root = ClausewitzParser().parse(extract.equipment_text)
    registry = _equipment_registry(_as_block(equipment_root.getone("equipments"), "equipments"))
    air_parsed, _ = _parse_air(extract.strategic_air_text)
    air_owner = _country_air_owner(air_parsed, country_tag)
    for wing in air_owner.wings:
        used_ids.update(int(x["equipment_id"]) for x in wing["equipment"])
    economy = deepcopy(dict(observed["economy"]))
    observed["economy"] = economy
    missing_models = sorted(x for x in used_ids if x not in registry)
    observed["equipment_models"] = {
        str(equipment_id): deepcopy(dict(registry[equipment_id]))
        for equipment_id in sorted(used_ids) if equipment_id in registry
    }
    observed["air_reserve_stockpile"] = [
        deepcopy(row) for row in economy["equipment_stockpile"]
        if "plane" in str(registry.get(int(row["equipment_id"]), {}).get("archetype", ""))
    ]
    unsupported = [
        f"decoder/{x['token_id']}" for x in extract.unknown_tokens
        if x.get("scopes", {}).get(f"countries/{country_tag}", 0)
    ]
    unsupported.extend([
        f"countries/{country_tag}/manpower/ratio_semantics",
        f"countries/{country_tag}/units_to_force_owner",
        f"countries/{country_tag}/deployment_to_force_owner",
        f"countries/{country_tag}/construction_and_factory_owner",
        "future_transitions/operational_air/reinforcement_exercise_accidents_transfer",
    ])
    if missing_models:
        unsupported.append("equipments/unresolved_ids:" + ",".join(map(str, missing_models)))
    melted_sha = _file_sha256(path)
    evidence = deepcopy(dict(extract.evidence))
    evidence["raw_paths"] = {
        "politics": f"countries/{country_tag}/politics",
        "focus": f"countries/{country_tag}/focus",
        "research": f"countries/{country_tag}/technology",
        "production": f"countries/{country_tag}/production",
        "experience": f"countries/{country_tag}/experience_status",
        "air": f"strategic_air/{country_tag}/air_wing_pool",
        "equipment_registry": "equipments",
    }
    return IronmanSaveImportReceipt(
        raw_save_sha256=raw_save_sha256, raw_save_bytes=raw_save_bytes,
        raw_magic="HOI4bin5", external_filename=external_filename,
        build=build, country_tag=country_tag, save_date=save_date, save_hour=save_hour,
        decoder_provenance=deepcopy(dict(decoder_provenance)), decoder_exit_code=decoder_exit_code,
        melted_sha256=melted_sha, melted_bytes=path.stat().st_size,
        extraction_evidence=evidence, observed_state=observed,
        observed_air_owner=air_owner.to_dict(), unknown_tokens=extract.unknown_tokens,
        unsupported_material_paths=tuple(sorted(set(unsupported))),
    )


class RakalyHoi4BinaryDecoder:
    def __init__(self, executable: str | Path, *, provenance: Mapping[str, Any] = RAKALY_0_8_19_PROVENANCE):
        self.executable = Path(executable)
        self.provenance = deepcopy(dict(provenance))

    def _verify(self) -> None:
        _require(self.executable.is_file(), "Rakaly decoder executable is absent")
        _require(self.executable.stat().st_size == int(self.provenance["executable_bytes"]),
                 "Rakaly executable byte count differs from pinned provenance")
        _require(_file_sha256(self.executable) == self.provenance["executable_sha256"],
                 "Rakaly executable SHA-256 differs from pinned provenance")
        result = subprocess.run([str(self.executable), "--version"], capture_output=True, text=True, check=False)
        _require(result.returncode == 0 and result.stdout.strip() == self.provenance["version"],
                 "Rakaly executable version differs from pinned provenance")

    def import_save(
        self, save_path: str | Path, *, expected_sha256: str | None = None,
        expected_country: str | None = None, expected_version_prefix: str = "1.19.2.",
        persist_melt_path: str | Path | None = None,
    ) -> IronmanSaveImportReceipt:
        self._verify()
        source = Path(save_path)
        kind = detect_hoi4_save_type(source)
        _require(kind["save_type"] == "HOI4BIN5_BINARY", "binary Ironman importer requires HOI4bin5")
        raw_hash = _file_sha256(source)
        if expected_sha256 is not None:
            _require(raw_hash == expected_sha256, "raw save SHA-256 differs from bound fixture")
        with tempfile.TemporaryDirectory(prefix="hoi4-v085-melt-") as temp:
            output = Path(temp) / "melted.hoi4"
            args = [str(self.executable), "melt", str(source), "--format", "hoi4",
                    "--unknown-key", "stringify", "--out", str(output)]
            result = subprocess.run(args, capture_output=True, text=True, check=False)
            _require(result.returncode in (0, 1), f"Rakaly failed with exit code {result.returncode}: {result.stderr.strip()}")
            _require(output.is_file() and output.stat().st_size > 8, "Rakaly did not produce a complete melt candidate")
            if result.returncode == 1:
                stderr_lines = [x.strip().lower() for x in result.stderr.splitlines() if x.strip()]
                _require(stderr_lines and all(re.fullmatch(r"[0-9a-f]{4}", x) for x in stderr_lines),
                         "Rakaly returned an unrecognized decoder error")
                allowed = self.provenance.get("allowed_exit1_unknown_token_ids")
                if allowed is not None:
                    allowed_ids = {str(x).lower().removeprefix("0x") for x in allowed}
                    _require(all(x in allowed_ids for x in stderr_lines),
                             "Rakaly returned an unresolved token outside the pinned known-token policy")
            if persist_melt_path is not None:
                persisted = Path(persist_melt_path)
                persisted.parent.mkdir(parents=True, exist_ok=True)
                persisted.write_bytes(output.read_bytes())
            return parse_melted_hoi4_save(
                output, raw_save_sha256=raw_hash, raw_save_bytes=kind["bytes"],
                external_filename=source.name, decoder_provenance=self.provenance,
                decoder_exit_code=result.returncode, expected_country=expected_country,
                expected_version_prefix=expected_version_prefix,
            )


@dataclass(frozen=True, slots=True)
class ObservedStateReconciliation:
    import_receipt: Mapping[str, Any]
    source_machine_owner: Mapping[str, Any] | None
    discrepancies: tuple[Mapping[str, Any], ...]
    canonical_playalong_owner: Mapping[str, Any] | None
    search_blockers: tuple[str, ...]
    schema_version: int = RECONCILIATION_SCHEMA
    status: str = RECONCILIATION_STATUS
    boundary: str = (
        "Observed supported values supersede stale predictions and disagreements remain explicit; "
        "existing replay/search entry is permitted only when a complete canonical PlayalongOwnerState "
        "is present and no unsupported material blockers remain"
    )
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        receipt = IronmanSaveImportReceipt.from_mapping(self.import_receipt)
        classes = {"EXACT_MATCH", "OBSERVED_PLAYER_DIVERGENCE", "OBSERVED_REPLACEMENT_SUPPORTED",
                   "UNSUPPORTED_MATERIAL_DISCREPANCY"}
        _require(all(str(x.get("classification")) in classes for x in self.discrepancies),
                 "reconciliation contains an unknown classification")
        if self.canonical_playalong_owner is not None:
            from .playalong_owner_checkpoint import PlayalongOwnerState
            owner = PlayalongOwnerState.from_mapping(self.canonical_playalong_owner)
            _require(owner.country_tag == receipt.country_tag and owner.checkpoint_date == receipt.save_date,
                     "canonical reconciled owner is not anchored to imported country/date")
        _require(not (self.canonical_playalong_owner is not None and self.search_blockers),
                 "searchable reconciled state cannot retain blockers")

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = "observedreconciliation-" + _digest(self.to_dict(include_fingerprint=False))[:24]
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    @property
    def can_enter_search(self) -> bool:
        return self.canonical_playalong_owner is not None and not self.search_blockers

    def assert_current(self, expected_reconciliation_fingerprint: str) -> None:
        if expected_reconciliation_fingerprint != self.fingerprint:
            raise StaleObservedOwnerError("expected owner/advice is stale after observed-state reconciliation")

    def to_search_owner(self, *, expected_reconciliation_fingerprint: str):
        self.assert_current(expected_reconciliation_fingerprint)
        _require(self.can_enter_search, "reconciled save cannot enter exact replay/search while material blockers remain")
        from .playalong_owner_checkpoint import PlayalongOwnerState
        return PlayalongOwnerState.from_mapping(self.canonical_playalong_owner)

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version, "status": self.status, "boundary": self.boundary,
            "import_receipt": deepcopy(dict(self.import_receipt)),
            "source_machine_owner": None if self.source_machine_owner is None else deepcopy(dict(self.source_machine_owner)),
            "discrepancies": [deepcopy(dict(x)) for x in self.discrepancies],
            "canonical_playalong_owner": None if self.canonical_playalong_owner is None else deepcopy(dict(self.canonical_playalong_owner)),
            "search_blockers": list(self.search_blockers),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "ObservedStateReconciliation":
        _require(int(raw.get("schema_version", -1)) == RECONCILIATION_SCHEMA, "unsupported reconciliation schema")
        result = cls(
            import_receipt=deepcopy(dict(raw["import_receipt"])),
            source_machine_owner=None if raw.get("source_machine_owner") is None else deepcopy(dict(raw["source_machine_owner"])),
            discrepancies=tuple(deepcopy(dict(x)) for x in raw.get("discrepancies", ())),
            canonical_playalong_owner=None if raw.get("canonical_playalong_owner") is None else deepcopy(dict(raw["canonical_playalong_owner"])),
            search_blockers=tuple(map(str, raw.get("search_blockers", ()))),
            status=str(raw.get("status", RECONCILIATION_STATUS)),
            boundary=str(raw.get("boundary", cls.__dataclass_fields__["boundary"].default)),
        )
        _require(raw.get("fingerprint") in (None, result.fingerprint), "reconciliation fingerprint mismatch")
        return result


def reconcile_observed_save(
    receipt_value: IronmanSaveImportReceipt | Mapping[str, Any], machine_owner: Any | None,
    *, canonical_replacement_owner: Any | None = None,
) -> ObservedStateReconciliation:
    receipt = receipt_value if isinstance(receipt_value, IronmanSaveImportReceipt) else IronmanSaveImportReceipt.from_mapping(receipt_value)
    source_raw = None
    discrepancies: list[dict[str, Any]] = []
    if machine_owner is None:
        discrepancies.append({"path": "campaign/root", "classification": "OBSERVED_REPLACEMENT_SUPPORTED",
                              "predicted": None, "observed": receipt.fingerprint,
                              "reason": "observed canonical owner created without a same-date machine prediction"})
    else:
        from .playalong_owner_checkpoint import PlayalongOwnerState
        machine = machine_owner if isinstance(machine_owner, PlayalongOwnerState) else PlayalongOwnerState.from_mapping(machine_owner)
        source_raw = machine.to_dict()
        for path, predicted, observed in (
            ("country_tag", machine.country_tag, receipt.country_tag),
            ("checkpoint_date", machine.checkpoint_date, receipt.save_date),
            ("focus_history", list(machine.focus_history), receipt.observed_state["focus"]["completed"]),
        ):
            discrepancies.append({
                "path": path,
                "classification": "EXACT_MATCH" if predicted == observed else "OBSERVED_PLAYER_DIVERGENCE",
                "predicted": deepcopy(predicted), "observed": deepcopy(observed),
            })
        machine_air = machine.operational_air_owner
        observed_air = ObservedOperationalAirOwnerState.from_mapping(receipt.observed_air_owner)
        predicted_count = None if machine_air is None else len(machine_air.get("wings", ()))
        discrepancies.append({
            "path": "operational_air/wings",
            "classification": "OBSERVED_PLAYER_DIVERGENCE" if predicted_count != len(observed_air.wings) else "EXACT_MATCH",
            "predicted": predicted_count, "observed": len(observed_air.wings),
            "reason": "current observed air state replaces assumptions at the observation boundary",
        })

    replacement_raw = None
    blockers = list(receipt.unsupported_material_paths)
    if canonical_replacement_owner is not None:
        from .playalong_owner_checkpoint import PlayalongOwnerState
        replacement = canonical_replacement_owner if isinstance(canonical_replacement_owner, PlayalongOwnerState) else PlayalongOwnerState.from_mapping(canonical_replacement_owner)
        _require(replacement.country_tag == receipt.country_tag and replacement.checkpoint_date == receipt.save_date,
                 "replacement owner is not anchored to observed country/date")
        _require(list(replacement.focus_history) == receipt.observed_state["focus"]["completed"],
                 "replacement owner focus history differs from observed save")
        # v0.86 may bind the frozen v0.85 receipt to a richer observed-save owner.
        # Only paths explicitly dispositioned by that canonical component can stop
        # being reconciliation blockers.  Calls without the optional component keep
        # the byte/fingerprint-identical v0.85 behavior.
        if replacement.save_root_owner is not None:
            from .save_rooted_playalong import SaveRootedObservedOwnerState
            save_root = SaveRootedObservedOwnerState.from_mapping(replacement.save_root_owner)
            _require(save_root.receipt_fingerprint == receipt.fingerprint,
                     "replacement save-root owner belongs to a different import receipt")
            covered = set(save_root.resolved_material_paths)
            blockers = [path for path in blockers if path not in covered]
        _require(not blockers, "replacement owner cannot suppress unsupported material save state")
        replacement_raw = replacement.to_dict()
        discrepancies.append({"path": "campaign/owner", "classification": "OBSERVED_REPLACEMENT_SUPPORTED",
                              "predicted": None if machine_owner is None else machine.fingerprint,
                              "observed": replacement.fingerprint})
    for path in blockers:
        discrepancies.append({"path": path, "classification": "UNSUPPORTED_MATERIAL_DISCREPANCY",
                              "predicted": None, "observed": "present_or_semantics_unresolved"})
    return ObservedStateReconciliation(
        import_receipt=receipt.to_dict(), source_machine_owner=source_raw,
        discrepancies=tuple(discrepancies), canonical_playalong_owner=replacement_raw,
        search_blockers=tuple(blockers),
    )


__all__ = [
    "SAVE_IMPORT_SCHEMA", "SAVE_IMPORT_VERSION", "SAVE_IMPORT_STATUS", "SAVE_IMPORT_BOUNDARY",
    "RAKALY_0_8_19_PROVENANCE", "RAKALY_0_8_19_LINUX_MUSL_PROVENANCE",
    "BinarySaveImportError", "StaleObservedOwnerError",
    "detect_hoi4_save_type", "ObservedOperationalAirOwnerState", "IronmanSaveImportReceipt",
    "RakalyHoi4BinaryDecoder", "ObservedStateReconciliation", "parse_melted_hoi4_save",
    "reconcile_observed_save",
]
