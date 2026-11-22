#!/usr/bin/env python3
from __future__ import annotations
import argparse, copy, json
from pathlib import Path

MISPLACED_REQUIRED_FIELDS = (
    "active_bop_state","active_dlc_ids","active_dynamic_instances","active_identifiers",
    "active_persistent_effects","active_subjects","equipment_model_types","game_rules",
    "line_bindings","mio_instances","runtime_mio_source_id_map","variable_values",
)
V2_ID = "hoi4-shared:chat1-preturn-factory-modifier-snapshot-schema-2"
V2_TITLE = "Chat 1 rooted PRE-TURN factory-modifier source-side observation contract v2"
V2_DESCRIPTION_SUFFIX = (
    " Structural v2 repair: all required instance fields are declared under root "
    "properties; v1 is preserved unchanged as source evidence."
)

def build_v2(v1: dict) -> dict:
    out = copy.deepcopy(v1)
    properties = out.setdefault("properties", {})
    if properties.get("additionalProperties") is False:
        del properties["additionalProperties"]
    missing = sorted(set(out.get("required", ())) - set(properties))
    if missing != sorted(MISPLACED_REQUIRED_FIELDS):
        raise ValueError(f"unexpected v1 required/properties mismatch: {missing!r}")
    for name in MISPLACED_REQUIRED_FIELDS:
        if name not in out:
            raise ValueError(f"v1 missing schema definition for {name!r}")
        properties[name] = out.pop(name)
    out["$id"] = V2_ID
    out["title"] = V2_TITLE
    out["description"] = (v1.get("description") or "") + V2_DESCRIPTION_SUFFIX
    return out

def canonical_bytes(value: dict) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")

def main() -> int:
    here = Path(__file__).resolve().parent
    p = argparse.ArgumentParser()
    p.add_argument("--source", default=str(here / "CHAT1_PRETURN_FACTORY_MODIFIER_SNAPSHOT_SCHEMA.json"))
    p.add_argument("--output", default=str(here / "CHAT1_PRETURN_FACTORY_MODIFIER_SNAPSHOT_SCHEMA_V2.json"))
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    rendered = canonical_bytes(build_v2(json.loads(Path(a.source).read_text(encoding="utf-8"))))
    output = Path(a.output)
    if a.check:
        if not output.is_file() or output.read_bytes() != rendered:
            raise SystemExit("generated v2 schema is missing, stale, or non-deterministic")
        print("CHAT1_SOURCE_CONTRACT_SCHEMA_V2_OK")
        return 0
    output.write_bytes(rendered)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
