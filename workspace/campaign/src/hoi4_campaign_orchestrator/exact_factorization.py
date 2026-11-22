

from __future__ import annotations

"""Reusable exact Cartesian factorization utilities.

This module is deliberately domain-neutral.  It does not decide which state facts are
safe to omit from a cache key.  Callers must provide a complete canonical dependency
payload for every reusable fragment.  Reuse is allowed only when those payloads are
exactly identical.

The executor still composes every joint policy in the declared Cartesian universe.  It
therefore changes execution cost, not search semantics: no heuristic pruning, tolerance
merge, weighted score, or state-symmetry assumption is introduced here.
"""

from dataclasses import dataclass
from hashlib import sha256
from itertools import product
from typing import Any, Callable, Generic, Mapping, Sequence, TypeVar
import json

from .model import canonical_json


EXACT_FACTORIZATION_SCHEMA = "hoi4_campaign_orchestrator.exact_factorization"
EXACT_FACTORIZATION_VERSION = "0.1.0"
EXACT_FACTORIZATION_STATUS = "EXACT_CARTESIAN_FRAGMENT_REUSE_NO_SEMANTIC_PRUNING"
EXACT_FACTORIZATION_BOUNDARY = (
    "CALLER_OWNS_COMPLETE_FRAGMENT_DEPENDENCY_PAYLOAD_AND_COMPOSITION_SEMANTICS"
)


class ExactFactorizationError(ValueError):
    pass


def _hash(prefix: str, value: Any) -> str:
    return f"{prefix}-" + sha256(canonical_json(value).encode()).hexdigest()[:24]


