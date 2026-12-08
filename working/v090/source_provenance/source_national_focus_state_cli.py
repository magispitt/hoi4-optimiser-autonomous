"""Generate the deterministic, non-authoritative national-focus state diagnostic."""
import json
import sys
from pathlib import Path

from source_national_focus_state import build_national_focus_state, zip_reader

if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit("usage: source_national_focus_state_cli.py roles.json source.zip snapshot.json output.json")
    roles = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    snapshot = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
    result = build_national_focus_state(roles, snapshot, zip_reader(sys.argv[2]))
    Path(sys.argv[4]).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("National-focus completion status counts:", json.dumps(result["completion_status_counts"], sort_keys=True),
          "; focus ids:", json.dumps([r["focus_id"] for r in result["rows"]]))
