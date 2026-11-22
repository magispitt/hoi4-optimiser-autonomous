

from __future__ import annotations
import json, os, subprocess, sys
from pathlib import Path
import pytest

ROOT=Path(os.environ.get('HOI4_PROJECT_ROOT','')) if os.environ.get('HOI4_PROJECT_ROOT') else None
PKG=Path(__file__).resolve().parents[1]
EXPECTED=json.loads((PKG/'reference/PROJECT_INTEGRATION_AUDIT_1.19.2.json').read_text())['cases']
pytestmark=pytest.mark.skipif(ROOT is None or not ROOT.exists(),reason='set HOI4_PROJECT_ROOT to run full Project-source integration')

@pytest.mark.parametrize('case',['shared','macro','designs','combats','strategic','strategic_negative','strategic_decision','progression','macro_reallocation','design_mio','search','search_robust','multidomain_search','uk_vertical'])
def test_frozen_project_integration_case(case):
    timeout = 900 if case == 'macro' else 180
    cp=subprocess.run([sys.executable,str(PKG/'tools/project_integration_audit.py'),str(ROOT),'--case',case],capture_output=True,text=True,check=True,timeout=timeout,env={**os.environ,'PYTHONPATH':str(PKG/'src')})
    got=json.loads(cp.stdout.strip().splitlines()[-1])
    assert got==EXPECTED[case]

