import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(
    not all(os.environ.get(k) for k in (
        "HOI4_PROJECT_ROOT", "HOI4_SHARED_SRC", "HOI4_EXTRACTED_SOURCE",
    )),
    reason="set HOI4_PROJECT_ROOT, HOI4_SHARED_SRC and HOI4_EXTRACTED_SOURCE for v0.84 source acceptance",
)


def test_v084_operational_air_source_acceptance_matches_frozen_artifact(tmp_path):
    output = tmp_path / "result.json"
    proc = subprocess.run([
        sys.executable, str(ROOT / "tools/v084_operational_air_acceptance.py"),
        "--project-root", os.environ["HOI4_PROJECT_ROOT"],
        "--shared-src", os.environ["HOI4_SHARED_SRC"],
        "--hoi4-source", os.environ["HOI4_EXTRACTED_SOURCE"],
        "--output", str(output),
    ], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=1800)
    assert proc.returncode == 0, proc.stdout[-20000:]
    assert json.loads(output.read_text(encoding="utf-8")) == json.loads(
        (ROOT / "reference/V084_OPERATIONAL_AIR_ACCEPTANCE_1.19.2.json")
        .read_text(encoding="utf-8")
    )
