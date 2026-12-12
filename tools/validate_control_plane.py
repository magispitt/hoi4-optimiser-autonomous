from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

required = [
    "PROJECT_STATE.json",
    "OPEN_ISSUES.json",
    "RUN_RECEIPT_SCHEMA.json",
    "SEED_METADATA.json",
    "MISSING_ARTIFACTS.json",
]
for name in required:
    path = ROOT / name
    if not path.is_file():
        raise SystemExit(f"missing required control file: {name}")
    json.loads(path.read_text(encoding="utf-8"))

state = json.loads((ROOT / "PROJECT_STATE.json").read_text(encoding="utf-8"))
if state["authoritative_release"]["version"] != "v0.89":
    raise SystemExit("certified baseline unexpectedly changed")
if state["current_milestone"] != "v0.90":
    raise SystemExit("unexpected current milestone")
policy = state["policy"]
for key in (
    "new_gameplay_capture_allowed",
    "modify_certified_v089_in_place",
    "self_certification_allowed",
    "planning_approximation_may_be_promoted_to_exact_without_independent_evidence",
    "frozen_specialist_designers_may_be_modified_without_concrete_defect",
):
    if policy.get(key) is not False:
        raise SystemExit(f"unsafe policy enabled: {key}")

backlog = json.loads((ROOT / "CAPTURE_BACKLOG.json").read_text(encoding="utf-8"))
ids = [entry.get("id") for entry in backlog["entries"]]
if len(ids) != len(set(ids)):
    raise SystemExit("CAPTURE_BACKLOG.json has duplicate entry ids")
for entry in backlog["entries"]:
    missing = [key for key in backlog["entry_fields"] if not entry.get(key)]
    if missing:
        raise SystemExit(f"CAPTURE_BACKLOG.json {entry.get('id')} missing entry_fields: {missing}")

print("CONTROL_PLANE_OK")
print("full_seed_payload_in_github=", state["bootstrap"]["full_seed_payload_in_github"])
