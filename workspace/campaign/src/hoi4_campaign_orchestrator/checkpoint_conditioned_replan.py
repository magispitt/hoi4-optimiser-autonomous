
from __future__ import annotations

"""Checkpoint-conditioned live replan action-universe regeneration.

v0.1 is intentionally an owner-orchestration layer, not a new HOI4 rules engine.
It starts from a self-contained ``PlayalongOwnerState`` and asks the already-owned
focus, Research, construction, production and Strategic engines which actions are
legal *now*.  Historical choices are therefore conditioned away by current owner
state rather than replayed as if they were still selectable.

This module does not yet search arbitrary suffix combinations.  Its contract is the
exact, serializable root action universe that the next suffix-search layer consumes.
"""

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date
from hashlib import sha256
from typing import Any, Mapping, Sequence

from .country_policy import CountryPolicyAxisOption, SimpleCountryPolicyRequest
from .model import CampaignAction, canonical_json, parse_date
from .future_state_cache import ExactFutureStateCache
from .playalong_owner_checkpoint import PlayalongOwnerState, PlayalongOwnerCheckpointError

CHECKPOINT_REPLAN_SCHEMA = 1
CHECKPOINT_REPLAN_VERSION = "0.1.0"
CHECKPOINT_REPLAN_STATUS = "EXACT_CHECKPOINT_CONDITIONED_ACTION_UNIVERSE_FOUNDATION"
CHECKPOINT_PREPARATION_CACHE_VERSION = "0.1.0"
CHECKPOINT_PREPARATION_CACHE_STATUS = "EXACT_AXIS_DEPENDENCY_FACTORIZATION_NO_STATE_SYMMETRY"
RESEARCH_ASSIGNMENT_MODES = frozenset({"legacy_per_slot", "bounded_schedules"})

CHECKPOINT_REPLAN_BOUNDARY = (
    "SOURCE_LEGAL_CURRENT_ACTION_REGENERATION_FROM_EXACT_OWNER_STATE; "
    "POLITICAL_DISCOVERY_IS_CALLER_BOUNDED_BUT EACH SUPPLIED CANDIDATE IS VALIDATED BY STRATEGIC; "
    "PRODUCTION CHOICES APPLY ONLY TO EXPLICITLY PENDING UNASSIGNED NEW MILITARY FACTORIES; "
    "ARBITRARY MULTI_AXIS SUFFIX SEARCH AND PARETO RANKING ARE NEXT-LAYER WORK"
)
CHECKPOINT_REASSIGNMENT_BOUNDARY = (
    CHECKPOINT_REPLAN_BOUNDARY + "; OPT-IN PRODUCTION ALSO ENUMERATES EVERY EXISTING-MIL "
    "LINE-COUNT ASSIGNMENT INSIDE AN EXPLICIT CAP, INCLUDING NO-CHANGE; SHARED MACRO "
    "PRESERVES LINE HISTORY; NO MODEL SWITCH"
)


class CheckpointConditionedReplanError(ValueError):
    pass


def _request_fingerprint(request: SimpleCountryPolicyRequest) -> str:
    return "checkpointreplanrequest-" + sha256(canonical_json(request.to_dict()).encode()).hexdigest()[:24]


@dataclass(frozen=True, slots=True)
class CheckpointReplanAction:
    axis: str
    option_id: str
    payload: Mapping[str, Any]
    source: str
    legality: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "axis": self.axis,
            "option_id": self.option_id,
            "payload": deepcopy(dict(self.payload)),
            "source": self.source,
            "legality": self.legality,
        }

    @classmethod
    def from_axis_option(cls, option: CountryPolicyAxisOption) -> "CheckpointReplanAction":
        return cls(option.axis, option.option_id, deepcopy(dict(option.payload)), option.source, option.legality)


