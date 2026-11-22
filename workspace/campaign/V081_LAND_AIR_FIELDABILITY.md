# v0.81 designer-backed land/air production to fieldability

Different allocations now produce different source-backed forces. This release
adds a deliberately bounded UK vertical slice, not broad wartime or global search.
All specialist source files and Shared Context remain unchanged.

## Owner handoff and production

`FinishedProductionModel` is immutable canonical JSON with a complete specialist
receipt, design/context identity, versions, source hashes, IC, resources, and role
capabilities. Land equipment comes from Land Designer's `EquipmentCatalog` and
the source-unlocked production menu. Aircraft come from Aircraft Designer's exact
generator and safe Pareto pruner. The campaign layer calculates no design stats.
Unknown versions, stale context, inconsistent IC/resources, incomplete legality,
and unsupported MIO production handoffs fail closed. Resource fields retain their
owner meaning: factory resource draw, despite Macro's legacy `resources_per_unit`
input name.

`FinishedModelAllocationSpace` enumerates every allocation within each dated
unused-factory cohort. Every selected finished model opens a new line. Existing
lines keep their model and history. New-line efficiency is supplied by Macro;
no retained efficiency is guessed. `finished_production_models` explicitly opts
the checkpoint action generator into this menu. Omission preserves predecessors.
The normal suffix dispatcher can apply these actions. Large existing-line spaces
use `ExistingMilAllocationSpace`; default recursive flat caps are unchanged.

## Normal UK checkpoint acceptance

The older roots have no DLC enabled. They remain unchanged. A separate normal UK
opening enables **By Blood Alone**, uses the existing first-construction engine,
then the ordinary recursive defer policy. It reaches **1936-09-16** with two unused
MILs and the original fourteen-MIL anti-air line. No checkpoint owner is manually
invented or granted technology.

Root: `playalongownerstate-441f0f0fbac56a0b5a2327ad`.

The bounded opening policy assigns one unused MIL to Infantry Equipment I and one
to artillery, trucks, either fighter, or CAS. Both dated-cohort assignments survive:
ten choices. Macro initializes the new lines on September 16. Each resulting
September 17 checkpoint has sixteen MILs on three existing labelled lines, hence
153 complete count allocations. All **1,530 allocations** run through **November
13**, before the owner-observed November 14 construction completion.

For each allocation, all four declared training plans are evaluated: up to four
additional divisions of one template. The result is **6,120 complete terminal
forces**, with **2,646 Pareto survivors**. Every terminal owner is recoverable;
equal objective vectors with different complete futures remain separate.

| Candidate | Exact equipment per division | Manpower | Width | Supply | Fuel |
|---|---|---:|---:|---:|---:|
| Economical infantry: 4 infantry | 400 Infantry Equipment I | 4,000 | 8 | 0.24 | 0 |
| Artillery infantry: 4 infantry + support artillery | 400 rifles, 12 Artillery I | 4,300 | 8 | 0.40 | 0 |
| AA infantry: 4 infantry + support AA | 400 rifles, 20 Anti-Air I | 4,300 | 8 | 0.34 | 0 |
| Mobile infantry: 3 motorized | 300 rifles, 105 Motorized I | 3,600 | 6 | 0.195 | 3.6 |

Each candidate is generated and checked by Land Designer v0.14, then passed through
Designer → Land Combat Adapter v1.0. Full equipment demands, terrain modifiers,
stats, legal context and template identities are retained. Template availability
is a declared scenario condition; Army XP/template procurement is not simulated.
Only infantry/rifle, artillery, AA and conventional truck equipment is added here;
modular tanks are excluded.

Aircraft all use the legal 1936 small airframe and one Engine II. Optional slots
are empty. Their main armament is 2× LMG, 4× LMG, or bomb locks:

| Model | Role | Unit IC |
|---|---|---:|
| `aircraft-edd4d5f1c72d6f5b` | Fighter, 2× LMG | 20 |
| `aircraft-b6722f531853fcd3` | Fighter, 4× LMG | 21.2 |
| `aircraft-f4f1710688090577` | CAS, bomb locks | 20 |

The exact generator emits three candidates and the specialist frontier retains
all three. Aircraft Designer's adapter supplies the selected complete mission
view. CAS ground attack comes from its **CAS mission view**, not the global vector.

Across separate allocations the maximum additional fieldable forces are four
plain/artillery/AA divisions or three motorized divisions; aircraft maxima are
88 of the stronger fighter, 93 of the cheaper fighter, or 93 CAS. These are separate
maxima, not a simultaneously feasible combined force or a claimed best strategy.

## Fieldability, combat and exactness

Macro's actual daily output goes to the existing Continuous Force Ledger. Full
equipment, full manpower, and the source minimum deployment-training fraction
are required before an integer division is counted. Here that fraction is 20%:
these can be newly deployed green formations, not fully trained regulars. The
Ledger retains training progress, committed equipment/manpower, replacement
demands and residual stocks separately. Replacement-first behavior is tested.
Aircraft counts are integer finished airframes by design, not certified operational
wings: aircrew allocation, bases, wing training and deployment remain outside scope.

