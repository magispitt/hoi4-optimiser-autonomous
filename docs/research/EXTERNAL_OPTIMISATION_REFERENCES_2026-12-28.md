# External optimisation references — 2026-12-28

Research backlog only, reviewed 2026-12-28. Follows the external-source and validation rules in ROADMAP.md and the December 11/15 owner directives. These sources supply testable hypotheses and alternative baselines, not certified mechanics. Do not change frozen v0.89, exactness claims, evidence permissions, or current task ordering for this note. Pin source version/checksum, DLC, assumptions and source URL for any subsequent comparison; keep newer versions separate from 1.19.2.

## Recommended priorities

1. **L05 / O05 / O06 / S04 — industry horizons and production bottlenecks.** Highest immediate reuse value. Existing industrial and production evaluators already answer part of the question; compare rather than create duplicate calculators.
2. **L01 / O01 / F01 / S03 — terrain and division metrics.** Use external width/terrain curves as screening features and independent comparisons, not as a replacement for actual combat evaluation.
3. **L07 / O09 / L03 / O04 — resource and logistics sensitivities.** Lower priority until the relevant laboratories can validate the assumptions.

## Source register and scoped tests

### Industrial comparisons (external mathematical model)
- https://www.reddit.com/r/hoi4/comments/1v3lc1j/ and https://github.com/boraboyacioglu-itu/hoi4_industry/ (July 2026; exact patch not established). The author reports dispersed ahead by 3.4% in a particular model with annual production-line changes (30%), bombing after four years (10%), and additional factories; contrasts with a prior concentrated advantage of 11.8% under different assumptions. Neither is universal.
- Test: reproduce both assumptions where specified, using the existing Industrial Laboratory. Sweep dated construction, factory additions, model switches, bombing explicitly where modeled, and multiple war deadlines. Report cumulative output, date of crossover, and actual fieldable force under identical resources, not merely final efficiency. Where source or engine behavior differs, classify the discrepancy and preserve it. Do not fit certified mechanics to the community output.

### Terrain and frontage (game-file-derived data plus external scoring model)
- https://steamcommunity.com/sharedfiles/filedetails/?id=3766564371 (July 2026, stated v1.19 Operation Postern). Combines terrain modifiers and width penalties into a decision index; logistics index normalizes different terrain penalties. The author's index is not a calibrated combat outcome.
- Test: compare width fitting, terrain modifiers, number of engaged divisions, overfill penalties and attrition/supply inputs with pinned game data. Reproduce curves under declared assumptions, then use land_lab to compare legal role templates at equal IC/manpower with terrain and opponent varied. Report outcomes, cost and time-limit draws. A high index alone cannot certify an optimum. Consider the terrain index as a screening feature only if it adds demonstrated predictive value.

### Player mathematics spreadsheet (community hypotheses)
- https://www.reddit.com/r/hoi4/comments/1w820z2/ and linked spreadsheet (2026; precise patch not specified). Discusses organisation/HP, supply-state tradeoffs and equipment/ship resource costs.
- Test: select mathematical claims independently from recommendations, verify their definitions and version applicability, and compare against existing lab outputs. Use discrepant claims as V01 experiment candidates only when information gain justifies them. Do not request gameplay captures under current policy.

### Factory allocation design (external algorithm/design analysis)
- https://github.com/dan-oglesby/hoi4-factory-optimizer/blob/master/docs/DESIGN.md (2026-07 refinement) and https://github.com/dan-oglesby/hoi4-factory-optimizer/blob/master/docs/INGAME_BUTTON.md (1.19.2 shipped scripting documentation). Proposes balancing production across required equipment categories, stockpiles and scarce resources to maximize the rate of complete formations, rather than equipment totals. Notes limits of scripted reassignment and a restricted finite-production-line approach.
- Test: compare existing O06 allocation to a small independently solved bottleneck/linear-programming baseline, including stockpiles, production efficiency, resources, legal production and the intended completion date. Verify against brute-force on small instances; use integer/temporal constraints where needed. Retain roadmap's combat-effective fieldable force objective and version/provenance boundaries. This is a comparison, not authorization to modify the game or publish/install a mod.

### Vezachs (updated community guide)
- https://steamcommunity.com/sharedfiles/filedetails/?id=2714213712 with https://github.com/Vezachs/hoi4-combat-guide (guide updated 15 June 2026, older material may reflect earlier patches). Includes width, cost and alternative template comparisons.
- Test: select a few strong comparator builds by role, legal tech/DLC and patch. Compare using the same lab and equal budgets; do not import universal recommendations or mixed-version assumptions.

## Acceptance / stopping rule

No new model family solely for these references. Catalogue claim version, source class, constraints, observed agreement/discrepancy, and what decision changes. Prefer the first two bounded comparisons; if they reveal no concrete deficiency or changed recommendation, retain the comparison and move on. Existing version migration and prediction-first validation rules govern. No gameplay capture, certification, policy change or broad new task queue authorized by this research note.
