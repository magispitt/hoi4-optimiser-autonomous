"""Exact, opt-in unused-MIL history across committed Macro segments.

Receipts are integrity-checked trusted-owner observations, not signed attestations.
No endpoint-only reconstruction and no independent factory efficiency are used.
"""
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta

from .checkpoint_frontier_artifacts import digest, canonical
from .country_policy import CountryPolicyAxisOption
from .model import parse_date
from .pending_mil_allocations import require, _integer, _assigned
from .production_aware_country_search import _production_lines

CONTRACT = "shared_macro_committed_unused_mil_history_v2"
BOUNDARY = "EXACT committed never-assigned MIL history; BOUNDED source-ground allocation menu; NO_MODEL_SWITCH; no HEURISTIC pruning"
FIELDS = {"contract", "origin", "origin_date", "capacity_before", "capacity_after",
          "macro_after_sha256", "production_lines_sha256", "observation_end",
          "daily_chain_sha256", "factories", "receipt_sha256"}


def _seal(evidence):
    evidence["receipt_sha256"] = digest({k: v for k, v in evidence.items() if k != "receipt_sha256"})
    return evidence


def _save(production, evidence):
    out = deepcopy(dict(production))
    out["unused_mil_observation"] = _seal(evidence)
    out["pending_new_mil_factories"] = len(evidence["factories"])
    if evidence["factories"]:
        out["pending_new_mil_evidence"] = deepcopy(evidence)
    else:
        out.pop("pending_new_mil_evidence", None)
    return out


def validate_observation(production, macro, checkpoint, *, pending=True):
    evidence = production.get("unused_mil_observation")
    require(isinstance(evidence, dict) and set(evidence) == FIELDS and evidence.get("contract") == CONTRACT,
            "complete committed unused-MIL observation required")
    require(evidence["receipt_sha256"] == digest({k: v for k, v in evidence.items() if k != "receipt_sha256"}),
            "unused-MIL receipt integrity mismatch")
    count = _integer(production.get("pending_new_mil_factories"), "pending MIL count", 1 if pending else 0)
    require(evidence["macro_after_sha256"] == digest(macro), "unused MIL evidence is stale for Macro continuation")
    require(evidence["production_lines_sha256"] == digest(_production_lines(production)), "unused MIL production inputs changed")
    require(evidence["capacity_after"] == macro["mil"] == _assigned(_production_lines(production)) + count,
            "pending MIL capacity does not balance")
    require(evidence["capacity_before"] == _assigned(_production_lines(production)), "original assigned MIL count changed")
    require(evidence["observation_end"] == macro["as_of_date"] and
            parse_date(checkpoint) == parse_date(evidence["observation_end"]) + timedelta(days=1),
            "unused MIL evidence must end immediately before checkpoint")
    records = evidence["factories"]
    require(len(records) == count and len({x["factory_id"] for x in records}) == count, "missing or duplicate unused factories")
    cohorts = {}
    for row in records:
        require(set(row) == {"factory_id", "available_from", "assignment_history", "efficiency", "availability_factor"},
                "unknown factory state cannot be quotiented")
        require(row["assignment_history"] == [] and row["efficiency"] is None and row["availability_factor"] == 1.0,
                "unused factory has assignment or efficiency history")
        require(parse_date(evidence["origin_date"]) < parse_date(row["available_from"]) <= parse_date(checkpoint),
                "factory availability lies outside observed history")
        cohorts.setdefault(row["available_from"], []).append(row["factory_id"])
    for day, ids in cohorts.items():
        require(set(ids) == {digest([evidence["origin"], day, i]) for i in range(len(ids))}, "factory birth identity mismatch")
    if count:
        require(production.get("pending_new_mil_evidence") == evidence, "pending evidence differs from committed observation")
    return [(day, tuple(sorted(ids))) for day, ids in sorted(cohorts.items())]


