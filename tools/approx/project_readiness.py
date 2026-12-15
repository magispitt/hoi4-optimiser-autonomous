"""Per-project readiness records (P001, PLANNING_APPROXIMATION; never exactness evidence).

``readiness.json`` holds, beside the unchanged flagship Milestone A record, a ``projects`` section keyed by the
``PRODUCT_ROADMAP.json`` project ids. Each project has four separate readiness classes (laboratory, model_validation,
optimizer, integrated_planner), each with ``status`` (READY / NOT_READY / NOT_ASSESSED), ``evidence`` and
``failures``. A status in one class never changes another: an optimizer failure does not mark a laboratory unready.

The Milestone A gate is recorded as O01 optimizer and S04 integrated-planner readiness (derived from the same
benchmark entries as the flagship record). Every other record is kept as committed when the gate is rewritten.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROADMAP = HERE.parents[1] / "PRODUCT_ROADMAP.json"
READINESS = HERE / "readiness.json"

CLASSES = ("laboratory", "model_validation", "optimizer", "integrated_planner")
READY, NOT_READY, NOT_ASSESSED = "READY", "NOT_READY", "NOT_ASSESSED"
STATUSES = (READY, NOT_READY, NOT_ASSESSED)
MILESTONE_A_RECORDS = (("O01", "optimizer"), ("S04", "integrated_planner"))

# tool -> (roadmap project id, the readiness class the tool belongs to)
_GROUPS = {
    ("L01", "laboratory"): "community_variants designer_bridge division_eval division_matchup land_lab manpower_check stat_modifiers "
                           "tank_designs",
    ("L01", "model_validation"): "land_stat_check",
    ("L02", "laboratory"): "air_designs air_lab air_matchup",
    ("L02", "model_validation"): "air_stat_check",
    ("L03", "laboratory"): "naval_lab naval_matchup ship_designs",
    ("L03", "model_validation"): "ship_stat_check",
    ("L04", "laboratory"): "combined_arms_lab",
    ("L04", "model_validation"): "cas_check",
    ("L05", "laboratory"): "construction_plan construction_table industry_lab milestone_a_economy production_plan production_table resources",
    ("L05", "model_validation"): "construction_check production_check resources_check",
    ("L06", "laboratory"): "design_techs research_lab tech_at_date tech_index tech_path",
    ("L06", "model_validation"): "tech_check",
    ("L08", "laboratory"): "decision_rewards focus_branch focus_index focus_path focus_rewards law_path war_triggers",
    ("L08", "model_validation"): "focus_check law_pp_check",
    ("O01", "optimizer"): "division_designs division_roles land_force_design m008h_opponent_measurement m008i_scoring_separation "
                          "m008l_cross_benchmark milestone_a_bounds milestone_a_diagnosis milestone_a_feasibility "
                          "milestone_a_remedy_probe milestone_a_width_range",
    ("O02", "optimizer"): "land_tank_rank m013_ic_exact_measurement",
    ("O03", "optimizer"): "air_rank",
    ("O05", "optimizer"): "opening_plan",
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
    for pid, cls in MILESTONE_A_RECORDS:
        out[pid][cls] = {"status": READY if ready else NOT_READY, "gate": "milestone_a", "evidence": evidence,
                         "failures": [f["id"] for f in failures]}
    return out


def status_text(tool, projects):
    """``<project> <class>=<status>`` for the front door (a tool without a mapping reads ``unmapped``)."""
    if tool not in TOOL_PROJECT:
        return "unmapped"
    pid, cls = TOOL_PROJECT[tool]
    status = ((projects.get(pid) or {}).get(cls) or {}).get("status")
    return f"{pid} {cls}={status if status in STATUSES else NOT_ASSESSED}"
