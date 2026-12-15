# V01a - Scripting feasibility for controlled in-game experiments

Task V01a, 2026-12-15. Applies to the pinned HOI4 **1.19.2** files (`baseline/v089/project/HOI4 basic information.zip`). The owner's installed game has since updated (V02): everything below is a statement about 1.19.2 *files*, not about the owner's current executable.

## What this document does and does not establish

Five levels are kept separate (owner directive 2026-12-15, section "Validation classifications"):

| Level | Status after V01a |
|---|---|
| 1. Static validation | Done for this study only: syntax of each mechanism was located in the pinned files (file:line below). Nothing was parsed by the game. |
| 2. Installation | Not executed. No mod exists yet (V01b). |
| 3. In-game execution | Not executed. Scheduled sessions cannot launch HOI4. |
| 4. Evidence collection | Not executed. No observation was made. |
| 5. Model validation | Not executed. No prediction has been compared with the game. |

**Verdict vocabulary.** `VERIFIED_IN_FILES` means the construct appears, with the syntax shown, in the pinned vanilla script tree or its in-tree documentation. It does **not** mean the effect behaves as assumed, that it works in the context a mod would call it from, or that its runtime result equals what a human-played game produces. `NEEDS_IN_GAME_CHECK` means no usable example exists in the pinned files, so the owner's first smoke test (V01b) must confirm it. `NOT_SCRIPTABLE` means no mechanism was found and the owner or the AI must do the step by hand. The pinned archive holds `common/`, `history/`, `events/`, `map/`, `interface/` and localisation; it does **not** contain the game's generated effect/trigger reference (`script_documentation`), so argument lists and scope rules for effects were taken from the vanilla usages, not from an authoritative reference.

Paths are inside the archive. Examples are first matches, not exhaustive lists.

## A. Setting up initial conditions

