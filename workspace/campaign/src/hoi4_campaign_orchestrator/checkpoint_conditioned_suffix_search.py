from __future__ import annotations

"""Exact bounded suffix search from a self-contained live checkpoint.

v0.1 composes the v0.70 checkpoint-conditioned *current action universe* with the
existing exact ``UnifiedCountryBranchNode`` suffix executor.  It deliberately does
not implement a second Strategic/Research/Macro/Force calendar.

At an idle represented construction boundary it enumerates the Cartesian product of:
- one currently legal focus when the focus slot is idle;
- one currently legal technology for every currently free research slot;
- one currently legal construction order;
- zero or one caller-bounded political action validated by Strategic.

Each portfolio is applied only through existing owner APIs, translated into a normal
``UnifiedCountryBranchNode``, and then advanced to one common horizon by
``ExactUnifiedCountryBranchSearchEngine.evaluate_construction_suffix``.

v0.72 extends the root portfolio with the already-validated exact one-new-MIL
production allocation owner and exact continuation of an already-active represented
construction order.  Later construction completions are intentionally delegated to
v0.73's recursive checkpoint replanner rather than silently choosing all future player
decisions inside one monolithic suffix.
"""

from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import date
from hashlib import sha256
from itertools import product
from typing import Any, Iterable, Mapping, Sequence

from .checkpoint_conditioned_replan import (
    CheckpointConditionedActionUniverse,
    CheckpointReplanAction,
    RESEARCH_ASSIGNMENT_MODES,
)
from .country_policy import CountryPolicyAxisOption, CountryPolicyObjective, SimpleCountryPolicyRequest
from .model import CampaignAction, canonical_json, parse_date
from .playalong_owner_checkpoint import PlayalongOwnerState, PlayalongOwnerCheckpointError
from .rolling_country_policy import RollingFocusStep
from .production_choice_country_search import (
    IncrementalMilProductionChoice,
    ProductionChoiceCountrySearchError,
    allocate_pending_mil_to_node,
)
from .unified_country_search import (
    ExactUnifiedCountryBranchSearchEngine,
    UnifiedCountryBranchCandidate,
    UnifiedCountryBranchNode,
    _request_fingerprint,
)

CHECKPOINT_SUFFIX_SEARCH_SCHEMA = 1
CHECKPOINT_SUFFIX_SEARCH_VERSION = "0.2.0"
CHECKPOINT_SUFFIX_SEARCH_STATUS = "EXACT_BOUNDED_CHECKPOINT_CONDITIONED_MULTI_AXIS_SUFFIX_SEARCH"
CHECKPOINT_SUFFIX_SEARCH_BOUNDARY = (
    "EXACT CARTESIAN SEARCH WITHIN THE REGENERATED CURRENT FOCUS/RESEARCH/CONSTRUCTION/PRODUCTION/POLITICAL MENUS; "
    "ONE IMMEDIATE TECHNOLOGY IS CHOSEN FOR EACH FREE RESEARCH SLOT; ZERO OR ONE POLITICAL ACTION IS CHOSEN; "
    "AN ACTIVE CAPTURED CONSTRUCTION MAY CONTINUE WITHOUT RESETTING ITS ORDER ID/START DATE/PROGRESS; "
    "EXACTLY ONE EXPLICITLY PENDING NEW MIL MAY BE ALLOCATED THROUGH THE EXISTING V0.58 PRODUCTION OWNER; "
    "ALL POST-ROOT CHRONOLOGY IS DELEGATED TO THE EXISTING UNIFIED COUNTRY SUFFIX OWNER"
)


class CheckpointConditionedSuffixSearchError(ValueError):
    pass


def _hash_id(prefix: str, payload: Any) -> str:
    return prefix + sha256(canonical_json(payload).encode()).hexdigest()[:24]


