
# v0.59 early force-demand production note

The first rolling-country production choice is now valued against an exact equipment package rather than raw IC alone. The bounded proof uses the frozen reference infantry division equipment bill (12 Artillery Equipment I, 910 Infantry Equipment I, 30 Support Equipment I per division) and a declared 24-division target. With 14 starting represented MILs allocated by the existing per-force equipment-IC Hamilton rule, Infantry Equipment I is the July bottleneck; the newly completed MIL is therefore recommended for Infantry Equipment I through the 1936-08-15 proof horizon. This is equipment-only fieldability, not manpower/training/combat valuation and not a universal UK division/production prescription.


# v0.47 depth-four force diagnostic note

The v0.47 scaling acceptance terminalizes six action-history-selected depth-four representatives under the fixed Extra-Research-Slot / Free-Trade / Machine-Tools outer state. Four MILs with balanced production reach 24 final MILs and about 1,105 fighters / 479 CAS / 1,526 Improved-Light tank equipment / 69.84 new Early Destroyers / 31 new infantry by 3 Sep 1939 in the frozen diagnostic. Switching the same four-MIL path to air-priority raises fighters to about 1,420 but lowers tank output; land-priority materially reduces shortage exposure. These are diagnostic tradeoffs inside the fixed v0.47 policy, not a new universal UK force recommendation.

Fingerprint: `depth4shard-c9133a37bff8e0a3386e`.

---

# v0.43 rolling war-entry force result

The v0.43 acceptance removes the fixed post-1936 construction queue from the Construction-vs-Machine-Tools comparison. With identical production allocation and six same-infrastructure legal sites, Construction II/III reaches 36 total MILs versus 35 under Machine Tools, while Machine Tools reaches ~1257.078 fighters / 386.091 CAS / 974.867 Improved-Light tanks / 31 new infantry versus ~1080.051 / 330.389 / 806.862 / 28. Both are nondominated because the Construction path has one more factory while Machine Tools has more realized equipment/fielded infantry. No armoured division deploys under the declared training priority despite the larger tank stockpile.

Fingerprint: `eventdpwarentry-01f11e6bc8e243395114`.

---

# v0.42 event-driven war-entry force note

The campaign policy now changes realized force/equipment composition at **3 September 1939**, not only research dates. Under the frozen bounded continuation:

- Extra Research Slot first + Construction II/III: **1097.226 fighters / 335.793 CAS / 596.410 Improved-Light tank equipment / 61.204 new Early Destroyers / 28 new infantry divisions**;
- Royal Ordnance first + Construction II/III: **1114.835 / 340.486 / 563.707 / 61.204 / 29 infantry**;
- Extra Research Slot first + Improved/Advanced Machine Tools: **1279.829 / 393.250 / 720.336 / 71.069 / 31 infantry**.

All three end at 40 CIV / 24 MIL / 19 dockyards because the declared fixed tail construction queue completes in every case. No new armoured division deploys despite substantial tank stockpiles; this is a training/equipment-priority result in the current Force-Ledger programme and must not be read as an anti-armour conclusion.

`slot_first__machine_tools` is the sole strict Pareto survivor only within this bounded policy and fixed-tail universe. Faster construction's value after the last queued building is not represented, so v0.42 does not establish a universal research order.

Fingerprint: `eventwarentryaccept-0c1a80ae4577ed0c4271`.

---

# v0.41 event-driven force chronology note

Political, research and capital events now interrupt the same force-production chronology instead of being evaluated as a strategic prefix followed by a continuation. In the frozen UK barrier, Free Trade on 20 May advances Improved Light to 26 July, and the production programme switches to the armour-capable allocation on 27 July, producing **32.9099247** tank equipment by 1 Nov. Two MIL completions occur on 7 Mar and 13 May around the focus sequence, demonstrating that construction and strategic events genuinely interleave.

Fingerprint: `eventcampaignaccept-17933df5e74e41711164`.

---

# v0.40 joint strategic/research/capital force note

The force-production stack is unchanged; v0.40 reconnects it to political timing. In the frozen UK matrix, Free Trade on 20 May 1936 accelerates Improved Light Tank Chassis to **26 July** (versus **1 August** under Export Focus) and yields more fighter/CAS output by 1 January 1937, but at the cost of **52.21 resource-shortage unit-days**. Delaying Free Trade until 7 October leaves the chassis completion at 1 August and reduces the measured shortage exposure to **20.01**. The independent capital counterfactual under Export Focus shows one extra MIL completed on **7 March** versus one extra CIV on **9 April**.

The selected Free-Trade-after-Shadow MIL continuation is also carried to 3 September 1939: about **686.457 fighters / 229.217 CAS / 4 new infantry divisions**, zero new Improved-Light division under only the declared three armour MILs, and 276.46 cumulative shortage-unit-days. This is a timing/continuation diagnostic, not a final UK production recommendation.

