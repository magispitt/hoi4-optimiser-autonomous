#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from reconstruct_complete_source import reconstruct_bundle

SEED_ROOT = "HOI4_OPTIMIZER_AUTONOMOUS_SEED_v090/"
LIVE_PREFIXES = ("archive/", "baseline/", "evidence/", "working/")

OVERLAYS = {
    "workspace/shared/src/hoi4_shared_context/macro_factory_owner.py": (
        "working/v090/shared_factory_owner/src/hoi4_shared_context/macro_factory_owner.py",
        "0a2b98e94227a3189661b48628caf3e6db2761c3288835f5a931a8e6c3163616",
    ),
    "workspace/shared/tests/test_v090_macro_factory_owner.py": (
        "working/v090/shared_factory_owner/tests/test_v090_macro_factory_owner.py",
        "2cad53356b204d3913faf880fbf75037fe3c5d4203ccca9d3068eb52563fb179",
    ),
    "workspace/shared/tests/test_v090_hub_factory_import.py": (
        "working/v090/shared_factory_owner/tests/test_v090_hub_factory_import.py",
        "f44396cef35db1ad79affd27767c2579338fc0bacf5834306d4360b141f16f34",
    ),
    "workspace/campaign/src/hoi4_campaign_orchestrator/date_turn_v090.py": (
        "working/v090/campaign_integration/src/hoi4_campaign_orchestrator/date_turn_v090.py",
        "676554493bcd537bfd6c43a499c10a223483564deb68a0036a3ccf6d808c2c0a",
    ),
    "workspace/campaign/src/hoi4_campaign_orchestrator/macro_factory_bridge_v090.py": (
        "working/v090/campaign_integration/src/hoi4_campaign_orchestrator/macro_factory_bridge_v090.py",
        "d2ec8dd36ff5798e92f2bc368dc66b11ee83b44f8067cbef99f005e1ae7e1be9",
    ),
    "workspace/campaign/src/hoi4_campaign_orchestrator/factory_capture_v090.py": (
        "working/v090/campaign_integration/src/hoi4_campaign_orchestrator/factory_capture_v090.py",
        "0111ffa629a7ae24fc9eaf5b09d967681331614deeb92994d5f9226ba7edc4d6",
    ),
    "workspace/campaign/tests/test_v090_campaign_factory_integration.py": (
        "working/v090/campaign_integration/tests/test_v090_campaign_factory_integration.py",
        "a0d2dea6c16b11738b413b8cecee8c0c3417dd1306c818257697ab93d6e3e3bb",
    ),
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def verify_zip(zf: zipfile.ZipFile) -> tuple[list[tuple[str, str]], str]:
    manifest_name = SEED_ROOT + "MANIFEST.sha256"
    manifest_bytes = zf.read(manifest_name)
    entries = []
    for line in manifest_bytes.decode("utf-8").splitlines():
        if not line.strip():
            continue
        digest, rel = line.split("  ", 1)
        member = SEED_ROOT + rel
        actual = sha256_bytes(zf.read(member))
        if actual != digest:
            raise RuntimeError(f"seed manifest mismatch for {rel}: {actual} != {digest}")
        entries.append((digest, rel))
    return entries, sha256_bytes(manifest_bytes)


def copy_member(zf: zipfile.ZipFile, member: str, destination: Path) -> None:
    data = zf.read(member)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and destination.read_bytes() != data:
        raise RuntimeError(f"refusing to overwrite differing existing file: {destination}")
    destination.write_bytes(data)


def main() -> int:
    parser = argparse.ArgumentParser(description="Import the verified HOI4 autonomous master seed into this repository.")
    parser.add_argument("master_zip", help="Path to HOI4_OPTIMIZER_AUTONOMOUS_MASTER_v090_2026-11-21.zip")
    parser.add_argument("--repo-root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--expected-master-sha256", default=None, help="Optional outer ZIP SHA-256 from the companion .sha256 file.")
    args = parser.parse_args()

    repo = Path(args.repo_root).resolve()
    master = Path(args.master_zip).resolve()
    actual_master_sha = sha256_bytes(master.read_bytes())
    if args.expected_master_sha256 and actual_master_sha != args.expected_master_sha256.lower():
        raise RuntimeError(f"wrong master ZIP SHA-256: {actual_master_sha} != {args.expected_master_sha256.lower()}")

    with zipfile.ZipFile(master) as zf:
        entries, seed_manifest_sha = verify_zip(zf)
        live = []
        archived_control = []
        for digest, rel in entries:
            member = SEED_ROOT + rel
            if rel.startswith(LIVE_PREFIXES):
                dest = repo / rel
                copy_member(zf, member, dest)
                live.append(rel)
            else:
                dest = repo / "bootstrap" / "original_seed_control" / rel
                copy_member(zf, member, dest)
                archived_control.append(rel)
        manifest_dest = repo / "bootstrap" / "original_seed_control" / "MANIFEST.sha256"
        manifest_dest.parent.mkdir(parents=True, exist_ok=True)
        manifest_dest.write_bytes(zf.read(SEED_ROOT + "MANIFEST.sha256"))

    shared_bundle = repo / "baseline/v089/project/12_Shared_Context_CURRENT_WORKING_TREE_COMPLETE_SOURCE.txt"
    campaign_bundle = repo / "baseline/v089/project/16_Campaign_Orchestrator_CURRENT_WORKING_TREE_COMPLETE_SOURCE.txt"
    shared_result = reconstruct_bundle(shared_bundle, repo / "workspace/shared", clean=True)
    campaign_result = reconstruct_bundle(campaign_bundle, repo / "workspace/campaign", clean=True)

    overlay_receipts = []
    for dest_rel, (source_rel, expected_sha) in OVERLAYS.items():
        source = repo / source_rel
        actual = sha256_bytes(source.read_bytes())
        if actual != expected_sha:
            raise RuntimeError(f"overlay hash mismatch for {source_rel}: {actual} != {expected_sha}")
        dest = repo / dest_rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        overlay_receipts.append({"destination": dest_rel, "source": source_rel, "sha256": actual})

    receipt = {
        "schema_version": 1,
        "imported_at_utc": datetime.now(timezone.utc).isoformat(),
        "master_zip_sha256": actual_master_sha,
        "seed_manifest_sha256": seed_manifest_sha,
        "seed_manifest_entries_verified": len(entries),
        "live_seed_files_copied": len(live),
        "original_control_files_archived": len(archived_control),
        "shared_baseline_files_materialized": shared_result["files_written"],
        "campaign_baseline_files_materialized": campaign_result["files_written"],
        "v090_overlays": overlay_receipts,
        "known_missing_artifacts_file": "MISSING_ARTIFACTS.json",
    }
    receipt_path = repo / "bootstrap/SEED_IMPORT_RECEIPT.json"
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(receipt_path, receipt)

    state_path = repo / "PROJECT_STATE.json"
    state = read_json(state_path)
    state.setdefault("bootstrap", {})["full_seed_payload_in_github"] = True
    state["bootstrap"]["workspace_materialized"] = True
    state["bootstrap"]["import_receipt"] = "bootstrap/SEED_IMPORT_RECEIPT.json"
    write_json(state_path, state)

    metadata_path = repo / "SEED_METADATA.json"
    metadata = read_json(metadata_path)
    metadata["bootstrap_state"] = "FULL_SEED_IMPORTED_AND_WORKSPACE_MATERIALIZED"
    write_json(metadata_path, metadata)

    issues_path = repo / "OPEN_ISSUES.json"
    issues = read_json(issues_path)
    for issue in issues.get("issues", []):
        if issue.get("id") == "BOOTSTRAP-BULK-IMPORT":
            issue["status"] = "CLOSED"
            issue["summary"] = "Master seed imported and certified Shared/Campaign workspaces materialized."
            issue["next"] = "Use GitHub Actions and a manual autonomous dry run before enabling the recurring schedule."
    write_json(issues_path, issues)

    print("SEED_IMPORT_OK")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
