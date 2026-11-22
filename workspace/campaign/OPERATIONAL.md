

# Land–Air Operational Coupling v0.1 (Orchestrator v0.22)

## Source-backed boundary

`LandAirCouplingAdapter` consumes HOI4 1.19.2 `NMilitary` defines from the shared compiled source. For explicit enemy-air pressure `p` and caller-resolved net effect multiplier `m`:

- defence/breakthrough penalty before AA = `0.35 * p * m`;
- AA help = `0.75 * (AA^1.5) / ((AA^1.5) + 625)`;
- final Land Combat `enemy_air_defense_penalty` = pre-AA penalty × (1 - AA help);
- movement speed multiplier = `1 - 0.30 * p * m`.

The combat localization explicitly states that AA battalions counter the enemy-air penalty to defence/breakthrough. v0.22 therefore applies the AA curve there and does not silently extend it to movement speed.

## Pressure boundary

The game scripts supplied to the Project expose air-superiority scores and effect magnitudes but not the executable score-to-land-pressure conversion. `enemy_air_pressure` may therefore be supplied directly as a 0..1 scenario/runtime input. `score_deficit_proxy=(enemy-friendly)/enemy` when enemy score is larger is provided only for bounded analysis and is labelled `EXECUTABLE_VALIDATION_PENDING`.

## Operational handoff

Persistent theatre segments may carry `attacker_side_modifiers` / `defender_side_modifiers`; connections may carry `attacker_speed_multiplier` / `defender_speed_multiplier`. The theatre engine forwards the former into Land Combat v2.9 SideModifiers and uses the latter only in its existing movement abstraction. It does not calculate air-superiority effects itself.

Fingerprint acceptance: `landair-907e22f0fc3abd92e088`.

---

# Operational Layer — v0.20

Target: **HOI4 1.19.2**  
Orchestrator: **v0.20**  
Status: `CONTINGENT_OPERATIONAL_POLICY_AND_OPPONENT_RESPONSE_SEARCH`

## Same-trajectory conditional orders

`PersistentTheatreEngine` actions may contain a fail-closed `when` predicate. Conditions are evaluated independently inside each stochastic trajectory immediately before the action. Supported observation families include theatre clock, segment control, group location/quantity/ORG/strength/readiness/active/encircled state, and prior action attempted/success/end-hour. Boolean `all` / `any` / `not` composition is supported.

This removes v0.19's common-next-order restriction: two trajectories produced by the same policy can now execute different follow-up orders. `action_applicable_probability` is reported separately from action success probability.

## Contingent search

`ContingentOperationalPolicySearchEngine` takes mutually exclusive declared observation branches. Each branch has a finite set of programs. The engine exhaustively searches the Cartesian product, automatically guards every program action by its branch observation, evaluates every policy through the persistent stochastic theatre, and Pareto-prunes independent metrics.

## First generated opponent responses

`OperationalOpponentResponseGenerator` currently generates HOLD and supported single reserve counterattacks into adjacent attacker-held segments. A contingent attacker policy is evaluated against every generated opponent variant. Maximize metrics use the worst minimum and minimize metrics the worst maximum. This is robust scenario evaluation, not game-theoretic opponent optimisation.

## v0.20 UK acceptance

The four contingent policies combine `halt`/`exploit` after fast and slow indirect-axis breaches. The enemy response generator discovers HOLD and a reserve counterattack. A declared deep-operation/risk requirement (worst-case deep-by-600 >=0.30; attacker manpower loss <=2300) leaves exactly one policy: **exploit fast breaches, halt slow breaches**. Worst-case deep probability is 0.344 and worst-case manpower loss 2266.3.

Fingerprint: `contingent-e13254e6b3763e12c6cf`.

## Boundaries

- observation predicates and branch programs remain declared rather than synthesized;
- the opponent generator is deliberately narrow and not an optimizing adversary;
- all v0.19 persistent-theatre movement/logistics/combat boundaries remain;
- no passive ORG recovery, pursuit/overrun, complete encirclement resolution, or operational air allocation yet;
- CAS/NAV must not be invented before their Air combat kernels exist.

## Next

