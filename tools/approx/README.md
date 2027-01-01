# tools/approx — planning-approximation tools

**Every output here is `PLANNING_APPROXIMATION`.** These tools answer HOI4 planning questions now from the pinned 1.19.2 game files (`baseline/v089/project/HOI4 basic information.zip`, read-only). They are never exactness evidence, and they never write to or feed back into certified v0.89, frozen designers/simulators, exact owners, evidence or audits. See `ROADMAP.md`, "Usefulness-first approximation track".

Each value carries a status:

- `SOURCE_DERIVED`: read directly from game files, or arithmetic on such values.
- `APPROXIMATED`: a named simplification was applied (the note names it).
- `UNRESOLVED`: the source has logic the tool does not evaluate. It is listed, never assumed true or false.

## Trust status (trusted-tool bar, `ROADMAP.md`)

A tool is `TRUSTED` only when it has been checked against a real reference, has written known limitations, and no reference contradicts its output. The three-fix-task limit was removed by the owner directive of 2026-12-07 (ROADMAP.md "Trusted-tool bar"): further fix work depends on expected usefulness, evidence and opportunity cost; a tool still contradicted stays `EXPERIMENTAL`. "final after fix 3/3" notes below record history, not a ban on further fixes. Every tool is `EXPERIMENTAL` until a check says otherwise.

