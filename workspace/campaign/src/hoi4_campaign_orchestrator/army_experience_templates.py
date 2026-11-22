from __future__ import annotations

"""Authoritative Army-XP and division-template availability campaign owners.

Strategic owns dated Army-XP mutations.  Land Designer owns legality and edit
cost.  This module only binds those receipts to an ordinary checkpoint action,
spends the persisted resource once, and updates the exact template inventory.
"""

from copy import deepcopy
from dataclasses import dataclass, field, replace
from hashlib import sha256
from math import isfinite
from typing import Any, Mapping, Sequence

from .checkpoint_conditioned_replan import CheckpointReplanAction
from .model import canonical_json, parse_date


ARMY_XP_OWNER_SCHEMA = 1
TEMPLATE_AVAILABILITY_SCHEMA = 1
TEMPLATE_EDIT_ACTION_SCHEMA = 1
ARMY_XP_TEMPLATE_VERSION = "0.1.0"
ARMY_XP_STATUS = "EXACT_PERSISTED_SOURCE_EFFECT_ARMY_EXPERIENCE_OWNER"
TEMPLATE_STATUS = "EXACT_PERSISTED_CAMPAIGN_TEMPLATE_AVAILABILITY_OWNER"
TEMPLATE_EDIT_STATUS = "EXACT_LAND_DESIGNER_RECEIPT_BOUND_TEMPLATE_EDIT_TRANSACTION"
TEMPLATE_EDIT_BOUNDARY = (
    "EXACT dated Army-XP balance and spend, exact Land Designer legality/cost receipt, "
    "and exact post-edit template availability; BOUNDED declared UK 1936 candidates; "
    "in-place replacement is represented, while executable template-duplication UI "
    "semantics and every organic Army-XP source remain outside this release"
)


class ArmyExperienceTemplateError(ValueError):
    pass


def _require(test: bool, message: str) -> None:
    if not test:
        raise ArmyExperienceTemplateError(message)


def _digest(payload: Any) -> str:
    return sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def _number(value: Any, name: str, *, nonnegative: bool = False) -> float:
    _require(not isinstance(value, bool), f"{name} must be numeric")
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ArmyExperienceTemplateError(f"{name} must be numeric") from exc
    _require(isfinite(out), f"{name} must be finite")
    if nonnegative:
        _require(out >= 0.0, f"{name} must be nonnegative")
    return out


@dataclass(frozen=True, slots=True)
class ArmyExperienceOwnerState:
    balance: float
    maximum: float
    origin: str
    transactions: tuple[Mapping[str, Any], ...] = ()
    schema_version: int = ARMY_XP_OWNER_SCHEMA
    version: str = ARMY_XP_TEMPLATE_VERSION
    status: str = ARMY_XP_STATUS
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        balance = _number(self.balance, "Army XP balance", nonnegative=True)
        maximum = _number(self.maximum, "Army XP maximum", nonnegative=True)
        _require(maximum > 0.0, "Army XP maximum must be positive")
        _require(balance <= maximum, "Army XP balance exceeds source maximum")
        _require(bool(str(self.origin).strip()), "Army XP origin is required")
        seen: set[str] = set()
        for i, raw in enumerate(self.transactions):
            _require(isinstance(raw, Mapping), f"Army XP transaction {i} must be an object")
            event_id = str(raw.get("event_id", ""))
            _require(bool(event_id) and event_id not in seen, "Army XP transaction IDs must be unique")
            seen.add(event_id)
            parse_date(raw.get("date"))
        object.__setattr__(self, "balance", balance)
        object.__setattr__(self, "maximum", maximum)

    @classmethod
    def initial(cls, balance: float, maximum: float, origin: str) -> "ArmyExperienceOwnerState":
        return cls(balance, maximum, origin)

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "ArmyExperienceOwnerState":
        _require(int(raw.get("schema_version", -1)) == ARMY_XP_OWNER_SCHEMA,
                 "unsupported Army XP owner schema")
        state = cls(
            raw["balance"], raw["maximum"], str(raw["origin"]),
            tuple(deepcopy(dict(x)) for x in (raw.get("transactions", ()) or ())),
            version=str(raw.get("version", ARMY_XP_TEMPLATE_VERSION)),
            status=str(raw.get("status", ARMY_XP_STATUS)),
        )
        claimed = raw.get("fingerprint")
        _require(claimed is None or str(claimed) == state.fingerprint,
                 "Army XP owner fingerprint mismatch")
        return state

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = "armyexperienceowner-" + _digest(self.to_dict(include_fingerprint=False))
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version, "version": self.version,
            "status": self.status, "balance": self.balance, "maximum": self.maximum,
            "origin": self.origin,
            "transactions": [deepcopy(dict(x)) for x in self.transactions],
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    def apply_delta(
        self, delta: float, *, date: str, event_id: str, source: str,
        kind: str = "source_effect",
    ) -> "ArmyExperienceOwnerState":
        delta = _number(delta, "Army XP delta")
        when = parse_date(date).isoformat()
        event_id = str(event_id).strip()
        _require(bool(event_id) and bool(str(source).strip()), "Army XP event ID and source are required")
        _require(all(str(x.get("event_id")) != event_id for x in self.transactions),
                 "Army XP event was already applied")
        before = self.balance
        unclamped = before + delta
        after = min(self.maximum, max(0.0, unclamped))
        row = {
            "event_id": event_id, "date": when, "kind": str(kind),
            "source": str(source), "delta": delta, "balance_before": before,
            "balance_after": after,
            "clamped_below_zero": max(0.0, -unclamped),
            "discarded_above_cap": max(0.0, unclamped - self.maximum),
        }
        return replace(self, balance=after, transactions=(*self.transactions, row))

    def spend(self, cost: float, *, date: str, event_id: str, source: str) -> "ArmyExperienceOwnerState":
        cost = _number(cost, "Army XP edit cost", nonnegative=True)
        _require(self.balance >= cost, "insufficient Army XP")
        return self.apply_delta(-cost, date=date, event_id=event_id, source=source,
                                kind="template_edit_spend")


