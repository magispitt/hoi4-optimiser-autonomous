

from __future__ import annotations

"""Exact dependency-memoized execution for autonomous country policy search.

This layer changes execution only.  It delegates the complete policy universe,
policy semantics, component arithmetic, candidate construction and Pareto logic to
``AutonomousSimpleCountryPolicyEngine``.  The only optimization is exact reuse of
pure Shared-boundary calls when their *complete canonical inputs* are byte-identical.

No joint policy is removed, no score is introduced, and no state-symmetry relation is
inferred.  This is the country-side application of the v0.4 exact-factorization
contract.
"""

from copy import deepcopy
from dataclasses import asdict, dataclass, is_dataclass
from datetime import date
from hashlib import sha256
from typing import Any, Callable, Mapping, Sequence
import json

from .country_policy import (
    AutonomousSimpleCountryPolicyEngine,
    CountryPolicyAxisOption,
    CountryPolicyCandidate,
    CountryPolicyFrontier,
    CountryPolicyRejection,
    CountryPolicyUniverse,
    SimpleCountryPolicyRequest,
    _recursive_policy_rows,
    finalize_country_policy_search,
)
from .exact_factorization import ExactFragmentRequest
from .model import canonical_json


COUNTRY_POLICY_FACTORIZATION_SCHEMA = "hoi4_campaign_orchestrator.country_policy_factorized"
COUNTRY_POLICY_FACTORIZATION_VERSION = "0.1.0"
COUNTRY_POLICY_FACTORIZATION_STATUS = "EXACT_COUNTRY_SHARED_DEPENDENCY_REUSE_FULL_CARTESIAN_SEARCH"
COUNTRY_POLICY_FACTORIZATION_BOUNDARY = (
    "EXECUTION_ONLY_EXACT_MEMOIZATION_OF_COMPLETE_SHARED_CALL_INPUTS; "
    "AUTONOMOUS_COUNTRY_POLICY_ENGINE_OWNS_SEARCH_SEMANTICS"
)


class CountryPolicyFactorizationError(ValueError):
    pass