Connect fighter/air-superiority allocation to theatre state, then expand opponent response search and pursuit/overrun/encirclement.

---

# Operational Layer — v0.19

Target: **HOI4 1.19.2**  
Orchestrator: **v0.19**  
Status: `STATE_GENERATED_OPERATIONAL_ROLLING_HORIZON_SEARCH`

## New v0.19 boundary

`OperationalRollingHorizonSearch` searches one generated action at a time above `PersistentTheatreEngine`. It does not calculate combat, movement or supply itself.

A node's future state is represented by the full terminal-state ensemble returned by the persistent theatre engine. The future-opportunity signature includes probability-weighted segment control and group location/quantity/ORG/strength/readiness/encirclement state. Intermediate dominance is only allowed between nodes with the same signature.

`OperationalActionGenerator` currently supports bounded attacker-side generation of:
- line attacks against connected defender-controlled objectives;
- optional co-located mobile participation in the breach;
- mobile movement through controlled/neutral objectives;
- races to neutral objectives when an eligible enemy reserve has a connected route;
- mobile attacks on explicitly allowed deep targets.

Generated attacks can charge connection movement before combat and can invoke the first bounded defender retreat/encirclement transition.

The generator remains policy-bounded by declared group roles, target set, action families, depth and action-support threshold. It is not a province AI and does not yet issue different orders per stochastic trajectory.

## v0.19 UK acceptance

No complete action sequences are supplied. For each British force package the rolling search generates 40 nodes through depth four. Under a 600-hour deep mission, only the light-armour package has a generated path above the 50% on-time threshold: breach the indirect Forest front with infantry, keep armour out of the initial battle, move/race it through the junction, then attack deep. Probability: **0.969** under the frozen seed set.

Fingerprint: `actionsearch-fa88c0fd6e31f4c1d20d`.

---

# Operational Policy Search v0.3

Target: HOI4 1.19.2  
Orchestrator: v0.18  
Status: `BOUNDED_OPERATIONAL_POLICY_PARETO_SEARCH`

## Search contract

`OperationalPolicySearchEngine` accepts one declared base theatre plus a finite set of complete policy candidates. Each candidate may replace the action sequence and/or top-level theatre inputs and records its explicit choice dimensions. Every candidate is evaluated by `PersistentTheatreEngine`; the search layer performs no combat, movement, territorial, or logistics arithmetic.

Supported search controls:
- independent maximize/minimize metrics;
- optional metric precision for Monte-Carlo decision resolution;
- hard ge/gt/le/lt/eq feasibility constraints;
- exact evaluation of every declared complete policy;
- Pareto pruning only, with no weighted scalar score.

## v0.18 UK acceptance

Declared universe: **16 policies** = 2 surviving v0.15 force packages × 2 axes × 2 reserve-use policies × 2 objective priorities.

Choice dimensions:
- **direct axis**: Plains breach, 100 km onward leg to junction;
- **indirect axis**: Forest breach, 60 km onward leg to junction;
- **hold reserve**: exploitation reserve stays out of the breach and enters fresh;
- **commit reserve**: exploitation reserve participates in the breach and carries its resulting state forward;
- **junction priority**: halt after securing the junction/supply hub;
- **deep priority**: continue 80 km onward and attack the defended deep objective.

Global frontier: two policies, both Basic-Light/direct/hold-reserve. Deep-mission requirement (`objective_by_horizon_probability >= 0.5`) leaves two feasible policies, both direct Basic-Light; the hold-reserve policy dominates the commit-reserve alternative (100% vs 96.9% by 500 h with lower losses and earlier mean capture).

Eight-infantry has 0% deep-by-500 success under every declared policy. Its force-specific nondominated policies use the direct axis and commit reserve infantry, whereas armour is best with its mobile reserve preserved for exploitation. This is the first bounded result in which the optimiser itself selects different operational reserve doctrine by force package.

Fingerprint: `opsearch-08a4bba4ff89236cd08a`.

## Boundaries

- complete policies are caller-declared; no free-form action generation yet;
- policy optimality is conditional on the declared policy universe, metrics, hard constraints, common seeds, and v0.17 theatre abstraction;
- all persistent-theatre boundaries remain: declared segment graph, simplified movement/supply, no mid-battle operational reinforcement, no passive ORG recovery, and no intra-operation replacement;
- retreat/pursuit/overrun, encirclement, air allocation and naval support remain future actions/layers.

