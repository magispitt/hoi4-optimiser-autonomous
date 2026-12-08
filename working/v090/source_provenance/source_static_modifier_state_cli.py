"""Generate the deterministic, non-authoritative static-modifier state diagnostic."""
import json
import sys
from pathlib import Path

from source_static_modifier_state import build_static_modifier_state, zip_reader

if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit("usage: source_static_modifier_state_cli.py roles.json source.zip snapshot.json output.json")
    roles = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    snapshot = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
    result = build_static_modifier_state(roles, snapshot, zip_reader(sys.argv[2]))
    Path(sys.argv[4]).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("Static-modifier application status counts:", json.dumps(result["application_status_counts"], sort_keys=True),
          "; modifiers:", json.dumps([r["modifier_name"] for r in result["rows"]]))
