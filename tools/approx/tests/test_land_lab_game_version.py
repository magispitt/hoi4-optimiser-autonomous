"""V02b regressions: land_lab --game-version / --allow-version-mismatch (runs in the approximation-tools shards, which
provide the designer bridge's /mnt/data archive link; synthetic registry, no game files, no network)."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from tools.gamedata import registry as R  # noqa: E402


def _registry_with_newer(tmp_path):
    reg = json.loads(R.REGISTRY_PATH.read_text(encoding="utf-8"))
    src = reg["versions"]["1.19.2"]["source"]
    reg["versions"]["1.20.0"] = {"status": "REGISTERED_UNSUPPORTED", "manifest": None, "manifest_sha256": None,
                                 "manifest_id": "synthetic", "simulators": {},
                                 "source": {"kind": "repository_zip", "path": src["path"], "sha256": src["sha256"]}}
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(reg), encoding="utf-8")
    return path, None


def _land_lab(args, env_extra=None, tmp_registry=None):
    env = dict(os.environ)
    if tmp_registry:
        env["HOI4_GAMEDATA_REGISTRY"] = str(tmp_registry)
    return subprocess.run([sys.executable, "-m", "tools.approx.land_lab", *args], cwd=ROOT, env=env,
                          capture_output=True, text=True)


def test_land_lab_default_unchanged_mismatch_rejected_and_override_labelled(tmp_path):
    path, _ = _registry_with_newer(tmp_path)  # 1.20.0 registered, same synthetic archive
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