def observe_committed_macro(production, before, result):
    """Consume actual daily results only, never speculative completion predictions."""
    require(isinstance(before, dict), "exact prior Macro continuation required for deferred history")
    lines = _production_lines(production)
    if "production_bundle_schema" not in production:
        production = dict(production_bundle_schema=1, production_lines=lines,
                          allocation_audit=[], pending_new_mil_factories=0,
                          modeled_mil_factories=_assigned(lines))
    assigned = _assigned(lines)
    before_capacity = _integer(before.get("mil"), "before MIL capacity")
    if "unused_mil_observation" in production:
        validate_observation(production, before, parse_date(before["as_of_date"]) + timedelta(days=1), pending=False)
        evidence = deepcopy(production["unused_mil_observation"])
    else:
        require(production.get("pending_new_mil_factories", 0) == 0 and assigned == before_capacity,
                "cannot infer prior unused capacity from endpoint alone")
        origin = digest({"macro": before, "production_lines": lines})
        evidence = dict(contract=CONTRACT, origin=origin, origin_date=before["as_of_date"],
                        capacity_before=assigned, factories=[], daily_chain_sha256=origin)
    expected = {str(x["line_id"]): x["factories"] for x in lines if x.get("factory_type", "mil") == "mil"}
    require(len({str(x["line_id"]) for x in lines}) == len(lines), "duplicate line identity")
    previous = parse_date(before["as_of_date"])
    capacity = before_capacity
    history = result["history"]
    require(bool(history), "consecutive daily Macro evidence required")
    final = result["continuation_state"]
    for day in history:
        at = parse_date(day["date"])
        require(at == previous + timedelta(days=1), "Macro evidence must cover consecutive owner days")
        used = dict(day["line_factories_used"])
        require(all(used.get(key, 0) == value for key, value in expected.items()), "existing MIL use changed in evidence interval")
        new_capacity = _integer(day["mil"], "daily MIL capacity")
        require(new_capacity >= capacity, "capacity loss outside unused-MIL contract")
        available = (at + timedelta(days=1)).isoformat()
        for ordinal in range(new_capacity - capacity):
            evidence["factories"].append(dict(factory_id=digest([evidence["origin"], available, ordinal]),
                available_from=available, assignment_history=[], efficiency=None, availability_factor=1.0))
        evidence["daily_chain_sha256"] = digest([evidence["daily_chain_sha256"], at.isoformat(), new_capacity, sorted(expected.items())])
        capacity, previous = new_capacity, at
    require(capacity == final["mil"] and previous.isoformat() == final["as_of_date"], "Macro final evidence mismatch")
    # Macro may retain inactive historical lines, but none may consume hidden MILs.
    for key, saved in final["production_lines"].items():
        if saved.get("factory_type", "mil") == "mil":
            require(key in expected, "unrepresented historical MIL line outside deferred boundary")
    for line in lines:
        saved = final["production_lines"][str(line["line_id"])]
        require(all(saved.get(k, "mil" if k == "factory_type" else None) == line.get(k, "mil" if k == "factory_type" else None)
                    for k in ("equipment_id", "unit_ic", "factory_type", "factories")), "final line identity differs from inputs")
    evidence.update(capacity_after=capacity, macro_after_sha256=digest(final), production_lines_sha256=digest(lines),
                    observation_end=final["as_of_date"], factories=sorted(evidence["factories"], key=lambda x: x["factory_id"]))
    out = _save(production, evidence)
    validate_observation(out, final, previous + timedelta(days=1), pending=False)
    return out


def after_construction(production, macro, construction, decision_date, legacy_update):
    """Keep the observation through existing CIV/dockyard consequences."""
    validate_observation(production, macro, decision_date, pending=False)
    if construction["building_id"] == "arms_factory":
        out = deepcopy(dict(production))
        require(out["pending_new_mil_factories"] > 0, "MIL completion lacks daily birth evidence")
        out.setdefault("allocation_audit", []).append(dict(decision_date=decision_date.isoformat(),
            completed_building="arms_factory", action="pending_exact_observed_mil_choice",
            pending_new_mil_factories=out["pending_new_mil_factories"]))
        out.update(production_bundle_schema=1, production_lines=_production_lines(production),
                   modeled_mil_factories=_assigned(_production_lines(production)), macro_mil_capacity=macro["mil"])
    else:
        out = {**deepcopy(dict(production)), **legacy_update()}
        before_mils = [x for x in _production_lines(production) if x.get("factory_type", "mil") == "mil"]
        after_mils = [x for x in _production_lines(out) if x.get("factory_type", "mil") == "mil"]
        require(canonical(before_mils) == canonical(after_mils), "non-MIL construction changed MIL assignments")
    evidence = deepcopy(production["unused_mil_observation"])
    evidence["production_lines_sha256"] = digest(_production_lines(out))
    return _save(out, evidence)


def defer_option(state):
    validate_observation(state.production, state.macro_continuation, state.checkpoint_date)
    payload = dict(defer_pending_mil_schema=1, checkpoint_date=state.checkpoint_date,
                   production_sha256=digest(state.production), macro_sha256=digest(state.macro_continuation))
    return CountryPolicyAxisOption("production", "production:defer:" + digest(payload)[:24], payload,
                                   "committed Macro unused-MIL observation", BOUNDARY)


def defer_to_node(node, action):
    from types import SimpleNamespace
    expected = defer_option(SimpleNamespace(production=node.production, macro_continuation=node.macro_continuation,
                                           checkpoint_date=node.decision_date))
    require(action.option_id == expected.option_id and canonical(action.payload) == canonical(expected.payload),
            "defer action evidence mismatch")
    production = deepcopy(dict(node.production))
    production.setdefault("allocation_audit", []).append(dict(decision_date=node.decision_date,
        action="defer_unused_mils", choice_id=action.option_id, pending_new_mil_factories=production["pending_new_mil_factories"],
        receipt_sha256=production["unused_mil_observation"]["receipt_sha256"]))
    return replace(node, production=production)
