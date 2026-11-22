

from __future__ import annotations

"""Exact rolling Research + construction continuation for autonomous country policy.

v0.53 turns two more opening-package axes into dated decision owners:

* Research is advanced only to the next actual technology-completion boundary.  The
  exact Shared Research continuation is retained, free slots are rediscovered from that
  continuation, and source/prerequisite-legal replacement technologies are generated.
* Construction is advanced only to the next actual Macro construction-completion
  boundary.  Exact Macro/site/Force continuations are retained, site legality is
  regenerated, and a new source-legal building placement may be selected.

This module deliberately does *not* choose production model switches.  The same
production line is preserved across the construction proof so production efficiency,
stockpiles and Force state are carried exactly without inventing switch-retention
semantics.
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
from .model import canonical_json, parse_date


ROLLING_CROSS_DOMAIN_VERSION = "0.1.0"
ROLLING_CROSS_DOMAIN_STATUS = "AUTONOMOUS_MAJOR_ROLLING_RESEARCH_CONSTRUCTION_CONTINUATION"
ROLLING_CROSS_DOMAIN_BOUNDARY = (
    "RESEARCH_AND_CONSTRUCTION_REGENERATE_CHOICES_AT_EXACT_OWNER_COMPLETION_BOUNDARIES; "
    "PRODUCTION_LINE_IDENTITY_IS_HELD_FIXED_AND_MODEL_SWITCH_RETENTION_REMAINS_UNCLAIMED"
)


class RollingCrossDomainError(CountryPolicyError):
    pass


def _sha(payload: Any) -> str:
    return sha256(canonical_json(payload).encode()).hexdigest()


def _active_research_tasks(continuation: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    rows = []
    for raw_slot, raw in sorted(dict(continuation.get("active_tasks", {}) or {}).items(), key=lambda x: int(x[0])):
        if not isinstance(raw, Mapping):
            raise RollingCrossDomainError(f"research continuation active_tasks[{raw_slot!r}] is not a mapping")
        slot = int(raw_slot)
        tid = str(raw.get("technology_id", "")).strip()
        if not tid:
            raise RollingCrossDomainError(f"research continuation slot {slot} has no technology_id")
        rows.append({
            "technology_id": tid,
            "slot": slot,
            "not_before": str(raw.get("start_date") or continuation.get("next_date")),
            "bonus_patch_id": raw.get("bonus_patch_id"),
            "research_speed_factor_addition": float(raw.get("research_speed_factor_addition", 0.0) or 0.0),
            "mio_organization_id": raw.get("mio_organization_id"),
        })
    return tuple(rows)


def _completed_tech_country(shared: Any, request: SimpleCountryPolicyRequest, base_country: Mapping[str, Any], continuation: Mapping[str, Any], at: date) -> dict[str, Any]:
    country = deepcopy(dict(base_country))
    researched = set(map(str, country.get("technologies", ()) or ()))
    researched.update(map(str, continuation.get("researched_technologies", ()) or ()))
    country["technologies"] = sorted(researched)
    country["target_date"] = at.isoformat()
    return shared.recompile_overlay_state(request.country_request(), country, at)


@dataclass(frozen=True, slots=True)
class RollingResearchDecision:
    decision_index: int
    completion_date: str
    next_date: str
    completed_technologies: tuple[str, ...]
    free_slots: tuple[int, ...]
    choices_by_slot: tuple[tuple[int, tuple[str, ...]], ...]
    selected_by_slot: tuple[tuple[int, str], ...]
    continuation_sha256: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision_index": self.decision_index,
            "completion_date": self.completion_date,
            "next_date": self.next_date,
            "completed_technologies": list(self.completed_technologies),
            "free_slots": list(self.free_slots),
            "choices_by_slot": {str(k): list(v) for k, v in self.choices_by_slot},
            "selected_by_slot": {str(k): v for k, v in self.selected_by_slot},
            "continuation_sha256": self.continuation_sha256,
        }


@dataclass(frozen=True, slots=True)
class RollingResearchContinuationProof:
    opening_option_id: str
    decision_count: int
    proof_end_date: str
    decisions: tuple[RollingResearchDecision, ...]
    uninterrupted_continuation_sha256: str
    resumed_continuation_sha256: str
    exact_equal: bool

    @property
    def fingerprint(self) -> str:
        return "rollingresearch-" + sha256(canonical_json(self.to_dict(include_fingerprint=False)).encode()).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "opening_option_id": self.opening_option_id,
            "decision_count": self.decision_count,
            "proof_end_date": self.proof_end_date,
            "decisions": [x.to_dict() for x in self.decisions],
            "uninterrupted_continuation_sha256": self.uninterrupted_continuation_sha256,
            "resumed_continuation_sha256": self.resumed_continuation_sha256,
            "exact_equal": self.exact_equal,
            "boundary": ROLLING_CROSS_DOMAIN_BOUNDARY,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class RollingConstructionDecision:
    decision_index: int
    option_id: str
    building_id: str
    state_id: int
    start_date: str
    completion_date: str
    next_date: str
    next_option_ids: tuple[str, ...]
    selected_next_option_id: str | None
    macro_continuation_sha256: str
    force_continuation_sha256: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision_index": self.decision_index,
            "option_id": self.option_id,
            "building_id": self.building_id,
            "state_id": self.state_id,
            "start_date": self.start_date,
            "completion_date": self.completion_date,
            "next_date": self.next_date,
            "next_option_ids": list(self.next_option_ids),
            "selected_next_option_id": self.selected_next_option_id,
            "macro_continuation_sha256": self.macro_continuation_sha256,
            "force_continuation_sha256": self.force_continuation_sha256,
        }


@dataclass(frozen=True, slots=True)
class RollingConstructionContinuationProof:
    opening_option_id: str
    production_option_id: str
    completed_buildings: int
    proof_end_date: str
    decisions: tuple[RollingConstructionDecision, ...]
    uninterrupted_macro_sha256: str
    resumed_macro_sha256: str
    uninterrupted_force_sha256: str
    resumed_force_sha256: str
    exact_macro_equal: bool
    exact_force_equal: bool

    @property
    def fingerprint(self) -> str:
        return "rollingconstruction-" + sha256(canonical_json(self.to_dict(include_fingerprint=False)).encode()).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "opening_option_id": self.opening_option_id,
            "production_option_id": self.production_option_id,
            "completed_buildings": self.completed_buildings,
            "proof_end_date": self.proof_end_date,
            "decisions": [x.to_dict() for x in self.decisions],
            "uninterrupted_macro_sha256": self.uninterrupted_macro_sha256,
            "resumed_macro_sha256": self.resumed_macro_sha256,
            "uninterrupted_force_sha256": self.uninterrupted_force_sha256,
            "resumed_force_sha256": self.resumed_force_sha256,
            "exact_macro_equal": self.exact_macro_equal,
            "exact_force_equal": self.exact_force_equal,
            "boundary": ROLLING_CROSS_DOMAIN_BOUNDARY,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


class RollingResearchConstructionEngine:
    """Build exact rolling Research and construction proofs from a prepared country universe."""

    def __init__(self, shared: Any, country_engine: AutonomousSimpleCountryPolicyEngine | None = None):
        self.shared = shared
        self.country_engine = country_engine or AutonomousSimpleCountryPolicyEngine(shared)

    @staticmethod
    def _research_payload(end_date: date, tasks: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        return {
            "end_date": end_date.isoformat(),
            "tasks": [deepcopy(dict(x)) for x in tasks],
            "events": [],
            "enforce_path_prerequisites": True,
        }

    def _advance_research_to_next_completion(
        self,
        request: SimpleCountryPolicyRequest,
        country: Mapping[str, Any],
        tasks: Sequence[Mapping[str, Any]],
        continuation: Mapping[str, Any] | None,
        start: date,
        *,
        chunk_days: int = 31,
    ) -> tuple[dict[str, Any], date]:
        cursor = start
        cont = deepcopy(dict(continuation or {})) if continuation else None
        current_country = deepcopy(dict(country))
        while cursor <= request.end_date:
            chunk_end = min(request.end_date, cursor + timedelta(days=chunk_days - 1))
            before = deepcopy(dict(cont or {})) if cont else None
            state_before = deepcopy(dict(current_country))
            result = self.shared.research_dynamic(
                [(cursor, state_before)], self._research_payload(chunk_end, tasks), cont,
            )
            completed = tuple(result.get("completed_research", ()) or ())
            if completed:
                first = min(parse_date(x["completion_date"]) for x in completed)
                exact = result
                if first < chunk_end:
                    exact = self.shared.research_dynamic(
                        [(cursor, state_before)], self._research_payload(first, tasks), before,
                    )
                exact_completed = tuple(
                    x for x in (exact.get("completed_research", ()) or ())
                    if parse_date(x["completion_date"]) == first
                )
                if not exact_completed:
                    raise RollingCrossDomainError("research completion replay lost the boundary completion")
                return deepcopy(dict(exact)), first
            cont = deepcopy(dict(result.get("continuation_state", {}) or {}))
            cursor = chunk_end + timedelta(days=1)
            if cursor <= request.end_date:
                current_country = _completed_tech_country(self.shared, request, state_before, cont, cursor)
        raise RollingCrossDomainError("no research completion occurs inside the rolling horizon")

    def prove_rolling_research(
        self,
        request: SimpleCountryPolicyRequest,
        opening_option: CountryPolicyAxisOption,
        initial_country: Mapping[str, Any],
        *,
        decision_count: int = 2,
        max_choices_per_slot: int = 3,
        tail_days: int = 31,
    ) -> RollingResearchContinuationProof:
        if opening_option.axis != "research":
            raise RollingCrossDomainError("rolling research proof requires a research axis option")
        if decision_count < 1 or max_choices_per_slot < 1 or tail_days < 1:
            raise RollingCrossDomainError("rolling research proof limits must be positive")

        allowed = tuple(sorted(
            key for key, record in self.shared.timeline.catalog.records.items()
            if record.source in self.country_engine._RESEARCH_SOURCES
        ))
        generator = BoundedResearchChoiceGenerator(
            self.shared.timeline.catalog,
            ResearchChoicePolicy(allowed, request.bounds.max_research_ahead_years),
        )
        current_country = deepcopy(dict(initial_country))
        cursor = request.start_date
        continuation: Mapping[str, Any] | None = None
        current_tasks = [deepcopy(dict(x)) for x in opening_option.payload.get("tasks", ()) or ()]
        if not current_tasks:
            raise RollingCrossDomainError("opening research option has no tasks")
        complete_declared_tasks = [deepcopy(dict(x)) for x in current_tasks]
        decisions: list[RollingResearchDecision] = []

        for index in range(1, decision_count + 1):
            result, completion = self._advance_research_to_next_completion(
                request, current_country, current_tasks, continuation, cursor,
            )
            continuation = deepcopy(dict(result.get("continuation_state", {}) or {}))
            completed_ids = tuple(sorted(
                str(x["technology_id"]) for x in (result.get("completed_research", ()) or ())
                if parse_date(x["completion_date"]) == completion
            ))
            next_date = completion + timedelta(days=1)
            if next_date > request.end_date:
                raise RollingCrossDomainError("research completion leaves no next decision day in the horizon")
            current_country = _completed_tech_country(self.shared, request, current_country, continuation, next_date)
            generated = generator.generate(current_country, at_date=next_date, continuation=continuation)
            by_slot: dict[int, list[Any]] = {}
            for row in generated:
                by_slot.setdefault(int(row.slot), []).append(row)
            active_slots = {int(k) for k in dict(continuation.get("active_tasks", {}) or {})}
            all_slots = range(int(current_country.get("research_slots", 0) or 0))
            free_slots = tuple(s for s in all_slots if s not in active_slots)
            choices_by_slot = []
            selected = []
            selected_tasks = []
            selected_techs: set[str] = set()
            for slot in free_slots:
                choices = tuple(x for x in by_slot.get(slot, ()) if x.technology_id not in selected_techs)[:max_choices_per_slot]
                ids = tuple(x.technology_id for x in choices)
                choices_by_slot.append((slot, ids))
                if choices:
                    pick = choices[0]
                    selected_techs.add(pick.technology_id)
                    selected.append((slot, pick.technology_id))
                    task = pick.task_payload(not_before=next_date)
                    selected_tasks.append(task)
                    complete_declared_tasks.append(deepcopy(task))
            if not selected_tasks:
                raise RollingCrossDomainError("no source-legal replacement technology generated for any free slot")
            decisions.append(RollingResearchDecision(
                index, completion.isoformat(), next_date.isoformat(), completed_ids,
                free_slots, tuple(choices_by_slot), tuple(selected), _sha(continuation),
            ))
            current_tasks = [*map(deepcopy, _active_research_tasks(continuation)), *map(deepcopy, selected_tasks)]
            cursor = next_date

        proof_end = min(request.end_date, cursor + timedelta(days=tail_days - 1))
        resumed_tail = self.shared.research_dynamic(
            [(cursor, current_country)], self._research_payload(proof_end, current_tasks), continuation,
        )
        resumed_cont = deepcopy(dict(resumed_tail.get("continuation_state", {}) or {}))
        uninterrupted = self.shared.research_dynamic(
            [(request.start_date, deepcopy(dict(initial_country)))],
            self._research_payload(proof_end, complete_declared_tasks), None,
        )
        uninterrupted_cont = deepcopy(dict(uninterrupted.get("continuation_state", {}) or {}))
        equal = canonical_json(uninterrupted_cont) == canonical_json(resumed_cont)
        proof = RollingResearchContinuationProof(
            opening_option.option_id, decision_count, proof_end.isoformat(), tuple(decisions),
            _sha(uninterrupted_cont), _sha(resumed_cont), equal,
        )
        if not equal:
            raise RollingCrossDomainError("rolling Research split/resume continuation differs from uninterrupted reference")
        return proof

    @staticmethod
    def _consumer_goods_ratio(country: Mapping[str, Any]) -> float:
        ratio = None
        for patch in country.get("modifier_patches", ()) or ():
            if patch.get("consumer") == "macro_oracle" and patch.get("key") == "consumer_goods_expected_value":
                value = patch.get("value")
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    ratio = float(value) if ratio is None else ratio + float(value)
        if ratio is None:
            raise RollingCrossDomainError("active source economy law did not resolve a consumer-goods ratio")
        return ratio

    @staticmethod
    def _macro_payload(
        start: date,
        end: date,
        ratio: float,
        construction_orders: Sequence[Mapping[str, Any]],
        production: Mapping[str, Any],
    ) -> dict[str, Any]:
        # Backward-compatible production boundary.  v0.53-v0.56 nodes carry one
        # production-line mapping directly.  Later rolling search may carry a
        # canonical bundle with ``production_lines`` so newly completed MILs or
        # dockyards can be assigned without replaying or mutating the old line.
        # Shared Macro remains the owner of production arithmetic/efficiency.
        if "production_lines" in production:
            raw_lines = production.get("production_lines", ()) or ()
            if isinstance(raw_lines, Mapping) or isinstance(raw_lines, (str, bytes)):
                raise RollingCrossDomainError("production_lines bundle must be a sequence")
            lines = [deepcopy(dict(x)) for x in raw_lines]
            if not lines:
                raise RollingCrossDomainError("production_lines bundle must be nonempty")
        else:
            lines = [deepcopy(dict(production))]
        return {
            "start_date": start.isoformat(), "end_date": end.isoformat(),
            "consumer_goods_ratio": float(ratio), "trade_factory_cost": 0,
            "construction": [deepcopy(dict(x)) for x in construction_orders],
            "production_lines": lines, "stockpiles": {},
            "oil_for_fuel": 0.0, "fuel_consumption_per_day": 0.0, "trade_imports": [],
        }

    @staticmethod
    def _macro_completion_date(history: Sequence[Mapping[str, Any]], order_id: str, *, seen_before: bool = False) -> date | None:
        seen = bool(seen_before)
        for row in history:
            active = set(dict(row.get("construction_progress", {}) or {}).keys())
            if order_id in active:
                seen = True
            elif seen:
                return parse_date(row["date"])
        return None

    def _advance_macro_to_completion(
        self,
        request: SimpleCountryPolicyRequest,
        country: Mapping[str, Any],
        order: Mapping[str, Any],
        production: Mapping[str, Any],
        continuation: Mapping[str, Any] | None,
        start: date,
        *,
        chunk_days: int = 31,
    ) -> tuple[dict[str, Any], date]:
        ratio = self._consumer_goods_ratio(country)
        cursor = start
        cont = deepcopy(dict(continuation or {})) if continuation else None
        accumulated_history: list[dict[str, Any]] = []
        segment_start = start
        while cursor <= request.end_date:
            chunk_end = min(request.end_date, cursor + timedelta(days=chunk_days - 1))
            before = deepcopy(dict(cont or {})) if cont else None
            macro = self.shared.macro_dynamic(
                [(cursor, deepcopy(dict(country)))],
                self._macro_payload(cursor, chunk_end, ratio, (order,), production),
                cont, (),
            )
            seen_before = bool(before and int(dict(before.get("construction_remaining", {}) or {}).get(str(order["order_id"]), 0) or 0) > 0)
            completion = self._macro_completion_date(
                macro.get("history", ()) or (), str(order["order_id"]), seen_before=seen_before,
            )
            if completion is not None:
                exact = macro
                if completion < chunk_end:
                    exact = self.shared.macro_dynamic(
                        [(cursor, deepcopy(dict(country)))],
                        self._macro_payload(cursor, completion, ratio, (order,), production),
                        before, (),
                    )
                combined = deepcopy(dict(exact))
                combined["start_date"] = segment_start.isoformat()
                combined["history"] = [*accumulated_history, *deepcopy(list(exact.get("history", ()) or ()))]
                return combined, completion
            accumulated_history.extend(deepcopy(list(macro.get("history", ()) or ())))
            cont = deepcopy(dict(macro.get("continuation_state", {}) or {}))
            cursor = chunk_end + timedelta(days=1)
            if cursor <= request.end_date:
                country = deepcopy(dict(country)); country["target_date"] = cursor.isoformat()
        raise RollingCrossDomainError("construction order does not complete inside the rolling horizon")

    def prove_rolling_construction(
        self,
        request: SimpleCountryPolicyRequest,
        opening_option: CountryPolicyAxisOption,
        production_option: CountryPolicyAxisOption,
        initial_country: Mapping[str, Any],
        initial_sites: Sequence[Mapping[str, Any]],
        baseline: Any,
        *,
        completed_buildings: int = 2,
        max_choices_per_boundary: int = 5,
    ) -> RollingConstructionContinuationProof:
        if opening_option.axis != "construction" or production_option.axis != "production":
            raise RollingCrossDomainError("rolling construction proof requires construction + production options")
        if completed_buildings < 1 or max_choices_per_boundary < 1:
            raise RollingCrossDomainError("rolling construction proof limits must be positive")

        current_country = deepcopy(dict(initial_country))
        current_sites = tuple(deepcopy(dict(x)) for x in initial_sites)
        cursor = request.start_date
        macro_cont: Mapping[str, Any] | None = None
        force_engine = ContinuousForceLedger.from_compact(self.shared.compact)
        force_state = force_engine.initialize(
            baseline=baseline, start_date=request.start_date,
            training_orders=(), initial_stockpile={}, replacements_first=True,
        )
        production = deepcopy(dict(production_option.payload))
        # The production line is a persistent identity from campaign start.
        production["start_date"] = request.start_date.isoformat()
        chosen_orders: list[dict[str, Any]] = []
        decisions: list[RollingConstructionDecision] = []
        selected_option = opening_option

        for index in range(1, completed_buildings + 1):
            order = deepcopy(dict(selected_option.payload))
            order["order_id"] = f"rolling-country-d{index}-{order['building_id']}-state{int(order['state_id'])}"
            order["start_date"] = cursor.isoformat()
            macro, completion = self._advance_macro_to_completion(
                request, current_country, order, production, macro_cont, cursor,
            )
            macro_cont = deepcopy(dict(macro.get("continuation_state", {}) or {}))
            force_state = force_engine.advance(
                force_state, baseline=baseline, end_date=completion,
                equipment_flows=equipment_flows_from_macro_history(macro.get("history", ()) or ()),
                demand_events=(), policy_changes=(),
            )
            current_sites = self.country_engine._updated_sites(current_sites, order, macro_cont)
            chosen_orders.append(deepcopy(order))
            next_date = completion + timedelta(days=1)
            next_ids: tuple[str, ...] = ()
            next_selected: CountryPolicyAxisOption | None = None
            if index < completed_buildings:
                if next_date > request.end_date:
                    raise RollingCrossDomainError("construction completion leaves no next decision day")
                next_req = replace(request, start_date=next_date)
                options = self.country_engine._construction_options(next_req, current_sites)
                options = tuple(options[:max_choices_per_boundary])
                next_ids = tuple(x.option_id for x in options)
                if not options:
                    raise RollingCrossDomainError("no legal construction choice remains after completion")
                next_selected = options[0]
            decisions.append(RollingConstructionDecision(
                index, selected_option.option_id, str(order["building_id"]), int(order["state_id"]),
                cursor.isoformat(), completion.isoformat(), next_date.isoformat(), next_ids,
                None if next_selected is None else next_selected.option_id,
                _sha(macro_cont), _sha(force_state.to_dict()),
            ))
            cursor = next_date
            if next_selected is not None:
                selected_option = next_selected

        proof_end = parse_date(decisions[-1].completion_date)
        ratio = self._consumer_goods_ratio(initial_country)
        uninterrupted = self.shared.macro_dynamic(
            [(request.start_date, deepcopy(dict(initial_country)))],
            self._macro_payload(request.start_date, proof_end, ratio, chosen_orders, production),
            None, (),
        )
        uninterrupted_macro = deepcopy(dict(uninterrupted.get("continuation_state", {}) or {}))
        uninterrupted_force = force_engine.initialize(
            baseline=baseline, start_date=request.start_date,
            training_orders=(), initial_stockpile={}, replacements_first=True,
        )
        uninterrupted_force = force_engine.advance(
            uninterrupted_force, baseline=baseline, end_date=proof_end,
            equipment_flows=equipment_flows_from_macro_history(uninterrupted.get("history", ()) or ()),
            demand_events=(), policy_changes=(),
        )
        resumed_macro = deepcopy(dict(macro_cont or {}))
        resumed_force = force_state.to_dict()
        macro_equal = canonical_json(uninterrupted_macro) == canonical_json(resumed_macro)
        force_equal = canonical_json(uninterrupted_force.to_dict()) == canonical_json(resumed_force)
        proof = RollingConstructionContinuationProof(
            opening_option.option_id, production_option.option_id, completed_buildings,
            proof_end.isoformat(), tuple(decisions),
            _sha(uninterrupted_macro), _sha(resumed_macro),
            _sha(uninterrupted_force.to_dict()), _sha(resumed_force),
            macro_equal, force_equal,
        )
        if not macro_equal:
            raise RollingCrossDomainError("rolling Macro split/resume continuation differs from uninterrupted reference")
        if not force_equal:
            raise RollingCrossDomainError("rolling Force split/resume continuation differs from uninterrupted reference")
        return proof


__all__ = [
    "ROLLING_CROSS_DOMAIN_VERSION",
    "ROLLING_CROSS_DOMAIN_STATUS",
    "ROLLING_CROSS_DOMAIN_BOUNDARY",
    "RollingCrossDomainError",
    "RollingResearchDecision",
    "RollingResearchContinuationProof",
    "RollingConstructionDecision",
    "RollingConstructionContinuationProof",
    "RollingResearchConstructionEngine",
]

