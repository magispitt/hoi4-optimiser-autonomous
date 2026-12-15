"""V02a regressions: import utility against a synthetic fake install and the committed 1.19.2 manifest (static only)."""
import hashlib
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_hoi4 as ih  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def tree_state(root: Path):
    return sorted((p.relative_to(root).as_posix(), p.stat().st_size, sha(p.read_bytes()))
                  for p in root.rglob("*") if p.is_file())


@pytest.fixture()
def baseline():
    return ih.load_baseline()


def make_install(tmp: Path, raw="v1.20.2 (abcd)", extra=True):
    files = {
        "common/defines/00_defines.lua": b"NDefines = {}",
        "common/units/infantry.txt": b"sub_units = {}",
        "common/ideas/a.txt": b"ideas = {}",
        "history/countries/ENG - United Kingdom.txt": b"capital = 126",
        "map/definition.csv": b"0;0;0;0;land;false;unknown;0",
        "map/provinces.bmp": b"BM",
        "localisation/english/air_l_english.yml": b"l_english:",
        "documentation/effects_documentation.md": b"# effects",
        "documentation/notes.txt": b"not markdown",
        "gfx/big.dds": b"UNREAD",
        "launcher/launcher-settings.json": json.dumps({"rawVersion": raw, "version": "1.20.2"}).encode(),
        "dlc/dlc001_x/dlc001.dlc": b'name = "Waking the Tiger"\ncategory = "dlc"\n',
        "dlc/dlc002_y/dlc002.dlc": b'name = "Man the Guns"\n',
    }
    if extra:
        files["common/ideas/new_in_update.txt"] = b"ideas = {new}"
    for rel, data in files.items():
        p = tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return files


# ---- baseline manifest from the pinned archive
def test_baseline_manifest_matches_pinned_zip(baseline):
    zp = ROOT / "baseline/v089/project/HOI4 basic information.zip"
    assert sha(zp.read_bytes()) == baseline["source"]["sha256"] == "f5cda349e661ab608534f15723ecc591d890873d3221a35092412c8c52cdb845"
    fresh = ih.build_baseline_manifest(generated_at=baseline["generated_at"])
    assert fresh == baseline
    assert ih.dump_manifest(fresh) == (ROOT / "gamedata/manifests/hoi4-1.19.2.manifest.json").read_text(encoding="utf-8")


def test_baseline_hand_checked_entries(baseline):
    with zipfile.ZipFile(ROOT / "baseline/v089/project/HOI4 basic information.zip") as z:
        for member, canon in (("common/defines/00_defines.lua", "common/defines/00_defines.lua"),
                              ("map/definition.csv", "map/definition.csv")):
            data = z.read(member)
            assert baseline["files"][canon]["sha256"] == sha(data) and baseline["files"][canon]["size"] == len(data)
        loc = next(n for n in z.namelist() if n.startswith("english localization/") and n.endswith(".yml"))
        canon = "localisation/english/" + loc.split("/", 1)[1]
        assert baseline["files"][canon]["sha256"] == sha(z.read(loc))
        assert baseline["source"]["renamed_members"][canon] == loc
    assert baseline["game_version"] == "1.19.2" and baseline["build_checksum"] is None and baseline["dlc"] is None
    assert baseline["storage"]["status"] == "PINNED_IN_THIS_REPOSITORY"
    assert ih.files_digest(baseline["files"]) == baseline["files_digest"]


def test_read_set_is_derived_and_covers_known_tool_inputs():
    rs = ih.load_read_set()
    prefixes = ih.read_set_prefixes(rs)
    for need in ("common/technologies", "common/units", "history/countries", "history/states", "common/defines", "map/definition.csv"):
        assert need in prefixes
    assert all(e["referencing_files"] >= 1 and e["archive_members"] >= 1 for e in rs["derived"])
    assert all(e["reason"] for e in rs["chosen_extras"])


# ---- version detection
def test_detect_version_checksum_and_sources(tmp_path):
    make_install(tmp_path)
    d = ih.detect_version(tmp_path)
    assert d["version"] == "1.20.2" and d["checksum"] == "abcd"
    assert d["checksum_source"] == "launcher/launcher-settings.json rawVersion"
    assert {s["key"] for s in d["sources"]} == {"rawVersion", "version"}
    assert d["warnings"] == []


