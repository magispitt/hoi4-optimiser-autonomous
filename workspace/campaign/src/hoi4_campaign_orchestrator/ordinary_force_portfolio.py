from __future__ import annotations

"""Exact factorized production/Force portfolios for ordinary campaign recursion.

This module owns enumeration and identity only.  Production actions are still
applied by their existing production owners and training orders are still advanced
by :mod:`force_ledger`.  The factorized space retains a small materialized
nonproduction prefix and streams the potentially large production x Force product.
"""

from copy import deepcopy
from dataclasses import dataclass, replace
from hashlib import sha256
from math import comb, isfinite
from typing import Any, Iterable, Iterator, Mapping, Sequence

from .checkpoint_conditioned_replan import (
    CheckpointConditionedActionUniverse,
    CheckpointReplanAction,
)
from .checkpoint_conditioned_suffix_search import (
    CheckpointConditionedSuffixSearchEngine,
    CheckpointSuffixPortfolio,
)
from .country_policy import CountryPolicyAxisOption
from .model import canonical_json, parse_date
from .playalong_owner_checkpoint import PlayalongOwnerState


ORDINARY_FORCE_PORTFOLIO_SCHEMA = 1
ORDINARY_FORCE_PORTFOLIO_VERSION = "0.1.0"
ORDINARY_FORCE_PORTFOLIO_STATUS = "PARETO_EXACT_BOUNDED_FACTORIZED_ORDINARY_CAMPAIGN_FORCE_PORTFOLIOS"
ORDINARY_FORCE_PORTFOLIO_BOUNDARY = (
    "EXACT enumeration inside caller-declared source-proven templates, the source minimum "
    "deployment-training fraction and full queue training, and every action in the declared "
    "production space; BOUNDED template count and formation count; streamed labelled-axis "
    "Cartesian composition; no truncation, symmetry quotient, partial dominance, weighted "
    "master score, model switch, field exercise, air-wing readiness, or hidden owner arithmetic"
)


class OrdinaryForcePortfolioError(ValueError):
    pass


def _require(test: bool, message: str) -> None:
    if not test:
        raise OrdinaryForcePortfolioError(message)


def _digest(payload: Any) -> str:
    return sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def _bounded_nonnegative_int(value: Any, name: str) -> int:
    _require(type(value) is int and value >= 0, f"{name} must be a nonnegative integer")
    return int(value)


def iter_bounded_count_vectors(maximum_total: int, bins: int) -> Iterator[tuple[int, ...]]:
    """Yield every labelled nonnegative vector whose total is at most ``maximum_total``."""
    maximum_total = _bounded_nonnegative_int(maximum_total, "maximum_total")
    _require(type(bins) is int and bins >= 1, "bins must be a positive integer")

    def exact(prefix: tuple[int, ...], remaining: int, slots: int) -> Iterator[tuple[int, ...]]:
        if slots == 1:
            yield (*prefix, remaining)
            return
        for value in range(remaining + 1):
            yield from exact((*prefix, value), remaining - value, slots - 1)

    for total in range(maximum_total + 1):
        yield from exact((), total, bins)


@dataclass(frozen=True, slots=True)
class SourceTrainingTemplate:
    template_id: str
    template_name: str
    template_fingerprint: str
    manpower_per_force: float
    equipment_per_force: tuple[tuple[str, float], ...]
    training_time_days: float
    source: str
    availability: str
    specialist_payload: Mapping[str, Any]

    def __post_init__(self) -> None:
        _require(bool(self.template_id.strip()), "template_id is required")
        _require(bool(self.template_name.strip()), "template_name is required")
        _require(bool(self.template_fingerprint.strip()), "template_fingerprint is required")
        _require(isfinite(float(self.manpower_per_force)) and self.manpower_per_force > 0,
                 "manpower_per_force must be finite and positive")
        _require(isfinite(float(self.training_time_days)) and self.training_time_days > 0,
                 "training_time_days must be finite and positive")
        _require(bool(self.source.strip()) and bool(self.availability.strip()),
                 "source and availability are required")
        seen: set[str] = set()
        for equipment_id, quantity in self.equipment_per_force:
            _require(equipment_id not in seen, "duplicate equipment requirement")
            seen.add(equipment_id)
            _require(isfinite(float(quantity)) and quantity >= 0,
                     "equipment quantities must be finite and nonnegative")

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "SourceTrainingTemplate":
        equipment = raw.get("equipment_per_force", ()) or ()
        if isinstance(equipment, Mapping):
            equipment = tuple(sorted((str(k), float(v)) for k, v in equipment.items()))
        return cls(
            str(raw["template_id"]), str(raw["template_name"]),
            str(raw["template_fingerprint"]), float(raw["manpower_per_force"]),
            tuple((str(k), float(v)) for k, v in equipment),
            float(raw["training_time_days"]), str(raw["source"]),
            str(raw["availability"]), deepcopy(dict(raw.get("specialist_payload", {}) or {})),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "template_id": self.template_id,
            "template_name": self.template_name,
            "template_fingerprint": self.template_fingerprint,
            "manpower_per_force": float(self.manpower_per_force),
            "equipment_per_force": dict(self.equipment_per_force),
            "training_time_days": float(self.training_time_days),
            "source": self.source,
            "availability": self.availability,
            "specialist_payload": deepcopy(dict(self.specialist_payload)),
        }


