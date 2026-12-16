# DLC bit-order search (A039, non-authoritative diagnostics)

`active_dlc_ids` stays **UNRESOLVED**. No DLC identity is attested. Primary blocker `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays **OPEN**.

Bitset `257535`: set positions [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 13, 14, 15, 16, 17] (least significant is 0); unset below the highest: [9, 12].

Searched 5584 text members of the pinned archive for: dlc/ folder and *.dlc descriptors; numbered dlcNNN identifiers; required_dlc / dlc_allowed lists; statements naming a DLC bit, mask, signature, index or id. 76 non-text members not scanned; the install's dlc/ folder and the executable not searched.

- dlc/ folder or descriptor members: 0
- lines naming a DLC bit, mask, signature, index or id: 0

## Candidate: dlcNNN asset identifiers

Source-defined as the serialized bit order: **no**. Numbers name interface assets and subscription-screen description strings; no line ties them to the serialized bitset.

| Entry | Occurrences | First site |
|---|---|---|
| 1 | 1 | `common/units/names_divisions/FRA_names_divisions.txt`:353 |
| 18 | 15 | `english localization/subscription_l_english.yml`:101 |
| 20 | 7 | `english localization/subscription_l_english.yml`:102 |
| 22 | 7 | `english localization/subscription_l_english.yml`:103 |
| 23 | 8 | `english localization/subscription_l_english.yml`:104 |
| 28 | 8 | `english localization/subscription_l_english.yml`:105 |
| 31 | 8 | `english localization/subscription_l_english.yml`:106 |
| 34 | 9 | `english localization/subscription_l_english.yml`:107 |
| 36 | 8 | `english localization/subscription_l_english.yml`:108 |
| 38 | 8 | `english localization/subscription_l_english.yml`:109 |
| 40 | 3 | `english localization/subscription_l_english.yml`:110 |
| 43 | 7 | `english localization/subscription_l_english.yml`:111 |
| 46 | 3 | `english localization/subscription_l_english.yml`:112 |
| 49 | 9 | `english localization/subscription_l_english.yml`:113 |
| 51 | 3 | `english localization/subscription_l_english.yml`:114 |
| 52 | 7 | `english localization/subscription_l_english.yml`:115 |

## Candidate: required_dlc / dlc_allowed names, in first-occurrence order

Source-defined as the serialized bit order: **no**. The order is that of the files scanned; the lists gate content and define no index.

| Entry | Occurrences | First site |
|---|---|---|
| Thunder at Our Gates | 33 | `common/bookmarks/blitzkrieg.txt`:161 |
| Graveyard of Empires | 21 | `common/bookmarks/blitzkrieg.txt`:227 |
| Arms Against Tyranny | 15 | `common/bookmarks/blitzkrieg.txt`:631 |
| By Blood Alone | 13 | `common/bookmarks/blitzkrieg.txt`:682 |
| Trial of Allegiance | 16 | `common/bookmarks/blitzkrieg.txt`:716 |
| Gotterdammerung | 21 | `common/bookmarks/blitzkrieg.txt`:818 |
| No Compromise, No Surrender | 46 | `common/bookmarks/blitzkrieg.txt`:925 |
| La Resistance | 7 | `common/bookmarks/the_gathering_storm.txt`:43 |
| Man the Guns | 28 | `common/bookmarks/the_gathering_storm.txt`:74 |
| No Step Back | 16 | `common/bookmarks/the_gathering_storm.txt`:208 |
| Peace For Our Time | 2 | `common/bookmarks/the_gathering_storm.txt`:362 |
| Battle for the Bosporus | 4 | `common/frontend/backgrounds/base_backgrounds.txt`:30 |
| Together for Victory | 6 | `common/frontend/backgrounds/base_backgrounds.txt`:64 |
| Death or Dishonor | 6 | `common/frontend/backgrounds/base_backgrounds.txt`:68 |
| Waking the Tiger | 6 | `common/frontend/backgrounds/base_backgrounds.txt`:72 |
| Poland: United and Ready | 1 | `common/game_rules/00_game_rules.txt`:850 |
