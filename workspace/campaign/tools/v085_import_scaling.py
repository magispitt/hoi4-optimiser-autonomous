"""Empirical one-save memory/time probe for the bounded v0.85 importer."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time
import tracemalloc

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hoi4_campaign_orchestrator.binary_save_import import RakalyHoi4BinaryDecoder


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--save", type=Path, required=True)
    parser.add_argument("--decoder", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "reference/V085_IRONMAN_SAVE_SCALING.json")
    args = parser.parse_args()
    tracemalloc.start()
    started = time.perf_counter()
    receipt = RakalyHoi4BinaryDecoder(args.decoder).import_save(
        args.save,
        expected_sha256="82af8d45b99e6074c682cb3a03dd1fc0c06c9966b354839b83fd78da7ee66948",
        expected_country="ENG",
    )
    elapsed = time.perf_counter() - started
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    canonical_bytes = len(json.dumps(receipt.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    result = {
        "status": "EMPIRICAL_NON_ACCEPTANCE_SCALING_DIAGNOSTIC",
        "raw_save_bytes": receipt.raw_save_bytes,
        "melted_bytes": receipt.melted_bytes,
        "melted_to_raw_ratio": receipt.melted_bytes / receipt.raw_save_bytes,
        "canonical_receipt_bytes": canonical_bytes,
        "receipt_to_raw_ratio": canonical_bytes / receipt.raw_save_bytes,
        "selected_extraction_bytes": sum(
            x["bytes_utf8"] for x in receipt.extraction_evidence.values()
            if isinstance(x, dict) and "bytes_utf8" in x
        ),
        "wall_seconds": elapsed,
        "python_tracemalloc_current_bytes": current,
        "python_tracemalloc_peak_bytes": peak,
        "scope": "one local Windows run; timings and memory are diagnostic, not acceptance identity",
    }
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