Fingerprint: `stratcapitalaccept-df4c65d7c1f88e06b185`. Next: source-generate research choices and permit capital/research state to feed back into later strategic decisions in one event-driven tree.

---

# v0.39 streamed-site cached war-entry force note

The force-production model is unchanged; v0.39 changes how many exact capital histories can reach it. Six British infrastructure-4 coastal construction states and four completed build decisions now represent **103,194 legal histories -> 31,290 exact states** inside the routine barrier. Six diagnostic states resumed to 3 September 1939 retain the established balanced-continuation outputs: about **604.289 fighters, 201.780 CAS and 3 new infantry divisions**; the four-MIL capital path fields **1 Improved-Light division**, and the dockyard-heavy paths reach the declared ship-line cap sooner.

Because the fixed naval continuation requests only 20 dockyards, final capital above that demand is preserved as future dockyard capacity rather than converted into fictitious extra ship output. Thus a 23-dockyard four-DY state and some lower-dockyard mixed states can share approximately 48.030 new destroyers when both already saturate the declared lines.

Fingerprint: `streamsiteaccept-af2abb70a74fce830698`. Next: reconnect later strategic/research choices so capital construction and production/research timing co-evolve through war entry.

---

# v0.38 widened cached-capital force note

The force-production result is unchanged under national-edge memoization: the frozen v0.37 depth-four diagnostics reproduce exactly through 3 September 1939. The widened four-state depth-three barrier likewise reaches war entry from compact resumable force state: three MILs are sufficient for one complete Improved-Light deployment under the fixed balanced programme, while three dockyards maximize the selected destroyer diagnostic (>48 new Early Destroyers). The release is evidence about exact search scaling, not a revised universal UK force recommendation.

Fingerprint: `wideedgeaccept-d5ad4f8ec4d69569bd36`.

---

# v0.37 resumable Force Ledger chronology

`ContinuousForceLedger` v0.3 exposes exact `initialize -> advance -> result` continuation semantics. Split execution is frozen to equal one-shot execution across arbitrary dates, including weekly manpower phase, policy changes, replacement demand, equipment flows and partially trained units. The rolling capital cache now stores this exact force continuation at construction-completion boundaries and no longer stores the dated production-history prefix when force continuation is enabled.

The frozen v0.37 UK acceptance carries **zero production-history rows** across 591 compressed frontier nodes and reproduces all six v0.36 war-entry diagnostic compositions exactly (max absolute declared-metric delta 0.0). Fingerprint: `resumableforcecacheaccept-8bc8b1f4735307b819e1`. Four-MIL still fields one Improved-Light division by 3 September 1939.

Next: use the resumable force state to widen/deepen the exact cached UK search and reconnect later strategic/research state.

---

# v0.36 cached war-entry force chronology note

Future-state compression is now force-chronology safe. The cache does not treat equal current equipment stockpiles as equal force states: until Force Ledger gains its own continuation API, the exact dated production-flow digest remains part of the merge key. In the frozen two-state v0.36 diagnostic, the four-MIL capital path finally has enough time to field **one complete Improved-Light division by 3 September 1939**, while four CIVs preserve future capital and four dockyards maximize the declared destroyer output.

Fingerprint: `futurecacheaccept-b0fc0d85eb06108a3c9c`. Next: resumable Force Ledger state so deployment/training chronology can be cached compactly rather than via the full production-history digest.

---

# Campaign Force-Package Valuation — v0.14

## Exact dated quantity chain

`Designer candidate -> candidate-specific Macro strategy -> daily equipment production -> stockpile/training assignment -> manpower mobilisation -> deployment date -> specialist combat`.

The v0.14 bridge consumes Macro daily history directly. No linear interpolation remains in the authoritative UK war-entry acceptance.

## Exact-daily correction

Across the retained 24 UK portfolios, exact daily production delays every deployment timeline relative to v0.13's linearized approximation and reduces four air-heavy cases from 7 to 6 divisions by war entry. Fingerprint: `dailyforce-c6e0208b7af741a84493`.

## First armour package

The source-legal bounded armour branch uses Basic Light Tank technology available in the fixed late-1938 state and a 4 light-armour / 6 motorized template. January-1939 production fields only one armoured division by 3 September while the comparison infantry package fields 6–8. This is evidence about **late commitment under this research/production horizon**, not a universal verdict on armour.

The next force-package search must allow earlier tank research/design/production and compare that opportunity cost against infantry, fighters and naval investment. Operational fuel, supply and replacement demand must then be coupled to the theatre layer.


## v0.15 prewar armour programme boundary

