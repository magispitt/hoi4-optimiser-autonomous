# Contributor coverage matrix v2 delta (A022, non-authoritative diagnostics)

Classification: `NON_AUTHORITATIVE_CONTRIBUTOR_COVERAGE_DELTA`. Presence resolution only: `RESOLVED_ACTIVE` / `RESOLVED_INACTIVE` are not applicability, trigger-condition, scope or magnitude proof.

Primary blocker `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED`: **OPEN**. Real-root factory-efficiency execution stays `FAIL_CLOSED`; no ledger, no status promoted.

Source sha256 `f5cda349e661ab608534f15723ecc591d890873d3221a35092412c8c52cdb845`; snapshot sha256 `6f043919c81deb8446463751d1ff63f07511e6db0379634336622b0110c004e9`; 332 instances.

## Totals

| | RESOLVED_ACTIVE | RESOLVED_INACTIVE | UNRESOLVED |
|---|---:|---:|---:|
| before (v1) | 6 | 208 | 118 |
| after (v2) | 6 | 209 | 117 |

## By domain and component (before -> after; ACTIVE / INACTIVE / UNRESOLVED)

| Domain | Component | Before | After |
|---|---|---|---|
| `common/bop` | cap | 0 / 8 / 0 | 0 / 8 / 0 |
| `common/bop` | gain | 0 / 10 / 0 | 0 / 10 / 0 |
| `common/bop` | start | 0 / 8 / 0 | 0 / 8 / 0 |
| `common/country_leader` | cap | 0 / 0 / 34 | 0 / 0 / 34 |
| `common/country_leader` | gain | 0 / 0 / 23 | 0 / 0 / 23 |
| `common/country_leader` | start | 0 / 0 / 8 | 0 / 0 / 8 |
| `common/decisions` | cap | 0 / 0 / 6 | 0 / 0 / 6 |
| `common/decisions` | gain | 0 / 0 / 3 | 0 / 0 / 3 |
| `common/decisions` | start | 0 / 0 / 1 | 0 / 0 / 1 |
| `common/dynamic_modifiers` | cap | 0 / 59 / 0 | 0 / 59 / 0 |
| `common/dynamic_modifiers` | gain | 0 / 42 / 0 | 0 / 42 / 0 |
| `common/dynamic_modifiers` | start | 0 / 26 / 0 | 0 / 26 / 0 |
| `common/ideas` | cap | 0 / 66 / 3 | 0 / 66 / 3 |
| `common/ideas` | gain | 0 / 72 / 3 | 0 / 72 / 3 |
| `common/ideas` | start | 0 / 17 / 1 | 0 / 17 / 1 |
| `common/military_industrial_organization` | cap | 0 / 0 / 26 | 0 / 0 / 26 |
| `common/military_industrial_organization` | gain | 0 / 0 / 34 | 0 / 0 / 34 |
| `common/military_industrial_organization` | unclassified | 0 / 0 / 9 | 0 / 0 / 9 |
| `common/modifiers` | cap | 0 / 0 / 5 | 0 / 1 / 4 |
| `common/modifiers` | gain | 0 / 0 / 1 | 0 / 1 / 0 |
| `common/national_focus` | start | 0 / 0 / 1 | 0 / 0 / 1 |
| `common/technologies` | cap | 3 / 3 / 0 | 3 / 3 / 0 |
| `common/technologies` | gain | 0 / 1 / 0 | 0 / 1 / 0 |
| `common/technologies` | start | 3 / 2 / 0 | 3 / 2 / 0 |

## Instances whose category or category reason changed (6)

- `common/modifiers` ['diff_very_easy_player'] lines [367]: UNRESOLVED -> UNRESOLVED (`DIAGNOSTIC_STATUS_UNRESOLVED`; was `NO_CONTRIBUTOR_DIAGNOSTIC_FOR_DOMAIN`)
- `common/modifiers` ['diff_easy_player'] lines [379]: UNRESOLVED -> UNRESOLVED (`DIAGNOSTIC_STATUS_UNRESOLVED`; was `NO_CONTRIBUTOR_DIAGNOSTIC_FOR_DOMAIN`)
- `common/modifiers` ['diff_hard_player'] lines [395]: UNRESOLVED -> UNRESOLVED (`DIAGNOSTIC_STATUS_UNRESOLVED`; was `NO_CONTRIBUTOR_DIAGNOSTIC_FOR_DOMAIN`)
- `common/modifiers` ['diff_very_hard_player'] lines [403]: UNRESOLVED -> UNRESOLVED (`DIAGNOSTIC_STATUS_UNRESOLVED`; was `NO_CONTRIBUTOR_DIAGNOSTIC_FOR_DOMAIN`)
- `common/modifiers` ['diff_strong_ai_generic'] lines [439]: UNRESOLVED -> RESOLVED_INACTIVE (`DIAGNOSTIC_STATUS_NOT_SELECTED_EMPTY_DIFFICULTY_SETTINGS`; was `NO_CONTRIBUTOR_DIAGNOSTIC_FOR_DOMAIN`)
- `common/national_focus` ['focus_tree', 'focus', 'completion_reward', 'add_to_variable'] lines [21, 3252, 3280, 3287]: UNRESOLVED -> UNRESOLVED (`DIAGNOSTIC_STATUS_UNRESOLVED`; was `NO_CONTRIBUTOR_DIAGNOSTIC_FOR_DOMAIN`)

## Remaining UNRESOLVED by reason (117)

| Domain | Reason | Count |
|---|---|---:|
| `common/country_leader` | `DIAGNOSTIC_STATUS_UNRESOLVED` | 49 |
| `common/decisions` | `DIAGNOSTIC_STATUS_UNRESOLVED` | 7 |
| `common/ideas` | `DIAGNOSTIC_STATUS_UNRESOLVED` | 3 |
| `common/military_industrial_organization` | `DIAGNOSTIC_STATUS_INITIAL_TRAIT_SERIALIZATION_ABSENT` | 3 |
| `common/military_industrial_organization` | `DIAGNOSTIC_STATUS_SELECTED_POLICY_SERIALIZATION_ABSENT` | 12 |
| `common/military_industrial_organization` | `DIAGNOSTIC_STATUS_SOURCE_SITE_MIO_STRUCTURE_UNRESOLVED` | 9 |
| `common/military_industrial_organization` | `DIAGNOSTIC_STATUS_TOKEN_NOT_IN_UNLOCKED_TRAITS_COMPLETENESS_UNATTESTED` | 21 |
| `common/military_industrial_organization` | `IDENTITY_MATCH_ACTIVATION_UNRESOLVED` | 8 |
| `common/modifiers` | `DIAGNOSTIC_STATUS_UNRESOLVED` | 4 |
| `common/national_focus` | `DIAGNOSTIC_STATUS_UNRESOLVED` | 1 |

The full list of remaining UNRESOLVED instances, each with its reason, is in the JSON report (`remaining_unresolved`).
