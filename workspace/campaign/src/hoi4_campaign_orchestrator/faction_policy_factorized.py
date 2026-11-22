

from __future__ import annotations

"""FactionPolicy factorized search v0.4.

v0.4 deliberately changes *execution*, not faction semantics.  It consumes the exact
v0.3 FactionPolicy universe and produces the exact same v0.3 candidate/frontier objects.
The new proof is that expensive member-local Research evaluations can be memoized behind
complete exact dependency payloads while every joint policy is still composed and the
final complete candidate/frontier set remains byte-for-byte identical to the full
Cartesian reference search.

This boundary is intentionally reusable: the underlying ``exact_factorization`` executor
is domain-neutral and can later cache exact single-country response fragments as long as
the country search supplies complete dependency payloads.
"""

from dataclasses import dataclass
from hashlib import sha256
from typing import Any, Mapping
import json

from hoi4_shared_context import TimelineRequest

from .exact_factorization import (
    ExactFactorizationAudit,
    ExactFactorizationAxis,
    ExactFactorizationError,
    ExactFactorizedProductExecutor,
    ExactFragmentRequest,
)
from .faction_policy import (
    ExactFactionPolicySearchEngine,
    FactionPolicyCandidate,
    FactionPolicyError,
    FactionPolicyFrontier,
    FactionPolicyRequest,
    FactionPolicyUniverse,
)
from .faction_research_sharing import FactionResearchSharingEvaluation
from .faction_state import FactionState
from .model import canonical_json, parse_date


FACTION_POLICY_FACTORIZATION_SCHEMA = "hoi4_campaign_orchestrator.faction_policy_factorization"
FACTION_POLICY_FACTORIZATION_VERSION = "0.4.0"
FACTION_POLICY_FACTORIZATION_STATUS = "EXACT_FACTORIZED_SEARCH_PROVED_EQUAL_TO_FULL_CARTESIAN"
FACTION_POLICY_FACTORIZATION_BOUNDARY = (
    "COMPUTATIONAL_FACTORIZATION_ONLY_V03_POLICY_SEMANTICS_AND_FRONTIER_IDENTITY_UNCHANGED"
)


class FactionPolicyFactorizationError(FactionPolicyError):
    pass


def _hash(prefix: str, value: Any) -> str:
    return f"{prefix}-" + sha256(canonical_json(value).encode()).hexdigest()[:24]


@dataclass(frozen=True, slots=True)
class _MemberResearchFragment:
    member_tag: str
    option_id: str
    research_result_json: str
    metric_key: str
    metric_value: float
    sharing_evaluation_json: str | None = None

    @property
    def research_result(self) -> dict[str, Any]:
        return json.loads(self.research_result_json)

    @property
    def sharing_evaluation(self) -> dict[str, Any] | None:
        return None if self.sharing_evaluation_json is None else json.loads(self.sharing_evaluation_json)


