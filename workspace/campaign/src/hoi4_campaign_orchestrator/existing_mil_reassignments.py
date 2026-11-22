from __future__ import annotations

"""Evidence-checked reassignment of operating MILs between existing Macro lines.

Shared Macro owns the represented mechanic: an existing line may change its
factory count while its identity and accumulated line state remain intact.  This
module only enumerates complete line-count choices, binds them to an exact owner
continuation, and records the dated choice.  It never calculates production,
resources, efficiency growth, or model-switch retention.
"""

from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from hashlib import sha256
import json
from math import comb, isfinite
from typing import Any, Mapping, Sequence

from .country_policy import CountryPolicyAxisOption
from .model import parse_date
from .production_aware_country_search import (
    ProductionAwareCountrySearchError,
    _production_lines,
)


SCHEMA = 1
VERSION = "0.1.0"
CONTRACT = "shared_macro_existing_line_count_reassignment_v1"
STATUS = "EXACT_OWNER_BOUND_EXISTING_MIL_LINE_COUNT_REASSIGNMENT"
BOUNDARY = (
    "EXACT inside Shared Macro's represented existing-line count-change semantics; "
    "complete line-count enumeration inside an explicit BOUNDED action cap; no "
    "equipment identity, unit IC, factory type, efficiency, resource, availability, "
    "produced-output or MIO mutation; no model switching; no cross-line quotienting; "
    "physical factory identity is outside Macro's line-level owner model"
)

_MACRO_LINE_FIELDS = {
    "line_id", "equipment_id", "unit_ic", "factories", "efficiency",
    "resources_per_unit", "factory_type", "availability_factor", "produced",
    "mio_organization_id",
}
_INPUT_LINE_FIELDS = {
    "line_id", "equipment_id", "unit_ic", "factories", "efficiency",
    "resources_per_unit", "factory_type", "availability_factor", "start_date",
    "mio_organization_id",
}


class ExistingMilReassignmentError(ProductionAwareCountrySearchError):
    pass


def _require(test: bool, message: str) -> None:
    if not test:
        raise ExistingMilReassignmentError(message)


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _digest(value: Any) -> str:
    return sha256(_canonical(value).encode("utf-8")).hexdigest()


def _integer(value: Any, name: str, minimum: int = 0) -> int:
    _require(type(value) is int and value >= minimum, f"{name} must be an integer >= {minimum}")
    return value


def _normal_resources(value: Any, name: str) -> dict[str, float]:
    _require(isinstance(value, Mapping), f"{name} must be an object")
    out = {str(k): float(v) for k, v in value.items()}
    _require(all(isfinite(v) and v >= 0.0 for v in out.values()), f"{name} must be finite and nonnegative")
    return dict(sorted(out.items()))


def _line_input_state(raw: Mapping[str, Any], checkpoint_date: str) -> dict[str, Any]:
    _require(set(raw) <= _INPUT_LINE_FIELDS, "unknown production-line input field cannot be certified")
    for key in ("line_id", "equipment_id", "unit_ic", "factories"):
        _require(key in raw, f"production line lacks {key}")
    start = raw.get("start_date")
    if start is not None:
        start = parse_date(start).isoformat()
        _require(parse_date(start) <= parse_date(checkpoint_date), "production line is not available at checkpoint")
    efficiency = raw.get("efficiency")
    out = {
        "line_id": str(raw["line_id"]),
        "equipment_id": str(raw["equipment_id"]),
        "unit_ic": float(raw["unit_ic"]),
        "factories": _integer(raw["factories"], "line factories"),
        "efficiency": None if efficiency is None else float(efficiency),
        "resources_per_unit": _normal_resources(raw.get("resources_per_unit", {}), "resources_per_unit"),
        "factory_type": str(raw.get("factory_type", "mil")),
        "availability_factor": float(raw.get("availability_factor", 1.0)),
        "start_date": start,
        "mio_organization_id": None if raw.get("mio_organization_id") is None else str(raw["mio_organization_id"]),
    }
    _require(isfinite(out["unit_ic"]) and out["unit_ic"] > 0.0, "production line unit IC must be positive")
    _require(out["efficiency"] is None or (isfinite(out["efficiency"]) and 0.0 <= out["efficiency"] <= 1.0),
             "production line efficiency is invalid")
    _require(isfinite(out["availability_factor"]) and 0.0 <= out["availability_factor"] <= 1.0,
             "production line availability is invalid")
    return out


