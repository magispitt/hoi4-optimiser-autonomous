
from __future__ import annotations

"""Exact machine-owned continuation checkpoints for HOI4 play-along recovery.

This is a serialization/provenance layer only.  It does not infer hidden HOI4 state
from UI-visible numbers and it does not duplicate Strategic/Research/Macro/Force
arithmetic.  Instead it preserves the already-authoritative owner continuations at a
dated decision boundary so the existing engines can resume from exact state.

The key design rule is that *machine checkpoints are authoritative for hidden
continuation state*.  A live player report is used to verify/choose actions; if the
visible report contradicts the machine checkpoint, recovery must replay from the last
trusted checkpoint rather than patching hidden research/construction/training state.
"""

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date
from hashlib import sha256
import json
from typing import Any, Callable, Mapping, Sequence

try:
    from hoi4_campaign_orchestrator.unified_country_search import UnifiedCountryBranchNode
except Exception:  # pragma: no cover - only for a standalone import diagnostic
    UnifiedCountryBranchNode = None  # type: ignore

OWNER_STATE_SCHEMA = 1
OWNER_STATE_VERSION = "0.2.0"
OWNER_STATE_STATUS = "EXACT_MACHINE_OWNED_PLAYALONG_CONTINUATION_STATE"
REPLAY_CHECKPOINT_SCHEMA = 1
REPLAY_CHECKPOINT_VERSION = "0.1.0"
REPLAY_CHECKPOINT_STATUS = "DATED_PLAYALONG_OWNER_CHECKPOINT_FOR_EXACT_SUFFIX_REPLAY"
REPLAY_CHECKPOINT_BOUNDARY = (
    "SERIALIZATION_AND_PROVENANCE_ONLY; OWNER CONTINUATIONS REMAIN AUTHORITATIVE; "
    "NO UI-STATE INFERENCE; NO HOI4 ARITHMETIC; REPLAY CALLS EXISTING OWNER ENGINES"
)


class PlayalongOwnerCheckpointError(ValueError):
    pass


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hash(value: Any) -> str:
    return sha256(_canonical(value).encode("utf-8")).hexdigest()


def _date(value: Any, field: str) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except Exception as exc:
        raise PlayalongOwnerCheckpointError(f"{field} must be an ISO date") from exc


def _mapping(value: Any, field: str, *, allow_none: bool = False) -> dict[str, Any] | None:
    if value is None and allow_none:
        return None
    if not isinstance(value, Mapping):
        raise PlayalongOwnerCheckpointError(f"{field} must be an object")
    return deepcopy(dict(value))


def _seq_maps(value: Any, field: str) -> tuple[dict[str, Any], ...]:
    if value is None:
        return ()
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise PlayalongOwnerCheckpointError(f"{field} must be an array")
    out = []
    for i, raw in enumerate(value):
        if not isinstance(raw, Mapping):
            raise PlayalongOwnerCheckpointError(f"{field}[{i}] must be an object")
        out.append(deepcopy(dict(raw)))
    return tuple(out)


