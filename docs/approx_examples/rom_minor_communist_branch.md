# Force for date: ROM, war date 1939.9.1

**PLANNING_APPROXIMATION**, not exactness evidence (schema `force_for_date/1`). Every stage keeps its own value tags; trust status is read from `tools/approx/README.md`.

## Stages and trust status

- construction: construction_plan -> EXPERIMENTAL (final after fix 3/3)
- technologies: tech_at_date -> EXPERIMENTAL
- land: land_force_design -> EXPERIMENTAL (fix 1/3 done)
- air: air_designs -> EXPERIMENTAL (fix 2/3 done)
- navy: ship_designs -> EXPERIMENTAL (fix 2/3 done)
- production: production_plan -> EXPERIMENTAL (final after fix 3/3)
- focus: opening_plan -> EXPERIMENTAL
- design_availability: design_techs -> EXPERIMENTAL

## Industry by the war date

- {"civilian_factories": 11, "military_factories": 11} [APPROXIMATED]
- free shared building slots 15 on 1939.9.1; no stall for lack of slots [APPROXIMATED]

## Technologies by the war date

- 11 technologies [APPROXIMATED]

## Recommended designs

- division infantry: [{'artillery': 1, 'artillery_brigade': 4, 'infantry': 4}, {'artillery_brigade': 4, 'infantry': 4}] [stats SOURCE_DERIVED]
- tank light: none buildable [UNRESOLVED] [stats SOURCE_DERIVED]
- tank medium: none buildable [UNRESOLVED] [stats SOURCE_DERIVED]
- air fighter: none buildable [UNRESOLVED]
- ship destroyer: none buildable [UNRESOLVED]

## Production by the war date

- candidates: {"role": "infantry", "template_id": "division-f19e88fe716322bf", "candidates": ["artillery_equipment_1", "infantry_equipment_1"]}
- artillery_equipment_1: share 0.653979239, units 3684 [APPROXIMATED]
- infantry_equipment_1: share 0.346020761, units 13647 [APPROXIMATED]

## Design availability

- division infantry division-f19e88fe716322bf: from None [UNRESOLVED]; unlock technologies ['gw_artillery', 'infantry_weapons', 'infantry_weapons1']
- division infantry division-2e4924a2522b1713: from None [UNRESOLVED]; unlock technologies ['gw_artillery', 'infantry_weapons', 'infantry_weapons1']

## Focus goal

- branch:communism -> target ROM_force_abdication [APPROXIMATED]

## Focus rewards (PLANNING_APPROXIMATION)

- skipped 1936.3.12 ROM_institute_royal_dictatorship: add_political_power (EFFECT_NOT_MODELLED)
- skipped 1936.3.12 ROM_institute_royal_dictatorship: remove_ideas (NO_SUPPORTED_MODIFIER)
- skipped 1936.5.21 ROM_revise_the_constitution: add_ideas (NO_SUPPORTED_MODIFIER)
- skipped 1936.6.25 ROM_flexible_foreign_policy: add_ideas (NO_SUPPORTED_MODIFIER)
- skipped 1936.9.3 ROM_appoint_german_friendly_government: remove_ideas (CONDITIONAL)
- skipped 1936.9.3 ROM_appoint_german_friendly_government: remove_ideas (CONDITIONAL)
- skipped 1936.9.3 ROM_appoint_german_friendly_government: swap_ideas (CONDITIONAL)
- skipped 1936.11.12 ROM_iron_guard: swap_ideas (CONDITIONAL)
- skipped 1936.11.12 ROM_iron_guard: remove_ideas (CONDITIONAL)
- skipped 1936.11.12 ROM_iron_guard: add_ideas (CONDITIONAL)
- skipped 1936.11.12 ROM_iron_guard: remove_ideas (CONDITIONAL)
- skipped 1936.11.12 ROM_iron_guard: remove_ideas (CONDITIONAL)
- skipped 1936.11.12 ROM_iron_guard: remove_ideas (CONDITIONAL)
- skipped 1937.1.21 ROM_force_abdication: swap_ideas (IDEA_NOT_ACTIVE)
- skipped 1937.1.21 ROM_force_abdication: swap_ideas (NO_SUPPORTED_MODIFIER)
- skipped 1937.1.21 ROM_force_abdication: remove_ideas (CONDITIONAL)
- skipped 1937.1.21 ROM_force_abdication: add_timed_idea (NO_SUPPORTED_MODIFIER)

## Dated checklist (PLANNING_APPROXIMATION)

