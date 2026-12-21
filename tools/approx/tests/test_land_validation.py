"""L01h: mechanic checks of land_lab against external claims C01, C02, T04 and A01-A07 (pinned measured effects)."""
import json
import re

import pytest

from tools.approx import land_validation as lv
from tools.approx.clausewitz import open_pinned
from tools.approx.project_readiness import committed_projects


@pytest.fixture(scope="module")
def report():
    with open_pinned() as zf:
        return lv.build_report(zf)


def check(report, claim_id):
    return next(c for c in report["checks"] + report["cited_not_rechecked"] if c["claim_id"] == claim_id)


def test_verdicts_and_classification(report):
    assert report["verdicts"] == {"A01": "AGREES", "A02": "NOT_ISOLATED", "A03": "NOT_ISOLATED",
                                  "A04": "NOT_ISOLATED", "A05": "AGREES", "A06": "NOT_ISOLATED", "A07": "AGREES",
                                  "C01": "AGREES", "C02": "PARTIAL", "T04": "AGREES"}
    assert report["exactness_evidence"] is False and report["classification"] == "PLANNING_APPROXIMATION"


def test_defines_read_from_the_pinned_files(report):
    with open_pinned() as zf:
        d = lv.read_defines(zf)
        text = zf.read(lv.DEFINES).decode("utf-8", "replace")
    assert d["PIERCING_THRESHOLDS"] == [1.0, 0.75, 0.5, 0.0]
    assert d["PIERCING_THRESHOLD_DAMAGE_VALUES"] == [1.0, 0.8, 0.65, 0.5]
    assert d["LAND_COMBAT_STR_ARMOR_DEFLECTION_FACTOR"] == d["LAND_COMBAT_ORG_ARMOR_DEFLECTION_FACTOR"] == 0.5
    assert d["LAND_AIR_COMBAT_MAX_PLANES_PER_ENEMY_WIDTH"] == 3 and d["CAS_NIGHT_ATTACK_FACTOR"] == 0.1
    assert re.search(r"ANTI_AIR_MAXIMUM_DAMAGE_REDUCTION_FACTOR\s*=\s*0\.75", text)


def test_c01_tiers_hand_checked(report):
    c = check(report, "C01")
    got = {p["piercing_over_armor"]: (p["measured_strength_share"], p["measured_organisation_share"])
           for p in c["probes"]}
    want = {1.5: 1.0, 1.0: 1.0, 0.99: 0.8, 0.75: 0.8, 0.74: 0.65, 0.5: 0.65, 0.49: 0.5, 0.1: 0.5}
    assert set(got) == set(want)
    for ratio, share in want.items():
        assert got[ratio] == (pytest.approx(share), pytest.approx(share))


def test_c02_halving_only_below_half_ratio(report):
    c = check(report, "C02")
    assert c["verdict"] == lv.PARTIAL
    within = {p["piercing_over_armor"]: p["within"] for p in c["probes"]}
    assert within == {0.99: False, 0.75: False, 0.74: False, 0.5: False, 0.49: True, 0.1: True}
    assert "UNRESOLVED" in c["note"]


def test_t04_template_pairing(report):
    t = check(report, "T04")
    assert t["target_division_armor"] == pytest.approx(23.25) and t["enemy_infantry_piercing"] == pytest.approx(4.0)
    assert t["piercing_over_armor"] < 0.5 and t["piercing_needed_to_leave_the_floor"] == pytest.approx(11.625)
    assert t["measured_strength_share"] == pytest.approx(0.5) and t["measured_organisation_share"] == pytest.approx(0.5)


def test_cas_checks(report):
    a01 = {(p["planes"], p["enemy_width"]): p["measured_participating"] for p in check(report, "A01")["probes"]}
    assert a01 == {(400, 20): 60, (400, 40): 120, (400, 60): 180, (50, 40): 50}
    a05 = {p["night_fraction"]: p["measured_strength_share"] for p in check(report, "A05")["probes"]}
    assert a05 == {0.0: pytest.approx(1.0), 0.5: pytest.approx(0.55), 1.0: pytest.approx(0.1)}
    a07 = {p["divisional_air_attack"]: p["measured_reduction"] for p in check(report, "A07")["probes"]}
    assert a07[15] == pytest.approx(0.1595, abs=1e-4) and a07[25] == pytest.approx(0.3125)
    assert a07[32] == pytest.approx(0.4211, abs=1e-4) and a07[55.77] == pytest.approx(0.7498, abs=1e-4)
    assert check(report, "A02")["verdict"] == lv.NOT_ISOLATED and "no terrain" in check(report, "A02")["note"]


def test_no_claimed_value_is_fitted():
    """The probes' claimed values are fixed in the module, independent of any measurement."""
    assert lv.C01_PROBES[0] == (1.5, 1.0) and lv.C01_PROBES[-1] == (0.1, 0.5)
    assert lv.AA_PROBES == ((15, 0.16), (25, 0.3125), (32, 0.42), (55.77, 0.75))


def test_register_updated():
    reg = lv.claim_register()
    assert reg["T04"]["classification"] == "external_model" and "AGREES" in reg["T04"]["model_validation"]
    assert reg["A02"]["classification"] == "PENDING" and "NOT_ISOLATED" in reg["A02"]["model_validation"]
    assert "AGREES" in reg["A07"]["model_validation"] and "PARTIAL" in reg["C02"]["model_validation"]


def test_cli_and_readiness(capsys, tmp_path):
    assert lv.main(["--format", "json", "--zip", str(tmp_path / "missing.zip")]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "FAILED_CLOSED"
    projects = committed_projects()
    for pid in ("L01", "L04"):
        record = projects[pid]
        assert record["model_validation"]["status"] == "NOT_READY" and record["model_validation"]["failures"]
        assert record["laboratory"]["status"] == "READY"
