"""Focused regressions for the designer bridge (Air Designer v0.8) and the air_designs planner."""
import hashlib
import io
import json
import re
import subprocess
import sys
from contextlib import redirect_stdout

import pytest

from tools.approx import designer_bridge as br
from tools.approx.air_designs import MISSIONS, AirDesignsError, designs_for, main

TECHS_1936 = ["basic_small_airframe", "basic_medium_airframe", "aa_lmg", "engines_1", "early_bombs",
              "air_torpedoe_1"]


@pytest.fixture(scope="module")
def air():
    mod, report = br.load_designer("air")
    return mod, report


@pytest.fixture(scope="module")
def compiled():
    return br.load_compiled()


def test_bundle_verified_against_manifest_and_embedded_hashes(air):
    _, report = air
    data = (br.PROJECT_DIR / br.BUNDLES["air"]["file"]).read_bytes()
    # independent re-read of the manifest row and the declared record count
    row = [ln for ln in br.MANIFEST.read_text(encoding="utf-8").splitlines() if "11_Air_Designer_v0.8" in ln]
    assert len(row) == 1 and hashlib.sha256(data).hexdigest() in row[0]
    assert report["files_verified"] == data.count(b"BEGIN FILE: ") == 42
    root = br.reconstruct("air")[0]
    for m in re.finditer(rb"BEGIN FILE: (.+?)\nSHA256: ([0-9a-f]{64})\n", data):
        f = root / m.group(1).decode()
        assert hashlib.sha256(f.read_bytes()).hexdigest() == m.group(2).decode()
    assert air[0].__file__.startswith(str(root))


def test_tampered_record_fails_closed():
    data = (br.PROJECT_DIR / br.BUNDLES["air"]["file"]).read_bytes()
    tampered = data.replace(b"Aircraft Designer v0.8", b"Aircraft Designer v0.9", 1)
    assert tampered != data
    with pytest.raises(br.DesignerBridgeError):
        br.parse_records(tampered)


def test_unsupported_bundle_fails_closed():
    # land became supported in X014 (byte-verified bundle 03); any other kind still fails closed
    with pytest.raises(br.DesignerBridgeError, match="no verified bridge"):
        br.reconstruct("land_combat_simulator")


def test_compiled_data_provenance_matches_pinned_zip(compiled):
    data, report = compiled
    assert report["provenance_files_verified"] == len(data["provenance"]["files"]) > 100
    assert report["source_set_sha256"] == br.load_designer("air")[0].EXPECTED_SOURCE_SET_SHA256


def test_air_goldens_pass_through_bridge(air, compiled):
    mod, _ = air
    suite = br.golden_suite("air")
    assert suite["source_set_sha256"] == mod.EXPECTED_SOURCE_SET_SHA256
    calc = mod.AircraftStatCalculator.from_compiled(compiled[0])
    assert len(suite["cases"]) == 10
    for case in suite["cases"]:
        r = calc.calculate(mod.AircraftDesign.from_dict(case["design"]),
                           mod.AircraftDesignContext.from_dict(case["context"]))
        e = case["expected"]
        assert r.design_id == e["design_id"]
        assert r.resolved_role == e["resolved_role"]
        assert dict(r.stats) == e["stats"]
        assert dict(r.resources) == e["resources"]
    neg = suite["negative_cases"][0]
    with pytest.raises(mod.AircraftStatCalculationError) as ei:
        calc.calculate(mod.AircraftDesign.from_dict(neg["design"]), mod.AircraftDesignContext.from_dict(neg["context"]))
    assert ei.value.partial_result.stat("weight") == neg["expected_weight"]


def test_bundle_own_validation_suite_passes(air):
    root = br.reconstruct("air")[0]
    out = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"], cwd=root,
                         env={"PYTHONPATH": str(root / "src"), "PATH": ""}, capture_output=True, text=True,
                         timeout=600)
    assert out.returncode == 0, out.stdout[-2000:]
    assert re.search(r"\b86 passed\b", out.stdout)


@pytest.mark.parametrize("mission", sorted(MISSIONS))
def test_listed_designs_equal_direct_designer_calls(mission, air, compiled):
    mod, _ = air
    sec = designs_for(mission, TECHS_1936, top=3, limit=40)
    assert sec["designs"], mission
    calc = mod.AircraftStatCalculator.from_json(br.PROJECT_DIR / br.COMPILED_BUNDLE)
    ctx = mod.AircraftDesignContext.from_dict({"game_version": "1.19.2", "enabled_dlcs": ["By Blood Alone"],
                                               "technologies": sorted(TECHS_1936)})
    for row in sec["designs"]:
        r = calc.calculate(mod.AircraftDesign.from_dict(row["design"]), ctx)
        assert r.design_id == row["design_id"]
        assert dict(r.stats) == row["stats"]
        assert dict(r.resources) == row["resources"]
        assert r.resolved_role == MISSIONS[mission][0]
        assert row["stats_tag"] == "SOURCE_DERIVED"
        assert row["objective"]["status"] == "APPROXIMATED"
    vals = [r["objective"]["value"] for r in sec["designs"]]
    assert vals == sorted(vals, reverse=True)
    assert sec["objective"]["status"] == "APPROXIMATED" and sec["search_bounds"]["status"] == "APPROXIMATED"


def test_limit_reported_and_per_ic_objective():
    sec = designs_for("fighter", TECHS_1936, objective="air_attack/ic", top=2, limit=5)
    assert sec["search_bounds"]["value"]["stopped_by_limit"] is True
    assert any("generated prefix" in u["value"] for u in sec["unresolved"])
    for r in sec["designs"]:
        assert r["objective"]["value"] == pytest.approx(
            r["mission_stats"]["air_superiority"]["air_attack"] / r["mission_stats"]["air_superiority"]["build_cost_ic"])


def test_no_buildable_design_is_unresolved():
    sec = designs_for("cas", ["basic_small_airframe", "aa_lmg", "engines_1"], top=2, limit=20)
    assert sec["designs"] == []
    assert any(u["status"] == "UNRESOLVED" and "no buildable cas design" in u["value"] for u in sec["unresolved"])


@pytest.mark.parametrize("mission", ["strategic", "port_strike", "interceptor", ""])
def test_unsupported_mission_fails_closed(mission):
    with pytest.raises(AirDesignsError, match="UNRESOLVED"):
        designs_for(mission, TECHS_1936)
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(["--tag", "ROM", "--date", "1936.1.1", "--mission", mission])
    assert rc == 2
    out = json.loads(buf.getvalue())
    assert out["status"] == "FAILED_CLOSED" and out["classification"] == "PLANNING_APPROXIMATION"


def test_cli_end_to_end_labels():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(["--tag", "ROM", "--date", "1936.6.1", "--mission", "fighter", "--top", "2", "--limit", "30",
                   "--assume-technologies", *TECHS_1936])
    assert rc == 0
    rep = json.loads(buf.getvalue())
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False
    assert rep["assumed_technologies"]["status"] == "APPROXIMATED"
    assert rep["enabled_dlcs"] == {"value": ["By Blood Alone"], "status": "APPROXIMATED",
                                   "note": "user assumption (default By Blood Alone)"}
    assert len(rep["designs"]) == 2 and all(d["resolved_role"] == "fighter" for d in rep["designs"])
