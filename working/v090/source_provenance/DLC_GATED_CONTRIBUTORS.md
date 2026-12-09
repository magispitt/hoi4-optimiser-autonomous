# DLC-gated contributors and the DLC bitset (A025, non-authoritative diagnostics)

Classification: `NON_AUTHORITATIVE_DLC_GATED_CONTRIBUTOR_BOUND`. Source applicability proven: **false**; factory-efficiency execution authorized: **false**; `active_dlc_ids` stays **UNRESOLVED**. Primary blocker `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays **OPEN**.

Source sha256 `f5cda349e661ab608534f15723ecc591d890873d3221a35092412c8c52cdb845`; snapshot sha256 `6f043919c81deb8446463751d1ff63f07511e6db0379634336622b0110c004e9`.

## Bitset decoder search

Snapshot value `257535` (`0b111110110111111111`): 16 bits set, highest index 17. These are arithmetic facts, **not** DLC identities.

Searched 5660 pinned-archive members and 1067 repository files (patterns in the JSON). Archive members with `dlc` in the name: `english localization/dlc019_l_english.yml`, `english localization/poland_dlc_decisions_l_english.yml`, `english localization/poland_dlc_events_l_english.yml`, `english localization/poland_dlc_focus_l_english.yml`. Manifest-like member names: `english localization/dlc019_l_english.yml`. Archive members with bit-order text: 0. Repository files with bit-order text: `working/v090/source_provenance/test_chat1_snapshot_contract_v2_mapping.py`.

Decode status: **UNRESOLVED_NO_SOURCE_DEFINED_BIT_ORDER**. No bit order is inferred from naming, alphabetical or release order, or after-state values.

## Contributors whose source block lexically references `has_dlc`

17 of 332 matrix instances reference `has_dlc` in their entry scope (RESOLVED_ACTIVE 0, RESOLVED_INACTIVE 17, UNRESOLVED 0); 5 distinct DLC names; 29 instances could not be anchored.

DLC names: `Battle for the Bosporus`, `Gotterdammerung`, `Graveyard of Empires`, `No Compromise, No Surrender`, `Thunder at Our Gates`.

| Domain | Source | Entry | Category | DLC names | Lines |
|---|---|---|---|---|---|
| common/dynamic_modifiers | `common/dynamic_modifiers/TAOG_dynamic_modifiers.txt` | `INS_royal_netherlands_east_indies_army` | RESOLVED_INACTIVE | Thunder at Our Gates | 87 |
| common/ideas | `common/ideas/austria.txt` | `AUS_creditanstalt_bankverein` | RESOLVED_INACTIVE | Gotterdammerung | 1249 |
| common/ideas | `common/ideas/austria.txt` | `AUS_bankverein` | RESOLVED_INACTIVE | Gotterdammerung | 1320 |
| common/ideas | `common/ideas/bulgaria.txt` | `BUL_ira_improved` | RESOLVED_INACTIVE | Battle for the Bosporus | 3408 |
| common/ideas | `common/ideas/china.txt` | `CHI_the_three_year_plan` | RESOLVED_INACTIVE | No Compromise, No Surrender | 1674 |
| common/ideas | `common/ideas/comchina.txt` | `PRC_five_year_plan` | RESOLVED_INACTIVE | No Compromise, No Surrender | 275 |
| common/ideas | `common/ideas/comchina.txt` | `PRC_five_year_plan_completed` | RESOLVED_INACTIVE | No Compromise, No Surrender | 292 |
| common/ideas | `common/ideas/comchina.txt` | `PRC_five_year_plan_failed` | RESOLVED_INACTIVE | No Compromise, No Surrender | 308 |
| common/ideas | `common/ideas/comchina.txt` | `PRC_shorter_market_plan` | RESOLVED_INACTIVE | No Compromise, No Surrender | 325 |
| common/ideas | `common/ideas/comchina.txt` | `PRC_shorter_market_plan_completed` | RESOLVED_INACTIVE | No Compromise, No Surrender | 341 |
| common/ideas | `common/ideas/comchina.txt` | `PRC_shorter_market_plan_failed` | RESOLVED_INACTIVE | No Compromise, No Surrender | 357 |
| common/ideas | `common/ideas/comchina.txt` | `PRC_finalize_industrial_plan_idea` | RESOLVED_INACTIVE | No Compromise, No Surrender | 375 |
| common/ideas | `common/ideas/iraq.txt` | `IRQ_effectivizing_our_production_line` | RESOLVED_INACTIVE | Graveyard of Empires | 718 |
| common/ideas | `common/ideas/siam.txt` | `idea_SIA_japan_repaying_debts` | RESOLVED_INACTIVE | Thunder at Our Gates | 1386 |
| common/ideas | `common/ideas/siam.txt` | `idea_SIA_the_yellow_dossier` | RESOLVED_INACTIVE | Thunder at Our Gates | 1747 |
| common/ideas | `common/ideas/siam.txt` | `idea_SIA_the_yellow_dossier_2` | RESOLVED_INACTIVE | Thunder at Our Gates | 1770 |
| common/ideas | `common/ideas/siam.txt` | `idea_SIA_a_modern_economy` | RESOLVED_INACTIVE | Thunder at Our Gates | 1915 |

## Interpretation limits

- `has_dlc` is a lexical hit inside the entry's own block (entry level chosen per source domain, listed in the module); it can sit in an unrelated trigger or effect of that entry and is not proof of gating.
- Hits at wrapper levels shared by many entries are recorded per row only as `wrapper_level_dlcs` in the JSON when present and are not attributed to any entry.
- A DLC name mapped to a bit would need a source-defined order; none was found, so no DLC is marked enabled or disabled and no instance is promoted.