The armour decision is now evaluated as a dated programme rather than a January-1939 force swap. Research completion determines when the candidate chassis is legal; the exact Designer profile is materialized into Macro production lines from that date; Macro daily equipment flow feeds the continuous training ledger. Armour programmes explicitly cap parallel infantry expansion so the training/manpower state represents a force-structure substitution rather than an unlimited infantry queue starving later armour.

Heterogeneous package combat uses Land Combat v2.9 stochastic Monte Carlo with common seeds. Pareto-facing combat metrics are quantized to 0.001; raw Monte Carlo means remain in the acceptance JSON.


## v0.27 fixed-budget cross-domain procurement frontier

`fixed_budget.py` adds a generic allocation layer above source-owned unit IC and
specialist combat.  It owns only share-grid enumeration, whole-unit floor
materialization, robust worst-case aggregation and Pareto dominance.  It does
not calculate production or combat.

The frozen UK acceptance allocates 10,000 procurement IC in 25% quanta among
fighters, Basic CAS, the source-generated 18-width infantry division and the
established Basic-Light armour division.  Thirty-five complete mixes are tested
across 12 air/CAS uncertainty variants.

The capability-only frontier retains 16 packages.  Under the declared balanced
ground+CAS-pressure+fighter thresholds, two packages survive: 215 fighters + 8
infantry, and 215 fighters + 4 infantry + 1 Basic-Light armour.  No nonzero-CAS
package meets all three thresholds at this budget.  This is evidence about the
declared 10,000-IC envelope, not a universal anti-CAS conclusion.

Next: replace the static procurement cap with dated Macro v0.5 production lines,
resource/trade constraints, production efficiency, research timing and exact
force-ledger deployment dates.



## v0.28 dated Macro-integrated programme valuation

The static v0.27 10,000-IC package frontier is now complemented by a dated production search. `MacroIntegratedProductionSearchEngine` consumes complete Macro v0.5 daily history and the existing continuous force ledger before specialist valuation. The first UK acceptance freezes the validated 1936–1938 prefix and searches six 20-MIL allocations for 1 January–3 September 1939.

The key finding is a timing constraint: allocations of 5 or 10 MILs to the established Basic-Light programme deploy **zero** armoured divisions inside this late window, while infantry/fighter-only alternatives deploy 3–9 infantry divisions and produce 174–469 new fighters. The 15-fighter/5-infantry case reaches the highest fighter count but incurs substantial resource-shortage exposure. This is exactly the production chronology that v0.27's static IC budget omitted.

Fingerprint: `datedprod-641bc75c309d3d5c4f3c`. The next step is to move the search start back to 1936 and make research unlock date and line-start timing endogenous, which is necessary before drawing conclusions about armour as a prewar programme.

## v0.29 1936-start joint research + production search

`ResearchIntegratedProductionSearchEngine` closes the v0.28 explicit-unlock boundary. A production design can now be bound to a Research Timeline capability; its legal production date is derived from the actual completion date rather than supplied independently by the caller. The existing v0.28 Macro→Force Ledger path then evaluates real daily production and deployment.

The frozen 14-program UK acceptance finds Improved Light Tank Chassis on 1936-08-01 (production 1936-08-02) versus Basic Medium Tank Chassis on 1938-06-25 (production 1938-06-26). Under the tested 6-fighter/4-infantry/4-armour push envelope, improved light fields 2 armour by war entry while medium fields 1; the smaller 8/3/3 medium allocation fields none. This is a declared-policy timing result, not a universal tank verdict.

Fingerprint: `jointresearchprod-f214065275e2e7a09492`. Next: make focuses/politics/laws endogenous so research-slot and economy changes can be chosen by the same campaign search, then restore CAS/naval production candidates.

## v0.30 strategic-state integration

The force-package chain can now begin above research: `focus/law policy -> dated CountryState -> Research Timeline -> research-derived design unlock -> Macro daily production -> Force Ledger -> specialist capability`. The first 1937 checkpoint shows a real law interaction rather than a static modifier bonus: Free Trade accelerates Improved-Light research and raises output in the 6/4/4 armour mix (446 versus 430 fighters) but its 80% export reservation starves the 10-fighter air-heavy mix (669 versus 716 fighters under Export Focus). The fifth-slot focus path also adds an actual fifth research task rather than merely reporting a slot count.

Fingerprint: `strategicprod-f0c329bad9a3a1443d64`. Next: generate strategic actions/timing rather than declaring complete political policies, then restore CAS/naval force families.


## v0.31 source-generated strategic prefix

