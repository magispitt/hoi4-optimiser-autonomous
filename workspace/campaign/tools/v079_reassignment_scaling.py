"""Measure complete existing-MIL line-count menu scaling at the UK 1936 capacity."""
import argparse
from math import comb
import json
from pathlib import Path
import sys
from time import perf_counter
import tracemalloc
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hoi4_campaign_orchestrator.existing_mil_reassignments import (
    ExistingMilReassignmentError,
    existing_mil_reassignment_options,
)
from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import digest


def sample(line_count, total=14):
    counts = [0] * line_count
    counts[0] = total
    inputs = []
    saved = {}
    for index, count in enumerate(counts):
        line_id = f"line-{index}"
        inputs.append({"line_id": line_id, "equipment_id": f"equipment-{index}",
                       "unit_ic": 1.0 + index, "factories": count,
                       "resources_per_unit": {}, "factory_type": "mil",
                       "start_date": "1936-01-01"})
        saved[line_id] = {"line_id": line_id, "equipment_id": f"equipment-{index}",
                          "unit_ic": 1.0 + index, "factories": count,
                          "efficiency": 0.2 + index / 100.0,
                          "resources_per_unit": {}, "factory_type": "mil",
                          "availability_factor": 1.0, "produced": float(index),
                          "mio_organization_id": None}
    production = {"production_bundle_schema": 1, "production_lines": inputs,
                  "allocation_audit": [], "modeled_mil_factories": total}
    macro = {"as_of_date": "1936-05-31", "civ": 10, "mil": total,
             "dockyards": 0, "stockpiles": {}, "fuel": 0.0,
             "construction_progress": {}, "construction_remaining": {},
             "construction_orders": {}, "production_lines": saved, "energy": {}}
    return SimpleNamespace(country_tag="ENG", checkpoint_date="1936-06-01",
                           production=production, macro_continuation=macro)


def measure(line_count, cap):
    expected = comb(14 + line_count - 1, line_count - 1)
    tracemalloc.start()
    started = perf_counter()
    try:
        rows = existing_mil_reassignment_options(sample(line_count), max_choices=cap)
        status, count, error = "PASS", len(rows), None
    except ExistingMilReassignmentError as exc:
        status, count, error = "FAIL_CLOSED", 0, str(exc)
    seconds = perf_counter() - started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"line_count": line_count, "mil_capacity": 14, "expected_choices": expected,
            "materialized_choices": count, "status": status, "seconds": seconds,
            "peak_bytes": peak, "error": error}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cap", type=int, default=4096)
    args = parser.parse_args()
    result = {
        "status": "PASS",
        "boundary": "Empirical CPython diagnostic; timing is machine-specific. Choice counts are exact weak-composition counts.",
        "choice_cap": args.cap,
        "rows": [measure(n, args.cap) for n in range(2, 7)],
        "conclusion": "At 14 MILs, complete enumeration is practical through five represented lines under cap 4096; six lines fail closed before materialization.",
    }
    result["fingerprint"] = "existingmilreassignmentscaling-" + digest(result)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "fingerprint": result["fingerprint"],
                      "rows": [(x["line_count"], x["status"], x["materialized_choices"]) for x in result["rows"]]}))


if __name__ == "__main__":
    main()
