import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(
    not all(os.environ.get(k) for k in ("HOI4_PROJECT_ROOT", "HOI4_SHARED_SRC")),
    reason="set HOI4_PROJECT_ROOT and HOI4_SHARED_SRC for v0.79 source acceptance",
)


def test_uk_existing_mil_reassignment_preserves_macro_line_history(tmp_path):
    project = Path(os.environ["HOI4_PROJECT_ROOT"])
    output = tmp_path / "result.json"
    proc = subprocess.run([
        sys.executable, str(ROOT / "tools/v079_existing_mil_reassignment_acceptance.py"),
        "--project-root", str(project),
        "--shared-src", os.environ["HOI4_SHARED_SRC"],
        "--hoi4-source", os.environ.get("HOI4_EXTRACTED_SOURCE", str(project / "HOI4 basic information.zip")),
        "--output", str(output),
    ], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=1800)
    assert proc.returncode == 0, proc.stdout[-10000:]
    actual = json.loads(output.read_text(encoding="utf-8"))
    expected = json.loads((ROOT / "reference/V079_EXISTING_MIL_REASSIGNMENT_ACCEPTANCE_1.19.2.json").read_text(encoding="utf-8"))
    assert actual == expected
