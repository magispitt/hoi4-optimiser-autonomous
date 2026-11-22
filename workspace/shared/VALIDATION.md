# v0.89 owner validation

Research/Strategic candidate tests and Macro date-turn/current transition-contract tests pass. The four supported research deltas, focus 57->58, three construction increments, fifteen MIL completion/remainder cases, two active naval increments, queued naval nonprogress, completion boundaries, malformed inputs, and post-turn lock clear are frozen by dedicated tests.

---

# Starting relationship provenance v0.1 validation

The named `test_source_backed_eng_can_commonwealth_relationship_acceptance` regression compiles ENG + CAN on 1936-01-01 with Together for Victory and proves exact `commonwealth_research` eligibility from source faction membership, subject/autonomy state, and explicit group membership. The frozen snapshot fingerprint is `startingrelationships-62c7ce2f7f70de60ada381de`; its separate relationship-source digest is `1efa84360678ee269a45f27c736da891e823e2ae8303906293e1e89948c4ecc5`.

Portable regressions cover member-order invariance, canonical serialization/resumption, missing/malformed provenance, nonmember and missing-DLC unknown state, unsupported technology-sharing predicates, and post-start dynamic-date rejection. Research-sharing arithmetic and relationship transitions remain outside this milestone.

The v0.2 formula regression additionally freezes source parsing of `commonwealth_research`'s `0.1` per-country value and the `0.5` `MAX_TECH_SHARING_BONUS` cap without moving member counting or Research arithmetic into Shared relationship compilation.

---

# v0.12 scheduled-event / commander validation addition

Shared Context v0.12 now carries Macro v0.6. The named `test_v06_energy_shortage_hand_fixture_interpolates_factory_speeds` regression proves demand, supply, ratio and CIV/MIL/naval interpolation with hand-checkable constants; companion tests cover the demand cap, export-factory scaling, zero demand, shortage mitigation, source-derived Ireland coal/laws, normalized source modifiers and fail-closed state-local effects. `test_macro.py`: **35/35 PASS**.

The retained v0.12 country-event and commander regressions remain source-backed. Romania preserves `DOD_romania.81` at `2 + random[0,20]` days, seeded execution proves both Carol option families, the hidden dispatcher preserves a `160 + random[0,30]` follow-up, timed ideas expire, and removal of Hedonist suppresses later lifestyle effects. USA provides an independent non-ROM schedule regression. Commander goldens cover Ireland, Pakistan's legacy history-created commanders, and the UK's field-marshal/general/admiral pool. Ambiguous role-instance selection fails closed. Frozen summary: `reference/COUNTRY_EVENT_COMMANDER_VALIDATION_1.19.2.json`.

---

# v0.11 country-initialization validation addition

Shared Context v0.11 retains Research v0.4 / Macro v0.5 and adds deterministic country-initialization regressions. Suite: **77/77 PASS** with the Project raw 1.19.2 source mounted. New real-source barriers assert BHU bare-OOB preservation; CZE Peace For Our Time branch selection; PRC effect-form capital; PRC direct-key variables and country/state dynamic modifiers; and fail-closed unresolved dynamic-variable expressions. Frozen summary: `reference/COUNTRY_INIT_VALIDATION_1.19.2.json`.

---

# v0.10 / Research v0.4 validation addition

Shared Context v0.10 retains Macro v0.5 and adds exact active-task Research Timeline continuation. Portable suite: **70/70 PASS**. Frozen reference: ``reference/ACTIVE_RESEARCH_CONTINUATION_VALIDATION_1.19.2.json``. The split barriers reproduce one-shot completion dates exactly at 1936-04-19 (ordinary active split) and 1936-04-04 (mid-task +25% research-speed state change). Multi-use bonus consumption also survives a split.

---

# Validation — Shared Context + Research + Macro v0.9

Target: HOI4 1.19.2.

**66/66 automated tests PASS.**

Retained validation covers country/effect compilation, research continuity, source economic modifier routing, continuous construction/production/stockpile/fuel state, MIO accounting and dated economy events.

v0.9 adds regressions for:
- source export fraction reducing domestic resource availability;
- explicit imports restoring resource-constrained production and consuming CIVs;
- import delivery and available-CIV caps;
- deterministic production-line resource priority;
- normalization of export/local-resource/state-fuel source modifiers;
- actual owned MIL/dockyard capacity capping requested line allocations.

Confidence remains `SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING` for Research/Macro arithmetic. In particular, executable rounding/order for partial resource shortages, world-market partner/demand logic and convoy delivery are not claimed solved by the passing unit suite.

- `reference/LAND_AIR_MODIFIER_VALIDATION_1.19.2.json`: real-source country/doctrine classification barrier for both Land-Air superiority factor modifiers.
