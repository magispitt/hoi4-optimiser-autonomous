"""Generate the deterministic, non-authoritative leader/adviser identity join diagnostic."""
import json
import sys
from pathlib import Path

from source_leader_adviser_identity import build_leader_adviser_identity

if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: source_leader_adviser_identity_cli.py roles.json snapshot.json output.json")
    roles = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    snapshot = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    result = build_leader_adviser_identity(roles, snapshot)
    Path(sys.argv[3]).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("Trait modifier candidates:", result["candidate_count"], "of",
          result["container_count"], "containers; instances:",
          json.dumps(result["instance_status_counts"], sort_keys=True), "; identity:",
          json.dumps(result["identity_status_counts"], sort_keys=True))
