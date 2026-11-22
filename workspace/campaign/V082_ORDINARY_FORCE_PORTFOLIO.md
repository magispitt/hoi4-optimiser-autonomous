# v0.82 ordinary-campaign mixed-force portfolios and readiness

v0.82 moves production and Force choices into the ordinary recursive UK campaign
search. It introduces a factorized checkpoint portfolio contract that streams the
complete production x Force product without constructing one global flat array.
The stream changes execution and storage only: every declared labelled action is
emitted once, its count and ordered identifier hash are audited, and reduced slices
must equal an independently enumerated Cartesian product.

## Normal source-backed acceptance

The acceptance starts from the unchanged v0.81 By Blood Alone pending checkpoint
`playalongownerstate-441f0f0fbac56a0b5a2327ad`. A source-legal opening assigns
one new MIL to Infantry Equipment I and one to Artillery I. After the ordinary
one-day transition, the complete September 17 owner is
`playalongownerstate-5644dddba2066fceacc3bdca`.

At that root, the exact production space contains 153 labelled reallocations of
the sixteen existing MILs. The Force space contains all 70 weak compositions of
zero through four divisions across two source starting templates and two queue
policies. The factorized global stream therefore contains **10,710 portfolios**
(153 x 70). It is fully enumerated for its scaling receipt; no global array, cap
increase, truncation, symmetry quotient or partial-dominance filter is used.

The source templates are read from `history/units/ENG_1936.txt` and regenerated
through Land Designer v0.14 and the existing Designer/Combat adapter:

| Template | Source structure | Exact per-division demand | Training time |
|---|---|---|---:|
| Infantry Division | 9 infantry; engineer and support artillery | 910 Infantry Equipment I, 12 Artillery I, 30 Support Equipment I; 9,600 manpower | 120 days |
| Colonial Garrison | 6 infantry; no support companies | 600 Infantry Equipment I; 6,000 manpower | 90 days |

Unchanged source templates have zero edit cost. The source country history has no
explicit starting Army XP assignment and the campaign owner has no Army XP accrual
or spending continuation. Edited templates therefore fail closed rather than
assuming a free redesign.

For a practical complete search, the frozen acceptance evaluates a declared
**BOUNDED** root slice of two production choices and four mixed-template Force
choices, eight root portfolios in total. Every later menu in that represented
search is then exhaustively evaluated through 1936-12-31. Later Research choices
include `excavation1` and `synth_oil_experiments`; later construction choices cover
arms factory, dockyard and civilian factory paths. No new focus-choice boundary or
newly completed-MIL production boundary occurs before the horizon on these paths.

The recursive result evaluates 136 exact portfolios, records 88 boundary states
and 89 unique expanded owners, reaches depth four, and produces 48 terminal
candidates with 48 complete exportable terminal owners. All nodes and owners
round-trip. Thirty terminal vectors survive the PARETO-EXACT comparison. Result:
`ordinaryforcecampaign-aea0b55751028c146d8229c43fc533c1a9d55d8bcd8a2c3eff4398c007383133`.
Frontier: `landairfrontier-b866f679e46e6ca8b7b34195d7fed7526460a83c4053f02d6b89e107f3306da4`.

## Dated readiness

The Force owner applies only two source-backed queue policies. The minimum policy
uses the compiled deployment-training fraction of **20%**; the full policy remains
in the queue for **100%** of the template training time. There is no invented
intermediate percentage. In the frozen mixed portfolios, minimum-trained units can
first deploy on **1936-10-29**, while full-trained units first deploy on
**1936-12-23**. Orders remain distinct from production allocation and preserve
manpower assignment, equipment assignment, training progress, deployment date,
stockpile and free-manpower state in the terminal owner.

Aircraft output remains exact finished-airframe stock by immutable model. The
campaign owner does not yet represent wing formation, airbase assignment, crews,
reinforcement or operational wing training, so no operational air-readiness date
is claimed.

## Exactness boundary

- **EXACT:** represented Strategic, Research, Macro, Force and checkpoint owner
  transitions; complete 153 x 70 factorized root stream; complete enumeration of
  the declared evaluated menus; serialization and owner recovery.
- **PARETO-EXACT:** terminal nondominance over the declared multiobjective vector,
  with equal vectors and distinct futures retained. There is no master score.
- **BOUNDED:** UK/BBA prefix, September 17 root, two source starting templates,
  zero-to-four new formations, two training policies, the two-by-four evaluated
  root slice, standardized land/air specialist scenarios and 1936-12-31 horizon.
- **HEURISTIC:** none. No branch is dropped by a score, approximation or memory cap.

HOI4-ISSUE-0036 remains open and its historical broad transition cache is disabled;
the acceptance also disables the action-preparation cache. Exact owner-state
subtree reuse uses the complete serialized owner dependency. HOI4-ISSUE-0042
remains open with `NO_MODEL_SWITCH`. Tanks, naval expansion, exercises, operational
air wings and later calendars remain outside this tranche.

## Reproduction

Run `tools/v082_ordinary_force_acceptance.py` with the prepared Project, Shared and
extracted HOI4 1.19.2 source roots. The tool writes losslessly packed acceptance
and terminal-owner artifacts. `tests/test_ordinary_force_portfolio_v082.py` proves
enumeration, factorization, scaling, owner continuation and predecessor-compatible
serialization. `tests/test_ordinary_force_artifacts_v082.py` freezes the result,
and `tests/test_v082_source.py` regenerates both semantic artifacts byte-for-byte.
