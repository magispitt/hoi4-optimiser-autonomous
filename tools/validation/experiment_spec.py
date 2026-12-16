"""Experiment specification v1 (V01a): validation, lab cross-check and version guard.

Static checking only. Nothing here launches HOI4 or claims any in-game result. The lab scenario inside a spec is checked by the
laboratory's own ``validate_scenario`` (schema reuse, not a copy)."""
from __future__ import annotations

import importlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCHEMA_PATH = HERE / "experiment_schema.json"
LABS = ("land_lab", "air_lab", "naval_lab", "industry_lab", "research_lab")


class SpecError(ValueError):
    """Fail-closed validation error."""


def load_schema():
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _types(t):
    return t if isinstance(t, list) else [t]


def _is(value, t):
    if t == "object":
        return isinstance(value, dict)
    if t == "array":
        return isinstance(value, list)
    if t == "string":
        return isinstance(value, str)
    if t == "boolean":
        return isinstance(value, bool)
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if t == "null":
        return value is None
    raise SpecError(f"unsupported schema type {t!r}")


def check(value, schema, where="spec"):
    """Subset JSON-Schema validator; raises SpecError with the path of the first problem."""
    if "const" in schema and value != schema["const"]:
        raise SpecError(f"{where}: must equal {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        raise SpecError(f"{where}: {value!r} not in {schema['enum']}")
    if "type" in schema and not any(_is(value, t) for t in _types(schema["type"])):
        raise SpecError(f"{where}: expected {schema['type']}, got {type(value).__name__}")
    if isinstance(value, str) and "pattern" in schema and not re.search(schema["pattern"], value):
        raise SpecError(f"{where}: {value!r} does not match {schema['pattern']}")
    if _is(value, "number") and "minimum" in schema and value < schema["minimum"]:
        raise SpecError(f"{where}: {value} below minimum {schema['minimum']}")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                raise SpecError(f"{where}: missing required key {key!r}")
        for key, sub in value.items():
            if key in props:
                check(sub, props[key], f"{where}.{key}")
            elif schema.get("additionalProperties") is False:
                raise SpecError(f"{where}: unsupported key {key!r}; allowed: {sorted(props)}")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            raise SpecError(f"{where}: needs at least {schema['minItems']} item(s)")
        if "items" in schema:
            for i, item in enumerate(value):
                check(item, schema["items"], f"{where}[{i}]")


def validate_experiment(exp, check_lab=True):
    """Schema check plus the cross-field rules the subset schema cannot express."""
    check(exp, load_schema())
    if exp["id"][:-1] == exp["catalogue_id"] or exp["id"] == exp["catalogue_id"]:
        pass
    else:
        raise SpecError(f"id {exp['id']!r} is not catalogue_id {exp['catalogue_id']!r} or a lettered variant of it")
    lab = exp["lab_scenario"]
    if lab["lab"] == "NONE_YET":
        if not lab.get("gap"):
            raise SpecError("lab_scenario.gap is required when lab is NONE_YET")
    elif check_lab:
        mod = importlib.import_module(f"tools.approx.{lab['lab']}")
        try:
            mod.validate_scenario(lab["scenario"])
        except Exception as exc:  # the lab's own fail-closed error type
            raise SpecError(f"lab_scenario does not satisfy {lab['lab']}: {exc}") from exc
        sides = lab["scenario"].get("sides") or {}
        if any(isinstance(s, dict) and "research_schedule" in s for s in sides.values()):
            raise SpecError("lab_scenario may not name a research_schedule: an experiment pins its technologies "
                            "(assume_technologies)")
    pred = exp["prediction"]
    if pred["status"] == "REGISTERED" and not (pred.get("sha256") and pred.get("registered_commit")):
        raise SpecError("a REGISTERED prediction needs sha256 and registered_commit")
    for o in exp["measured_outcomes"]:
        if o.get("tolerance") is None:
            continue
        if o["tolerance"] < 0:
            raise SpecError(f"measured_outcomes {o['name']!r}: tolerance must be >= 0")
    manual = [i for i in exp["setup"]["interventions"] if i["class"] == "UNAVOIDABLE_SIDE_EFFECT"]
    if manual and not exp["known_limitations"]:
        raise SpecError("unavoidable side effects must also be listed in known_limitations")
    return exp


def check_game_versions(*items, allow_mismatch=False):
    """Registry-backed variant of ``require_same_game_version`` (V02b): returns the check result, and with
    ``allow_mismatch`` the labelled mismatch instead of raising. Callers must carry the banner into every output."""
    from tools.gamedata import registry
    try:
        return registry.check_versions(list(items), allow_mismatch)
    except registry.VersionError as exc:
        raise SpecError(str(exc)) from exc


def require_same_game_version(*items):
    """Guard against silently combining data from different game versions (directive section 11).

    Each item is an experiment spec, or any mapping with a ``game.version`` or ``game_version`` entry."""
    versions = set()
    for item in items:
        v = item.get("game", {}).get("version") if isinstance(item.get("game"), dict) else item.get("game_version")
        if not v:
            raise SpecError("an item has no game version; refusing to combine")
        versions.add(v)
    if len(versions) > 1:
        raise SpecError(f"VERSION_INCOMPATIBLE: refusing to combine game versions {sorted(versions)}")
    return versions.pop()
