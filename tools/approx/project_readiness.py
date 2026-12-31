"""Per-project readiness records (P001, PLANNING_APPROXIMATION; never exactness evidence).

``readiness.json`` holds, beside the unchanged flagship Milestone A record, a ``projects`` section keyed by the
``PRODUCT_ROADMAP.json`` project ids. Each project has four separate readiness classes (laboratory, model_validation,
optimizer, integrated_planner), each with ``status`` (READY / NOT_READY / NOT_ASSESSED), ``evidence`` and
``failures``. A status in one class never changes another: an optimizer failure does not mark a laboratory unready.

The Milestone A gate is recorded as O01 optimizer and S04 integrated-planner readiness (derived from the same
benchmark entries as the flagship record). Every other record is kept as committed when the gate is rewritten.
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROADMAP = HERE.parents[1] / "PRODUCT_ROADMAP.json"
READINESS = HERE / "readiness.json"
ROLE_READINESS = HERE / "role_readiness.json"

CLASSES = ("laboratory", "model_validation", "optimizer", "integrated_planner")
READY, NOT_READY, NOT_ASSESSED = "READY", "NOT_READY", "NOT_ASSESSED"
STATUSES = (READY, NOT_READY, NOT_ASSESSED)
MILESTONE_A_RECORDS = (("O01", "optimizer"), ("S04", "integrated_planner"))

# tool -> (roadmap project id, the readiness class the tool belongs to)
_GROUPS = {
    ("L01", "laboratory"): "community_variants designer_bridge division_eval division_matchup land_lab manpower_check stat_modifiers "
                           "tank_designs",
    ("L01", "model_validation"): "land_stat_check land_validation",
    ("L02", "laboratory"): "air_designs air_lab air_matchup",
    ("L02", "model_validation"): "air_stat_check air_validation",
    ("L03", "laboratory"): "naval_lab naval_matchup ship_designs",
    ("L03", "model_validation"): "ship_stat_check",
    ("L04", "laboratory"): "combined_arms_lab",
    ("L04", "model_validation"): "cas_check",
    ("L05", "laboratory"): "construction_plan construction_table industry_lab milestone_a_economy production_plan production_table resources",
    ("L05", "model_validation"): "construction_check industry_validation production_check resources_check",
    ("L06", "laboratory"): "design_techs research_lab tech_at_date tech_index tech_path",
    ("L06", "model_validation"): "tech_check",
    ("L08", "laboratory"): "decision_rewards focus_branch focus_index focus_path focus_rewards law_path war_triggers",
    ("L08", "model_validation"): "focus_check law_pp_check",
    ("O01", "optimizer"): "division_designs division_roles land_force_design m008h_opponent_measurement m008i_scoring_separation "
                          "m008l_cross_benchmark milestone_a_bounds milestone_a_diagnosis milestone_a_feasibility "
                          "milestone_a_remedy_probe milestone_a_width_range",
    ("O02", "optimizer"): "land_tank_rank tank_verdict m013_ic_exact_measurement",
    ("O03", "optimizer"): "air_rank cas_rank",
    ("O04", "optimizer"): "ship_rank ship_verdict",
    ("O05", "optimizer"): "opening_plan",
    ("F01", "optimizer"): "army_composition",
    ("S01", "laboratory"): "country_start save_summary start_oob start_stockpile",
    ("S01", "model_validation"): "country_start_check",
    ("S02", "laboratory"): "conflict_dates enemy_force",
    ("S02", "model_validation"): "enemy_oob_check",
    ("S03", "laboratory"): "province_map",
    ("S04", "integrated_planner"): "acceptance examples force_for_date generalization_smoke milestone_a",
    ("C01", "optimizer"): "branch_compare strategy_search",
    ("C02", "optimizer"): "campaign_plan",
    ("C04", "integrated_planner"): "plan_progress",
}
TOOL_PROJECT = {tool: key for key, tools in _GROUPS.items() for tool in tools.split()}


# V0R (owner directive 2026-12-15): the ten validation/versioning tracks, kept beside (never inside) the four classes.
TRACKS = {
    "V01": ("mod_generation", "installation", "in_game_execution", "setup_reproducibility", "evidence_collection",
            "prediction_comparison", "model_validation"),
    "V02": ("version_detection", "data_migration", "validation_impact_analysis"),
}
STATIC_TRACK_STATUSES = ("UNTESTED", "STATIC_CHECKED", "TESTED_ON_SYNTHETIC", "UNTESTED_IN_GAME")
# These need something the owner ran; scheduled sessions cannot launch HOI4, so they require recorded owner_evidence.
OWNER_RUN_TRACK_STATUSES = ("INSTALLED", "EXECUTED_IN_GAME", "EVIDENCE_COLLECTED", "VALIDATED")
TRACK_STATUSES = STATIC_TRACK_STATUSES + OWNER_RUN_TRACK_STATUSES
TRACK_EVIDENCE = {
    ("V01", "mod_generation"): ["tools/validation/build_mod.py, check_mod.py and test_build_mod.py (static checks only; V01b)"],
    ("V01", "installation"): ["install/uninstall scripts checked as text only; never run (docs/OWNER_ACTIONS.md OA-003)"],
    ("V01", "in_game_execution"): ["not executed: scheduled sessions cannot launch HOI4"],
    ("V01", "setup_reproducibility"): ["none: needs an owner-run repeat"],
    ("V01", "evidence_collection"): ["tools/validation/collect_evidence.py and .ps1, tested on synthetic files only (test_compare.py; V01c)"],
    ("V01", "prediction_comparison"): ["tools/validation/compare.py, tested on synthetic archives only (test_compare.py; V01c)"],
    ("V01", "model_validation"): ["none: no real observation exists"],
    ("V02", "version_detection"): ["tools/gamedata/import_hoi4.py and test_import_hoi4.py on a synthetic install (V02a); real install not executed"],
    ("V02", "data_migration"): ["none: only the version registry and mismatch guards exist (V02b)"],
    ("V02", "validation_impact_analysis"): ["tools/gamedata/diff_versions.py and test_diff_versions.py on a synthetic modified copy only; sample in docs/gamedata/samples (V02c)"],
}


def track_records(roadmap_path=ROADMAP, previous=None):
    """-> {project id: {track: {status, detail, evidence, owner_evidence, failures}}} from the roadmap's ``readiness`` strings.

    The status is the leading token of the roadmap string. A status that needs an owner run is refused unless the
    previous record carries ``owner_evidence``: a statically checked mod never marks installation or in-game execution."""
    previous = previous or {}
    projects = {p["id"]: p for p in json.loads(Path(roadmap_path).read_text(encoding="utf-8"))["projects"]}
    out = {}
    for pid, tracks in TRACKS.items():
        out[pid] = {}
        given = projects[pid].get("readiness") or {}
        for track in tracks:
            detail = given.get(track, "UNTESTED")
            match = re.match(r"[A-Z_]+", detail)
            status = match.group(0) if match else ""
            if status not in TRACK_STATUSES:
                raise ValueError(f"{pid}.{track}: unknown track status {detail!r}")
            owner = list(((previous.get(pid) or {}).get(track) or {}).get("owner_evidence") or [])
            if status in OWNER_RUN_TRACK_STATUSES and not owner:
                raise ValueError(f"{pid}.{track}: {status} requires owner_evidence (nothing the owner ran is recorded)")
            out[pid][track] = {"status": status, "detail": detail, "evidence": TRACK_EVIDENCE[(pid, track)],
                               "owner_evidence": owner, "failures": []}
    return out


def tracks_text(projects):
    """Front-door lines, one per project with tracks (static levels never read as owner-run)."""
    lines = []
    for pid, tracks in TRACKS.items():
        record = (projects.get(pid) or {}).get("tracks") or {}
        cells = ", ".join(f"{t}={(record.get(t) or {}).get('status', 'NOT_ASSESSED')}" for t in tracks)
        lines.append(f"{pid} validation tracks (static levels only unless owner_evidence is recorded): {cells}")
    return lines


def role_evidence(path=ROLE_READINESS):
    """O01b: one evidence line per committed role example, added to the O01 optimizer record only."""
    lines = []
    for name, r in json.loads(Path(path).read_text(encoding="utf-8"))["roles"].items():
        note = "; hold probability saturated" if r["hold_probability_saturated"] else ""
        lines.append(f"role_readiness.roles.{name} ({r['verdict']}{note})")
    return lines


def roadmap_ids(path=ROADMAP):
    return [p["id"] for p in json.loads(Path(path).read_text(encoding="utf-8"))["projects"]]


def _blank():
    return {"status": NOT_ASSESSED, "evidence": [], "failures": []}


def committed_projects(path=READINESS):
    """The ``projects`` section of the committed gate, or {} when there is none."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")).get("projects") or {}
    except (OSError, ValueError, AttributeError):
        return {}


