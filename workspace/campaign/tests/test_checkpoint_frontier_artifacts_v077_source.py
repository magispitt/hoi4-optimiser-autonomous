import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not all(os.environ.get(k) for k in ("HOI4_PROJECT_ROOT", "HOI4_SHARED_SRC")),
                               reason="set HOI4_PROJECT_ROOT and HOI4_SHARED_SRC for v0.77 source acceptance")


def test_fresh_process_artifact_sharding_and_resume_matches_v076(tmp_path):
    project = Path(os.environ["HOI4_PROJECT_ROOT"])
    shared = Path(os.environ["HOI4_SHARED_SRC"])
    source = Path(os.environ.get("HOI4_EXTRACTED_SOURCE", str(project / "HOI4 basic information.zip")))
    output = tmp_path / "acceptance.json"
    proc = subprocess.run([sys.executable, str(ROOT / "tools/v077_frontier_artifact_acceptance.py"),
        "--project-root", str(project), "--shared-src", str(shared), "--hoi4-source", str(source),
        "--work", str(tmp_path / "workers"), "--output", str(output)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=1200)
    assert proc.returncode == 0, proc.stdout[-8000:]
    actual = json.loads(output.read_text())
    actual.pop("diagnostics")
    expected = json.loads((ROOT / "reference/V077_FRONTIER_ARTIFACT_ACCEPTANCE_1.19.2.json").read_text())
    assert actual == expected
