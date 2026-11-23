import json
import sys
from pathlib import Path
from source_container_context_ancestry import build_context_ancestry

if __name__ == "__main__":
    source = json.loads(Path(sys.argv[1]).read_text())
    Path(sys.argv[2]).write_text(json.dumps(build_context_ancestry(source), indent=2) + "\n")
