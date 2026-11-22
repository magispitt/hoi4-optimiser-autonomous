from __future__ import annotations

from dataclasses import replace

import pytest

from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import CheckpointReplanAction
from hoi4_campaign_orchestrator.checkpoint_conditioned_suffix_search import (
    CheckpointConditionedSuffixSearchEngine,
)
from hoi4_campaign_orchestrator.ordinary_force_portfolio import (
    DeploymentTrainingPolicy,
    ExactTrainingPortfolioSpace,
    ExplicitActionSpace,
    FactorizedCheckpointPortfolioSpace,
    SourceTrainingTemplate,
)
from hoi4_campaign_orchestrator.unified_country_search import UnifiedCountryBranchNode
from hoi4_campaign_orchestrator.unified_country_search import UnifiedCountryBranchCandidate

from test_checkpoint_conditioned_suffix_search_v071 import FakeCoordinator, req, state, universe
from test_player_decision_boundaries_v075 import (
    _BoundaryEngine,
    _install_force_fakes,
    _node,
    _req,
)


def templates():
    return (
        SourceTrainingTemplate(
            "eng_infantry_division", "Infantry Division", "template-a", 9000.0,
            (("infantry_equipment_1", 900.0), ("support_equipment_1", 30.0)),
            90.0, "history/units/ENG_1936.txt", "source starting template", {},
        ),
        SourceTrainingTemplate(
            "eng_colonial_garrison", "Colonial Garrison", "template-b", 6000.0,
            (("infantry_equipment_1", 600.0),), 90.0,
            "history/units/ENG_1936.txt", "source starting template", {},
        ),
    )


def policies():
    return (
        DeploymentTrainingPolicy(
            "source_minimum", 0.2, "defines/00_defines.txt:MIN_DIVISION_DEPLOYMENT_TRAINING",
            "minimum fraction of deployment-queue training required before deployment",
        ),
        DeploymentTrainingPolicy(
            "full_queue_training", 1.0, "Force ledger complete queue-training duration",
            "remain in the deployment queue for the full template training duration",
        ),
    )


def test_training_space_is_complete_unique_mixed_and_has_only_source_minimum_or_full():
    space = ExactTrainingPortfolioSpace(
        "1936-09-17", templates(), policies(), max_new_formations=4
    )
    rows = tuple(space.options())
    assert space.count == len(rows) == len({x.option_id for x in rows}) == 70
    assert {order["deployment_training_fraction"] for row in rows
            for order in row.payload["training_orders"]} == {0.2, 1.0}
    assert any(
        len({x["template_id"] for x in row.payload["selections"]}) == 2
        for row in rows
    )
    assert any(
        len({x["policy_id"] for x in row.payload["selections"]}) == 2
        for row in rows
    )
    assert all(sum(row.payload["count_vector"]) <= 4 for row in rows)


def test_factorized_stream_matches_independent_reduced_cartesian_exactly():
    coordinator = FakeCoordinator(); owner = state(); action_universe = universe(coordinator, owner)
    engine = CheckpointConditionedSuffixSearchEngine(coordinator, object())
    force_space = ExactTrainingPortfolioSpace(
        owner.checkpoint_date, templates(), policies(), max_new_formations=1
    )
    factorized = FactorizedCheckpointPortfolioSpace(
        engine, action_universe, owner, force_space=force_space,
        max_nonproduction_portfolios=32,
    )
    streamed = tuple(factorized.iter_portfolios())
    base = engine.enumerate_portfolios(
        action_universe, owner_state=owner, max_portfolios=32
    )
    independent = {
        replace(row, force_action=force).portfolio_id
        for row in base for force in force_space.options()
    }
    assert factorized.count == len(streamed) == len(independent) == 80
    assert {x.portfolio_id for x in streamed} == independent
    receipt = factorized.stream_receipt()
    assert receipt["emitted_count"] == 80
    assert receipt["distinct_force_actions"] == force_space.count


def test_factorized_global_composition_streams_above_legacy_4096_cap_without_truncation():
    coordinator = FakeCoordinator(); owner = state(); action_universe = universe(coordinator, owner)
    engine = CheckpointConditionedSuffixSearchEngine(coordinator, object())
    actions = tuple(
        CheckpointReplanAction(
            "production", f"production:declared:{i}", {"synthetic_declared_id": i},
            "declared reduced scaling fixture", "identity-only enumeration fixture",
        )
        for i in range(300)
    )
    factorized = FactorizedCheckpointPortfolioSpace(
        engine, replace(action_universe, production_actions=()), owner,
        production_space=ExplicitActionSpace(actions, axis="production"),
        force_space=ExactTrainingPortfolioSpace(
            owner.checkpoint_date, templates(), policies(), max_new_formations=1
        ),
        max_nonproduction_portfolios=32,
    )
    receipt = factorized.stream_receipt()
    assert factorized.count == receipt["emitted_count"] == 16 * 300 * 5 == 24000
    assert receipt["distinct_production_actions"] == 300
    assert receipt["distinct_force_actions"] == 5