def _jsonable_exact(value: Any) -> Any:
    """Canonicalize exact dependency inputs without projecting state."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(k): _jsonable_exact(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable_exact(x) for x in value]
    if isinstance(value, (set, frozenset)):
        rows = [_jsonable_exact(x) for x in value]
        return sorted(rows, key=canonical_json)
    if is_dataclass(value):
        return _jsonable_exact(asdict(value))
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        return _jsonable_exact(to_dict())
    raise CountryPolicyFactorizationError(
        f"cannot canonically bind exact dependency value of type {type(value).__name__}"
    )


@dataclass(frozen=True, slots=True)
class ExactSharedCallOwnerAudit:
    owner_id: str
    request_count: int
    evaluation_count: int
    distinct_dependency_count: int
    cache_hit_count: int
    dependency_fingerprints: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.owner_id:
            raise CountryPolicyFactorizationError("shared-call audit owner must be nonblank")
        if min(self.request_count, self.evaluation_count, self.distinct_dependency_count, self.cache_hit_count) < 0:
            raise CountryPolicyFactorizationError("shared-call audit counts must be nonnegative")
        if self.evaluation_count + self.cache_hit_count != self.request_count:
            raise CountryPolicyFactorizationError("shared-call audit accounting mismatch")
        if self.distinct_dependency_count > self.request_count:
            raise CountryPolicyFactorizationError("shared-call distinct dependency count exceeds requests")
        if self.dependency_fingerprints != tuple(sorted(set(self.dependency_fingerprints))):
            raise CountryPolicyFactorizationError("shared-call dependency fingerprints must be unique and sorted")
        if len(self.dependency_fingerprints) != self.distinct_dependency_count:
            raise CountryPolicyFactorizationError("shared-call dependency fingerprint count mismatch")

    def to_dict(self) -> dict[str, Any]:
        return {
            "owner_id": self.owner_id,
            "request_count": self.request_count,
            "evaluation_count": self.evaluation_count,
            "distinct_dependency_count": self.distinct_dependency_count,
            "cache_hit_count": self.cache_hit_count,
            "dependency_fingerprints": list(self.dependency_fingerprints),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "ExactSharedCallOwnerAudit":
        try:
            out = cls(
                str(raw["owner_id"]), int(raw["request_count"]),
                int(raw["evaluation_count"]), int(raw["distinct_dependency_count"]),
                int(raw["cache_hit_count"]), tuple(map(str, raw["dependency_fingerprints"])),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise CountryPolicyFactorizationError("malformed shared-call owner audit") from exc
        if raw.get("owner_id") != out.owner_id:
            raise CountryPolicyFactorizationError("shared-call owner audit identity mismatch")
        return out


@dataclass(frozen=True, slots=True)
class ExactSharedDependencyAudit:
    owners: tuple[ExactSharedCallOwnerAudit, ...]
    memoization_enabled: bool

    def __post_init__(self) -> None:
        owner_ids = tuple(row.owner_id for row in self.owners)
        if owner_ids != tuple(sorted(set(owner_ids))):
            raise CountryPolicyFactorizationError("shared dependency audit owners must be unique and sorted")

    @property
    def request_count(self) -> int:
        return sum(x.request_count for x in self.owners)

    @property
    def evaluation_count(self) -> int:
        return sum(x.evaluation_count for x in self.owners)

    @property
    def distinct_dependency_count(self) -> int:
        return sum(x.distinct_dependency_count for x in self.owners)

    @property
    def cache_hit_count(self) -> int:
        return sum(x.cache_hit_count for x in self.owners)

    @property
    def reuse_ratio(self) -> float:
        return self.cache_hit_count / self.request_count if self.request_count else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "memoization_enabled": self.memoization_enabled,
            "request_count": self.request_count,
            "evaluation_count": self.evaluation_count,
            "distinct_dependency_count": self.distinct_dependency_count,
            "cache_hit_count": self.cache_hit_count,
            "reuse_ratio": self.reuse_ratio,
            "owners": [x.to_dict() for x in self.owners],
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "ExactSharedDependencyAudit":
        try:
            out = cls(
                tuple(ExactSharedCallOwnerAudit.from_dict(x) for x in raw["owners"]),
                bool(raw["memoization_enabled"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise CountryPolicyFactorizationError("malformed shared dependency audit") from exc
        for key in ("request_count", "evaluation_count", "distinct_dependency_count", "cache_hit_count"):
            if key in raw and int(raw[key]) != getattr(out, key):
                raise CountryPolicyFactorizationError(f"shared dependency audit {key} mismatch")
        if "reuse_ratio" in raw and abs(float(raw["reuse_ratio"]) - out.reuse_ratio) > 1e-15:
            raise CountryPolicyFactorizationError("shared dependency audit reuse ratio mismatch")
        return out


class _ExactSharedDependencyProxy:
    """Delegate to Shared while exactly memoizing selected pure boundary calls."""

    _OWN = {"_base", "_memoize", "_cache", "_requests", "_evaluations", "_hits", "_fingerprints"}

    def __init__(self, base: Any, *, memoize: bool):
        object.__setattr__(self, "_base", base)
        object.__setattr__(self, "_memoize", bool(memoize))
        object.__setattr__(self, "_cache", {})
        object.__setattr__(self, "_requests", {})
        object.__setattr__(self, "_evaluations", {})
        object.__setattr__(self, "_hits", {})
        object.__setattr__(self, "_fingerprints", {})

    def __getattr__(self, name: str) -> Any:
        return getattr(self._base, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in self._OWN:
            object.__setattr__(self, name, value)
        else:
            setattr(self._base, name, value)

    def _call(self, owner_id: str, payload: Mapping[str, Any], fn: Callable[[], Any]) -> Any:
        canonical_payload = _jsonable_exact(payload)
        request = ExactFragmentRequest.from_payload(owner_id, canonical_payload)
        fp = request.fingerprint
        self._requests[owner_id] = self._requests.get(owner_id, 0) + 1
        owner_cache = self._cache.setdefault(owner_id, {})
        if self._memoize and fp in owner_cache:
            self._hits[owner_id] = self._hits.get(owner_id, 0) + 1
            # Cached Shared-boundary results are retained as one canonical JSON
            # string per exact dependency instead of a second full Python object
            # graph.  Re-materializing on every hit preserves caller isolation
            # exactly while preventing major-country searches from retaining many
            # duplicated nested CountryState dictionaries in memory.
            return json.loads(owner_cache[fp])
        result = fn()
        self._evaluations[owner_id] = self._evaluations.get(owner_id, 0) + 1
        self._fingerprints.setdefault(owner_id, set()).add(fp)
        serialized = canonical_json(result)
        if self._memoize:
            owner_cache[fp] = serialized
        return json.loads(serialized)

    def compile_country(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return self._call("shared.compile_country", {"request": request}, lambda: self._base.compile_country(request))

    def compile_strategy_state(
        self, base_request: Mapping[str, Any], *, target_date: date,
        completed_focuses=(), add_ideas=(), remove_ideas=(), focus_effect_policy: str = "apply_supported",
    ) -> dict[str, Any]:
        payload = {
            "base_request": base_request,
            "target_date": target_date,
            "completed_focuses": completed_focuses,
            "add_ideas": add_ideas,
            "remove_ideas": remove_ideas,
            "focus_effect_policy": focus_effect_policy,
        }
        return self._call(
            "shared.compile_strategy_state", payload,
            lambda: self._base.compile_strategy_state(
                base_request, target_date=target_date, completed_focuses=completed_focuses,
                add_ideas=add_ideas, remove_ideas=remove_ideas,
                focus_effect_policy=focus_effect_policy,
            ),
        )

    def recompile_overlay_state(self, base_request: Mapping[str, Any], state: Mapping[str, Any], at: date) -> dict[str, Any]:
        return self._call(
            "shared.recompile_overlay_state",
            {"base_request": base_request, "state": state, "at": at},
            lambda: self._base.recompile_overlay_state(base_request, state, at),
        )

    def research_dynamic(self, state_schedule, payload: Mapping[str, Any], continuation=None) -> dict[str, Any]:
        return self._call(
            "shared.research_dynamic",
            {"state_schedule": state_schedule, "payload": payload, "continuation": continuation},
            lambda: self._base.research_dynamic(state_schedule, payload, continuation),
        )

    def macro_dynamic(self, state_schedule, payload: Mapping[str, Any], continuation=None, economy_events=()) -> dict[str, Any]:
        return self._call(
            "shared.macro_dynamic",
            {
                "state_schedule": state_schedule,
                "payload": payload,
                "continuation": continuation,
                "economy_events": economy_events,
            },
            lambda: self._base.macro_dynamic(state_schedule, payload, continuation, economy_events),
        )

    def audit(self) -> ExactSharedDependencyAudit:
        owners = sorted(set(self._requests) | set(self._evaluations) | set(self._hits))
        rows = []
        for owner in owners:
            fps = tuple(sorted(self._fingerprints.get(owner, set())))
            rows.append(ExactSharedCallOwnerAudit(
                owner,
                self._requests.get(owner, 0),
                self._evaluations.get(owner, 0),
                len(fps),
                self._hits.get(owner, 0),
                fps,
            ))
        return ExactSharedDependencyAudit(tuple(rows), self._memoize)


@dataclass(frozen=True, slots=True)
class CountryPolicyFactorizedExecution:
    frontier: CountryPolicyFrontier
    dependency_audit: ExactSharedDependencyAudit

    @property
    def fingerprint(self) -> str:
        payload = {
            "frontier_fingerprint": self.frontier.fingerprint,
            "dependency_audit": self.dependency_audit.to_dict(),
        }
        return "factorizedcountryexecution-" + sha256(canonical_json(payload).encode()).hexdigest()[:24]

    def to_dict(self) -> dict[str, Any]:
        return {
            "frontier": self.frontier.to_dict(),
            "dependency_audit": self.dependency_audit.to_dict(),
            "fingerprint": self.fingerprint,
        }


@dataclass(frozen=True, slots=True)
class CountryPolicyFactorizationProof:
    universe_fingerprint: str
    reference_frontier_fingerprint: str
    factorized_frontier_fingerprint: str
    reference_candidate_fingerprints: tuple[str, ...]
    factorized_candidate_fingerprints: tuple[str, ...]
    reference_frontier_policy_ids: tuple[str, ...]
    factorized_frontier_policy_ids: tuple[str, ...]
    reference_dependency_audit: ExactSharedDependencyAudit
    factorized_dependency_audit: ExactSharedDependencyAudit
    serialized_frontier_sha256: str
    schema: str = COUNTRY_POLICY_FACTORIZATION_SCHEMA
    version: str = COUNTRY_POLICY_FACTORIZATION_VERSION
    status: str = COUNTRY_POLICY_FACTORIZATION_STATUS

    def __post_init__(self) -> None:
        if (self.schema, self.version, self.status) != (
            COUNTRY_POLICY_FACTORIZATION_SCHEMA,
            COUNTRY_POLICY_FACTORIZATION_VERSION,
            COUNTRY_POLICY_FACTORIZATION_STATUS,
        ):
            raise CountryPolicyFactorizationError("unsupported country factorization proof schema/version/status")
        if self.reference_frontier_fingerprint != self.factorized_frontier_fingerprint:
            raise CountryPolicyFactorizationError("factorized country frontier identity differs from reference")
        if self.reference_candidate_fingerprints != self.factorized_candidate_fingerprints:
            raise CountryPolicyFactorizationError("factorized country candidate identities differ from reference")
        if self.reference_frontier_policy_ids != self.factorized_frontier_policy_ids:
            raise CountryPolicyFactorizationError("factorized country Pareto policy IDs differ from reference")
        if not self.factorized_dependency_audit.memoization_enabled:
            raise CountryPolicyFactorizationError("factorized proof requires exact dependency memoization")
        if self.reference_dependency_audit.memoization_enabled:
            raise CountryPolicyFactorizationError("reference proof side must not memoize")
        if self.factorized_dependency_audit.cache_hit_count <= 0:
            raise CountryPolicyFactorizationError("factorized country proof did not reuse any exact dependency")

    def identity_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "version": self.version,
            "status": self.status,
            "boundary": COUNTRY_POLICY_FACTORIZATION_BOUNDARY,
            "universe_fingerprint": self.universe_fingerprint,
            "reference_frontier_fingerprint": self.reference_frontier_fingerprint,
            "factorized_frontier_fingerprint": self.factorized_frontier_fingerprint,
            "reference_candidate_fingerprints": list(self.reference_candidate_fingerprints),
            "factorized_candidate_fingerprints": list(self.factorized_candidate_fingerprints),
            "reference_frontier_policy_ids": list(self.reference_frontier_policy_ids),
            "factorized_frontier_policy_ids": list(self.factorized_frontier_policy_ids),
            "reference_dependency_audit": self.reference_dependency_audit.to_dict(),
            "factorized_dependency_audit": self.factorized_dependency_audit.to_dict(),
            "serialized_frontier_sha256": self.serialized_frontier_sha256,
        }

    @property
    def fingerprint(self) -> str:
        return "countrypolicyfactorization-" + sha256(canonical_json(self.identity_dict()).encode()).hexdigest()[:24]

    def to_dict(self) -> dict[str, Any]:
        return {**self.identity_dict(), "fingerprint": self.fingerprint}


@dataclass(frozen=True, slots=True)
class FactorizedCountryPolicyResult:
    frontier: CountryPolicyFrontier
    proof: CountryPolicyFactorizationProof

    @property
    def fingerprint(self) -> str:
        return "factorizedcountrypolicyresult-" + sha256(canonical_json({
            "frontier_fingerprint": self.frontier.fingerprint,
            "proof_fingerprint": self.proof.fingerprint,
        }).encode()).hexdigest()[:24]

    def to_dict(self) -> dict[str, Any]:
        return {
            "frontier": self.frontier.to_dict(),
            "proof": self.proof.to_dict(),
            "fingerprint": self.fingerprint,
        }



COUNTRY_POLICY_SHARD_SCHEMA = "hoi4_campaign_orchestrator.country_policy_shard"
COUNTRY_POLICY_SHARD_VERSION = "0.1.0"
COUNTRY_POLICY_SHARD_STATUS = "EXACT_CONTIGUOUS_POLICY_INDEX_SHARD_NO_PRUNING"


def _universe_from_dict(raw: Mapping[str, Any]) -> CountryPolicyUniverse:
    try:
        axes_raw = dict(raw["axes"])
        axis_order = ("event", "focus", "research", "law", "construction", "production") if "event" in axes_raw else (
            "focus", "research", "law", "construction", "production"
        )
        if set(axes_raw) != set(axis_order):
            raise CountryPolicyFactorizationError("serialized country universe axes are incomplete")
        axes = tuple(
            (
                axis,
                tuple(
                    CountryPolicyAxisOption(
                        str(row["axis"]), str(row["option_id"]),
                        deepcopy(dict(row.get("payload", {}))), str(row.get("source", "")),
                        str(row.get("legality", "")),
                    )
                    for row in axes_raw[axis]
                ),
            )
            for axis in axis_order
        )
        out = CountryPolicyUniverse(
            str(raw["country_tag"]), str(raw["start_date"]), str(raw["end_date"]),
            str(raw["initial_country_fingerprint"]), deepcopy(dict(raw["initial_context"])),
            axes, str(raw.get("boundary", "")),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise CountryPolicyFactorizationError("malformed serialized country universe") from exc
    if raw.get("fingerprint") not in {None, out.fingerprint}:
        raise CountryPolicyFactorizationError("serialized country universe fingerprint mismatch")
    if raw.get("policy_count") not in {None, out.policy_count}:
        raise CountryPolicyFactorizationError("serialized country universe policy count mismatch")
    return out


def _candidate_from_dict(raw: Mapping[str, Any], axis_order: Sequence[str]) -> CountryPolicyCandidate:
    try:
        option_map = dict(raw["option_ids"])
        if set(option_map) != set(axis_order):
            raise CountryPolicyFactorizationError("serialized candidate option axes mismatch")
        out = CountryPolicyCandidate(
            str(raw["policy_id"]), tuple((axis, str(option_map[axis])) for axis in axis_order),
            tuple((str(k), float(v)) for k, v in sorted(dict(raw["metrics"]).items())),
            deepcopy(dict(raw["plan"])), str(raw["evaluation_fingerprint"]),
            tuple(deepcopy(dict(x)) for x in raw["chronology"]),
            deepcopy(dict(raw["continuation_state"])),
            tuple(deepcopy(dict(x)) for x in raw["boundaries"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise CountryPolicyFactorizationError("malformed serialized country-policy candidate") from exc
    if raw.get("fingerprint") not in {None, out.fingerprint}:
        raise CountryPolicyFactorizationError("serialized country-policy candidate fingerprint mismatch")
    return out


def _rejection_from_dict(raw: Mapping[str, Any], axis_order: Sequence[str]) -> CountryPolicyRejection:
    try:
        option_map = dict(raw["option_ids"])
        if set(option_map) != set(axis_order):
            raise CountryPolicyFactorizationError("serialized rejection option axes mismatch")
        return CountryPolicyRejection(
            str(raw["policy_id"]), tuple((axis, str(option_map[axis])) for axis in axis_order),
            str(raw["reason"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise CountryPolicyFactorizationError("malformed serialized country-policy rejection") from exc


@dataclass(frozen=True, slots=True)
class CountryPolicyEvaluationShard:
    universe: CountryPolicyUniverse
    start_index: int
    end_index: int
    evaluated: tuple[CountryPolicyCandidate, ...]
    rejected: tuple[CountryPolicyRejection, ...]
    dependency_audit: ExactSharedDependencyAudit
    schema: str = COUNTRY_POLICY_SHARD_SCHEMA
    version: str = COUNTRY_POLICY_SHARD_VERSION
    status: str = COUNTRY_POLICY_SHARD_STATUS

    def __post_init__(self) -> None:
        if (self.schema, self.version, self.status) != (
            COUNTRY_POLICY_SHARD_SCHEMA, COUNTRY_POLICY_SHARD_VERSION, COUNTRY_POLICY_SHARD_STATUS,
        ):
            raise CountryPolicyFactorizationError("unsupported country-policy shard schema/version/status")
        if (isinstance(self.start_index, bool) or isinstance(self.end_index, bool)
                or not isinstance(self.start_index, int) or not isinstance(self.end_index, int)
                or not 0 <= self.start_index < self.end_index <= self.universe.policy_count):
            raise CountryPolicyFactorizationError("country-policy shard index range is invalid")
        if not self.dependency_audit.memoization_enabled:
            raise CountryPolicyFactorizationError("country-policy shard requires exact dependency memoization")
        expected_rows = _recursive_policy_rows(self.universe)[self.start_index:self.end_index]
        expected: dict[str, tuple[tuple[str, str], ...]] = {}
        for row in expected_rows:
            pid = AutonomousSimpleCountryPolicyEngine._policy_id(row)
            expected[pid] = tuple((x.axis, x.option_id) for x in row)
        actual: dict[str, tuple[tuple[str, str], ...]] = {}
        for candidate in self.evaluated:
            if candidate.policy_id in actual:
                raise CountryPolicyFactorizationError("duplicate policy in country-policy shard")
            actual[candidate.policy_id] = candidate.option_ids
        for rejection in self.rejected:
            if rejection.policy_id in actual:
                raise CountryPolicyFactorizationError("duplicate evaluated/rejected policy in shard")
            actual[rejection.policy_id] = rejection.option_ids
        if actual != expected:
            raise CountryPolicyFactorizationError("country-policy shard does not exactly cover its declared policy-index range")

    @property
    def policy_count(self) -> int:
        return self.end_index - self.start_index

    @property
    def row_sha256(self) -> str:
        rows = _recursive_policy_rows(self.universe)[self.start_index:self.end_index]
        payload = [[x.option_id for x in row] for row in rows]
        return sha256(canonical_json(payload).encode()).hexdigest()

    def identity_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema, "version": self.version, "status": self.status,
            "universe_fingerprint": self.universe.fingerprint,
            "start_index": self.start_index, "end_index": self.end_index,
            "policy_count": self.policy_count, "row_sha256": self.row_sha256,
            "evaluated_fingerprints": [x.fingerprint for x in self.evaluated],
            "rejected_policy_ids": [x.policy_id for x in self.rejected],
            "dependency_audit": self.dependency_audit.to_dict(),
        }

    @property
    def fingerprint(self) -> str:
        return "countrypolicyshard-" + sha256(canonical_json(self.identity_dict()).encode()).hexdigest()[:24]

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.identity_dict(), "universe": self.universe.to_dict(),
            "evaluated": [x.to_dict() for x in self.evaluated],
            "rejected": [x.to_dict() for x in self.rejected],
            "fingerprint": self.fingerprint,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "CountryPolicyEvaluationShard":
        universe = _universe_from_dict(raw["universe"])
        axis_order = tuple(name for name, _ in universe.axes)
        out = cls(
            universe, int(raw["start_index"]), int(raw["end_index"]),
            tuple(_candidate_from_dict(x, axis_order) for x in raw["evaluated"]),
            tuple(_rejection_from_dict(x, axis_order) for x in raw["rejected"]),
            ExactSharedDependencyAudit.from_dict(raw["dependency_audit"]),
            str(raw["schema"]), str(raw["version"]), str(raw["status"]),
        )
        for key, value in out.identity_dict().items():
            if raw.get(key) != value:
                raise CountryPolicyFactorizationError(f"country-policy shard identity mismatch: {key}")
        if raw.get("fingerprint") not in {None, out.fingerprint}:
            raise CountryPolicyFactorizationError("country-policy shard fingerprint mismatch")
        return out


@dataclass(frozen=True, slots=True)
class CountryPolicyShardMergeAudit:
    universe_fingerprint: str
    policy_count: int
    shard_ranges: tuple[tuple[int, int], ...]
    shard_fingerprints: tuple[str, ...]
    shared_request_count: int
    shared_evaluation_count: int
    shared_cache_hit_count: int

    def __post_init__(self) -> None:
        if self.policy_count < 1 or not self.shard_ranges:
            raise CountryPolicyFactorizationError("shard merge audit is empty")
        cursor = 0
        for start, end in self.shard_ranges:
            if start != cursor or end <= start:
                raise CountryPolicyFactorizationError("shard merge ranges are not exact contiguous coverage")
            cursor = end
        if cursor != self.policy_count:
            raise CountryPolicyFactorizationError("shard merge does not cover the complete policy universe")
        if len(self.shard_fingerprints) != len(self.shard_ranges):
            raise CountryPolicyFactorizationError("shard merge audit fingerprint/range count mismatch")
        if min(self.shared_request_count, self.shared_evaluation_count, self.shared_cache_hit_count) < 0:
            raise CountryPolicyFactorizationError("shard merge audit shared-call counts must be nonnegative")
        if self.shared_evaluation_count + self.shared_cache_hit_count != self.shared_request_count:
            raise CountryPolicyFactorizationError("shard merge shared-call accounting mismatch")

    @property
    def reuse_ratio(self) -> float:
        return self.shared_cache_hit_count / self.shared_request_count if self.shared_request_count else 0.0

    def to_dict(self) -> dict[str, Any]:
        out = {
            "universe_fingerprint": self.universe_fingerprint,
            "policy_count": self.policy_count,
            "shard_ranges": [list(x) for x in self.shard_ranges],
            "shard_fingerprints": list(self.shard_fingerprints),
            "shared_request_count": self.shared_request_count,
            "shared_evaluation_count": self.shared_evaluation_count,
            "shared_cache_hit_count": self.shared_cache_hit_count,
            "reuse_ratio": self.reuse_ratio,
        }
        out["fingerprint"] = "countrypolicyshardmerge-" + sha256(canonical_json(out).encode()).hexdigest()[:24]
        return out

    @property
    def fingerprint(self) -> str:
        return self.to_dict()["fingerprint"]


@dataclass(frozen=True, slots=True)
class ShardedCountryPolicyResult:
    frontier: CountryPolicyFrontier
    audit: CountryPolicyShardMergeAudit

    @property
    def fingerprint(self) -> str:
        return "shardedcountrypolicyresult-" + sha256(canonical_json({
            "frontier_fingerprint": self.frontier.fingerprint,
            "audit_fingerprint": self.audit.fingerprint,
        }).encode()).hexdigest()[:24]

    def to_dict(self) -> dict[str, Any]:
        return {"frontier": self.frontier.to_dict(), "audit": self.audit.to_dict(), "fingerprint": self.fingerprint}


def merge_exact_country_policy_shards(
    request: SimpleCountryPolicyRequest,
    shards: Sequence[CountryPolicyEvaluationShard],
) -> ShardedCountryPolicyResult:
    if not shards:
        raise CountryPolicyFactorizationError("cannot merge an empty country-policy shard set")
    ordered = tuple(sorted(shards, key=lambda x: (x.start_index, x.end_index)))
    universe = ordered[0].universe
    universe_json = canonical_json(universe.to_dict())
    if request.country_tag != universe.country_tag or request.start_date.isoformat() != universe.start_date or request.end_date.isoformat() != universe.end_date:
        raise CountryPolicyFactorizationError("country-policy shard request does not match shard universe")
    cursor = 0
    for shard in ordered:
        if canonical_json(shard.universe.to_dict()) != universe_json:
            raise CountryPolicyFactorizationError("country-policy shards were produced from different exact universes")
        if shard.start_index != cursor:
            raise CountryPolicyFactorizationError("country-policy shards do not form exact contiguous coverage")
        cursor = shard.end_index
    if cursor != universe.policy_count:
        raise CountryPolicyFactorizationError("country-policy shards do not cover the complete declared universe")
    generated_rows = _recursive_policy_rows(universe)
    evaluated = tuple(x for shard in ordered for x in shard.evaluated)
    rejected = tuple(x for shard in ordered for x in shard.rejected)
    frontier = finalize_country_policy_search(request, universe, generated_rows, evaluated, rejected)
    audit = CountryPolicyShardMergeAudit(
        universe.fingerprint, universe.policy_count,
        tuple((x.start_index, x.end_index) for x in ordered),
        tuple(x.fingerprint for x in ordered),
        sum(x.dependency_audit.request_count for x in ordered),
        sum(x.dependency_audit.evaluation_count for x in ordered),
        sum(x.dependency_audit.cache_hit_count for x in ordered),
    )
    return ShardedCountryPolicyResult(frontier, audit)


class ExactFactorizedCountryPolicySearchEngine:
    """Apply exact shared-dependency reuse to the complete autonomous country search."""

    def __init__(self, shared_bridge: Any):
        self.shared = shared_bridge

    def execute(self, request: SimpleCountryPolicyRequest, *, memoize: bool = True) -> CountryPolicyFactorizedExecution:
        proxy = _ExactSharedDependencyProxy(self.shared, memoize=memoize)
        frontier = AutonomousSimpleCountryPolicyEngine(proxy).search(request)
        return CountryPolicyFactorizedExecution(frontier, proxy.audit())

    def evaluate_shard(
        self, request: SimpleCountryPolicyRequest, *, start_index: int, end_index: int,
    ) -> CountryPolicyEvaluationShard:
        proxy = _ExactSharedDependencyProxy(self.shared, memoize=True)
        engine = AutonomousSimpleCountryPolicyEngine(proxy)
        universe = engine.generate_universe(request)
        rows = _recursive_policy_rows(universe)
        if (isinstance(start_index, bool) or isinstance(end_index, bool)
                or not isinstance(start_index, int) or not isinstance(end_index, int)
                or not 0 <= start_index < end_index <= len(rows)):
            raise CountryPolicyFactorizationError("country-policy shard indices are invalid")
        evaluated, rejected = engine._evaluate_policy_rows(request, universe, rows[start_index:end_index])
        return CountryPolicyEvaluationShard(
            universe, start_index, end_index, tuple(evaluated), tuple(rejected), proxy.audit(),
        )

    @staticmethod
    def merge_shards(
        request: SimpleCountryPolicyRequest, shards: Sequence[CountryPolicyEvaluationShard],
    ) -> ShardedCountryPolicyResult:
        return merge_exact_country_policy_shards(request, shards)

    def search(self, request: SimpleCountryPolicyRequest) -> CountryPolicyFrontier:
        return self.execute(request, memoize=True).frontier

    def prove(self, request: SimpleCountryPolicyRequest) -> FactorizedCountryPolicyResult:
        reference = self.execute(request, memoize=False)
        factorized = self.execute(request, memoize=True)
        ref = reference.frontier; fac = factorized.frontier
        if canonical_json(ref.to_dict()) != canonical_json(fac.to_dict()):
            raise CountryPolicyFactorizationError(
                "factorized serialized country frontier differs from full reference"
            )
        ref_candidates = tuple(sorted(x.fingerprint for x in (*ref.frontier, *ref.archive)))
        fac_candidates = tuple(sorted(x.fingerprint for x in (*fac.frontier, *fac.archive)))
        ref_ids = tuple(sorted(x.policy_id for x in ref.frontier))
        fac_ids = tuple(sorted(x.policy_id for x in fac.frontier))
        proof = CountryPolicyFactorizationProof(
            ref.universe.fingerprint,
            ref.fingerprint,
            fac.fingerprint,
            ref_candidates,
            fac_candidates,
            ref_ids,
            fac_ids,
            reference.dependency_audit,
            factorized.dependency_audit,
            sha256(canonical_json(ref.to_dict()).encode()).hexdigest(),
        )
        return FactorizedCountryPolicyResult(fac, proof)