- 1936.1.1: Put all construction capacity into military factories (arms_factory) [APPROXIMATED; construction: EXPERIMENTAL (final after fix 3/3)]
- 1936.1.1: Start researching infantry_weapons2 in research slot 1 [APPROXIMATED; technologies: EXPERIMENTAL]
- 1936.1.1: Create a military production line for artillery_equipment_1 [APPROXIMATED; production: EXPERIMENTAL (final after fix 3/3)]
- 1936.1.1: Create a military production line for infantry_equipment_1 [APPROXIMATED; production: EXPERIMENTAL (final after fix 3/3)]
- 1936.11.18: Expect an arms_factory to complete [APPROXIMATED; construction: EXPERIMENTAL (final after fix 3/3)]
- 1936.11.19: Assign the newly completed military factory to the production lines [APPROXIMATED; production: EXPERIMENTAL (final after fix 3/3)]
- 1937.10.6: Expect an arms_factory to complete [APPROXIMATED; construction: EXPERIMENTAL (final after fix 3/3)]
- 1937.10.7: Assign the newly completed military factory to the production lines [APPROXIMATED; production: EXPERIMENTAL (final after fix 3/3)]
- 1938.8.24: Expect an arms_factory to complete [APPROXIMATED; construction: EXPERIMENTAL (final after fix 3/3)]
- 1938.8.25: Assign the newly completed military factory to the production lines [APPROXIMATED; production: EXPERIMENTAL (final after fix 3/3)]
- 1939.7.12: Expect an arms_factory to complete [APPROXIMATED; construction: EXPERIMENTAL (final after fix 3/3)]
- 1939.7.13: Assign the newly completed military factory to the production lines [APPROXIMATED; production: EXPERIMENTAL (final after fix 3/3)]
- 1939.9.1: Expected force on the war date (no combat prediction) [APPROXIMATED; production: EXPERIMENTAL (final after fix 3/3)]
- date UNRESOLVED: Create the division template division-f19e88fe716322bf (infantry) [UNRESOLVED; design_availability: EXPERIMENTAL]
- date UNRESOLVED: Create the division template division-2e4924a2522b1713 (infantry) [UNRESOLVED; design_availability: EXPERIMENTAL]

## Unresolved (aggregated)

- [construction] {"production_speed_industrial_complex_factor": "-0.3", "production_speed_arms_factory_factor": "-0.3", "conversion_cost_civ_to_mil_factor": "0.3", "conversio...
- [construction] infrastructure construction-speed effect
- [construction] conditional, scripted, country-leader-trait, dynamic and state construction modifiers
- [construction] conditional, event, decision, leader-trait, dynamic and state building-slot modifiers, and those gained after the start
- [technologies] ["aa_lmg", "bba_early_transport_plane", "early_fighter", "early_transport_plane", "engines_1", "iw_small_airframe"]
- [technologies] ["basic_light_tank", "gwtank"]
- [technologies] ["basic_light_tank_chassis", "gwtank_chassis"]
- [technologies] ["early_destroyer", "early_submarine"]
- [technologies] ["basic_battery", "basic_depth_charges", "basic_naval_mines", "basic_ship_hull_submarine", "basic_torpedo", "early_ship_hull_light", "early_ship_hull_submari...
- [technologies] ["advisors", "country leader traits", "tech sharing", "design teams and MIOs", "conditional or scripted bonuses", "add_tech_bonus blocks without passed focus...
- [technologies] {"factor": 2, "lower": "progress/day = 1/(1 + F*y(t)), y re-evaluated continuously", "upper": "duration = base_days*(1 + F*ceil(y(start))), start may wait fo...
- [technologies, land] technologies gained from focuses, events, decisions, tech sharing or capture are not added
- [technologies, land] research beyond the given targets (idle slots) is not modelled
- [land] no buildable armor design on chassis class(es) ['light'] for this technology/DLC set
- [land] no buildable armor design on chassis class(es) ['medium'] for this technology/DLC set
- [land] sub-units left out, equipment has no unlocked variant: ["anti_tank_brigade: ['anti_tank_equipment']", "rocket_artillery_brigade: ['rocket_artillery_equipment...
- [land] combat ranking does not model generals, doctrines and combat tactics; air support and air superiority
- [land] combat ranking does not model planning, entrenchment, experience, supply, weather, rivers and forts
- [land] combat ranking does not model strategic movement, speed advantages, breakthroughs on the map, and multi-battle attrition
- [land] combat ranking does not model manpower, resources, training time and production-efficiency cost of each template (only equipment IC is equalised)
- [land] combat ranking does not model mixed forces: each side fields one template; enemy composition and AI behaviour
- [land] [{"value": ["aa_lmg", "bba_early_transport_plane", "early_fighter", "early_transport_plane", "engines_1", "iw_small_airframe"], "status": "UNRESOLVED", "note...
- [land] the tank designs are not inserted into the armor division templates: modular tank sub-units need a design and are left out of the division candidate pools
- [land] doctrines, ideas, MIO/design-company bonuses, Army-XP costs and other country stat modifiers are not applied
- [land] tank designs are ranked by a single stat, not by simulated combat
- [land, air, navy] conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them with --assume-technologies if wanted
- [air] no buildable fighter design for this technology/DLC set
- [air] MIO, doctrine and other equipment modifiers are not applied
- [navy] no ship_hull_light hull unlocked by this technology set
- [navy] MIO, doctrine, refit and other equipment modifiers are not applied
- [production] production modifiers gained after the start, and leader-trait, advisor, MIO, balance-of-power, dynamic, state and conditional production modifiers
- [production] start-of-game production lines and stockpiles
- [production] exact-track v0.90 factory-efficiency provenance
- [focus] {"focus": "ROM_institute_royal_dictatorship", "conditions": ["available", "bypass"]}
- [focus] {"focus": "ROM_revise_the_constitution", "conditions": ["available", "bypass"]}
- [focus] {"focus": "ROM_flexible_foreign_policy", "conditions": ["available", "bypass"]}
- [focus] {"focus": "ROM_appoint_german_friendly_government", "conditions": ["available", "bypass"]}
- [focus] {"focus": "ROM_iron_guard", "conditions": ["available", "bypass"]}
- [focus] {"focus": "ROM_force_abdication", "conditions": ["available", "bypass"]}
- [focus] design_availability dates do not include focus rewards
- [design_availability] null
- [design_availability] null
- [design_availability] null
- [design_availability] technologies gained from focuses, events, decisions, tech sharing or capture are not added; technology allow / DLC conditions not evaluated
