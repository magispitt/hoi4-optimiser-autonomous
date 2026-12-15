"""V01c regressions: evidence collector and prediction comparer on SYNTHETIC archives only (static; nothing was run in HOI4)."""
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
import collect_evidence as ce  # noqa: E402
import compare as cp  # noqa: E402
import experiment_spec as es  # noqa: E402

SPEC = HERE / "experiments" / "IND-001.json"
PRED = HERE / "predictions" / "IND-001.prediction.json"


def spec(**over):
    s = json.loads(SPEC.read_text(encoding="utf-8"))
    for k, v in over.items():
        s[k] = v
    return s


def fake_reader(path, tag, equipment):
    """Synthetic 'save' = text with a version line, a date line and 'stock <name>=<n>' lines."""
    t = Path(path).read_text(encoding="utf-8")
    stock = re.search(rf"stock {equipment}=(\S+)", t)
    return {"date": re.search(r'date="([^"]+)"', t).group(1), "game_version": (re.search(r'version="([^"]+)"', t) or [None, None])[1],
            "stock": float(stock.group(1)) if stock else None}


def save_text(date, stock, version="Cat v1.19.2"):
    s = f'HOI4txt\nversion="{version}"\ndate="{date}"\nplayer="ROM"\n'
    return s + (f"stock infantry_equipment_1={stock}\n" if stock is not None else "")


def make_env(tmp, name, before=0, after=500, version="1.19.2", d0="1936.1.1.1", d1="1936.2.1.1", extra=True, log_extra=True):
    home = tmp / name
    (home / "saves").mkdir(parents=True)
    (home / "saves" / "IND-001_before.hoi4").write_text(save_text(d0, before, f"Cat v{version}"))
    (home / "saves" / "IND-001_after.hoi4").write_text(save_text(d1, after, f"Cat v{version}"))
    if extra:
        (home / "saves" / "holiday_campaign.hoi4").write_text(save_text("1940.1.1.1", 9))
        (home / "saves" / "IND-001a_other.hoi4").write_text(save_text("1940.1.1.1", 9))
        (home / "saves" / "IND-001_notes.txt").write_text("private")
    log = ["[10:00:00][game.cpp:1] unrelated private line", "VAL IND-001 start"] + [f"VAL IND-001 day={d}" for d in range(1, 32)]
    log += ["VAL IND-001a day=5", "[x] something VAL IND-0019 day=1"] if log_extra else []
    (home / "game.log").write_text("\n".join(log) + "\n")
    return home


def collect(home, out, **kw):
    return ce.collect("IND-001", home / "game.log", home / "saves", out, origin="SYNTHETIC_TEST", created_at="2026-12-15T00:00:00Z", **kw)


def run_compare(archives, s=None, reader=fake_reader):
    return cp.compare(s or spec(), PRED.read_bytes(), archives, save_reader=reader)


# ---------------------------------------------------------------- collector
def test_collector_takes_only_experiment_files(tmp_path):
    home = make_env(tmp_path, "a")
    m = collect(home, tmp_path / "e.zip", game_version="1.19.2")
    assert sorted(m["files"]) == ["evidence/IND-001.log.txt", "saves/IND-001_after.hoi4", "saves/IND-001_before.hoi4"]
    with zipfile.ZipFile(tmp_path / "e.zip") as zf:
        log = zf.read("evidence/IND-001.log.txt").decode()
        assert "unrelated" not in log and "IND-001a" not in log and "IND-0019" not in log
        assert log.count("\n") == 32 == m["log"]["included_lines"] and m["log"]["scanned_lines"] == 35
        assert "holiday" not in " ".join(zf.namelist()) and "notes" not in " ".join(zf.namelist())
    assert {"version": "1.19.2", "source": "OWNER_DECLARED"} in m["game_versions"]
    assert any(v["source"].startswith("SAVE_HEADER") and v["version"] == "Cat v1.19.2" for v in m["game_versions"])


