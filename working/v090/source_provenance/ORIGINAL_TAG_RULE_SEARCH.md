# original_tag rule search (A041, non-authoritative diagnostics)

`original_tag` stays **UNRESOLVED**; none is attested. Source-defined rule found: **no**. Primary blocker `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays **OPEN**.

## Searched

- common/country_tags (tag lists)
- history/countries (start-date country files, ENG named)
- english localization lines describing original_tag
- every common/scripted_triggers and common/scripted_effects line that tests original_tag
- original_tag tests elsewhere (counted per directory)
- effects that release, split or rename a country: release, release_on_controller, release_puppet, release_puppet_on_controller, release_autonomy, start_civil_war, set_cosmetic_tag, set_country_tag

- tag-list files: `common/country_tags/00_countries.txt` (364 tags, 0 original_tag lines), `common/country_tags/zz_dynamic_countries.txt` (75 tags, 0 original_tag lines)
- start-date country files: `history/countries/ENG - Britain.txt` (original_tag lines: 0), `history/countries/SPR - Spain.txt` (original_tag lines: 3)
- interface text lines: `english localization/effects_l_english.yml`:348 `EFFECT_EVERY_COUNTRY_WITH_ORIGINAL_TAG: "Every Country with same original tag as $COUNTRY|H$"`; `english localization/triggers_l_english.yml`:218 `ORIGINAL_TAG_IS_NOT: "Original country is not $COUNTRY|H$"`; `english localization/triggers_l_english.yml`:219 `ORIGINAL_TAG_IS: "Original country is $COUNTRY|H$"`; `english localization/triggers_l_english.yml`:715 `TRIGGER_ANY_COUNTRY_WITH_ORIGINAL_TAG: "Any country with the same original tag as $COUNTRY|H$"`; `english localization/triggers_l_english.yml`:716 `TRIGGER_ALL_COUNTRY_WITH_ORIGINAL_TAG: "All countries with the same original tag as $COUNTRY|H$"`
- `create_dynamic_country` blocks: 37, of which 37 assign original_tag: `common/decisions/FRA.txt`:368 = FRA, `common/decisions/PER.txt`:981 = KUR, `common/decisions/PER.txt`:1414 = KUR, `common/decisions/PER.txt`:1473 = AZR, `common/decisions/RAJ_GOE.txt`:722 = RAJ, `common/decisions/YUG.txt`:812 = CRO, `common/national_focus/afghanistan.txt`:10555 = PER, `common/national_focus/czechoslovakia_mu.txt`:4554 = CZE, `common/national_focus/india_goe.txt`:894 = RAJ, `common/national_focus/india_goe.txt`:3479 = RAJ, `common/national_focus/italy.txt`:21865 = THIS, `common/national_focus/lithuania.txt`:2282 = POL, `common/national_focus/lithuania.txt`:2355 = POL, `common/national_focus/persia.txt`:11482 = KUR, `common/national_focus/persia.txt`:11537 = AZR, `common/national_focus/yugoslavia.txt`:413 = SLV, `common/national_focus/yugoslavia.txt`:584 = CRO, `common/national_focus/yugoslavia.txt`:762 = CRO, `common/national_focus/yugoslavia.txt`:819 = CRO, `common/national_focus/yugoslavia.txt`:963 = BOS, `common/national_focus/yugoslavia.txt`:1107 = BOS, `common/national_focus/yugoslavia.txt`:1476 = TRA, `common/national_focus/yugoslavia.txt`:1559 = HUN, `common/scripted_effects/00_scripted_effects.txt`:883 = country_to_initiate, `common/scripted_effects/CHI_scripted_effects.txt`:806 = country_to_initiate, `common/scripted_effects/INS_scripted_effects.txt`:758 = INS, `common/scripted_effects/JAP_scripted_effects.txt`:2275 = JAP, `events/BBA_Ethiopia.txt`:6916 = SOM, `events/DOD_Romania.txt`:4001 = MOL, `events/DOD_Romania.txt`:4035 = FROM, `events/France.txt`:1200 = FRA, `events/GOE_Afghanistan.txt`:2591 = PER, `events/LAR_occupation.txt`:115 = FROM, `events/TOA_Brazil.txt`:72 = BRA, `history/countries/SPR - Spain.txt`:112 = SPR, `history/countries/SPR - Spain.txt`:122 = SPR, `history/countries/SPR - Spain.txt`:132 = SPR
- scripted trigger/effect lines testing original_tag: 1653 in 55 files (every line is in the JSON)
- original_tag test lines by directory: common/achievements.txt 93, common/ai_faction_theaters 39, common/ai_navy 109, common/ai_strategy 885, common/ai_strategy_plans 483, common/autonomous_states 98, common/characters 4785, common/collections 14, common/continuous_focus 9, common/country_tag_aliases 16, common/decisions 5194, common/doctrines 139, common/dynamic_modifiers 73, common/factions 415, common/ideas 4444, common/intelligence_agencies 65, common/intelligence_agency_upgrades 1, common/military_industrial_organization 907, common/national_focus 3301, common/occupation_laws 52, common/on_actions 824, common/operations 24, common/peace_conference 187, common/raids 42, common/resistance_compliance_modifiers 1, common/scripted_effects 324, common/scripted_localisation 179728, common/scripted_triggers 1329, common/special_projects 18, common/technologies 63, common/technology_sharing 58, common/unit_leader 53, common/unit_medals 1, common/units 2, events/AAT_Denmark.txt 17, events/AAT_Finland.txt 33, events/AAT_Generic_Events.txt 8, events/AAT_NewsEvents.txt 22, events/AAT_Norway.txt 19, events/AAT_Sweden.txt 24, events/BBA_Ethiopia.txt 8, events/BBA_ItaloEthiopianWar.txt 1, events/BBA_Italy.txt 22, events/BBA_NewsEvents.txt 5, events/BBA_Switzerland.txt 17, events/BFTB_Bulgaria.txt 12, events/BFTB_Greece.txt 88, events/BFTB_NewsEvents.txt 1, events/BFTB_Turkey.txt 5, events/Britain.txt 6, events/China.txt 4, events/DOD_Czechoslovakia.txt 2, events/DOD_Romania.txt 2, events/DOD_Yugoslavia.txt 19, events/Decisions_Events.txt 10, events/ElectionEvents.txt 18, events/France.txt 97, events/GOE_Afghanistan.txt 3, events/GOE_Iraq.txt 6, events/GOE_Persia.txt 8, events/GOE_Raj.txt 20, events/GOE_generic_events.txt 2, events/GOT_Generic_Events.txt 4, events/Generic.txt 40, events/Germany.txt 63, events/Italy.txt 1, events/Japan.txt 22, events/LAR_NewsEvents.txt 51, events/LAR_Spain.txt 10, events/LAR_occupation.txt 4, events/LaR_France.txt 5, events/LaR_Portugal.txt 6, events/MTG_Britain.txt 72, events/MTG_Netherlands.txt 69, events/MTG_NewsEvents.txt 303, events/MTG_USA.txt 13, events/MUN_Czechoslovakia.txt 77, events/MUN_Slovakia.txt 4, events/Mexico.txt 42, events/NSB_Baltic.txt 21, events/NSB_Estonia.txt 9, events/NSB_Latvia.txt 3, events/NSB_Lithuania.txt 8, events/NSB_NewsEvents.txt 11, events/NSB_Poland.txt 8, events/NSB_Soviet.txt 29, events/NewsEvents.txt 53, events/Poland.txt 6, events/PoliticalEvents.txt 209, events/SEA_Communist_China.txt 33, events/SEA_Japan.txt 50, events/SEA_Nat_China.txt 6, events/SEA_Philippines.txt 17, events/SEA_Warlords.txt 6, events/Spain.txt 13, events/TAOG_Australia.txt 4, events/TAOG_Indonesia.txt 1, events/TAOG_Siam.txt 7, events/TFV_Australia.txt 1, events/TFV_Canada.txt 6, events/TFV_New_Zealand.txt 1, events/TFV_Raj.txt 2, events/TFV_South_Africa.txt 2, events/TOA_Brazil.txt 25, events/TOA_Chile.txt 7, events/TOA_GUAY.txt 10, events/TOA_Generic_Events.txt 30, events/TSR_Manchukuo.txt 21, events/Turkey.txt 1, events/USA.txt 2, events/WTT_Britain.txt 4, events/WTT_Germany.txt 7, events/WTT_Japan.txt 25, events/WTT_NewsEvents.txt 365, events/WTT_china_political_power_struggle.txt 1, events/WUW_Austria.txt 139, events/WUW_Belgium.txt 14, events/WUW_Congo.txt 18, events/WUW_Germany.txt 105, events/WUW_Hungary.txt 27, events/WarJustification.txt 1, events/Yugoslavia.txt 10, events/ss_recruitment_event.txt 1, events/stability_events.txt 2, events/treaty_orgs.txt 1, history/countries 3, history/general 97
- country identity effect lines: release 406, release_autonomy 34, release_puppet 32, set_cosmetic_tag 858, start_civil_war 331

No line states original_tag for a static-tag start-date country: tag lists and the ENG file carry no original_tag line, the interface text only describes the test, and the release/split/rename effects state no original_tag consequence. The one assignment form, original_tag inside create_dynamic_country, names the original tag of the dynamic country that effect creates; no line says a static tag is its own original_tag or extends the form to it. The tests are consumers of the value.

## The 14 unresolved sites under each candidate

Candidates are the observed tag ENG (a candidate only; the target context is not an observed original_tag), each tag a site tests, and OTHER for any other tag.

- identical under every candidate: 4 (determinate 0, identical but UNKNOWN 4)
- depends on the value: 10

| Instance | Definition | Gate (file:line) | Scope change | Tri-state by candidate |
|---|---|---|---|---|
| 59 | NOR_focus_on_training | `common/scripted_triggers/NOR_scripted_triggers.txt`:17 (NOR_AAT) | none | ENG FALSE, NOR UNKNOWN, OTHER FALSE |
| 60 | NOR_public_investment_drive | `common/scripted_triggers/NOR_scripted_triggers.txt`:17 (NOR_AAT) | none | ENG FALSE, NOR UNKNOWN, OTHER FALSE |
| 61 | NOR_alt_dem_focus_on_training | `common/scripted_triggers/NOR_scripted_triggers.txt`:17 (NOR_AAT) | none | ENG FALSE, NOR UNKNOWN, OTHER FALSE |
| 62 | NOR_alt_dem_public_investment_drive | `common/scripted_triggers/NOR_scripted_triggers.txt`:17 (NOR_AAT) | none | ENG FALSE, NOR UNKNOWN, OTHER FALSE |
| 63 | NOR_alt_dem_prioritize_production | `common/scripted_triggers/NOR_scripted_triggers.txt`:17 (NOR_AAT) | none | ENG FALSE, NOR UNKNOWN, OTHER FALSE |
| 64 | SWE_socialists_reforms_decision_efficiency_gain | `common/decisions/SWE.txt`:1458 (allowed) | none | ENG FALSE, SWE TRUE, OTHER FALSE |
| 64 | SWE_socialists_reforms_decision_efficiency_gain | `common/decisions/categories/SWE_decision_categories.txt`:48 (allowed) | none | ENG FALSE, SWE UNKNOWN, OTHER FALSE |
| 65 | SWI_focus_on_military_production | `common/decisions/SWI.txt`:4462 (allowed) | none | ENG FALSE, SWI TRUE, OTHER FALSE |
| 65 | SWI_focus_on_military_production | `common/decisions/categories/SWI_decision_categories.txt`:55 (allowed) | none | ENG FALSE, SWI UNKNOWN, OTHER FALSE |
| 65 | SWI_focus_on_military_production | `common/scripted_triggers/SWI_scripted_triggers.txt`:461 (SWI_bba) | none | ENG FALSE, SWI UNKNOWN, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:1251 (allowed_civil_war) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:1272 (allowed_civil_war) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:8836 (allowed) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:8892 (allowed) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:8960 (allowed) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:8989 (allowed) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:9094 (allowed) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:9150 (allowed) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:9218 (allowed) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:9247 (allowed) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:9353 (allowed) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:9411 (allowed) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:9482 (allowed) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:9512 (allowed) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:9817 (allowed) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:10059 (allowed) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 138 | SOV_second_five_year_plan_fake_1936_ns | `common/ideas/SOV.txt`:10178 (allowed) | none | ENG FALSE, SOV TRUE, OTHER FALSE |
| 237 | PER_modernizing_iran_idea | `common/ideas/persia.txt`:51 (allowed) | none | ENG FALSE, PER TRUE, OTHER FALSE |
| 237 | PER_modernizing_iran_idea | `common/ideas/persia.txt`:72 (allowed) | none | ENG FALSE, PER TRUE, OTHER FALSE |
| 237 | PER_modernizing_iran_idea | `common/ideas/persia.txt`:1066 (allowed) | none | ENG FALSE, PER TRUE, OTHER FALSE |
| 253 | SWI_rearmed_idea_industrial | `common/ideas/switzerland.txt`:65 (allowed) | none | ENG FALSE, SWI TRUE, OTHER FALSE |
| 307 | add_trait/generic_mio_trait_compulsory_tank_designer | `common/military_industrial_organization/organizations/ENG_organization.txt`:1108 (visible) | FROM | ENG UNKNOWN, OTHER UNKNOWN |
| 308 | add_trait/generic_mio_trait_off_the_board_designs | `common/military_industrial_organization/organizations/ENG_organization.txt`:1142 (visible) | FROM | ENG UNKNOWN, OTHER UNKNOWN |
| 309 | add_trait/ENG_mio_trait_lms_logistical_expertise | `common/military_industrial_organization/organizations/ENG_organization.txt`:1284 (visible) | FROM | ENG UNKNOWN, OTHER UNKNOWN |
| 310 | add_trait/ENG_mio_trait_lms_class_stanier_class_5_black_five | `common/military_industrial_organization/organizations/ENG_organization.txt`:1324 (visible) | FROM | ENG UNKNOWN, OTHER UNKNOWN |

Conditions other than original_tag are UNKNOWN, so a TRUE here is never an activation result. A site is bounded only if identical under every candidate and determinate.