## Next development

Generate legal operational actions from persistent state and perform rolling-horizon search one decision at a time, with future-opportunity-safe pruning. Add bounded retreat/pursuit/encirclement state, then connect air-zone allocation.

---

# Operational Theatre Layer v0.2

Target: HOI4 1.19.2  
Orchestrator: v0.17  
Status: `PERSISTENT_MULTI_SEGMENT_THEATRE_MONTE_CARLO`

## Purpose

`PersistentTheatreEngine` advances a declared multi-segment operational state above Land Combat v2.9. It preserves each stochastic trajectory rather than feeding averaged battle results into the next battle.

State carried per force group:
- location;
- surviving whole-division quantity;
- organisation fraction;
- strength fraction;
- next available hour;
- immutable DivisionStats.

State carried per segment:
- controller;
- terrain;
- objective value;
- optional captured supply-hub capacity.

Connections declare distance, movement factor and optional hard supply capacity. Captured friendly supply hubs add their declared capacity to outbound movement. This is an operational scenario abstraction, not the complete HOI4 logistics network.

## Actions

### move
Moves a force across one declared connection using the slowest participating division speed. It fails closed when the declared corridor capacity cannot support the group.

### attack
Calls Land Combat v2.9 with the force's current carried ORG/strength. If the attacker wins, territorial control changes. The resulting surviving ORG/strength and destroyed divisions are carried into later actions in that same Monte Carlo trajectory.

### race
Models an exploitation force and enemy operational reserve moving toward the same segment from different origins. Arrival order determines tactical role: the first force establishes in the segment and defends when the later force arrives. Mid-battle operational reinforcement is not yet modelled.

## v0.17 UK acceptance

Common first battle: five UK infantry divisions attack one frozen 9/1 defender. The exploitation reserve is three infantry or three Basic-Light armour divisions. An enemy 9/1 reserve races 60 km toward the neutral junction after a ten-hour response delay while the UK reserve moves 120 km from the breached front. A second 9/1 division defends the deep objective.

Ample supply:
- infantry wins junction arrival race: 0%; armour: 100%;
- deep objective eventually controlled: 100% for both;
- deep objective controlled by 500 h: infantry 0%, armour 100%;
- mean deep-capture hour: infantry 646.6484, armour 435.8053;
- mean UK manpower loss: infantry package 2618.18, armour package 915.43.

Tight onward corridor:
- connection capacity 2.5; captured junction hub adds +1.0;
- three infantry divisions remain feasible;
- three armour divisions remain above the effective 3.5 capacity and cannot continue.

Fingerprint: `theatre-33fa2adfd1417d2810d7`.

## Boundaries

- declared segment graph rather than province map;
- source-stat movement abstraction, not executable path/tick parity;
- declared edge capacities plus hub bonuses, not full HOI4 logistics;
- operational reserves can arrive before the next battle or race for a segment, but not join mid-battle;
- homogeneous carryover is direct; heterogeneous battle participants inherit Land Combat's side-level survivor average;
- no passive ORG recovery between actions yet;
- combat losses are accumulated and exposed as replacement demand, but no replacements arrive during the operation;
- no retreat-path selection, pursuit/overrun, encirclement, air-zone allocation, or naval operational support yet.

## Next development

Build a bounded theatre policy/search layer over persistent state: alternative axes, reserve allocation, hold/attack choices, retreat/pursuit/encirclement abstractions, and objective selection. Then attach Air Combat/mission allocation to segments and operations.

## v0.23 Land–Air modifier resolution and robustness

The Land–Air adapter now consumes source-typed country/doctrine modifier patches from Shared Context v0.9 and source terrain modifiers from the compact compiler. For air superiority exerted by one country on another, the relevant factors are the air-dominant country's `army_bonus_air_superiority_factor`, the pressured country's `enemy_army_bonus_air_superiority_factor`, and the terrain's `enemy_army_bonus_air_superiority_factor`.