def test_absent_force_fields_preserve_historical_serialization_and_pending_orders_roundtrip():
    node = _node()
    assert "pending_training_orders" not in node.to_dict()
    assert UnifiedCountryBranchNode.from_dict(node.to_dict()).fingerprint == node.fingerprint
    order = {
        "order_id": "o", "start_date": node.decision_date, "quantity": 1,
        "manpower_per_force": 1000.0, "equipment_per_force": {"rifle": 10.0},
        "training_time_days": 10.0, "deployment_training_fraction": 0.2, "priority": 0,
    }
    changed = replace(node, pending_training_orders=(order,))
    clone = UnifiedCountryBranchNode.from_dict(changed.to_dict())
    assert clone.pending_training_orders == changed.pending_training_orders
    assert clone.fingerprint == changed.fingerprint != node.fingerprint


def test_same_day_boundary_preserves_pending_orders_then_first_force_advance_consumes_them(monkeypatch):
    _install_force_fakes(monkeypatch)
    order = {
        "order_id": "o", "start_date": "1936-05-01", "quantity": 1,
        "manpower_per_force": 1000.0, "equipment_per_force": {"rifle": 10.0},
        "training_time_days": 10.0, "deployment_training_fraction": 0.2, "priority": 0,
    }
    active = {"focus_id": "focus_a", "completion_date": "1936-05-01"}
    immediate = replace(_node(active_focus=active), pending_training_orders=(order,))
    eng = _BoundaryEngine(research_date=None, construction_date=None)
    capture = {}
    eng.evaluate_construction_suffix(
        _req(), immediate, "construction:arms_factory:state1", end_date="1936-05-05",
        stop_at_next_player_decision_boundary=True, owner_boundary_capture=capture,
    )
    assert capture["owner_state"]["pending_training_orders"] == [order]

    calls = []
    import hoi4_campaign_orchestrator.unified_country_search as ucs

    class RecordingLedger:
        @classmethod
        def from_compact(cls, compact):
            return cls()

        def advance(self, force_state, *, end_date, new_training_orders=(), **kwargs):
            calls.append(tuple(new_training_orders))
            from test_player_decision_boundaries_v075 import _ForceState
            from datetime import timedelta
            at = end_date
            return _ForceState((at + timedelta(days=1)).isoformat())

    monkeypatch.setattr(ucs, "ContinuousForceLedger", RecordingLedger)
    later = replace(_node(), pending_training_orders=(order,))
    eng = _BoundaryEngine(research_date=None, construction_date=None)
    terminal = {}
    eng.evaluate_construction_suffix(
        _req(), later, "construction:arms_factory:state1", end_date="1936-05-05",
        terminal_owner_capture=terminal,
    )
    assert calls == [tuple([order])]
    assert "pending_training_orders" not in terminal


def test_intermediate_deployment_training_policy_is_rejected():
    with pytest.raises(Exception, match="exactly source minimum"):
        ExactTrainingPortfolioSpace(
            "1936-09-17", templates(),
            (*policies(), DeploymentTrainingPolicy("source_minimum", 0.5, "invented", "invented")),
            max_new_formations=1,
        )


def test_factorized_force_axis_runs_inside_recursive_campaign_search_and_is_audited():
    from hoi4_campaign_orchestrator import ExactRecursiveCheckpointReplanSearchEngine

    class TerminalSuffix:
        def __init__(self):
            self.nodes = []

        def evaluate_construction_suffix(self, request, node, choice_id, *, end_date,
                                         owner_boundary_capture=None,
                                         terminal_owner_capture=None, **kwargs):
            self.nodes.append(node)
            if owner_boundary_capture is not None:
                owner_boundary_capture.clear()
            if terminal_owner_capture is not None:
                terminal_owner_capture.clear()
                terminal_owner_capture.update(state().to_dict())
            score = float(sum(x["quantity"] for x in node.pending_training_orders))
            return UnifiedCountryBranchCandidate(
                choice_id=choice_id, choice_payload={}, branch_node_fingerprint=node.fingerprint,
                end_date=str(end_date), metrics=(("pp", score),), focus_history=node.focus_history,
                research_history=(), construction_history=(), strategic_continuation_sha256="s",
                research_continuation_sha256="r", macro_continuation_sha256="m",
                force_continuation_sha256="f", future_state_sha256=f"future-{score}",
                suffix_batches=(),
            )

    coordinator = FakeCoordinator(); owner = state(); suffix = TerminalSuffix()
    force_space = ExactTrainingPortfolioSpace(
        owner.checkpoint_date, templates(), policies(), max_new_formations=1
    )

    def factory(at_owner, action_universe, portfolio_engine):
        return FactorizedCheckpointPortfolioSpace(
            portfolio_engine, action_universe, at_owner, force_space=force_space,
            max_nonproduction_portfolios=32,
        )

    result = ExactRecursiveCheckpointReplanSearchEngine(
        coordinator, boundary_suffix_engine=suffix
    ).search(
        req(), owner, end_date="1936-09-01", max_replan_depth=0,
        max_segment_evaluations=100, max_focus_choices=2,
        max_research_choices_per_slot=2,
        political_candidates=({"action_type": "law", "id": "limited_conscription"},),
        portfolio_space_factory=factory,
        portfolio_space_contract="test-force-factorization-v1",
        max_factorized_portfolios_per_boundary=100,
    )
    assert result.audit.portfolios_enumerated == result.audit.segment_evaluations == 80
    assert len(suffix.nodes) == 80
    assert {sum(x["quantity"] for x in n.pending_training_orders) for n in suffix.nodes} == {0, 1}
    audit = result.audit.factorized_space_audits
    assert len(audit) == 1 and audit[0]["evaluated_count"] == 80
    assert audit[0]["distinct_force_actions"] == 5
    assert result.audit.all_nodes_roundtrip is True
