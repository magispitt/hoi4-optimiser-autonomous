"""Build a non-authoritative container index from a source-location inventory."""
import json
import sys
from pathlib import Path
from source_container_index import build_container_index

if __name__ == "__main__":
    result = build_container_index(json.loads(Path(sys.argv[1]).read_text()))
    Path(sys.argv[2]).write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    print("Lexical containers:", result["container_count"])
    print("Scope statuses:", json.dumps(result["scope_status_counts"], sort_keys=True))