def _template_row(raw: Mapping[str, Any]) -> dict[str, Any]:
    row = deepcopy(dict(raw))
    required = {
        "template_id", "template_name", "template_fingerprint", "manpower_per_force",
        "equipment_per_force", "training_time_days", "source", "availability",
        "specialist_payload",
    }
    _require(required <= set(row), "training template mapping is incomplete")
    _require(bool(str(row["template_id"]).strip()) and bool(str(row["template_fingerprint"]).strip()),
             "training template identity is required")
    _number(row["manpower_per_force"], "template manpower", nonnegative=True)
    _number(row["training_time_days"], "template training time", nonnegative=True)
    _require(isinstance(row["equipment_per_force"], Mapping),
             "template equipment requirements must be an object")
    _require(isinstance(row["specialist_payload"], Mapping),
             "template specialist payload must be an object")
    return row


@dataclass(frozen=True, slots=True)
class TemplateAvailabilityOwnerState:
    templates: tuple[Mapping[str, Any], ...]
    origin: str
    transactions: tuple[Mapping[str, Any], ...] = ()
    schema_version: int = TEMPLATE_AVAILABILITY_SCHEMA
    version: str = ARMY_XP_TEMPLATE_VERSION
    status: str = TEMPLATE_STATUS
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        rows = tuple(sorted((_template_row(x) for x in self.templates),
                            key=lambda x: (str(x["template_id"]), str(x["template_fingerprint"]))))
        _require(rows, "template availability owner must contain at least one template")
        _require(len({str(x["template_id"]) for x in rows}) == len(rows),
                 "available template IDs must be unique")
        _require(len({str(x["template_fingerprint"]) for x in rows}) == len(rows),
                 "available template fingerprints must be unique")
        _require(bool(str(self.origin).strip()), "template availability origin is required")
        object.__setattr__(self, "templates", rows)

    @classmethod
    def initial(cls, templates: Sequence[Mapping[str, Any]], origin: str) -> "TemplateAvailabilityOwnerState":
        return cls(tuple(templates), origin)

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "TemplateAvailabilityOwnerState":
        _require(int(raw.get("schema_version", -1)) == TEMPLATE_AVAILABILITY_SCHEMA,
                 "unsupported template availability schema")
        state = cls(
            tuple(deepcopy(dict(x)) for x in (raw.get("templates", ()) or ())),
            str(raw["origin"]),
            tuple(deepcopy(dict(x)) for x in (raw.get("transactions", ()) or ())),
            version=str(raw.get("version", ARMY_XP_TEMPLATE_VERSION)),
            status=str(raw.get("status", TEMPLATE_STATUS)),
        )
        claimed = raw.get("fingerprint")
        _require(claimed is None or str(claimed) == state.fingerprint,
                 "template availability owner fingerprint mismatch")
        return state

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = "templateavailabilityowner-" + _digest(self.to_dict(include_fingerprint=False))
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    @property
    def fingerprint_set(self) -> frozenset[str]:
        return frozenset(str(x["template_fingerprint"]) for x in self.templates)

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version, "version": self.version,
            "status": self.status, "origin": self.origin,
            "templates": [deepcopy(dict(x)) for x in self.templates],
            "transactions": [deepcopy(dict(x)) for x in self.transactions],
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    def replace_template(
        self, source_fingerprint: str, target: Mapping[str, Any], *,
        date: str, action_id: str,
    ) -> "TemplateAvailabilityOwnerState":
        target = _template_row(target)
        source_fingerprint = str(source_fingerprint)
        matches = [x for x in self.templates if str(x["template_fingerprint"]) == source_fingerprint]
        _require(len(matches) == 1, "source template is not uniquely owned")
        _require(str(target["template_fingerprint"]) not in self.fingerprint_set,
                 "resulting template is already available")
        source = matches[0]
        rows = [x for x in self.templates if str(x["template_fingerprint"]) != source_fingerprint]
        rows.append(target)
        event = {
            "action_id": str(action_id), "date": parse_date(date).isoformat(),
            "semantics": "REPLACE_SOURCE_TEMPLATE_IN_PLACE",
            "source_template_id": source["template_id"],
            "source_template_fingerprint": source_fingerprint,
            "resulting_template_id": target["template_id"],
            "resulting_template_fingerprint": target["template_fingerprint"],
        }
        _require(all(str(x.get("action_id")) != str(action_id) for x in self.transactions),
                 "template edit was already applied")
        return replace(self, templates=tuple(rows), transactions=(*self.transactions, event))


