"""Focused regressions for the Land Designer v0.14 bridge (X014, PLANNING_APPROXIMATION tooling).

Bundle 03 embeds no per-file hashes: it is verified by its bundle-level manifest sha256 only. The
tank (19) and division (27) golden corpora are unrecoverable (HAR-2026-11-30-X014-LAND-GOLDENS);
their suites are never run and never regenerated, and are reported UNRESOLVED."""
import hashlib
import io
import json
import shutil
from contextlib import redirect_stdout

import pytest

from tools.approx import designer_bridge as br

LAND = br.BUNDLES["land"]


@pytest.fixture(scope="module")
def land():
    return br.load_designer("land")


def test_bundle_verified_by_manifest_sha256(land):
    mod, report = land
    data = (br.PROJECT_DIR / LAND["file"]).read_bytes()
    assert hashlib.sha256(data).hexdigest() == report["bundle_sha256"] == \
        "f7f54213fd78e858886b3ef9c6f3b43d265024f6264b0c934f59193384546631" == br.manifest_sha256(LAND["file"])
    assert report["files_verified"] == data.count(b"BEGIN FILE: ") == 76
    assert "bundle-level sha256 only" in report["verification"]
    assert mod.__version__ == "0.14.0" and mod.__file__.startswith(report["root"])


def test_full_reference_equals_bundle04_without_lossless(land):
    _, report = land
    assert report["equals_bundle04_without_lossless"] is True
    assert report["bundle04_sha256"] == br.manifest_sha256(br.COMPILED_BUNDLE)
    root = br.reconstruct("land")[0]
    full = json.loads((root / br.LAND_FULL_REFERENCE).read_text(encoding="utf-8"))
    assert any("lossless" in r for r in full["records"]["equipment_module"])
    assert br._strip_lossless(full) == br.load_compiled()[0]


def test_land_tests_minus_goldens_pass_through_bridge(land):
    res = br.run_land_tests()
    assert res["passed"] == 187 and res["deselected"] == 1
    assert res["ignored_suites"] == ["tests/test_division_goldens.py", "tests/test_tank_goldens.py"]


def test_bundled_examples_pass_through_bridge(land):
    res = br.land_examples()
    assert res and all(v is True for v in res.values())
    assert res["example_9_1_infantry_stats"] is True


def test_goldens_unresolved_not_run_not_regenerated(land):
    root = br.reconstruct("land")[0]
    status = br.land_golden_status()
    suites = {s["suite"]: s for s in status if "suite" in s}
    assert {k: v["cases"] for k, v in suites.items()} == {"tests/test_tank_goldens.py": 19,
                                                           "tests/test_division_goldens.py": 27}
    assert all(s["status"] == "UNRESOLVED" for s in status)
    for s in suites.values():
        assert not (root / s["corpus"]).exists()
        assert not (root / "src" / "hoi4_land_designer" / s["corpus"]).exists()


def _corrupt_project(tmp_path, monkeypatch, mutate):
    proj = tmp_path / "project"
    proj.mkdir()
    data = (br.PROJECT_DIR / LAND["file"]).read_bytes()
    (proj / LAND["file"]).write_bytes(mutate(data))
    for name in (br.COMPILED_BUNDLE,):
        shutil.copy(br.PROJECT_DIR / name, proj / name)
    monkeypatch.setattr(br, "PROJECT_DIR", proj)
    monkeypatch.setattr(br, "_CACHE", {})


def test_corrupted_bundle_fails_closed(tmp_path, monkeypatch):
    _corrupt_project(tmp_path, monkeypatch, lambda d: d.replace(b"0.14.0", b"0.14.1", 1))
    with pytest.raises(br.DesignerBridgeError, match="!= manifest"):
        br.reconstruct("land")
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = br.main(["--verify", "land"])
    assert rc == 2 and json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"


def test_missing_record_fails_closed():
    data = (br.PROJECT_DIR / LAND["file"]).read_bytes()
    cut = data.replace(b"\nEND FILE: HANDOFF_MANIFEST.json\n", b"\nEND FILE: X\n", 1)
    with pytest.raises(br.DesignerBridgeError, match="expected 76"):
        br.parse_plain_records(cut, 76)


def test_author_zip_must_equal_pinned_zip(tmp_path):
    bogus = tmp_path / "HOI4 basic information.zip"
    bogus.write_bytes(b"not the pinned zip")
    with pytest.raises(br.DesignerBridgeError, match="not byte-identical"):
        br.ensure_land_author_zip(bogus)


def test_unknown_designer_still_fails_closed():
    with pytest.raises(br.DesignerBridgeError, match="no verified bridge"):
        br.reconstruct("naval_sim")
