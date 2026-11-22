

from __future__ import annotations

"""Rolling focus-path extension for autonomous country policy search.

This module is the first bridge between the source-autonomous CountryPolicy engine and
older rolling strategic search semantics.  It does not widen every policy axis yet.
Instead it proves that focus choices are regenerated from the exact state produced by
prior focus completions, while research/law/construction/production remain the bounded
opening-package axes owned by :mod:`country_policy`.

The important semantic distinction from the v0.51 major-country acceptance is that a
``focus`` axis row is now a *state-dependent sequence*, not one opening click held fixed
for the entire horizon.
"""

from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import date, timedelta
from hashlib import sha256
from typing import Any, Mapping, Sequence

from .country_policy import (
    AutonomousSimpleCountryPolicyEngine,
    CountryPolicyAxisOption,
    CountryPolicyError,
    CountryPolicyFrontier,
    SimpleCountryPolicyRequest,
    _recursive_policy_rows,
    finalize_country_policy_search,
)
from .model import CampaignAction, Plan, Scenario, canonical_json, parse_date


ROLLING_COUNTRY_POLICY_VERSION = "0.1.0"
ROLLING_COUNTRY_POLICY_STATUS = "AUTONOMOUS_MAJOR_COUNTRY_ROLLING_FOCUS_EXACT_POLICY_FRONTIER"
ROLLING_COUNTRY_POLICY_BOUNDARY = (
    "FOCUS_CHOICES_REGENERATED_AT_EXACT_PRIOR_FOCUS_COMPLETION_BOUNDARIES; "
    "RESEARCH_LAW_CONSTRUCTION_PRODUCTION_REMAIN_OPENING_PACKAGE_AXES"
)


class RollingCountryPolicyError(CountryPolicyError):
    pass