| Tool | Status | Reference check | Known limitations |
|---|---|---|---|
| `milestone_a` | EXPERIMENTAL | M004: benchmark of the force_for_date recommendation against baseline forces in the certified Land Combat Simulator on held-out seeds, and the `readiness.json` gate. No outcome reference exists for the real game. | One template per side, no tactics, planning, supply, air or movement; three held-out seeds; opponents are the enemy-force estimate; a baseline that is illegal or not simulable at the date is excluded and listed. See "Milestone A benchmark and product-readiness gate". |
| `focus_index` | EXPERIMENTAL | none yet | Tree selection is lexical; `available` / `bypass` / `allow_branch` and weights are not evaluated. |
| `focus_path` / `focus_check` | EXPERIMENTAL (fix 2/3 done) | `focus_check` (X059): base days of every indexed focus, and route totals of the checked focuses, equal `cost` x `NFocus.FOCUS_POINT_DAYS` re-read from source; the frozen UK snapshot's current-focus progress lies within its duration (a bound only). No focus duration or completion date is observed. | Greedy OR-group choice (on base days); peace/war FOCUS_PROGRESS defines applied (both 1 in the pinned files, read as progress per day, APPROXIMATED); no focus-speed modifier key found (X087), so none applied; scripted focus-cost reductions (`reduce_focus_completion_cost`) not applied; conditions UNRESOLVED; the save's progress unit is undocumented (read as days, APPROXIMATED); completion dates NOT_COMPARABLE. |
| `focus_rewards` | EXPERIMENTAL | none yet | Lexical extraction of selected effect kinds only; conditional, random, scoped and scripted effects UNRESOLVED; focus `available`/`bypass` and events not evaluated. |
| `decision_rewards` | EXPERIMENTAL | none yet | Lexical reach by tag (allowed/visible/available text, id prefix); conditions never evaluated; only user-selected decisions (`--decisions ID@DATE`) are applied, and only their unconditional `complete_effect` rewards; non-literal costs UNRESOLVED; re-enable timers and duration not applied; PP cost deducted only from the X053 pool (`--target-law`). |
| `focus_branch` | EXPERIMENTAL | none yet | Ideology effects matched lexically; conditional and scripted effects not followed. |
| `country_start` | EXPERIMENTAL | `country_start_check` (X052; fix 2/3 done, X078): no field comparable with the repository fixture (NO_REFERENCE), by default or with `--dlc all`. | By default `if` / DLC blocks and country-scope blocks are not applied; `--dlc` / `--game-rule` evaluate only DLC and declared game-rule limits (other limits UNRESOLVED), and country-scope blocks in country history stay unapplied; default laws APPROXIMATED; transfers by effects not followed. Not checked against any real save: the fixture is dated 1936.5.1 and has no states block, so owned states and factories have no reference (the X092 states-block reading is exercised only on synthetic test saves). |
| `country_start_check` | EXPERIMENTAL | itself a check; PASS / CONTRADICTION paths exercised only on synthetic test saves | Compares only at a 1936.1.1 save; owned states, factories and dockyards need a save states block (read by an APPROXIMATED reader, tested only on synthetic saves) and are otherwise NOT_COMPARABLE; the save lists laws and ideas together and may omit default laws. |
| `tech_index` / `tech_path` | EXPERIMENTAL | none yet | Parent OR-choice greedy; base days without research-speed modifiers; `allow` UNRESOLVED. |
| `tech_schedule` | EXPERIMENTAL (final after fix 3/3) | Documented define formula: base days = `research_cost` × `NTechnology.BASE_TECH_COST`, divided by the research-speed multiplier floored at `MIN_RESEARCH_SPEED`; a hand-computed one-technology case matches. `tech_check` (X042; re-run after X061) against the accepted pre-turn ENG snapshot (1940.3.8): **cost model PASS** (62/62 completed technologies' `research_points` = `research_cost` × 110; 5 in-progress projects within [0, base days)); **speed CONTRADICTED** (X061 multiplier 1.24 = ideas/laws +0.12 and completed technologies +0.12; no idea category bonus matches the five projects; observed `points_factor` 1.34, 1.34, 1.83, 1.84 and 2.51745; residual +0.10, +0.10, +0.59, +0.60 and +1.27745; reading of `points_factor` as a daily point multiplier is APPROXIMATED); none of the 10 referenced leader/adviser traits carries a research modifier; throughput UNRESOLVED (≥ 2.09 with the 4 start slots or ≥ 1.67 with the 5 busy slots would be needed if every dated completion was researched, versus 1.24). | The residual is UNRESOLVED (candidates, not applied: tech sharing, design teams/MIOs, conditional or dynamic modifiers); design-team share of points equals `design_team_bonus` (4/4) but is not applied. Applies `research_speed_factor` of ideas/laws and technologies, idea `research_bonus` by category, `--research-speed-bonus`, and focus rewards only when passed in; additive stacking assumed. Law or idea changes after the start without a focus route, advisers and leader traits are not applied; a route technology's speed bonus reaches only technologies later in route order. Ahead-of-time penalty given only as two bounds because the source does not state its time measure. No further fix tasks are queued (trusted-tool bar: 3 fixes done). |
| `construction_table` | EXPERIMENTAL | none yet | Slot modifiers not applied; construction output per factory UNRESOLVED. |
| `construction_plan` | EXPERIMENTAL (final after fix 3/3) | `construction_check` against the frozen UK midnight-tick saves: **tick, line cap, fill order and cost PASS; speed CONTRADICTED** (unchanged after fixes 2 and 3). Fix 3 (X041) re-reads, per observed line, the `production_speed_buildings_factor` / `production_speed_<building>_factor` of the snapshot's 26 active ideas and its completed technologies (arms factory: ideas +0.3, technologies +0.3; coastal bunker: ideas +0.25, technologies +0.3), the infrastructure construction effect (`INFRA_MAX_CONSTRUCTION_COST_EFFECT` = 1 scaled by state history infrastructure / `state_max` 5: London +1.0, Suez +0.6) and the snapshot's state dynamic modifiers (none). The implied multiplier over `BASE_FACTORY_SPEED` falls from ×4.25 / ×3.1 to a **residual ×1.328 (arms factory) and ×1.25 (coastal bunkers)** under multiplicative stacking (×1.63 / ×1.44 additive). | Residual speed ×1.25–1.33 unexplained, so planned construction is too slow by roughly that factor; candidate causes (not applied): leader/adviser/MIO traits, `cic_construction_boost_factor`, targeted state modifiers, infrastructure built since 1936 and the infrastructure curve. Stacking rule UNRESOLVED; the plan itself still applies only start idea/law/technology modifiers (infrastructure not applied in the plan); trade ignored; per-state slot formula and placement order APPROXIMATED (X069), not covered by this check. No further fix tasks are queued (trusted-tool bar: 3 fixes done). |
| `law_path` | EXPERIMENTAL | Fix 1/3 (X090, `law_pp_check`): against the frozen ENG save receipts the net change across one date change is 1.16 while the modelled daily gain for the same ideas is 2.0: **CONTRADICTED**. | Political power tick period UNRESOLVED (define comment says weekly; read as daily); daily gain contradicted by the one comparable observation (spending in that interval not attested either way; the cause of the difference is not identified and nothing was fitted); law conditions, other spending and most political power modifiers UNRESOLVED. |
| `law_pp_check` | EXPERIMENTAL | Define value equals an independent re-read; observed values equal the cited receipt fields (regressions; X090). | One country, one date change, ENG receipts of 1940-03-07/08 only; compares net change, so spending cannot be separated. |
| `resources` | EXPERIMENTAL (fix 1/3 done) | Fix 1/3 (X093, `resources_check`): ENG 1940.3.8 is NOT_COMPARABLE for all six resources; the accepted snapshot records only subject resource transfers (none for chromium), no domestic totals. | Domestic state resources with idea/law/technology modifiers only; infrastructure and supply bonuses, trade, exports and shortage effects not modelled; per-factory demand is a named reading. |
| `resources_check` | EXPERIMENTAL | itself a check; PASS / CONTRADICTED paths exercised only on synthetic reference rows. | One country and date; the frozen binary saves are not decoded, so whatever totals they hold stay unread. |
| `opening_plan` | EXPERIMENTAL | none yet | Inherits its three components' limitations; only unconditional focus rewards are applied across tracks (X050), other cross-track interactions UNRESOLVED. |
| `tech_at_date` | EXPERIMENTAL | none yet | Inherits `country_start` and `tech_schedule` limitations; only the given research targets are scheduled (idle slots not modelled); technologies from focuses, events, decisions, sharing or capture not added. **M014 (2026-12-09):** `build_report(..., dlcs=[...], game_rules=...)` reads the start technologies in `country_start`'s declared mode (has_dlc if/else_if chains evaluated for the declared names; `--declared-dlcs` of `force_for_date` and the new `start_dlcs` argument of the tank, air, ship, division and land design stages pass the set). Cause verified: GER at 1936.1.1 holds 14 start technologies with no declared set (65 DLC-gated ones UNRESOLVED) and 55 with `--dlc all`; its tank_chassis, airframe and ship-hull technologies sit in `has_dlc` blocks, so R007/R008/R009's 'no chassis, airframe or hull' came from the undeclared read. Undeclared runs are unchanged. **M014d (2026-12-09):** the enemy side is covered: `division_combat.enemy_opponents`, `enemy_force.build_report(start_dlcs=)` / `--declared-dlcs`, `force_for_date.ai_enemy_estimate` / `ai_enemy_opponents` and the Milestone A benchmark read the enemy's start technologies under the same declared set (undeclared runs byte-identical). Production-stage tank-line technology dates are unchanged; `vs_enemy`, `vs_domains`/`production_table.date_technologies`, `division_matchup`, `naval_matchup` and `land_stat_check` still read undeclared (see the M014d section). |
| `designer_bridge` / `air_designs` | EXPERIMENTAL (fix 2/3 done) | Air Designer v0.8 golden suite (10 + 1) passes through the bridge on the verified compiled data, and the bundle's own 86-test suite passes on the reconstruction. `air_stat_check` (X039) on six small-airframe fighter designs (the compendium's 1936 long-range, 1940 short- and long-range templates plus three one-module variants): 35 airframe direct-read fields, 25 small-airframe generation values (compendium `.md` §2.7), 5 drop-tank / internal-fuel range checks (§2.12) and 9 compendium template values (§2.10, at the cited precision) all AGREE; **excess-thrust agility CONTRADICTED**: the compendium (§2.8, "Excess thrust above weight adds agility") and `THRUST_WEIGHT_AGILITY_FACTOR` = 0.5 say a thrust surplus adds agility, but the designer gives equal agility (40) to two designs that differ only in an agility-free engine with surpluses 5 and 0. Ranking itself has no reference (the R004 combat default is simulated, not checked against the game). Fix 2/3 (X073, `--thrust-agility`): an APPROXIMATED post-designer overlay (designer agility + 0.5 × max(0, thrust − weight)); the `air_stat_check --thrust-agility` re-run gives 42.5 vs 40 for the surplus 5 / 0 pair. That AGREE is by construction, not independent verification; the designer itself stays CONTRADICTED. | Designer agility (the default output) omits the excess-thrust bonus (agility, and anything ranked on it, may be understated for over-engined designs); module stacking, archetype inheritance and mission-specific stats are UNRESOLVED (no documented rule; the (base + Σadd) × (1 + Σmultiply) candidate is APPROXIMATED information); only small airframes checked. Inherits `tech_at_date` limitations; DLC set assumed (default By Blood Alone); generation bounded by `--limit` (Pareto over the generated prefix when the bound is hit); combat ranking (default) is air-superiority only against a small reference set; MIO, doctrine and other equipment modifiers not applied. |
| `designer_bridge --verify land` | EXPERIMENTAL | Bundle 03 sha256 matches the manifest; the Land Designer's own tests minus the two golden suites (187 pass, 1 golden-dependent test deselected) and the bundled examples (9/1 infantry stats reproduced exactly) pass on the reconstruction; the full compiled data equals bundle 04 without `lossless`. Tank 19/19 and division 27/27 goldens `UNRESOLVED` (corpora unrecoverable). | No per-file hashes in bundle 03; terminal newlines not certifiable; no golden validation. |
| `ship_designs` | EXPERIMENTAL (fix 2/3 done) | Ship Designer v0.5 goldens (11/11 + 2/2) pass through the bridge on the verified compiled data; the bundle's own suite passes on the reconstruction except two tests that read the author's absolute `/mnt/data` path (their content is the golden replay above). `ship_stat_check` (X040) on the compendium's four 1936 templates (fleet, torpedo and ASW destroyer, submarine; `.md` §1.11): 54 of 55 hull direct-read fields (with `parent`/archetype inheritance), 7 light-battery checks (§1.10) and the second-Torpedo-II rule AGREE; 3 of the 7 cited template values (speed and torpedo attack) AGREE at the cited precision. **Contradictions:** (1) the designer reports submarine reliability 0.0 for `ship_hull_submarine_2`, whose game file sets `reliability = 0.70`; (2) all four cited template ICs (925, 1,045, 995, 594) are 4–7% below the designer (977.5, 1,115.5, 1,058, 618.75); each is reproduced exactly by hull IC × (1 + engine `build_cost_ic` factor) + module IC, whereas the designer scales the whole design IC by the engine factor. Which IC composition HOI4 uses is not documented (UNRESOLVED). Ranking itself has no reference (the R004 combat default is simulated, not checked against the game). Fix 2/3 (X076, `--stat-overlay` / `--ic-composition`): an APPROXIMATED post-designer overlay takes reliability from the hull file (0.70, traced to line) and offers either IC composition; the `ship_stat_check --ic-composition compendium` re-run gives AGREE for the submarine reliability and all four template ICs. Those AGREEs are by construction, not independent verification; the designer itself stays CONTRADICTED. | Designer reliability of `ship_hull_submarine_2` (and possibly other hulls with a repeated key) is wrong; design IC may be overstated by 4–7% on engine-equipped 1936 designs if the compendium's composition is the game's; stacking, `add_average_stats`, hull inheritance order and the size of battery speed penalties are UNRESOLVED; only 1936 destroyers and submarines checked. Inherits `tech_at_date` limitations; DLC set assumed (default Man the Guns); generation bounded per hull by `--limit` and by `--max-hulls` (newest first); combat ranking (default) covers one hull type per side and a screened candidate set; MIO, doctrine and refit modifiers not applied. |
| `production_table` | EXPERIMENTAL | `BASE_FACTORY_SPEED_MIL` = 3.5 and `BASE_FACTORY_SPEED_NAV` = 2.0 re-read independently from `00_defines.lua`; air and ship design IC equal direct designer calls. | Archetype inheritance of cost/resources assumed where a record states none; production-cost modifiers not applied; Land tank rows EXPERIMENTAL (goldens unrecoverable) and land availability APPROXIMATED (X034); exact v0.90 factory-efficiency provenance not claimed. |
| `start_oob` | EXPERIMENTAL | Regressions re-read regiments, a division count and a fleet's ship count from `history/units`; no external reference. | Last set_oob per kind assumed to win; DLC-gated selections need `--dlc` (otherwise UNRESOLVED); experience, equipment levels, start production and later losses are not modelled (stockpiles: see `start_stockpile`); template stats come from the Land Designer (goldens unrecoverable). |
| `start_stockpile` | EXPERIMENTAL | Regressions re-read the stockpile type, amount and source line from the raw country history text; no external reference. | Only add_equipment_to_stockpile blocks; variants summed under their archetype; counted in addition to planned production and not deducted for start divisions; no use or losses after the start; DLC-gated blocks need `--dlc`; land-derived values EXPERIMENTAL (Land goldens unrecoverable). |
| `production_plan` | EXPERIMENTAL (final after fix 3/3) | Hand-computed single-line cases match; a pointwise larger nondecreasing factory series never yields fewer units; report output equals the pure simulation (with and without start modifiers). `production_check` against the frozen UK 1940 military and naval lines: **tick and line cap PASS; 1/efficiency growth form PASS (gain × efficiency constant within every multi-factory line); speed, efficiency cap and efficiency-growth magnitude CONTRADICTED** (implied output multiplier over `BASE_FACTORY_SPEED_MIL` ≈ 2.12–2.19, over `BASE_FACTORY_SPEED_NAV` 2.0–2.0625; observed efficiencies up to 100% against the 50% define cap; implied growth multiplier ≈ 2.6–3.0). Re-run after fix 2 (X033): **unchanged** — the evidence carries no idea/law/technology list, so the start modifiers cannot be compared with it. Its new technology ceiling (every `common/technologies` row summed under the plan's additive rule, overstating because exclusive branches are both counted) can reach the military multiplier (2.25 ≥ 2.19) and the cap (110% ≥ 100%), but **not** the naval multiplier (2.0 < 2.0625) or the growth multiplier (1.1 < 3.05), so research modifiers alone do not explain the evidence. Final re-check (X060, fix 3/3) with the modifiers of the observed save state: **speed, efficiency cap and growth still CONTRADICTED** (residual speed ≈ 1.51–1.56 military and 1.43–1.47 naval; observed efficiencies up to 100% against a modified cap of 80%). No further fix tasks. | Fix 2 applies `industrial_capacity_factory` / `_dockyard`, `production_factory_max_efficiency_factor`, `_start_efficiency_factor` and `_efficiency_gain_factor` of start ideas, laws and unconditional start technologies (each traced to file:line; additive stacking and additive efficiency points assumed, APPROXIMATED); `--no-start-modifiers` gives the pre-fix output. Modifiers gained after the start, leader traits, advisors, MIOs, balance of power, dynamic, state and conditional modifiers are not applied; a `--save` start (X056) carries observed lines and stockpile but is unchecked against any later save; efficiency growth scaling APPROXIMATED; start efficiency not checked; one factory-weighted efficiency per line; line unit cost of save designs not mapped to source equipment (UNRESOLVED); resources and trade ignored; dockyards constant at the start count; search objective user-chosen over a bounded grid. |
| `division_eval` / `division_designs` / `land_force_design` | EXPERIMENTAL (fix 1/3 done) | `land_stat_check` (X027) on three generic count templates (9/1, 7/2, 6 infantry + AT + armored car), ROM 1936.6.1: 108 battalion direct-read fields (sub-unit size fields from `common/units/*.txt` that no loadout equipment defines) and 6 division armor/piercing checks against the one compendium-documented rule (value within [mean, max], above the mean when battalion values differ; compendium `.md` §3.3) all AGREE, no contradiction. The certified designer stats themselves are otherwise unchecked. | Every other aggregation (sums, organisation/hardness averages, speed, IC, supply, terrain) and every equipment-derived battalion stat is UNRESOLVED (rule not documented in the compendium), so most stats have no independent reference; Land goldens unrecoverable (HAR-2026-11-30-X014-LAND-GOLDENS); country/doctrine modifiers not applied; equipment choice per date APPROXIMATED (newest variant). `tank_designs` not checked by X027. |
| `design_techs` | EXPERIMENTAL | Also used by `force_for_date --design-availability`. Unlock technologies equal an independent re-read of `enable_equipments` / `enable_equipment_modules` / `enable_subunits` in `common/technologies` (regression); a design whose parts are all unlocked by start technologies is available at the start date; a design needing a scheduled technology is never earlier than that technology's `tech_at_date` completion (upper bound). | Inherits `tech_at_date` limitations (only the user's targets plus the unlock technologies are scheduled; technologies from focuses, events, decisions, sharing or capture not added unless a `--save` start has them); with several unlocking technologies the first-completing one is used; technology `allow` / DLC conditions not evaluated; parts no technology unlocks (e.g. base chassis or always-available equipment) make the design date UNRESOLVED. |
| `training` | EXPERIMENTAL (Land goldens unrecoverable) | Training days equal an independent re-read of `training_time` in `common/units` (regression); ready divisions never exceed equipped or fielded divisions; a war date within the training time of the start gives zero ready new divisions. No reference run. | Division training time = longest sub-unit `training_time`; training starts only once equipment and manpower are allocated and runs at full speed; the training defines are cited but not applied; partial-equipment training, experience effects and start-order-of-battle divisions are UNRESOLVED. Land-derived values stay EXPERIMENTAL. |
| `stat_modifiers` | EXPERIMENTAL | One doctrine value and one MIO trait value re-read from the cited source line with their scope (regression); a tank design and an infantry template list their matching modifiers; unknown ids exit 2. | Selection is user input; triggers, dates, exclusivity, mastery, trait ordering and MIO size UNRESOLVED; MIO `include` merge and design-to-scope matching APPROXIMATED; effects, tactics, `battalion_mult` and country modifiers are not matched; nothing is stacked or applied. |
| `division_designs --modifiers` / `tank_designs --modifiers` / `air_designs --modifiers` / `ship_designs --modifiers` (`modifier_overlay`) | EXPERIMENTAL | An empty modifier file leaves the output byte-equal; a single attack modifier scales only the matched stat in all four designers; the designer's own report keys are unchanged; a rank change is reported (regression). | Additive stacking assumed; division templates apply attack/defence-type stats only, weighted by matching sub-unit share; the combat ranking is not re-fought (overlaid order UNRESOLVED); country, organization, production and terrain modifiers are listed unapplied. |
| `force_for_date` | EXPERIMENTAL | none yet (inherits each stage's status, shown per stage in its output) | Chains its six stages unchanged; inherits all their limitations. Production candidates default to the equipment of the top-ranked template of the first division role (APPROXIMATED); default search bounds are small; no combat model links the land, air and naval sections. M001 (2026-12-07): division templates are ranked by simulated combat by default (`--division-objective`, `--combat-candidates/-runs`, `--seed`, `--terrain`); with `--enemy` the opponents are the `enemy_force` estimate (first tag only when several are given), otherwise the generic reference set; single-stat objectives are explicit options, labelled in the report. Production candidates remain the top template's equipment. M007 (2026-12-09): air missions and ship hulls are ranked by simulated equal-IC combat by default, against the `--enemy` tag's technologies when given (first tag only when several), otherwise the own design pool; `--design-objective stat` keeps the single-stat ranking. A mission or hull the certified kernels cannot rank (e.g. `cas`, `naval`) is listed by its single stat and labelled `UNRESOLVED-combat` with the reason; with nothing buildable no ranking is claimed (the three worked examples and the generalization sample have no buildable fighter or destroyer in their undeclared-DLC runs, so their outputs are unchanged). M002 (2026-12-07): the production objective defaults to `fieldable` (`--objective fieldable`): the factory split maximises the number of complete divisions of the top template fielded on the war date (whole divisions, then the fractional equipment ratio capped by manpower, then weighted units), counting planned production plus the start stockpile (X084) and the manpower limit; the report names the binding constraint (equipment archetype(s), manpower, or both) and the unused surplus per archetype, and prints the search bounds (coarse grid at `--grid-step`, then share-move refinement down to step/16, at most 3000 simulated allocations). `--objective weighted_units` / `ic` stay available; with `--objective-file` or `--save` the default stays weighted units because fieldable does not model them (naming fieldable with either exits 2). Training time is not part of the objective (use `--training`, X086); existing start divisions are not counted (`production_plan --count-start-oob` adds them to a fielded count only); a coarse split is a planning approximation, not an optimum. |
| `pipeline_propagation` (`force_for_date --declared-dlcs`) | EXPERIMENTAL | M003 (2026-12-07): audits the JSON of one `force_for_date` run (ROM, 1939.9.1, regressions): the design stages' technology sets equal the schedule's set on the war date plus the same user assertions; every production line's equipment is unlocked by a technology held at the line start (`design_techs.unlock_index`); start stockpiles are not counted by the plain report (tagged UNRESOLVED) and a fielded section counts them once (`produced + stockpile`); a hand-built divergence is reported with its values, never patched. No outcome reference. | Reports, does not repair. **Known divergence:** by default the land, air and navy stages declare different DLC sets (No Step Back / By Blood Alone / Man the Guns), so `dlc_sets` is listed as a divergence; `--declared-dlcs NAME ...` passes one set to all three stages (default reports unchanged). **M010 (2026-12-12):** `force_for_date` starts each line no earlier than its equipment's date on the design stages' research schedule (`production.lines[].available_from` / `line_start`); waiting factories move pro rata to started lines (idle if none has started, at the line cap, or under a user share cap; `production.equipment_availability` gives the factory-days). Equipment not researched under the plan produces nothing; equipment no technology unlocks and that is not in the start stockpile is UNRESOLVED (e.g. `convoy_1`). The standalone `production_plan` command has no research schedule and still starts every line on the start date. Earlier variants of a late design (e.g. `artillery_equipment_1` while `_2` is being researched) are not added as candidates, so such plans understate what a player could field. Start order of battle is not counted by the plain report. **M014:** `start_technology_dlcs` compares the DLC set the start technologies were read under (`technologies.start_declared_dlcs`) with every design stage's set; a default run (undeclared start read) is reported as the divergence `start_technology_dlcs`, a mismatch is reported with both sets and never reconciled. |
| `generalization_smoke` | EXPERIMENTAL | Committed `generalization_smoke_results.json` regenerates byte-equal; an injected failing stage is ERROR and fails the run (regressions; X064). | Proves only that the `force_for_date` chain runs and fails closed over the sample; **never evidence of plan quality**. 32 of the history-file tags at one war date with small bounds; no save, goal, law or resource options and no declared DLCs or research targets; unresolved items are counted, not listed; per-stage outcomes record that an output exists, not its quality. |
| `branch_compare` | EXPERIMENTAL | A goal compared with itself gives zero differences; differences equal B minus A of the two sides' stage outputs (regressions). No outcome reference. | Inherits `opening_plan` and `force_for_date` limitations; unresolved focus conditions are listed, not evaluated; goals differ only through what the stages model (focus rewards they apply). |
| `strategy_search` | EXPERIMENTAL | A one-candidate search equals a direct `branch_compare` side run byte-for-byte; the top candidate's score is at least every evaluated candidate's; ranking is identical under input permutation; a bound overrun exits 2 with the count (regressions; X079). No outcome reference. | Bounded: only goals x war dates x production splits you give (or `focus_branch` / `conflict_dates` supply) are evaluated, so the best is never the optimal playthrough; the score is not normalised by war date (later dates usually score higher); the enemy-aware split search (X044/X068) is not included; inherits every limitation of `opening_plan` and `force_for_date`. |
| `campaign_plan` | EXPERIMENTAL | A one-war campaign is byte-equal to the direct `force_for_date` run (json and markdown); factories and technologies never decrease between wars; wars out of date order, equal dates, an own-tag enemy or a malformed entry exit 2; the stage-2 stockpile equals stage 1's produced whole units; the merged checklist is date-ordered and round-trips through JSON (regressions; X080). No outcome reference. | Inherits `force_for_date`; carries industry, technologies and produced units forward with no losses (APPROXIMATED); lines restart at start efficiency; only the 1936 ideas and laws are carried; combat losses, territory, captured resources, occupation and between-war focus, decision and law changes are UNRESOLVED; the enemy is recorded, not modelled; land-derived values stay EXPERIMENTAL (Land goldens unrecoverable). |
| `switch_optimiser` (`construction_plan --optimise-switch`, `opening_plan` / `force_for_date --construction-policy auto`) | EXPERIMENTAL | Auto's chosen policy equals the best of the same candidates run explicitly (construction_plan, opening_plan, force_for_date, with and without an objective file); candidate scores are sorted and deterministic with the earlier switch date winning ties; a war date on or before the first candidate month yields `mil-only`, one not after the start exits 2; without the option every existing output is byte-unchanged (regressions; X082). No outcome reference. | Inherits `construction_plan` (speed CONTRADICTED); monthly first-of-month grid only; score is military-factory-days in service up to the war date (or the X043 production objective when `force_for_date` has an objective file and searches the allocation); the `split` policy is not searched; land-derived values stay EXPERIMENTAL (Land goldens unrecoverable). |
| `plan_config` (`--config`, `--write-config` on `force_for_date`, `branch_compare`, `campaign_plan`) | EXPERIMENTAL | A run from the `--write-config` output reproduces the original report byte-for-byte; command-line options override file values; unknown keys, wrong types and bad choices exit 2; a run without either option is byte-unchanged (regressions; X083). No outcome reference. | Plain configuration plumbing: the file is user input, never evidence. Flat file of option names only; `strategy_search` and the other tools do not read it yet; the configuration block is echoed only when `--config` or `--write-config` is used. |
| `force_for_date --checklist` (`playalong`) | EXPERIMENTAL | Actions are ordered by date (undated UNRESOLVED ones last); factory completion and join dates equal `construction_plan` completions (join = completion + 1 day, as `production_plan`); research start dates equal `tech_at_date`'s lower-bound schedule starts; each design action matches a `design_availability` row; every action names its stage, that stage's trust status and its value tag, and carries `legality` UNRESOLVED (regressions). | A re-presentation of the stage outputs, so it inherits all their limitations; the production lines are modelled from the start date (when each equipment becomes legal is not evaluated); no reassignment other than adding new factories at fixed shares; actions starting after the war date are omitted; no action is claimed legal. |
| `plan_progress` | EXPERIMENTAL | Research and military-line observations equal the melted fixture text; synthetic checklists give DONE / DUE / FUTURE / UNRESOLVED as dated; the plan and save files are unchanged (regressions; X072). Not tried on a full campaign save. | Only research starts and military-line creation (game equipment ids) are observable; construction, designs, assignments, dockyard lines and the expected force are UNRESOLVED; factory differences use the states-block reader (owned totals, territory changes included). |
| `province_map` | EXPERIMENTAL | Adjacency is symmetric; one province's row and pixel neighbours equal an independent re-read of `definition.csv` and `provinces.bmp`; state membership equals a regex re-read of `history/states`; listed adjacencies are all present; cached equals fresh (regressions; X074). Not compared with the game's own adjacency. | No wrap-around across the bitmap edges; the effect of `adjacencies.csv` types and adjacency rules (straits, canals, impassable) is not evaluated; start-date state files only. |
| `border_front` (`--border` on `enemy_force`, `force_for_date`) | EXPERIMENTAL | The ROM/HUN border re-read independently: owners and province lists by regex over `history/states`, terrain from `definition.csv`, every reported contact found in the raw bitmap by a byte search, and no pixel-contact pair missed; terrain weights sum to 1; frontage equals `ceil(rule x border provinces)`; with `--terrain` given the report equals the previous one apart from the `border` section; a tag pair without a shared border reports so (regressions; X075). No reference for the game's own front lines. | Ownership is the start history (or the save's states block, APPROXIMATED) and nothing after it is followed; only `pixel` land contacts count; fortifications, rivers, supply, straits and real province frontage are UNRESOLVED; the divisions-per-border-province rule is a named planning parameter, not a game mechanic; land-derived values stay EXPERIMENTAL (Land goldens unrecoverable). |
| `designer_bridge --verify combat` / `division_matchup` | EXPERIMENTAL | Sources 01 (Land Combat Simulator v2.9) and 02 (Designer Combat Adapter v1.0) match their manifest sha256 and run unmodified; their own tests pass on the verified copies: simulator self-test (65), golden test (7) and controlled test against `combat_tactics.txt`, `00_defines.lua` and `00_terrain.txt` from the pinned zip, and the adapter self-test with the Land Designer's 9/1 example. A matchup equals a direct simulator call on the same adapter output. No battle outcome has an independent reference. | Inherits `division_eval` limitations (Land goldens unrecoverable); battle setup APPROXIMATED (neutral side modifiers, tactics disabled, user terrain, default division counts fill the terrain base width); generals, doctrines, air support, country modifiers, experience, entrenchment, planning and supply state UNRESOLVED. |
| `land_lab` | EXPERIMENTAL | A scenario using only `division_matchup`'s inputs gives the same results (`tests/test_land_lab.py`); planning, entrenchment and starting organisation move the expected-engine result in the documented direction on one fixed case. No battle outcome has an independent reference. | Inherits `division_matchup` / `division_eval` limitations (Land goldens unrecoverable); several groups on a side and catalogue tactics run on the stochastic engine only; CAS and divisional anti-air only through a `cas` block (L01f; unverified hit chance, no air superiority or aircraft depletion); weather and movement are not applied; doctrine and MIO stat bonuses only from a `stat_modifiers` selection (count-share additive stacking, direct combat stats only); ideas and laws only as typed-in modifiers. |
| `division_roles` | EXPERIMENTAL | Each emitted reproduction scenario re-run through `land_lab` gives the metrics the search reported, and no Pareto candidate is dominated by any compared one (`tests/test_division_roles.py`). No outcome has an independent reference. | Inherits `land_lab` limitations; only the listed candidates (at most 60) are compared; dominance uses point estimates of seeded runs; whole divisions only, so the equal budget is met to within one division. |
| `land_tank_rank` | EXPERIMENTAL | Each emitted reproduction scenario re-run through `land_lab` gives exactly the metrics the ranking reported, the scores are the means of the laboratory's batch columns, and no Pareto design is dominated by any compared one (`tests/test_land_tank_rank.py`). No outcome has an independent reference. | Inherits `land_lab` / `tank_designs` limitations; only the listed designs (at most 12) and opponents (at most 8) are compared, with equal weight per opponent; dominance uses point estimates of seeded runs; whole divisions only; `tank_combat`'s default ranking is unchanged; reliability, fuel, air support and weather are not modelled. |
| `tank_verdict` | EXPERIMENTAL | The recommended design's emitted `land_lab` scenario re-run in each template variant gives exactly the ranked metrics, the verdict rule is hand-checked, and the committed reports equal the tool output (`tests/test_tank_verdict.py`). No outcome has an independent reference. | Inherits `land_tank_rank`; medium armour only (light and heavy not covered); no community tank design exists, so the community-template baseline is the template itself; the 9- and 8-battalion readings are both reported; win probability is 0.000 in every committed example (hard attack), so verdicts rest on IC exchange; point estimates of 3 seeds. |
| `air_lab` | EXPERIMENTAL | A scenario equals a direct call of the certified Air Combat Simulator v2.7 on the same designer stats (equal IC and campaign; `tests/test_air_lab.py`); daily trajectory rows sum to the campaign totals and a one-point batch equals the single-scenario report; an airframe + modules wing gets the same stats as the same `air_designs` row. No air outcome has an independent reference. | Fighter kernel only (air superiority, interception); no mixed-wing combat (several wings are pairwise engagements); range, airbases, fuel, weather, radar, aces and doctrines are not simulated; MIO/doctrine effects only as typed-in modifiers; technologies beyond the date's defaults are a user assumption. |
| `air_validation` | EXPERIMENTAL | Runs the committed R06 batch in `air_lab` and reports published and model losses with the verdict; R01/R02 define terms are hand-checked against the certified kernel (`tests/test_air_validation.py`). | One external, unreproduced test with no stated units, designs or settings; verdict PARTIAL (one of five assumption sets, one reading); the kernel applies no interception damage scale (R03); not calibration. |
| `industry_validation` | EXPERIMENTAL | Runs the committed I06 policy file in `industry_lab` (two war dates) and reports civilian and military factories and rifles per day at 1939.9.1 beside claim I07's published values, with the verdict (`tests/test_industry_validation.py`). | Verdict DISAGREES: no published figure is within the low-high bracket. Infrastructure, pauses, focuses, laws, trade, start lines and stockpile are not modelled and the construction and production forecasts are contradicted by the frozen saves; a recorded discrepancy, not calibration. |
| `land_validation` | EXPERIMENTAL | Mechanic checks of the certified land simulator and CAS kernel (as land_lab calls them) against external claims C01, C02, T04 and A01-A07: claimed and measured value per probe and a verdict (`tests/test_land_validation.py`). | External, unverified claims; C02 PARTIAL (50% only below piercing/armour 0.50; deflection defines' role unresolved); T04 for one template and pairing; A02 terrain shares not modelled; no in-game observation; not calibration. |
| `air_rank` (`air_designs --objective campaign`) | EXPERIMENTAL | `air_lab` on each emitted scenario gives the reported exchange ratios and IC lost exactly; the aggregation equals the certified `build_equal_ic_matrix` row (`tests/test_air_rank.py`). No air outcome has an independent reference. | Fighter kernel only (air superiority, interception); the enemy design set is an assumption; only screened candidates are campaign-fought; production resources and research cost do not enter the ranking; the O03 optimizer record is NOT_READY (naval bomber designs are not ranked; CAS designs are ranked by `cas_rank`). |
| `cas_rank` | EXPERIMENTAL | Each recommendation's emitted `land_lab` scenario re-run gives the ranked IC exchange, win probability and own losses exactly (`tests/test_cas_rank.py`). No CAS outcome has an independent reference. | Only ground attack and plane count act on the battle, so air defence, agility, range, reliability, CAS aircraft losses, fighters and aircraft resources are not in the ranking; CAS hit chance unverified (both hit models shown); one user battle per file; naval bombers are not ranked. |
| `naval_lab` | EXPERIMENTAL | A scenario equals `simulate_battle` called directly with the same `FleetEntry` tuples and settings (`tests/test_naval_lab.py`); a hull + modules entry gets the same stats as the same `ship_designs` row; the last timeline row equals the reported end state and a one-point batch equals the single-scenario report. No naval outcome has an independent reference. | Certified expected-value timeline of at most 72 h; retreat, spotting, supremacy, carrier air wings from designs, doctrines, admirals and MIOs are not simulated (only typed-in side settings); equal-IC sizing rounds ship counts down; inherits `ship_designs` limitations (reliability and IC composition contradictions); technologies beyond the date's defaults are a user assumption. |
| `ship_rank` | EXPERIMENTAL | Every emitted scenario re-run through `naval_lab` gives the ranked metrics exactly and the committed example report is reproduced (`tests/test_ship_rank.py`). No outcome has an independent reference. | Screened candidate list (at most 24) from a bounded `ship_designs` Pareto set; one deterministic expected-value battle against one user-given enemy fleet; whole ships only; inherits `naval_lab` limitations. |
| `ship_verdict` | EXPERIMENTAL | The recommended and baseline designs' emitted `naval_lab` scenarios re-run in every case give exactly the reported metrics, the verdict rule is hand-checked, and the committed example report is reproduced (`tests/test_ship_verdict.py`). No outcome has an independent reference. | Spread is over declared sensitivity cases, not statistical (the kernel has no seed); baseline is the `ship_designs` default top (no start-date design exists: history files hold no modules); destroyer and light cruiser only; illustrative assumed fleets. |
| `army_composition` | EXPERIMENTAL | A single-template mix gives the same result as `land_lab` on that template, an emitted scenario re-run through `land_lab` gives the reported metrics and the committed example report is reproduced (`tests/test_army_composition.py`). No outcome has an independent reference. | Only mixes of 2 to 4 listed role templates on the count step (at most 200); one holding and one assault battle against user-given enemies; production feasibility of a mix is UNRESOLVED; inherits `land_lab` limitations. |
| `reproduction` (`force_for_date --reproduce DIR [--reproduce-check]`) | EXPERIMENTAL | S04a: every scenario it writes validates and runs in its own laboratory (`land_lab`, `air_lab`, `naval_lab`); the consistency score equals the laboratory's own reported number; every recommendation whose laboratory score is not above zero is named in `differs` (`tests/test_reproduction.py`). No outcome reference in the real game. | Recommendations, rankings and verdicts of `force_for_date` are unchanged (without the option the report is byte-identical). One design against one design, equal IC; the naive alternative is the generic 9/1 infantry template (land) or the laboratory's default single-stat pick (air, ships), not a start-date force (UNRESOLVED); without `--enemy` the reference enemy is the own pool (UNRESOLVED); air missions cas and naval, and tank designs inside templates, are listed as not reproduced. Consistency runs only the `vs_alternative` scenarios; `vs_reference` scenarios are written, not run. |
| `research_lab` | EXPERIMENTAL | A schedule file equivalent to a `tech_path --start` call gives the same lower and upper dates; the early-bound speed residual equals `tech_check`'s recorded residuals (`tests/test_research_lab.py`). The speed model is contradicted by the one snapshot checked. | Date range is one country's residual from one snapshot, not a confidence interval; advisors, design teams, MIOs, tech sharing, other focus rewards and later law changes are not applied (category tech bonuses only through `research_tech_bonuses`, L06d: one-use bonuses go to the first matching technology, the 'saved research points' of an empty slot are not modelled); `allow` conditions not evaluated. |
| `industry_lab` | EXPERIMENTAL | A single-policy file equals the direct `construction_plan` / `production_plan` outputs, at the model's own values and at the `high` M017 level (`tests/test_industry_lab.py`). No independent reference: the underlying construction and production forecasts are contradicted by the frozen save evidence. | low / central / high brackets four parameters from one UK 1940.3 calibration, not a confidence interval; start 1936.1.1 only; no law changes, focuses, trade, start lines or stockpile; shortfalls are reported but their effect on output is not modelled. |
| `combined_arms_lab` | EXPERIMENTAL | The division, plane and anti-air-company conversions equal the certified designers' unit IC by hand and the CAS row equals a direct `land_lab` run (`tests/test_combined_arms_lab.py`). No outcome has an independent reference. | Inherits `land_lab` / `land_cas` limitations; CAS hit chance unverified (both hit models shown); no air superiority, interception, aircraft losses or sortie depletion; anti-air only counters CAS; whole units, so equal IC is met to within one unit; the attacker is side `mine` and the base scenario carries no `cas` block. |
| `cas_check` | EXPERIMENTAL | A community CAS worked example is reproduced by the certified kernel with its hit chance removed; the committed report is reproduced (`tests/test_land_lab_cas.py`). No in-game reference. | The x2.5 hit-chance question is UNRESOLVED; one scenario, terrain and date; no air superiority, interception or aircraft depletion. |
| `save_summary` | EXPERIMENTAL | Values are the certified save parser's own reads (`binary_save_import.py`, imported unmodified); the repository's melted 1.19.2 fixture is summarised and its values equal the fixture text. The UK frozen-evidence line check runs only when a frozen UK save and the pinned decoder are available locally (otherwise SKIP). | Owned/controlled states, factories, dockyards and state building levels are not parser reads: with a save states block they are APPROXIMATED (X092 reader, tested only on a synthetic states block; format not validated against a full campaign save), otherwise UNRESOLVED. Construction lines, building slots, available manpower and the law/idea split are UNRESOLVED; HOI4bin5 needs the pinned Rakaly 0.8.19 executable supplied locally. |
| `war_triggers` | EXPERIMENTAL | Focus hit counts equal an independent comment-stripped re-read of the matched tree file (ROM, GER); every focus hit's file/line contains its effect. | Lexical only: focus/decision availability, every if/limit/random_list condition, event firing and option choice are UNRESOLVED; scripted effects are listed, not followed; decisions/events reaching the tag only through variables, event targets or scripted effects are not found; default focus trees not scanned. |
| `conflict_dates` (and `force_for_date --war-date auto`) | EXPERIMENTAL | Each candidate's date equals the start plus its `focus_path` total days (ROM); candidates sorted; a 1937.1.1 save start shifts every date by 365 days; `auto` picks the first candidate and fails closed with no reachable trigger. | Base focus speed only (no focus-speed modifiers, gaps or AI behaviour); focus availability and effect conditions UNRESOLVED; only focus-reachable effects become candidates (decisions/events stay in `war_triggers`); with `--save` the save's completed focuses are not read. |
| `enemy_force` | EXPERIMENTAL (Land goldens unrecoverable; **enemy templates CONTRADICTED by the start order of battle**, R014) | Grid cells equal direct X026 `division_matchup` calls (ROM vs HUN, plains/forest); ranking is worst-case, mean, then id and is invariant to grid and terrain order. `enemy_oob_check` (R014, 1936.1.1, DLC set none): **ROM vs HUN CONTRADICTED** (0 of 16 fielded Hungarian divisions use an estimated composition: the estimate is 6 artillery brigades + 1 infantry, the order of battle is 6-infantry and 4-cavalry brigades), **ENG vs GER CONTRADICTED** (0 of 30; estimate 5 anti-air + 5 artillery brigades versus 9-infantry, panzer, motorized, mountain and cavalry templates), **GER vs FRA NOT_COMPARABLE** (France's land order of battle has an unclosed-block parse error, so its land units are UNRESOLVED). Later-date estimates are NOT_COMPARABLE (no source reference). | The enemy is assumed to research the same targets and field its own top-ranked templates (AI UNRESOLVED); higher-ranked templates the certified adapter rejects (e.g. zero organisation) are skipped and listed; the cell score is a coarse summary (+1/0/-1, or P(win)-P(loss)); every X026 battle-setup simplification and UNRESOLVED item applies; armor templates with tank designs are not in the pools. The `--air-naval` estimate (X067) assumes a production split and single-stat designs; it has no reference check. **M009 (2026-12-11):** the single-stat pick R014 contradicted is no longer the default (now `--enemy-model top-ranked`; the R014 verdicts above describe it). The default is the start order of battle at the start date (compositions re-read from history/units in `test_enemy_estimate.py`; this is the reference itself, not independent validation) and combat-ranked templates later (APPROXIMATED, no reference). Your side of `enemy_force`'s own grid is still ranked by soft attack per IC. |
| `save_start` (`--save` on `construction_plan`, `tech_at_date`, `force_for_date`) | EXPERIMENTAL | Date, researched technologies, ideas/laws and research slots are the certified save parser's reads (via `save_summary`); with no elapsed time a save-started plan reproduces the save's technologies (melted fixture) and the factory counts of a synthetic test-only states block. | Factory counts come from this module's own states-block reader, shared with `save_summary` (APPROXIMATED; not the certified parser; format not validated against a full campaign save here), and are UNRESOLVED if a factory entry has no readable level; the repository fixture has no states block, so factories fall back to history files there. Free slots, construction lines, research progress, and the land/air/navy/production stages of `force_for_date` still use history-file data (each fallback named in the output). |

## Generalization smoke (`generalization_smoke.py`, X064)

Runs `force_for_date` with small bounds (war date 1937.6.1) for a source-derived sample: the 10 history-file tags owning the most factories at 1936.1.1 plus 22 tags evenly spaced through the alphabetical list of the rest. No tag is named or excluded by name. Countries are independent and run in parallel forked processes, one per available CPU (runtime only; output unchanged). Its combat bounds are small and printed in the summary, including the division screen (`screen_cap` 40): M008e's complete-pool screen would otherwise apply here and exceed the CI time limit. Every other run screens the complete pool by default. Each is `OK`, `UNRESOLVED_ONLY` or `ERROR`; any `ERROR` fails CI. R013: each completed country also records per stage what was actually produced (`FORECAST`, `COMBAT_RANKED`, `SINGLE_STAT`, `ALLOCATION`, `NO_OUTPUT` with the reason), totalled in `stage_outcome_counts`; a land stage with no combat-ranked division template for a country holding any land technology (infantry, support, artillery or armour technology files) is an `ERROR`. These outcomes state that an output exists, not that it is good. Summary: `generalization_smoke_results.json` (`--write` regenerates, `--check` compares byte-equal). PLANNING_APPROXIMATION; it proves only that the chain runs and fails closed, never plan quality.

First run (2026-12-04, local, Python 3.13): 32 countries, 0 OK, 32 UNRESOLVED_ONLY, 0 ERROR; 163 s (smoke job limit 30 minutes).

## Construction-plan check (`construction_check.py`)

```
python -m tools.approx.construction_check [--format text|json|markdown] [--evidence PATH]
```

It checks `construction_plan`'s model against the frozen construction lines in `working/v090/save_state_evidence/V090_EXISTING_EVIDENCE_FREEZE_1.19.2.json` (boundaries `pre_midnight`, `midnight`, `post_plus1`, `post_plus2`). The evidence is read only; nothing is fitted into exact owners, and the output is never exactness evidence.

- **tick:** a line's `produced_progress` changes only across the date change, and then by exactly its `speed` (for example arms_factory line 2696: 3750.75 → 4005.75 at speed 255.0).
- **line_cap:** no line exceeds `NProduction.MAX_CIV_FACTORIES_PER_LINE`.
- **fill_order:** active factories per line, by priority, equal the plan's `min(cap, remaining)` fill of the assigned civilian factories.
- **cost:** for civilian and military factories, `unit_cost` equals the source `base_cost`. Other building types in the evidence are listed as not modelled (UNRESOLVED).
- **speed:** observed `speed` against the plan's `active × output per factory`. The ratio `speed / (active × BASE_FACTORY_SPEED)` is the implied construction-speed multiplier, reported per line and per building type as `APPROXIMATED`.

- **speed_contributors (X041, fix 3/3):** for each observed line, the speed contributors that the sources resolve: `production_speed_buildings_factor` and `production_speed_<building>_factor` of the 26 active ideas and the completed technologies of the accepted pre-turn snapshot (`working/v090/preturn_modifier_state/V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json`, read only), each with file:line (`SOURCE_DERIVED`); the infrastructure construction effect for buildings flagged `infrastructure_construction_effect = yes` (`INFRA_MAX_CONSTRUCTION_COST_EFFECT` × state history infrastructure / infrastructure `state_max`; linear curve and game-start level `APPROXIMATED`; a province-capped building's location is a province id, a state-capped one's a state id); and the snapshot's state dynamic modifiers. Multiplicative and additive stacking candidates (`APPROXIMATED`) each give a predicted speed and a residual ratio observed / predicted (AGREE within 0.5%). Result: CONTRADICTION, residual ×1.328 (arms factory) and ×1.25 (coastal bunkers) multiplicative. A malformed snapshot fails closed.

Each check is PASS or CONTRADICTION; any contradiction makes the tool's status `EXPERIMENTAL`. A missing or malformed evidence file fails closed (exit 2).

## Production-plan check (`production_check.py`)

```
python -m tools.approx.production_check [--format text|json|markdown] [--evidence PATH]
```

It checks `production_plan`'s model against the frozen `military_lines` and `naval_lines` in `working/v090/save_state_evidence/V090_EXISTING_EVIDENCE_FREEZE_1.19.2.json` (boundaries `pre_midnight`, `midnight`, `post_plus1`, `post_plus2`). The evidence is read only; nothing is fitted into exact owners, the output is never exactness evidence, and the exact v0.90 factory-efficiency cap/gain/start provenance stays UNRESOLVED.

- **tick:** across the date change `produced_progress` advances by the pre-turn `speed` and wraps modulo the line `cost` (whole units complete; for example military line 11: 2.45536 + 5.94 → two units of 4.0, 0.39536 left; naval line 718: 622.125 → 663.375 at speed 41.25); no change within a day.
- **line_cap:** active military factories at most `NProduction.MAX_MIL_FACTORIES_PER_LINE`.
- **speed:** observed `speed` against `BASE_FACTORY_SPEED_MIL`/`_NAV` × the sum of active factory efficiencies. The ratio is the implied output multiplier (`APPROXIMATED`), reported per line and boundary (naval line 718: 10 dockyards at 100%, speed 41.25, implied 2.0625). A boundary's speed can lag its efficiencies after the date turn, which shows as slightly different multipliers at `post_plus1`.
- **efficiency_cap:** no active factory above `BASE_FACTORY_MAX_EFFICIENCY_FACTOR`.
- **efficiency_growth:** for active factories that gained across the date change, observed gain against the plan's `rate × cap² / efficiency`; the implied growth multiplier is `APPROXIMATED`. The functional-form sub-check passes when gain × efficiency is constant (relative spread ≤ 0.5%) within each multi-factory line. The count of growing factories equals the frozen summary's `date_turn_active_gains`.
- **line costs:** observed per line; save `equipment_model_id` is not mapped to a source equipment id, so the comparison with `build_cost_ic` is UNRESOLVED.

Each check is PASS or CONTRADICTION; any contradiction keeps `production_plan` `EXPERIMENTAL`. A missing or malformed evidence file fails closed (exit 2).

Since X033 (fix 2/3) the report also carries an informational `modifier_ceiling` (APPROXIMATED): the per-key sum of the five production modifiers over every technology row in `common/technologies` (an overstating upper bound, since mutually exclusive branches are both summed), compared with the implied speed, cap and growth multipliers. `within_ceiling: false` means research modifiers alone cannot explain the evidence. The PASS/CONTRADICTION results are unchanged by it.

### Final re-check (X060, fix 3/3)

`after_modifiers` applies `production_plan.resolve_production_modifiers` to the 26 active ideas and the completed technologies of the accepted pre-turn snapshot, used only when its raw save sha256 equals an evidence boundary (it matches `midnight`; applying it to all four boundaries is APPROXIMATED). Source-resolved result: output ×1.4 military and naval, cap 80%, growth ×1.0. Per line it reports residual speed, efficiency-cap and growth multipliers (observed / modified plan, APPROXIMATED):

- **speed:** still CONTRADICTION (≈ 1.51–1.56 military, 1.43–1.47 naval);
- **efficiency_cap:** still CONTRADICTION (some lines reach 100%, up to 1.25× the modified cap);
- **efficiency_growth:** still CONTRADICTION on some lines (up to ≈ 1.19×); several other lines match the modified plan to within 0.1%.

Without a matching snapshot the block is `UNRESOLVED`. Nothing is fitted. The unmodified checks above are unchanged.

**Final status: `production_plan` is EXPERIMENTAL (final after fix 3/3).** The residuals are documented limitations (modifier sources such as advisors, MIOs, leader traits, dynamic, state and conditional modifiers are not resolved here); no further fix tasks are queued.

## Focus-tree index (`focus_index.py`)

```
python -m tools.approx.focus_index --tag ROM               # text listing
python -m tools.approx.focus_index --tag ROM --format json # full tagged JSON
```

Run from the repository root. It indexes `common/national_focus/*.txt`:

- **Per tree:** id, file/line, the lexical `tag = X` assignments in its `country` block, the other `country` conditions (listed as UNRESOLVED), `default`, and `shared_focus` references.
- **Per focus:** id, cost, base days, prerequisite groups, mutually exclusive ids, and whether `available` / `bypass` / `allow_branch` blocks are present (their logic is UNRESOLVED).
  - Prerequisite groups: each `prerequisite` block is an OR-group, and the blocks are ANDed.
  - Base days = cost × `NFocus.FOCUS_POINT_DAYS` from `common/defines/00_defines.lua`. Focus-speed modifiers are not applied.
- Top-level `shared_focus` / `joint_focus` blocks are indexed as `shared_focuses`.

Tree selection is lexical only. A tree is a candidate for a tag when its `country` block contains `tag = <TAG>`. Weights (`factor`, `add`), `has_dlc` and other conditions are not evaluated. Trees with `default = yes` are listed separately as the fallback.

Malformed or unparseable files are reported in `malformed_files`, never silently skipped. In 1.19.2, `TSR_lingguang_incident_joint_branch.txt` has an extra closing brace.

Tokenising reuses `working/v090/source_provenance/source_semantic_candidates.py` by import, unmodified. `clausewitz.py` protects quoted strings and builds the nested structure.

## Decision rewards (`decision_rewards.py`, X077)

```
python -m tools.approx.decision_rewards --tag ENG --decision ENG_operation_valentine
python -m tools.approx.decision_rewards --tag BUL --format json          # every decision lexically reachable by BUL
python -m tools.approx.opening_plan --tag BUL --goal branch:communism --decisions SOME_DECISION@1936.6.1
python -m tools.approx.force_for_date --tag BUL --war-date 1938.1.1 --decisions SOME_DECISION@1936.6.1 --target-law low_economic_mobilisation
```

Reads `common/decisions` read-only from the pinned zip. For each decision it lists the cost as written (`cost`, `command_power_cost`, custom cost keys), `days_remove`, `days_re_enable`, the text of `allowed` / `visible` / `available` (UNRESOLVED, never evaluated) and the planning effects of `complete_effect` and `remove_effect` using the X049 extraction, each traced to file and line. A non-literal cost (a script variable) is `UNRESOLVED`, never zero.

Reach is lexical only: the tag is named in `allowed` / `visible` / `available` (outside `NOT`), or the id starts with `<TAG>_`, or no tag is named and the id has no other all-capitals prefix (`UNRESTRICTED_LEXICAL`, a wide net that includes generic and debug decisions). Events and scripted effects are not followed.

`--decisions ID@DATE` (opening_plan and force_for_date; not with `--save` or a war-date sweep) applies a decision the user selected, once, at the start of that day. Only unconditional (SOURCE_DERIVED) `complete_effect` rewards are applied, with the same limits as focus rewards (instant factories in start-owned states, shared slots, research slots, tech bonuses, supported idea modifiers); everything else is listed as skipped with reasons. `remove_effect` is never applied. The political-power `cost` (and any unconditional `add_political_power`) is added to the X053 PP pool when `--target-law` is given, even if the pool is smaller than the cost; without a pool the cost is only reported. Decisions are never chosen automatically; without `--decisions` the output is unchanged. The regressions use real decisions for costs and effects; the application path uses one clearly labelled synthetic decision, because no real decision has an unconditional factory reward in a start-owned state.

## Focus rewards (`focus_rewards.py`, X049)

```
python -m tools.approx.focus_rewards --tag ROM                                  # every focus of the matched tree
python -m tools.approx.focus_rewards --tag ROM --focus ROM_civil_works --format json
python -m tools.approx.focus_rewards --tag ROM --target ROM_join_comintern      # focus_path route, with days
```

PLANNING_APPROXIMATION. For each focus, lists from `completion_reward`: `add_building_construction`, `add_extra_state_shared_building_slots`, `add_research_slot`, `add_ideas` / `remove_ideas` / `swap_ideas` / `add_timed_idea` (with the idea's modifier names, not values), `add_political_power`, `add_manpower` and `add_tech_bonus` (categories, technologies, uses), each with file and line.

- `SOURCE_DERIVED`: every enclosing block is `completion_reward`, `hidden_effect`, `ROOT`, the requested tag or a literal numeric state id, and values are literal. Ownership or control of a literal state is not checked.
- `UNRESOLVED`: `if` / `else` / `random_list` / `limit`, random or iterating state scopes, other-country scopes, `effect_tooltip` (display only), scripted effects, non-literal values, a building with no state scope, or a tech bonus with no `uses`. Condition text is shown; nothing is assumed to apply.
- `--target` limits the report to the base-speed `focus_path` route. An unknown focus exits 2.

Lexical only: events and scripted effects are not followed, and other effect kinds are not extracted.

## Focus-path planner (`focus_path.py`)

```
python -m tools.approx.focus_path --tag ROM --target ROM_join_comintern
python -m tools.approx.focus_path --tag FRA --tree french_focus --target <focus_id> --format json
```

It computes the prerequisite route to a target focus, using the index above.

- **Tree selection.** The planner uses the lexically matched tree for the tag. If several trees match, it keeps the ones that contain the target. If that still leaves more than one, it stops with `AMBIGUOUS_TREE`; pass `--tree` to choose. If no tree matches, the `default = yes` tree is used and tagged `APPROXIMATED`.
- **Shared and joint focuses.** A shared or joint focus is attached to the tree when the tree references it (`shared_focus = X`), or when one of its prerequisites is already in the tree. This is a fixed point.
- **Closure.** Prerequisite groups are ANDed. For each OR-group the planner picks one option. The choice is `APPROXIMATED` (greedy), and every alternative is recorded in `or_choices`.
- **OR-group tie-breaking** (deterministic):
  1. an option that adds no mutually exclusive pair;
  2. then the least total base days of the option's own closure;
  3. then the earlier option in the source.
- **Exclusion search.** The greedy closure may contain a mutually exclusive pair. The planner then runs a breadth-first re-plan, excluding one focus of each such pair, with at most 64 re-plans. The feasible plan with the least total days wins; ties go to the sorted exclusion list. If no feasible plan is found, the route is `INFEASIBLE`, and the pairs are listed.
- **Order.** Dependencies come first, one focus at a time. Ties are broken by (source file, source line, id).
- **Days.** `cumulative_days` / `total_days` are `APPROXIMATED`: each focus's base days divided by `NFocus.FOCUS_PROGRESS_PEACE`, or by `FOCUS_PROGRESS_WAR` from `--at-war-from D` (a focus spanning `D` is split), from a 1936.1.1 route start. Both defines are 1 in the pinned files, so war does not currently change any total. Reading them as progress per day is the simplification; saved progress (`MAX_SAVED_FOCUS_PROGRESS`) is ignored. `conflict_dates` and `opening_plan` get the peace rate through `route_report`; `focus_branch` and `focus_rewards` still use base days.
- **Focus-speed modifier search (X087).** The CLI and `focus_check` search `common/ideas`, `country_leader`, `characters`, `unit_leader`, `modifiers` and `dynamic_modifiers` for numeric keys naming focus speed, factor, progress, cost, duration or time. Result on the pinned files: `NONE_FOUND` (`ai_focus_*` AI weights are listed as excluded). Any future hit is reported with file and line and not applied. The scripted effect `reduce_focus_completion_cost` (decisions, focuses) is not a modifier and is not applied.
- **Conditions.** `available` / `bypass` / `allow_branch` on route focuses are listed as `UNRESOLVED`. They are neither assumed met nor failed.
- **Locked out.** The direct `mutually_exclusive` partners of route focuses, in either direction.
- **Fail-closed errors** (CLI exit 2, `FAILED_CLOSED`): unknown target, prerequisite cycle, a group with no resolvable option, or an ambiguous tree. Empty prerequisite groups and missing ids are recorded in `unresolved_references`.

## Focus duration check (`focus_check.py`, X059)

```
python -m tools.approx.focus_check [--focus ID ...]
python -m tools.approx.focus_check --save PATH --tag ENG [--decoder PATH]
```

PLANNING_APPROXIMATION only, never exactness evidence. The rule is cited from `common/defines/00_defines.lua` (`NFocus.FOCUS_POINT_DAYS`; without it the rule checks are `UNRESOLVED`). Each focus `cost` is re-read from its tree file and compared with the index's base days and with `focus_path` cumulative and total days. Observations come from one focus state (default: the accepted pre-turn snapshot): current progress within the duration, completion date (`NOT_COMPARABLE`: none is serialized) and, with `--save` only, whether the completed durations fit in the days since 1936.1.1. Results are `PASS`, `CONTRADICTION` or `NOT_COMPARABLE`; missing evidence exits 2.

Status: `focus_path` stays **EXPERIMENTAL** (fix 2/3). Re-run for X087 on the frozen UK snapshot: index rule PASS (10879 focuses), both checked focuses and routes PASS, progress bound PASS, completion date and completed total NOT_COMPARABLE; peace and war rates 1; modifier search NONE_FOUND. The formula check confirms the arithmetic against the documented define, not observed durations.

## Ideology-branch mode (`focus_branch.py`)

```
python -m tools.approx.focus_branch --tag ROM --branch communism [--tree ID] [--format json|markdown|text]
```

Branch mode finds route focuses whose `completion_reward` lexically contains an ideology-changing effect for the requested ideology. Ideology names come from `common/ideologies/*.txt`. An unknown ideology fails closed.

Each candidate names its matched effects (`APPROXIMATED`, lexical only):

- `set_politics.ruling_party` and `start_civil_war.ideology` are **FIXES**.
- `add_popularity.ideology` and `set_political_party.ideology` are **SUPPORTS**.

An effect nested under `if` / `else_if` / `else` / `random_list` / `random` / `limit` is marked `conditional`; the condition itself is UNRESOLVED. Calls to scripted effects defined in `common/scripted_effects/` are listed in `scripted_effects_not_followed` (UNRESOLVED).

The target is the first routable **FIXES** candidate, ranked by:

1. unconditional before conditional;
2. then the least base-speed total days;
3. then focus id.

The route to it comes from the focus-path planner. If no candidate fixes the ideology, the status is `NO_FIXING_CANDIDATE` and the supporting candidates are still listed.

### Output formats

All the commands accept `--format text` (the default), `json` (the full tagged report) or `markdown` (tables).

## Country start check (`country_start_check.py`, X052)

```
python -m tools.approx.country_start_check [--save PATH] [--tag TAG ...] [--decoder PATH] [--dlc NAME ...] [--format text|json]
```

Compares `country_start` at 1936.1.1 with the same fields read through `save_summary`, for every tag in the save. Each field is PASS, CONTRADICTION or NOT_COMPARABLE with a reason. Researched technologies, laws/ideas and ruling ideology can change during play, so they are compared only for a save dated 1936.1.1. Owned states, civilian and military factories and dockyards use `save_summary`'s states-block values (APPROXIMATED, shown as `save_status`) when present and are NOT_COMPARABLE otherwise; they are also compared only at 1936.1.1. Exit 1 when a field contradicts, 2 when the save is missing or unreadable.

**Result (trust fix 1/3 for `country_start`): EXPERIMENTAL.** The only save in the repository is the small melted test fixture (ENG, 1936.5.1): all 7 fields are NOT_COMPARABLE and the verdict is NO_REFERENCE. No reference was made up. PLANNING_APPROXIMATION only, never exactness evidence.

## Country start summary (`country_start.py`)

```
python -m tools.approx.country_start --tag ROM [--date 1936.1.1] [--dlc NAME ... | --dlc none|all] [--game-rule RULE=OPTION ...] [--format text|json|markdown]
```
**1939 start (X085).** `--start YYYY.M.D` behaves like `--date` (dated country and state history blocks on or before it are applied in date order) but fails closed (exit 2) when `common/bookmarks` holds no bookmark in that start's year, and adds `start_bookmark` (the chosen bookmark, APPROXIMATED: chosen by year, so `--start 1939.1.1` reports the 1939.8.14 Blitzkrieg bookmark and applies nothing dated between the start and the bookmark) and `applied_dated_blocks` (each applied dated effect of the country and of its owned or core states, with file and line; SOURCE_DERIVED). Effects the tool cannot apply stay in the existing UNRESOLVED lists. Without `--start` the output is byte-unchanged. `tech_at_date` and `construction_plan` already accept `--start` and so use the 1939 state; they do not check bookmarks. PLANNING_APPROXIMATION only.


It summarises a tag's start from `history/countries/<TAG>*.txt` and `history/states/*.txt`, with idea categories from `common/ideas/`, characters from `common/characters/` and ideology groups from `common/ideologies/`.

- **History dates.** Undated effects apply first, then dated blocks (`YYYY.M.D = { ... }`) on or before `--date`, in chronological order. Later blocks are listed in `excluded_dated_blocks`. This ordering is a named simplification.
- **Conditions (default: no DLC set declared).** `if` / `else_if` / `else` blocks (any case), including every `has_dlc` condition, are not applied. They are listed as `UNRESOLVED` with their lexical conditions and effect keys. Country-scope blocks (`TAG = { ... }`) are also `UNRESOLVED`. Other effects outside the interpreted set appear in `not_interpreted_effects`.
- **Declared conditions (X078, trust fix 2/3).** `--dlc NAME ...` declares the DLC set (`--dlc none`: no DLC; `--dlc all`: every name tested by a history file; quote names with spaces). `--game-rule RULE=OPTION` (repeatable) declares a game rule. Omitting both is the previous default, with unchanged output.
  - A limit made only of `has_dlc`, declared `has_game_rule` and `AND` / `OR` / `NOT` is evaluated, and its `if` / `else_if` / `else` chain is applied accordingly. The declared set and every evaluated block are in the output.
  - Any other test, an undeclared game rule, or a `NOT` whose several children disagree leaves that block and the rest of its chain `UNRESOLVED`. With `--dlc all` or `none`, such country blocks remain for `has_start_date`, `has_aat` and `is_historical_focus_on` limits, among others.
  - In state history files `transfer_state_to = TAG` and `TAG = { transfer_state = PREV }` set owner and controller (`APPROXIMATED`), and `TAG = { set_province_controller = N }` is recorded per province without changing the state controller. Other country-scope effects stay `UNRESOLVED`. Country-scope blocks in country history files are still not applied.
  - Only `country_start` and `country_start_check` take these options. Tools that build on `country_start` still use the default.
  - **Result:** `country_start_check` re-run on the repository fixture (ENG, 1936.5.1), by default and with `--dlc all`: 0 PASS, 0 CONTRADICTION, 7 NOT_COMPARABLE, NO_REFERENCE. `country_start` stays EXPERIMENTAL.
- **States.** Owner, controller (the owner unless `controller` is set), cores, raw state `manpower`, and state-level buildings are `SOURCE_DERIVED`. Province-level buildings (`<province> = { naval_base = 3 }`) are reported separately in `province_buildings` and are not counted in the state totals. Province controllers set in a country scope are `UNRESOLVED`. Transfers made by country-history effects are not followed.
- **Totals.** Civilian (`industrial_complex`), military (`arms_factory`) and dockyard counts, and state manpower, are summed over owned and over controlled states. State manpower is the raw history value, not available in-game manpower.
- **Ideas and laws.** `add_ideas` / `remove_ideas` give the idea list, each with its `common/ideas` category (`UNRESOLVED` if not found). For each law category (`law = yes`), an idea set by history is `SOURCE_DERIVED`. Otherwise the category's `default = yes` idea is reported as `APPROXIMATED`.
- **Technologies.** Unconditional `set_technology` entries only.
- **Politics.** `set_politics` and `set_popularities` (the last applied one wins).
- **Country leader.** An unconditional `promote_character` is `SOURCE_DERIVED`. Otherwise the leader is the first recruited character whose `country_leader` sub-ideology belongs to the ruling party's group, tagged `APPROXIMATED` (other candidates are named). Recruited characters are resolved against `common/characters`; an id with no entry is reported raw as `UNRESOLVED`.
- **Fail-closed errors** (CLI exit 2, `FAILED_CLOSED`): no history file for the tag, or an invalid tag or date.

`clausewitz.py` re-joins dates that the owner tokenizer splits (`1939.1` + `.1` → `1939.1.1`) when the fragments are directly adjacent.

## Research-path planner (`tech_index.py`, `tech_path.py`)

```
python -m tools.approx.tech_index [--tech ID] [--format json|text]
python -m tools.approx.tech_path --target advanced_machine_tools [--target ...] [--tag ROM] [--date 1936.1.1] [--format text|json|markdown]
```

`tech_index.py` indexes `common/technologies/*.txt`. For each technology it records `research_cost`, `start_year`, folder, categories, outgoing `path` edges (`leads_to_tech`, `research_cost_coeff`), the reverse edges (`parents`), `XOR` partners (made symmetric in `xor_all`), `dependencies`, `sub_technologies`, and whether `allow` / `allow_branch` are present (their logic is `UNRESOLVED`). A missing or negative `research_cost` is `UNRESOLVED`.

- **Base days** = `research_cost` × `NTechnology.BASE_TECH_COST` (110 in 1.19.2) from `common/defines/00_defines.lua`. This is the duration at one research point per day. Research-speed modifiers, ahead-of-time penalties and bonuses are not applied.

`tech_path.py` computes the prerequisite closure and a dependency-first order for one or more targets.

- **Parents.** The technologies whose `path` leads to a technology are treated as an OR-group: any one parent unlocks it. This is `APPROXIMATED`, and every choice is recorded in `or_choices`. The preference order is: a parent already granted at start, then an option that adds no XOR conflict, then the least closure base days, then the earlier parent in the source.
- **Dependencies.** `dependencies` entries are ANDed.
- **With `--tag`.** Technologies granted by the country's unconditional history `set_technology` at `--date` (from `country_start`) are excluded and listed in `excluded_granted`. DLC- or `if`-conditioned grants are `UNRESOLVED`, so they are not excluded.
- **Days.** `cumulative_base_days` / `total_base_days` are a single-slot sequential sum (`APPROXIMATED`).
- **XOR.** Conflicts inside the route (or with granted technologies) set the status to `XOR_CONFLICT`. Technologies the route locks out are listed in `locked_out_by_route`.
- **Fail-closed errors** (CLI exit 2, `FAILED_CLOSED`): unknown technology or tag, a prerequisite cycle, no resolvable parent, an invalid `--start` date or `--slots` < 1.

### Research-slot schedule (`tech_schedule.py`, via `tech_path --slots/--start`)

```
python -m tools.approx.tech_path --target advanced_machine_tools --tag ROM --start 1936.1.1 [--slots N] [--research-speed-bonus 0.1]
```

It schedules the route across N parallel research slots from `--start` (default `--date`).

- **Slots.** `--slots` if given (`APPROXIMATED`, user value). Otherwise the tag's unconditional history `set_research_slots` (`SOURCE_DERIVED`). Otherwise `NCountry.BASE_RESEARCH_SLOTS` (`SOURCE_DERIVED`, 2 in 1.19.2). Conditional slot changes are `UNRESOLVED` and not applied.
- **Heuristic** (`APPROXIMATED`). List scheduling: route order, each technology onto the earliest-free slot, starting once its in-route dependencies and one parent are complete. Calendar years are 365 days.
- **Research speed** (X012, X061). With `--tag`, the `research_speed_factor` modifiers of the start ideas and laws (`common/ideas`) and of the granted technologies (`common/technologies`) are read (each contribution names its file and line; a default-assumed law is `APPROXIMATED`). Idea `research_bonus` entries (`research_category_bonuses`) are added only to technologies of that category. A route technology with `research_speed_factor` speeds up research that starts on or after its completion, for technologies later in route order (`route_speed_technologies`). `--research-speed-bonus` adds a user factor (`APPROXIMATED`). The multiplier s = 1 + their sum (additive stacking assumed, so `APPROXIMATED`), floored at `NTechnology.MIN_RESEARCH_SPEED`; effective days = base days / s, before the ahead-of-time penalty. Advisors, country leader traits, tech sharing, design teams and MIOs, conditional or scripted bonuses, `add_tech_bonus` blocks without passed focus rewards and ideas or laws changed after the start are listed in `research_speed_bonuses` as `UNRESOLVED`. `opening_plan` does not yet pass a research-speed multiplier (it uses 1).
- **Ahead-of-time penalty.** F = `NTechnology.BASE_YEAR_AHEAD_PENALTY_FACTOR` (2) and `BASE_TECH_COST` is "multiplied with tech cost and ahead of time penalties". The source does not state the time measure, so the penalty is `UNRESOLVED` and two bounds are reported:
  - **lower:** progress per day = 1 / (1 + F·y(t)), with y re-evaluated continuously;
  - **upper:** duration = base days × (1 + F·⌈y(start)⌉), fixed at start. The start may wait for a year boundary when that finishes earlier.

  Here y is the number of years before 1 January of the technology's `start_year`. Without ahead-of-time research both bounds equal the base-day schedule, and more slots never finish later than one slot.

Tests: `python -m pytest -q tools/approx/tests` (CI workflow `.github/workflows/approx-tools.yml`, which since X081 runs the test files as 20 parallel shards chosen by `tools/approx/tests/ci_shard.py`, plus parallel `smoke` and acceptance jobs).

### Technologies at a date (`tech_at_date.py`)

```
python -m tools.approx.tech_at_date --tag <TAG> --date 1938.1.1 [--research-targets ID ...] \
    [--priority-file F] [--start 1936.1.1] [--slots N] [--research-speed-bonus X] [--format json|text]
```

Returns the technology set a tag holds at a date, as JSON (schema `tech_at_date/1`) for other planners and the designer CLIs: a sorted `technologies` id list and a `per_technology` status map.

- **`start`** (`SOURCE_DERIVED`): unconditional history `set_technology` at the schedule start.
- **`scheduled`** (`APPROXIMATED`): research targets and their route completed by the date under *both* ahead-of-time penalty bounds of the research-slot schedule (list scheduling; research speed from X012). Completion dates for both bounds are given.
- **`scheduled_bound_dependent`** (`UNRESOLVED`): done by the date only under the lower bound. Reported, but not in `technologies`.
- **`pending`**: on the route but not done by the date.
- DLC- or `if`-conditioned start technologies are listed separately in `conditional_start_technologies` (`UNRESOLVED`, with the block's file, line and conditions) and are never in `technologies`.

A priority file holds one technology id per line (`#` comments). Without targets only the start technologies are returned. A later date never yields fewer technologies. A target date before the start, an unknown tag or technology, or an XOR-conflicting route fails closed (exit 2).

## Construction table (`construction_table.py`)

```
python -m tools.approx.construction_table                    # building/define table only
python -m tools.approx.construction_table --tag ROM [--date 1936.1.1] [--format json|markdown|text]
```

- **Buildings** (`common/buildings/*.txt`): per building `base_cost`, `base_cost_conversion`, `per_level_extra_cost`, `per_controlled_building_extra_cost`, `level_cap` (`state_max`, `province_max`, `shares_slots`, `group_by`, `exclusive_with`) and flags, all `SOURCE_DERIVED`. `dlc_allowed` is listed as UNRESOLVED.
- **Defines** (`common/defines/00_defines.lua`): `NProduction` factory speeds (base and powered), per-line caps, `INFRA_MAX_CONSTRUCTION_COST_EFFECT`, the consumer-goods minimum defines, and `NBuildings.MAX_BUILDING_LEVELS` / `MAX_SHARED_SLOTS`, each with its source comment. A missing or conflicting define is UNRESOLVED.
- **Free shared slots per owned state** (with `--tag`, using the country start summary): category `local_building_slots` (capped at `MAX_SHARED_SLOTS`) minus unconditional state-level buildings with `shares_slots = yes`. `APPROXIMATED`: slot modifiers from technologies, ideas and state modifiers are not applied. A state with an unknown category, or with conditional history blocks carrying building effects, is UNRESOLVED.
- **Not resolved:** the construction points a civilian factory produces per day (the source gives speed multipliers without the construction mapping), infrastructure's construction-speed effect, and law/idea/technology construction modifiers. These are listed as UNRESOLVED, never invented.

## Construction plan (`construction_plan.py`)

```
python -m tools.approx.construction_plan --tag ROM --months 24 --policy mil-only
python -m tools.approx.construction_plan --tag ROM --months 36 --policy civ-first-until 1937.6.1
python -m tools.approx.construction_plan --tag ROM --months 36 --policy split 0.5 [--cp-per-factory 5] [--consumer-goods 0.3] [--construction-speed-bonus 0.1]
```

A daily-step simulation from the country start (X004), using the construction table (X007). It reports civilian and military factory counts at each month start, and each completion date.

- **Consumer goods:** `ceil(max(MIN_VALUE, MIN_PERCENT × civ, fraction × civ))` factories, using the `NProduction` minimum defines. The fraction is `--consumer-goods`, or else the economy law's consumer-goods modifier (`APPROXIMATED`: it is read as a fraction of civilian factories). If neither is resolved, the plan fails closed.
- **Output per factory:** `--cp-per-factory`, or else `NProduction.BASE_FACTORY_SPEED` (`APPROXIMATED`: the source does not state the construction mapping; the powered value is noted).
- **Lines:** available factories fill lines in a fixed order, at most `MAX_CIV_FACTORIES_PER_LINE` per line, one level per line at `base_cost`. Progress beyond the cost on the completion day is discarded. A completed factory joins the pool the next day.
- **Capacity (X069, per state):** each resolved owned state has `min(MAX_SHARED_SLOTS, floor((category local_building_slots + local_building_slots) × (1 + global_building_slots_factor + local_building_slots_factor)) + global_building_slots + history extra slots)` shared slots, minus the buildings its history places. Category slots, buildings, `add_extra_state_shared_building_slots` (history/states) and the modifiers of start ideas and unconditional start technologies are source reads; the formula order, rounding and placement are `APPROXIMATED`. Placement: a building takes a slot, when its line opens, in the state with the most free slots (ties: smallest state id). Monthly rows show `free_shared_slots` and `factories_idle_for_slots`; `slots_exhausted_on` is the first day a line could not open; `state_slots` lists each state. State, dynamic, conditional, event, decision, leader-trait and building-provided slot modifiers, and any gained after the start, are `UNRESOLVED`.
- **`--no-slot-cap`** (`construction_plan`, `opening_plan`, `force_for_date`, `production_plan`): turns the per-state model off and reproduces the pre-X069 output. The earlier pooled limit (history-only free slots, X007) still applies.
- **Policies:** `civ-first-until <date>`, `mil-only`, or `split <civ ratio>`. A split starts a civilian factory while the civilian share of started projects stays at or below the ratio.
- **Construction speed** (X011): output per factory is multiplied, per building type, by 1 + the `production_speed_buildings_factor` and `production_speed_<building>_factor` modifiers read from the start ideas, laws and unconditional start technologies (`common/ideas`, `common/technologies`), plus `--construction-speed-bonus` if given. Each contribution names its source row; one from a default-assumed law is `APPROXIMATED`, and the multiplier is `APPROXIMATED` because additive stacking is assumed. Negative source modifiers (for example a civilian-economy law) are applied as read. `_powered` and other-building modifiers, infrastructure's speed effect (no source value resolved), conditional, leader-trait, dynamic and state modifiers are listed UNRESOLVED and not applied.
- **Ignored:** trade and exports, and modifiers gained after the start. The economy law's other modifiers are listed as UNRESOLVED.

## Applying focus rewards to the plans (`focus_apply.py`, X050)

`opening_plan` and `force_for_date --goal` apply the unconditional (`SOURCE_DERIVED`) rewards of the route's focuses at each focus's base-speed completion date. `--no-focus-rewards` produces the same plan without them. PLANNING_APPROXIMATION only, never exactness evidence.

Applied:

- instant-build civilian and military factories and extra shared slots in states the tag owns at the start, to the `construction_plan` factory series (and the `force_for_date` production stage and checklist); a factory with no free slot in its state is not added and is counted in `focus_reward_log`;
- research slots and `add_tech_bonus` uses, to the `tech_schedule` / `tech_at_date` research schedule (only when research targets are given); technologies this brings in before the war date are passed to the `force_for_date` design stages;
- country/hidden ideas' `production_speed_*_factor` and `research_speed_factor` modifiers, including removals, swaps and timed ideas.

Every applied reward is listed with its date and every skipped reward with its reason (`focus_rewards` in `opening_plan`, `focus.rewards` in `force_for_date`). Simplifications (all `APPROXIMATED`): the route is assumed completed on base-speed dates with `available`/`bypass` not evaluated; reward factories and extra slots go to their own state's slots (X069; with `--no-slot-cap` one pooled slot count); later ownership changes are not checked; queued (non-instant) construction, other buildings, law/other idea categories, other modifiers and political rewards are skipped; a research-speed change affects research started on or after its date; a tech bonus is read as an addition to that technology's research-speed multiplier and `ahead_reduction` as years off its `start_year`, one bonus per technology, each use taken by the first matching technology in route order that starts on or after the grant date. With `--save`, no reward is applied (completed focuses are not read). Focus rewards completing on or after the war date are skipped. `design_availability` dates do not include focus rewards.

## Political power and law route (`law_path.py`, X053)

```
python -m tools.approx.law_path --tag <TAG> --target-law low_economic_mobilisation limited_conscription
    [--from-date D] [--until D] [--goal FOCUS|branch:IDEOLOGY] [--pp-base-period day|week] [--format text|json]
python -m tools.approx.opening_plan --tag <TAG> --goal ... --target-law ID ...
python -m tools.approx.force_for_date --tag <TAG> --war-date D --target-law ID ...
```

PLANNING_APPROXIMATION only, never exactness evidence. Political power accumulates daily from `NPolitics.BASE_POLITICAL_POWER_INCREASE` plus start ideas' and active laws' `political_power_gain` / `political_power_factor` (and, with a focus route, unconditional `add_political_power` rewards); each target's cost is read from `common/ideas`, else its slot's cost in `common/idea_tags` (`SOURCE_DERIVED`, file:line). Targets are adopted in the order given, assuming all political power goes to them. **The define is read as a daily gain although its source comment says "Weekly increase"** (`APPROXIMATED`; `--pp-base-period week` gives the other reading, on `law_path` only). Law `available`/`allowed` conditions, adviser purchases, other spending, the focus political-power cost, leader traits and stability or war-support effects are `UNRESOLVED`.

In `opening_plan` and `force_for_date`, adopted laws change from their adoption dates: construction speed, consumer goods (economy law), production modifiers (`force_for_date`), and conscription (recruitable manpower on the end or war date). Other law modifiers, including research speed, are listed as unapplied. `--target-law` is not combined with `--save` or a war-date sweep.

## Strategic resources at a date (`resources.py`, X054)

```
python -m tools.approx.resources --tag <TAG> --date <D> [--allocation JSON] [--construction-policy POLICY ...]
    [--save PATH] [--format text|json]
```

PLANNING_APPROXIMATION only, never exactness evidence. Oil, aluminium, rubber, tungsten, steel and chromium of the owned states (`history/states` `resources`, `SOURCE_DERIVED`), changed by `local_resources_factor`, `local_resources_<resource>_factor` and `country_resource_<resource>` from start (or save) ideas, laws and technologies. With `--allocation`, a `production_plan` run gives the factories on each line at `--date`; demand = `production_table` resources x factories (`APPROXIMATED`: the source does not state per factory or per line; the per-line figure is reported beside it), and shortfall = demand minus supply, never negative. Infrastructure and supply-route bonuses, ownership changes after the start or save date, other resource modifiers, exports and trade are `UNRESOLVED`; shortage effects on production speed are not modelled.

### Domestic resources against the frozen evidence (`resources_check.py`, X093)

```
python -m tools.approx.resources_check [--format text|json]
```

PLANNING_APPROXIMATION only. Compares the modelled ENG domestic totals on the accepted snapshot's date with the resource values that snapshot records, listing each evidence path and value. Only a recorded domestic total can be PASS or CONTRADICTED. The snapshot records subject resource transfers, a different quantity, so every row is NOT_COMPARABLE and `resources` stays EXPERIMENTAL. The frozen HOI4bin5 saves are not decoded. State ownership differences between 1936.1.1 and the evidence date are listed from unconditional history blocks; other ownership changes are `UNRESOLVED`.

### Resource-constrained plans (`--resources`, X055)

```
python -m tools.approx.production_plan --tag <TAG> --war-date D --allocation JSON --resources import|none
python -m tools.approx.force_for_date --tag <TAG> --war-date D --resources import|none
```

PLANNING_APPROXIMATION only. `import`: each day, civilian factories = sum over resources of ceil(shortfall x `cic`), where `cic` is read from each resource's definition in `common/resources/00_resources.txt` (the source of this conversion; not a defines key); they are deducted from `construction_plan`'s available civilian factories, and any amount beyond the available factories is reported as unfunded. Seller availability, trade-law export share, AI willingness, convoys and trade-cost modifiers are `UNRESOLVED`. `none`: a line using a resource short of domestic supply is reported unsupplied, with units and IC `UNRESOLVED`. Without `--resources`, output is unchanged. Not combined with `--optimise` or a war-date sweep; `force_for_date` applies it to the allocation it chose without resource limits, and refuses `--save` with it.

## Opening-years plan (`opening_plan.py`)

```
python -m tools.approx.opening_plan --tag <TAG> --goal branch:communism \
    --research-targets advanced_machine_tools \
    --construction-policy civ-first-until 1937.1.1 [--format markdown|json|text]
python -m tools.approx.opening_plan --tag <TAG> --goal <focus_id> --construction-policy split 0.5
```

This combines three existing planners into one dated plan for 1936.1.1 to 1938.12.31. It adds no mechanics of its own:

- **Focus sequence:** from the focus-path planner (a focus id) or branch mode (`branch:<ideology>`). Dates are the start date plus cumulative base days. A focus that completes after 1938.12.31 is marked `after_horizon`.
- **Research schedule:** the research-slot schedule for `--research-targets`, with both ahead-of-time penalty bounds.
- **Factories by month:** the construction simulation over 36 months.

All three sections, and the aggregated UNRESOLVED list, are `PLANNING_APPROXIMATION`. Interactions between the tracks are listed as UNRESOLVED and are not applied, for example focus rewards that grant factories, research slots or bonuses, or that change laws. Nothing in the tool is specific to a country.

**Example: a generic communist-path request.** For any tag, `--goal branch:communism` routes to the earliest focus whose reward lexically sets the communist ruling party, then dates it next to the research and construction tracks. For instance, `--tag ROM --goal branch:communism --research-targets advanced_machine_tools` gives:

- a six-focus route of 385 base days;
- `advanced_machine_tools` completing between 1938.10.12 and 1939.8.9 on 3 slots;
- monthly factory counts from 11 civilian and 7 military factories.

Any component's fail-closed error (unknown tag, focus, ideology or technology; infeasible route) stops the whole plan with exit 2.

## Designer bridge and air designs (`designer_bridge.py`, `air_designs.py`)

```
python -m tools.approx.air_designs --tag <TAG> --date 1938.1.1 --mission fighter|cas|naval|heavy \
    [--objective combat | air_attack | air_attack/ic] [--enemy TAG] [--top 5] [--limit 20000] \
    [--research-targets ID ...] [--priority-file F] [--assume-technologies ID ...] \
    [--dlc "By Blood Alone" ...] [--format json|text]
```

**Complete design generation (`air_generator.py`, L02d).** The certified Air Designer v0.8 exhaustive generator omits legal designs (on one 1936 light-fighter frame it emits 4 of 173). The tools here use a subclass that clears a slot after a rejected last choice; the certified source is unmodified. `--limit` bounds the designs generated **per airframe** (default 20,000); an airframe that reaches it is named in the report (mid-war heavy fighters do), and only its generated prefix is ranked. A small `--limit` therefore ranks a biased prefix. The Pareto pass keeps the same survivors as the certified pruner, computing each design's stat vector once.

`designer_bridge` runs a certified designer without changing it:

- **Bundle check:** the bundle file's sha256 must equal its row in `PROJECT_SOURCE_MANIFEST.txt`.
- **File check:** each `BEGIN FILE` record is rebuilt into a private temporary directory, and its sha256 must equal the hash embedded in the bundle.
- **Import:** only then is the designer package imported from that directory.
- **Compiled data:** the compiled game data (bundle 04) is checked against the manifest. Each of its provenance file hashes is checked against the pinned zip, and its `source_set_sha256` is recomputed.

Any mismatch fails closed. The Air Designer (bundle 11) and the Ship Designer (bundle 15) are bridged. For ships, the designer's embedded naval unlock index is used; its `source_set_sha256` must equal the compiled data's.

**Land Designer v0.14 (bundle 03, X014).** Bundle 03 embeds no per-file hashes, so it is verified by its bundle-level manifest sha256 only (`f7f54213…6631`). Its 76 records are written verbatim plus the one terminal newline the record format strips; terminal-newline identity with the lost original zip is not certifiable. The designer's tests expect the *full* compiled data (with `lossless` blocks), while bundle 04 is the compact form without them. The bridge therefore compiles the pinned zip with the bundle's own compiler (v1.0.3) and fails closed unless the result, with `lossless` removed, equals the verified bundle 04 exactly (provenance included). The bundle's tests read the pinned zip at the author's absolute path `/mnt/data/HOI4 basic information.zip`; the bridge links it there when it can (CI links it with `sudo`) and always requires it to be byte-identical to the pinned zip.

```
python -m tools.approx.designer_bridge --verify land [--run-tests]
```

- **Retained bundle tests:** the Land Designer's own tests minus the two golden suites (`tests/test_tank_goldens.py`, `tests/test_division_goldens.py`) and one test that loads the division golden corpus: 187 pass, 1 deselected.
- **Bundled examples:** `example_9_1_infantry_stats.json` is reproduced exactly from its template; the 9/1 infantry and medium-tank examples are legal; the tank and division generation examples emit designs.
- **Goldens:** the tank (19) and division (27) corpora are unrecoverable (HAR-2026-11-30-X014-LAND-GOLDENS, CLOSED_UNRECOVERABLE). They are reported `UNRESOLVED`, never run and never regenerated from the designer.
- **Trust level:** every Land-designer-derived tool (X015–X018 and their users) is `EXPERIMENTAL` until checked against a real reference.
- Any bundle hash mismatch, missing record, compiled-data mismatch, wrong author-path zip or retained-test failure fails closed with exit 2; nothing is written under `baseline/` or `working/`.

`air_designs` combines three steps:

1. It takes the technology set at the date from `tech_at_date`, plus any `--assume-technologies` (`APPROXIMATED`, user-asserted).
2. It runs the Air Designer's bounded exhaustive generation for the mission's designer role, then the designer's safe-default Pareto pruning.
3. It ranks the Pareto designs and lists the top N. The default objective is `combat` (R004, below); a single stat is an explicit option.

Each value is tagged:

- **Design stats and resources:** the designer's exact outputs (`SOURCE_DERIVED`).
- **Availability at the date, DLC set, ranking objective and generation bound:** `APPROXIMATED`. When the bound stops generation, the output says the Pareto set covers only the generated prefix.

Missions map to designer roles as follows:

| Mission | Designer role | Mission view | Naive single stat (library default) |
|---|---|---|---|
| `fighter` | `fighter` | `air_superiority` | `air_attack` |
| `cas` | `cas` | `cas` | `air_ground_attack` |
| `naval` | `naval_bomber` | `naval_bomber` | `naval_strike_attack` |
| `heavy` | `heavy_fighter` | `air_superiority` | `air_attack` |

Any other mission is `UNRESOLVED` and fails closed with exit 2; no substitute mission is used. A mission with no buildable design for the technology set is reported `UNRESOLVED`. `tech_at_date` excludes DLC-gated start technologies, so a country's starting air technologies may need to be named with `--assume-technologies`.

### Combat ranking of air and ship designs (default, R004; `air_naval_combat.py`)

`--objective combat` (the `air_designs` and `ship_designs` CLI/`build_report` default) fights candidate designs through the `air_matchup` / `naval_matchup` paths (certified Air Combat Simulator v2.7; certified Ship Designer adapter and Naval Combat Simulator v2.2; all unmodified).

- **Printed metric:** per opponent, (enemy IC damage - own IC damage) / (their sum) in an equal-IC engagement, in [-1, +1]; the score is the mean over the reference set. A pairing with no damage either way is ignored; a design with no informative pairing is not ranked.
- **Reference set:** the best opposing design for each of a few stats (duplicates merged). Opponents come from your own design pool, or from `--enemy TAG`'s designs at the date.
- **Air:** every Pareto design is fought, one expected-value combat at 35,000 IC per side, air-superiority view. Only `fighter` and `heavy` have a combat kernel. `cas` and `naval` are `UNRESOLVED` under `combat`: name a stat with `--objective`.
- **Naval:** one hull type per side, 72 hours, 12 of the most expensive design's IC per side. The simulator takes about 2 s per battle, so only `--combat-candidates` (default 8) designs are fought: the naive top plus the best per stat per IC and absolute.
- **Also printed:** the naive single-stat top's score and the combat top's head-to-head balance against it (empty when they are the same design).
- **Other callers** (`air_matchup`, `naval_matchup`, `force_for_date`, `branch_compare`, `production_table`) still rank by a single stat.
- **Limits:** ranks are relative to this reference set and bounded generation only. No usefulness acceptance suite covers air or ships.

## Ship designs (`ship_designs.py`)

```
python -m tools.approx.ship_designs --tag <TAG> --date 1938.1.1 \
    --hull destroyer|light_cruiser|heavy_cruiser|battleship|carrier|submarine \
    [--objective combat | torpedo_attack | heavy_attack/ic] [--enemy TAG] [--combat-candidates 8] \
    [--top 5] [--limit 200] [--max-hulls 2] \
    [--research-targets ID ...] [--assume-technologies ID ...] [--dlc "Man the Guns" ...] [--format json|text]
```

This follows the same steps as `air_designs`, using the bridged Ship Designer v0.5:

1. It finds the concrete hulls of the requested family that the technology set unlocks. Only the newest `--max-hulls` are searched; the older ones are listed.
2. For each hull, it runs the designer's bounded generation (`--limit` designs per hull), then its safe-default Pareto pruning.
3. It keeps only designs that the designer's own class resolution (`adapt_ship_stat_result`) puts in the requested class, and ranks them. The default objective is `combat` (R004, above); a single stat is an explicit option.

| Hull | Hull family | Class | Naive single stat (library default) |
|---|---|---|---|
| `destroyer` | `ship_hull_light` | DD | `torpedo_attack` |
| `light_cruiser` | `ship_hull_cruiser` | CL | `light_attack` |
| `heavy_cruiser` | `ship_hull_cruiser` | CA | `heavy_attack` |
| `battleship` | `ship_hull_heavy` | BB | `heavy_attack` |
| `carrier` | `ship_hull_carrier` | CV | `carrier_size` |
| `submarine` | `ship_hull_submarine` | SS | `torpedo_attack` |

Value tags and bounds work as for `air_designs`:

- **Design stats and resources:** `SOURCE_DERIVED`.
- **Availability, DLC set, objective and generation bounds:** `APPROXIMATED`. The bounds are printed.
- **Unresolved cases:** designs the designer cannot class-resolve, and a hull family with no unlocked hull or no buildable design, are `UNRESOLVED`.

An unknown hull fails closed with exit 2. Full-data enumeration is never run in CI.

## Tank designs (`tank_designs.py`)

```
python -m tools.approx.tank_designs --tag <TAG> --date 1938.1.1 \
    [--role armor|td|spg|spaa|flame|amphibious|light|medium|heavy|super_heavy|modern|land_cruiser] \
    [--enemy TAG] [--combat-candidates 12] [--combat-runs 20] [--seed 1] [--terrain plains forest] \
    [--chassis-class medium ...] [--objective combat|soft_attack_per_ic|breakthrough_per_ic|hard_attack_per_ic|armor|STAT[/ic]] \
    [--top 5] [--limit 300] [--upgrades] [--research-targets ID ...] [--assume-technologies ID ...] \
    [--dlc "No Step Back" ...] [--format json|text]
```

This follows the same steps as `air_designs`, using the Land Designer v0.14 bridged by X014:

1. It takes the technology set at the date from `tech_at_date`, plus any `--assume-technologies` (`APPROXIMATED`, user-asserted).
2. It lists the chassis that the certified generator's own availability rule admits for that technology and DLC set. A later technology set never offers fewer chassis.
3. For each available chassis (filtered by `--chassis-class`, or by a class given as `--role`), it runs the designer's bounded exhaustive generation (`--limit` legal designs per chassis). It then applies the designer's safe-default Pareto pruning over all generated designs.
4. It ranks the Pareto designs and lists the top N. The default objective is `combat` (R003, below). A single-stat objective such as `soft_attack_per_ic` is an explicit option.

### Combat ranking of tanks (default, R003)

Each candidate tank is placed, unchanged, in the same **reference armoured division** and fought with the R001 metric and matchup path (certified designer, Designer Combat Adapter and Land Combat Simulator, all unmodified).

- **Reference template (`APPROXIMATED`, printed):** 6 battalions of the line sub-unit that needs the design's archetype, plus 4 motorized (infantry when motorized is not legal at the date), no support companies.
- **Opponents:** with `--enemy TAG`, the `enemy_force` estimate for that tag; otherwise the bundled generic reference templates the same tag can field. Both sides hold exactly the same total equipment IC (M013c, below); `--ic-rounded` keeps the previous comparison, which rounds your division count down.

**Exact equal IC is the default (M013c, 2026-12-13).** The reference opponents cost 500-703 IC a division, so your side is often only 1-2 tank divisions and rounding down moved your budget by tens of percent, by a different amount for each design price. The two neighbouring whole counts are now weighted so your IC equals the enemy's; when one of your divisions costs more than the whole reference force, you field one and the enemy is scaled up the same way (linear mix, APPROXIMATED). This applies to `tank_designs`, the armour-role tank choice (`land_force_design`, `force_for_date`, `land_lab` tank designs) and the tank acceptance ranking and held-out fights. `--ic-rounded` (`tank_designs`, `acceptance`) keeps the previous comparison; `--ic-exact` is still accepted. **Known limitation:** ranking against the infantry reference set does not pick the best tank-against-tank design. For ROM medium tanks at 1936.6.1 (the R003 regression) the recommendation still out-trades the single-stat top (exchange above 0.5) but scores below 1.0 head to head; a strict `xfail` records this. A `SAME_TEMPLATE` head-to-head passes by construction and is printed as such. `m013_ic_exact_measurement.json` and `m013b_tank_exact_ic_records.json` are the earlier measurements. Example: `python -m tools.approx.tank_designs --tag ROM --date 1939.9.1 --role light --research-targets basic_light_tank_chassis improved_light_tank_chassis --format text`.
- **Metric:** `win_rate + exchange`, averaged over opponents, terrains, attack and defence. The metric, opponents, runs and seed are printed.
- **Search:** the generator stops at `--limit` in module-id order, so a truncated search is merged with one sub-search per available main armament (at most 24, 40 designs per chassis each). Other slots can still be covered only by the generated prefix.
- **Screening:** at most 200 distinct-stat designs are fought once in the expected-value engine; the best `--combat-candidates` (plus the naive `soft_attack_per_ic` top) are ranked with the stochastic engine.
- **No fallback:** designs with no line sub-unit (for example super-heavy) are listed as not fought. If none can be fought, the ranking is empty and `UNRESOLVED`; no single-stat ranking is substituted.
- **Known limitations:** one template composition; reliability, fuel and resource costs are not modelled, nor are the items R001 lists. Scores against the generic opponents can be low for every design, so compare them with each other, not with 1.0. Technology sets with only one weak gun give little to choose between. The R007 tank acceptance scenarios (`acceptance.py --tool tank_designs`) cover it; see the acceptance section.

`production_table`, `production_plan` and other callers of the library function `designs_for` **still rank tanks by a single stat**. `land_force_design` (and so `force_for_date`'s land stage) ranks tanks by this combat objective by default since R005; `--tank-objective soft_attack_per_ic` (or another single stat) is the explicit option.

A class role such as `--role medium` means the `armor` role on that chassis class. `td`, `spg`, `spaa`, `flame` and `amphibious` are the designer's own role aliases.

Each value is tagged:

- **Design stats and resources:** the designer's exact outputs (`SOURCE_DERIVED`). They equal a direct `TankStatCalculator` call. The Land tank golden corpus is unrecoverable (`HAR-2026-11-30-X014-LAND-GOLDENS`), so the output also states these values are **EXPERIMENTAL** against golden verification. Goldens are never regenerated.
- **Availability at the date, DLC set (default No Step Back), ranking objective, per-chassis bound and upgrade levels:** `APPROXIMATED`. Design upgrades stay at level 0 unless `--upgrades` is given. A truncated chassis is named, and the output says the Pareto set covers only the generated prefix.
- **Not applied, listed `UNRESOLVED`:** MIO traits and policies, design-company bonuses, doctrine and idea equipment modifiers, and Army-XP costs.

An unknown role or chassis class fails closed with exit 2. A role with no buildable design for the technology set is reported `UNRESOLVED`. Roles other than `armor` can be slow to generate, because their legal designs are sparse in the walk order, so keep `--limit` small. Full enumeration is never run in CI.

## Division template evaluation (`division_eval.py`)

```
python -m tools.approx.division_eval --tag <TAG> --date 1936.6.1 --template infantry_9_1|<file.json> \
    [--stat-context date|none] [--research-targets ID ...] [--assume-technologies ID ...] \
    [--dlc NAME ...] [--format json|text]
```

It evaluates one division template with the certified Land Designer v0.14 bridged by X014:

1. It takes the technology set at the date from `tech_at_date`, plus any `--assume-technologies` (`APPROXIMATED`, user-asserted).
2. The template is either a generic **count template** (`{"name", "line": {sub_unit: count}, "support": [sub_unit, ...]}`; bundled examples in `division_templates/`: `infantry_9_1`, `infantry_7_2`, `infantry_10`) or a full Land Designer `DivisionTemplate` JSON, whose explicit equipment is kept as given.
3. For a count template, each battalion's equipment requirement gets the newest variant of that archetype (by source `year`, then id) that a technology in the set unlocks through `enable_equipments`. A requirement with no unlocked variant is `UNRESOLVED`, and the template is then not evaluated. This includes modular tank archetypes, which need a tank design. Equipment unlocked only inside a `limit` block is not counted and is listed.
4. It checks legality with the certified `DivisionLegalityValidator` and computes full-strength stats with the certified `DivisionStatCalculator`.

Each value is tagged:

- **Legality verdict, issue codes and stats:** the designer's exact outputs (`SOURCE_DERIVED`). An illegal template is reported with the validator's own issue codes (for example `subunit_not_unlocked`) and is never repaired; its stats are labelled as an illegal template's. The Land division golden corpus is unrecoverable (`HAR-2026-11-30-X014-LAND-GOLDENS`), so the output states these values are **EXPERIMENTAL**. The only stat reference used in regressions is the bundle's own shipped example (`examples/divisions/example_9_1_infantry_stats.json`). It is reproduced exactly through the CLI from the bundled full template, and from the `infantry_9_1` count template with resolved equipment, under `--stat-context none`.
- **Availability at the date, equipment choice, count-template layout and DLC set:** `APPROXIMATED`. Each sub-unit type fills its own columns, at most `max_line_rows` per column.
- **Stat context:** `date` (default) passes the date's technologies to the designer's battalion context, so source technology stat bonuses apply. `none` is the designer's default empty context.
- **Not applied, listed `UNRESOLVED`:** doctrines, ideas, MIO and design-company bonuses, and other country stat modifiers.

An unknown sub-unit, a non-positive count or a missing template fails closed with exit 2.

## Division templates for a width (`division_designs.py`)

```
python -m tools.approx.division_designs --tag <TAG> --date 1936.6.1 --width 20 \
    [--role infantry|mobile|armor] [--line-units ID ...] [--support-units ID ...] \
    [--objective combat|soft_attack_per_ic|defense_per_ic|breakthrough_per_ic|hard_attack|STAT[/ic]] \
    [--enemy TAG] [--combat-candidates 12] [--combat-runs 20] [--seed 1] [--terrain plains forest] \
    [--top 5] [--limit 2000] [--width-slack 0] [--max-support 2] [--stat-context date|none] \
    [--assume-technologies ID ...] [--dlc NAME ...] [--format json|text]
```

It searches division templates of a target combat width with the certified Land Designer v0.14:

1. It takes the technology set at the date from `tech_at_date`, plus any `--assume-technologies`.
2. It builds the candidate pools. Line sub-units come from the role's battalion groups (`infantry`: infantry and combat support; `mobile`: mobile and mobile combat support; `armor`: adds armor groups) or from `--line-units`. Support companies are every support sub-unit, or `--support-units`. Each gets the newest unlocked equipment per requirement (the `division_eval` rule). Sub-units the certified generator's own candidate rule rejects (not unlocked, DLC or position) are listed under `not_available`. Sub-units with unresolvable equipment are listed `UNRESOLVED`; this includes every modular tank unit, which needs a tank design.
3. The certified `DivisionConstrainedGenerator` enumerates legal canonical layouts with `combat_width` between `W - slack` and `W`, at most `--max-support` support companies, stopping after `--limit` templates. The certified `DivisionParetoPruner` (safe-default policy) then prunes them.
4. It ranks the templates and lists the top N. The default objective is **`combat`** (R001); the single-stat objectives are explicit options.

**Combat ranking** (`division_combat.py`; certified Land Combat Simulator v2.9 and Designer Combat Adapter, unmodified, called through the `division_matchup` path):

- **Candidates:** the whole-pool Pareto set is merged with the Pareto sets of every two-line-unit sub-pool (at most 15 sub-pools, 150 generated templates each). A screening pool (the top of each single-stat ranking, plus the best by soft attack and by defence per IC of every line composition, at most 200) is fought once in the deterministic expected-value engine. The best `--combat-candidates` N (printed), plus the naive soft-attack-per-IC top, are ranked with the stochastic engine at a fixed `--seed`.
- **Opponents:** with `--enemy`, that tag's top two adapter-accepted templates at the date (the `enemy_force` estimate). Otherwise the bundled generic templates `infantry_10`, `infantry_7_2` and `infantry_9_1` that the same tag can field legally at the date (printed).
- **Equal IC:** the opponent fields twice the divisions that fill the terrain's base width; you field what the same total equipment IC buys (rounded down, at least 1).
- **Metric (printed):** mean over opponent × terrain × attack/defence of `win_rate + exchange`, range 0..2. `exchange = e / (e + m)` with e and m the enemy's and your fractions of starting manpower lost.
- **Not modelled (printed):** generals, doctrines, tactics; air; planning, entrenchment, experience, supply, weather, rivers, forts; movement and long campaigns; manpower, resource and training cost; mixed forces and AI behaviour.
- **Limits:** the generator still stops at `--limit` in unit order, so a better template can lie outside the searched sets. Rounding to whole divisions moves the equal-IC comparison by up to one division. A high rank is relative to these opponents only. No usefulness acceptance suite exists yet (queued as R002).

Each value is tagged:

- **Legality and stats:** the designer's exact outputs (`SOURCE_DERIVED`). Each listed template passes a direct `DivisionLegalityValidator` call and equals a direct `DivisionStatCalculator` call. The output states they are **EXPERIMENTAL**, because the Land division golden corpus is unrecoverable.
- **Availability at the date, candidate pools, equipment choice, search bounds and the objective:** `APPROXIMATED` and printed. When `--limit` stops generation, the output says the Pareto set covers only the generated prefix.
- **Not applied, listed `UNRESOLVED`:** doctrines, ideas, MIO and design-company bonuses. A single-stat objective is a stat ratio, not a combat simulation. The combat score is `APPROXIMATED`.

An unknown role, a support unit given as a line unit (or the reverse), or invalid bounds fail closed with exit 2. Keep `--limit` and `--max-support` small for wide pools. CI runs only a bounded smoke search.

## Land recommendation acceptance suite (`acceptance.py`, R002)

```
python -m tools.approx.acceptance [--tool T ...] [--tag TAG ...] [--date D ...] [--check | --out FILE]
```

Scenarios: `division_designs` (infantry role) and `land_force_design` (infantry, mobile, armor roles) for ROM, GER and ENG at 1936.6.1, 1939.9.1 and `1939.9.1+research` (R010; see below). Bounds: width 20, template limit 100, one support company, 12 combat candidates, 20 runs, plains and forest, bundled reference opponents (printed per scenario and role: infantry references, plus cavalry and motorized references for the mobile and armor roles since R006), ranking seed 1, held-out seed 101. These bounds are narrower than the CLI defaults, so the verdicts cover only them.

For each role the recommended template must, on the held-out seed, (a) not lose head-to-head against the naive top `soft_attack_per_ic` template at equal equipment IC (mean exchange >= 0.5), and (b) not be dominated, in both mean win rate and mean exchange against the reference opponents, by any other simulated candidate. A role with no recommendation is FAIL.

**R006 diagnosis (GER and ENG, both dates; recorded FAIL for mobile and armor).** Findings, each reproducible with `python -m tools.approx.acceptance --tool land_force_design --tag GER --date 1939.9.1`:

1. *Same template for two roles (cause: role pool).* The `mobile` pool is the mobile line and support groups; the `armor` pool adds the `armor` groups, but every armor line unit is a modular tank sub-unit that needs a tank design, and `land_force_design` did not then (before M011c) insert tank designs into the division pools (listed UNRESOLVED). Without them the two pools are identical, so both roles get the same ranked list and the same recommendation. This is not fixed here: the verdicts stay one result reported twice, and "armor" is a mobile-only role until designs are inserted (Milestone B).
2. *Opponent blind spot (cause: opponent set; fixed).* Every role was ranked only against infantry references (`infantry_10`, `infantry_7_2`, `infantry_9_1`). A mobile force is likely to meet mobile enemies, and the 1352 IC motorized recommendation (previously `division-41f2a94c64490b0c`) had never fought one. From R006 the `mobile` and `armor` roles are also fought against `cavalry_10` and `motorized_10` (new bundled generic templates; printed per role as `opponents_by_role`, `APPROXIMATED`). The acceptance non-domination check uses the same per-role set, so the ranking and the check agree; the head-to-head criterion is unchanged. The recommendation moves to `division-1863df6410e522e6` (artillery + 4 motorized artillery brigades + 4 motorized).
3. *Remaining failure (not fixed).* The naive top `soft_attack_per_ic` template (artillery + 10 cavalry, 642 IC, defence 226) still beats every recommended motorized template at equal equipment IC (mean exchange 0.26, win rate 0.03 on the held-out seed). At equal IC the cavalry template fields about twice as many divisions as the 1288-1352 IC motorized ones, the metric's `win_rate + exchange` over all cells still ranks the motorized template above it, and so the ranking and the head-to-head disagree (non-transitive matchups). Candidate fixes for a later task: add the pool's own stat-top templates to the ranking opponents (in-sample for this acceptance check, so it would need a different held-out rival), or rank on worst-case cells rather than the mean. The verdict stays FAIL and the product-readiness gate stays NOT READY.

**M011c (2026-12-13): the armor role is now a tank division.** The land scenarios build the armor candidates with the
top light tank design (K = 1, the scenarios' existing tank bound of one light class), using the start's NSB armour
technologies under No Step Back for the tank and armor stages only. Infantry and mobile inputs are unchanged, so only
the armor entries were re-run and re-recorded; `--check` in CI re-runs each whole scenario. The R006 finding 1 above
(mobile and armor identical) no longer holds for the armor role. These verdicts cover light tanks only, against the
bundled infantry, cavalry and motorized references (no enemy tanks or anti-tank specialists), so they do not show that
the tank division is a good use of industry against infantry divisions of another design.

**R012: ranking stability (`rank_stability.py`, 2026-12-09).** Every judged role in the acceptance record now carries a `stability` object beside its verdict (it never changes the verdict). The recommendation of the first ranking (ranking seed 1) is re-ranked among the same candidates with a second rank seed (the held-out seed 101) and the terrain order reversed (land and tank: the held-out fights already run for the verdict are the second ranking; cell means do not depend on cell order). Air and naval kernels are expected-value models with no seed, so their second ranking re-ranks the candidates on the held-out score parts only (held-out budgets or fleet sizes and the held-out opponent set; a part unknown for any candidate is left out for all). Metric: the score margin (mean per-battle `win_rate + exchange`; for air and naval, mean of the parts) of the second ranking's top over the runner-up (same top) or over the first ranking's top (top changed), with a paired bootstrap over battles (land/tank battles = opponent x terrain x attack/defence cells; air/naval battles = the held-out parts): 1000 resamples, bootstrap seed 7, central 95% interval, all printed. Status: `STABLE` (same top; `margin_separated` false and a printed note when the interval includes zero); **`UNSTABLE`** (top changed and the interval of the new top's margin over the old one includes zero); `TOP_CHANGED` (top changed, interval excludes zero; shown, not hidden); `NOT_ASSESSED` (fewer than two candidates or no common battles; never counted as stable). Simplifications (APPROXIMATED, named in each record): the same candidate set is re-scored, screening is not repeated; air and naval have only 3-4 battles, so their intervals are coarse and, because the expected-value kernel is scale-free, the budget parts add little independent information. Local check (Python 3.13): `division_designs:ROM:1936.6.1` infantry STABLE, margin 0.0219 [0.0083, 0.0338] over 8 battles; `air_designs:GER:1939.9.1` fighter STABLE but margin 0.0015 [-0.0189, 0.0117] over 3 parts, i.e. top not separated. The committed `acceptance_results.json` is **not regenerated in this commit** (a full regeneration exceeds the run time); the `stability` fields appear in the record at its next regeneration, and `--check` compares verdict, recommended and naive ids only, so it is unaffected. Reports of `division_designs`/`tank_designs` outside the acceptance suite do not yet print stability (not done; see the receipt).

**R010: technology sets and researched later-date scenarios.** Every scenario record now carries `technologies` (count, sha256 of the sorted ids, and the research targets used), and the output prints them. Disclosure finding: the 1936.6.1 and 1939.9.1 scenarios use the *same* technology set for each tag (ROM 10, GER 14, ENG 14 start technologies, identical hashes), because `tech_at_date` is given no research targets, so their identical recommendations say nothing about a later date. The `1939.9.1+research` scenarios (`--date 1939.9.1+research`) give `tech_at_date` the design-driven targets of `land_research_targets`: the unlock technologies (read from the pinned files' unlock index) of the land equipment levels and sub-units in `RESEARCH_EQUIPMENT` / `RESEARCH_SUBUNITS` (the choice of parts is an APPROXIMATED gameplay parameter), scheduled from 1936.1.1 with the default research plan; only technologies completed by the date under both penalty bounds are added (ROM 16, GER 23, ENG 23 technologies). Idle research slots, focus/event technologies and DLC-conditioned technologies stay unmodelled (UNRESOLVED). The `--check` mode also fails when a scenario's technology set differs from the record. Verdicts of the new scenarios are in `acceptance_results.json` and are shown, not hidden, when they FAIL.

**R007: tank recommendations (`--tool tank_designs`, 2026-12-08).** Scenarios `tank_designs:{ROM,GER,ENG}:{1936.6.1,1939.9.1}` (six; CI job `acceptance-tank`). Per chassis class (`light`, `medium`, `heavy`, `super_heavy`, `modern`, `land_cruiser`) the combat-recommended tank (top of `tank_designs` `--objective combat`, ranking seed 1, 12 candidates, 20 runs, design limit 300) is fielded in the same reference armoured division as the naive top `soft_attack_per_ic` tank (`tank_combat.Reference`: 6 tank + 4 companion battalions) and fought at exactly equal equipment IC (M013c) on the held-out seed 101 over plains and forest, both postures, against the reference infantry opponents. FAIL when the head-to-head mean exchange is below 0.5 or when another simulated candidate is at least as good in mean win rate and mean exchange and better in one (same rules as the land suite). **A class with no fightable design at the date is recorded `NO_CANDIDATE`, never PASS**; a scenario passes only when at least one class was evaluated and every evaluated class passes, and a scenario with no evaluated class is `NO_CANDIDATE` (the front door stays NOT READY). *Technology set (APPROXIMATED parameter):* the start technologies of ROM, GER and ENG hold no tank chassis, so without research every scenario would be empty; the scenarios therefore give `tech_at_date` the unlock technologies of `light_tank_chassis_1/2`, `medium_tank_chassis_1/2` and `heavy_tank_chassis_1` (read from the pinned files' unlock index) and keep only those completed by the date under its default research plan. Recorded verdicts (re-recorded at exactly equal IC by M013c, declared start): `tank_designs:ENG` 1936.6.1 and 1939.9.1 and `GER` 1936.6.1 and 1939.9.1 are PASS; `ROM` 1936.6.1 and 1939.9.1 are FAIL (`medium`: the recommendation loses the head-to-head to the naive tank, exchange 0.494). In all six scenarios `light` passes **by construction** (`SAME_TEMPLATE`: the recommendation is the naive design), and so does `heavy`; only `medium` is a real head-to-head test (ENG and GER exchange 0.504). `super_heavy`, `modern` and `land_cruiser` are `NO_CANDIDATE`. `tank_designs` stays NOT READY. The failures are shown, not hidden, and no threshold, seed or scenario was changed to alter them. Limits: a PASS or FAIL this close to 0.5 is weak evidence (20 runs on one held-out seed); the recommendations are judged only against infantry templates, not enemy tanks or anti-tank specialists; the reference division composition is one APPROXIMATED choice.

**R008: air recommendations (`--tool air_designs`, 2026-12-08).** Scenarios `air_designs:{ROM,GER,ENG}:{1936.6.1,1939.9.1}` (six; CI job `acceptance-air`). For each mission the combat-recommended design (top of `air_designs --objective combat`, design limit 20,000 per airframe, every ranked candidate kept) is judged only for missions with a certified combat kernel: `fighter` and `heavy` (the Air Combat Simulator v2.7 fighter kernel, `air_matchup.DESIGNER_MISSIONS`). **`cas` and `naval` have no certified kernel and are recorded `UNRESOLVED`, never PASS**, so every air scenario is at best `UNRESOLVED` and `air_designs` stays NOT READY on the front door until such a kernel exists. *Held-out data:* the certified kernel is an expected-value model with no random seed, so the held-out dimensions are (a) the equal-IC budget per side (ranking 35000 IC; held out 10000 and 100000 IC) and (b) an opposing reference set built from stats the ranking never used (`air_superiority`, `reliability`). The recommended design FAILs when its IC-damage balance against the naive top `air_attack` design (the single-stat default) is below 0 at either held-out budget, or when another ranked candidate scores at least as high on every part (the three budgets and the held-out opponent set) and higher on one. *Technology set (APPROXIMATED parameter):* the start technologies of ROM, GER and ENG hold no airframe, so each scenario gives `tech_at_date` the unlock technologies of `small_plane_airframe_0/1`, `large_plane_airframe_0`, `fighter_equipment_0/1`, `heavy_fighter_equipment_1`, `engine_1_1x`, `light_mg_2x`, `aircraft_cannon_1_1x` and `radio_navigation_1` (pinned unlock index) and keeps those completed by the date under its default plan. Recorded verdicts: all three 1936.6.1 scenarios have no airframe by the date (`fighter` and `heavy` `NO_CANDIDATE`); at 1939.9.1 `fighter` PASS for all three tags (recommended `aircraft-97a099d9fdb66374`, 86 candidates, held-out balance against the naive top +0.437 at both budgets, mean score +0.293 against the ranking's reference set and +0.375 against the held-out opponent, versus -0.176 and -0.118 for the naive top, dominated by none), `heavy` `NO_CANDIDATE` (no heavy fighter technology completes), `cas` and `naval` UNRESOLVED; each scenario verdict is therefore UNRESOLVED. Limits: ROM, GER and ENG produce the same fighter result because the same technologies are reached and the air search uses no country modifiers; the balance is identical at both held-out budgets because the expected-value combat is scale-free (the budget holdout adds no independent information, which is disclosed rather than hidden; the held-out opponent set does); only one opposing design family (the own pool) is used, and range, radar, weather, doctrines and aces are not modelled. No threshold, seed or scenario was weakened. **Regenerated 2026-12-14 (L02d, complete design generation; the figures above describe the superseded record):** all verdicts are unchanged, but the recommended design changed in every fighter and heavy result, with far more ranked candidates (for example ROM 1939.9.1 fighter: 86 to 504 candidates, `aircraft-97a099d9fdb66374` to `aircraft-2966d865b37a5927`; heavy results reach about 30,000 candidates). ENG 1936.6.1 fighter is now reported UNSTABLE (the two stability passes name different top designs, margin interval includes zero), where it was STABLE. `acceptance_results.json` holds the current values.

**R009: ship recommendations (`--tool ship_designs`, 2026-12-08).** Scenarios `ship_designs:{ROM,GER,ENG}:{1936.6.1,1939.9.1}` (six; CI job `acceptance-ship`). Hulls judged: `destroyer` and `light_cruiser` (design limit 300 per hull, at most 2 hulls searched, 8 combat candidates, 72 h battles, the combat ranking of `ship_designs --objective combat` against the own design pool). **Hulls not run:** `heavy_cruiser`, `battleship`, `carrier` and `submarine` (listed in `SHIP_BOUNDS["hulls_not_run"]`, not dropped silently): no research targets for their hulls and modules are defined in this suite, and their per-battle time was not measured. Measured on a local Claude Code checkout with three scenarios in parallel (Python 3.13): destroyer about 300 s and light cruiser about 200 s per 1939.9.1 scenario (generation, ranking and held-out fights); CI per-job time is recorded from the first CI run, not predicted. *Held-out data:* the certified naval kernel is an expected-value model with no random seed, so the held-out dimensions are (a) the fleet size (ranking 12 ships of the dearest design per side; held out 6 and 24) and (b) an opposing set built from stats the ranking never used (`armor`, `speed`). The recommended design FAILs when its IC-damage balance against the naive top single-stat design (`torpedo_attack` for destroyers, `light_attack` for light cruisers; equal IC per side) is below 0 at either held-out fleet size, or when another simulated candidate scores at least as high on every part (ranking and held-out fleet sizes and the held-out opponent set) and higher on one. A hull with no design at the date is `NO_CANDIDATE`, never PASS; a scenario with no judged hull is `NO_CANDIDATE`. *Technology set (APPROXIMATED parameter):* the start technologies of ROM, GER and ENG hold no naval hull, so each scenario gives `tech_at_date` the unlock technologies of `ship_hull_light_1/2`, `ship_hull_cruiser_1/2`, the light and cruiser engines, `ship_armor_cruiser_1/2`, the light, light-medium and medium batteries, secondaries and torpedoes 1 and 2 (pinned unlock index) and keeps those completed by the date under its default plan. Recorded verdicts: all three 1936.6.1 scenarios `NO_CANDIDATE` (no hull completes). At 1939.9.1 `destroyer` PASS for all three tags (recommended `ship-4a834cb96c82ebc0` against the naive top `ship-b09d2d8bc91187f8`: held-out balance +0.135 at 6 ships and +0.156 (ROM, GER) or +0.135 (ENG) at 24 ships; mean score +0.157 against the ranking reference set versus +0.026 for the naive top, +0.409 against the held-out opponent versus +0.290; dominated by none of 8 simulated candidates out of 600 Pareto designs). `light_cruiser`: ENG PASS (recommended `ship-0ace885d40f1153c` against `ship-ba66d7eafbd0f9a1`, balance +0.099 at both fleet sizes, dominated by none of 8); ROM and GER `NO_CANDIDATE` (the designer reports no buildable CL design for their technology set; the cause was not investigated). All three 1939.9.1 scenarios are therefore PASS, but `ship_designs` stays NOT READY on the front door because the 1936.6.1 scenarios have no candidate. Limits: the destroyer Pareto set is the generated prefix (generation stopped at the limit of 300 per hull, 600 designs), so a better design outside the prefix is not seen; only 8 of the Pareto designs are fought (stat screen); the balance is nearly identical across fleet sizes because the expected-value combat is scale-free apart from whole-ship rounding, so the fleet-size holdout adds little independent information (disclosed; the held-out opponent set does); one hull type per side, no screening, air wings, doctrines, admirals or modifiers; ROM and GER results coincide because the same technologies are reached. No threshold, seed or scenario was weakened.

**M015: why there was no light cruiser (2026-12-13).** The cruiser hull's `fixed_ship_fire_control_system_slot` is `required = yes` (`common/units/equipment/ship_hull_cruiser.txt`); it takes a fire-control system (the first, `ship_fire_control_system_0`, comes from `electronic_mechanical_engineering`) or a sonar. The R009 research targets named neither, so a tag that does not start with one had no buildable cruiser. That was ROM and GER with start technologies read undeclared; with Man the Guns declared (M014b) GER holds sonar, so only ROM was still affected. The designer was right and the acceptance targets were incomplete: they now include `ship_fire_control_system_0`. This also gives GER fire control: its recommended light cruiser changes at both dates and is still the naive design (`SAME_TEMPLATE`, as before), so GER's cruiser `PASS` holds by construction and is weak evidence. ROM 1939.9.1 `light_cruiser` moves `NO_CANDIDATE` -> `PASS`; ROM 1936.6.1 stays `NO_CANDIDATE` because no cruiser hull is researched by then. When `ship_designs` finds no design, it now names each required slot that nothing in the technology set can fill and the technologies that unlock one. The R009 paragraph above describes the record before M014b and M015.

`acceptance_results.json` is the record. The workflow's `acceptance` matrix re-runs each scenario with `--check` and fails when verdicts or recommended templates differ from the record. A recorded FAIL does not fail CI; it is reported: `python -m tools.approx list` shows **NOT READY** for a tool unless all nine of its scenarios (six for `tank_designs`) are recorded PASS. PASS means only that the recommendation holds up inside the APPROXIMATED battle setup; it is not golden verification and not a trust-status change.

**M012 ranking modes (2026-12-11).** `--scoring mean|worst-cell|rival` (`division_designs`, `land_force_design`; land templates only, ignored for tanks) selects the combat order. `mean` (default for infantry; mobile and armor default to `worst-cell` since M012b) is the metric above. `worst-cell` ranks by the lowest win rate + exchange of any single opponent x terrain x posture cell. `rival` also fights each candidate against the 3 other best templates of the screen. Measured on `land_force_design` GER and ENG with the start technologies (`m012_scoring_measurement.json`; same bounds, seeds and opponents as the acceptance suite; reproduce with `python -m tools.approx.m012_scoring_measurement --tag GER ENG --date 1936.6.1 --out FILE`):

| Mode (GER and ENG alike) | infantry | mobile | armor |
|---|---|---|---|
| `mean` | PASS | FAIL (exchange 0.26 vs naive) | FAIL (0.26) |
| `worst-cell` | **FAIL** (dominated by another candidate) | PASS, pick = naive template | PASS, pick = naive template |
| `rival` | PASS (GER pick changes) | FAIL (0.26) | FAIL (0.26) |

Neither mode removes the failures without a new one, so the default and the acceptance record are unchanged and Milestone A readiness is unaffected. The `worst-cell` mobile/armor pass means the mode picks the naive artillery + cavalry template, not that it found something better. That was the all-roles decision; M012b below changes the default for two roles.

**M012b per-role default (2026-12-11).** The `mobile` and `armor` roles now default to `worst-cell` (`division_combat.ROLE_DEFAULT_SCORING`); infantry stays `mean`, and an explicit `--scoring` still wins. Measured on mobile and armor under both modes for ROM (1936.6.1, 1939.9.1, 1939.9.1+research), ENG +research and GER +research (`m012b_role_default_measurement.json`; GER and ENG start technologies are the M012 file above): no new failure and no changed recommendation outside GER and ENG with start technologies. There the mobile and armor verdicts go FAIL to PASS **only because the recommendation is now the naive `soft_attack_per_ic` template itself** (artillery + cavalry, `SAME_TEMPLATE`): the head-to-head test passes by construction and shows nothing better than the baseline. It is a trade, not a gain on every measure. Held-out seed, reference opponents: the old mean pick won more (win rate 0.28 against 0.08) and scored higher (win + exchange 0.61 against 0.56), the new pick exchanges casualties better (0.49 against 0.33) and beats the old pick head-to-head (the old pick's side: exchange 0.26, win rate 0.03). The `armor` role still holds no tanks (designs are not inserted). Infantry and Milestone A are unchanged.

## Land force design: tanks plus divisions (`land_force_design.py`)

```
python -m tools.approx.land_force_design --tag <TAG> --date 1936.6.1 [--width 20] \
    [--tank-roles light medium heavy] [--division-roles infantry mobile armor] \
    [--objective OBJ | --tank-objective OBJ --division-objective OBJ] [--top 3] \
    [--enemy TAG] [--combat-candidates 12] [--combat-runs 20] [--seed 1] [--terrain plains forest] \
    [--tank-limit 100] [--division-limit 500] [--max-support 1] [--width-slack 0] [--upgrades] \
    [--research-targets ID ...] [--priority-file F] [--assume-technologies ID ...] [--dlc NAME ...] \
    [--format text|json|markdown]
```

This is the single country-general Land entry point. It combines `tech_at_date` (X013), `tank_designs` (X015) and `division_designs` (X017) into one report with four sections:

1. **Technologies assumed:** the `tech_at_date` set at the date plus any `--assume-technologies`, the date assumption, and the research plan used (targets, slots, heuristic, speed; none when no targets are given).
2. **Best tank designs per tank role:** by default (R005) `tank_designs.combat_section` for each role, the R003 combat ranking (tanks fought inside the reference armoured division, same opponents, runs, seed and terrains as the division stage, `--enemy` estimate when given, `--combat-candidates/--combat-runs/--seed/--terrain` shared with the division stage; the metric, opponents, seeds and terrains are printed per role). `--tank-objective soft_attack_per_ic` (or any single stat) uses `tank_designs.designs_for` unchanged and adds an `UNRESOLVED` note that no combat claim is made. The default roles are the chassis classes light, medium and heavy. The `td`, `spg` and other designer roles are accepted, but their per-chassis limit counts legal designs only, so a role with few legal designs can search for a long time. Keep `--tank-limit` small for them.
3. **Best division templates per division role:** for each role at the target width, ranked by default by the `combat` objective described above (R001); a single-stat `--objective`/`--division-objective` uses `division_designs.designs_for` unchanged. The tank designs are still not inserted into the armor division templates (UNRESOLVED). `force_for_date`, `enemy_force`, `vs_enemy` and `branch_compare` still use the soft-attack-per-IC ranking unless given an objective.
4. **Unresolved / approximated (aggregated):** every `UNRESOLVED` and `APPROXIMATED` item from every section. Each item lists the sections it came from, and duplicates are merged.

The value tags are the source tools' own tags. Design and template stats are the certified Land Designer v0.14's exact outputs (`SOURCE_DERIVED`). They are **EXPERIMENTAL**, because the Land golden corpus is unrecoverable. Availability at the date, search bounds, candidate pools and objectives are `APPROXIMATED`. Armor division templates hold a tank design (see below). Doctrines, ideas, MIO and design-company bonuses are also not applied. The same DLC set (default No Step Back) is used for both tanks and divisions. There are no per-tag defaults. An unknown tank or division role, or an unknown research target, fails closed with exit 2. CI runs only a bounded smoke search.

### Armor divisions with a specific tank design (M011a; default since M011c)

```
python -m tools.approx.land_force_design --tag GER --date 1939.9.1 --division-roles armor --tank-roles light \
    --tank-limit 5 --tank-objective soft_attack_per_ic --division-limit 100 --top 1 --format text
python -m tools.approx.force_for_date --tag GER --war-date 1939.9.1 --division-roles armor --tank-roles light \
    --tank-limit 5 --division-limit 20 --division-objective soft_attack_per_ic --objective fieldable --grid-step 0.5
```

Whenever the armor role is requested, its candidates are built with the top K ranked tank designs of each
`--tank-roles` class (default K = 1; `--armor-tank-designs K` sets it): the design's stats and IC enter the division's
combat evaluation, and `force_for_date` plans that design as a production line when armor is the production role (the
first `--division-roles` entry, or armor whenever `--armor-tank-designs K` is given explicitly).
`--armor-tank-designs 0` keeps the previous chassis-less pool for comparison; that pool can fill a tank sub-unit with a
bare chassis and has no tank design. `--armor-design-templates N` bounds the templates per generator pool (default
`--division-limit`). Both bounds are printed. Sub-units that would be filled with a bare modular chassis are rejected
and listed; with no tank design there is no armor recommendation.

**Tank technologies (APPROXIMATED scope, SOURCE_DERIVED content):** the tank and armor stages also hold the NSB armour
technologies the country starts with under the enabled DLC set (default No Step Back), listed in
`technologies.armor_start_technologies`. Infantry and mobile roles do not read them. APPROXIMATED: one tank design per
template (no mixed classes); templates without a tank are left to the mobile role; reliability and fuel are not
modelled. The land acceptance record judges the light class only (its tank bound).

## Production inputs table (`production_table.py`)

```
python -m tools.approx.production_table [--filter fighter_equipment] [--buildable-only] [--format json|text]
python -m tools.approx.production_table --tag <TAG> --date 1938.1.1 --air-mission fighter cas \
    --ship-hull destroyer [--tank-role light medium ...] [--land-equipment] \
    [--assume-technologies ID ...] [--design-top 3] [--design-limit 100]
```

This lists production planning inputs. It adds no production simulation:

- **Defines:** the `NProduction` defines from `common/defines/00_defines.lua` (pinned zip). These are factory speeds (base and powered, military and naval), efficiency start, cap, gain, balance and change factors, unused-day loss, and factories-per-line caps. Each is `SOURCE_DERIVED`. A define that is missing, or defined with conflicting values, is an `UNRESOLVED` required input, never zero.
- **Equipment:** every equipment record of the verified compiled data (bundle 04) with `build_cost_ic` and `resources`. A value on the record itself is `SOURCE_DERIVED`. A value taken from its archetype is `APPROXIMATED` (archetype inheritance assumed). Neither is `UNRESOLVED`.
- **Designs (optional):** the top air (`air_designs`), ship (`ship_designs`) and, with `--tank-role` (X034), tank (`tank_designs`) designs for the tag and date, with the designer's exact IC and resources (`SOURCE_DERIVED`). Tank rows come from the certified Land Designer v0.14 and are **EXPERIMENTAL**, because the Land golden corpus is unrecoverable (`HAR-2026-11-30-X014-LAND-GOLDENS`). A tank row's IC equals a direct `TankStatCalculator` call.
- **Land equipment (optional, `--land-equipment`, X034):** the generic land equipment available to the tag at the date. Land equipment is every buildable record whose archetype is in `interface_category_land`, or in `interface_category_armor` but is not a tank chassis; chassis are produced as tank designs (named classification rule, `APPROXIMATED`). A record is listed only when a technology in the date's `tech_at_date` set (plus `--assume-technologies`) names it in `enable_equipments`, with that technology's file:line. Availability is `APPROXIMATED`, because the technology set is. Cost and resources are tagged as in the equipment table. Unavailable equipment is **absent**, never a zero row, and only counted. Equipment that no technology enables (for example `helicopter_equipment_1`) is listed separately as availability `UNRESOLVED`. Division templates are not production rows; their equipment rows are.

Production-cost modifiers are not applied. Exact-track v0.90 factory-efficiency provenance is not claimed or modified.

## Production-to-date planner, part 1 (`production_plan.py`)

```
python -m tools.approx.production_plan --tag ROM --war-date 1939.9.1 \
    --allocation '{"infantry_equipment_1": 0.6, "artillery_equipment_1": 0.4}' \
    [--construction-policy mil-only | civ-first-until 1937.1.1 | split 0.5 | none] \
    [--efficiency-rate K] [--format text|json]
```

It estimates equipment units produced by military factories from 1936.1.1 up to (not including) the war date. Output is `PLANNING_APPROXIMATION`, never exactness evidence, and never feeds the exact v0.90 factory-efficiency owner.

- **Factories:** daily military-factory counts from `construction_plan` with the given policy (its simplifications apply), or the constant start count with `--construction-policy none`.
- **Allocation:** a JSON object (inline or a file) mapping buildable equipment ids from the verified compiled data to shares of military factories (sum at most 1). Each line takes at most `NProduction.MAX_MIL_FACTORIES_PER_LINE` factories; the rest is reported as unassigned.
- **Output:** factories × `BASE_FACTORY_SPEED_MIL` × line efficiency per day, divided by `build_cost_ic` (`SOURCE_DERIVED` or archetype-inherited `APPROXIMATED`, as in `production_table`). An unresolved cost leaves that line's units `UNRESOLVED`.
- **Efficiency (APPROXIMATED, named):** starts at `BASE_FACTORY_START_EFFICIENCY_FACTOR`/100 and grows each day by `BASE_FACTORY_EFFICIENCY_GAIN × BASE_FACTORY_EFFICIENCY_BALANCE_FACTOR / 100 × cap² / efficiency`, up to `BASE_FACTORY_MAX_EFFICIENCY_FACTOR`/100. The source does not state this form or scaling; `--efficiency-rate` overrides the constant. New factories join at the start efficiency (factory-weighted average).
- **Start production modifiers (X033, fix 2/3):** the scalar `industrial_capacity_factory`, `industrial_capacity_dockyard`, `production_factory_max_efficiency_factor`, `production_factory_start_efficiency_factor` and `production_factory_efficiency_gain_factor` of the start ideas, laws (including APPROXIMATED category-default laws) and unconditional start technologies are read from `common/ideas` / `common/technologies`, each listed with its file:line, and summed per key (additive stacking assumed). Output per line × (1 + `industrial_capacity_factory`) for military and × (1 + `industrial_capacity_dockyard`) for naval lines; cap and start efficiency = define/100 + factor (additive efficiency points assumed, e.g. 0.1 = +10 points); growth rate × (1 + gain factor). A start idea or technology with no source row is listed UNRESOLVED, never zeroed; a negative multiplier or a start above the cap fails closed. `--no-start-modifiers` reproduces the pre-X033 output. Modifiers gained after the start and leader-trait, advisor, MIO, balance-of-power, dynamic, state and conditional modifiers stay UNRESOLVED (not applied). Construction-speed modifiers belong to `construction_plan`.
- **Not modelled:** start-of-game lines and stockpiles; resource shortages, trade, energy and switching penalties.

### Part 2: dockyards and allocation search (X024)

```
python -m tools.approx.production_plan --tag ROM --war-date 1939.9.1 \
    [--allocation '{...}'] [--naval-allocation '{"ship_hull_light_2": 1.0}' | '{"my_dd": {"share": 1.0, "build_cost_ic": 640.5}}']
python -m tools.approx.production_plan --tag ROM --war-date 1939.9.1 --optimise weighted_units|ic \
    --candidates infantry_equipment_1 artillery_equipment_1 [--naval-candidates ship_hull_light_2 ...] \
    [--naval-costs '{"my_dd": 640.5}'] [--weights '{"artillery_equipment_1": 3}'] [--grid-step 0.1] [--top 3]
```

- **Naval lines:** the constant start dockyard count (`APPROXIMATED`; dockyard construction is not modelled), `BASE_FACTORY_SPEED_NAV` and `DEFAULT_MAX_NAV_FACTORIES_PER_LINE` for every naval line (capital-ship and convoy caps not distinguished), and the same efficiency model. A naval share may carry a user-supplied design IC (for example a `ship_designs` design's IC), tagged `APPROXIMATED`; otherwise the cost comes from the verified compiled data as in part 1.
- **Search (`--optimise`):** every share vector over the candidates on a grid of `--grid-step` (shares sum to 1; at most 5000 points per pool, otherwise fail closed) is simulated, and the best split and the next `--top` alternatives are reported. Military factories and dockyards are searched independently, which is exact for these objectives because they are additive over lines. Objectives are user-chosen and `APPROXIMATED`: `weighted_units` (Σ weight × whole units, weight 1 by default) or `ic` (IC produced). Ties are broken deterministically (most share on the alphabetically first candidate). No combat claim is made.
- A one-candidate search reduces to the part 1 output for that equipment at share 1.

### Opponent-aware split (`--optimise vs-enemy`, `vs_enemy.py`, X044)

```
python -m tools.approx.production_plan --tag ROM --war-date 1939.9.1 --optimise vs-enemy --enemy GER \
    --candidates infantry_equipment_1 artillery_equipment_1 --field infantry_10 [--enemy-template infantry_9_1] \
    [--enemy-divisions N] [--terrain plains] [--attacker mine|enemy] [--engine expected|stochastic] [--runs 50] \
    [--grid-step 0.1] [--top 3] [--objective-file F]
```

- **What is scored:** each military split on the X024 grid is simulated, the divisions it fields (X035 `--field` template, min of equipment and manpower limits) are fought against the enemy estimate by the X026/X032 matchup core (certified Land Designer v0.14, Designer Combat Adapter v1.0, Land Combat Simulator v2.9; nothing recomputed). The best split and `--top` alternatives are reported with their fielded divisions.
- **Score (`APPROXIMATED`, deterministic):** lexicographic `(cell score, net loss-fraction exchange)`, then the X024 weighted-units objective (weights from `--weights` / `--objective-file`), then the share vector. Cell score as in X032 (expected engine +1 / -1 / 0; stochastic P(win) - P(enemy win)); the exchange is enemy manpower lost / enemy starting manpower minus yours, so it only separates splits that tie on the coarse cell score. A split fielding no division scores `(-1, 0)`.
- **Enemy estimate (`APPROXIMATED`):** `--enemy-template` (your choice) or the enemy's top `land_force_design` template accepted by the certified adapter (the X032 assumption: same research targets, its own best template; AI behaviour `UNRESOLVED`). Enemy divisions: `--enemy-divisions` or as many as fit the terrain's base combat width. Your fielded divisions are capped at 100 per battle; at most 150 distinct fielded counts are simulated per search (otherwise fail closed). The battle setup is the neutral X026 one (no generals, doctrine, air, supply or entrenchment).
- **Empty enemy:** `--enemy-divisions 0` makes the matchup term constant, so the result is exactly the X024 `weighted_units` search (no `--enemy` or `--field` needed).
- **Not scored (`UNRESOLVED`):** naval (X036) and air (X037) lines are not scored against the enemy; naval candidates in the same search use the plain weighted-units objective. Enemy production, stockpiles and existing divisions are not modelled. Land-derived values stay **EXPERIMENTAL** (Land Designer goldens unrecoverable, HAR-2026-11-30-X014-LAND-GOLDENS, CLOSED_UNRECOVERABLE). Never exactness evidence.

#### Air and naval lines (`--air-candidates`, `--ship-candidates`, X068)

`--optimise vs-enemy ... --air-candidates fighter --ship-candidates destroyer submarine --dlc none` adds one military line per air mission (`fighter`, `heavy`) and one dockyard line per ship class, each the top single-stat `air_designs` / `ship_designs` design at the war date, and scores them against the X067 enemy estimate (`--enemy-allocation`, `--enemy-assume-technologies`) with the certified simulators. Domain scores are in [-1, 1]: land is the X044 cell score; air is your remaining fraction minus the enemy's after a 30-day X036 campaign; naval is enemy HP fraction lost minus yours after a 72 h X037 battle. The combined score is their weighted mean, with `domain_weights` from the `--objective-file` (default 1 each), and the report shows every domain score, the best split per pool and the combined score. A domain with weight 0 is not searched, so `{"domain_weights": {"air": 0, "naval": 0}}` gives the X044 land-only output byte for byte.

APPROXIMATED, a planning score and not a combat prediction: your start air wings and ships are not counted while the enemy's are; only enemy land-based fighters fight in the air; battle cruisers fight as battleships; several air designs are scored separately and averaged. Enemy ships without a buildable design at the date are listed UNRESOLVED and not fought. Fails closed (exit 2) when the enemy start units are UNRESOLVED (declare `--dlc`), when an enemy aircraft's role is unknown (airframe variants), or when a requested line has no buildable design. With no enemy units the domain score is 0; with enemy units and none of yours it is -1.

### Land lines (X034)

```
python -m tools.approx.production_plan --tag ROM --war-date 1938.1.1 \
    --allocation '{"infantry_equipment_1": 0.5, "artillery_equipment_1": 0.3}' \
    --tank-allocation '{"light": 0.2}' [--tank-limit 100] [--assume-technologies ID ...]
```

- **Generic land equipment:** any buildable land equipment id (see `production_table --land-equipment`) can be a military line, as in part 1.
- **Tank lines:** `--tank-allocation` maps a `tank_designs` role to a share. Each role uses the top-ranked design of the certified Land Designer at the war date (`tank_designs` default objective and `--tank-limit` bound; the choice is `APPROXIMATED`). The design's IC is `SOURCE_DERIVED` but **EXPERIMENTAL** (Land goldens unrecoverable). The line is named `tank:<role>:<design_id>`. A role with no buildable design at the date fails closed (the line is `UNRESOLVED`, never zero). Tank shares and `--allocation` shares together must sum to at most 1. `--tank-allocation` cannot be combined with `--optimise`.
- **Design-cost military lines:** like naval lines, a military share may be `{"share": s, "build_cost_ic": ic}`, a user-supplied design IC tagged `APPROXIMATED`.

### Field a force: divisions equipped and manned by the war date (`--field`, `manpower_check.py`, X035)

```
python -m tools.approx.production_plan --tag ROM --war-date 1939.9.1 \
    --allocation '{"infantry_equipment_1": 0.6, "artillery_equipment_1": 0.2, "support_equipment_1": 0.2}' \
    --field infantry_7_2
python -m tools.approx.manpower_check --tag ROM --template infantry_7_2 [--save PATH [--decoder P]]
```

- **Template needs (`SOURCE_DERIVED`):** a count template (`{"line": {sub_unit: n}, "support": [...]}`, file or bundled example name) needs, per equipment archetype, the sum over its battalions and support companies of each sub-unit's `need` counts in `common/units/*.txt`, and the sum of their `manpower` (full strength; file:line cited). Full `DivisionTemplate` JSON fails closed.
- **Manpower limit:** recruitable factor = the `conscription` modifier of the active `mobilization_laws` law idea in `common/ideas` (`SOURCE_DERIVED`, file:line). The law comes from `country_start` (a category default is `APPROXIMATED`) or, in `manpower_check --save`, from the save's ideas/laws. Recruitable manpower = raw owned 1936 state manpower × factor (`APPROXIMATED`: non-core rules, other conscription modifiers, manpower growth, casualties, training time and manpower already in the existing army are not modelled). Divisions manned = floor(recruitable / template manpower).
- **Equipment limit (`APPROXIMATED`):** whole planned units by the war date, summed per archetype (each line's equipment id mapped to its archetype in the compiled data), divided by the need per division; an archetype the plan does not produce gives 0. Start stockpiles and existing divisions are `UNRESOLVED` (not counted). Tank-design lines are not matched to template needs (listed `UNRESOLVED`).
- **Divisions fielded** = min(equipped, manned), with the binding limit named.

## Land stat trust check (`land_stat_check.py`, X027 fix 1/3)

```
python -m tools.approx.land_stat_check [--tag ROM] [--date 1936.6.1] [--case infantry_9_1 infantry_7_2 infantry_6_at_ac] [--format text|json]
```

A read-only check of the Land-designer-derived tools. It never writes to or fits anything into the frozen Land Designer, certified v0.89, exact owners, evidence or audits, and it is not exactness evidence. It works in two parts:

- **Battalion direct read.** The tool re-reads every sub-unit (`common/units/*.txt`) and every equipment definition with its archetype (`common/units/equipment/*.txt`) from the pinned zip with its own parser. Some base size fields are defined by the sub-unit and by no equipment in the loadout: combat width, HP, organisation, manpower, training time, morale, suppression, weight and supply. For each of these, the certified `BattalionStatCalculator` value in an empty context must equal the game-file value. A field that equipment also defines needs a combination rule, which is UNRESOLVED and left unchecked.
- **Division armor/piercing.** The one aggregation rule the compendium documents is checked: "partly influenced by the highest battalion value rather than pure averaging". It is cited from `HOI4_1.19.2_Complete_Strategy_Compendium.md` §3.3 and from the `.txt` member's "Medium TD" and "One TD battalion" passages. The `DivisionStatCalculator` value must lie in [mean, max] of the battalion and company values, and strictly above the mean when those values differ. The `ARMOR_VS_AVERAGE` and `PEN_VS_AVERAGE` defines are re-read, and the formula candidates they suggest are shown as APPROXIMATED information only.

Every other division aggregation rule is listed UNRESOLVED and left unchecked. A contradiction is reported per item, never hidden. Trust status is recorded in the table above.

## Air stat trust check (`air_stat_check.py`, X039 fix 1/3)

```
python -m tools.approx.air_stat_check [--case fighter_1936_long_range ...] [--format text|json]
```

A read-only check of the Air-Designer-derived tools (PLANNING_APPROXIMATION, never exactness evidence; nothing is written to or fitted into the frozen Air Designer, certified v0.89, exact owners, evidence or audits). It re-reads every airframe with its archetype (`common/units/equipment/*.txt`) and every plane module (`common/units/equipment/modules/00_plane_modules.txt`) from the pinned zip with its own parser, and compares with the certified Air Designer v0.8 through the bridge:

- **Direct fields:** an airframe stat that no module of the design adds or multiplies must equal the designer value.
- **Generation table** (compendium `.md` §2.7 "Small airframes"): range, speed, agility, defence and base IC of the five modular small airframes from 1936 on (the k-th by game-file year; the compendium labels 1940/1944 are not game years, so this mapping is APPROXIMATED) against the game file and the designer's airframe base.
- **Range modules** (§2.12): drop tanks +25% and internal fuel +50% range in the game file, the designer's range ratio for a design with and without the module (no other range multiplier present), and internal fuel's defence penalty.
- **Excess thrust** (§2.8 and the `THRUST_WEIGHT_AGILITY_FACTOR` define): two designs that differ only in an engine module without agility stats must differ in agility in the direction of the thrust surplus. Only the direction is checked; the size and pipeline position are not documented.
- **Template values** (§2.10): the cited "~" IC, attack, defence and range against the designer at the cited precision.

Module stacking ((airframe + Σ add_stats) × (1 + Σ multiply_stats)) is not documented in the compendium; it is shown per design as an APPROXIMATED candidate, never pass/fail. Mission-specific stats, technology/MIO/doctrine modifiers and non-small airframes are UNRESOLVED. Result on the pinned files: 65 of 66 checks AGREE; the one CONTRADICTION is the excess-thrust agility bonus, which the designer does not apply. Trust status is recorded in the table above.

## Excess-thrust agility overlay (`--thrust-agility`, X073 air fix 2/3)

```
python -m tools.approx.air_designs --tag <TAG> --date <D> --mission fighter --thrust-agility
python -m tools.approx.air_stat_check --thrust-agility
```

PLANNING_APPROXIMATION only. The frozen Air Designer is unchanged and its outputs and ranking are reported as before; without the flag the output is identical. The flag adds a section with each shown design's designer agility (`SOURCE_DERIVED`) beside the overlaid agility (`APPROXIMATED`) = designer agility + `THRUST_WEIGHT_AGILITY_FACTOR` × max(0, thrust − weight), and whether the ranking of the whole Pareto set changes (combat ranking applies the overlay to both sides). The rule comes from compendium §2.8 and the define's own comment, both cited; if either statement is absent the overlay is `UNRESOLVED` and not applied. Where the bonus sits relative to agility multipliers is not documented; mission payload weight is not subtracted; designs the designer's Pareto pruning removed are not reconsidered. The `air_stat_check` overlay result restates the implemented rule, so it is not independent verification.

## Ship stat trust check (`ship_stat_check.py`, X040 fix 1/3)

```
python -m tools.approx.ship_stat_check [--case dd_1936_fleet ...] [--format text|json]
```

A read-only check of the Ship-Designer-derived tools (PLANNING_APPROXIMATION, never exactness evidence; nothing is written to or fitted into the frozen Ship Designer, certified v0.89, exact owners, evidence or audits). It re-reads every hull with its `parent` chain and archetype (`common/units/equipment/ship_hull_*.txt`) and every ship module (`common/units/equipment/modules/00_ship_modules.txt`) from the pinned zip with its own parser, and compares with the certified Ship Designer v0.5 through the bridge (the same designer `ship_designs` runs). Designs: the compendium's 1936 fleet, torpedo and ASW destroyers and 1936 submarine (`.md` §1.11 "Representative ship templates").

- **Direct fields:** a hull stat (own, else inherited along `parent` then archetype: APPROXIMATED order) that no module of the design adds, averages or multiplies must equal the designer value.
- **Light batteries** (§1.10: "Light Battery I-IV roughly progress from 1 to 3 light attack, with increasing cost and small speed penalties"): tier I and IV light attack at the cited precision, strictly increasing IC, and a negative speed multiplier on every tier (only the sign; "small" is not quantified).
- **Second torpedo** (§1.11 torpedo destroyer: "Add a second Torpedo II", 24 → ~48): the designer's torpedo-attack difference must equal Torpedo II's game-file torpedo attack.
- **Template values** (§1.11): the cited "roughly"/"~" IC, speed and torpedo attack against the designer at the cited precision, with the relative deviation.
- **IC composition candidates** (APPROXIMATED information, never pass/fail): (hull IC + Σ module IC) × (1 + Σ `build_cost_ic` factors), which the designer uses, and hull IC × (1 + Σ factors) + Σ module IC, recomputed from the game files.

Module stacking, `add_average_stats` combination, hull inheritance order, technology/MIO/doctrine/refit modifiers and the cruiser, capital, carrier and 1940 templates are UNRESOLVED. Result on the pinned files: 62 of 63 checks AGREE; the one CONTRADICTION is the submarine hull's reliability (designer 0.0, game file 0.70). The four template IC values all disagree with the designer by 4–7% and all equal the hull-only engine-factor candidate exactly. Trust status is recorded in the table above.

### Reliability and IC-composition overlay (`ship_overlay.py`, X076 fix 2/3)

```
python -m tools.approx.ship_designs --tag <TAG> --date D --hull submarine --stat-overlay [--ic-composition designer|compendium]
python -m tools.approx.ship_stat_check [--stat-overlay] [--ic-composition designer|compendium]
```

An opt-in, separate `ship_overlay` / `stat_overlay` section; without the options every output is unchanged, and the designer's own values are always reported.

- **Reliability:** read from the hull file (own, else `parent`, else archetype) and cited by file and line. It replaces the designer value only when no module of the design changes reliability; otherwise it is UNRESOLVED and the designer value is kept.
- **IC:** the designer composition is used by default; `--ic-composition compendium` uses hull × (1 + engine factor) + modules, counting the hull's `default_modules` for slots the design leaves unset. If the game-file whole-design composition does not reproduce the designer IC, the compendium IC is UNRESOLVED. Which composition HOI4 uses stays UNRESOLVED.
- **Ranking:** the designer's Pareto set is re-ranked (single stat, or combat with the overlay on both sides) and the report says whether the order changed. Pareto pruning is not redone. `naval_matchup`, `force_for_date` and `production_table` do not apply the overlay.
- **Template re-check (by construction):** with `--ic-composition compendium`, reliability and the four template ICs AGREE. The plain check is unchanged (62 of 63 AGREE).
- **Do rankings change (local check, ENG 1936.6.1 technology base plus assumed submarine and destroyer technologies, bounded generation):** submarine ranking by `reliability`: yes. Submarine and destroyer `torpedo_attack/ic` (either IC) and destroyer combat (either IC): no. Submarine combat: UNRESOLVED (no ranking). These hold only for those bounds.

## Force-for-date advisor v0 (`force_for_date.py`, X025)

```
python -m tools.approx.force_for_date --tag ROM --war-date 1939.9.1 [--goal FOCUS|branch:IDEOLOGY] [--objective weighted_units|ic]
    [--allocation JSON] [--construction-policy mil-only|civ-first-until DATE|split R] [--research-targets ID ...]
    [--assume-technologies ID ...] [--division-roles ...] [--tank-roles ...] [--air-missions ...] [--ship-hulls ...]
    [--top N] [--tank-limit N] [--division-limit N] [--air-limit N] [--ship-limit N] [--max-hulls N] [--format markdown|json|text]
```

This is the flagship's first end-to-end answer. For a tag and a user-chosen war date it chains the existing tools unchanged:

1. `construction_plan`: factories on the war date under the construction policy.
2. `tech_at_date`: technologies on the war date.
3. `land_force_design`: tank designs per role and division templates per role.
4. `air_designs`: designs per air mission.
5. `ship_designs`: designs per hull.
6. `production_plan`: military-factory output by the war date.
7. Optionally, with `--goal`, the focus route from `opening_plan`.

Production uses `--allocation` if given. Otherwise it searches allocations with `--objective` over the equipment of the top-ranked template of the first division role; that candidate choice is APPROXIMATED and printed.

Every stage keeps its own SOURCE_DERIVED / APPROXIMATED / UNRESOLVED tags. Its TRUSTED / EXPERIMENTAL status is read from the trust table above, so the report cannot drift from it. The UNRESOLVED items of all stages are aggregated, each with the stages that report it. Defaults are small search bounds: one division role, light and medium tanks, fighters and destroyers. The output is a planning approximation, never exactness evidence. It does not claim combat effectiveness: no combat model links the sections yet.

## Branch comparison (`branch_compare.py`, X057)

```
python -m tools.approx.branch_compare --tag ROM --branch-a branch:communism --branch-b branch:neutrality
    [--war-date D] [--objective weighted_units|ic] [--objective-file F] [--target-law ID ...] [--research-targets ID ...]
    [--assume-technologies ID ...] [--allocation JSON] [--field TEMPLATE] [--format markdown|json|text]
```

PLANNING_APPROXIMATION, EXPERIMENTAL. Each goal (focus id or `branch:<ideology>`) is run through `opening_plan` and `force_for_date` unchanged; the report shows factories by date, technologies, laws, production units, divisions fielded (only with `--field`, otherwise `UNRESOLVED`) and the objective score side by side with B minus A differences, each stage's trust status and both UNRESOLVED lists. If either goal has no focus route (mutually exclusive focuses respected from source), both reachability results are reported, nothing is compared and the exit code is 2. It is a planning score under each stage's approximations, never a prediction of the better playthrough. `opening_plan` covers its own fixed period (shown per side), not the war date.

## Printable report (`report_render.py`, X058)

```
python -m tools.approx.force_for_date --tag ROM --war-date 1939.9.1 --format html > report.html
python -m tools.approx.branch_compare --tag ROM --branch-a branch:communism --branch-b branch:neutrality --format print > compare.md
```

PLANNING_APPROXIMATION only, never exactness evidence. `--format html` writes one self-contained file (inline CSS; no scripts, links, images or other external assets); `--format print` writes the same layout as markdown with a page break after the summary page. Both render the JSON report only and add no mechanics: a summary page (label, header fields, every stage's trust badge and recorded status, headline values), one section per stage, the remaining fields, and the full `UNRESOLVED` and `APPROXIMATED` lists. A badge reads `TRUSTED` only when the recorded status starts with it; anything else reads `EXPERIMENTAL`.

Limitations: every JSON value is printed as a field/value table, so a report can run to many pages; for `branch_compare` the land, air and navy stages show their badges but the comparison report holds no separate values for them; page breaks depend on the browser or markdown converter; war-date sweeps are not supported (exit 2). The renderer is not a model and has no trust-table row of its own: it inherits the report's.

## Strategy search (`strategy_search.py`, X079)

```
python -m tools.approx.strategy_search --tag ROM --objective-file F --branches branch:communism branch:neutrality \
    --war-dates 1938.1.1,1939.1.1 [--allocations '{"arty": {"artillery_equipment_1": 1}}'] [--top-k 5] [--max-candidates 24]
python -m tools.approx.strategy_search --tag ROM --branches-from focus_branch --war-dates-from conflict_dates [--enemy TAG]
```

PLANNING_APPROXIMATION, EXPERIMENTAL. Enumerates the bounded candidate set goals x war dates x production splits and evaluates each reachable candidate with the unchanged chain (`branch_compare` side: `opening_plan` focus rewards and laws, `force_for_date` stages, the X051 objective score). Candidates are ranked by the X043 objective score (higher is better); ties break by earlier war date, then goal id, then split label; a candidate with an UNRESOLVED score is listed after every scored one. The report gives the top K candidates in full (each equal to a direct run with the same arguments), a compact row for every evaluated candidate, every stage's trust status, unreachable goals and candidates that failed closed with the reason, and the candidate count against the bound.

- **Goals:** `--branches` (focus ids or `branch:<ideology>`) or `--branches-from focus_branch` (every ideology with a routable focus that fixes it).
- **War dates:** `--war-dates D1,D2,...` or `--war-dates-from conflict_dates` (dated war-starting focus candidates, optionally against `--enemy`).
- **Production splits:** `searched` (the `force_for_date` allocation search) plus each `--allocations` entry. The enemy-aware split search (X044/X068) is not part of v0; `--enemy` only filters the `conflict_dates` dates.
- **Bound:** more than `--max-candidates` candidates (default 24, hard limit 60) evaluates nothing and exits 2 with the count.
- **Objective:** `--objective-file` (X043); without it the default weighted-units objective applies.

The result is the best candidate under the named planning approximations over this bounded set only, never the optimal playthrough, and never exactness evidence. The score is not normalised by war date. Land-derived values stay EXPERIMENTAL (Land Designer goldens unrecoverable). Read-only on the pinned game files; nothing is specific to a country.

## War-date sweep (`war_date_sweep.py`, X051)

```
python -m tools.approx.force_for_date --tag ROM --war-date-sweep 1937.1.1,1938.1.1,1939.1.1 [--field infantry_7_2]
    [--threshold divisions_fielded=24] [--threshold military_factories=20] ...
python -m tools.approx.force_for_date --tag ROM --war-date 1937.1.1 --sweep-every 6 --until 1940.1.1 ...
```

Runs the single-date pipeline once per war date, with all other `force_for_date` arguments shared, and shows how the recommended force changes. Per date it reports civilian and military factories, the technology count, the recommended designs, the production split and the objective score (the chosen `--objective` over the military lines; also computed with a user `--allocation`). Each date's full report is in `--format json` under `rows[].report` and equals a direct single-date run with the same arguments. Dates are reported in chronological order; at most 24 per sweep.

`--field TEMPLATE` also counts divisions fielded by each date (as `production_plan --field`: planned production and start manpower only). `--threshold METRIC=VALUE` (repeatable) reports the earliest swept date at which the value is at least VALUE. Metrics: `divisions_fielded` (needs `--field`), `military_factories`, `civilian_factories`, `technologies`, `objective_score`, `units:<equipment_id>`. Thresholds are **user planning scores**, not combat predictions.

PLANNING_APPROXIMATION only, never exactness evidence; trust status is that of `force_for_date` and its stages (EXPERIMENTAL). Limitations: days between swept dates are not evaluated; without `--allocation` the candidates and split are searched again at each date, so scores need not rise with a later date; a value that is UNRESOLVED at a date is listed as such, never counted as zero or as a miss; `--war-date auto` cannot be used to start a sweep.

## Sequential-war campaign plan (`campaign_plan.py`, X080)

```
python -m tools.approx.campaign_plan --tag ROM --wars GER@1938.1.1,SOV@1939.6.1 [--objective-file F] [--checklist]
    [--construction-policy ...] [--research-targets ...] [--allocation JSON] [--format markdown|json|text]
```

Runs `force_for_date` once per war in date order (dates strictly increasing; an own-tag enemy, a malformed entry or a date at or before the previous war exits 2). The first stage is the direct run. Each later stage starts on the previous war date from a synthetic save start built from the previous stage: its final civilian and military factories, every technology it held, and the whole units its production lines completed (added to the stockpile, so units accumulate across wars; they count toward fielding as a `--save` stockpile does). With one war the output is byte-equal to the direct `force_for_date` run with the same options.

Labels: carrying industry and equipment forward **without losses** is APPROXIMATED, and so are the restart of production lines at start efficiency, dockyards at the 1936 total and ideas/laws at the 1936 set. UNRESOLVED and listed: combat losses, territory gained or lost, resources captured, occupation effects, focus/decision/law changes between wars, and research and production in flight. The enemy of each war is recorded user input; no enemy model is chained. `--checklist` merges each stage's X045 checklist by date (each action carries its war number). `--goal`, `--target-law`, `--decisions`, `--resources`, `--save`, sweeps and html/print layouts for several wars are not offered in v0. PLANNING_APPROXIMATION only, never exactness evidence; land-derived values stay EXPERIMENTAL (Land goldens unrecoverable).

## Civilian-to-military switch date (`switch_optimiser.py`, X082)

```
python -m tools.approx.construction_plan --tag ROM --optimise-switch --war-date 1938.9.1 [--format text|json|markdown]
python -m tools.approx.opening_plan --tag ROM --goal branch:communism --construction-policy auto [--war-date 1937.6.1]
python -m tools.approx.force_for_date --tag ROM --war-date 1938.9.1 --construction-policy auto [--objective-file F]
```

Evaluates `mil-only` (switch at the start or save date) and `civ-first-until D` for D = the 1st of every month with start < D <= war date, ranks them and builds the plan for the best. The output adds a `switch_optimisation` section (under `construction` for `opening_plan` and `force_for_date`) with the grid rule, the score definition, the tie-break, every candidate's rank and score, the best candidate and the margin to the runner-up, all PLANNING_APPROXIMATION and tagged APPROXIMATED.

- **Score:** military-factory-days in service from the start date to the war date (a factory completed on day c serves from day c + 1). In `force_for_date` with `--objective-file` and no `--allocation`, the score is instead the X043 objective of each candidate's production plan (military pool); an explicit allocation falls back to factory-days. The score inherits `construction_plan`'s CONTRADICTED speed status.
- **Tie-break:** the earlier switch date wins; `mil-only` is the earliest.
- **Edges:** a war date on or before the first candidate month leaves only `mil-only` (an UNRESOLVED note says so); a war date not after the start, a missing `--war-date`, or `--optimise-switch` combined with `--policy` / `--months` exits 2. `opening_plan --war-date` defaults to the end of its period (1938.12.31) and is only valid with `auto`.
- Without `--optimise-switch` / `auto`, every existing output is byte-unchanged. Each candidate is a full daily simulation, so a long grid takes about 2.5 s per candidate.

## Plan configuration file (`plan_config.py`, `--config`, `--write-config`, X083)

```
python -m tools.approx.force_for_date --tag ROM --war-date 1938.9.1 --checklist --write-config plan.json
python -m tools.approx.force_for_date --config plan.json [--top 3]     # re-run exactly; CLI options override
python -m tools.approx.branch_compare --config branches.json
python -m tools.approx.campaign_plan --config campaign.json
```

Works on `force_for_date` (including its war-date sweep options), `branch_compare` and `campaign_plan`. The file is one flat JSON object; a **key is an option name without the leading `--`** (`war-date`, `tank-roles`, `no-slot-cap`, `save`):

| Option kind | JSON value | Example |
|---|---|---|
| string or choice | string | `"war-date": "1938.9.1"`, `"format": "json"` |
| integer | integer (not a boolean or string) | `"top": 3` |
| number | number | `"grid-step": 0.5` |
| list (`nargs`, `extend`, repeatable `append`) | list of strings, non-empty when the option needs a value | `"tank-roles": ["light", "medium"]`, `"threshold": ["divisions=20"]` |
| flag | `true` / `false` (`false` is the same as omitting it) | `"checklist": true` |

- **Fail closed:** an unknown key, a key for another tool's option, `config` / `write-config` inside a file, a wrong type, a bad choice, an unreadable file or a file that is not one JSON object prints a `FAILED_CLOSED` JSON error and exits 2. Nothing is ignored.
- **Override:** an option typed on the command line replaces that key's file value (a list is replaced, not merged); the replaced file value is never interpreted.
- **Start stockpile (M016):** `--no-start-stockpile` is an option of all three tools and is **always recorded** in the resolved configuration (`"no-start-stockpile": false` by default, `true` when left out), with a `start_stockpile` line in the echo. A configuration without the key (written before M016) replays with the default, stockpile included, and the report says so. A `--terrain` given in the file now counts as chosen with `force_for_date --border`, as a typed one does.
- **Echo:** with `--config` or `--write-config` the report carries the resolved configuration and its sha256 (sha256 of the canonical, key-sorted compact JSON of the resolved options, `APPROXIMATED`, user input never evidence): a `configuration` key in JSON, a "Resolved configuration" section in markdown, a trailing block in text, an HTML comment in html / print. Without either option every output is byte-unchanged.
- **`--write-config FILE`** writes the resolved options (file values plus command-line options, flags set to their non-default value only, except `no-start-stockpile`, which is always written) in declaration order; running `--config FILE` reproduces the original report byte-for-byte.
- Nothing here reads game files or touches certified v0.89.

## Idle research slots (`--fill-idle`, X070)

```
python -m tools.approx.tech_at_date --tag <TAG> --date D [--research-targets ID ...] --fill-idle none|cheapest|categories:<a,b> [--format text|json]
python -m tools.approx.force_for_date --tag <TAG> --war-date D --fill-idle cheapest
```

By default (`none`) nothing is researched beyond the targets and the output is unchanged. With a policy, each slot that has run out of targets keeps researching up to the date:

- `cheapest`: the lowest base days among the technologies available at that moment;
- `categories:<a,b>`: only the listed technology categories, the first category with an available technology winning, then lowest base days. An unknown category fails closed (exit 2).

"Available" means prerequisites completed and no ahead-of-time penalty (1 January of `start_year` reached). The fill is `APPROXIMATED` (`research.fill_idle` names the policy and its simplifications): waiting gaps between targets are not filled, and focus technology bonuses are not spent on filled technologies. Technologies with `allow` / `allow_branch` conditions, mutually exclusive technologies, special projects and technologies outside a tree folder are never filled; `research.fill_skipped` lists them and the exclusive pairs as `UNRESOLVED`. Name one side as a research target to schedule it. Filled entries are marked `filled` in `per_technology`; one completed under only one penalty bound is not counted as held. `force_for_date` passes filled technologies completed by the war date to the design stages, and design availability (X038) uses a filled technology's completion date for parts it unlocks (other unlocks are still scheduled as targets, a separate schedule). Planning approximation only, never exactness evidence.

## Design availability (`design_techs.py`, X038)

```
python -m tools.approx.design_techs --tag ROM --design JSON|@FILE [--kind tank|air|ship|division]
    [--research-targets ID ...] [--assume-technologies ID ...] [--start 1936.1.1] [--save PATH] [--format json|text]
python -m tools.approx.force_for_date --tag ROM --war-date 1939.9.1 --design-availability ...
```

For a design from `tank_designs` / `air_designs` / `ship_designs` (its `design` dict, or the whole row) or a division template from `division_designs` / `land_force_design` (its `template` dict), lists the parts to unlock: chassis, airframe, hull and equipment (`enable_equipments`), modules (`enable_equipment_modules`, `empty` slots skipped) and sub-units (`enable_subunits`), each with every unlocking technology and its file:line in `common/technologies`. Unlock technologies not already held are appended to the user's research targets and scheduled with `tech_at_date`.

* Part unlocked by a start technology (history, or the save's with `--save`): SOURCE_DERIVED, at the start date.
* Part unlocked by an `--assume-technologies` technology: APPROXIMATED, at the start date.
* Part unlocked only by a scheduled technology: APPROXIMATED, at that technology's upper-bound completion (lower bound shown); with several unlocks, the first to complete is used and the others listed.
* Part no technology unlocks: UNRESOLVED, and so is the design's date.

The design's date is the latest part date, never earlier than any required technology. `force_for_date --design-availability` adds this per recommended division template, tank, air and ship design (the designs themselves are still generated with the war-date technology set).

## Two-division matchup (`division_matchup.py`, X026)

```
python -m tools.approx.designer_bridge --verify combat
python -m tools.approx.division_matchup --tag ROM --enemy HUN --date 1936.6.1 --template infantry_9_1 --enemy-template infantry_10
    [--terrain plains|hills|forest|jungle|mountain|marsh|urban|desert] [--attacker mine|enemy] [--divisions N] [--enemy-divisions N]
    [--river None|Small|Large] [--fort-level N] [--max-hours N] [--engine both|expected|stochastic] [--runs 100] [--seed 1]
    [--assume-technologies ID ...] [--enemy-assume-technologies ID ...] [--stat-context date|none] [--dlc NAME ...] [--format json|text|markdown]
```

Against the expected enemy, part 1. The bridge now also verifies the two certified single-file combat sources: `01_Land_Combat_Simulator_v2.9_SOURCE.txt` and `02_Designer_Combat_Adapter_v1.0_SOURCE.txt`. Each must match its row in `PROJECT_SOURCE_MANIFEST.txt`; it is copied byte-for-byte to a private temp dir and imported unmodified. `--verify combat` also runs the sources' own regression subset (simulator `--self-test`, `--golden-test` and `--controlled-test` on the three game files extracted read-only from the pinned zip; adapter `--self-test` with the Land Designer bundle's own 9/1 example). Any failure fails closed.

The matchup evaluates both templates with `division_eval` (your tag's and the enemy tag's technologies at the same date). A template is a count template or bundled example name, or a full Land Designer `DivisionTemplate` JSON, such as one listed by `division_designs`. The designer's own stat result and legality proof go through the certified adapter's `adapt_generated_division`. An illegal or unresolved template fails closed (exit 2) and is never repaired. The certified simulator then fights one homogeneous group per side, with its deterministic expected-value engine, its stochastic Monte Carlo engine, or both. Outcome probabilities, hours, manpower and equipment-IC losses are reported per engine and from your side.

- **Division stats and simulator stats:** `SOURCE_DERIVED` (certified designer and adapter outputs; EXPERIMENTAL with respect to the unrecoverable Land goldens).
- **Battle setup:** `APPROXIMATED` and printed: terrain, river, fort level, who attacks, division counts, max hours, tactics disabled, width targeting, and neutral side modifiers. By default each side gets as many divisions as fit in the terrain's base width.
- **Outcome metrics:** `APPROXIMATED`. They are the simulator's exact outputs, but of an approximated battle.
- **Not applied (`UNRESOLVED`):** generals, doctrines and tactics, air support, country/idea/MIO modifiers, experience, entrenchment, planning, supply and weather.

Regressions: a matchup equals a direct simulator call on the same adapter output (both engines, same seeds). Swapping which side is "mine" while keeping the same attacker gives identical simulator results and an exactly swapped perspective view. A mirror matchup has identical inputs. Illegal templates, unknown terrain or tag, zero runs and zero divisions fail closed. CI runs `--verify combat` and a bounded smoke matchup. Planning approximation only, never exactness evidence.

## Land Combat Laboratory (`land_lab.py`, L01a)

```
python -m tools.approx.land_lab infantry_9_1_vs_10_0                    # bundled example scenario
python -m tools.approx.land_lab mixed_assault_on_entrenched_line --format json
python -m tools.approx.land_lab my_scenario.json
python -m tools.approx.land_lab --list-examples | --list-doctrine-sources
```

Copy a file from `tools/approx/land_scenarios/`, edit it and run it; no Python editing needed. Allowed keys, units and defaults are listed in `land_lab_schema.json`; any other key is rejected (exit 2) with the reason. A scenario holds:

- `date`, optional `dlc`, `start`, `stat_context`;
- `sides.mine` / `sides.enemy`: `tag`, `assume_technologies`, `groups` (`template` = example name, JSON file path or inline count / designer template, plus `quantity`; several groups make a mixed army), `modifiers` (starting organisation and strength, planning and its decay, entrenchment, experience, commander skills, country attack/defence/breakthrough, out of supply, night penalty), `doctrine_sources`;
- `battle`: terrain, attacker, river, fort level, attack directions, encirclement, daylight, max hours, `tactics` (`disabled`, or `catalogue` = the pinned `combat_tactics.txt` and doctrine unlocks);
- `sizing`: `explicit` (default), `equal_ic` or `equal_manpower`, with `reference_side` (that side keeps its counts) or `budget` (both sides sized to it). For a sized side the group quantities are the mix ratio;
- `engine`: `expected`, `stochastic` or `both`; `runs`, `seed`.

**Reports (L01b).** Besides the simulator metrics the JSON report has:

- `outcomes`: `attacker_victory` / `defender_victory` / `time_limit` / `mutual_break`, with counts, probabilities and 95% (Wilson) intervals for stochastic runs, plus duration percentiles;
- `losses`: per engine, side and group: manpower, equipment units by type and their replacement IC (designer unit IC). Units are derived from the strength each group lost in the simulator x the template's equipment bill x the simulator's combat loss factor (APPROXIMATED; no capture or attrition);
- `trajectories`: one record per fought hour of engaged/reserve divisions, organisation, strength and damage taken. The stochastic trajectory is the first seed only, not a mean.

`--format markdown` prints a summary of the same numbers; `--csv FILE` writes the trajectories:

```
python -m tools.approx.land_lab infantry_9_1_vs_10_0 --format markdown --csv battle.csv
```

**Start armies (S01a).** `start_oob --land-lab-scenario` writes a scenario from a country's start order of battle, so no template is typed in: `python -m tools.approx.start_oob --tag GER --date 1939.9.1 --dlc none --vs POL --land-lab-scenario ger_vs_pol.json`, then `python -m tools.approx.land_lab ger_vs_pol.json` (the bundled `start_armies_ger_vs_pol_1939` is that export). `--templates NAME ...` keeps only some of your templates; `--vs-template infantry_9_1 --vs-quantity 24` replaces the opponent's army. Templates that need a tank design (for example the start tanks with `--dlc all`) are omitted and named in the scenario description. All divisions fight one battle: there are no fronts, stockpiles, equipment shortfalls or experience, so read it as a force comparison, not a campaign forecast.

**Start air force and navy (S01b).** The same export writes air and naval scenarios, so no wing or fleet is typed: `python -m tools.approx.start_oob --tag ENG --date 1939.9.1 --dlc "By Blood Alone" --vs GER --air-lab-scenario wings.json` then `python -m tools.approx.air_lab wings.json` (the bundled `start_wings_eng_vs_ger_1939` is that export with `--design-limit 2000`), and `python -m tools.approx.start_oob --tag ENG --date 1939.9.1 --dlc "By Blood Alone" "Man the Guns" --vs GER --fleets "Home Command" --vs-fleets Kriegsmarine --naval-lab-scenario fleets.json` then `python -m tools.approx.naval_lab fleets.json` (the bundled `start_fleets_eng_vs_ger_1939`). Air: plane counts per airframe come from `history/units` (legacy `fighter_equipment_N` names are resolved through `derived_variant_name` in the pinned airframe file); only fighter airframes the certified Air Designer can design are fought (`small_plane_airframe_N`, `medium_plane_fighter_airframe_N`), and every other entry (bombers, CAS, naval bombers, transports, carrier groups, unknown airframes) is omitted and named with its reason. The history file gives no modules, so each wing's design is an assumption: the highest `air_attack` legal design of that airframe among the first `--design-limit` (default 20000) the certified generator emits, named in the description (a truncated prefix is stated). Naval: each ship's class (`definition`) and hull type come from the file; classes with a `ship_designs` hull (destroyer, light and heavy cruiser, battleship, carrier, submarine) become entries with the ship count, each the rank-1 design of its hull under the start technologies (hull generation and modules are not in the file); battle cruisers, carrier conversions, coastal defence ships, panzerschiffe, pre-dreadnoughts and any hull with no buildable design at the start technologies are omitted and named in the scenario name (naval_lab scenarios have no description key). The naval export needs `Man the Guns` declared. `--fleets` / `--vs-fleets` choose fleets; otherwise every fleet is one battle. No airbases, range, supply, stockpiles, experience, carrier air wings, regions or doctrines: a force comparison, not a campaign forecast.

**Doctrine and MIO bonuses (L01g).** A side may add `"stat_modifiers": {"doctrines": [ids], "mio": [ids]}` (ids as `stat_modifiers` accepts them), or a path to `stat_modifiers` JSON output (same tag, not dated after the scenario). Each division stat among soft/hard attack, defence, breakthrough, air attack and AP attack becomes `stat x (1 + sum of value x share of the template's sub-units matched)`; the report lists every applied modifier with file and line, and every selected entry that was not applied. APPROXIMATED: availability at the date, exclusivity and mastery are not evaluated, organisation, width, supply, terrain and country-wide effects are not applied, and the share counts sub-units, not their individual stats. A bare `doctrine` key is still rejected. Example: `python -m tools.approx.land_lab --batch doctrine_attack_and_defence` (GER vs FRA 9/1, with and without one land subdoctrine, attacking and defending).

As in the simulator, planning and country breakthrough act only for the attacker, entrenchment and country defence only for the defender; setting one on the other side is reported under `warnings`. The expected-value engine needs one division group per side and no catalogue tactics. CAS and divisional anti-air use a side `cas` block (see the L01f section below). Not modelled: air superiority, weather, movement; tank designs, batch runs and sensitivity are described below. Planning approximation only, never exactness evidence.

### Batch comparisons and sensitivity (`land_lab_batch.py`, L01c)

```
python -m tools.approx.land_lab --batch terrain_by_template                      # bundled: 2 templates x 2 terrains x 3 entrenchment levels
python -m tools.approx.land_lab --batch my_batch.json --jobs 2 --format markdown --csv table.csv
python -m tools.approx.land_lab --list-batches
```

A batch file (`schema` `land_lab_batch/1`, examples in `tools/approx/land_batches/`) has either `scenarios` (a list of scenario files, example names or inline scenarios) or `base` (one of those) with a `grid` mapping dotted scenario keys (`battle.terrain`, `sides.mine.groups.0.template`, `sides.enemy.modifiers.entrenchment`, `date`, ...) to lists of values; every combination is one row. The table gives per row the outcome probabilities, duration, manpower lost, replacement IC and the IC exchange (enemy replacement IC / mine), from the stochastic engine where it ran. Each row is an ordinary `land_lab` run, so any row can be reproduced by itself.

`sensitivity` varies one uncertain input (`input`, with `values` or `from`/`to`/`steps`) and reports the best option for side `mine` at each value by `metric` (`ic_exchange` default, `mine_victory_probability`, `mine_replacement_ic`, `mine_manpower_lost`, `enemy_replacement_ic`), whether no option stays best across the range, and the margin to the next option. `choice` names the grid key(s) you can actually choose between (for example the template); the other grid keys (terrain) are then compared separately. Sampling noise is flagged only for win probability; for losses and IC exchange check small margins with more runs or another seed. Technology sets and evaluated templates are cached between rows and the hit counts are printed; `--jobs N` uses N processes with the same results. At most 500 rows. A row that cannot run (for example an illegal template) is listed as failed with its cause; exit 2 if the batch is invalid or no row ran.

### Tank designs inside divisions (L01e)

```
python -m tools.approx.land_lab ger_armour_attacks_fra_1941 --format markdown
python -m tools.approx.land_lab --batch directive_6_tank_designs --jobs 2
```

A group with a count template may carry `tank_designs`, one per tank archetype: an inline design (`name`, `chassis`, `role`, `modules` {slot: module}, `upgrades`), a design file, or `tank_designs` JSON output (`path` = first design, `path#2` = second). The certified tank designer checks each against the side's technologies and the scenario's `dlc` (No Step Back), and its stats and unit IC go into the division, its replacement cost and the report. Rejected with the cause (exit 2): a design that cannot be fielded, two designs for one archetype, a design no sub-unit uses, and a modular tank sub-unit with no design (the by-date rule would otherwise field a chassis with no gun). Reliability and fuel are reported but do not affect battles.

### Directive example scenarios and "how many divisions" (L01d)

```
python -m tools.approx.land_lab --batch directive_1_equal_ic --format markdown
python -m tools.approx.land_lab --batch directive_5_divisions_needed --jobs 2
```

`directive_1` to `directive_5` answer the owner directive's example questions 1-5; computed reports, assumptions and limitations are in `docs/land_lab_examples/`. A batch may carry `search` (not together with `sensitivity`): `{"input": "sides.mine.groups.0.quantity", "low": 1, "high": 48, "at_least": 0.5}` finds per row the smallest number of divisions at which side `mine` wins with that probability (bisection; explicit sizing and the stochastic engine required). The `required` column says `not reached up to N` when it does not happen. Bisection assumes more divisions never lower the win probability; an evaluated counter-example is flagged `non-monotone`.

## Division Optimizer: templates for a role (`division_roles.py`, O01a)

```
python -m tools.approx.division_roles defensive_holding_per_ic --out roles_out   # bundled role
python -m tools.approx.division_roles infantry_assault --format markdown
python -m tools.approx.division_roles my_role.json
python -m tools.approx.division_roles --list-examples
```

O01b role examples, each against the community 15-width template and start-OOB templates (`role_files/`; optional
role key `baselines` lists candidate ids and adds `baseline_comparison`):

```bash
python -m tools.approx.division_roles manpower_efficient_defence   # ROM, equal manpower: EVERY_BASELINE_DOMINATED
python -m tools.approx.division_roles mountain_warfare            # ROM, mountains, equal IC: TRADE_OFF
python -m tools.approx.division_roles port_defence                # ENG vs GER, urban, equal IC: TRADE_OFF
```

Verdicts are recorded in `role_readiness.json` (O01 optimizer record, separate from L01). Limits: point estimates of 30
seeded runs with no held-out seed; every Pareto member holds in every run, so holding does not separate them;
amphibious-invasion penalties are not modelled (port defence is an overland urban attack); none of this is validated in
game and the Milestone A verdict is unchanged.

```bash
python -m tools.approx.land_lab roles_out/community_inf_15w__plains.json          # reproduce one reported cell
```

A role file (`schema` `division_roles/1`, examples in `tools/approx/role_files/`) holds a `scenario` (an ordinary `land_lab` scenario whose side `mine` has no groups; stochastic engine; `equal_ic` or `equal_manpower` sizing), `conditions` (named sets of `battle.*`, side modifier or enemy group values), `candidates` (`community` ids, `templates`, and/or `compositions` of `line_units` within `min_width`-`max_width` with `support_sets`) and `objectives` (`metric`, `goal` `max`/`min`, `aggregate` `mean`/`worst` over the conditions). Metrics: `mine_victory_probability`, `hold_probability`, `ic_exchange`, `mine_replacement_ic`, `mine_manpower_lost`, `enemy_replacement_ic`, `enemy_ic_per_1000_manpower`, `hours`, `ic_per_width`, `manpower_per_width`. A lone low-loss objective can favour a template that barely fights; prefer a ratio.

The output is the Pareto set (no universal winner), the dominated candidates with one dominator each, illegal candidates with the cause, the bound, seed and budget ratio, and with `--out` one `land_lab` scenario per recommended candidate and condition. Every battle is a `land_lab` run; no score is computed elsewhere. The recorded Milestone A verdicts are printed as diagnostics only. `PLANNING_APPROXIMATION`.

## Tank Optimizer: tank designs against enemy armour and anti-tank (`land_tank_rank.py`, O02a)

```
python -m tools.approx.land_tank_rank medium_tanks_vs_armour_and_at --out rank_out    # bundled example
python -m tools.approx.land_tank_rank medium_tanks_vs_armour_and_at --format markdown
python -m tools.approx.land_tank_rank my_tank_rank.json
python -m tools.approx.land_tank_rank --list-examples
python -m tools.approx.land_lab rank_out/medium_cannon_II__FRA_armoured_division.json   # reproduce one ranked battle
```

A tank-rank file (`schema` `land_tank_rank/1`, examples in `tools/approx/tank_rank_files/`) holds a `scenario` (an ordinary stochastic `land_lab` scenario whose side `mine` has your fixed armoured template in `designs_group`, default 0, without `tank_designs`), 2-12 `candidates` (tank designs: inline objects, design files or `tank_designs` output `path#rank`), optional `fixed_designs` fielded with every candidate, and 1-8 named `opponents`, each a complete `land_lab` enemy side: an armoured division with its own `tank_designs`, an infantry line with `anti_tank_brigade`, or anything else `land_lab` accepts. Every candidate is fielded in your template and fought against every opponent with the scenario's sizing (equal equipment IC against the enemy unless the scenario says otherwise) by `land_lab_batch`, an unmodified `land_lab` run per battle; no score is computed elsewhere.

The output is the Pareto set over mean win probability, mean IC exchange and mean own replacement IC across the opponents (no universal winner), the worst-opponent win probability, the per-opponent cells, the dominated designs with one dominator each, designs that could not be fielded with the cause, the bound, seed and budget ratio, and with `--out` one `land_lab` scenario per Pareto design and opponent. The committed example report is `docs/land_lab_examples/tank_rank_medium_vs_armour_and_at.md`. `tank_combat` and the `tank_designs` default objective are unchanged. PLANNING_APPROXIMATION, never exactness evidence.

## Tank Optimizer 2: armoured-role verdicts against baselines (`tank_verdict.py`, O02c)

```
python -m tools.approx.tank_verdict ger_1941_tank_vs_tank --format markdown
python -m tools.approx.tank_verdict ger_1941_tank_vs_tank --out verdict_out    # recommended design's land_lab scenarios
python -m tools.approx.tank_verdict --list-examples
python -m tools.approx.land_lab verdict_out/community_tank_36w_8bn__seed1__opp0.json   # reproduce one ranked battle
```

A verdict file (`schema` `tank_verdict/1`, four examples in `tools/approx/tank_verdict_files/`: GER 1941.6.1 and ENG 1940.6.1, each as an armoured breakthrough against anti-tank infantry and as tank against tank) holds an inline `land_tank_rank/1` object, 2-5 `seeds`, the `template` (a registered community 36-width variant id, here the width-consistent `community_tank_36w_8bn`, plus `sensitivity` ids such as the as-listed `community_tank_36w`) and the `naive` baseline class. For every variant and seed the whole ranking is run by `land_tank_rank` with the naive design (`tank_designs`' default, top soft attack per IC) added as one more candidate; the recommendation is the candidate with the best seed-pooled mean win probability (ties by IC exchange) and is judged BEATS / LOSES / MIXED / TIES against the naive design from its per-seed values, with the min-max spread over seeds. The community page names no tank modules, so there is no community design baseline: the community template is fixed for every candidate. Reports: `docs/tank_verdict_examples/`. PLANNING_APPROXIMATION, never exactness evidence.

## Aircraft ranking by laboratory campaigns (`air_rank.py`, O03a)

```
python -m tools.approx.air_rank ger_vs_eng_1939_fighter --emit-scenarios out/
python -m tools.approx.air_lab out/air_rank_GER_vs_ENG_1939_9_1_rank1.json
python -m tools.approx.air_designs --tag GER --date 1939.9.1 --mission fighter --objective campaign --enemy ENG \
    --assume-technologies basic_small_airframe aa_lmg engines_1 --enemy-assume-technologies basic_small_airframe aa_lmg engines_1
```

Ranks the tag's Pareto fighter or heavy-fighter designs against a stated enemy design set by the equal-IC campaign that `air_lab` runs: geometric mean IC exchange, then the worst matchup. Request keys and defaults are in `air_rank_schema.json` (35,000 IC per side per engagement, 30 days, 3 combats a day, no reinforcements; all APPROXIMATED). The enemy set is either `enemy.designs` (any `air_lab` design objects) or the enemy's best design in attack, defence, agility and speed.

Two bounded stages, both printed: every Pareto design gets one equal-IC combat against each enemy design (`build_equal_ic_matrix`), then the best `candidates` (default 100) plus the best per stat are campaign-fought. Designs with identical combat stats share one rank. Airframes that reach the per-airframe generation `limit` are reported as incompletely searched. Each recommendation's `air_lab` scenario reproduces its figures. CAS, naval strike and bombing fail closed (no certified kernel). This does not change the default `--objective combat` ranking.

**Mission examples and baseline (O03b).** `eng_vs_ger_1940_fighter` and `ger_vs_eng_1939_fighter` (technologies are assumptions in the files). Every report compares the recommendation with the best-by-static-stat design (highest air_attack; `start_oob` lists start aircraft by equipment, not module designs): BEATS / TIES (within 2%) / LOSES, the ratio against each enemy design, and the verdict again at half and double the horizon and at 1 and 8 combats a day. The kernel is deterministic, so there is no run-to-run spread. In both examples the recommendation beats the baseline under every setting (mean exchange x2.92 for GER 1939, x1.16 for ENG 1940; documented model only). CAS designs are ranked by `cas_rank` (below); naval bomber designs are not ranked.

## CAS design ranking by land battles (`cas_rank.py`, O03c)

```
python -m tools.approx.cas_rank ger_vs_fra_1940_cas --emit-scenarios out/
python -m tools.approx.land_lab out/cas_rank_GER_vs_FRA_1940_5_10_certified_kernel_seed1.json
python -m tools.approx.cas_rank --list-examples
```

A request (`cas_rank_schema.json`) holds one `land_lab` battle without CAS and an IC budget; each design flies `floor(budget / design IC)` planes. Ranked by the ground forces' IC exchange, then win probability, over several seeds, under both committed CAS hit models. The committed CAS block reads only ground attack and plane count, so only the designs on the (IC, ground attack) frontier are fought. The baseline is the highest-ground-attack design, compared again at half and double the budget. In both committed examples (GER vs FRA 1940.5.10, ENG vs GER 1940.7.10; technologies typed in) the best design **is** the baseline design under both hit models (TIES): under this model the battle adds no design choice beyond the stat, only the size of the effect. Aircraft losses and aircraft IC are not counted. **Naval bombers are not ranked:** no certified evaluator turns an aircraft design into damage on ships (the naval simulator only takes a typed `carrier_air_pre_aa_str_damage`). PLANNING_APPROXIMATION, never exactness evidence.

## Air matchup (`air_matchup.py`, X036)

```
python -m tools.approx.designer_bridge --verify air_combat
python -m tools.approx.air_matchup --tag ROM --enemy HUN --date 1936.6.1
    [--mission air_superiority|interception] [--designer-mission fighter|heavy] [--objective STAT] [--rank 1] [--limit K]
    [--planes 100] [--enemy-planes N] [--efficiency 1.0] [--enemy-efficiency 1.0] [--detection 1.0] [--enemy-detection 1.0]
    [--days 0] [--combats-per-day 3] [--assume-technologies ID ...] [--enemy-assume-technologies ID ...] [--dlc NAME ...] [--format json|text]
```

Against the expected enemy, air. The bridge now also verifies `10_Air_Combat_Simulator_v2.7_SOURCE.txt`: the bundle sha256 must match its row in `PROJECT_SOURCE_MANIFEST.txt`, and every reconstructed file must match its embedded per-file sha256. The module `air_combat_simulator.py` is imported unmodified from that reconstruction. `--verify air_combat` also runs the bundle's own pytest suite there and fails closed unless all 61 tests pass.

Each side's designs come from `air_designs` (certified Air Designer v0.8) with that tag's technologies at the date. The design at `--rank` (default 1, by the named objective) is used per side. Its stats for the chosen mission view are renamed field-for-field into the simulator's `AircraftStats` (the report prints the `stat_map`). The certified simulator then runs one expected-value combat at the chosen wing sizes, the equal-IC comparison at your wing's IC, and, with `--days`, its sequential campaign. The tool recomputes no combat formula.

- **Design stats and the stat mapping:** `SOURCE_DERIVED`.
- **Setup:** `APPROXIMATED` and printed: technologies at the date, which design each side builds, wing sizes, mission efficiency, detection, campaign days and combats per day.
- **Outcome metrics:** `APPROXIMATED`. They are the simulator's exact outputs, but of an approximated setup.
- **Not applied (`UNRESOLVED`):** range and airbase geography, radar, weather, night, reliability attrition, carriers, aces, doctrines, MIO, country and idea modifiers, and the enemy AI's actual design choice. Missions outside the fighter kernel (CAS, naval strike, bombing) fail closed (exit 2).

Regressions: the bundle is byte-verified and its own 61 tests pass. The stat mapping is renames only. A matchup equals a direct simulator call (single combat, equal IC, campaign). Swapping sides gives exactly swapped results. A mirror matchup is even. Bad wing sizes, efficiencies, horizons and unsupported missions fail closed. CI runs `--verify air_combat` and a bounded smoke matchup. Planning approximation only, never exactness evidence.

## Naval matchup (`naval_matchup.py`, X037)

```
python -m tools.approx.designer_bridge --verify naval_combat
python -m tools.approx.naval_matchup --tag ROM --enemy HUN --date 1936.6.1 --fleet '{"destroyer": 12}'
    [--enemy-fleet JSON] [--rank 1] [--limit 50] [--max-hulls 1] [--hours 72] [--weather 1.0] [--night 0.0]
    [--assume-technologies ID ...] [--enemy-assume-technologies ID ...] [--dlc NAME ...] [--format json|text]
```

Against the expected enemy, naval. The bridge now also verifies `14_Naval_Combat_Simulator_v2.2_SOURCE.txt`: the bundle sha256 must match its row in `PROJECT_SOURCE_MANIFEST.txt`, and every reconstructed file must match its embedded per-file sha256. `naval_combat_simulator.py` and the sibling `naval_formula_engine.py` it imports are loaded unmodified from that reconstruction. `--verify naval_combat` also runs the bundle's own pytest suite there and fails closed unless all 37 tests pass.

A fleet is a composition `{hull: ships}` with hulls from `ship_designs` (destroyer, light_cruiser, heavy_cruiser, battleship, carrier, submarine). For each hull, each side's designs come from `ship_designs` (certified Ship Designer v0.5) with that tag's technologies at the date; the design at `--rank` is used. Stats reach the simulator only through the certified Ship Designer's own naval-combat adapter (`adapt_ship_stat_result` → `to_simulator_ship_stats`), which also checks the simulator source sha256 it is locked to. The certified simulator then runs its 0–72 h timeline (`simulate_battle`, fleet A = yours). The tool recomputes no formula.

- **Design stats and conversion:** `SOURCE_DERIVED`.
- **Setup:** `APPROXIMATED` and printed: technologies at the date, which design each side builds, fleet compositions (the enemy fleet is a user input, or the labelled default that mirrors yours), duration, weather and night fraction. Side settings are the simulator's neutral defaults.
- **Outcome metrics:** `APPROXIMATED`: HP lost per side, full-HP ship equivalents, IC-equivalent damage taken and the IC exchange after the battle.
- **Not applied (`UNRESOLVED`):** AI fleet behaviour, target choice and retreat, doctrines, admirals, MIO and refits, country and idea modifiers, carrier air wings, naval supremacy and geography, and which designs and composition the enemy actually fields. A hull with no buildable design fails closed (exit 2); no substitute hull is used.

Regressions: the bundle is byte-verified and its own 37 tests pass; the designer adapter accepts the imported simulator source. `ship_designs` output is unchanged unless `keep_stat_result` is asked for. A matchup equals a direct `simulate_battle` call. Swapping sides swaps the results. Bad fleets, durations, weather and night values fail closed. CI runs `--verify naval_combat` and a bounded smoke matchup. Planning approximation only, never exactness evidence.

## Save-state country summary (`save_summary.py`, X028)

```
python -m tools.approx.save_summary --save PATH --tag <TAG> [--decoder PATH] [--format text|json|markdown]
python -m tools.approx.save_summary --uk-freeze-check [--uk-save PATH] [--decoder PATH]
```

Save-state start, part 1. For any tag in a plaintext or melted 1.19.2 save (`HOI4txt`), the tool reports what the certified save parser `workspace/campaign/src/hoi4_campaign_orchestrator/binary_save_import.py` reads, importing it unmodified (`_extract_melted`, `_parse_country`, `_equipment_registry`, `_parse_version`, `_parse_game_date`): date and hour, game version, ideology (ruling party), ideas and laws (one list, as the save stores them), political power, stability, war support, the raw manpower field, researched and active technologies, focus, military production lines with their equipment models, the stockpile, the country-level buildings block, experience and force record counts. All of these are `SOURCE_DERIVED` (observed).

The parser does not represent owned and controlled states, factories, dockyards, state buildings, building slots, construction lines, available manpower, or the law/idea split. Construction lines, building slots, available manpower and the law/idea split are listed `UNRESOLVED` and never defaulted. Owned and controlled states, civilian and military factories, dockyards and owned-state building levels (including infrastructure) are read from the save's top-level `states` block by the `save_start` reader and tagged `APPROXIMATED` (X092). Without that block, or where an entry cannot be read, they are `UNRESOLVED`. The reader's format has been exercised only on synthetic test blocks; the repository's melted fixture has no states block. A save that is not 1.19.2, a bad magic, or a tag without a country block fails closed (exit 2).

`HOI4bin5` (ironman/binary) saves are decoded only by the pinned Rakaly 0.8.19 identity in `V090_EXISTING_EVIDENCE_FREEZE_1.19.2.json` `decoder_provenance`. The executable must be supplied locally (`--decoder` or `HOI4_RAKALY`), and its byte count, sha256 and version must match through the certified `RakalyHoi4BinaryDecoder._verify`. Nothing is downloaded. Without it the result is `DECODER_UNAVAILABLE` (exit 2).

`--uk-freeze-check` identifies a supplied UK save by its raw sha256 among the freeze's `boundaries`, and requires every frozen military line field to be reproduced (equipment model, active factories, cost, progress and efficiencies). Factory capacity counts are listed as not checkable. Without the save or the decoder, the check is `SKIP` with its reason. Planning approximation only, never exactness evidence.

## Plan from a save (`--save PATH`, `save_start.py`, X029)

```
python -m tools.approx.construction_plan --tag <TAG> --months N --policy ... --save PATH [--decoder PATH]
python -m tools.approx.tech_at_date --tag <TAG> --date D --save PATH [--decoder PATH]
python -m tools.approx.force_for_date --tag <TAG> --war-date D --save PATH [--decoder PATH]
```

Save-state start, part 2. `--save` replaces the history-file 1936 start with the save's own state for that tag. The start date is the save date (`--start` may not be given with `--save`); a target or war date before the save date fails closed (exit 2), as does a tag with no country block in the save.

From the save (`SOURCE_DERIVED`, via `save_summary` and the certified parser): the date, researched technologies, ideas and laws (used for construction and research speed; the economy law is the one economy-category law among them), and research slots. From the save's top-level `states` block (`APPROXIMATED`, this module's own reader, summing `buildings.<type>.level` over states whose `owner` is the tag): civilian and military factories and dockyards. The save's military production lines are listed in the `save_start` section and, in `force_for_date`, continue in the production stage (below).

Every fallback to history-file data is listed under `save_start.fallbacks` (text: `FALLBACK:` lines), and nothing is mixed silently. Currently these are: factory counts when the save has no states block or the tag owns none in it (the counts then come from `country_start` at the save date); the economy law when no single economy law is found; free building slots (history-file states at the save date); construction lines in progress (UNRESOLVED in the parser; the plan starts with none); research in progress (scheduled research starts from zero progress); and, in `force_for_date`, the land/air/navy stages (the save's technologies are passed as assumed technologies) and, in the production stage, tank-line technology dates (history files). Planning approximation only, never exactness evidence.

### Production lines and stockpiles from a save (X056)

```
python -m tools.approx.production_plan --tag <TAG> --war-date D [--allocation JSON] --save PATH [--decoder PATH] [--field TEMPLATE]
python -m tools.approx.force_for_date --tag <TAG> --war-date D --save PATH
```

PLANNING_APPROXIMATION. The plan starts at the save date (a war date on or before it exits 2). Each observed military line continues with its observed active factories, mean observed efficiency, unit cost and produced progress (`SOURCE_DERIVED`); later efficiency growth uses this planner's `APPROXIMATED` model with the modifiers of the save's ideas, laws and technologies, and an efficiency above the model cap is kept without growing. `--allocation` (optional) and the allocation search apply only to military factories not on an observed line. The observed equipment stockpile counts toward `--field`. A line or stockpile entry maps only when the save registry's equipment type is in the source equipment data (no mapping tables); the rest are listed `UNRESOLVED`, kept out of the totals, and their factories stay occupied. Naval and air-wing equipment, construction lines, queued factories, line switching, existing divisions and stockpile use before the war date are not modelled; manpower is still the history-file limit. `--save` cannot be combined with `--resources`, `--target-law` or `--optimise vs-enemy`.

## War-starting effect index (`war_triggers.py`, X030)

```
python -m tools.approx.war_triggers --tag <TAG> [--enemy <TAG>] [--format json|text]
```

Conflict-date suggestions, part 1. Indexes national focuses (the tag's lexically matched trees, `completion_reward`/`select_effect`), decisions (`common/decisions`, effect blocks) and events (`events/`, `immediate` and `option`) whose effects lexically contain `declare_war_on`, `create_wargoal`, `start_civil_war`, `annex_country` or `puppet`. Each hit gives the enclosing focus/decision/event id, file and line, the actor scope, the target and whether it is conditional.

Actor: the focus owner; for decisions the tag when `allowed`/`visible`/`available` lexically names it (APPROXIMATED, availability not evaluated); for events the recipient is UNRESOLVED. A nested literal tag scope (`GER = { ... }`) sets the actor (SOURCE_DERIVED); any other scope makes it UNRESOLVED. Target: a literal tag is SOURCE_DERIVED; `ROOT`, `FROM`, variables and event targets are UNRESOLVED. Effects under `if`/`else_if`/`else`/`random_list`/`random` are marked conditional with the condition UNRESOLVED; effects under `effect_tooltip` are flagged `display_only`; event options are marked conditional (choice not evaluated) and every event hit has `fires` UNRESOLVED, so no trigger is assumed to fire. Scripted effects referenced in indexed containers are listed, not followed. Kept: hits where the tag acts, the tag is the literal target, or the actor is undetermined in a container gated on the tag. `--enemy` keeps hits naming the enemy as actor or target, plus those with an UNRESOLVED target. An unknown tag fails closed (exit 2). Planning approximation only, never exactness evidence.

## Earliest war dates (`conflict_dates.py`, X031)

```
python -m tools.approx.conflict_dates --tag <TAG> [--enemy <TAG>] [--save PATH [--decoder PATH]] [--format text|json]
python -m tools.approx.force_for_date --tag <TAG> --war-date auto [--enemy <TAG>] ...
```

Conflict-date suggestions, part 2. For each `war_triggers` hit in a national focus of the tag's own matched tree, `focus_path` plans the prerequisite route at base speed and the candidate date is the start (1936.1.1, or the save date with `--save`) plus the route's total days. Candidates are sorted by date (ties: focus id, effect, line) and each lists its route, actor, target and conditional flag. Every date is an ESTIMATE labelled APPROXIMATED: base focus speed, one focus at a time with no gaps, no AI behaviour, and focus availability and effect conditions UNRESOLVED. Effects under `effect_tooltip` are listed as display-only and never become candidates; a focus whose route is INFEASIBLE or unresolvable is listed as unreachable with its reason; decision and event effects are not focus-reachable and stay in `war_triggers`. With `--save` routes still start from an empty focus state (the save's completed focuses are not read, so dates may be late). `--enemy` keeps candidates whose target is the enemy or UNRESOLVED.

`force_for_date --war-date auto` uses the earliest candidate as the war date and prints it with the alternatives (`war_date_auto` in JSON). With no reachable trigger it fails closed (exit 2, `NO_REACHABLE_TRIGGER`) and asks for an explicit date. A user-given `--war-date` always overrides. Planning approximation only, never exactness evidence.

## Enemy force estimate and matchup grid (`enemy_force.py`, X032)

```
python -m tools.approx.enemy_force --tag <TAG> --enemy <TAG> --date <YYYY.M.D> [--terrain plains forest ...] [--top N]
    [--pool N] [--division-roles infantry ...] [--width 20] [--division-limit N] [--max-support N] [--tank-roles light]
    [--tank-limit N] [--research-targets ID ...] [--assume-technologies ID ...] [--attacker mine|enemy]
    [--engine expected|stochastic] [--runs N] [--seed N] [--format json|text|markdown]
    [--enemy-model auto|start-oob|combat-ranked|ai-files|top-ranked] [--dlc NAME ...]
```

**Enemy estimate models (M009, `enemy_estimate.py`).** This replaces the single-stat enemy estimate wherever the paragraph below says the enemy fields its "own top-ranked templates".

- `auto` (default): `start-oob` at the start date, `combat-ranked` at later dates. If the start order of battle is UNRESOLVED (declare it with `--dlc` / `--declared-dlcs`) or none of its templates can be simulated, `combat-ranked` is used and `fallback_reason` is printed.
- `start-oob`: the division templates in the enemy's `history/units`, most fielded first, with its own start technologies. Start date only.
- `combat-ranked`: the enemy's `land_force_design` templates ranked by simulated combat against the generic reference set. APPROXIMATED, never the enemy's actual order of battle.
- `ai-files` (X066) and `top-ranked` (the former default, soft attack per IC) stay selectable.

**Switched everywhere `--enemy` sets combat opponents (M009b, 2026-12-11):** `division_combat.enemy_opponents` defaults to `auto`, so `land_force_design`, `division_designs`, `tank_designs`, `force_for_date` and the Milestone A benchmark fight the new estimate; `top-ranked` stays selectable (`model=`). The benchmark no longer asserts the player's technology set onto the enemy (`milestone_a.run`). All four benchmarks were re-run: recommendations and every duel verdict are unchanged and Milestone A stays NOT_MET, but against the estimate the recommended force's mean win rate falls from about 1.0 (GER vs FRA 0.988) to 0.000 in all four and its mean exchange from about 0.97 to 0.57 (SOV 0.573, HUN 0.576, FRA 0.572, GER 0.574). The advisor's pick therefore does not beat this estimate within the modelled battle; the earlier "enemy influence is not demonstrated" and saturated-ranking statements below describe the former estimate. The estimate itself is APPROXIMATED with no later-date reference.

Against the expected enemy, part 2. `land_force_design` runs for both tags at the date with the same roles, bounds, research targets and asserted technologies; the enemy estimate is APPROXIMATED (it is assumed to research the same target set and to field its own top-ranked templates; AI behaviour UNRESOLVED). Per side, the first `--top` templates in ranking order (searched within `--pool`, default 30) that the certified Designer Combat Adapter accepts are used; higher-ranked ones it rejects (for example zero-organisation artillery/AA-only templates) are listed under `rejected_by_adapter` and not fought. Each of your templates fights each enemy candidate in each terrain through the X026 matchup (certified designer, adapter and Land Combat Simulator, unmodified; default `expected` engine, your side attacking, default division counts). The cell score is APPROXIMATED: +1 win, -1 loss, 0 otherwise (expected engine), or P(win) - P(enemy win) (stochastic). Your templates are ranked by worst-case cell score, then mean, then template id, so the order is deterministic and does not depend on input order. Land-derived values stay EXPERIMENTAL (Land Designer goldens unrecoverable, HAR-2026-11-30-X014-LAND-GOLDENS). Same tag, unknown tag, unknown terrain, `--pool` < `--top`, or no adapter-accepted template fail closed (exit 2). Planning approximation only, never exactness evidence.

### Enemy air and naval estimate (`--air-naval`, X067)

`enemy_force ... --air-naval [--dlc ...] [--enemy-allocation JSON]` adds `enemy_air_naval` (the report is unchanged without it; `--enemy-allocation` implies it). The estimate is the enemy's start aircraft and ships (`start_oob`, X065; UNRESOLVED without a `--dlc` set where DLC branches select them) plus what a fixed production split makes from 1936.1.1 to the date.

- **Split (APPROXIMATED, `default_split_v1`):** shares of military factories: fighter 0.2, CAS 0.1, naval bomber 0.1 (the rest is not counted here); shares of dockyards: destroyer 0.5, submarine 0.5. Override with `--enemy-allocation '{"air": {"fighter": 0.4}, "naval": {"submarine": 1}}'`; a pool not given keeps the default. A share outside [0,1] or a pool summing above 1 exits 2.
- **Output:** the `production_plan` simulation (`construction_plan` mil-only factories, constant start dockyards, start production modifiers).
- **Designs:** on 1936.1.1 and each later 1 January, the top row of the `air_designs` / `ship_designs` single-stat ranking for the enemy's technologies at that date (same research targets and asserted technologies; bounds `--air-limit 100`, `--ship-limit 50`, `--max-hulls 1`). Earlier periods never change when the date moves later, so counts never fall. A period with no buildable design makes nothing for that line and is listed UNRESOLVED.
- **Not modelled:** AI production behaviour, conversion of `common/ai_equipment` preferences into designs (also under `--enemy-model ai-files`), resources, fuel, losses, dockyard construction, ships already building at the start, design-switch efficiency.

Design trust statuses are read from the trust table above. Planning approximation only.

## Research scheduler check (`tech_check.py`)

```
python -m tools.approx.tech_check [--snapshot PATH] [--zip PATH] [--format text|json|markdown]
```

X042 (`tech_schedule` trust fix 2/3), extended by X061 (fix 3/3). Reads the accepted pre-turn snapshot's `technology` block (read-only) and the pinned game files, and reports per technology and in aggregate: `cost_points` (completed technologies' `research_points` against `research_cost` × `BASE_TECH_COST`), `progress` (in-progress points within base days; in-progress records equal the active projects), `speed` (observed `points_factor` against the multiplier of the snapshot's active ideas and completed technologies plus the ideas' category `research_bonus` matching each project, with the implied ratio, `APPROXIMATED`), `traits` (research modifiers of the referenced adviser and leader traits, re-read from `common/country_leader`, and the unused `limited_use_bonus`; reported, not applied), `design_team` (informational) and `throughput` (largest cumulative base points / (slots × elapsed days), assuming every dated completion was researched; reported, never judged, because granted technologies cannot be separated: `UNRESOLVED` when it exceeds the model). A snapshot with no `research_points` reports `UNRESOLVED`; a malformed snapshot fails closed (exit 2). Output is `PLANNING_APPROXIMATION`, never exactness evidence; nothing is fitted into exact owners. Known limitation inherited from X041: `construction_check.load_snapshot` lists the five in-progress technologies (date `1.1.1.1`) among completed ones; none carries a construction modifier, so its results are unchanged. Missing fields are recorded as CAP-002 in `CAPTURE_BACKLOG.json`.

## User objective file (`objective.py`, `--objective-file`, X043)

`PLANNING_APPROXIMATION`. A user-defined planning score and constraints file, accepted by `division_designs`,
`land_force_design`-based stages of `force_for_date`, and `production_plan --optimise` (and
`force_for_date --objective-file`). It is never a combat prediction and never exactness evidence; scores are tagged
`APPROXIMATED`.

```json
{
  "schema": "approx-objective/1",
  "weights": {"soft_attack/ic": 1.0, "defense": 0.25},
  "equipment_weights": {"infantry_equipment_1": 2},
  "constraints": {"max_factory_share": 0.6, "max_dockyard_share": 0.5, "min_divisions": 12, "max_width": 40},
  "tie_breaks": ["defense", "-equipment_ic"]
}
```

- `weights`: stat -> finite weight for division templates; the score is the weighted sum. A `/ic` suffix divides the
  stat by `equipment_ic`. A missing stat makes the score UNRESOLVED (never zero). A single weight of 1 reproduces the
  matching named `--objective` (`soft_attack/ic` = `soft_attack_per_ic`).
- `equipment_weights`: value per unit for `production_plan --optimise` (replaces `--weights`; giving both fails).
- `constraints`: `max_factory_share` / `max_dockyard_share` cap the share any single military / naval line may take in
  the allocation search (infeasible caps fail closed); `max_width` narrows the division width bound; `min_divisions` is
  recorded only (reported as UNRESOLVED/not enforced in `force_for_date`).
- `tie_breaks`: stats applied in order after the score (`-` prefix: lower is better).
- Unknown keys, booleans, non-finite numbers, empty files and out-of-range constraints fail closed (exit 2).

## Dated playalong checklist (`force_for_date --checklist`, X045)

```
python -m tools.approx.force_for_date --tag ROM --war-date 1939.9.1 --research-targets infantry_weapons2 --checklist [--format markdown|json]
```

Adds a chronological action list built from the stage outputs (`playalong.py`): construction start/switch and
factory completions, research starts per slot (lower penalty bound, upper bound in the details), design and division
template creation dates (`--checklist` implies `--design-availability`; designs with an unknown date are listed last
as UNRESOLVED), production-line creation and assignment of each newly completed military factory (the day after
completion), and the expected force on the war date. JSON key `checklist`, schema `playalong_checklist/1`; markdown
and text add a "Dated checklist" section. Every action carries its stage, that stage's trust status, a value tag
(SOURCE_DERIVED / APPROXIMATED / UNRESOLVED) and `legality: UNRESOLVED`: these are recommendations, never claims that
an action is legal in the game. Planning approximation only, never exactness evidence.

## Plan versus save: progress tracker (`plan_progress.py`, X072)

```
python -m tools.approx.force_for_date --tag ROM --war-date 1939.9.1 --checklist --format json > plan.json
python -m tools.approx.plan_progress --plan plan.json --save later_save.hoi4 [--format text|json|markdown]
```

PLANNING_APPROXIMATION. Compares a dated checklist (X045) with a later 1.19.2 save of the same tag. Each action is `DONE` (observed, even if dated later), `DUE` (dated on or before the save date, observable, not observed), `FUTURE` or `UNRESOLVED`. Only research starts (researched, or research progress recorded) and creation of military production lines for game equipment ids are observable by the certified parser (`SOURCE_DERIVED`); every other action is `UNRESOLVED` and never marked done or missed. Technologies are listed ahead of or behind the plan. Civilian and military factories are compared separately with the plan's expected count at the save date; this needs the full JSON report (a bare `checklist` object has no start count) and a save `states` block (this repository's `APPROXIMATED` reader), otherwise `UNRESOLVED`. The suggested re-plan line is a `force_for_date --save` command that does not carry over the original search bounds, roles or laws. The tracker edits neither file. A save dated before the plan start, a malformed plan or an unreadable save exits 2.

## Province map index (`province_map.py`, X074)

```
python -m tools.approx.province_map --province 3 [--format text|json]
python -m tools.approx.province_map --state 1
```

PLANNING_APPROXIMATION. Prints a province's neighbours and terrain, or a state's terrain mix and neighbouring states, from `map/definition.csv`, `map/provinces.bmp` (standard-library reader), `map/adjacencies.csv` and `history/states`. `pixel` contacts are sides shared in the bitmap (`SOURCE_DERIVED`); each `adjacencies.csv` row is an extra contact with its written type, through province and rule. Pixel contacts are never removed, so an `impassable` pair shows both. UNRESOLVED: left/right edge wrap-around and the gameplay effect of the listed types and rules. Land, sea and lake stay as defined; provinces without pixels and land provinces without a state are listed. A malformed bitmap, an unknown bitmap colour, a province in two states or an unknown id exits 2. The parsed index uses the X048 cache.

## Border with the enemy (`border_front.py`, `--border`, X075)

```
python -m tools.approx.enemy_force --tag ROM --enemy HUN --date 1936.6.1 --border [--terrain plains forest] [--divisions-per-border-province 1]
python -m tools.approx.force_for_date --tag ROM --war-date 1937.6.1 --enemy HUN --border [--save PATH]
```

PLANNING_APPROXIMATION, on the X074 province map. The border is the set of land provinces of the two tags' owned states that touch on a side in the bitmap (`pixel` contacts between land provinces, `SOURCE_DERIVED`); `adjacencies.csv` rows are not counted. Ownership is the state history files at the date (`SOURCE_DERIVED`); `force_for_date --save` uses the save's states block instead (X029 reader, `APPROXIMATED`; its date differs from the war date, so later changes are listed `UNRESOLVED`), falling back to the history files when the save has no usable block. The terrain mix counts each border province once; the terrain weights are its shares over the terrains the Land Combat Simulator knows (every border province weighs the same, `APPROXIMATED`; other terrains are listed and left out). The frontage is `ceil(rule x land provinces on your side that touch the enemy)` at `--divisions-per-border-province` (default 1): a named planning rule, `APPROXIMATED`, not a game mechanic.

In `enemy_force`, without `--terrain` the border terrains become the grid terrains and the ranking mean is weighted by the weights (worst case unchanged); with `--terrain` the grid and ranking are exactly as before and only a `border` section is added. A pair without a shared land border reports so (frontage 0, no weights) and keeps your terrain. `force_for_date` adds a `border` section and a "Border with the enemy" block beside the enemy estimate. `--border` needs one `--enemy` tag (and, for `force_for_date`, one war date); several enemies, a sweep, a non-positive rule, or the rule without `--border` exit 2. UNRESOLVED: ownership changes after the date, occupation, fortifications, rivers, supply, straits, wrap-around and the real width of a province. Land-derived values stay EXPERIMENTAL. Never exactness evidence.

**Border and enemy feed the `force_for_date` recommendation (M005, 2026-12-08).** With `--enemy TAG --border` (and no explicit `--terrain`) the border terrain weights become the terrains of the simulated-combat ranking of divisions and tanks, and the combat score is the weighted mean over those terrains (`division_combat.summarise(cells, weights)`, `terrain_weights` printed in the combat section and in `parameters.combat_terrain_weights`; `border.terrain_weights_applied` says whether they were used). The production candidates are the equipment of the top-ranked template, so the searched production split follows the border-aware template. With `--enemy-model ai-files` the X066 AI-files templates (top 2 adapter-accepted) are the combat opponent set instead of the `enemy_force` estimate; when none is accepted at the date (most tags at 1939.9.1 without `--assume-technologies`) no estimate is invented and the `enemy_force` opponents are kept. Measured (runs 8, 6 candidates, 1939.9.1): ITA vs FRA (mountain/desert/urban border) changes the first template and the production split; ROM vs HUN (60% plains) keeps the first template; the SOV AI-files opponents change scores and the runner-up for ROM but not the first template. Remaining: the X067 air/naval estimate does not yet enter the production objective, the `enemy_force` estimate gives the same opponents for GER and SOV (not discriminating), and the weights treat every border province alike. Regressions: `test_border_enemy_combat.py`.

## Quick start and worked examples (`examples.py`, X046)

```
python -m tools.approx.force_for_date --tag ROM --war-date 1939.9.1 --research-targets infantry_weapons2 \
    --top 2 --tank-limit 20 --division-limit 20 --air-limit 20 --ship-limit 20 --max-hulls 1
```

1. Pick a tag and a war date (`--war-date auto` uses the earliest `conflict_dates` candidate), and name the research
   targets you care about. The default output is markdown; `--format json` is the machine-readable form.
2. Keep the search bounds small (`--top`, `--*-limit`, `--max-hulls`): a bounded run takes about half a minute.
3. Read the "Stages and trust status" section first: every stage is EXPERIMENTAL unless the trust table says
   otherwise, and the "Unresolved (aggregated)" section lists what the model did not evaluate.
4. Add `--goal branch:<ideology>` for an ideology focus route, and `--checklist` for the dated action list (X045).

`docs/approx_examples/` holds three committed reports from the same command shape, for materially different tags
(`ENG` major democracy, `ROM` non-major on the communist branch with the checklist, `SOV` major non-democracy), plus
an index with each exact command line. `python -m tools.approx.examples --write` regenerates them and
`--check` (run by CI) fails if a committed file differs from a regeneration. The module contains no tag-specific code;
the examples demonstrate usage, are never exactness evidence, and are not recommendations. `examples` is a
documentation generator, not a model, so it has no trust-table row of its own: it inherits `force_for_date`.

## Per-project readiness (`project_readiness.py`, P001)

`readiness.json` also has a `projects` section keyed by `PRODUCT_ROADMAP.json` ids. Each project has four separate classes
(`laboratory`, `model_validation`, `optimizer`, `integrated_planner`) with `status` (`READY`, `NOT_READY`, `NOT_ASSESSED`),
`evidence` and `failures`. Milestone A is recorded as `O01` optimizer and `S04` integrated-planner `NOT_READY`; the flagship
record and its verdicts are unchanged, and no other class or project is affected by them. `python -m tools.approx list`
shows each tool's project, class and that class's status. `NOT_ASSESSED` means nobody has recorded a check, not that the tool
fails; `READY` would be a usability record, never exactness evidence.

## Milestone A benchmark and product-readiness gate (`milestone_a.py`, `readiness.json`, M004)

```
python -m tools.approx.milestone_a [--out FILE.json] [--markdown FILE.md] [--update-readiness] [--runs N] [--seeds S ...]
```

PLANNING_APPROXIMATION; never exactness evidence. The committed plan config `milestone_a_plan.json` (ROM, war date 1939.9.1,
enemy SOV, declared DLC set No Step Back / By Blood Alone / Man the Guns, the advisor's default search bounds, plains and forest,
20 runs, held-out seeds 101-103; the ranking uses seed 1) fixes every parameter. The command runs `force_for_date`, then builds
the recommended force (template, planned production on the same factories, divisions fielded by equipment and manpower) and a
baseline force for each baseline template: bundled `infantry_9_1` and `infantry_7_2`, the tag's most-used start order-of-battle
template (`start_oob`), and the previous `soft_attack_per_ic` recommendation (the first of the top 20 single-stat templates the
certified adapter can simulate; skipped ones are listed with the reason). Every baseline gets its own production split searched
for its own equipment (its best plan, not a handicapped one). The Land Combat Simulator then fights (a) the recommended force
against each baseline force and (b) every force against the SOV estimate with the enemy fielding the same total equipment IC.
A duel passes only when, in every held-out seed, the mean exchange is at least 0.5 and the win rate is not below the opponent's.
A baseline that is not legal or not simulable at the date (for example `infantry_7_2` needs the recon technology) cannot be fought:
it is listed under `excluded_baselines` with the certified reason, never counted as a win.

`readiness.json` is the gate. Milestone A is `MET` only when every fieldable baseline passes in every seed; otherwise it records the
failures and causes and stays failed. While it lists a known failure, `python -m tools.approx list` prints NOT READY for
`force_for_date`; a missing or malformed file also fails closed. Results: `milestone_a_result.json` and `milestone_a_result.md`.
The routine CI tests (`test_milestone_a.py`) re-derive the committed verdicts from the committed per-seed numbers; the full run is the
command above (about five minutes). **Limits:** one template per side, no tactics, planning, supply, air or movement; three
held-out seeds are a small sample; the SOV opponents are the enemy-force estimate, not its real order of battle.

### Community 36-width armoured templates: two named readings (O02b, 2026-12-15)

The StratemGames tank page lists 9 armoured battalions for its 36-width medium tank and medium SP artillery templates, but its
stated width (36) and totals (400 tanks, 320 SP artillery) imply 8 (claims K02, K03 in `evidence/external_claims/stratemgames.json`).
`community_templates.json` keeps both readings under distinct ids (`tank_variants` records source URL, retrieval date, the exact
claim and the reading): `community_tank_36w` / `community_tank_spart_36w` (AS_LISTED_9BN, contents unchanged) and
`community_tank_36w_8bn` / `community_tank_spart_36w_8bn` (WIDTH_CONSISTENT_8BN). A consumer names the id; `resolve_variant` refuses
anything else. `python -m tools.approx.community_variants` measures all four with `division_eval` (certified Land Designer, GER
1941.6.1 technologies plus the example scenario's assumptions and `tech_logistics_company`; the three support companies that need a tank
design and have source width 0 are omitted): all four are legal; the 9-battalion readings are 38 wide (450 tank chassis / 360
SP vehicles), the 8-battalion readings 36 wide (400 / 320), matching the page. Which reading the author meant stays UNRESOLVED.

### Community-meta baselines (M018, 2026-12-11)

`community_templates.json` holds the StratemGames 2026 infantry templates (10) and tank templates (5, stored for Milestone B, not
fought), with source URL, retrieval date 2026-12-10 and provenance **SPECULATIVE** (author judgement, no published test data, no
game version stated). Every Milestone A benchmark fights each infantry template that is legal for its technology set and lists the
others under `excluded_baselines` with the cause. Community unit names are mapped to sub-unit ids (APPROXIMATED, reasons in the file),
and a count template may now carry `columns` to place regimental support companies. Only the width-10 and width-15 templates can be
fought: the others need `support_weapons`, `gw_artillery`, `tech_recon` or `tech_field_hospital`, which the benchmark technology sets
do not hold, or a tank design for SP anti-air / SP artillery (a count template cannot carry one).

| Scenario | Milestone A | Recommended vs community width 15 (6 infantry + 1 artillery) | Divisions (recommended / community) | Also failing |
|---|---|---|---|---|
| ROM vs SOV | NOT_MET | FAIL, exchange 0.473 | 32 / 35 | historical_start_template |
| ROM vs HUN | NOT_MET | FAIL, exchange 0.473 | 32 / 35 | historical_start_template |
| GER vs FRA | NOT_MET | FAIL, exchange 0.486 | 150 / 152 | historical_start_template |
| ENG vs GER | **NOT_MET (was MET)** | FAIL, exchange 0.488 | 79 / 80 | none |

No duel in the failing rows was decided within the time limit (win rate 0.000 on both sides); the failure is on casualty exchange.
The width-10 template loses every duel. This table supersedes the M006 verdict column below. The M008d-M008f feasibility and bounds
reports predate these baselines: a template they record as passing every duel was not fought against them, and ENG was not probed.

### Benchmark table by scenario (M006)

M006 extends the benchmark to R011's enemy pairs. Each scenario has its own committed plan file (`milestone_a_plan*.json`, identical to
the ROM vs SOV plan except tag, war date and enemy: same advisor limits, DLC set, terrains, 20 runs and held-out seeds 101-103) and its
own result (`milestone_a_result*.json` and `.md`). Baselines per scenario are M004's; `infantry_7_2` is excluded and listed (never repaired)
where the DLC and technology set cannot field it. `python -m tools.approx.milestone_a --plan FILE --out FILE.json --markdown FILE.md
--update-readiness` runs one scenario and merges its entry into `readiness.json`; `--rebuild-readiness` rewrites the gate from the committed
results without running a benchmark. `readiness.json` records every scenario separately under `flagship.benchmarks`, and the flagship is
ready only when every scenario in `milestone_a.SCENARIOS` is `MET`; a scenario with no recorded result is a `NOT_RUN` failure, so the front
door (`python -m tools.approx list`) names each failing scenario (failure ids of non-primary scenarios start with the benchmark id).

| Scenario (tag vs enemy, date) | Milestone A | Failing duel (every seed must hold) | Recommended template (divisions fielded) | Differs from the ROM vs SOV recommendation | Measured runtime |
|---|---|---|---|---|---|
| ROM vs SOV, 1939.9.1 | NOT_MET | historical_start_template (seeds 102, 103: win rate 0.000 < opponent 0.013) | division-393a11db597c83c0 (32) | reference | about 200 s (reproduced identically; four benchmarks ran in parallel) |
| ROM vs HUN, 1939.9.1 | NOT_MET | historical_start_template (seeds 102, 103: win rate 0.000 < opponent 0.013) | division-393a11db597c83c0 (32) | no | 206 s |
| GER vs FRA, 1939.9.1 | NOT_MET | **M014b (declared start technologies):** infantry_9_1 (all seeds: mean exchange 0.489 < 0.5), infantry_7_2 (0.500 < 0.5 in seeds 102 and 103), historical_start_template (0.477 < 0.5); previously only historical_start_template (0.498) | division-159fcb3cff5373d8 (162); previously division-cc25e012c96d85b2 (150) | yes (different tag) | 340 s |
| ENG vs GER, 1939.9.3 | **NOT_MET (was MET)** | **M014b:** infantry_9_1 (0.491 < 0.5), infantry_7_2 (0.500 < 0.5 in seeds 101 and 103), historical_start_template (0.482 < 0.5); previously none | division-159fcb3cff5373d8 (85); previously division-cc25e012c96d85b2 (79) | yes (different tag) | 260 s |

Runtimes were measured with four benchmark processes sharing one machine, so a single run alone is faster. CI does not rerun the benchmarks:
routine CI re-derives every verdict from the committed per-seed numbers and checks the gate against them (`test_milestone_a.py`); the full
runs above are the listed, un-gated remainder. **Enemy influence is not demonstrated:** the enemy-force estimate returned the same two
templates (`division-403ea9bd8c7a5ffb`, `division-d2893f765f24fac5`) for SOV, HUN, FRA and GER at these dates, so ROM vs HUN reproduces ROM vs SOV
numerically; the recommendations differ only where the tag differs. This is a known limitation of `enemy_force` at these dates (compare R014),
not evidence that the enemy does not matter. Two of the three new scenarios fail the same historical-start-template duel as ROM vs SOV;
failures are recorded, never hidden or loosened.

## Single front door (`__main__.py`, X047)

```
python -m tools.approx list
python -m tools.approx <tool> [args ...]      # same as: python -m tools.approx.<tool> [args ...]
python -m tools.approx --no-cache <tool> [args ...]   # bypass the parse cache (X048)
```

`list` prints every tool with a command line, its one-line purpose (the first line of its module docstring) and its
status read from the trust table above, the only place a status is recorded (nothing is duplicated in the
dispatcher). A tool with no row of its own prints `NOT_LISTED`: the `*_check` trust checks, `tank_designs`,
`air_matchup`, `naval_matchup`, `manpower_check` and `examples` appear in the table only inside other rows or not at
all, and the dispatcher does not guess a status for them. The dispatcher only forwards the arguments and the exit code
to the tool's own `main`; it adds no mechanics and changes no tool's output (forwarded output is byte-equal to the
direct module call). An unknown tool name exits 2 and lists the valid names; no arguments exits 2 with the same
usage. Library modules without a command line (`clausewitz`, `objective`, `playalong`, `save_start`, `tech_schedule`,
`vs_enemy`) are not tools here. A regression keeps the tool list equal to the modules that define `main`. The
dispatcher contains no tag-specific code and writes nothing; never exactness evidence.

## Parse cache (`cache.py`, X048)

Parsed game-file indexes are cached on disk so repeated runs and the test suite do not re-parse the pinned archive.
Cached: the focus index (`focus_index.build_index`, with and without `keep_raw`), the technology index
(`tech_index.build_index`), the construction building and state-category tables, and the country-start ideology, idea,
character and per-date state (history) loaders. There is no separate equipment index builder to cache; the designer
bridge's compiled data keeps its own in-process check and is not cached here.

- **Key:** sha256 of the archive file behind the open zip (the pinned `HOI4 basic information.zip`; memoised per
  process on path, size and mtime), plus sha256 of the parser source files (the module itself, `clausewitz.py`,
  `cache.py`), plus the call parameters. Changing the archive or any parser source is a different key.
- **Fail closed to a fresh parse:** a key mismatch, a corrupt, truncated or unreadable entry, an archive that is not a
  file on disk (an in-memory zip), an unwritable cache directory or a directory inside the repository's `baseline/`,
  `working/`, `evidence/`, `archive/` or `runs/` trees all give a fresh parse, never stale data. A hit returns a fresh
  unpickled copy equal to a fresh parse.
- **Location:** `$HOI4_APPROX_CACHE`, else `$XDG_CACHE_HOME/hoi4_approx`, else `~/.cache/hoi4_approx`. Entries are safe
  to delete at any time.
- **Bypass:** `python -m tools.approx --no-cache <tool> ...` (leading flag), `--no-cache` as the first argument of
  `focus_index`, `tech_index`, `construction_table` and `country_start`, or `HOI4_APPROX_NO_CACHE=1` for any tool.

A performance aid only: never exactness evidence, never read by certified v0.89, designers, simulators or audits.

## Parallel combat evaluation (`combat_parallel.py`, M011b)

`HOI4_APPROX_JOBS=auto python -m tools.approx.land_force_design ...` (or a positive worker count; unset or `1` is the
single-process default). Combat screens, stochastic candidate fights and the land acceptance held-out fights are
independent, so they run in forked worker processes. Template generation (the certified generator) stays single-process. Seeds, runs,
opponents, terrains and search bounds are unchanged and results are identical (`tests/test_combat_parallel.py`; the land
acceptance CI jobs run with `auto` and `--check` against the record). Without `fork` the tasks run in one process. An
unusable value is an error. Timing: `m011b_timing.md`.

## Start order of battle (`start_oob.py`, X065)

`python -m tools.approx.start_oob --tag <TAG> [--dlc NAME ... | --dlc none|all] [--date 1936.1.1] [--no-evaluate] [--format text|json]`

PLANNING_APPROXIMATION. Reads the order-of-battle files the tag's `history/countries` file selects from `history/units`: division templates, division counts per template and location state, ships by hull and fleet, and air wings by equipment. Most selections depend on DLC, so declare `--dlc`; without it a gated selection is listed UNRESOLVED with its condition and the affected totals are UNRESOLVED, never zero. Templates in use are evaluated with `division_eval` on the start technologies (EXPERIMENTAL: Land goldens unrecoverable).

`production_plan --field <TEMPLATE> --count-start-oob --dlc ...` adds the start divisions (every template) to the fielded force and keeps the production-only number as `divisions_fielded_from_production`. Their reinforcement equipment and manpower are not deducted. Not combinable with `--save` or `--optimise vs-enemy`. Without the flag the output is unchanged.

Unit experience and losses after the start are UNRESOLVED; start equipment stockpiles are read by `start_stockpile` (X084, next section).

## Start equipment stockpile (`start_stockpile.py`, X084)

`python -m tools.approx.start_stockpile --tag <TAG> [--dlc NAME ... | --dlc none|all] [--date 1936.1.1] [--format text|json]`

PLANNING_APPROXIMATION. Reads `add_equipment_to_stockpile` blocks (type, amount, variant_name, producer) from the tag's `history/countries` file(s) and the order-of-battle files they select, under the same dated-block and DLC semantics as `country_start` (a gated block needs a declared `--dlc`, otherwise it is listed UNRESOLVED with its condition). Each type is mapped to its production-table archetype; unmapped types, non-numeric amounts and unevaluated conditions are listed UNRESOLVED, never dropped. Rule against double counting: stockpile units count as spare equipment in addition to planned production; equipment of the X065 start divisions is neither read from nor deducted from the stockpile (whether the game draws it from the stockpile is UNRESOLVED).

`production_plan --field` (and `branch_compare`, `war_date_sweep` and `force_for_date` sweeps through it) now add the stockpile to the units produced by the war date, as `--save` does for save stockpiles; the field section gains `start_stockpile` and a `stockpile_units` per archetype. A tag with no stockpile entry gives byte-identical output. `--no-start-stockpile` (anywhere on the command line of `production_plan`, `branch_compare`, `force_for_date`, `campaign_plan`) restores the previous results exactly. Not applied with `--save` (the save's own stockpile is used). Land-derived values stay EXPERIMENTAL (Land goldens unrecoverable).

### Several enemies at once (`--enemy A,B,...`, `coalition.py`, X071)

```
python -m tools.approx.enemy_force --tag ROM --enemy HUN,BUL --dlc none --date 1936.6.1
python -m tools.approx.production_plan --tag ROM --war-date 1937.6.1 --optimise vs-enemy --enemy HUN,BUL \
    --candidates infantry_equipment_1 artillery_equipment_1 --field infantry_10
python -m tools.approx.force_for_date --tag ROM --war-date 1937.6.1 --enemy HUN,BUL --enemy-model ai-files --dlc none
```

PLANNING_APPROXIMATION. Each enemy is estimated on its own by the single-enemy code, and the report has a per-enemy and a combined section. A single `--enemy TAG` is the unchanged single-enemy path. A repeated tag, your own tag, an unknown tag or an empty item exits 2.

- **Fielded force (`sum_of_fielded_forces_v1`, APPROXIMATED):** the sum of the per-enemy values; a sum with an UNRESOLVED term is UNRESOLVED.
- **`enemy_force` (`union_weighted_by_start_divisions_v1`):** your templates are ranked over the union of every enemy's candidate cells: worst cell of any enemy with divisions, then the mean weighted by each enemy's start division count (history/units, 1936, not the count at the war date). Combined start divisions, and with `--air-naval` the aircraft and ship estimates, are summed. An enemy whose start divisions are UNRESOLVED exits 2 (declare `--dlc`). `--enemy-allocation` applies to every enemy.
- **`production_plan --optimise vs-enemy` (`mean_weighted_by_battle_divisions_v1`):** each split is fought against each enemy separately; the cell score and the exchange are means weighted by that enemy's divisions in the battle. `--enemy-divisions N` and `--enemy-template` apply to every enemy; the combined enemy divisions are the sum. With air or ship candidates, your fighters meet the summed enemy fighters (scored per enemy design, weighted by fighter share) and your ships meet all enemy ships in one battle.
- **`force_for_date`:** `--war-date auto` takes the earliest candidate date over the enemies (an enemy with no candidate exits 2); `--enemy-model ai-files` reports one estimate per enemy and the summed start divisions. A war-date sweep with several enemies exits 2.
- **UNRESOLVED:** coordination between enemies, fronts and the theatre split. Your side is not divided between enemies: each land battle uses your whole fielded force.

## Enemy model from the AI files (`--enemy-model ai-files`, X066)

`enemy_force ... --enemy-model ai-files [--dlc ...]` takes the enemy's land candidates from `common/ai_templates` (entries naming the tag, else generic) for the requested division roles, keeps those the certified designer and combat adapter accept at the date, and lists the rest with the reason. It adds the written `common/ai_equipment` role preferences and the enemy's start divisions (X065; listed, not fought; need `--dlc`). `force_for_date ... --enemy <TAG> --enemy-model ai-files` adds the same estimate as a separate section. The default `top-ranked` output is unchanged. APPROXIMATED: the files state AI preferences, not what the AI will build. Weights, ratios and trigger conditions are UNRESOLVED. The line layout is chosen by the tool (full columns when regimental support is present). If no AI template is usable, `enemy_force` fails closed (exit 2).

## Doctrine and MIO stat modifiers (`stat_modifiers.py`, X062)

```
python -m tools.approx.stat_modifiers --tag ROM --date 1939.1.1 [--doctrines ID ...] [--mio ID ...] [--design JSON|@FILE] [--format json|text]
```

Ids: doctrine `ID` (activation effects), `ID.REWARD`, `ID.milestoneN`, `ID.*` (all of them); MIO `ORG` (initial trait), `ORG:TOKEN`, `ORG:*`. `--design` takes the same design or template JSON as `design_techs` and splits the selected modifiers into matched and not matched. Doctrines are read from `common/doctrines` (the pinned 1.19.2 `common/technologies` holds none). Output is `PLANNING_APPROXIMATION`: values are `SOURCE_DERIVED` with file and line, selection and matching are `APPROXIMATED`, triggers, trait ordering and size requirements are `UNRESOLVED`. Modifiers are indexed and matched only, never stacked or applied. Two pinned files have one unclosed brace each; they are reported under `parse_errors`.

## Modifier overlay on design rankings (`--modifiers`, X063)

```
python -m tools.approx.stat_modifiers --tag ROM --date 1939.1.1 --doctrines ID --mio ORG:TOKEN > mods.json
python -m tools.approx.tank_designs --tag ROM --date 1939.1.1 --role medium --objective soft_attack --modifiers mods.json
```

Also on `division_designs`, `air_designs` and `ship_designs`. Adds a `modifier_overlay` section (`APPROXIMATED`); the designer's exact stats and ranking are reported unchanged beside it. Stacking is assumed additive: value x (1 + sum). A single-stat objective is re-ranked over every Pareto candidate and says whether the top-N order changed. With the default combat objective the overlay is not fed into the combat simulators, so the overlaid order is `UNRESOLVED` and only the listed designs' overlaid stats are shown. Division templates apply only soft/hard/air/AP attack, defense and breakthrough, weighted by the share of sub-units matched. Everything else is listed unapplied.

Tag/date guardrail (R015): the file's recorded `tag` and `date` are compared with the run's `--tag` and `--date`. A different tag, a file dated after the run, or a file without a valid tag and date exits 2. An earlier file date is allowed and printed as a note. `--modifiers-what-if` applies a file of another tag or a later date anyway; the section is labelled `WHAT_IF` and shows both tag/date pairs. It does not accept a file that lacks a tag or date.

### Division training time: divisions ready by the war date (`--training`, `training.py`, X086)

    python -m tools.approx.production_plan --tag ROM --war-date 1939.1.1 --allocation JSON --field infantry_7_2 --training
    python -m tools.approx.force_for_date --tag ROM --war-date 1939.1.1 --field infantry_7_2 --training

PLANNING_APPROXIMATION, EXPERIMENTAL (Land goldens unrecoverable, HAR-2026-11-30-X014-LAND-GOLDENS). Extends the X035 field-a-force count. Each sub-unit's `training_time` is re-read from `common/units` (SOURCE_DERIVED, file:line); the training defines `BASE_DEPLOYMENT_TRAINING`, `MIN_DIVISION_DEPLOYMENT_TRAINING` and `TRAINING_MAX_LEVEL` of `common/defines/00_defines.lua` are cited and printed but not applied (the files do not say how they convert training time into days: UNRESOLVED).

- **Readiness rule (APPROXIMATED, named):** training starts only once the division's equipment and manpower are allocated and runs at full speed; the division's training time is the longest sub-unit `training_time`. Ready divisions on the war date are the divisions fielded (equipment and manpower) that many days earlier; the latest training start is the war date minus the training days.
- **Report:** training days, latest training start, earliest ready date (start plus training days), divisions equipped, fielded, ready and equipped-but-not-trained. **Day zero (M016):** a war date before the start date plus the training days gives zero ready new divisions; on exactly start plus training days, the divisions that the start (or save) stockpile alone equips, and that are manned, are ready (no production exists yet).
- **UNRESOLVED:** partial-equipment training, training experience effects, manpower held in training, start order-of-battle divisions. `force_for_date --training` needs `--field` and a single war date; it counts the military lines of the chosen allocation.

## Enemy force vs start order of battle (`enemy_oob_check.py`, R014 trust fix 1/3 for `enemy_force`)

```
python -m tools.approx.enemy_oob_check [--pair TAG:ENEMY ...] [--date 1936.1.1] [--dlc none|all|NAME ...] [--top N] [--pool N] [--division-limit N] [--format text|json]
```

PLANNING_APPROXIMATION, read-only on the pinned game files, never exactness evidence. For each acceptance enemy pair (default ROM:HUN, GER:FRA, ENG:GER) it compares the templates `enemy_force` assumes the enemy fields with the division templates the enemy fields in `history/units` (`start_oob`, X065): per enemy the templates **matched** (same line battalion counts and support company types as a fielded template), **estimate-only** (with per-battalion-type differences against the nearest fielded template), **OOB-only** (with division counts) and the share of fielded divisions in matched compositions. Status: PASS (every estimated template is fielded), CONTRADICTED (any is not) or NOT_COMPARABLE (date other than 1936.1.1 — a later-date estimate has no source reference —, an UNRESOLVED land order of battle, or no fielded division). The order of battle is read under a declared DLC set (default `none`; Hungary has 16 divisions under `none` and 9 under `all`). `enemy_oob_check_result.json` records the run on the pinned files (`--top 2 --pool 10 --division-limit 20`). Result: ROM/HUN and ENG/GER CONTRADICTED, GER/FRA NOT_COMPARABLE; `enemy_force` stays EXPERIMENTAL. Regressions: `tests/test_enemy_oob_check.py` (a synthetic mismatch is CONTRADICTED; HUN's `Gyalogdandár` composition and 14 divisions re-read from `history/units/HUN_1936.txt`). Compared: line battalion counts and support types only; layout, equipment, experience and units added after the start are not.


## M014 changed-verdict table (declared-start acceptance, partial)

`python -m tools.approx.acceptance --declared-start` reads each tank/air/ship scenario's start technologies under the stage's declared DLC set (tank No Step Back, air By Blood Alone, ship Man the Guns). The committed `acceptance_results.json` is **not** re-recorded (CI still checks the undeclared mode); three scenarios were measured and are kept in `m014_declared_start_scenarios.json` (PLANNING_APPROXIMATION, informational). Seeds, opponents and bounds are those of the committed record.

| Scenario | Undeclared record | Declared start | Technologies |
|---|---|---|---|
| tank_designs GER 1936.6.1 | NO_CANDIDATE (all six classes) | FAIL: light FAIL (head-to-head and non-domination), medium PASS, heavy PASS, others NO_CANDIDATE | 14 -> 39 |
| air_designs GER 1936.6.1 | UNRESOLVED (fighter and heavy NO_CANDIDATE) | UNRESOLVED (cas and naval have no kernel): fighter PASS, heavy PASS | 14 -> 43 |
| ship_designs GER 1936.6.1 | NO_CANDIDATE | PASS: destroyer PASS, light_cruiser PASS (naive template identical, SAME_TEMPLATE) | 14 -> 47 |

So the 1936.6.1 NO_CANDIDATE verdicts were an artefact of reading the start technologies without the declared DLC set; under it the recommender produces designs and the tank light-class FAIL becomes visible. Remaining (task M014b): the other 15 tank/air/ship scenarios, the committed-record switch with its CI matrix, and the ROM vs SOV Milestone A benchmark under its declared set. The 1936 and 1939 scenarios still share start technologies by construction (research targets differ), unchanged here.


## M014b changed-verdict table (air and ship declared-start record; benchmarks)

M014b re-recorded the six air and six ship acceptance scenarios with `--declared-start` (air By Blood Alone, ship Man the Guns, the stage's declared DLC set) and **switched `acceptance_results.json` and the `acceptance-air` / `acceptance-ship` workflow steps to declared-start together**; each air/ship record entry's `technologies` block carries `start_declared_dlcs`. The tank record and `acceptance-tank` step were switched afterwards by task M014c (see the M014c table below). Seeds, opponents and bounds are unchanged. PLANNING_APPROXIMATION; never exactness evidence.

| Scenario | Verdict before -> after | Role changes | Technologies before -> after |
|---|---|---|---|
| air_designs:ENG:1936.6.1 | UNRESOLVED -> UNRESOLVED | fighter: NO_CANDIDATE -> PASS; heavy: NO_CANDIDATE -> PASS | 14 -> 37 |
| air_designs:ENG:1939.9.1 | UNRESOLVED -> UNRESOLVED | heavy: NO_CANDIDATE -> PASS (recommended design changed: fighter) | 24 -> 42 |
| air_designs:GER:1936.6.1 | UNRESOLVED -> UNRESOLVED | fighter: NO_CANDIDATE -> PASS; heavy: NO_CANDIDATE -> PASS | 14 -> 43 |
| air_designs:GER:1939.9.1 | UNRESOLVED -> UNRESOLVED | heavy: NO_CANDIDATE -> PASS (recommended design changed: fighter) | 26 -> 49 |
| air_designs:ROM:1936.6.1 | UNRESOLVED -> UNRESOLVED | fighter: NO_CANDIDATE -> PASS | 10 -> 18 |
| air_designs:ROM:1939.9.1 | UNRESOLVED -> UNRESOLVED | none | 22 -> 27 |
| ship_designs:ENG:1936.6.1 | NO_CANDIDATE -> PASS | destroyer: NO_CANDIDATE -> PASS; light_cruiser: NO_CANDIDATE -> PASS | 14 -> 47 |
| ship_designs:ENG:1939.9.1 | PASS -> PASS | none (recommended design changed: destroyer, light_cruiser) | 24 -> 48 |
| ship_designs:GER:1936.6.1 | NO_CANDIDATE -> PASS | destroyer: NO_CANDIDATE -> PASS; light_cruiser: NO_CANDIDATE -> PASS | 14 -> 47 |
| ship_designs:GER:1939.9.1 | PASS -> PASS | light_cruiser: NO_CANDIDATE -> PASS | 24 -> 47 |
| ship_designs:ROM:1936.6.1 | NO_CANDIDATE -> PASS | destroyer: NO_CANDIDATE -> PASS | 10 -> 22 |
| ship_designs:ROM:1939.9.1 | PASS -> PASS | none | 20 -> 29 |

Findings: the 1936.6.1 NO_CANDIDATE air and ship roles become real recommendations except where the declared set still gives no candidate (ROM heavy) under the declared start set; 1939.9.1 start technologies also grew (e.g. GER air 26 -> 49), so the old record understated both dates. Air fighter/heavy verdicts that were NO_CANDIDATE are PASS; the aircraft cas/naval roles stay UNRESOLVED (no certified kernel).

**Milestone A benchmarks re-recorded under the declared set (all four plans already declared No Step Back / By Blood Alone / Man the Guns):** ROM vs SOV and ROM vs HUN are identical to the committed results apart from the measured runtime (the committed files are kept). **GER vs FRA and ENG vs GER changed** and were re-recorded (`milestone_a_result_ger_fra.*`, `milestone_a_result_eng_ger.*`, `readiness.json` rebuilt): the recommended template is now division-159fcb3cff5373d8 (162 and 85 divisions fielded) instead of division-cc25e012c96d85b2 (150 and 79), and the recommended force now **loses** the duels against infantry_9_1 (mean exchange 0.489 GER vs FRA, 0.491 ENG vs GER), infantry_7_2 (0.500) and the historical start template (0.477, 0.482). ENG vs GER Milestone A therefore moves **MET -> NOT_MET**; no threshold was changed. This is a newly visible defect (the ranking's top template does not beat plain infantry_9_1 once more technologies are available), not an improvement; it is recorded as the next flagship investigation (see the receipt).

**Enemy-side decision (recorded; measured and split to M014d by M014c, see below):** the enemy start technologies in `force_for_date` / `enemy_force` / `ai_enemy_estimate` are still read undeclared. Decision: the declared DLC set describes the game, not one country, so the enemy should be read under the same declared set for consistency; it is deferred to M014c with a measurement because it changes enemy strength in every benchmark and acceptance opponent set, and no change is made without measuring the changed verdicts.

## M014c changed-verdict table (tank declared-start record; enemy-side measurement)

M014c re-recorded the six tank acceptance scenarios with `--declared-start` (tank No Step Back, the stage's declared DLC set; `python -m tools.approx.acceptance --declared-start --tool tank_designs --tag T --date D --out FILE`, then `--merge` with the committed record as first input) and **switched the tank entries of `acceptance_results.json` and the `acceptance-tank` workflow step to declared-start together**. All 18 tank, air and ship scenarios of the record now carry `start_declared_dlcs` in their `technologies` block (regression `test_committed_record_tank_air_ship_scenarios_all_carry_the_declared_start_set`); the land scenarios keep their own mode. Seeds, opponents and bounds are unchanged; nothing was loosened. The GER 1936.6.1 tank scenario was re-run in this task (the M014 measurement file `m014_declared_start_scenarios.json` is informational and was not merged). PLANNING_APPROXIMATION; never exactness evidence.

| Scenario | Verdict before -> after | Role changes | Technologies before -> after |
|---|---|---|---|
| tank_designs:ENG:1936.6.1 | NO_CANDIDATE -> **FAIL** | light: NO_CANDIDATE -> FAIL; medium: NO_CANDIDATE -> PASS; heavy: NO_CANDIDATE -> PASS | 14 -> 32 |
| tank_designs:ENG:1939.9.1 | FAIL -> FAIL | none (light FAIL, medium PASS, heavy PASS; recommended designs unchanged) | 19 -> 35 |
| tank_designs:GER:1936.6.1 | NO_CANDIDATE -> **FAIL** | light: NO_CANDIDATE -> FAIL; medium: NO_CANDIDATE -> PASS; heavy: NO_CANDIDATE -> PASS | 14 -> 39 |
| tank_designs:GER:1939.9.1 | FAIL -> FAIL | none (recommended designs unchanged) | 19 -> 40 |
| tank_designs:ROM:1936.6.1 | NO_CANDIDATE -> **FAIL** | light: NO_CANDIDATE -> FAIL; medium: NO_CANDIDATE -> PASS; heavy: NO_CANDIDATE -> PASS | 10 -> 16 |
| tank_designs:ROM:1939.9.1 | FAIL -> FAIL | none (recommended designs unchanged) | 15 -> 19 |

Findings. (1) Every 1936.6.1 tank scenario was NO_CANDIDATE only because the start technologies were read without the declared DLC set; under it all three produce light, medium and heavy recommendations, and the scenario verdict becomes the **light-class FAIL** (head-to-head and non-domination, as for the 1939.9.1 scenarios), so the committed record now shows **six FAIL, zero PASS** for tank design: tank recommendations are NOT READY, newly visible rather than newly broken. (2) The 1939.9.1 verdicts and recommended designs do not change although the start technology sets grew (15-19 -> 19-40). (3) super_heavy, modern and land_cruiser stay NO_CANDIDATE in every scenario (no design can be fought at these dates; no substitute is used). (4) ROM, ENG and GER 1936.6.1 recommend the same design ids (tank-40406a3c27418bce light, tank-98a1851f846fcf40 medium, tank-75606c7c0b3e6911 heavy); the cause was not investigated here.

**Enemy-side decision (measured; implementation split to task M014d).** The enemy start technologies (`enemy_force._ai_technologies`, which calls `tech_at_date.build_report` without `dlcs`) are read undeclared, so the enemy side is still understated. Measured with `tech_at_date.build_report` at 1936.6.1 and 1939.9.1 (identical at both dates), undeclared -> declared (`tank_designs.DEFAULT_DLCS`): HUN 8 -> 12, SOV 16 -> 35, FRA 14 -> 41, GER 14 -> 39, ENG 14 -> 32, ROM 10 -> 16. The declared DLC set describes the game, not one country, so the decision stands: the enemy must be read under the same set. It is **not** switched here because it changes the enemy technologies in every Milestone A benchmark (four re-runs of 221-340 s each) and the acceptance opponent sets, and no verdict may change unmeasured; M014d implements it, re-records the four benchmarks and reports every changed verdict. The tank acceptance opponents are built from the scenario's own technology set (`division_combat.reference_opponents`), so this record is not affected.


## M014d changed-verdict table (enemy start technologies under the declared DLC set)

M014d passes the declared DLC set to every enemy-side start-technology read that the flagship advisor and the Milestone A benchmark use: `division_combat.enemy_opponents(start_dlcs=)` (called by `land_force_design`, `division_designs`, `tank_designs.combat_section`, `milestone_a`), `enemy_force.build_report(start_dlcs=)` and `--declared-dlcs` (both sides, `_ai_technologies`, the enemy air/naval `technologies_at`), and `force_for_date.ai_enemy_estimate` / `ai_enemy_opponents` (from `--declared-dlcs`). With no declared set every call is unchanged (regression `test_every_enemy_side_entry_point_takes_an_optional_declared_set_defaulting_to_none` and the undeclared identity checks). The estimate infos record `enemy_start_declared_dlcs` and `enemy_start_technologies` only when declared. `pipeline_propagation.audit` gained `enemy_start_technology_dlcs`: a report whose enemy side was read with no declared set, or under a different one than the design stages, is listed as the divergence `enemy_start_technology_dlcs` with both sets and never reconciled. The `previous soft_attack` baseline in the benchmark now also reads the player's start technologies under the declared set (it previously did not; cells are unchanged).

The four Milestone A benchmarks were re-run (`python -m tools.approx.milestone_a --plan <plan> --out ... --markdown ...`, declared set No Step Back / By Blood Alone / Man the Guns, seeds 101-103, unchanged bounds) and `--rebuild-readiness` rewrote `readiness.json` (unchanged). **No verdict, mean exchange, win rate, recommended template or enemy template changed.**

| Benchmark | Milestone A | Duel / versus verdicts | Recommended | Enemy templates | Enemy start technologies read (declared; undeclared count for the same tag from M014c, NSB-only set) | Runtime (previous run) |
|---|---|---|---|---|---|---|
| ROM vs SOV, 1939.9.1 | NOT_MET (unchanged) | identical (all cells equal) | division-393a11db597c83c0 (unchanged) | division-403ea9bd8c7a5ffb, division-d2893f765f24fac5 (unchanged) | 48 (SOV undeclared 16) | 626 s (not recorded) |
| ROM vs HUN, 1939.9.1 | NOT_MET (unchanged) | identical | unchanged | unchanged | 14 (HUN undeclared 8) | 384 s (206 s) |
| GER vs FRA, 1939.9.1 | NOT_MET (unchanged) | identical | unchanged | unchanged | 50 (FRA undeclared 14 -> 41 under NSB-only) | 660 s (340 s) |
| ENG vs GER, 1939.9.3 | NOT_MET (unchanged) | identical | unchanged | unchanged | 53 (GER undeclared 14) | 700 s (260 s) |

Runtimes are wall times with two benchmarks sharing two cores, not comparable to the earlier single-process timings.

**Why nothing moved (stated, not hidden).** `milestone_a.run` builds the enemy opponents with `assume=techs`, i.e. it asserts the player's declared start technologies onto the enemy before the enemy's own read, so the enemy's technologies were already a superset of the player's and the top templates by `soft_attack_per_ic` did not change when the enemy's own read grew. That assertion is a pre-existing benchmark choice; it is **not** changed here (it makes the enemy at least as advanced as the player by construction, which is a deficiency for tag pairs where the enemy is behind and belongs to the Milestone A fix, task M008b). The 8 recorded NOT_MET duel failures stand. The enemy side of `vs_enemy`, `vs_domains` (`production_table.date_technologies`), `division_matchup`, `naval_matchup` and `land_stat_check` still reads undeclared; none is used by the Milestone A benchmark or by `force_for_date` with `--enemy` (only by the separate `--vs-enemy` search and the standalone matchup tools), and their wiring is left for a later task. PLANNING_APPROXIMATION; never exactness evidence.

## Milestone A diagnosis (`milestone_a_diagnosis.py`, M008b)

```
python -m tools.approx.milestone_a_diagnosis            # all four benchmarks; writes milestone_a_diagnosis.json
python -m tools.approx.milestone_a_diagnosis --merge milestone_a_diagnosis.json --markdown milestone_a_diagnosis.md
```

Reads the recorded duel battles of every `milestone_a_result*.json`, evaluates the recommended and baseline templates
with the certified designer, and re-fights each failing duel on the first held-out seed: as recorded (which must
reproduce the recorded cells), with six times the time limit (first terrain only), with one front line per side, and in
the ranking's own setup. PLANNING_APPROXIMATION; the probes are counterfactuals, not benchmark results. It changes no
ranking, baseline, seed, threshold or verdict, so Milestone A stays NOT_MET; the remedy is task M008c. The committed
findings are in `milestone_a_diagnosis.md`. **Limits:** one seed per probe, the same one-battle setup as the benchmark,
and no test of what a changed ranking would recommend.

## Milestone A remedy probe (`milestone_a_remedy_probe.py`, M008c)

```
python -m tools.approx.milestone_a_remedy_probe --benchmark ID ... --out PART.json
python -m tools.approx.milestone_a_remedy_probe --merge PART.json ...   # writes milestone_a_remedy_probe.json
```

Re-ranks each benchmark's infantry pool under three setups (the current equal-IC cells, one front line per side, and
the mean of both) and fights each setup's pick against the baselines in the recorded duel setup (same fielded-division
search, seeds 101-103, 20 runs, plains and forest). `previous_soft_attack` is not re-fought.

| Benchmark | Current ranking: mean exchange vs infantry_9_1 / infantry_7_2 / historical | Front-line or mixed ranking |
|---|---|---|
| ROM vs SOV | 0.511 PASS / - / 0.506 FAIL | same template, same results |
| ROM vs HUN | 0.511 PASS / - / 0.506 FAIL | same template, same results |
| GER vs FRA | 0.489 / 0.500 / 0.477, all FAIL | 5 infantry + 5 mountaineers: 0.470 / 0.483 / 0.455, all FAIL (worse) |
| ENG vs GER | 0.491 / 0.500 / 0.482, all FAIL | same template, same results |

**No remedy is supported by these measurements**, so the ranking, the result files and `readiness.json` are unchanged
and Milestone A stays NOT_MET (8 failing duels). This also retires the diagnosis's suggestion that the equal-IC
ranking setup is the lever. Whether any generated template can pass these duels is task M008d. PLANNING_APPROXIMATION;
never exactness evidence.


## Milestone A feasibility screen (`milestone_a_feasibility.py`, M008d)

```
python -m tools.approx.milestone_a_feasibility --benchmark ID ... --out PART.json
python -m tools.approx.milestone_a_feasibility --merge PART.json ...   # writes milestone_a_feasibility.json
```

Builds every infantry-line composition at combat width 20 with up to two of the advisor's support companies, screens each
against the recorded failing baselines (expected-value engine, fielded divisions approximated by equal total equipment
IC), then confirms the best two survivors per support class with the recorded production search, seeds and runs.

| Benchmark | Confirmed template that passes every duel | Closest failure |
|---|---|---|
| ENG vs GER | yes: 7 infantry + 2 artillery with support artillery (also +recon, +engineer) | - |
| GER vs FRA | none | start template: mean exchange 0.498 < 0.5 |
| ROM vs SOV / HUN | none | start template (7/2 forms: win rate below the opponent's; 10 infantry: exchange 0.465) |

For ENG the passing templates are not in the advisor's pool: its generator stopped at `division_limit` 60. So at least one
benchmark's failure comes from search truncation, not from the ranking setup. Its margin against the start template is thin
(mean exchange 0.507). **Not a remedy:** no advisor bound, ranking, result or verdict is changed, and Milestone A stays
NOT_MET. **Limits:** the screen is a heuristic (rejected templates were not fought stochastically); width other than 20,
three or more supports and non-infantry line units are NOT screened, so "none" is not a proof that none exists.


## Complete infantry candidate pool (M008e)

`division_designs.combat_pool` for the `infantry` role now adds, by direct enumeration, every line composition of the
unlocked infantry line units inside the width bounds with every support set of at most `--max-support`, whatever the
generator's `--limit` stopped at (`search_bounds.complete_compositions`; hard cap 6000 templates, printed when hit).
The combat screen then holds the two best templates (soft attack and defence per IC) of **every** line composition
instead of stopping at 200. Other roles, single-stat objectives and widths outside the bounds are unchanged. The ranking
itself is unchanged. `milestone_a_diagnosis`, `milestone_a_remedy_probe` and `milestone_a_feasibility` reports describe
the earlier recommendations, kept in `milestone_a_pre_m008e/`. PLANNING_APPROXIMATION; never exactness evidence.


Measured on the four benchmarks (same seeds 101-103, 20 runs, baselines and thresholds; enemy-estimate columns are
means over the estimate's opponents):

| Benchmark | Recommended template (divisions) | Failing duels before -> after | Milestone |
|---|---|---|---|
| ROM vs SOV | division-393a11db597c83c0 (32), unchanged | historical start -> historical start (win rate) | NOT_MET |
| ROM vs HUN | division-393a11db597c83c0 (32), unchanged | historical start -> historical start (win rate) | NOT_MET |
| GER vs FRA | division-e2c3524578ebbf62 (150), was 159fcb3cff5373d8 (162) | infantry_9_1, infantry_7_2, historical start -> historical start (0.498) | NOT_MET |
| ENG vs GER | division-e2c3524578ebbf62 (79), was 159fcb3cff5373d8 (85) | infantry_9_1, infantry_7_2, historical start -> none | **MET** |

The new ENG and GER pick is 7 infantry + 2 artillery with support artillery. The margins are thin (ENG against the
start template: mean exchange 0.507; no battle against it is won by either side within the time limit). The three-country
worked examples were regenerated (their recommended templates changed).


## Milestone A unscreened bounds (`milestone_a_bounds.py`, M008f)

```
python -m tools.approx.milestone_a_bounds --benchmark ID [--segment NAME ...] [--shard K/N] --out PART.json
python -m tools.approx.milestone_a_bounds --merge PART.json ...   # writes milestone_a_bounds.json
```

`--shard K/N` (M008j) screens the templates whose index in the unsharded list is congruent to K-1 modulo N and confirms
that shard's own best. The merge reports the segment screened only when all N shards are complete, then applies the
unsharded cap / nearest-miss rule over every shard's confirmed rows; shard-only extra confirmations are kept under
`extra_shard_confirmations`. Missing shards stay `not_run` (`segments_partial` records what exists).

The M008d screen-and-confirm method on the current records, for the bounds not screened before: three to five support
companies at width 20, and widths 10-19 and 21-30 with at most one support company. Every confirmation fights every
baseline with the recorded seeds, runs, terrains and production search; at most the 8 screen passers with the best
screen exchange are confirmed per segment. `milestone_a_bounds.json` records counts, confirmations and `not_run`.
It changes no advisor bound, verdict, result file or gate. A passing template here is evidence that the advisor's fixed
width 20 truncates its search, not a recommendation: the duel engine's treatment of many narrow divisions is
APPROXIMATED and unvalidated. PLANNING_APPROXIMATION; never exactness evidence.

Measured 2026-12-10 (Milestone A stays NOT_MET; ROM vs HUN has the same duel setup as ROM vs SOV):

| Segment | ROM vs SOV/HUN | GER vs FRA |
|---|---|---|
| 3-5 supports, width 20 | 0 screen passers; 3 nearest misses fail | 3 screen passers, all fail the start template (best 0.4995) |
| widths 10-19, 0-1 support | 29 passers; 3 of the 8 fought pass every duel | 24 passers; 8 of the 8 fought pass every duel |
| widths 21-30, 0-1 support | 8 passers; all 8 fought fail | 7 passers (merged from 2 shards, 2026-12-11, M008j); 1 of the 7 fought passes every duel (9 infantry + 1 artillery brigade at width 21 with artillery support); the other 6 fail infantry_9_1 and 4 of them also the start template |

M008j correction (2026-12-11): the committed Milestone A results now include the M018 community baselines (`community_inf_10w`,
`community_inf_15w`) but a plan's `baselines` do not, so this module's screens and confirmations never fought them. Every
recorded row's `all_baselines_fought` flag was corrected from its recorded duels (it was stale `true`), and a template that
passes the duels it fought but did not fight every duel of the committed result is no longer counted as a confirmed pass:
the "pass every duel" entries above mean every duel *fought* (four of six), and are UNRESOLVED against the community
baselines until the bounds are re-screened with them (M008k). `passing_template_confirmed` is now all False.

M008k (2026-12-11): `milestone_a_bounds.Context` now fights every duel of the committed result (the M018 community baselines
are built exactly as `milestone_a` builds them), so `failing` is `community_inf_15w` + `historical_start_template` for GER vs FRA
and ROM vs SOV, and every confirmation row carries `all_baselines_fought` true. Each segment records `screened_against` (the failing
set it was screened with); `stale_against_committed_duels` lists segments screened before the community baselines were fought.
Re-screened this run (single shard 1/1, same bounds, seeds, runs and terrains):

| Segment | ROM vs SOV/HUN | GER vs FRA |
|---|---|---|
| widths 10-19, 0-1 support | 0 passers (community_inf_15w fails every template); 3 nearest misses all fail community_inf_15w, 2 also infantry_9_1 | 5 passers; **all 5 confirmed pass all six duels** (5 infantry; 6 infantry; 7 infantry; 1 artillery brigade + 5 or 6 infantry; artillery support) |
| 3-5 supports, widths 21-30 | NOT_RUN against the community baselines (stale) | NOT_RUN against the community baselines (stale) |

So GER vs FRA has a width 10-19 template that passes every duel of the committed record, but ROM vs SOV/HUN has none in any
re-screened segment, so Milestone A stays NOT_MET. No advisor default, verdict or gate changed and the four-benchmark re-run
was NOT_RUN (the width range default was already measured not supported at M008g: it turns two passing duels into failures).

M008l (2026-12-12): re-screened against the community baselines, single/sharded runs with the same bounds, seeds, runs and terrains: ROM vs SOV (ROM vs HUN has the same duel setup) support 3-5 at width 20 (3072 templates, 0 passers; 3 nearest misses all fail `community_inf_15w`) and widths 21-30 (21894 templates in 2 shards, 0 passers; 3 nearest misses per shard all fail `community_inf_15w`, none passes every duel). With M008k, ROM vs SOV/HUN therefore has **no passing template in any of the three screened segments**. GER vs FRA support 3-5 (34944 templates) and widths 21-30 (32841) stay **NOT_RUN** (stale, listed in `stale_against_committed_duels`): at about 13 templates per second per CPU they need roughly 45 CPU-minutes, more than the run's 50-minute limit after the ROM screens.

Cross-benchmark measurement (`m008l_cross_benchmark.py`, `m008l_cross_benchmark.json`): the 5 GER vs FRA width 10-19 templates that pass every duel are fought (recorded production search, every baseline, held-out seeds, runs, terrains) as the recommendation on the other three benchmarks and compared with each benchmark's committed verdicts.

| Benchmark | Result for the 5 templates |
|---|---|
| ENG vs GER | all 5 pass every one of the six duels (committed: `community_inf_15w` fails) |
| ROM vs SOV / HUN | all 5 still fail `community_inf_15w`; 5 and 6 plain infantry also fail `infantry_9_1` (a committed PASS turns FAIL); the two with one artillery brigade (1 artillery_brigade + 5 or 6 infantry) hurt no committed pass and turn `historical_start_template` PASS; 7 infantry also fails `historical_start_template` |

So the narrower division is **not a general fix**: it removes the failing duel on GER vs FRA and ENG vs GER but not on the ROM benchmarks, where `community_inf_15w` still fails. Milestone A stays NOT_MET. No advisor default, verdict or gate changed; the width default was already measured not supported (M008g). The duel engine's treatment of narrow divisions is APPROXIMATED. PLANNING_APPROXIMATION; never exactness evidence.

## Milestone A width range (`milestone_a_width_range.py`, M008g; re-measured by M008h)

PLANNING_APPROXIMATION; `milestone_a_width_range.json`. Each benchmark re-run with infantry widths 10-20 (opt-in `infantry_width_min`; seeds, baselines and thresholds unchanged), 2026-12-11, against the M009b enemy estimate. The M008g table (former estimate) is in git history. **The advisor's default stays at width 20 and no committed verdict changes.**

| Benchmark | Pick with width range (infantry battalions plus support) | Verdicts changed against the committed record | Still failing | Verdicts that change under `workbook` targeting |
|---|---|---|---|---|
| ROM:1939.9.1:SOV | 5 infantry, width 10 | historical_start_template FAIL→PASS, infantry_9_1 PASS→FAIL | community_inf_15w, infantry_9_1 | none |
| ROM:1939.9.1:HUN | 5 infantry, width 10 | historical_start_template FAIL→PASS, infantry_9_1 PASS→FAIL | community_inf_15w, infantry_9_1 | none |
| GER:1939.9.1:FRA | 4 infantry + 1 artillery_brigade, width 11 | historical_start_template FAIL→PASS | community_inf_15w | infantry_9_1 PASS→FAIL |
| ENG:1939.9.3:GER | 4 infantry + 1 artillery_brigade, width 11 | none | community_inf_15w | infantry_9_1 PASS→FAIL |

Failing duels: 7 committed, 6 with the width range, and two passing duels start to fail, so the declared rule says **not supported**. CI runtime of a wider default was not measured (it is not adopted); local runtime was 766-1093 s per benchmark on 2 CPUs with other work running. `workbook` targeting is open question CAP-003.

## M008h: can the ranking opponents separate the top infantry templates?

PLANNING_APPROXIMATION; `m008h_opponent_measurement.json` (`python -m tools.approx.m008h_opponent_measurement`). The advisor's own ranking (current enemy estimate, committed bounds) is repeated on seed 101. Declared rule: DISCRIMINATES when the pick's lead over the runner-up exceeds the largest seed-to-seed change of either and the second seed picks the same template.

| Benchmark | Result | Lead | Largest seed change | Spread of the top 8 |
|---|---|---|---|---|
| ROM:1939.9.1:SOV | DISCRIMINATES (narrowly) | 0.0042 | 0.0012 | 0.035 |
| GER:1939.9.1:FRA | NOT_SEPARATED (seed 101 picks another template) | 0.0017 | 0.0010 | 0.035 |
| ROM:1939.9.1:HUN | DISCRIMINATES | 0.0051 | 0.0009 | 0.025 |
| ENG:1939.9.3:GER | NOT_SEPARATED (seed 101 picks another template) | 0.0017 | 0.0010 | 0.078 |

The M008g saturation (every battle won) belonged to the former estimate. **No opponent change is made**: none is supported by a measurement in hand. M012 modes were measured against reference opponents only; rival scoring against the current estimate is NOT_RUN. Milestone A stays NOT_MET. M008i below completes the benchmark and scoring measurements.

## M008i: do other ranking scores separate the picks M008h could not?

PLANNING_APPROXIMATION; `m008i_scoring_separation.json` (`python -m tools.approx.m008i_scoring_separation`). The same candidates, opponents, bounds and seeds as M008h are re-ranked under `worst-cell` and `rival` scoring with M008h's unchanged rule. Fixed in advance: a score is an adoption candidate only if it separates a NOT_SEPARATED benchmark and loses no separated one; adoption would additionally need the four-benchmark duel re-run (not done).

| Score | ROM vs SOV | ROM vs HUN | GER vs FRA | ENG vs GER | Adoption candidate |
|---|---|---|---|---|---|
| mean (default) | DISCRIMINATES | DISCRIMINATES | NOT_SEPARATED | NOT_SEPARATED | - |
| worst-cell | NOT_SEPARATED | NOT_RUN | NOT_SEPARATED | DISCRIMINATES | No (loses ROM vs SOV) |
| rival | NOT_SEPARATED (M008k) | NOT_SEPARATED (M008k) | NOT_SEPARATED | NOT_SEPARATED | No (separates nothing, and loses both ROM benchmarks that the default separates) |

**No ranking default is changed.** GER vs FRA widths 21-30 (32,841 templates, about 47 minutes single-process) did not fit the run and is NOT_RUN; the follow-up task M008j shards it. Milestone A stays NOT_MET.

## Close air support and divisional anti-air (L01f, `land_cas.py`, `cas_check.py`)

A land_lab side may carry a `cas` block: `planes` and either a typed `ground_attack` or `design` `{rank, limit}` (certified
air designer; assume the air technologies on that side), plus `mission_efficiency`, `night_fraction` and `hit_model`
(`land_lab_schema.json`). The certified air CAS kernel derives air support and damage, the campaign `cas_land` bridge copies
them onto the battle, and the other side's mean divisional `air_attack` reduces the damage. PLANNING_APPROXIMATION.

    python -m tools.approx.land_lab cas_vs_divisional_aa_1940 --format text
    python -m tools.approx.cas_check

`hit_model: no_hit_factor` removes the kernel's unverified 0.40 hit chance (2.5x more damage); see
`cas_check_result.md`. Not modelled: air superiority, interception, aircraft depletion, weather.

## Milestone A economy sensitivity (`milestone_a_economy.py`, M017)

PLANNING_APPROXIMATION; `milestone_a_economy.json` / `.md` (committed results cover the ROM, GER and ENG force sets). The production and construction forecasts are contradicted by
the frozen save evidence, so four parameters are **PROVISIONAL**: military output multiplier, efficiency cap, efficiency
growth multiplier and military-factory construction-speed multiplier. Each Milestone A force set is re-run at `low` (the
model as it is), `high` (the largest value `production_check` / `construction_check` observe: one country-date, UK 1940.3,
so a wide bracket and not a confidence interval) and `central` (midpoint), then each parameter alone at `high`.
Calibration only; no default changes.

```
python -m tools.approx.milestone_a_economy --only rom --out part_rom.json
python -m tools.approx.milestone_a_economy --merge part_rom.json part_ger.json part_eng.json --out R.json --markdown R.md
```

`production_plan.build_report(..., economy={...})` accepts the same four keys (unknown keys fail closed). The template
ranking takes no production input, so only the production split, divisions fielded and duel verdicts can change. The
versus-enemy-estimate table and the air and naval stages are not re-run.

**Result: the Milestone A duel verdicts do not all survive the range.** GER and ENG lose the pass against
`infantry_7_2` at `central` and `high`, and GER gains a pass against its historical start template; ROM changes no
verdict. Where manpower then binds, the reported split of surplus output is not a recommendation. The committed
Milestone A benchmark results are the `low` level and are unchanged.

## Air model validation (`air_validation.py`, L02e)

    python -m tools.approx.air_validation
    python -m tools.approx.air_lab --batch tools/approx/air_validation_files/r06_batch.json

The first compares the certified kernel with external claim R06 under five stated assumption sets; the second runs the base batch alone. Verdict PARTIAL: only detection 0.2 fits, and only the loss quotient between sides; no assumption set fits the figures as percentages. A model comparison, not calibration: nothing in the simulator was changed.

## Air Combat Laboratory (`air_lab.py`, L02a)

Example questions and computed reports (L02c): `docs/air_lab_examples/README.md`. **Design search (L02d):** the certified air design generator omits legal designs (`AIR_DESIGNER_GENERATOR_OMITS_LEGAL_DESIGNS`); `rank` and `air_designs` now use the complete generator in `air_generator.py` (see the designer bridge section). "Best" still means best under the named objective and reference set, within the per-airframe bound.

```
python -m tools.approx.air_lab --list-examples
python -m tools.approx.air_lab eng_vs_ger_fighters_equal_ic
python -m tools.approx.air_lab eng_two_wings_30_day_campaign --format markdown
python -m tools.approx.air_lab my_scenario.json --format json
```

A scenario (`air_lab_schema.json`) gives a date, a mission (`air_superiority` or `interception`), two sides with one or more wings, sizing (`explicit`, `equal_planes`, `equal_ic`) and an engine (`combat` or `campaign`). A wing's design is a rank or design id in the `air_designs` list for its tag, or an exact `airframe_id` + `modules` checked by the certified Air Designer v0.8. The certified Air Combat Simulator v2.7 does all the fighting. With several wings every mine wing fights every enemy wing separately; no combined result is given. The 1936 start sets of the example tags hold no airframe, so the examples state `assume_technologies`. 

**Reports, trajectories and batches (L02b).** Every report gives each engagement's outcome per side (planes remaining, combat losses, reinforcements received, IC lost, kill/loss and IC exchange) and, for a campaign, the simulator's daily trajectory; `--csv days.csv` writes it (campaign engine only). For one combat the outcome is the kernel's expected losses per combat, with remaining = planes - losses and IC lost = losses x design IC.

```
python -m tools.approx.air_lab eng_two_wings_30_day_campaign --csv days.csv
python -m tools.approx.air_lab --list-batches
python -m tools.approx.air_lab --batch eng_armament_by_mission_efficiency --format markdown
```

A batch (`air_lab_batch/1`, see `air_lab_batch.py`) takes a list of scenarios, or one base scenario with a grid of dotted keys, and an optional one-input sensitivity (`metric` one of `ic_exchange` (default), `kill_loss_ratio`, `mine_ic_lost`, `enemy_ic_lost`, `mine_losses`, `enemy_losses`, `mine_remaining`, `enemy_remaining`). One row is one engagement; engagements against different enemy wings are compared separately. Batches run serially.

## Naval Combat Laboratory (`naval_lab.py`, L03a)

Example questions and computed reports (L03c): `docs/naval_lab_examples/README.md`. Batch rows also report the final screening efficiency and positioning of side `mine`.

```
python -m tools.approx.naval_lab --list-examples
python -m tools.approx.naval_lab screened_vs_unscreened_battle_line
python -m tools.approx.naval_lab destroyers_vs_light_cruisers_equal_ic --format markdown
python -m tools.approx.naval_lab my_scenario.json --format json
```

A scenario (`naval_lab_schema.json`) gives a date, battle settings (hours, weather, night fraction, screening hit bonus), two sides with a fleet of entries, optional side settings (every certified `BattleSideSettings` field) and sizing (`explicit` or `equal_ic`). An entry's design is a rank or design id in the `ship_designs` list of a hull, or an exact `hull_id` + `modules` checked by the certified Ship Designer v0.5; several entries may share a hull. The certified Naval Combat Simulator v2.2 does all the fighting. With `equal_ic` a side's quantities are mix weights, scaled to the budget and rounded down; the IC actually fielded is printed. The 1936 start sets of the example tags hold no hull, so the examples state `assume_technologies`.

```bash
python -m tools.approx.naval_lab screened_vs_unscreened_battle_line --csv hours.csv
python -m tools.approx.naval_lab --list-batches
python -m tools.approx.naval_lab --batch eng_screen_count_by_weather --format markdown
```

Every report has an hourly timeline (HP by line, screening efficiency, positioning; text shows every 6 h, `json` and `--csv` every hour) and per-side outcomes: HP lost, full-HP ship equivalents lost, IC-equivalent strength damage and which side holds more HP at the end. The kernel has strength damage only, with no retreat and no sinking threshold, so ship equivalents are not ships sunk. A batch (`naval_lab_batch/1`, see `naval_lab_batch.py`) takes a list of scenarios, or one base scenario with a grid of dotted keys, and an optional one-input sensitivity (`metric` one of `ic_exchange` (default), `mine_ic_damage`, `enemy_ic_damage`, `mine_hp_lost_fraction`, `enemy_hp_lost_fraction`, `mine_ships_lost_equivalent`, `enemy_ships_lost_equivalent`). Options are compared as given, not at equal IC unless the scenario sizes them so.

## Industry model validation (`industry_validation.py`, L05c)

    python -m tools.approx.industry_validation
    python -m tools.approx.industry_lab tools/approx/industry_validation_files/i06_policy.json

The first compares industry_lab with external claim I07 (Germany on 1 September 1939 following the I06 build order, an observed-gameplay claim) at the low, central and high levels; the second runs the policy file alone. Verdict DISAGREES (central 60 civilian / 63 military factories and 530 rifles per day against 116 / 160 / 2200). A model comparison, not calibration: nothing in the model was changed. The report is committed as `industry_validation_files/i07_report.json`.

## Industrial Laboratory (`industry_lab.py`, L05a)

```
python -m tools.approx.industry_lab ger_switch_dates_war_1939            # bundled example
python -m tools.approx.industry_lab my_policies.json --format markdown   # adds factories by month
python -m tools.approx.industry_lab --list-examples
```

Copy a file from `tools/approx/industry_scenarios/`, edit it and run it. Keys are listed in `industry_lab_schema.json`; any other key is rejected (exit 2). Give `tag`, `war_date` (the horizon) and one or more `policies`, each with a `name`, `construction` (`["mil-only"]`, `["civ-first-until", "1937.1.1"]` or `["split", 0.5]`), `allocation` and/or `naval_allocation`, and optionally `consumer_goods`.

The report puts the policies side by side at the war date: civilian and military factories, military and naval IC produced, units by equipment, resource shortfalls, the date build slots fill, and which policy produces most IC at each parameter level. Where values differ they are given as **low / central / high** (PROVISIONAL M017 levels; `low` is the model's own value). `"ranges": false` runs only the model's own values. An example file takes about 90 s with ranges.

The two bundled GER examples compare switch dates against a 1939.9.1 and a 1942.1.1 war date. In this model `mil-only` produces the most military IC at both horizons and all three levels; the gap to a 1937.1 switch narrows with the later horizon (central level: about 18% to 8%). That is a result of this contradicted model for one country and one allocation, not a general rule. PLANNING_APPROXIMATION, never exactness evidence.

Worked example questions with committed reports (L05b): `docs/industry_lab_examples/README.md`.

## Research Laboratory (`research_lab.py`, L06a)

```
python -m tools.approx.research_lab ger_1936_slot_orders                 # bundled example schedule
python -m tools.approx.research_lab my_schedule.json --format markdown
python -m tools.approx.research_lab --list-examples
```

Copy a file from `tools/approx/research_scenarios/`, edit it and run it. Keys are listed in `research_lab_schema.json`; any other key is rejected (exit 2). Give `tag`, `start`, and either `targets` (priority order; missing prerequisites are added) or `slot_orders` (one list per slot; nothing is added). Optional: `slots`, `slot_changes` (slots can only increase), `research_speed_bonuses` (additive, optionally from a date), `history_date`.

Each technology gets a start date and these completion dates: **central** under both ahead-of-time penalty bounds (the `tech_schedule` model), and **early**, which adds the largest research-speed residual `tech_check` observed (+1.27745, one ENG 1940.3.8 snapshot) to the model speed. The latest date reported is the central upper bound; no slower speed was observed, which does not rule one out. Penalty days and the prerequisite chain are listed per technology. Each report also states the disagreement with that snapshot as a range: how many days earlier than central each date falls with the smallest and largest observed residual added (a range, not a correction). Worked example questions (two research orders, ahead-of-time cost, an extra slot, a speed bonus) are in `docs/research_lab_examples/`. PLANNING_APPROXIMATION, never exactness evidence.

**Category research bonuses (L06d).** `research_tech_bonuses` is a list of `{from, ...}` objects, each taking its numbers from exactly one source:

- `focus`: a national focus id of the tag. Its unconditional `add_tech_bonus` rewards (category or technologies, `bonus`, `ahead_reduction`, `uses`) are read from the pinned files (SOURCE_DERIVED, with file and line); conditional, random or incomplete ones are listed as skipped and never applied; a focus with nothing applicable fails closed. `from` is the date you assume the focus completes.
- `idea` / `adviser`: an idea id whose `research_bonus` categories are applied to every technology of the category from `from` (SOURCE_DERIVED, not consumed). No adviser in the pinned files has a `research_bonus`, so `adviser` fails closed (UNRESOLVED) there.
- typed in: `categories` and/or `technologies`, `bonus` and/or `ahead_reduction`, and a required `uses` (APPROXIMATED; no default).

Each use goes to the first matching technology that starts on or after `from` (the kernel's X050 rule); the report lists the uses spent, the completions that moved and by how many days against the same schedule without these bonuses, and what is not modelled. Schedules without the key give byte-identical reports. Example: `python3 -m tools.approx.research_lab ger_focus_industry_bonus`. Claim I08 (a fourth research slot left empty for 30 days saves 30 days): `python3 -m tools.approx.research_lab i08_fourth_slot_empty_30_days` against `i08_fourth_slot_filled_at_once` — the lab does not model saved research points, so it shows a 30-day cost and no saving (register verdict UNRESOLVED; the define caps saved points at 30 per slot).


## Air superiority over a CAS wing (`land_lab`, L04b)

```
python -m tools.approx.land_lab ger_fra_1940_cas_contested_air --format markdown
```

A side's `cas` block may add `air_superiority`: either `{"share": 0.6}` or `{"air_lab": "<scenario file or name>", "side": "mine", "engagement": 0}` (the share is that side's surviving aircraft / both sides' survivors in one engagement), with an optional `alternatives` list. The report adds a side-by-side table: CAS unaffected, `planes_by_share` (fewer planes fly, before the planes-per-width cap) and `effect_by_share` (CAS damage and air support scaled after the cap). Share 1 equals the plain CAS result and share 0 the battle without the wing. Both alternatives are PROVISIONAL; the rest of the report ignores air superiority; the engine's rule, including the defence penalty on the outnumbered army, is UNRESOLVED (CAP-016). `land_lab --batch` and `combined_arms_lab` do not read the new table.

## Combined Arms Laboratory (`combined_arms_lab.py`, L04a)

```
python -m tools.approx.combined_arms_lab ger_fra_1940_1500ic
python -m tools.approx.combined_arms_lab my_comparison.json --format markdown
python -m tools.approx.combined_arms_lab --list-examples
```

For an attacker/defender `land_lab` scenario and an extra equipment-IC budget `budget_ic`, compares what that budget buys: more attacking divisions (unit IC from the certified Land Designer), a CAS wing (planes = floor(budget / unit IC of the certified air designer's CAS design)), and the defender's divisional anti-air company (as many divisions as the budget pays the company's IC delta for), each under both CAS hit models. Every row is an unmodified `land_lab` run; spent IC, outcome class, hours, both sides' manpower and replacement IC are reported. Anti-air only counters CAS, so read its value from the "CAS wing vs defender anti-air" rows against the "CAS wing" rows. Copy `tools/approx/combined_arms_comparisons/ger_fra_1940_1500ic.json` and its base scenario to change the budget, group or wing. PLANNING_APPROXIMATION; the CAS hit chance, air superiority, aircraft losses and model validation stay UNRESOLVED; the L04 laboratory readiness record is in `readiness.json`.

## Ship ranking inside a fleet (`ship_rank.py`, O04a)

```
python -m tools.approx.ship_rank eng_cl_screen_vs_ger_1939
python -m tools.approx.ship_rank eng_cl_screen_vs_ger_1939 --emit-scenarios out/
python -m tools.approx.naval_lab out/ship_rank_light_cruiser_ENG_vs_GER_1939_9_1_rank1.json
python -m tools.approx.ship_rank my_request.json --format markdown
```

A request (`ship_rank_schema.json`) names the hull to optimise, the fixed other ships of your fleet, the enemy fleet, battle settings and an IC `budget` for the candidate ships. Each candidate (screened from the `ship_designs` Pareto list; the `ship_designs` default top is always reported and that tool's ranking is unchanged) buys whole ships within the budget and the whole fleet fights in `naval_lab`. Output: the Pareto set over IC-equivalent damage dealt, damage taken (replacement IC) and HP lost, and one `naval_lab` scenario per ranked design. Example report: `docs/ship_rank_examples/`.

## Ship Optimizer 2: fleet-context verdicts against a baseline (`ship_verdict.py`, O04b)

```
python -m tools.approx.ship_verdict eng_dd_night_action_1939 --format markdown
python -m tools.approx.ship_verdict eng_dd_night_action_1939 --out verdict_out/
python -m tools.approx.naval_lab verdict_out/recommended__primary.json
python -m tools.approx.ship_verdict --list-examples
```

A verdict file (`ship_verdict/1`; four examples in `tools/approx/ship_verdict_files/`: ENG and GER, each as light cruisers screening a battle line and as destroyers in a night action, 1939.9.1) holds an inline `ship_rank_request/1`, the `baseline` (`best_static_stat`: the `ship_designs` default top; `start_date_design` fails closed because history files give no modules) and 1-4 named `sensitivity` cases (battle-setting overrides and enemy ship counts). The report gives the recommendation (first ranked design), whether it is the baseline, the verdict BEATS/LOSES/TIES/MIXED on IC exchange over the primary and every case with the min-max spread, the hulls not searched (heavy cruiser, battleship, carrier, submarine: outside combat acceptance) and the limitations. `--out` writes the `naval_lab` scenarios of both designs in every case. Reports: `docs/ship_verdict_examples/`. PLANNING_APPROXIMATION; never exactness evidence.

## Army composition (`army_composition.py`, F01a)

```
python -m tools.approx.army_composition rom_vs_hun_1939
python -m tools.approx.army_composition rom_vs_hun_1939 --emit-scenarios out/
python -m tools.approx.land_lab out/16_assault_4_2__assault.json
python -m tools.approx.army_composition my_request.json --format markdown
```

A request (`army_composition_schema.json`) names 2 to 4 role templates, an equipment IC and manpower budget, a frontage (minimum divisions and/or summed combat width) and two `land_lab` scenarios, one where the enemy attacks (`holding`) and one where you attack (`assault`). Every mix on the count step that fits is fought in both as mixed division groups. Output: the Pareto set over holding outcome, assault outcome and replacement IC, and the two `land_lab` scenarios of each Pareto mix. Example report: `docs/army_composition_examples/`.

## Land model validation (`land_validation.py`, L01h)

    python -m tools.approx.land_validation
    python -m tools.approx.land_lab tools/approx/land_validation_files/t04_spaa_vs_infantry.json

The first runs ten claim checks (C01, C02, T04, A01, A02, A05, A07 measured; A03, A04, A06 cited, not re-derived) and prints the claimed and measured value of each probe with a verdict. The second runs the T04 scenario (a generated medium SP anti-air template defending against infantry) as an ordinary land_lab scenario. Verdicts: C01, A01, A05, A07 and T04 (one pairing) AGREE; C02 is PARTIAL; A02 is NOT_ISOLATED. A model comparison, not calibration: nothing in the simulator or defines was changed.
