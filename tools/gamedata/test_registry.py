"""V02b regressions: game-data registry, resolution and version-mismatch guards (static; no game files, no network)."""
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.gamedata import registry as R  # noqa: E402


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _registry_with_newer(tmp_path, kind="private_release", asset=b"synthetic export"):
    reg = json.loads(R.REGISTRY_PATH.read_text(encoding="utf-8"))
    src = {"kind": kind, "repository": "owner/private-data", "release_tag": "gamedata-1.20.0",
           "asset_name": "hoi4-gamedata-1.20.0.zip", "asset_sha256": _sha(asset)}
    if kind == "repository_zip":
        src = {"kind": kind, "path": reg["versions"]["1.19.2"]["source"]["path"],
               "sha256": reg["versions"]["1.19.2"]["source"]["sha256"]}
    reg["versions"]["1.20.0"] = {"status": "REGISTERED_UNSUPPORTED", "manifest": None, "manifest_sha256": None,
                                 "manifest_id": "synthetic", "source": src, "simulators": {}}
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(reg), encoding="utf-8")
    return path, asset


def test_baseline_registry_matches_files_and_default_is_unchanged():
    reg = R.load_registry()
    assert reg["default_version"] == "1.19.2" and list(reg["versions"]) == ["1.19.2"]
    e = reg["versions"]["1.19.2"]
    assert R.sha256_file(ROOT / e["manifest"]) == e["manifest_sha256"]
    r = R.resolve()
    assert r["version"] == "1.19.2" and r["present"] and r["kind"] == "repository_zip"
    assert R.sha256_file(r["path"]) == e["source"]["sha256"]
    manifest = json.loads((ROOT / e["manifest"]).read_text(encoding="utf-8"))
    assert e["manifest_id"].endswith(manifest["files_digest"]) and manifest["game_version"] == "1.19.2"
    # default resolution leaves each tool's own default archive untouched
    assert R.resolve_for_tool(None) == (None, {"versions": ["1.19.2"], "mismatch": False, "banner": None})
    from tools.approx.clausewitz import PINNED_ZIP
    assert R.resolve_zip() == PINNED_ZIP


def test_unregistered_or_malformed_version_fails_closed():
    with pytest.raises(R.VersionError, match="not registered"):
        R.resolve("1.99.0")
    with pytest.raises(R.VersionError, match="malformed"):
        R.resolve("latest; rm")


def test_check_versions_rejects_mismatch_and_override_is_labelled():
    spec_a = {"game": {"version": "1.19.2"}}
    lab_b = {"game_version": "1.20.0"}
    with pytest.raises(R.VersionMismatchError, match="VERSION_INCOMPATIBLE"):
        R.check_versions([spec_a, lab_b])
    res = R.check_versions([spec_a, lab_b], allow_mismatch=True)
    assert res["mismatch"] and res["banner"].startswith("VERSION_MISMATCH") and "1.20.0" in res["banner"]
    rep = R.label_report({}, res)
    assert rep["VERSION_MISMATCH"] == res["banner"] and rep["game_version_check"]["mismatch"] is True
    assert R.check_versions([spec_a, {"game_version": "1.19.2"}])["mismatch"] is False
    with pytest.raises(R.VersionError, match="no game version"):
        R.check_versions([spec_a, {"name": "undeclared"}])


def test_cache_must_be_outside_the_git_tree(tmp_path):
    with pytest.raises(R.VersionError, match="inside the repository"):
        R.cache_dir({R.CACHE_ENV: str(ROOT / "gamedata" / "cache")})
    assert R.cache_dir({R.CACHE_ENV: str(tmp_path)}) == tmp_path.resolve()


def test_missing_cached_archive_fails_with_fetch_instruction(tmp_path):
    path, _ = _registry_with_newer(tmp_path)
    reg = R.load_registry(path)
    env = {R.CACHE_ENV: str(tmp_path / "cache")}
    with pytest.raises(R.VersionError, match="registry.py fetch 1.20.0"):
        R.resolve_zip("1.20.0", reg, env)


