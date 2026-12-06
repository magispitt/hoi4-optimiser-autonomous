"""Strategy search v0: a bounded search over focus/ideology branch, war date and production split (X079).

Enumerates a bounded, documented candidate set

    goals (focus ids or ``branch:<ideology>``)  x  war dates  x  production splits

evaluates every reachable candidate with the existing chain **unchanged** (``branch_compare._side``: ``opening_plan``
focus rewards and laws, ``force_for_date`` construction/technology/design/production stages, the X051 objective
score) and ranks the candidates by the X043 objective score (higher is better) with deterministic tie-breaks:
earlier war date, then goal id, then production-split label. The report gives the top K candidates in full (each
equal to a direct ``branch_compare._side`` run with the same arguments), a compact row for every evaluated
candidate, each candidate's stage trust statuses, and the full candidate count and bound.

Candidate dimensions
  * goals: ``--branches G ...`` (focus id or ``branch:<ideology>``) or ``--branches-from focus_branch`` (every
    ideology for which ``focus_branch`` finds a routable focus that fixes it, as ``branch:<ideology>``);
  * war dates: ``--war-dates D1,D2,...`` or ``--war-dates-from conflict_dates`` (the dated war-starting focus
    candidates of ``conflict_dates``, optionally against ``--enemy``);
  * production splits: always ``searched`` (``force_for_date``'s own allocation search under the objective), plus
    each ``--allocations`` entry (a JSON object ``{label: {equipment_id: share}}``, passed as ``--allocation``).
    The enemy-aware split search (X044/X068, ``production_plan --optimise vs-enemy``) is not part of this v0 search;
    ``--enemy`` only filters the ``conflict_dates`` candidates.

Bound: the candidate count (goals x dates x splits) must not exceed ``--max-candidates`` (default 24, hard limit
60); otherwise nothing is evaluated and the exit code is 2 with the count. Unreachable goals and candidates whose
chain fails closed are listed with their reason, not ranked, and never scored as zero. A candidate with an
UNRESOLVED score is listed after every scored candidate.

The result is the best candidate under the named planning approximations over this bounded candidate set only,
never a claim of the optimal playthrough. The score is not normalised by war date, so a later date usually scores
higher (more production time); compare dates through the table, not by rank alone. Read-only on the pinned game
files; never writes to or feeds back into certified v0.89, frozen designers/simulators, exact owners, evidence or
audits; never exactness evidence; nothing is specific to a country.

CLI:  python -m tools.approx.strategy_search --tag <TAG> [--objective-file F]
          [--branches G ... | --branches-from focus_branch] [--war-dates D1,D2 | --war-dates-from conflict_dates]
          [--enemy TAG] [--allocations JSON] [--top-k N] [--max-candidates N] [--field TEMPLATE]
          [--target-law ID ...] [--research-targets ID ...] [--assume-technologies ID ...] [--format markdown|json|text]
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged
from tools.approx.tech_schedule import ScheduleError, date_to_day

SCHEMA = "strategy_search/1"
DEFAULT_MAX_CANDIDATES = 24
HARD_MAX_CANDIDATES = 60
DEFAULT_TOP_K = 5
SEARCHED = "searched"
BOUND_NOTE = ("exhaustive only over this bounded candidate set (goals x war dates x production splits); the best "
              "candidate under named planning approximations, never the optimal playthrough")
SCORE_NOTE = ("the score is not normalised by war date: a later date usually scores higher; ranking is a planning "
              "score, not a prediction")


class StrategySearchError(ValueError):
    """Fail-closed error (CLI exit 2)."""


class BoundExceeded(StrategySearchError):
    def __init__(self, count, limit):
        super().__init__(f"{count} candidates exceed the bound of {limit}; narrow --branches, --war-dates or "
                         "--allocations, or raise --max-candidates")
        self.count, self.limit = count, limit


def _day(date):
    try:
        return date_to_day(date)
    except ScheduleError as exc:
        raise StrategySearchError(str(exc)) from None


def parse_dates(raw):
    """``D1,D2,...`` (or a list) -> unique dates in chronological order."""
    items = raw if isinstance(raw, (list, tuple)) else str(raw).split(",")
    by_day = {_day(d.strip()): d.strip() for d in items if d.strip()}
    if not by_day:
        raise StrategySearchError("the search needs at least one war date")
    return [by_day[k] for k in sorted(by_day)]


def parse_allocations(raw):
    """``{label: {equipment_id: share}}`` (JSON text or dict) -> validated mapping; ``searched`` is reserved."""
    if raw in (None, ""):
        return {}
    from tools.approx.production_plan import ProductionPlanError, parse_allocation
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError as exc:
        raise StrategySearchError(f"--allocations is not valid JSON: {exc}") from None
    if not isinstance(data, dict):
        raise StrategySearchError("--allocations must be a JSON object {label: {equipment_id: share}}")
    out = {}
    for label, alloc in data.items():
        if not isinstance(label, str) or not label or label == SEARCHED:
            raise StrategySearchError(f"bad allocation label {label!r} ('{SEARCHED}' is reserved)")
        try:
            out[label] = parse_allocation(json.dumps(alloc))
        except ProductionPlanError as exc:
            raise StrategySearchError(f"allocation {label!r}: {exc}") from None
    return out


def branches_from_focus_branch(zf, tag):
    """``branch:<ideology>`` for every ideology with a routable focus that fixes it (``focus_branch``)."""
    from tools.approx import focus_branch as fb
    from tools.approx.focus_index import build_index
    from tools.approx.focus_path import RouteError
    index = build_index(zf, keep_raw=True)
    out = []
    for ideology in fb.read_ideologies(zf)[0]:
        try:
            rep = fb.branch_report(index, zf, tag, ideology)
        except RouteError:
            continue
        if rep["status"] == "ROUTE":
            out.append(f"branch:{ideology}")
    if not out:
        raise StrategySearchError(f"--branches-from focus_branch: no ideology branch of {tag} has a routable "
                                  "focus that fixes it; pass --branches")
    return out


def dates_from_conflict_dates(zf, tag, enemy=None):
    """The dated war-starting focus candidates of ``conflict_dates`` as chronological unique dates."""
    from tools.approx import conflict_dates as cd
    try:
        rep = cd.build_report(zf, tag, enemy)
        cd.earliest(rep)
    except cd.ConflictDatesError as exc:
        raise StrategySearchError(f"--war-dates-from conflict_dates: {exc}") from None
    return parse_dates([c["date"]["value"] for c in rep["candidates"]])


def enumerate_candidates(goals, dates, splits, limit=DEFAULT_MAX_CANDIDATES):
    """The bounded candidate list (goal, war date, split label); BoundExceeded before any evaluation."""
    goals, splits = list(dict.fromkeys(goals)), list(dict.fromkeys(splits))
    if not goals:
        raise StrategySearchError("the search needs at least one goal (--branches or --branches-from)")
    if limit < 1 or limit > HARD_MAX_CANDIDATES:
        raise StrategySearchError(f"--max-candidates must be 1..{HARD_MAX_CANDIDATES}, got {limit}")
    count = len(goals) * len(dates) * len(splits)
    if count > limit:
        raise BoundExceeded(count, limit)
    return [{"goal": g, "war_date": d, "split": s} for g in goals for d in dates for s in splits]


def rank_key(c):
    """Score descending (UNRESOLVED/failed last); ties: earlier war date, goal id, split label."""
    score = c.get("score")
    return (score is None, -(score or 0.0), _day(c["war_date"]), c["goal"], c["split"])


def rank(candidates):
    """Deterministic order that does not depend on the input order."""
    return sorted(candidates, key=rank_key)


def evaluate(zf, tag, cand, ffd_kwargs, allocations, template):
    """One candidate through the unchanged chain: ``branch_compare._side`` (a direct run with these arguments)."""
    from tools.approx import branch_compare as bc
    kwargs = dict(ffd_kwargs)
    if cand["split"] != SEARCHED:
        kwargs["allocation"] = allocations[cand["split"]]
    return bc._side(zf, tag, cand["goal"], cand["war_date"], kwargs, template)


def build_report(zf, tag, goals, dates, allocations=None, template=None, top_k=DEFAULT_TOP_K,
                 max_candidates=DEFAULT_MAX_CANDIDATES, sources=None, **ffd_kwargs):
    from tools.approx import branch_compare as bc
    tag = tag.strip().upper()
    allocations = allocations or {}
    if top_k < 1:
        raise StrategySearchError("--top-k must be at least 1")
    splits = [SEARCHED] + sorted(allocations)
    candidates = enumerate_candidates(goals, dates, splits, max_candidates)  # bound checked before any evaluation
    reach = {g: bc.reachability(zf, tag, g) for g in dict.fromkeys(goals)}
    excluded = [{"goal": g, "reason": r["reason"]} for g, r in reach.items() if not r["reachable"]]
    evaluated, failed = [], []
    for cand in candidates:
        if not reach[cand["goal"]]["reachable"]:
            continue
        try:
            side = evaluate(zf, tag, cand, ffd_kwargs, allocations, template)
        except bc.BranchCompareError as exc:
            failed.append({**cand, "error": str(exc)})
            continue
        score = side["objective_score"]["value"]
        evaluated.append({**cand, "score": score, "result": side})
    ranked = rank(evaluated)
    for i, c in enumerate(ranked, 1):
        c["rank"] = i
    table = [{"rank": c["rank"], "goal": c["goal"], "war_date": c["war_date"], "split": c["split"],
              "score": tagged(c["score"], "APPROXIMATED" if c["score"] is not None else "UNRESOLVED",
                              "objective score of the chain's military production lines"),
              "factories_on_war_date": c["result"]["factories_on_war_date"]["value"]} for c in ranked]
    shown = ranked[:top_k]
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "tag": tag,
        "bound": {"candidates": len(candidates), "limit": max_candidates, "goals": len(dict.fromkeys(goals)),
                  "war_dates": len(dates), "production_splits": len(splits), "note": BOUND_NOTE},
        "dimensions": {"goals": list(dict.fromkeys(goals)), "war_dates": list(dates), "production_splits": splits,
                       "sources": sources or {"goals": "user", "war_dates": "user"}},
        "ranking": {"order": ["score (higher is better)", "earlier war date", "goal id", "split label"],
                    "note": tagged(SCORE_NOTE, "APPROXIMATED")},
        "status": "RANKED" if ranked else "NO_CANDIDATE_EVALUATED",
        "evaluated": len(ranked), "top_k": top_k,
        "top": [{"rank": c["rank"], "goal": c["goal"], "war_date": c["war_date"], "split": c["split"],
                 "score": c["score"], "result": c["result"]} for c in shown],
        "table": table,
        "excluded_goals": excluded,
        "failed_closed": failed,
        "caveats": [tagged(BOUND_NOTE, "APPROXIMATED"), tagged(SCORE_NOTE, "APPROXIMATED"),
                    tagged("production splits: 'searched' is force_for_date's own allocation search; the enemy-aware "
                           "split search (X044/X068) is not part of this v0 search", "APPROXIMATED")],
    }


def _lines(rep):
    L = [("Bound", f"{rep['bound']['candidates']} candidates (limit {rep['bound']['limit']}): "
                   f"{rep['bound']['goals']} goals x {rep['bound']['war_dates']} war dates x "
                   f"{rep['bound']['production_splits']} production splits; {rep['evaluated']} evaluated; "
                   f"{BOUND_NOTE}")]
    for r in rep["table"]:
        s = r["score"]
        L.append(("All evaluated candidates", f"#{r['rank']} {r['goal']} @ {r['war_date']}, split {r['split']}: "
                                              f"score {s['value']} [{s['status']}]"))
    for c in rep["top"]:
        res = c["result"]
        L.append(("Top candidates", f"#{c['rank']} {c['goal']} @ {c['war_date']}, split {c['split']}: score "
                                    f"{c['score']}; factories {json.dumps(res['factories_on_war_date']['value'])}; "
                                    f"production units {json.dumps(res['production_units']['value'])} "
                                    "[APPROXIMATED]"))
    for c in rep["top"]:
        for stage, v in c["result"]["stages"].items():
            L.append((f"Stage trust status of #{c['rank']}", f"{stage}: {v['tool']} -> {v['trust_status']}"))
    for c in rep["top"]:
        L.append((f"Unresolved in #{c['rank']}", f"{len(c['result']['unresolved'])} item(s); see the JSON report"))
    for e in rep["excluded_goals"]:
        L.append(("Excluded goals (not reachable)", f"{e['goal']}: {e['reason']}"))
    for f in rep["failed_closed"]:
        L.append(("Candidates failed closed", f"{f['goal']} @ {f['war_date']}, split {f['split']}: {f['error']}"))
    L += [("Caveats", f"{c['value']} [{c['status']}]") for c in rep["caveats"]]
    return L


def render(rep, fmt="markdown"):
    md = fmt == "markdown"
    title = f"Strategy search: {rep['tag']}"
    out = ([f"# {title}", "", f"**{rep['classification']}**, not exactness evidence (schema {rep['schema']}). "
                             f"Status {rep['status']}."] if md else
           [f"{rep['classification']} {title} (not exactness evidence; status {rep['status']})"])
    last = None
    for head, line in _lines(rep):
        if head != last:
            out += ["", f"## {head}", ""] if md else [f"{head}:"]
            last = head
        out.append(f"- {line}" if md else f"  {line}")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Bounded strategy search over branch, war date and production split "
                                             "(PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--objective-file", default=None, help="weighted objective JSON (X043); default weighted_units")
    ap.add_argument("--branches", nargs="+", default=None, help="focus ids or branch:<ideology>")
    ap.add_argument("--branches-from", choices=("focus_branch",), default=None)
    ap.add_argument("--war-dates", default=None, help="D1,D2,...")
    ap.add_argument("--war-dates-from", choices=("conflict_dates",), default=None)
    ap.add_argument("--enemy", default=None, help="with --war-dates-from conflict_dates: only candidates against it")
    ap.add_argument("--allocations", default=None, help="JSON {label: {equipment_id: share}} extra production splits")
    ap.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    ap.add_argument("--max-candidates", type=int, default=DEFAULT_MAX_CANDIDATES)
    ap.add_argument("--objective", choices=("weighted_units", "ic"), default=None)
    ap.add_argument("--target-law", nargs="+", action="extend", default=None)
    ap.add_argument("--research-targets", nargs="*", default=[])
    ap.add_argument("--assume-technologies", nargs="*", default=[])
    ap.add_argument("--field", default=None, help="count template file or example: divisions fielded")
    ap.add_argument("--tank-roles", nargs="+", default=None)
    for k in ("top", "tank-limit", "division-limit", "air-limit", "ship-limit", "max-hulls"):
        ap.add_argument(f"--{k}", type=int, default=None)
    ap.add_argument("--format", choices=("markdown", "json", "text"), default="markdown")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    from tools.approx.branch_compare import BranchCompareError
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.division_eval import DivisionEvalError, load_template_arg
    from tools.approx.objective import ObjectiveError, load as load_objective
    try:
        if bool(a.branches) == bool(a.branches_from):
            raise StrategySearchError("give exactly one of --branches or --branches-from focus_branch")
        if bool(a.war_dates) == bool(a.war_dates_from):
            raise StrategySearchError("give exactly one of --war-dates or --war-dates-from conflict_dates")
        if a.enemy and not a.war_dates_from:
            raise StrategySearchError("--enemy needs --war-dates-from conflict_dates")
        allocations = parse_allocations(a.allocations)
        kwargs = dict(objective=a.objective, targets=a.research_targets, assume=a.assume_technologies,
                      target_laws=a.target_law,
                      user_objective=load_objective(a.objective_file) if a.objective_file else None,
                      tank_roles=a.tank_roles, top=a.top, tank_limit=a.tank_limit,
                      division_limit=a.division_limit, air_limit=a.air_limit, ship_limit=a.ship_limit,
                      max_hulls=a.max_hulls)
        template = load_template_arg(a.field) if a.field else None
        tag = a.tag.strip().upper()
        with open_pinned(a.zip) as zf:
            goals = a.branches or branches_from_focus_branch(zf, tag)
            dates = parse_dates(a.war_dates) if a.war_dates else dates_from_conflict_dates(zf, tag, a.enemy)
            sources = {"goals": "user" if a.branches else "focus_branch",
                       "war_dates": "user" if a.war_dates else "conflict_dates"}
            enumerate_candidates(goals, dates, [SEARCHED] + sorted(allocations), a.max_candidates)  # bound first
            rep = build_report(zf, tag, goals, dates, allocations, template, a.top_k, a.max_candidates, sources,
                               **kwargs)
    except BoundExceeded as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc),
                          "candidates": exc.count, "limit": exc.limit}))
        return 2
    except (StrategySearchError, BranchCompareError, DesignerBridgeError, DivisionEvalError, ObjectiveError,
            json.JSONDecodeError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1, default=str) if a.format == "json" else render(rep, a.format))
    return 0 if rep["status"] == "RANKED" else 2


if __name__ == "__main__":
    sys.exit(main())