def test_checksum_missing_is_unknown_not_guessed(tmp_path):
    make_install(tmp_path, raw="v1.20.2")
    d = ih.detect_version(tmp_path)
    assert d["version"] == "1.20.2" and d["checksum"] is None
    assert any("checksum not found" in w for w in d["warnings"])
    d2 = ih.detect_version(tmp_path, checksum_override="724a")
    assert d2["checksum"] == "724a" and d2["checksum_source"] == "owner_supplied"


def test_no_version_fails_closed(tmp_path):
    make_install(tmp_path)
    (tmp_path / "launcher/launcher-settings.json").unlink()
    assert ih.detect_version(tmp_path)["version"] is None
    with pytest.raises(ih.ImportError_):
        ih.build_export(tmp_path, tmp_path.parent / "out_nover", baseline=ih.load_baseline())


def test_dlc_listing_and_enabled_state(tmp_path):
    make_install(tmp_path)
    user = tmp_path.parent / "userdir"
    user.mkdir(exist_ok=True)
    (user / "dlc_load.json").write_text(json.dumps({"enabled_dlcs": ["dlc/dlc001_x"], "disabled_dlcs": []}))
    (user / "settings.txt").write_text("secret")
    d = ih.detect_dlc(tmp_path, user)
    assert [e["name"] for e in d["installed"]] == ["Waking the Tiger", "Man the Guns"]
    assert d["enabled_state"]["enabled_dlcs"] == ["dlc/dlc001_x"]
    assert ih.detect_dlc(tmp_path)["enabled_state"] is None


def test_steam_candidate_detection(tmp_path):
    lib = tmp_path / "Lib2"
    game = lib / "steamapps/common/Hearts of Iron IV"
    game.mkdir(parents=True)
    steam = tmp_path / "Steam"
    (steam / "steamapps").mkdir(parents=True)
    (steam / "steamapps/libraryfolders.vdf").write_text('"libraryfolders" { "1" { "path" "%s" } }' % str(lib).replace("\\", "\\\\"))
    env = {"ProgramFiles(x86)": str(tmp_path)}
    c = ih.candidate_installs(env=env)
    assert [x["path"] for x in c] == [str(game)]
    env2 = dict(env, HOI4_INSTALL=str(game))
    assert ih.candidate_installs(env=env2)[0]["source"].startswith("HOI4_INSTALL")


# ---- selection, export, comparison
def test_selection_only_project_files(tmp_path):
    make_install(tmp_path)
    sel = ih.select_files(tmp_path, ih.load_read_set())
    assert "gfx/big.dds" not in sel and "documentation/notes.txt" not in sel and "launcher/launcher-settings.json" not in sel
    assert "documentation/effects_documentation.md" in sel and "common/ideas/new_in_update.txt" in sel
    assert "localisation/english/air_l_english.yml" in sel


def test_symlinks_are_skipped(tmp_path):
    make_install(tmp_path)
    outside = tmp_path.parent / "outside_secret.txt"
    outside.write_text("secret")
    try:
        os.symlink(outside, tmp_path / "common/ideas/link.txt")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    assert "common/ideas/link.txt" not in ih.select_files(tmp_path, ih.load_read_set())


def test_export_is_read_only_deterministic_and_verifiable(tmp_path, baseline):
    inst = tmp_path / "inst"
    inst.mkdir()
    make_install(inst)
    before = tree_state(inst)
    r1 = ih.build_export(inst, tmp_path / "o1", baseline=baseline, generated_at="2026-12-15T00:00:00Z")
    r2 = ih.build_export(inst, tmp_path / "o2", baseline=baseline, generated_at="2026-12-15T00:00:00Z")
    assert tree_state(inst) == before, "install must be byte-unchanged"
    assert r1["zip"].read_bytes() == r2["zip"].read_bytes()
    assert ih.verify_export(r1["zip"]) == []
    m = json.loads(r1["manifest"].read_text())
    st = m["storage"]
    assert (st["repository"], st["release_tag"], st["asset_name"]) == ("magispitt/hoi4-gamedata", "gamedata-1.20.2", "hoi4-gamedata-1.20.2.zip")
    assert st["asset_sha256"] == sha(r1["zip"].read_bytes())
    assert m["game_version"] == "1.20.2" and m["build_checksum"] == "abcd" and len(m["dlc"]["installed"]) == 2
    with zipfile.ZipFile(r1["zip"]) as z:
        names = set(z.namelist())
    assert "gfx/big.dds" not in names and ih.EXPORT_MANIFEST_NAME in names
    assert ih.verify_export(r1["zip"], m) == []
    assert "not support for a new version" in r1["report"].read_text()


