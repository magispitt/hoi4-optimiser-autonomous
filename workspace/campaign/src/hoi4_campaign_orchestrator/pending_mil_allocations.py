"""Joint choices for proven unused MIL capacity; Macro owns every efficiency value.

Equivalence is restricted to unused factories first observed on the same owner
day. Different availability cohorts retain their allocation identity. Existing
line assignments and equipment identities never change here.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from itertools import combinations_with_replacement, product
from math import comb
from pathlib import PurePosixPath

from .checkpoint_frontier_artifacts import canonical, digest
from .country_policy import CountryPolicyAxisOption
from .model import parse_date
from .production_aware_country_search import _production_lines
from .production_choice_country_search import GROUND_EQUIPMENT_SOURCE_FILES, ProductionChoiceCountrySearchError

CONTRACT = "shared_macro_0.12_never_assigned_capacity_v1"
BOUNDARY = ("EXACT joint allocations inside the BOUNDED conventional ground-equipment menu; "
            "same-date never-assigned factory equivalence only; distinct availability cohorts retained; "
            "Macro owns destination-line efficiency; no existing-factory reassignment or model switching")


def require(test, message):
    if not test:
        raise ProductionChoiceCountrySearchError(message)


def _integer(value, name, minimum=0):
    require(type(value) is int and value >= minimum, f"{name} must be an integer >= {minimum}")
    return value


def _assigned(lines):
    return sum(_integer(x.get("factories"), "line factories") for x in lines if x.get("factory_type", "mil") == "mil")


def record_unused_mil_capacity(production, before_macro, macro_result):
    """Record capacity actually added by an authoritative, uninterrupted Macro run.

    All previously available MILs must have been assigned, and all existing MIL
    inputs must retain their counts. Full daily used-factory evidence proves that
    the added capacity was never assigned, hence has no independent efficiency
    history in this owner model. Source/state provenance belongs to the caller.
    """
    require(production.get("pending_new_mil_factories", 0) == 0, "cannot replace prior pending capacity evidence")
    lines = _production_lines(production)
    before = _integer(before_macro.get("mil"), "before MIL capacity")
    require(_assigned(lines) == before, "all pre-existing MIL capacity must be assigned")
    final = macro_result["continuation_state"]
    history = macro_result["history"]
    require(bool(history), "daily Macro evidence is required")
    previous_date = parse_date(before_macro["as_of_date"])
    records = []
    expected = {str(x["line_id"]): x["factories"] for x in lines if x.get("factory_type", "mil") == "mil"}
    require(len({str(x["line_id"]) for x in lines}) == len(lines), "duplicate production-line identities")
    require(set(before_macro["production_lines"]) == {str(x["line_id"]) for x in lines}, "initial line history differs from declared inputs")
    for line in lines:
        saved = before_macro["production_lines"][str(line["line_id"])]
        require(all(saved.get(key, "mil" if key == "factory_type" else None) == line.get(key, "mil" if key == "factory_type" else None)
                    for key in ("equipment_id", "unit_ic", "factory_type", "factories")), "initial production line identity changed")
    source_id = digest({"before_macro": before_macro, "production_lines": lines})
    capacity = before
    for day in history:
        at = parse_date(day["date"])
        require(at == previous_date + timedelta(days=1), "Macro evidence must cover consecutive owner days")
        used = dict(day["line_factories_used"])
        require(all(used.get(key, 0) == count for key, count in expected.items()), "existing MIL use changed in evidence interval")
        require(sum(v for k,v in used.items() if k in expected) == before, "incomplete existing factory-use evidence")
        available = _integer(day["mil"], "daily MIL capacity")
        require(available >= capacity, "capacity loss is outside unused-MIL evidence contract")
        for ordinal in range(available-capacity):
            records.append({"factory_id": digest([source_id, at.isoformat(), ordinal]),
                            "available_from": (at + timedelta(days=1)).isoformat(),
                            "assignment_history": [], "efficiency": None, "availability_factor": 1.0})
        capacity, previous_date = available, at
    require(capacity == final["mil"] and previous_date.isoformat() == final["as_of_date"], "Macro final evidence mismatch")
    require(len(records) >= 2, "joint capacity evidence requires at least two new MILs")
    final_lines = final["production_lines"]
    require(set(final_lines) == {str(x["line_id"]) for x in lines}, "new or omitted production-line history in evidence")
    for line in lines:
        saved = final_lines[str(line["line_id"])]
        require(all(saved.get(key, "mil" if key == "factory_type" else None) == line.get(key, "mil" if key == "factory_type" else None)
                    for key in ("equipment_id", "unit_ic", "factory_type", "factories")), "existing production line identity changed")
    evidence = {"contract": CONTRACT, "macro_before_sha256": digest(before_macro),
                "macro_after_sha256": digest(final), "macro_result_sha256": digest(macro_result),
                "production_lines_sha256": digest(lines), "capacity_before": before, "capacity_after": capacity,
                "observation_end": final["as_of_date"], "factories": sorted(records, key=lambda x:x["factory_id"])}
    out = deepcopy(dict(production))
    out.update(pending_new_mil_factories=len(records), pending_new_mil_evidence=evidence)
    return out


def validate_pending_mil_evidence(production, macro_continuation, checkpoint_date):
    if production.get("pending_new_mil_evidence", {}).get("contract") == "shared_macro_committed_unused_mil_history_v2":
        from .deferred_mil_history import validate_observation
        return validate_observation(production, macro_continuation, checkpoint_date)
    count = _integer(production.get("pending_new_mil_factories"), "pending MIL count", 2)
    evidence = production.get("pending_new_mil_evidence")
    require(isinstance(evidence, dict) and evidence.get("contract") == CONTRACT, "multiple pending MILs require complete unused-capacity evidence")
    require(set(evidence) == {"contract", "macro_before_sha256", "macro_after_sha256", "macro_result_sha256",
                             "production_lines_sha256", "capacity_before", "capacity_after", "observation_end", "factories"}, "unknown or missing evidence fields")
    require(evidence["macro_after_sha256"] == digest(macro_continuation), "unused MIL evidence is stale for Macro continuation")
    lines = _production_lines(production)
    require(evidence["production_lines_sha256"] == digest(lines), "unused MIL evidence has changed production lines")
    require(evidence["capacity_after"] == macro_continuation["mil"] == _assigned(lines)+count
            and evidence["capacity_before"] == _assigned(lines), "pending MIL capacity does not balance")
    require(parse_date(checkpoint_date) == parse_date(evidence["observation_end"]) + timedelta(days=1), "unused MIL evidence must end immediately before checkpoint")
    records = evidence["factories"]
    require(len(records) == count and len({x["factory_id"] for x in records}) == count, "missing or duplicate unused factories")
    cohorts = defaultdict(list)
    for factory in records:
        require(set(factory) == {"factory_id", "available_from", "assignment_history", "efficiency", "availability_factor"}, "unknown factory state cannot be quotiented")
        require(factory["assignment_history"] == [] and factory["efficiency"] is None and factory["availability_factor"] == 1.0,
                "only fully available, never-assigned factories without efficiency history are supported")
        require(parse_date(factory["available_from"]) <= parse_date(checkpoint_date), "factory is not available yet")
        cohorts[factory["available_from"]].append(factory["factory_id"])
    return [(day, tuple(sorted(ids))) for day,ids in sorted(cohorts.items())]


def joint_mil_options(state, equipment_options, *, max_joint_choices=4096):
    cohorts = validate_pending_mil_evidence(state.production, state.macro_continuation, state.checkpoint_date)
    _integer(max_joint_choices, "max joint choices", 1)
    options = tuple(sorted(equipment_options, key=lambda x:x.option_id))
    require(bool(options) and len({x.payload["equipment_id"] for x in options}) == len(options), "equipment menu must be nonempty and unique")
    for option in options:
        require(option.axis == "production" and option.payload.get("factory_type", "mil") == "mil"
                and option.payload.get("factories") == 1, "joint menu requires unit MIL equipment choices")
        require(PurePosixPath(option.source.replace("\\", "/")).name in GROUND_EQUIPMENT_SOURCE_FILES,
                "joint MIL choices require conventional ground-equipment source rows")
    total = 1
    for _, ids in cohorts:
        total *= comb(len(ids)+len(options)-1, len(options)-1)
    require(total <= max_joint_choices, f"complete joint allocation menu ({total}) exceeds explicit bound {max_joint_choices}")
    choices = []
    for selections in product(*(combinations_with_replacement(range(len(options)), len(ids)) for _,ids in cohorts)):
        allocations = []
        for (day, ids), selection in zip(cohorts, selections):
            for index, count in sorted(Counter(selection).items()):
                option = options[index]
                allocations.append({"available_from": day, "factories": count,
                    "equipment_option": option.to_dict()})
        payload = {"joint_pending_mil_schema": 1, "evidence_sha256": digest(state.production["pending_new_mil_evidence"]),
                   "allocations": allocations, "equivalence_cohorts": [{"available_from": d, "factory_ids": list(ids)} for d,ids in cohorts]}
        choices.append(CountryPolicyAxisOption("production", "production:joint:" + digest(payload)[:24], payload,
                         "source-costed conventional ground equipment + exact Macro unused-capacity evidence", BOUNDARY))
    return tuple(sorted(choices, key=lambda x:x.option_id))


def source_ground_mil_options(country_engine, request, country):
    """Apply the ground-equipment boundary before the declared equipment cap.

    The generic catalog starts with uppercase legacy CAS IDs. Truncating it first
    would exclude valid ground choices merely because unrelated rows sort first.
    """
    size = len(country_engine.shared.compact["records"]["equipment"])
    broad = replace(request, bounds=replace(request.bounds, max_production_choices=max(1, size)))
    rows = country_engine._production_options(broad, country, 1)
    ground = tuple(x for x in rows if PurePosixPath(x.source.replace("\\", "/")).name in GROUND_EQUIPMENT_SOURCE_FILES)
    require(bool(ground), "no source-unlocked conventional ground equipment")
    return ground[:request.bounds.max_production_choices]


def allocate_joint_mils_to_node(node, action):
    return replace(node, production=allocate_joint_mil_production(node.production, node.macro_continuation, node.decision_date, action))


def allocate_joint_mil_production(production_input, macro_continuation, checkpoint_date, action):
    # Small immutable adapter keeps the public Macro-only entry point independent
    # of campaign node construction; no owner state is fabricated.
    from types import SimpleNamespace
    node = SimpleNamespace(production=production_input, macro_continuation=macro_continuation, decision_date=checkpoint_date)
    production = deepcopy(dict(node.production))
    cohorts = validate_pending_mil_evidence(production, node.macro_continuation, node.decision_date)
    payload = dict(action.payload)
    require(payload.get("joint_pending_mil_schema") == 1 and payload.get("evidence_sha256") == digest(production["pending_new_mil_evidence"]), "joint allocation evidence mismatch")
    equipment = {}
    for row in payload["allocations"]:
        option = CountryPolicyAxisOption(**row["equipment_option"])
        equipment[option.option_id] = option
    # Validate the complete canonical choice, including cohort totals and legal
    # structure, using the same enumerator. Node supplies the exact owner fields.
    class State:
        pass
    state = State()
    state.production, state.macro_continuation, state.checkpoint_date = production, node.macro_continuation, node.decision_date
    valid = {x.option_id: x for x in joint_mil_options(state, tuple(equipment.values()))}
    require(action.option_id in valid and canonical(valid[action.option_id].payload) == canonical(payload), "joint allocation is not canonical or complete")
    lines = _production_lines(production)
    additions = Counter()
    for row in payload["allocations"]:
        additions[row["equipment_option"]["payload"]["equipment_id"]] += row["factories"]
    for equipment_id, count in sorted(additions.items()):
        option = next(x for x in equipment.values() if x.payload["equipment_id"] == equipment_id)
        matches = [x for x in lines if x.get("factory_type", "mil") == "mil" and x["equipment_id"] == equipment_id]
        require(len(matches) <= 1, "same equipment on multiple lines is outside joint allocation boundary")
        if matches:
            line = matches[0]
            require(line["unit_ic"] == option.payload["unit_ic"] and line.get("resources_per_unit", {}) == option.payload.get("resources_per_unit", {}), "source equipment identity differs from existing line")
            line["factories"] += count
        else:
            lines.append({"line_id": f"incremental-{equipment_id}-{node.decision_date}", "equipment_id": equipment_id,
                          "unit_ic": option.payload["unit_ic"], "factories": count,
                          "resources_per_unit": deepcopy(option.payload.get("resources_per_unit", {})),
                          "factory_type": "mil", "start_date": node.decision_date})
    require(_assigned(lines) == node.macro_continuation["mil"], "joint allocation must fill exact Macro capacity")
    evidence = production.pop("pending_new_mil_evidence")
    production.pop("unused_mil_observation", None)
    production.update(production_lines=sorted(lines, key=lambda x:x["line_id"]), pending_new_mil_factories=0,
                      modeled_mil_factories=_assigned(lines), allocation_status="EXACT_JOINT_UNUSED_MIL_ALLOCATION")
    production.setdefault("allocation_audit", []).append({"decision_date": node.decision_date,
        "action": "joint_unused_mil_allocation", "choice_id": action.option_id, "payload": payload, "evidence": evidence})
    return production