@dataclass(frozen=True, slots=True)
class PlayalongOwnerState:
    """Future-relevant state owned by existing subsystem continuations.

    This mirrors the owner surface already carried by ``UnifiedCountryBranchNode`` but
    deliberately omits a decision menu.  That makes the state usable at future law,
    production, focus, research, construction, or other dated play-along boundaries.
    """

    country_tag: str
    checkpoint_date: str
    strategic_country: Mapping[str, Any]
    strategic_continuation: Mapping[str, Any]
    research_continuation: Mapping[str, Any] | None
    research_tasks: tuple[Mapping[str, Any], ...]
    macro_continuation: Mapping[str, Any] | None
    force_continuation: Mapping[str, Any]
    sites: tuple[Mapping[str, Any], ...]
    production: Mapping[str, Any]
    focus_history: tuple[str, ...]
    declared_research_tasks: tuple[Mapping[str, Any], ...]
    declared_construction: tuple[Mapping[str, Any], ...]
    # Optional v0.2 exact-resume dependencies.  None means the older checkpoint
    # did not capture that dependency.  For current_construction, an empty mapping
    # means the boundary explicitly captured an idle represented construction line.
    force_baseline_payload: Mapping[str, Any] | None = None
    current_construction: Mapping[str, Any] | None = None
    # Start-of-day Force choices awaiting their first dated owner advance.  Empty
    # is omitted from serialization to preserve every historical checkpoint ID.
    pending_training_orders: tuple[Mapping[str, Any], ...] = ()
    # Optional v0.83 future-relevant exact template inventory.  Omitted when
    # absent so all frozen predecessor owner fingerprints remain byte-identical.
    template_availability_owner: Mapping[str, Any] | None = None
    # Optional v0.84 operational air-wing/base owner.  Omitted when absent so
    # all frozen predecessor owner identities remain byte-identical.
    operational_air_owner: Mapping[str, Any] | None = None
    # Optional v0.86 observed-save root.  This binds the full supported current
    # state (including the save hour and receipt) without changing any historical
    # machine-owned checkpoint whose field is absent.
    save_root_owner: Mapping[str, Any] | None = None
    schema_version: int = OWNER_STATE_SCHEMA
    version: str = OWNER_STATE_VERSION
    status: str = OWNER_STATE_STATUS
    _fingerprint_cache: str | None = field(default=None, init=False, repr=False, compare=False)
    _owner_hashes_cache: tuple[tuple[str, str], ...] | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if len(self.country_tag) != 3 or self.country_tag != self.country_tag.upper():
            raise PlayalongOwnerCheckpointError("country_tag must be a canonical three-letter tag")
        d = _date(self.checkpoint_date, "checkpoint_date")
        object.__setattr__(self, "checkpoint_date", d)

        # The current exact continuation contract is start-of-day: Research and Force
        # begin on checkpoint_date. Strategic continuation follows the same convention
        # in the unified branch engine. Macro is commonly anchored to the previous
        # end-of-day event and is therefore checked only for non-future anchoring.
        for field, raw in (
            ("strategic_continuation", self.strategic_continuation),
            ("force_continuation", self.force_continuation),
        ):
            next_date = raw.get("next_date") if isinstance(raw, Mapping) else None
            if next_date is not None and _date(next_date, f"{field}.next_date") != d:
                raise PlayalongOwnerCheckpointError(f"{field} is not anchored to checkpoint_date")
        if self.research_continuation is not None:
            next_date = self.research_continuation.get("next_date")
            if next_date is not None and _date(next_date, "research_continuation.next_date") != d:
                raise PlayalongOwnerCheckpointError("research_continuation is not anchored to checkpoint_date")
        if self.macro_continuation is not None and self.macro_continuation.get("as_of_date") is not None:
            macro_date = _date(self.macro_continuation.get("as_of_date"), "macro_continuation.as_of_date")
            if macro_date > d:
                raise PlayalongOwnerCheckpointError("macro_continuation is anchored after checkpoint_date")
        if self.template_availability_owner is not None:
            from .army_experience_templates import TemplateAvailabilityOwnerState
            TemplateAvailabilityOwnerState.from_mapping(self.template_availability_owner)
        if self.operational_air_owner is not None:
            from .operational_air_readiness import OperationalAirOwnerState
            air = OperationalAirOwnerState.from_mapping(self.operational_air_owner)
            if air.country_tag != self.country_tag or air.as_of_date != d:
                raise PlayalongOwnerCheckpointError(
                    "operational-air owner is not anchored to checkpoint country/date"
                )
        if self.save_root_owner is not None:
            from .save_rooted_playalong import SaveRootedObservedOwnerState
            root = SaveRootedObservedOwnerState.from_mapping(self.save_root_owner)
            if root.country_tag != self.country_tag or root.save_date != d:
                raise PlayalongOwnerCheckpointError(
                    "save-root owner is not anchored to checkpoint country/date"
                )

    @classmethod
    def from_branch_node(
        cls, node: Any, *, include_replan_dependencies: bool = False
    ) -> "PlayalongOwnerState":
        if UnifiedCountryBranchNode is not None and not isinstance(node, UnifiedCountryBranchNode):
            if isinstance(node, Mapping):
                node = UnifiedCountryBranchNode.from_dict(node)
            else:
                raise PlayalongOwnerCheckpointError("branch node must be UnifiedCountryBranchNode or mapping")
        return cls(
            country_tag=str(node.country_tag),
            checkpoint_date=str(node.decision_date),
            strategic_country=deepcopy(dict(node.strategic_country)),
            strategic_continuation=deepcopy(dict(node.strategic_continuation)),
            research_continuation=None if node.research_continuation is None else deepcopy(dict(node.research_continuation)),
            research_tasks=tuple(deepcopy(dict(x)) for x in node.research_tasks),
            macro_continuation=None if node.macro_continuation is None else deepcopy(dict(node.macro_continuation)),
            force_continuation=deepcopy(dict(node.force_continuation)),
            sites=tuple(deepcopy(dict(x)) for x in node.sites),
            production=deepcopy(dict(node.production)),
            focus_history=tuple(map(str, node.focus_history)),
            declared_research_tasks=tuple(deepcopy(dict(x)) for x in node.declared_research_tasks),
            declared_construction=tuple(deepcopy(dict(x)) for x in node.declared_construction),
            force_baseline_payload=(
                deepcopy(dict(node.baseline_payload)) if include_replan_dependencies else None
            ),
            current_construction=(
                {} if include_replan_dependencies and str(node.decision_kind) == "construction" else None
            ),
            pending_training_orders=tuple(
                deepcopy(dict(x)) for x in getattr(node, "pending_training_orders", ())
            ),
            template_availability_owner=(
                None if getattr(node, "template_availability_owner", None) is None
                else deepcopy(dict(node.template_availability_owner))
            ),
            operational_air_owner=(
                None if getattr(node, "operational_air_owner", None) is None
                else deepcopy(dict(node.operational_air_owner))
            ),
            save_root_owner=(
                None if getattr(node, "save_root_owner", None) is None
                else deepcopy(dict(node.save_root_owner))
            ),
        )

    @classmethod
    def from_components(
        cls,
        *,
        country_tag: str,
        checkpoint_date: str | date,
        strategic_country: Mapping[str, Any],
        strategic_continuation: Mapping[str, Any],
        research_continuation: Mapping[str, Any] | None,
        research_tasks: Sequence[Mapping[str, Any]],
        macro_continuation: Mapping[str, Any] | None,
        force_continuation: Mapping[str, Any],
        sites: Sequence[Mapping[str, Any]],
        production: Mapping[str, Any],
        focus_history: Sequence[str],
        declared_research_tasks: Sequence[Mapping[str, Any]],
        declared_construction: Sequence[Mapping[str, Any]],
        force_baseline_payload: Mapping[str, Any] | None = None,
        current_construction: Mapping[str, Any] | None = None,
        pending_training_orders: Sequence[Mapping[str, Any]] = (),
        template_availability_owner: Mapping[str, Any] | None = None,
        operational_air_owner: Mapping[str, Any] | None = None,
        save_root_owner: Mapping[str, Any] | None = None,
    ) -> "PlayalongOwnerState":
        """Capture the exact owner state already held by a dated campaign loop.

        This is the generic event-boundary constructor.  It deliberately accepts the
        same future-relevant owner surfaces carried by ``UnifiedCountryBranchNode``
        without requiring the boundary itself to be a construction node.  No owner
        arithmetic is performed here.
        """
        return cls(
            country_tag=str(country_tag),
            checkpoint_date=str(checkpoint_date),
            strategic_country=deepcopy(dict(strategic_country)),
            strategic_continuation=deepcopy(dict(strategic_continuation)),
            research_continuation=None if research_continuation is None else deepcopy(dict(research_continuation)),
            research_tasks=tuple(deepcopy(dict(x)) for x in research_tasks),
            macro_continuation=None if macro_continuation is None else deepcopy(dict(macro_continuation)),
            force_continuation=deepcopy(dict(force_continuation)),
            sites=tuple(deepcopy(dict(x)) for x in sites),
            production=deepcopy(dict(production)),
            focus_history=tuple(map(str, focus_history)),
            declared_research_tasks=tuple(deepcopy(dict(x)) for x in declared_research_tasks),
            declared_construction=tuple(deepcopy(dict(x)) for x in declared_construction),
            force_baseline_payload=(
                None if force_baseline_payload is None else deepcopy(dict(force_baseline_payload))
            ),
            current_construction=(
                None if current_construction is None else deepcopy(dict(current_construction))
            ),
            pending_training_orders=tuple(deepcopy(dict(x)) for x in pending_training_orders),
            template_availability_owner=(
                None if template_availability_owner is None
                else deepcopy(dict(template_availability_owner))
            ),
            operational_air_owner=(
                None if operational_air_owner is None else deepcopy(dict(operational_air_owner))
            ),
            save_root_owner=(
                None if save_root_owner is None else deepcopy(dict(save_root_owner))
            ),
        )

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "PlayalongOwnerState":
        if int(raw.get("schema_version", -1)) != OWNER_STATE_SCHEMA:
            raise PlayalongOwnerCheckpointError("unsupported owner-state schema")
        state = cls(
            country_tag=str(raw["country_tag"]),
            checkpoint_date=str(raw["checkpoint_date"]),
            strategic_country=_mapping(raw["strategic_country"], "strategic_country") or {},
            strategic_continuation=_mapping(raw["strategic_continuation"], "strategic_continuation") or {},
            research_continuation=_mapping(raw.get("research_continuation"), "research_continuation", allow_none=True),
            research_tasks=_seq_maps(raw.get("research_tasks", ()), "research_tasks"),
            macro_continuation=_mapping(raw.get("macro_continuation"), "macro_continuation", allow_none=True),
            force_continuation=_mapping(raw["force_continuation"], "force_continuation") or {},
            sites=_seq_maps(raw.get("sites", ()), "sites"),
            production=_mapping(raw.get("production", {}), "production") or {},
            focus_history=tuple(map(str, raw.get("focus_history", ()) or ())),
            declared_research_tasks=_seq_maps(raw.get("declared_research_tasks", ()), "declared_research_tasks"),
            declared_construction=_seq_maps(raw.get("declared_construction", ()), "declared_construction"),
            force_baseline_payload=_mapping(
                raw.get("force_baseline_payload"), "force_baseline_payload", allow_none=True
            ),
            current_construction=_mapping(
                raw.get("current_construction"), "current_construction", allow_none=True
            ),
            pending_training_orders=_seq_maps(
                raw.get("pending_training_orders", ()), "pending_training_orders"
            ),
            template_availability_owner=_mapping(
                raw.get("template_availability_owner"), "template_availability_owner", allow_none=True
            ),
            operational_air_owner=_mapping(
                raw.get("operational_air_owner"), "operational_air_owner", allow_none=True
            ),
            save_root_owner=_mapping(
                raw.get("save_root_owner"), "save_root_owner", allow_none=True
            ),
            version=str(raw.get("version", OWNER_STATE_VERSION)),
            status=str(raw.get("status", OWNER_STATE_STATUS)),
        )
        claimed = raw.get("fingerprint")
        if claimed is not None and str(claimed) != state.fingerprint:
            raise PlayalongOwnerCheckpointError("owner-state fingerprint mismatch")
        return state

    @property
    def owner_hashes(self) -> Mapping[str, str]:
        cached = self._owner_hashes_cache
        if cached is None:
            out = {
                "strategic_country": _hash(self.strategic_country),
                "strategic_continuation": _hash(self.strategic_continuation),
                "research_continuation": _hash(self.research_continuation or {}),
                "research_tasks": _hash(list(self.research_tasks)),
                "macro_continuation": _hash(self.macro_continuation or {}),
                "force_continuation": _hash(self.force_continuation),
                "sites": _hash(list(self.sites)),
                "production": _hash(self.production),
            }
            if self.force_baseline_payload is not None:
                out["force_baseline_payload"] = _hash(self.force_baseline_payload)
            if self.current_construction is not None:
                out["current_construction"] = _hash(self.current_construction)
            if self.pending_training_orders:
                out["pending_training_orders"] = _hash(list(self.pending_training_orders))
            if self.template_availability_owner is not None:
                out["template_availability_owner"] = _hash(self.template_availability_owner)
            if self.operational_air_owner is not None:
                out["operational_air_owner"] = _hash(self.operational_air_owner)
            if self.save_root_owner is not None:
                out["save_root_owner"] = _hash(self.save_root_owner)
            cached = tuple(sorted(out.items()))
            object.__setattr__(self, "_owner_hashes_cache", cached)
        # Preserve the historical fresh-mapping return contract so callers cannot mutate
        # the immutable state's cached identity material.
        return dict(cached)

    @property
    def exact_replan_dependencies_complete(self) -> bool:
        """Whether this checkpoint can resume Force and represented construction exactly.

        Legacy v0.1 checkpoints remain valid serialization objects, but they cannot be
        advertised as arbitrary-date exact-replan roots because the static force
        baseline and active/idle construction state were not captured.
        """
        return self.force_baseline_payload is not None and self.current_construction is not None

    @property
    def fingerprint(self) -> str:
        cached = self._fingerprint_cache
        if cached is None:
            cached = "playalongownerstate-" + sha256(
                _canonical(self.to_dict(include_fingerprint=False)).encode("utf-8")
            ).hexdigest()[:24]
            object.__setattr__(self, "_fingerprint_cache", cached)
        return cached

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version,
            "version": self.version,
            "status": self.status,
            "country_tag": self.country_tag,
            "checkpoint_date": self.checkpoint_date,
            "strategic_country": deepcopy(dict(self.strategic_country)),
            "strategic_continuation": deepcopy(dict(self.strategic_continuation)),
            "research_continuation": None if self.research_continuation is None else deepcopy(dict(self.research_continuation)),
            "research_tasks": [deepcopy(dict(x)) for x in self.research_tasks],
            "macro_continuation": None if self.macro_continuation is None else deepcopy(dict(self.macro_continuation)),
            "force_continuation": deepcopy(dict(self.force_continuation)),
            "sites": [deepcopy(dict(x)) for x in self.sites],
            "production": deepcopy(dict(self.production)),
            "focus_history": list(self.focus_history),
            "declared_research_tasks": [deepcopy(dict(x)) for x in self.declared_research_tasks],
            "declared_construction": [deepcopy(dict(x)) for x in self.declared_construction],
            "owner_hashes": dict(self.owner_hashes),
        }
        # Omit absent v0.2 fields so legacy v0.1 checkpoint identities remain stable.
        if self.force_baseline_payload is not None:
            out["force_baseline_payload"] = deepcopy(dict(self.force_baseline_payload))
        if self.current_construction is not None:
            out["current_construction"] = deepcopy(dict(self.current_construction))
        if self.pending_training_orders:
            out["pending_training_orders"] = [
                deepcopy(dict(x)) for x in self.pending_training_orders
            ]
        if self.template_availability_owner is not None:
            out["template_availability_owner"] = deepcopy(dict(self.template_availability_owner))
        if self.operational_air_owner is not None:
            out["operational_air_owner"] = deepcopy(dict(self.operational_air_owner))
        if self.save_root_owner is not None:
            out["save_root_owner"] = deepcopy(dict(self.save_root_owner))
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out


