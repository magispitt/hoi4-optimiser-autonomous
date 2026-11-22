

from __future__ import annotations

"""Exact branch-node and suffix-only search for the unified country calendar.

v0.55 turns one dated unified-country continuation into a first-class serializable
branch node.  The acceptance is deliberately narrow: it branches the first UK
construction decision after the shared Jan->Apr prefix and compares all declared
CIV/MIL/dockyard children to a common horizon.  Every child resumes from the exact
same serialized Strategic + Research + Macro/site + Force prefix state; no January
history is replayed inside the production search.

This is an execution/search layer only.  It does not reproduce Strategic, Research,
Macro, construction, or Force arithmetic.
"""

from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from hashlib import sha256
from typing import Any, Iterable, Mapping, Sequence

from .campaign_events import BoundedResearchChoiceGenerator
from .country_policy import (
    AutonomousSimpleCountryPolicyEngine,
    CountryPolicyAxisOption,
    CountryPolicyObjective,
    SimpleCountryPolicyRequest,
)
from .force_ledger import ContinuousForceLedger, ForceLedgerContinuation, equipment_flows_from_macro_history
from .fieldability import StartingForceBaseline
from .model import CampaignAction, canonical_json, parse_date
from .rolling_country_continuation import _active_research_tasks
from .rolling_country_coordinator import (
    UnifiedRollingCountryCoordinator,
    UnifiedRollingCountryError,
    unified_focus_token,
    _sha,
)
from .rolling_country_policy import RollingFocusStep


UNIFIED_COUNTRY_BRANCH_SCHEMA = 1
UNIFIED_COUNTRY_BRANCH_VERSION = "0.1.0"
UNIFIED_COUNTRY_BRANCH_STATUS = "EXACT_SERIALIZED_UNIFIED_COUNTRY_BRANCH_NODE_AND_SUFFIX_SEARCH"
UNIFIED_COUNTRY_BRANCH_BOUNDARY = (
    "ONE_SHARED_PREFIX_IS_SERIALIZED_ONCE; DECLARED LATER ACTIONS CLONE THE EXACT NODE AND ADVANCE "
    "ONLY THEIR SUFFIX; CURRENT ACCEPTANCE BRANCHES ONE CONSTRUCTION DECISION WHILE LATER FOCUS/RESEARCH "
    "SELECTION REMAINS DETERMINISTIC AND NO SECOND CONSTRUCTION IS STARTED"
)


class UnifiedCountryBranchError(UnifiedRollingCountryError):
    pass


def _request_fingerprint(request: SimpleCountryPolicyRequest) -> str:
    return "countryrequest-" + sha256(canonical_json(request.to_dict()).encode()).hexdigest()[:24]


def _baseline_fingerprint(baseline: Any) -> str:
    raw = baseline.to_dict()
    fp = raw.get("fingerprint")
    if not fp:
        raise UnifiedCountryBranchError("starting-force baseline has no fingerprint")
    return str(fp)


@dataclass(frozen=True, slots=True)
class UnifiedCountryBranchNode:
    country_tag: str
    request_fingerprint: str
    universe_fingerprint: str
    baseline_fingerprint: str
    event_date: str
    decision_date: str
    decision_kind: str
    decision_menu: tuple[str, ...]
    decision_options: tuple[Mapping[str, Any], ...]
    baseline_payload: Mapping[str, Any]
    strategic_country: Mapping[str, Any]
    strategic_continuation: Mapping[str, Any]
    research_continuation: Mapping[str, Any] | None
    research_tasks: tuple[Mapping[str, Any], ...]
    macro_continuation: Mapping[str, Any] | None
    force_continuation: Mapping[str, Any]
    sites: tuple[Mapping[str, Any], ...]
    production: Mapping[str, Any]
    focus_history: tuple[str, ...]
    declared_research_tasks: tuple[Mapping[str, Any], ...]
    declared_construction: tuple[Mapping[str, Any], ...]
    prefix_batches: tuple[Mapping[str, Any], ...]
    # Orders selected at this start-of-day decision boundary but not yet handed to
    # the Force owner.  The suffix consumes them exactly once on its first dated
    # Force advance.  Empty is omitted from serialization so every pre-v0.82 node
    # keeps its historical byte identity and fingerprint.
    pending_training_orders: tuple[Mapping[str, Any], ...] = ()
    # Optional v0.83 exact template inventory.  Absence keeps every predecessor
    # serialization and fingerprint unchanged.
    template_availability_owner: Mapping[str, Any] | None = None
    # Optional v0.84 operational air-wing/base owner.  Absence preserves every
    # predecessor serialization and fingerprint.
    operational_air_owner: Mapping[str, Any] | None = None
    schema_version: int = UNIFIED_COUNTRY_BRANCH_SCHEMA
    version: str = UNIFIED_COUNTRY_BRANCH_VERSION
    status: str = UNIFIED_COUNTRY_BRANCH_STATUS
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self):
        if self.country_tag != self.country_tag.upper() or len(self.country_tag) != 3:
            raise UnifiedCountryBranchError("branch node country tag must be canonical")
        if self.decision_kind not in {"focus", "research", "construction"}:
            raise UnifiedCountryBranchError("unsupported branch-node decision kind")
        if not self.decision_menu:
            raise UnifiedCountryBranchError("branch node requires a nonempty decision menu")
        event = parse_date(self.event_date); decision = parse_date(self.decision_date)
        if decision < event:
            raise UnifiedCountryBranchError("branch decision date precedes event date")
        force_next = parse_date(self.force_continuation.get("next_date"))
        macro_asof = parse_date(self.macro_continuation.get("as_of_date")) if self.macro_continuation else event
        if force_next != decision:
            raise UnifiedCountryBranchError("force continuation does not begin on branch decision date")
        if macro_asof != event:
            raise UnifiedCountryBranchError("macro continuation is not anchored to the branch event date")
        if self.research_continuation is not None:
            research_next = parse_date(self.research_continuation.get("next_date"))
            if research_next != decision:
                raise UnifiedCountryBranchError("research continuation does not begin on branch decision date")
        for i, raw in enumerate(self.pending_training_orders):
            if not isinstance(raw, Mapping):
                raise UnifiedCountryBranchError(f"pending_training_orders[{i}] must be an object")
            if parse_date(raw.get("start_date")) < decision:
                raise UnifiedCountryBranchError("pending training order starts before branch decision date")
        if self.template_availability_owner is not None:
            from .army_experience_templates import TemplateAvailabilityOwnerState
            TemplateAvailabilityOwnerState.from_mapping(self.template_availability_owner)
        if self.operational_air_owner is not None:
            from .operational_air_readiness import OperationalAirOwnerState
            air = OperationalAirOwnerState.from_mapping(self.operational_air_owner)
            if air.country_tag != self.country_tag or air.as_of_date != self.decision_date:
                raise UnifiedCountryBranchError(
                    "operational-air owner is not anchored to branch country/date"
                )

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = "unifiedbranchnode-" + sha256(
                canonical_json(self.to_dict(include_fingerprint=False)).encode()
            ).hexdigest()[:24]
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version,
            "version": self.version,
            "status": self.status,
            "country_tag": self.country_tag,
            "request_fingerprint": self.request_fingerprint,
            "universe_fingerprint": self.universe_fingerprint,
            "baseline_fingerprint": self.baseline_fingerprint,
            "event_date": self.event_date,
            "decision_date": self.decision_date,
            "decision_kind": self.decision_kind,
            "decision_menu": list(self.decision_menu),
            "decision_options": [deepcopy(dict(x)) for x in self.decision_options],
            "baseline_payload": deepcopy(dict(self.baseline_payload)),
            "strategic_country": deepcopy(dict(self.strategic_country)),
            "strategic_continuation": deepcopy(dict(self.strategic_continuation)),
            "research_continuation": None if self.research_continuation is None else deepcopy(dict(self.research_continuation)),
            "research_tasks": [deepcopy(dict(x)) for x in self.research_tasks],
            "macro_continuation": None if self.macro_continuation is None else deepcopy(dict(self.macro_continuation)),
            "force_continuation": deepcopy(dict(self.force_continuation)),
            "sites": [deepcopy(dict(x)) for x in self.sites],
            "production": deepcopy(dict(self.production)),
            "focus_history": list(self.focus_history),
            "declared_research_tasks": [deepcopy(dict(x)) for x in self.declared_research_tasks],
            "declared_construction": [deepcopy(dict(x)) for x in self.declared_construction],
            "prefix_batches": [deepcopy(dict(x)) for x in self.prefix_batches],
            "boundary": UNIFIED_COUNTRY_BRANCH_BOUNDARY,
        }
        if self.pending_training_orders:
            out["pending_training_orders"] = [deepcopy(dict(x)) for x in self.pending_training_orders]
        if self.template_availability_owner is not None:
            out["template_availability_owner"] = deepcopy(dict(self.template_availability_owner))
        if self.operational_air_owner is not None:
            out["operational_air_owner"] = deepcopy(dict(self.operational_air_owner))
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "UnifiedCountryBranchNode":
        if int(raw.get("schema_version", -1)) != UNIFIED_COUNTRY_BRANCH_SCHEMA:
            raise UnifiedCountryBranchError("unsupported branch-node schema")
        node = cls(
            country_tag=str(raw["country_tag"]),
            request_fingerprint=str(raw["request_fingerprint"]),
            universe_fingerprint=str(raw["universe_fingerprint"]),
            baseline_fingerprint=str(raw["baseline_fingerprint"]),
            event_date=parse_date(raw["event_date"]).isoformat(),
            decision_date=parse_date(raw["decision_date"]).isoformat(),
            decision_kind=str(raw["decision_kind"]),
            decision_menu=tuple(map(str, raw.get("decision_menu", ()) or ())),
            decision_options=tuple(deepcopy(dict(x)) for x in (raw.get("decision_options", ()) or ())),
            baseline_payload=deepcopy(dict(raw["baseline_payload"])),
            strategic_country=deepcopy(dict(raw["strategic_country"])),
            strategic_continuation=deepcopy(dict(raw["strategic_continuation"])),
            research_continuation=None if raw.get("research_continuation") is None else deepcopy(dict(raw["research_continuation"])),
            research_tasks=tuple(deepcopy(dict(x)) for x in (raw.get("research_tasks", ()) or ())),
            macro_continuation=None if raw.get("macro_continuation") is None else deepcopy(dict(raw["macro_continuation"])),
            force_continuation=deepcopy(dict(raw["force_continuation"])),
            sites=tuple(deepcopy(dict(x)) for x in (raw.get("sites", ()) or ())),
            production=deepcopy(dict(raw["production"])),
            focus_history=tuple(map(str, raw.get("focus_history", ()) or ())),
            declared_research_tasks=tuple(deepcopy(dict(x)) for x in (raw.get("declared_research_tasks", ()) or ())),
            declared_construction=tuple(deepcopy(dict(x)) for x in (raw.get("declared_construction", ()) or ())),
            prefix_batches=tuple(deepcopy(dict(x)) for x in (raw.get("prefix_batches", ()) or ())),
            pending_training_orders=tuple(
                deepcopy(dict(x)) for x in (raw.get("pending_training_orders", ()) or ())
            ),
            template_availability_owner=(
                None if raw.get("template_availability_owner") is None
                else deepcopy(dict(raw["template_availability_owner"]))
            ),
            operational_air_owner=(
                None if raw.get("operational_air_owner") is None
                else deepcopy(dict(raw["operational_air_owner"]))
            ),
            version=str(raw.get("version", UNIFIED_COUNTRY_BRANCH_VERSION)),
            status=str(raw.get("status", UNIFIED_COUNTRY_BRANCH_STATUS)),
        )
        claimed = raw.get("fingerprint")
        if claimed is not None and str(claimed) != node.fingerprint:
            raise UnifiedCountryBranchError("branch-node fingerprint mismatch")
        return node