These are combined as `effect_multiplier = max(0, 1 + sum(factors))`. This follows the game's factor-modifier convention but is still `EXECUTABLE_VALIDATION_PENDING` for this exact family. The source-backed −35% defense/breakthrough maximum, −30% speed maximum, and AA diminishing-return curve remain unchanged from v0.22.

`LandAirCouplingAdapter.robust_score_envelope` evaluates a declared set of score→pressure sensitivity variants. The default release envelope is 0.5×, 1.0× and 1.5× the normalized enemy score-deficit proxy, clipped to [0,1]. These are uncertainty scenarios, not alternative claims about the executable formula.
---

# CAS → Land operational coupling (Orchestrator v0.25)

v0.25 adds a thin translation from Air Combat v2.6's CAS kernel into the already-existing
Land Combat v2.9 CAS fields.

`operational.cas_land_battle` can consume either an explicit Air Combat aircraft or an
Aircraft Designer v0.6 stat result on mission `cas`.  The Orchestrator does not calculate
CAS damage: it calls `air_cas.simulate_cas_mission`, then copies:

- `air_support_bonus` -> source-side `air_support`;
- pre-AA STR/hour -> source-side `cas_hp_damage_per_hour`;
- pre-AA ORG/hour -> source-side `cas_org_damage_per_hour`;
- target AA reduction -> target-side `enemy_cas_damage_reduction`.

The bridge fails closed if those Land fields are already nonzero, preventing accidental
double application.

The frozen homogeneous UK infantry acceptance uses 180 Basic CAS aircraft with mission
ground attack 16 against five reference infantry divisions.  With no target AA, the
baseline 5-vs-5 expected battle reaches the 336-hour time limit; the CAS-coupled battle
ends in an attacker win after 119 hours.  Fingerprint: `casland-10e3499179d3f90954fa`.

This is a controlled model result, not executable parity.  The direct CAS packet, sortie
interval and exact target-selection/distribution remain validation-pending, and fighter
interception/escort plus repeated CAS-wing depletion are absent.

---

# Persistent opposed CAS → Land coupling (Orchestrator v0.25)

v0.25 adds `air.cas_opposition_campaign` and `operational.cas_opposed_land_battle` above
Air Combat v2.6.  The opposed air campaign preserves CAS, escort and interceptor expected
quantities over repeated sorties. Fighter losses are owned by the existing Air Combat
fighter kernel; disruption and campaign state are owned by `air_cas_opposition.py`; direct
CAS effects remain owned by `air_cas.py`.

For the Land handoff, v0.25 copies the **air campaign average** `air_support_bonus`, pre-AA
STR/hour and pre-AA ORG/hour plus Air's target-AA reduction into Land Combat v2.9. It does
not recalculate those values. The average is then held constant over the Land battle. This
is an explicit `AIR_V2_6_CAMPAIGN_AVERAGE_TO_LAND_V2_9` model boundary; dynamic
sortie-by-sortie CAS support following instantaneous wing depletion is future work.

The frozen v0.25 acceptance uses 180 Basic CAS against 240 interceptors. 0 / 90 / 180 /
270 escorts deliver about 55.27 / 73.99 / 99.73 / 157.40 average effective CAS. In the
controlled homogeneous 5-vs-5 infantry battle, the respective Land outcomes are 336 h
time-limit / attacker win at 325 h / 256 h / 169 h.

Fingerprint: `casopposedland-a9a525055b237cbff0f9`.

## v0.26 synchronized opposed CAS / Land

`operational.cas_synchronized_land_battle` replaces a single campaign-average CAS handoff
with repeated Air v2.7 stateful sortie steps and Land v2.9 continuation intervals.

The default interval is 8 hours. Each cycle is:

1. advance CAS/escort/interceptor expected quantities by one air sortie;
2. translate that sortie's air-support and pre-AA STR/ORG output into Land SideModifiers;
3. run one Land interval;
4. carry terminal side-average ORG/strength and whole destroyed divisions forward;
5. repeat until terminal battle outcome or the original battle horizon.

Planning decay and absolute day/night phase are preserved across interval restarts. The
operation currently fails closed for non-disabled tactics, fort destruction and timed
invasion progress, whose internal Land clocks cannot yet be resumed exactly.

