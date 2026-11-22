from copy import deepcopy
from datetime import date
from itertools import product
from types import SimpleNamespace

import pytest

from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import CheckpointReplanAction
from hoi4_campaign_orchestrator.existing_mil_reassignments import (
    ExistingMilReassignmentError,
    apply_existing_mil_reassignment,
    enumerate_factory_count_vectors,
    existing_mil_reassignment_options,
)
from hoi4_campaign_orchestrator.model import canonical_json
from hoi4_shared_context.macro import (
    CountryEconomySnapshot,
    MacroConstants,
    MacroStrategy,
    ProductionLineInput,
    simulate_macro_dynamic,
)


def line(line_id, factories, *, equipment=None, efficiency=0.3, produced=20.0,
         resources=None, start_date="1936-01-01", mio=None):
    equipment = equipment or line_id + "_equipment"
    resources = resources or {}
    declared = {
        "line_id": line_id, "equipment_id": equipment, "unit_ic": 5.0,
        "factories": factories, "resources_per_unit": dict(resources),
        "factory_type": "mil", "start_date": start_date,
    }
    if mio is not None:
        declared["mio_organization_id"] = mio
    saved = {
        "line_id": line_id, "equipment_id": equipment, "unit_ic": 5.0,
        "factories": factories, "efficiency": efficiency,
        "resources_per_unit": dict(resources), "factory_type": "mil",
        "availability_factor": 1.0, "produced": produced,
        "mio_organization_id": mio,
    }
    return declared, saved


def state(*pairs, checkpoint="1936-06-01", extra_production=None):
    inputs = [deepcopy(x[0]) for x in pairs]
    saved = {x[1]["line_id"]: deepcopy(x[1]) for x in pairs}
    total = sum(x[1]["factories"] for x in pairs)
    production = {
        "production_bundle_schema": 1,
        "production_lines": inputs,
        "allocation_audit": [],
        "modeled_mil_factories": total,
    }
    production.update(extra_production or {})
    macro = {
        "as_of_date": "1936-05-31", "civ": 10, "mil": total,
        "dockyards": 0, "stockpiles": {}, "fuel": 0.0,
        "construction_progress": {}, "construction_remaining": {},
        "construction_orders": {}, "production_lines": saved, "energy": {},
    }
    return SimpleNamespace(
        country_tag="ENG", checkpoint_date=checkpoint,
        production=production, macro_continuation=macro,
    )


def choose(s, counts):
    for action in existing_mil_reassignment_options(s, max_choices=1000):
        if action.payload["line_factories"] == counts:
            return action
    raise AssertionError(counts)


def test_count_vectors_are_exact_quotient_of_reduced_labelled_factory_enumeration():
    labelled = {
        tuple(selection.count(i) for i in range(3))
        for selection in product(range(3), repeat=4)
    }
    counted = set(enumerate_factory_count_vectors(4, 3))
    assert counted == labelled
    assert len(counted) == 15


def test_one_operating_line_can_be_split_across_two_existing_lines():
    s = state(line("old", 3, efficiency=0.55), line("ready", 0, efficiency=0.20, produced=0.0))
    action = choose(s, {"old": 1, "ready": 2})
    out = apply_existing_mil_reassignment(s.production, s.macro_continuation, s.checkpoint_date, action)
    by_id = {x["line_id"]: x for x in out["production_lines"]}
    assert (by_id["old"]["factories"], by_id["ready"]["factories"]) == (1, 2)
    assert by_id["old"]["equipment_id"] == "old_equipment"
    assert out["factory_assignment_history"][-1]["line_factories_before"] == {"old": 3, "ready": 0}


@pytest.mark.parametrize("before,after", [((3, 2), (2, 3)), ((4, 3), (1, 6))])
def test_two_line_moves_one_or_several_factories(before, after):
    s = state(line("a", before[0]), line("b", before[1]))
    action = choose(s, {"a": after[0], "b": after[1]})
    out = apply_existing_mil_reassignment(s.production, s.macro_continuation, s.checkpoint_date, action)
    assert {x["line_id"]: x["factories"] for x in out["production_lines"]} == {"a": after[0], "b": after[1]}


