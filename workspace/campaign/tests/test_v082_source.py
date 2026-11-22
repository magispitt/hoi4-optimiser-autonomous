import json, os, subprocess, sys
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator.packed_acceptance import read_packed_json


ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(
    not all(os.environ.get(k) for k in ('HOI4_PROJECT_ROOT', 'HOI4_SHARED_SRC', 'HOI4_EXTRACTED_SOURCE')),
    reason='set HOI4_PROJECT_ROOT, HOI4_SHARED_SRC and HOI4_EXTRACTED_SOURCE for v0.82 source acceptance',
)


def test_v082_ordinary_force_source_acceptance_matches_frozen_artifacts(tmp_path):
    output = tmp_path / 'result.json'; owners = tmp_path / 'owners.json'
    proc = subprocess.run([
        sys.executable, str(ROOT / 'tools/v082_ordinary_force_acceptance.py'),
        '--project-root', os.environ['HOI4_PROJECT_ROOT'],
        '--shared-src', os.environ['HOI4_SHARED_SRC'],
        '--extracted-source', os.environ['HOI4_EXTRACTED_SOURCE'],
        '--output', str(output), '--owners', str(owners),
        '--diagnostics', str(tmp_path / 'diagnostics.json'), '--horizon', '1936-12-31',
    ], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=1800)
    assert proc.returncode == 0, proc.stdout[-20000:]
    assert json.loads(output.read_text(encoding='utf-8')) == read_packed_json(
        ROOT / 'reference/V082_ORDINARY_FORCE_ACCEPTANCE_1.19.2.packed.json'
    )
    assert json.loads(owners.read_text(encoding='utf-8')) == read_packed_json(
        ROOT / 'reference/V082_ORDINARY_FORCE_TERMINAL_OWNERS_1.19.2.packed.json'
    )
