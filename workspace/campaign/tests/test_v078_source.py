import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not all(os.environ.get(k) for k in ("HOI4_PROJECT_ROOT", "HOI4_SHARED_SRC")),
                               reason="set HOI4_PROJECT_ROOT and HOI4_SHARED_SRC for v0.78 source acceptance")


def run(tool,tmp_path,extra=()):
    project = Path(os.environ["HOI4_PROJECT_ROOT"])
    output = tmp_path / "result.json"
    proc = subprocess.run([sys.executable,str(ROOT / "tools" / tool),"--project-root",str(project),
        "--shared-src",os.environ["HOI4_SHARED_SRC"],"--hoi4-source",os.environ.get("HOI4_EXTRACTED_SOURCE",str(project / "HOI4 basic information.zip")),
        "--output",str(output),*extra],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=1800)
    assert proc.returncode == 0,proc.stdout[-10000:]
    return json.loads(output.read_text(encoding="utf-8"))


def test_wider_prefix_and_all_year_end_roots_reproduce_frozen_source_acceptance(tmp_path):
    actual = run("v078_wider_frontier_acceptance.py",tmp_path,["--work",str(tmp_path / "work")])
    actual.pop("diagnostics")
    expected = json.loads((ROOT / "reference/V078_WIDER_FRONTIER_ACCEPTANCE_1.19.2.json").read_text(encoding="utf-8"))
    assert actual == expected


def test_uk_two_new_mils_joint_choices_macro_continuity_and_switch_fail_closed(tmp_path):
    actual = run("v078_pending_mil_acceptance.py",tmp_path)
    expected = json.loads((ROOT / "reference/V078_PENDING_MIL_ACCEPTANCE_1.19.2.json").read_text(encoding="utf-8"))
    assert actual == expected
