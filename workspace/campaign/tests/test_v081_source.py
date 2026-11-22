import json,os,subprocess,sys
from pathlib import Path
import pytest
from hoi4_campaign_orchestrator.packed_acceptance import read_packed_json

ROOT=Path(__file__).resolve().parents[1]
pytestmark=pytest.mark.skipif(not all(os.environ.get(k) for k in ('HOI4_PROJECT_ROOT','HOI4_SHARED_SRC')),
    reason='set HOI4_PROJECT_ROOT and HOI4_SHARED_SRC for complete v0.81 source acceptance')

def test_v081_complete_land_air_source_acceptance_matches_frozen_reference(tmp_path):
    project=Path(os.environ['HOI4_PROJECT_ROOT']);output=tmp_path/'result.json';rows=tmp_path/'rows.jsonl'
    proc=subprocess.run([sys.executable,str(ROOT/'tools/v081_land_air_acceptance.py'),
        '--project-root',str(project),'--shared-src',os.environ['HOI4_SHARED_SRC'],
        '--hoi4-source',os.environ.get('HOI4_EXTRACTED_SOURCE',str(project/'HOI4 basic information.zip')),
        '--output',str(output),'--rows',str(rows),'--diagnostics',str(tmp_path/'diagnostics.json')],
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=3600)
    assert proc.returncode==0,proc.stdout[-16000:]
    expected=read_packed_json(ROOT/'reference/V081_LAND_AIR_ACCEPTANCE_1.19.2.packed.json')
    assert json.loads(output.read_text(encoding='utf-8'))==expected
    assert __import__('hashlib').sha256(rows.read_bytes()).hexdigest()==expected['rows_sha256']


def test_v081_six_line_full_force_source_benchmark_matches_frozen_reference(tmp_path):
    project=Path(os.environ['HOI4_PROJECT_ROOT']);output=tmp_path/'result.json'
    proc=subprocess.run([sys.executable,str(ROOT/'tools/v081_six_line_force_benchmark.py'),
        '--project-root',str(project),'--shared-src',os.environ['HOI4_SHARED_SRC'],
        '--hoi4-source',os.environ.get('HOI4_EXTRACTED_SOURCE',str(project/'HOI4 basic information.zip')),
        '--output',str(output),'--diagnostics',str(tmp_path/'diagnostics.json')],
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=3600)
    assert proc.returncode==0,proc.stdout[-16000:]
    assert json.loads(output.read_text(encoding='utf-8'))==read_packed_json(ROOT/'reference/V081_SIX_LINE_FORCE_ACCEPTANCE_1.19.2.packed.json')
