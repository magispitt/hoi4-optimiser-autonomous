"""L05c: external-claim comparison (I06/I07) and its registers; model validation, not calibration."""
import json
from pathlib import Path

import pytest

from tools.approx import industry_validation as iv
from tools.approx.clausewitz import open_pinned
from tools.approx.project_readiness import committed_projects

REPO = Path(__file__).resolve().parents[3]
COMMITTED = iv.FILES / "i07_report.json"


@pytest.fixture(scope="module")
def report():
    with open_pinned() as zf:
        return iv.build_report(zf)


def test_committed_report_is_regenerated_exactly(report):
    assert json.loads(COMMITTED.read_text(encoding="utf-8")) == json.loads(json.dumps(report))


def test_central_values_are_pinned(report):
    guide = report["runs"]["guide"]["comparison"]
    assert {q: guide[q]["model"]["central"] for q in iv.QUANTITIES} == {
        "civilian_factories": 60, "military_factories": 63, "rifles_per_day": 530.323}
    without = report["runs"]["without_guide"]["comparison"]
    assert without["civilian_factories"]["model"] == {"low": 35, "central": 35, "high": 35}
    assert report["verdict"] == "DISAGREES" and report["runs"]["without_guide"]["verdict"] == "PARTIAL"
    assert report["exactness_evidence"] is False and report["classification"] == "PLANNING_APPROXIMATION"


def test_published_values_are_the_claim_text(report):
    claim = json.loads((iv.FILES / "i07_claim.json").read_text(encoding="utf-8"))
    assert claim["published"] == {"civilian_factories": 116, "military_factories": 160, "rifles_per_day": 2200}
    assert claim["published_without_guide"] == {"civilian_factories": 96, "military_factories": 124, "rifles_per_day": 1300}
    register = json.loads((REPO / "evidence" / "external_claims" / "stratemgames.json").read_text(encoding="utf-8"))
    text = {c["id"]: c["claim"] for c in register["claims"]}["I07"]
    for number in ("116", "160", "2,200", "96", "124", "1,300"):
        assert number in text


def test_compare_and_verdict_by_hand():
    model = {"civilian_factories": {"low": 80, "central": 90, "high": 120},
             "military_factories": {"low": 140, "central": 150, "high": 180},
             "rifles_per_day": {"low": 1000, "central": 2000, "high": 2500}}
    published = {"civilian_factories": 116, "military_factories": 160, "rifles_per_day": 2200}
    c = iv.compare(model, published, 0.2)
    assert c["civilian_factories"]["within_bracket"] and not c["civilian_factories"]["central_within_tolerance"]
    assert c["military_factories"]["central_within_tolerance"]   # |90-116| = 26 > 23.2 fails; |150-160| = 10 <= 32
    assert c["rifles_per_day"]["central_within_tolerance"]       # |2000-2200| = 200 <= 440
    assert iv.verdict(c) == iv.PARTIAL
    ok = iv.compare({**model, "civilian_factories": {"low": 100, "central": 110, "high": 120}}, published, 0.2)
    assert iv.verdict(ok) == iv.AGREES
    far = iv.compare({q: {"low": 1, "central": 2, "high": 3} for q in iv.QUANTITIES}, published, 0.2)
    assert iv.verdict(far) == iv.DISAGREES


def test_unrepresented_mechanics_and_frozen_evidence_are_stated(report):
    text = " ".join(report["unrepresented"])
    for word in ("infrastructure", "pause", "focuses", "law", "trade", "stockpile"):
        assert word in text
    assert "contradict" in report["frozen_evidence_bearing"][1]


def test_registers_record_the_result():
    register = json.loads((REPO / "evidence" / "external_claims" / "stratemgames.json").read_text(encoding="utf-8"))
    claims = {c["id"]: c for c in register["claims"]}
    for cid in ("I06", "I07"):
        assert "L05c" in claims[cid]["model_validation"] and "DISAGREES" in claims[cid]["model_validation"]
    assert claims["I07"]["classification"] == "observed_gameplay"
    l05 = committed_projects()["L05"]
    assert l05["model_validation"]["status"] == "NOT_READY"
    assert any("industry_validation" in e for e in l05["model_validation"]["evidence"])
    assert l05["laboratory"]["status"] == "READY"
