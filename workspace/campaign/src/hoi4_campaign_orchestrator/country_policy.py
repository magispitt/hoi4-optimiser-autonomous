

from __future__ import annotations

"""Autonomous bounded single-country policy generation and exact enumeration.

This module is deliberately an orchestration layer.  It discovers a finite action
universe from authoritative source/catalog state, but delegates every represented
transition to its existing owner: StrategicTransitionEngine, Shared Research/Macro,
CountryEventRuntime, and ContinuousForceLedger.
"""

from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from hashlib import sha256
from itertools import product
from typing import Any, Iterable, Mapping, Sequence
import json
import math
import re

from .campaign_events import BoundedResearchChoiceGenerator, ResearchChoicePolicy
from .country_event_bridge import SourceCountryEventBridge
from .evaluator import CampaignEvaluator
from .fieldability import ForceBaselineCompiler, StartingForceBaseline
from .force_ledger import ContinuousForceLedger, equipment_flows_from_macro_history
from .model import CampaignAction, CampaignModelError, Plan, Scenario, canonical_json, parse_date
from .strategic import StrategicConditionEvaluator, StrategicTransitionEngine
from .version import EXPECTED_CONTEXT_SOURCE_SHA256, EXPECTED_SOURCE_SET_SHA256, GAME_VERSION


COUNTRY_POLICY_VERSION = "0.1.0"
COUNTRY_POLICY_STATUS = "AUTONOMOUS_SIMPLE_COUNTRY_EXACT_BOUNDED_POLICY_FRONTIER"
COUNTRY_POLICY_BLOCKED_STATUS = "BOUNDED_COUNTRY_POLICY_FRONTIER_NOT_RECOMMENDATION_ELIGIBLE"
COUNTRY_POLICY_BOUNDARY = (
    "OPTIMAL_ONLY_WITHIN_THE_SOURCE_DISCOVERED_ACTION_UNIVERSE, HORIZON, OBJECTIVES, "
    "AND_RETAINED_SOURCE_INFERRED_RESEARCH_MACRO_BOUNDARIES"
)
COUNTRY_POLICY_FUTURE_STATE_VERSION = "0.1.0"


class CountryPolicyError(CampaignModelError):
    pass


def country_policy_future_state_payload(
    continuation_state: Mapping[str, Any],
) -> dict[str, Any]:
    """Return CountryPolicy's exact future-relevant continuation projection.

    CountryPolicy owns which fields in its continuation are path or audit history.
    The projection deliberately excludes only the declared policy choices and the
    country-event audit trail; every other field remains exact.
    """
    if not isinstance(continuation_state, Mapping):
        raise CountryPolicyError("country-policy continuation state must be a mapping")
    try:
        projected = json.loads(canonical_json(continuation_state))
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise CountryPolicyError(
            f"country-policy continuation is not canonically JSON-serializable: {exc}"
        ) from exc
    if not isinstance(projected, dict):
        raise CountryPolicyError("country-policy continuation must serialize as an object")
    projected.pop("policy_option_ids", None)
    event_state = projected.get("source_event_state")
    if isinstance(event_state, dict):
        event_state.pop("country_event_audit", None)
    return projected


def country_policy_future_state_fingerprint(
    continuation_state: Mapping[str, Any],
) -> str:
    payload = country_policy_future_state_payload(continuation_state)
    return "countryfuturestate-" + sha256(canonical_json(payload).encode()).hexdigest()[:24]


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CountryPolicyError(f"{name} must be numeric")
    out = float(value)
    if not math.isfinite(out):
        raise CountryPolicyError(f"{name} must be finite")
    return out


@dataclass(frozen=True, slots=True)
class CountryPolicyBounds:
    max_focus_choices: int = 1
    max_research_schedules: int = 2
    max_law_choices: int = 2
    max_construction_choices: int = 2
    max_production_choices: int = 2
    max_policies: int = 64
    max_research_ahead_years: int = 0

    def __post_init__(self):
        values = (
            self.max_focus_choices, self.max_research_schedules,
            self.max_law_choices, self.max_construction_choices,
            self.max_production_choices, self.max_policies,
        )
        if any(isinstance(x, bool) or not isinstance(x, int) or x < 1 for x in values):
            raise CountryPolicyError("all country-policy breadth limits must be positive integers")
        if (isinstance(self.max_research_ahead_years, bool)
                or not isinstance(self.max_research_ahead_years, int)
                or self.max_research_ahead_years < 0):
            raise CountryPolicyError("max_research_ahead_years must be a nonnegative integer")


SUPPORTED_COUNTRY_POLICY_METRICS = frozenset({
    "completed_focuses",
    "completed_research",
    "final_civilian_factories",
    "final_military_factories",
    "final_dockyards",
    "total_produced_equipment",
    "total_produced_equipment_ic",
    "mil_production_ic",
    "dockyard_production_ic",
    "final_free_manpower",
    "final_political_power",
    "remaining_construction_progress",
})


@dataclass(frozen=True, slots=True)
class CountryPolicyObjective:
    objective_id: str
    metric: str
    sense: str

    def __post_init__(self):
        if not self.objective_id:
            raise CountryPolicyError("country-policy objective_id must be nonblank")
        if self.metric not in SUPPORTED_COUNTRY_POLICY_METRICS:
            raise CountryPolicyError(f"unsupported country-policy metric {self.metric!r}")
        if self.sense not in {"maximize", "minimize"}:
            raise CountryPolicyError("country-policy objective sense must be maximize or minimize")


@dataclass(frozen=True, slots=True)
class SimpleCountryPolicyRequest:
    country_tag: str
    start_date: date
    end_date: date
    objectives: tuple[CountryPolicyObjective, ...]
    bounds: CountryPolicyBounds = field(default_factory=CountryPolicyBounds)
    enabled_dlcs: tuple[str, ...] = ()
    scenario_seed: int = 0

    def __post_init__(self):
        tag = self.country_tag.upper().strip()
        object.__setattr__(self, "country_tag", tag)
        object.__setattr__(self, "start_date", parse_date(self.start_date))
        object.__setattr__(self, "end_date", parse_date(self.end_date))
        if len(tag) != 3:
            raise CountryPolicyError("country_tag must be a three-letter source tag")
        if self.end_date < self.start_date:
            raise CountryPolicyError("country-policy horizon ends before it starts")
        if not self.objectives:
            raise CountryPolicyError("country-policy request requires at least one objective")
        ids = [x.objective_id for x in self.objectives]
        if len(ids) != len(set(ids)):
            raise CountryPolicyError("country-policy objective IDs must be unique")

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "SimpleCountryPolicyRequest":
        allowed = {
            "country_tag", "start_date", "end_date", "objectives", "bounds",
            "enabled_dlcs", "scenario_seed",
        }
        extra = sorted(set(map(str, raw)) - allowed)
        if extra:
            raise CountryPolicyError(
                f"unsupported country-policy request fields {extra}; manual state/action patches are not accepted"
            )
        bounds_raw = raw.get("bounds", {}) or {}
        if not isinstance(bounds_raw, Mapping):
            raise CountryPolicyError("bounds must be an object")
        return cls(
            country_tag=str(raw.get("country_tag", "")),
            start_date=parse_date(raw.get("start_date", "1936-01-01")),
            end_date=parse_date(raw.get("end_date", raw.get("start_date", "1936-01-01"))),
            objectives=tuple(CountryPolicyObjective(**dict(x)) for x in (raw.get("objectives", ()) or ())),
            bounds=CountryPolicyBounds(**dict(bounds_raw)),
            enabled_dlcs=tuple(map(str, raw.get("enabled_dlcs", ()) or ())),
            scenario_seed=int(raw.get("scenario_seed", 0)),
        )

    def country_request(self) -> dict[str, Any]:
        # No overlay is accepted at this API boundary.  All capability state is
        # compiled from source and subsequent organic actions.
        return {
            "country_tag": self.country_tag,
            "target_date": self.start_date.isoformat(),
            "scenario_start": self.start_date.isoformat(),
            "history_policy": "starting_only",
            "focus_effect_policy": "record_only",
            "enabled_dlcs": list(self.enabled_dlcs),
            "overlay": {},
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "country_tag": self.country_tag,
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
            "objectives": [asdict(x) for x in self.objectives],
            "bounds": asdict(self.bounds),
            "enabled_dlcs": list(self.enabled_dlcs),
            "scenario_seed": self.scenario_seed,
        }


