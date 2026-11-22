
from __future__ import annotations

"""Observed live-checkpoint recovery over a frozen HOI4 play-along frontier.

This module is deliberately narrow. It does not re-run HOI4 mechanics. It binds an
observed player checkpoint to an existing v0.63-style advisor plus the exact v0.62-style
integrated frontier, filters to histories compatible with irreversible observed branch
choices, and re-selects the fieldability-best continuation inside that already-evaluated
universe.

If the live numeric state differs from every represented candidate at the frozen horizon,
or if a player action falls outside the represented universe, the module fails closed and
emits a replay request for the owning Strategic/Research/Macro/Force continuations.
"""

from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json
from typing import Any, Mapping, Sequence

RECOVERY_SCHEMA = 1
RECOVERY_VERSION = "0.1.0"
RECOVERY_STATUS = "BRANCH_AWARE_OBSERVED_CHECKPOINT_RECOVERY_OVER_FROZEN_FRONTIER"
RECOVERY_BOUNDARY = (
    "EXACT_ONLY_WITHIN_THE_ALREADY_EVALUATED_INTEGRATED_FRONTIER; "
    "NO_LATE_CLICK_REPLAY_OR_NEW_HOI4_ARITHMETIC; NUMERIC_DIVERGENCE_FAILS_CLOSED_TO_OWNER_REPLAY"
)


class PlayalongRecoveryError(ValueError):
    pass


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except Exception as exc:
        raise PlayalongRecoveryError(f"invalid ISO date: {value!r}") from exc


def _tuple_str(value: Any, field: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str) or not isinstance(value, Sequence):
        raise PlayalongRecoveryError(f"{field} must be an array")
    return tuple(str(x) for x in value)


@dataclass(frozen=True, slots=True)
class ObservedPlayalongCheckpoint:
    country_tag: str
    date: str
    source_advisor_fingerprint: str
    first_construction_choice_id: str | None = None
    law_choice_id: str | None = None
    production_choice_id: str | None = None
    completed_action_ids: tuple[str, ...] = ()
    deployed_target_forces: int | None = None
    last_target_deployment_date: str | None = None
    queued_target_forces: int | None = None
    limiting_dimensions: tuple[str, ...] | None = None
    next_unit_training_fill: float | None = None
    next_unit_equipment_fill: float | None = None
    next_unit_manpower_fill: float | None = None
    final_free_manpower: float | None = None

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "ObservedPlayalongCheckpoint":
        country = str(raw.get("country_tag", "")).strip()
        if not country:
            raise PlayalongRecoveryError("country_tag is required")
        observed_date = str(raw.get("date", "")).strip()
        parse_date(observed_date)
        advisor_fp = str(raw.get("source_advisor_fingerprint", "")).strip()
        if not advisor_fp:
            raise PlayalongRecoveryError("source_advisor_fingerprint is required")

        def opt_int(name: str) -> int | None:
            value = raw.get(name)
            if value is None:
                return None
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise PlayalongRecoveryError(f"{name} must be a nonnegative integer or null")
            return value

        def opt_float(name: str) -> float | None:
            value = raw.get(name)
            if value is None:
                return None
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise PlayalongRecoveryError(f"{name} must be numeric or null")
            return float(value)

        limiting_raw = raw.get("limiting_dimensions")
        limiting = None if limiting_raw is None else _tuple_str(limiting_raw, "limiting_dimensions")
        last = raw.get("last_target_deployment_date")
        if last is not None:
            last = str(last)
            parse_date(last)

        return cls(
            country_tag=country,
            date=observed_date,
            source_advisor_fingerprint=advisor_fp,
            first_construction_choice_id=(None if raw.get("first_construction_choice_id") is None else str(raw.get("first_construction_choice_id"))),
            law_choice_id=(None if raw.get("law_choice_id") is None else str(raw.get("law_choice_id"))),
            production_choice_id=(None if raw.get("production_choice_id") is None else str(raw.get("production_choice_id"))),
            completed_action_ids=_tuple_str(raw.get("completed_action_ids", ()), "completed_action_ids"),
            deployed_target_forces=opt_int("deployed_target_forces"),
            last_target_deployment_date=last,
            queued_target_forces=opt_int("queued_target_forces"),
            limiting_dimensions=limiting,
            next_unit_training_fill=opt_float("next_unit_training_fill"),
            next_unit_equipment_fill=opt_float("next_unit_equipment_fill"),
            next_unit_manpower_fill=opt_float("next_unit_manpower_fill"),
            final_free_manpower=opt_float("final_free_manpower"),
        )

    @property
    def numeric_state_supplied(self) -> bool:
        return any(
            value is not None
            for value in (
                self.deployed_target_forces,
                self.last_target_deployment_date,
                self.queued_target_forces,
                self.limiting_dimensions,
                self.next_unit_training_fill,
                self.next_unit_equipment_fill,
                self.next_unit_manpower_fill,
                self.final_free_manpower,
            )
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "country_tag": self.country_tag,
            "date": self.date,
            "source_advisor_fingerprint": self.source_advisor_fingerprint,
            "first_construction_choice_id": self.first_construction_choice_id,
            "law_choice_id": self.law_choice_id,
            "production_choice_id": self.production_choice_id,
            "completed_action_ids": list(self.completed_action_ids),
            "deployed_target_forces": self.deployed_target_forces,
            "last_target_deployment_date": self.last_target_deployment_date,
            "queued_target_forces": self.queued_target_forces,
            "limiting_dimensions": None if self.limiting_dimensions is None else list(self.limiting_dimensions),
            "next_unit_training_fill": self.next_unit_training_fill,
            "next_unit_equipment_fill": self.next_unit_equipment_fill,
            "next_unit_manpower_fill": self.next_unit_manpower_fill,
            "final_free_manpower": self.final_free_manpower,
        }