@dataclass(frozen=True, slots=True)
class TemplateEditCampaignAction:
    action_id: str
    decision_date: str
    source_template_fingerprint: str
    source_designer_template_fingerprint: str
    resulting_designer_template_fingerprint: str
    resulting_template: Mapping[str, Any]
    legality_context_fingerprint: str
    exact_army_xp_cost: float
    army_xp_owner_fingerprint: str
    army_xp_balance_before: float
    template_availability_owner_fingerprint: str
    land_designer_receipt: Mapping[str, Any]
    technologies: tuple[str, ...]
    enabled_dlcs: tuple[str, ...]
    game_version: str
    source_set_sha256: str
    land_designer_version: str = "0.14.0"
    semantics: str = "REPLACE_SOURCE_TEMPLATE_IN_PLACE"
    schema_version: int = TEMPLATE_EDIT_ACTION_SCHEMA
    status: str = TEMPLATE_EDIT_STATUS
    boundary: str = TEMPLATE_EDIT_BOUNDARY
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        _require(bool(self.action_id.strip()), "template edit action ID is required")
        object.__setattr__(self, "decision_date", parse_date(self.decision_date).isoformat())
        cost = _number(self.exact_army_xp_cost, "template edit Army XP cost", nonnegative=True)
        balance = _number(self.army_xp_balance_before, "bound Army XP balance", nonnegative=True)
        _require(cost > 0.0, "template edit must have a positive Army XP cost")
        _require(balance >= cost, "template edit is unaffordable for its bound owner")
        receipt = deepcopy(dict(self.land_designer_receipt))
        _require(receipt.get("is_legal") is True, "Land Designer receipt is not legal")
        xp = receipt.get("army_xp_edit")
        _require(isinstance(xp, Mapping), "Land Designer receipt lacks Army-XP edit cost")
        _require(_number(xp.get("total"), "Land Designer Army XP total") == cost,
                 "bound Army XP cost differs from Land Designer receipt")
        _require(str(receipt.get("context_fingerprint", "")) == self.legality_context_fingerprint,
                 "legality context fingerprint differs from Land Designer receipt")
        _require(str(receipt.get("source_set_sha256", "")) == self.source_set_sha256,
                 "source set differs from Land Designer receipt")
        _require(str(receipt.get("game_version", "")) == self.game_version,
                 "game version differs from Land Designer receipt")
        _template_row(self.resulting_template)
        _require(self.semantics == "REPLACE_SOURCE_TEMPLATE_IN_PLACE",
                 "unsupported template edit semantics")
        object.__setattr__(self, "exact_army_xp_cost", cost)
        object.__setattr__(self, "army_xp_balance_before", balance)
        object.__setattr__(self, "technologies", tuple(sorted(map(str, self.technologies))))
        object.__setattr__(self, "enabled_dlcs", tuple(sorted(map(str, self.enabled_dlcs))))

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = "templateeditaction-" + _digest(self.to_dict(include_fingerprint=False))
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version, "status": self.status,
            "boundary": self.boundary, "action_id": self.action_id,
            "decision_date": self.decision_date,
            "source_template_fingerprint": self.source_template_fingerprint,
            "source_designer_template_fingerprint": self.source_designer_template_fingerprint,
            "resulting_designer_template_fingerprint": self.resulting_designer_template_fingerprint,
            "resulting_template": deepcopy(dict(self.resulting_template)),
            "legality_context_fingerprint": self.legality_context_fingerprint,
            "exact_army_xp_cost": self.exact_army_xp_cost,
            "army_xp_owner_fingerprint": self.army_xp_owner_fingerprint,
            "army_xp_balance_before": self.army_xp_balance_before,
            "template_availability_owner_fingerprint": self.template_availability_owner_fingerprint,
            "land_designer_receipt": deepcopy(dict(self.land_designer_receipt)),
            "technologies": list(self.technologies), "enabled_dlcs": list(self.enabled_dlcs),
            "game_version": self.game_version, "source_set_sha256": self.source_set_sha256,
            "land_designer_version": self.land_designer_version, "semantics": self.semantics,
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "TemplateEditCampaignAction":
        _require(int(raw.get("schema_version", -1)) == TEMPLATE_EDIT_ACTION_SCHEMA,
                 "unsupported template edit action schema")
        action = cls(
            action_id=str(raw["action_id"]), decision_date=str(raw["decision_date"]),
            source_template_fingerprint=str(raw["source_template_fingerprint"]),
            source_designer_template_fingerprint=str(raw["source_designer_template_fingerprint"]),
            resulting_designer_template_fingerprint=str(raw["resulting_designer_template_fingerprint"]),
            resulting_template=deepcopy(dict(raw["resulting_template"])),
            legality_context_fingerprint=str(raw["legality_context_fingerprint"]),
            exact_army_xp_cost=raw["exact_army_xp_cost"],
            army_xp_owner_fingerprint=str(raw["army_xp_owner_fingerprint"]),
            army_xp_balance_before=raw["army_xp_balance_before"],
            template_availability_owner_fingerprint=str(raw["template_availability_owner_fingerprint"]),
            land_designer_receipt=deepcopy(dict(raw["land_designer_receipt"])),
            technologies=tuple(map(str, raw.get("technologies", ()) or ())),
            enabled_dlcs=tuple(map(str, raw.get("enabled_dlcs", ()) or ())),
            game_version=str(raw["game_version"]), source_set_sha256=str(raw["source_set_sha256"]),
            land_designer_version=str(raw.get("land_designer_version", "0.14.0")),
            semantics=str(raw.get("semantics", "")),
            status=str(raw.get("status", TEMPLATE_EDIT_STATUS)),
            boundary=str(raw.get("boundary", TEMPLATE_EDIT_BOUNDARY)),
        )
        claimed = raw.get("fingerprint")
        _require(claimed is None or str(claimed) == action.fingerprint,
                 "template edit action fingerprint mismatch")
        return action

    def to_checkpoint_action(self) -> CheckpointReplanAction:
        return CheckpointReplanAction(
            "template_edit", "template_edit:" + self.fingerprint,
            {"template_edit_action_schema": TEMPLATE_EDIT_ACTION_SCHEMA,
             "action": self.to_dict()},
            "Land Designer v0.14 legality and Army-XP edit receipt",
            TEMPLATE_EDIT_BOUNDARY,
        )


