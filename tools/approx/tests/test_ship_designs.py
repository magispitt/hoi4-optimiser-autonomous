"""Focused regressions for the Ship Designer v0.5 bridge and the ship_designs planner."""
import hashlib
import io
import json
import re
import subprocess
import sys
from contextlib import redirect_stdout

import pytest

from tools.approx import designer_bridge as br
from tools.approx.ship_designs import HULLS, ShipDesignsError, designs_for, main

TECHS = ["early_ship_hull_light", "basic_ship_hull_light", "early_ship_hull_cruiser", "basic_ship_hull_cruiser", "early_ship_hull_heavy",
         "early_ship_hull_submarine", "basic_battery", "basic_torpedo", "basic_depth_charges", "gw_artillery",
         "basic_medium_battery", "basic_heavy_battery", "electronic_mechanical_engineering"]
# bundle tests that read the compiled data from the bundle author's absolute path /mnt/data; their
# content (full compiled data replays the goldens) is covered by test_ship_goldens_pass_through_bridge
ABSOLUTE_PATH_TESTS = ["tests/test_ship_designer.py::test_v02_full_compact_data_replays_all_positive_goldens_exactly",
                       "tests/test_ship_designer.py::test_v03_reduced_generator_portable_fixture_matches_full_compiled_order_exactly"]


@pytest.fixture(scope="module")
def ship():
    return br.load_designer("ship")


def test_bundle_verified(ship):
    mod, report = ship
    data = (br.PROJECT_DIR / br.BUNDLES["ship"]["file"]).read_bytes()
    row = [ln for ln in br.MANIFEST.read_text(encoding="utf-8").splitlines() if "15_Ship_Designer_v0.5" in ln]
    assert len(row) == 1 and hashlib.sha256(data).hexdigest() in row[0]
    assert report["files_verified"] == data.count(b"BEGIN FILE: ") == 59
    assert mod.__version__ == "0.5.0" and mod.__file__.startswith(br.reconstruct("ship")[1]["root"])
    assert br.ship_unlocks()["source_set_sha256"] == mod.EXPECTED_SOURCE_SET_SHA256


def test_ship_goldens_pass_through_bridge(ship):
    mod, _ = ship
    calc = mod.ShipStatCalculator.from_compiled(br.load_compiled()[0], br.ship_unlocks())
    root = br.reconstruct("ship")[0]
    res = mod.ShipGoldenVerifier.verify_file(calc, root / br.BUNDLES["ship"]["golden"]).to_dict()
    assert res["passed"] is True
    assert (res["positive_passed"], res["positive_total"]) == (11, 11)
    assert (res["negative_passed"], res["negative_total"]) == (2, 2)


def test_bundle_own_suite_on_reconstruction(ship):
    root = br.reconstruct("ship")[0]
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]
    for t in ABSOLUTE_PATH_TESTS:
        cmd += ["--deselect", t]
    out = subprocess.run(cmd, cwd=root, env={"PYTHONPATH": str(root / "src"), "PATH": ""}, capture_output=True,
                         text=True, timeout=600)
    assert out.returncode == 0, out.stdout[-2000:]
    assert re.search(r"\b73 passed, 2 deselected\b", out.stdout)


@pytest.mark.parametrize("hull", ["destroyer", "light_cruiser", "battleship", "submarine"])
def test_listed_designs_equal_direct_designer_calls(hull, ship):
    mod, _ = ship
    sec = designs_for(hull, TECHS, top=3, limit=25)
    assert sec["designs"], hull
    calc = mod.ShipStatCalculator.from_compiled(br.load_compiled()[0], br.ship_unlocks())
    ctx = mod.ShipDesignContext.from_dict({"game_version": "1.19.2", "enabled_dlcs": ["Man the Guns"],
                                           "technologies": sorted(TECHS)})
    for row in sec["designs"]:
        r = calc.calculate(mod.ShipDesign.from_dict(row["design"]), ctx).to_dict()
        assert r["design_id"] == row["design_id"]
        assert r["stats"] == row["stats"] and r["resources"] == row["resources"]
        assert mod.adapt_ship_stat_result(r).provenance.resolved_ship_class == HULLS[hull][1]
        assert row["stats_tag"] == "SOURCE_DERIVED" and row["objective"]["status"] == "APPROXIMATED"
        assert row["hull_id"].startswith(HULLS[hull][0] + "_")
    vals = [r["objective"]["value"] for r in sec["designs"]]
    assert vals == sorted(vals, reverse=True)


def test_bounds_printed_and_older_hulls_reported():
    sec = designs_for("destroyer", TECHS, top=2, limit=5, max_hulls=1)
    b = sec["search_bounds"]
    assert b["status"] == "APPROXIMATED"
    assert b["value"]["hulls_searched"] == ["ship_hull_light_2"] and b["value"]["stopped_by_limit"] is True
    msgs = " ".join(u["value"] for u in sec["unresolved"])
    assert "generated prefix" in msgs and "ship_hull_light_1" in msgs


def test_no_hull_unlocked_is_unresolved():
    sec = designs_for("carrier", ["basic_battery"], top=2, limit=5)
    assert sec["designs"] == [] and sec["search_bounds"]["value"]["hulls_searched"] == []
    assert any(u["status"] == "UNRESOLVED" and "no ship_hull_carrier hull" in u["value"] for u in sec["unresolved"])


@pytest.mark.parametrize("hull", ["frigate", "battlecruiser", "", "DD"])
def test_unsupported_hull_fails_closed(hull):
    with pytest.raises(ShipDesignsError, match="UNRESOLVED"):
        designs_for(hull, TECHS)
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(["--tag", "ROM", "--date", "1936.1.1", "--hull", hull])
    assert rc == 2 and json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"


def test_cli_bounded_smoke():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(["--tag", "ROM", "--date", "1936.6.1", "--hull", "destroyer", "--top", "2", "--limit", "20",
                   "--max-hulls", "1", "--assume-technologies", *TECHS])
    assert rc == 0
    rep = json.loads(buf.getvalue())
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False
    assert rep["enabled_dlcs"]["status"] == "APPROXIMATED"
    assert len(rep["designs"]) == 2 and all(d["resolved_ship_class"] == "DD" for d in rep["designs"])
