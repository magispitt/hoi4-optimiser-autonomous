
from __future__ import annotations

"""Exact memoization + timing for expensive campaign-owner transitions.

This module changes execution cost only.  A result is reusable only when the caller
supplies a complete dependency payload whose canonical JSON is byte-identical.  It does
not infer approximate state equivalence, use tolerance merging, prune policy branches,
or introduce a weighted utility score.

Intended owners include Shared Research, Shared Macro, Strategic chronology, and the
ContinuousForceLedger.  Callers remain responsible for supplying every input that can
change the transition result.
"""

from dataclasses import asdict, dataclass, is_dataclass
from datetime import date, datetime
from hashlib import sha256
from time import perf_counter
from typing import Any, Callable, Mapping
import json

from .model import canonical_json

EXACT_OWNER_CACHE_SCHEMA = "hoi4_campaign_orchestrator.exact_owner_transition_cache"
EXACT_OWNER_CACHE_VERSION = "0.1.0"
EXACT_OWNER_CACHE_STATUS = "EXACT_COMPLETE_DEPENDENCY_TRANSITION_REUSE_WITH_TIMING_AUDIT"
EXACT_OWNER_CACHE_BOUNDARY = (
    "EXECUTION_ONLY; CALLER MUST BIND EVERY FUTURE-RELEVANT INPUT; NO APPROXIMATE MERGE OR SEARCH PRUNING"
)


class ExactOwnerTransitionCacheError(ValueError):
    pass