def build_template_edit_action(
    *, decision_date: str, source_template: Mapping[str, Any],
    resulting_template: Mapping[str, Any], candidate: Mapping[str, Any],
    army_xp_owner: ArmyExperienceOwnerState,
    template_owner: TemplateAvailabilityOwnerState,
    action_label: str,
) -> TemplateEditCampaignAction:
    source_template = _template_row(source_template)
    resulting_template = _template_row(resulting_template)
    _require(source_template["template_fingerprint"] in template_owner.fingerprint_set,
             "source template is not available")
    candidate = deepcopy(dict(candidate))
    receipt = deepcopy(dict(candidate.get("legality", {}) or {}))
    xp = receipt.get("army_xp_edit")
    _require(isinstance(xp, Mapping), "candidate lacks Land Designer Army-XP receipt")
    cost = _number(xp.get("total"), "candidate Army XP cost", nonnegative=True)
    _require(army_xp_owner.balance >= cost, "candidate is not affordable")
    stats = deepcopy(dict(candidate.get("stats", {}) or {}))
    base_payload = deepcopy(dict(source_template.get("specialist_payload", {}) or {}))
    base_stats = deepcopy(dict(base_payload.get("candidate", {}).get("stats", {}) or {}))
    legality_context = deepcopy(dict(resulting_template.get("specialist_payload", {}).get(
        "legality_context", {}
    ) or {}))
    return TemplateEditCampaignAction(
        action_id="campaign-template-edit-" + _digest({
            "label": action_label, "date": parse_date(decision_date).isoformat(),
            "source": source_template["template_fingerprint"],
            "result": resulting_template["template_fingerprint"],
            "army_owner": army_xp_owner.fingerprint,
            "template_owner": template_owner.fingerprint,
        })[:24],
        decision_date=decision_date,
        source_template_fingerprint=str(source_template["template_fingerprint"]),
        source_designer_template_fingerprint=str(base_stats.get("template_fingerprint", "")),
        resulting_designer_template_fingerprint=str(stats.get("template_fingerprint", "")),
        resulting_template=resulting_template,
        legality_context_fingerprint=str(receipt.get("context_fingerprint", "")),
        exact_army_xp_cost=cost,
        army_xp_owner_fingerprint=army_xp_owner.fingerprint,
        army_xp_balance_before=army_xp_owner.balance,
        template_availability_owner_fingerprint=template_owner.fingerprint,
        land_designer_receipt=receipt,
        technologies=tuple(map(str, legality_context.get("technologies", ()) or ())),
        enabled_dlcs=tuple(map(str, legality_context.get("enabled_dlcs", ()) or ())),
        game_version=str(receipt.get("game_version", "")),
        source_set_sha256=str(receipt.get("source_set_sha256", "")),
    )


