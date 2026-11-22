#!/usr/bin/env python3
"""Read-only HOI4 save evidence extractor for the v0.90 evidence contract.

The tool deliberately delegates binary decoding, Clausewitz parsing, and canonical
save mapping to the certified Project sources.  It does not implement HOI4 mechanics
and never writes to the input save.  It reconstructs the Campaign complete-source
bundle, extracts the exact Shared Clausewitz parser from the Shared complete-source
bundle, then imports arbitrary compatible saves with the pinned Rakaly executable.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import sys
import tempfile
import types
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def reconstruct_campaign_bundle(bundle: Path, dest: Path) -> list[str]:
    """Reconstruct and hash-verify every payload named by SNAPSHOT_MANIFEST.json."""
    data = bundle.read_bytes()
    marker = b"===== FILE: SNAPSHOT_MANIFEST.json =====\nSHA256: "
    i = data.index(marker)
    start = data.index(b"\n\n", i) + 2
    end = data.index(b"\n===== FILE:", start)
    manifest = json.loads(data[start:end].decode())
    verified: list[str] = []
    for row in manifest["files"]:
        path = row["path"]
        file_marker = (f"===== FILE: {path} =====\nSHA256: ").encode()
        pos = data.index(file_marker)
        payload_start = data.index(b"\n\n", pos) + 2
        payload = data[payload_start : payload_start + int(row["bytes"])]
        if len(payload) != int(row["bytes"]):
            raise RuntimeError(f"bundle payload length mismatch: {path}")
        if hashlib.sha256(payload).hexdigest() != row["sha256"]:
            raise RuntimeError(f"bundle payload hash mismatch: {path}")
        out = dest / path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(payload)
        verified.append(path)
    return verified


def extract_complete_source_file(bundle: Path, member: str, dest: Path) -> str:
    """Extract one marker-delimited member and verify its marker SHA-256."""
    data = bundle.read_bytes()
    marker = (f"===== FILE: {member} =====\n").encode()
    pos = data.index(marker)
    body_start = pos + len(marker)
    # Some Shared bundles include a SHA line, some historical ones do not.
    expected = None
    if data[body_start : body_start + 8] == b"SHA256: ":
        line_end = data.index(b"\n", body_start)
        expected = data[body_start + 8 : line_end].decode().strip()
        payload_start = line_end + 1
        if data[payload_start : payload_start + 1] == b"\r":
            payload_start += 1
        if data[payload_start : payload_start + 1] == b"\n":
            payload_start += 1
    else:
        # Normal Shared complete-source form: marker, then payload immediately.
        payload_start = body_start
        if data[payload_start : payload_start + 2] == b"\r\n":
            payload_start += 2
        elif data[payload_start : payload_start + 1] == b"\n":
            payload_start += 1
    next_marker = data.find(b"\n===== FILE: ", payload_start)
    if next_marker < 0:
        next_marker = len(data)
    payload = data[payload_start:next_marker]
    # Complete-source separators may place a CR before the next LF.
    if payload.endswith(b"\r"):
        payload = payload[:-1]
    if expected and hashlib.sha256(payload).hexdigest() != expected:
        raise RuntimeError(f"shared member hash mismatch: {member}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def install_minimal_packages(work: Path, shared_bundle: Path) -> None:
    """Expose only the importer dependencies, avoiding Campaign __init__ side effects."""
    camp_pkg_path = work / "src" / "hoi4_campaign_orchestrator"
    shared_pkg_path = work / "shared_src" / "hoi4_shared_context"
    extract_complete_source_file(
        shared_bundle,
        "src/hoi4_shared_context/clausewitz.py",
        shared_pkg_path / "clausewitz.py",
    )

    camp_pkg = types.ModuleType("hoi4_campaign_orchestrator")
    camp_pkg.__path__ = [str(camp_pkg_path)]
    sys.modules["hoi4_campaign_orchestrator"] = camp_pkg

    shared_pkg = types.ModuleType("hoi4_shared_context")
    shared_pkg.__path__ = [str(shared_pkg_path)]
    sys.modules["hoi4_shared_context"] = shared_pkg


def _line(row: dict) -> dict:
    keys = (
        "line_id",
        "equipment_id",
        "active_factories",
        "requested_factories",
        "queued_factories",
        "factory_efficiencies",
        "speed",
        "cost",
        "produced_progress",
        "priority",
        "industrial_manufacturer",
        "resources",
    )
    return {k: row.get(k) for k in keys}


def compact(receipt) -> dict:
    d = receipt.to_dict()
    state = d["observed_state"]
    econ = state["economy"]
    clock = d.get("clock") or {}
    return {
        "schema": "V090_GENERIC_READ_ONLY_SAVE_EVIDENCE_V1",
        "raw_save_sha256": d["raw_save_sha256"],
        "raw_save_bytes": d["raw_save_bytes"],
        "country_tag": d["country_tag"],
        "save_date": d["save_date"],
        "save_hour": d["save_hour"],
        "clock": clock,
        "build": d["build"],
        "receipt_fingerprint": getattr(receipt, "fingerprint", None),
        "melted_sha256": d["melted_sha256"],
        "melted_bytes": d["melted_bytes"],
        "unknown_tokens": d["unknown_tokens"],
        "military_lines": [_line(x) for x in econ["military_production_lines"]],
        "construction_lines": econ.get("construction_lines"),
        "naval_lines": econ.get("naval_production_lines"),
        "factory_counts": econ.get("factory_counts"),
        "country_buildings_raw": econ.get("country_buildings_raw"),
        "stockpile": econ.get("equipment_stockpile"),
        "research": state.get("research"),
        "strategic": state.get("strategic"),
        "forces": state.get("forces"),
        "air": d.get("observed_air_owner"),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--campaign-bundle", type=Path, required=True)
    ap.add_argument("--shared-bundle", type=Path, required=True)
    ap.add_argument("--decoder", type=Path, required=True)
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--country", default="ENG")
    ap.add_argument("saves", nargs="+", type=Path)
    args = ap.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="v090-campaign-") as td:
        work = Path(td)
        verified = reconstruct_campaign_bundle(args.campaign_bundle, work)
        install_minimal_packages(work, args.shared_bundle)
        mod = importlib.import_module("hoi4_campaign_orchestrator.binary_save_import")
        decoder = mod.RakalyHoi4BinaryDecoder(
            args.decoder,
            provenance=mod.RAKALY_0_8_19_LINUX_MUSL_PROVENANCE,
        )
        index = []
        for save in args.saves:
            melt = args.output_dir / (save.name + ".melted.hoi4txt")
            receipt = decoder.import_save(
                save,
                expected_country=args.country,
                persist_melt_path=melt,
            )
            out = args.output_dir / (save.name + ".evidence.json")
            out.write_text(json.dumps(compact(receipt), indent=2, sort_keys=True) + "\n")
            index.append(
                {
                    "save": save.name,
                    "raw_sha256": sha256_file(save),
                    "evidence": out.name,
                    "evidence_sha256": sha256_file(out),
                    "melt": melt.name,
                    "melt_sha256": sha256_file(melt),
                }
            )
        (args.output_dir / "index.json").write_text(
            json.dumps(
                {
                    "schema": "V090_GENERIC_READ_ONLY_SAVE_EVIDENCE_INDEX_V1",
                    "campaign_bundle_sha256": sha256_file(args.campaign_bundle),
                    "shared_bundle_sha256": sha256_file(args.shared_bundle),
                    "decoder_sha256": sha256_file(args.decoder),
                    "campaign_payload_files_verified": len(verified),
                    "saves": index,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n"
        )


if __name__ == "__main__":
    main()
