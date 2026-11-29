"""Generate the deterministic, non-authoritative dynamic-modifier presence diagnostic."""
import json
import sys
from pathlib import Path

from source_dynamic_modifier_presence import build_dynamic_modifier_presence

if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: source_dynamic_modifier_presence_cli.py roles.json snapshot.json output.json")
    roles = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    snapshot = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    result = build_dynamic_modifier_presence(roles, snapshot)
    Path(sys.argv[3]).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("Dynamic-modifier candidates:", result["candidate_count"], "of",
          result["container_count"], "containers; presence:",
          json.dumps(result["presence_status_counts"], sort_keys=True),
          "; active_targeted_modifier:", result["active_targeted_modifier"]["status"])
