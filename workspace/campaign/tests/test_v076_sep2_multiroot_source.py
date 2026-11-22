from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from hoi4_campaign_orchestrator.model import canonical_json

ROOT = Path(os.environ.get('HOI4_PROJECT_ROOT','')) if os.environ.get('HOI4_PROJECT_ROOT') else None
SHARED = Path(os.environ.get('HOI4_SHARED_SRC','')) if os.environ.get('HOI4_SHARED_SRC') else None
SOURCE_ENV = os.environ.get('HOI4_EXTRACTED_SOURCE')
SOURCE = Path(SOURCE_ENV) if SOURCE_ENV else None
PACKAGE_ROOT = Path(__file__).resolve().parents[1]
ROOTS_EXPECTED = PACKAGE_ROOT/'reference'/'V076_SEP2_CHECKPOINT_ROOTS_1.19.2.json'
SEARCH_EXPECTED = PACKAGE_ROOT/'reference'/'V076_SEP2_MULTIROOT_YEAR_END_ACCEPTANCE_1.19.2.json'
pytestmark = pytest.mark.skipif(
    ROOT is None or not ROOT.exists() or SHARED is None or not SHARED.exists(),
    reason='set HOI4_PROJECT_ROOT and HOI4_SHARED_SRC to run v0.76 Sep->Dec source acceptances',
)


def source_path():
    return SOURCE if SOURCE is not None and SOURCE.exists() else ROOT/'HOI4 basic information.zip'


def child_env():
    env=os.environ.copy()
    pieces=[str(PACKAGE_ROOT/'src'),str(SHARED)]
    if env.get('PYTHONPATH'): pieces.append(env['PYTHONPATH'])
    env['PYTHONPATH']=os.pathsep.join(pieces)
    return env


def test_source_backed_sep2_checkpoint_root_set_regenerates_exactly(tmp_path):
    states=tmp_path/'states.json'; status=tmp_path/'status.json'; progress=tmp_path/'progress.json'
    cmd=[sys.executable,str(PACKAGE_ROOT/'tools'/'v076_widened_search_probe.py'),
        '--project-root',str(ROOT),'--shared-src',str(SHARED),'--hoi4-source',str(source_path()),
        '--status-output',str(status),'--progress-output',str(progress),'--end-date','1936-09-02',
        '--max-focus','1','--max-research','1','--max-construction','2','--max-production','2',
        '--max-portfolios','256','--max-depth','32','--max-segments','2000','--research-assignment-mode','bounded_schedules',
        '--skip-node-roundtrip-validation','--pareto-frontier-only','--capture-state-date','1936-09-02','--capture-states-output',str(states)]
    proc=subprocess.run(cmd,env=child_env(),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=180)
    assert proc.returncode==0,proc.stdout[-4000:]
    actual_status=json.loads(status.read_text())
    expected=json.loads(ROOTS_EXPECTED.read_text())
    actual_states=sorted(json.loads(states.read_text())['states'],key=lambda x:x['fingerprint'])
    canon=json.dumps(actual_states,sort_keys=True,separators=(',',':'),ensure_ascii=False)
    assert hashlib.sha256(canon.encode()).hexdigest()==expected['root_set_sha256']
    assert [x['fingerprint'] for x in actual_states]==[x['fingerprint'] for x in expected['states']]
    assert actual_status['fingerprint']==expected['source_prefix_search_fingerprint']


def test_source_backed_sep2_multiroot_year_end_acceptance_matches_frozen_result(tmp_path):
    output=tmp_path/'acceptance.json'
    cmd=[sys.executable,str(PACKAGE_ROOT/'tools'/'v076_sep2_multiroot_acceptance.py'),
        '--project-root',str(ROOT),'--shared-src',str(SHARED),'--hoi4-source',str(source_path()),'--output',str(output)]
    proc=subprocess.run(cmd,env=child_env(),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=240)
    assert proc.returncode==0,proc.stdout[-4000:]
    actual=json.loads(output.read_text())
    actual.pop('search_seconds_diagnostic',None); actual.pop('total_seconds_diagnostic',None)
    expected=json.loads(SEARCH_EXPECTED.read_text())
    assert canonical_json(actual)==canonical_json(expected)
    result=actual['result']
    assert result['fingerprint']=='multirootcheckpointsearch-2d1e1b90954fc5de92d18e05'
    assert result['audit']['total_segment_evaluations']==514
    assert result['audit']['combined_frontier_count']==24
    assert result['audit']['all_roots_roundtrip'] is True
