

from __future__ import annotations

"""Strategic/focus/law -> research -> dated production search composition.

This layer connects the existing source-backed StrategicTransitionEngine with
v0.29's research-derived production search.  It intentionally owns no HOI4
political, research, production, training, or combat formula.  It owns only:

* validating one complete declared strategic+research+production programme;
* materialising a dated CountryState schedule from strategic transitions;
* passing source strategic/economic events into downstream owners;
* robust metric aggregation and Pareto decoration/audit.

The first v0.30 acceptance remains bounded to declared UK strategic policies;
arbitrary focus/law timing is not yet a global policy search.
"""

from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any, Callable, Mapping, Sequence

from .dated_production import DatedProductionProgram, MacroIntegratedProductionSearchEngine
from .fixed_budget import RobustMetric, robust_pareto
from .model import CampaignModelError, Plan, fingerprint, parse_date
from .research_production import (
    ResearchProductionProgram,
    ResearchProductionError,
    resolve_production_unlocks,
)

STRATEGIC_PRODUCTION_VERSION = "0.1.0"
STRATEGIC_PRODUCTION_STATUS = "1936_START_STRATEGIC_RESEARCH_PRODUCTION_SEARCH"
STRATEGIC_PRODUCTION_BOUNDARY = (
    "DECLARED_SOURCE_LEGAL_STRATEGIC_POLICY_X_RESEARCH_PRODUCTION_UNIVERSE"
)


class StrategicProductionError(CampaignModelError):
    pass


@dataclass(frozen=True, slots=True)
class StrategicResearchProductionProgram:
    program_id: str
    strategic_plan: Plan
    research_program: ResearchProductionProgram
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not isinstance(self.program_id, str) or not self.program_id.strip():
            raise StrategicProductionError("program_id must be nonblank")
        if self.research_program.program_id != self.program_id:
            raise StrategicProductionError(
                "research_program.program_id must equal strategic programme ID"
            )
        s = self.strategic_plan.scenario
        rp = self.research_program.research_payload
        end = rp.get("end_date")
        if end is not None and parse_date(end) > s.end_date:
            raise StrategicProductionError(
                f"program {self.program_id!r}: research horizon exceeds strategic plan horizon"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "program_id": self.program_id,
            "strategic_plan": self.strategic_plan.to_dict(),
            "research_program": self.research_program.to_dict(),
            "metadata": deepcopy(dict(self.metadata)),
        }


def strategic_state_schedule(
    initial_country: Mapping[str, Any],
    strategic_result: Mapping[str, Any] | None,
    *,
    start_date: str | date,
    end_date: str | date,
) -> tuple[tuple[date, dict[str, Any]], ...]:
    """Collapse strategic state events to unique effective CountryState dates.

    StrategicTransitionEngine can emit multiple transitions on one date
    (e.g. focus completion then a law click).  Research Timeline and Macro
    require unique effective dates, so the *last* strategic state on each date
    is authoritative for that date.  No formula is recomputed here.
    """

    start = parse_date(start_date)
    end = parse_date(end_date)
    if end < start:
        raise StrategicProductionError("end_date precedes start_date")
    by_date: dict[date, dict[str, Any]] = {start: deepcopy(dict(initial_country))}
    for row in (strategic_result or {}).get("state_events", ()) or ():
        if not isinstance(row, Mapping) or "date" not in row or "country" not in row:
            raise StrategicProductionError("strategic state event missing date/country")
        d = parse_date(row["date"])
        if d < start or d > end:
            continue
        country = row["country"]
        if not isinstance(country, Mapping):
            raise StrategicProductionError("strategic state event country must be a mapping")
        by_date[d] = deepcopy(dict(country))
    rows = tuple((d, by_date[d]) for d in sorted(by_date))
    if not rows or rows[0][0] != start:
        raise StrategicProductionError("strategic state schedule must begin on start_date")
    return rows


@dataclass(frozen=True, slots=True)
class StrategicResearchProductionSearchResult:
    status: str
    model_version: str
    program_count: int
    scenario_count: int
    metrics: tuple[dict[str, Any], ...]
    rows: tuple[dict[str, Any], ...]
    pareto_frontier: tuple[dict[str, Any], ...]
    boundary: str = STRATEGIC_PRODUCTION_BOUNDARY

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["fingerprint"] = fingerprint("strategicproduction", out)
        return out


