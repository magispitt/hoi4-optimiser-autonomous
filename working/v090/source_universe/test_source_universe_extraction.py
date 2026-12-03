import copy
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

import verify_source_universe_extraction as v

PACKAGE_TEST = "tests/test_factory_efficiency_source_universe.py"
# The package test hard-codes this path; it exists only in the original authoring environment.
PACKAGE_GAME_ZIP = Path("/mnt/data/HOI4 basic information.zip")


def _catalogue():
    return json.loads((v.HERE / v.MEMBERS[1]).read_text(encoding="utf-8"))


def test_extraction_is_byte_identical_and_recorded():
    v.verify_extraction()


@pytest.mark.parametrize("member", v.MEMBERS)
def test_changed_member_fails_closed_and_is_not_patched(tmp_path, member):
    target = tmp_path / "copy"
    shutil.copytree(v.HERE, target)
    changed = (target / member).read_bytes() + b"\n"
    (target / member).write_bytes(changed)
    with pytest.raises(v.SourceUniverseError, match="differs from ZIP"):
        v.verify_extraction(target)
    assert (target / member).read_bytes() == changed


def test_every_catalogue_define_matches_pinned_game_file():
    rows = v.cross_check_defines(_catalogue(), v.read_game_defines())
    assert {row["define"] for row in rows} == set(_catalogue()["values"])
    assert len(rows) == 3


@pytest.mark.parametrize("field,value,message", [("literal", 999, "game literal"), ("line", 1, "line")])
def test_define_disagreement_is_reported(field, value, message):
    catalogue = copy.deepcopy(_catalogue())
    catalogue["values"]["BASE_FACTORY_MAX_EFFICIENCY_FACTOR"][field] = value
    with pytest.raises(v.SourceUniverseError, match=message):
        v.cross_check_defines(catalogue, v.read_game_defines())


def test_override_in_another_defines_file_fails_closed():
    lua = v.read_game_defines()
    lua["common/defines/zz_override.lua"] = b"NDefines.NProduction.BASE_FACTORY_EFFICIENCY_GAIN = 2\n"
    with pytest.raises(v.SourceUniverseError, match="exactly one assignment"):
        v.cross_check_defines(_catalogue(), lua)


def test_coverage_receipt_stays_fail_closed_and_pinned():
    receipt = json.loads((v.HERE / v.MEMBERS[2]).read_text(encoding="utf-8"))
    assert receipt["source_zip_sha256"] == v.GAME_ZIP_SHA256
    assert receipt["root_ledger_status"] == "FAIL_CLOSED_CHAT1_SNAPSHOT_NOT_PROVIDED"
    assert receipt["complete_executable_transitive_semantics"] is False


def test_nothing_in_workspace_imports_the_diagnostics():
    offenders = [str(p) for p in (v.ROOT / "workspace").rglob("*.py")
                 if any(token in p.read_text(encoding="utf-8", errors="replace")
                        for token in ("factory_efficiency_source_resolver", "source_universe"))]
    assert offenders == []


def test_package_tests_pass_with_only_the_absent_input_skipped(tmp_path):
    """Run the package's own unmodified tests in a temporary unpack of the pinned ZIP.

    ``test_pinned_source_bytes`` is skipped, with a reason, when its hard-coded input path is absent. The same
    resolver method is then exercised against the repository's pinned copy as a separate check.
    """
    v.verify_extraction()
    with zipfile.ZipFile(v.SOURCE_ZIP) as zf:
        zf.extractall(tmp_path)
    runner = """
import importlib.util, pathlib, sys, unittest
spec = importlib.util.spec_from_file_location("package_tests", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
if not pathlib.Path(sys.argv[2]).is_file():
    case = module.SourceUniverseTests
    case.test_pinned_source_bytes = unittest.skip("input absent: " + sys.argv[2])(case.test_pinned_source_bytes)
result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(module))
print("COUNTS", result.testsRun, len(result.failures), len(result.errors), len(result.skipped))
module.FactoryEfficiencySourceUniverse.from_directory(module.BASE).check_source_bytes(sys.argv[3])
print("REPOSITORY_PINNED_SOURCE_BYTES_OK")
"""
    run = subprocess.run([sys.executable, "-B", "-c", runner, str(tmp_path / PACKAGE_TEST), str(PACKAGE_GAME_ZIP),
                          str(v.GAME_ZIP)], capture_output=True, text=True, cwd=tmp_path, check=False)
    print(run.stdout + run.stderr)
    assert run.returncode == 0, run.stderr
    skipped = 0 if PACKAGE_GAME_ZIP.is_file() else 1
    assert f"COUNTS 23 0 0 {skipped}" in run.stdout
    assert "REPOSITORY_PINNED_SOURCE_BYTES_OK" in run.stdout
