
from __future__ import annotations

"""Observed-date replan wrapper for the bounded integrated UK frontier.

This module is deliberately additive over the authoritative v0.62/v0.63 integrated
search.  It changes only the earliest date on which the already-selected conscription
law may be taken, then re-runs the *complete* declared integrated leaf universe to the
same common horizon.  It is therefore suitable for the tested live case where the
player missed the May-30 Limited Conscription click and reports on May 31.
"""

from copy import deepcopy
from datetime import timedelta

from .fieldability import ForceBaselineCompiler
from .force_ledger import ContinuousForceLedger
from .integrated_playalong_country_search import (
    ExactIntegratedEarlyPlayalongSearchEngine,
    IntegratedLawContext,
    IntegratedPlayalongCountrySearchError,
)
from .model import CampaignAction, CampaignModelError, parse_date
from .strategic import StrategicConditionEvaluator

LIVE_REPLAN_VERSION = "0.1.0"
LIVE_REPLAN_STATUS = "FRESH_COMPLETE_BOUNDED_FRONTIER_AFTER_OBSERVED_LAW_DELAY"


class ExactObservedLawDateIntegratedReplanEngine(ExactIntegratedEarlyPlayalongSearchEngine):
    """Fresh-engine wrapper that delays the integrated law branch to an observed date."""

    def __init__(self, coordinator, profile):
        super().__init__(coordinator, profile)
        self._observed_law_not_before = None

    def _law_context(self, request, root, *, law_id="limited_conscription", not_before_date=None):
        requested = self._observed_law_not_before if self._observed_law_not_before is not None else not_before_date
        if requested is None:
            # Preserve the authoritative frozen behavior when no live delay is requested.
            try:
                return super()._law_context(request, root, law_id=law_id)
            except TypeError:
                # Development trees may expose the additive not_before parameter already.
                return super()._law_context(request, root, law_id=law_id, not_before_date=None)

        spec = self.country_engine.strategic.catalog.laws.get(law_id)
        if spec is None:
            raise IntegratedPlayalongCountrySearchError(f"source law {law_id!r} not found")
        root_date = parse_date(root.decision_date)
        requested_date = max(root_date, parse_date(requested))
        root_country = self.coordinator._combined_country(
            request, root.strategic_country, root.research_continuation, root_date
        )
        ev = StrategicConditionEvaluator(
            country=root_country,
            world=self._markers(root.strategic_continuation),
            shared=self.shared,
        )
        allowed = ev.eval(spec.block.getone("allowed")) if spec.block.getone("allowed") is not None else True
        available = ev.eval(spec.block.getone("available")) if spec.block.getone("available") is not None else True
        if allowed is not True or available is not True:
            raise IntegratedPlayalongCountrySearchError(
                f"{law_id} is not source-proven allowed+available at integrated root ({allowed}, {available})"
            )
        cost = float(spec.cost or 0.0)
        if cost <= 0:
            raise IntegratedPlayalongCountrySearchError("integrated law proof requires positive source PP cost")

        proof_end = min(request.end_date, root_date + timedelta(days=90))
        no_law = self.coordinator._strategic_run(
            request, root_date, proof_end, root.strategic_country, root.strategic_continuation, (), end_phase="end_of_day"
        )
        by_date = {parse_date(x["date"]): float(x["pp_end"]) for x in no_law.get("pp_history", ()) or ()}
        initial_pp = float(
            root.strategic_continuation.get("political_power", root_country.get("political_power", 0.0)) or 0.0
        )
        action_date = requested_date
        pp_before = None
        while action_date <= proof_end:
            prior = action_date - timedelta(days=1)
            available_pp = initial_pp if action_date == root_date else by_date.get(prior)
            if available_pp is not None and available_pp + 1e-9 >= cost:
                pp_before = float(available_pp)
                break
            action_date += timedelta(days=1)
        if pp_before is None:
            raise IntegratedPlayalongCountrySearchError("selected law never becomes affordable inside proof window")

        # Audit whether the prior day would have rejected the click.  For live recovery
        # this may legitimately be false: the player could simply have missed an already
        # affordable action, which is precisely the May-30 -> May-31 case.
        prior_action = CampaignAction(
            f"integrated-law-prior-{law_id}", action_date - timedelta(days=1), "political_action",
            {"action_type": "law", "id": law_id}, provenance="integrated_playalong_law_guard",
        )
        prior_rejected = False
        try:
            self.coordinator._strategic_run(
                request, root_date, action_date - timedelta(days=1), root.strategic_country,
                root.strategic_continuation, (prior_action,), end_phase="end_of_day",
            )
        except CampaignModelError as exc:
            prior_rejected = "insufficient political power" in str(exc)

        law_action = CampaignAction(
            f"integrated-law-{law_id}", action_date, "political_action",
            {"action_type": "law", "id": law_id}, provenance="integrated_playalong_live_replan_law_choice",
        )
        law_run = self.coordinator._strategic_run(
            request, root_date, action_date, root.strategic_country, root.strategic_continuation,
            (law_action,), end_phase="end_of_day",
        )
        pe = [x for x in law_run.get("political_events", ()) or () if x.get("item_id") == law_id]
        if len(pe) != 1:
            raise IntegratedPlayalongCountrySearchError("law proof did not apply exactly one source political event")
        law_country = deepcopy(dict(law_run["state_events"][-1]["country"]))
        law_markers = dict(law_run.get("continuation_state", {}) or {})
        active_laws = dict(law_markers.get("active_laws", {}) or {})

        fb = ForceBaselineCompiler(self.shared.hoi4_source, self.shared.compact)
        try:
            law_baseline = fb.compile(law_country, {"active_laws": active_laws})
        finally:
            fb.close()
        policy = ContinuousForceLedger.policy_from_baseline(law_baseline, action_date)
        if policy.conscription_law != law_id:
            raise IntegratedPlayalongCountrySearchError("Force Ledger policy did not inherit selected source law")
        root_baseline = self._baseline_from_node(root)
        return (
            IntegratedLawContext(
                law_id, str(spec.group), str(spec.source), action_date.isoformat(), cost,
                prior_rejected, float(root_country.get("war_support", 0.0) or 0.0),
                float(pe[0]["pp_before"]), float(pe[0]["pp_after"]),
                float(root_baseline.effective_recruitable_fraction),
                float(law_baseline.effective_recruitable_fraction), policy,
            ),
            law_action,
        )

    def replan_after_observed_law_delay(
        self, request, *, observed_date: str, end_date: str = "1936-09-01",
        law_id: str = "limited_conscription", max_focus_choices: int = 8,
        max_research_choices_per_slot: int = 3,
    ):
        """Re-run every declared integrated leaf with the law forbidden before observed_date."""
        self._observed_law_not_before = str(observed_date)
        try:
            return super().search_first_integrated_uk_frontier(
                request, end_date=end_date, law_id=law_id,
                max_focus_choices=max_focus_choices,
                max_research_choices_per_slot=max_research_choices_per_slot,
            )
        finally:
            self._observed_law_not_before = None


__all__ = [
    "LIVE_REPLAN_VERSION", "LIVE_REPLAN_STATUS", "ExactObservedLawDateIntegratedReplanEngine",
]

