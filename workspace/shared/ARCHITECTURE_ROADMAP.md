# v0.12 roadmap update

The v60 faction-readiness blockers are now closed at the represented boundary: source-backed `days`/`random_days` country-event schedules can enter dated campaign state and recur through Shared's fail-closed runtime, while recruited/legacy starting military leaders are materialized into a stable commander/OOB handoff. Unsupported event schedule units and broader event/decision/world semantics remain explicit boundaries rather than silent omissions.

Next: stop expanding infrastructure in isolation and attempt the first autonomous simple-country vertical slice. Any newly exposed missing mechanic should become a ledgered demand-driven blocker before proceeding to an autonomous major and then `FactionState`.

---

# v0.11 roadmap update

The first faction-readiness country-state tranche fixes bare OOB references, effect-form `set_capital`, direct-key variables and deterministic starting dynamic modifiers/state modifiers. The all-country compiled snapshot is regenerated with the current all-DLC set, closing the CZE Peace For Our Time snapshot discrepancy. Recruited character IDs are now preserved but complete commander initialization remains open. Scheduled/recurring country-event execution remains the highest-priority correctness blocker before autonomous country/faction claims.

Next: add source-backed scheduled country-event preservation/runtime, then finish commander/OOB materialization and run an autonomous simple-country vertical slice.

---

# v0.10 roadmap update

Research Timeline v0.4 can now be paused/resumed while technologies are active, removing the previous requirement that campaign decision boundaries occur only after research finishes. This is the enabling Shared-layer change for Orchestrator v0.41's dated strategic/research/construction event coordinator. Macro remains v0.5.

Next Shared work should remain demand-driven; do not add campaign search logic here.

---

# HOI4 Shared Optimisation Infrastructure Roadmap — v0.9

Ultimate target: shared Project sources capable of answering arbitrary HOI4 optimisation questions from equipment/templates through complete country, faction and eventually multi-faction campaigns.

## Current shared layer
- Shared Context/effect resolver v0.9 package surface.
- Research Timeline v0.3: explicit schedules, dated state continuity, saved-days continuity and MIO research metadata/speed-factor handoff.
- Macro Oracle v0.5: continuous construction/production state, explicit reallocations, source economic modifiers, stockpiles/fuel, dated economy events, per-line/MIO IC accounting, source export reservation, explicit imports, resource-shortage production penalties and actual-factory allocation caps.
- Doctrine mastery reward projection from explicitly known mastery.
- Campaign Orchestrator v0.9 is the intended consumer.

## Ownership rule
Research owns research arithmetic. Macro owns economic/resource arithmetic. Shared owns typed state/effects. The Orchestrator sequences actions and searches plans but consumes these APIs rather than duplicating their equations.

## Remaining demand-driven additions
The next shared work should be demonstrated by wider campaign/war vertical slices. Important unresolved surfaces are world-market partner/demand and convoy delivery, conquest/control-driven resource changes, repair/bombing damage, state-aware building legality/placement, operational logistics, organic doctrine mastery and complete stochastic special-project/scientist progression.