class StrategicResearchProductionSearchEngine:
    """Compose strategic state with v0.29's research/production chronology.

    Callbacks preserve ownership:
    - strategic_runner: StrategicTransitionEngine / source political legality;
    - research_runner: Shared Research Timeline v0.3;
    - production_builder: source-backed candidate materialisation;
    - macro_runner: Shared Macro v0.5, including strategic economy events;
    - force_runner: ContinuousForceLedger;
    - evaluator: specialist combat/campaign metrics.
    """

    def __init__(self, metrics: Sequence[RobustMetric]):
        self.metrics = tuple(metrics)
        if not self.metrics:
            raise StrategicProductionError("at least one metric is required")

    def run(
        self,
        *,
        programs: Sequence[StrategicResearchProductionProgram],
        scenario_ids: Sequence[str],
        strategic_runner: Callable[[StrategicResearchProductionProgram], Mapping[str, Any]],
        research_runner: Callable[[StrategicResearchProductionProgram, Mapping[str, Any]], Mapping[str, Any]],
        production_builder: Callable[[StrategicResearchProductionProgram, Mapping[str, Any], Mapping[str, Any], Mapping[str, str]], DatedProductionProgram],
        macro_runner: Callable[[StrategicResearchProductionProgram, Mapping[str, Any], DatedProductionProgram], Mapping[str, Any]],
        force_runner: Callable[[StrategicResearchProductionProgram, Mapping[str, Any], DatedProductionProgram, Mapping[str, Any]], Mapping[str, Any]],
        evaluator: Callable[[StrategicResearchProductionProgram, str, Mapping[str, Any], Mapping[str, Any], DatedProductionProgram, Mapping[str, Any], Mapping[str, Any]], Mapping[str, Any]],
    ) -> StrategicResearchProductionSearchResult:
        ps = tuple(programs)
        if not ps:
            raise StrategicProductionError("programs must not be empty")
        ids = [p.program_id for p in ps]
        if len(ids) != len(set(ids)):
            raise StrategicProductionError("program_id values must be unique")
        scenarios = tuple(map(str, scenario_ids))
        if not scenarios or any(not x for x in scenarios):
            raise StrategicProductionError("scenario_ids must contain nonblank IDs")

        original = {p.program_id: p for p in ps}
        strategic_by_id: dict[str, dict[str, Any]] = {}
        research_by_id: dict[str, dict[str, Any]] = {}
        dated: list[DatedProductionProgram] = []

        for p in ps:
            sr = dict(strategic_runner(p))
            if "state_events" not in sr:
                raise StrategicProductionError(
                    f"program {p.program_id!r}: strategic result has no state_events"
                )
            rr = dict(research_runner(p, sr))
            if "capability_unlocks" not in rr:
                raise StrategicProductionError(
                    f"program {p.program_id!r}: research result has no capability_unlocks"
                )
            try:
                unlocks = resolve_production_unlocks(p.research_program, rr)
            except ResearchProductionError as exc:
                raise StrategicProductionError(str(exc)) from exc
            dp = production_builder(p, sr, rr, unlocks)
            if not isinstance(dp, DatedProductionProgram):
                raise StrategicProductionError(
                    "production_builder must return DatedProductionProgram"
                )
            if dp.program_id != p.program_id:
                raise StrategicProductionError(
                    "production_builder must preserve program_id"
                )
            declared = dict(dp.unlock_dates)
            for eid, d in unlocks.items():
                if declared.get(eid) != d:
                    raise StrategicProductionError(
                        f"program {p.program_id!r}: production builder did not preserve "
                        f"research-derived unlock for {eid!r}"
                    )
            strategic_by_id[p.program_id] = sr
            research_by_id[p.program_id] = rr
            dated.append(dp)

        def wrapped_macro(dp: DatedProductionProgram):
            p = original[dp.program_id]
            return macro_runner(p, strategic_by_id[p.program_id], dp)

        def wrapped_force(dp: DatedProductionProgram, macro: Mapping[str, Any]):
            p = original[dp.program_id]
            return force_runner(p, strategic_by_id[p.program_id], dp, macro)

        def wrapped_eval(dp, sid, macro, force):
            p = original[dp.program_id]
            return evaluator(
                p,
                sid,
                strategic_by_id[p.program_id],
                research_by_id[p.program_id],
                dp,
                macro,
                force,
            )

        base = MacroIntegratedProductionSearchEngine(self.metrics).run(
            programs=tuple(dated),
            scenario_ids=scenarios,
            macro_runner=wrapped_macro,
            force_runner=wrapped_force,
            evaluator=wrapped_eval,
        )

        rows = []
        for row in base.rows:
            pid = row["program_id"]
            p = original[pid]
            sr = strategic_by_id[pid]
            rr = research_by_id[pid]
            completed = list(rr.get("completed_research", ()) or ())
            political = list(sr.get("political_events", ()) or ())
            focus = list(sr.get("focus_events", ()) or ())
            decorated = dict(row)
            decorated["strategic_research_program"] = p.to_dict()
            decorated["strategic_summary"] = {
                "focus_events": focus,
                "political_events": political,
                "active_laws": deepcopy(dict(sr.get("active_laws", {}) or {})),
                "active_advisors": list(sr.get("active_advisors", ()) or ()),
                "final_political_power": sr.get("final_political_power"),
                "foregone_political_power": sr.get("foregone_political_power"),
                "economic_events": deepcopy(list(sr.get("economic_events", ()) or ())),
                "progression_events": deepcopy(list(sr.get("progression_events", ()) or ())),
                "strategic_boundary_count": len(sr.get("boundaries", ()) or ()),
            }
            decorated["research_summary"] = {
                "start_date": rr.get("start_date"),
                "end_date": rr.get("end_date"),
                "completed_count": len(completed),
                "completed_research": completed,
                "blocked_tasks": list(rr.get("blocked_tasks", ()) or ()),
                "capability_unlocks": deepcopy(dict(rr.get("capability_unlocks", {}) or {})),
                "research_fingerprint": rr.get("fingerprint"),
                "research_arithmetic_status": rr.get("research_arithmetic_status"),
            }
            rows.append(decorated)

        frontier = robust_pareto(rows, self.metrics)
        return StrategicResearchProductionSearchResult(
            STRATEGIC_PRODUCTION_STATUS,
            STRATEGIC_PRODUCTION_VERSION,
            len(ps),
            len(scenarios),
            tuple(asdict(x) for x in self.metrics),
            tuple(rows),
            frontier,
        )