@dataclass(frozen=True, slots=True)
class DeploymentTrainingPolicy:
    policy_id: str
    fraction: float
    source: str
    interpretation: str

    def __post_init__(self) -> None:
        _require(self.policy_id in {"source_minimum", "full_queue_training"},
                 "only the source minimum and full queue-training policies are supported")
        _require(isfinite(float(self.fraction)) and 0 < self.fraction <= 1,
                 "deployment training fraction must lie in (0, 1]")
        if self.policy_id == "full_queue_training":
            _require(float(self.fraction) == 1.0, "full queue training must use fraction 1.0")

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id,
            "fraction": float(self.fraction),
            "source": self.source,
            "interpretation": self.interpretation,
        }


class ExactTrainingPortfolioSpace:
    """Complete labelled count vectors across template x deployment-policy cells."""

    def __init__(
        self,
        checkpoint_date: str,
        templates: Sequence[SourceTrainingTemplate | Mapping[str, Any]],
        policies: Sequence[DeploymentTrainingPolicy],
        *,
        max_new_formations: int,
        template_availability_owner: Mapping[str, Any] | None = None,
    ) -> None:
        self.checkpoint_date = parse_date(checkpoint_date).isoformat()
        self.templates = tuple(sorted(
            (x if isinstance(x, SourceTrainingTemplate) else SourceTrainingTemplate.from_mapping(x)
             for x in templates),
            key=lambda x: x.template_id,
        ))
        self.policies = tuple(sorted(policies, key=lambda x: x.policy_id))
        self.max_new_formations = _bounded_nonnegative_int(max_new_formations, "max_new_formations")
        _require(self.templates, "training template universe must be nonempty")
        _require(len({x.template_id for x in self.templates}) == len(self.templates),
                 "training template IDs must be unique")
        _require(len(self.policies) == 2 and
                 {x.policy_id for x in self.policies} == {"source_minimum", "full_queue_training"},
                 "training policy universe must contain exactly source minimum and full queue training")
        _require(len({x.fraction for x in self.policies}) == 2,
                 "source minimum must differ from full queue training")
        self.template_availability_owner_fingerprint = None
        if template_availability_owner is not None:
            from .army_experience_templates import TemplateAvailabilityOwnerState
            availability = TemplateAvailabilityOwnerState.from_mapping(template_availability_owner)
            supplied = {x.template_fingerprint for x in self.templates}
            _require(supplied <= availability.fingerprint_set,
                     "training space contains a template absent from campaign availability")
            self.template_availability_owner_fingerprint = availability.fingerprint
        self.cells = tuple((template, policy) for template in self.templates for policy in self.policies)
        self.count = comb(self.max_new_formations + len(self.cells), len(self.cells))
        self.fingerprint = "trainingportfoliospace-" + _digest(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        out = {
            "schema": ORDINARY_FORCE_PORTFOLIO_SCHEMA,
            "version": ORDINARY_FORCE_PORTFOLIO_VERSION,
            "status": ORDINARY_FORCE_PORTFOLIO_STATUS,
            "boundary": ORDINARY_FORCE_PORTFOLIO_BOUNDARY,
            "checkpoint_date": self.checkpoint_date,
            "templates": [x.to_dict() for x in self.templates],
            "policies": [x.to_dict() for x in self.policies],
            "max_new_formations": self.max_new_formations,
            "cell_order": [f"{t.template_id}:{p.policy_id}" for t, p in self.cells],
            "count": self.count,
        }
        if self.template_availability_owner_fingerprint is not None:
            out["template_availability_owner_fingerprint"] = self.template_availability_owner_fingerprint
        return out

    def _action(self, vector: Sequence[int]) -> CheckpointReplanAction:
        vector = tuple(int(x) for x in vector)
        _require(len(vector) == len(self.cells), "training vector has the wrong cell count")
        _require(all(x >= 0 for x in vector) and sum(vector) <= self.max_new_formations,
                 "training vector exceeds its bounded formation count")
        orders = []
        selections = []
        for count, (template, policy) in zip(vector, self.cells):
            if count == 0:
                continue
            selections.append({
                "template_id": template.template_id,
                "template_fingerprint": template.template_fingerprint,
                "policy_id": policy.policy_id,
                "quantity": count,
            })
            order_identity = {
                "space_fingerprint": self.fingerprint,
                "checkpoint_date": self.checkpoint_date,
                "template_id": template.template_id,
                "template_fingerprint": template.template_fingerprint,
                "policy_id": policy.policy_id,
                "quantity": count,
            }
            orders.append({
                "order_id": "ordinary-force-order-" + _digest(order_identity)[:24],
                "start_date": self.checkpoint_date,
                "quantity": count,
                "manpower_per_force": float(template.manpower_per_force),
                "equipment_per_force": dict(template.equipment_per_force),
                "training_time_days": float(template.training_time_days),
                "deployment_training_fraction": float(policy.fraction),
                "priority": 0,
            })
        payload = {
            "force_training_portfolio_schema": ORDINARY_FORCE_PORTFOLIO_SCHEMA,
            "space_fingerprint": self.fingerprint,
            "count_vector": list(vector),
            "selections": selections,
            "training_orders": orders,
            "total_new_formations": sum(vector),
            "boundary": ORDINARY_FORCE_PORTFOLIO_BOUNDARY,
        }
        return CheckpointReplanAction(
            "force", "force:training-portfolio:" + _digest(payload)[:24], payload,
            "source-proven starting templates + Shared compact deployment-training define",
            ORDINARY_FORCE_PORTFOLIO_BOUNDARY,
        )

    def options(self) -> Iterator[CheckpointReplanAction]:
        emitted = 0
        for vector in iter_bounded_count_vectors(self.max_new_formations, len(self.cells)):
            emitted += 1
            yield self._action(vector)
        _require(emitted == self.count, "training portfolio enumeration count mismatch")


def _as_checkpoint_action(raw: Any) -> CheckpointReplanAction:
    if isinstance(raw, CheckpointReplanAction):
        return raw
    if isinstance(raw, CountryPolicyAxisOption):
        return CheckpointReplanAction.from_axis_option(raw)
    raise OrdinaryForcePortfolioError("factorized action space emitted an unsupported action type")


class FactorizedCheckpointPortfolioSpace:
    """Stream production x Force while retaining exact small-axis composition."""

    def __init__(
        self,
        portfolio_engine: CheckpointConditionedSuffixSearchEngine,
        universe: CheckpointConditionedActionUniverse,
        owner_state: PlayalongOwnerState,
        *,
        production_space: Any | None = None,
        force_space: Any | None = None,
        include_political_noop: bool = True,
        research_assignment_mode: str = "legacy_per_slot",
        max_nonproduction_portfolios: int = 4096,
    ) -> None:
        _require(universe.owner_state_fingerprint == owner_state.fingerprint,
                 "action universe does not belong to owner state")
        if production_space is None:
            production_space = universe.production_action_space
        _require(production_space is None or not universe.production_actions,
                 "supply either materialized production actions or a production space, not both")
        base_universe = replace(universe, production_actions=())
        self.base_portfolios = portfolio_engine.enumerate_portfolios(
            base_universe, owner_state=owner_state,
            max_portfolios=max_nonproduction_portfolios,
            include_political_noop=include_political_noop,
            research_assignment_mode=research_assignment_mode,
        )
        self.owner_state_fingerprint = owner_state.fingerprint
        self.action_universe_fingerprint = universe.fingerprint
        self.production_space = production_space
        self.force_space = force_space
        self.materialized_production_actions = tuple(universe.production_actions)
        self.production_count = (
            int(production_space.count) if production_space is not None
            else (len(universe.production_actions) or 1)
        )
        self.force_count = int(force_space.count) if force_space is not None else 1
        _require(self.production_count >= 1 and self.force_count >= 1,
                 "factorized axes must be nonempty")
        self.count = len(self.base_portfolios) * self.production_count * self.force_count
        self.descriptor = {
            "schema": ORDINARY_FORCE_PORTFOLIO_SCHEMA,
            "contract": "factorized_checkpoint_portfolio_space_v1",
            "boundary": ORDINARY_FORCE_PORTFOLIO_BOUNDARY,
            "owner_state_fingerprint": self.owner_state_fingerprint,
            "action_universe_fingerprint": self.action_universe_fingerprint,
            "nonproduction_count": len(self.base_portfolios),
            "production_count": self.production_count,
            "force_count": self.force_count,
            "total_count": self.count,
            "production_space_fingerprint": (
                None if production_space is None else str(production_space.fingerprint)
            ),
            "force_space_fingerprint": (
                None if force_space is None else str(force_space.fingerprint)
            ),
        }
        self.fingerprint = "factorizedcheckpointspace-" + _digest(self.descriptor)

    def _production_options(self) -> Iterable[CheckpointReplanAction | None]:
        if self.production_space is not None:
            for raw in self.production_space.options():
                action = _as_checkpoint_action(raw)
                _require(action.axis == "production", "production space emitted a nonproduction action")
                yield action
            return
        if self.materialized_production_actions:
            yield from self.materialized_production_actions
            return
        if self.production_count == 1:
            yield None
            return

    def _force_options(self) -> Iterable[CheckpointReplanAction | None]:
        if self.force_space is None:
            yield None
        else:
            yield from self.force_space.options()

    def iter_portfolios(self) -> Iterator[CheckpointSuffixPortfolio]:
        emitted = 0
        # Recreate streaming iterators per base row; spaces are deterministic factories,
        # never one-shot iterators.  Only one production action and one Force action are
        # live at a time.
        for base in self.base_portfolios:
            for production in self._production_options():
                for force in self._force_options():
                    emitted += 1
                    yield replace(base, production_action=production, force_action=force)
        _require(emitted == self.count, "factorized portfolio enumeration count mismatch")

    def stream_receipt(self) -> dict[str, Any]:
        digest = sha256()
        count = 0
        production_ids: set[str] = set()
        force_ids: set[str] = set()
        for row in self.iter_portfolios():
            encoded = row.portfolio_id.encode("utf-8")
            digest.update(len(encoded).to_bytes(8, "big")); digest.update(encoded)
            count += 1
            if row.production_action is not None:
                production_ids.add(row.production_action.option_id)
            if row.force_action is not None:
                force_ids.add(row.force_action.option_id)
        _require(count == self.count, "factorized stream receipt count mismatch")
        _require(len(production_ids) == self.production_count or self.production_space is None,
                 "not every declared production action was represented")
        _require(len(force_ids) == self.force_count or self.force_space is None,
                 "not every declared Force action was represented")
        return {
            **deepcopy(self.descriptor),
            "space_fingerprint": self.fingerprint,
            "portfolio_id_stream_sha256": digest.hexdigest(),
            "emitted_count": count,
            "distinct_production_actions": len(production_ids),
            "distinct_force_actions": len(force_ids),
        }


class TemplateEditFactorizedCheckpointPortfolioSpace(FactorizedCheckpointPortfolioSpace):
    """Stream production x (save/edit -> branch-specific Force portfolios).

    Template availability changes the legal training cells.  Each edit branch
    therefore owns its own complete Force space rather than using one global
    materialized Cartesian array.
    """

    def __init__(
        self,
        portfolio_engine: CheckpointConditionedSuffixSearchEngine,
        universe: CheckpointConditionedActionUniverse,
        owner_state: PlayalongOwnerState,
        *,
        template_edit_actions: Sequence[CheckpointReplanAction],
        force_space_factory: Any,
        production_space: Any | None = None,
        include_save_army_xp: bool = True,
        include_political_noop: bool = True,
        research_assignment_mode: str = "legacy_per_slot",
        max_nonproduction_portfolios: int = 4096,
    ) -> None:
        super().__init__(
            portfolio_engine, universe, owner_state,
            production_space=production_space, force_space=None,
            include_political_noop=include_political_noop,
            research_assignment_mode=research_assignment_mode,
            max_nonproduction_portfolios=max_nonproduction_portfolios,
        )
        from .army_experience_templates import apply_template_edit_to_owner_state
        edits = tuple(sorted((_as_checkpoint_action(x) for x in template_edit_actions),
                             key=lambda x: x.option_id))
        _require(all(x.axis == "template_edit" for x in edits),
                 "template edit space contains a wrong-axis action")
        _require(len({x.option_id for x in edits}) == len(edits),
                 "template edit action IDs must be unique")
        branches = []
        if include_save_army_xp:
            space = force_space_factory(owner_state, None)
            _require(space is not None and int(space.count) >= 1,
                     "save-Army-XP branch has no Force space")
            branches.append((None, owner_state, space))
        for edit in edits:
            edited = apply_template_edit_to_owner_state(owner_state, edit)
            space = force_space_factory(edited, edit)
            _require(space is not None and int(space.count) >= 1,
                     "template edit branch has no Force space")
            branches.append((edit, edited, space))
        _require(branches, "template edit factorization has no branches")
        self.template_edit_branches = tuple(branches)
        self.template_edit_count = len(branches)
        self.force_count = sum(int(x[2].count) for x in branches)
        self.count = len(self.base_portfolios) * self.production_count * self.force_count
        self.descriptor = {
            "schema": ORDINARY_FORCE_PORTFOLIO_SCHEMA,
            "contract": "template_edit_factorized_checkpoint_portfolio_space_v1",
            "boundary": (
                ORDINARY_FORCE_PORTFOLIO_BOUNDARY + "; branch-specific exact template-edit "
                "availability is applied before each complete Force subspace"
            ),
            "owner_state_fingerprint": self.owner_state_fingerprint,
            "action_universe_fingerprint": self.action_universe_fingerprint,
            "nonproduction_count": len(self.base_portfolios),
            "production_count": self.production_count,
            "template_edit_branch_count": self.template_edit_count,
            "branch_force_counts": [int(x[2].count) for x in branches],
            "branch_force_space_fingerprints": [str(x[2].fingerprint) for x in branches],
            "template_edit_action_ids": [None if x[0] is None else x[0].option_id for x in branches],
            "force_count_sum": self.force_count,
            "total_count": self.count,
            "production_space_fingerprint": (
                None if production_space is None else str(production_space.fingerprint)
            ),
        }
        self.fingerprint = "templateeditfactorizedspace-" + _digest(self.descriptor)

    def iter_portfolios(self) -> Iterator[CheckpointSuffixPortfolio]:
        emitted = 0
        for base in self.base_portfolios:
            for production in self._production_options():
                for edit, _, force_space in self.template_edit_branches:
                    for force in force_space.options():
                        emitted += 1
                        yield replace(
                            base, production_action=production,
                            template_edit_action=edit, force_action=force,
                        )
        _require(emitted == self.count,
                 "template edit factorized portfolio enumeration count mismatch")

    def stream_receipt(self) -> dict[str, Any]:
        digest = sha256()
        count = 0
        production_ids: set[str] = set()
        edit_ids: set[str] = set()
        force_ids: set[str] = set()
        for row in self.iter_portfolios():
            encoded = row.portfolio_id.encode("utf-8")
            digest.update(len(encoded).to_bytes(8, "big")); digest.update(encoded)
            count += 1
            if row.production_action is not None:
                production_ids.add(row.production_action.option_id)
            if row.template_edit_action is not None:
                edit_ids.add(row.template_edit_action.option_id)
            if row.force_action is not None:
                force_ids.add(row.force_action.option_id)
        _require(count == self.count, "template edit factorized stream count mismatch")
        return {
            **deepcopy(self.descriptor), "space_fingerprint": self.fingerprint,
            "portfolio_id_stream_sha256": digest.hexdigest(), "emitted_count": count,
            "distinct_production_actions": len(production_ids),
            "distinct_template_edit_actions": len(edit_ids),
            "distinct_force_actions": len(force_ids),
            "peak_materialized_action_count": max(
                len(self.base_portfolios), self.production_count,
                self.template_edit_count, *(int(x[2].count) for x in self.template_edit_branches)
            ),
        }


class OperationalAirFactorizedCheckpointPortfolioSpace:
    """Stream an operational-air axis over an existing factorized space.

    The air action space is generated from the same immutable root owner and is
    independent of Strategic, Research, construction, production-line allocation,
    template editing and pending land-training selections.  Applying a selected
    action reserves stock/manpower before Force advances, so later land queues see
    the exact residual resources without materializing a global Cartesian array.
    """

    def __init__(self, upstream_space: Any, operational_air_space: Any) -> None:
        _require(hasattr(upstream_space, "iter_portfolios") and int(upstream_space.count) >= 1,
                 "operational-air factorization requires a nonempty upstream space")
        _require(hasattr(operational_air_space, "options") and int(operational_air_space.count) >= 1,
                 "operational-air factorization requires a nonempty air action space")
        self.upstream_space = upstream_space
        self.operational_air_space = operational_air_space
        self.upstream_count = int(upstream_space.count)
        self.operational_air_count = int(operational_air_space.count)
        self.count = self.upstream_count * self.operational_air_count
        self.owner_state_fingerprint = str(getattr(upstream_space, "owner_state_fingerprint", ""))
        self.action_universe_fingerprint = str(getattr(upstream_space, "action_universe_fingerprint", ""))
        self.descriptor = {
            "schema": ORDINARY_FORCE_PORTFOLIO_SCHEMA,
            "contract": "operational_air_factorized_checkpoint_portfolio_space_v1",
            "boundary": (
                "EXACT complete labelled-axis streaming of every declared upstream portfolio and "
                "operational-air action; BOUNDED source-proven formation sizes/bases/models; selected "
                "formation reserves exact stock/manpower before Force advances; no global Cartesian "
                "materialization, symmetry quotient, partial dominance, weighted score, model switch, "
                "automatic reinforcement, pilot-exercise prediction, mission efficiency or combat"
            ),
            "owner_state_fingerprint": self.owner_state_fingerprint,
            "action_universe_fingerprint": self.action_universe_fingerprint,
            "upstream_space_fingerprint": str(upstream_space.fingerprint),
            "upstream_count": self.upstream_count,
            "operational_air_space_fingerprint": str(operational_air_space.fingerprint),
            "operational_air_count": self.operational_air_count,
            "total_count": self.count,
        }
        self.fingerprint = "operationalairfactorizedspace-" + _digest(self.descriptor)

    def iter_portfolios(self) -> Iterator[CheckpointSuffixPortfolio]:
        emitted = 0
        for upstream in self.upstream_space.iter_portfolios():
            for action in self.operational_air_space.options():
                emitted += 1
                yield replace(upstream, operational_air_action=action)
        _require(emitted == self.count,
                 "operational-air factorized portfolio enumeration count mismatch")

    def stream_receipt(self) -> dict[str, Any]:
        digest = sha256()
        count = 0
        air_ids: set[str] = set()
        for row in self.iter_portfolios():
            encoded = row.portfolio_id.encode("utf-8")
            digest.update(len(encoded).to_bytes(8, "big")); digest.update(encoded)
            count += 1
            if row.operational_air_action is not None:
                air_ids.add(row.operational_air_action.option_id)
        _require(count == self.count, "operational-air factorized stream count mismatch")
        _require(len(air_ids) + int(bool(getattr(self.operational_air_space, "include_noop", False)))
                 == self.operational_air_count,
                 "not every declared operational-air action was represented")
        return {
            **deepcopy(self.descriptor), "space_fingerprint": self.fingerprint,
            "portfolio_id_stream_sha256": digest.hexdigest(), "emitted_count": count,
            "distinct_operational_air_actions": len(air_ids),
            "peak_materialized_action_count": max(
                self.operational_air_count,
                int(getattr(self.upstream_space, "production_count", 1)),
                int(getattr(self.upstream_space, "force_count", 1)),
            ),
        }


class ExplicitActionSpace:
    """Small deterministic adapter used for reduced Cartesian equivalence tests."""

    def __init__(self, actions: Sequence[Any], *, axis: str) -> None:
        self._actions = tuple(sorted((_as_checkpoint_action(x) for x in actions), key=lambda x: x.option_id))
        _require(self._actions and all(x.axis == axis for x in self._actions),
                 f"explicit {axis} action space is empty or contains a wrong-axis action")
        self.count = len(self._actions)
        self.fingerprint = f"explicit{axis}space-" + _digest([x.to_dict() for x in self._actions])

    def options(self) -> Iterator[CheckpointReplanAction]:
        yield from self._actions


__all__ = [
    "ORDINARY_FORCE_PORTFOLIO_SCHEMA", "ORDINARY_FORCE_PORTFOLIO_VERSION",
    "ORDINARY_FORCE_PORTFOLIO_STATUS", "ORDINARY_FORCE_PORTFOLIO_BOUNDARY",
    "OrdinaryForcePortfolioError", "iter_bounded_count_vectors",
    "SourceTrainingTemplate", "DeploymentTrainingPolicy", "ExactTrainingPortfolioSpace",
    "FactorizedCheckpointPortfolioSpace", "TemplateEditFactorizedCheckpointPortfolioSpace",
    "OperationalAirFactorizedCheckpointPortfolioSpace",
    "ExplicitActionSpace",
]
