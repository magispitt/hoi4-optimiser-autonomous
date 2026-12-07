# Force for date: SOV, war date 1939.9.1

**PLANNING_APPROXIMATION**, not exactness evidence (schema `force_for_date/1`). Every stage keeps its own value tags; trust status is read from `tools/approx/README.md`.

## Stages and trust status

- construction: construction_plan -> EXPERIMENTAL (final after fix 3/3)
- technologies: tech_at_date -> EXPERIMENTAL
- land: land_force_design -> EXPERIMENTAL (fix 1/3 done)
- air: air_designs -> EXPERIMENTAL (fix 2/3 done)
- navy: ship_designs -> EXPERIMENTAL (fix 2/3 done)
- production: production_plan -> EXPERIMENTAL (final after fix 3/3)

## Industry by the war date

- {"civilian_factories": 46, "military_factories": 49} [APPROXIMATED]
- free shared building slots 331 on 1939.9.1; no stall for lack of slots [APPROXIMATED]

## Technologies by the war date

- 17 technologies [APPROXIMATED]

## Recommended designs

- division infantry: [{'artillery': 1, 'artillery_brigade': 4, 'infantry': 4}, {'artillery_brigade': 4, 'infantry': 4, 'military_police': 1}] [stats SOURCE_DERIVED]
- tank light: none buildable [UNRESOLVED] [stats SOURCE_DERIVED]
- tank medium: none buildable [UNRESOLVED] [stats SOURCE_DERIVED]
- air fighter: none buildable [UNRESOLVED]
- ship destroyer: none buildable [UNRESOLVED]

## Production by the war date

- candidates: {"role": "infantry", "template_id": "division-f19e88fe716322bf", "candidates": ["artillery_equipment_1", "infantry_equipment_1"]}
- artillery_equipment_1: share 0.653979239, units 17522 [APPROXIMATED]
- infantry_equipment_1: share 0.346020761, units 64896 [APPROXIMATED]

## Unresolved (aggregated)

- [construction] {"production_speed_industrial_complex_factor": "-0.3", "production_speed_arms_factory_factor": "-0.3", "conversion_cost_civ_to_mil_factor": "0.3", "conversio...
- [construction] ["SOV_genrikh_yagoda"]
- [construction] infrastructure construction-speed effect
- [construction] conditional, scripted, country-leader-trait, dynamic and state construction modifiers
- [construction] ["SOV_genrikh_yagoda"]
- [construction] conditional, event, decision, leader-trait, dynamic and state building-slot modifiers, and those gained after the start
- [technologies] ["aa_cannon_1", "aa_lmg", "air_torpedoe_1", "aircraft_construction", "basic_medium_airframe", "basic_small_airframe", "bba_early_transport_plane", "early_bom...
- [technologies] ["basic_light_tank", "gwtank"]
- [technologies] ["basic_light_tank_chassis", "engine_tech_1", "engine_tech_2", "gwtank_chassis", "improved_light_tank_chassis"]
- [technologies] ["basic_submarine", "early_battlecruiser", "early_battleship", "early_destroyer", "early_heavy_cruiser", "early_light_cruiser", "early_submarine", "transport"]
- [technologies] ["basic_battery", "basic_depth_charges", "basic_light_battery", "basic_naval_mines", "basic_ship_hull_cruiser", "basic_ship_hull_light", "basic_ship_hull_sub...
- [technologies] ["armored_car1"]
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
- [land] [{"value": ["aa_cannon_1", "aa_lmg", "air_torpedoe_1", "aircraft_construction", "basic_medium_airframe", "basic_small_airframe", "bba_early_transport_plane",...
- [land] the tank designs are not inserted into the armor division templates: modular tank sub-units need a design and are left out of the division candidate pools
- [land] doctrines, ideas, MIO/design-company bonuses, Army-XP costs and other country stat modifiers are not applied
- [land] tank designs are ranked by a single stat, not by simulated combat
- [land, air, navy] conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them with --assume-technologies if wanted
- [air] no buildable fighter design for this technology/DLC set
- [air] MIO, doctrine and other equipment modifiers are not applied
- [navy] no ship_hull_light hull unlocked by this technology set
- [navy] MIO, doctrine, refit and other equipment modifiers are not applied
- [production] ["SOV_genrikh_yagoda"]
- [production] production modifiers gained after the start, and leader-trait, advisor, MIO, balance-of-power, dynamic, state and conditional production modifiers
- [production] start-of-game production lines and stockpiles
- [production] exact-track v0.90 factory-efficiency provenance