@dataclass(frozen=True, slots=True)
class CountryPolicyAxisOption:
    axis: str
    option_id: str
    payload: Mapping[str, Any]
    source: str
    legality: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "axis": self.axis, "option_id": self.option_id,
            "payload": deepcopy(dict(self.payload)),
            "source": self.source, "legality": self.legality,
        }


@dataclass(frozen=True, slots=True)
class CountryPolicyUniverse:
    country_tag: str
    start_date: str
    end_date: str
    initial_country_fingerprint: str
    initial_context: Mapping[str, Any]
    axes: tuple[tuple[str, tuple[CountryPolicyAxisOption, ...]], ...]
    boundary: str = COUNTRY_POLICY_BOUNDARY

    @property
    def axis_map(self) -> dict[str, tuple[CountryPolicyAxisOption, ...]]:
        return dict(self.axes)

    @property
    def policy_count(self) -> int:
        out = 1
        for _, rows in self.axes:
            out *= len(rows)
        return out

    @property
    def fingerprint(self) -> str:
        return "countryuniverse-" + sha256(canonical_json(self.to_dict(include_fingerprint=False)).encode()).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "country_tag": self.country_tag, "start_date": self.start_date,
            "end_date": self.end_date,
            "initial_country_fingerprint": self.initial_country_fingerprint,
            "initial_context": deepcopy(dict(self.initial_context)),
            "axes": {name: [x.to_dict() for x in rows] for name, rows in self.axes},
            "policy_count": self.policy_count, "boundary": self.boundary,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class CountryPolicyCandidate:
    policy_id: str
    option_ids: tuple[tuple[str, str], ...]
    metrics: tuple[tuple[str, float], ...]
    plan: Mapping[str, Any]
    evaluation_fingerprint: str
    chronology: tuple[Mapping[str, Any], ...]
    continuation_state: Mapping[str, Any]
    boundaries: tuple[Mapping[str, Any], ...]

    @property
    def metric_map(self) -> dict[str, float]:
        return dict(self.metrics)

    @property
    def fingerprint(self) -> str:
        return "countrypolicy-" + sha256(canonical_json(self.to_dict(include_fingerprint=False)).encode()).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "policy_id": self.policy_id,
            "option_ids": dict(self.option_ids),
            "metrics": dict(self.metrics),
            "plan": deepcopy(dict(self.plan)),
            "evaluation_fingerprint": self.evaluation_fingerprint,
            "chronology": [deepcopy(dict(x)) for x in self.chronology],
            "continuation_state": deepcopy(dict(self.continuation_state)),
            "boundaries": [deepcopy(dict(x)) for x in self.boundaries],
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class CountryPolicyRejection:
    policy_id: str
    option_ids: tuple[tuple[str, str], ...]
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {"policy_id": self.policy_id, "option_ids": dict(self.option_ids), "reason": self.reason}


@dataclass(frozen=True, slots=True)
class CountryPolicyFrontier:
    request: SimpleCountryPolicyRequest
    universe: CountryPolicyUniverse
    frontier: tuple[CountryPolicyCandidate, ...]
    archive: tuple[CountryPolicyCandidate, ...]
    rejections: tuple[CountryPolicyRejection, ...]
    completeness_audit: Mapping[str, Any]
    model_boundaries: tuple[Mapping[str, Any], ...]
    recommendation_eligible: bool = True
    acceptance_barrier_passed: bool = True
    status: str = COUNTRY_POLICY_STATUS
    version: str = COUNTRY_POLICY_VERSION

    @property
    def fingerprint(self) -> str:
        return "countrypolicyfrontier-" + sha256(canonical_json(self.to_dict(include_fingerprint=False)).encode()).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "version": self.version, "status": self.status,
            "game_version": GAME_VERSION,
            "source_set_sha256": EXPECTED_SOURCE_SET_SHA256,
            "context_source_sha256": EXPECTED_CONTEXT_SOURCE_SHA256,
            "request": self.request.to_dict(), "universe": self.universe.to_dict(),
            "frontier": [x.to_dict() for x in self.frontier],
            "archive": [x.to_dict() for x in self.archive],
            "rejections": [x.to_dict() for x in self.rejections],
            "completeness_audit": deepcopy(dict(self.completeness_audit)),
            "model_boundaries": [deepcopy(dict(x)) for x in self.model_boundaries],
            "recommendation_eligible": self.recommendation_eligible,
            "acceptance_barrier_passed": self.acceptance_barrier_passed,
            "boundary": COUNTRY_POLICY_BOUNDARY,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


AXIS_ORDER = ("focus", "research", "law", "construction", "production")


def _universe_axis_order(universe: CountryPolicyUniverse) -> tuple[str, ...]:
    order = tuple(name for name, _ in universe.axes)
    if order not in {AXIS_ORDER, ("event",) + AXIS_ORDER}:
        raise CountryPolicyError(f"unsupported country-policy axis order {order}")
    return order


def _recursive_policy_rows(universe: CountryPolicyUniverse) -> tuple[tuple[CountryPolicyAxisOption, ...], ...]:
    """Production enumerator, deliberately independent of itertools.product."""
    axes = universe.axis_map; order = _universe_axis_order(universe)
    out: list[tuple[CountryPolicyAxisOption, ...]] = []

    def visit(depth: int, prefix: list[CountryPolicyAxisOption]) -> None:
        if depth == len(order):
            out.append(tuple(prefix)); return
        for option in axes[order[depth]]:
            prefix.append(option); visit(depth + 1, prefix); prefix.pop()

    visit(0, [])
    return tuple(out)


def independently_enumerate_policy_option_ids(universe: CountryPolicyUniverse) -> tuple[tuple[str, ...], ...]:
    """Small-reference enumerator used by the acceptance completeness proof."""
    axes = universe.axis_map; order = _universe_axis_order(universe)
    return tuple(tuple(x.option_id for x in row) for row in product(*(axes[name] for name in order)))


def _dominates(a: CountryPolicyCandidate, b: CountryPolicyCandidate,
               objectives: Sequence[CountryPolicyObjective]) -> bool:
    av = a.metric_map; bv = b.metric_map; strict = False
    for objective in objectives:
        x = av[objective.objective_id]; y = bv[objective.objective_id]
        if objective.sense == "maximize":
            if x < y: return False
            strict |= x > y
        else:
            if x > y: return False
            strict |= x < y
    return strict


def exact_country_policy_pareto(candidates: Iterable[CountryPolicyCandidate],
                                objectives: Sequence[CountryPolicyObjective]) -> tuple[CountryPolicyCandidate, ...]:
    rows = tuple(candidates)
    survivors = [x for x in rows if not any(y.policy_id != x.policy_id and _dominates(y, x, objectives) for y in rows)]
    return tuple(sorted(survivors, key=lambda x: x.policy_id))


def finalize_country_policy_search(request: SimpleCountryPolicyRequest,
                     universe: CountryPolicyUniverse,
                     generated_rows: Sequence[Sequence[CountryPolicyAxisOption]],
                     evaluated: Sequence[CountryPolicyCandidate],
                     rejected: Sequence[CountryPolicyRejection]) -> CountryPolicyFrontier:
    if not evaluated:
        first = rejected[0].reason if rejected else "no policy rows generated"
        raise CountryPolicyError(
            f"every policy in the bounded source-derived universe failed closed; first rejection: {first}"
        )
    frontier = exact_country_policy_pareto(evaluated, request.objectives)
    survivor_ids = {x.policy_id for x in frontier}
    archive = tuple(sorted((x for x in evaluated if x.policy_id not in survivor_ids), key=lambda x: x.policy_id))
    generated_ids = tuple(tuple(x.option_id for x in row) for row in generated_rows)
    independent_ids = independently_enumerate_policy_option_ids(universe)
    complete = generated_ids == independent_ids and len(generated_rows) == universe.policy_count
    audit = {
        "axis_order": list(_universe_axis_order(universe)),
        "axis_sizes": {name: len(rows) for name, rows in universe.axes},
        "cartesian_product_size": universe.policy_count,
        "generated_policy_count": len(generated_rows),
        "evaluated_policy_count": len(evaluated),
        "fail_closed_policy_count": len(rejected),
        "independent_enumerator_count": len(independent_ids),
        "independent_enumerator_sha256": sha256(canonical_json(independent_ids).encode()).hexdigest(),
        "production_enumerator_sha256": sha256(canonical_json(generated_ids).encode()).hexdigest(),
        "complete_within_declared_universe": complete,
    }
    if not complete:
        raise CountryPolicyError("production enumeration differs from independent Cartesian reference")
    global_boundaries = {}
    for candidate in evaluated:
        for row in candidate.boundaries:
            token = canonical_json(row); global_boundaries[token] = deepcopy(dict(row))
    blocking_statuses = {
        "SOURCE_PATCHES_NOT_YET_MAPPED_TO_MACRO_ARITHMETIC",
    }
    acceptance_passed = not any(
        str(row.get("status", "")) in blocking_statuses
        for row in global_boundaries.values()
    )
    audit["model_acceptance_passed"] = acceptance_passed
    audit["recommendation_eligible"] = acceptance_passed
    return CountryPolicyFrontier(
        request, universe, frontier, archive,
        tuple(sorted(rejected, key=lambda x: x.policy_id)), audit,
        tuple(global_boundaries[k] for k in sorted(global_boundaries)),
        acceptance_passed, acceptance_passed,
        COUNTRY_POLICY_STATUS if acceptance_passed else COUNTRY_POLICY_BLOCKED_STATUS,
    )

