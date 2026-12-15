"""Regressions for the per-project readiness records (P001, PLANNING_APPROXIMATION; not exactness evidence)."""
import json

from tools.approx import __main__ as door
from tools.approx import milestone_a as ma
from tools.approx import project_readiness as pr


def committed():
    return json.loads(pr.READINESS.read_text(encoding="utf-8"))


def failing_entries():
    return committed()["flagship"]["benchmarks"]


def test_every_roadmap_project_has_the_four_classes():
    projects = committed()["projects"]
    assert list(projects) == pr.roadmap_ids()
    for record in projects.values():
        assert tuple(k for k in record if k != "tracks") == pr.CLASSES  # V0R: only V01/V02 add a separate tracks section
        for r in (v for k, v in record.items() if k != "tracks"):
            assert r["status"] in pr.STATUSES and isinstance(r["evidence"], list) and isinstance(r["failures"], list)


def test_milestone_a_records_repeat_the_flagship_verdicts():
    gate = committed()
    ids = [f["id"] for f in gate["known_failures"]]
    assert ids and gate["flagship"]["ready"] is False
    assert all(e["status"] == "NOT_MET" for e in gate["flagship"]["benchmarks"].values())
    for pid, cls in pr.MILESTONE_A_RECORDS:
        assert gate["projects"][pid][cls]["status"] == pr.NOT_READY
        assert gate["projects"][pid][cls]["failures"] == ids


def test_optimizer_not_ready_does_not_mark_the_laboratory_not_ready():
    lab = {"status": pr.READY, "evidence": ["scenario reports"], "failures": []}
    for previous, expected in (({}, pr.NOT_ASSESSED), ({"L01": {"laboratory": lab}}, pr.READY)):
        gate = ma.build_gate(failing_entries(), previous)
        assert gate["projects"]["O01"]["optimizer"]["status"] == pr.NOT_READY
        assert gate["projects"]["L01"]["laboratory"]["status"] == expected
        assert gate["projects"]["L01"]["laboratory"]["failures"] == []
    assert ma.build_gate(failing_entries(), {"L01": {"laboratory": lab}})["projects"]["L01"]["laboratory"] == lab


def test_new_benchmark_result_keeps_other_project_records():
    lab = {"status": pr.READY, "evidence": ["x"], "failures": []}
    previous = committed()
    previous["projects"]["L01"]["laboratory"] = lab
    bid = ma.PRIMARY_BENCHMARK
    result = json.loads((ma.HERE / (ma.SCENARIOS[bid]["result"] + ".json")).read_text(encoding="utf-8"))
    assert ma.readiness_record(result, previous)["projects"]["L01"]["laboratory"] == lab


def test_every_tool_maps_to_a_roadmap_project():
    assert set(pr.TOOL_PROJECT) == set(door.TOOLS)
    ids = set(pr.roadmap_ids())
    assert all(pid in ids and cls in pr.CLASSES for pid, cls in pr.TOOL_PROJECT.values())


def test_front_door_shows_project_and_class_status():
    lines = {line.split()[0]: line for line in door.list_text().splitlines()[1:-1]}
    assert "[L01 laboratory=READY]" in lines["land_lab"] and "NOT READY" not in lines["land_lab"]
    assert "[O01 optimizer=NOT_READY]" in lines["division_designs"]
    assert "[S04 integrated_planner=NOT_READY]" in lines["force_for_date"]


# ---------------------------------------------------------------- V0R: validation/versioning tracks
def test_v01_v02_records_carry_the_ten_tracks_separately_from_the_classes():
    projects = committed()["projects"]
    assert set(k for k, r in projects.items() if "tracks" in r) == {"V01", "V02"}
    names = [t for pid in ("V01", "V02") for t in projects[pid]["tracks"]]
    assert names == ["mod_generation", "installation", "in_game_execution", "setup_reproducibility", "evidence_collection",
                     "prediction_comparison", "model_validation", "version_detection", "data_migration", "validation_impact_analysis"]
    for pid in ("V01", "V02"):
        for r in projects[pid]["tracks"].values():
            assert r["status"] in pr.TRACK_STATUSES and r["evidence"] and isinstance(r["failures"], list)
        assert all(projects[pid][c]["status"] == pr.NOT_ASSESSED for c in pr.CLASSES)  # classes unaffected


def test_committed_tracks_equal_the_roadmap_derivation():
    assert {p: r["tracks"] for p, r in committed()["projects"].items() if "tracks" in r} == pr.track_records(
        previous=committed()["projects"])


def test_static_checked_mod_does_not_mark_installation_or_in_game_execution_ready():
    v01 = committed()["projects"]["V01"]["tracks"]
    assert v01["mod_generation"]["status"] == "STATIC_CHECKED"
    for t in ("installation", "in_game_execution", "setup_reproducibility", "model_validation"):
        assert v01[t]["status"] == "UNTESTED" and not v01[t]["owner_evidence"]
    assert v01["evidence_collection"]["status"] == "UNTESTED_IN_GAME" and v01["prediction_comparison"]["status"] == "TESTED_ON_SYNTHETIC"


def test_owner_run_statuses_are_refused_without_owner_evidence(tmp_path):
    road = json.loads(pr.ROADMAP.read_text(encoding="utf-8"))
    for p in road["projects"]:
        if p["id"] == "V01":
            p["readiness"]["installation"] = "INSTALLED"
    path = tmp_path / "road.json"
    path.write_text(json.dumps(road), encoding="utf-8")
    try:
        pr.track_records(path, committed()["projects"])
        raise AssertionError("INSTALLED without owner_evidence was accepted")
    except ValueError as e:
        assert "owner_evidence" in str(e)
    ok = {"V01": {"installation": {"owner_evidence": ["owner receipt 2026-12-20"]}}}
    assert pr.track_records(path, ok)["V01"]["installation"]["status"] == "INSTALLED"
    road["projects"][[p["id"] for p in road["projects"]].index("V01")]["readiness"]["installation"] = "WORKS"
    path.write_text(json.dumps(road), encoding="utf-8")
    try:
        pr.track_records(path, ok)
        raise AssertionError("unknown status accepted")
    except ValueError as e:
        assert "unknown track status" in str(e)


def test_front_door_lists_the_tracks_and_a_gate_rewrite_keeps_them():
    text = door.list_text()
    assert "V01 validation tracks" in text and "installation=UNTESTED" in text and "mod_generation=STATIC_CHECKED" in text
    assert "V02 validation tracks" in text and "version_detection=STATIC_CHECKED" in text
    gate = ma.build_gate(failing_entries(), committed()["projects"])
    assert gate["projects"]["V01"]["tracks"] == committed()["projects"]["V01"]["tracks"]
