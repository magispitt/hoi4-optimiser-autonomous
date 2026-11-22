
from __future__ import annotations

"""Persistent warmed execution boundary for repeated HOI4 optimisation queries.

The expensive Shared/source catalogues are immutable for a fixed source/game context and
are intentionally kept alive for the lifetime of the session.  Search-engine instances,
by contrast, are treated as query-local mutable objects and are NEVER cached/reused.

This module changes execution topology only.  It does not change game arithmetic,
search universes, dominance rules, or candidate identity.
"""

from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from typing import Any, Callable

from .model import canonical_json
from .shared_bridge import SharedInfrastructureBridge
from .strategic import StrategicTransitionEngine

PERSISTENT_SESSION_SCHEMA_VERSION = 1
PERSISTENT_SESSION_VERSION = "0.1.0"
PERSISTENT_SESSION_STATUS = "PERSISTENT_WARMED_SOURCE_CONTEXT_FRESH_QUERY_ENGINES"


class PersistentOptimizerSessionError(RuntimeError):
    pass


@dataclass(slots=True)
class PersistentSessionAudit:
    session_opens: int = 0
    strategic_warmups: int = 0
    fresh_engine_requests: int = 0
    query_runs: int = 0
    bridge_open_seconds: float = 0.0
    strategic_warm_seconds: float = 0.0
    query_seconds: float = 0.0
    engine_types: dict[str, int] = field(default_factory=dict)

    def semantic_dict(self) -> dict[str, Any]:
        """Deterministic audit identity; wall-clock timings are deliberately excluded."""
        return {
            "schema_version": PERSISTENT_SESSION_SCHEMA_VERSION,
            "version": PERSISTENT_SESSION_VERSION,
            "status": PERSISTENT_SESSION_STATUS,
            "session_opens": self.session_opens,
            "strategic_warmups": self.strategic_warmups,
            "fresh_engine_requests": self.fresh_engine_requests,
            "query_runs": self.query_runs,
            "engine_types": dict(sorted(self.engine_types.items())),
        }

    @property
    def fingerprint(self) -> str:
        return "persistentsessionaudit-" + sha256(canonical_json(self.semantic_dict()).encode()).hexdigest()[:24]

    def to_dict(self) -> dict[str, Any]:
        out = self.semantic_dict()
        out["fingerprint"] = self.fingerprint
        out["timing"] = {
            "bridge_open_seconds": self.bridge_open_seconds,
            "strategic_warm_seconds": self.strategic_warm_seconds,
            "query_seconds": self.query_seconds,
        }
        return out


class PersistentOptimizerSession:
    """Own one heavyweight Shared bridge and create a fresh search engine per query.

    Rationale:
    - Clausewitz/source catalogues are expensive to parse and immutable for a fixed source.
    - ``StrategicTransitionEngine`` already stores its source catalogue on the Shared bridge.
    - Some search engines carry mutable `_prepared`/audit state and therefore must not be
      reused for a later user checkpoint merely because their source catalogue is reusable.

    A caller may keep this object alive for an interactive play-along session or worker
    process.  Closing the session releases the Shared bridge.  A process host is free to
    terminate a worker after serialising its final response if interpreter teardown of
    source ASTs is expensive; that lifecycle policy is intentionally outside game semantics.
    """

    def __init__(
        self,
        *,
        compact_path: str | Path,
        hoi4_source: str | Path,
        shared_bundle: str | Path | None = None,
        shared_src: str | Path | None = None,
        bridge_factory: Callable[..., Any] = SharedInfrastructureBridge,
    ) -> None:
        self._bridge_kwargs = {
            "compact_path": compact_path,
            "hoi4_source": hoi4_source,
            "shared_bundle": shared_bundle,
            "shared_src": shared_src,
        }
        self._bridge_factory = bridge_factory
        self._shared: Any | None = None
        self.audit = PersistentSessionAudit()

    @property
    def is_open(self) -> bool:
        return self._shared is not None

    @property
    def shared(self) -> Any:
        if self._shared is None:
            raise PersistentOptimizerSessionError("persistent optimizer session is not open")
        return self._shared

    def open(self) -> "PersistentOptimizerSession":
        if self._shared is not None:
            return self
        kwargs = {k: v for k, v in self._bridge_kwargs.items() if v is not None}
        start = perf_counter()
        self._shared = self._bridge_factory(**kwargs)
        self.audit.bridge_open_seconds += perf_counter() - start
        self.audit.session_opens += 1
        return self

    def warm_strategic_catalog(self) -> None:
        """Materialize the immutable Strategic source catalogue once on the Shared bridge."""
        shared = self.shared
        if getattr(shared, "_strategic_source_catalog", None) is not None:
            return
        start = perf_counter()
        StrategicTransitionEngine(shared)
        self.audit.strategic_warm_seconds += perf_counter() - start
        self.audit.strategic_warmups += 1

    def fresh_engine(self, engine_type: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Construct a query-local engine bound to the persistent Shared context.

        No engine object is retained by the session.  This is deliberate: mutable search
        state must never leak from one live-game re-optimisation into the next.
        """
        engine = engine_type(self.shared, *args, **kwargs)
        name = getattr(engine_type, "__qualname__", getattr(engine_type, "__name__", str(engine_type)))
        self.audit.fresh_engine_requests += 1
        self.audit.engine_types[name] = self.audit.engine_types.get(name, 0) + 1
        return engine

    def run_fresh(
        self,
        engine_type: Callable[..., Any],
        method_name: str,
        *engine_args: Any,
        method_args: tuple[Any, ...] = (),
        method_kwargs: dict[str, Any] | None = None,
        **engine_kwargs: Any,
    ) -> Any:
        engine = self.fresh_engine(engine_type, *engine_args, **engine_kwargs)
        method = getattr(engine, method_name, None)
        if not callable(method):
            raise PersistentOptimizerSessionError(f"fresh engine has no callable {method_name!r}")
        start = perf_counter()
        result = method(*method_args, **(method_kwargs or {}))
        self.audit.query_seconds += perf_counter() - start
        self.audit.query_runs += 1
        return result

    def close(self) -> None:
        shared, self._shared = self._shared, None
        if shared is not None:
            close = getattr(shared, "close", None)
            if callable(close):
                close()

    def __enter__(self) -> "PersistentOptimizerSession":
        return self.open()

    def __exit__(self, *exc: Any) -> None:
        self.close()