@dataclass(frozen=True, slots=True)
class UnifiedCountryBranchCandidate:
    choice_id: str
    choice_payload: Mapping[str, Any]
    branch_node_fingerprint: str
    end_date: str
    metrics: tuple[tuple[str, float], ...]
    focus_history: tuple[str, ...]
    research_history: tuple[tuple[int, str, str], ...]
    construction_history: tuple[tuple[str, str, int, str], ...]
    strategic_continuation_sha256: str
    research_continuation_sha256: str
    macro_continuation_sha256: str
    force_continuation_sha256: str
    future_state_sha256: str
    suffix_batches: tuple[Mapping[str, Any], ...]
    terminal_owner_state_fingerprint: str | None = None
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    @property
    def metric_map(self) -> dict[str, float]:
        return dict(self.metrics)

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = "unifiedbranchcandidate-" + sha256(
                canonical_json(self.to_dict(include_fingerprint=False)).encode()
            ).hexdigest()[:24]
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "choice_id": self.choice_id,
            "choice_payload": deepcopy(dict(self.choice_payload)),
            "branch_node_fingerprint": self.branch_node_fingerprint,
            "end_date": self.end_date,
            "metrics": dict(self.metrics),
            "focus_history": list(self.focus_history),
            "research_history": [
                {"slot": s, "technology_id": t, "not_before": n}
                for s, t, n in self.research_history
            ],
            "construction_history": [
                {"order_id": o, "building_id": b, "state_id": sid, "start_date": st}
                for o, b, sid, st in self.construction_history
            ],
            "strategic_continuation_sha256": self.strategic_continuation_sha256,
            "research_continuation_sha256": self.research_continuation_sha256,
            "macro_continuation_sha256": self.macro_continuation_sha256,
            "force_continuation_sha256": self.force_continuation_sha256,
            "future_state_sha256": self.future_state_sha256,
            "suffix_batches": [deepcopy(dict(x)) for x in self.suffix_batches],
        }
        if self.terminal_owner_state_fingerprint is not None:
            out["terminal_owner_state_fingerprint"] = self.terminal_owner_state_fingerprint
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class UnifiedCountryBranchSearchAudit:
    branch_count: int
    shared_prefix_builds: int
    suffix_evaluations: int
    exact_future_state_count: int
    exact_merge_groups: tuple[tuple[str, tuple[str, ...]], ...]
    replay_reference_prefix_builds: int
    replay_reference_checked: bool
    replay_reference_equal: bool
    serialized_node_roundtrip_equal: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "branch_count": self.branch_count,
            "shared_prefix_builds": self.shared_prefix_builds,
            "suffix_evaluations": self.suffix_evaluations,
            "exact_future_state_count": self.exact_future_state_count,
            "exact_merge_groups": {k: list(v) for k, v in self.exact_merge_groups},
            "replay_reference_prefix_builds": self.replay_reference_prefix_builds,
            "replay_reference_checked": self.replay_reference_checked,
            "replay_reference_equal": self.replay_reference_equal,
            "serialized_node_roundtrip_equal": self.serialized_node_roundtrip_equal,
        }


