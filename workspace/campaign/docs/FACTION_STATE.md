

# FactionState v0.1 API and schema

FactionState v0.2 does not alter this representation or its equivalence contract. The first coupling is an immutable `FactionResearchSharingState` overlay that binds an unchanged v0.1 base state and an exact Shared Research result. See `FACTION_RESEARCH_SHARING.md`.

`FactionState` is an immutable composition envelope for two or more already-complete
`CountryPolicyCandidate.continuation_state` payloads. It does not run transitions,
evaluate policies, move resources, share research, trade equipment, coordinate forces,
or reinterpret any member-owned mechanic.

## Public construction API

1. Convert an exact country result with
   `FactionMemberContinuation.from_country_policy(frontier, candidate)`.
2. Compose two or more distinct members with
   `FactionState.compose(faction_id=..., scenario_id=..., members=...)`.
3. Serialize with `to_dict()` and resume with `FactionState.from_dict(...)`.

Members are sorted by three-letter country tag. Input order therefore cannot affect the
canonical payload or fingerprint. Each member stores its original continuation as
canonical JSON internally and returns a fresh decoded value when accessed, so neither
composition nor serialization can mutate the country continuation.

## Required compatibility

Every member must have the same `next_date`, scenario start/end, scenario seed, game
version, common source-set hash, and Shared context source hash. The continuation must
retain the existing CountryPolicy v0.1 country/event, Research, Macro, Force,
construction, commander/OOB, marker and option-identity fields. Internal Research and
Force `next_date` anchors must equal the country anchor; Macro `as_of_date` must be the
preceding date.

FactionState v0.1 supports only this shared payload:

```json
{
  "semantics": "NO_CROSS_MEMBER_MECHANICS_V0_1",
  "facts": {}
}
```

Any other shared semantic or nonempty shared fact fails closed.
Passing `None` to `compose()` selects this default payload. An explicit `{}` is invalid,
and serialized input must contain the complete `shared_state` object.

## Exact identity

Each member has two identities:

- `continuation_fingerprint` covers the complete serialized continuation payload;
- `future_state_fingerprint` consumes CountryPolicy's owned future-state contract, which
  covers the same payload after removing only top-level `policy_option_ids` and
  `source_event_state.country_event_audit`.

Those two removed fields are explicit path/audit history, not future mechanics.
Everything else remains in the exact projection. Faction identity contains the canonical
member-tag mapping and each future-state fingerprint, common chronology/provenance,
scenario/RNG provenance, faction identity, and the empty shared-state fingerprint.
There is no tolerance merge, path-count term, power score, pruning rule, or state-symmetry
assumption.

The full member continuations and origin frontier/candidate fingerprints remain in the
serialized review/resume payload, but origin history is not an equivalence term.
Those origin fingerprints and the common game/source hashes are required provenance;
missing values are never replaced by current trusted constants. Both immutable types
validate these invariants on every construction path, including direct dataclass
construction and `dataclasses.replace()`.

## Deliberate v0.1 boundary

There is no `FactionPolicyFrontier`, faction search, state transition, shared research,
trade, lend-lease, military coordination, or other cross-member mechanic. Adding any
such semantic requires a later schema/version and an explicit owning component.

