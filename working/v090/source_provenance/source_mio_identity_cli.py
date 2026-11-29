"""Generate the deterministic, non-authoritative MIO identity join diagnostic."""
import json
import sys
from pathlib import Path

from source_mio_identity import build_mio_identity, scan_source

if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: source_mio_identity_cli.py source.zip snapshot.json output.json")
    snapshot = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    result = build_mio_identity(scan_source(sys.argv[1]), snapshot)
    Path(sys.argv[3]).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("MIO efficiency candidates:", json.dumps(result["source_candidate_kind_counts"], sort_keys=True),
          "; instances:", json.dumps(result["instance_status_counts"], sort_keys=True),
          "; unlocked tokens:", json.dumps(result["unlocked_candidate_tokens"]))
