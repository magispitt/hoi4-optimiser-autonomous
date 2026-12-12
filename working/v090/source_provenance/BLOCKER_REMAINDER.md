# v0.90 blocker remainder (A027)

Classification: `NON_AUTHORITATIVE_V090_BLOCKER_REMAINDER`. Summary of existing diagnostics: it resolves nothing and authorizes no execution. Primary blocker `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays **OPEN**.

332 contributor source sites: 6 resolved active, 209 resolved inactive, **117 unresolved**. 7 v3 root fields unresolved.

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
| `common/ideas` | 125 | 3 | `DIAGNOSTIC_STATUS_UNRESOLVED` | 3 | Brace-path anchoring of the modifier line to one idea id in the pinned file, then the same active-idea membership test the other idea rows use. |
| `common/military_industrial_organization` | 53 | 53 | `DIAGNOSTIC_STATUS_INITIAL_TRAIT_SERIALIZATION_ABSENT` | 3 | Source-defined rule for when an MIO initial_trait applies (the save does not serialize it). |
| `common/military_industrial_organization` | 53 | 53 | `DIAGNOSTIC_STATUS_SELECTED_POLICY_SERIALIZATION_ABSENT` | 12 | A serialized or source-derivable selected-policy value per MIO; unlocked lists are not selection. |
| `common/military_industrial_organization` | 53 | 53 | `DIAGNOSTIC_STATUS_SOURCE_SITE_MIO_STRUCTURE_UNRESOLVED` | 9 | Source resolution of include/override MIO structure so the modifier line maps to one MIO trait. |
| `common/military_industrial_organization` | 53 | 53 | `DIAGNOSTIC_STATUS_TOKEN_NOT_IN_UNLOCKED_TRAITS_COMPLETENESS_UNATTESTED` | 21 | Source-backed proof that the serialized unlocked-trait list is complete for each MIO. |
| `common/military_industrial_organization` | 53 | 53 | `IDENTITY_MATCH_ACTIVATION_UNRESOLVED` | 8 | Activation semantics for an unlocked trait (assigned design team/line), since unlocking is not use. |
| `common/modifiers` | 5 | 4 | `NO_SOURCE_DEFINED_APPLICATION_RULE` | 4 | A source-defined rule saying when the static difficulty modifier is applied. |
| `common/national_focus` | 1 | 1 | `ABSENT_FROM_SINGLE_VALUE_COMPLETED_FIELD_COMPLETENESS_NOT_ATTESTED` | 1 | A complete completed-focus history for the granting country; the single-value field cannot show absence. |
| `common/technologies` | 11 | 0 | none by presence (applicability still unresolved) | 0 | — |

## Unresolved v3 root fields

| Field | Why | Next evidence |
|---|---|---|
| `active_dlc_ids` | Chat 1 preserves DLC state as integer bitset 257535. v2 requires textual DLC IDs and offers no unresolved/bitset representation; converting it requires source/decoder semantics not present in the accepted observation. | A source-defined bit order for the serialized DLC bitset. |
| `active_identifiers` | The v2 field is bare arrays with no completeness/presence wrapper. Chat 1 has an unresolved active-country-leader pointer and unresolved decision/conditional semantics, so emitting arrays could falsely imply a complete active set. | A source-backed active-leader pointer rule and complete decision/conditional identities. |
| `active_persistent_effects` | Flags, decisions, focus/history and timed-idea state are observed, but v2 requires source-bound active persistent-effect containers. Source applicability/provenance is unresolved and the bare array cannot encode that unresolved state. | Source binding of each observed flag, decision, focus and timed idea to its effect. |
| `active_subjects` | The 11 subject/autonomy relations are exact, but v2 additionally requires per-subject military_factory_counts and civilian_factory_counts. Those inventories are not present in the accepted Chat 1 snapshot. | Per-subject military and civilian factory counts from an accepted pre-turn source. |
| `country_state` | v2 requires original_tag as a string. The accepted Chat 1 snapshot does not serialize or attest original_tag; ENG target context cannot be promoted to an observed original_tag. | An attested original_tag value for the observed country. |
| `mio_instances` | Every serialized MIO explicitly lacks a distinct selected-policy field. v2 requires selected_policies and selected_traits arrays with no ABSENT/UNRESOLVED state. Empty arrays would incorrectly turn absence into none; unlocked_traits are not silently relabelled selected_traits. | Serialized or source-derivable selected policies and selected traits per MIO. |
| `variable_values` | Chat 1 country variables include the serialized random array as well as numeric values. v2 permits only number/numeric-string values and has no presence/completeness wrapper, so silently dropping incompatible serialized state would overclaim completeness. | A representation or source rule for the serialized array-valued country variables. |

## What is already bounded

- DLC: 17 sites reference `has_dlc` ({'RESOLVED_ACTIVE': 0, 'RESOLVED_INACTIVE': 17, 'UNRESOLVED': 0}); 29 sites could not be anchored by the scan. A lexical has_dlc is not proof that the DLC condition gates the factory-efficiency modifier. The unresolved DLC bitset can change the applicability of exactly the listed instances and no others reached by this scan; RESOLVED_INACTIVE instances stay inactive for their other, independently resolved reasons.
- Active leader: `BOUNDED_NO_CAP_GAIN_START_KEY_FOR_ANY_SERIALIZED_LEADER`; 0 matrix sites sit on a serialized leader trait. The active country leader is one of the serialized ruling-party references. The snapshot lists them but carries no pointer, so this premise is stated, not proven. Active country-leader traits and country_leader blocks only. Appointed advisors, ideas, ideology and every other contributor domain are outside this bound.
