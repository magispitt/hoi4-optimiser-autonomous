"""Single front door: `python -m tools.approx <tool> [args]` (X047, PLANNING_APPROXIMATION).

Forwards the arguments and the exit code to the named tool's own `main` and adds no mechanics: a forwarded call
prints exactly what `python -m tools.approx.<tool> [args]` prints. `list` prints each tool's one-line purpose
(its module docstring's first line) and its status read from the trust table in `tools/approx/README.md`, the
single source of status. Each line also shows the tool's roadmap project, readiness class and that class's
status from `readiness.json` (P001, `project_readiness.py`). Nothing is duplicated here. An unknown tool name fails closed with exit 2.
Never exactness evidence."""
import ast
import importlib
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
README = HERE / "README.md"

# Every approximation tool with a command line. A regression compares this tuple with the modules that define `main`.
TOOLS = (
    "acceptance", "air_designs", "air_lab", "air_matchup", "air_rank", "air_stat_check", "air_validation", "army_composition", "branch_compare", "campaign_plan", "cas_check", "cas_rank", "combined_arms_lab", "community_variants", "conflict_dates", "construction_check", "construction_plan",
    "construction_table", "country_start", "country_start_check", "decision_rewards", "design_techs", "designer_bridge", "division_designs", "division_eval",
    "division_matchup", "division_roles", "enemy_force", "enemy_oob_check", "examples", "focus_branch", "focus_check", "focus_index", "focus_path", "focus_rewards", "force_for_date",
    "generalization_smoke",
    "industry_lab", "industry_validation",
    "land_force_design", "land_lab", "land_stat_check", "land_validation", "land_tank_rank", "tank_verdict", "law_path", "law_pp_check", "m008h_opponent_measurement", "m008i_scoring_separation", "m008l_cross_benchmark", "m013_ic_exact_measurement", "manpower_check", "milestone_a", "milestone_a_bounds", "milestone_a_diagnosis", "milestone_a_economy", "milestone_a_remedy_probe", "milestone_a_feasibility", "milestone_a_width_range", "naval_lab", "naval_matchup", "research_lab", "opening_plan", "plan_progress", "production_check",
    "production_plan", "production_table", "province_map", "resources", "resources_check", "save_summary", "ship_designs", "ship_rank", "ship_stat_check", "ship_verdict", "start_oob", "start_stockpile", "stat_modifiers", "strategy_search", "tank_designs",
    "tech_at_date", "tech_check", "tech_index", "tech_path", "war_triggers",
)
STATUSES = ("TRUSTED", "EXPERIMENTAL")
NOT_LISTED = "NOT_LISTED"


def purpose(tool):
    """First line of the tool module's docstring, read without importing it."""
    tree = ast.parse((HERE / f"{tool}.py").read_text(encoding="utf-8"))
    doc = ast.get_docstring(tree)
    return doc.splitlines()[0].strip() if doc else "(no description)"


def _split_row(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def trust_statuses(readme_text=None):
    """Map tool name -> TRUSTED / EXPERIMENTAL from the README trust table (first row naming a tool wins).

    The first cell may name several tools separated by ` / `; text in parentheses and any arguments after the tool
    name inside the backticks are ignored. A status cell not starting with a known status reads as UNKNOWN."""
    text = README.read_text(encoding="utf-8") if readme_text is None else readme_text
    out = {}
    in_table = False
    for line in text.splitlines():
        if line.startswith("| Tool | Status"):
            in_table = True
            continue
        if not in_table:
            continue
        if not line.startswith("|"):
            break
        if set(line.replace("|", "").strip()) <= {"-", " "}:
            continue
        cells = _split_row(line)
        if len(cells) < 2:
            continue
        names = re.sub(r"\([^)]*\)", "", cells[0])
        word = re.match(r"\w+", cells[1])
        status = word.group(0).upper() if word and word.group(0).upper() in STATUSES else "UNKNOWN"
        for token in re.findall(r"`([^`]+)`", names):
            tool = token.split()[0]
            if tool and not tool.startswith("-"):
                out.setdefault(tool, status)
    return out


def not_ready():
    """Tools whose usefulness acceptance suite (``tools.approx.acceptance``, R002) is not recorded all PASS, and the
    flagship ``force_for_date`` while ``readiness.json`` (M004, ``tools.approx.milestone_a``) lists a known failure."""
    from tools.approx import acceptance, milestone_a
    out = {tool: bad for tool, bad in acceptance.readiness().items() if bad}
    flagship = milestone_a.flagship_not_ready()  # M004: the product-readiness gate (readiness.json)
    if flagship:
        out["force_for_date"] = flagship
    return out


def list_text():
    from tools.approx import project_readiness
    statuses = trust_statuses()
    blocked = not_ready()
    projects = project_readiness.committed_projects()
    width = max(len(t) for t in TOOLS)
    lines = ["PLANNING_APPROXIMATION tools (python -m tools.approx <tool> [args]); status from tools/approx/README.md:"]
    for tool in TOOLS:
        flag = f"  NOT READY (acceptance: {'; '.join(blocked[tool])})" if tool in blocked else ""
        lines.append(f"{tool:<{width}}  {statuses.get(tool, NOT_LISTED):<12}  {purpose(tool)}  "
                     f"[{project_readiness.status_text(tool, projects)}]{flag}")
    lines += project_readiness.tracks_text(projects)
    lines.append("Never exactness evidence. A tool name not in this list exits 2.")
    return "\n".join(lines)


def run(argv):
    if argv and argv[0] == "--no-cache":  # X048: bypass the parse cache for this call (leading flag only)
        from tools.approx import cache
        cache.disable()
        argv = argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        stream = sys.stdout if argv else sys.stderr
        print("usage: python -m tools.approx [--no-cache] {list | <tool> [args ...]}\n\n" + list_text(), file=stream)
        return 0 if argv else 2
    name, rest = argv[0], argv[1:]
    if name == "list":
        print(list_text())
        return 0
    if name not in TOOLS:
        print(f"unknown tool {name!r}; valid names: {', '.join(TOOLS)}", file=sys.stderr)
        return 2
    module = importlib.import_module(f"tools.approx.{name}")
    saved = sys.argv[0]
    sys.argv[0] = str(HERE / f"{name}.py")  # argparse prog matches the direct module call
    try:
        code = module.main(rest)
    finally:
        sys.argv[0] = saved
    return 0 if code is None else code


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