@dataclass(frozen=True, slots=True)
class UnifiedCountryBranchSearchResult:
    request_fingerprint: str
    branch_node: UnifiedCountryBranchNode
    candidates: tuple[UnifiedCountryBranchCandidate, ...]
    frontier: tuple[UnifiedCountryBranchCandidate, ...]
    audit: UnifiedCountryBranchSearchAudit
    status: str = UNIFIED_COUNTRY_BRANCH_STATUS

    @property
    def recommended_choice_id(self) -> str | None:
        return self.frontier[0].choice_id if len(self.frontier) == 1 else None

    @property
    def fingerprint(self) -> str:
        return "unifiedbranchsearch-" + sha256(
            canonical_json(self.to_dict(include_fingerprint=False)).encode()
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "request_fingerprint": self.request_fingerprint,
            "branch_node": self.branch_node.to_dict(),
            "candidates": [x.to_dict() for x in self.candidates],
            "frontier": [x.to_dict() for x in self.frontier],
            "recommended_choice_id": self.recommended_choice_id,
            "audit": self.audit.to_dict(),
            "status": self.status,
            "boundary": UNIFIED_COUNTRY_BRANCH_BOUNDARY,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


def _dominates(a: UnifiedCountryBranchCandidate, b: UnifiedCountryBranchCandidate,
               objectives: Sequence[CountryPolicyObjective]) -> bool:
    ma = a.metric_map; mb = b.metric_map
    strict = False
    for obj in objectives:
        av = ma[obj.objective_id]; bv = mb[obj.objective_id]
        if obj.sense == "maximize":
            if av < bv: return False
            strict = strict or av > bv
        else:
            if av > bv: return False
            strict = strict or av < bv
    return strict


def exact_unified_branch_pareto(candidates: Iterable[UnifiedCountryBranchCandidate],
                                objectives: Sequence[CountryPolicyObjective]) -> tuple[UnifiedCountryBranchCandidate, ...]:
    rows = tuple(candidates)
    survivors = [x for x in rows if not any(y.choice_id != x.choice_id and _dominates(y, x, objectives) for y in rows)]
    return tuple(sorted(survivors, key=lambda x: x.choice_id))


def _materialize_suffix_construction(
    selected_payload: Mapping[str, Any],
    cursor: date,
    declared_construction: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]], bool]:
    """Materialize a new construction order or resume one exact captured order.

    The checkpoint-only ``_checkpoint_continue_existing`` marker never enters Macro.
    A continuation preserves the original order ID and start date so existing Macro
    progress remains keyed to the same order instead of being reset at the checkpoint.
    """
    current = deepcopy(dict(selected_payload))
    declared = [deepcopy(dict(x)) for x in declared_construction]
    continue_existing = bool(current.pop("_checkpoint_continue_existing", False))
    if continue_existing:
        order_id = str(current.get("order_id", "")).strip()
        start_date = current.get("start_date")
        if not order_id or start_date is None:
            raise UnifiedCountryBranchError(
                "checkpoint construction continuation requires preserved order_id and start_date"
            )
        parse_date(start_date)
        if not any(str(x.get("order_id", "")) == order_id for x in declared):
            declared.append(deepcopy(current))
        return current, declared, True

    current["order_id"] = (
        f"unified-construction-{len(declared)+1:02d}-"
        f"{current['building_id']}-state{int(current['state_id'])}"
    )
    current["start_date"] = cursor.isoformat()
    declared.append(deepcopy(current))
    return current, declared, False


