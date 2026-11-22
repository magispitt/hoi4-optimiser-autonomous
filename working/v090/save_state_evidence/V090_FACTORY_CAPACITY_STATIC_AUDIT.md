# v0.90 Factory-Capacity Static Exhaustion

Status: **UNRESOLVED / FAIL-CLOSED**. No factory reassignment should be enabled from this evidence.

## Observed reconciliation

| Surface | MIL | CIV | Dockyard |
|---|---:|---:|---:|
| Raw healthy owned-state levels | 38 | 43 | 22 |
| Source-weighted owned-state value | 37.161399 | 37.129794 | — |
| GUI Owned | 37 | 38 | — |
| GUI Subject Relations | 8 | 10 | — |
| GUI From Trade | — | 9 | — |
| GUI total/in use | 50 | 62 | 22 total / 20 in use |
| Serialized assigned production/construction at midnight | 50 | 42 | 20 |
| Residual after visible GUI source categories | **+5** | **+5** | 0 source contradiction |

The raw state-building counts are not the same concept as runtime usable capacity. Non-core/compliance weighting plausibly explains why 38 raw MIL maps near GUI Owned 37, but it does not create the five missing usable MIL. The same distinction applies to CIV.

## Static exclusions and surviving hypotheses

The audited save has zero damaged MIL/CIV/dockyards and zero controlled-but-not-owned healthy factories. The observed country-level building field contains no off-map arms-factory capacity. UK source does contain `add_offsite_building` MIL rewards in `uk_balkan_strategy` and `uk_china_focus`; neither focus is completed in this root, so those focus rewards do not explain the residual. Explicit audited subject factors contribute only 6.75 MIL and 5.25 CIV, while the GUI reports 8 and 10 in Subject Relations; eight subjects have no explicit transfer factor in the audited autonomy files.

The surviving explanations are therefore narrow: (1) an executable/default subject-autonomy aggregation or rounding path not represented by the explicit source factors; (2) a GUI/runtime factory category or capacity cache omitted from the preserved visible breakdown; or, more weakly, (3) another executable-only country modifier/cache not mapped into the current save owner. Endpoint equality cannot choose among them.

No current evidence supports treating the residual as damage, repairs, controlled foreign states, completed UK offsite-focus factories, or ordinary raw owned-state buildings.

## Future discriminator (backlog only)

No capture is requested now. In a future single evidence session, the cheapest discriminator is the full factory tooltip/category breakdown at pristine R0 and again after freeing exactly one MIL without changing capacity. If total capacity remains 50 while only in-use drops to 49 and the same visible categories still sum to 45, the missing five are demonstrably in the runtime assignable-capacity denominator but outside the visible source categories. A later subject-autonomy/factory-transfer branch would then target the remaining source hypothesis.