def _fake_gh(asset, release_ok=True):
    def run(cmd, capture_output=True, check=False):
        out = subprocess.CompletedProcess(cmd, 0, b"", b"")
        if "releases/tags" in cmd[-1]:
            if not release_ok:
                return subprocess.CompletedProcess(cmd, 1, b"", b"HTTP 404 Not Found")
            out.stdout = json.dumps({"assets": [{"name": "hoi4-gamedata-1.20.0.zip", "id": 7}]}).encode()
        else:
            out.stdout = asset
        return out
    return run


def test_fetch_downloads_verifies_and_caches_outside_tree(tmp_path):
    path, asset = _registry_with_newer(tmp_path)
    reg = R.load_registry(path)
    env = {R.CACHE_ENV: str(tmp_path / "cache")}
    out = R.fetch("1.20.0", reg, env, run=_fake_gh(asset))
    assert out.read_bytes() == asset and tmp_path in out.parents
    assert R.resolve_zip("1.20.0", reg, env) == out
    out.write_bytes(b"tampered")
    with pytest.raises(R.VersionError, match="does not match the registered SHA-256"):
        R.resolve_zip("1.20.0", reg, env)


def test_fetch_failures_are_clear(tmp_path):
    path, asset = _registry_with_newer(tmp_path)
    reg = R.load_registry(path)
    env = {R.CACHE_ENV: str(tmp_path / "cache")}
    with pytest.raises(R.VersionError, match="could not read the release"):
        R.fetch("1.20.0", reg, env, run=_fake_gh(asset, release_ok=False))
    with pytest.raises(R.VersionError, match="does not match the manifest"):
        R.fetch("1.20.0", reg, env, run=_fake_gh(b"other bytes"))
    assert not (tmp_path / "cache" / "1.20.0").exists()
    with pytest.raises(R.VersionError, match="stored in the repository"):
        R.fetch("1.19.2", reg, env)


