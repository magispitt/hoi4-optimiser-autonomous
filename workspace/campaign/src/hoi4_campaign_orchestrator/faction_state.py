

from __future__ import annotations

"""Exact composition-only faction state.

FactionState does not transition, reinterpret, or combine country-owned mechanics.
It validates and canonically contains existing CountryPolicy continuation payloads.
"""

from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
from typing import Any, Iterable, Mapping
import json

from .country_policy import (
    COUNTRY_POLICY_VERSION,
    CountryPolicyCandidate,
    CountryPolicyFrontier,
    country_policy_future_state_fingerprint,
)
from .model import canonical_json, parse_date
from .version import (
    EXPECTED_CONTEXT_SOURCE_SHA256,
    EXPECTED_SOURCE_SET_SHA256,
    GAME_VERSION,
)


FACTION_STATE_SCHEMA = "hoi4_campaign_orchestrator.faction_state"
FACTION_STATE_VERSION = "0.1.0"
FACTION_STATE_STATUS = "EXACT_COMPOSITION_ONLY_NO_CROSS_MEMBER_MECHANICS"
FACTION_SHARED_SEMANTICS = "NO_CROSS_MEMBER_MECHANICS_V0_1"
FACTION_RNG_ALGORITHM = "COUNTRY_POLICY_SCENARIO_SEED_V1"


class FactionStateError(ValueError):
    pass


def _hash(prefix: str, value: Any) -> str:
    return f"{prefix}-" + sha256(canonical_json(value).encode()).hexdigest()[:24]


def _json_object(value: Mapping[str, Any], name: str) -> tuple[str, dict[str, Any]]:
    if not isinstance(value, Mapping):
        raise FactionStateError(f"{name} must be a mapping")
    try:
        encoded = canonical_json(value)
        decoded = json.loads(encoded)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise FactionStateError(f"{name} is not canonically JSON-serializable: {exc}") from exc
    if not isinstance(decoded, dict):
        raise FactionStateError(f"{name} must serialize as an object")
    return encoded, decoded


def _validate_country_continuation(tag: str, continuation: Mapping[str, Any]) -> tuple[str, dict[str, Any]]:
    encoded, raw = _json_object(continuation, f"{tag} continuation")
    required = {
        "continuation_version", "next_date", "country_state", "country_markers",
        "commander_profiles", "oob_refs", "source_event_state",
        "research_continuation", "macro_continuation", "force_continuation",
        "construction_sites", "policy_option_ids",
    }
    missing = sorted(required - set(raw))
    if missing:
        raise FactionStateError(f"{tag} continuation is missing required fields {missing}")
    if str(raw["continuation_version"]) != COUNTRY_POLICY_VERSION:
        raise FactionStateError(
            f"{tag} continuation version {raw['continuation_version']!r} is incompatible with {COUNTRY_POLICY_VERSION!r}"
        )
    next_date = parse_date(raw["next_date"])
    country = raw["country_state"]
    if not isinstance(country, dict) or str(country.get("country_tag", "")).upper() != tag:
        raise FactionStateError(f"{tag} continuation country_state has a mismatched or missing country_tag")
    if country.get("game_version") != GAME_VERSION:
        raise FactionStateError(f"{tag} continuation country_state has missing or incompatible game version")
    if country.get("source_set_sha256") != EXPECTED_CONTEXT_SOURCE_SHA256:
        raise FactionStateError(
            f"{tag} continuation country_state has missing or incompatible context source provenance"
        )
    mapping_fields = (
        "country_markers", "oob_refs", "source_event_state", "research_continuation",
        "macro_continuation", "force_continuation", "policy_option_ids",
    )
    for field in mapping_fields:
        if not isinstance(raw[field], dict):
            raise FactionStateError(f"{tag} continuation field {field!r} must be a mapping")
    if not isinstance(raw["commander_profiles"], list) or not isinstance(raw["construction_sites"], list):
        raise FactionStateError(f"{tag} continuation commander_profiles/construction_sites must be lists")
    for field in ("research_continuation", "force_continuation"):
        anchor = raw[field].get("next_date")
        if anchor is not None and parse_date(anchor) != next_date:
            raise FactionStateError(f"{tag} {field} chronology anchor differs from country continuation")
    macro_anchor = raw["macro_continuation"].get("as_of_date")
    if macro_anchor is not None and parse_date(macro_anchor) != next_date - timedelta(days=1):
        raise FactionStateError(f"{tag} Macro chronology anchor differs from country continuation")
    return encoded, raw