def test_no_change_is_explicit_and_records_no_change():
    s = state(line("a", 2), line("b", 1))
    menu = existing_mil_reassignment_options(s)
    assert sum(x.payload["is_no_change"] for x in menu) == 1
    action = next(x for x in menu if x.payload["is_no_change"])
    out = apply_existing_mil_reassignment(s.production, s.macro_continuation, s.checkpoint_date, action)
    assert out["factory_assignment_history"][-1]["is_no_change"] is True
    assert action.option_id.startswith("production:existing-mil-reassignment:no-change:")


def test_distinct_efficiencies_and_all_non_count_fields_remain_macro_owned():
    a = line("a", 4, efficiency=0.57, produced=91.0, resources={"steel": 2}, mio="mio_a")
    b = line("b", 1, efficiency=0.19, produced=3.0, resources={"tungsten": 1}, mio="mio_b")
    s = state(a, b)
    action = choose(s, {"a": 1, "b": 4})
    before = deepcopy(s.macro_continuation["production_lines"])
    out = apply_existing_mil_reassignment(s.production, s.macro_continuation, s.checkpoint_date, action)
    assert s.macro_continuation["production_lines"] == before
    history = out["factory_assignment_history"][-1]["line_history_before"]
    by_id = {x["line_id"]: x for x in history}
    assert by_id["a"]["efficiency"] == 0.57 and by_id["b"]["efficiency"] == 0.19
    assert by_id["a"]["produced"] == 91.0 and by_id["a"]["mio_organization_id"] == "mio_a"


def test_equivalent_current_lines_are_not_cross_line_quotiented():
    s = state(line("a", 1, equipment="rifle", efficiency=0.4, produced=10),
              line("b", 1, equipment="rifle", efficiency=0.4, produced=10))
    menu = existing_mil_reassignment_options(s)
    assert {tuple(x.payload["line_factories"].values()) for x in menu} == {(0, 2), (1, 1), (2, 0)}
    evidence = menu[0].payload["evidence"]
    assert evidence["permutation_reduction"].startswith("only anonymous capacity")


def test_different_line_histories_remain_distinct_and_unsafe_to_merge():
    s = state(line("a", 1, equipment="rifle", efficiency=0.4, produced=100),
              line("b", 1, equipment="rifle", efficiency=0.4, produced=5))
    menu = existing_mil_reassignment_options(s)
    assert len(menu) == 3
    cohorts = menu[0].payload["evidence"]["history_cohorts"]
    assert cohorts[0]["complete_macro_line_state_sha256"] != cohorts[1]["complete_macro_line_state_sha256"]
    assert choose(s, {"a": 2, "b": 0}).option_id != choose(s, {"a": 0, "b": 2}).option_id


def _macro(continuation, inputs, start, end, resources=(('steel', 2.0),)):
    initial = CountryEconomySnapshot("ENG", 0, 3, 0, 0, resources, 1)
    parsed = []
    for raw in inputs:
        x = deepcopy(raw)
        x["resources_per_unit"] = tuple(sorted(x.get("resources_per_unit", {}).items()))
        if x.get("start_date") is not None:
            x["start_date"] = date.fromisoformat(x["start_date"])
        parsed.append(ProductionLineInput(**x))
    strategy = MacroStrategy(
        date.fromisoformat(start), date.fromisoformat(end), 0.0,
        production_lines=tuple(parsed),
    )
    return simulate_macro_dynamic(
        initial, strategy, {}, [(date.fromisoformat(start), {})],
        constants=MacroConstants(), continuation_state=continuation,
    ).to_dict()


