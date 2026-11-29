"""Generate deterministic, non-authoritative technology completion diagnostics."""
import json
import sys
from pathlib import Path

from source_technology_save_completion import build_technology_save_completion

if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: source_technology_save_completion_cli.py candidates.json snapshot.json output.json")
    result = build_technology_save_completion(
        json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")),
        json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")))
    Path(sys.argv[3]).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("Technology completion status counts:",
          json.dumps(result["completion_status_counts"], sort_keys=True))
    print("Completed technology candidates:", json.dumps(result["completed_candidate_ids"]))