def test_collector_archive_is_deterministic_and_dry_run_writes_nothing(tmp_path):
    home = make_env(tmp_path, "a")
    collect(home, tmp_path / "1.zip")
    collect(home, tmp_path / "2.zip")
    assert (tmp_path / "1.zip").read_bytes() == (tmp_path / "2.zip").read_bytes()
    ce.collect("IND-001", home / "game.log", home / "saves", tmp_path / "no.zip", dry_run=True)
    assert not (tmp_path / "no.zip").exists()


def test_collector_refuses_when_nothing_matches_and_never_writes(tmp_path):
    (tmp_path / "s").mkdir()
    (tmp_path / "s" / "other.hoi4").write_text(save_text("1936.1.1.1", 1))
    with pytest.raises(ce.CollectError, match="nothing tied to IND-001"):
        ce.collect("IND-001", None, tmp_path / "s", tmp_path / "x.zip")
    assert not (tmp_path / "x.zip").exists()
    with pytest.raises(ce.CollectError):
        ce.collect("not-an-id", None, tmp_path / "s", tmp_path / "x.zip")


def test_collector_does_not_modify_inputs(tmp_path):
    home = make_env(tmp_path, "a")
    before = {p.name: p.read_bytes() for p in home.rglob("*") if p.is_file()}
    collect(home, tmp_path / "e.zip")
    assert before == {p.name: p.read_bytes() for p in home.rglob("*") if p.is_file()}


def test_collector_cli_and_ps1_wrapper(tmp_path):
    home = make_env(tmp_path, "a")
    r = subprocess.run([sys.executable, str(HERE / "collect_evidence.py"), "IND-001", "--log", str(home / "game.log"), "--saves",
                        str(home / "saves"), "--out", str(tmp_path / "c.zip"), "--game-version", "1.19.2"], capture_output=True, text=True)
    assert r.returncode == 0 and "not an in-game execution claim" in r.stdout and (tmp_path / "c.zip").is_file()
    r = subprocess.run([sys.executable, str(HERE / "collect_evidence.py"), "IND-009", "--saves", str(home / "saves"), "--out", str(tmp_path / "d.zip")],
                       capture_output=True, text=True)
    assert r.returncode == 2 and "nothing tied" in r.stderr
    ps = (HERE / "collect_evidence.ps1").read_text()
    assert "collect_evidence.py" in ps and "WhatIfOnly" in ps and "Remove-Item" not in ps and "Invoke-WebRequest" not in ps


# ---------------------------------------------------------------- comparer: classification
def arc(tmp_path, name, **kw):
    home = make_env(tmp_path, name, **kw)
    collect(home, tmp_path / f"{name}.zip", game_version=kw.get("version", "1.19.2"))
    return tmp_path / f"{name}.zip"


def test_in_range_run_is_source_consistent_not_supported(tmp_path):
    r = run_compare([arc(tmp_path, "a", after=500)])
    assert r["classification"] == "SOURCE_CONSISTENT" and r["evidence_origin"] == "SYNTHETIC_TEST"
    assert r["statistics"]["values"] == [500.0]
    assert "NOT_EXECUTED" in r["levels"]["model_validation"] and "NOT_CLAIMED" in r["levels"]["in_game_execution"]
    assert "not empirical support" in r["reason"]


def test_single_out_of_range_run_is_candidate_only(tmp_path):
    r = run_compare([arc(tmp_path, "a", after=5000)])
    assert r["classification"] == "INSUFFICIENT_EVIDENCE" and "CANDIDATE contradiction" in r["reason"]


def test_repeated_out_of_range_runs_are_contradicted(tmp_path):
    r = run_compare([arc(tmp_path, "a", after=5000), arc(tmp_path, "b", after=5000)])
    assert r["classification"] == "EMPIRICALLY_CONTRADICTED" and "above" in r["reason"]
    r = run_compare([arc(tmp_path, "c", after=3), arc(tmp_path, "d", after=3)])
    assert r["classification"] == "EMPIRICALLY_CONTRADICTED" and "below" in r["reason"]


