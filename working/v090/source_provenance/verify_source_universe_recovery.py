"""Verify recovery of the Chat 3 source-universe diagnostic payload.

This is an inventory/integrity gate, not a source-provenance or mechanics proof.
Run against a directory containing the unpacked diagnostic ZIP. Never infer
installed bytes from a SHA manifest alone.
"""
import argparse
import hashlib
import json
from pathlib import Path

MANIFEST = Path(__file__).with_name("SOURCE_UNIVERSE_FILES_CHANGED_AND_SHA256.json")

def inspect_payload(root: Path, manifest: dict) -> dict:
    results = []
    for entry in manifest["files"]:
        relative = Path(entry["path"])
        if relative.is_absolute() or ".." in relative.parts or not relative.parts:
            raise ValueError("unsafe manifest path")
        path = root.joinpath(relative)
        if path.is_symlink():
            status = "UNSAFE_SYMLINK"
        elif not path.is_file():
            status = "MISSING"
        else:
            data = path.read_bytes()
            status = ("VERIFIED" if len(data) == entry["bytes"]
                      and hashlib.sha256(data).hexdigest() == entry["sha256"]
                      else "HASH_OR_SIZE_MISMATCH")
        results.append({"path": entry["path"], "status": status})
    counts = {name: sum(row["status"] == name for row in results)
              for name in ("VERIFIED", "MISSING", "HASH_OR_SIZE_MISMATCH", "UNSAFE_SYMLINK")}
    complete = counts["VERIFIED"] == len(results) and bool(results)
    return {
        "classification": "BYTE_VERIFIED_DIAGNOSTIC_PAYLOAD" if complete
                          else "INCOMPLETE_SOURCE_UNIVERSE_PAYLOAD",
        "manifest_entries": len(results),
        "counts": counts,
        "files": results,
        "authoritative_modifier_ledger_emitted": False,
        "factory_efficiency_execution_authorized": False,
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("payload_root", type=Path)
    args = parser.parse_args()
    manifest = json.loads(MANIFEST.read_text())
    report = inspect_payload(args.payload_root, manifest)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["classification"] == "BYTE_VERIFIED_DIAGNOSTIC_PAYLOAD" else 2

if __name__ == "__main__":
    raise SystemExit(main())