@dataclass(frozen=True, slots=True)
class CheckpointSuffixPortfolio:
    focus_action: CheckpointReplanAction | None
    research_actions: tuple[CheckpointReplanAction, ...]
    construction_action: CheckpointReplanAction
    production_action: CheckpointReplanAction | None
    political_action: CheckpointReplanAction | None
    force_action: CheckpointReplanAction | None = None
    template_edit_action: CheckpointReplanAction | None = None
    operational_air_action: CheckpointReplanAction | None = None
    _portfolio_id_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    @property
    def portfolio_id(self) -> str:
        cached = self._portfolio_id_cache
        if cached is None:
            cached = _hash_id("checkpointportfolio-", self.to_dict(include_id=False))
            object.__setattr__(self, "_portfolio_id_cache", cached)
        return cached

    def to_dict(self, *, include_id: bool = True) -> dict[str, Any]:
        out = {
            "focus_action": None if self.focus_action is None else self.focus_action.to_dict(),
            "research_actions": [x.to_dict() for x in self.research_actions],
            "construction_action": self.construction_action.to_dict(),
            "production_action": None if self.production_action is None else self.production_action.to_dict(),
            "political_action": None if self.political_action is None else self.political_action.to_dict(),
        }
        # Keep all v0.81 and earlier portfolio identities byte-for-byte stable.
        if self.force_action is not None:
            out["force_action"] = self.force_action.to_dict()
        if self.template_edit_action is not None:
            out["template_edit_action"] = self.template_edit_action.to_dict()
        if self.operational_air_action is not None:
            out["operational_air_action"] = self.operational_air_action.to_dict()
        if include_id:
            out["portfolio_id"] = self.portfolio_id
        return out


@dataclass(frozen=True, slots=True)
class CheckpointSuffixCandidate:
    portfolio: CheckpointSuffixPortfolio
    branch_node_fingerprint: str
    leaf: UnifiedCountryBranchCandidate

    @property
    def path_id(self) -> str:
        return self.portfolio.portfolio_id

    @property
    def metric_map(self) -> dict[str, float]:
        return self.leaf.metric_map

    @property
    def future_state_sha256(self) -> str:
        return self.leaf.future_state_sha256

    @property
    def fingerprint(self) -> str:
        return _hash_id("checkpointsuffixcandidate-", self.to_dict(include_fingerprint=False))

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "path_id": self.path_id,
            "portfolio": self.portfolio.to_dict(),
            "branch_node_fingerprint": self.branch_node_fingerprint,
            "leaf": self.leaf.to_dict(),
            "metrics": dict(self.leaf.metrics),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class CheckpointSuffixSearchAudit:
    portfolio_count: int
    suffix_evaluations: int
    exact_future_state_count: int
    exact_merge_groups: tuple[tuple[str, tuple[str, ...]], ...]
    all_nodes_roundtrip: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "portfolio_count": self.portfolio_count,
            "suffix_evaluations": self.suffix_evaluations,
            "exact_future_state_count": self.exact_future_state_count,
            "exact_merge_groups": {k: list(v) for k, v in self.exact_merge_groups},
            "all_nodes_roundtrip": self.all_nodes_roundtrip,
        }


@dataclass(frozen=True, slots=True)
class CheckpointSuffixSearchResult:
    checkpoint_date: str
    action_universe_fingerprint: str
    candidates: tuple[CheckpointSuffixCandidate, ...]
    frontier: tuple[CheckpointSuffixCandidate, ...]
    audit: CheckpointSuffixSearchAudit
    schema_version: int = CHECKPOINT_SUFFIX_SEARCH_SCHEMA
    version: str = CHECKPOINT_SUFFIX_SEARCH_VERSION
    status: str = CHECKPOINT_SUFFIX_SEARCH_STATUS
    boundary: str = CHECKPOINT_SUFFIX_SEARCH_BOUNDARY

    @property
    def fingerprint(self) -> str:
        return _hash_id("checkpointsuffixsearch-", self.to_dict(include_fingerprint=False))

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version,
            "version": self.version,
            "status": self.status,
            "boundary": self.boundary,
            "checkpoint_date": self.checkpoint_date,
            "action_universe_fingerprint": self.action_universe_fingerprint,
            "candidates": [x.to_dict() for x in self.candidates],
            "frontier": [x.to_dict() for x in self.frontier],
            "audit": self.audit.to_dict(),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


def _dominates(a: CheckpointSuffixCandidate, b: CheckpointSuffixCandidate,
               objectives: Sequence[CountryPolicyObjective]) -> bool:
    ma = a.metric_map; mb = b.metric_map
    strict = False
    for obj in objectives:
        av = ma[obj.objective_id]; bv = mb[obj.objective_id]
        if obj.sense == "maximize":
            if av < bv:
                return False
            strict = strict or av > bv
        else:
            if av > bv:
                return False
            strict = strict or av < bv
    return strict