Land quality is measured in standardized 24-hour one-division scenarios: attack
on plains, defense in forest, and defense on plains against 30 enemy CAS. These are
template-quality dimensions alongside deployable quantity; they are not a simulation
of every newly trained formation fighting together. The existing CAS-to-Land
bridge applies target AA reduction exactly once. Fighter quantities face 30 declared
reference fighters in one expected combat. CAS quantities face clear skies or 30
interceptors, with disruption scales 0, 1 and 2 reported separately.

No master weighted sum combines fighters, divisions and factories. Terminal axes
include deployable divisions, manpower/supply/fuel burdens, separate land and air
scenario outcomes, aircraft by model, industry and residual equipment by model.
Production histories and all owner continuations remain in complete future identity.

- **EXACT:** represented owner transitions, canonical handoffs, complete declared
  allocations, stored-owner recovery and integer/equipment constraints.
- **PARETO-EXACT:** terminal nondominance under the declared vector, with exact ties
  retained. No partial-production dominance or cross-line symmetry is assumed.
- **BOUNDED:** UK prefix, DLC, models, opening choices, templates, orders, horizon,
  fixed subsequent Strategic/Research/construction choices and combat scenarios.
- **HEURISTIC:** none introduced. Specialist model assumptions still apply.

Force training/mobilization timing and CAS disruption/final normalization, sortie
recurrence, some AA losses and engagement ordering remain executable-validation
pending. These results are not labelled executable-exact.

## Composition, scaling and ISSUE-0045

The actual committed Macro input trajectory is captured from ordinary coordinator
execution. It is restricted to the period before the next construction completion.
All Strategic/Research and construction dependencies are retained, with no
production-dependent political action or MIO selected. Two extreme reallocations
are checked against normal coordinator execution: Macro, Force and the other owners
must match. This is an explicitly bounded reusable trajectory, not the disabled
broad transition cache. Every distinct Macro and Force state is still evaluated.

The independent reduced Cartesian test generates all 17³ count triples, filters
the 153 that sum to sixteen, applies the authoritative mutation, and evaluates all
four force plans. Its complete terminal result set equals streaming execution.
The full normal-checkpoint allocation loops took about 20–29 seconds per opening
on the development machine; timings are diagnostics, not semantic identity.

The separate six-line source-scenario benchmark evaluates all **11,628** allocations
of fourteen MILs, each through thirty Macro days and four full Force/scenario
evaluations. It starts from an explicitly declared cold UK production opening with
six source-legal models, fixed January modifiers and no construction. Its model
histories are genuinely produced by Macro, but this benchmark is not a normally
reached strategic checkpoint. It complements the normal-checkpoint acceptance;
it does not expand its campaign certification. No terminal pruning is applied in
that benchmark. Its completion receipt, full future identities and diagnostics are
separate from the main Pareto acceptance.

ISSUE-0045 remains **PARTIALLY OPEN** for normal-campaign six-line prefix generation
and the recursive global portfolio builder. The bounded full downstream streaming
subsearch is covered; the global flat caps are neither raised nor bypassed.
ISSUE-0036 remains OPEN with its unsafe broad cache disabled. The only arithmetic
memoization added is specialist scenario evaluation under complete design, quantity,
opponent, scenario, source and version keys. ISSUE-0042 remains OPEN/NO_MODEL_SWITCH.
ISSUE-0044 remains FIXED. ISSUE-0046 restores distinct entry/checkpoint documents and
adds the delivered Project inventory/hash/document-role release gate.

## Run, recover and continue

Use `tools/prepare_project_workspace.py` on the sixteen-file Project set after
lossless Orchestrator bootstrap. Specialist owners are loaded from their supplied
bundles through the existing Project bridge; Shared and designer files are unchanged.
Set `PYTHONPATH` to Orchestrator `src` and recovered Shared `src`.

`tools/v081_land_air_acceptance.py` accepts `--project-root`, `--shared-src`,
`--hoi4-source`, `--output`, `--rows` and `--diagnostics`. It regenerates the actual
checkpoint and complete acceptance. Probe arguments are development aids and do
not satisfy release tests. `tools/v081_six_line_force_benchmark.py` takes the same
arguments except `--rows`.

The two main evidence files are packed as lossless zlib/base64 JSON so the complete
source bundle does not repeat tens of megabytes of terminal structures. Their raw
byte counts and SHA-256 values are verified before use. This is storage compression,
not a state merge. `packed_acceptance.read_packed_json` reads the acceptance.
`land_air_terminal_artifacts.iter_terminal_owners` reconstructs every complete owner
from its opening owner, exact reassignment, saved Macro/Force results and shared
terminal owner dependencies, verifying identities and coverage without prefix replay.

To export one survivor, use `tools/v081_export_terminal.py --owner-fingerprint
<fingerprint from the frontier> --output <checkpoint.json>`. It validates the full
artifact and writes a normal PlayalongOwnerState at November 14 for subsequent
bounded replanning. It does not issue commands to the game or read a HOI4 save.

Practical campaign scope remains UK from January 1, bounded opening, broad
continuous-play alpha through September 1, and the existing 24 September roots
with bounded continuation through December 31. This new BBA force slice does not
widen those general claims. Naval remains deferred; Naval Combat's claim is workbook
timeline parity. Finish the remaining land/air campaign integration before naval
composition or calendar expansion.