def _macro_line_state(raw: Mapping[str, Any]) -> dict[str, Any]:
    _require(set(raw) == _MACRO_LINE_FIELDS, "Macro line state is incomplete or has an unknown field")
    out = {
        "line_id": str(raw["line_id"]),
        "equipment_id": str(raw["equipment_id"]),
        "unit_ic": float(raw["unit_ic"]),
        "factories": _integer(raw["factories"], "Macro line factories"),
        "efficiency": float(raw["efficiency"]),
        "resources_per_unit": _normal_resources(raw["resources_per_unit"], "Macro resources_per_unit"),
        "factory_type": str(raw["factory_type"]),
        "availability_factor": float(raw["availability_factor"]),
        "produced": float(raw["produced"]),
        "mio_organization_id": None if raw["mio_organization_id"] is None else str(raw["mio_organization_id"]),
    }
    _require(isfinite(out["unit_ic"]) and out["unit_ic"] > 0.0, "Macro line unit IC must be positive")
    _require(isfinite(out["efficiency"]) and 0.0 <= out["efficiency"] <= 1.0, "Macro line efficiency is invalid")
    _require(isfinite(out["availability_factor"]) and 0.0 <= out["availability_factor"] <= 1.0, "Macro line availability is invalid")
    _require(isfinite(out["produced"]) and out["produced"] >= 0.0, "Macro line produced total is invalid")
    return out


def _owner_evidence(state: Any) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    checkpoint = parse_date(state.checkpoint_date).isoformat()
    production = deepcopy(dict(state.production))
    _require(production.get("production_bundle_schema") == 1, "reassignment requires a production bundle")
    _require(production.get("pending_new_mil_factories", 0) == 0,
             "existing-line reassignment cannot be combined with pending new MIL allocation")
    macro = state.macro_continuation
    _require(isinstance(macro, Mapping), "reassignment requires Macro continuation state")
    macro = deepcopy(dict(macro))
    if 'finished_model_bindings' in production:
        from .finished_models import validate_finished_line_bindings
        validate_finished_line_bindings(production, macro)
    _require(parse_date(macro.get("as_of_date")) + timedelta(days=1) == parse_date(checkpoint),
             "Macro continuation must end immediately before the reassignment checkpoint")
    _integer(macro.get("mil"), "Macro MIL capacity")
    raw_macro_lines = macro.get("production_lines")
    _require(isinstance(raw_macro_lines, Mapping), "Macro continuation lacks production line history")

    raw_inputs = _production_lines(production)
    inputs = [_line_input_state(x, checkpoint) for x in raw_inputs]
    _require(len({x["line_id"] for x in inputs}) == len(inputs), "duplicate production line identities")
    macro_lines = []
    for key, raw in sorted(raw_macro_lines.items()):
        saved = _macro_line_state(raw)
        _require(str(key) == saved["line_id"], "Macro production-line map key differs from line identity")
        macro_lines.append(saved)
    _require(len({x["line_id"] for x in macro_lines}) == len(macro_lines), "duplicate Macro line identities")
    _require({x["line_id"] for x in inputs} == {x["line_id"] for x in macro_lines},
             "production input and Macro line-history identities differ")

    by_input = {x["line_id"]: x for x in inputs}
    for saved in macro_lines:
        declared = by_input[saved["line_id"]]
        for key in ("equipment_id", "unit_ic", "factories", "resources_per_unit",
                    "factory_type", "availability_factor", "mio_organization_id"):
            _require(declared[key] == saved[key], f"line {saved['line_id']} {key} differs from Macro owner state")
        if declared["efficiency"] is not None:
            _require(abs(declared["efficiency"] - saved["efficiency"]) <= 1e-12,
                     f"line {saved['line_id']} overrides Macro efficiency")

    mil_lines = sorted((x for x in macro_lines if x["factory_type"] == "mil"), key=lambda x: x["line_id"])
    _require(len(mil_lines) >= 2, "reassignment requires at least two represented existing MIL lines")
    capacity = _integer(macro["mil"], "Macro MIL capacity")
    _require(sum(x["factories"] for x in mil_lines) == capacity,
             "every operating MIL must be assigned before existing-line reassignment")
    _require(all(x["factory_type"] in {"mil", "dockyard"} for x in macro_lines),
             "unknown production factory type")

    # Each line remains a distinct history cohort even if its current values happen
    # to match another line. Macro represents factory assignment at line-count
    # granularity, so no cross-line or individual-factory identity is invented.
    evidence = {
        "contract": CONTRACT,
        "checkpoint_date": checkpoint,
        "country_tag": str(state.country_tag),
        "macro_continuation_sha256": _digest(macro),
        "production_sha256": _digest(production),
        "capacity": capacity,
        "line_history": mil_lines,
        "input_lines_sha256": _digest(inputs),
        "history_cohorts": [
            {
                "line_id": x["line_id"],
                "assigned_factories": x["factories"],
                "complete_macro_line_state_sha256": _digest(x),
            }
            for x in mil_lines
        ],
        "efficiency_owner": "Shared Macro dated country modifier schedule and preserved line state",
        "permutation_reduction": "only anonymous capacity already represented inside one Macro line count; no cross-line quotient",
    }
    return evidence, raw_inputs, mil_lines


