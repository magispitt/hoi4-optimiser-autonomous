"""Focused regressions for tech_check (X042, tech_schedule trust fix 2/3, PLANNING_APPROXIMATION).

Observed values are re-read here from the raw snapshot JSON and the raw game text, independently of the
module under test."""
import copy
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.tech_check import SNAPSHOT_PATH, CheckError, build_check, load_snapshot, main

RAW = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
RECORDS = RAW["technology"]["completed_technologies"]["value"]
ACTIVE = RAW["technology"]["active_projects"]["value"]


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


@pytest.fixture(scope="module")
def rep(zf):
    return build_check(zf)


def _cost(zf, tid):
    for n in zf.namelist():
        if n.startswith("common/technologies/") and n.endswith(".txt"):
            t = read_member(zf, n)
            m = re.search(rf"(?m)^\s*{re.escape(tid)}\s*=\s*\{{", t)
            if m:
                c = re.search(r"research_cost\s*=\s*([\d.]+)", t[m.end():])
                return float(c.group(1))
    raise AssertionError(tid)


def _define(zf, key):
    t = read_member(zf, "common/defines/00_defines.lua")
    return float(re.search(rf"{key}\s*=\s*([\d.]+)", t).group(1))


def test_observed_counts_re_read(rep):
    e = rep["evidence"]
    inprog = [k for k, v in RECORDS.items() if v["date"] == "1.1.1.1"]
    assert sorted(inprog) == sorted(ACTIVE) and len(inprog) == 5
    assert e["technology_records"] == len(RECORDS) == 127
    assert e["start_grants"] == sum(1 for v in RECORDS.values() if v["date"].startswith("1936.1.1."))
    assert e["in_progress"] == 5 and e["tag"] == "ENG" and e["snapshot_date"] == "1940.3.8"
    assert e["research_progress_present"] is True


def test_cost_points_equal_cost_times_base(zf, rep):
    base = _define(zf, "BASE_TECH_COST")
    assert base == 110
    c = rep["checks"]["cost_points"]
    done = {k: v for k, v in RECORDS.items() if v["date"] != "1.1.1.1" and "research_points" in v}
    assert c["result"] == "PASS" and c["compared"] == c["agree"] == len(done) == 62
    for tid in ("aa_hmg", "basic_cruiser_armor_scheme", "armored_car1", "early_ship_hull_carrier"):
        assert done[tid]["research_points"] == _cost(zf, tid) * base


def test_cost_contradiction_is_reported(zf, tmp_path):
    raw = copy.deepcopy(RAW)
    raw["technology"]["completed_technologies"]["value"]["aa_hmg"]["research_points"] = 111
    p = tmp_path / "s.json"
    p.write_text(json.dumps(raw))
    c = build_check(zf, p)["checks"]["cost_points"]
    assert c["result"] == "CONTRADICTION" and [b["id"] for b in c["contradictions"]] == ["aa_hmg"]


def test_progress_fractions(zf, rep):
    rows = {r["id"]: r for r in rep["checks"]["progress"]["projects"]}
    assert rep["checks"]["progress"]["result"] == "PASS"
    for tid, r in rows.items():
        want = RECORDS[tid]["research_points"] / (_cost(zf, tid) * 110)
        assert r["progress_fraction"]["value"] == pytest.approx(want, abs=1e-6)
        assert 0 <= want < 1


def test_speed_model_and_contradiction(zf, rep):
    sp = rep["checks"]["speed"]
    techs = sum(float(re.search(rf"(?m)^\t{tid}\s*=\s*\{{[^{{}}]*?research_speed_factor\s*=\s*([\d.]+)",
                                read_member(zf, "common/technologies/electronic_mechanical_engineering.txt")).group(1))
                for tid in ("electronic_mechanical_engineering", "mechanical_computing", "computing_machine"))
    assert techs == pytest.approx(0.12) and "atomic_research" not in RECORDS
    mult = 1 + 0.07 + 0.05 + techs  # ENG_colonial_elite and export_focus, re-read below
    assert re.search(r"research_speed_factor\s*=\s*0\.07", read_member(zf, "common/ideas/britain.txt"))
    assert sp["model_multiplier"]["value"] == pytest.approx(mult)
    assert sp["result"] == "CONTRADICTION"
    for r in sp["projects"]:
        pf = ACTIVE[r["id"]]["points_factor"]
        assert r["observed_points_factor"]["value"] == pf
        assert r["implied_multiplier_ratio"]["value"] == pytest.approx(pf / mult, abs=1e-6)
        assert r["result"] == "CONTRADICTION"
    assert {ACTIVE[k]["points_factor"] for k in ACTIVE} == {2.51745, 1.34, 1.83, 1.84}


def test_speed_passes_when_factor_equals_model(zf, tmp_path):
    raw = copy.deepcopy(RAW)
    for v in raw["technology"]["active_projects"]["value"].values():
        v["points_factor"] = 1.24
    p = tmp_path / "s.json"
    p.write_text(json.dumps(raw))
    assert build_check(zf, p)["checks"]["speed"]["result"] == "PASS"


def test_design_team_share_matches_bonus(rep):
    d = rep["checks"]["design_team"]
    want = [k for k, v in RECORDS.items() if v["date"] == "1.1.1.1" and "research_points_from_design_team" in v]
    assert sorted(r["id"] for r in d["projects"]) == sorted(want) and len(want) == 4
    for k in want:
        assert RECORDS[k]["research_points_from_design_team"] / RECORDS[k]["research_points"] == pytest.approx(
            RECORDS[k]["design_team_bonus"])
    assert d["result"] == "PASS"