def test_register_manifest_adds_versions_and_never_overwrites(tmp_path):
    reg_copy = tmp_path / "registry.json"
    reg_copy.write_text(R.REGISTRY_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    man = {"schema": "hoi4_gamedata_manifest/1", "game_version": "1.20.0", "files_digest": "ab" * 32,
           "storage": {"repository": "owner/private-data", "release_tag": "gamedata-1.20.0",
                       "asset_name": "hoi4-gamedata-1.20.0.zip", "asset_sha256": "cd" * 32}}
    mp = tmp_path / "m.json"
    mp.write_text(json.dumps(man), encoding="utf-8")
    e = R.register_manifest(mp, reg_copy)
    assert e["status"] == "REGISTERED_UNSUPPORTED" and e["source"]["kind"] == "private_release"
    assert sorted(R.load_registry(reg_copy)["versions"]) == ["1.19.2", "1.20.0"]
    assert R.load_registry(reg_copy)["versions"]["1.19.2"] == R.load_registry()["versions"]["1.19.2"]
    with pytest.raises(R.VersionError, match="already registered"):
        R.register_manifest(mp, reg_copy)
    del man["storage"]["asset_sha256"]
    man["game_version"] = "1.21.0"
    mp.write_text(json.dumps(man), encoding="utf-8")
    with pytest.raises(R.VersionError, match="storage.asset_sha256 missing"):
        R.register_manifest(mp, reg_copy)


def test_cli_exit_codes(capsys):
    assert R.main(["list"]) == 0
    assert R.main(["check", "1.19.2", "1.19.2"]) == 0
    assert R.main(["check", "1.19.2", "1.20.0"]) == 2
    assert R.main(["check", "1.19.2", "1.20.0", "--allow-version-mismatch"]) == 0
    assert "VERSION_MISMATCH" in capsys.readouterr().out
    assert R.main(["resolve", "1.99.0"]) == 2


def _land_lab(args, env_extra=None, tmp_registry=None):
    import os
    env = dict(os.environ)
    if tmp_registry:
        env["HOI4_GAMEDATA_REGISTRY"] = str(tmp_registry)
    return subprocess.run([sys.executable, "-m", "tools.approx.land_lab", *args], cwd=ROOT, env=env,
                          capture_output=True, text=True)


def test_land_lab_default_unchanged_mismatch_rejected_and_override_labelled(tmp_path):
    path, _ = _registry_with_newer(tmp_path, kind="repository_zip")  # 1.20.0 registered, same synthetic archive
    ex = json.loads((ROOT / "tools/approx/land_scenarios/ger_attacks_fra_1939.json").read_text(encoding="utf-8"))
    ex["game_version"] = "1.20.0"
    sc = tmp_path / "sc.json"
    sc.write_text(json.dumps(ex), encoding="utf-8")
    # mismatched scenario version: fail closed, exit 2, nothing run
    bad = _land_lab([str(sc)], tmp_registry=path)
    assert bad.returncode == 2 and "VERSION_INCOMPATIBLE" in bad.stdout and "trajectories" not in bad.stdout
    # unregistered declared version also fails closed
    ex["game_version"] = "1.18.0"
    sc.write_text(json.dumps(ex), encoding="utf-8")
    assert _land_lab([str(sc)], tmp_registry=path).returncode == 2
    # explicit override: runs and is labelled prominently
    ex["game_version"] = "1.20.0"
    sc.write_text(json.dumps(ex), encoding="utf-8")
    ok = _land_lab([str(sc), "--allow-version-mismatch"], tmp_registry=path)
    assert ok.returncode == 0, ok.stdout[-500:] + ok.stderr[-500:]
    lines = ok.stdout.strip().splitlines()
    assert lines[0].startswith("!!! VERSION_MISMATCH") and lines[-1].startswith("!!! VERSION_MISMATCH")
    # unregistered --game-version fails closed (default registry)
    assert _land_lab(["ger_attacks_fra_1939", "--game-version", "1.20.0"]).returncode == 2
    # same version declared and requested: runs, no mismatch label
    ex["game_version"] = "1.19.2"
    sc.write_text(json.dumps(ex), encoding="utf-8")
    same = _land_lab([str(sc), "--game-version", "1.19.2", "--format", "json"])
    rep = json.loads(same.stdout)
    assert same.returncode == 0 and "VERSION_MISMATCH" not in rep and rep["game_version_check"]["mismatch"] is False
    # default run (no version flags, no scenario version) is unchanged: no version keys added
    plain = json.loads(_land_lab(["ger_attacks_fra_1939", "--format", "json"]).stdout)
    assert "game_version_check" not in plain and "VERSION_MISMATCH" not in plain


def test_prediction_registration_rejects_version_mismatch_and_labels_override(tmp_path):
    spec = json.loads((ROOT / "tools/validation/experiments/IND-001.json").read_text(encoding="utf-8"))
    spec["game"]["version"] = "1.20.0"
    sp = tmp_path / "spec.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    from tools.validation import register_prediction as rp
    assert rp.main([str(sp), str(tmp_path / "p.json")]) == 2
    assert not (tmp_path / "p.json").exists()
    assert rp.main([str(sp), str(tmp_path / "p.json"), "--allow-version-mismatch", "--commit", "0" * 40]) == 0
    pred = json.loads((tmp_path / "p.json").read_text(encoding="utf-8"))
    assert pred["VERSION_MISMATCH"].startswith("VERSION_MISMATCH") and pred["game_version_check"]["mismatch"]


def test_committed_prediction_reproduces_unchanged_with_the_guard(tmp_path):
    from tools.validation import register_prediction as rp
    committed = ROOT / "tools/validation/predictions/IND-001.prediction.json"
    commit = json.loads(committed.read_text(encoding="utf-8"))["repository_commit_at_generation"]
    out = tmp_path / "p.json"
    assert rp.main([str(ROOT / "tools/validation/experiments/IND-001.json"), str(out), "--commit", commit]) == 0
    assert out.read_bytes() == committed.read_bytes()


def test_experiment_spec_helper_labels_or_rejects():
    from tools.validation import experiment_spec as xs
    a, b = {"game": {"version": "1.19.2"}}, {"game_version": "1.20.0"}
    with pytest.raises(xs.SpecError, match="VERSION_INCOMPATIBLE"):
        xs.check_game_versions(a, b)
    assert xs.check_game_versions(a, b, allow_mismatch=True)["banner"].startswith("VERSION_MISMATCH")