@dataclass(frozen=True, slots=True)
class FactionMemberContinuation:
    country_tag: str
    continuation_date: str
    game_version: str
    source_set_sha256: str
    context_source_sha256: str
    country_policy_version: str
    scenario_start_date: str
    scenario_end_date: str
    scenario_seed: int
    _continuation_json: str
    continuation_fingerprint: str
    future_state_fingerprint: str
    origin_frontier_fingerprint: str = ""
    origin_candidate_fingerprint: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.country_tag, str) or len(self.country_tag) != 3 or self.country_tag != self.country_tag.upper():
            raise FactionStateError("member country_tag must be a canonical three-letter tag")
        if self.game_version != GAME_VERSION:
            raise FactionStateError(f"member {self.country_tag} has incompatible game version {self.game_version!r}")
        if self.source_set_sha256 != EXPECTED_SOURCE_SET_SHA256:
            raise FactionStateError(f"member {self.country_tag} has incompatible common source-set provenance")
        if self.context_source_sha256 != EXPECTED_CONTEXT_SOURCE_SHA256:
            raise FactionStateError(f"member {self.country_tag} has incompatible context source provenance")
        if self.country_policy_version != COUNTRY_POLICY_VERSION:
            raise FactionStateError(f"member {self.country_tag} has incompatible CountryPolicy continuation version")
        start = parse_date(self.scenario_start_date).isoformat()
        end = parse_date(self.scenario_end_date).isoformat()
        if self.scenario_start_date != start or self.scenario_end_date != end:
            raise FactionStateError(f"member {self.country_tag} scenario dates must be canonical ISO dates")
        if parse_date(end) < parse_date(start):
            raise FactionStateError(f"member {self.country_tag} scenario ends before it starts")
        if isinstance(self.scenario_seed, bool) or not isinstance(self.scenario_seed, int):
            raise FactionStateError("scenario_seed must be an integer")
        if not isinstance(self.origin_frontier_fingerprint, str) or not self.origin_frontier_fingerprint.strip():
            raise FactionStateError(f"member {self.country_tag} is missing origin frontier provenance")
        if not isinstance(self.origin_candidate_fingerprint, str) or not self.origin_candidate_fingerprint.strip():
            raise FactionStateError(f"member {self.country_tag} is missing origin candidate provenance")
        if not isinstance(self._continuation_json, str):
            raise FactionStateError(f"member {self.country_tag} continuation storage must be canonical JSON")
        try:
            continuation = json.loads(self._continuation_json)
        except (TypeError, json.JSONDecodeError) as exc:
            raise FactionStateError(f"member {self.country_tag} continuation storage is malformed JSON") from exc
        encoded, continuation = _validate_country_continuation(self.country_tag, continuation)
        if encoded != self._continuation_json:
            raise FactionStateError(f"member {self.country_tag} continuation storage is not canonical JSON")
        continuation_date = parse_date(continuation["next_date"]).isoformat()
        if self.continuation_date != continuation_date:
            raise FactionStateError(f"member {self.country_tag} has invalid continuation_date")
        if self.continuation_fingerprint != _hash("countrycontinuation", continuation):
            raise FactionStateError(f"member {self.country_tag} has invalid continuation_fingerprint")
        if self.future_state_fingerprint != country_policy_future_state_fingerprint(continuation):
            raise FactionStateError(f"member {self.country_tag} has invalid future_state_fingerprint")

    @classmethod
    def from_continuation(
        cls, *, country_tag: str, continuation_state: Mapping[str, Any],
        scenario_start_date: str, scenario_end_date: str, scenario_seed: int,
        game_version: str, source_set_sha256: str, context_source_sha256: str,
        country_policy_version: str, origin_frontier_fingerprint: str,
        origin_candidate_fingerprint: str,
    ) -> "FactionMemberContinuation":
        tag = str(country_tag).upper().strip()
        if len(tag) != 3:
            raise FactionStateError("member country_tag must be a three-letter tag")
        if game_version != GAME_VERSION:
            raise FactionStateError(f"member {tag} has incompatible game version {game_version!r}")
        if source_set_sha256 != EXPECTED_SOURCE_SET_SHA256:
            raise FactionStateError(f"member {tag} has incompatible common source-set provenance")
        if context_source_sha256 != EXPECTED_CONTEXT_SOURCE_SHA256:
            raise FactionStateError(f"member {tag} has incompatible context source provenance")
        if country_policy_version != COUNTRY_POLICY_VERSION:
            raise FactionStateError(f"member {tag} has incompatible CountryPolicy continuation version")
        start = parse_date(scenario_start_date).isoformat()
        end = parse_date(scenario_end_date).isoformat()
        if parse_date(end) < parse_date(start):
            raise FactionStateError(f"member {tag} scenario ends before it starts")
        if isinstance(scenario_seed, bool) or not isinstance(scenario_seed, int):
            raise FactionStateError("scenario_seed must be an integer")
        encoded, continuation = _validate_country_continuation(tag, continuation_state)
        return cls(
            tag, str(continuation["next_date"]), game_version,
            source_set_sha256, context_source_sha256, country_policy_version,
            start, end, scenario_seed, encoded,
            _hash("countrycontinuation", continuation),
            country_policy_future_state_fingerprint(continuation),
            str(origin_frontier_fingerprint), str(origin_candidate_fingerprint),
        )

    @classmethod
    def from_country_policy(
        cls, frontier: CountryPolicyFrontier, candidate: CountryPolicyCandidate,
    ) -> "FactionMemberContinuation":
        represented = {
            row.fingerprint for row in (*frontier.frontier, *frontier.archive)
        }
        if candidate.fingerprint not in represented:
            raise FactionStateError("candidate is not represented by the supplied CountryPolicyFrontier")
        frontier_payload = frontier.to_dict()
        required_provenance = {
            "game_version", "source_set_sha256", "context_source_sha256", "version", "fingerprint",
        }
        missing = sorted(required_provenance - set(frontier_payload))
        if missing:
            raise FactionStateError(f"CountryPolicyFrontier is missing authoritative provenance {missing}")
        request = frontier.request
        return cls.from_continuation(
            country_tag=request.country_tag,
            continuation_state=candidate.continuation_state,
            scenario_start_date=request.start_date.isoformat(),
            scenario_end_date=request.end_date.isoformat(),
            scenario_seed=request.scenario_seed,
            game_version=str(frontier_payload["game_version"]),
            source_set_sha256=str(frontier_payload["source_set_sha256"]),
            context_source_sha256=str(frontier_payload["context_source_sha256"]),
            country_policy_version=str(frontier_payload["version"]),
            origin_frontier_fingerprint=str(frontier_payload["fingerprint"]),
            origin_candidate_fingerprint=candidate.fingerprint,
        )

    @property
    def continuation_state(self) -> dict[str, Any]:
        return json.loads(self._continuation_json)

    def identity_dict(self) -> dict[str, Any]:
        return {
            "country_tag": self.country_tag,
            "continuation_date": self.continuation_date,
            "country_policy_version": self.country_policy_version,
            "future_state_fingerprint": self.future_state_fingerprint,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.identity_dict(),
            "game_version": self.game_version,
            "source_set_sha256": self.source_set_sha256,
            "context_source_sha256": self.context_source_sha256,
            "scenario_start_date": self.scenario_start_date,
            "scenario_end_date": self.scenario_end_date,
            "scenario_seed": self.scenario_seed,
            "continuation_fingerprint": self.continuation_fingerprint,
            "continuation_state": self.continuation_state,
            "origin_provenance": {
                "frontier_fingerprint": self.origin_frontier_fingerprint,
                "candidate_fingerprint": self.origin_candidate_fingerprint,
            },
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "FactionMemberContinuation":
        if not isinstance(raw, Mapping):
            raise FactionStateError("member payload must be a mapping")
        origin = raw.get("origin_provenance")
        if not isinstance(origin, Mapping):
            raise FactionStateError("member origin_provenance must be a mapping")
        member = cls.from_continuation(
            country_tag=str(raw.get("country_tag", "")),
            continuation_state=raw.get("continuation_state", {}),
            scenario_start_date=str(raw.get("scenario_start_date", "")),
            scenario_end_date=str(raw.get("scenario_end_date", "")),
            scenario_seed=raw.get("scenario_seed"),
            game_version=str(raw.get("game_version", "")),
            source_set_sha256=str(raw.get("source_set_sha256", "")),
            context_source_sha256=str(raw.get("context_source_sha256", "")),
            country_policy_version=str(raw.get("country_policy_version", "")),
            origin_frontier_fingerprint=str(origin.get("frontier_fingerprint", "")),
            origin_candidate_fingerprint=str(origin.get("candidate_fingerprint", "")),
        )
        expected = {
            "continuation_date": member.continuation_date,
            "continuation_fingerprint": member.continuation_fingerprint,
            "future_state_fingerprint": member.future_state_fingerprint,
        }
        for key, value in expected.items():
            if raw.get(key) != value:
                raise FactionStateError(f"member {member.country_tag} has invalid {key}")
        return member


def _shared_state(value: Mapping[str, Any] | None) -> tuple[str, dict[str, Any]]:
    if value is None:
        raw = {"semantics": FACTION_SHARED_SEMANTICS, "facts": {}}
    elif isinstance(value, Mapping):
        raw = dict(value)
    else:
        raise FactionStateError("shared_state must be a mapping")
    if set(raw) != {"semantics", "facts"}:
        raise FactionStateError("FactionState v0.1 shared_state accepts only semantics and facts")
    if raw["semantics"] != FACTION_SHARED_SEMANTICS:
        raise FactionStateError("unsupported consequential faction shared semantics")
    if not isinstance(raw["facts"], Mapping) or raw["facts"]:
        raise FactionStateError("FactionState v0.1 does not support consequential shared facts")
    return _json_object(raw, "shared_state")


@dataclass(frozen=True, slots=True)
class FactionState:
    faction_id: str
    continuation_date: str
    scenario_id: str
    scenario_start_date: str
    scenario_end_date: str
    scenario_seed: int
    rng_algorithm: str
    game_version: str
    source_set_sha256: str
    context_source_sha256: str
    members: tuple[FactionMemberContinuation, ...]
    _shared_state_json: str
    schema: str = FACTION_STATE_SCHEMA
    version: str = FACTION_STATE_VERSION
    status: str = FACTION_STATE_STATUS

    def __post_init__(self) -> None:
        if self.schema != FACTION_STATE_SCHEMA or self.version != FACTION_STATE_VERSION:
            raise FactionStateError("unsupported FactionState schema/version")
        if self.status != FACTION_STATE_STATUS:
            raise FactionStateError("unsupported FactionState status")
        if not isinstance(self.faction_id, str) or not self.faction_id.strip():
            raise FactionStateError("faction_id must be nonblank")
        if not isinstance(self.scenario_id, str) or not self.scenario_id.strip():
            raise FactionStateError("scenario_id must be nonblank")
        if self.rng_algorithm != FACTION_RNG_ALGORITHM:
            raise FactionStateError("unsupported faction RNG provenance algorithm")
        if isinstance(self.scenario_seed, bool) or not isinstance(self.scenario_seed, int):
            raise FactionStateError("scenario_seed must be an integer")
        start = parse_date(self.scenario_start_date).isoformat()
        end = parse_date(self.scenario_end_date).isoformat()
        continuation_date = parse_date(self.continuation_date).isoformat()
        if (start, end, continuation_date) != (
            self.scenario_start_date, self.scenario_end_date, self.continuation_date,
        ):
            raise FactionStateError("FactionState chronology must use canonical ISO dates")
        if parse_date(end) < parse_date(start):
            raise FactionStateError("FactionState scenario ends before it starts")
        if self.game_version != GAME_VERSION:
            raise FactionStateError("FactionState has incompatible game version")
        if self.source_set_sha256 != EXPECTED_SOURCE_SET_SHA256:
            raise FactionStateError("FactionState has incompatible common source-set provenance")
        if self.context_source_sha256 != EXPECTED_CONTEXT_SOURCE_SHA256:
            raise FactionStateError("FactionState has incompatible context source provenance")
        if not isinstance(self.members, tuple) or len(self.members) < 2:
            raise FactionStateError("FactionState requires at least two country members in a tuple")
        if not all(isinstance(row, FactionMemberContinuation) for row in self.members):
            raise FactionStateError("FactionState members must be validated FactionMemberContinuation values")
        tags = [row.country_tag for row in self.members]
        if len(tags) != len(set(tags)):
            raise FactionStateError("FactionState contains duplicate member tags")
        if tags != sorted(tags):
            raise FactionStateError("FactionState members must be in canonical country-tag order")
        for row in self.members:
            if row.continuation_date != self.continuation_date:
                raise FactionStateError("FactionState members have incompatible chronology anchors")
            if (row.scenario_start_date, row.scenario_end_date, row.scenario_seed) != (
                self.scenario_start_date, self.scenario_end_date, self.scenario_seed,
            ):
                raise FactionStateError("FactionState members have incompatible scenario/RNG provenance")
            if (row.game_version, row.source_set_sha256, row.context_source_sha256) != (
                self.game_version, self.source_set_sha256, self.context_source_sha256,
            ):
                raise FactionStateError("FactionState members have incompatible game/source provenance")
        if not isinstance(self._shared_state_json, str):
            raise FactionStateError("FactionState shared-state storage must be canonical JSON")
        try:
            shared = json.loads(self._shared_state_json)
        except (TypeError, json.JSONDecodeError) as exc:
            raise FactionStateError("FactionState shared-state storage is malformed JSON") from exc
        encoded, _ = _shared_state(shared)
        if encoded != self._shared_state_json:
            raise FactionStateError("FactionState shared-state storage is not canonical JSON")

    @classmethod
    def compose(
        cls, *, faction_id: str, scenario_id: str,
        members: Iterable[FactionMemberContinuation],
        rng_algorithm: str = FACTION_RNG_ALGORITHM,
        shared_state: Mapping[str, Any] | None = None,
    ) -> "FactionState":
        rows = tuple(members)
        if len(rows) < 2:
            raise FactionStateError("FactionState requires at least two country members")
        tags = [row.country_tag for row in rows]
        if len(tags) != len(set(tags)):
            raise FactionStateError("FactionState contains duplicate member tags")
        rows = tuple(sorted(rows, key=lambda row: row.country_tag))
        first = rows[0]
        for row in rows[1:]:
            if row.continuation_date != first.continuation_date:
                raise FactionStateError("FactionState members have incompatible chronology anchors")
            if (row.scenario_start_date, row.scenario_end_date, row.scenario_seed) != (
                    first.scenario_start_date, first.scenario_end_date, first.scenario_seed):
                raise FactionStateError("FactionState members have incompatible scenario/RNG provenance")
            if (row.game_version, row.source_set_sha256, row.context_source_sha256) != (
                    first.game_version, first.source_set_sha256, first.context_source_sha256):
                raise FactionStateError("FactionState members have incompatible game/source provenance")
        if rng_algorithm != FACTION_RNG_ALGORITHM:
            raise FactionStateError("unsupported faction RNG provenance algorithm")
        if not str(faction_id).strip() or not str(scenario_id).strip():
            raise FactionStateError("faction_id and scenario_id must be nonblank")
        shared_json, _ = _shared_state(shared_state)
        return cls(
            str(faction_id), first.continuation_date, str(scenario_id),
            first.scenario_start_date, first.scenario_end_date, first.scenario_seed,
            rng_algorithm, first.game_version, first.source_set_sha256,
            first.context_source_sha256, rows, shared_json,
        )

    @property
    def shared_state(self) -> dict[str, Any]:
        return json.loads(self._shared_state_json)

    @property
    def shared_state_fingerprint(self) -> str:
        return _hash("factionsharedstate", self.shared_state)

    def identity_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema, "version": self.version, "status": self.status,
            "faction_id": self.faction_id,
            "continuation_date": self.continuation_date,
            "scenario": {
                "scenario_id": self.scenario_id,
                "start_date": self.scenario_start_date,
                "end_date": self.scenario_end_date,
                "rng": {"algorithm": self.rng_algorithm, "seed": self.scenario_seed},
            },
            "game_version": self.game_version,
            "source_set_sha256": self.source_set_sha256,
            "context_source_sha256": self.context_source_sha256,
            "shared_state_fingerprint": self.shared_state_fingerprint,
            "members": {row.country_tag: row.identity_dict() for row in self.members},
        }

    @property
    def fingerprint(self) -> str:
        return _hash("factionstate", self.identity_dict())

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            **self.identity_dict(),
            "shared_state": self.shared_state,
            "members": {row.country_tag: row.to_dict() for row in self.members},
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return out

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "FactionState":
        if not isinstance(raw, Mapping):
            raise FactionStateError("FactionState payload must be a mapping")
        if raw.get("schema") != FACTION_STATE_SCHEMA or raw.get("version") != FACTION_STATE_VERSION:
            raise FactionStateError("unsupported FactionState schema/version")
        if raw.get("status") != FACTION_STATE_STATUS:
            raise FactionStateError("unsupported FactionState status")
        scenario = raw.get("scenario", {})
        rng = scenario.get("rng", {}) if isinstance(scenario, Mapping) else {}
        members_raw = raw.get("members", {})
        if not isinstance(members_raw, Mapping):
            raise FactionStateError("FactionState members must be keyed by country tag")
        if "shared_state" not in raw:
            raise FactionStateError("FactionState payload is missing shared_state")
        members = []
        for key, value in members_raw.items():
            member = FactionMemberContinuation.from_dict(value)
            if str(key) != member.country_tag:
                raise FactionStateError("FactionState member key does not match member country_tag")
            members.append(member)
        state = cls.compose(
            faction_id=str(raw.get("faction_id", "")),
            scenario_id=str(scenario.get("scenario_id", "")) if isinstance(scenario, Mapping) else "",
            members=members,
            rng_algorithm=str(rng.get("algorithm", "")) if isinstance(rng, Mapping) else "",
            shared_state=raw["shared_state"],
        )
        exact = {
            "continuation_date": state.continuation_date,
            "game_version": state.game_version,
            "source_set_sha256": state.source_set_sha256,
            "context_source_sha256": state.context_source_sha256,
            "shared_state_fingerprint": state.shared_state_fingerprint,
        }
        for key, value in exact.items():
            if raw.get(key) != value:
                raise FactionStateError(f"FactionState has invalid {key}")
        scenario_exact = {
            "start_date": state.scenario_start_date,
            "end_date": state.scenario_end_date,
        }
        for key, value in scenario_exact.items():
            if scenario.get(key) != value:
                raise FactionStateError(f"FactionState has invalid scenario {key}")
        if not isinstance(rng, Mapping) or rng.get("seed") != state.scenario_seed:
            raise FactionStateError("FactionState has invalid scenario RNG seed")
        if raw.get("fingerprint") not in {None, state.fingerprint}:
            raise FactionStateError("FactionState fingerprint does not match canonical state")
        return state