@dataclass(frozen=True, slots=True)
class CheckpointConditionedActionUniverse:
    country_tag: str
    checkpoint_date: str
    owner_state_fingerprint: str
    request_fingerprint: str
    focus_actions: tuple[CheckpointReplanAction, ...]
    research_actions: tuple[CheckpointReplanAction, ...]
    construction_actions: tuple[CheckpointReplanAction, ...]
    production_actions: tuple[CheckpointReplanAction, ...]
    political_actions: tuple[CheckpointReplanAction, ...]
    axis_status: Mapping[str, str]
    schema_version: int = CHECKPOINT_REPLAN_SCHEMA
    version: str = CHECKPOINT_REPLAN_VERSION
    status: str = CHECKPOINT_REPLAN_STATUS
    boundary: str = CHECKPOINT_REPLAN_BOUNDARY
    # Optional deterministic generator for a large production axis.  It is described
    # canonically below but never flattened into ``production_actions``.
    production_action_space: Any | None = field(default=None, repr=False, compare=False)
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = "checkpointactionuniverse-" + sha256(
                canonical_json(self.to_dict(include_fingerprint=False)).encode()
            ).hexdigest()[:24]
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version,
            "version": self.version,
            "status": self.status,
            "boundary": self.boundary,
            "country_tag": self.country_tag,
            "checkpoint_date": self.checkpoint_date,
            "owner_state_fingerprint": self.owner_state_fingerprint,
            "request_fingerprint": self.request_fingerprint,
            "focus_actions": [x.to_dict() for x in self.focus_actions],
            "research_actions": [x.to_dict() for x in self.research_actions],
            "construction_actions": [x.to_dict() for x in self.construction_actions],
            "production_actions": [x.to_dict() for x in self.production_actions],
            "political_actions": [x.to_dict() for x in self.political_actions],
            "axis_status": dict(sorted((str(k), str(v)) for k, v in self.axis_status.items())),
        }
        if self.production_action_space is not None:
            out["production_action_space"] = deepcopy(dict(self.production_action_space.to_dict()))
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