| ID | Mechanism | Verdict | Evidence (archive path:line) | Possible influence on measured mechanics |
|---|---|---|---|---|
| S01 | Create units directly (`create_unit = { ... }`) | VERIFIED_IN_FILES | `common/national_focus/poland.txt:3649` | Created divisions start with stock strength/org/equipment-fill rules that may differ from OOB-loaded divisions. Initial equipment fill and experience must be recorded by the observer, not assumed. |
| S02 | Order of battle: `division_template = {...}` blocks and unit placement with `location = <province>` in `history/units/*.txt`; applied with `set_oob = "<file>"` / `load_oob = "<file>"` | VERIFIED_IN_FILES | `history/units/PAR_1939.txt:1` (template), `:22` (`location = 2152`); `history/countries/CHI - China.txt:7` (`set_oob`); `history/countries/RKH - Bohmen Mahren.txt:111` (`load_oob`) | Gives the exact composition and starting province, so it is the preferred route for LAND experiments. Divisions appear with the game's initial fill, which depends on the stockpile at load. |
| S03 | Equipment stockpile (`add_equipment_to_stockpile = { type amount }`) | VERIFIED_IN_FILES | `history/countries/CHI - China.txt:51`; `history/countries/RAJ - British Raj.txt:521`; `common/national_focus/poland.txt:14512` | Directly sets equipment available; combat equipment-loss experiments must also record manufacturer/variant and any stockpile left over. |
| S04 | Equipment variants (`create_equipment_variant = { ... }`) | VERIFIED_IN_FILES | `history/countries/SPM - Sardinia Piedmont.txt:129` | Lets a lab design be reproduced exactly; module lists must come from the lab's designer output. Whether the game accepts a design whose modules are not yet researched needs a check. |
| S05 | Technologies (`set_technology = { tech = 1 }`) | VERIFIED_IN_FILES | `history/countries/KEN - Kenya.txt:6`, `:47` | Deliberately set variable; also unlocks equipment and may change research bonuses, so it is an independent variable for RES experiments, a controlled one elsewhere. |
| S06 | Ideas / laws as controlled modifiers (`add_ideas = { ... }`) | VERIFIED_IN_FILES | `history/countries/SPM - Sardinia Piedmont.txt:8`; `history/countries/CHI - China.txt:385` | Vanilla ideas carry their own side effects; an experiment-specific modifier requires a mod-defined idea (a mod file, not a vanilla edit). Any mod-defined modifier must be documented as an experimental variable. |
| S07 | Dynamic modifiers on states/countries (`add_dynamic_modifier`) and variables | VERIFIED_IN_FILES | `history/states/835-Haraghe.txt:18`, variables at `:11-13` (`set_variable`) | Allows an isolated, named modifier (for IND-005 stacking, RES-004). It is a mod-added intervention and must be listed in the experiment's `interventions`. |
| S08 | Start war: `declare_war_on = { target type }`, `add_to_war`, `create_wargoal` | VERIFIED_IN_FILES | `history/countries/ITA - Italy.txt:487`; `common/national_focus/portugal.txt:3303` (`add_to_war`); `common/national_focus/poland.txt:2834` (`create_wargoal`) | A war makes both sides' war-time modifiers (war support, mobilisation, stability) apply; note them. Many vanilla scripts guard `declare_war_on` with `can_declare_war_on`. |
| S09 | Start date and country: `common/bookmarks/*.txt` fields `date`, `default_country`; rules in `common/game_rules/00_game_rules.txt` | VERIFIED_IN_FILES | `common/bookmarks/blitzkrieg.txt:1-8`; `common/game_rules/00_game_rules.txt:24` (`allow_wargoals = {`) onward | A mod bookmark can fix date and playable country. Game rules change AI and diplomacy behaviour and are recorded as environment, not as manipulated variables. |
| S10 | Commanders (`create_corps_commander`, `create_field_marshal`, traits) | VERIFIED_IN_FILES | `history/countries/PAK - Pakistan.txt:175`; `common/national_focus/spain.txt:5705` | Leader skill and traits enter combat; LAND-010 manipulates them, other families must create units without leaders. |
| S11 | Economy setup: `add_equipment_production`, `add_building_construction`, `set_research_slots`, `add_tech_bonus`, `add_resource`, `add_political_power` | VERIFIED_IN_FILES | `common/national_focus/iceland.txt:933`; `common/national_focus/poland.txt:109`, `:40`, `:465`; `history/countries/SPM - Sardinia Piedmont.txt:5`; `history/countries/CUB - Cuba.txt:50` | Lets IND/RES experiments start from a known production line or research slot count. It does not remove other economic activity; the observer must record the whole stockpile and line state. |
| S12 | Date-gated or flag-gated triggers inside events/on_actions (`date > ...`, `set_global_flag`, `has_game_rule`) | VERIFIED_IN_FILES | `common/national_focus/iceland.txt:1516`; `history/countries/CHI - China.txt:702`; `common/national_focus/poland.txt:2021` | Lets one batch hold several experiments, each started by a flag. |
| S13 | Naval OOB (fleets/task forces) and air wings | air wings: VERIFIED_IN_FILES (`history/units/ARG_1936_air_bba.txt:2`, `air_wings = {`); fleets: NEEDS_IN_GAME_CHECK | The pinned `history/units/CHI_1936_sea.txt` contains only the division template syntax in the portion examined; no fleet/task-force block was found by `grep` in the pinned `history/units`. | Naval experiments (NAVAL-*) stay unproven until fleet creation is checked in game or the vanilla navy files are supplied. |
| S14 | Unit positioning at run time, attack orders, battle start | NOT_SCRIPTABLE (no effect found; `start_border_war`/`force_attack` do not appear in the pinned files) | Starting provinces are fixed only by `location =` in an OOB (S02). | Combat must be triggered by the owner's order or by AI behaviour, so battle timing, terrain and reinforcement are *outcomes*, not controls. This is the main source of owner effort. |
| S15 | Pause AI / disable AI behaviour | NEEDS_IN_GAME_CHECK | `add_ai_strategy` is present (`common/national_focus/poland.txt:6234`) and `is_ai = no` is used (`:8152`) but no verified way to freeze the AI. | An AI that acts during an experiment is an uncontrolled variable. |

## B. Observing outcomes