class AutonomousSimpleCountryPolicyEngine:
    """Generate and exhaust a source-derived simple-country Cartesian universe."""

    _DORMANT_MACRO_MODIFIERS = {
        "equipment_conversion_speed",  # no conversion/switch action exists in this universe
        "industry_repair_factor",       # initial sites are undamaged and no damage action exists
    }

    _RESEARCH_SOURCES = frozenset({
        "common/technologies/industry.txt",
        "common/technologies/electronic_mechanical_engineering.txt",
    })
    _BUILDING_ORDER = ("industrial_complex", "arms_factory", "dockyard")
    # Starting effects that are source-preserved but intentionally outside the current
    # bounded domestic policy semantics.  They are never silently discarded: the
    # evaluator retains them as explicit model-boundary rows.
    _BOUNDED_OUTSIDE_INITIAL_EFFECT_KEYS = frozenset({
        "create_equipment_variant",
        "create_operative_leader",
        "add_faction_goal_slot",
    })

    def __init__(self, shared_bridge):
        self.shared = shared_bridge
        self.evaluator = CampaignEvaluator(shared_bridge)
        self.strategic = StrategicTransitionEngine(shared_bridge)
        self._prepared: dict[str, Any] | None = None
        self._event_prefix_split_date: date | None = None

    @staticmethod
    def _dormant_initial_effect(row: Mapping[str, Any], country_tag: str) -> bool:
        """Recognize only ROM start effects irrelevant to this bounded universe."""
        if country_tag != "ROM":
            return False
        origin = str(row.get("origin", "")); key = str(row.get("key", ""))
        history = "history:history/countries/ROM - Romania.txt:baseline"
        return (
            (key == "add_opinion_modifier" and origin.startswith(history + ":if"))
            or (key == "create_equipment_variant" and origin.startswith(history))
        )

    @classmethod
    def _initial_effect_outside_bounded_universe(cls, row: Mapping[str, Any]) -> bool:
        return (
            isinstance(row, Mapping)
            and str(row.get("reason", "")) == "unsupported_effect"
            and str(row.get("key", "")) in cls._BOUNDED_OUTSIDE_INITIAL_EFFECT_KEYS
        )

    @classmethod
    def _fail_closed_initial(cls, country: Mapping[str, Any], *, passive_idea_ids: Iterable[str] = ()) -> None:
        passive = set(map(str, passive_idea_ids))
        tag = str(country.get("country_tag", ""))
        unresolved = [
            row for row in (country.get("unresolved_effects", ()) or ())
            if not (
                isinstance(row, Mapping)
                and (cls._dormant_initial_effect(row, tag)
                     or cls._initial_effect_outside_bounded_universe(row))
            )
        ]
        for row in country.get("resolver_unresolved_effects", ()) or ():
            # Merely resolving an already-active default law must not execute its
            # on_add/on_remove hook. Shared preserves those dormant runtime hooks
            # in the resolver audit; they are not an un-applied starting effect.
            if (isinstance(row, Mapping) and str(row.get("origin_kind")) == "idea"
                    and str(row.get("origin_id")) in passive
                    and str(row.get("key")) in {"on_add", "on_remove"}):
                continue
            unresolved.append(row)
        if unresolved:
            raise CountryPolicyError(
                f"authoritative starting state contains {len(unresolved)} unresolved consequential effect(s)"
            )
        if not country.get("oob_refs"):
            raise CountryPolicyError("simple-country slice requires a source-backed starting OOB reference")
        if not country.get("commander_profiles"):
            raise CountryPolicyError("simple-country slice requires source-backed starting commander materialization")

    @staticmethod
    def _focus_tree_header_text(text: str) -> tuple[str, ...]:
        """Extract focus-tree selector headers without parsing focus bodies.

        The supplied 1.19.2 focus files place tree-selection metadata before the first
        focus/shared-focus assignment.  The scanner is comment/string/brace aware and
        stops as soon as that first top-level content assignment is reached, avoiding a
        second parse of the very large focus bodies already compiled by Shared.
        """
        matches = list(re.finditer(r"(?m)^\s*focus_tree\s*=\s*\{", text))
        out: list[str] = []
        for mi, match in enumerate(matches):
            open_index = match.end() - 1
            limit = matches[mi + 1].start() if mi + 1 < len(matches) else len(text)
            body_start = open_index + 1
            depth = 0; quote = None; escaped = False; comment = False
            first_content = None; close_index = None; i = body_start
            while i < limit:
                ch = text[i]
                if comment:
                    if ch == "\n": comment = False
                    i += 1; continue
                if quote is not None:
                    if escaped: escaped = False
                    elif ch == "\\": escaped = True
                    elif ch == quote: quote = None
                    i += 1; continue
                if ch == "#": comment = True; i += 1; continue
                if ch in {"\"", "'"}: quote = ch; i += 1; continue
                if ch == "{": depth += 1; i += 1; continue
                if ch == "}":
                    if depth == 0:
                        close_index = i; break
                    depth -= 1; i += 1; continue
                if depth == 0 and (ch.isalpha() or ch == "_"):
                    j = i + 1
                    while j < limit and (text[j].isalnum() or text[j] in {"_", ":", ".", "-"}): j += 1
                    token = text[i:j]
                    k = j
                    while k < limit and text[k].isspace(): k += 1
                    if k < limit and text[k] == "=" and token in {"focus", "shared_focus", "joint_focus"}:
                        first_content = i; break
                    i = j; continue
                i += 1
            stop = first_content if first_content is not None else close_index
            if stop is None:
                raise CountryPolicyError("unterminated focus_tree selector header")
            header_body = text[body_start:stop]
            out.append("focus_tree = {\n" + header_body + "\n}\n")
        return tuple(out)

    def _tree_weight(self, block: Any, country: Mapping[str, Any]) -> tuple[float, bool]:
        from hoi4_shared_context.clausewitz import Block
        from hoi4_shared_context.compiler import scalar
        if not isinstance(block, Block):
            return 0.0, False
        raw = scalar(block.getone("factor"), 0.0)
        weight = float(raw) if isinstance(raw, (int, float)) and not isinstance(raw, bool) else 0.0
        unknown = False
        evaluator = StrategicConditionEvaluator(country=country, world={}, shared=self.shared)
        for assignment in block.assignments("modifier"):
            modifier = assignment.value
            if not isinstance(modifier, Block):
                continue
            trigger = Block(tuple(x for x in modifier.items if getattr(x, "key", "").lower() not in {"add", "factor"}))
            tag = str(country.get("country_tag", "")).upper()
            # Several tree selectors use a country-history scripted boolean such
            # as NOR_AAT instead of a literal tag trigger.  Such a namespaced
            # boolean cannot be true in another country's scope.
            foreign_namespaced = any(
                len(str(getattr(x, "key", ""))) > 4
                and str(getattr(x, "key", ""))[:3].isupper()
                and str(getattr(x, "key", ""))[3] == "_"
                and str(getattr(x, "key", ""))[:3] != tag
                and str(getattr(x, "key", "")) not in dict(country.get("variables", {}) or {})
                for x in trigger.items
            )
            result = False if foreign_namespaced else evaluator.eval(trigger)
            if result is None:
                unknown = True; continue
            if result is not True:
                continue
            add = scalar(modifier.getone("add"), None)
            factor = scalar(modifier.getone("factor"), None)
            if isinstance(add, (int, float)) and not isinstance(add, bool):
                weight += float(add)
            if isinstance(factor, (int, float)) and not isinstance(factor, bool):
                weight *= float(factor)
        return weight, unknown

    def _active_focus_sources(self, country: Mapping[str, Any]) -> tuple[str, ...]:
        from hoi4_shared_context.clausewitz import Block
        from hoi4_shared_context.compiler import scalar
        proven: list[tuple[float, bool, str, str]] = []
        unknown: list[str] = []
        for source_file in self.shared.country_compiler.source.iter_files("common/national_focus/"):
            text = source_file.text()
            # Shared-branch fragments may intentionally be syntactically invalid
            # as standalone files. They cannot select a focus tree themselves.
            if "focus_tree" not in text:
                continue
            try:
                headers = self._focus_tree_header_text(text)
                for header in headers:
                    ast = self.shared.country_compiler.parser.parse(header)
                    tree = ast.getone("focus_tree")
                    if not isinstance(tree, Block):
                        continue
                    tree_id = str(scalar(tree.getone("id"), source_file.path))
                    default = scalar(tree.getone("default"), False) is True
                    weight, has_unknown = self._tree_weight(tree.getone("country"), country)
                    if has_unknown:
                        unknown.append(f"{tree_id}@{source_file.path}")
                    if weight > 0:
                        proven.append((weight, default, source_file.path, tree_id))
            except CountryPolicyError:
                raise
            except Exception as exc:
                raise CountryPolicyError(f"cannot parse focus-tree selector header {source_file.path}: {exc}") from exc
        nondefault = [x for x in proven if not x[1]]
        candidates = nondefault or [x for x in proven if x[1]]
        if unknown:
            raise CountryPolicyError(
                "focus-tree selection has unprovable source weight conditions: " + ", ".join(sorted(unknown)[:8])
            )
        if not candidates:
            raise CountryPolicyError("no source focus tree is proven active")
        best = max(x[0] for x in candidates)
        winners = [x for x in candidates if abs(x[0] - best) <= 1e-12]
        if len(winners) != 1:
            raise CountryPolicyError(f"focus-tree selection is ambiguous: {[x[3] for x in winners]}")
        return (winners[0][2],)

    def _focus_options(self, request: SimpleCountryPolicyRequest, country: Mapping[str, Any]) -> tuple[CountryPolicyAxisOption, ...]:
        from hoi4_shared_context.compiler import scalar
        sources = set(self._active_focus_sources(country)); rows = []
        for focus_id, focus in sorted(self.strategic.catalog.focuses.items()):
            if focus.source not in sources:
                continue
            legal, reason = self.strategic._check_focus(focus, country, {}, False)
            cost = scalar(focus.block.getone("cost"), None)
            if legal is not True or not isinstance(cost, (int, float)) or isinstance(cost, bool):
                continue
            days = int(round(float(cost) * self.strategic.catalog.focus_point_days))
            finish = request.start_date + timedelta(days=days)
            if finish > request.end_date:
                continue
            rows.append(CountryPolicyAxisOption(
                "focus", f"focus:{focus_id}",
                {"focus_id": focus_id, "cost": float(cost), "days": days,
                 "completion_date": finish.isoformat()},
                focus.source, reason,
            ))
        out = tuple(rows[:request.bounds.max_focus_choices])
        if not out:
            raise CountryPolicyError("bounded horizon contains no provably legal source focus")
        return out

    def _research_options(self, request: SimpleCountryPolicyRequest, country: Mapping[str, Any]) -> tuple[CountryPolicyAxisOption, ...]:
        ids = tuple(sorted(
            key for key, record in self.shared.timeline.catalog.records.items()
            if record.source in self._RESEARCH_SOURCES
        ))
        generator = BoundedResearchChoiceGenerator(
            self.shared.timeline.catalog,
            ResearchChoicePolicy(ids, request.bounds.max_research_ahead_years),
        )
        generated = generator.generate(country, at_date=request.start_date)
        unique = []
        for row in generated:
            if row.slot == 0 and row.technology_id not in {x.technology_id for x in unique}:
                unique.append(row)
        slots = int(country.get("research_slots", 0) or 0)
        if len(unique) < slots:
            raise CountryPolicyError(f"only {len(unique)} bounded generic technologies available for {slots} slots")
        plans = []
        for offset in range(request.bounds.max_research_schedules):
            selected = unique[offset:offset + slots]
            if len(selected) < slots:
                break
            tasks = []
            for slot, row in enumerate(selected):
                tasks.append({
                    "technology_id": row.technology_id, "slot": slot,
                    "not_before": request.start_date.isoformat(),
                    "bonus_patch_id": None, "research_speed_factor_addition": 0.0,
                    "mio_organization_id": None,
                })
            label = "+".join(x.technology_id for x in selected)
            plans.append(CountryPolicyAxisOption(
                "research", f"research:{label}", {"tasks": tasks},
                "+".join(sorted({x.source for x in selected})),
                "all tasks pass source prerequisite/year and free-slot generation",
            ))
        if not plans:
            raise CountryPolicyError("no complete bounded research schedule generated")
        return tuple(plans)

    @staticmethod
    def _source_line(block: Any) -> int:
        lines = [int(getattr(x, "line", 10**9)) for x in getattr(block, "items", ())]
        return min(lines) if lines else 10**9

    def _law_options(self, request: SimpleCountryPolicyRequest, country: Mapping[str, Any],
                     active_laws: Mapping[str, str]) -> tuple[CountryPolicyAxisOption, ...]:
        current = active_laws.get("trade_laws")
        if not current:
            raise CountryPolicyError("source law catalog has no default trade law")
        current_spec = self.strategic.catalog.laws[current]
        rows = [CountryPolicyAxisOption(
            "law", f"law:retain:{current}",
            {"action": "retain", "law_id": current, "group": current_spec.group, "cost": 0.0},
            current_spec.source, "source default retained",
        )]
        alternatives = []
        evaluator = StrategicConditionEvaluator(country=country, world={}, shared=self.shared)
        for law_id, spec in self.strategic.catalog.laws.items():
            if spec.group != "trade_laws" or law_id == current or spec.cost is None:
                continue
            available = spec.block.getone("available")
            legal = evaluator.eval(available) if available is not None else True
            if legal is True:
                alternatives.append((self._source_line(spec.block), law_id, spec))
        for _, law_id, spec in sorted(alternatives):
            rows.append(CountryPolicyAxisOption(
                "law", f"law:change:{law_id}",
                {"action": "change", "law_id": law_id, "group": spec.group, "cost": float(spec.cost)},
                spec.source, "availability trigger proven; final PP gate delegated to StrategicTransitionEngine",
            ))
        out = tuple(rows[:request.bounds.max_law_choices])
        if not out:
            raise CountryPolicyError("no bounded law choice generated")
        return out

    def _construction_options(self, request: SimpleCountryPolicyRequest,
                              sites: Sequence[Mapping[str, Any]]) -> tuple[CountryPolicyAxisOption, ...]:
        rows = []
        for site in sites:
            if int(site.get("free_shared_slots", 0) or 0) <= 0:
                continue
            caps = dict(site.get("building_caps", {}) or {})
            for building_id in self._BUILDING_ORDER:
                cap = caps.get(building_id)
                if not isinstance(cap, Mapping) or not bool(cap.get("shares_slots", False)):
                    continue
                if bool(cap.get("only_coastal", False)) and not bool(site.get("coastal", False)):
                    continue
                maximum = cap.get("state_max")
                if maximum is not None and int(cap.get("current_level", 0) or 0) >= int(maximum):
                    continue
                state_id = int(site["state_id"])
                rows.append(CountryPolicyAxisOption(
                    "construction", f"construction:{building_id}:state{state_id}",
                    {"order_id": f"autonomous-{building_id}-state{state_id}",
                     "building_id": building_id, "quantity": 1,
                     "infrastructure_level": int(site.get("infrastructure_level", 0) or 0),
                     "state_id": state_id, "start_date": request.start_date.isoformat()},
                    str(site.get("source_file", "history/states")),
                    "ownership/core/coastal/state-cap/shared-slot legality proven from source site catalog",
                ))
        out = tuple(rows[:request.bounds.max_construction_choices])
        if not out:
            raise CountryPolicyError("no legal source construction placement is available")
        return out

    def _resolved_equipment(self, equipment_id: str) -> tuple[dict[str, Any], str]:
        catalog = {
            str(x.get("id")): x for x in self.shared.compact.get("records", {}).get("equipment", ())
            if isinstance(x, Mapping) and x.get("id")
        }
        visiting: set[str] = set()

        def resolve(item_id: str) -> dict[str, Any]:
            if item_id in visiting:
                raise CountryPolicyError(f"equipment inheritance cycle at {item_id}")
            row = catalog.get(item_id)
            if row is None:
                raise CountryPolicyError(f"technology enables unknown equipment {item_id}")
            visiting.add(item_id); data = dict(row.get("data", {}) or {}); out = {}
            for parent_key in ("archetype", "parent"):
                parent = data.get(parent_key)
                if parent and str(parent) != item_id and str(parent) in catalog:
                    out.update(resolve(str(parent)))
            out.update(data); visiting.remove(item_id); return out

        data = resolve(equipment_id)
        return data, str(catalog[equipment_id].get("source", "compiled equipment catalog"))

    def _production_options(self, request: SimpleCountryPolicyRequest, country: Mapping[str, Any],
                            military_factories: int) -> tuple[CountryPolicyAxisOption, ...]:
        if military_factories < 1:
            raise CountryPolicyError("simple-country production slice requires at least one starting military factory")
        unlocked: set[str] = set()
        for technology_id in country.get("technologies", ()) or ():
            record = self.shared.timeline.catalog.records.get(str(technology_id))
            if record is not None:
                unlocked.update(map(str, record.enables_equipment))
        concrete_ids = {
            str(x.get("id")) for x in self.shared.compact.get("records", {}).get("equipment", ())
            if isinstance(x, Mapping) and x.get("id")
        }
        # Technology records also expose role-specific alias IDs used by the
        # designer layer (for example SPG/SPAA/TD chassis and mission airframe
        # aliases).  Only concrete compiled equipment rows have standalone source
        # IC/resource vectors suitable for this base-equipment production axis.
        rows = []
        for equipment_id in sorted(unlocked & concrete_ids):
            data, source = self._resolved_equipment(equipment_id)
            cost = data.get("build_cost_ic")
            if isinstance(cost, bool) or not isinstance(cost, (int, float)) or float(cost) <= 0:
                continue
            resources = data.get("resources", {}) or {}
            if not isinstance(resources, Mapping):
                raise CountryPolicyError(f"equipment {equipment_id} has non-mapping resource requirements")
            resource_map = {str(k): _finite(v, f"{equipment_id}.resources.{k}") for k, v in resources.items() if float(v) > 0}
            rows.append(CountryPolicyAxisOption(
                "production", f"production:{equipment_id}",
                {"line_id": f"autonomous-{equipment_id}", "equipment_id": equipment_id,
                 "unit_ic": float(cost), "factories": int(military_factories),
                 "resources_per_unit": resource_map, "factory_type": "mil",
                 "start_date": request.start_date.isoformat()},
                source, "equipment is unlocked by authoritative starting technology and has source IC/resources",
            ))
        out = tuple(rows[:request.bounds.max_production_choices])
        if not out:
            raise CountryPolicyError("no source-costed starting equipment is available for production")
        return out

    @staticmethod
    def _policy_phase_request(request: SimpleCountryPolicyRequest, start_date: date) -> SimpleCountryPolicyRequest:
        return SimpleCountryPolicyRequest(
            request.country_tag, start_date, request.end_date, request.objectives,
            request.bounds, request.enabled_dlcs, request.scenario_seed,
        )

    def _starting_event_options(self, request: SimpleCountryPolicyRequest,
                                initial: Mapping[str, Any]) -> tuple[
                                    tuple[CountryPolicyAxisOption, ...], date | None, dict[str, Any]
                                ]:
        state = self.shared.CountryState.from_dict(initial)
        due_rows = []
        for schedule in state.scheduled_country_events:
            due = self.shared.country_event_runtime.materialize_due_date(
                schedule, scenario_seed=request.scenario_seed,
            )
            if request.start_date <= due <= request.end_date:
                due_rows.append((due, schedule))
        if not due_rows:
            return (), None, {}
        if len(due_rows) != 1:
            raise CountryPolicyError(
                "event-bearing simple-country slice requires exactly one starting schedule inside the horizon; "
                f"found {len(due_rows)}"
            )
        due, schedule = due_rows[0]
        if due >= request.end_date:
            raise CountryPolicyError("scheduled event leaves no subsequent policy-evaluation day inside the horizon")
        event_id = str(schedule["event_id"])
        definition = self.shared.country_event_runtime.catalog.get(event_id)
        if definition.hidden or not definition.options:
            raise CountryPolicyError("starting event must be a visible source event with explicit player options")
        source_options = tuple(option.name for option in definition.options)
        legal = self.shared.country_event_runtime.legal_options(state, event_id, current_date=due)
        if legal != source_options:
            raise CountryPolicyError(
                f"event {event_id} option availability is not fully provable; "
                f"source={list(source_options)} legal={list(legal)}"
            )
        rows = []; previews = {}
        for option_name in legal:
            option_id = f"event:{event_id}:{option_name}"
            bridge = SourceCountryEventBridge(
                self.shared, scenario_seed=request.scenario_seed,
                option_policy={event_id: option_name},
            )
            preview = bridge.run(
                country_state=initial, start_date=request.start_date, end_date=due,
            )
            audit = list(preview.final_state.get("country_event_audit", ()) or ())
            selected = [x for x in audit if x.get("script_event_id") == event_id]
            if len(selected) != 1 or selected[0].get("selected_option") != option_name:
                raise CountryPolicyError(f"event option {option_name} was not applied exactly once")
            previews[option_id] = preview
            rows.append(CountryPolicyAxisOption(
                "event", option_id,
                {"event_id": event_id, "schedule_id": str(schedule["schedule_id"]),
                 "option_name": option_name, "due_date": due.isoformat()},
                definition.source,
                "starting schedule due date materialized from source; trigger and all player options proven by Shared",
            ))
        return tuple(rows), due, previews

    def _downstream_axes(self, request: SimpleCountryPolicyRequest, country: Mapping[str, Any],
                         active_laws: Mapping[str, str], sites: Sequence[Mapping[str, Any]],
                         military_factories: int) -> tuple[tuple[str, tuple[CountryPolicyAxisOption, ...]], ...]:
        return (
            ("focus", self._focus_options(request, country)),
            ("research", self._research_options(request, country)),
            ("law", self._law_options(request, country, active_laws)),
            ("construction", self._construction_options(request, sites)),
            ("production", self._production_options(request, country, military_factories)),
        )

    @staticmethod
    def _initial_context(country: Mapping[str, Any], baseline: StartingForceBaseline,
                         economy: Any) -> dict[str, Any]:
        return {
            "game_version": country.get("game_version"),
            "source_set_sha256": country.get("source_set_sha256"),
            "country_state_fingerprint": country.get("fingerprint"),
            "oob_refs": deepcopy(dict(country.get("oob_refs", {}) or {})),
            "commander_profiles": deepcopy(list(country.get("commander_profiles", ()) or ())),
            "scheduled_country_events": deepcopy(list(country.get("scheduled_country_events", ()) or ())),
            "research_slots": int(country.get("research_slots", 0) or 0),
            "technologies": list(country.get("technologies", ()) or ()),
            "starting_economy": {
                "civilian_factories": int(economy.civilian_factories),
                "military_factories": int(economy.military_factories),
                "dockyards": int(economy.dockyards),
            },
            "force_baseline": baseline.to_dict(),
        }

    def generate_universe(self, request: SimpleCountryPolicyRequest) -> CountryPolicyUniverse:
        base = self.shared.compile_country(request.country_request())
        self._fail_closed_initial(base)
        active_laws = self.strategic.catalog.default_laws()
        initial = self.shared.compile_strategy_state(
            request.country_request(), target_date=request.start_date,
            add_ideas=tuple(sorted(active_laws.values())), focus_effect_policy="record_only",
        )
        self._fail_closed_initial(initial, passive_idea_ids=active_laws.values())
        economy = self.shared.initial_economy(request.country_tag)
        sites = self.shared.construction_site_catalog(request.country_tag)
        compiler = ForceBaselineCompiler(self.shared.hoi4_source, self.shared.compact)
        try:
            baseline = compiler.compile(initial, {"active_laws": active_laws})
        finally:
            compiler.close()
        event_options, event_due, event_previews = self._starting_event_options(request, initial)
        policy_request = self._policy_phase_request(
            request, event_due + timedelta(days=1) if event_due is not None else request.start_date,
        )
        if event_options:
            downstream = None
            for event_option in event_options:
                branch_country = event_previews[event_option.option_id].final_state["country_state"]
                self._fail_closed_initial(branch_country, passive_idea_ids=active_laws.values())
                branch_axes = self._downstream_axes(
                    policy_request, branch_country, active_laws, sites, int(economy.military_factories),
                )
                if downstream is None:
                    downstream = branch_axes
                elif canonical_json({k:[x.to_dict() for x in v] for k,v in branch_axes}) != canonical_json(
                        {k:[x.to_dict() for x in v] for k,v in downstream}):
                    raise CountryPolicyError(
                        "event branches produce different downstream action universes; conditional axes are not represented"
                    )
            axes = (("event", event_options),) + tuple(downstream or ())
        else:
            event_bridge = SourceCountryEventBridge(self.shared, scenario_seed=request.scenario_seed)
            event_result = event_bridge.run(
                country_state=initial, start_date=request.start_date, end_date=request.end_date,
            )
            if event_result.event_count:
                raise CountryPolicyError("scheduled source event was not exposed as an explicit event axis")
            axes = self._downstream_axes(
                policy_request, initial, active_laws, sites, int(economy.military_factories),
            )
            event_previews = {"no_event": event_result}
        initial_context = self._initial_context(initial, baseline, economy)
        if event_due is not None:
            initial_context["event_decision_date"] = event_due.isoformat()
            initial_context["policy_evaluation_start_date"] = policy_request.start_date.isoformat()
        universe = CountryPolicyUniverse(
            request.country_tag, request.start_date.isoformat(), request.end_date.isoformat(),
            str(initial.get("fingerprint", "")), initial_context, axes,
        )
        if universe.policy_count > request.bounds.max_policies:
            raise CountryPolicyError(
                f"source-derived universe has {universe.policy_count} policies, exceeding max_policies={request.bounds.max_policies}"
            )
        self._prepared = {
            "request": request, "universe_fingerprint": universe.fingerprint,
            "initial": initial, "active_laws": dict(active_laws), "baseline": baseline,
            "economy": economy, "sites": tuple(deepcopy(dict(x)) for x in sites),
            "event_due": event_due, "event_previews": event_previews,
            "policy_request": policy_request,
        }
        return universe

    @staticmethod
    def _policy_id(options: Sequence[CountryPolicyAxisOption]) -> str:
        raw = [(x.axis, x.option_id) for x in options]
        return "policy-" + sha256(canonical_json(raw).encode()).hexdigest()[:20]

    def _build_plan(self, request: SimpleCountryPolicyRequest,
                    options: Sequence[CountryPolicyAxisOption]) -> Plan:
        policy_request = (self._prepared or {}).get("policy_request", request)
        action_start = policy_request.start_date
        by_axis = {x.axis: x for x in options}; policy_id = self._policy_id(options)
        focus = by_axis["focus"].payload
        research = by_axis["research"].payload
        law = by_axis["law"].payload
        construction = by_axis["construction"].payload
        production = by_axis["production"].payload
        ratio = None
        initial = self._prepared["initial"] if self._prepared else {}
        for patch in initial.get("modifier_patches", ()) or ():
            if patch.get("consumer") == "macro_oracle" and patch.get("key") == "consumer_goods_expected_value":
                value = patch.get("value")
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    ratio = float(value) if ratio is None else ratio + float(value)
        if ratio is None:
            raise CountryPolicyError("active source economy law did not resolve a consumer-goods ratio")
        actions = [
            CampaignAction(
                f"{policy_id}-focus", action_start, "focus",
                {"focus_id": focus["focus_id"], "expected_completion_date": focus["completion_date"]},
                provenance="autonomous_source_policy",
            ),
            CampaignAction(
                f"{policy_id}-research", action_start, "research_schedule",
                {"end_date": request.end_date.isoformat(), "tasks": deepcopy(list(research["tasks"])),
                 "events": [], "enforce_path_prerequisites": True},
                provenance="autonomous_source_policy",
            ),
            CampaignAction(
                f"{policy_id}-macro", action_start, "macro_strategy",
                {"start_date": action_start.isoformat(), "end_date": request.end_date.isoformat(),
                 "consumer_goods_ratio": ratio, "trade_factory_cost": 0,
                 "construction": [deepcopy(dict(construction))],
                 "production_lines": [deepcopy(dict(production))], "stockpiles": {},
                 "oil_for_fuel": 0.0, "fuel_consumption_per_day": 0.0, "trade_imports": []},
                provenance="autonomous_source_policy",
            ),
        ]
        if law["action"] == "change":
            actions.append(CampaignAction(
                f"{policy_id}-law", request.end_date, "political_action",
                {"action_type": "law", "id": law["law_id"]},
                provenance="autonomous_source_policy",
            ))
        scenario = Scenario(
            f"autonomous-{request.country_tag}-{request.start_date.isoformat()}-{request.end_date.isoformat()}",
            request.country_tag, action_start, request.end_date,
            request.country_request(), (request.end_date,), (),
        )
        return Plan(policy_id, scenario, tuple(sorted(actions, key=lambda x: (x.date, x.action_id))), metadata={
            "country_policy_version": COUNTRY_POLICY_VERSION,
            "source_generated_option_ids": [x.option_id for x in options],
        })

    def _event_result_for_policy(self, request: SimpleCountryPolicyRequest,
                                 event_option: CountryPolicyAxisOption | None):
        previews = (self._prepared or {}).get("event_previews", {})
        if event_option is None:
            if self._event_prefix_split_date is not None:
                raise CountryPolicyError("event-prefix resume split requires an event-bearing universe")
            return previews["no_event"]
        uninterrupted = previews[event_option.option_id]
        if self._event_prefix_split_date is None:
            return uninterrupted
        due = parse_date(event_option.payload["due_date"]); split = self._event_prefix_split_date
        if split < request.start_date or split >= due:
            raise CountryPolicyError("event-prefix resume split must be on or after start and before event due date")
        event_id = str(event_option.payload["event_id"])
        option_name = str(event_option.payload["option_name"])
        bridge = SourceCountryEventBridge(
            self.shared, scenario_seed=request.scenario_seed,
            option_policy={event_id: option_name},
        )
        prefix = bridge.run(
            country_state=self._prepared["initial"],
            start_date=request.start_date, end_date=split,
        )
        serialized = json.loads(canonical_json(prefix.final_state))
        resumed = bridge.run(
            country_state=serialized["country_state"],
            start_date=split + timedelta(days=1), end_date=due,
            initial_campaign_state=serialized,
        )
        if canonical_json(resumed.final_state) != canonical_json(uninterrupted.final_state):
            raise CountryPolicyError("serialized/resumed event prefix differs from uninterrupted exact state")
        return resumed

    def _prohibited_boundaries(self, boundaries: Sequence[Mapping[str, Any]]) -> tuple[Mapping[str, Any], ...]:
        prohibited = {
            "UNRESOLVED_RUNTIME_OR_UNSUPPORTED", "UNRESOLVED_RUNTIME_OR_TARGET_DEPENDENT",
            "SOURCE_EFFECT_NOT_YET_TRANSITIONED", "CONDITION_NOT_PROVABLE_EFFECT_NOT_APPLIED",
            "EXPLICIT_UNKNOWN_GATE_OVERRIDE", "SOURCE_STATE_SCOPE_NOT_YET_TRANSITIONED",
        }
        passive = set((self._prepared or {}).get("active_laws", {}).values())
        out = []
        for row in boundaries:
            if str(row.get("status", "")) not in prohibited:
                continue
            detail = str(row.get("detail", ""))
            dormant_default_hook = (
                str(row.get("boundary_id", "")).startswith("initial-resolver-unresolved-")
                and "'key': 'on_add'" in detail
                and any(f"'origin_id': '{idea_id}'" in detail for idea_id in passive)
            )
            bounded_initial_effect = False
            if str(row.get("boundary_id", "")).startswith("initial-unresolved-"):
                bounded_initial_effect = any(
                    f"'key': '{key}'" in detail
                    for key in self._BOUNDED_OUTSIDE_INITIAL_EFFECT_KEYS
                )
                # Retain the pre-existing Romania diplomacy exclusion.
                if (str((self._prepared or {}).get("initial", {}).get("country_tag", "")) == "ROM"
                        and "history:history/countries/ROM - Romania.txt:baseline" in detail
                        and "'key': 'add_opinion_modifier'" in detail):
                    bounded_initial_effect = True
            if not dormant_default_hook and not bounded_initial_effect:
                out.append(row)
        return tuple(out)

    @staticmethod
    def _updated_sites(sites: Sequence[Mapping[str, Any]], construction: Mapping[str, Any],
                       macro_continuation: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
        out = [deepcopy(dict(x)) for x in sites]
        order_id = str(construction["order_id"])
        remaining = int(dict(macro_continuation.get("construction_remaining", {}) or {}).get(order_id, 1))
        completed = max(0, int(construction.get("quantity", 1)) - remaining)
        if completed:
            target = next((x for x in out if int(x["state_id"]) == int(construction["state_id"])), None)
            if target is None:
                raise CountryPolicyError("construction continuation lost its source placement state")
            building = str(construction["building_id"])
            levels = dict(target.get("building_levels", {}) or {})
            levels[building] = int(levels.get(building, 0)) + completed
            target["building_levels"] = dict(sorted(levels.items()))
            target["shared_slots_used"] = int(target["shared_slots_used"]) + completed
            target["free_shared_slots"] = int(target["free_shared_slots"]) - completed
            caps = deepcopy(dict(target.get("building_caps", {}) or {}))
            if building in caps:
                caps[building]["current_level"] = int(caps[building].get("current_level", 0)) + completed
            target["building_caps"] = caps
        return tuple(out)

    @staticmethod
    def _chronology(plan: Plan, evaluation: Any, event_result: Any,
                    force_result: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
        rows = [{"date": x.date.isoformat(), "phase": "start_of_day", "kind": f"action:{x.kind}",
                 "id": x.action_id, "owner": "campaign_orchestrator"} for x in plan.actions]
        for item in (evaluation.strategic_result or {}).get("focus_events", ()) or ():
            rows.append({"date": item["completion_date"], "phase": "start_of_day", "kind": "focus_completed",
                         "id": item["focus_id"], "owner": "strategic_transition"})
        for segment in evaluation.research_results:
            for item in segment.get("completed_research", ()) or ():
                rows.append({"date": item["completion_date"], "phase": "end_of_day", "kind": "research_completed",
                             "id": item["technology_id"], "owner": "shared_research_timeline"})
        for item in event_result.final_state.get("country_event_audit", ()) or ():
            rows.append({"date": item["date"], "phase": "start_of_day", "kind": item["kind"],
                         "id": item["event_id"], "owner": "shared_country_event_runtime"})
        for item in force_result.get("deployment_log", ()) or ():
            rows.append({"date": item["date"], "phase": "end_of_day", "kind": "force_deployed",
                         "id": item["unit_id"], "owner": "continuous_force_ledger"})
        rows.append({"date": plan.scenario.start_date.isoformat(), "phase": "continuous", "kind": "macro_force_span",
                     "id": f"{plan.scenario.start_date.isoformat()}..{plan.scenario.end_date.isoformat()}",
                     "owner": "shared_macro+continuous_force_ledger"})
        phase_order = {"start_of_day": 0, "continuous": 1, "end_of_day": 2}
        return tuple(sorted(rows, key=lambda x: (x["date"], phase_order[x["phase"]], x["kind"], x["id"])))

    @staticmethod
    def _metric_values(evaluation: Any, force_result: Mapping[str, Any],
                       objectives: Sequence[CountryPolicyObjective]) -> tuple[tuple[str, float], ...]:
        macro = evaluation.macro_result or {}
        strategic = evaluation.strategic_result or {}
        research_count = sum(len(x.get("completed_research", ()) or ()) for x in evaluation.research_results)
        stock = dict(macro.get("stockpiles", {}) or {})
        continuation = dict(macro.get("continuation_state", {}) or {})
        progress = sum(float(x) for x in dict(continuation.get("construction_progress", {}) or {}).values())
        values = {
            "completed_focuses": float(len(strategic.get("focus_events", ()) or ())),
            "completed_research": float(research_count),
            "final_civilian_factories": float(macro.get("final_civ", 0.0)),
            "final_military_factories": float(macro.get("final_mil", 0.0)),
            "final_dockyards": float(macro.get("final_dockyards", 0.0)),
            "total_produced_equipment": float(sum(float(x) for x in stock.values())),
            "final_free_manpower": float(force_result.get("final_free_manpower", 0.0)),
            "final_political_power": float(strategic.get("final_political_power", 0.0)),
            "remaining_construction_progress": float(progress),
        }
        return tuple((x.objective_id, values[x.metric]) for x in objectives)

    def evaluate_policy(self, request: SimpleCountryPolicyRequest, universe: CountryPolicyUniverse,
                        options: Sequence[CountryPolicyAxisOption]) -> CountryPolicyCandidate:
        if self._prepared is None or self._prepared["universe_fingerprint"] != universe.fingerprint:
            raise CountryPolicyError("evaluate_policy requires the universe prepared by this engine instance")
        if tuple(x.axis for x in options) != _universe_axis_order(universe):
            raise CountryPolicyError("policy options do not match the universe's canonical axes")
        by_axis = {x.axis: x for x in options}
        event_result = self._event_result_for_policy(request, by_axis.get("event"))
        # Rehydrate once at the component boundary so a serialized resume and an
        # uninterrupted CountryState have the same canonical derived fingerprint.
        event_country = self.shared.CountryState.from_dict(
            event_result.final_state["country_state"]
        ).to_dict()
        plan = self._build_plan(request, options)
        evaluation = self.evaluator.evaluate(plan, event_country)
        boundary_rows = tuple(x.to_dict() for x in evaluation.boundaries)
        bad = self._prohibited_boundaries(boundary_rows)
        if bad:
            raise CountryPolicyError(f"policy reaches unsupported consequential boundary: {bad[0]}")
        macro = evaluation.macro_result
        if not isinstance(macro, Mapping):
            raise CountryPolicyError("policy evaluation did not produce Macro state")
        force_engine = ContinuousForceLedger.from_compact(self.shared.compact)
        force_state = force_engine.initialize(
            baseline=self._prepared["baseline"], start_date=plan.scenario.start_date,
            training_orders=(), initial_stockpile={}, replacements_first=True,
        )
        force_state = force_engine.advance(
            force_state, baseline=self._prepared["baseline"], end_date=request.end_date,
            equipment_flows=equipment_flows_from_macro_history(macro.get("history", ()) or ()),
            demand_events=(), policy_changes=(),
        )
        force_result_obj = force_engine.result(force_state, baseline=self._prepared["baseline"])
        force_result = force_result_obj.to_dict()
        macro_continuation = deepcopy(dict(macro.get("continuation_state", {}) or {}))
        final_sites = self._updated_sites(
            self._prepared["sites"], by_axis["construction"].payload, macro_continuation,
        )
        final_snapshot = evaluation.snapshots[-1]
        research_continuation = {}
        if evaluation.research_results:
            research_continuation = deepcopy(dict(evaluation.research_results[-1].get("continuation_state", {}) or {}))
        event_state = deepcopy(dict(event_result.final_state))
        event_state.setdefault("country_event_audit", [])
        event_state["processed_through"] = event_result.processed_through
        if "event" in by_axis:
            event_state["country_state"] = deepcopy(dict(final_snapshot.country))
        continuation = {
            "continuation_version": COUNTRY_POLICY_VERSION,
            "next_date": (request.end_date + timedelta(days=1)).isoformat(),
            "country_state": deepcopy(dict(final_snapshot.country)),
            "country_markers": deepcopy(dict(final_snapshot.markers)),
            "commander_profiles": deepcopy(list(final_snapshot.country.get("commander_profiles", ()) or ())),
            "oob_refs": deepcopy(dict(final_snapshot.country.get("oob_refs", {}) or {})),
            "source_event_state": event_state,
            "research_continuation": research_continuation,
            "macro_continuation": macro_continuation,
            "force_continuation": force_state.to_dict(),
            "construction_sites": list(final_sites),
            "policy_option_ids": {x.axis: x.option_id for x in options},
        }
        unsupported = tuple(sorted(set(macro.get("unsupported_macro_modifier_keys", ()) or ())))
        dormant = tuple(x for x in unsupported if x in self._DORMANT_MACRO_MODIFIERS)
        consequential = tuple(x for x in unsupported if x not in self._DORMANT_MACRO_MODIFIERS)
        model_boundaries = []
        for row in boundary_rows:
            if row in bad or str(row.get("status", "")) == "SOURCE_PATCHES_NOT_YET_MAPPED_TO_MACRO_ARITHMETIC":
                continue
            detail = str(row.get("detail", ""))
            initial_outside = (
                str(row.get("boundary_id", "")).startswith("initial-unresolved-")
                and any(f"'key': '{key}'" in detail for key in self._BOUNDED_OUTSIDE_INITIAL_EFFECT_KEYS)
            )
            rom_diplomacy_outside = (
                request.country_tag == "ROM"
                and str(row.get("boundary_id", "")).startswith("initial-unresolved-")
                and "history:history/countries/ROM - Romania.txt:baseline" in detail
                and "'key': 'add_opinion_modifier'" in detail
            )
            if initial_outside or rom_diplomacy_outside:
                converted = deepcopy(dict(row))
                converted["status"] = "SOURCE_EFFECT_OUTSIDE_REPRESENTED_ACTION_UNIVERSE"
                converted["detail"] = (
                    "Source starting effect is preserved but intentionally excluded from the current "
                    "bounded domestic focus/research/law/construction/base-equipment production policy semantics."
                )
                model_boundaries.append(converted)
            else:
                model_boundaries.append(row)
        if dormant:
            model_boundaries.append({
                "boundary_id": f"{plan.plan_id}-macro-dormant",
                "category": "macro", "status": "SOURCE_MODIFIER_OUTSIDE_REPRESENTED_ACTION_UNIVERSE",
                "detail": f"Preserved but mechanically dormant in this policy universe: {list(dormant)}",
                "action_id": None, "source": "Shared normalized macro modifier ledger",
            })
        if consequential:
            model_boundaries.append({
                "boundary_id": f"{plan.plan_id}-macro-unmapped",
                "category": "macro", "status": "SOURCE_PATCHES_NOT_YET_MAPPED_TO_MACRO_ARITHMETIC",
                "detail": f"Preserved consequential source Macro modifier keys outside current arithmetic: {list(consequential)}",
                "action_id": None, "source": "Shared normalized macro modifier ledger",
            })
        metrics = self._metric_values(evaluation, force_result, request.objectives)
        chronology = self._chronology(plan, evaluation, event_result, force_result)
        evaluation_fingerprint = evaluation.fingerprint
        if "event" in by_axis:
            # Full PlanEvaluation contains internal recompilation-ledger ordering
            # that is not part of CountryPolicyFrontier state. Freeze the exact
            # event-policy projection that the frontier actually resumes.
            evaluation_fingerprint = "countrypolicyeval-" + sha256(canonical_json({
                "plan_fingerprint": plan.fingerprint,
                "event_country": event_country,
                "metrics": dict(metrics),
                "chronology": chronology,
                "continuation": continuation,
                "boundaries": model_boundaries,
                "status": evaluation.status,
            }).encode()).hexdigest()[:24]
        return CountryPolicyCandidate(
            plan.plan_id, tuple((x.axis, x.option_id) for x in options),
            metrics, plan.to_dict(), evaluation_fingerprint,
            chronology, continuation, tuple(model_boundaries),
        )

    def _search_universe(self, request: SimpleCountryPolicyRequest,
                         universe: CountryPolicyUniverse) -> CountryPolicyFrontier:
        generated_rows = _recursive_policy_rows(universe)
        evaluated, rejected = self._evaluate_policy_rows(request, universe, generated_rows)
        return self._finalize_search(request, universe, generated_rows, evaluated, rejected)

    def _evaluate_policy_rows(self, request: SimpleCountryPolicyRequest,
                              universe: CountryPolicyUniverse,
                              rows: Sequence[Sequence[CountryPolicyAxisOption]]) -> tuple[
                                  list[CountryPolicyCandidate], list[CountryPolicyRejection]
                              ]:
        evaluated: list[CountryPolicyCandidate] = []
        rejected: list[CountryPolicyRejection] = []
        for options in rows:
            policy_id = self._policy_id(options)
            try:
                evaluated.append(self.evaluate_policy(request, universe, options))
            except (CampaignModelError, ValueError) as exc:
                rejected.append(CountryPolicyRejection(
                    policy_id, tuple((x.axis, x.option_id) for x in options), str(exc),
                ))
        return evaluated, rejected

    def _finalize_search(self, request: SimpleCountryPolicyRequest,
                         universe: CountryPolicyUniverse,
                         generated_rows: Sequence[Sequence[CountryPolicyAxisOption]],
                         evaluated: Sequence[CountryPolicyCandidate],
                         rejected: Sequence[CountryPolicyRejection]) -> CountryPolicyFrontier:
        return finalize_country_policy_search(
            request, universe, generated_rows, evaluated, rejected,
        )

    @staticmethod
    def _candidate_from_dict(raw: Mapping[str, Any]) -> CountryPolicyCandidate:
        return CountryPolicyCandidate(
            str(raw["policy_id"]),
            tuple((str(k), str(v)) for k, v in dict(raw["option_ids"]).items()),
            tuple((str(k), float(v)) for k, v in dict(raw["metrics"]).items()),
            deepcopy(dict(raw["plan"])), str(raw["evaluation_fingerprint"]),
            tuple(deepcopy(dict(x)) for x in raw["chronology"]),
            deepcopy(dict(raw["continuation_state"])),
            tuple(deepcopy(dict(x)) for x in raw["boundaries"]),
        )

    @staticmethod
    def _rejection_from_dict(raw: Mapping[str, Any]) -> CountryPolicyRejection:
        return CountryPolicyRejection(
            str(raw["policy_id"]),
            tuple((str(k), str(v)) for k, v in dict(raw["option_ids"]).items()),
            str(raw["reason"]),
        )

    def search(self, request: SimpleCountryPolicyRequest, *,
               event_prefix_split_date: date | str | None = None) -> CountryPolicyFrontier:
        self._event_prefix_split_date = (
            parse_date(event_prefix_split_date) if event_prefix_split_date is not None else None
        )
        universe = self.generate_universe(request)
        return self._search_universe(request, universe)

    def search_event_resume_pair(self, request: SimpleCountryPolicyRequest, *,
                                 split_date: date | str) -> tuple[CountryPolicyFrontier, CountryPolicyFrontier]:
        """Evaluate one prepared universe through uninterrupted and resumed event prefixes."""
        self._event_prefix_split_date = None
        universe = self.generate_universe(request)
        if "event" not in universe.axis_map:
            raise CountryPolicyError("event resume equivalence requires an event-bearing universe")
        uninterrupted = self._search_universe(request, universe)
        self._event_prefix_split_date = parse_date(split_date)
        resumed = self._search_universe(request, universe)
        return uninterrupted, resumed

    def search_ordinary_resume_pair(self, request: SimpleCountryPolicyRequest, *,
                                    checkpoint_after: int) -> tuple[CountryPolicyFrontier, CountryPolicyFrontier]:
        """Compare uninterrupted search with an exact serialized policy-boundary resume."""
        self._event_prefix_split_date = None
        universe = self.generate_universe(request)
        if "event" in universe.axis_map:
            raise CountryPolicyError("ordinary policy-boundary resume requires a non-event universe")
        generated_rows = _recursive_policy_rows(universe)
        if (isinstance(checkpoint_after, bool) or not isinstance(checkpoint_after, int)
                or checkpoint_after < 1 or checkpoint_after >= len(generated_rows)):
            raise CountryPolicyError("checkpoint_after must split the generated policy rows")

        uninterrupted = self._search_universe(request, universe)
        prefix_evaluated, prefix_rejected = self._evaluate_policy_rows(
            request, universe, generated_rows[:checkpoint_after],
        )
        checkpoint = json.loads(canonical_json({
            "universe_fingerprint": universe.fingerprint,
            "next_policy_index": checkpoint_after,
            "evaluated": [row.to_dict(include_fingerprint=False) for row in prefix_evaluated],
            "rejected": [row.to_dict() for row in prefix_rejected],
        }))
        if checkpoint["universe_fingerprint"] != universe.fingerprint:
            raise CountryPolicyError("serialized policy checkpoint universe fingerprint mismatch")
        next_index = int(checkpoint["next_policy_index"])
        evaluated = [self._candidate_from_dict(row) for row in checkpoint["evaluated"]]
        rejected = [self._rejection_from_dict(row) for row in checkpoint["rejected"]]
        tail_evaluated, tail_rejected = self._evaluate_policy_rows(
            request, universe, generated_rows[next_index:],
        )
        evaluated.extend(tail_evaluated); rejected.extend(tail_rejected)
        resumed = self._finalize_search(request, universe, generated_rows, evaluated, rejected)
        return uninterrupted, resumed