def test_resource_shortage_changes_only_when_macro_runs_reassigned_counts():
    declared_a, saved_a = line("steel", 3, resources={"steel": 2}, efficiency=0.3)
    declared_b, saved_b = line("free", 0, resources={}, efficiency=0.3, produced=0)
    s = state((declared_a, saved_a), (declared_b, saved_b))
    baseline = _macro(s.macro_continuation, s.production["production_lines"], "1936-06-01", "1936-06-01")
    action = choose(s, {"steel": 1, "free": 2})
    changed = apply_existing_mil_reassignment(s.production, s.macro_continuation, s.checkpoint_date, action)
    reassigned = _macro(s.macro_continuation, changed["production_lines"], "1936-06-01", "1936-06-01")
    assert baseline["history"][0]["resource_shortage"] == (("steel", 4.0),)
    assert reassigned["history"][0]["resource_shortage"] == ()
    assert baseline["history"][0]["line_resource_factor"] != reassigned["history"][0]["line_resource_factor"]


def test_split_resume_equals_one_segment_after_dated_reassignment():
    s = state(line("a", 2, efficiency=0.31), line("b", 1, efficiency=0.22))
    action = choose(s, {"a": 1, "b": 2})
    changed = apply_existing_mil_reassignment(s.production, s.macro_continuation, s.checkpoint_date, action)
    whole = _macro(s.macro_continuation, changed["production_lines"], "1936-06-01", "1936-06-04", resources=())
    first = _macro(s.macro_continuation, changed["production_lines"], "1936-06-01", "1936-06-02", resources=())
    second = _macro(first["continuation_state"], changed["production_lines"], "1936-06-03", "1936-06-04", resources=())
    assert canonical_json(whole["continuation_state"]) == canonical_json(second["continuation_state"])


def test_action_and_result_serialize_round_trip():
    s = state(line("a", 2), line("b", 1))
    option = choose(s, {"a": 0, "b": 3})
    action = CheckpointReplanAction.from_axis_option(option)
    clone = CheckpointReplanAction(**action.to_dict())
    assert canonical_json(action.to_dict()) == canonical_json(clone.to_dict())
    a = apply_existing_mil_reassignment(s.production, s.macro_continuation, s.checkpoint_date, action)
    b = apply_existing_mil_reassignment(s.production, s.macro_continuation, s.checkpoint_date, clone)
    assert canonical_json(a) == canonical_json(b)


def test_stale_or_incomplete_evidence_fails_closed():
    s = state(line("a", 2), line("b", 1))
    action = choose(s, {"a": 1, "b": 2})
    stale = deepcopy(s.macro_continuation)
    stale["production_lines"]["a"]["efficiency"] += 0.01
    with pytest.raises(ExistingMilReassignmentError, match="stale or incomplete"):
        apply_existing_mil_reassignment(s.production, stale, s.checkpoint_date, action)
    incomplete = deepcopy(s.macro_continuation)
    incomplete["production_lines"]["a"].pop("produced")
    with pytest.raises(ExistingMilReassignmentError, match="incomplete"):
        existing_mil_reassignment_options(SimpleNamespace(
            country_tag="ENG", checkpoint_date=s.checkpoint_date,
            production=s.production, macro_continuation=incomplete,
        ))


def test_equipment_identity_change_and_pending_capacity_fail_closed():
    s = state(line("a", 2), line("b", 1))
    action = choose(s, {"a": 1, "b": 2})
    changed = deepcopy(s.production)
    changed["production_lines"][0]["equipment_id"] = "other"
    with pytest.raises(ExistingMilReassignmentError, match="differs from Macro"):
        apply_existing_mil_reassignment(changed, s.macro_continuation, s.checkpoint_date, action)
    pending = state(line("a", 2), line("b", 1), extra_production={"pending_new_mil_factories": 1})
    with pytest.raises(ExistingMilReassignmentError, match="cannot be combined"):
        existing_mil_reassignment_options(pending)


def test_action_cap_fails_before_truncating_complete_menu():
    s = state(line("a", 2), line("b", 2), line("c", 1))
    with pytest.raises(ExistingMilReassignmentError, match="exceeds explicit bound"):
        existing_mil_reassignment_options(s, max_choices=10)
