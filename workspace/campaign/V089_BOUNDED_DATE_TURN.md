# v0.89 bounded phase-aware date-turn executable subset

## HUB root-identity / exactness-promotion repair

The v0.89 acceptance remains provenance-bound to the already accepted Shared complete-source package and now additionally binds `BOUNDED_ROOT_EXACT` to one frozen real pre-date-turn root. `V089BoundedDateTurnRoot` rejects roots whose raw-save SHA, recomputed short root fingerprint, or full canonical root payload SHA-256 differ from the accepted fixture. The promotion path independently rechecks the same accepted-root predicate, so a caller boolean cannot make an arbitrary executable owner result root-exact. Shared is unchanged by this repair.

Accepted root identities:
- raw save SHA-256: `9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3`;
- recomputed root fingerprint: `v089root-c4adae098e248ab9a4268427`;
- canonical root payload SHA-256: `c4adae098e248ab9a4268427585caceb0dc183739243143df823459fa02e634e`.


Target: HOI4 1.19.2. Predecessor: `v088savestate-39214d4a5c3fb3c5a35c8bae35382617c644fdb5e3bc351edd048346aa0eaca1`.

Acceptance: `v089dateturn-db55ea810ebe06c4e8ca1891452c71d142c9bb4a14e58841e2a121aca438167d`.

v0.89 adds only the bounded ENG midnight-root phase slice proved by the four-save series. Campaign owns chronology, phase dispatch, reconciliation, blocker propagation and persistence. Shared Research, Strategic and Macro date-turn owner APIs own their arithmetic. Campaign does not reproduce those equations.

## Executable phases

1. authoritative pre-date-turn root `1940.3.8.24` (normalized 1940-03-08 23:00);
2. `DATE_TURN_BATCH` to `1940.3.9.1`:
   - four supported active research slots;
   - `tizard_mission_focus` 57 -> 58;
   - three construction counters using saved pre-gain speed;
   - fifteen MIL discrete completion/remainder transitions using saved pre-gain speed/cost;
   - two active naval progress rows plus line 1199 zero-active/queued nonprogress;
3. Campaign reconciliation and blocker/event recording;
4. `POST_TURN_HOUSEKEEPING` to `1940.3.9.2`: clear only the four transient research MIO locks;
5. stop before unsupported automatic mechanics.

Owner arithmetic remains `BOUNDED_EXECUTABLE_CANDIDATE`. Campaign promotes a successful owner row to `BOUNDED_ROOT_EXACT` only when the engine's root independently verifies against the accepted raw-save SHA and canonical root identity. Any altered Research, focus, construction, MIL, naval, raw-save or evidence input ceases to be the accepted exact root; current v0.89 constructor policy rejects it outright. The promotion path repeats the eligibility check as defence in depth. No broader arbitrary-root or daily-engine exactness is claimed.

## Explicit unresolved surfaces

Radar remains `RADAR_BASIC_RESEARCH_BINDING_UNRESOLVED`; the source-supported `1.25 * 0.02 = 0.025` residual is evidence only. Political power and country XP remain unresolved. Production-efficiency restoration, speed-cache recomputation, automatic dockyard allocation, stock routing/conservation destinations, Force daily mutation and Air daily mutation remain fail-closed. Research/focus completion boundaries stop without completion effects/refill. Construction or ship completion is likewise a boundary.

## Acceptance

`24 -> 1` has zero mismatch for every implemented dependency: four research progress/metadata/MIO/design-team/lock rows, focus progress, three construction lines, all fifteen MIL completion/remainder cases, both active naval lines and the inactive/queued naval nonprogress case. Gross MIL completion events are emitted without direct stockpile mutation.

`1 -> 2` has zero mismatch for implemented dependencies: there is no second research/focus/output increment and all four supported transient research locks clear. Unsupported post-turn mechanics remain outside executable mutation.

Direct execution, phase-split execution and export/resume produce the same terminal canonical state `v089state-3de169e8108b67508e344dfd`. Schema-2, stale-root, foreign-root, mixed-schema and deterministic-serialization gates remain enforced.


## Root-tamper regression gate

HOI4-ISSUE-0057 is fixed by named regressions for the canonical root, all-zero raw SHA, Research saved-effective-points tamper, construction progress tamper, MIL and naval tamper, focus tamper, evidence tamper, and post-admission nested-root mutation. Every altered-root path emits zero `BOUNDED_ROOT_EXACT` rows. The canonical 24→1 and 1→2 mechanics, 30 exact rows, direct/split/export-resume equivalence, and terminal `v089state-3de169e8108b67508e344dfd` remain unchanged.