def test_throughput_recomputed(zf, rep):
    th = rep["checks"]["throughput"]
    done = [(k, v) for k, v in RECORDS.items() if v["date"] != "1.1.1.1" and not v["date"].startswith("1936.1.1.")]
    pts = sum(_cost(zf, k) * 110 for k, _ in done)
    inprog = sum(v["research_points"] for v in RECORDS.values() if v["date"] == "1.1.1.1")
    assert len(done) == th["researched_after_start"]["count"] == 67
    assert th["researched_after_start"]["base_points"]["value"] == pts == 12320
    assert th["in_progress_points"]["value"] == pytest.approx(inprog)
    days = th["elapsed_days"]["value"]
    assert days == 4 * 365 + 31 + 28 + 7 - 0  # 1936.1.1 -> 1940.3.8 in the 365-day calendar
    assert th["scenarios"]["start_slots"]["slots"]["value"] == 4
    assert th["scenarios"]["snapshot_busy_slots"]["slots"]["value"] == 5
    assert th["scenarios"]["start_slots"]["implied_multiplier"]["value"] >= (pts + inprog) / (4 * days) - 1e-4
    assert th["scenarios"]["snapshot_busy_slots"]["implied_multiplier"]["value"] >= (pts + inprog) / (5 * days) - 1e-4
    assert th["result"] == "UNRESOLVED"  # exceeds the model but grants cannot be separated


def test_trust_status_and_unresolved(rep):
    assert rep["trust_status"] == "EXPERIMENTAL"
    assert rep["exactness_evidence"] is False and rep["classification"] == "PLANNING_APPROXIMATION"
    assert rep["unresolved"]["status"] == "UNRESOLVED"


def test_no_research_progress_is_unresolved(zf, tmp_path):
    raw = copy.deepcopy(RAW)
    for v in raw["technology"]["completed_technologies"]["value"].values():
        v.pop("research_points", None)
    p = tmp_path / "s.json"
    p.write_text(json.dumps(raw))
    r = build_check(zf, p)
    assert r["checks"]["cost_points"]["result"] == "UNRESOLVED"
    assert r["checks"]["progress"]["result"] == "UNRESOLVED"
    assert r["evidence"]["research_progress_present"] is False


def test_malformed_snapshot_fails_closed(tmp_path):
    for mutate in (lambda r: r.pop("technology"),
                   lambda r: r["technology"]["completed_technologies"]["value"]["aa_hmg"].update(date="bad"),
                   lambda r: r["technology"]["active_projects"]["value"]["centimetric_radar"].pop("points_factor")):
        raw = copy.deepcopy(RAW)
        mutate(raw)
        p = tmp_path / "bad.json"
        p.write_text(json.dumps(raw))
        with pytest.raises(CheckError):
            load_snapshot(p)
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--snapshot", str(tmp_path / "missing.json")]) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"


def test_cli_formats():
    for fmt, needle in (("text", "tech_schedule evidence check"), ("markdown", "# tech_schedule check"),
                        ("json", '"schema": "tech_check/1"')):
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert main(["--format", fmt]) == 0
        assert needle in buf.getvalue()


def test_x061_category_bonuses_reread_and_not_matched_by_projects(zf, rep):
    got = {(b["idea"], b["category"]): b["value"] for b in rep["checks"]["speed"]["category_bonuses"]}
    assert got == {("aioc", "industry"): 0.15, ("industry_liasons_spirit", "light_air"): 0.15,
                   ("industry_liasons_spirit", "medium_air"): 0.15, ("industry_liasons_spirit", "heavy_air"): 0.15}
    assert re.search(r"research_bonus\s*=\s*\{\s*industry\s*=\s*0\.15", read_member(zf, "common/ideas/britain.txt"))
    assert all(r["category_bonuses"] == [] for r in rep["checks"]["speed"]["projects"])


def test_x061_residual_reported_and_final_status(rep):
    res = {r["id"]: r["unexplained_additive_points"]["value"] for r in rep["checks"]["speed"]["projects"]}
    assert res == pytest.approx({"centimetric_radar": 1.27745, "fire_control_methods_3": 0.10,
                                 "magnetic_detonator": 0.10, "mechanised_infantry": 0.59,
                                 "tech_logistics_company2": 0.60})
    assert rep["trust_status"] == "EXPERIMENTAL" and "no further fix tasks" in rep["trust_note"]


def test_x061_traits_reread_from_source(zf, rep):
    tr = rep["checks"]["traits"]
    assert tr["result"] == "PASS" and len(tr["traits"]) == 10 and tr["traits_with_research_modifiers"] == []
    for row in tr["traits"]:
        path, line = row["source"]["value"].rsplit(":", 1)
        text = read_member(zf, path)
        assert text.splitlines()[int(line) - 1].strip().startswith(row["trait"])
        body = re.search(rf"(?ms)^\t{row['trait']}\s*=\s*\{{(.*?)^\t\}}", text).group(1)
        assert "research_speed_factor" not in body and "research_bonus" not in body
    assert tr["limited_use_bonus"]["category"] == "light_air"


def test_x061_missing_trait_records_are_unresolved(zf, tmp_path):
    raw = copy.deepcopy(RAW)
    raw.pop("leaders_advisers_traits")
    p = tmp_path / "s.json"
    p.write_text(json.dumps(raw))
    assert build_check(zf, p)["checks"]["traits"]["result"] == "UNRESOLVED"