def test_deterministic_runs_that_differ_are_insufficient(tmp_path):
    r = run_compare([arc(tmp_path, "a", after=400), arc(tmp_path, "b", after=600)])
    assert r["classification"] == "INSUFFICIENT_EVIDENCE" and "determinism" in r["reason"]


def test_support_requires_a_prefixed_tolerance_and_enough_runs(tmp_path):
    s = spec()
    s["measured_outcomes"][0]["tolerance"] = 0.1  # central 512 -> band 460.8..563.2
    a, b = arc(tmp_path, "a", after=500), arc(tmp_path, "b", after=500)
    assert run_compare([a], s)["classification"] == "EMPIRICALLY_SUPPORTED"  # repetitions.required = 1
    s["repetitions"]["required"] = 2
    assert run_compare([a], s)["classification"] == "INSUFFICIENT_EVIDENCE"
    assert run_compare([a, b], s)["classification"] == "EMPIRICALLY_SUPPORTED"
    s["repetitions"]["required"] = 1
    r = run_compare([arc(tmp_path, "c", after=900)], s)  # in [219,1027] but outside the tolerance band
    assert r["classification"] == "INSUFFICIENT_EVIDENCE" and "tolerance" in r["reason"]


def test_stochastic_outcomes_use_a_95_percent_interval(tmp_path):
    s = spec()
    s["repetitions"].update({"deterministic": False, "required": 3})
    one = run_compare([arc(tmp_path, "a", after=500)], s)
    assert one["classification"] == "INSUFFICIENT_EVIDENCE" and "no distribution" in one["reason"]
    arcs = [arc(tmp_path, f"r{i}", after=v) for i, v in enumerate((480, 500, 520))]
    r = run_compare(arcs, s)
    st = r["statistics"]
    assert st["n"] == 3 and st["mean"] == 500 and st["sd"] == 20
    assert st["ci95"] == pytest.approx([500 - 4.303 * 20 / 3 ** 0.5, 500 + 4.303 * 20 / 3 ** 0.5])
    assert r["classification"] == "SOURCE_CONSISTENT"
    wide = [arc(tmp_path, f"w{i}", after=v) for i, v in enumerate((100, 500, 900))]  # CI crosses the lower bound
    assert run_compare(wide, s)["classification"] == "INSUFFICIENT_EVIDENCE"
    high = [arc(tmp_path, f"h{i}", after=v) for i, v in enumerate((3000, 3010, 3020))]
    assert run_compare(high, s)["classification"] == "EMPIRICALLY_CONTRADICTED"


# ---------------------------------------------------------------- comparer: fail-closed checks
def test_other_game_version_is_version_incompatible_and_not_compared(tmp_path):
    r = run_compare([arc(tmp_path, "a", version="1.20.0", after=500)])
    assert r["classification"] == "VERSION_INCOMPATIBLE" and "not compared" in r["reason"] and "statistics" in r and r["statistics"] is None


def test_missing_or_conflicting_version_is_insufficient(tmp_path):
    home = make_env(tmp_path, "nov")
    for p in (home / "saves").glob("IND-001_*.hoi4"):
        p.write_text(p.read_text().replace('version="Cat v1.19.2"\n', ""))
    collect(home, tmp_path / "nov.zip")
    rdr = lambda p, t, e: {**fake_reader(p, t, e), "game_version": None}  # noqa: E731
    r = run_compare([tmp_path / "nov.zip"], reader=rdr)
    assert r["classification"] == "INSUFFICIENT_EVIDENCE" and "no game version recorded" in r["reason"]
    home = make_env(tmp_path, "mix")
    collect(home, tmp_path / "mix.zip", game_version="1.20.0")  # declared 1.20.0, saves say 1.19.2
    r = run_compare([tmp_path / "mix.zip"])
    assert r["classification"] == "INSUFFICIENT_EVIDENCE" and "conflict" in r["reason"]


