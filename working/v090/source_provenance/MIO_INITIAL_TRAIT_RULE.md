# MIO initial_trait application rule (A036, diagnostics only)

Rule status: `SOURCE_STATES_CONDITIONAL_RULE`: unlocked from the start; a production bonus applies when the MIO is assigned to a line, within the equipment scope; an including organisation's override replaces the included part.

- `common/military_industrial_organization/organizations/_documentation.md` line 91: "This one is unlocked from the start, and the bonuses applies directly."
- `common/military_industrial_organization/organizations/_documentation.md` line 162: "# Defines the bonus given when the trait is unlocked, and the MIO is assigned to a production line"
- `common/military_industrial_organization/organizations/_documentation.md` line 151: "# But you can restrict them to equipment type contained in the ones at MIO level"
- `common/military_industrial_organization/organizations/_documentation.md` line 214, 225: "# Usual trait API - just fill parts you want to override - the rest will keep the original values"

- Source documentation only: engine behaviour is not observed.
- Line results cover serialized pre-turn lines, not lines assigned later.
- No magnitude, stacking or rounding is resolved and no matrix status is promoted.

| Organisation | Site | Equipment scope | Serialized lines | Outcome |
|---|---|---|---|---|
| ENG_rsaf_enfield_organization | 00_generic_organization.txt:7411 | infantry_equipment | 9 (infantry_equipment_2: IN_SCOPE) | SOURCE_CONDITIONS_MET_FOR_A_SERIALIZED_LINE |
| ENG_crewe_works_organization | 00_generic_organization.txt:8752 | - | - | REPLACED_BY_INCLUDING_ORGANIZATION_OVERRIDE (ENG_organization.txt:1042) |
| ENG_crewe_works_organization | ENG_organization.txt:1042 | train_equipment | 11 (support_equipment_1: OUT_OF_SCOPE) | SERIALIZED_LINES_OUTSIDE_EQUIPMENT_SCOPE |

## Every `initial_trait` line in the pinned archive (184)

