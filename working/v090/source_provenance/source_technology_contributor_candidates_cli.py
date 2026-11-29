"""Generate deterministic, non-authoritative technology contributor candidates."""
import json
import sys
from pathlib import Path

from source_technology_contributor_candidates import build_technology_candidates

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: source_technology_contributor_candidates_cli.py roles.json output.json")
    result = build_technology_candidates(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    Path(sys.argv[2]).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("Technology declaration candidates:", result["candidate_count"], "of",
          result["container_count"], "technology containers;",
          json.dumps(result["reason_counts"], sort_keys=True))
