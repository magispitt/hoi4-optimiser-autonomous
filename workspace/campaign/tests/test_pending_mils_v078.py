from collections import Counter
from copy import deepcopy
from dataclasses import replace
from datetime import date, timedelta
from itertools import product
from types import SimpleNamespace

import pytest

from hoi4_campaign_orchestrator.country_policy import CountryPolicyAxisOption
from hoi4_campaign_orchestrator.pending_mil_allocations import (
    allocate_joint_mil_production, joint_mil_options, record_unused_mil_capacity, validate_pending_mil_evidence,
    source_ground_mil_options,
)
from hoi4_campaign_orchestrator.production_choice_country_search import ProductionChoiceCountrySearchError


def fixture_state(births=(2,)):
    line = dict(line_id="existing", equipment_id="e0", unit_ic=2.0, factories=3,
                resources_per_unit={"steel": 1.0}, factory_type="mil", start_date="1936-01-01")
    production = dict(production_bundle_schema=1, production_lines=[line], pending_new_mil_factories=0, allocation_audit=[])
    before = dict(as_of_date="1936-01-01", mil=3, production_lines={"existing": {**line, "efficiency": 0.31, "produced": 7.0}})
    history, capacity = [], 3
    for index, count in enumerate(births):
        capacity += count
        history.append(dict(date=(date(1936,1,2)+timedelta(days=index)).isoformat(), mil=capacity,
                            line_factories_used=[["existing", 3]]))
    final = {**deepcopy(before), "as_of_date": history[-1]["date"], "mil": capacity}
    final["production_lines"]["existing"]["efficiency"] = 0.4
    result = dict(continuation_state=final, history=history)
    pending = record_unused_mil_capacity(production, before, result)
    state = SimpleNamespace(production=pending, macro_continuation=final,
            checkpoint_date=(date.fromisoformat(final["as_of_date"])+timedelta(days=1)).isoformat())
    return state, before, result


def menu(n):
    return tuple(CountryPolicyAxisOption("production", f"production:e{i}",
        dict(equipment_id=f"e{i}", factories=1, unit_ic=2.0+i, resources_per_unit={"steel": 1.0}, factory_type="mil"),
        "common/units/equipment/infantry.txt", "source fixture") for i in range(n))


def allocation_key(option):
    return tuple((row["available_from"], row["equipment_option"]["payload"]["equipment_id"], row["factories"])
                 for row in option.payload["allocations"])


@pytest.mark.parametrize("births", [(2,), (3,), (2,1), (1,1)])
@pytest.mark.parametrize("equipment_count", [1,2,3])
def test_joint_menu_equals_labelled_factory_bruteforce_quotient(births, equipment_count):
    state, _, _ = fixture_state(births)
    factories = state.production["pending_new_mil_evidence"]["factories"]
    expected = set()
    for labelled in product(range(equipment_count), repeat=len(factories)):
        counts = Counter((f["available_from"], f"e{i}") for f,i in zip(factories, labelled))
        expected.add(tuple((day,equipment,count) for (day,equipment),count in sorted(counts.items())))
    options = joint_mil_options(state, menu(equipment_count))
    assert len(options) == len({x.option_id for x in options}) == len(expected)
    assert {allocation_key(x) for x in options} == expected
    assert options == joint_mil_options(state, tuple(reversed(menu(equipment_count))))


def test_different_availability_cohorts_preserve_four_identities_despite_three_net_counts():
    state, _, _ = fixture_state((1,1))
    options = joint_mil_options(state, menu(2))
    assert len(options) == 4
    totals = set()
    for option in options:
        allocated = allocate_joint_mil_production(state.production, state.macro_continuation, state.checkpoint_date, option)
        totals.add(tuple((x["equipment_id"], x["factories"]) for x in allocated["production_lines"]))
    assert len(totals) == 3


def test_allocation_keeps_existing_macro_history_and_uses_no_efficiency_override():
    state, _, _ = fixture_state((3,))
    original = deepcopy(state.macro_continuation)
    for option in joint_mil_options(state, menu(3)):
        allocated = allocate_joint_mil_production(state.production, state.macro_continuation, state.checkpoint_date, option)
        assert allocated["pending_new_mil_factories"] == 0
        assert sum(x["factories"] for x in allocated["production_lines"]) == 6
        assert all("efficiency" not in line for line in allocated["production_lines"])
        existing = next(x for x in allocated["production_lines"] if x["line_id"] == "existing")
        assert existing["factories"] >= 3 and existing["equipment_id"] == "e0"
        assert state.macro_continuation == original


@pytest.mark.parametrize("field,value", [("efficiency",0.1), ("assignment_history",["old-line"]), ("availability_factor",0.5), ("unknown",1)])
def test_heterogeneous_or_unknown_efficiency_state_fails_closed(field,value):
    state, _, _ = fixture_state()
    state.production["pending_new_mil_evidence"]["factories"][0][field] = value
    with pytest.raises(ProductionChoiceCountrySearchError):
        joint_mil_options(state, menu(2))