@dataclass(frozen=True, slots=True)
class PlayalongReplayCheckpoint:
    source_advisor_fingerprint: str
    source_frontier_fingerprint: str
    path_prefix: tuple[str, ...]
    decision_kind: str
    decision_menu: tuple[str, ...]
    owner_state: PlayalongOwnerState
    source_branch_node_fingerprint: str | None = None
    expected_completed_action_ids: tuple[str, ...] = ()
    schema_version: int = REPLAY_CHECKPOINT_SCHEMA
    version: str = REPLAY_CHECKPOINT_VERSION
    status: str = REPLAY_CHECKPOINT_STATUS
    boundary: str = REPLAY_CHECKPOINT_BOUNDARY

    def __post_init__(self) -> None:
        if not self.source_advisor_fingerprint:
            raise PlayalongOwnerCheckpointError("source_advisor_fingerprint is required")
        if not self.source_frontier_fingerprint:
            raise PlayalongOwnerCheckpointError("source_frontier_fingerprint is required")
        if not self.decision_kind:
            raise PlayalongOwnerCheckpointError("decision_kind is required")
        if not self.decision_menu:
            raise PlayalongOwnerCheckpointError("decision_menu must be nonempty")
        if len(set(self.decision_menu)) != len(self.decision_menu):
            raise PlayalongOwnerCheckpointError("decision_menu contains duplicates")

    @classmethod
    def from_branch_node(
        cls,
        node: Any,
        *,
        source_advisor_fingerprint: str,
        source_frontier_fingerprint: str,
        path_prefix: Sequence[str] = (),
        expected_completed_action_ids: Sequence[str] = (),
    ) -> "PlayalongReplayCheckpoint":
        if UnifiedCountryBranchNode is None:
            raise PlayalongOwnerCheckpointError("UnifiedCountryBranchNode is unavailable")
        if not isinstance(node, UnifiedCountryBranchNode):
            node = UnifiedCountryBranchNode.from_dict(node)
        return cls(
            source_advisor_fingerprint=str(source_advisor_fingerprint),
            source_frontier_fingerprint=str(source_frontier_fingerprint),
            path_prefix=tuple(map(str, path_prefix)),
            decision_kind=str(node.decision_kind),
            decision_menu=tuple(map(str, node.decision_menu)),
            owner_state=PlayalongOwnerState.from_branch_node(node),
            source_branch_node_fingerprint=str(node.fingerprint),
            expected_completed_action_ids=tuple(map(str, expected_completed_action_ids)),
        )

    @classmethod
    def from_owner_state(
        cls,
        owner_state: PlayalongOwnerState | Mapping[str, Any],
        *,
        source_advisor_fingerprint: str,
        source_frontier_fingerprint: str,
        decision_kind: str,
        decision_menu: Sequence[str],
        path_prefix: Sequence[str] = (),
        expected_completed_action_ids: Sequence[str] = (),
        source_branch_node_fingerprint: str | None = None,
    ) -> "PlayalongReplayCheckpoint":
        """Bind a generic dated owner state to a player-facing decision menu.

        Unlike ``from_branch_node``, this supports focus, research, law, production,
        event-option, and other event boundaries that are not represented as a
        ``UnifiedCountryBranchNode``.
        """
        state = owner_state if isinstance(owner_state, PlayalongOwnerState) else PlayalongOwnerState.from_mapping(owner_state)
        return cls(
            source_advisor_fingerprint=str(source_advisor_fingerprint),
            source_frontier_fingerprint=str(source_frontier_fingerprint),
            path_prefix=tuple(map(str, path_prefix)),
            decision_kind=str(decision_kind),
            decision_menu=tuple(map(str, decision_menu)),
            owner_state=state,
            source_branch_node_fingerprint=None if source_branch_node_fingerprint is None else str(source_branch_node_fingerprint),
            expected_completed_action_ids=tuple(map(str, expected_completed_action_ids)),
        )

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "PlayalongReplayCheckpoint":
        if int(raw.get("schema_version", -1)) != REPLAY_CHECKPOINT_SCHEMA:
            raise PlayalongOwnerCheckpointError("unsupported replay-checkpoint schema")
        owner_raw = raw.get("owner_state")
        if not isinstance(owner_raw, Mapping):
            raise PlayalongOwnerCheckpointError("owner_state is required")
        cp = cls(
            source_advisor_fingerprint=str(raw["source_advisor_fingerprint"]),
            source_frontier_fingerprint=str(raw["source_frontier_fingerprint"]),
            path_prefix=tuple(map(str, raw.get("path_prefix", ()) or ())),
            decision_kind=str(raw["decision_kind"]),
            decision_menu=tuple(map(str, raw.get("decision_menu", ()) or ())),
            owner_state=PlayalongOwnerState.from_mapping(owner_raw),
            source_branch_node_fingerprint=None if raw.get("source_branch_node_fingerprint") is None else str(raw.get("source_branch_node_fingerprint")),
            expected_completed_action_ids=tuple(map(str, raw.get("expected_completed_action_ids", ()) or ())),
            version=str(raw.get("version", REPLAY_CHECKPOINT_VERSION)),
            status=str(raw.get("status", REPLAY_CHECKPOINT_STATUS)),
            boundary=str(raw.get("boundary", REPLAY_CHECKPOINT_BOUNDARY)),
        )
        claimed = raw.get("fingerprint")
        if claimed is not None and str(claimed) != cp.fingerprint:
            raise PlayalongOwnerCheckpointError("replay-checkpoint fingerprint mismatch")
        return cp

    @property
    def checkpoint_date(self) -> str:
        return self.owner_state.checkpoint_date

    @property
    def fingerprint(self) -> str:
        return "playalongreplaycheckpoint-" + sha256(
            _canonical(self.to_dict(include_fingerprint=False)).encode("utf-8")
        ).hexdigest()[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version,
            "version": self.version,
            "status": self.status,
            "boundary": self.boundary,
            "source_advisor_fingerprint": self.source_advisor_fingerprint,
            "source_frontier_fingerprint": self.source_frontier_fingerprint,
            "path_prefix": list(self.path_prefix),
            "decision_kind": self.decision_kind,
            "decision_menu": list(self.decision_menu),
            "owner_state": self.owner_state.to_dict(),
            "source_branch_node_fingerprint": self.source_branch_node_fingerprint,
            "expected_completed_action_ids": list(self.expected_completed_action_ids),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    def validate_choice(self, choice_id: str) -> str:
        choice = str(choice_id)
        if choice not in self.decision_menu:
            raise PlayalongOwnerCheckpointError(
                f"choice {choice!r} is outside checkpoint decision menu"
            )
        return choice


def exact_replay_from_owner_checkpoint(
    checkpoint: PlayalongReplayCheckpoint | Mapping[str, Any],
    *,
    choice_id: str,
    executor: Callable[[PlayalongOwnerState, str], Any],
) -> Any:
    """Replay from a generic event-boundary checkpoint through an owner callback.

    The callback receives a freshly rehydrated ``PlayalongOwnerState`` and the validated
    choice.  It owns all Strategic/Research/Macro/Force mechanics.
    """
    cp = checkpoint if isinstance(checkpoint, PlayalongReplayCheckpoint) else PlayalongReplayCheckpoint.from_mapping(checkpoint)
    choice = cp.validate_choice(choice_id)
    fresh = PlayalongOwnerState.from_mapping(cp.owner_state.to_dict())
    return executor(fresh, choice)


def exact_replay_from_branch_checkpoint(
    checkpoint: PlayalongReplayCheckpoint | Mapping[str, Any],
    *,
    branch_node: Any,
    choice_id: str,
    executor: Callable[[Any, str], Any],
) -> Any:
    """Rehydrate and replay a suffix through an existing owner engine callback.

    ``executor`` is deliberately injected.  In the merged Orchestrator it is normally
    ``evaluate_construction_suffix`` (or the appropriate future law/production owner).
    This function performs no mechanics itself.
    """
    cp = checkpoint if isinstance(checkpoint, PlayalongReplayCheckpoint) else PlayalongReplayCheckpoint.from_mapping(checkpoint)
    cp.validate_choice(choice_id)
    if UnifiedCountryBranchNode is None:
        raise PlayalongOwnerCheckpointError("UnifiedCountryBranchNode is unavailable")
    node = branch_node if isinstance(branch_node, UnifiedCountryBranchNode) else UnifiedCountryBranchNode.from_dict(branch_node)
    if cp.source_branch_node_fingerprint is None:
        raise PlayalongOwnerCheckpointError("checkpoint is not bound to a serialized branch node")
    if node.fingerprint != cp.source_branch_node_fingerprint:
        raise PlayalongOwnerCheckpointError("branch node fingerprint does not match replay checkpoint")
    if PlayalongOwnerState.from_branch_node(node).fingerprint != cp.owner_state.fingerprint:
        raise PlayalongOwnerCheckpointError("branch node owner state does not match replay checkpoint")
    # Rehydrate from canonical serialization so caller-owned mutable mappings cannot leak.
    fresh = UnifiedCountryBranchNode.from_dict(node.to_dict())
    return executor(fresh, str(choice_id))


__all__ = [
    "OWNER_STATE_SCHEMA", "OWNER_STATE_VERSION", "OWNER_STATE_STATUS",
    "REPLAY_CHECKPOINT_SCHEMA", "REPLAY_CHECKPOINT_VERSION", "REPLAY_CHECKPOINT_STATUS",
    "REPLAY_CHECKPOINT_BOUNDARY", "PlayalongOwnerCheckpointError", "PlayalongOwnerState",
    "PlayalongReplayCheckpoint", "exact_replay_from_owner_checkpoint",
    "exact_replay_from_branch_checkpoint",
]
