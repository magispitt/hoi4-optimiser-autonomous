import hashlib, json, os
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
FIXTURE=ROOT/'reference/V089_BOUNDED_DATE_TURN_CURRENT_ROOT_FIXTURE_1.19.2.json'


def _sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()


def test_authoritative_four_raw_save_hash_gate():
    src=os.environ.get('HOI4_V089_SOURCE_ROOT')
    if not src: pytest.skip('set HOI4_V089_SOURCE_ROOT for raw-save source gate')
    fixture=json.loads(FIXTURE.read_text())
    for row in fixture['evidence']['raw_saves']:
        p=Path(src)/row['name']
        assert p.is_file(), row['name']
        assert _sha(p)==row['sha256'], row['name']


def test_daily_tick_evidence_hash_gate():
    report=os.environ.get('HOI4_DAILY_TICK_REPORT')
    if not report: pytest.skip('set HOI4_DAILY_TICK_REPORT for evidence source gate')
    fixture=json.loads(FIXTURE.read_text())
    assert _sha(Path(report))==fixture['evidence']['daily_tick_report_sha256']