def _jsonable_exact(value: Any) -> Any:
    """Losslessly canonicalize ordinary campaign inputs for exact dependency binding."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (date, datetime)):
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
    raise ExactOwnerTransitionCacheError(
        f"cannot canonically bind exact dependency value of type {type(value).__name__}"
    )


def _fingerprint(owner_id: str, payload: Mapping[str, Any]) -> str:
    return "ownertransition-" + sha256(canonical_json({
        "owner_id": owner_id,
        "dependency_payload": _jsonable_exact(payload),
    }).encode()).hexdigest()[:24]


@dataclass(frozen=True, slots=True)
class ExactOwnerTransitionOwnerAudit:
    owner_id: str
    request_count: int
    evaluation_count: int
    cache_hit_count: int
    distinct_dependency_count: int
    evaluation_seconds: float
    cache_hit_materialization_seconds: float
    dependency_fingerprints: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.owner_id:
            raise ExactOwnerTransitionCacheError("owner audit ID must be nonblank")
        if min(self.request_count, self.evaluation_count, self.cache_hit_count, self.distinct_dependency_count) < 0:
            raise ExactOwnerTransitionCacheError("owner audit counts must be nonnegative")
        if self.evaluation_count + self.cache_hit_count != self.request_count:
            raise ExactOwnerTransitionCacheError("owner audit accounting mismatch")
        if self.distinct_dependency_count != len(self.dependency_fingerprints):
            raise ExactOwnerTransitionCacheError("owner audit distinct dependency mismatch")
        if self.dependency_fingerprints != tuple(sorted(set(self.dependency_fingerprints))):
            raise ExactOwnerTransitionCacheError("owner dependency fingerprints must be unique and sorted")
        if self.evaluation_seconds < 0 or self.cache_hit_materialization_seconds < 0:
            raise ExactOwnerTransitionCacheError("owner audit timings must be nonnegative")

    @property
    def reuse_ratio(self) -> float:
        return self.cache_hit_count / self.request_count if self.request_count else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "owner_id": self.owner_id,
            "request_count": self.request_count,
            "evaluation_count": self.evaluation_count,
            "cache_hit_count": self.cache_hit_count,
            "distinct_dependency_count": self.distinct_dependency_count,
            "reuse_ratio": self.reuse_ratio,
            "evaluation_seconds": self.evaluation_seconds,
            "cache_hit_materialization_seconds": self.cache_hit_materialization_seconds,
            "dependency_fingerprints": list(self.dependency_fingerprints),
        }


@dataclass(frozen=True, slots=True)
class ExactOwnerTransitionAudit:
    cache_enabled: bool
    owners: tuple[ExactOwnerTransitionOwnerAudit, ...]
    schema: str = EXACT_OWNER_CACHE_SCHEMA
    version: str = EXACT_OWNER_CACHE_VERSION
    status: str = EXACT_OWNER_CACHE_STATUS

    def __post_init__(self) -> None:
        ids = tuple(x.owner_id for x in self.owners)
        if ids != tuple(sorted(set(ids))):
            raise ExactOwnerTransitionCacheError("owner audit IDs must be unique and sorted")

    @property
    def request_count(self) -> int:
        return sum(x.request_count for x in self.owners)

    @property
    def evaluation_count(self) -> int:
        return sum(x.evaluation_count for x in self.owners)

    @property
    def cache_hit_count(self) -> int:
        return sum(x.cache_hit_count for x in self.owners)

    @property
    def distinct_dependency_count(self) -> int:
        return sum(x.distinct_dependency_count for x in self.owners)

    @property
    def evaluation_seconds(self) -> float:
        return sum(x.evaluation_seconds for x in self.owners)

    @property
    def cache_hit_materialization_seconds(self) -> float:
        return sum(x.cache_hit_materialization_seconds for x in self.owners)

    @property
    def reuse_ratio(self) -> float:
        return self.cache_hit_count / self.request_count if self.request_count else 0.0

    def identity_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "version": self.version,
            "status": self.status,
            "boundary": EXACT_OWNER_CACHE_BOUNDARY,
            "cache_enabled": self.cache_enabled,
            "request_count": self.request_count,
            "evaluation_count": self.evaluation_count,
            "cache_hit_count": self.cache_hit_count,
            "distinct_dependency_count": self.distinct_dependency_count,
            "owners": [{
                "owner_id": x.owner_id,
                "request_count": x.request_count,
                "evaluation_count": x.evaluation_count,
                "cache_hit_count": x.cache_hit_count,
                "distinct_dependency_count": x.distinct_dependency_count,
                "dependency_fingerprints": list(x.dependency_fingerprints),
            } for x in self.owners],
        }

    @property
    def fingerprint(self) -> str:
        # Timing is deliberately excluded from identity: wall-clock duration is an audit metric,
        # not a semantic result.
        return "ownertransitionaudit-" + sha256(canonical_json(self.identity_dict()).encode()).hexdigest()[:24]

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.identity_dict(),
            "reuse_ratio": self.reuse_ratio,
            "evaluation_seconds": self.evaluation_seconds,
            "cache_hit_materialization_seconds": self.cache_hit_materialization_seconds,
            "fingerprint": self.fingerprint,
        }


class ExactOwnerTransitionCache:
    """Canonical JSON transposition table for pure owner transitions.

    Cached values are retained as canonical JSON strings and re-materialized on every hit.
    This prevents caller mutation from contaminating future hits and avoids retaining a
    second nested Python object graph per exact transition.
    """

    def __init__(self, *, enabled: bool = True):
        self.enabled = bool(enabled)
        self._cache: dict[str, dict[str, str]] = {}
        self._requests: dict[str, int] = {}
        self._evaluations: dict[str, int] = {}
        self._hits: dict[str, int] = {}
        self._fingerprints: dict[str, set[str]] = {}
        self._evaluation_seconds: dict[str, float] = {}
        self._hit_seconds: dict[str, float] = {}

    def call(self, owner_id: str, dependency_payload: Mapping[str, Any], fn: Callable[[], Any]) -> Any:
        owner_id = str(owner_id).strip()
        if not owner_id:
            raise ExactOwnerTransitionCacheError("owner ID must be nonblank")
        payload = _jsonable_exact(dependency_payload)
        if not isinstance(payload, Mapping):
            raise ExactOwnerTransitionCacheError("dependency payload must canonicalize to an object")
        fp = _fingerprint(owner_id, payload)
        self._requests[owner_id] = self._requests.get(owner_id, 0) + 1
        self._fingerprints.setdefault(owner_id, set()).add(fp)
        owner_cache = self._cache.setdefault(owner_id, {})
        if self.enabled and fp in owner_cache:
            t0 = perf_counter()
            out = json.loads(owner_cache[fp])
            self._hit_seconds[owner_id] = self._hit_seconds.get(owner_id, 0.0) + (perf_counter() - t0)
            self._hits[owner_id] = self._hits.get(owner_id, 0) + 1
            return out
        t0 = perf_counter()
        raw = fn()
        elapsed = perf_counter() - t0
        try:
            serialized = canonical_json(_jsonable_exact(raw))
        except Exception as exc:
            raise ExactOwnerTransitionCacheError(
                f"owner {owner_id!r} returned a result that cannot be canonically serialized"
            ) from exc
        self._evaluations[owner_id] = self._evaluations.get(owner_id, 0) + 1
        self._evaluation_seconds[owner_id] = self._evaluation_seconds.get(owner_id, 0.0) + elapsed
        if self.enabled:
            owner_cache[fp] = serialized
        return json.loads(serialized)

    def audit(self) -> ExactOwnerTransitionAudit:
        ids = sorted(set(self._requests) | set(self._evaluations) | set(self._hits))
        owners = tuple(
            ExactOwnerTransitionOwnerAudit(
                owner_id=owner,
                request_count=self._requests.get(owner, 0),
                evaluation_count=self._evaluations.get(owner, 0),
                cache_hit_count=self._hits.get(owner, 0),
                distinct_dependency_count=len(self._fingerprints.get(owner, set())),
                evaluation_seconds=self._evaluation_seconds.get(owner, 0.0),
                cache_hit_materialization_seconds=self._hit_seconds.get(owner, 0.0),
                dependency_fingerprints=tuple(sorted(self._fingerprints.get(owner, set()))),
            )
            for owner in ids
        )
        return ExactOwnerTransitionAudit(self.enabled, owners)

    def clear(self) -> None:
        self._cache.clear(); self._requests.clear(); self._evaluations.clear(); self._hits.clear()
        self._fingerprints.clear(); self._evaluation_seconds.clear(); self._hit_seconds.clear()

class ExactOwnerCachedSharedProxy:
    """Drop-in Shared bridge proxy using ExactOwnerTransitionCache for pure calls.

    This is intentionally narrow and mirrors the already-validated country-policy
    dependency proxy.  It allows rolling/unified campaign engines to gain exact reuse
    without changing Shared's mechanics implementation.
    """

    _OWN = {"_base", "transition_cache"}

    def __init__(self, base: Any, transition_cache: ExactOwnerTransitionCache | None = None):
        object.__setattr__(self, "_base", base)
        object.__setattr__(self, "transition_cache", transition_cache or ExactOwnerTransitionCache())

    def __getattr__(self, name: str) -> Any:
        return getattr(self._base, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in self._OWN:
            object.__setattr__(self, name, value)
        else:
            setattr(self._base, name, value)

    def compile_country(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return self.transition_cache.call(
            "shared.compile_country", {"request": request}, lambda: self._base.compile_country(request)
        )

    def compile_strategy_state(
        self, base_request: Mapping[str, Any], *, target_date: date,
        completed_focuses=(), add_ideas=(), remove_ideas=(), focus_effect_policy: str = "apply_supported",
    ) -> dict[str, Any]:
        dep = {
            "base_request": base_request, "target_date": target_date,
            "completed_focuses": completed_focuses, "add_ideas": add_ideas,
            "remove_ideas": remove_ideas, "focus_effect_policy": focus_effect_policy,
        }
        return self.transition_cache.call(
            "shared.compile_strategy_state", dep,
            lambda: self._base.compile_strategy_state(
                base_request, target_date=target_date, completed_focuses=completed_focuses,
                add_ideas=add_ideas, remove_ideas=remove_ideas,
                focus_effect_policy=focus_effect_policy,
            ),
        )

    def recompile_overlay_state(self, base_request: Mapping[str, Any], state: Mapping[str, Any], at: date) -> dict[str, Any]:
        return self.transition_cache.call(
            "shared.recompile_overlay_state", {"base_request": base_request, "state": state, "at": at},
            lambda: self._base.recompile_overlay_state(base_request, state, at),
        )

    def research_dynamic(self, state_schedule, payload: Mapping[str, Any], continuation=None) -> dict[str, Any]:
        return self.transition_cache.call(
            "shared.research_dynamic",
            {"state_schedule": state_schedule, "payload": payload, "continuation": continuation},
            lambda: self._base.research_dynamic(state_schedule, payload, continuation),
        )

    def macro_dynamic(self, state_schedule, payload: Mapping[str, Any], continuation=None, economy_events=()) -> dict[str, Any]:
        return self.transition_cache.call(
            "shared.macro_dynamic",
            {
                "state_schedule": state_schedule, "payload": payload,
                "continuation": continuation, "economy_events": economy_events,
            },
            lambda: self._base.macro_dynamic(state_schedule, payload, continuation, economy_events),
        )