class CheckpointConditionedActionGenerator:
    """Regenerate the represented current-date action universe from owner state.

    ``coordinator`` is expected to be ``UnifiedRollingCountryCoordinator``.  The
    implementation uses its existing owner adapters instead of reproducing formulas.
    """

    _PREPARATION_STAGES = (
        "combined_country", "focus", "research", "construction", "production", "political",
    )

    def __init__(self, coordinator: Any, *, enable_preparation_cache: bool = True):
        self.coordinator = coordinator
        self.enable_preparation_cache = bool(enable_preparation_cache)
        self._preparation_caches = {
            name: ExactFutureStateCache(enabled=self.enable_preparation_cache)
            for name in self._PREPARATION_STAGES
        }

    def _cached(self, stage: str, dependency_payload: Any, factory: Any) -> Any:
        # Cache values are deep-copied on return so exact execution reuse never exposes
        # a mutable alias between branches/callers.
        return deepcopy(self._preparation_caches[stage].get_or_compute(dependency_payload, factory))

    def clear_preparation_cache(self, *, reset_stats: bool = True) -> None:
        for cache in self._preparation_caches.values():
            cache.clear(reset_stats=reset_stats)

    def preparation_cache_audit(self) -> dict[str, Any]:
        stages = {name: cache.audit() for name, cache in self._preparation_caches.items()}
        return {
            "version": CHECKPOINT_PREPARATION_CACHE_VERSION,
            "status": CHECKPOINT_PREPARATION_CACHE_STATUS,
            "enabled": self.enable_preparation_cache,
            "requests": sum(x["requests"] for x in stages.values()),
            "hits": sum(x["hits"] for x in stages.values()),
            "misses": sum(x["misses"] for x in stages.values()),
            "bypasses": sum(x["bypasses"] for x in stages.values()),
            "entries": sum(x["size"] for x in stages.values()),
            "stages": stages,
        }

    def _phase_request(self, request: SimpleCountryPolicyRequest, at: date) -> SimpleCountryPolicyRequest:
        if hasattr(self.coordinator.country_engine, "_policy_phase_request"):
            return self.coordinator.country_engine._policy_phase_request(request, at)
        return SimpleCountryPolicyRequest(
            request.country_tag, at, request.end_date, request.objectives,
            request.bounds, request.enabled_dlcs, request.scenario_seed,
        )

    def _combined_country(
        self, request: SimpleCountryPolicyRequest, state: PlayalongOwnerState, at: date
    ) -> Mapping[str, Any]:
        if hasattr(self.coordinator, "_combined_country"):
            return self.coordinator._combined_country(
                request, state.strategic_country, state.research_continuation, at
            )
        out = deepcopy(dict(state.strategic_country)); out["target_date"] = at.isoformat(); return out

    def _political_actions(
        self,
        request: SimpleCountryPolicyRequest,
        state: PlayalongOwnerState,
        at: date,
        candidates: Sequence[Mapping[str, Any]],
    ) -> tuple[CheckpointReplanAction, ...]:
        out: list[CheckpointReplanAction] = []
        active_laws = set(map(str, dict(state.strategic_continuation.get("active_laws", {}) or {}).values()))
        active_advisors = set(map(str, state.strategic_continuation.get("active_advisors", ()) or ()))
        for i, raw in enumerate(candidates):
            typ = str(raw.get("action_type", "")).strip().lower()
            item = str(raw.get("id", "")).strip()
            if typ not in {"law", "advisor", "decision"} or not item:
                raise CheckpointConditionedReplanError(
                    f"political_candidates[{i}] requires action_type law/advisor/decision and id"
                )
            if (typ == "law" and item in active_laws) or (typ == "advisor" and item in active_advisors):
                continue
            payload = {"action_type": typ, "id": item}
            if "allow_unknown_availability" in raw:
                payload["allow_unknown_availability"] = bool(raw["allow_unknown_availability"])
            action = CampaignAction(
                f"checkpoint-political-{i}-{typ}-{item}", at, "political_action", payload,
                provenance="checkpoint_conditioned_replan",
            )
            try:
                result = self.coordinator._strategic_run(
                    request, at, at, state.strategic_country, state.strategic_continuation,
                    (action,), end_phase="start_of_day",
                )
            except Exception:
                # Fail closed: a candidate the authoritative Strategic owner rejects
                # is not a current legal action.
                continue
            events = tuple(result.get("political_events", ()) or ())
            event = events[-1] if events else {}
            out.append(CheckpointReplanAction(
                "political", f"political:{typ}:{item}",
                {
                    "action_type": typ,
                    "id": item,
                    "effective_cost": event.get("effective_cost"),
                    "pp_after": event.get("pp_after"),
                },
                str(raw.get("source", "StrategicTransitionEngine source catalog")),
                "candidate accepted by authoritative StrategicTransitionEngine at checkpoint date",
            ))
        return tuple(out)

    def generate(
        self,
        request: SimpleCountryPolicyRequest,
        owner_state: PlayalongOwnerState | Mapping[str, Any],
        *,
        max_focus_choices: int | None = None,
        max_research_choices_per_slot: int = 3,
        research_assignment_mode: str = "legacy_per_slot",
        pending_unassigned_military_factories: int = 0,
        allow_pending_mil_defer: bool = False,
        allow_existing_mil_reassignment: bool = False,
        max_existing_mil_reassignment_choices: int = 4096,
        finished_production_models: Sequence[Any] = (),
        stream_finished_production_models: bool = False,
        political_candidates: Sequence[Mapping[str, Any]] = (),
    ) -> CheckpointConditionedActionUniverse:
        state = owner_state if isinstance(owner_state, PlayalongOwnerState) else PlayalongOwnerState.from_mapping(owner_state)
        if state.country_tag != request.country_tag:
            raise CheckpointConditionedReplanError("checkpoint country does not match request country")
        at = parse_date(state.checkpoint_date)
        if not request.start_date <= at <= request.end_date:
            raise CheckpointConditionedReplanError("checkpoint date lies outside request horizon")
        if not state.exact_replan_dependencies_complete:
            raise PlayalongOwnerCheckpointError(
                "checkpoint lacks v0.2 exact-replan dependencies (force baseline and captured construction state)"
            )
        if isinstance(max_research_choices_per_slot, bool) or max_research_choices_per_slot < 1:
            raise CheckpointConditionedReplanError("max_research_choices_per_slot must be positive")
        if research_assignment_mode not in RESEARCH_ASSIGNMENT_MODES:
            raise CheckpointConditionedReplanError(
                "research_assignment_mode must be 'legacy_per_slot' or 'bounded_schedules'"
            )
        if isinstance(pending_unassigned_military_factories, bool) or pending_unassigned_military_factories < 0:
            raise CheckpointConditionedReplanError("pending_unassigned_military_factories must be nonnegative")
        if type(allow_pending_mil_defer) is not bool:
            raise CheckpointConditionedReplanError("allow_pending_mil_defer must be boolean")
        if type(allow_existing_mil_reassignment) is not bool:
            raise CheckpointConditionedReplanError("allow_existing_mil_reassignment must be boolean")
        if type(stream_finished_production_models) is not bool:
            raise CheckpointConditionedReplanError("stream_finished_production_models must be boolean")
        if (isinstance(max_existing_mil_reassignment_choices, bool)
                or max_existing_mil_reassignment_choices < 1):
            raise CheckpointConditionedReplanError("max_existing_mil_reassignment_choices must be positive")

        phase_request = self._phase_request(request, at)
        phase_payload = phase_request.to_dict()
        country = self._cached(
            "combined_country",
            {
                "stage": "combined_country",
                "cache_contract": CHECKPOINT_PREPARATION_CACHE_VERSION,
                "request": phase_payload,
                "at": at.isoformat(),
                "strategic_country": dict(state.strategic_country),
                "research_continuation": state.research_continuation,
            },
            lambda: self._combined_country(phase_request, state, at),
        )
        axis_status: dict[str, str] = {}

        active_focus = state.strategic_continuation.get("active_focus")
        if active_focus:
            focus_actions: tuple[CheckpointReplanAction, ...] = ()
            axis_status["focus"] = "ACTIVE_FOCUS_CONTINUES; NO FOCUS DECISION AT THIS CHECKPOINT"
        else:
            cap = max_focus_choices or request.bounds.max_focus_choices
            def _focus_factory() -> tuple[CheckpointReplanAction, ...]:
                rows = self.coordinator._focus_choices(
                    phase_request, country, state.strategic_continuation, at, max_choices=cap
                )
                return tuple(CheckpointReplanAction(
                    "focus", f"focus:{x.focus_id}",
                    {"focus_id": x.focus_id, "start_date": x.start_date, "completion_date": x.completion_date,
                     "cost": x.cost, "days": x.days},
                    x.source, x.legality,
                ) for x in rows)
            focus_actions = self._cached(
                "focus",
                {
                    "stage": "focus", "cache_contract": CHECKPOINT_PREPARATION_CACHE_VERSION,
                    "request": phase_payload, "at": at.isoformat(), "country": country,
                    "strategic_continuation": dict(state.strategic_continuation), "max_choices": cap,
                },
                _focus_factory,
            )
            axis_status["focus"] = "SOURCE-LEGAL CURRENT FOCUS MENU REGENERATED"

        def _research_factory() -> tuple[CheckpointReplanAction, ...]:
            research_rows = self.coordinator._research_generator(phase_request).generate(
                country, at_date=at, continuation=state.research_continuation
            )
            by_slot: dict[int, list[Any]] = {}
            for row in research_rows:
                by_slot.setdefault(int(row.slot), []).append(row)
            kept_research: list[CheckpointReplanAction] = []
            if research_assignment_mode == "bounded_schedules" and by_slot:
                # Reuse the established country-policy schedule pattern: build a
                # bounded sequence of complete, distinct-technology assignments for
                # all currently free slots.  This avoids impossible duplicate-tech
                # Cartesian rows without asserting that slot permutations are
                # mechanically symmetric.  ``max_research_choices_per_slot`` acts as
                # the number of bounded complete schedules in this opt-in mode.
                slots = sorted(by_slot)
                canonical_rows = by_slot[slots[0]]
                tech_order = [str(row.technology_id) for row in canonical_rows]
                by_slot_tech = {
                    slot: {str(row.technology_id): row for row in rows}
                    for slot, rows in by_slot.items()
                }
                # A bounded action universe is allowed to leave Research slots idle.
                # If fewer source-legal technologies are present in the declared
                # candidate pool than there are free slots, assign the distinct
                # technologies we can prove and preserve the remaining slots as
                # explicit idle continuation.  This is HOI4-legal and avoids
                # mistaking a deliberately narrow menu for an impossible state.
                assign_count = min(len(slots), len(tech_order))
                schedule_count = 0
                for offset in range(max_research_choices_per_slot):
                    selected = tech_order[offset:offset + assign_count]
                    if len(selected) < assign_count:
                        break
                    assigned_slots = slots[:assign_count]
                    if any(tech not in by_slot_tech[slot] for slot, tech in zip(assigned_slots, selected)):
                        continue
                    schedule_id = f"checkpoint-research-schedule-{offset}"
                    idle_slots = slots[assign_count:]
                    for slot, tech in zip(assigned_slots, selected):
                        row = by_slot_tech[slot][tech]
                        payload = row.task_payload(not_before=at)
                        payload["_checkpoint_research_schedule_id"] = schedule_id
                        payload["_checkpoint_research_schedule_free_slots"] = list(slots)
                        payload["_checkpoint_research_schedule_idle_slots"] = list(idle_slots)
                        kept_research.append(CheckpointReplanAction(
                            "research", row.generator_id, payload, row.source,
                            "source prerequisite/year legality proven; member of bounded distinct-technology checkpoint schedule; undeclared remainder may stay idle",
                        ))
                    schedule_count += 1
                if schedule_count == 0:
                    raise CheckpointConditionedReplanError(
                        "bounded Research schedule generation found no legal distinct-technology assignment from the declared candidate pool"
                    )
            else:
                for slot in sorted(by_slot):
                    for row in by_slot[slot][:max_research_choices_per_slot]:
                        kept_research.append(CheckpointReplanAction(
                            "research", row.generator_id,
                            row.task_payload(not_before=at), row.source,
                            "source prerequisite/year legality proven for currently free slot",
                        ))
            return tuple(kept_research)
        research_actions = self._cached(
            "research",
            {
                "stage": "research", "cache_contract": CHECKPOINT_PREPARATION_CACHE_VERSION,
                "request": phase_payload, "at": at.isoformat(), "country": country,
                "research_continuation": state.research_continuation,
                "max_choices_per_slot": max_research_choices_per_slot,
                "assignment_mode": research_assignment_mode,
            },
            _research_factory,
        )
        axis_status["research"] = (
            "CURRENT FREE-SLOT SOURCE RESEARCH MENU REGENERATED AS BOUNDED COMPLETE DISTINCT-TECHNOLOGY SCHEDULES"
            if research_assignment_mode == "bounded_schedules" else
            "CURRENT FREE-SLOT SOURCE RESEARCH MENU REGENERATED"
        )

        if state.current_construction is None:  # defensive; completeness check normally prevents this
            construction_actions = ()
            axis_status["construction"] = "UNRESOLVED: CONSTRUCTION STATE WAS NOT CAPTURED"
        elif dict(state.current_construction):
            construction_actions = ()
            axis_status["construction"] = "ACTIVE REPRESENTED CONSTRUCTION CONTINUES; NO NEW ORDER NOW"
        else:
            def _construction_factory() -> tuple[CheckpointReplanAction, ...]:
                try:
                    rows = self.coordinator.country_engine._construction_options(phase_request, state.sites)
                except Exception:
                    rows = ()
                return tuple(CheckpointReplanAction.from_axis_option(x) for x in rows)
            construction_actions = self._cached(
                "construction",
                {
                    "stage": "construction", "cache_contract": CHECKPOINT_PREPARATION_CACHE_VERSION,
                    "request": phase_payload, "sites": list(state.sites),
                },
                _construction_factory,
            )
            axis_status["construction"] = "SOURCE-LEGAL CURRENT CONSTRUCTION MENU REGENERATED"

        production_action_space = None
        if pending_unassigned_military_factories > 0:
            if finished_production_models and stream_finished_production_models:
                from .finished_model_allocations import FinishedModelAllocationSpace
                for model in finished_production_models:
                    model.validate_country(country)
                production_action_space = FinishedModelAllocationSpace(state, finished_production_models)
                production_actions = ()
                axis_status["production"] = (
                    "EXACT STREAMED COHORT ALLOCATION OVER EVERY DECLARED FINISHED MODEL; "
                    "NO FLAT ACTION ARRAY; NEW LINES ONLY; NO MODEL SWITCH"
                )
            else:
                def _production_factory() -> tuple[CheckpointReplanAction, ...]:
                    if finished_production_models:
                        from .finished_model_allocations import FinishedModelAllocationSpace
                        for model in finished_production_models:
                            model.validate_country(country)
                        space = FinishedModelAllocationSpace(state, finished_production_models)
                        if space.count > phase_request.bounds.max_policies:
                            raise CheckpointConditionedReplanError('finished model choices exceed declared portfolio bound; use streaming space')
                        rows = tuple(space.options())
                    elif pending_unassigned_military_factories > 1 or "unused_mil_observation" in state.production:
                        from .pending_mil_allocations import joint_mil_options, source_ground_mil_options
                        rows = source_ground_mil_options(self.coordinator.country_engine, phase_request, country)
                        rows = joint_mil_options(state, rows, max_joint_choices=phase_request.bounds.max_policies)
                    else:
                        rows = self.coordinator.country_engine._production_options(
                            phase_request, country, pending_unassigned_military_factories
                        )
                    if allow_pending_mil_defer:
                        from .deferred_mil_history import defer_option
                        rows = (*rows, defer_option(state))
                    return tuple(CheckpointReplanAction.from_axis_option(x) for x in rows)
                # _production_options currently consumes the phase request, unlocked
                # technology set and the newly available MIL count.  Deliberately do not
                # key on unrelated stockpile/line-history state.
                production_actions = self._cached(
                    "production",
                    {
                        "stage": "production", "cache_contract": CHECKPOINT_PREPARATION_CACHE_VERSION,
                        "request": phase_payload,
                        "technologies": sorted(map(str, country.get("technologies", ()) or ())),
                        "pending_unassigned_military_factories": pending_unassigned_military_factories,
                        **({"complete_owner_state": state.to_dict()} if pending_unassigned_military_factories > 1 or "unused_mil_observation" in state.production or allow_pending_mil_defer else {}),
                        **({"allow_pending_mil_defer": True} if allow_pending_mil_defer else {}),
                        **({"finished_production_models": [x.to_dict() for x in finished_production_models],
                            "complete_owner_state": state.to_dict()} if finished_production_models else {}),
                    },
                    _production_factory,
                )
                axis_status["production"] = "SOURCE-UNLOCKED MENU FOR EXPLICITLY PENDING NEW MILITARY FACTORY ALLOCATION"
        elif allow_existing_mil_reassignment:
            def _reassignment_factory() -> tuple[CheckpointReplanAction, ...]:
                from .existing_mil_reassignments import existing_mil_reassignment_options
                rows = existing_mil_reassignment_options(
                    state, max_choices=max_existing_mil_reassignment_choices
                )
                return tuple(CheckpointReplanAction.from_axis_option(x) for x in rows)
            production_actions = self._cached(
                "production",
                {
                    "stage": "production_existing_mil_reassignment",
                    "cache_contract": CHECKPOINT_PREPARATION_CACHE_VERSION,
                    "complete_owner_state": state.to_dict(),
                    "max_existing_mil_reassignment_choices": max_existing_mil_reassignment_choices,
                },
                _reassignment_factory,
            )
            axis_status["production"] = (
                "EXACT OWNER-BOUND COMPLETE EXISTING-MIL LINE-COUNT MENU INSIDE EXPLICIT BOUND; "
                "INCLUDES NO-CHANGE; NO MODEL SWITCH"
            )
        else:
            production_actions = ()
            axis_status["production"] = "NO EXPLICIT PENDING NEW MILITARY FACTORY; EXISTING-LINE REASSIGNMENT REMAINS OUTSIDE BOUNDARY"

        if allow_pending_mil_defer:
            axis_status["production"] += "; EXACT COMMITTED UNUSED-MIL DEFER ENABLED"

        if political_candidates:
            political_actions = self._cached(
                "political",
                {
                    "stage": "political", "cache_contract": CHECKPOINT_PREPARATION_CACHE_VERSION,
                    "request": phase_payload, "at": at.isoformat(),
                    "strategic_country": dict(state.strategic_country),
                    "strategic_continuation": dict(state.strategic_continuation),
                    "candidates": [dict(x) for x in political_candidates],
                },
                lambda: self._political_actions(phase_request, state, at, tuple(political_candidates)),
            )
        else:
            political_actions = ()
        axis_status["political"] = (
            "SUPPLIED BOUNDED CANDIDATES VALIDATED EXACTLY BY STRATEGIC OWNER"
            if political_candidates else
            "NO POLITICAL CANDIDATE ALLOWLIST SUPPLIED; AUTONOMOUS ADVISOR/DECISION DISCOVERY REMAINS NEXT WORK"
        )

        return CheckpointConditionedActionUniverse(
            country_tag=state.country_tag,
            checkpoint_date=state.checkpoint_date,
            owner_state_fingerprint=state.fingerprint,
            request_fingerprint=_request_fingerprint(phase_request),
            focus_actions=focus_actions,
            research_actions=research_actions,
            construction_actions=construction_actions,
            production_actions=production_actions,
            political_actions=political_actions,
            axis_status=axis_status,
            boundary=(CHECKPOINT_REASSIGNMENT_BOUNDARY
                      if allow_existing_mil_reassignment else CHECKPOINT_REPLAN_BOUNDARY),
            production_action_space=production_action_space,
        )


__all__ = [
    "CHECKPOINT_REPLAN_SCHEMA", "CHECKPOINT_REPLAN_VERSION", "CHECKPOINT_REPLAN_STATUS",
    "CHECKPOINT_PREPARATION_CACHE_VERSION", "CHECKPOINT_PREPARATION_CACHE_STATUS",
    "RESEARCH_ASSIGNMENT_MODES",
    "CHECKPOINT_REPLAN_BOUNDARY", "CHECKPOINT_REASSIGNMENT_BOUNDARY", "CheckpointConditionedReplanError",
    "CheckpointReplanAction", "CheckpointConditionedActionUniverse",
    "CheckpointConditionedActionGenerator",
]