def project_section(entries, failures, ready, previous=None):
    """-> the ``projects`` section: every roadmap id and class, keeping ``previous`` records, with the Milestone A
    records derived from the gate's benchmark ``entries``, ``failures`` and overall ``ready``."""
    previous = previous or {}
    out = {pid: {cls: dict((previous.get(pid) or {}).get(cls) or _blank()) for cls in CLASSES}
           for pid in roadmap_ids()}
    evidence = [f"flagship.benchmarks.{bid} ({e['status']})" for bid, e in entries.items()]
    kept = track_records(previous=previous)
    for pid, tracks in kept.items():
        out[pid]["tracks"] = tracks
    for pid, cls in MILESTONE_A_RECORDS:
        out[pid][cls] = {"status": READY if ready else NOT_READY, "gate": "milestone_a", "evidence": evidence,
                         "failures": [f["id"] for f in failures]}
    out["O01"]["optimizer"]["evidence"] = evidence + role_evidence()
    return out


def status_text(tool, projects):
    """``<project> <class>=<status>`` for the front door (a tool without a mapping reads ``unmapped``)."""
    if tool not in TOOL_PROJECT:
        return "unmapped"
    pid, cls = TOOL_PROJECT[tool]
    status = ((projects.get(pid) or {}).get(cls) or {}).get("status")
    return f"{pid} {cls}={status if status in STATUSES else NOT_ASSESSED}"