@dataclass(frozen=True, slots=True)
class FactionPolicyFactorizationProof:
    universe_fingerprint: str
    reference_frontier_fingerprint: str
    factorized_frontier_fingerprint: str
    reference_candidate_fingerprints: tuple[str, ...]
    factorized_candidate_fingerprints: tuple[str, ...]
    reference_frontier_policy_ids: tuple[str, ...]
    factorized_frontier_policy_ids: tuple[str, ...]
    exact_factorization_audit: ExactFactorizationAudit
    reference_research_simulation_count: int
    factorized_research_simulation_count: int
    reference_sharing_evaluation_count: int
    factorized_sharing_evaluation_count: int
    serialized_frontier_sha256: str
    schema: str = FACTION_POLICY_FACTORIZATION_SCHEMA
    version: str = FACTION_POLICY_FACTORIZATION_VERSION
    status: str = FACTION_POLICY_FACTORIZATION_STATUS

    def __post_init__(self) -> None:
        if (self.schema, self.version, self.status) != (
            FACTION_POLICY_FACTORIZATION_SCHEMA,
            FACTION_POLICY_FACTORIZATION_VERSION,
            FACTION_POLICY_FACTORIZATION_STATUS,
        ):
            raise FactionPolicyFactorizationError("unsupported faction factorization proof schema/version/status")
        if not self.universe_fingerprint:
            raise FactionPolicyFactorizationError("faction factorization proof lacks universe provenance")
        if self.reference_frontier_fingerprint != self.factorized_frontier_fingerprint:
            raise FactionPolicyFactorizationError("factorized faction frontier fingerprint differs from full Cartesian reference")
        if self.reference_candidate_fingerprints != self.factorized_candidate_fingerprints:
            raise FactionPolicyFactorizationError("factorized candidate identities differ from full Cartesian reference")
        if self.reference_frontier_policy_ids != self.factorized_frontier_policy_ids:
            raise FactionPolicyFactorizationError("factorized Pareto frontier differs from full Cartesian reference")
        if self.reference_candidate_fingerprints != tuple(sorted(self.reference_candidate_fingerprints)):
            raise FactionPolicyFactorizationError("faction factorization candidate fingerprints must be canonical")
        if self.reference_frontier_policy_ids != tuple(sorted(self.reference_frontier_policy_ids)):
            raise FactionPolicyFactorizationError("faction factorization frontier policy IDs must be canonical")
        counts = (
            self.reference_research_simulation_count,
            self.factorized_research_simulation_count,
            self.reference_sharing_evaluation_count,
            self.factorized_sharing_evaluation_count,
        )
        if any(isinstance(value, bool) or not isinstance(value, int) or value <= 0 for value in counts):
            raise FactionPolicyFactorizationError("faction factorization evaluation counts must be positive integers")
        if self.factorized_research_simulation_count >= self.reference_research_simulation_count:
            raise FactionPolicyFactorizationError("factorized faction search did not reduce Research evaluations")
        if self.factorized_sharing_evaluation_count >= self.reference_sharing_evaluation_count:
            raise FactionPolicyFactorizationError("factorized faction search did not reduce sharing evaluations")
        if len(self.serialized_frontier_sha256) != 64:
            raise FactionPolicyFactorizationError("faction factorization serialized frontier digest is malformed")

    @property
    def research_simulation_reduction_fraction(self) -> float:
        return 1.0 - self.factorized_research_simulation_count / self.reference_research_simulation_count

    @property
    def sharing_evaluation_reduction_fraction(self) -> float:
        return 1.0 - self.factorized_sharing_evaluation_count / self.reference_sharing_evaluation_count

    def identity_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "version": self.version,
            "status": self.status,
            "boundary": FACTION_POLICY_FACTORIZATION_BOUNDARY,
            "universe_fingerprint": self.universe_fingerprint,
            "reference_frontier_fingerprint": self.reference_frontier_fingerprint,
            "factorized_frontier_fingerprint": self.factorized_frontier_fingerprint,
            "reference_candidate_fingerprints": list(self.reference_candidate_fingerprints),
            "factorized_candidate_fingerprints": list(self.factorized_candidate_fingerprints),
            "reference_frontier_policy_ids": list(self.reference_frontier_policy_ids),
            "factorized_frontier_policy_ids": list(self.factorized_frontier_policy_ids),
            "exact_factorization_audit_fingerprint": self.exact_factorization_audit.fingerprint,
            "reference_research_simulation_count": self.reference_research_simulation_count,
            "factorized_research_simulation_count": self.factorized_research_simulation_count,
            "reference_sharing_evaluation_count": self.reference_sharing_evaluation_count,
            "factorized_sharing_evaluation_count": self.factorized_sharing_evaluation_count,
            "serialized_frontier_sha256": self.serialized_frontier_sha256,
        }

    @property
    def fingerprint(self) -> str:
        return _hash("factionpolicyfactorization", self.identity_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.identity_dict(),
            "exact_factorization_audit": self.exact_factorization_audit.to_dict(),
            "research_simulation_reduction_fraction": self.research_simulation_reduction_fraction,
            "sharing_evaluation_reduction_fraction": self.sharing_evaluation_reduction_fraction,
            "fingerprint": self.fingerprint,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "FactionPolicyFactorizationProof":
        try:
            audit = ExactFactorizationAudit.from_dict(raw["exact_factorization_audit"])
            out = cls(
                str(raw["universe_fingerprint"]),
                str(raw["reference_frontier_fingerprint"]),
                str(raw["factorized_frontier_fingerprint"]),
                tuple(map(str, raw["reference_candidate_fingerprints"])),
                tuple(map(str, raw["factorized_candidate_fingerprints"])),
                tuple(map(str, raw["reference_frontier_policy_ids"])),
                tuple(map(str, raw["factorized_frontier_policy_ids"])),
                audit,
                int(raw["reference_research_simulation_count"]),
                int(raw["factorized_research_simulation_count"]),
                int(raw["reference_sharing_evaluation_count"]),
                int(raw["factorized_sharing_evaluation_count"]),
                str(raw["serialized_frontier_sha256"]),
                str(raw["schema"]), str(raw["version"]), str(raw["status"]),
            )
        except ExactFactorizationError as exc:
            raise FactionPolicyFactorizationError(str(exc)) from exc
        except (KeyError, TypeError, ValueError) as exc:
            raise FactionPolicyFactorizationError("malformed faction factorization proof") from exc
        for key, value in out.identity_dict().items():
            if raw.get(key) != value:
                raise FactionPolicyFactorizationError(f"faction factorization proof identity mismatch: {key}")
        if raw.get("fingerprint") not in {None, out.fingerprint}:
            raise FactionPolicyFactorizationError("faction factorization proof fingerprint mismatch")
        return out


@dataclass(frozen=True, slots=True)
class FactorizedFactionPolicyResult:
    frontier: FactionPolicyFrontier
    proof: FactionPolicyFactorizationProof

    def __post_init__(self) -> None:
        if self.frontier.universe.fingerprint != self.proof.universe_fingerprint:
            raise FactionPolicyFactorizationError("factorized result frontier/proof universe mismatch")
        if self.frontier.fingerprint != self.proof.factorized_frontier_fingerprint:
            raise FactionPolicyFactorizationError("factorized result frontier/proof identity mismatch")

    @property
    def fingerprint(self) -> str:
        return _hash("factorizedfactionpolicyresult", {
            "frontier_fingerprint": self.frontier.fingerprint,
            "proof_fingerprint": self.proof.fingerprint,
        })

    def to_dict(self) -> dict[str, Any]:
        return {
            "frontier": self.frontier.to_dict(),
            "proof": self.proof.to_dict(),
            "fingerprint": self.fingerprint,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "FactorizedFactionPolicyResult":
        try:
            out = cls(
                FactionPolicyFrontier.from_dict(raw["frontier"]),
                FactionPolicyFactorizationProof.from_dict(raw["proof"]),
            )
        except FactionPolicyError:
            raise
        except (KeyError, TypeError, ValueError) as exc:
            raise FactionPolicyFactorizationError("malformed factorized faction-policy result") from exc
        if raw.get("fingerprint") != out.fingerprint:
            raise FactionPolicyFactorizationError("factorized faction-policy result fingerprint mismatch")
        return out


class ExactFactorizedFactionPolicySearchEngine:
    """Exact v0.4 execution proof over the unchanged v0.3 faction-policy semantics."""

    def __init__(self, reference_engine: ExactFactionPolicySearchEngine):
        if not isinstance(reference_engine, ExactFactionPolicySearchEngine):
            raise FactionPolicyFactorizationError("v0.4 requires an ExactFactionPolicySearchEngine reference owner")
        self.reference = reference_engine
        self.research_oracle = reference_engine.research_oracle
        self.sharing = reference_engine.sharing

    @staticmethod
    def _axes(universe: FactionPolicyUniverse) -> tuple[ExactFactorizationAxis, ...]:
        return tuple(
            ExactFactorizationAxis(tag, tuple(row.option_id for row in options))
            for tag, options in universe.axes
        )

    def _factorized_frontier(
        self,
        universe: FactionPolicyUniverse,
        *,
        base_faction: FactionState,
        relationship_snapshot,
        formula,
    ) -> tuple[FactionPolicyFrontier, ExactFactorizationAudit, int, int]:
        if (
            universe.base_faction_fingerprint != base_faction.fingerprint
            or universe.relationship_fingerprint != relationship_snapshot.fingerprint
            or universe.formula_fingerprint != formula.fingerprint
            or universe.catalog_fingerprint != self.research_oracle.catalog.provenance.fingerprint
        ):
            raise FactionPolicyFactorizationError("factorized evaluation provenance differs from generated universe")

        members = {row.country_tag: row for row in base_faction.members}
        option_map = {tag: {row.option_id: row for row in rows} for tag, rows in universe.axes}
        recipient = universe.request.sharing_recipient_tag
        if recipient not in option_map:
            raise FactionPolicyFactorizationError("factorized universe lacks sharing recipient axis")

        # Coupling is evaluated once per distinct recipient option.  This is safe at the
        # v0.3 boundary because provider eligibility depends on *starting holdings* in the
        # immutable base FactionState, not on simultaneous same-day selected research.
        sharing_by_option: dict[str, FactionResearchSharingEvaluation] = {}
        sharing_evaluation_count = 0
        for option in option_map[recipient].values():
            try:
                evaluation = self.reference._sharing_evaluation(
                    base_faction=base_faction,
                    relationship_snapshot=relationship_snapshot,
                    formula=formula,
                    recipient_tag=recipient,
                    technology_id=option.technology_id,
                )
            except FactionPolicyError as exc:
                raise FactionPolicyFactorizationError(str(exc)) from exc
            sharing_evaluation_count += 1
            if evaluation.provider_state != option.sharing_classification:
                raise FactionPolicyFactorizationError("recipient sharing classification changed after universe generation")
            sharing_by_option[option.option_id] = evaluation

        research_simulation_count = 0

        def request_fragment(axis_id: str, selected: Mapping[str, str]) -> ExactFragmentRequest:
            option = option_map[axis_id][selected[axis_id]]
            member = members[axis_id]
            payload: dict[str, Any] = {
                "fragment_kind": "FACTION_POLICY_V04_MEMBER_RESEARCH",
                "universe_fingerprint": universe.fingerprint,
                "member_tag": axis_id,
                "member_future_state_fingerprint": member.future_state_fingerprint,
                "option": option.to_dict(),
                "boundary_date": universe.request.boundary_date,
                "catalog_fingerprint": universe.catalog_fingerprint,
            }
            if axis_id == recipient:
                payload["coupling_interface"] = sharing_by_option[option.option_id].to_dict()
            else:
                payload["coupling_interface"] = {"semantics": "MEMBER_LOCAL_NO_CROSS_MEMBER_INPUT"}
            return ExactFragmentRequest.from_payload(axis_id, payload)

        def evaluate_fragment(request: ExactFragmentRequest) -> _MemberResearchFragment:
            nonlocal research_simulation_count
            payload = request.dependency_payload
            tag = str(payload["member_tag"])
            option_raw = payload["option"]
            option_id = str(option_raw["option_id"])
            option = option_map[tag].get(option_id)
            if option is None or option.to_dict() != option_raw:
                raise FactionPolicyFactorizationError("factorized fragment option is not bound to its universe")
            member = members[tag]
            if payload.get("member_future_state_fingerprint") != member.future_state_fingerprint:
                raise FactionPolicyFactorizationError("factorized fragment member continuation provenance changed")
            country = member.continuation_state["country_state"]
            continuation = member.continuation_state.get("research_continuation") or {}
            sharing_payload = None
            addition = 0.0
            if tag == recipient:
                evaluation = sharing_by_option[option_id]
                if payload.get("coupling_interface") != evaluation.to_dict():
                    raise FactionPolicyFactorizationError("factorized recipient fragment coupling interface changed")
                addition = evaluation.applied_bonus
            task = option.task_payload(universe.request.boundary_date, addition)
            selected_result = self.research_oracle.simulate_dynamic(
                ((parse_date(universe.request.boundary_date), country),),
                TimelineRequest.from_dict({"end_date": universe.request.boundary_date, "tasks": [task]}),
                continuation,
            )
            research_simulation_count += 1
            active = selected_result["continuation_state"]["active_tasks"][str(option.slot)]
            if active["technology_id"] != option.technology_id:
                raise FactionPolicyFactorizationError("factorized Shared Research result does not match selected option")
            metric_key = f"{tag}_one_day_progress"
            metric_value = float(active["progress"])

            if tag == recipient:
                evaluation = sharing_by_option[option_id]
                no_sharing_task = option.task_payload(universe.request.boundary_date, 0.0)
                no_sharing_result = self.research_oracle.simulate_dynamic(
                    ((parse_date(universe.request.boundary_date), country),),
                    TimelineRequest.from_dict({"end_date": universe.request.boundary_date, "tasks": [no_sharing_task]}),
                    continuation,
                )
                research_simulation_count += 1
                no_active = no_sharing_result["continuation_state"]["active_tasks"][str(option.slot)]
                sharing_payload = evaluation.to_dict()
                sharing_payload.update({
                    "no_sharing_result": no_sharing_result,
                    "selected_result_fingerprint": selected_result["fingerprint"],
                    "causal_progress_delta": metric_value - float(no_active["progress"]),
                })

            return _MemberResearchFragment(
                tag,
                option_id,
                canonical_json(selected_result),
                metric_key,
                metric_value,
                None if sharing_payload is None else canonical_json(sharing_payload),
            )

        def compose(
            option_ids: tuple[tuple[str, str], ...],
            fragments: Mapping[str, _MemberResearchFragment],
        ) -> FactionPolicyCandidate:
            member_results = []
            metrics = []
            sharing_json = None
            for tag, option_id in option_ids:
                fragment = fragments[tag]
                if fragment.member_tag != tag or fragment.option_id != option_id:
                    raise FactionPolicyFactorizationError("factorized fragment composition selected the wrong member option")
                member_results.append((tag, fragment.research_result_json))
                metrics.append((fragment.metric_key, fragment.metric_value))
                if tag == recipient:
                    sharing_json = fragment.sharing_evaluation_json
            if sharing_json is None:
                raise FactionPolicyFactorizationError("factorized composition lacks recipient sharing evaluation")
            candidate = FactionPolicyCandidate(
                option_ids,
                tuple(sorted(metrics)),
                tuple((tag, members[tag].future_state_fingerprint) for tag in sorted(members)),
                tuple(member_results),
                sharing_json,
                base_faction.fingerprint,
                relationship_snapshot.fingerprint,
                formula.fingerprint,
                self.research_oracle.catalog.provenance.fingerprint,
            )
            candidate.validate_against_universe(universe)
            return candidate

        executor: ExactFactorizedProductExecutor[_MemberResearchFragment, FactionPolicyCandidate] = (
            ExactFactorizedProductExecutor()
        )
        try:
            factorized = executor.run(
                self._axes(universe),
                request_fragment=request_fragment,
                evaluate_fragment=evaluate_fragment,
                compose=compose,
            )
        except ExactFactorizationError as exc:
            raise FactionPolicyFactorizationError(str(exc)) from exc
        frontier = self.reference._frontier(universe, factorized.outputs)
        return frontier, factorized.audit, research_simulation_count, sharing_evaluation_count

    def search(
        self,
        request: FactionPolicyRequest,
        *,
        base_faction: FactionState,
        relationship_snapshot,
        formula,
    ) -> FactionPolicyFrontier:
        universe = self.reference.generate_universe(
            request,
            base_faction=base_faction,
            relationship_snapshot=relationship_snapshot,
            formula=formula,
        )
        frontier, _, _, _ = self._factorized_frontier(
            universe,
            base_faction=base_faction,
            relationship_snapshot=relationship_snapshot,
            formula=formula,
        )
        return frontier

    def prove(
        self,
        request: FactionPolicyRequest,
        *,
        base_faction: FactionState,
        relationship_snapshot,
        formula,
    ) -> FactorizedFactionPolicyResult:
        reference = self.reference.search(
            request,
            base_faction=base_faction,
            relationship_snapshot=relationship_snapshot,
            formula=formula,
        )
        factorized, audit, research_count, sharing_count = self._factorized_frontier(
            reference.universe,
            base_faction=base_faction,
            relationship_snapshot=relationship_snapshot,
            formula=formula,
        )
        if canonical_json(reference.to_dict()) != canonical_json(factorized.to_dict()):
            raise FactionPolicyFactorizationError(
                "factorized serialized frontier differs from full Cartesian reference"
            )
        reference_candidates = tuple(sorted(row.fingerprint for row in reference.candidates))
        factorized_candidates = tuple(sorted(row.fingerprint for row in factorized.candidates))
        reference_frontier_ids = tuple(sorted(row.policy_id for row in reference.frontier))
        factorized_frontier_ids = tuple(sorted(row.policy_id for row in factorized.frontier))
        # v0.3 reference semantics perform one sharing proof and one recipient
        # counterfactual for every joint candidate, plus one selected Research run per
        # member.  These counts are part of the declared reference algorithm, not a
        # benchmark estimate.
        member_count = len(reference.universe.axes)
        policy_count = len(reference.universe.production_option_tuples)
        reference_research_count = policy_count * (member_count + 1)
        reference_sharing_count = policy_count
        serialized_digest = sha256(canonical_json(reference.to_dict()).encode()).hexdigest()
        proof = FactionPolicyFactorizationProof(
            reference.universe.fingerprint,
            reference.fingerprint,
            factorized.fingerprint,
            reference_candidates,
            factorized_candidates,
            reference_frontier_ids,
            factorized_frontier_ids,
            audit,
            reference_research_count,
            research_count,
            reference_sharing_count,
            sharing_count,
            serialized_digest,
        )
        return FactorizedFactionPolicyResult(factorized, proof)