The force-package chain no longer requires a caller-supplied complete opening political policy. `RollingStrategicResearchProductionSearchEngine` can generate the strategic prefix one action at a time, then value each retained state through the existing research-derived dated-production and exact force-ledger continuation. The frozen air-heavy 1936 checkpoint performs 21 strategic expansions / 22 continuation evaluations and rediscovers the Extra Research Slot route. Free Trade timing is itself searched; later switching sharply reduces its resource-shortage penalty in the air-heavy continuation.

Fingerprint: `rollstratprod-ec9a5d25d5cd241bc3a4`. Next: widen the same rolling strategic search to multiple land/air continuations plus CAS and naval production/design families.


## v0.32 rolling strategic cross-domain continuation

The dated force-package chain now admits simultaneous land, fighter, CAS and naval production below a source-generated strategic state. `CrossDomainComponentSpec` enforces MIL/dockyard ownership and `build_cross_domain_program` produces one legal Macro programme with research-derived start dates. The first bounded acceptance compares a 10-fighter/4-infantry/4-dockyard screen package with a 5-fighter/2-CAS/4-infantry/3-Improved-Light/8-dockyard balanced package through 31 August 1936.

The fighter package wins the separate fighter test; the balanced package produces CAS and three versus one new Early Destroyers. Improved Light unlocks 22 July and begins 23 July but cannot field a complete armoured division inside the short checkpoint. Fingerprint: `rollstratprod-52b2d9baab1fa55bff24`.

Next: generate factory/dockyard construction and reallocation plus wider Designer candidate families, then extend the horizon toward war entry.

## v0.33 generated capital allocation and reallocation

The force-package chain can now change the capital base that produces it. `CapitalAllocationPlan` combines a construction path with dated production phases; the generator enumerates every declared construction × reallocation combination, and Macro v0.5 continuation preserves construction progress and surviving production-line efficiency across phase boundaries.

The frozen 1936 UK acceptance generates 9 plans from one-CIV/one-MIL/one-dockyard construction alternatives and three post-23-July force reallocations. A MIL completed on 29 April raises the air-heavy branch to two new infantry deployments by year-end; a dockyard completed on 16 April raises Early-Destroyer production from 12.0629 to 12.5345; a CIV completed on 28 June leaves 37 CIVs for future construction. The air-heavy branch produces 318.994 fighters, while the balanced reallocation produces 245.166 fighters plus 22.215 CAS. No tested branch fields a full Improved-Light division by year-end.

Fingerprint: `capitalaccept-2821014ea41982b976f4`. Next: make construction **placement and longer sequences** endogenous, then push the horizon toward war entry and widen design candidates.


## v0.34 state-aware capital placement

The force-production chain can now distinguish *where* a capital building is constructed. The first bounded UK acceptance proves that infrastructure and coastal legality alter actual dated output before any combat score is applied: a London MIL-first queue brings the 15th requested fighter factory online earlier than otherwise identical West Midlands/Wales placements, while dockyard-first requires a coastal site and maximizes Early-Destroyer output when placed in infra-5 London. Queue completion is preserved as future option value rather than collapsed into a current-force scalar.

Fingerprint: `siteaccept-14f14ad7690a7d4aa29c`. Next: regenerate construction/site/reallocation actions through a cached 1936→war-entry rolling horizon.

## v0.35 rolling capital chronology

The force-production chain can now wait for each Macro-owned construction completion before choosing the next capital action and, at declared depths, changing the production allocation. The frozen 1936–37 UK acceptance generates three consecutive London CIV/MIL/dockyard decisions and one completion-triggered switch opportunity between air-heavy and balanced fighter/CAS/infantry/Improved-Light production.

This exposes a new timing tradeoff: dockyard-first finishes on 23 February and therefore permits the balanced switch on 24 February, yielding about 100.584 CAS and 343.150 fighters by end-1937; CIV-first delays the switch until 31 March, yielding about 95.106 CAS and 359.554 fighters. Air-heavy stays at 651.676 fighters. Triple-CIV/MIL/dockyard paths end at 39 CIV / 17 MIL / 22 dockyards respectively. No branch fields a complete new Improved-Light division by end-1937 under the tested three-MIL armour allocation.

Fingerprint: `rollingcapitalaccept-556911cbae0f8db186d4`. Next: safe future-state caching/dynamic programming for deeper multi-state construction through war entry.

## v0.60 rolling-country fieldability handoff

The autonomous-country production search can now carry an explicit land-force training order through `ContinuousForceLedger` from campaign start. Exact Macro equipment flows are consumed by training units on the same chronology used by focus/research/construction decisions. The current acceptance uses minimum-deployment training fraction 0.2 and has no combat losses/replacements or conscription-law changes. Under the frozen UK Volunteer Only state, the second queued reference infantry division is fully equipped/trained by year-end but only 56.5089% manned, so manpower is the binding fieldability dimension.

