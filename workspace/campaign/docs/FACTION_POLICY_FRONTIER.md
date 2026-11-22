

# FactionPolicyFrontier v0.3

Status: `EXACT_ONE_BOUNDARY_TWO_COUNTRY_RESEARCH_POLICY_FRONTIER`.

## Boundary

v0.3 searches only the source-proven 1 January 1936 research-start boundary for exactly two countries. It evaluates one Research day through Shared Research Timeline. Its candidates are immutable evaluation overlays over the unchanged v0.1 `FactionState`; they are not post-transition FactionStates and do not claim that Macro, Force, events, diplomacy, or a general faction chronology advanced.

## Source-generated universe

The generator inspects Shared's source-bound `TechnologyCatalog`. It considers the existing generic industry/electronics source records, requires a free slot 0, source prerequisites, and a start year no later than the boundary year. No caller supplies technology IDs or a complete policy list.

For the sharing recipient it selects the first canonical legal option with a proven empty provider set and the first with a proven positive provider set. For the other member it selects the first two canonical legal local choices. v0.3 requires exactly two options per member and enumerates the complete four-policy Cartesian product.

Provider classification delegates to `FactionResearchSharingTransition.evaluate_provider_bonus()`. `PROVEN_ZERO` is returned only after relationship, membership, formula, catalog, member, chronology, and technology legality provenance all validate. Missing provenance remains an error. The frozen v0.2 positive-only transition continues to use the same primitive and retains its existing identity.

## Serialized integrity hardening

Candidate/frontier deserialization does not trust nested claimed fingerprints. Every embedded Shared Research timeline fingerprint is recomputed from its contents. Candidates are then cross-bound to the containing universe's exact option tuple and base-faction / relationship / formula / catalog provenance. Selected technologies, task speed additions, source-state counterfactual pairing, one-day progress metrics, sharing provider classification, selected-result fingerprint and causal progress delta are all re-derived from the embedded Research results. A frontier must contain exactly one candidate for each of the four declared universe rows. Adversarial regressions cover mutated Research contents with an unchanged claimed fingerprint, rehashed false metrics, rehashed transplanted provenance, and a rehashed counterfactual with a stale causal delta.

These checks do not change evaluation semantics or identity. The frozen source-backed v0.3 frontier remains `factionpolicyfrontier-e69e473cec33fad9b417e2c6`.

## Exact search and resumption

Production enumeration uses its own recursive Cartesian traversal. The acceptance independently enumerates the same axes with `itertools.product`; their ordered option tuples and SHA256 identity must match. Every policy is evaluated exactly once. Shared Research produces each member result and CAN's no-sharing counterfactual.

Pareto comparison uses two independent maximization metrics: exact CAN and ENG one-day Research progress. There is no weighted faction score, pruning, symmetry merge, or factorization. Tied candidates remain distinct by member option identity. A checkpoint contains an exact evaluated prefix and resumes only the remaining enumeration rows; this is search resumability, not campaign chronology resumption.

Frozen source-backed ENG/CAN identities:

- Universe: `factionpolicyuniverse-6ddbe3d705b9695b7bfa3f49`
- Halfway checkpoint: `factionpolicycheckpoint-a00371399ff356e8af9dbdc5`
- Frontier: `factionpolicyfrontier-e69e473cec33fad9b417e2c6`

Factorized faction search and every additional cross-member mechanic remain outside v0.3.

