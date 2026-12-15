<!-- Owner directive, saved verbatim as received 2026-12-15 (owner-relayed, adopted by the owner). Reconciliation: PRODUCT_ROADMAP.json V01/V02; ROADMAP.md "Empirical validation and version compatibility"; AUTOMATION_PROVIDER.md "Owner directive 2026-12-15"; HUMAN_ESCALATION_POLICY.md "Validation classifications"; docs/OWNER_ACTIONS.md. -->

# HOI4 Optimizer — Empirical Validation and Version Compatibility Directive

**Owner directive — December 15, 2026**

The modular development approach introduced on December 11 is producing useful results. Continue developing the laboratories and optimizers under that directive.

However, two additional foundational capabilities are now necessary:

- **V01 — Empirical Validation Harness**
- **V02 — Game Version Migration Engine**

Add these projects to the persistent product roadmap, dependency structure, readiness records, feature timeline and autonomous planning instructions.

This directive supplements the December 7 and December 11 directives. Existing exactness standards, certified-release protections, evidence integrity requirements and non-blocking development policies remain in force.

## 1. Motivation

The project now has functioning land, air, naval, research and industrial simulation laboratories. However, many of their predictions have not been independently validated against the actual HOI4 executable.

I am willing to contribute gameplay evidence, but I do not want to spend substantial amounts of time manually configuring controlled experiments.

Additionally, the old UK save files no longer load in my current HOI4 installation because the game has been updated.

The project must therefore develop a sustainable process for obtaining empirical evidence and maintaining compatibility with changing game versions.

## 2. V01 — Empirical Validation Harness

### Objective

Develop a reusable system for generating controlled in-game experiments, obtaining observations from the actual HOI4 executable, and comparing those observations with predictions from our laboratories.

The system should minimize the amount of manual intervention required from me.

Investigate implementing this primarily as a dedicated HOI4 testing mod, supplemented by external scripts for installation, scenario generation, evidence collection and analysis where necessary.

### Intended user experience

Ideally, my involvement should eventually consist of:

1. Installing or updating the testing mod.
2. Activating a dedicated testing playset in the Paradox launcher.
3. Launching HOI4 through Steam.
4. Selecting a predefined experiment or experimental batch.
5. Running the experiment with minimal manual interaction.
6. Returning the generated logs, saves or evidence package.

Automate as much of this workflow as the available game scripting, logging and external tooling permits.

Do not assume that every desired capability is supported by HOI4 scripting. Investigate and verify the available mechanisms before committing to an implementation.

### Mod distribution and installation

Initially distribute the mod locally through the existing GitHub repository or downloadable release artifacts.

Provide:

- A valid HOI4 mod directory structure and descriptor files.
- Clear installation and update instructions.
- An installation script where practical, particularly for Windows.
- Compatibility with the Paradox launcher and ordinary Steam installations.
- A dedicated testing playset that remains separate from normal campaigns.
- A straightforward process for removing or disabling the mod.

Consider Steam Workshop distribution once the mod is sufficiently stable.

Do not publish the mod publicly, upload it to Steam Workshop, or distribute copyrighted game assets without my explicit authorization.

The mod must not modify the user's base game installation or overwrite existing saves.

## 3. Experimental integrity

The purpose of the testing mod is to observe vanilla HOI4 mechanics under controlled conditions.

It must not inadvertently change the mechanics being tested.

Distinguish clearly between:

- Changes required to establish experimental initial conditions.
- Experimental variables deliberately manipulated.
- Vanilla mechanics being measured.
- Any unavoidable modifications that could affect the results.

For example, a combat experiment may create divisions, assign equipment, position forces and establish a war. It must not change the combat damage formulas simply to make the experiment easier to conduct.

Where the mod must introduce a modifier, event, scripted effect or other intervention, document its purpose and potential influence on the results.

Experimental observations should not be accepted as exactness evidence unless they satisfy the project's existing evidence and audit standards.

## 4. Shared experiment specification

Develop a common, versioned experiment specification that connects:

- The intended experimental question.
- The initial in-game conditions.
- The mod or external setup procedure.
- The corresponding laboratory scenario.
- The predicted outcomes.
- The observations required.
- The analysis and validation procedure.

Reuse the existing laboratory scenario schemas wherever practical.

Each experiment should identify:

- Experiment ID.
- HOI4 game version.
- Enabled DLC and mods.
- Country or countries.
- Starting date.
- Technologies.
- Equipment designs and quantities.
- Division, aircraft or fleet compositions.
- Relevant modifiers and environmental conditions.
- Independent variables.
- Controlled variables.
- Measured outcomes.
- Required number of repetitions where applicable.
- Known limitations.
- Expected owner effort.