def test_wrong_span_missing_equipment_and_single_save_are_not_guessed(tmp_path):
    assert "span different" in run_compare([arc(tmp_path, "a", d1="1936.3.1.1")])["reason"]
    r = run_compare([arc(tmp_path, "b", after=None)])
    assert r["classification"] == "INSUFFICIENT_EVIDENCE" and "no zero default" in r["reason"]
    home = make_env(tmp_path, "one")
    (home / "saves" / "IND-001_after.hoi4").unlink()
    collect(home, tmp_path / "one.zip", game_version="1.19.2")
    assert "fewer than two" in run_compare([tmp_path / "one.zip"])["reason"]


def test_tampered_or_foreign_archives_are_refused(tmp_path):
    good = arc(tmp_path, "a")
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(good) as zi, zipfile.ZipFile(bad, "w") as zo:
        for n in zi.namelist():
            zo.writestr(n, zi.read(n).replace(b"=500", b"=510") if n.endswith("after.hoi4") else zi.read(n))
    with pytest.raises(cp.CompareError, match="does not match its manifest hash"):
        run_compare([bad])
    extra = tmp_path / "extra.zip"
    with zipfile.ZipFile(good) as zi, zipfile.ZipFile(extra, "w") as zo:
        for n in zi.namelist():
            zo.writestr(n, zi.read(n))
        zo.writestr("saves/other.hoi4", b"x")
    with pytest.raises(cp.CompareError, match="not in the manifest"):
        run_compare([extra])


def test_prediction_must_be_the_registered_one(tmp_path):
    a = arc(tmp_path, "a")
    altered = json.loads(PRED.read_text())
    altered["predicted"]["equipment_units_produced"]["high"] = 99999  # widening the range after the fact
    with pytest.raises(cp.CompareError, match="not the one registered"):
        cp.compare(spec(), json.dumps(altered).encode(), [a], save_reader=fake_reader)
    s = spec()
    s["prediction"]["status"] = "NOT_REGISTERED"
    with pytest.raises(cp.CompareError):
        run_compare([a], s)


def test_summary_adapter_matches_save_summary_shape_and_sums_by_model_name():
    summ = {"date": {"value": "1936.2.1"}, "game_version": {"value": "1.19.2"},
            "equipment_stockpile": {"value": [{"equipment_id": 1, "amount": 100.0, "model": {"name": "infantry_equipment_1"}},
                                              {"equipment_id": 2, "amount": 5.0, "model": {"name": "infantry_equipment_1"}},
                                              {"equipment_id": 3, "amount": 70.0, "model": {"name": "artillery_equipment_1"}},
                                              {"equipment_id": 4, "amount": 8.0, "model": None}]}}
    assert cp.reader_from_summary(summ, "infantry_equipment_1") == {"date": "1936.2.1", "game_version": "1.19.2", "stock": 105.0}
    assert cp.reader_from_summary(summ, "tank_chassis")["stock"] is None


def test_outputs_json_markdown_and_cli(tmp_path):
    a = arc(tmp_path, "a")
    r = run_compare([a])
    md = cp.render_markdown(r)
    assert "**Classification: SOURCE_CONSISTENT**" in md and "Five levels" in md
    assert set(r["levels"]) == {"static_validation", "installation", "in_game_execution", "evidence_collection", "model_validation"}
    assert r["classification"] in cp.CLASSES
    # CLI: synthetic text saves cannot be read by the real certified parser, so it must fail closed, not guess
    out = tmp_path / "o.json"
    p = subprocess.run([sys.executable, str(HERE / "compare.py"), "--spec", str(SPEC), "--prediction", str(PRED), str(a), "--json", str(out)],
                       capture_output=True, text=True, cwd=ROOT)
    assert p.returncode == 0
    d = json.loads(out.read_text())
    assert d["classification"] == "INSUFFICIENT_EVIDENCE" and "not readable" in d["reason"]


def test_registered_example_prediction_hash_still_matches_spec():
    assert cp.sha(PRED.read_bytes()) == spec()["prediction"]["sha256"]
