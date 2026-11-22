# Starting Relationship Provenance v0.1

Owner: Shared Context. Target: Hearts of Iron IV 1.19.2.

## API

`StartingRelationshipCompiler(source, compact).compile(...)` returns an immutable `StartingRelationshipSnapshot`. Callers supply the country tags, effective date, enabled DLCs, and the technology-sharing group definitions needed by the acceptance. Country tags are canonicalized and sorted, so input member order does not affect exact identity.

The snapshot contains only:

- typed starting faction membership and source-relevant leader identity;
- typed subject/overlord autonomy assignment;
- autonomy definitions needed by the represented assignment/condition;
- explicit starting technology-sharing-group membership;
- the requested group's supported eligibility conditions;
- game version, effective date, enabled DLC set, common/context hashes, a relationship-source hash, schema/version, and exact source references.

`technology_sharing_eligibility(country_tag, group_id)` returns a proof only when explicit membership and every represented condition are proven. Absence of membership, faction evidence, autonomy evidence, or a required peer is unknown and raises `StartingRelationshipError`.

`technology_sharing_formula(group_id)` is the source-owned v0.2 companion API. It returns typed provenance for `research_sharing_per_country_bonus`, optional source categories, and `NTechnology.MAX_TECH_SHARING_BONUS`, including exact file/line references and a formula fingerprint. It does not count faction members or run Research arithmetic.

## Exact identity and resumption

`StartingRelationshipSnapshot.fingerprint` hashes its complete canonical JSON payload excluding the fingerprint field itself. `to_dict()` / `from_dict()` preserve all source references and hashes exactly and reject a supplied fingerprint mismatch. The frozen ENG/CAN source result is `startingrelationships-62c7ce2f7f70de60ada381de`.

## Deliberate boundary

v0.1 accepts only the 1936-01-01 source baseline and DLC-only conditional branches for consequential starting relationship effects. It does not simulate dated or dynamic faction, subject, autonomy, diplomacy, or technology-group changes. It proves eligibility but does not calculate or apply research-sharing arithmetic. Unsupported consequential conditions fail closed.