The same specification should drive both the laboratory prediction and, to the extent possible, the in-game experimental setup.

Avoid maintaining two independently written scenario descriptions that can silently diverge.

## 5. Automated prediction and evidence collection

Generate laboratory predictions before observing experimental outcomes.

Preserve those predictions and their assumptions so that subsequent calibration cannot be mistaken for independent validation.

Investigate available mechanisms for collecting evidence, including:

- Scripted logging.
- Game logs.
- Save files.
- Periodic scripted observations.
- Console commands.
- Accessible game variables and triggers.
- Debugging facilities.
- External parsing and analysis scripts.

Where direct logging of a required statistic is unavailable, determine whether it can be reconstructed from before-and-after saves or another reliable observation.

Prefer automatic evidence collection over screenshots and manual transcription.

Provide an evidence collection utility that packages only the relevant experimental outputs into a conveniently transferable archive.

Do not collect unrelated personal information, unrelated saves or unnecessary local files.

## 6. Initial experimental catalogue

Create a persistent catalogue of experiments. Map each experiment to the laboratories, optimizers and unresolved mechanics it supports.

### Land combat

| ID | Experiment |
|---|---|
| LAND-001 | Basic infantry-versus-infantry combat |
| LAND-002 | Combat width and reserve reinforcement |
| LAND-003 | Entrenchment effects |
| LAND-004 | Planning bonuses and decay |
| LAND-005 | Terrain and river-crossing effects |
| LAND-006 | Armor and piercing thresholds |
| LAND-007 | Organization and strength damage |
| LAND-008 | Equipment losses and post-combat recovery |
| LAND-009 | Mixed division compositions |
| LAND-010 | Commander and doctrine modifiers |

### Air combat

| ID | Experiment |
|---|---|
| AIR-001 | Identical fighters under symmetric conditions |
| AIR-002 | Air attack and air defense |
| AIR-003 | Speed and agility differences |
| AIR-004 | Numerical superiority |
| AIR-005 | Detection and mission efficiency |
| AIR-006 | Excess-thrust agility |
| AIR-007 | Aircraft attrition and reliability |
| AIR-008 | Sustained air campaigns |

### Combined arms

| ID | Experiment |
|---|---|
| CAS-001 | CAS ground damage without divisional AA |
| CAS-002 | CAS damage mitigation by divisional AA |
| CAS-003 | CAS aircraft losses to divisional AA |
| CAS-004 | Terrain-dependent CAS participation |
| CAS-005 | Air-support combat bonuses |
| CAS-006 | Air superiority effects on land combat |

### Naval combat

| ID | Experiment |
|---|---|
| NAVAL-001 | Symmetric fleet engagement |
| NAVAL-002 | Screening efficiency |
| NAVAL-003 | Fleet positioning |
| NAVAL-004 | Light and heavy attack |
| NAVAL-005 | Torpedo damage |
| NAVAL-006 | Armor and piercing |
| NAVAL-007 | Ship sinking and disengagement |
| NAVAL-008 | Carrier air wings |
| NAVAL-009 | Night and weather effects |

### Industry and research

| ID | Experiment |
|---|---|
| IND-001 | Military factory output |
| IND-002 | Production efficiency growth |
| IND-003 | Production efficiency cap |
| IND-004 | Production line switching and retention |
| IND-005 | Construction speed and modifier stacking |
| IND-006 | Resource shortages |
| IND-007 | Consumer goods and available factories |
| IND-008 | MIO production modifiers |
| RES-001 | Base research speed |
| RES-002 | Ahead-of-time penalties |
| RES-003 | Category-specific research bonuses |
| RES-004 | Research modifier stacking |

These are proposed experiment families, not a requirement to implement every experiment immediately.

Refine, consolidate and expand the catalogue according to existing evidence, technical feasibility and strategic importance.

## 7. Highest-priority validation questions

Prioritize experiments according to expected information gain per unit of owner effort.

The initial priorities should include:

1. **Production and construction discrepancies.** Existing forecasts disagree substantially with observed UK economic data.
2. **Basic land combat outcomes.** Establish whether predicted battle duration, manpower losses, equipment losses and organization changes are reasonably accurate.
3. **CAS damage discrepancy.** Determine whether the additional 40% hit-probability factor used by the archived CAS simulator applies to actual air-to-ground combat.
4. **Fighter combat outcomes.** Establish whether aircraft loss predictions and relative design rankings agree with controlled gameplay.
5. **Naval combat mechanics.** Investigate sinking, disengagement and other important deficiencies in the current expected-damage model.
6. **Research timing.** Resolve the substantial disagreement between modeled and observed research speed.

