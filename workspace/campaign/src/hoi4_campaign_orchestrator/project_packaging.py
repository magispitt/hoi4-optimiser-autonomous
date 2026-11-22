"""Integrity and distinct document-role gate for the complete Project set."""
from hashlib import sha256
from pathlib import Path
import re

START = '00_START_HERE_HOI4_OPTIMISATION_PROJECT.txt'
CHECKPOINT = 'CODEX_CURRENT_CHECKPOINT.txt'
MANIFEST = 'PROJECT_SOURCE_MANIFEST.txt'
REQUIRED = frozenset((START,CHECKPOINT,MANIFEST,'PROJECT_ISSUES_AND_REGRESSIONS.txt',
    '01_Land_Combat_Simulator_v2.9_SOURCE.txt','02_Designer_Combat_Adapter_v1.0_SOURCE.txt',
    '03_Land_Designer_v0.14_COMPLETE_SOURCE.txt','04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt',
    '10_Air_Combat_Simulator_v2.7_SOURCE.txt','11_Air_Designer_v0.8_COMPLETE_SOURCE.txt',
    '12_Shared_Context_CURRENT_WORKING_TREE_COMPLETE_SOURCE.txt','14_Naval_Combat_Simulator_v2.2_SOURCE.txt',
    '15_Ship_Designer_v0.5_COMPLETE_SOURCE.txt','16_Campaign_Orchestrator_CURRENT_WORKING_TREE_COMPLETE_SOURCE.txt',
    'HOI4 basic information.zip','HOI4_1.19.2_Complete_Strategy_Compendium_bundle.zip'))
START_HEADER = 'HOI4 1.19.2 — PROJECT ENTRY AND RECOVERY GUIDE'
CHECKPOINT_HEADER = 'HOI4 CODEX / PROJECT WORKING-TREE CHECKPOINT'
START_MARKERS = ('DOCUMENT ROLE: PROJECT ENTRY','PROJECT GOAL','AUTHORITY AND PRECEDENCE',
                 'ACTIVE PROJECT FILES','CURRENT CAPABILITY','EXACTNESS VOCABULARY',
                 'RECOVERY INSTRUCTIONS','CURRENT BOUNDARIES','NEXT DEVELOPMENT')
CHECKPOINT_MARKERS = ('DOCUMENT ROLE: TECHNICAL CHECKPOINT','CURRENT SNAPSHOT:',
                      'VALIDATION BARRIER','FROZEN IDENTITIES','OPEN ISSUES','NEXT IMPLEMENTATION')


def validate_project_packaging(project):
    project = Path(project)
    present = {p.name for p in project.iterdir() if p.is_file()}
    if present != REQUIRED:
        raise ValueError(f'Project filenames differ: missing={sorted(REQUIRED-present)}, extra={sorted(present-REQUIRED)}')
    manifest = (project/MANIFEST).read_text(encoding='utf-8')
    rows = re.findall(r'(?m)^\d+\. (.+?) \| (\d+) bytes \| sha256 ([0-9a-f]{64})$',manifest)
    if len(rows)!=15 or {r[0] for r in rows} != REQUIRED-{MANIFEST}:
        raise ValueError('manifest must identify each of the 15 hashed Project files exactly once')
    for name,size,h in rows:
        raw=(project/name).read_bytes()
        if len(raw)!=int(size) or sha256(raw).hexdigest()!=h:
            raise ValueError('Project hash/byte count mismatch: '+name)
    entry=(project/START).read_bytes(); checkpoint=(project/CHECKPOINT).read_bytes()
    if entry==checkpoint:
        raise ValueError('START_HERE and CODEX are byte-identical; distinct document roles required')
    for name,raw,header,markers in ((START,entry,START_HEADER,START_MARKERS),(CHECKPOINT,checkpoint,CHECKPOINT_HEADER,CHECKPOINT_MARKERS)):
        text=raw.decode('utf-8')
        if text.splitlines()[0]!=header or not all(m in text for m in markers):
            raise ValueError('document role/header markers missing: '+name)
    return dict(status='PASS',project_files=16,hashed_project_files=15,distinct_document_roles=True)
