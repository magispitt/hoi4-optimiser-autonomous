from hashlib import sha256
import os
from pathlib import Path
import pytest
from hoi4_campaign_orchestrator.project_packaging import *


def manifest(p):
    rows=[]
    for i,name in enumerate(sorted(REQUIRED-{MANIFEST}),1):
        raw=(p/name).read_bytes()
        rows.append(f'{i:02d}. {name} | {len(raw)} bytes | sha256 {sha256(raw).hexdigest()}')
    (p/MANIFEST).write_text('\n'.join(rows)+'\n',encoding='utf-8')


@pytest.fixture
def project(tmp_path):
    for name in REQUIRED: (tmp_path/name).write_bytes(b'fixture')
    (tmp_path/START).write_text('\n'.join((START_HEADER,*START_MARKERS)),encoding='utf-8')
    (tmp_path/CHECKPOINT).write_text('\n'.join((CHECKPOINT_HEADER,*CHECKPOINT_MARKERS)),encoding='utf-8')
    manifest(tmp_path)
    return tmp_path


def test_complete_project_hashes_and_distinct_roles_pass(project):
    assert validate_project_packaging(project)['distinct_document_roles']


@pytest.mark.parametrize('mutation',['missing','hash','duplicate','wrong_entry_role','wrong_checkpoint_role','manifest_duplicate'])
def test_packaging_gate_rejects_copy_paste_and_integrity_regressions(project,mutation):
    if mutation=='missing': (project/START).unlink()
    elif mutation=='hash': (project/START).write_bytes(b'corruption')
    elif mutation=='duplicate':
        (project/START).write_bytes((project/CHECKPOINT).read_bytes()); manifest(project)
    elif mutation=='wrong_entry_role':
        (project/START).write_bytes((project/CHECKPOINT).read_bytes()+b'\nDifferent but still wrong role'); manifest(project)
    elif mutation=='wrong_checkpoint_role':
        (project/CHECKPOINT).write_bytes((project/START).read_bytes()+b'\nDifferent but still wrong role'); manifest(project)
    else:
        text=(project/MANIFEST).read_text(); (project/MANIFEST).write_text(text+text.splitlines()[0]+'\n')
    with pytest.raises(ValueError): validate_project_packaging(project)


@pytest.mark.skipif(not os.environ.get('HOI4_PROJECT_ROOT'),reason='requires delivered Project directory')
def test_delivered_project_document_roles_and_hashes():
    assert validate_project_packaging(Path(os.environ['HOI4_PROJECT_ROOT']))['status']=='PASS'
