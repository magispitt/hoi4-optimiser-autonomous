# MIO unlocked-trait activation (A038, diagnostics only)

Rule status: `SOURCE_STATES_CONDITIONAL_RULE`: a trait's production bonus applies when the trait is unlocked and the MIO is assigned to a production line, within the trait's or the MIO's equipment types.

- `common/military_industrial_organization/organizations/_documentation.md` line 162: "Defines the bonus given when the trait is unlocked, and the MIO is assigned to a production line"
- `common/military_industrial_organization/organizations/_documentation.md` line 150: "By default, the bonuses in traits are applied to the equipment types at MIO level"
- `common/military_industrial_organization/organizations/_documentation.md` line 151: "But you can restrict them to equipment type contained in the ones at MIO level"
- `common/military_industrial_organization/organizations/_documentation.md` line 169: "Defines modifiers that will apply on the Organization the trait is part of."

- Source documentation only: engine behaviour is not observed.
- Assignment is read from the serialized pre-turn line-to-manufacturer bindings; lines assigned later are not seen.
- Completeness of the serialized unlocked-trait list is not attested; an exact token match is not use.
- No magnitude, stacking or rounding is resolved and no matrix status is promoted.

| Organisation | Trait | Site | Scope (source) | Observed lines | Outcome |
|---|---|---|---|---|---|
| ENG_vauxhall_organization | generic_mio_trait_adaptable_chassis | 00_generic_organization.txt:523 | armor (equipment_type) | 12 (light_tank_chassis_1: UNKNOWN), 1630 (medium_tank_chassis_0: UNKNOWN) | UNRESOLVED (LINE_OR_SCOPE_TYPE_UNKNOWN) |
| ENG_hawker_organization | generic_mio_trait_selectional_construction | 00_generic_organization.txt:5394 | small_plane_cas_airframe, cv_small_plane_cas_airframe (equipment_type) | 364 (small_plane_cas_airframe_1: UNKNOWN) | UNRESOLVED (LINE_OR_SCOPE_TYPE_UNKNOWN) |
| ENG_de_havilland_organization | generic_mio_trait_narrow_build | 00_generic_organization.txt:4778 | mio_cat_eq_all_medium_plane (limit_to_equipment_type) | 16 (medium_plane_airframe_1: UNKNOWN) | UNRESOLVED (LINE_OR_SCOPE_TYPE_UNKNOWN) |
| ENG_rsaf_enfield_organization | generic_mio_trait_advanced_barrel_forging | 00_generic_organization.txt:7512 | infantry_equipment (equipment_type) | 9 (infantry_equipment_2: IN_SCOPE) | UNLOCKED_AND_ASSIGNED_LINE_IN_SCOPE |
| ENG_rsaf_enfield_organization | generic_mio_trait_mass_rifle_production | 00_generic_organization.txt:7527 | infantry_equipment (equipment_type) | 9 (infantry_equipment_2: IN_SCOPE) | UNLOCKED_AND_ASSIGNED_LINE_IN_SCOPE |
| ENG_royal_arsenal_organization | generic_mio_trait_advanced_barrel_forging | 00_generic_organization.txt:7170 | artillery_equipment, anti_tank_equipment, anti_air_equipment, rocket_artillery_equipment (equipment_type) | 10 (artillery_equipment_2: IN_SCOPE), 706 (anti_air_equipment_1: IN_SCOPE) | UNLOCKED_AND_ASSIGNED_LINE_IN_SCOPE |
| ENG_royal_arsenal_organization | generic_mio_trait_gun_mass_production | 00_generic_organization.txt:7202 | artillery_equipment, anti_tank_equipment, anti_air_equipment, rocket_artillery_equipment (equipment_type) | 10 (artillery_equipment_2: IN_SCOPE), 706 (anti_air_equipment_1: IN_SCOPE) | UNLOCKED_AND_ASSIGNED_LINE_IN_SCOPE |
| ENG_crewe_works_organization | generic_mio_trait_joint_stock_scheme | 00_generic_organization.txt:8781 | - (-) | - | UNRESOLVED (TRAIT_CHANGED_BY_INCLUDING_ORGANIZATION) |
