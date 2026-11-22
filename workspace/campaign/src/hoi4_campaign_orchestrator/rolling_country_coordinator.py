

from __future__ import annotations

"""Unified dated autonomous-country decision coordinator.

v0.54 composes the already-proven rolling focus, Research, construction/Macro and
Force continuations on one exact calendar.  The coordinator owns *only* event
ordering, continuation handoff and deterministic bounded choice selection.  It does
not recalculate focus, Research, Macro or Force arithmetic.

Focus completion is a start-of-day boundary.  Research and construction completion
are end-of-day boundaries.  The earliest represented boundary wins; if a focus
completes on the same date as Research/construction, the focus effect and next focus
selection occur first and the continuous owners then process that calendar day under
the resulting country state.
"""

from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import date, timedelta
from hashlib import sha256
from typing import Any, Mapping, Sequence

from .campaign_events import BoundedResearchChoiceGenerator, ResearchChoicePolicy
from .country_policy import (
    AutonomousSimpleCountryPolicyEngine,
    CountryPolicyAxisOption,
    CountryPolicyError,
    SimpleCountryPolicyRequest,
)
from .force_ledger import ContinuousForceLedger, equipment_flows_from_macro_history
from .model import CampaignAction, Plan, Scenario, canonical_json, parse_date
from .rolling_country_continuation import (
    RollingResearchConstructionEngine,
    _active_research_tasks,
    _completed_tech_country,
)
from .rolling_country_policy import RollingFocusCountryPolicyEngine, RollingFocusSpec, RollingFocusStep
from .strategic import StrategicTransitionEngine


UNIFIED_ROLLING_COUNTRY_VERSION = "0.1.0"
UNIFIED_ROLLING_COUNTRY_STATUS = "UNIFIED_DATED_FOCUS_RESEARCH_CONSTRUCTION_COUNTRY_CONTINUATION"
UNIFIED_ROLLING_COUNTRY_BOUNDARY = (
    "ONE_EXACT_CALENDAR_COORDINATES_FOCUS_START_OF_DAY_AND_RESEARCH_CONSTRUCTION_END_OF_DAY_BOUNDARIES; "
    "PRODUCTION_MODEL_SWITCHING_LAWS_AND_FULL_POLICY_FRONTIER_SEARCH_REMAIN_OUTSIDE_THIS_PROOF"
)


class UnifiedRollingCountryError(CountryPolicyError):
    pass


def _sha(value: Any) -> str:
    return sha256(canonical_json(value).encode()).hexdigest()




def unified_focus_token(focus_history: Sequence[str]) -> str:
    """Stable focus-action identity independent of unrelated calendar batches."""
    return f"f{len(tuple(focus_history))+1:02d}"

def _country_schedule_rows(rows: Sequence[tuple[date, Mapping[str, Any]]]) -> tuple[tuple[date, dict[str, Any]], ...]:
    # Later state on the same date supersedes an earlier same-date state; this is
    # required when a start-of-day focus completion updates the country before that
    # day's Research/Macro arithmetic.
    by_date: dict[date, dict[str, Any]] = {}
    for when, country in rows:
        by_date[when] = deepcopy(dict(country))
    return tuple((d, by_date[d]) for d in sorted(by_date))


@dataclass(frozen=True, slots=True)
class UnifiedCountryBoundaryAudit:
    batch_index: int
    event_date: str
    phase: str
    event_kinds: tuple[str, ...]
    focus_menu: tuple[str, ...] = ()
    selected_focus: str | None = None
    research_menus: tuple[tuple[int, tuple[str, ...]], ...] = ()
    selected_research: tuple[tuple[int, str], ...] = ()
    construction_menu: tuple[str, ...] = ()
    selected_construction: str | None = None
    strategic_continuation_sha256: str = ""
    research_continuation_sha256: str = ""
    macro_continuation_sha256: str = ""
    force_continuation_sha256: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "batch_index": self.batch_index,
            "event_date": self.event_date,
            "phase": self.phase,
            "event_kinds": list(self.event_kinds),
            "focus_menu": list(self.focus_menu),
            "selected_focus": self.selected_focus,
            "research_menus": {str(k): list(v) for k, v in self.research_menus},
            "selected_research": {str(k): v for k, v in self.selected_research},
            "construction_menu": list(self.construction_menu),
            "selected_construction": self.selected_construction,
            "strategic_continuation_sha256": self.strategic_continuation_sha256,
            "research_continuation_sha256": self.research_continuation_sha256,
            "macro_continuation_sha256": self.macro_continuation_sha256,
            "force_continuation_sha256": self.force_continuation_sha256,
        }


