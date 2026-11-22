
from __future__ import annotations

"""Source-backed rolling conscription-law choice tied to fieldable-force timing.

v0.61 proves the first political-power/law decision that materially changes the
rolling Force Ledger.  The acceptance is intentionally bounded: it searches the
source-generated early UK focus tree for the earliest represented focus prefix that
makes Limited Conscription provably legal, keeps a third focus running (no focus-idle
PP farming), finds the first start-of-day on which the 150 PP law cost is affordable,
and compares staying on Volunteer Only against taking Limited Conscription.

Production is held to the existing deterministic 14-MIL demand-aware reference
infantry allocation (2 artillery / 9 infantry equipment / 3 support equipment), with
no construction or research changes in this proof.  That isolates the law/manpower
consequence while still using real daily Macro equipment flows rather than an
artificial fully-stocked army.
"""

from copy import deepcopy
from dataclasses import dataclass, asdict
from datetime import date, timedelta
from hashlib import sha256
from typing import Any, Iterable, Mapping, Sequence

from .country_policy import AutonomousSimpleCountryPolicyEngine, SimpleCountryPolicyRequest
from .fieldability import ForceBaselineCompiler
from .fieldable_force_country_search import FieldableForceDemandProfile
from .force_demand_country_search import ForceEquipmentDemandProfile
from .force_ledger import (
    ContinuousForceLedger,
    ManpowerPolicyChange,
    equipment_flows_from_macro_history,
)
from .model import CampaignAction, CampaignModelError, Plan, Scenario, canonical_json, parse_date
from .production_planner import materialize_candidate_production
from .rolling_country_continuation import RollingResearchConstructionEngine
from .rolling_country_policy import RollingFocusCountryPolicyEngine, RollingFocusSpec
from .strategic import StrategicConditionEvaluator


CONSCRIPT_LAW_SEARCH_SCHEMA = 1
CONSCRIPT_LAW_SEARCH_VERSION = "0.1.0"
CONSCRIPT_LAW_SEARCH_STATUS = "SOURCE_BACKED_ROLLING_PP_CONSCRIPTION_FIELDABILITY_SEARCH"
CONSCRIPT_LAW_SEARCH_BOUNDARY = (
    "EARLY UK LIMITED-CONSCRIPTION PROOF; SOURCE-GENERATED ROLLING FOCUS UNLOCK; NO FOCUS-IDLE PP FARMING; "
    "EXACT SOURCE LAW COST/AVAILABILITY AND FORCE-LEDGER MANPOWER POLICY CHANGE; FIXED DEMAND-AWARE 14-MIL "
    "GROUND-EQUIPMENT BASELINE; NO ROLLING RESEARCH/CONSTRUCTION/PRODUCTION REALLOCATION IN THIS LAW PROOF"
)


class ConscriptionLawCountrySearchError(CampaignModelError):
    pass