For the CAS discrepancy, preserve both existing interpretations until sufficient evidence establishes which is more accurate. Do not change certified mechanics solely to match the StratemGames article.

Consider collecting several related observations within a single experimental session rather than requiring separate game launches.

## 8. Statistical validation

Many HOI4 combat outcomes are stochastic.

Do not treat agreement or disagreement in a single battle as sufficient validation of a probabilistic simulator.

Where appropriate:

- Repeat experiments.
- Record random seeds if accessible.
- Control or document variation in initial conditions.
- Compare distributions rather than only individual outcomes.
- Estimate statistical uncertainty.
- Compare organization and strength trajectories.
- Distinguish random variation from systematic prediction errors.

Use deterministic mechanics tests where possible to obtain high information gain with relatively few repetitions.

For example, isolating one modifier or measuring a single daily production tick may require far less gameplay than repeatedly conducting complete wars.

Determine sample sizes according to the uncertainty being investigated and the precision needed.

## 9. Validation result classifications

Extend the existing readiness and evidence systems to distinguish:

- **SOURCE_CONSISTENT:** Agrees with relevant game-file definitions.
- **EXTERNAL_MODEL_CONSISTENT:** Agrees with an independently published calculation or model.
- **EMPIRICALLY_SUPPORTED:** Agrees with controlled observations within stated tolerances.
- **EMPIRICALLY_CONTRADICTED:** Systematically disagrees with controlled observations.
- **INSUFFICIENT_EVIDENCE:** Available observations do not establish agreement or disagreement.
- **VERSION_INCOMPATIBLE:** Evidence or implementation pertains to an incompatible game version.

These classifications may be adapted to the existing terminology.

Empirical support alone does not automatically confer exactness certification. Preserve the existing independent audit requirements.

Maintain separate calibration and validation datasets. Observations used to adjust a model must not also be presented as independent evidence of that adjusted model's accuracy.

## 10. V02 — Game Version Migration Engine

### Objective

Establish a systematic process for maintaining compatibility with HOI4 updates without discarding useful historical work.

The project currently relies substantially on pinned HOI4 1.19.2 data, but my installed game has since updated.

Determine the latest available game version and identify what access to current game files is required. Do not assume that the scheduled development environment has access to my Steam installation.

### Game-data import utility

Develop a utility that can be run against a local HOI4 installation to identify and extract the information required by the project.

The utility should:

- Detect the installed game version.
- Record relevant build identifiers and checksums where accessible.
- Identify relevant game-data files.
- Generate the required compiled data and manifests.
- Calculate source-file hashes.
- Detect missing or unexpectedly changed files.
- Identify enabled or available DLC information where possible.
- Generate a minimal versioned export suitable for the optimizer.

Prefer collecting only the data needed for the project rather than uploading an entire game installation.

Provide clear instructions for running this utility on Windows.

Respect applicable licensing and distribution restrictions. Do not publish proprietary game files, executables or assets.

### Version comparison

Given two supported game-data versions, identify changes affecting:

- Game defines.
- Equipment and battalion statistics.
- Tank, aircraft and ship modules.
- Technologies.
- Doctrines.
- Combat tactics.
- Terrain.
- National focuses and decisions.
- Ideas, laws and modifiers.
- Industrial mechanics.
- Country history.
- Orders of battle.
- Map and logistics data.
- Save-file structure.

Distinguish numerical changes, structural changes, added or removed identifiers, and changes in scripted behavior.

Produce a human-readable and machine-readable migration report.

### Dependency impact analysis

Map changed data and mechanics to affected:

- Calculators.
- Designers.
- Combat simulators.
- Laboratories.
- Optimizers.
- Validation experiments.
- Regression fixtures.
- Campaign planners.

Identify which tests should be repeated after a game update.

Do not invalidate all historical evidence indiscriminately. Conversely, do not assume evidence transfers between versions merely because an implementation still executes successfully.

## 11. Version-aware evidence and simulation

Associate every relevant data export, scenario, prediction, observation and validation result with a game version.

Where practical, also record:

- Build checksum.
- DLC configuration.
- Enabled mods.
- Simulator version.
- Repository commit.
- Game-data manifest identity.

Preserve the existing 1.19.2 certified artifacts and evidence.

Support multiple game-data versions rather than overwriting the previous version whenever HOI4 updates.

If a mechanic is unchanged in the available game files, historical evidence may remain useful, but this does not prove that executable behavior is unchanged.

When a version mismatch could affect a result, disclose it prominently.