def enumerate_factory_count_vectors(total: int, line_count: int) -> tuple[tuple[int, ...], ...]:
    """Complete labelled-line weak compositions, used by generation and proof tests."""
    _integer(total, "total factories")
    _integer(line_count, "line count", 1)
    rows = []
    def visit(prefix: tuple[int, ...], remaining: int, slots: int) -> None:
        if slots == 1:
            rows.append((*prefix, remaining))
            return
        for count in range(remaining + 1):
            visit((*prefix, count), remaining - count, slots - 1)
    visit((), total, line_count)
    rows = tuple(rows)
    _require(len(rows) == comb(total + line_count - 1, line_count - 1),
             "factory-count enumeration is incomplete")
    return rows


def _option_for_vector(vector, mil_lines, before, evidence, evidence_sha):
    after = {line["line_id"]: count for line, count in zip(mil_lines, vector)}
    no_change = after == before
    payload = {
        "existing_mil_reassignment_schema": SCHEMA,
        "evidence": evidence,
        "evidence_sha256": evidence_sha,
        "line_factories": dict(sorted(after.items())),
        "is_no_change": no_change,
    }
    kind = "no-change" if no_change else "allocation"
    option_id = f"production:existing-mil-reassignment:{kind}:" + _digest(payload)[:24]
    return CountryPolicyAxisOption(
        "production", option_id, payload,
        "exact Shared Macro continuation plus complete production-line inputs",
        BOUNDARY,
    )


def existing_mil_reassignment_options(state: Any, *, max_choices: int = 4096) -> tuple[CountryPolicyAxisOption, ...]:
    _integer(max_choices, "max reassignment choices", 1)
    evidence, _, mil_lines = _owner_evidence(state)
    total = evidence["capacity"]
    expected = comb(total + len(mil_lines) - 1, len(mil_lines) - 1)
    _require(expected <= max_choices,
             f"complete existing-line reassignment menu ({expected}) exceeds explicit bound {max_choices}")
    before = {x["line_id"]: x["factories"] for x in mil_lines}
    evidence_sha = _digest(evidence)
    choices = []
    for vector in enumerate_factory_count_vectors(total, len(mil_lines)):
        choices.append(_option_for_vector(vector, mil_lines, before, evidence, evidence_sha))
    return tuple(sorted(choices, key=lambda x: (not x.payload["is_no_change"], x.option_id)))