def _sha256(value: Any) -> str:
    return sha256(canonical_json(value).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class ExactFactorizationAxis:
    axis_id: str
    option_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.axis_id:
            raise ExactFactorizationError("factorization axis ID must be nonblank")
        if not self.option_ids:
            raise ExactFactorizationError("factorization axis must contain at least one option")
        if self.option_ids != tuple(sorted(set(self.option_ids))):
            raise ExactFactorizationError("factorization axis options must be unique and sorted")
        if any(not value for value in self.option_ids):
            raise ExactFactorizationError("factorization option IDs must be nonblank")

    def to_dict(self) -> dict[str, Any]:
        return {"axis_id": self.axis_id, "option_ids": list(self.option_ids)}


@dataclass(frozen=True, slots=True)
class ExactFragmentRequest:
    """One exact reusable computation request.

    ``dependency_json`` must contain every input on which the fragment result depends.
    Identical fingerprints are therefore an explicit caller assertion of identical exact
    inputs, not an inferred state-symmetry relation.
    """

    owner_id: str
    dependency_json: str

    def __post_init__(self) -> None:
        if not self.owner_id:
            raise ExactFactorizationError("fragment owner must be nonblank")
        try:
            decoded = json.loads(self.dependency_json)
        except json.JSONDecodeError as exc:
            raise ExactFactorizationError("fragment dependency payload is malformed") from exc
        if not isinstance(decoded, Mapping) or canonical_json(decoded) != self.dependency_json:
            raise ExactFactorizationError("fragment dependency payload must be a canonical JSON object")

    @classmethod
    def from_payload(cls, owner_id: str, payload: Mapping[str, Any]) -> "ExactFragmentRequest":
        return cls(str(owner_id), canonical_json(payload))

    @property
    def dependency_payload(self) -> dict[str, Any]:
        return json.loads(self.dependency_json)

    @property
    def fingerprint(self) -> str:
        return _hash("exactfragment", {
            "owner_id": self.owner_id,
            "dependency_payload": self.dependency_payload,
        })

    def to_dict(self) -> dict[str, Any]:
        return {
            "owner_id": self.owner_id,
            "dependency_payload": self.dependency_payload,
            "fingerprint": self.fingerprint,
        }


@dataclass(frozen=True, slots=True)
class ExactFactorizationAudit:
    axes: tuple[ExactFactorizationAxis, ...]
    production_enumerator_sha256: str
    independent_enumerator_sha256: str
    joint_policy_count: int
    fragment_request_count: int
    unique_fragment_count: int
    fragment_cache_hits: int
    composed_policy_count: int
    fragment_fingerprints: tuple[str, ...]
    schema: str = EXACT_FACTORIZATION_SCHEMA
    version: str = EXACT_FACTORIZATION_VERSION
    status: str = EXACT_FACTORIZATION_STATUS

    def __post_init__(self) -> None:
        if (self.schema, self.version, self.status) != (
            EXACT_FACTORIZATION_SCHEMA, EXACT_FACTORIZATION_VERSION, EXACT_FACTORIZATION_STATUS,
        ):
            raise ExactFactorizationError("unsupported exact-factorization audit schema/version/status")
        axis_ids = tuple(row.axis_id for row in self.axes)
        if axis_ids != tuple(sorted(set(axis_ids))):
            raise ExactFactorizationError("factorization axes must be unique and sorted")
        if self.production_enumerator_sha256 != self.independent_enumerator_sha256:
            raise ExactFactorizationError("factorized production and independent enumerators differ")
        expected_joint = 1
        for axis in self.axes:
            expected_joint *= len(axis.option_ids)
        if self.joint_policy_count != expected_joint or self.composed_policy_count != expected_joint:
            raise ExactFactorizationError("factorization did not compose the complete Cartesian universe")
        expected_requests = self.joint_policy_count * len(self.axes)
        if self.fragment_request_count != expected_requests:
            raise ExactFactorizationError("factorization fragment request count is inconsistent")
        if not 0 < self.unique_fragment_count <= self.fragment_request_count:
            raise ExactFactorizationError("factorization unique-fragment count is invalid")
        if self.fragment_cache_hits != self.fragment_request_count - self.unique_fragment_count:
            raise ExactFactorizationError("factorization cache-hit accounting is inconsistent")
        if self.fragment_fingerprints != tuple(sorted(set(self.fragment_fingerprints))):
            raise ExactFactorizationError("factorization fragment fingerprints must be unique and sorted")
        if len(self.fragment_fingerprints) != self.unique_fragment_count:
            raise ExactFactorizationError("factorization fragment fingerprint count is inconsistent")

    @property
    def reuse_ratio(self) -> float:
        return self.fragment_cache_hits / self.fragment_request_count if self.fragment_request_count else 0.0

    def identity_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "version": self.version,
            "status": self.status,
            "boundary": EXACT_FACTORIZATION_BOUNDARY,
            "axes": [row.to_dict() for row in self.axes],
            "production_enumerator_sha256": self.production_enumerator_sha256,
            "independent_enumerator_sha256": self.independent_enumerator_sha256,
            "joint_policy_count": self.joint_policy_count,
            "fragment_request_count": self.fragment_request_count,
            "unique_fragment_count": self.unique_fragment_count,
            "fragment_cache_hits": self.fragment_cache_hits,
            "composed_policy_count": self.composed_policy_count,
            "fragment_fingerprints": list(self.fragment_fingerprints),
        }

    @property
    def fingerprint(self) -> str:
        return _hash("exactfactorization", self.identity_dict())

    def to_dict(self) -> dict[str, Any]:
        return {**self.identity_dict(), "reuse_ratio": self.reuse_ratio, "fingerprint": self.fingerprint}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "ExactFactorizationAudit":
        try:
            axes = tuple(
                ExactFactorizationAxis(str(row["axis_id"]), tuple(map(str, row["option_ids"])))
                for row in raw["axes"]
            )
            out = cls(
                axes, str(raw["production_enumerator_sha256"]),
                str(raw["independent_enumerator_sha256"]), int(raw["joint_policy_count"]),
                int(raw["fragment_request_count"]), int(raw["unique_fragment_count"]),
                int(raw["fragment_cache_hits"]), int(raw["composed_policy_count"]),
                tuple(map(str, raw["fragment_fingerprints"])),
                str(raw["schema"]), str(raw["version"]), str(raw["status"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ExactFactorizationError("malformed exact-factorization audit") from exc
        for key, value in out.identity_dict().items():
            if raw.get(key) != value:
                raise ExactFactorizationError(f"exact-factorization audit identity mismatch: {key}")
        if raw.get("fingerprint") not in {None, out.fingerprint}:
            raise ExactFactorizationError("exact-factorization audit fingerprint mismatch")
        supplied_ratio = raw.get("reuse_ratio")
        if supplied_ratio is not None and abs(float(supplied_ratio) - out.reuse_ratio) > 1e-15:
            raise ExactFactorizationError("exact-factorization audit reuse ratio mismatch")
        return out


TFragment = TypeVar("TFragment")
TOutput = TypeVar("TOutput")


def production_joint_option_tuples(
    axes: Sequence[ExactFactorizationAxis],
) -> tuple[tuple[tuple[str, str], ...], ...]:
    out: list[tuple[tuple[str, str], ...]] = []

    def visit(index: int, prefix: tuple[tuple[str, str], ...]) -> None:
        if index == len(axes):
            out.append(prefix)
            return
        axis = axes[index]
        for option_id in axis.option_ids:
            visit(index + 1, (*prefix, (axis.axis_id, option_id)))

    visit(0, ())
    return tuple(out)


def independently_enumerate_joint_option_tuples(
    axes: Sequence[ExactFactorizationAxis],
) -> tuple[tuple[tuple[str, str], ...], ...]:
    axis_ids = tuple(row.axis_id for row in axes)
    return tuple(
        tuple(zip(axis_ids, selected))
        for selected in product(*(row.option_ids for row in axes))
    )


@dataclass(frozen=True, slots=True)
class ExactFactorizedProductResult(Generic[TOutput]):
    outputs: tuple[TOutput, ...]
    audit: ExactFactorizationAudit


class ExactFactorizedProductExecutor(Generic[TFragment, TOutput]):
    """Compose every joint policy while reusing exact fragment evaluations.

    The caller provides:
    - ``request_fragment``: derives the *complete* exact dependency payload for an axis
      under one joint selection;
    - ``evaluate_fragment``: evaluates that request once;
    - ``compose``: combines the cached fragments into the exact joint output.

    The executor never drops a joint policy.  The only optimization is memoizing fragment
    requests with identical canonical dependency fingerprints.
    """

    def run(
        self,
        axes: Sequence[ExactFactorizationAxis],
        *,
        request_fragment: Callable[[str, Mapping[str, str]], ExactFragmentRequest],
        evaluate_fragment: Callable[[ExactFragmentRequest], TFragment],
        compose: Callable[[tuple[tuple[str, str], ...], Mapping[str, TFragment]], TOutput],
    ) -> ExactFactorizedProductResult[TOutput]:
        canonical_axes = tuple(axes)
        axis_ids = tuple(row.axis_id for row in canonical_axes)
        if not canonical_axes or axis_ids != tuple(sorted(set(axis_ids))):
            raise ExactFactorizationError("factorization axes must be nonempty, unique, and sorted")
        production_rows = production_joint_option_tuples(canonical_axes)
        independent_rows = independently_enumerate_joint_option_tuples(canonical_axes)
        if production_rows != independent_rows:
            raise ExactFactorizationError("factorization production and independent Cartesian universes differ")
        production_digest = _sha256([[list(pair) for pair in row] for row in production_rows])
        independent_digest = _sha256([[list(pair) for pair in row] for row in independent_rows])

        cache: dict[str, TFragment] = {}
        request_count = 0
        outputs: list[TOutput] = []
        for option_ids in production_rows:
            selected = dict(option_ids)
            fragments: dict[str, TFragment] = {}
            for axis_id in axis_ids:
                request = request_fragment(axis_id, selected)
                if request.owner_id != axis_id:
                    raise ExactFactorizationError("fragment request owner does not match factorized axis")
                request_count += 1
                key = request.fingerprint
                if key not in cache:
                    cache[key] = evaluate_fragment(request)
                fragments[axis_id] = cache[key]
            outputs.append(compose(option_ids, fragments))

        audit = ExactFactorizationAudit(
            canonical_axes,
            production_digest,
            independent_digest,
            len(production_rows),
            request_count,
            len(cache),
            request_count - len(cache),
            len(outputs),
            tuple(sorted(cache)),
        )
        return ExactFactorizedProductResult(tuple(outputs), audit)

