"""V01b regressions: registered IND-001 spec and prediction, mod generator, static checker, owner scripts (static only)."""
import copy
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(HERE)]
import build_mod as bm  # noqa: E402
import check_mod as cm  # noqa: E402
import experiment_spec as es  # noqa: E402
import register_prediction as rp  # noqa: E402

SPEC = HERE / "experiments" / "IND-001.json"
PRED = HERE / "predictions" / "IND-001.prediction.json"


def spec():
    return json.loads(SPEC.read_text(encoding="utf-8"))


def tree(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


@pytest.fixture()
def built(tmp_path):
    bm.build(spec(), tmp_path)
    return tmp_path


# ---- registered experiment and prediction
def test_spec_is_valid_and_registered_with_the_prediction_hash():
    s = es.validate_experiment(spec())
    assert s["prediction"]["status"] == "REGISTERED"
    assert s["prediction"]["sha256"] == hashlib.sha256(PRED.read_bytes()).hexdigest()
    assert rp.main([str(SPEC), str(PRED), "--check"]) == 0
    assert s["dataset_role"] == "VALIDATION"


def test_prediction_was_registered_before_any_observation():
    p = json.loads(PRED.read_text(encoding="utf-8"))
    assert p["registered_before_observation"] is True and p["observations_present"] is False
    assert p["game"]["version"] == "1.19.2" and p["game"]["version_basis"] == "PINNED_FILES"
    assert p["game"]["archive_sha256"] == "f5cda349e661ab608534f15723ecc591d890873d3221a35092412c8c52cdb845"
    assert re.fullmatch(r"[0-9a-f]{40}", p["repository_commit_at_generation"])
    assert p["repository_commit_at_generation"] == spec()["prediction"]["registered_commit"]
    assert p["lab"]["exactness_evidence"] is False and p["span"]["days"] == 31
    eq = p["predicted"]["equipment_units_produced"]
    assert eq["low"] <= eq["central"] <= eq["high"] and eq["equipment"] == "infantry_equipment_1"
    assert not list((ROOT / "evidence").glob("**/IND-001*observ*")), "no observation may exist before registration"


def test_prediction_reproduces_from_the_lab_and_pinned_files():
    fresh = rp.predict(spec(), "0" * 40)
    committed = json.loads(PRED.read_text(encoding="utf-8"))
    fresh.pop("repository_commit_at_generation")
    committed.pop("repository_commit_at_generation")
    assert fresh == committed


def test_wrong_registration_hash_is_detected(tmp_path):
    s = spec()
    s["prediction"]["sha256"] = "0" * 64
    p = tmp_path / "s.json"
    p.write_text(json.dumps(s))
    assert rp.main([str(p), str(PRED), "--check"]) == 1


# ---- generator
def test_generation_is_deterministic_and_checked(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    bm.build(spec(), a)
    bm.build(spec(), b)
    assert tree(a) == tree(b)
    assert cm.check_mod(a) == []
    assert cm.main([str(a)]) == 0


def test_descriptor_fields_and_version_mapping(built):
    outer = (built / "hoi4_optimiser_validation.mod").read_text()
    inner = (built / "hoi4_optimiser_validation/descriptor.mod").read_text()
    assert 'supported_version="1.19.*"' in outer and 'path="mod/hoi4_optimiser_validation"' in outer
    assert "path=" not in inner and 'name="HOI4 Optimiser Validation (testing only)"' in inner
    assert bm.supported_version("1.20.2") == "1.20.*"
    with pytest.raises(bm.BuildError):
        bm.supported_version("v?")


def test_every_spec_intervention_is_documented_and_no_formula_is_touched(built):
    md = (built / "hoi4_optimiser_validation/INTERVENTIONS.md").read_text()
    for i in spec()["setup"]["interventions"]:
        assert i["id"] in md and i["possible_influence"] in md
    for d in ("defines", "units", "technologies"):
        assert not (built / "hoi4_optimiser_validation/common" / d).exists()


def test_generator_fails_closed():
    s = spec()
    s["prediction"] = {"status": "NOT_REGISTERED", "assumptions": ["x"]}
    with pytest.raises(bm.BuildError):
        bm.build(s, Path("/nonexistent_never_written"))
    other = copy.deepcopy(spec())
    other["id"] = "IND-002"
    other["catalogue_id"] = "IND-002"
    with pytest.raises((bm.BuildError, es.SpecError)):
        bm.build(other, Path("/nonexistent_never_written"))
    assert not Path("/nonexistent_never_written").exists()


# ---- static checker mutations
def test_checker_catches_each_mutation(built):
    script = built / "hoi4_optimiser_validation/common/on_actions/zz_val_on_actions.txt"
    good = script.read_text()

    def run(mutated):
        script.write_text(mutated)
        return cm.check_mod(built)

    assert any("unclosed" in p for p in run(good.rstrip()[:-1]))
    assert any("closing brace" in p for p in run(good + "}\n"))
    assert any("unknown key 'set_country_flag'" in p for p in run(good.replace("log = ", "set_country_flag = x\n\t\t\tlog = ", 1)))
    assert any("manifest mismatch" in p for p in run(good + "# edited\n"))
    script.write_text(good)
    assert cm.check_mod(built) == []
    d = built / "hoi4_optimiser_validation/descriptor.mod"
    d.write_text(d.read_text().replace('supported_version="1.19.*"\n', ""))
    assert any("supported_version" in p for p in cm.check_mod(built))
    (built / "hoi4_optimiser_validation/common/defines").mkdir()
    assert any("overrides no formulas" in p for p in cm.check_mod(built))


def test_comments_and_strings_do_not_confuse_the_checker():
    assert cm.check_script('on_actions = { # { stray\n on_startup = { effect = { log = "}{ }" } } }\n', set()) == []


def test_known_names_exist_in_the_pinned_files():
    names = set(cm.KNOWN_EFFECTS) | {"on_startup", "on_daily_GER"}
    found = set()
    with zipfile.ZipFile(ROOT / "baseline/v089/project/HOI4 basic information.zip") as z:
        for n in z.namelist():
            if n.endswith(".txt") and n.startswith(("common/", "history/")):
                t = z.read(n).decode("utf-8-sig", "replace")
                found |= {k for k in names if k in t}
            if found == names:
                break
    assert found == names


# ---- owner scripts (not executed: no PowerShell in the scheduled environment)
def test_install_script_writes_only_inside_the_user_mod_folder():
    t = (HERE / "install_testing_mod.ps1").read_text(encoding="utf-8")
    assert "WhatIfOnly" in t and "INSTALLED_FILES.txt" in t
    for bad in ("steamapps", "Invoke-WebRequest", "curl", "Start-Process", "Remove-Item", "Set-ItemProperty", "reg add"):
        assert bad not in t, bad
    writes = re.findall(r"(?:Copy-Item|New-Item|Set-Content)[^\n]*", t)
    assert writes and all(("$modRoot" in w or "$destDir" in w) for w in writes)


def test_uninstall_script_removes_only_listed_files():
    t = (HERE / "uninstall_testing_mod.ps1").read_text(encoding="utf-8")
    assert "INSTALLED_FILES.txt" in t and "'\\.\\.'" in t and "StartsWith($modRoot)" in t
    assert "steamapps" not in t and "Remove-Item -Recurse" not in t


# ---- V01d: LAND-001
LAND = HERE / "experiments" / "LAND-001.json"
LAND_PRED = HERE / "predictions" / "LAND-001.prediction.json"


def land_spec():
    return json.loads(LAND.read_text(encoding="utf-8"))


def test_land_spec_is_registered_before_observation():
    s = es.validate_experiment(land_spec())
    assert s["prediction"]["sha256"] == hashlib.sha256(LAND_PRED.read_bytes()).hexdigest()
    assert rp.main([str(LAND), str(LAND_PRED), "--check"]) == 0
    p = json.loads(LAND_PRED.read_text(encoding="utf-8"))
    assert p["registered_before_observation"] is True and p["observations_present"] is False
    assert p["repository_commit_at_generation"] == s["prediction"]["registered_commit"]
    st = p["predicted"]["stochastic"]
    assert st["outcome_probability"] == {"Attacker wins": 1.0}
    assert st["hours"]["p05"] <= st["hours"]["median"] <= st["hours"]["p95"] < s["lab_scenario"]["scenario"]["battle"]["max_hours"]


def test_land_prediction_reproduces_from_the_lab_and_pinned_files():
    fresh = rp.predict(land_spec(), "0" * 40)
    committed = json.loads(LAND_PRED.read_text(encoding="utf-8"))
    for d in (fresh, committed):
        d.pop("repository_commit_at_generation")
    assert fresh == committed


def test_land_mod_is_deterministic_checked_and_shares_the_lab_scenario(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    bm.build(land_spec(), a)
    bm.build(land_spec(), b)
    assert tree(a) == tree(b)
    assert cm.check_mod(a) == []
    root = a / bm.MOD_DIR
    sides = land_spec()["lab_scenario"]["scenario"]["sides"]
    for tag, side, province in (("ROM", "mine", 6682), ("HUN", "enemy", 9656)):
        oob = (root / f"history/units/VAL_LAND001_{tag}.txt").read_text(encoding="utf-8")
        group = sides[side]["groups"][0]
        assert oob.count("division = {") == group["quantity"]
        assert oob.count("infantry = {") == group["template"]["line"]["infantry"]
        assert oob.count(f"location = {province}\n") == group["quantity"]
    on = (root / "common/on_actions/zz_val_on_actions.txt").read_text(encoding="utf-8")
    assert "declare_war_on = { target = HUN type = annex_everything }" in on and 'load_oob = "VAL_LAND001_HUN"' in on


def test_land_checker_catches_a_missing_order_of_battle_and_unknown_key(tmp_path):
    bm.build(land_spec(), tmp_path)
    oob = tmp_path / bm.MOD_DIR / "history/units/VAL_LAND001_HUN.txt"
    oob.write_text(oob.read_text(encoding="utf-8").replace("location =", "locaton ="), encoding="utf-8")
    assert any("unknown key 'locaton'" in p for p in cm.check_mod(tmp_path))
    oob.unlink()
    assert any("missing history/units/VAL_LAND001_HUN.txt" in p for p in cm.check_mod(tmp_path))


def test_land_provinces_owners_and_removed_templates_match_the_pinned_files():
    controlled = {c["name"]: c["value"] for c in land_spec()["controlled_variables"]}
    with zipfile.ZipFile(ROOT / "baseline/v089/project/HOI4 basic information.zip") as z:
        owners = {}
        for name in z.namelist():
            if name.startswith("history/states/") and name.endswith(".txt"):
                text = re.sub(r"#.*", "", z.read(name).decode("utf-8-sig", "replace"))
                owner, provinces = re.search(r"\bowner\s*=\s*(\w+)", text), re.search(r"\bprovinces\s*=\s*\{([^}]*)\}", text)
                if owner and provinces:
                    owners.update({int(p): owner.group(1) for p in provinces.group(1).split()})
        for tag, province in controlled["provinces"].items():
            assert owners[province] == tag
        definition = {l.split(";")[0]: l.split(";") for l in z.read("map/definition.csv").decode("utf-8", "replace").splitlines()}
        assert all(definition[str(p)][6] == "plains" for p in controlled["provinces"].values())
        for tag, names in controlled["vanilla_templates_removed"].items():
            units = "".join(z.read(n).decode("utf-8-sig", "replace") for n in z.namelist()
                            if re.fullmatch(rf"history/units/{tag}_(1936|1936_nsb|wuw_1936)\.txt", n))
            assert all(f'"{n}"' in units for n in names), tag
