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
        assert tuple(record) == pr.CLASSES
        for r in record.values():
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
    assert "[L01 laboratory=NOT_ASSESSED]" in lines["land_lab"] and "NOT READY" not in lines["land_lab"]
    assert "[O01 optimizer=NOT_READY]" in lines["division_designs"]
    assert "[S04 integrated_planner=NOT_READY]" in lines["force_for_date"]
