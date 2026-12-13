# A030 original_tag and country-variable reach into factory-efficiency contributors (diagnostic only)

332 coverage-matrix v2 instances; 153 definitions reference original_tag, tag or a country variable; 0 definitions could not be located and are not bounded.

Files with unclosed braces, parsed with them appended at the end (their one matrix row covers every definition in the file that declares an efficiency key): `common/ideas/SOV.txt`, `common/ideas/persia.txt`, `common/ideas/switzerland.txt`.

- `original_tag`: **CONTRIBUTORS_LISTED**
- country variables: **CONTRIBUTORS_LISTED**

| Reference (gating blocks) | Instances | By matrix category |
|---|---:|---|
| original_tag | 82 | RESOLVED_INACTIVE 68, UNRESOLVED 14 |
| tag | 11 | RESOLVED_INACTIVE 9, UNRESOLVED 2 |
| country_variable | 76 | RESOLVED_INACTIVE 71, UNRESOLVED 5 |

## UNRESOLVED contributors that reach original_tag or a variable

| Definition | Components | First reference per kind |
|---|---|---|
| NOR_focus_on_training | cap | original_tag = NOR at `common/scripted_triggers/NOR_scripted_triggers.txt:17` |
| NOR_public_investment_drive | cap | original_tag = NOR at `common/scripted_triggers/NOR_scripted_triggers.txt:17` |
| NOR_alt_dem_focus_on_training | cap | check_variable at `common/decisions/categories/NOR_decision_categories.txt:49`; original_tag = NOR at `common/scripted_triggers/NOR_scripted_triggers.txt:17` |
| NOR_alt_dem_public_investment_drive | cap | check_variable at `common/decisions/categories/NOR_decision_categories.txt:49`; original_tag = NOR at `common/scripted_triggers/NOR_scripted_triggers.txt:17` |
| NOR_alt_dem_prioritize_production | cap, gain | check_variable at `common/decisions/NOR.txt:1993`; original_tag = NOR at `common/scripted_triggers/NOR_scripted_triggers.txt:17` |
| SWE_socialists_reforms_decision_efficiency_gain | gain | original_tag = SWE at `common/decisions/SWE.txt:1458` |
| SWI_focus_on_military_production | cap, gain, start | original_tag = SWI at `common/decisions/SWI.txt:4462`; check_variable at `common/decisions/SWI.txt:4465` |
| SOV_second_five_year_plan_fake_1936_ns, SOV_second_five_year_plan_fake_1939_ns, SOV_socialist_emulation_1_ns, SOV_socialist_emulation_2_ns, SOV_strong_trade_unions_idea, SOV_grabin_design_bureau_2, SOV_grabin_design_bureau_1_2, SOV_grabin_design_bureau_2_3, SOV_grabin_design_bureau_final, SOV_tula_arms_plant_2, SOV_tula_arms_plant_1_2, SOV_tula_arms_plant_2_3, SOV_tula_arms_plant_final, SOV_gaz_2, SOV_gaz_1_2, SOV_gaz_2_3, SOV_gaz_final, SOV_gosproyektstroy_2_usa, SOV_gosproyektstroy_3_usa_civ, SOV_gosproyektstroy_3_usa_mil, SOV_gosproyektstroy_3_usa_dock, SOV_gosproyektstroy_2_ger, SOV_gosproyektstroy_3_ger_civ, SOV_gosproyektstroy_3_ger_mil, SOV_gosproyektstroy_3_ger_dock, SOV_gosproyektstroy_2_jap, SOV_gosproyektstroy_3_jap_civ, SOV_gosproyektstroy_3_jap_mil, SOV_gosproyektstroy_3_jap_dock | cap, gain, start | original_tag = SOV at `common/ideas/SOV.txt:1251` |
| PER_modernizing_iran_idea, PER_a_modern_iran_idea, PER_celebration_idea, PER_the_new_economy_idea, PER_fascism_sway_the_rich_idea | cap, gain | original_tag = PER at `common/ideas/persia.txt:51` |
| SWI_rearmed_idea_industrial, SWI_trading_with_switzerland_military | cap, gain | original_tag = SWI at `common/ideas/switzerland.txt:65` |
| PRC_bolshevik_urbanization_2 | start | add_to_variable at `common/national_focus/china_communist_sea.txt:3283` |
| add_trait/generic_mio_trait_compulsory_tank_designer | gain | original_tag = ENG at `common/military_industrial_organization/organizations/ENG_organization.txt:1108` |
| add_trait/generic_mio_trait_off_the_board_designs | gain | original_tag = ENG at `common/military_industrial_organization/organizations/ENG_organization.txt:1142` |
| add_trait/ENG_mio_trait_lms_logistical_expertise | gain | original_tag = ENG at `common/military_industrial_organization/organizations/ENG_organization.txt:1284` |
| add_trait/ENG_mio_trait_lms_class_stanier_class_5_black_five | cap | original_tag = ENG at `common/military_industrial_organization/organizations/ENG_organization.txt:1324` |

Every reference (all categories, with file and line) is in the JSON report.

Observation needed: the serialized original_tag of the observed country (the ENG target context is not it); the serialized value and presence of each listed variable at the snapshot date.

Limits: conditions are not evaluated; effects elsewhere that add a contributor are not traced; a reference in a definition does not show the condition affects the efficiency key; `country_state` and `variable_values` stay UNRESOLVED; runtime capacity stays fail-closed; the v0.90 primary blocker stays open.