def test_stale_evidence_unbalanced_capacity_duplicates_and_excess_bound_fail_closed():
    state, _, _ = fixture_state()
    with pytest.raises(ProductionChoiceCountrySearchError, match="exceeds explicit bound"):
        joint_mil_options(state, menu(3), max_joint_choices=5)
    state.macro_continuation["mil"] += 1
    with pytest.raises(ProductionChoiceCountrySearchError, match="stale"):
        joint_mil_options(state, menu(2))
    state, _, _ = fixture_state()
    state.production["pending_new_mil_evidence"]["factories"][1] = deepcopy(state.production["pending_new_mil_evidence"]["factories"][0])
    with pytest.raises(ProductionChoiceCountrySearchError, match="duplicate"):
        joint_mil_options(state, menu(2))


@pytest.mark.parametrize("change", ["gap", "assigned_extra", "capacity_loss", "changed_line", "no_history"])
def test_capacity_evidence_rejects_incomplete_or_changed_owner_execution(change):
    state, before, result = fixture_state()
    production = deepcopy(state.production)
    production.pop("pending_new_mil_evidence")
    production["pending_new_mil_factories"] = 0
    if change == "gap": result["history"][0]["date"] = "1936-01-03"
    elif change == "assigned_extra": result["history"][0]["line_factories_used"] = [["existing",4]]
    elif change == "capacity_loss": result["history"][0]["mil"] = 2
    elif change == "changed_line": result["continuation_state"]["production_lines"]["existing"]["equipment_id"] = "other"
    elif change == "no_history": result["history"] = []
    with pytest.raises(ProductionChoiceCountrySearchError):
        record_unused_mil_capacity(production, before, result)


def test_joint_action_rejects_changed_counts_and_missing_proof():
    state, _, _ = fixture_state()
    option = joint_mil_options(state, menu(2))[0]
    payload = deepcopy(option.payload)
    payload["allocations"][0]["factories"] += 1
    with pytest.raises(ProductionChoiceCountrySearchError):
        allocate_joint_mil_production(state.production, state.macro_continuation, state.checkpoint_date, replace(option,payload=payload))
    state.production.pop("pending_new_mil_evidence")
    with pytest.raises(ProductionChoiceCountrySearchError, match="complete unused-capacity evidence"):
        joint_mil_options(state, menu(2))


def test_ground_filter_precedes_equipment_breadth_cap():
    from test_checkpoint_conditioned_suffix_search_v071 import req
    cas = replace(menu(1)[0], option_id="production:CAS", source="common/units/equipment/x_plane_airframes.txt")
    class Catalog:
        shared = SimpleNamespace(compact={"records": {"equipment": [1,2,3]}})
        def _production_options(self, request, country, count):
            return (cas, *menu(2))[:request.bounds.max_production_choices]
    assert source_ground_mil_options(Catalog(), req(), {}) == menu(2)


def test_generic_checkpoint_search_passes_joint_actions_to_existing_suffix_owner():
    from test_checkpoint_conditioned_suffix_search_v071 import (
        FakeCoordinator, FakeCountryEngine, FakeSuffixEngine, req, state as owner_state,
    )
    from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import CheckpointConditionedActionGenerator
    from hoi4_campaign_orchestrator.checkpoint_conditioned_suffix_search import CheckpointConditionedSuffixSearchEngine
    from hoi4_campaign_orchestrator.checkpoint_recursive_replan_search import ExactRecursiveCheckpointReplanSearchEngine
    sample, _, _ = fixture_state()
    source = owner_state()
    at = sample.checkpoint_date
    state = replace(source, checkpoint_date=at, production=sample.production, macro_continuation=sample.macro_continuation,
                    strategic_country={**source.strategic_country, "target_date": at},
                    strategic_continuation={**source.strategic_continuation, "next_date": at},
                    research_continuation={**source.research_continuation, "next_date": at}, force_continuation={"next_date": at})
    class Country(FakeCountryEngine):
        shared = SimpleNamespace(compact={"records": {"equipment": [1,2]}})
        def _production_options(self, request, country, count): return menu(2)
    coord = FakeCoordinator()
    coord.country_engine = Country()
    generator = CheckpointConditionedActionGenerator(coord)
    count = ExactRecursiveCheckpointReplanSearchEngine._pending_mils(state)
    universe = generator.generate(req(), state, max_focus_choices=1, pending_unassigned_military_factories=count)
    assert len(universe.production_actions) == 3
    suffix = FakeSuffixEngine()
    result = CheckpointConditionedSuffixSearchEngine(coord, suffix).search(req(), state, universe, end_date="1936-09-01")
    assert result.audit.all_nodes_roundtrip
    assert len(suffix.nodes) == 12
    assert all(x.production["pending_new_mil_factories"] == 0 for x in suffix.nodes)
    assert all(sum(line["factories"] for line in x.production["production_lines"]) == 5 for x in suffix.nodes)
    assert all(x.macro_continuation == sample.macro_continuation for x in suffix.nodes)


@pytest.mark.parametrize("bad", [True, 1.5, -1, "1"])
def test_recursive_pending_count_rejects_coercible_nonintegers(bad):
    from hoi4_campaign_orchestrator.checkpoint_recursive_replan_search import ExactRecursiveCheckpointReplanSearchEngine
    with pytest.raises(ValueError, match="nonnegative integer"):
        ExactRecursiveCheckpointReplanSearchEngine._pending_mils(SimpleNamespace(production={"pending_new_mil_factories": bad}))
