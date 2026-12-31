# v0.90 blocker remainder v3 (A027, A032-A040)

Classification: `NON_AUTHORITATIVE_V090_BLOCKER_REMAINDER`. Summary of existing diagnostics: it resolves nothing and authorizes no execution. Primary blocker `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays **OPEN**.

332 contributor source sites: 6 resolved active, 209 resolved inactive, **117 unresolved**. 7 v3 root fields unresolved.

For this blocker: 0 v3 fields resolved, 1 bounded to no effect, 6 unresolved. Of the unresolved sites, observed pre-turn state makes 0 TRUE, 3 FALSE and 114 UNKNOWN (matrix categories are not rewritten). Not every contributor is bounded or resolved, so no ledger attempt is in scope.

A033 line anchoring of the unresolved idea sites: 3 inactive and 0 active by presence (counted above as unresolved because the matrix rows are not rewritten).

## Can the primary blocker close?

**No.** FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED cannot be closed: 117 contributor sites and 6 v3 fields are unresolved for it, the 6 active contributors with a TRUE condition have no resolved magnitude or stacking, and no diagnostic attests the contributor domain complete.

## What A033-A041 changed

Sites = resolved (presence only) + bounded (a source condition excludes an effect, diagnostic level) + unresolved. Matrix rows are not rewritten.

| Task | Scope | Sites | Resolved | Bounded | Unresolved | Next evidence |
|---|---|---|---|---|---|---|
| A033 | `common/ideas` | 3 | 3 | 0 | 0 | Presence is settled; applicability, magnitude and stacking as for every site. |
| A034 | `common/modifiers` | 4 | 0 | 0 | 4 | A034 searched 5660 pinned files: the 8 references are definitions and display names only, so no further search of this source helps. Needs a gameplay observation or a source outside the pinned zip saying which container difficulty 'normal' applies and to whom (CAPTURE_BACKLOG CAP-014). |
| A035 | `common/military_industrial_organization` | 9 | 0 | 9 | 0 | None for identity: A035 maps the 9 sites to 3 policy lines (no traits). 0 sites have a serialized line in the named equipment scope. Needs the selected policy, and a source-defined rule or gameplay observation saying whether a production stat under equipment_bonus applies (CAPTURE_BACKLOG CAP-015). |
| A036 | `common/military_industrial_organization` | 3 | 0 | 2 | 1 | A036 found the source rule (unlocked from the start; production bonus applies to an assigned line in scope): 1 site meets it, 1 has its line outside the scope, 1 is replaced by an override. Needs magnitude and stacking rules, and an audited promotion of the statuses. |
| A037 | `common/country_leader` | 49 | 0 | 5 | 44 | Source-backed proof of which serialized fields list every adviser/leader trait in force, so that an absent trait id can be read as inactive. |
| A038 | `common/military_industrial_organization` | 8 | 0 | 0 | 8 | A038 found the source rule (a trait's production bonus applies when the trait is unlocked and the MIO is assigned to a production line within the equipment scope): 4 site(s) have a serialized assigned line in scope, 0 have every line outside it, 4 stay unresolved (unknown equipment scope word, an including-organisation override or no observed assignment). Needs magnitude and stacking rules, completeness of the unlocked list, and an audited promotion of the statuses. |
| A039 | `v3 field active_dlc_ids` | 0 | 0 | 0 | 0 | A source-defined bit order for the serialized DLC bitset; A039 found none in the pinned archive (DLC_BIT_ORDER_SEARCH.md), so it must come from outside those files. |
| A041 | `v3 field country_state` | 14 | 0 | 0 | 14 | An attested original_tag value for the observed country; A041 found no source line fixing original_tag for a static start-date country (ORIGINAL_TAG_RULE_SEARCH.md). |

### By domain

Bounds are diagnostic-level. The MIO line-scope bounds (A035, A036) cover serialized pre-turn lines only, and the country-leader bound (A037) covers source reachability at the scenario start.

| Domain | Unresolved in matrix | Tasks | Resolved | Bounded | Still unresolved | Capture entry |
|---|---|---|---|---|---|---|
| `common/country_leader` | 49 | A037 | 0 | 5 | 44 | none |
| `common/decisions` | 7 | — | 0 | 0 | 7 | none |
| `common/ideas` | 3 | A033 | 3 | 0 | 0 | none |
| `common/military_industrial_organization` | 53 | A035, A036, A038 | 0 | 11 | 42 | CAP-015 |
| `common/modifiers` | 4 | A034 | 0 | 0 | 4 | CAP-014 |
| `common/national_focus` | 1 | — | 0 | 0 | 1 | none |

### By v3 root field

| Field | Blocker status | Task | Resolved by A033-A041 | Capture entry |
|---|---|---|---|---|
| `active_dlc_ids` | UNRESOLVED | A039 | no | CAP-008 |
| `active_identifiers` | UNRESOLVED | — | no | none |
| `active_persistent_effects` | UNRESOLVED | — | no | none |
| `active_subjects` | BOUNDED_NO_EFFECT | — | no | none |
| `country_state` | UNRESOLVED | A041 | no | CAP-017 |
| `mio_instances` | UNRESOLVED | — | no | none |
| `variable_values` | UNRESOLVED | — | no | none |

## Capture entries (only where a diagnostic found no source route)

Each is in `CAPTURE_BACKLOG.json` and blocks no approximation work. For every other unresolved item a source or decoder route has not been shown exhausted, so no capture entry is added.

- CAP-008 (A039): v3 field active_dlc_ids — the bit order of the serialized DLC bitset.
- CAP-017 (A041): v3 field country_state — the observed country's original_tag.
- CAP-014 (A034): common/modifiers difficulty sites — which difficulty container is applied and to whom.
- CAP-015 (A035): common/military_industrial_organization policy sites — whether a production stat under equipment_bonus is applied.

## Reasons that apply to everything

- **APPLICABILITY_NOT_PROVEN** — Every matrix instance still carries applicability UNRESOLVED; RESOLVED_ACTIVE and RESOLVED_INACTIVE are presence results only. Needs: Source-defined scope and applicability rules for each contributor family.
- **MAGNITUDE_AND_STACKING_NOT_RESOLVED** — 6 active contributors have a TRUE gating condition, 0 FALSE and 0 UNKNOWN; none has a resolved magnitude or stacking order. Needs: Source-defined magnitude, stacking and rounding for cap, gain and start.
- **DOMAIN_COMPLETENESS_UNATTESTED** — No diagnostic proves that the 332 located source sites are every contributor that could be in force. Needs: An attested contributor-domain inventory, including runtime and script-added modifiers.

## Unresolved contributors by domain

| Domain | Sites | Unresolved | Why | Count | Next evidence |
|---|---|---|---|---|---|
| `common/bop` | 10 | 0 | none by presence (applicability still unresolved) | 0 | — |
| `common/country_leader` | 49 | 49 | `EXACT_ID_NOT_FOUND_TRAIT_SERIALIZATION_COMPLETENESS_UNATTESTED` | 49 | Source-backed proof of which serialized fields list every adviser/leader trait in force, so that an absent trait id can be read as inactive. |
| `common/decisions` | 7 | 7 | `EXACT_ID_NOT_FOUND_SERIALIZATION_COMPLETENESS_UNATTESTED` | 7 | Source-backed proof that active decision modifiers are completely serialized, so that an absent decision id can be read as inactive. |
| `common/dynamic_modifiers` | 71 | 0 | none by presence (applicability still unresolved) | 0 | — |
| `common/ideas` | 125 | 3 | `DIAGNOSTIC_STATUS_UNRESOLVED` | 3 | None for presence: A033 anchored all 39 modifier lines (3 sites inactive, 0 active). The matrix rows are not rewritten; applicability stays unresolved as for every site. |
| `common/military_industrial_organization` | 53 | 53 | `DIAGNOSTIC_STATUS_INITIAL_TRAIT_SERIALIZATION_ABSENT` | 3 | A036 found the source rule (unlocked from the start; production bonus applies to an assigned line in scope): 1 site meets it, 1 has its line outside the scope, 1 is replaced by an override. Needs magnitude and stacking rules, and an audited promotion of the statuses. |
| `common/military_industrial_organization` | 53 | 53 | `DIAGNOSTIC_STATUS_SELECTED_POLICY_SERIALIZATION_ABSENT` | 12 | A serialized or source-derivable selected-policy value per MIO; unlocked lists are not selection. |
| `common/military_industrial_organization` | 53 | 53 | `DIAGNOSTIC_STATUS_SOURCE_SITE_MIO_STRUCTURE_UNRESOLVED` | 9 | None for identity: A035 maps the 9 sites to 3 policy lines (no traits). 0 sites have a serialized line in the named equipment scope. Needs the selected policy, and a source-defined rule or gameplay observation saying whether a production stat under equipment_bonus applies (CAPTURE_BACKLOG CAP-015). |
| `common/military_industrial_organization` | 53 | 53 | `DIAGNOSTIC_STATUS_TOKEN_NOT_IN_UNLOCKED_TRAITS_COMPLETENESS_UNATTESTED` | 21 | Source-backed proof that the serialized unlocked-trait list is complete for each MIO. |
| `common/military_industrial_organization` | 53 | 53 | `IDENTITY_MATCH_ACTIVATION_UNRESOLVED` | 8 | A038 found the source rule (a trait's production bonus applies when the trait is unlocked and the MIO is assigned to a production line within the equipment scope): 4 site(s) have a serialized assigned line in scope, 0 have every line outside it, 4 stay unresolved (unknown equipment scope word, an including-organisation override or no observed assignment). Needs magnitude and stacking rules, completeness of the unlocked list, and an audited promotion of the statuses. |
| `common/modifiers` | 5 | 4 | `NO_SOURCE_DEFINED_APPLICATION_RULE` | 4 | A034 searched 5660 pinned files: the 8 references are definitions and display names only, so no further search of this source helps. Needs a gameplay observation or a source outside the pinned zip saying which container difficulty 'normal' applies and to whom (CAPTURE_BACKLOG CAP-014). |
| `common/national_focus` | 1 | 1 | `ABSENT_FROM_SINGLE_VALUE_COMPLETED_FIELD_COMPLETENESS_NOT_ATTESTED` | 1 | A complete completed-focus history for the granting country; the single-value field cannot show absence. |
| `common/technologies` | 11 | 0 | none by presence (applicability still unresolved) | 0 | — |

## v3 root fields

All are still UNRESOLVED in the v3 contract. The status column is about this blocker only.

| Field | Blocker status | Bound evidence | Limit | Next evidence |
|---|---|---|---|---|
| `active_dlc_ids` | **UNRESOLVED** | A025: 17 sites reference has_dlc, 0 of them active or unresolved; 29 sites could not be anchored. | An unanchored site may be DLC-gated, and a lexical has_dlc is not proof of gating. | A source-defined bit order for the serialized DLC bitset; A039 found none in the pinned archive (DLC_BIT_ORDER_SEARCH.md), so it must come from outside those files. |
| `active_identifiers` | **UNRESOLVED** | A026: BOUNDED_NO_CAP_GAIN_START_KEY_FOR_ANY_SERIALIZED_LEADER (active country-leader traits only). | The leader pointer and decision/conditional identities stay unresolved. | A source-backed active-leader pointer rule and complete decision/conditional identities. |
| `active_persistent_effects` | **UNRESOLVED** | A031: of 117 unresolved sites 0 are TRUE, 3 FALSE and 114 UNKNOWN against observed flags, decisions, focuses and ideas. | FALSE uses the matrix's reading that the observed idea list is complete. | Source binding of each observed flag, decision, focus and timed idea to its effect. |
| `active_subjects` | **BOUNDED_NO_EFFECT** | A029: BOUNDED_NONE for 11 observed relations; 21 autonomy states scanned, 0 with any efficiency key. | Autonomy state definitions only: content merely conditional on having subjects is not examined, and the field itself stays UNRESOLVED in v3. | None for factory efficiency within the stated limit. |
| `country_state` | **UNRESOLVED** | A030: original_tag is gating for 82 sites, 14 of them unresolved. | Conditions are not evaluated. | An attested original_tag value for the observed country; A041 found no source line fixing original_tag for a static start-date country (ORIGINAL_TAG_RULE_SEARCH.md). |
| `mio_instances` | **UNRESOLVED** | A028: 4 of 16 serialized organisations are bounded to none; 12 keep efficiency alternatives. | Selected traits and policies are not serialized; allowed_policies completeness is not attested. | Serialized or source-derivable selected policies and selected traits per MIO. |
| `variable_values` | **UNRESOLVED** | A030: country variables are gating for 76 sites, 5 of them unresolved. | Conditions are not evaluated. | A representation or source rule for the serialized array-valued country variables. |

Why each field is v3-blocked:

- `active_dlc_ids`: Chat 1 preserves DLC state as integer bitset 257535. v2 requires textual DLC IDs and offers no unresolved/bitset representation; converting it requires source/decoder semantics not present in the accepted observation.
- `active_identifiers`: The v2 field is bare arrays with no completeness/presence wrapper. Chat 1 has an unresolved active-country-leader pointer and unresolved decision/conditional semantics, so emitting arrays could falsely imply a complete active set.
- `active_persistent_effects`: Flags, decisions, focus/history and timed-idea state are observed, but v2 requires source-bound active persistent-effect containers. Source applicability/provenance is unresolved and the bare array cannot encode that unresolved state.
- `active_subjects`: The 11 subject/autonomy relations are exact, but v2 additionally requires per-subject military_factory_counts and civilian_factory_counts. Those inventories are not present in the accepted Chat 1 snapshot.
- `country_state`: v2 requires original_tag as a string. The accepted Chat 1 snapshot does not serialize or attest original_tag; ENG target context cannot be promoted to an observed original_tag.
- `mio_instances`: Every serialized MIO explicitly lacks a distinct selected-policy field. v2 requires selected_policies and selected_traits arrays with no ABSENT/UNRESOLVED state. Empty arrays would incorrectly turn absence into none; unlocked_traits are not silently relabelled selected_traits.
- `variable_values`: Chat 1 country variables include the serialized random array as well as numeric values. v2 permits only number/numeric-string values and has no presence/completeness wrapper, so silently dropping incompatible serialized state would overclaim completeness.

## What is already bounded

- DLC: 17 sites reference `has_dlc` ({'RESOLVED_ACTIVE': 0, 'RESOLVED_INACTIVE': 17, 'UNRESOLVED': 0}); 29 sites could not be anchored by the scan (A042 classified them lexically: {'GATED': 0, 'GATED_PARTIAL': 0, 'NOT_GATED': 29, 'UNANCHORED': 0}; structure only, active_dlc_ids stays unresolved). A lexical has_dlc is not proof that the DLC condition gates the factory-efficiency modifier. The unresolved DLC bitset can change the applicability of exactly the listed instances and no others reached by this scan; RESOLVED_INACTIVE instances stay inactive for their other, independently resolved reasons.
- Active leader: `BOUNDED_NO_CAP_GAIN_START_KEY_FOR_ANY_SERIALIZED_LEADER`; 0 matrix sites sit on a serialized leader trait. The active country leader is one of the serialized ruling-party references. The snapshot lists them but carries no pointer, so this premise is stated, not proven. Active country-leader traits and country_leader blocks only. Appointed advisors, ideas, ideology and every other contributor domain are outside this bound.
- Start-date traits (A037): of 49 country_leader sites, 0 SOURCE_PRESENT_AT_START, 5 SOURCE_ABSENT_AT_START, 44 UNRESOLVED for ENG at 1940-03-08. SOURCE_ABSENT_AT_START bounds source reachability of the trait for ENG; it does not attest the save's serialization completeness, and gameplay between the scenario start and the snapshot is not excluded beyond the stated references. The matrix rows are not rewritten.