@dataclass(frozen=True, slots=True)
class UnifiedRollingCountryProof:
    country_tag: str
    start_date: str
    proof_end_date: str
    opening_focus: str
    opening_research_option_id: str
    opening_construction_option_id: str
    production_option_id: str
    focus_completions: int
    research_decision_batches: int
    construction_completions: int
    batches: tuple[UnifiedCountryBoundaryAudit, ...]
    focus_history: tuple[str, ...]
    research_task_history: tuple[tuple[int, str, str], ...]
    construction_history: tuple[tuple[str, str, int, str], ...]
    country_schedule_sha256: str
    segmented_strategic_sha256: str
    reference_strategic_sha256: str
    segmented_research_sha256: str
    reference_research_sha256: str
    segmented_macro_sha256: str
    reference_macro_sha256: str
    segmented_force_sha256: str
    reference_force_sha256: str
    exact_equal: bool

    @property
    def fingerprint(self) -> str:
        return "unifiedrollingcountry-" + sha256(
            canonical_json(self.to_dict(include_fingerprint=False)).encode()
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "country_tag": self.country_tag,
            "start_date": self.start_date,
            "proof_end_date": self.proof_end_date,
            "opening_focus": self.opening_focus,
            "opening_research_option_id": self.opening_research_option_id,
            "opening_construction_option_id": self.opening_construction_option_id,
            "production_option_id": self.production_option_id,
            "focus_completions": self.focus_completions,
            "research_decision_batches": self.research_decision_batches,
            "construction_completions": self.construction_completions,
            "batches": [x.to_dict() for x in self.batches],
            "focus_history": list(self.focus_history),
            "research_task_history": [
                {"slot": slot, "technology_id": tech, "not_before": not_before}
                for slot, tech, not_before in self.research_task_history
            ],
            "construction_history": [
                {"order_id": oid, "building_id": bid, "state_id": sid, "start_date": start}
                for oid, bid, sid, start in self.construction_history
            ],
            "country_schedule_sha256": self.country_schedule_sha256,
            "segmented_strategic_sha256": self.segmented_strategic_sha256,
            "reference_strategic_sha256": self.reference_strategic_sha256,
            "segmented_research_sha256": self.segmented_research_sha256,
            "reference_research_sha256": self.reference_research_sha256,
            "segmented_macro_sha256": self.segmented_macro_sha256,
            "reference_macro_sha256": self.reference_macro_sha256,
            "segmented_force_sha256": self.segmented_force_sha256,
            "reference_force_sha256": self.reference_force_sha256,
            "exact_equal": self.exact_equal,
            "boundary": UNIFIED_ROLLING_COUNTRY_BOUNDARY,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


class UnifiedRollingCountryCoordinator:
    """Compose exact owner continuations on one bounded dated country calendar."""

    def __init__(self, shared: Any, country_engine: AutonomousSimpleCountryPolicyEngine | None = None):
        self.shared = shared
        self.country_engine = country_engine or AutonomousSimpleCountryPolicyEngine(shared)
        self.cross = RollingResearchConstructionEngine(shared, self.country_engine)
        self.strategic = StrategicTransitionEngine(shared)
        self.focus_generator = RollingFocusCountryPolicyEngine(
            shared, RollingFocusSpec(depth=1, max_choices_per_boundary=8, max_paths=64)
        )

    @staticmethod
    def _scenario(request: SimpleCountryPolicyRequest, start: date, end: date, sid: str) -> Scenario:
        return Scenario(sid, request.country_tag, start, end, request.country_request(), (end,), ())

    def _strategic_run(
        self,
        request: SimpleCountryPolicyRequest,
        start: date,
        end: date,
        country: Mapping[str, Any],
        continuation: Mapping[str, Any] | None,
        actions: Sequence[CampaignAction] = (),
        *,
        end_phase: str,
    ) -> dict[str, Any]:
        if end < start:
            raise UnifiedRollingCountryError("strategic segment end precedes start")
        plan = Plan(
            f"unified-strategic-{start.isoformat()}-{end.isoformat()}-{len(actions)}",
            self._scenario(request, start, end, "unified-rolling-strategic"),
            tuple(actions),
        )
        return self.strategic.run(
            plan=plan,
            initial_country=country,
            continuation_state=continuation,
            allow_incomplete_focus=True,
            end_phase=end_phase,
        )

    def _start_focus(
        self,
        request: SimpleCountryPolicyRequest,
        when: date,
        country: Mapping[str, Any],
        continuation: Mapping[str, Any] | None,
        step: RollingFocusStep,
        token: str,
    ) -> dict[str, Any]:
        action = CampaignAction(
            f"unified-focus-{token}-{step.focus_id}", when, "focus",
            {"focus_id": step.focus_id, "expected_completion_date": step.completion_date},
            provenance="unified_rolling_country_coordinator",
        )
        return self._strategic_run(
            request, when, when, country, continuation, (action,), end_phase="start_of_day"
        )

    @staticmethod
    def _markers(continuation: Mapping[str, Any]) -> dict[str, Any]:
        world = dict(continuation.get("world", {}) or {})
        return {
            "world_tension": world.get("world_tension", 0.0),
            "at_war": world.get("at_war", False),
            "government": world.get("government", ""),
            "wars_with": tuple(world.get("wars_with", ()) or ()),
        }

    def _focus_choices(
        self,
        request: SimpleCountryPolicyRequest,
        country: Mapping[str, Any],
        continuation: Mapping[str, Any],
        when: date,
        *,
        max_choices: int,
    ) -> tuple[RollingFocusStep, ...]:
        active_sources = set(self.focus_generator._active_focus_sources(country))
        rows = self.focus_generator._legal_next_focus_steps(
            request, country, self._markers(continuation), when, active_sources,
        )
        return tuple(rows[:max_choices])

    def _research_generator(self, request: SimpleCountryPolicyRequest) -> BoundedResearchChoiceGenerator:
        allowed = tuple(sorted(
            key for key, record in self.shared.timeline.catalog.records.items()
            if record.source in self.country_engine._RESEARCH_SOURCES
        ))
        return BoundedResearchChoiceGenerator(
            self.shared.timeline.catalog,
            ResearchChoicePolicy(allowed, request.bounds.max_research_ahead_years),
        )

    def _combined_country(
        self,
        request: SimpleCountryPolicyRequest,
        strategic_country: Mapping[str, Any],
        research_continuation: Mapping[str, Any] | None,
        at: date,
    ) -> dict[str, Any]:
        if research_continuation:
            return _completed_tech_country(
                self.shared, request, strategic_country, research_continuation, at,
            )
        out = deepcopy(dict(strategic_country)); out["target_date"] = at.isoformat(); return out

    def prove_unified_calendar(
        self,
        request: SimpleCountryPolicyRequest,
        *,
        focus_completions: int = 3,
        research_decision_batches: int = 2,
        construction_completions: int = 2,
        max_focus_choices: int = 5,
        max_research_choices_per_slot: int = 3,
        max_construction_choices: int = 5,
        max_batches: int = 32,
    ) -> UnifiedRollingCountryProof:
        if min(focus_completions, research_decision_batches, construction_completions) < 1:
            raise UnifiedRollingCountryError("unified proof decision targets must be positive")
        if min(max_focus_choices, max_research_choices_per_slot, max_construction_choices, max_batches) < 1:
            raise UnifiedRollingCountryError("unified proof breadth/batch limits must be positive")

        universe = self.country_engine.generate_universe(request)
        prepared = self.country_engine._prepared
        initial_country = deepcopy(dict(prepared["initial"]))
        sites = tuple(deepcopy(dict(x)) for x in prepared["sites"])
        baseline = prepared["baseline"]
        opening_focus = universe.axis_map["focus"][0]
        opening_research = universe.axis_map["research"][0]
        opening_construction = universe.axis_map["construction"][0]
        production_option = universe.axis_map["production"][0]

        # Owner state at campaign start.
        cursor = request.start_date
        research_cont: Mapping[str, Any] | None = None
        research_tasks = [deepcopy(dict(x)) for x in opening_research.payload.get("tasks", ()) or ()]
        declared_research_tasks = [deepcopy(x) for x in research_tasks]
        if not research_tasks:
            raise UnifiedRollingCountryError("opening research option has no tasks")
        macro_cont: Mapping[str, Any] | None = None
        force_engine = ContinuousForceLedger.from_compact(self.shared.compact)
        force_state = force_engine.initialize(
            baseline=baseline, start_date=request.start_date,
            training_orders=(), initial_stockpile={}, replacements_first=True,
        )
        production = deepcopy(dict(production_option.payload)); production["start_date"] = request.start_date.isoformat()
        current_construction = deepcopy(dict(opening_construction.payload))
        current_construction["order_id"] = f"unified-construction-01-{current_construction['building_id']}-state{int(current_construction['state_id'])}"
        current_construction["start_date"] = request.start_date.isoformat()
        declared_construction = [deepcopy(current_construction)]

        # Start the source-selected opening focus at start of day Jan 1.
        first_step = RollingFocusStep(
            str(opening_focus.payload["focus_id"]), request.start_date.isoformat(),
            str(opening_focus.payload["completion_date"]), float(opening_focus.payload["cost"]),
            int(opening_focus.payload["days"]), str(opening_focus.source), str(opening_focus.legality),
        )
        strategic_result = self._start_focus(
            request, cursor, initial_country, None, first_step, "opening"
        )
        strategic_cont = deepcopy(dict(strategic_result["continuation_state"]))
        strategic_country = deepcopy(dict(strategic_result["state_events"][-1]["country"]))
        focus_actions: list[CampaignAction] = [CampaignAction(
            f"unified-focus-opening-{first_step.focus_id}", request.start_date, "focus",
            {"focus_id": first_step.focus_id, "expected_completion_date": first_step.completion_date},
            provenance="unified_rolling_country_coordinator",
        )]
        focus_history = [first_step.focus_id]
        country_schedule: list[tuple[date, dict[str, Any]]] = [
            (request.start_date, self._combined_country(request, strategic_country, research_cont, request.start_date))
        ]
        research_generator = self._research_generator(request)
        audits: list[UnifiedCountryBoundaryAudit] = []
        focus_done = 0; research_done = 0; construction_done = 0

        def current_country(at: date) -> dict[str, Any]:
            return self._combined_country(request, strategic_country, research_cont, at)

        def advance_research(start: date, end: date, country: Mapping[str, Any]) -> dict[str, Any]:
            return self.shared.research_dynamic(
                [(start, deepcopy(dict(country)))], self.cross._research_payload(end, research_tasks), research_cont,
            )

        def advance_macro(start: date, end: date, country: Mapping[str, Any]) -> dict[str, Any]:
            ratio = self.cross._consumer_goods_ratio(country)
            return self.shared.macro_dynamic(
                [(start, deepcopy(dict(country)))],
                self.cross._macro_payload(start, end, ratio, (current_construction,), production),
                macro_cont, (),
            )

        for batch_index in range(1, max_batches + 1):
            if (
                focus_done >= focus_completions
                and research_done >= research_decision_batches
                and construction_done >= construction_completions
            ):
                break
            if cursor > request.end_date:
                raise UnifiedRollingCountryError("unified proof reached the horizon before its decision targets")
            cc = current_country(cursor)

            # Predict each owner's next boundary assuming no other owner changes first.
            active_focus = strategic_cont.get("active_focus")
            focus_date = parse_date(active_focus["completion_date"]) if active_focus else None
            try:
                research_prediction, research_date = self.cross._advance_research_to_next_completion(
                    request, cc, research_tasks, research_cont, cursor,
                )
            except Exception:
                research_prediction = None; research_date = None
            try:
                macro_prediction, construction_date = self.cross._advance_macro_to_completion(
                    request, cc, current_construction, production, macro_cont, cursor,
                )
            except Exception:
                macro_prediction = None; construction_date = None

            candidates = [x for x in (focus_date, research_date, construction_date) if x is not None]
            if not candidates:
                raise UnifiedRollingCountryError("no represented focus/research/construction boundary remains")
            earliest = min(candidates)

            # Focus completion is start-of-day and therefore precedes end-of-day owner
            # completions on the same calendar date.
            if focus_date is not None and focus_date == earliest:
                through = focus_date - timedelta(days=1)
                if through >= cursor:
                    seg_country = current_country(cursor)
                    sr = self._strategic_run(
                        request, cursor, through, strategic_country, strategic_cont,
                        (), end_phase="end_of_day",
                    )
                    strategic_cont = deepcopy(dict(sr["continuation_state"]))
                    strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
                    rr = advance_research(cursor, through, seg_country)
                    research_cont = deepcopy(dict(rr.get("continuation_state", {}) or {}))
                    mr = advance_macro(cursor, through, seg_country)
                    macro_cont = deepcopy(dict(mr.get("continuation_state", {}) or {}))
                    force_state = force_engine.advance(
                        force_state, baseline=baseline, end_date=through,
                        equipment_flows=equipment_flows_from_macro_history(mr.get("history", ()) or ()),
                        demand_events=(), policy_changes=(),
                    )
                cursor = focus_date
                # Apply only the focus completion at start of day.
                sr = self._strategic_run(
                    request, cursor, cursor, strategic_country, strategic_cont,
                    (), end_phase="start_of_day",
                )
                strategic_cont = deepcopy(dict(sr["continuation_state"]))
                strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
                focus_done += 1
                combined = current_country(cursor)
                country_schedule.append((cursor, combined))
                choices = self._focus_choices(
                    request, combined, strategic_cont, cursor, max_choices=max_focus_choices,
                )
                menu = tuple(x.focus_id for x in choices)
                selected = choices[0] if choices else None
                if selected is not None:
                    focus_token = f"b{batch_index:02d}"
                    sr = self._start_focus(
                        request, cursor, strategic_country, strategic_cont, selected, focus_token
                    )
                    strategic_cont = deepcopy(dict(sr["continuation_state"]))
                    strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
                    focus_history.append(selected.focus_id)
                    focus_actions.append(CampaignAction(
                        f"unified-focus-{focus_token}-{selected.focus_id}",
                        cursor, "focus",
                        {"focus_id": selected.focus_id, "expected_completion_date": selected.completion_date},
                        provenance="unified_rolling_country_coordinator",
                    ))
                audits.append(UnifiedCountryBoundaryAudit(
                    batch_index, cursor.isoformat(), "start_of_day", ("focus",),
                    focus_menu=menu, selected_focus=None if selected is None else selected.focus_id,
                    strategic_continuation_sha256=_sha(strategic_cont),
                    research_continuation_sha256=_sha(research_cont or {}),
                    macro_continuation_sha256=_sha(macro_cont or {}),
                    force_continuation_sha256=_sha(force_state.to_dict()),
                ))
                # The current date has not yet been processed by Research/Macro/PP.
                continue

            # The earliest boundary is end-of-day Research and/or construction.
            event_date = earliest
            seg_country = current_country(cursor)
            sr = self._strategic_run(
                request, cursor, event_date, strategic_country, strategic_cont,
                (), end_phase="end_of_day",
            )
            strategic_cont = deepcopy(dict(sr["continuation_state"]))
            strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))

            if research_date == event_date and research_prediction is not None:
                rr = deepcopy(dict(research_prediction))
            else:
                rr = advance_research(cursor, event_date, seg_country)
            research_cont = deepcopy(dict(rr.get("continuation_state", {}) or {}))

            if construction_date == event_date and macro_prediction is not None:
                mr = deepcopy(dict(macro_prediction))
            else:
                mr = advance_macro(cursor, event_date, seg_country)
            macro_cont = deepcopy(dict(mr.get("continuation_state", {}) or {}))
            force_state = force_engine.advance(
                force_state, baseline=baseline, end_date=event_date,
                equipment_flows=equipment_flows_from_macro_history(mr.get("history", ()) or ()),
                demand_events=(), policy_changes=(),
            )

            kinds: list[str] = []
            research_menus: list[tuple[int, tuple[str, ...]]] = []
            selected_research: list[tuple[int, str]] = []
            construction_menu: tuple[str, ...] = ()
            selected_construction_id: str | None = None
            cursor = event_date + timedelta(days=1)

            if research_date == event_date:
                kinds.append("research")
                research_done += 1
                if cursor <= request.end_date:
                    combined = current_country(cursor)
                    generated = research_generator.generate(combined, at_date=cursor, continuation=research_cont)
                    by_slot: dict[int, list[Any]] = {}
                    for row in generated:
                        by_slot.setdefault(int(row.slot), []).append(row)
                    active_slots = {int(k) for k in dict(research_cont.get("active_tasks", {}) or {})}
                    free_slots = tuple(
                        slot for slot in range(int(combined.get("research_slots", 0) or 0))
                        if slot not in active_slots
                    )
                    picked_techs: set[str] = set(); selected_tasks=[]
                    for slot in free_slots:
                        choices = tuple(
                            x for x in by_slot.get(slot, ()) if x.technology_id not in picked_techs
                        )[:max_research_choices_per_slot]
                        ids = tuple(x.technology_id for x in choices)
                        research_menus.append((slot, ids))
                        if choices:
                            pick = choices[0]; picked_techs.add(pick.technology_id)
                            selected_research.append((slot, pick.technology_id))
                            task = pick.task_payload(not_before=cursor)
                            selected_tasks.append(task); declared_research_tasks.append(deepcopy(task))
                    if not selected_tasks:
                        raise UnifiedRollingCountryError("research completion produced no legal refill choice")
                    research_tasks = [
                        *map(deepcopy, _active_research_tasks(research_cont)),
                        *map(deepcopy, selected_tasks),
                    ]
                    country_schedule.append((cursor, self._combined_country(
                        request, strategic_country, research_cont, cursor,
                    )))

            if construction_date == event_date:
                kinds.append("construction")
                construction_done += 1
                sites = self.country_engine._updated_sites(sites, current_construction, macro_cont)
                if cursor <= request.end_date:
                    opts = tuple(self.country_engine._construction_options(
                        replace(request, start_date=cursor), sites,
                    )[:max_construction_choices])
                    construction_menu = tuple(x.option_id for x in opts)
                    if not opts:
                        raise UnifiedRollingCountryError("construction completion produced no legal next build")
                    selected = opts[0]
                    selected_construction_id = selected.option_id
                    current_construction = deepcopy(dict(selected.payload))
                    current_construction["order_id"] = (
                        f"unified-construction-{construction_done+1:02d}-"
                        f"{current_construction['building_id']}-state{int(current_construction['state_id'])}"
                    )
                    current_construction["start_date"] = cursor.isoformat()
                    declared_construction.append(deepcopy(current_construction))

            audits.append(UnifiedCountryBoundaryAudit(
                batch_index, event_date.isoformat(), "end_of_day", tuple(kinds),
                research_menus=tuple(research_menus), selected_research=tuple(selected_research),
                construction_menu=construction_menu, selected_construction=selected_construction_id,
                strategic_continuation_sha256=_sha(strategic_cont),
                research_continuation_sha256=_sha(research_cont or {}),
                macro_continuation_sha256=_sha(macro_cont or {}),
                force_continuation_sha256=_sha(force_state.to_dict()),
            ))
        else:
            raise UnifiedRollingCountryError("maximum unified event batches reached")

        if not audits or audits[-1].phase != "end_of_day":
            raise UnifiedRollingCountryError("unified proof must finish on an end-of-day boundary")
        proof_end = parse_date(audits[-1].event_date)
        schedule = tuple((d,c) for d,c in _country_schedule_rows(country_schedule) if d <= proof_end)

        # Independent uninterrupted owner replays using the decisions generated by
        # the segmented coordinator.  These are equality barriers, not alternative
        # formulas.
        ref_plan = Plan(
            "unified-reference-strategic",
            self._scenario(request, request.start_date, proof_end, "unified-reference-strategic"),
            tuple(focus_actions),
        )
        ref_strategic = self.strategic.run(
            plan=ref_plan, initial_country=initial_country,
            allow_incomplete_focus=True, end_phase="end_of_day",
        )
        reference_research_tasks = [
            x for x in declared_research_tasks
            if parse_date(x.get("not_before", request.start_date)) <= proof_end
        ]
        ref_research = self.shared.research_dynamic(
            schedule, self.cross._research_payload(proof_end, reference_research_tasks), None,
        )
        ratio = self.cross._consumer_goods_ratio(schedule[0][1])
        reference_construction = [
            x for x in declared_construction
            if parse_date(x.get("start_date", request.start_date)) <= proof_end
        ]
        ref_macro = self.shared.macro_dynamic(
            schedule,
            self.cross._macro_payload(
                request.start_date, proof_end, ratio, reference_construction, production,
            ),
            None, (),
        )
        ref_force = force_engine.initialize(
            baseline=baseline, start_date=request.start_date,
            training_orders=(), initial_stockpile={}, replacements_first=True,
        )
        ref_force = force_engine.advance(
            ref_force, baseline=baseline, end_date=proof_end,
            equipment_flows=equipment_flows_from_macro_history(ref_macro.get("history", ()) or ()),
            demand_events=(), policy_changes=(),
        )

        seg_strat = deepcopy(dict(strategic_cont)); ref_strat = deepcopy(dict(ref_strategic["continuation_state"]))
        seg_research = deepcopy(dict(research_cont or {})); ref_research_cont = deepcopy(dict(ref_research.get("continuation_state", {}) or {}))
        seg_macro = deepcopy(dict(macro_cont or {})); ref_macro_cont = deepcopy(dict(ref_macro.get("continuation_state", {}) or {}))
        seg_force = force_state.to_dict(); ref_force_dict = ref_force.to_dict()
        eq_strat = canonical_json(seg_strat) == canonical_json(ref_strat)
        eq_research = canonical_json(seg_research) == canonical_json(ref_research_cont)
        eq_macro = canonical_json(seg_macro) == canonical_json(ref_macro_cont)
        eq_force = canonical_json(seg_force) == canonical_json(ref_force_dict)
        exact = eq_strat and eq_research and eq_macro and eq_force
        proof = UnifiedRollingCountryProof(
            request.country_tag, request.start_date.isoformat(), proof_end.isoformat(),
            first_step.focus_id, opening_research.option_id, opening_construction.option_id,
            production_option.option_id, focus_done, research_done, construction_done,
            tuple(audits), tuple(focus_history),
            tuple((int(x["slot"]), str(x["technology_id"]), str(x.get("not_before", request.start_date.isoformat()))) for x in declared_research_tasks),
            tuple((str(x["order_id"]), str(x["building_id"]), int(x["state_id"]), str(x["start_date"])) for x in declared_construction),
            _sha([(d.isoformat(), c) for d, c in schedule]),
            _sha(seg_strat), _sha(ref_strat), _sha(seg_research), _sha(ref_research_cont),
            _sha(seg_macro), _sha(ref_macro_cont), _sha(seg_force), _sha(ref_force_dict), exact,
        )
        if not exact:
            raise UnifiedRollingCountryError("unified segmented owner state differs from uninterrupted owner replay")
        return proof


__all__ = [
    "UNIFIED_ROLLING_COUNTRY_VERSION",
    "UNIFIED_ROLLING_COUNTRY_STATUS",
    "UNIFIED_ROLLING_COUNTRY_BOUNDARY",
    "UnifiedRollingCountryError",
    "unified_focus_token",
    "UnifiedCountryBoundaryAudit",
    "UnifiedRollingCountryProof",
    "UnifiedRollingCountryCoordinator",
]