| ID | Mechanism | Verdict | Evidence | Notes |
|---|---|---|---|---|
| O01 | `log = "text"` effect writes a line; variables can be interpolated with `[?var]` | VERIFIED_IN_FILES for plain text (`common/scripted_effects/RAJ_GOE_scripted_effects.txt:670`, `common/scripted_effects/INS_scripted_effects.txt:1617`) and for variable interpolation (`common/national_focus/india_goe.txt:8779`: `log = "INFRA BUILT: [?ROOT.agcoop_infra_build_counter]"`). Log destination and file name (assumed `game.log` or `effects.log` in the user documents folder) NEEDS_IN_GAME_CHECK. | The principal automatic observation channel for anything stored in a variable or game value. |
| O02 | Periodic hooks: `on_startup`, `on_daily`, `on_weekly`, `on_monthly`, plus per-tag `on_daily_TAG` | VERIFIED_IN_FILES | `common/on_actions/_documentation.md:8-14`; `common/on_actions/00_on_actions.txt:2` (`on_startup`), `:5762` (`on_daily_GER`) | Enables one-line-per-day logging of daily production, stockpile, research progress. A mod's own `on_actions` file merges with vanilla; whether mod on_actions files with the same name are merged or replaced must be checked. |
| O03 | Combat-related hooks: `on_army_leader_won_combat`, `on_army_leader_lost_combat`, `on_army_leader_daily` | VERIFIED_IN_FILES | `common/on_actions/_documentation.md:77-79` | Fire only when a leader exists, and give outcome, not per-day strength/organisation. For LAND experiments, a commander must be assigned (a manipulated variable). |
| O04 | Periodic effects reading game values (`check_variable`, `add_to_variable`, `set_variable`, scripted triggers such as manpower, stockpile counts) | VERIFIED_IN_FILES for variable arithmetic (`common/national_focus/poland.txt:75`; `common/scripted_effects/RAJ_GOE_scripted_effects.txt:275`); which combat or production statistics are readable as triggers/variables is NEEDS_IN_GAME_CHECK | The pinned files hold no listing of readable statistics. | Per-division organisation, strength, and equipment during battle are not known to be readable from script. |
| O05 | Autosaves and manual saves, converted by `workspace/campaign` `binary_save_import.py` (melted saves) and `tools/approx/save_summary.py` | Existing tooling; INSTALLATION of saves is owner-run | `tools/approx/save_summary.py:92` (`melt_binary`), `:166` (`summarize`) | Before/after saves give stockpile, factories, production lines, research and diplomatic state. Per-battle combat detail is not known to be in a save beyond division state at save time (NEEDS_IN_GAME_CHECK). |
| O06 | Console commands and debug launch options | NEEDS_IN_GAME_CHECK | Not in the pinned files (they are executable features). | Possibly useful for `tdebug`, speed control, and spawning; none is assumed. |
| O07 | Screenshot/UI-statistics (division stats, combat view) | Manual only | Existing CAPTURE_BACKLOG procedures. | Lowest preference (directive: prefer automatic collection). |
| O08 | Random seed | NEEDS_IN_GAME_CHECK | No scripting access to the combat random seed was found. | Treat stochastic outcomes as samples; plan repetitions from variance (directive section 8). |

## C. Experimental-integrity classification

Each mod intervention must be placed in one class in the experiment's `interventions`:

1. **INITIAL_CONDITION**: needed to put the game in a known state (S01-S08, S10, S11). It must not change a vanilla formula.
2. **MANIPULATED_VARIABLE**: the quantity the experiment varies (S05 technologies, S06/S07 modifiers, S10 commander).
3. **OBSERVATION**: logging hooks (O01-O04). Logging itself should not alter game state; an `on_daily` hook costs performance only. This must be confirmed (NEEDS_IN_GAME_CHECK).
4. **UNAVOIDABLE_SIDE_EFFECT**: e.g. war-time modifiers after `declare_war_on`, the gaps S14/S15 leave. These are written into `known_limitations`.

No defines, damage tables or combat formulas are overwritten. A defines override that is needed only to speed up an experiment is out of scope and would turn the experiment into a non-vanilla measurement.

## D. What this implies for the first experiments

| Experiment | Setup | Observation | Verdict |
|---|---|---|---|
| IND-001, IND-002, IND-003 (production tick) | S03, S11, S09 (all VERIFIED_IN_FILES) | O02 daily log of equipment stockpile/efficiency (readable game values NEEDS_IN_GAME_CHECK); fall back to before/after saves (O05) | Most promising; first target of V01b. |
| IND-005 (construction stacking) | S07, S11 | O02 + O05 | Promising. |
| RES-001..004 | S05, S11 (`set_research_slots`, `add_tech_bonus`) | O05 and O02 for completion dates | Promising; research progress readability NEEDS_IN_GAME_CHECK. |
| LAND-001, 007 | S02/S01, S03, S08 | O03 needs a commander; otherwise before/after saves, screenshots | Partly automatic. Battle start is manual (S14). |
| CAS-001..006 | S02 + air wings (S13) | Per-day division strength is not known to be scriptable; saves or screenshots | Hardest; owner effort high. |
| AIR-*, NAVAL-* | S13 | Unknown | NEEDS_IN_GAME_CHECK before any claim. |

## E. Open in-game checks the V01b smoke test must answer

1. Where does `log =` write, and does `[?var]` interpolation work for country-scope variables from `on_daily`?
2. Are production efficiency, equipment stockpile, research progress and factory counts readable as variables or triggers? (If not, only saves remain.)
3. Does a mod `on_actions` file add to, or replace, vanilla hooks?
4. Can a naval OOB or `create_ship`-style effect create fleets? Do aircraft wings placed by OOB reach airbases as assumed?
5. Does a testing playset (descriptor `dependencies`, a bookmark `default_country`, a flag) keep ironman/achievement flags off and leave normal saves untouched?
6. Can AI behaviour be frozen for the experiment country (S15)?

None of these was answered in V01a.