@dataclass(frozen=True, slots=True)
class RollingFocusSpec:
    depth: int = 3
    max_choices_per_boundary: int = 4
    max_paths: int = 64

    def __post_init__(self) -> None:
        for name, value in (
            ("depth", self.depth),
            ("max_choices_per_boundary", self.max_choices_per_boundary),
            ("max_paths", self.max_paths),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise RollingCountryPolicyError(f"{name} must be a positive integer")

    def to_dict(self) -> dict[str, int]:
        return {
            "depth": self.depth,
            "max_choices_per_boundary": self.max_choices_per_boundary,
            "max_paths": self.max_paths,
        }


@dataclass(frozen=True, slots=True)
class RollingFocusStep:
    focus_id: str
    start_date: str
    completion_date: str
    cost: float
    days: int
    source: str
    legality: str

    def __post_init__(self) -> None:
        start = parse_date(self.start_date)
        end = parse_date(self.completion_date)
        if not self.focus_id or not self.source:
            raise RollingCountryPolicyError("rolling focus step requires focus_id and source")
        if isinstance(self.days, bool) or not isinstance(self.days, int) or self.days < 1:
            raise RollingCountryPolicyError("rolling focus step days must be positive")
        if end != start + timedelta(days=self.days):
            raise RollingCountryPolicyError("rolling focus step completion does not match start + source-derived days")

    def to_dict(self) -> dict[str, Any]:
        return {
            "focus_id": self.focus_id,
            "start_date": self.start_date,
            "completion_date": self.completion_date,
            "cost": float(self.cost),
            "days": self.days,
            "source": self.source,
            "legality": self.legality,
        }


def rolling_focus_option(steps: Sequence[RollingFocusStep]) -> CountryPolicyAxisOption:
    rows = tuple(steps)
    if not rows:
        raise RollingCountryPolicyError("rolling focus path cannot be empty")
    for left, right in zip(rows, rows[1:]):
        if right.start_date != left.completion_date:
            raise RollingCountryPolicyError("rolling focus path must start the next focus on the prior completion date")
    ids = tuple(x.focus_id for x in rows)
    if len(ids) != len(set(ids)):
        raise RollingCountryPolicyError("rolling focus path cannot repeat a completed focus")
    option_id = "focuspath:" + ">".join(ids)
    return CountryPolicyAxisOption(
        "focus",
        option_id,
        {
            "focus_steps": [x.to_dict() for x in rows],
            "focus_id": rows[0].focus_id,
            "completion_date": rows[0].completion_date,
            "path_depth": len(rows),
        },
        "+".join(dict.fromkeys(x.source for x in rows)),
        "source legality regenerated from exact prior focus-completion state at every path boundary",
    )


@dataclass(frozen=True, slots=True)
class RollingFocusGenerationAudit:
    requested_depth: int
    path_count: int
    paths_by_depth: tuple[tuple[int, int], ...]
    option_ids: tuple[str, ...]

    @property
    def fingerprint(self) -> str:
        return "rollingfocusaudit-" + sha256(canonical_json(self.to_dict(include_fingerprint=False)).encode()).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "requested_depth": self.requested_depth,
            "path_count": self.path_count,
            "paths_by_depth": {str(k): v for k, v in self.paths_by_depth},
            "option_ids": list(self.option_ids),
            "boundary": ROLLING_COUNTRY_POLICY_BOUNDARY,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class RollingFocusResumeProof:
    option_id: str
    split_after_steps: int
    uninterrupted_country_sha256: str
    resumed_country_sha256: str
    uninterrupted_markers_sha256: str
    resumed_markers_sha256: str
    exact_equal: bool

    @property
    def fingerprint(self) -> str:
        return "rollingfocusresume-" + sha256(canonical_json(self.to_dict(include_fingerprint=False)).encode()).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "option_id": self.option_id,
            "split_after_steps": self.split_after_steps,
            "uninterrupted_country_sha256": self.uninterrupted_country_sha256,
            "resumed_country_sha256": self.resumed_country_sha256,
            "uninterrupted_markers_sha256": self.uninterrupted_markers_sha256,
            "resumed_markers_sha256": self.resumed_markers_sha256,
            "exact_equal": self.exact_equal,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


class RollingFocusCountryPolicyEngine(AutonomousSimpleCountryPolicyEngine):
    """CountryPolicy engine whose focus axis contains exact rolling focus paths."""

    def __init__(self, shared_bridge: Any, focus_spec: RollingFocusSpec = RollingFocusSpec()):
        super().__init__(shared_bridge)
        self.focus_spec = focus_spec
        self._rolling_focus_audit: RollingFocusGenerationAudit | None = None

    @property
    def rolling_focus_audit(self) -> RollingFocusGenerationAudit:
        if self._rolling_focus_audit is None:
            raise RollingCountryPolicyError("rolling focus audit is not available before universe generation")
        return self._rolling_focus_audit

    def generate_focus_options_only(
        self, request: SimpleCountryPolicyRequest
    ) -> tuple[CountryPolicyAxisOption, ...]:
        """Generate only the rolling focus axis without preparing unrelated policy owners.

        This is an exact specialization for callers that need a source-legal rolling
        focus menu but do not consume the autonomous research/law/construction/
        production axes.  The legacy ``generate_universe`` path prepares starting
        economy, construction sites and a ForceBaseline even when the caller later
        discards those axes.  Focus generation depends only on the compiled starting
        CountryState, default strategic laws (as active ideas), the Strategic source
        catalogue and the rolling focus specification.

        ``_prepared`` intentionally contains only the state proven necessary by this
        specialization.  A later caller that needs a force baseline must materialize
        it explicitly rather than assuming full-universe preparation occurred.
        """
        base = self.shared.compile_country(request.country_request())
        self._fail_closed_initial(base)
        active_laws = self.strategic.catalog.default_laws()
        initial = self.shared.compile_strategy_state(
            request.country_request(),
            target_date=request.start_date,
            add_ideas=tuple(sorted(active_laws.values())),
            focus_effect_policy="record_only",
        )
        self._fail_closed_initial(initial, passive_idea_ids=active_laws.values())
        self._prepared = {
            "base": deepcopy(dict(base)),
            "initial": deepcopy(dict(initial)),
            "active_laws": dict(sorted(active_laws.items())),
            "preparation_scope": "FOCUS_ONLY_EXACT",
        }
        return self._focus_options(request, initial)

    def _simulate_focus_prefix(
        self,
        request: SimpleCountryPolicyRequest,
        initial_country: Mapping[str, Any],
        steps: Sequence[RollingFocusStep],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        if not steps:
            return deepcopy(dict(initial_country)), {}
        end = parse_date(steps[-1].completion_date)
        actions = tuple(
            CampaignAction(
                f"rolling-focus-prefix-{index:02d}-{step.focus_id}",
                parse_date(step.start_date),
                "focus",
                {"focus_id": step.focus_id, "expected_completion_date": step.completion_date},
                provenance="autonomous_rolling_focus_generation",
            )
            for index, step in enumerate(steps, start=1)
        )
        plan = Plan(
            "rolling-focus-prefix-" + sha256(canonical_json([x.to_dict() for x in steps]).encode()).hexdigest()[:16],
            Scenario(
                "rolling-focus-prefix",
                request.country_tag,
                request.start_date,
                end,
                request.country_request(),
                (end,),
                (),
            ),
            actions,
        )
        result = self.strategic.run(plan=plan, initial_country=initial_country)
        if len(result.get("focus_events", ()) or ()) != len(steps):
            raise RollingCountryPolicyError("strategic prefix did not complete the full rolling focus path")
        state_events = result.get("state_events", ()) or ()
        if not state_events:
            raise RollingCountryPolicyError("strategic prefix produced no terminal country state")
        terminal = state_events[-1]
        return deepcopy(dict(terminal["country"])), deepcopy(dict(terminal.get("markers", {}) or {}))

    def _legal_next_focus_steps(
        self,
        request: SimpleCountryPolicyRequest,
        country: Mapping[str, Any],
        markers: Mapping[str, Any],
        start: date,
        active_sources: set[str],
    ) -> tuple[RollingFocusStep, ...]:
        from hoi4_shared_context.compiler import scalar

        completed = set(map(str, country.get("completed_focuses", ()) or ()))
        rows: list[RollingFocusStep] = []
        for focus_id, focus in sorted(self.strategic.catalog.focuses.items()):
            if focus.source not in active_sources or focus_id in completed:
                continue
            legal, reason = self.strategic._check_focus(focus, country, markers, False)
            cost = scalar(focus.block.getone("cost"), None)
            if legal is not True or not isinstance(cost, (int, float)) or isinstance(cost, bool):
                continue
            days = int(round(float(cost) * self.strategic.catalog.focus_point_days))
            finish = start + timedelta(days=days)
            if finish > request.end_date:
                continue
            rows.append(RollingFocusStep(
                focus_id, start.isoformat(), finish.isoformat(), float(cost), days, focus.source, reason,
            ))
        return tuple(rows[: self.focus_spec.max_choices_per_boundary])

    def _advance_one_focus(
        self,
        request: SimpleCountryPolicyRequest,
        country: Mapping[str, Any],
        step: RollingFocusStep,
        *,
        prefix_id: str,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        start = parse_date(step.start_date); end = parse_date(step.completion_date)
        action = CampaignAction(
            f"rolling-focus-{prefix_id}-{step.focus_id}", start, "focus",
            {"focus_id": step.focus_id, "expected_completion_date": step.completion_date},
            provenance="autonomous_rolling_focus_continuation",
        )
        plan = Plan(
            f"rolling-focus-step-{prefix_id}",
            Scenario(
                f"rolling-focus-step-{prefix_id}", request.country_tag, start, end,
                request.country_request(), (end,), (),
            ),
            (action,),
        )
        result = self.strategic.run(plan=plan, initial_country=country)
        focus_events = result.get("focus_events", ()) or ()
        if len(focus_events) != 1 or focus_events[0].get("focus_id") != step.focus_id:
            raise RollingCountryPolicyError("rolling focus continuation did not complete exactly one selected focus")
        terminal = (result.get("state_events", ()) or ())[-1]
        return deepcopy(dict(terminal["country"])), deepcopy(dict(terminal.get("markers", {}) or {}))

    def _focus_options(self, request: SimpleCountryPolicyRequest, country: Mapping[str, Any]) -> tuple[CountryPolicyAxisOption, ...]:
        active_sources = set(self._active_focus_sources(country))
        # Each node carries the exact terminal strategic state of its prefix. The next
        # action is generated from that state and only the single selected focus is
        # advanced. Earlier focuses are never replayed during path generation.
        nodes: tuple[tuple[tuple[RollingFocusStep, ...], dict[str, Any], dict[str, Any]], ...] = (
            ((), deepcopy(dict(country)), {}),
        )
        counts: list[tuple[int, int]] = []
        for depth in range(1, self.focus_spec.depth + 1):
            expanded: list[tuple[tuple[RollingFocusStep, ...], dict[str, Any], dict[str, Any]]] = []
            for prefix, current_country, current_markers in nodes:
                start = request.start_date if not prefix else parse_date(prefix[-1].completion_date)
                choices = self._legal_next_focus_steps(
                    request, current_country, current_markers, start, active_sources,
                )
                for step in choices:
                    next_prefix = (*prefix, step)
                    prefix_id = sha256(canonical_json([x.to_dict() for x in next_prefix]).encode()).hexdigest()[:16]
                    next_country, next_markers = self._advance_one_focus(
                        request, current_country, step, prefix_id=prefix_id,
                    )
                    expanded.append((next_prefix, next_country, next_markers))
                    if len(expanded) > self.focus_spec.max_paths:
                        raise RollingCountryPolicyError(
                            f"rolling focus path count exceeds max_paths={self.focus_spec.max_paths} at depth {depth}"
                        )
            if not expanded:
                raise RollingCountryPolicyError(
                    f"no complete rolling focus paths remain at requested depth {depth}"
                )
            nodes = tuple(expanded)
            counts.append((depth, len(nodes)))
        options = tuple(rolling_focus_option(prefix) for prefix, _, _ in nodes)
        self._rolling_focus_audit = RollingFocusGenerationAudit(
            self.focus_spec.depth, len(options), tuple(counts), tuple(x.option_id for x in options),
        )
        return options

    def prove_focus_resume(
        self,
        request: SimpleCountryPolicyRequest,
        country: Mapping[str, Any],
        option: CountryPolicyAxisOption,
        *,
        split_after_steps: int = 1,
    ) -> RollingFocusResumeProof:
        raw = option.payload.get("focus_steps")
        if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
            raise RollingCountryPolicyError("focus resume proof requires a rolling focus-path option")
        steps = tuple(RollingFocusStep(**dict(x)) for x in raw)
        if not 0 < split_after_steps < len(steps):
            raise RollingCountryPolicyError("focus resume split must leave both a prefix and a suffix")
        full_country, full_markers = self._simulate_focus_prefix(request, country, steps)
        prefix_country, _ = self._simulate_focus_prefix(request, country, steps[:split_after_steps])
        current_country = prefix_country
        current_markers: dict[str, Any] = {}
        for idx, step in enumerate(steps[split_after_steps:], start=split_after_steps + 1):
            token = sha256(canonical_json([x.to_dict() for x in steps[:idx]]).encode()).hexdigest()[:16]
            current_country, current_markers = self._advance_one_focus(
                request, current_country, step, prefix_id=token,
            )
        cj = canonical_json(full_country); rj = canonical_json(current_country)
        mj = canonical_json(full_markers); rmj = canonical_json(current_markers)
        proof = RollingFocusResumeProof(
            option.option_id, split_after_steps,
            sha256(cj.encode()).hexdigest(), sha256(rj.encode()).hexdigest(),
            sha256(mj.encode()).hexdigest(), sha256(rmj.encode()).hexdigest(),
            cj == rj and mj == rmj,
        )
        if not proof.exact_equal:
            raise RollingCountryPolicyError("rolling focus serialized/resumed state differs from uninterrupted state")
        return proof

    def _build_plan(self, request: SimpleCountryPolicyRequest, options: Sequence[CountryPolicyAxisOption]) -> Plan:
        by_axis = {x.axis: x for x in options}
        focus_option = by_axis.get("focus")
        if focus_option is None:
            raise RollingCountryPolicyError("rolling country policy is missing the focus axis")
        raw_steps = focus_option.payload.get("focus_steps")
        if not isinstance(raw_steps, Sequence) or isinstance(raw_steps, (str, bytes)) or not raw_steps:
            raise RollingCountryPolicyError("rolling focus option has no focus_steps")
        steps = tuple(RollingFocusStep(**dict(x)) for x in raw_steps)
        if len(steps) != self.focus_spec.depth:
            raise RollingCountryPolicyError("rolling focus option depth differs from declared focus spec")

        # Reuse the established opening-package plan builder for every non-focus axis.
        # Keep the rolling focus option ID unchanged so policy identity remains bound to
        # the complete state-dependent path, while supplying the first step's fields to
        # the legacy single-focus payload shape.
        first = steps[0]
        legacy_focus = CountryPolicyAxisOption(
            "focus", focus_option.option_id,
            {
                "focus_id": first.focus_id,
                "cost": first.cost,
                "days": first.days,
                "completion_date": first.completion_date,
            },
            first.source,
            first.legality,
        )
        legacy_options = tuple(legacy_focus if x.axis == "focus" else x for x in options)
        base = super()._build_plan(request, legacy_options)
        focus_actions = tuple(
            CampaignAction(
                f"{base.plan_id}-focus-{index:02d}",
                parse_date(step.start_date),
                "focus",
                {"focus_id": step.focus_id, "expected_completion_date": step.completion_date},
                provenance="autonomous_rolling_focus_policy",
            )
            for index, step in enumerate(steps, start=1)
        )
        retained = tuple(x for x in base.actions if x.kind != "focus")
        actions = tuple(sorted((*retained, *focus_actions), key=lambda x: (x.date, x.action_id)))
        metadata = dict(base.metadata)
        metadata.update({
            "rolling_country_policy_version": ROLLING_COUNTRY_POLICY_VERSION,
            "rolling_focus_spec": self.focus_spec.to_dict(),
            "rolling_focus_option_id": focus_option.option_id,
        })
        return Plan(base.plan_id, base.scenario, actions, base.objectives, base.constraints, metadata)

    def _finalize_search(self, request, universe, generated_rows, evaluated, rejected) -> CountryPolicyFrontier:
        base = finalize_country_policy_search(request, universe, generated_rows, evaluated, rejected)
        audit = deepcopy(dict(base.completeness_audit))
        audit["rolling_focus"] = self.rolling_focus_audit.to_dict()
        audit["rolling_boundary"] = ROLLING_COUNTRY_POLICY_BOUNDARY
        return replace(
            base,
            completeness_audit=audit,
            status=ROLLING_COUNTRY_POLICY_STATUS,
            version=ROLLING_COUNTRY_POLICY_VERSION,
        )


__all__ = [
    "ROLLING_COUNTRY_POLICY_VERSION",
    "ROLLING_COUNTRY_POLICY_STATUS",
    "ROLLING_COUNTRY_POLICY_BOUNDARY",
    "RollingCountryPolicyError",
    "RollingFocusSpec",
    "RollingFocusStep",
    "RollingFocusGenerationAudit",
    "RollingFocusResumeProof",
    "rolling_focus_option",
    "RollingFocusCountryPolicyEngine",
]

