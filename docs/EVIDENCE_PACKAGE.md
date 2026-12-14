# Evidence package: one gameplay session for the HOI4 optimizer

Generated from `CAPTURE_BACKLOG.json` (task E001, 2026-12-12). Nothing here blocks development and nothing is
urgent; it is for one session when you choose to run one. Every time is an ESTIMATE, not a measurement.

## Before you start

- Game version 1.19.2. Note the enabled DLC list and any mods (none preferred).
- Do not overwrite existing saves. Save under a new name; a text-format save is easier to read than a binary one.
- Send screenshots with the whole tooltip visible, named with the entry id (for example `CAP-005_line3.png`).
- Partial results are useful. Stop after any entry.

## Ranking (information gain and importance per unit of your effort)

| Rank | Entry | Question | Your effort |
|---|---|---|---|
| 1 | CAP-005 | Military and naval production output, efficiency cap and efficiency growth. | LOW (ESTIMATE 10 minutes, same loaded save as CAP-004). |
| 2 | CAP-004 | Construction speed per building line: which modifiers apply and how they stack. | LOW (ESTIMATE 5 minutes, screenshots from one loaded save). |
| 3 | CAP-001 | Division template and tank design statistics as computed by the game (aggregation across battalions, support companies and modules). | LOW (ESTIMATE 15-20 minutes, screenshots only). |
| 4 | CAP-002 | Research speed and elapsed research time. | LOW (ESTIMATE 10-15 minutes, screenshots only). |
| 5 | CAP-009 | Country start state at 1936.1.1 (factories, dockyards, states, technologies, laws, domestic resources). | LOW (ESTIMATE 5 minutes). |
| 6 | CAP-010 | Air and ship designer arithmetic: excess-thrust agility, hull IC composition, submarine reliability. | LOW (ESTIMATE 10 minutes, screenshots only). |
| 7 | CAP-006 | Daily political power gain and the tick on which it is applied. | LOW (ESTIMATE 5 minutes). |
| 8 | CAP-012 | Whole land-battle outcome: duration and losses of a simple duel. | MEDIUM-HIGH (ESTIMATE 45 minutes; share the setup with CAP-003 and CAP-011). |
| 9 | CAP-003 | How a force of many narrow infantry divisions fights an equal-industry force of wider ones: target selection, reinforcement from reserves and stacking. | HIGH (ESTIMATE 1-2 hours: controlled two-sided battle with console setup, attacking and defending). |
| 10 | CAP-011 | Close air support damage to divisions. | HIGH (ESTIMATE 1 hour, console setup). |
| 11 | CAP-007 | Usable factory capacity (subject transfers, trade, consumer goods) and what happens to existing lines when capacity changes. | MEDIUM (ESTIMATE 20 minutes). |
| 12 | CAP-013 | Which division templates and counts the AI actually fields by a war date. | MEDIUM (ESTIMATE 20 minutes plus the time to play or observe to 1939). |
| 13 | CAP-008 | Meaning of the save's DLC bitset (bit order). | LOW for the list (ESTIMATE 2 minutes); MEDIUM for decoding (ESTIMATE 5 minutes per DLC). |
| 14 | CAP-014 | Which difficulty static modifier the player country receives (added later, not re-ranked). | LOW (ESTIMATE 3 minutes, same loaded save as CAP-005). |

If you only have 15 minutes: load the accepted save and do CAP-005 and CAP-004.

## Session A. Load the accepted save and take screenshots

ESTIMATE 35 minutes; CAP-007 is the longest part and can be skipped.

### CAP-005 (rank 1): Military and naval production output, efficiency cap and efficiency growth.

- **Do:** Load the accepted ENG save 'UK midnight tick.hoi4' (1940.3.8, game 1.19.2; identity in working/v090/preturn_modifier_state/) and hover several production lines (military and naval), including one at 100% efficiency.
- **Collect:** Per line: output, efficiency, efficiency cap and growth tooltips with full breakdowns; assigned MIO with its unlocked traits and selected policy; factories assigned.
- **Settles:** advisor, MIO, leader trait, dynamic, state or conditional modifiers explain the residuals / modifiers stack differently from the model / per-equipment MIO effects raise some lines only
- **Why:** Equipment totals by date, the core of force planning, inherit these residuals. Gain: HIGH: bears on both the approximation forecasts and the open v0.90 factory-efficiency cap/gain provenance (V090-MODIFIER-PROVENANCE, V090-SOURCE-CONTRACT-V2-SEMANTICS). A screenshot does not by itself make any value exact.

