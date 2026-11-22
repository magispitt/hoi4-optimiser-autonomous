
# v0.61 rolling political boundary

A political-law action can now occur while another focus remains active: Strategic advances to the exact affordable/legal date, applies the law, preserves the active-focus continuation, and hands the changed country modifier state to Force. The UK proof reaches Limited Conscription on 1936-05-30 while `ENG_prepare_for_the_inevitable` is in progress, then resumes that focus to 1936-06-24. This is the political analogue of the mid-focus Research/construction pauses proved earlier.


# Rolling autonomous country policy — v0.52

Target: HOI4 1.19.2.

## Why v0.52 exists

The v0.51 UK acceptance used a Cartesian *opening package*:

`2 focus options × 2 research schedules × 2 trade-law choices × 3 construction choices × 2 production choices = 48 policies`.

That did **not** mean two individual technologies. Each research option was a complete four-slot opening schedule for Britain. It did mean, however, that only one opening focus was selected for the bounded one-year plan and no new focus was generated when that focus completed.

v0.52 begins replacing that one-shot structure with rolling decisions.

## Current rolling mechanic: national focus

`RollingFocusCountryPolicyEngine` carries the exact terminal strategic country state and strategic markers after each selected focus. At the completion boundary it:

1. inspects the exact completed-focus state;
2. regenerates source-legal focuses under the existing StrategicTransitionEngine legality owner;
3. selects one child focus;
4. advances only that one focus from the boundary state;
5. carries the resulting exact country/marker state into the next decision.

Earlier focus history is not replayed merely to discover later legality.

This is a computational continuation boundary, not an approximation or a state-symmetry assumption.

## Frozen UK breadth

For source-backed Britain beginning 1936-01-01, with all proven focus choices retained at the first three focus decisions, the exact path counts are:

- depth 1: **3** legal opening focuses;
- depth 2: **8** legal two-focus histories;
- depth 3: **23** legal three-focus histories.

The v0.51 bounded opening axes remain:

- 2 complete four-slot research schedules;
- 2 trade-law choices;
- 3 construction choices;
- 2 production choices.

Therefore the declared combined v0.52 universe is:

`23 × 2 × 2 × 3 × 2 = 552 policies`.

This number is a **declared composition universe**, not an evaluated 552-policy frontier. v0.52 freezes focus generation and focus-state continuation only. Research, construction and production are not yet regenerated at their own completion boundaries.

Frozen combined universe: `countryuniverse-026491b822d1c803eee219d1`.
Frozen focus-generation audit: `rollingfocusaudit-7da69102e3c30827bc48ec73`.

## Exact resume proof

Representative path:

`Limited Rearmament -> Motorized Army -> Tank Focus`.

Running all three focuses uninterrupted and running the first focus, serializing its terminal state, then resuming the remaining two focuses produce identical terminal country-state and strategic-marker hashes.

Frozen proof: `rollingfocusresume-25ba606c81760365221c8813`.

## What is still missing

The project is **not** yet a continuously acting 1936-1945 country optimiser.

The next exact continuation owners required are:

1. Research: when a slot finishes a technology, regenerate legal next technologies and resume active/saved-day state without replay.
2. Macro construction: when a building finishes, regenerate legal sites/buildings from exact current factories, slots, infrastructure and resource/energy state.
3. Production: at explicit reallocation/model-switch boundaries, regenerate legal lines while preserving validated efficiency/stockpile continuation.
4. Force: carry training/deployment/manpower/equipment state through those same dated boundaries.
5. Then combine the rolling axes with future-state-safe exact merging/factorization.

The strategic-focus proof is deliberately first because it is the cleanest full example of the desired architecture.