| File | Kind | Lines |
|---|---|---|
| `common/military_industrial_organization/organizations/00_generic_organization.txt` | BLOCK_DEFINITION | 127, 364, 651, 959, 1186, 1423, 1683, 1971, 2226, 2595, 2811, 3106, 3440, 3744, 4150, 4429, 4767, 5081, 5385, 5639, 5919, 6279, 6557, 6996, 7411, 7696, 8088, 8395, 8618, 8752 |
| `common/military_industrial_organization/organizations/00_generic_organization.txt` | NAME_LOCALISATION_KEY | 128, 365, 652, 960, 1187, 1424, 1685, 1972, 2227, 2596, 2812, 3107, 3441, 4151, 4430, 4768, 5082, 5386, 5640, 5920, 6280, 6558, 6997, 7412, 7697, 8089, 8396, 8619, 8753 |
| `common/military_industrial_organization/organizations/00_generic_organization.txt` | TOKEN_DECLARATION | 1684 |
| `common/military_industrial_organization/organizations/AFG_organization.txt` | BLOCK_DEFINITION | 135 |
| `common/military_industrial_organization/organizations/AUS_organization.txt` | BLOCK_DEFINITION | 162, 255, 597, 722, 862 |
| `common/military_industrial_organization/organizations/AUS_organization.txt` | NAME_LOCALISATION_KEY | 163 |
| `common/military_industrial_organization/organizations/BEL_organization.txt` | BLOCK_DEFINITION | 26, 588, 681, 758 |
| `common/military_industrial_organization/organizations/BEL_organization.txt` | NAME_LOCALISATION_KEY | 589 |
| `common/military_industrial_organization/organizations/CHI_organization.txt` | BLOCK_DEFINITION | 95 |
| `common/military_industrial_organization/organizations/CHI_organization.txt` | NAME_LOCALISATION_KEY | 96 |
| `common/military_industrial_organization/organizations/COG_organization.txt` | BLOCK_DEFINITION | 84, 130, 216 |
| `common/military_industrial_organization/organizations/CZE_organization.txt` | BLOCK_DEFINITION | 2132, 2366, 2756 |
| `common/military_industrial_organization/organizations/CZE_organization.txt` | NAME_LOCALISATION_KEY | 2133, 2367, 2757 |
| `common/military_industrial_organization/organizations/CZE_organization.txt` | TOKEN_DECLARATION | 2368 |
| `common/military_industrial_organization/organizations/DEN_organization.txt` | NAME_LOCALISATION_KEY | 353, 447, 882 |
| `common/military_industrial_organization/organizations/ENG_organization.txt` | BLOCK_DEFINITION | 76, 229, 882, 1042 |
| `common/military_industrial_organization/organizations/ENG_organization.txt` | NAME_LOCALISATION_KEY | 1043 |
| `common/military_industrial_organization/organizations/FRA_organization.txt` | BLOCK_DEFINITION | 70, 466 |
| `common/military_industrial_organization/organizations/FRA_organization.txt` | NAME_LOCALISATION_KEY | 467 |
| `common/military_industrial_organization/organizations/GER_organization.txt` | BLOCK_DEFINITION | 889 |
| `common/military_industrial_organization/organizations/HUN_organization.txt` | BLOCK_DEFINITION | 257, 322 |
| `common/military_industrial_organization/organizations/ITA_organization.txt` | BLOCK_DEFINITION | 799, 1133, 1276 |
| `common/military_industrial_organization/organizations/ITA_organization.txt` | NAME_LOCALISATION_KEY | 1277 |
| `common/military_industrial_organization/organizations/JAP_organization.txt` | BLOCK_DEFINITION | 957, 2385, 3197 |
| `common/military_industrial_organization/organizations/JAP_organization.txt` | NAME_LOCALISATION_KEY | 3198 |
| `common/military_industrial_organization/organizations/NOR_organization.txt` | BLOCK_DEFINITION | 29, 71, 266, 351, 386 |
| `common/military_industrial_organization/organizations/NOR_organization.txt` | NAME_LOCALISATION_KEY | 30, 72, 274 |
| `common/military_industrial_organization/organizations/NZL_organization.txt` | BLOCK_DEFINITION | 103 |
| `common/military_industrial_organization/organizations/NZL_organization.txt` | NAME_LOCALISATION_KEY | 104 |
| `common/military_industrial_organization/organizations/POL_organization.txt` | BLOCK_DEFINITION | 75 |
| `common/military_industrial_organization/organizations/ROM_organization.txt` | BLOCK_DEFINITION | 23, 66, 191 |
| `common/military_industrial_organization/organizations/SWE_organization.txt` | BLOCK_DEFINITION | 193, 382 |
| `common/military_industrial_organization/organizations/SWE_organization.txt` | NAME_LOCALISATION_KEY | 194, 383 |
| `common/military_industrial_organization/organizations/SWI_organization.txt` | BLOCK_DEFINITION | 88, 121 |
| `common/military_industrial_organization/organizations/SWI_organization.txt` | NAME_LOCALISATION_KEY | 89, 122 |
| `common/military_industrial_organization/organizations/USA_organization.txt` | BLOCK_DEFINITION | 107, 357, 498, 798, 898, 1031, 1483, 1670 |
| `common/military_industrial_organization/organizations/USA_organization.txt` | NAME_LOCALISATION_KEY | 1671 |
| `common/military_industrial_organization/organizations/_documentation.md` | DOCUMENTATION | 92, 95, 211, 215 |
| `common/military_industrial_organization/organizations/mio.txt` | BLOCK_DEFINITION | 23, 228, 254 |
| `english localization/military_industrial_organization_l_english.yml` | LOCALISATION | 274, 275, 771, 1442, 1443, 1539, 1568, 1639, 1891, 1908, 1954, 1972, 1994, 2013, 2033, 2053, 2072, 2100, 2121, 2140, 2160, 2180, 2203, 2253, 2273, 2296, 2317, 2337, 2358, 2378, 2401, 2421, 2452, 2471, 2490, 2511, 2529, 2548, 2560 |
| `interface/military_industrial_organization/industrial_organization_list.gui` | INTERFACE | 248 |