def _validate_action(production: Mapping[str, Any], macro: Mapping[str, Any], checkpoint_date: str, action: Any) -> tuple[list[dict[str, Any]], dict[str, int], dict[str, Any]]:
    class State:
        pass
    state = State()
    _require(getattr(action, "axis", None) == "production", "reassignment action must use the production axis")
    _require(isinstance(getattr(action, "payload", None), Mapping), "reassignment action payload must be an object")
    state.country_tag = str(action.payload.get("evidence", {}).get("country_tag", ""))
    state.checkpoint_date = checkpoint_date
    state.production = production
    state.macro_continuation = macro
    evidence, lines, mil_lines = _owner_evidence(state)
    payload = deepcopy(dict(action.payload))
    _require(set(payload) == {"existing_mil_reassignment_schema", "evidence", "evidence_sha256", "line_factories", "is_no_change"},
             "reassignment action has unknown or missing fields")
    _require(payload["existing_mil_reassignment_schema"] == SCHEMA, "unsupported reassignment action schema")
    _require(payload["evidence"] == evidence and payload["evidence_sha256"] == _digest(evidence),
             "reassignment evidence is stale or incomplete")
    target = payload["line_factories"]
    _require(isinstance(target, Mapping), "line_factories must be an object")
    target = {str(k): _integer(v, "target line factories") for k, v in target.items()}
    expected_ids = {x["line_id"] for x in mil_lines}
    _require(set(target) == expected_ids and sum(target.values()) == evidence["capacity"],
             "reassignment must allocate every operating MIL among every existing MIL line")
    before = {x["line_id"]: x["factories"] for x in mil_lines}
    _require(type(payload["is_no_change"]) is bool and payload["is_no_change"] == (target == before),
             "no-change declaration does not match allocation")
    kind = "no-change" if payload["is_no_change"] else "allocation"
    expected_option = f"production:existing-mil-reassignment:{kind}:" + _digest(payload)[:24]
    _require(action.option_id == expected_option, "reassignment action identity mismatch")
    return lines, target, evidence


def apply_existing_mil_reassignment(production_input: Mapping[str, Any], macro_continuation: Mapping[str, Any], checkpoint_date: str, action: Any) -> dict[str, Any]:
    production = deepcopy(dict(production_input))
    lines, target, evidence = _validate_action(production, macro_continuation, checkpoint_date, action)
    if "unused_mil_observation" in production:
        from .deferred_mil_history import validate_observation
        validate_observation(production, macro_continuation, checkpoint_date, pending=False)
        # All capacity is assigned here. A later unused-capacity observation must
        # start a new chain against the newly selected complete line inputs.
        production.pop("unused_mil_observation")
    before = {}
    for line in lines:
        if str(line.get("factory_type", "mil")) != "mil":
            continue
        line_id = str(line["line_id"])
        before[line_id] = _integer(line["factories"], "line factories")
        line["factories"] = target[line_id]
    _require(sum(target.values()) == macro_continuation["mil"], "reassignment does not fill Macro MIL capacity")
    event = {
        "decision_date": parse_date(checkpoint_date).isoformat(),
        "action": "existing_mil_line_count_reassignment",
        "choice_id": action.option_id,
        "is_no_change": bool(action.payload["is_no_change"]),
        "line_factories_before": dict(sorted(before.items())),
        "line_factories_after": dict(sorted(target.items())),
        "evidence_sha256": action.payload["evidence_sha256"],
        "line_history_before": deepcopy(evidence["line_history"]),
        "owner_contract": CONTRACT,
    }
    histories = [deepcopy(dict(x)) for x in production.get("factory_assignment_history", ()) or ()]
    audits = [deepcopy(dict(x)) for x in production.get("allocation_audit", ()) or ()]
    production.update(
        production_lines=sorted(lines, key=lambda x: str(x["line_id"])),
        allocation_status="EXACT_EXISTING_MIL_LINE_REASSIGNMENT_NO_MODEL_SWITCH",
        modeled_mil_factories=sum(target.values()),
        macro_mil_capacity=int(macro_continuation["mil"]),
        factory_assignment_history=[*histories, event],
        allocation_audit=[*audits, deepcopy(event)],
    )
    return production


def apply_existing_mils_to_node(node: Any, action: Any) -> Any:
    return replace(node, production=apply_existing_mil_reassignment(
        node.production, node.macro_continuation, node.decision_date, action
    ))


__all__ = [
    "SCHEMA", "VERSION", "CONTRACT", "STATUS", "BOUNDARY",
    "ExistingMilReassignmentError", "enumerate_factory_count_vectors",
    "existing_mil_reassignment_options", "apply_existing_mil_reassignment",
    "apply_existing_mils_to_node",
]
