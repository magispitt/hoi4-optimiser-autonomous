

# FactionState v0.2 Research-Sharing Coupling

Target: Hearts of Iron IV 1.19.2. Version: `0.2.0`.

## Ownership and data flow

`StartingRelationshipSnapshot` proves CAN's group eligibility. Shared's `TechnologySharingFormulaProvenance` owns source parsing for the group's per-country value, optional category restriction, and `MAX_TECH_SHARING_BONUS`. Shared's `TechnologyCatalogProvenance` binds the catalog's exact parsed records and Research constants to the compiled source-set and game version. Faction composition validates that owner-provided identity, then counts only explicit group members in the supplied FactionState that already hold the selected technology. Shared Research Timeline remains the sole owner of task legality, daily progress, saved days, ahead-of-time effects, and continuation arithmetic.

Provider completeness is fail-closed. The scan is holder-first: a member that does not hold the selected technology is a proven non-provider for that technology even if no sharing-membership row exists. A member that does hold the technology is a potential provider; if explicit membership in the relevant technology-sharing group is absent, that absence is UNKNOWN rather than proven nonmembership and the evaluation fails closed. `PROVEN_ZERO` therefore means every actual technology holder in the supplied faction has been accounted for.

The v0.2 transition is pure:

`v0.1 FactionState + relationship snapshot + formula + technology identity -> no-sharing and sharing Shared Research results -> immutable FactionResearchSharingState`

It does not add a permanent national modifier or mutate a member continuation. Reapplying it to identical inputs produces identical output and cannot stack the bonus.

## Frozen ENG/CAN proof

At the exact 1936-01-01 starting state, ENG has `electronic_mechanical_engineering`; CAN does not. The technology is a 1936 `electronics` technology with no prerequisite. `commonwealth_research` has no category restriction. ENG is the one explicit group member already holding the technology, while CAN cannot enter that count because it is proven not to hold it.

The source calculation is `min(1 × 0.1, 0.5) = 0.1`. Faction hands `0.1` to a newly started Shared `ResearchTask.research_speed_factor_addition`. Over the single source-proven day, the no-sharing counterfactual reaches `1.0` progress and the sharing result reaches `1.1`.

Hardened frozen v0.2 fingerprint: `factionstatev02-44185ad7a16dfe7f57a302e3`. The historical pre-catalog-binding fingerprint was `factionstatev02-e8b821a22385d5bb27722d26`.

## Deliberate boundary

`FactionResearchSharingState` is a resumable coupling-proof overlay over an unchanged v0.1 FactionState. It carries the recipient's exact resulting Research continuation, selected technology record, and catalog provenance, but does not claim that Macro, Force, events, diplomacy, or the general faction chronology advanced. Only one task-start day equal to the Starting Relationship effective date is supported. A longer interval, an active recipient task, dynamic relationship state, unbound or mismatched production catalog, or general FactionState transition fails closed. Explicit synthetic catalogs are permitted only through a named test-fixture contract and coupling opt-in.