def test_output_inside_install_refused(tmp_path, baseline):
    make_install(tmp_path)
    with pytest.raises(ih.ImportError_):
        ih.build_export(tmp_path, tmp_path / "out", baseline=baseline)


def test_comparison_missing_changed_added_out_of_scope(tmp_path, baseline):
    """Hand-built mini baseline so each class is derived by hand."""
    rs = ih.load_read_set()
    mini = {"game_version": "9.9", "files_digest": "x", "scope": {"top_level_prefixes": ["common", "history", "map"]},
            "files": {
                "common/ideas/a.txt": {"size": 12, "sha256": sha(b"ideas = {}"), "in_read_set": True},          # unchanged
                "common/units/infantry.txt": {"size": 1, "sha256": sha(b"old"), "in_read_set": True},            # changed
                "common/defines/gone.lua": {"size": 1, "sha256": sha(b"g"), "in_read_set": True},                # missing
                "interface/ignored.gui": {"size": 1, "sha256": sha(b"i"), "in_read_set": False},                 # not selected
            }}
    make_install(tmp_path)
    entries = ih.hash_selection(tmp_path, ih.select_files(tmp_path, rs))
    c = ih.compare_to_baseline(entries, mini, rs)
    assert c["unchanged"] == 1
    assert [x["path"] for x in c["changed"]] == ["common/units/infantry.txt"]
    assert c["missing_from_install"] == ["common/defines/gone.lua"]
    assert "common/ideas/new_in_update.txt" in c["added_in_install"]
    assert c["not_in_baseline_scope"] == ["documentation/effects_documentation.md", "localisation/english/air_l_english.yml"]


def test_tampered_export_detected(tmp_path, baseline):
    inst = tmp_path / "inst"
    inst.mkdir()
    make_install(inst)
    r = ih.build_export(inst, tmp_path / "o", baseline=baseline)
    man = json.loads(r["manifest"].read_text())
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(r["zip"]) as zi, zipfile.ZipFile(bad, "w") as zo:
        for i in zi.infolist():
            data = zi.read(i.filename)
            if i.filename == "common/ideas/a.txt":
                data = b"tampered"
            zo.writestr(i.filename, data)
        zo.writestr("extra.txt", b"x")
    problems = ih.verify_export(bad, man)
    assert any("mismatch common/ideas/a.txt" in p for p in problems) and any("unlisted member extra.txt" in p for p in problems)
    assert any("SHA-256 differs" in p for p in problems)


def test_fetch_verifies_sha_with_stubbed_gh(tmp_path, baseline):
    inst = tmp_path / "inst"
    inst.mkdir()
    make_install(inst)
    r = ih.build_export(inst, tmp_path / "o", baseline=baseline)
    man = json.loads(r["manifest"].read_text())
    data = r["zip"].read_bytes()

    def runner_ok(cmd, **kw):
        out = json.dumps({"assets": [{"name": man["storage"]["asset_name"], "id": 7}]}).encode() if "releases/tags" in cmd[2] else data
        return subprocess.CompletedProcess(cmd, 0, out, b"")

    got = ih.fetch_export(man, tmp_path / "dl", run=runner_ok)
    assert got.read_bytes() == data

    def runner_bad(cmd, **kw):
        out = json.dumps({"assets": [{"name": man["storage"]["asset_name"], "id": 7}]}).encode() if "releases/tags" in cmd[2] else data + b"x"
        return subprocess.CompletedProcess(cmd, 0, out, b"")

    with pytest.raises(ih.ImportError_):
        ih.fetch_export(man, tmp_path / "dl2", run=runner_bad)
    assert not (tmp_path / "dl2").exists()
    with pytest.raises(ih.ImportError_):
        ih.fetch_export({"storage": {}}, tmp_path / "dl3")


def test_cli_end_to_end(tmp_path):
    inst = tmp_path / "inst"
    inst.mkdir()
    make_install(inst)
    exe = [sys.executable, "-B", str(Path(ih.__file__))]
    out = tmp_path / "cli_out"
    p = subprocess.run(exe + ["import", str(inst), "--out", str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert (out / "hoi4-gamedata-1.20.2.zip").exists()
    v = subprocess.run(exe + ["verify", str(out / "hoi4-gamedata-1.20.2.zip")], capture_output=True, text=True)
    assert v.returncode == 0 and "VERIFY_OK" in v.stdout
    d = subprocess.run(exe + ["detect", str(tmp_path / "empty_nowhere")], capture_output=True, text=True)
    assert d.returncode == 2
