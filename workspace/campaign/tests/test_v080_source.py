import json, os, subprocess, sys
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
pytestmark=pytest.mark.skipif(not all(os.environ.get(k) for k in ('HOI4_PROJECT_ROOT','HOI4_SHARED_SRC')),
    reason='set HOI4_PROJECT_ROOT and HOI4_SHARED_SRC for v0.80 source acceptance')

@pytest.mark.parametrize('tool,reference',[
    ('v080_deferred_mil_acceptance.py','V080_DEFERRED_MIL_HISTORY_ACCEPTANCE_1.19.2.json'),
    ('v080_streaming_allocation_acceptance.py','V080_STREAMING_MIL_ALLOCATION_ACCEPTANCE_1.19.2.json'),
])
def test_v080_source_acceptance_matches_frozen_reference(tmp_path,tool,reference):
    project=Path(os.environ['HOI4_PROJECT_ROOT']); output=tmp_path/'result.json'
    command=[sys.executable,str(ROOT/'tools'/tool),'--project-root',str(project),'--shared-src',os.environ['HOI4_SHARED_SRC'],
        '--hoi4-source',os.environ.get('HOI4_EXTRACTED_SOURCE',str(project/'HOI4 basic information.zip')),'--output',str(output)]
    if 'streaming' in tool: command+=['--diagnostics',str(tmp_path/'diagnostics.json')]
    proc=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=1800)
    assert proc.returncode==0,proc.stdout[-12000:]
    assert json.loads(output.read_text(encoding='utf-8'))==json.loads((ROOT/'reference'/reference).read_text(encoding='utf-8'))