class ExactUnifiedCountryBranchSearchEngine:
    """Build one exact prefix node, then evaluate all declared construction suffixes."""

    def __init__(self, coordinator: UnifiedRollingCountryCoordinator):
        self.coordinator = coordinator
        self.shared = coordinator.shared
        self.country_engine = coordinator.country_engine
        self.cross = coordinator.cross
        self.prefix_builds = 0
        self.suffix_evaluations = 0
        self._prepared_cache: dict[str, tuple[Any, Mapping[str, Any]]] = {}

    def _force_training_orders(self, request: SimpleCountryPolicyRequest, baseline: StartingForceBaseline, prepared: Mapping[str, Any]):
        """Hook for descendants that need explicit training orders in the rolling Force Ledger.

        The default remains empty so all v0.55-v0.59 frozen identities retain their
        original force semantics.  Descendants may override this only with explicit,
        auditable orders derived from their declared optimisation objective.
        """
        return ()

    def _force_initial_stockpile(self, request: SimpleCountryPolicyRequest, baseline: StartingForceBaseline, prepared: Mapping[str, Any]):
        return {}

    def _select_focus_choice(self, request, choices, focus_history, when):
        """Default deterministic rolling-focus policy; specialized searches may override."""
        return choices[0] if choices else None

    def _ensure_prepared(self, request: SimpleCountryPolicyRequest):
        key = _request_fingerprint(request)
        cached = self._prepared_cache.get(key)
        if cached is not None:
            return cached
        universe = self.country_engine.generate_universe(request)
        prepared = self.country_engine._prepared
        if prepared is None:
            raise UnifiedCountryBranchError("country engine failed to prepare source state")
        value = (universe, prepared)
        self._prepared_cache[key] = value
        return value

    def build_first_construction_node(
        self,
        request: SimpleCountryPolicyRequest,
        *,
        max_focus_choices: int = 5,
        max_construction_choices: int = 3,
    ) -> UnifiedCountryBranchNode:
        """Advance the shared deterministic prefix through the first construction completion.

        The returned node is positioned on the next day *before* selecting the new build.
        """
        self.prefix_builds += 1
        universe, prepared = self._ensure_prepared(request)
        initial_country = deepcopy(dict(prepared["initial"]))
        sites = tuple(deepcopy(dict(x)) for x in prepared["sites"])
        baseline = prepared["baseline"]
        opening_focus = universe.axis_map["focus"][0]
        opening_research = universe.axis_map["research"][0]
        opening_construction = universe.axis_map["construction"][0]
        production_option = universe.axis_map["production"][0]

        cursor = request.start_date
        research_cont: Mapping[str, Any] | None = None
        research_tasks = [deepcopy(dict(x)) for x in opening_research.payload.get("tasks", ()) or ()]
        declared_research = [deepcopy(x) for x in research_tasks]
        macro_cont: Mapping[str, Any] | None = None
        force_engine = ContinuousForceLedger.from_compact(self.shared.compact)
        force_state = force_engine.initialize(
            baseline=baseline, start_date=request.start_date,
            training_orders=self._force_training_orders(request, baseline, prepared),
            initial_stockpile=self._force_initial_stockpile(request, baseline, prepared),
            replacements_first=True,
        )
        production = deepcopy(dict(production_option.payload)); production["start_date"] = request.start_date.isoformat()
        current_construction = deepcopy(dict(opening_construction.payload))
        current_construction["order_id"] = f"unified-construction-01-{current_construction['building_id']}-state{int(current_construction['state_id'])}"
        current_construction["start_date"] = request.start_date.isoformat()
        declared_construction = [deepcopy(current_construction)]

        first_step = RollingFocusStep(
            str(opening_focus.payload["focus_id"]), request.start_date.isoformat(),
            str(opening_focus.payload["completion_date"]), float(opening_focus.payload["cost"]),
            int(opening_focus.payload["days"]), str(opening_focus.source), str(opening_focus.legality),
        )
        sr = self.coordinator._start_focus(request, cursor, initial_country, None, first_step, "opening")
        strategic_cont = deepcopy(dict(sr["continuation_state"]))
        strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
        focus_history = [first_step.focus_id]
        prefix_batches: list[dict[str, Any]] = []

        def current_country(at: date) -> dict[str, Any]:
            return self.coordinator._combined_country(request, strategic_country, research_cont, at)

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

        for batch in range(1, 16):
            cc = current_country(cursor)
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
                raise UnifiedCountryBranchError("prefix has no next represented boundary")
            earliest = min(candidates)

            if focus_date is not None and focus_date == earliest:
                through = focus_date - timedelta(days=1)
                if through >= cursor:
                    seg_country = current_country(cursor)
                    sr = self.coordinator._strategic_run(
                        request, cursor, through, strategic_country, strategic_cont, (), end_phase="end_of_day",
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
                sr = self.coordinator._strategic_run(
                    request, cursor, cursor, strategic_country, strategic_cont, (), end_phase="start_of_day",
                )
                strategic_cont = deepcopy(dict(sr["continuation_state"]))
                strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
                combined = current_country(cursor)
                choices = self.coordinator._focus_choices(
                    request, combined, strategic_cont, cursor, max_choices=max_focus_choices,
                )
                selected = self._select_focus_choice(request, choices, focus_history, cursor)
                if selected is not None:
                    focus_token = unified_focus_token(tuple(focus_history))
                    sr = self.coordinator._start_focus(
                        request, cursor, strategic_country, strategic_cont, selected, focus_token,
                    )
                    strategic_cont = deepcopy(dict(sr["continuation_state"]))
                    strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
                    focus_history.append(selected.focus_id)
                prefix_batches.append({
                    "batch_index": batch, "event_date": cursor.isoformat(), "phase": "start_of_day",
                    "event_kinds": ["focus"], "focus_menu": [x.focus_id for x in choices],
                    "selected_focus": None if selected is None else selected.focus_id,
                })
                continue

            event_date = earliest
            seg_country = current_country(cursor)
            sr = self.coordinator._strategic_run(
                request, cursor, event_date, strategic_country, strategic_cont, (), end_phase="end_of_day",
            )
            strategic_cont = deepcopy(dict(sr["continuation_state"]))
            strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
            rr = deepcopy(dict(research_prediction)) if research_date == event_date and research_prediction is not None else advance_research(cursor, event_date, seg_country)
            research_cont = deepcopy(dict(rr.get("continuation_state", {}) or {}))
            mr = deepcopy(dict(macro_prediction)) if construction_date == event_date and macro_prediction is not None else advance_macro(cursor, event_date, seg_country)
            macro_cont = deepcopy(dict(mr.get("continuation_state", {}) or {}))
            force_state = force_engine.advance(
                force_state, baseline=baseline, end_date=event_date,
                equipment_flows=equipment_flows_from_macro_history(mr.get("history", ()) or ()),
                demand_events=(), policy_changes=(),
            )
            decision_date = event_date + timedelta(days=1)

            if construction_date == event_date:
                sites = self.country_engine._updated_sites(sites, current_construction, macro_cont)
                opts = tuple(self.country_engine._construction_options(
                    replace(request, start_date=decision_date), sites,
                )[:max_construction_choices])
                if not opts:
                    raise UnifiedCountryBranchError("first construction completion produced no branch choices")
                prefix_batches.append({
                    "batch_index": batch, "event_date": event_date.isoformat(), "phase": "end_of_day",
                    "event_kinds": ["construction"], "construction_menu": [x.option_id for x in opts],
                    "selected_construction": None,
                })
                return UnifiedCountryBranchNode(
                    country_tag=request.country_tag,
                    request_fingerprint=_request_fingerprint(request),
                    universe_fingerprint=universe.fingerprint,
                    baseline_fingerprint=_baseline_fingerprint(baseline),
                    event_date=event_date.isoformat(),
                    decision_date=decision_date.isoformat(),
                    decision_kind="construction",
                    decision_menu=tuple(x.option_id for x in opts),
                    decision_options=tuple(x.to_dict() for x in opts),
                    baseline_payload=deepcopy(baseline.to_dict()),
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
                    prefix_batches=tuple(deepcopy(x) for x in prefix_batches),
                )

            # A research boundary before the first construction is supported but the
            # deterministic prefix simply refills with the first source-legal choices.
            if research_date == event_date:
                generated = self.coordinator._research_generator(request).generate(
                    current_country(decision_date), at_date=decision_date, continuation=research_cont,
                )
                by_slot: dict[int, list[Any]] = {}
                for row in generated: by_slot.setdefault(int(row.slot), []).append(row)
                active_slots = {int(k) for k in dict(research_cont.get("active_tasks", {}) or {})}
                picked: set[str] = set(); new_tasks=[]
                for slot in range(int(current_country(decision_date).get("research_slots", 0) or 0)):
                    if slot in active_slots: continue
                    choices = tuple(x for x in by_slot.get(slot, ()) if x.technology_id not in picked)
                    if choices:
                        pick=choices[0]; picked.add(pick.technology_id)
                        task=pick.task_payload(not_before=decision_date); new_tasks.append(task); declared_research.append(deepcopy(task))
                research_tasks = [*map(deepcopy, _active_research_tasks(research_cont)), *map(deepcopy, new_tasks)]
                prefix_batches.append({
                    "batch_index": batch, "event_date": event_date.isoformat(), "phase": "end_of_day",
                    "event_kinds": ["research"],
                })
            cursor = decision_date
        raise UnifiedCountryBranchError("first construction branch node was not reached")

    @staticmethod
    def _baseline_from_node(node: UnifiedCountryBranchNode) -> StartingForceBaseline:
        raw = deepcopy(dict(node.baseline_payload))
        claimed = str(raw.pop("fingerprint", ""))
        commitments = raw.get("starting_army_equipment_commitments", {}) or {}
        if isinstance(commitments, Mapping):
            raw["starting_army_equipment_commitments"] = tuple(sorted((str(k), float(v)) for k, v in commitments.items()))
        else:
            raw["starting_army_equipment_commitments"] = tuple((str(k), float(v)) for k, v in commitments)
        baseline = StartingForceBaseline(**raw)
        actual = _baseline_fingerprint(baseline)
        if claimed and claimed != actual:
            raise UnifiedCountryBranchError("serialized branch baseline payload fingerprint mismatch")
        if actual != node.baseline_fingerprint:
            raise UnifiedCountryBranchError("branch-node baseline fingerprint mismatch")
        return baseline

    def _validate_node(self, request: SimpleCountryPolicyRequest, node: UnifiedCountryBranchNode):
        if node.request_fingerprint != _request_fingerprint(request):
            raise UnifiedCountryBranchError("branch node belongs to a different request")
        if tuple(str(x.get("option_id", "")) for x in node.decision_options) != node.decision_menu:
            raise UnifiedCountryBranchError("branch-node decision options do not match its declared menu")
        self._baseline_from_node(node)

    def _production_after_completed_construction(
        self,
        request: SimpleCountryPolicyRequest,
        production: Mapping[str, Any],
        macro_continuation: Mapping[str, Any],
        completed_construction: Mapping[str, Any],
        decision_date: date,
    ) -> dict[str, Any]:
        """Return production state after a completed build.

        The legacy v0.55/v0.56 search deliberately leaves production unchanged.
        Production-aware descendants override this hook.  Keeping the hook here
        preserves the older frozen branch identities while allowing later search
        layers to consume newly completed capacity at the correct owner boundary.
        """
        return deepcopy(dict(production))

    @staticmethod
    def _production_ic_metrics(
        stockpiles: Mapping[str, Any],
        production: Mapping[str, Any],
        macro_continuation: Mapping[str, Any] | None,
    ) -> tuple[float, float, float]:
        """Return total / MIL / dockyard produced IC from current stockpiles.

        Autonomous rolling-country proofs begin with an empty modeled stockpile,
        so these quantities are cumulative production within the represented slice.
        Unit IC and factory ownership remain source/Macro inputs; this helper only
        performs presentation aggregation and never feeds production arithmetic.
        """
        profiles: dict[str, tuple[float, str]] = {}
        raw_lines = production.get("production_lines") if isinstance(production, Mapping) else None
        if raw_lines is None:
            raw_lines = (production,)
        if isinstance(raw_lines, Mapping) or isinstance(raw_lines, (str, bytes)):
            raw_lines = ()
        for raw in raw_lines or ():
            if not isinstance(raw, Mapping):
                continue
            eid = str(raw.get("equipment_id", ""))
            if not eid:
                continue
            unit_ic = float(raw.get("unit_ic", 0.0) or 0.0)
            factory_type = str(raw.get("factory_type", "mil") or "mil")
            if unit_ic > 0:
                profiles[eid] = (unit_ic, factory_type)
        if macro_continuation:
            for raw in dict(macro_continuation.get("production_lines", {}) or {}).values():
                if not isinstance(raw, Mapping):
                    continue
                eid = str(raw.get("equipment_id", ""))
                unit_ic = float(raw.get("unit_ic", 0.0) or 0.0)
                factory_type = str(raw.get("factory_type", "mil") or "mil")
                if eid and unit_ic > 0:
                    profiles[eid] = (unit_ic, factory_type)
        mil = 0.0
        dock = 0.0
        for eid, quantity in stockpiles.items():
            profile = profiles.get(str(eid))
            if profile is None:
                continue
            unit_ic, factory_type = profile
            value = float(quantity) * unit_ic
            if factory_type == "dockyard":
                dock += value
            else:
                mil += value
        return mil + dock, mil, dock

    def _construction_option_for_node(self, request: SimpleCountryPolicyRequest, node: UnifiedCountryBranchNode,
                                      choice_id: str) -> CountryPolicyAxisOption:
        by: dict[str, CountryPolicyAxisOption] = {}
        for raw in node.decision_options:
            option = CountryPolicyAxisOption(
                axis=str(raw["axis"]), option_id=str(raw["option_id"]),
                payload=deepcopy(dict(raw["payload"])), source=str(raw["source"]), legality=str(raw["legality"]),
            )
            by[option.option_id] = option
        if choice_id not in node.decision_menu or choice_id not in by:
            raise UnifiedCountryBranchError(f"construction choice {choice_id!r} is not legal at branch node")
        option = by[choice_id]
        if option.axis != "construction":
            raise UnifiedCountryBranchError("branch-node construction choice has wrong axis")
        return option

    def evaluate_construction_suffix(
        self,
        request: SimpleCountryPolicyRequest,
        node: UnifiedCountryBranchNode,
        choice_id: str,
        *,
        end_date: str | date = "1936-09-01",
        max_focus_choices: int = 5,
        max_research_choices_per_slot: int = 3,
        terminal_capture: dict[str, Any] | None = None,
        stop_at_next_construction_completion: bool = False,
        stop_at_next_player_decision_boundary: bool = False,
        political_boundary_candidates: Sequence[Mapping[str, Any]] = (),
        owner_boundary_capture: dict[str, Any] | None = None,
        terminal_owner_capture: dict[str, Any] | None = None,
        allow_pending_mil_defer: bool = False,
        committed_macro_capture: list[dict[str, Any]] | None = None,
        bind_terminal_owner_fingerprint: bool = False,
    ) -> UnifiedCountryBranchCandidate:
        self._validate_node(request, node)
        if terminal_owner_capture is not None:
            terminal_owner_capture.clear()
        self.suffix_evaluations += 1
        end = parse_date(end_date)
        cursor = parse_date(node.decision_date)
        if end < cursor:
            raise UnifiedCountryBranchError("suffix horizon precedes branch decision")
        baseline = self._baseline_from_node(node)
        force_engine = ContinuousForceLedger.from_compact(self.shared.compact)
        force_state = ForceLedgerContinuation.from_mapping(node.force_continuation)
        pending_training_orders = [deepcopy(dict(x)) for x in node.pending_training_orders]
        strategic_country = deepcopy(dict(node.strategic_country))
        strategic_cont = deepcopy(dict(node.strategic_continuation))
        research_cont = None if node.research_continuation is None else deepcopy(dict(node.research_continuation))
        research_tasks = [deepcopy(dict(x)) for x in node.research_tasks]
        declared_research = [deepcopy(dict(x)) for x in node.declared_research_tasks]
        macro_cont = None if node.macro_continuation is None else deepcopy(dict(node.macro_continuation))
        sites = tuple(deepcopy(dict(x)) for x in node.sites)
        production = deepcopy(dict(node.production))
        def operational_air_at(at_date: str | date) -> Mapping[str, Any] | None:
            if node.operational_air_owner is None:
                return None
            from .operational_air_readiness import advance_operational_air_owner
            return advance_operational_air_owner(node.operational_air_owner, at_date)
        if allow_pending_mil_defer:
            if not (stop_at_next_construction_completion or stop_at_next_player_decision_boundary):
                raise UnifiedCountryBranchError("defer observation requires explicit construction decision boundaries")
            if production.get("pending_new_mil_factories", 0):
                audit = production.get("allocation_audit", ())
                if not audit or audit[-1].get("action") != "defer_unused_mils" or audit[-1].get("decision_date") != node.decision_date:
                    raise UnifiedCountryBranchError("pending MIL continuation requires an explicit current-date defer action")
        focus_history = list(node.focus_history)
        declared_construction = [deepcopy(dict(x)) for x in node.declared_construction]
        research_generator = self.coordinator._research_generator(request)
        suffix_batches: list[dict[str, Any]] = []

        def advance_force(through: date, macro_result: Mapping[str, Any]) -> None:
            """Advance the authoritative Force owner and submit pending orders once."""
            nonlocal force_state, pending_training_orders
            force_state = force_engine.advance(
                force_state, baseline=baseline, end_date=through,
                equipment_flows=equipment_flows_from_macro_history(
                    macro_result.get("history", ()) or ()
                ),
                demand_events=(), policy_changes=(),
                new_training_orders=tuple(pending_training_orders),
            )
            pending_training_orders = []

        selected = self._construction_option_for_node(request, node, choice_id)
        current_construction, declared_construction, continued_existing_construction = (
            _materialize_suffix_construction(selected.payload, cursor, declared_construction)
        )

        def current_country(at: date) -> dict[str, Any]:
            return self.coordinator._combined_country(request, strategic_country, research_cont, at)

        def advance_research(start: date, through: date, country: Mapping[str, Any]) -> dict[str, Any]:
            return self.shared.research_dynamic(
                [(start, deepcopy(dict(country)))], self.cross._research_payload(through, research_tasks), research_cont,
            )

        captured_macro_calls = {}

        def advance_macro(start: date, through: date, country: Mapping[str, Any]) -> dict[str, Any]:
            ratio = self.cross._consumer_goods_ratio(country)
            construction = () if current_construction is None else (current_construction,)
            result = self.shared.macro_dynamic(
                [(start, deepcopy(dict(country)))],
                self.cross._macro_payload(start, through, ratio, construction, production),
                macro_cont, (),
            )
            if committed_macro_capture is not None:
                captured_macro_calls[id(result)] = dict(start=start.isoformat(), end=through.isoformat(),
                    country=deepcopy(dict(country)), payload=self.cross._macro_payload(start, through, ratio, construction, production))
            return result

        def commit_macro(result):
            nonlocal production, macro_cont, last_macro_result
            if committed_macro_capture is not None:
                if id(result) not in captured_macro_calls:
                    raise UnifiedCountryBranchError('committed input capture requires a horizon before the next construction completion')
                committed_macro_capture.append(captured_macro_calls[id(result)])
                captured_macro_calls.clear()
            if allow_pending_mil_defer:
                from .deferred_mil_history import observe_committed_macro
                production = observe_committed_macro(production, macro_cont, result)
            elif "unused_mil_observation" in production and production.get("pending_new_mil_factories", 0):
                raise UnifiedCountryBranchError("pending deferred MILs require allocation or enabled defer")
            elif "unused_mil_observation" in production:
                production.pop("unused_mil_observation")
            last_macro_result = result
            macro_cont = deepcopy(dict(result.get("continuation_state", {}) or {}))

        def political_transition_date(start: date, through: date) -> date | None:
            """Earliest start-of-day a currently-unavailable bounded candidate is accepted.

            The scan delegates legality/cost arithmetic to Strategic.  It only runs inside
            the interval before the next represented owner completion, so Research/Macro
            state cannot change mid-scan.  Focus-completion dates are excluded by the caller
            because the completed focus must be applied first and then the fresh checkpoint
            regenerates the political menu.
            """
            if not political_boundary_candidates or through < start:
                return None
            probe_country = deepcopy(dict(strategic_country))
            probe_cont = deepcopy(dict(strategic_cont))
            d = start
            while d <= through:
                for i, raw in enumerate(political_boundary_candidates):
                    typ = str(raw.get("action_type", "")).strip().lower()
                    item = str(raw.get("id", "")).strip()
                    if typ not in {"law", "advisor", "decision"} or not item:
                        raise UnifiedCountryBranchError(
                            f"political_boundary_candidates[{i}] requires action_type law/advisor/decision and id"
                        )
                    payload = {"action_type": typ, "id": item}
                    if "allow_unknown_availability" in raw:
                        payload["allow_unknown_availability"] = bool(raw["allow_unknown_availability"])
                    action = CampaignAction(
                        f"recursive-political-probe-{i}-{typ}-{item}", d, "political_action", payload,
                        provenance="recursive_player_decision_boundary_probe",
                    )
                    try:
                        self.coordinator._strategic_run(
                            request, d, d, probe_country, probe_cont, (action,), end_phase="start_of_day"
                        )
                    except Exception:
                        continue
                    return d
                if d == through:
                    break
                sr_probe = self.coordinator._strategic_run(
                    request, d, d, probe_country, probe_cont, (), end_phase="end_of_day"
                )
                probe_cont = deepcopy(dict(sr_probe["continuation_state"]))
                probe_country = deepcopy(dict(sr_probe["state_events"][-1]["country"]))
                d += timedelta(days=1)
            return None

        last_macro_result: Mapping[str, Any] | None = None
        boundary_stopped = False
        boundary_end: date | None = None
        if owner_boundary_capture is not None:
            owner_boundary_capture.clear()
        for batch in range(1, 64):
            if cursor > end:
                break
            cc = current_country(cursor)
            active_focus = strategic_cont.get("active_focus")
            focus_date = parse_date(active_focus["completion_date"]) if active_focus else None
            try:
                research_prediction, research_date = self.cross._advance_research_to_next_completion(
                    request, cc, research_tasks, research_cont, cursor,
                )
            except Exception:
                research_prediction = None; research_date = None
            if current_construction is not None:
                try:
                    macro_prediction, construction_date = self.cross._advance_macro_to_completion(
                        request, cc, current_construction, production, macro_cont, cursor,
                    )
                except Exception:
                    macro_prediction = None; construction_date = None
            else:
                macro_prediction = None; construction_date = None
            owner_dates = [x for x in (focus_date, research_date, construction_date) if x is not None and x <= end]
            political_date = None
            if stop_at_next_player_decision_boundary and political_boundary_candidates:
                scan_end = end
                if focus_date is not None and focus_date <= scan_end:
                    scan_end = min(scan_end, focus_date - timedelta(days=1))
                for d0 in (research_date, construction_date):
                    if d0 is not None and d0 <= end:
                        scan_end = min(scan_end, d0)
                political_date = political_transition_date(cursor, scan_end)
            dates = [*owner_dates, *([political_date] if political_date is not None else [])]
            if not dates:
                seg_country = current_country(cursor)
                sr = self.coordinator._strategic_run(
                    request, cursor, end, strategic_country, strategic_cont, (), end_phase="end_of_day",
                )
                strategic_cont = deepcopy(dict(sr["continuation_state"])); strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
                rr = advance_research(cursor, end, seg_country); research_cont = deepcopy(dict(rr.get("continuation_state", {}) or {}))
                mr = advance_macro(cursor, end, seg_country); commit_macro(mr)
                advance_force(end, mr)
                cursor = end + timedelta(days=1)
                break
            earliest = min(dates)
            if (
                stop_at_next_construction_completion
                and not stop_at_next_player_decision_boundary
                and construction_date is not None
                and construction_date == earliest
                and focus_date is not None
                and focus_date == earliest
            ):
                raise UnifiedCountryBranchError(
                    "fresh construction-boundary capture cannot skip a simultaneous start-of-day focus decision"
                )
            if focus_date is not None and focus_date == earliest:
                through = focus_date - timedelta(days=1)
                if through >= cursor:
                    seg_country = current_country(cursor)
                    sr = self.coordinator._strategic_run(request, cursor, through, strategic_country, strategic_cont, (), end_phase="end_of_day")
                    strategic_cont = deepcopy(dict(sr["continuation_state"])); strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
                    rr = advance_research(cursor, through, seg_country); research_cont = deepcopy(dict(rr.get("continuation_state", {}) or {}))
                    mr = advance_macro(cursor, through, seg_country); commit_macro(mr)
                    advance_force(through, mr)
                cursor = focus_date
                sr = self.coordinator._strategic_run(request, cursor, cursor, strategic_country, strategic_cont, (), end_phase="start_of_day")
                strategic_cont = deepcopy(dict(sr["continuation_state"])); strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
                choices = self.coordinator._focus_choices(request, current_country(cursor), strategic_cont, cursor, max_choices=max_focus_choices)
                if stop_at_next_player_decision_boundary:
                    suffix_batches.append({
                        "batch_index": batch, "event_date": cursor.isoformat(), "phase": "start_of_day",
                        "event_kinds": ["focus"], "focus_menu": [x.focus_id for x in choices],
                        "selected_focus": None, "fresh_replan_boundary": True,
                    })
                    if owner_boundary_capture is not None:
                        from .playalong_owner_checkpoint import PlayalongOwnerState
                        captured_state = PlayalongOwnerState.from_components(
                            country_tag=node.country_tag,
                            checkpoint_date=cursor,
                            strategic_country=strategic_country,
                            strategic_continuation=strategic_cont,
                            research_continuation=research_cont,
                            research_tasks=research_tasks,
                            macro_continuation=macro_cont,
                            force_continuation=force_state.to_dict(),
                            sites=sites,
                            production=production,
                            focus_history=focus_history,
                            declared_research_tasks=declared_research,
                            declared_construction=declared_construction,
                            force_baseline_payload=node.baseline_payload,
                            current_construction={} if current_construction is None else current_construction,
                            pending_training_orders=pending_training_orders,
                            template_availability_owner=node.template_availability_owner,
                            operational_air_owner=operational_air_at(cursor),
                        )
                        owner_boundary_capture.update({
                            "event_date": cursor.isoformat(),
                            "decision_date": cursor.isoformat(),
                            "phase": "start_of_day",
                            "event_kinds": ["focus"],
                            "owner_state": captured_state.to_dict(),
                        })
                    boundary_stopped = True
                    boundary_end = cursor
                    break
                pick = self._select_focus_choice(request, choices, focus_history, cursor)
                if pick is not None:
                    focus_token = unified_focus_token(focus_history)
                    sr = self.coordinator._start_focus(request, cursor, strategic_country, strategic_cont, pick, focus_token)
                    strategic_cont = deepcopy(dict(sr["continuation_state"])); strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
                    focus_history.append(pick.focus_id)
                suffix_batches.append({
                    "batch_index": batch, "event_date": cursor.isoformat(), "phase": "start_of_day",
                    "event_kinds": ["focus"], "focus_menu": [x.focus_id for x in choices],
                    "selected_focus": None if pick is None else pick.focus_id,
                })
                continue

            if political_date is not None and political_date == earliest:
                through = political_date - timedelta(days=1)
                if through >= cursor:
                    seg_country = current_country(cursor)
                    sr = self.coordinator._strategic_run(
                        request, cursor, through, strategic_country, strategic_cont, (), end_phase="end_of_day"
                    )
                    strategic_cont = deepcopy(dict(sr["continuation_state"]))
                    strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
                    rr = advance_research(cursor, through, seg_country)
                    research_cont = deepcopy(dict(rr.get("continuation_state", {}) or {}))
                    mr = advance_macro(cursor, through, seg_country)
                    commit_macro(mr)
                    advance_force(through, mr)
                cursor = political_date
                suffix_batches.append({
                    "batch_index": batch, "event_date": cursor.isoformat(), "phase": "start_of_day",
                    "event_kinds": ["political"], "fresh_replan_boundary": True,
                    "political_transition_candidates": [
                        f"{str(x.get('action_type','')).strip().lower()}:{str(x.get('id','')).strip()}"
                        for x in political_boundary_candidates
                    ],
                })
                if owner_boundary_capture is not None:
                    from .playalong_owner_checkpoint import PlayalongOwnerState
                    captured_state = PlayalongOwnerState.from_components(
                        country_tag=node.country_tag, checkpoint_date=cursor,
                        strategic_country=strategic_country, strategic_continuation=strategic_cont,
                        research_continuation=research_cont, research_tasks=research_tasks,
                        macro_continuation=macro_cont, force_continuation=force_state.to_dict(),
                        sites=sites, production=production, focus_history=focus_history,
                        declared_research_tasks=declared_research, declared_construction=declared_construction,
                        force_baseline_payload=node.baseline_payload,
                        current_construction={} if current_construction is None else current_construction,
                        pending_training_orders=pending_training_orders,
                        template_availability_owner=node.template_availability_owner,
                        operational_air_owner=operational_air_at(cursor),
                    )
                    owner_boundary_capture.update({
                        "event_date": cursor.isoformat(), "decision_date": cursor.isoformat(),
                        "phase": "start_of_day", "event_kinds": ["political"],
                        "owner_state": captured_state.to_dict(),
                    })
                boundary_stopped = True
                boundary_end = cursor
                break

            event_date = earliest; seg_country = current_country(cursor)
            sr = self.coordinator._strategic_run(request, cursor, event_date, strategic_country, strategic_cont, (), end_phase="end_of_day")
            strategic_cont = deepcopy(dict(sr["continuation_state"])); strategic_country = deepcopy(dict(sr["state_events"][-1]["country"]))
            rr = deepcopy(dict(research_prediction)) if research_date == event_date and research_prediction is not None else advance_research(cursor, event_date, seg_country)
            research_cont = deepcopy(dict(rr.get("continuation_state", {}) or {}))
            mr = deepcopy(dict(macro_prediction)) if construction_date == event_date and macro_prediction is not None else advance_macro(cursor, event_date, seg_country)
            commit_macro(mr)
            advance_force(event_date, mr)
            next_day = event_date + timedelta(days=1)
            kinds=[]; menu_map={}; selected_map={}
            construction_boundary_now = bool(
                stop_at_next_construction_completion
                and construction_date == event_date
                and current_construction is not None
            )
            player_decision_boundary_now = bool(
                stop_at_next_player_decision_boundary
                and (research_date == event_date or construction_date == event_date)
            )
            fresh_replan_boundary_now = construction_boundary_now or player_decision_boundary_now
            if research_date == event_date:
                if fresh_replan_boundary_now:
                    # Research completion and construction completion are both end-of-day
                    # boundaries.  Preserve the now-free slot so the checkpoint-conditioned
                    # action generator can branch it on the next day instead of committing
                    # the legacy suffix's deterministic first choice.
                    research_tasks=[*map(deepcopy,_active_research_tasks(research_cont))]
                else:
                    combined = current_country(next_day)
                    generated = research_generator.generate(combined, at_date=next_day, continuation=research_cont)
                    by_slot: dict[int, list[Any]]={}
                    for row in generated: by_slot.setdefault(int(row.slot), []).append(row)
                    active_slots={int(k) for k in dict(research_cont.get("active_tasks", {}) or {})}
                    picked:set[str]=set(); new=[]
                    for slot in range(int(combined.get("research_slots",0) or 0)):
                        if slot in active_slots: continue
                        choices=tuple(x for x in by_slot.get(slot,()) if x.technology_id not in picked)[:max_research_choices_per_slot]
                        menu_map[str(slot)]=[x.technology_id for x in choices]
                        if choices:
                            p=choices[0]; picked.add(p.technology_id); selected_map[str(slot)]=p.technology_id
                            task=p.task_payload(not_before=next_day); new.append(task); declared_research.append(deepcopy(task))
                    research_tasks=[*map(deepcopy,_active_research_tasks(research_cont)),*map(deepcopy,new)]
                kinds.append("research")
            production_adjustment = None
            if construction_date == event_date and current_construction is not None:
                sites = self.country_engine._updated_sites(sites, current_construction, macro_cont)
                if allow_pending_mil_defer:
                    from .deferred_mil_history import after_construction
                    production = after_construction(production, macro_cont, current_construction, next_day,
                        lambda: self._production_after_completed_construction(
                            request, production, macro_cont or {}, current_construction, next_day))
                else:
                    production = self._production_after_completed_construction(
                        request, production, macro_cont or {}, current_construction, next_day,
                    )
                if isinstance(production, Mapping) and "production_bundle_schema" in production:
                    audit_rows = production.get("allocation_audit", ()) or ()
                    if audit_rows:
                        production_adjustment = deepcopy(dict(audit_rows[-1]))
                current_construction = None  # v0.55 stops construction branching here; descendants may update production
                kinds.append("construction")
            batch_row = {
                "batch_index": batch, "event_date": event_date.isoformat(), "phase": "end_of_day",
                "event_kinds": kinds, "research_menus": menu_map, "selected_research": selected_map,
                "construction_completed": "construction" in kinds,
            }
            if production_adjustment is not None:
                batch_row["production_adjustment"] = production_adjustment
            if fresh_replan_boundary_now:
                batch_row["fresh_replan_boundary"] = True
            suffix_batches.append(batch_row)
            cursor = next_day
            if fresh_replan_boundary_now:
                if owner_boundary_capture is not None:
                    from .playalong_owner_checkpoint import PlayalongOwnerState
                    captured_state = PlayalongOwnerState.from_components(
                        country_tag=node.country_tag,
                        checkpoint_date=next_day,
                        strategic_country=strategic_country,
                        strategic_continuation=strategic_cont,
                        research_continuation=research_cont,
                        research_tasks=research_tasks,
                        macro_continuation=macro_cont,
                        force_continuation=force_state.to_dict(),
                        sites=sites,
                        production=production,
                        focus_history=focus_history,
                        declared_research_tasks=declared_research,
                        declared_construction=declared_construction,
                        force_baseline_payload=node.baseline_payload,
                        current_construction={} if current_construction is None else current_construction,
                        pending_training_orders=pending_training_orders,
                        template_availability_owner=node.template_availability_owner,
                        operational_air_owner=operational_air_at(next_day),
                    )
                    owner_boundary_capture.update({
                        "event_date": event_date.isoformat(),
                        "decision_date": next_day.isoformat(),
                        "phase": "end_of_day",
                        "event_kinds": list(kinds),
                        "owner_state": captured_state.to_dict(),
                    })
                boundary_stopped = True
                boundary_end = event_date
                break
        else:
            raise UnifiedCountryBranchError("suffix exceeded event-batch limit")

        if not boundary_stopped and cursor <= end:
            raise UnifiedCountryBranchError("suffix did not reach requested common horizon")
        # last_macro_result may be a completion prediction ending before `end`; in that
        # case the no-more-events branch above necessarily performed the final horizon
        # advance and replaced it.
        if last_macro_result is None:
            if not boundary_stopped:
                raise UnifiedCountryBranchError("suffix produced no Macro result")
            # A start-of-day focus boundary can occur before this suffix advances even
            # one Macro day.  Intermediate boundary metrics are not used to rank the
            # recursively continued leaf, but the boundary candidate must still carry
            # an exact snapshot of the already-owned Macro continuation.
            macro = {
                "final_civ": int((macro_cont or {}).get("civ", 0) or 0),
                "final_mil": int((macro_cont or {}).get("mil", 0) or 0),
                "final_dockyards": int((macro_cont or {}).get("dockyards", 0) or 0),
                "stockpiles": deepcopy(dict((macro_cont or {}).get("stockpiles", {}) or {})),
            }
        else:
            macro = dict(last_macro_result)
        stock = dict(macro.get("stockpiles", {}) or {})
        total_produced_ic, mil_produced_ic, dockyard_produced_ic = self._production_ic_metrics(
            stock, production, macro_cont,
        )
        values = {
            "completed_focuses": float(len(focus_history)),
            "completed_research": float(len(set(map(str, research_cont.get("researched_technologies", ()) or ())) - set(map(str, node.strategic_country.get("technologies", ()) or ()))) if research_cont else 0.0),
            "final_civilian_factories": float(macro.get("final_civ", 0.0)),
            "final_military_factories": float(macro.get("final_mil", 0.0)),
            "final_dockyards": float(macro.get("final_dockyards", 0.0)),
            "total_produced_equipment": float(sum(float(x) for x in stock.values())),
            "total_produced_equipment_ic": float(total_produced_ic),
            "mil_production_ic": float(mil_produced_ic),
            "dockyard_production_ic": float(dockyard_produced_ic),
            "final_free_manpower": float(force_state.free_manpower),
            "final_political_power": float(strategic_cont.get("political_power", 0.0)),
            "remaining_construction_progress": float(sum(float(x) for x in dict(macro_cont.get("construction_progress", {}) or {}).values())) if macro_cont else 0.0,
        }
        metrics = tuple((obj.objective_id, values[obj.metric]) for obj in request.objectives)
        future_payload = {
            "strategic_country": strategic_country,
            "strategic_continuation": strategic_cont,
            "research_continuation": research_cont or {},
            "research_tasks": research_tasks,
            "macro_continuation": macro_cont or {},
            "force_continuation": force_state.to_dict(),
            "sites": sites,
            "current_construction": current_construction,
        }
        if isinstance(production, Mapping) and "production_bundle_schema" in production:
            # Dynamic production is future-relevant.  Legacy fixed-production v0.55/v0.56
            # candidates omit this key to preserve their frozen identities.
            future_payload["production"] = deepcopy(dict(production))
        if node.operational_air_owner is not None:
            future_payload["operational_air_owner"] = operational_air_at(cursor)
        result_end = boundary_end if boundary_stopped and boundary_end is not None else end
        terminal_owner_state_fingerprint = None
        if terminal_owner_capture is not None and not boundary_stopped:
            # An explicit cut need not coincide with a player decision. Preserve
            # active work and every owner continuation at the next start of day.
            from .playalong_owner_checkpoint import PlayalongOwnerState
            terminal_owner_state = PlayalongOwnerState.from_components(
                country_tag=node.country_tag, checkpoint_date=end + timedelta(days=1),
                strategic_country=strategic_country, strategic_continuation=strategic_cont,
                research_continuation=research_cont, research_tasks=research_tasks,
                macro_continuation=macro_cont, force_continuation=force_state.to_dict(),
                sites=sites, production=production, focus_history=focus_history,
                declared_research_tasks=declared_research, declared_construction=declared_construction,
                force_baseline_payload=node.baseline_payload,
                current_construction={} if current_construction is None else current_construction,
                pending_training_orders=pending_training_orders,
                template_availability_owner=node.template_availability_owner,
                operational_air_owner=operational_air_at(end + timedelta(days=1)),
            )
            if bind_terminal_owner_fingerprint:
                terminal_owner_state_fingerprint = terminal_owner_state.fingerprint
            terminal_owner_capture.update(terminal_owner_state.to_dict())
        if terminal_capture is not None:
            terminal_capture.clear()
            terminal_capture.update({
                "end_date": result_end.isoformat(),
                "stockpiles": deepcopy(stock),
                "production": deepcopy(dict(production)),
                "macro_continuation": deepcopy(dict(macro_cont or {})),
                "force_continuation": force_state.to_dict(),
            })
            if node.operational_air_owner is not None:
                terminal_capture["operational_air_owner"] = operational_air_at(cursor)
        return UnifiedCountryBranchCandidate(
            choice_id=choice_id,
            choice_payload={
                k: deepcopy(v) for k, v in dict(selected.payload).items()
                if k != "_checkpoint_continue_existing"
            },
            branch_node_fingerprint=node.fingerprint,
            end_date=result_end.isoformat(),
            metrics=metrics,
            focus_history=tuple(focus_history),
            research_history=tuple((int(x["slot"]), str(x["technology_id"]), str(x.get("not_before", request.start_date.isoformat()))) for x in declared_research),
            construction_history=tuple((str(x["order_id"]), str(x["building_id"]), int(x["state_id"]), str(x["start_date"])) for x in declared_construction),
            strategic_continuation_sha256=_sha(strategic_cont),
            research_continuation_sha256=_sha(research_cont or {}),
            macro_continuation_sha256=_sha(macro_cont or {}),
            force_continuation_sha256=_sha(force_state.to_dict()),
            future_state_sha256=_sha(future_payload),
            suffix_batches=tuple(deepcopy(x) for x in suffix_batches),
            terminal_owner_state_fingerprint=terminal_owner_state_fingerprint,
        )

    @staticmethod
    def _canonical_candidate_set(rows: Sequence[UnifiedCountryBranchCandidate]) -> str:
        return canonical_json([x.to_dict() for x in sorted(rows, key=lambda r: r.choice_id)])

    def search_first_construction_branches(
        self,
        request: SimpleCountryPolicyRequest,
        *,
        end_date: str | date = "1936-09-01",
        max_choices: int = 3,
        prove_replay_reference: bool = True,
    ) -> UnifiedCountryBranchSearchResult:
        start_prefix = self.prefix_builds
        start_suffix = self.suffix_evaluations
        node = self.build_first_construction_node(request, max_construction_choices=max_choices)
        roundtrip = UnifiedCountryBranchNode.from_dict(node.to_dict())
        roundtrip_equal = canonical_json(roundtrip.to_dict()) == canonical_json(node.to_dict())
        rows = tuple(self.evaluate_construction_suffix(request, node, cid, end_date=end_date) for cid in node.decision_menu)
        frontier = exact_unified_branch_pareto(rows, request.objectives)
        groups: dict[str, list[str]] = {}
        for row in rows: groups.setdefault(row.future_state_sha256, []).append(row.choice_id)
        merge_groups = tuple(sorted((k, tuple(sorted(v))) for k,v in groups.items()))

        replay_checked = bool(prove_replay_reference)
        replay_equal = False; replay_prefixes = 0
        if prove_replay_reference:
            replay_rows=[]
            for cid in node.decision_menu:
                ref_node = self.build_first_construction_node(request, max_construction_choices=max_choices)
                replay_prefixes += 1
                replay_rows.append(self.evaluate_construction_suffix(request, ref_node, cid, end_date=end_date))
            replay_equal = self._canonical_candidate_set(rows) == self._canonical_candidate_set(replay_rows)
            if not replay_equal:
                raise UnifiedCountryBranchError("suffix-only branch search differs from full-prefix replay reference")
        audit = UnifiedCountryBranchSearchAudit(
            branch_count=len(rows),
            shared_prefix_builds=self.prefix_builds - start_prefix - replay_prefixes,
            suffix_evaluations=self.suffix_evaluations - start_suffix - (len(rows) if prove_replay_reference else 0),
            exact_future_state_count=len(groups),
            exact_merge_groups=merge_groups,
            replay_reference_prefix_builds=replay_prefixes,
            replay_reference_checked=replay_checked,
            replay_reference_equal=replay_equal,
            serialized_node_roundtrip_equal=roundtrip_equal,
        )
        # The production search must build the shared prefix exactly once.
        if audit.shared_prefix_builds != 1:
            raise UnifiedCountryBranchError("production branch search did not build the shared prefix exactly once")
        if not roundtrip_equal:
            raise UnifiedCountryBranchError("serialized branch node did not round-trip exactly")
        return UnifiedCountryBranchSearchResult(
            request_fingerprint=_request_fingerprint(request),
            branch_node=node,
            candidates=tuple(sorted(rows, key=lambda x: x.choice_id)),
            frontier=frontier,
            audit=audit,
        )


__all__ = [
    "UNIFIED_COUNTRY_BRANCH_SCHEMA", "UNIFIED_COUNTRY_BRANCH_VERSION",
    "UNIFIED_COUNTRY_BRANCH_STATUS", "UNIFIED_COUNTRY_BRANCH_BOUNDARY",
    "UnifiedCountryBranchError", "UnifiedCountryBranchNode",
    "UnifiedCountryBranchCandidate", "UnifiedCountryBranchSearchAudit",
    "UnifiedCountryBranchSearchResult", "exact_unified_branch_pareto",
    "ExactUnifiedCountryBranchSearchEngine",
]
