#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

LIVE_PREFIXES = ("archive/", "baseline/", "evidence/", "working/")
OVERLAY_HASHES = {
    "workspace/shared/src/hoi4_shared_context/macro_factory_owner.py": "0a2b98e94227a3189661b48628caf3e6db2761c3288835f5a931a8e6c3163616",
    "workspace/shared/tests/test_v090_macro_factory_owner.py": "2cad53356b204d3913faf880fbf75037fe3c5d4203ccca9d3068eb52563fb179",
    "workspace/shared/tests/test_v090_hub_factory_import.py": "f44396cef35db1ad79affd27767c2579338fc0bacf5834306d4360b141f16f34",
    "workspace/campaign/src/hoi4_campaign_orchestrator/date_turn_v090.py": "676554493bcd537bfd6c43a499c10a223483564deb68a0036a3ccf6d808c2c0a",
    "workspace/campaign/src/hoi4_campaign_orchestrator/macro_factory_bridge_v090.py": "d2ec8dd36ff5798e92f2bc368dc66b11ee83b44f8067cbef99f005e1ae7e1be9",
    "workspace/campaign/src/hoi4_campaign_orchestrator/factory_capture_v090.py": "0111ffa629a7ae24fc9eaf5b09d967681331614deeb92994d5f9226ba7edc4d6",
    "workspace/campaign/tests/test_v090_campaign_factory_integration.py": "a0d2dea6c16b11738b413b8cecee8c0c3417dd1306c818257697ab93d6e3e3bb",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--allow-not-imported", action="store_true")
    args = parser.parse_args()
    root = Path(args.repo_root).resolve()
    state = json.loads((root / "PROJECT_STATE.json").read_text(encoding="utf-8"))
    if not state.get("bootstrap", {}).get("full_seed_payload_in_github"):
        if args.allow_not_imported:
            print("SEED_NOT_IMPORTED")
            return 0
        raise SystemExit("seed not marked imported")

    manifest = root / "bootstrap/original_seed_control/MANIFEST.sha256"
    checked = 0
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, rel = line.split("  ", 1)
        path = root / rel if rel.startswith(LIVE_PREFIXES) else root / "bootstrap/original_seed_control" / rel
        if not path.is_file():
            raise SystemExit(f"missing imported seed file: {rel}")
        actual = sha(path)
        if actual != expected:
            raise SystemExit(f"seed hash mismatch: {rel}: {actual} != {expected}")
        checked += 1

    for rel, expected in OVERLAY_HASHES.items():
        path = root / rel
        if not path.is_file():
            raise SystemExit(f"missing workspace overlay: {rel}")
        actual = sha(path)
        if actual != expected:
            raise SystemExit(f"workspace overlay mismatch: {rel}: {actual} != {expected}")

    receipt = root / "bootstrap/SEED_IMPORT_RECEIPT.json"
    if not receipt.is_file():
        raise SystemExit("missing seed import receipt")
    print(f"IMPORTED_SEED_OK checked={checked} overlays={len(OVERLAY_HASHES)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