@dataclass(frozen=True, slots=True)
class RecoveryDifference:
    field: str
    expected: Any
    observed: Any

    def to_dict(self) -> dict[str, Any]:
        return {"field": self.field, "expected": self.expected, "observed": self.observed}


@dataclass(frozen=True, slots=True)
class RecoveryAction:
    date: str
    category: str
    action_id: str
    instruction: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "category": self.category,
            "action_id": self.action_id,
            "instruction": self.instruction,
        }


@dataclass(frozen=True, slots=True)
class PlayalongRecoveryResult:
    country_tag: str
    observed_date: str
    classification: str
    source_advisor_fingerprint: str
    source_frontier_fingerprint: str
    compatible_path_ids: tuple[str, ...]
    fieldability_best_path_ids: tuple[str, ...]
    recommended_path_id: str | None
    remaining_branch_actions: tuple[RecoveryAction, ...]
    remaining_common_actions: tuple[RecoveryAction, ...]
    state_differences: tuple[RecoveryDifference, ...]
    replay_request: Mapping[str, Any] | None
    schema_version: int = RECOVERY_SCHEMA
    version: str = RECOVERY_VERSION
    status: str = RECOVERY_STATUS
    boundary: str = RECOVERY_BOUNDARY

    @property
    def fingerprint(self) -> str:
        return "playalongrecovery-" + sha256(
            canonical_json(self.to_dict(include_fingerprint=False)).encode("utf-8")
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version,
            "version": self.version,
            "status": self.status,
            "boundary": self.boundary,
            "country_tag": self.country_tag,
            "observed_date": self.observed_date,
            "classification": self.classification,
            "source_advisor_fingerprint": self.source_advisor_fingerprint,
            "source_frontier_fingerprint": self.source_frontier_fingerprint,
            "compatible_path_ids": list(self.compatible_path_ids),
            "fieldability_best_path_ids": list(self.fieldability_best_path_ids),
            "recommended_path_id": self.recommended_path_id,
            "remaining_branch_actions": [x.to_dict() for x in self.remaining_branch_actions],
            "remaining_common_actions": [x.to_dict() for x in self.remaining_common_actions],
            "state_differences": [x.to_dict() for x in self.state_differences],
            "replay_request": None if self.replay_request is None else dict(self.replay_request),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


def _choice_from_completed_actions(observed: ObservedPlayalongCheckpoint) -> tuple[str | None, str | None, str | None, str | None]:
    first = observed.first_construction_choice_id
    law = observed.law_choice_id
    production = observed.production_choice_id
    second: str | None = None
    for action_id in observed.completed_action_ids:
        if action_id.startswith("construction:") and action_id.endswith(":state120"):
            if first is not None and first != action_id:
                raise PlayalongRecoveryError("first construction choice conflicts with completed_action_ids")
            first = action_id
        elif action_id.startswith("law:"):
            if law is not None and law != action_id:
                raise PlayalongRecoveryError("law choice conflicts with completed_action_ids")
            law = action_id
        elif action_id.startswith("production:") and action_id != "production:opening":
            if production is not None and production != action_id:
                raise PlayalongRecoveryError("production choice conflicts with completed_action_ids")
            production = action_id
        elif action_id.startswith("construction:") and action_id.endswith(":state121"):
            second = action_id
    return first, law, production, second


def _candidate_metrics(candidate: Mapping[str, Any]) -> Mapping[str, Any]:
    metrics = candidate.get("fieldable_metrics")
    if not isinstance(metrics, Mapping):
        raise PlayalongRecoveryError("integrated candidate is missing fieldable_metrics")
    return metrics


def _horizon_metric_differences(candidate: Mapping[str, Any], observed: ObservedPlayalongCheckpoint) -> tuple[RecoveryDifference, ...]:
    m = _candidate_metrics(candidate)
    pairs = (
        ("deployed_target_forces", m.get("deployed_forces"), observed.deployed_target_forces),
        ("last_target_deployment_date", m.get("last_deployment_date"), observed.last_target_deployment_date),
        ("queued_target_forces", m.get("queued_forces"), observed.queued_target_forces),
        ("limiting_dimensions", tuple(m.get("limiting_dimensions", ())), observed.limiting_dimensions),
        ("next_unit_training_fill", m.get("next_unit_training_fill"), observed.next_unit_training_fill),
        ("next_unit_equipment_fill", m.get("next_unit_equipment_fill"), observed.next_unit_equipment_fill),
        ("next_unit_manpower_fill", m.get("next_unit_manpower_fill"), observed.next_unit_manpower_fill),
        ("final_free_manpower", m.get("final_free_manpower"), observed.final_free_manpower),
    )
    out: list[RecoveryDifference] = []
    for field, expected, got in pairs:
        if got is None:
            continue
        if expected != got:
            out.append(RecoveryDifference(field, expected, got))
    return tuple(out)


def _last_date_key(candidate: Mapping[str, Any]) -> str:
    value = _candidate_metrics(candidate).get("last_deployment_date")
    return "9999-12-31" if value is None else str(value)


def fieldability_best(candidates: Sequence[Mapping[str, Any]]) -> tuple[Mapping[str, Any], ...]:
    """Choose only by the declared v0.62 fieldability objective.

    More deployed forces is better. Among candidates fielding the same number by the
    common horizon, an earlier last target deployment is better. If both are equal, all
    tied candidates survive; no hidden PP/CIV/MIL/naval conversion or further utility
    score is introduced.
    """
    if not candidates:
        return ()
    max_deployed = max(int(_candidate_metrics(x).get("deployed_forces", -1)) for x in candidates)
    rows = [x for x in candidates if int(_candidate_metrics(x).get("deployed_forces", -1)) == max_deployed]
    best_last = min(_last_date_key(x) for x in rows)
    rows = [x for x in rows if _last_date_key(x) == best_last]
    return tuple(sorted(rows, key=lambda x: str(x.get("path_id", ""))))


def _action_instruction(action_id: str) -> tuple[str, str]:
    if action_id.startswith("construction:"):
        parts = action_id.split(":")
        building = parts[1] if len(parts) > 1 else "construction"
        state = parts[2].removeprefix("state") if len(parts) > 2 else "?"
        names = {"arms_factory": "Military Factory", "industrial_complex": "Civilian Factory", "dockyard": "Dockyard"}
        return "construction", f"Choose {names.get(building, building)} in state {state}."
    if action_id.startswith("law:"):
        law = action_id.split(":", 1)[1].replace("_", " ").title()
        return "law", f"Change conscription law to {law}."
    if action_id.startswith("production:"):
        prod = action_id.split(":", 1)[1].replace("_", " ").title()
        return "production", f"Assign the newly completed MIL to {prod}."
    return "branch", f"Take {action_id}."


def _remaining_branch_actions(candidate: Mapping[str, Any], observed_date: date, observed_action_ids: set[str]) -> tuple[RecoveryAction, ...]:
    decision_dates = candidate.get("decision_dates")
    if not isinstance(decision_dates, Mapping):
        raise PlayalongRecoveryError("candidate decision_dates must be a mapping")
    rows: list[tuple[str, int, str]] = []
    mapping = (
        ("construction_1", 10, candidate.get("first_construction_choice_id")),
        ("law", 20, candidate.get("law_choice_id")),
        # Preserve the v0.63 advisor's same-day presentation order: start the next
        # construction, then allocate the newly completed MIL. This is presentation
        # ordering only; the recovery layer adds no hidden mechanical priority.
        ("construction_2", 30, candidate.get("second_construction_choice_id")),
        ("production", 40, candidate.get("production_choice_id")),
    )
    for key, priority, action_id in mapping:
        when = decision_dates.get(key)
        if not action_id or not when:
            continue
        action_date = parse_date(str(when))
        if action_date > observed_date or (action_date == observed_date and str(action_id) not in observed_action_ids):
            rows.append((str(when), priority, str(action_id)))
    rows.sort()
    result = []
    for when, _priority, action_id in rows:
        category, instruction = _action_instruction(action_id)
        result.append(RecoveryAction(when, category, action_id, instruction))
    return tuple(result)


def _remaining_common_actions(advisor: Mapping[str, Any], observed_date: date, observed_action_ids: set[str]) -> tuple[RecoveryAction, ...]:
    out: list[RecoveryAction] = []
    for raw in advisor.get("actions", ()):
        if not isinstance(raw, Mapping):
            continue
        category = str(raw.get("category", ""))
        # Construction/law/production are candidate-specific under recovery. Common focus
        # and research continuation can be reused because v0.62 already froze them across
        # this bounded integrated slice.
        if category in {"construction", "law", "production"}:
            continue
        when = str(raw.get("date", ""))
        if not when:
            continue
        action_date = parse_date(when)
        action_id = str(raw.get("action_id", ""))
        if action_date < observed_date or (action_date == observed_date and action_id in observed_action_ids):
            continue
        out.append(
            RecoveryAction(
                when,
                category,
                action_id,
                str(raw.get("instruction", "")),
            )
        )
    out.sort(key=lambda x: (x.date, x.category, x.action_id))
    return tuple(out)


def _nearest_owner_checkpoint(
    owner_checkpoints: Sequence[Mapping[str, Any]] | None,
    *,
    observed_date: date,
    advisor_fp: str,
    frontier_fp: str,
) -> Mapping[str, Any] | None:
    if not owner_checkpoints:
        return None
    compatible: list[tuple[date, Mapping[str, Any]]] = []
    for raw in owner_checkpoints:
        if not isinstance(raw, Mapping):
            continue
        if str(raw.get("source_advisor_fingerprint", "")) != advisor_fp:
            continue
        if str(raw.get("source_frontier_fingerprint", "")) != frontier_fp:
            continue
        d_raw = raw.get("checkpoint_date")
        if d_raw is None and isinstance(raw.get("owner_state"), Mapping):
            d_raw = raw["owner_state"].get("checkpoint_date")
        if d_raw is None:
            continue
        d = parse_date(str(d_raw))
        if d <= observed_date:
            compatible.append((d, raw))
    if not compatible:
        return None
    compatible.sort(key=lambda x: (x[0], str(x[1].get("fingerprint", ""))))
    return compatible[-1][1]


def _replay_request(
    observed: ObservedPlayalongCheckpoint,
    frontier_fp: str,
    reason: str,
    *,
    advisor_fp: str,
    owner_checkpoints: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    trusted = _nearest_owner_checkpoint(
        owner_checkpoints, observed_date=parse_date(observed.date), advisor_fp=advisor_fp, frontier_fp=frontier_fp
    )
    return {
        "reason": reason,
        "country_tag": observed.country_tag,
        "observed_date": observed.date,
        "source_frontier_fingerprint": frontier_fp,
        "observed_checkpoint": observed.to_dict(),
        "required_owner_state": [
            "strategic_country_and_continuation",
            "research_continuation",
            "macro_continuation_and_construction_sites",
            "production_lines_and_allocations",
            "force_continuation_and_training_queue",
        ],
        "trusted_owner_checkpoint": None if trusted is None else {
            "fingerprint": trusted.get("fingerprint"),
            "checkpoint_date": (trusted.get("checkpoint_date") if trusted.get("checkpoint_date") is not None else dict(trusted.get("owner_state", {}) or {}).get("checkpoint_date")),
            "decision_kind": trusted.get("decision_kind"),
            "source_branch_node_fingerprint": trusted.get("source_branch_node_fingerprint"),
        },
        "instruction": (
            "Replay from the last trusted machine-owned checkpoint through the existing Strategic/Research/Macro/Force owners; "
            "if no trusted checkpoint is available, recompile the owning continuations from the observed live state. "
            "Do not reuse frozen horizon metrics as if they were still exact."
        ),
    }


def recover_playalong_checkpoint(
    advisor: Mapping[str, Any],
    integrated_frontier: Mapping[str, Any],
    observed_raw: Mapping[str, Any] | ObservedPlayalongCheckpoint,
    owner_checkpoints: Sequence[Mapping[str, Any]] | None = None,
) -> PlayalongRecoveryResult:
    observed = observed_raw if isinstance(observed_raw, ObservedPlayalongCheckpoint) else ObservedPlayalongCheckpoint.from_mapping(observed_raw)

    advisor_fp = str(advisor.get("fingerprint", ""))
    if advisor_fp != observed.source_advisor_fingerprint:
        raise PlayalongRecoveryError("observed checkpoint is bound to a different advisor fingerprint")
    if str(advisor.get("country_tag", "")) != observed.country_tag:
        raise PlayalongRecoveryError("observed country does not match advisor")

    frontier_fp = str(integrated_frontier.get("fingerprint", ""))
    if not frontier_fp or frontier_fp != str(advisor.get("source_frontier_fingerprint", "")):
        raise PlayalongRecoveryError("advisor/frontier provenance mismatch")

    horizon = parse_date(str(advisor.get("validated_through", "")))
    observed_date = parse_date(observed.date)
    if observed_date > horizon:
        return PlayalongRecoveryResult(
            observed.country_tag, observed.date, "REPLAY_REQUIRED_BEYOND_VALIDATED_HORIZON",
            advisor_fp, frontier_fp, (), (), None, (), (), (),
            _replay_request(observed, frontier_fp, "observed date is beyond the frozen advisor horizon", advisor_fp=advisor_fp, owner_checkpoints=owner_checkpoints),
        )

    rows = integrated_frontier.get("candidates")
    if not isinstance(rows, list) or not rows:
        raise PlayalongRecoveryError("integrated frontier must contain candidates")
    candidates = [x for x in rows if isinstance(x, Mapping)]

    first, law, production, second = _choice_from_completed_actions(observed)
    observed_action_ids = set(observed.completed_action_ids)
    for value in (first, law, production, second):
        if value is not None:
            observed_action_ids.add(value)

    # Once an irreversible represented decision date has passed, the live report must
    # identify the choice. Otherwise we cannot safely choose among histories after the fact.
    if observed_date > date(1936, 4, 23) and first is None:
        return PlayalongRecoveryResult(
            observed.country_tag, observed.date, "INSUFFICIENT_OBSERVED_HISTORY",
            advisor_fp, frontier_fp, (), (), None, (), _remaining_common_actions(advisor, observed_date, observed_action_ids), (),
            _replay_request(observed, frontier_fp, "first construction choice is required after 1936-04-23", advisor_fp=advisor_fp, owner_checkpoints=owner_checkpoints),
        )
    if observed_date > date(1936, 5, 30) and law is None:
        return PlayalongRecoveryResult(
            observed.country_tag, observed.date, "INSUFFICIENT_OBSERVED_HISTORY",
            advisor_fp, frontier_fp, (), (), None, (), _remaining_common_actions(advisor, observed_date, observed_action_ids), (),
            _replay_request(observed, frontier_fp, "conscription-law choice is required after 1936-05-30", advisor_fp=advisor_fp, owner_checkpoints=owner_checkpoints),
        )
    if first and ":arms_factory:" in first and observed_date > date(1936, 7, 16) and production is None:
        return PlayalongRecoveryResult(
            observed.country_tag, observed.date, "INSUFFICIENT_OBSERVED_HISTORY",
            advisor_fp, frontier_fp, (), (), None, (), _remaining_common_actions(advisor, observed_date, observed_action_ids), (),
            _replay_request(observed, frontier_fp, "new-MIL production choice is required after its 1936-07-16 decision boundary", advisor_fp=advisor_fp, owner_checkpoints=owner_checkpoints),
        )

    if second is not None and second != "construction:industrial_complex:state121":
        return PlayalongRecoveryResult(
            observed.country_tag, observed.date, "FAIL_CLOSED_UNSUPPORTED_DIVERGENCE",
            advisor_fp, frontier_fp, (), (), None, (), _remaining_common_actions(advisor, observed_date, observed_action_ids), (),
            _replay_request(observed, frontier_fp, "second construction differs from the fixed v0.62 CIV continuation", advisor_fp=advisor_fp, owner_checkpoints=owner_checkpoints),
        )

    compatible = []
    for cand in candidates:
        if first is not None and cand.get("first_construction_choice_id") != first:
            continue
        if law is not None and cand.get("law_choice_id") != law:
            continue
        if production is not None and cand.get("production_choice_id") != production:
            continue
        compatible.append(cand)

    if not compatible:
        return PlayalongRecoveryResult(
            observed.country_tag, observed.date, "FAIL_CLOSED_UNSUPPORTED_DIVERGENCE",
            advisor_fp, frontier_fp, (), (), None, (), _remaining_common_actions(advisor, observed_date, observed_action_ids), (),
            _replay_request(observed, frontier_fp, "observed branch choices are outside the frozen 10-leaf action universe", advisor_fp=advisor_fp, owner_checkpoints=owner_checkpoints),
        )

    all_differences: tuple[RecoveryDifference, ...] = ()
    if observed.numeric_state_supplied:
        if observed_date != horizon:
            return PlayalongRecoveryResult(
                observed.country_tag, observed.date, "REPLAY_REQUIRED_INTERMEDIATE_NUMERIC_STATE",
                advisor_fp, frontier_fp, tuple(sorted(str(x.get("path_id")) for x in compatible)), (), None, (),
                _remaining_common_actions(advisor, observed_date, observed_action_ids), (),
                _replay_request(observed, frontier_fp, "v0.63 freezes numeric checkpoint metrics only at 1936-09-01; intermediate live numeric state requires owner replay", advisor_fp=advisor_fp, owner_checkpoints=owner_checkpoints),
            )
        matching = []
        differences_by_path: list[tuple[str, tuple[RecoveryDifference, ...]]] = []
        for cand in compatible:
            diffs = _horizon_metric_differences(cand, observed)
            if not diffs:
                matching.append(cand)
            else:
                differences_by_path.append((str(cand.get("path_id")), diffs))
        if not matching:
            # Surface differences from the fieldability-best compatible frozen history as
            # the most useful diagnostic, but do not treat it as a valid recommendation.
            best_before = fieldability_best(compatible)
            reference = best_before[0] if best_before else compatible[0]
            all_differences = _horizon_metric_differences(reference, observed)
            return PlayalongRecoveryResult(
                observed.country_tag, observed.date, "REPLAY_REQUIRED_NUMERIC_DIVERGENCE",
                advisor_fp, frontier_fp, tuple(sorted(str(x.get("path_id")) for x in compatible)), (), None, (), (),
                all_differences,
                _replay_request(observed, frontier_fp, "observed horizon metrics do not match any compatible frozen candidate", advisor_fp=advisor_fp, owner_checkpoints=owner_checkpoints),
            )
        compatible = matching

    best = fieldability_best(compatible)
    best_ids = tuple(str(x.get("path_id")) for x in best)
    recommended = best_ids[0] if len(best_ids) == 1 else None
    compatible_ids = tuple(sorted(str(x.get("path_id")) for x in compatible))
    selected = best[0] if len(best) == 1 else None

    if observed.numeric_state_supplied and observed_date == horizon:
        classification = "EXACT_REPRESENTED_HORIZON_MATCH"
    elif recommended == str(advisor.get("selected_path_id", "")) and len(compatible_ids) == 1:
        classification = "MATCHED_SELECTED_HISTORY_STATE_UNVERIFIED"
    elif recommended is not None:
        classification = "REPRESENTED_BRANCH_REOPTIMISATION"
    else:
        classification = "REPRESENTED_BRANCH_TIE_NO_HIDDEN_TIEBREAK"

    return PlayalongRecoveryResult(
        country_tag=observed.country_tag,
        observed_date=observed.date,
        classification=classification,
        source_advisor_fingerprint=advisor_fp,
        source_frontier_fingerprint=frontier_fp,
        compatible_path_ids=compatible_ids,
        fieldability_best_path_ids=best_ids,
        recommended_path_id=recommended,
        remaining_branch_actions=() if selected is None else _remaining_branch_actions(selected, observed_date, observed_action_ids),
        remaining_common_actions=_remaining_common_actions(advisor, observed_date, observed_action_ids),
        state_differences=all_differences,
        replay_request=None,
    )

