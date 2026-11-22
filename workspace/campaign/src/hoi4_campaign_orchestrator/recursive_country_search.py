

from __future__ import annotations

"""Exact recursive dated branch search over unified-country continuation nodes.

v0.56 extends the v0.55 one-node suffix search to a second dated construction
choice.  The common January->April prefix is still built once.  Each first-level
construction child is advanced only from the April node until *that child's*
construction completes, producing a new exact serializable branch node.  Every
second-level legal construction choice is then advanced from its own node to a
common horizon and compared without pruning any first-level child prematurely.

This module owns only orchestration, exact state identity, branching, and Pareto
presentation.  Strategic, Research, Macro, construction, and Force arithmetic
remain owned by their existing subsystems.
"""

from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import date, timedelta
from hashlib import sha256
from typing import Any, Iterable, Mapping, Sequence

from .country_policy import CountryPolicyObjective, SimpleCountryPolicyRequest
from .fieldability import StartingForceBaseline
from .force_ledger import ContinuousForceLedger, ForceLedgerContinuation, ManpowerPolicyChange, equipment_flows_from_macro_history
from .model import CampaignAction, canonical_json, parse_date
from .rolling_country_continuation import _active_research_tasks
from .rolling_country_coordinator import _sha, unified_focus_token
from .unified_country_search import (
    ExactUnifiedCountryBranchSearchEngine,
    UnifiedCountryBranchCandidate,
    UnifiedCountryBranchError,
    UnifiedCountryBranchNode,
)


RECURSIVE_COUNTRY_BRANCH_SCHEMA = 1
RECURSIVE_COUNTRY_BRANCH_VERSION = "0.1.0"
RECURSIVE_COUNTRY_BRANCH_STATUS = "EXACT_RECURSIVE_DATED_UNIFIED_COUNTRY_BRANCH_SEARCH"
RECURSIVE_COUNTRY_BRANCH_BOUNDARY = (
    "ONE_SHARED_PREFIX; ALL FIRST CONSTRUCTION CHILDREN RETAINED TO THEIR OWN NEXT EXACT DATED NODE; "
    "ALL DECLARED SECOND CONSTRUCTION CHILDREN EVALUATED TO ONE COMMON HORIZON; NO INTERMEDIATE ENDPOINT "
    "PARETO PRUNING; LATER FOCUS/RESEARCH CHOICES REMAIN DETERMINISTIC; PRODUCTION ALLOCATION IS UNCHANGED"
)


class RecursiveCountryBranchError(UnifiedCountryBranchError):
    pass


def _node_future_payload(node: UnifiedCountryBranchNode) -> dict[str, Any]:
    """Future-relevant node state only; excludes path/audit history."""
    out = {
        "country_tag": node.country_tag,
        "request_fingerprint": node.request_fingerprint,
        "universe_fingerprint": node.universe_fingerprint,
        "baseline_fingerprint": node.baseline_fingerprint,
        "event_date": node.event_date,
        "decision_date": node.decision_date,
        "decision_kind": node.decision_kind,
        "decision_menu": list(node.decision_menu),
        "decision_options": [deepcopy(dict(x)) for x in node.decision_options],
        "strategic_country": deepcopy(dict(node.strategic_country)),
        "strategic_continuation": deepcopy(dict(node.strategic_continuation)),
        "research_continuation": None if node.research_continuation is None else deepcopy(dict(node.research_continuation)),
        "research_tasks": [deepcopy(dict(x)) for x in node.research_tasks],
        "macro_continuation": None if node.macro_continuation is None else deepcopy(dict(node.macro_continuation)),
        "force_continuation": deepcopy(dict(node.force_continuation)),
        "sites": [deepcopy(dict(x)) for x in node.sites],
        "production": deepcopy(dict(node.production)),
        # These histories drive deterministic future IDs/tokens in the current engine.
        # Retain them in the equivalence payload until those counters are separately
        # represented, so an exact merge can never change subsequent identities.
        "focus_history": list(node.focus_history),
        "declared_research_tasks": [deepcopy(dict(x)) for x in node.declared_research_tasks],
        "declared_construction": [deepcopy(dict(x)) for x in node.declared_construction],
    }
    if node.operational_air_owner is not None:
        out["operational_air_owner"] = deepcopy(dict(node.operational_air_owner))
    return out


