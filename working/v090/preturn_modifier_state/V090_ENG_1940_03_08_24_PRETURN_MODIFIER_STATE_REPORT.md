# v0.90 ENG 1940-03-08 .24 Pre-Turn Modifier-State Extraction

## Scope and authority

This is a **read-only existing-save extraction** from `UK midnight tick.hoi4`. No gameplay capture was requested or used, no Macro equation was evaluated, and no Campaign/decoder/clock semantics were modified.

The extraction is bound to:

- raw save SHA-256 `9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3` (47,358,122 bytes);
- certified melt SHA-256 `e28f46d6c834c07d8ab664c72b70dfc7d522d7627097d89e518ca0c9f6eb4b7b` (71,105,580 bytes);
- Rakaly 0.8.19 Linux-musl executable SHA-256 `ac5c51bbca8881fef47c37b0c98407329ea5d08dbf5b1f6f3d6d9cd1aa167a5e` (6,582,576 bytes);
- Rakaly archive SHA-256 `76920b5bfd149bf2a202101ad6c04b1eb4bd4445ee5190eb47156fd1254c3651` (2,278,246 bytes);
- current re-import receipt `ironmansaveimport-9c5374bfe36b718bed907d67`;
- certified v0.89 root `v089root-c4adae098e248ab9a4268427`, canonical SHA-256 `c4adae098e248ab9a4268427585caceb0dc183739243143df823459fa02e634e`;
- acceptance `v089dateturn-db55ea810ebe06c4e8ca1891452c71d142c9bb4a14e58841e2a121aca438167d`.

A fresh decoder run reproduced the certified melt identity before the snapshot was frozen.

## Domain disposition

| Requested domain | Disposition | Extraction result |
|---|---|---|
| 1. Technology | **OBSERVED EXACT AND COMPLETE** | 127 completed technology records with their serialized level/date/progress/design-team fields and 5 active research projects are frozen. |
| 2. Ideas / laws / national spirits | **OBSERVED EXACT BUT PARTIAL** | The complete ordered 26-ID `politics.ideas` set and the timed idea instance are exact. The save block does not subtype each active ID as law vs spirit; this extraction does not infer that classification from source. |
| 3. Country leaders / advisers / traits | **OBSERVED EXACT BUT PARTIAL** | Current ruling party, ordered serialized country-leader references, six appointed adviser references, and the referenced character records/traits are exact. No separate active-leader pointer was found beyond the ordered ruling-party leader list, so first-entry semantics are not promoted. |
| 4. Dynamic / conditional state | **PRESENT BUT SEMANTICS UNRESOLVED** | Country variables/flags, decisions, focus state, state targeted modifiers and state variables are retained exactly. Their modifier applicability is not interpreted. |
| 5. Difficulty / rules / DLC | **OBSERVED EXACT AND COMPLETE** | `difficulty=normal`, `gameplaysettings={difficulty: normal, historical: 1}`, empty-but-present `difficulty_settings`, empty-but-present `game_rules`, tutorial flag, achievement IDs and DLC bitset `257535` are frozen. No default rule values are inferred. |
| 6. MIO / industrial manufacturer | **OBSERVED EXACT BUT PARTIAL** | All 16 serialized ENG industrial organizations are retained. All 11 distinct manufacturer IDs referenced by the 15 MIL lines are mapped exactly to source organization identities. Unlocked and queued trait records are preserved. Distinct selected-policy, initial-trait and parent/inheritance fields are not serialized in these organization blocks and remain explicit ABSENT. |
| 7. Equipment registry | **OBSERVED EXACT AND COMPLETE** | All 15 line equipment-model records are frozen from the global registry, including numeric ID, archetype, creator, version where present, modules, parent ID where present, design-team/MIO ID where present, serialized design-team bonus and raw model block. |
| 8. Factory / country supporting state | **OBSERVED EXACT BUT PARTIAL** | Existing factory-capacity observation (43 healthy CIV / 38 healthy MIL / 22 healthy dockyards; 42 construction CIV / 50 production MIL / 20 production dockyards) plus exact subject/autonomy, subject resource transfer and occupation structures are retained. The +5 MIL/+5 CIV reconciliation remains unresolved. |

## Technology observations relevant to the source-side audit

The complete completed-tech set is present in the JSON, not just a filtered subset. A deterministic string filter over those exact IDs identifies:

- `basic_machine_tools`
- `improved_machine_tools`
- `advanced_machine_tools`
- `dispersed_industry`
- `dispersed_industry2`
- `dispersed_industry3`

No completed technology ID in this root contains `assembly`, `flexible`, or `streamlined`. That is only an observation about serialized IDs; it is **not** a claim about modifier arithmetic or source equivalence.

The five active research projects are exactly:

- `fire_control_methods_3`
- `tech_logistics_company2`
- `magnetic_detonator`
- `mechanised_infantry`
- `centimetric_radar`

## Active idea / timed-idea state

The exact active `politics.ideas` list has 26 IDs. It includes, among others, `wartime_industry_focus`, `british_arms_discount`, `british_austerity_idea`, `partial_economic_mobilisation`, `export_focus`, `limited_conscription`, and the military spirits. The single serialized timed idea is `CZE_exiles_idea_ENG` with `days=140`.