def exact_checkpoint_suffix_pareto(rows: Iterable[CheckpointSuffixCandidate],
                                   objectives: Sequence[CountryPolicyObjective]) -> tuple[CheckpointSuffixCandidate, ...]:
    rows = tuple(rows)
    survivors = [x for x in rows if not any(y.path_id != x.path_id and _dominates(y, x, objectives) for y in rows)]
    return tuple(sorted(survivors, key=lambda x: x.path_id))


class CheckpointConditionedSuffixSearchEngine:
    """Search bounded current-date portfolios, then resume the existing exact suffix."""

    def __init__(self, coordinator: Any, suffix_engine: Any | None = None):
        self.coordinator = coordinator
        self.suffix_engine = suffix_engine or ExactUnifiedCountryBranchSearchEngine(coordinator)

    @staticmethod
    def _research_groups(actions: Sequence[CheckpointReplanAction]) -> tuple[tuple[CheckpointReplanAction, ...], ...]:
        by_slot: dict[int, list[CheckpointReplanAction]] = {}
        for action in actions:
            try:
                slot = int(action.payload["slot"])
            except Exception as exc:
                raise CheckpointConditionedSuffixSearchError("research action lacks integer slot") from exc
            by_slot.setdefault(slot, []).append(action)
        return tuple(tuple(sorted(rows, key=lambda x: x.option_id)) for _, rows in sorted(by_slot.items()))

    @staticmethod
    def _active_construction_action(state: PlayalongOwnerState) -> CheckpointReplanAction | None:
        if state.current_construction is None or not dict(state.current_construction):
            return None
        payload = deepcopy(dict(state.current_construction))
        order_id = str(payload.get("order_id", "")).strip()
        if not order_id:
            raise CheckpointConditionedSuffixSearchError(
                "active captured construction lacks order_id required for exact continuation"
            )
        payload["_checkpoint_continue_existing"] = True
        return CheckpointReplanAction(
            "construction",
            f"construction:continue:{order_id}",
            payload,
            "captured PlayalongOwnerState.current_construction",
            "exact continuation of already-active represented construction; no new order is selected",
        )

    @staticmethod
    def _production_choice(action: CheckpointReplanAction) -> IncrementalMilProductionChoice:
        option = CountryPolicyAxisOption(
            axis=action.axis, option_id=action.option_id, payload=deepcopy(dict(action.payload)),
            source=action.source, legality=action.legality,
        )
        try:
            return IncrementalMilProductionChoice.from_axis_option(option)
        except ProductionChoiceCountrySearchError as exc:
            raise CheckpointConditionedSuffixSearchError(str(exc)) from exc

    def enumerate_portfolios(
        self,
        universe: CheckpointConditionedActionUniverse,
        *,
        owner_state: PlayalongOwnerState | None = None,
        max_portfolios: int = 4096,
        include_political_noop: bool = True,
        research_assignment_mode: str = "legacy_per_slot",
    ) -> tuple[CheckpointSuffixPortfolio, ...]:
        if isinstance(max_portfolios, bool) or max_portfolios < 1:
            raise CheckpointConditionedSuffixSearchError("max_portfolios must be positive")
        if research_assignment_mode not in RESEARCH_ASSIGNMENT_MODES:
            raise CheckpointConditionedSuffixSearchError(
                "research_assignment_mode must be 'legacy_per_slot' or 'bounded_schedules'"
            )
        construction_choices = tuple(universe.construction_actions)
        if not construction_choices and owner_state is not None:
            active = self._active_construction_action(owner_state)
            if active is not None:
                construction_choices = (active,)
        if not construction_choices:
            raise CheckpointConditionedSuffixSearchError(
                "checkpoint suffix search requires either a current construction menu or an exact captured active construction"
            )
        production_choices: tuple[CheckpointReplanAction | None, ...] = (
            tuple(universe.production_actions) if universe.production_actions else (None,)
        )

        focus_choices: tuple[CheckpointReplanAction | None, ...] = (
            tuple(universe.focus_actions) if universe.focus_actions else (None,)
        )
        research_groups = self._research_groups(universe.research_actions)
        if research_groups:
            if research_assignment_mode == "bounded_schedules":
                by_schedule: dict[str, list[CheckpointReplanAction]] = {}
                for group in research_groups:
                    for action in group:
                        schedule_id = str(action.payload.get("_checkpoint_research_schedule_id", "")).strip()
                        if not schedule_id:
                            raise CheckpointConditionedSuffixSearchError(
                                "bounded-schedule Research action lacks schedule identity"
                            )
                        by_schedule.setdefault(schedule_id, []).append(action)
                research_choices_list: list[tuple[CheckpointReplanAction, ...]] = []
                for schedule_id, actions in sorted(by_schedule.items()):
                    ordered = tuple(sorted(actions, key=lambda x: int(x.payload["slot"])))
                    slots = tuple(int(x.payload["slot"]) for x in ordered)
                    techs = tuple(str(x.payload.get("technology_id", "")) for x in ordered)
                    if len(slots) != len(set(slots)):
                        raise CheckpointConditionedSuffixSearchError(
                            f"Research schedule {schedule_id} assigns a Research slot more than once"
                        )
                    declared_free = {
                        tuple(int(v) for v in action.payload.get("_checkpoint_research_schedule_free_slots", ()))
                        for action in ordered
                        if action.payload.get("_checkpoint_research_schedule_free_slots") is not None
                        and "_checkpoint_research_schedule_free_slots" in action.payload
                    }
                    declared_idle = {
                        tuple(int(v) for v in action.payload.get("_checkpoint_research_schedule_idle_slots", ()))
                        for action in ordered
                        if action.payload.get("_checkpoint_research_schedule_idle_slots") is not None
                        and "_checkpoint_research_schedule_idle_slots" in action.payload
                    }
                    if len(declared_free) > 1 or len(declared_idle) > 1:
                        raise CheckpointConditionedSuffixSearchError(
                            f"Research schedule {schedule_id} has inconsistent free/idle slot metadata"
                        )
                    if declared_free:
                        free_slots = next(iter(declared_free))
                        idle_slots = next(iter(declared_idle), ())
                        if tuple(sorted((*slots, *idle_slots))) != tuple(sorted(free_slots)):
                            raise CheckpointConditionedSuffixSearchError(
                                f"Research schedule {schedule_id} does not account for every declared free slot as assigned or idle"
                            )
                    if len(techs) != len(set(techs)):
                        raise CheckpointConditionedSuffixSearchError(
                            f"Research schedule {schedule_id} contains duplicate technology assignments"
                        )
                    research_choices_list.append(ordered)
                research_choices = tuple(research_choices_list)
            else:
                # A technology can only occupy one Research slot at a time.  The action
                # generator correctly exposes per-slot legal menus, but their Cartesian
                # product must remove cross-slot duplicate-tech assignments.
                research_choices = tuple(
                    combo for combo in product(*research_groups)
                    if len({str(x.payload.get("technology_id", "")) for x in combo}) == len(combo)
                )
            if not research_choices:
                raise CheckpointConditionedSuffixSearchError(
                    "bounded Research menu contains no legal complete distinct-technology assignment; "
                    "widen or use bounded_schedules rather than returning an empty exact search"
                )
        else:
            research_choices = ((),)
        political_choices: tuple[CheckpointReplanAction | None, ...]
        if include_political_noop:
            political_choices = (None, *tuple(universe.political_actions))
        else:
            political_choices = tuple(universe.political_actions) or (None,)

        expected = (len(focus_choices) * len(research_choices) * len(construction_choices)
                    * len(production_choices) * len(political_choices))
        if expected > max_portfolios:
            raise CheckpointConditionedSuffixSearchError(
                f"exact root portfolio universe has {expected} combinations, above max_portfolios={max_portfolios}; "
                "raise the explicit bound or narrow regenerated menus"
            )

        rows = [
            CheckpointSuffixPortfolio(focus, tuple(research), construction, production, political)
            for focus in focus_choices
            for research in research_choices
            for construction in construction_choices
            for production in production_choices
            for political in political_choices
        ]
        return tuple(sorted(rows, key=lambda x: x.portfolio_id))

    def _node_for_portfolio(
        self,
        request: SimpleCountryPolicyRequest,
        state: PlayalongOwnerState,
        universe: CheckpointConditionedActionUniverse,
        portfolio: CheckpointSuffixPortfolio,
    ) -> UnifiedCountryBranchNode:
        if not state.exact_replan_dependencies_complete:
            raise PlayalongOwnerCheckpointError("checkpoint lacks exact-replan dependencies")
        if state.current_construction is None:
            raise CheckpointConditionedSuffixSearchError("portfolio node requires captured construction state")
        continuing = bool(portfolio.construction_action.payload.get("_checkpoint_continue_existing", False))
        if dict(state.current_construction) and not continuing:
            raise CheckpointConditionedSuffixSearchError(
                "active construction checkpoint must use its exact continuation action"
            )
        if not dict(state.current_construction) and continuing:
            raise CheckpointConditionedSuffixSearchError(
                "idle construction checkpoint cannot use an active-construction continuation action"
            )
        if state.force_baseline_payload is None:
            raise PlayalongOwnerCheckpointError("checkpoint lacks force baseline payload")

        at = parse_date(state.checkpoint_date)
        # Air formation reserves shared aircraft stock and service manpower before
        # any pending land formations reach Force on the first dated advance.
        if portfolio.operational_air_action is not None:
            from .operational_air_readiness import apply_operational_air_to_owner_state
            state = apply_operational_air_to_owner_state(state, portfolio.operational_air_action)
        if portfolio.template_edit_action is not None:
            from .army_experience_templates import apply_template_edit_to_owner_state
            state = apply_template_edit_to_owner_state(state, portfolio.template_edit_action)
        if portfolio.force_action is not None and state.pending_training_orders:
            raise CheckpointConditionedSuffixSearchError(
                "cannot select a new force action while prior training orders await Force-owner submission"
            )
        pending_training_orders = tuple(
            deepcopy(dict(x)) for x in state.pending_training_orders
        )
        if portfolio.force_action is not None:
            if portfolio.force_action.axis != "force":
                raise CheckpointConditionedSuffixSearchError("force action uses the wrong axis")
            payload = portfolio.force_action.payload
            if payload.get("force_training_portfolio_schema") != 1:
                raise CheckpointConditionedSuffixSearchError("unsupported force training portfolio schema")
            if state.template_availability_owner is not None:
                from .army_experience_templates import TemplateAvailabilityOwnerState
                available = TemplateAvailabilityOwnerState.from_mapping(
                    state.template_availability_owner
                ).fingerprint_set
                for selection in payload.get("selections", ()) or ():
                    if str(selection.get("template_fingerprint", "")) not in available:
                        raise CheckpointConditionedSuffixSearchError(
                            "force action references a template absent from campaign availability"
                        )
            raw_orders = payload.get("training_orders", ())
            if isinstance(raw_orders, (str, bytes)) or not isinstance(raw_orders, Sequence):
                raise CheckpointConditionedSuffixSearchError("force action training_orders must be an array")
            pending_training_orders = tuple(deepcopy(dict(x)) for x in raw_orders)
        strategic_country = deepcopy(dict(state.strategic_country))
        strategic_cont = deepcopy(dict(state.strategic_continuation))
        focus_history = list(state.focus_history)

        if portfolio.political_action is not None:
            raw = portfolio.political_action.payload
            action = CampaignAction(
                f"checkpoint-suffix-{portfolio.portfolio_id}-political",
                at,
                "political_action",
                {"action_type": str(raw["action_type"]), "id": str(raw["id"])},
                provenance="checkpoint_conditioned_suffix_search",
            )
            sr = self.coordinator._strategic_run(
                request, at, at, strategic_country, strategic_cont, (action,), end_phase="start_of_day"
            )
            strategic_cont = deepcopy(dict(sr["continuation_state"]))
            strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))

        if portfolio.focus_action is not None:
            p = portfolio.focus_action.payload
            step = RollingFocusStep(
                str(p["focus_id"]),
                str(p.get("start_date", at.isoformat())),
                str(p["completion_date"]),
                float(p["cost"]),
                int(p["days"]),
                portfolio.focus_action.source,
                portfolio.focus_action.legality,
            )
            sr = self.coordinator._start_focus(
                request, at, strategic_country, strategic_cont, step, portfolio.portfolio_id[-10:]
            )
            strategic_cont = deepcopy(dict(sr["continuation_state"]))
            strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
            focus_history.append(step.focus_id)

        research_tasks = [deepcopy(dict(x)) for x in state.research_tasks]
        declared_research = [deepcopy(dict(x)) for x in state.declared_research_tasks]
        occupied = {int(x.get("slot")) for x in research_tasks if x.get("slot") is not None}
        occupied_techs = {str(x.get("technology_id")) for x in research_tasks if x.get("technology_id") is not None}
        for action in portfolio.research_actions:
            task = deepcopy(dict(action.payload))
            task.pop("_checkpoint_research_schedule_id", None)
            task.pop("_checkpoint_research_schedule_free_slots", None)
            task.pop("_checkpoint_research_schedule_idle_slots", None)
            slot = int(task["slot"])
            tech = str(task.get("technology_id", ""))
            if slot in occupied:
                raise CheckpointConditionedSuffixSearchError(f"portfolio assigns already occupied research slot {slot}")
            if not tech or tech in occupied_techs:
                raise CheckpointConditionedSuffixSearchError(
                    f"portfolio assigns duplicate or missing research technology {tech!r}"
                )
            occupied.add(slot)
            occupied_techs.add(tech)
            research_tasks.append(task)
            declared_research.append(deepcopy(task))

        baseline_payload = deepcopy(dict(state.force_baseline_payload))
        baseline_fp = str(baseline_payload.get("fingerprint", ""))
        if not baseline_fp:
            raise PlayalongOwnerCheckpointError("force baseline payload has no fingerprint")
        macro_cont = None if state.macro_continuation is None else deepcopy(dict(state.macro_continuation))
        event_date = at
        if macro_cont is not None and macro_cont.get("as_of_date") is not None:
            event_date = parse_date(macro_cont["as_of_date"])

        c = portfolio.construction_action
        option = c.to_dict()
        root_audit = {
            "event_date": at.isoformat(),
            "phase": "start_of_day",
            "event_kinds": [
                *( ["political"] if portfolio.political_action is not None else [] ),
                *( ["focus"] if portfolio.focus_action is not None else [] ),
                *( ["research"] if portfolio.research_actions else [] ),
                *( ["production"] if portfolio.production_action is not None else [] ),
                *( ["template_edit"] if portfolio.template_edit_action is not None else [] ),
                *( ["operational_air"] if portfolio.operational_air_action is not None else [] ),
                *( ["force"] if portfolio.force_action is not None else [] ),
                "construction",
            ],
            "checkpoint_portfolio_id": portfolio.portfolio_id,
        }
        node = UnifiedCountryBranchNode(
            country_tag=state.country_tag,
            request_fingerprint=_request_fingerprint(request),
            universe_fingerprint=universe.fingerprint,
            baseline_fingerprint=baseline_fp,
            event_date=event_date.isoformat(),
            decision_date=at.isoformat(),
            decision_kind="construction",
            decision_menu=(c.option_id,),
            decision_options=(option,),
            baseline_payload=baseline_payload,
            strategic_country=strategic_country,
            strategic_continuation=strategic_cont,
            research_continuation=None if state.research_continuation is None else deepcopy(dict(state.research_continuation)),
            research_tasks=tuple(research_tasks),
            macro_continuation=macro_cont,
            force_continuation=deepcopy(dict(state.force_continuation)),
            sites=tuple(deepcopy(dict(x)) for x in state.sites),
            production=deepcopy(dict(state.production)),
            focus_history=tuple(focus_history),
            declared_research_tasks=tuple(declared_research),
            declared_construction=tuple(deepcopy(dict(x)) for x in state.declared_construction),
            prefix_batches=(root_audit,),
            pending_training_orders=pending_training_orders,
            template_availability_owner=state.template_availability_owner,
            operational_air_owner=state.operational_air_owner,
        )
        if portfolio.production_action is not None:
            try:
                if portfolio.production_action.payload.get("finished_model_allocation_schema") is not None:
                    from .finished_model_allocations import allocate_finished_models
                    node = replace(node, production=allocate_finished_models(node.production,
                        node.macro_continuation, node.decision_date, portfolio.production_action))
                elif portfolio.production_action.payload.get("existing_mil_reassignment_schema") is not None:
                    from .existing_mil_reassignments import apply_existing_mils_to_node
                    node = apply_existing_mils_to_node(node, portfolio.production_action)
                elif portfolio.production_action.payload.get("defer_pending_mil_schema") is not None:
                    from .deferred_mil_history import defer_to_node
                    node = defer_to_node(node, portfolio.production_action)
                elif portfolio.production_action.payload.get("joint_pending_mil_schema") is not None:
                    from .pending_mil_allocations import allocate_joint_mils_to_node
                    node = allocate_joint_mils_to_node(node, portfolio.production_action)
                else:
                    node = allocate_pending_mil_to_node(node, self._production_choice(portfolio.production_action))
            except ProductionChoiceCountrySearchError as exc:
                raise CheckpointConditionedSuffixSearchError(str(exc)) from exc
        return node

    def search(
        self,
        request: SimpleCountryPolicyRequest,
        owner_state: PlayalongOwnerState | Mapping[str, Any],
        universe: CheckpointConditionedActionUniverse,
        *,
        end_date: str | date,
        max_portfolios: int = 4096,
        include_political_noop: bool = True,
        max_focus_choices: int = 5,
        max_research_choices_per_slot: int = 3,
        research_assignment_mode: str = "legacy_per_slot",
    ) -> CheckpointSuffixSearchResult:
        state = owner_state if isinstance(owner_state, PlayalongOwnerState) else PlayalongOwnerState.from_mapping(owner_state)
        if state.country_tag != request.country_tag or universe.country_tag != request.country_tag:
            raise CheckpointConditionedSuffixSearchError("country mismatch across request/checkpoint/action universe")
        if state.fingerprint != universe.owner_state_fingerprint:
            raise CheckpointConditionedSuffixSearchError("action universe does not belong to supplied owner state")
        if state.checkpoint_date != universe.checkpoint_date:
            raise CheckpointConditionedSuffixSearchError("action universe checkpoint date mismatch")
        horizon = parse_date(end_date)
        if horizon < parse_date(state.checkpoint_date) or horizon > request.end_date:
            raise CheckpointConditionedSuffixSearchError("suffix horizon lies outside checkpoint/request range")

        portfolios = self.enumerate_portfolios(
            universe, owner_state=state, max_portfolios=max_portfolios,
            include_political_noop=include_political_noop,
            research_assignment_mode=research_assignment_mode,
        )
        candidates: list[CheckpointSuffixCandidate] = []
        roundtrip = True
        for portfolio in portfolios:
            node = self._node_for_portfolio(request, state, universe, portfolio)
            clone = UnifiedCountryBranchNode.from_dict(node.to_dict())
            roundtrip = roundtrip and canonical_json(clone.to_dict()) == canonical_json(node.to_dict())
            leaf = self.suffix_engine.evaluate_construction_suffix(
                request,
                node,
                portfolio.construction_action.option_id,
                end_date=horizon,
                max_focus_choices=max_focus_choices,
                max_research_choices_per_slot=max_research_choices_per_slot,
            )
            candidates.append(CheckpointSuffixCandidate(portfolio, node.fingerprint, leaf))

        rows = tuple(sorted(candidates, key=lambda x: x.path_id))
        frontier = exact_checkpoint_suffix_pareto(rows, request.objectives)
        groups: dict[str, list[str]] = {}
        for row in rows:
            groups.setdefault(row.future_state_sha256, []).append(row.path_id)
        merge_groups = tuple(sorted((key, tuple(sorted(ids))) for key, ids in groups.items()))
        audit = CheckpointSuffixSearchAudit(
            portfolio_count=len(portfolios),
            suffix_evaluations=len(rows),
            exact_future_state_count=len(groups),
            exact_merge_groups=merge_groups,
            all_nodes_roundtrip=roundtrip,
        )
        if not roundtrip:
            raise CheckpointConditionedSuffixSearchError("one or more checkpoint branch nodes failed exact round-trip")
        return CheckpointSuffixSearchResult(
            checkpoint_date=state.checkpoint_date,
            action_universe_fingerprint=universe.fingerprint,
            candidates=rows,
            frontier=frontier,
            audit=audit,
        )


__all__ = [
    "CHECKPOINT_SUFFIX_SEARCH_SCHEMA", "CHECKPOINT_SUFFIX_SEARCH_VERSION",
    "CHECKPOINT_SUFFIX_SEARCH_STATUS", "CHECKPOINT_SUFFIX_SEARCH_BOUNDARY",
    "CheckpointConditionedSuffixSearchError", "CheckpointSuffixPortfolio",
    "CheckpointSuffixCandidate", "CheckpointSuffixSearchAudit", "CheckpointSuffixSearchResult",
    "exact_checkpoint_suffix_pareto", "CheckpointConditionedSuffixSearchEngine",
]