def unified_branch_node_future_state_sha256(node: UnifiedCountryBranchNode) -> str:
    return sha256(canonical_json(_node_future_payload(node)).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class RecursiveConstructionNode:
    first_choice_id: str
    node: UnifiedCountryBranchNode

    @property
    def future_state_sha256(self) -> str:
        return unified_branch_node_future_state_sha256(self.node)

    @property
    def fingerprint(self) -> str:
        return "recursiveconstructionnode-" + sha256(
            canonical_json(self.to_dict(include_fingerprint=False)).encode()
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "first_choice_id": self.first_choice_id,
            "node": self.node.to_dict(),
            "future_state_sha256": self.future_state_sha256,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class RecursiveCountryLeafCandidate:
    choice_path: tuple[str, str]
    decision_dates: tuple[str, str]
    first_node_fingerprint: str
    second_node_fingerprint: str
    leaf: UnifiedCountryBranchCandidate

    @property
    def path_id(self) -> str:
        return "construction-path:" + "__then__".join(self.choice_path)

    @property
    def metric_map(self) -> dict[str, float]:
        return self.leaf.metric_map

    @property
    def future_state_sha256(self) -> str:
        return self.leaf.future_state_sha256

    @property
    def fingerprint(self) -> str:
        return "recursivebranchcandidate-" + sha256(
            canonical_json(self.to_dict(include_fingerprint=False)).encode()
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "path_id": self.path_id,
            "choice_path": list(self.choice_path),
            "decision_dates": list(self.decision_dates),
            "first_node_fingerprint": self.first_node_fingerprint,
            "second_node_fingerprint": self.second_node_fingerprint,
            "leaf": self.leaf.to_dict(),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class RecursiveCountryBranchAudit:
    depth: int
    shared_prefix_builds: int
    first_level_branch_count: int
    second_level_node_count: int
    second_level_transition_evaluations: int
    leaf_evaluations: int
    declared_leaf_count: int
    exact_second_node_future_state_count: int
    exact_second_node_groups: tuple[tuple[str, tuple[str, ...]], ...]
    exact_leaf_future_state_count: int
    exact_leaf_groups: tuple[tuple[str, tuple[str, ...]], ...]
    serialized_second_nodes_roundtrip_equal: bool
    premature_endpoint_pruning: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "depth": self.depth,
            "shared_prefix_builds": self.shared_prefix_builds,
            "first_level_branch_count": self.first_level_branch_count,
            "second_level_node_count": self.second_level_node_count,
            "second_level_transition_evaluations": self.second_level_transition_evaluations,
            "leaf_evaluations": self.leaf_evaluations,
            "declared_leaf_count": self.declared_leaf_count,
            "exact_second_node_future_state_count": self.exact_second_node_future_state_count,
            "exact_second_node_groups": {k: list(v) for k, v in self.exact_second_node_groups},
            "exact_leaf_future_state_count": self.exact_leaf_future_state_count,
            "exact_leaf_groups": {k: list(v) for k, v in self.exact_leaf_groups},
            "serialized_second_nodes_roundtrip_equal": self.serialized_second_nodes_roundtrip_equal,
            "premature_endpoint_pruning": self.premature_endpoint_pruning,
        }


@dataclass(frozen=True, slots=True)
class RecursiveCountryBranchSearchResult:
    request_fingerprint: str
    root_node: UnifiedCountryBranchNode
    second_nodes: tuple[RecursiveConstructionNode, ...]
    leaves: tuple[RecursiveCountryLeafCandidate, ...]
    frontier: tuple[RecursiveCountryLeafCandidate, ...]
    audit: RecursiveCountryBranchAudit
    status: str = RECURSIVE_COUNTRY_BRANCH_STATUS

    @property
    def recommended_path(self) -> tuple[str, str] | None:
        return self.frontier[0].choice_path if len(self.frontier) == 1 else None

    @property
    def fingerprint(self) -> str:
        return "recursivebranchsearch-" + sha256(
            canonical_json(self.to_dict(include_fingerprint=False)).encode()
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "request_fingerprint": self.request_fingerprint,
            "root_node": self.root_node.to_dict(),
            "second_nodes": [x.to_dict() for x in self.second_nodes],
            "leaves": [x.to_dict() for x in self.leaves],
            "frontier": [x.to_dict() for x in self.frontier],
            "recommended_path": None if self.recommended_path is None else list(self.recommended_path),
            "audit": self.audit.to_dict(),
            "status": self.status,
            "boundary": RECURSIVE_COUNTRY_BRANCH_BOUNDARY,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


def _dominates_recursive(
    a: RecursiveCountryLeafCandidate,
    b: RecursiveCountryLeafCandidate,
    objectives: Sequence[CountryPolicyObjective],
) -> bool:
    ma = a.metric_map
    mb = b.metric_map
    strict = False
    for obj in objectives:
        av = ma[obj.objective_id]
        bv = mb[obj.objective_id]
        if obj.sense == "maximize":
            if av < bv:
                return False
            strict = strict or av > bv
        else:
            if av > bv:
                return False
            strict = strict or av < bv
    return strict


def exact_recursive_branch_pareto(
    rows: Iterable[RecursiveCountryLeafCandidate],
    objectives: Sequence[CountryPolicyObjective],
) -> tuple[RecursiveCountryLeafCandidate, ...]:
    candidates = tuple(rows)
    survivors = [
        x for x in candidates
        if not any(y.path_id != x.path_id and _dominates_recursive(y, x, objectives) for y in candidates)
    ]
    return tuple(sorted(survivors, key=lambda x: x.path_id))


class ExactRecursiveCountryBranchSearchEngine(ExactUnifiedCountryBranchSearchEngine):
    """Two-depth exact construction branching over unified dated country state."""

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self.second_node_transitions = 0
        self.recursive_leaf_evaluations = 0

    def advance_construction_choice_to_next_node(
        self,
        request: SimpleCountryPolicyRequest,
        node: UnifiedCountryBranchNode,
        choice_id: str,
        *,
        max_focus_choices: int = 5,
        max_research_choices_per_slot: int = 3,
        max_construction_choices: int = 3,
        political_actions: Sequence[CampaignAction] = (),
        manpower_policy_changes: Sequence[ManpowerPolicyChange | Mapping[str, Any]] = (),
    ) -> UnifiedCountryBranchNode:
        """Apply one construction choice and stop at that build's completion decision.

        Focus and Research decisions that occur before the construction completes are
        still advanced on the same exact calendar, using the current deterministic
        first-choice policy.  The next construction is *not* selected here.
        """
        self._validate_node(request, node)
        if node.decision_kind != "construction":
            raise RecursiveCountryBranchError("recursive construction transition requires a construction node")
        self.second_node_transitions += 1

        baseline = self._baseline_from_node(node)
        force_engine = ContinuousForceLedger.from_compact(self.shared.compact)
        force_state = ForceLedgerContinuation.from_mapping(node.force_continuation)
        strategic_country = deepcopy(dict(node.strategic_country))
        strategic_cont = deepcopy(dict(node.strategic_continuation))
        research_cont = None if node.research_continuation is None else deepcopy(dict(node.research_continuation))
        research_tasks = [deepcopy(dict(x)) for x in node.research_tasks]
        declared_research = [deepcopy(dict(x)) for x in node.declared_research_tasks]
        macro_cont = None if node.macro_continuation is None else deepcopy(dict(node.macro_continuation))
        sites = tuple(deepcopy(dict(x)) for x in node.sites)
        production = deepcopy(dict(node.production))
        focus_history = list(node.focus_history)
        declared_construction = [deepcopy(dict(x)) for x in node.declared_construction]
        batches = [deepcopy(dict(x)) for x in node.prefix_batches]
        research_generator = self.coordinator._research_generator(request)
        pending_actions = sorted(tuple(political_actions), key=lambda a: (a.date, a.action_id))
        pending_policies = sorted(
            tuple(x if isinstance(x, ManpowerPolicyChange) else ManpowerPolicyChange(**dict(x)) for x in manpower_policy_changes),
            key=lambda x: (parse_date(x.date), x.conscription_law),
        )

        def take_actions(start: date, through: date) -> tuple[CampaignAction, ...]:
            rows = tuple(x for x in pending_actions if start <= x.date <= through)
            if rows:
                used = {id(x) for x in rows}
                pending_actions[:] = [x for x in pending_actions if id(x) not in used]
            return rows

        def take_policies(start: date, through: date) -> tuple[ManpowerPolicyChange, ...]:
            rows = tuple(x for x in pending_policies if start <= parse_date(x.date) <= through)
            if rows:
                used = {id(x) for x in rows}
                pending_policies[:] = [x for x in pending_policies if id(x) not in used]
            return rows

        selected = self._construction_option_for_node(request, node, choice_id)
        current_construction = deepcopy(dict(selected.payload))
        current_construction["order_id"] = (
            f"unified-construction-{len(declared_construction)+1:02d}-"
            f"{current_construction['building_id']}-state{int(current_construction['state_id'])}"
        )
        cursor = parse_date(node.decision_date)
        current_construction["start_date"] = cursor.isoformat()
        declared_construction.append(deepcopy(current_construction))
        batches.append({
            "event_date": node.event_date,
            "decision_date": node.decision_date,
            "phase": "decision",
            "event_kinds": ["construction"],
            "construction_menu": list(node.decision_menu),
            "selected_construction": choice_id,
        })

        def current_country(at: date) -> dict[str, Any]:
            return self.coordinator._combined_country(request, strategic_country, research_cont, at)

        def advance_research(start: date, through: date, country: Mapping[str, Any]) -> dict[str, Any]:
            return self.shared.research_dynamic(
                [(start, deepcopy(dict(country)))],
                self.cross._research_payload(through, research_tasks),
                research_cont,
            )

        def advance_macro(start: date, through: date, country: Mapping[str, Any]) -> dict[str, Any]:
            ratio = self.cross._consumer_goods_ratio(country)
            return self.shared.macro_dynamic(
                [(start, deepcopy(dict(country)))],
                self.cross._macro_payload(start, through, ratio, (current_construction,), production),
                macro_cont,
                (),
            )

        for batch_index in range(1, 96):
            cc = current_country(cursor)
            active_focus = strategic_cont.get("active_focus")
            focus_date = parse_date(active_focus["completion_date"]) if active_focus else None
            try:
                research_prediction, research_date = self.cross._advance_research_to_next_completion(
                    request, cc, research_tasks, research_cont, cursor,
                )
            except Exception:
                research_prediction = None
                research_date = None
            try:
                macro_prediction, construction_date = self.cross._advance_macro_to_completion(
                    request, cc, current_construction, production, macro_cont, cursor,
                )
            except Exception as exc:
                raise RecursiveCountryBranchError("chosen recursive construction never reaches a represented completion") from exc

            dates = [x for x in (focus_date, research_date, construction_date) if x is not None]
            if not dates:
                raise RecursiveCountryBranchError("recursive transition has no represented next boundary")
            earliest = min(dates)

            if focus_date is not None and focus_date == earliest:
                through = focus_date - timedelta(days=1)
                if through >= cursor:
                    seg_country = current_country(cursor)
                    sr = self.coordinator._strategic_run(
                        request, cursor, through, strategic_country, strategic_cont, take_actions(cursor, through), end_phase="end_of_day",
                    )
                    strategic_cont = deepcopy(dict(sr["continuation_state"]))
                    strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
                    rr = advance_research(cursor, through, seg_country)
                    research_cont = deepcopy(dict(rr.get("continuation_state", {}) or {}))
                    mr = advance_macro(cursor, through, seg_country)
                    macro_cont = deepcopy(dict(mr.get("continuation_state", {}) or {}))
                    force_state = force_engine.advance(
                        force_state,
                        baseline=baseline,
                        end_date=through,
                        equipment_flows=equipment_flows_from_macro_history(mr.get("history", ()) or ()),
                        demand_events=(),
                        policy_changes=take_policies(cursor, through),
                    )
                cursor = focus_date
                sr = self.coordinator._strategic_run(
                    request, cursor, cursor, strategic_country, strategic_cont, take_actions(cursor, cursor), end_phase="start_of_day",
                )
                strategic_cont = deepcopy(dict(sr["continuation_state"]))
                strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
                combined = current_country(cursor)
                choices = self.coordinator._focus_choices(
                    request, combined, strategic_cont, cursor, max_choices=max_focus_choices,
                )
                selected_focus = self._select_focus_choice(request, choices, focus_history, cursor)
                if selected_focus is not None:
                    sr = self.coordinator._start_focus(
                        request,
                        cursor,
                        strategic_country,
                        strategic_cont,
                        selected_focus,
                        unified_focus_token(tuple(focus_history)),
                    )
                    strategic_cont = deepcopy(dict(sr["continuation_state"]))
                    strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
                    focus_history.append(selected_focus.focus_id)
                batches.append({
                    "event_date": cursor.isoformat(),
                    "phase": "start_of_day",
                    "event_kinds": ["focus"],
                    "focus_menu": [x.focus_id for x in choices],
                    "selected_focus": None if selected_focus is None else selected_focus.focus_id,
                })
                continue

            event_date = earliest
            seg_country = current_country(cursor)
            sr = self.coordinator._strategic_run(
                request, cursor, event_date, strategic_country, strategic_cont, take_actions(cursor, event_date), end_phase="end_of_day",
            )
            strategic_cont = deepcopy(dict(sr["continuation_state"]))
            strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
            rr = (
                deepcopy(dict(research_prediction))
                if research_date == event_date and research_prediction is not None
                else advance_research(cursor, event_date, seg_country)
            )
            research_cont = deepcopy(dict(rr.get("continuation_state", {}) or {}))
            mr = (
                deepcopy(dict(macro_prediction))
                if construction_date == event_date and macro_prediction is not None
                else advance_macro(cursor, event_date, seg_country)
            )
            macro_cont = deepcopy(dict(mr.get("continuation_state", {}) or {}))
            force_state = force_engine.advance(
                force_state,
                baseline=baseline,
                end_date=event_date,
                equipment_flows=equipment_flows_from_macro_history(mr.get("history", ()) or ()),
                demand_events=(),
                policy_changes=take_policies(cursor, event_date),
            )
            decision_date = event_date + timedelta(days=1)

            research_menu: dict[str, list[str]] = {}
            selected_research: dict[str, str] = {}
            if research_date == event_date:
                combined = current_country(decision_date)
                generated = research_generator.generate(
                    combined, at_date=decision_date, continuation=research_cont,
                )
                by_slot: dict[int, list[Any]] = {}
                for row in generated:
                    by_slot.setdefault(int(row.slot), []).append(row)
                active_slots = {int(k) for k in dict(research_cont.get("active_tasks", {}) or {})}
                picked: set[str] = set()
                new_tasks: list[dict[str, Any]] = []
                for slot in range(int(combined.get("research_slots", 0) or 0)):
                    if slot in active_slots:
                        continue
                    choices = tuple(
                        x for x in by_slot.get(slot, ()) if x.technology_id not in picked
                    )[:max_research_choices_per_slot]
                    research_menu[str(slot)] = [x.technology_id for x in choices]
                    if choices:
                        pick = choices[0]
                        picked.add(pick.technology_id)
                        selected_research[str(slot)] = pick.technology_id
                        task = pick.task_payload(not_before=decision_date)
                        new_tasks.append(task)
                        declared_research.append(deepcopy(task))
                research_tasks = [
                    *map(deepcopy, _active_research_tasks(research_cont)),
                    *map(deepcopy, new_tasks),
                ]

            if construction_date == event_date:
                sites = self.country_engine._updated_sites(sites, current_construction, macro_cont)
                production = self._production_after_completed_construction(
                    request, production, macro_cont or {}, current_construction, decision_date,
                )
                production_adjustment = None
                if isinstance(production, Mapping) and "production_bundle_schema" in production:
                    audit_rows = production.get("allocation_audit", ()) or ()
                    if audit_rows:
                        production_adjustment = deepcopy(dict(audit_rows[-1]))
                options = tuple(
                    self.country_engine._construction_options(
                        replace(request, start_date=decision_date), sites,
                    )[:max_construction_choices]
                )
                if not options:
                    raise RecursiveCountryBranchError("recursive construction completion produced no next build choices")
                batch_row = {
                    "event_date": event_date.isoformat(),
                    "decision_date": decision_date.isoformat(),
                    "phase": "end_of_day",
                    "event_kinds": [
                        *( ["research"] if research_date == event_date else [] ),
                        "construction",
                    ],
                    "research_menus": research_menu,
                    "selected_research": selected_research,
                    "construction_menu": [x.option_id for x in options],
                    "selected_construction": None,
                }
                if production_adjustment is not None:
                    batch_row["production_adjustment"] = production_adjustment
                batches.append(batch_row)
                operational_air_owner = None
                if node.operational_air_owner is not None:
                    from .operational_air_readiness import advance_operational_air_owner
                    operational_air_owner = advance_operational_air_owner(
                        node.operational_air_owner, decision_date
                    )
                next_node = UnifiedCountryBranchNode(
                    country_tag=node.country_tag,
                    request_fingerprint=node.request_fingerprint,
                    universe_fingerprint=node.universe_fingerprint,
                    baseline_fingerprint=node.baseline_fingerprint,
                    event_date=event_date.isoformat(),
                    decision_date=decision_date.isoformat(),
                    decision_kind="construction",
                    decision_menu=tuple(x.option_id for x in options),
                    decision_options=tuple(x.to_dict() for x in options),
                    baseline_payload=deepcopy(dict(node.baseline_payload)),
                    strategic_country=deepcopy(strategic_country),
                    strategic_continuation=deepcopy(strategic_cont),
                    research_continuation=deepcopy(research_cont),
                    research_tasks=tuple(deepcopy(x) for x in research_tasks),
                    macro_continuation=deepcopy(macro_cont),
                    force_continuation=force_state.to_dict(),
                    sites=tuple(deepcopy(x) for x in sites),
                    production=deepcopy(production),
                    focus_history=tuple(focus_history),
                    declared_research_tasks=tuple(deepcopy(x) for x in declared_research),
                    declared_construction=tuple(deepcopy(x) for x in declared_construction),
                    prefix_batches=tuple(deepcopy(x) for x in batches),
                    operational_air_owner=operational_air_owner,
                )
                # The node must survive canonical serialization before it becomes a search boundary.
                clone = UnifiedCountryBranchNode.from_dict(next_node.to_dict())
                if canonical_json(clone.to_dict()) != canonical_json(next_node.to_dict()):
                    raise RecursiveCountryBranchError("recursive construction node did not round-trip exactly")
                return next_node

            batches.append({
                "event_date": event_date.isoformat(),
                "decision_date": decision_date.isoformat(),
                "phase": "end_of_day",
                "event_kinds": ["research"] if research_date == event_date else [],
                "research_menus": research_menu,
                "selected_research": selected_research,
            })
            cursor = decision_date

        raise RecursiveCountryBranchError("recursive transition exceeded event-batch limit")

    @staticmethod
    def _request_fingerprint_from_root(root: UnifiedCountryBranchNode) -> str:
        return root.request_fingerprint

    def search_two_construction_decisions(
        self,
        request: SimpleCountryPolicyRequest,
        *,
        end_date: str | date = "1937-01-01",
        max_choices: int = 3,
        max_focus_choices: int = 5,
        max_research_choices_per_slot: int = 3,
    ) -> RecursiveCountryBranchSearchResult:
        """Exhaust every declared two-construction path; prune only at the common horizon."""
        start_prefix = self.prefix_builds
        start_transitions = self.second_node_transitions
        start_suffix = self.suffix_evaluations

        root = self.build_first_construction_node(
            request,
            max_focus_choices=max_focus_choices,
            max_construction_choices=max_choices,
        )
        if root.decision_kind != "construction":
            raise RecursiveCountryBranchError("recursive root is not a construction decision")

        second_nodes: list[RecursiveConstructionNode] = []
        node_roundtrip = True
        for first_choice in root.decision_menu:
            node = self.advance_construction_choice_to_next_node(
                request,
                root,
                first_choice,
                max_focus_choices=max_focus_choices,
                max_research_choices_per_slot=max_research_choices_per_slot,
                max_construction_choices=max_choices,
            )
            clone = UnifiedCountryBranchNode.from_dict(node.to_dict())
            node_roundtrip = node_roundtrip and canonical_json(clone.to_dict()) == canonical_json(node.to_dict())
            second_nodes.append(RecursiveConstructionNode(first_choice, node))

        # No first-level branch is discarded based on its intermediate endpoint metrics.
        leaves: list[RecursiveCountryLeafCandidate] = []
        for wrapped in second_nodes:
            for second_choice in wrapped.node.decision_menu:
                leaf = self.evaluate_construction_suffix(
                    request,
                    wrapped.node,
                    second_choice,
                    end_date=end_date,
                    max_focus_choices=max_focus_choices,
                    max_research_choices_per_slot=max_research_choices_per_slot,
                )
                self.recursive_leaf_evaluations += 1
                leaves.append(RecursiveCountryLeafCandidate(
                    choice_path=(wrapped.first_choice_id, second_choice),
                    decision_dates=(root.decision_date, wrapped.node.decision_date),
                    first_node_fingerprint=root.fingerprint,
                    second_node_fingerprint=wrapped.node.fingerprint,
                    leaf=leaf,
                ))

        frontier = exact_recursive_branch_pareto(leaves, request.objectives)

        node_groups_raw: dict[str, list[str]] = {}
        for wrapped in second_nodes:
            node_groups_raw.setdefault(wrapped.future_state_sha256, []).append(wrapped.first_choice_id)
        node_groups = tuple(sorted((k, tuple(sorted(v))) for k, v in node_groups_raw.items()))

        leaf_groups_raw: dict[str, list[str]] = {}
        for leaf in leaves:
            leaf_groups_raw.setdefault(leaf.future_state_sha256, []).append(leaf.path_id)
        leaf_groups = tuple(sorted((k, tuple(sorted(v))) for k, v in leaf_groups_raw.items()))

        declared_leaf_count = sum(len(x.node.decision_menu) for x in second_nodes)
        if declared_leaf_count != len(leaves):
            raise RecursiveCountryBranchError("recursive search did not evaluate every declared second-level child")
        if self.prefix_builds - start_prefix != 1:
            raise RecursiveCountryBranchError("recursive production search must build the common prefix exactly once")
        if self.second_node_transitions - start_transitions != len(root.decision_menu):
            raise RecursiveCountryBranchError("recursive search did not advance every first-level child exactly once")
        if self.suffix_evaluations - start_suffix != len(leaves):
            raise RecursiveCountryBranchError("recursive search suffix-evaluation count mismatch")
        if not node_roundtrip:
            raise RecursiveCountryBranchError("one or more recursive second-level nodes failed serialization round-trip")

        audit = RecursiveCountryBranchAudit(
            depth=2,
            shared_prefix_builds=1,
            first_level_branch_count=len(root.decision_menu),
            second_level_node_count=len(second_nodes),
            second_level_transition_evaluations=len(second_nodes),
            leaf_evaluations=len(leaves),
            declared_leaf_count=declared_leaf_count,
            exact_second_node_future_state_count=len(node_groups_raw),
            exact_second_node_groups=node_groups,
            exact_leaf_future_state_count=len(leaf_groups_raw),
            exact_leaf_groups=leaf_groups,
            serialized_second_nodes_roundtrip_equal=True,
            premature_endpoint_pruning=False,
        )
        return RecursiveCountryBranchSearchResult(
            request_fingerprint=self._request_fingerprint_from_root(root),
            root_node=root,
            second_nodes=tuple(sorted(second_nodes, key=lambda x: x.first_choice_id)),
            leaves=tuple(sorted(leaves, key=lambda x: x.path_id)),
            frontier=frontier,
            audit=audit,
        )


__all__ = [
    "RECURSIVE_COUNTRY_BRANCH_SCHEMA",
    "RECURSIVE_COUNTRY_BRANCH_VERSION",
    "RECURSIVE_COUNTRY_BRANCH_STATUS",
    "RECURSIVE_COUNTRY_BRANCH_BOUNDARY",
    "RecursiveCountryBranchError",
    "RecursiveConstructionNode",
    "RecursiveCountryLeafCandidate",
    "RecursiveCountryBranchAudit",
    "RecursiveCountryBranchSearchResult",
    "unified_branch_node_future_state_sha256",
    "exact_recursive_branch_pareto",
    "ExactRecursiveCountryBranchSearchEngine",
]
