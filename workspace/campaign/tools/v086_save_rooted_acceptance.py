from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

from hoi4_campaign_orchestrator.binary_save_import import (
    IronmanSaveImportReceipt,
    reconcile_observed_save,
)
from hoi4_campaign_orchestrator.save_rooted_playalong import (
    ExactSaveRootedSliceEngine,
    SaveRootedObservedOwnerState,
    build_save_rooted_playalong_owner,
    exact_split_resume_check,
)


def build(package_root: Path, melted_save: Path) -> dict:
    v085 = json.loads(
        (package_root / "reference/V085_IRONMAN_SAVE_ACCEPTANCE_1.19.2.json").read_text(
            encoding="utf-8"
        )
    )
    receipt = IronmanSaveImportReceipt.from_mapping(v085["receipt"])
    owner = build_save_rooted_playalong_owner(receipt, melted_save)
    root = SaveRootedObservedOwnerState.from_mapping(owner.save_root_owner)
    reconciliation = reconcile_observed_save(receipt, None, canonical_replacement_owner=owner)
    search_owner = reconciliation.to_search_owner(
        expected_reconciliation_fingerprint=reconciliation.fingerprint
    )
    search = ExactSaveRootedSliceEngine().search(
        search_owner, expected_owner_fingerprint=search_owner.fingerprint
    )
    body = {
        "release": "v0.86",
        "release_name": "FULL SAVE-ROOTED PLAYALONG OWNER — FIRST REAL VERTICAL SLICE",
        "status": "STABLE_ACCEPTANCE",
        "root_owner": owner.to_dict(), "save_root": root.to_dict(),
        "reconciliation": reconciliation.to_dict(), "search": search,
        "split_resume": exact_split_resume_check(search_owner),
        "predecessor_guards": {
            "v085_receipt": receipt.fingerprint,
            "v085_air": receipt.observed_air_owner["fingerprint"],
            "v085_reconciliation": v085["reconciliation"]["fingerprint"],
            "v085_acceptance": v085["fingerprint"],
        },
        "summary": {
            "date": root.save_date, "hour": root.save_hour,
            "active_research": len(root.research_owner["active_slots"]),
            "construction_lines": len(root.macro_owner["construction_lines"]),
            "military_lines": len(root.macro_owner["military_production_lines"]),
            "naval_lines": len(root.macro_owner["naval_production_lines"]),
            "divisions": root.force_owner["division_count"],
            "templates": len(root.force_owner["templates"]),
            "deployment_conveyors": root.force_owner["deployment_conveyor_count"],
            "airbases": len(root.operational_air_owner["airbases"]),
            "air_wings": len(root.operational_air_owner["wings"]),
            "free_manpower": root.manpower_owner["free_manpower"],
        },
    }
    body["fingerprint"] = "saverootedacceptance-" + sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return body


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("melted_save", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    result = build(root, args.melted_save)
    text = json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