Where appropriate, prevent incompatible scenarios, datasets and simulator assumptions from being silently combined.

## 12. Compatibility with older saves

Investigate whether historical saves can still be opened through supported Steam rollback options.

Document the procedure if available, but do not require me to revert my normal HOI4 installation whenever the project needs evidence.

Never modify an original evidence save to force compatibility with a newer game version.

If an older save cannot be reopened, preserve it and its existing observations as historical evidence.

Use the testing harness to produce new controlled evidence on currently supported versions.

## 13. Development environment constraints

The scheduled Claude environment may not have access to:

- My local computer.
- My Steam account.
- An installed HOI4 executable.
- The newest game files.
- A graphical environment capable of launching HOI4.

Explicitly establish which capabilities are available.

Do not claim that a mod works in the actual game merely because its files were generated or pass static checks.

Separate:

1. Static script and data validation.
2. Mod installation validation.
3. Successful execution in HOI4.
4. Successful evidence collection.
5. Successful empirical validation of the associated model.

If the actual executable cannot be launched autonomously, develop the harness as far as possible and prepare a minimal, well-documented owner smoke test.

Where local external automation is appropriate, investigate safe and transparent approaches that I can run voluntarily on my own machine.

Do not install software, manipulate my Steam account, change my local installation, or run unattended local automation without my explicit authorization.

## 14. Initial usable deliverables

Do not attempt to build the entire validation system before delivering anything useful.

### V01 initial release

Aim for a minimal testing mod and collection workflow that supports at least:

- One controlled industrial experiment.
- One controlled land combat experiment.
- One controlled air or CAS experiment, if technically feasible.
- Corresponding pre-generated laboratory predictions.
- Clear execution instructions.
- A repeatable evidence collection procedure.
- Automated comparison between predicted and observed values.

It is acceptable for an initial release to require some manual interaction.

The immediate goal is to demonstrate the complete evidence loop rather than implement dozens of unfinished experimental scenarios.

### V02 initial release

Aim for:

- A Windows-compatible game-data import utility.
- Version detection and source manifests.
- A comparison between the existing 1.19.2 data and a newer version once available.
- An impact report identifying affected mechanics and tests.
- A safe process for preserving existing versioned datasets.

## 15. Integration with autonomous development

Add V01 and V02 to the modular roadmap as cross-cutting foundational projects.

V01 supports validation of all laboratories, designers, optimizers and campaign simulators.

V02 supports compatibility and evidence integrity across the entire project.

The autonomous planner should:

- Audit existing experiment and version-management infrastructure.
- Reuse existing evidence collection, save parsing, game-data compilation and validation tools.
- Identify the smallest useful initial deliverables.
- Create appropriately sized atomic implementation tasks.
- Prioritize tasks according to expected user-facing value, evidence value and dependencies.
- Integrate the tasks into the current queue without unnecessarily abandoning productive laboratory development.
- Maintain a clear record of what requires owner participation and what can proceed independently.

The autonomous worker should report what can actually be executed, what remains untested in HOI4, and what owner intervention is necessary.

Do not introduce a new blocking dependency that pauses all development until I run the testing mod or supply updated game files.

## 16. Readiness criteria

Track readiness separately for:

- Mod generation.
- Installation.
- In-game execution.
- Experimental setup reproducibility.
- Evidence collection.
- Automated prediction comparison.
- Model validation.
- Game-version detection.
- Data migration.
- Validation impact analysis.

A working mod directory is not, by itself, a completed empirical validation harness.

A successful experimental run is not, by itself, proof that the simulator is accurate.

A new game-data export is not, by itself, proof that the optimizer supports the new game version.

## 17. Immediate action

Upon receiving this directive:

1. Review the current repository for reusable experimental, modding, save-parsing and game-data infrastructure.
2. Investigate the technical feasibility of an HOI4 testing mod and automated evidence collection using available game scripting and external tools.
3. Add V01 and V02 to the product roadmap.
4. Establish their initial deliverables, dependencies and readiness criteria.
5. Reprioritize the autonomous development queue appropriately.
6. Begin substantive implementation of the highest-value feasible increments.
7. Prepare a concise owner-facing guide when the first testable mod or data-import utility becomes available.

Update the persistent scheduled planner and worker instructions so that these requirements survive future autonomous sessions.

Keep the existing automation cadence, spending restrictions, exactness protections and non-blocking evidence policy unchanged unless I explicitly authorize otherwise.

**The governing principle is to maximize reliable empirical evidence per minute of owner effort, while preserving continuous autonomous development and maintaining compatibility across HOI4 versions.**