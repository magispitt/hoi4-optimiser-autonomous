"""Emit source-location inventory from the pinned lexical census."""
import json
import sys
from pathlib import Path
from source_assignment_inventory import build_inventory

if __name__ == "__main__":
    inventory = build_inventory(json.loads(Path(sys.argv[1]).read_text()))
    Path(sys.argv[2]).write_text(json.dumps(inventory, sort_keys=True, indent=2) + "\n")
    print("Non-authoritative source sites:", inventory["site_count"])
    print("Syntax counts:", json.dumps(inventory["syntax_counts"], sort_keys=True))
    print("Source domains:", json.dumps(inventory["domain_counts"], sort_keys=True))
