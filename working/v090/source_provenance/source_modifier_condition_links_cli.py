"""Join two pinned-source diagnostics without asserting applicability."""
import json
import sys
from pathlib import Path
from source_modifier_condition_links import link_conditions

if __name__ == "__main__":
    ancestry = json.loads(Path(sys.argv[1]).read_text())
    blocks = json.loads(Path(sys.argv[2]).read_text())
    Path(sys.argv[3]).write_text(json.dumps(link_conditions(ancestry, blocks), indent=2) + "\n")