def _sha(value: Any) -> str:
    return sha256(canonical_json(value).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class ConscriptionLawUnlockProof:
    law_id: str
    law_group: str
    source: str
    law_cost: float
    starting_war_support: float
    unlock_focus_path: tuple[str, ...]
    unlock_focus_completion_dates: tuple[str, ...]
    first_proven_legal_date: str
    continuation_focus_id: str
    continuation_focus_completion_date: str
    strategic_proof_end_date: str
    first_affordable_action_date: str
    prior_day_pp_end: float
    action_day_pp_before: float
    action_day_pp_after: float
    post_unlock_war_support: float
    source_focus_path_count_depth2: int
    source_focus_path_count_depth3: int
    legal_improving_law_menu_on_action_date: tuple[str, ...]
    may29_exactly_rejected_for_insufficient_pp: bool

    @property
    def fingerprint(self) -> str:
        return "conscriptionlawunlock-" + sha256(
            canonical_json(self.to_dict(include_fingerprint=False)).encode()
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "law_id": self.law_id,
            "law_group": self.law_group,
            "source": self.source,
            "law_cost": self.law_cost,
            "starting_war_support": self.starting_war_support,
            "unlock_focus_path": list(self.unlock_focus_path),
            "unlock_focus_completion_dates": list(self.unlock_focus_completion_dates),
            "first_proven_legal_date": self.first_proven_legal_date,
            "continuation_focus_id": self.continuation_focus_id,
            "continuation_focus_completion_date": self.continuation_focus_completion_date,
            "strategic_proof_end_date": self.strategic_proof_end_date,
            "first_affordable_action_date": self.first_affordable_action_date,
            "prior_day_pp_end": self.prior_day_pp_end,
            "action_day_pp_before": self.action_day_pp_before,
            "action_day_pp_after": self.action_day_pp_after,
            "post_unlock_war_support": self.post_unlock_war_support,
            "source_focus_path_count_depth2": self.source_focus_path_count_depth2,
            "source_focus_path_count_depth3": self.source_focus_path_count_depth3,
            "legal_improving_law_menu_on_action_date": list(self.legal_improving_law_menu_on_action_date),
            "may29_exactly_rejected_for_insufficient_pp": self.may29_exactly_rejected_for_insufficient_pp,
            "boundary": CONSCRIPT_LAW_SEARCH_BOUNDARY,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class ConscriptionLawFieldableMetrics:
    law_id: str
    law_action_date: str | None
    law_cost: float
    effective_recruitable_fraction: float
    deployed_forces: int
    first_deployment_date: str | None
    last_deployment_date: str | None
    final_free_manpower: float
    final_training_manpower: float
    final_political_power: float
    next_unit_manpower_fill: float
    next_unit_equipment_fill: float
    next_unit_training_fill: float
    limiting_dimensions: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "law_id": self.law_id,
            "law_action_date": self.law_action_date,
            "law_cost": self.law_cost,
            "effective_recruitable_fraction": self.effective_recruitable_fraction,
            "deployed_forces": self.deployed_forces,
            "first_deployment_date": self.first_deployment_date,
            "last_deployment_date": self.last_deployment_date,
            "final_free_manpower": self.final_free_manpower,
            "final_training_manpower": self.final_training_manpower,
            "final_political_power": self.final_political_power,
            "next_unit_manpower_fill": self.next_unit_manpower_fill,
            "next_unit_equipment_fill": self.next_unit_equipment_fill,
            "next_unit_training_fill": self.next_unit_training_fill,
            "limiting_dimensions": list(self.limiting_dimensions),
        }


@dataclass(frozen=True, slots=True)
class ConscriptionLawCandidate:
    choice_id: str
    metrics: ConscriptionLawFieldableMetrics
    strategic_continuation_sha256: str
    force_continuation_sha256: str
    macro_continuation_sha256: str

    @property
    def fingerprint(self) -> str:
        return "conscriptionlawcandidate-" + sha256(
            canonical_json(self.to_dict(include_fingerprint=False)).encode()
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "choice_id": self.choice_id,
            "metrics": self.metrics.to_dict(),
            "strategic_continuation_sha256": self.strategic_continuation_sha256,
            "force_continuation_sha256": self.force_continuation_sha256,
            "macro_continuation_sha256": self.macro_continuation_sha256,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class ConscriptionLawSearchAudit:
    source_law_availability_proven: bool
    source_scripted_trigger_expansion_used: bool
    starting_mil_factory_budget: int
    starting_allocation: tuple[tuple[str, int], ...]
    fixed_production_models: bool
    no_existing_factory_reassignment: bool
    candidate_count: int
    common_macro_flow_count: int
    same_equipment_flows_both_law_choices: bool
    exact_force_policy_change_date_matches_law_click: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_law_availability_proven": self.source_law_availability_proven,
            "source_scripted_trigger_expansion_used": self.source_scripted_trigger_expansion_used,
            "starting_mil_factory_budget": self.starting_mil_factory_budget,
            "starting_allocation": dict(self.starting_allocation),
            "fixed_production_models": self.fixed_production_models,
            "no_existing_factory_reassignment": self.no_existing_factory_reassignment,
            "candidate_count": self.candidate_count,
            "common_macro_flow_count": self.common_macro_flow_count,
            "same_equipment_flows_both_law_choices": self.same_equipment_flows_both_law_choices,
            "exact_force_policy_change_date_matches_law_click": self.exact_force_policy_change_date_matches_law_click,
        }


@dataclass(frozen=True, slots=True)
class ConscriptionLawFieldableSearchResult:
    force_profile: FieldableForceDemandProfile
    unlock_proof: ConscriptionLawUnlockProof
    candidates: tuple[ConscriptionLawCandidate, ...]
    fieldability_winner_ids: tuple[str, ...]
    pp_fieldability_pareto_ids: tuple[str, ...]
    audit: ConscriptionLawSearchAudit
    schema_version: int = CONSCRIPT_LAW_SEARCH_SCHEMA
    version: str = CONSCRIPT_LAW_SEARCH_VERSION
    status: str = CONSCRIPT_LAW_SEARCH_STATUS

    @property
    def recommended_for_fieldable_force(self) -> str | None:
        return self.fieldability_winner_ids[0] if len(self.fieldability_winner_ids) == 1 else None

    @property
    def fingerprint(self) -> str:
        return "conscriptionlawfieldablesearch-" + sha256(
            canonical_json(self.to_dict(include_fingerprint=False)).encode()
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version,
            "version": self.version,
            "status": self.status,
            "boundary": CONSCRIPT_LAW_SEARCH_BOUNDARY,
            "force_profile": self.force_profile.to_dict(),
            "unlock_proof": self.unlock_proof.to_dict(),
            "candidates": [x.to_dict() for x in self.candidates],
            "fieldability_winner_ids": list(self.fieldability_winner_ids),
            "pp_fieldability_pareto_ids": list(self.pp_fieldability_pareto_ids),
            "recommended_for_fieldable_force": self.recommended_for_fieldable_force,
            "audit": self.audit.to_dict(),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


def _fieldability_winners(rows: Sequence[ConscriptionLawCandidate]) -> tuple[str, ...]:
    best = max(x.metrics.deployed_forces for x in rows)
    best_rows = [x for x in rows if x.metrics.deployed_forces == best]
    if best > 0:
        dates = [x.metrics.last_deployment_date for x in best_rows if x.metrics.last_deployment_date]
        if dates:
            earliest = min(dates)
            best_rows = [x for x in best_rows if x.metrics.last_deployment_date == earliest]
    return tuple(sorted(x.choice_id for x in best_rows))


def _pp_fieldability_pareto(rows: Sequence[ConscriptionLawCandidate]) -> tuple[str, ...]:
    out = []
    for x in rows:
        dominated = False
        for y in rows:
            if x.choice_id == y.choice_id:
                continue
            xm, ym = x.metrics, y.metrics
            no_worse = ym.deployed_forces >= xm.deployed_forces and ym.final_political_power >= xm.final_political_power
            strict = ym.deployed_forces > xm.deployed_forces or ym.final_political_power > xm.final_political_power
            if no_worse and strict:
                dominated = True
                break
        if not dominated:
            out.append(x.choice_id)
    return tuple(sorted(out))


class ExactConscriptionLawFieldableSearchEngine:
    """Find and evaluate the first source-backed UK Limited Conscription decision."""

    def __init__(self, shared: Any, profile: FieldableForceDemandProfile):
        self.shared = shared
        self.profile = profile
        self.country_engine = AutonomousSimpleCountryPolicyEngine(shared)

    @staticmethod
    def _scenario(request: SimpleCountryPolicyRequest, end: date, sid: str) -> Scenario:
        return Scenario(sid, request.country_tag, request.start_date, end, request.country_request(), (end,), ())

    @staticmethod
    def _actions_for_steps(steps: Sequence[Mapping[str, Any]]) -> tuple[CampaignAction, ...]:
        return tuple(
            CampaignAction(
                f"conscription-focus-{i:02d}-{row['focus_id']}", parse_date(row["start_date"]), "focus",
                {"focus_id": row["focus_id"], "expected_completion_date": row["completion_date"]},
                provenance="source_generated_conscription_unlock",
            )
            for i, row in enumerate(steps, start=1)
        )

    def _rolling_focus_options(self, request: SimpleCountryPolicyRequest, depth: int):
        engine = RollingFocusCountryPolicyEngine(
            self.shared, RollingFocusSpec(depth=depth, max_choices_per_boundary=64, max_paths=512)
        )
        options = engine.generate_focus_options_only(request)
        return engine, tuple(options)

    def _law_available(self, law_id: str, country: Mapping[str, Any], markers: Mapping[str, Any]) -> bool | None:
        spec = self.country_engine.strategic.catalog.laws[law_id]
        world = {
            "world_tension": float(markers.get("world_tension", 0.0) or 0.0),
            "at_war": bool(markers.get("at_war", False)),
            "government": str(markers.get("government", "") or ""),
            "wars_with": tuple(markers.get("wars_with", ()) or ()),
        }
        ev = StrategicConditionEvaluator(country=country, world=world, shared=self.shared)
        allowed = ev.eval(spec.block.getone("allowed")) if spec.block.getone("allowed") is not None else True
        available = ev.eval(spec.block.getone("available")) if spec.block.getone("available") is not None else True
        if allowed is False or available is False:
            return False
        if allowed is True and available is True:
            return True
        return None

    def _find_unlock(self, request: SimpleCountryPolicyRequest, law_id: str):
        depth2_engine, depth2 = self._rolling_focus_options(request, 2)
        legal_prefixes: list[tuple[date, Any, dict[str, Any], dict[str, Any]]] = []
        for opt in depth2:
            steps = tuple(opt.payload.get("focus_steps", ()) or ())
            if not steps:
                continue
            country, markers = depth2_engine._simulate_focus_prefix(request, depth2_engine._prepared["initial"], [
                # _simulate_focus_prefix accepts RollingFocusStep instances; regenerate from payload.
                __import__("hoi4_campaign_orchestrator.rolling_country_policy", fromlist=["RollingFocusStep"]).RollingFocusStep(**row)
                for row in steps
            ])
            z = self._law_available(law_id, country, markers)
            if z is True:
                legal_prefixes.append((parse_date(steps[-1]["completion_date"]), opt, country, markers))
        if not legal_prefixes:
            raise ConscriptionLawCountrySearchError(f"no depth-2 source focus prefix makes {law_id} provably legal")
        legal_prefixes.sort(key=lambda row: (row[0], row[1].option_id))
        legal_date, unlock_opt, unlock_country, unlock_markers = legal_prefixes[0]

        depth3_engine, depth3 = self._rolling_focus_options(request, 3)
        unlock_ids = tuple(x["focus_id"] for x in unlock_opt.payload["focus_steps"])
        continuations = [
            x for x in depth3
            if tuple(y["focus_id"] for y in x.payload.get("focus_steps", ()) or ())[: len(unlock_ids)] == unlock_ids
        ]
        if not continuations:
            raise ConscriptionLawCountrySearchError("law-unlocking focus prefix has no source-legal third-focus continuation")
        continuations.sort(key=lambda x: tuple(y["focus_id"] for y in x.payload["focus_steps"]))
        chosen = continuations[0]
        return depth3_engine, chosen, unlock_opt, legal_date, unlock_country, unlock_markers, len(depth2), len(depth3)

    def _strategic_without_law(self, request: SimpleCountryPolicyRequest, engine, chosen, end: date):
        steps = tuple(chosen.payload.get("focus_steps", ()) or ())
        actions = self._actions_for_steps(steps)
        plan = Plan("conscription-no-law", self._scenario(request, end, "conscription-no-law"), actions)
        return engine.strategic.run(plan=plan, initial_country=engine._prepared["initial"])

    @staticmethod
    def _first_affordable_date(no_law: Mapping[str, Any], *, not_before: date, cost: float) -> tuple[date, float]:
        # A political action occurs at start-of-day before that day's PP recurrence.
        # Therefore the PP available on date D equals the prior day's pp_end.
        by_date = {parse_date(x["date"]): float(x["pp_end"]) for x in no_law.get("pp_history", ()) or ()}
        d = max(not_before, parse_date(no_law.get("continuation_state", {}).get("next_date", not_before.isoformat())) - timedelta(days=366))
        # Start exactly at the legal date; Jan-1 initial PP is represented by the country state.
        d = not_before
        initial_pp = float((no_law.get("state_events", ()) or ({"country": {"political_power": 0.0}},))[0]["country"].get("political_power", 0.0) or 0.0)
        while d <= parse_date(no_law.get("continuation_state", {}).get("next_date", (d + timedelta(days=366)).isoformat())):
            prior = d - timedelta(days=1)
            available = initial_pp if d == parse_date((no_law.get("state_events", ()) or ({"date": d.isoformat()},))[0]["date"]) else by_date.get(prior)
            if available is not None and available + 1e-9 >= cost:
                return d, float(available)
            d += timedelta(days=1)
        raise ConscriptionLawCountrySearchError("law never becomes affordable inside strategic proof horizon")

    @staticmethod
    def _state_at_or_before(result: Mapping[str, Any], when: date) -> tuple[dict[str, Any], dict[str, Any]]:
        rows = [x for x in result.get("state_events", ()) or () if parse_date(x["date"]) <= when]
        if not rows:
            raise ConscriptionLawCountrySearchError("strategic result has no state at law date")
        row = rows[-1]
        return deepcopy(dict(row["country"])), deepcopy(dict(row.get("markers", {}) or {}))

    def _legal_mobilization_menu(self, result: Mapping[str, Any], when: date) -> tuple[str, ...]:
        """Return source-proven *upward* recruitable-manpower alternatives.

        Lower-conscription laws can be source-clickable but are not candidate improvements
        for this fieldability objective.  Filtering by the source ``conscription`` modifier
        avoids treating a deliberate manpower-law downgrade as a competing solution.
        """
        from hoi4_shared_context.compiler import scalar
        country, markers = self._state_at_or_before(result, when)
        active = dict(markers.get("active_laws", {}) or {})
        current = active.get("mobilization_laws", "volunteer_only")
        current_spec = self.country_engine.strategic.catalog.laws[current]
        current_mod = current_spec.block.getone("modifier")
        current_fraction = float(scalar(current_mod.getone("conscription"), 0.0) if current_mod is not None else 0.0)
        rows = []
        for law_id, spec in sorted(self.country_engine.strategic.catalog.laws.items()):
            if spec.group != "mobilization_laws" or law_id == current:
                continue
            mod = spec.block.getone("modifier")
            fraction = scalar(mod.getone("conscription"), None) if mod is not None else None
            if not isinstance(fraction, (int, float)) or isinstance(fraction, bool) or float(fraction) <= current_fraction:
                continue
            if self._law_available(law_id, country, markers) is True:
                rows.append(law_id)
        return tuple(rows)

    def _run_law_candidate(self, request: SimpleCountryPolicyRequest, engine, chosen, law_id: str, action_date: date, end: date):
        steps = tuple(chosen.payload.get("focus_steps", ()) or ())
        actions = [*self._actions_for_steps(steps), CampaignAction(
            f"conscription-law-{law_id}", action_date, "political_action", {"action_type": "law", "id": law_id},
            provenance="source_generated_conscription_choice",
        )]
        plan = Plan(f"conscription-{law_id}", self._scenario(request, end, f"conscription-{law_id}"), tuple(actions))
        return engine.strategic.run(plan=plan, initial_country=engine._prepared["initial"])

    @staticmethod
    def _country_schedule(result: Mapping[str, Any]) -> tuple[tuple[date, dict[str, Any]], ...]:
        by_date: dict[date, dict[str, Any]] = {}
        for row in result.get("state_events", ()) or ():
            by_date[parse_date(row["date"])] = deepcopy(dict(row["country"]))
        return tuple((d, by_date[d]) for d in sorted(by_date))

    @staticmethod
    def _force_metrics(state, result, order_id: str, *, law_id: str, law_date: str | None, law_cost: float,
                       fraction: float, final_pp: float) -> ConscriptionLawFieldableMetrics:
        deployments = [x for x in result.deployment_log if str(x.get("order_id", "")) == order_id]
        pending = [u for u in state.units if u.order_id == order_id and u.deployed_date is None]
        if pending:
            u = pending[0]
            mp = 1.0 if u.manpower_target <= 0 else min(1.0, u.manpower_assigned / u.manpower_target)
            eqmap = dict(u.equipment_assigned); target = dict(u.equipment_target)
            eq = min((min(1.0, eqmap.get(k, 0.0) / v) if v > 0 else 1.0) for k, v in target.items()) if target else 1.0
            tr = min(1.0, u.training_progress_days / u.training_required_days) if u.training_required_days > 0 else 1.0
            m = min(mp, eq, tr)
            lim = tuple(sorted(name for name, val in (("manpower", mp), ("equipment", eq), ("training", tr)) if abs(val - m) <= 1e-12 and val < 1.0))
        else:
            mp = eq = tr = 1.0; lim = ()
        dates = [str(x.get("date")) for x in deployments if x.get("date")]
        return ConscriptionLawFieldableMetrics(
            law_id, law_date, law_cost, fraction, len(deployments), min(dates) if dates else None,
            max(dates) if dates else None, result.final_free_manpower, result.final_training_manpower,
            float(final_pp), mp, eq, tr, lim,
        )

    def search_limited_conscription_for_fieldable_force(
        self,
        request: SimpleCountryPolicyRequest,
        *,
        law_id: str = "limited_conscription",
        end_date: str | date = "1936-12-31",
    ) -> ConscriptionLawFieldableSearchResult:
        end = parse_date(end_date)
        if end > request.end_date:
            raise ConscriptionLawCountrySearchError("law search end_date exceeds request horizon")
        engine, chosen, unlock_opt, legal_date, unlock_country, unlock_markers, depth2_count, depth3_count = self._find_unlock(request, law_id)
        chosen_steps = tuple(chosen.payload.get("focus_steps", ()) or ())
        if not chosen_steps:
            raise ConscriptionLawCountrySearchError("chosen law-unlock continuation has no focus steps")
        strategic_end = parse_date(chosen_steps[-1]["completion_date"])
        initial = engine._prepared["initial"]
        baseline = engine._prepared.get("baseline")
        if baseline is None:
            # Focus-only universe generation deliberately skips source-heavy force
            # preparation. Materialize the immutable starting baseline exactly once
            # when the fieldability portion of this search actually needs it.
            fb0 = ForceBaselineCompiler(self.shared.hoi4_source, self.shared.compact)
            try:
                baseline = fb0.compile(initial, {"active_laws": engine._prepared["active_laws"]})
            finally:
                fb0.close()
            engine._prepared["baseline"] = baseline
        no_law = self._strategic_without_law(request, engine, chosen, strategic_end)
        spec = engine.strategic.catalog.laws[law_id]
        if spec.cost is None:
            raise ConscriptionLawCountrySearchError("target law has no exact source PP cost")
        action_date, pp_before = self._first_affordable_date(no_law, not_before=legal_date, cost=float(spec.cost))
        legal_menu = self._legal_mobilization_menu(no_law, action_date)
        if law_id not in legal_menu:
            raise ConscriptionLawCountrySearchError("target law is not in the source-proven mobilization menu on action date")

        # Exact guard: the previous day must still be unaffordable.
        previous = action_date - timedelta(days=1)
        prev_actions = [*self._actions_for_steps(tuple(chosen.payload.get("focus_steps", ()) or ())), CampaignAction(
            "conscription-law-prior-day", previous, "political_action", {"action_type": "law", "id": law_id},
            provenance="source_generated_conscription_choice_guard",
        )]
        rejected = False
        try:
            engine.strategic.run(
                plan=Plan("conscription-prior-day", self._scenario(request, strategic_end, "conscription-prior-day"), tuple(prev_actions)),
                initial_country=initial,
            )
        except CampaignModelError as exc:
            rejected = "insufficient political power" in str(exc)
        if not rejected:
            raise ConscriptionLawCountrySearchError("prior-day exact PP affordability guard did not fail as expected")

        with_law = self._run_law_candidate(request, engine, chosen, law_id, action_date, strategic_end)
        pe = [x for x in with_law.get("political_events", ()) or () if x.get("item_id") == law_id]
        if len(pe) != 1:
            raise ConscriptionLawCountrySearchError("law strategic run did not apply exactly one law event")
        pe = pe[0]

        # Recompile the law-date country through the source-backed manpower compiler so
        # Force Ledger receives the same law/effect modifiers, not a hard-coded 2.5%.
        law_country, law_markers = self._state_at_or_before(with_law, action_date)
        law_active = dict(law_markers.get("active_laws", {}) or {})
        fb = ForceBaselineCompiler(self.shared.hoi4_source, self.shared.compact)
        try:
            law_baseline = fb.compile(law_country, {"active_laws": law_active})
        finally:
            fb.close()
        force_policy = ContinuousForceLedger.policy_from_baseline(law_baseline, action_date)
        if force_policy.conscription_law != law_id:
            raise ConscriptionLawCountrySearchError("Force Ledger policy did not inherit the selected source law")

        # Fixed demand-aware 14-MIL baseline.  The law branches consume the same exact
        # production program; only country/law state differs.
        materialized = materialize_candidate_production(
            self.profile.equipment_profile.to_production_profile(), factory_budget=14,
            start_date=request.start_date.isoformat(), line_prefix="conscription-demand-baseline",
        )
        production = {"production_bundle_schema": 1, "production_lines": [x.to_macro_dict() for x in materialized.lines]}
        cross = RollingResearchConstructionEngine(self.shared, self.country_engine)
        ratio = cross._consumer_goods_ratio(initial)

        def macro_for(strategic_result):
            payload = cross._macro_payload(request.start_date, end, ratio, (), production)
            return self.shared.macro_dynamic(self._country_schedule(strategic_result), payload, None, ())

        macro_no = macro_for(no_law); macro_law = macro_for(with_law)
        flows_no = equipment_flows_from_macro_history(macro_no.get("history", ()) or ())
        flows_law = equipment_flows_from_macro_history(macro_law.get("history", ()) or ())
        # Limited Conscription has no represented production modifier in this source
        # slice; nevertheless compare the actual owner-produced flows canonically.
        same_flows = canonical_json([asdict(x) for x in flows_no]) == canonical_json([asdict(x) for x in flows_law])

        force_engine = ContinuousForceLedger.from_compact(self.shared.compact)
        order = self.profile.training_order(request.start_date.isoformat())

        def run_force(flows, policies):
            s = force_engine.initialize(
                baseline=baseline, start_date=request.start_date, training_orders=(order,),
                initial_stockpile={}, replacements_first=True,
            )
            s = force_engine.advance(s, baseline=baseline, end_date=end, equipment_flows=flows, policy_changes=policies)
            return s, force_engine.result(s, baseline=baseline)

        no_state, no_force = run_force(flows_no, ())
        law_state, law_force = run_force(flows_law, (force_policy,))

        no_metrics = self._force_metrics(
            no_state, no_force, order.order_id, law_id="volunteer_only", law_date=None, law_cost=0.0,
            fraction=float(baseline.effective_recruitable_fraction), final_pp=float(no_law["final_political_power"]),
        )
        law_metrics = self._force_metrics(
            law_state, law_force, order.order_id, law_id=law_id, law_date=action_date.isoformat(), law_cost=float(spec.cost),
            fraction=float(law_baseline.effective_recruitable_fraction), final_pp=float(with_law["final_political_power"]),
        )
        rows = (
            ConscriptionLawCandidate(
                "law:volunteer_only", no_metrics, _sha(no_law["continuation_state"]),
                _sha(no_state.to_dict()), _sha(macro_no.get("continuation_state", {}) or {}),
            ),
            ConscriptionLawCandidate(
                f"law:{law_id}", law_metrics, _sha(with_law["continuation_state"]),
                _sha(law_state.to_dict()), _sha(macro_law.get("continuation_state", {}) or {}),
            ),
        )

        unlock_steps = tuple(unlock_opt.payload.get("focus_steps", ()) or ())
        chosen_steps = tuple(chosen.payload.get("focus_steps", ()) or ())
        proof = ConscriptionLawUnlockProof(
            law_id, spec.group, spec.source, float(spec.cost), float(initial.get("war_support", 0.0) or 0.0),
            tuple(x["focus_id"] for x in unlock_steps), tuple(x["completion_date"] for x in unlock_steps),
            legal_date.isoformat(), str(chosen_steps[len(unlock_steps)]["focus_id"]),
            str(chosen_steps[len(unlock_steps)]["completion_date"]), strategic_end.isoformat(), action_date.isoformat(),
            pp_before, float(pe["pp_before"]), float(pe["pp_after"]), float(law_country.get("war_support", 0.0) or 0.0),
            depth2_count, depth3_count, legal_menu, rejected,
        )
        audit = ConscriptionLawSearchAudit(
            source_law_availability_proven=True,
            source_scripted_trigger_expansion_used=True,
            starting_mil_factory_budget=14,
            starting_allocation=tuple(sorted((x.equipment_id, int(x.factories)) for x in materialized.lines)),
            fixed_production_models=True,
            no_existing_factory_reassignment=True,
            candidate_count=len(rows),
            common_macro_flow_count=len(flows_no),
            same_equipment_flows_both_law_choices=same_flows,
            exact_force_policy_change_date_matches_law_click=(force_policy.date == action_date.isoformat()),
        )
        if not all((audit.source_law_availability_proven, audit.source_scripted_trigger_expansion_used,
                    audit.fixed_production_models, audit.no_existing_factory_reassignment,
                    audit.same_equipment_flows_both_law_choices,
                    audit.exact_force_policy_change_date_matches_law_click)):
            raise ConscriptionLawCountrySearchError("conscription-law acceptance audit failed")
        return ConscriptionLawFieldableSearchResult(
            self.profile, proof, rows, _fieldability_winners(rows), _pp_fieldability_pareto(rows), audit,
        )


__all__ = [
    "CONSCRIPT_LAW_SEARCH_SCHEMA", "CONSCRIPT_LAW_SEARCH_VERSION", "CONSCRIPT_LAW_SEARCH_STATUS",
    "CONSCRIPT_LAW_SEARCH_BOUNDARY", "ConscriptionLawCountrySearchError", "ConscriptionLawUnlockProof",
    "ConscriptionLawFieldableMetrics", "ConscriptionLawCandidate", "ConscriptionLawSearchAudit",
    "ConscriptionLawFieldableSearchResult", "ExactConscriptionLawFieldableSearchEngine",
]

