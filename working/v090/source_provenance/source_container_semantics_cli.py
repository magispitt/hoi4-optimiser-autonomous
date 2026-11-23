import json
import sys
from pathlib import Path
from source_container_semantics import build_role_diagnostics

if __name__=="__main__":
    source=json.loads(Path(sys.argv[1]).read_text())
    Path(sys.argv[2]).write_text(json.dumps(build_role_diagnostics(source),indent=2)+"\n")