The snapshot deliberately preserves the list as one exact serialized set rather than assigning source categories or calculating any modifiers.

## Leaders and appointed advisers

The ruling party is `democratic`. Its serialized `country_leader` references, in order, are character IDs **12659** and **1391**. Their recovered global character records are:

- 12659 — `ENG_neville_chamberlain`; serialized country-leader traits `chamberlain_appeaser`, `rearmer`;
- 1391 — `ENG_winston_churchill`; serialized country-leader trait `british_bulldog`; also has an advisor role with trait `royalist_bulldog`.

The six appointed advisers/chiefs are exactly:

- army chief 1398 — `ENG_alan_brooke` — `army_chief_maneuver_3`;
- political adviser 1456 — `ENG_philip_kerr` — `silent_workhorse`;
- political adviser 1457 — `ENG_nevile_henderson` — `backroom_backstabber`;
- political adviser 1458 — `ENG_maxwell_aitken` — `war_industrialist`;
- air chief 1445 — `ENG_charles_portal` — `air_chief_night_operations_2`;
- navy chief 1442 — `ENG_ernle_chatfield` — `navy_chief_maneuver_2`.

The extractor does not calculate any trait modifier.

## Dynamic and conditional state

No country-level `dynamic_modifier` assignment is serialized in the complete ENG country block. Among the **94** states owned by ENG or explicitly controlled by ENG at this root, no `dynamic_modifier` field is present.

Five ENG-owned states — **125, 126, 127, 129 and 338** — do serialize `active_targeted_modifier` state targeted at ITA. Those structures are retained exactly (including their serialized `Intel Network` text and numeric fields), but their semantics are not generalized.

No ENG-associated entry is present in the global `power_balance` set. This is recorded as ABSENT rather than as a zero balance.

Country flags, all seven country variables, `decision_status`, focus state and history queue are retained. Notably, the serialized `decisions_taken` set includes `war_bonds` and `ENG_utilize_home_guard_in_factories`, and the country flags include `ENG_home_guard_established_flag`. The extraction makes no claim about whether any of those IDs currently supply a production modifier; that question belongs to the source-side owner.

## MIO / manufacturer state

The save serializes 16 ENG industrial organizations with numeric IDs **30 through 45**. The 15 MIL lines reference exactly 11 distinct organization IDs:

`31, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45`.

Exact line bindings are frozen in the JSON. Examples include line 9 → 41 `ENG_rsaf_enfield_organization`, line 706 → 43 `ENG_royal_arsenal_organization`, line 13 → 42 `ENG_vauxhall_automotive_organization`, lines 12/1630 → 31 `ENG_vauxhall_organization`, and line 1629 → 40 `ENG_avro_organization`.

Every organization block retains numeric ID, size, funds, points, task capacity, research bonus, upgrade flag, every serialized `unlocked` trait, every serialized `queued_trait`, allowed policies, variables/flags and a SHA-bound raw block. The save also contains a 20-entry production-policy catalog; this is **not** treated as evidence that a policy is selected.

## Equipment registry

All 15 production-line model IDs are present in the frozen registry. Raw model blocks preserve fields omitted by the older canonical importer, including parent IDs and model `design_team` IDs. For example:

- model 5245 `infantry_equipment_2` / Sten Mk II → design team 41;
- model 5249 `anti_air_equipment_1` / QF 3-inch → design team 43;
- model 5233 `medium_tank_chassis_0` / Medium Mk. II → design team 31;
- model 5232 `large_plane_airframe_0` / Inter-War Large Airframe → design team 40.

Model 1377 (`gw_armored_car_equipment`) has no model-level design-team field in its serialized registry block even though its production line serializes manufacturer 44. That distinction is preserved rather than reconciled by assumption.

## Factory / subject support

The snapshot carries the existing root-bound capacity observation:

- healthy/controlled: CIV 43, MIL 38, dockyard 22;
- assigned: construction CIV 42, production MIL 50, production dockyard 20.

It also freezes all 11 serialized ENG puppet relations and their autonomy states/values: AST, CAN, NZL, SAF, OMA, RAJ, JOR, PAL, MAL, BRM and KUW. `ENG.resources.transfer_overlord_subject` is retained exactly, as is the complete occupation-status structure. No usable-factory aggregation is calculated here, so the established +5 MIL/+5 CIV residual remains fail-closed.

## Unknown / unmapped preservation

The country-level unresolved field `__unknown_0x49d0=0.06666` is retained explicitly. The predecessor receipt's three unresolved decoder token IDs (`0x0000`, `0x3f75`, `0x49d0`) and unsupported material paths are also retained. Relevant line, MIO, character and equipment raw serialized blocks are embedded in the machine-readable snapshot with individual SHA-256 identities; the complete ENG extract and full melt are additionally bound by file hash.

Absence is never rewritten as numeric zero. Empty serialized objects/lists such as `game_rules` and `difficulty_settings` remain **PRESENT empty**.

## Foundation verdict

No decoder, clock, root-identity or canonical presence-semantics defect was found. This work adds an evidence artifact and read-only extractor only; it does not alter the certified Project, Macro, Campaign, or v0.89 Foundation.
