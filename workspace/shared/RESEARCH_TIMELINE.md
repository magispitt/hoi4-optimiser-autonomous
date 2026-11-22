# Research Timeline v0.4 — exact active-task continuation

v0.4 makes dynamic research resumable at arbitrary campaign event boundaries. ``continuation_state`` now carries in-progress task progress, original start date, saved-days use, bonus/ahead semantics, bonus-use counts, task-level research-speed/MIO metadata, researched capabilities, and an exact next date. A resumed request must preserve the active technology in the same slot; replacement/cancellation is fail-closed. One-shot and split/resumed regression cases match exactly, including a mid-task country research-speed modifier change.

The research-time arithmetic itself remains ``SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING``; v0.4 changes continuity/state ownership, not the formula.

---

# Research / Capability Timeline Oracle v0.3

Target: HOI4 1.19.2. Packaged with Shared Context v0.8.

The oracle evaluates an explicit research schedule. It does not choose the schedule.

## Continuity
Dynamic simulation preserves active task progress, saved research days, consumed research bonuses, completed technologies and dated capability unlocks across country-state changes. New research slots do not retroactively accumulate saved days.

## MIO research handoff
A task may specify:
- `mio_organization_id` — audit identity supplied by the campaign progression layer;
- `research_speed_factor_addition` — explicit additive research-speed factor already source-resolved by that layer.

The Research Oracle applies that factor through its normal rate calculation and records it on the completion row. It does not decide whether the MIO is legal, selected, funded or applicable; those are campaign-progression legality concerns.

Completed rows also expose `research_cost_factor`, allowing the campaign layer to apply source-defined MIO funds-per-research-cost without reproducing research arithmetic.

## Confidence
Technology definitions/start years/unlocks and source modifier values are source-backed. Daily research timing arithmetic remains `SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING`.