### CAP-004 (rank 2): Construction speed per building line: which modifiers apply and how they stack.

- **Do:** Load the accepted ENG save 'UK midnight tick.hoi4' (1940.3.8, game 1.19.2; identity in working/v090/preturn_modifier_state/) and hover each construction queue line and the state's infrastructure.
- **Collect:** Construction speed tooltip with the complete modifier breakdown for an arms factory line and a coastal bunker line; factories on each line; state infrastructure level.
- **Settles:** unresolved modifier sources (advisors, leader traits, state or dynamic modifiers) account for the residual / modifiers stack differently from the multiplicative and additive candidates / the infrastructure effect curve differs
- **Why:** Construction forecasts and every plan built on them are currently contradicted. Gain: HIGH: a tooltip breakdown would name the missing sources directly.

### CAP-007 (rank 11): Usable factory capacity (subject transfers, trade, consumer goods) and what happens to existing lines when capacity changes.

- **Do:** Load the accepted ENG save 'UK midnight tick.hoi4' (1940.3.8, game 1.19.2; identity in working/v090/preturn_modifier_state/), screenshot the factory breakdown, then advance until a capacity change (or cancel a trade) and screenshot the production and construction queues before and after.
- **Collect:** Factory count tooltips per source, subject list with autonomy levels, line assignments before and after the change, saves at both points.
- **Settles:** subject autonomy factors apply as catalogued with simple rounding / conditions or aggregation and rounding differ / UNKNOWN: how existing lines are reassigned when capacity drops
- **Why:** Industry available to construction and production plans. Gain: MEDIUM: needed for exact capacity; affects approximations mainly for countries with subjects.

### CAP-014 (rank 14): Which difficulty static modifier the player country receives.

- **Do:** On the loaded accepted save, open the production efficiency cap tooltip; optionally repeat in a new game at another difficulty level.
- **Collect:** Screenshots of the full tooltip with the selected difficulty level noted.
- **Settles:** the matching diff_<level>_player container is applied to the player only / a different mapping
- **Why:** Would show whether 4 unresolved contributor sites are inactive (A034). Gain: LOW.

## Session B. Designer and screen readouts in any 1.19.2 game

ESTIMATE 45 minutes.

### CAP-001 (rank 3): Division template and tank design statistics as computed by the game (aggregation across battalions, support companies and modules).

- **Do:** In a 1.19.2 game, open 3-5 division templates (including one armoured and one with support companies) and the tank designs they use.
- **Collect:** Screenshot of every division stat panel and tank designer panel, with tag, date, technologies, doctrine, spirits and equipment variants visible.
- **Settles:** the reconstructed Land Designer's aggregation matches the game / one or more aggregation rules (org, HP, armor, piercing, width, supply, reliability) differ
- **Why:** Lets the Land-designer-derived tools be judged against the game; underlies land_lab and the division and tank optimizers. Gain: HIGH: the only direct reference for the statistics every land result is computed from.

### CAP-002 (rank 4): Research speed and elapsed research time.

- **Do:** In a running game, open the research screen: hover every occupied slot, and note the slot count and known research bonuses. Repeat on a later date.
- **Collect:** Per project: start date or elapsed days, days remaining, the research speed tooltip with its full breakdown; slot count; which completed technologies were researched rather than granted.
- **Settles:** observed points_factor includes modifiers or bonuses the model does not resolve / research dates or slot counts differ from what the model assumes / the speed formula itself differs
- **Why:** Research dates drive equipment availability and therefore dated force and production plans. Gain: HIGH: explains a large, persistent gap in every research date forecast.

### CAP-010 (rank 6): Air and ship designer arithmetic: excess-thrust agility, hull IC composition, submarine reliability.

- **Do:** Open the plane designer for one small fighter with two engine choices and the ship designer for the 1936 destroyer and submarine.
- **Collect:** Full designer stat panels for each design with the modules visible.
- **Settles:** agility gains THRUST_WEIGHT_AGILITY_FACTOR per excess thrust before or after multipliers, or not as modelled / ship IC applies percentage factors to hull plus modules, or to the hull only / submarine hull reliability is 0.70 as in the game file, or the designer's 0.0
- **Why:** Air and naval design comparisons and their IC costs. Gain: MEDIUM-HIGH: resolves three named contradictions.

### CAP-006 (rank 7): Daily political power gain and the tick on which it is applied.