def apply_template_edit_to_owner_state(owner_state: Any, raw_action: Any) -> Any:
    """Apply a bound edit to a PlayalongOwnerState and return a new exact owner."""
    if isinstance(raw_action, CheckpointReplanAction):
        _require(raw_action.axis == "template_edit", "template edit action uses the wrong axis")
        payload = raw_action.payload
        _require(payload.get("template_edit_action_schema") == TEMPLATE_EDIT_ACTION_SCHEMA,
                 "unsupported template edit checkpoint payload")
        raw_action = payload.get("action")
    action = (raw_action if isinstance(raw_action, TemplateEditCampaignAction)
              else TemplateEditCampaignAction.from_mapping(raw_action))
    _require(str(owner_state.checkpoint_date) == action.decision_date,
             "template edit date differs from checkpoint date")
    strategic_cont = deepcopy(dict(owner_state.strategic_continuation))
    raw_xp = strategic_cont.get("army_experience_owner")
    _require(isinstance(raw_xp, Mapping), "checkpoint is missing the Army XP owner")
    army = ArmyExperienceOwnerState.from_mapping(raw_xp)
    _require(army.fingerprint == action.army_xp_owner_fingerprint,
             "template edit is bound to a stale Army XP owner")
    _require(army.balance == action.army_xp_balance_before,
             "template edit is bound to a different Army XP balance")
    raw_templates = getattr(owner_state, "template_availability_owner", None)
    _require(isinstance(raw_templates, Mapping), "checkpoint is missing template availability")
    templates = TemplateAvailabilityOwnerState.from_mapping(raw_templates)
    _require(templates.fingerprint == action.template_availability_owner_fingerprint,
             "template edit is bound to stale template availability")
    updated_army = army.spend(
        action.exact_army_xp_cost, date=action.decision_date,
        event_id=action.action_id, source="Land Designer v0.14 template edit receipt",
    )
    updated_templates = templates.replace_template(
        action.source_template_fingerprint, action.resulting_template,
        date=action.decision_date, action_id=action.action_id,
    )
    strategic_cont["army_experience_owner"] = updated_army.to_dict()
    strategic_country = deepcopy(dict(owner_state.strategic_country))
    strategic_country["army_experience"] = updated_army.balance
    return replace(
        owner_state, strategic_continuation=strategic_cont,
        strategic_country=strategic_country,
        template_availability_owner=updated_templates.to_dict(),
    )


__all__ = [
    "ARMY_XP_OWNER_SCHEMA", "TEMPLATE_AVAILABILITY_SCHEMA",
    "TEMPLATE_EDIT_ACTION_SCHEMA", "ARMY_XP_TEMPLATE_VERSION",
    "ARMY_XP_STATUS", "TEMPLATE_STATUS", "TEMPLATE_EDIT_STATUS",
    "TEMPLATE_EDIT_BOUNDARY", "ArmyExperienceTemplateError",
    "ArmyExperienceOwnerState", "TemplateAvailabilityOwnerState",
    "TemplateEditCampaignAction", "build_template_edit_action",
    "apply_template_edit_to_owner_state",
]
