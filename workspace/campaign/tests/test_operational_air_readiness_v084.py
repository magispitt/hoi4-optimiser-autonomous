from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator.force_ledger import ContinuousForceLedger, ForceLedgerContinuation
from hoi4_campaign_orchestrator.finished_models import FinishedProductionModel
from hoi4_campaign_orchestrator.operational_air_readiness import (
    ExplicitAirWingFormationActionSpace,
    OperationalAirOwnerState,
    apply_operational_air_to_owner_state,
    build_air_wing_formation_action,
)
from hoi4_campaign_orchestrator.ordinary_force_portfolio import (
    FactorizedCheckpointPortfolioSpace,
    OperationalAirFactorizedCheckpointPortfolioSpace,
)
from hoi4_campaign_orchestrator.checkpoint_conditioned_suffix_search import (
    CheckpointConditionedSuffixSearchEngine,
)

from test_checkpoint_conditioned_suffix_search_v071 import FakeCoordinator, req, state, universe
from test_force_ledger import baseline


DATA = json.loads(
    (Path(__file__).resolve().parents[1] / "reference/V081_SPECIALIST_HANDOFFS_1.19.2.json")
    .read_text(encoding="utf-8")
)


def fighter_model():
    return FinishedProductionModel.from_mapping(next(
        x for x in DATA["models"]
        if x["domain"] == "air" and "air_superiority" in x["roles"]
    ))


def owner(*, stock=93.0, occupied=112, capacity=2000):
    model = fighter_model()
    force = ContinuousForceLedger(population_yearly_growth_base=0).initialize(
        baseline=baseline(country_tag="ENG"), start_date="1936-05-01",
        initial_stockpile={model.model_id: stock},
    )
    base = {
        "base_id": "ENG-state-125", "state_id": 125,
        "owner_tag": "ENG", "controller_tag": "ENG", "level": capacity // 200,
        "capacity": capacity, "starting_occupied_aircraft": occupied,
        "access_status": "owned_and_controlled",
        "source_path": "history/states/125-EAST_ANGLIA.txt", "source_sha256": "1" * 64,
    }
    air = OperationalAirOwnerState.initial(
        country_tag="ENG", as_of_date="1936-05-01",
        source_set_sha256=DATA["models"][4]["source_set_sha256"],
        deployment_days=2, airbase_capacity_multiplier=200, airbases=(base,),
    )
    return replace(state(), force_continuation=force.to_dict(), operational_air_owner=air.to_dict())


def action(at_owner, *, count=93):
    return build_air_wing_formation_action(
        at_owner, finished_model=fighter_model(), mission_role="air_superiority",
        sub_unit="fighter", aircraft_count=count, target_size=100,
        airbase_id="ENG-state-125", wing_size_source_path="common/units/air.txt",
        wing_size_source_sha256="2" * 64, action_label=f"form-{count}",
    )


def test_operational_air_owner_roundtrip_reserves_exact_stock_and_manpower_once():
    before = owner(); formation = action(before)
    assert formation.ready_date == "1936-05-03"
    after = apply_operational_air_to_owner_state(before, formation)
    force_before = ForceLedgerContinuation.from_mapping(before.force_continuation)
    force_after = ForceLedgerContinuation.from_mapping(after.force_continuation)
    model_id = fighter_model().model_id
    assert dict(force_after.stockpile).get(model_id, 0.0) == 0.0
    assert force_after.free_manpower == force_before.free_manpower - 93 * 20
    assert force_after.fielded_manpower == force_before.fielded_manpower + 93 * 20
    air = OperationalAirOwnerState.from_mapping(after.operational_air_owner)
    assert air.wings[0]["aircraft_count"] == 93
    assert air.wings[0]["lifecycle_status"] == "deploying"
    assert air.operational_ready_wing_ids == ()
    clone = type(after).from_mapping(after.to_dict())
    assert clone.fingerprint == after.fingerprint
    assert clone.operational_air_owner == after.operational_air_owner
    with pytest.raises(Exception, match="stale|already applied"):
        apply_operational_air_to_owner_state(after, formation)