- **Do:** In any 1.19.2 game, note political power, hover it, advance one day without spending; repeat for seven days.
- **Collect:** Political power value on each day and the gain tooltip with its breakdown.
- **Settles:** gain is applied daily at the modelled rate and spending in the observed interval hid part of it / the gain has a modifier or divisor the model omits / the tick period differs from daily
- **Why:** Dates of law and advisor changes, which feed industry plans. Gain: MEDIUM-HIGH: settles both rate and tick period for one contradicted tool.

## Session C. New games and saves

ESTIMATE 30 minutes plus time to reach 1939 for CAP-013; CAP-008 is just the DLC list unless you want to decode it.

### CAP-009 (rank 5): Country start state at 1936.1.1 (factories, dockyards, states, technologies, laws, domestic resources).

- **Do:** Start a new 1936.1.1 game for one or two tags (for example ENG and ROM), save immediately as a readable save, and note the DLC list.
- **Collect:** The save file(s) and a screenshot of the domestic resource totals on the trade or resources view.
- **Settles:** the source-file readers reproduce the start state / history effects, scripted or DLC blocks change it in ways the readers do not apply
- **Why:** Every country-general forecast starts from these values. Gain: HIGH: first real reference for the inputs of every dated plan.

### CAP-008 (rank 13): Meaning of the save's DLC bitset (bit order).

- **Do:** List the DLCs enabled for the accepted save; then start a new game, save, disable exactly one DLC, start and save again (repeat for a few DLCs).
- **Collect:** The list of enabled DLCs for each save and the saves themselves.
- **Settles:** a fixed bit order that differing DLC sets would reveal / UNKNOWN: the value encodes something other than one bit per DLC
- **Why:** Exactness of DLC-gated contributors; approximation tools already accept a declared DLC list. Gain: LOW-MEDIUM: the DLC list alone confirms which DLC gates apply to the accepted snapshot; full decoding needs one save per DLC.

### CAP-013 (rank 12): Which division templates and counts the AI actually fields by a war date.

- **Do:** In an observer or normal game, save near 1939.9 and open (or tag to) SOV, HUN, GER and FRA to view their armies.
- **Collect:** The save, plus screenshots of each inspected army's templates and division counts.
- **Settles:** AI keeps its start order-of-battle templates / AI converts to other templates that the enemy estimate should use
- **Why:** Realism of the enemy the advisor is tested against. Gain: MEDIUM: one game is one sample of AI behaviour, not a rule.

## Session D. Controlled battles (console setup)

ESTIMATE 2-3 hours; optional, do last.

### CAP-012 (rank 8): Whole land-battle outcome: duration and losses of a simple duel.

- **Do:** Fight one fixed duel (two identical-technology infantry templates, plains, no air, no commanders), repeated 3 times from the same save.
- **Collect:** Start and end screens with timestamps, manpower and equipment losses, organization and strength periodically, the save before the battle.
- **Settles:** the simulator's expected duration and losses match the game within stochastic spread / damage, targeting or recovery handling differs materially
- **Why:** Turns the Land Combat Laboratory's numbers from unchecked into checked for the simplest case. Gain: HIGH: the only end-to-end check of the combat laboratory.

### CAP-003 (rank 9): How a force of many narrow infantry divisions fights an equal-industry force of wider ones: target selection, reinforcement from reserves and stacking.

- **Do:** Fight 12-width against 20-width infantry of equal equipment IC on one flat province border with no air, planning or generals' traits, attacking and defending.
- **Collect:** Combat screens (engaged divisions, reserves, reinforcements) every few hours and manpower and equipment losses of both sides at the end; the four saves before and after.
- **Settles:** width-limited target selection (the simulator's 'width' option, used by every verdict) / targets not limited by width (the simulator's 'workbook' option)
- **Why:** Milestone A verdicts and any future width-range search of force_for_date. Gain: HIGH for infantry verdicts: Decides whether the advisor's narrow-versus-wide infantry verdicts are artefacts of target selection.

### CAP-011 (rank 10): Close air support damage to divisions.

- **Do:** One static land battle with a known number of CAS of a known design and no enemy air or AA; fight the same battle without CAS.
- **Collect:** Battle and air-region screens showing CAS sorties and damage, organization and strength of the defender every few hours, both saves.
- **Settles:** the archived CAS model is correct / a StratemGames worked example, which differs by x2.5 (an extra 40% hit factor), is correct
- **Why:** Value of CAS against land investment. Gain: HIGH for combined-arms questions; L01f may settle part of it from sources first.
