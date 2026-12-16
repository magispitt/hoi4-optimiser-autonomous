"""V01e regressions: CAS specs and predictions, local release bundle (static only)."""
from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_mod  # noqa: E402
import experiment_spec as es  # noqa: E402
import package_release as pr  # noqa: E402


def spec(eid):
    return json.loads((pr.HERE / "experiments" / f"{eid}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("eid,aa", [("CAS-001", False), ("CAS-002", True)])
def test_cas_spec_prediction_holds_both_models_and_is_not_runnable(eid, aa, tmp_path):
    s = es.validate_experiment(spec(eid))
    path = pr.HERE / "predictions" / f"{eid}.prediction.json"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == s["prediction"]["sha256"]
    models = json.loads(path.read_text(encoding="utf-8"))["predicted"]["hit_models"]
    assert set(models) == {"certified_kernel", "no_hit_factor"}
    assert models["no_hit_factor"]["hours"] < models["certified_kernel"]["hours"]
    assert (models["certified_kernel"]["cas_damage_removed_by_aa"] > 0) is aa
    assert ("anti_air" in s["lab_scenario"]["scenario"]["sides"]["enemy"]["groups"][0]["template"]["support"]) is aa
    with pytest.raises(build_mod.BuildError):
        build_mod.build(s, tmp_path)


def test_release_bundle_is_complete_deterministic_and_outside_the_repository(tmp_path):
    names = pr.write(tmp_path / "a.zip")
    pr.write(tmp_path / "b.zip")
    assert (tmp_path / "a.zip").read_bytes() == (tmp_path / "b.zip").read_bytes()
    for exp in pr.RUNNABLE:
        assert f"mods/{exp}/hoi4_optimiser_validation.mod" in names
        assert f"mods/{exp}/hoi4_optimiser_validation/descriptor.mod" in names
    assert set(pr.FILES) <= set(names) and not any("CAS-" in n for n in names)
    with zipfile.ZipFile(tmp_path / "a.zip") as z:
        assert z.testzip() is None
    with pytest.raises(ValueError):
        pr.write(pr.ROOT / "release.zip")
