from __future__ import annotations

"""v0.74 exact future-state/cache primitives.

This module intentionally owns only canonical identity and memoisation.  It never
infers strategic equivalence and contains no HOI4 arithmetic.  Callers must provide
the complete dependency payload that proves a cached computation is reusable.
"""

from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any, Callable

from .model import canonical_json

FUTURE_STATE_CACHE_VERSION = "0.2.0"
FUTURE_STATE_CACHE_STATUS = "EXACT_CALLER_SUPPLIED_DEPENDENCY_IDENTITY_ONLY_NO_HEURISTIC_PRUNING"


def future_state_fingerprint(payload: Any) -> str:
    return "futurestate-" + sha256(canonical_json(payload).encode()).hexdigest()[:24]


@dataclass
class ExactFutureStateCache:
    """Memoise one computation for an exact caller-supplied dependency payload.

    ``enabled=False`` is an explicit semantic-oracle mode: every request executes the
    factory and is counted as a bypass.  This makes cache-enabled/cache-disabled parity
    tests straightforward without changing the computation being requested.
    """

    enabled: bool = True
    _values: dict[str, Any] = field(default_factory=dict)
    hits: int = 0
    misses: int = 0
    bypasses: int = 0

    def get_or_compute(self, payload: Any, factory: Callable[[], Any]) -> Any:
        if not self.enabled:
            self.bypasses += 1
            return factory()
        key = future_state_fingerprint(payload)
        if key in self._values:
            self.hits += 1
            return self._values[key]
        self.misses += 1
        value = factory()
        self._values[key] = value
        return value

    @property
    def size(self) -> int:
        return len(self._values)

    @property
    def requests(self) -> int:
        return self.hits + self.misses + self.bypasses

    def clear(self, *, reset_stats: bool = True) -> None:
        self._values.clear()
        if reset_stats:
            self.hits = self.misses = self.bypasses = 0

    def audit(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "requests": self.requests,
            "hits": self.hits,
            "misses": self.misses,
            "bypasses": self.bypasses,
            "size": self.size,
        }


__all__ = [
    "FUTURE_STATE_CACHE_VERSION", "FUTURE_STATE_CACHE_STATUS",
    "future_state_fingerprint", "ExactFutureStateCache",
]