def test_two_day_source_deployment_transition_prevents_false_readiness():
    after = apply_operational_air_to_owner_state(owner(), action(owner()))
    air = OperationalAirOwnerState.from_mapping(after.operational_air_owner)
    assert air.advance_to("1936-05-02").operational_ready_wing_ids == ()
    ready = air.advance_to("1936-05-03")
    split_resume = air.advance_to("1936-05-02").advance_to("1936-05-03")
    assert split_resume.to_dict() == ready.to_dict()
    assert ready.operational_ready_wing_ids == (ready.wings[0]["wing_id"],)
    false = ready.to_dict(); false["as_of_date"] = "1936-05-02"; false.pop("fingerprint")
    with pytest.raises(Exception, match="lifecycle"):
        OperationalAirOwnerState.from_mapping(false)


@pytest.mark.parametrize("case", ["aircraft", "manpower", "capacity", "model_switch", "training"])
def test_resource_capacity_model_and_training_boundaries_fail_closed(case):
    if case == "aircraft":
        with pytest.raises(Exception, match="aircraft stock"):
            action(owner(stock=92), count=93)
        return
    if case == "manpower":
        at = owner()
        force = ForceLedgerContinuation.from_mapping(at.force_continuation)
        at = replace(at, force_continuation=replace(force, free_manpower=100.0).to_dict())
        with pytest.raises(Exception, match="manpower"):
            action(at)
        return
    if case == "capacity":
        with pytest.raises(Exception, match="capacity"):
            action(owner(occupied=1950), count=93)
        return
    after = apply_operational_air_to_owner_state(owner(), action(owner()))
    raw = deepcopy(after.operational_air_owner); raw.pop("fingerprint")
    if case == "model_switch":
        raw["wings"][0]["model_id"] = "changed-model"
        with pytest.raises(Exception, match="model identity"):
            OperationalAirOwnerState.from_mapping(raw)
    else:
        raw["wings"][0]["training_status"] = "exercising"
        with pytest.raises(Exception, match="exercise"):
            OperationalAirOwnerState.from_mapping(raw)


def test_air_axis_streams_over_ordinary_portfolios_and_applies_before_force():
    coordinator = FakeCoordinator(); at = owner(); action_universe = universe(coordinator, at)
    portfolio_engine = CheckpointConditionedSuffixSearchEngine(coordinator, object())
    upstream = FactorizedCheckpointPortfolioSpace(
        portfolio_engine, action_universe, at, max_nonproduction_portfolios=32,
    )
    air_space = ExplicitAirWingFormationActionSpace((action(at).to_checkpoint_action(),))
    factorized = OperationalAirFactorizedCheckpointPortfolioSpace(upstream, air_space)
    streamed = tuple(factorized.iter_portfolios())
    assert factorized.count == len(streamed) == upstream.count * 2 == 32
    assert sum(x.operational_air_action is not None for x in streamed) == upstream.count
    assert len({x.portfolio_id for x in streamed}) == factorized.count
    receipt = factorized.stream_receipt()
    assert receipt["distinct_operational_air_actions"] == 1
    selected = next(x for x in streamed if x.operational_air_action is not None)
    node = portfolio_engine._node_for_portfolio(req(), at, action_universe, selected)
    node_air = OperationalAirOwnerState.from_mapping(node.operational_air_owner)
    node_force = ForceLedgerContinuation.from_mapping(node.force_continuation)
    assert node_air.wings[0]["aircraft_count"] == 93
    assert dict(node_force.stockpile).get(fighter_model().model_id, 0.0) == 0.0


def test_absent_optional_air_owner_preserves_v083_serialization_identity():
    old = state()
    assert "operational_air_owner" not in old.to_dict()
    assert type(old).from_mapping(old.to_dict()).fingerprint == old.fingerprint
