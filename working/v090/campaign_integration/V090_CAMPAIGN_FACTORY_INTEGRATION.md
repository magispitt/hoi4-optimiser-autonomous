# v0.90 Campaign factory owner — revised HUB interface handoff

**Status:** Campaign-only additive integration; **NOT a v0.90 release**, not a new accepted real-game transition, and not v0.91. **Certified predecessor**: `v089dateturn-db55ea810ebe06c4e8ca1891452c71d142c9bb4a14e58841e2a121aca438167d`.

## 1. Interface binding (final Chat 3 HUB patch)

The only Macro binding is `src/hoi4_campaign_orchestrator/macro_factory_bridge_v090.py`:

```python
from hoi4_shared_context import macro_factory_owner
macro_factory_owner.create_factory_owner_state(payload, *, authoritative_modifier_ledger=None)
macro_factory_owner.import_decoded_midnight_factory_observation(observation, *, authoritative_modifier_ledger=None)
macro_factory_owner.advance_unchanged_assignment_date_turn(owner)
macro_factory_owner.advance_post_turn_factory_housekeeping(owner)
```

The constructor/import returns **`FactoryOwnerImportResult`** with `status`, `exactness_class`, `owner_state`, `blocker_reason`, `events`, and `.fingerprint` obtained from the actual owner. **`MacroFactoryOwnerState.to_dict()`** is the complete canonical checkpoint. Date-turn and post-turn calls return **`MacroFactoryOwnerTransition`**, including `phase`, `mutations`, `events`, and before/after owner fingerprints. A blocked import/transition returns no after-owner; the original Shared blocker is passed unchanged. Campaign neither instantiates Shared dataclasses nor calculates a Shared fingerprint or Macro equation.

Canonical owner lines contain `equipment_model_id`, `equipment_identity`, `line_provenance_id`, `efficiencies`, `active_factories`, `requested_factories`, `efficiency_cap_percent`, `efficiency_gain_factor`, `start_efficiency_percent`, `saved_speed_before`. Owner also contains complete `capacity`, `source_provenance`, and the Shared-generated full-length `macrofactoryowner-...` fingerprint. Older provisional `equipment_id` and `factory_efficiencies` are accepted only at the **decoded observation input**, not in the canonical checkpoint.

## 2. Authoritative observation / capture shape

`factory_capture_v090.capture_existing_midnight_save()` consumes the already supplied 1940.3.8.24 raw ENG save through the **pinned Rakaly 0.8.19 Linux-musl** decoder. It checks accepted raw save SHA `9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3`, accepted root SHA/fingerprint, source receipt and raw label. Its `persist_melt_path` is consumed by the existing v0.89 `build_save_rooted_playalong_owner` importer; no novel state aggregation is added to Campaign.

The resulting Shared **observation**, not an already-built owner, has:

- `source_provenance`: game version, `ENG`, serialized label, accepted raw save SHA, accepted v0.89 root fingerprint, canonical `ironmansaveimport-...` receipt fingerprint, pinned decoder executable SHA, and `AUTHORITATIVE_PINNED_DECODER_SAVE` evidence class;
- `lines`: the **15 actual decoded MIL rows**, each with source `equipment_id`, active/queued/requested counts, **all 150 ordered factory-efficiency slots**, saved speed, progress, cost, priority;
- `equipment_models`: the already decoded, receipt-verified equipment registry for the 15 referenced models, with source model records, not invented model identities;
- `factory_counts`: the existing certified Save & State `macro_owner.factory_counts` containing **38 healthy controlled MIL, 43 CIV, 22 dockyards** and independently observed assigned MIL/CIV/dockyard counts.

Campaign checks **15 lines / 50 active MIL / 2,250 slots**, expected equipment models and root line IDs, stable saved counter fields and active/requested/queued coverage. Shared derives all provenance/identity/capacity records; Campaign does **not** manufacture source provenance IDs, cap/gain/start fields, GUI categories, or a five-MIL capacity explanation.

The `DAILY_TICK_MECHANICS_REPORT.md` remains evidence only: 43 active gains, seven apparently capped active slots, 2,199 ordinary-unused `25→24→25` changes and the queued line-1629 exception. Those observations **do not certify** the unknown cap/gain/start contributors.

### Source gate and honest real-root result

The present execution environment contains the raw midnight save but **not** the pinned Rakaly executable or its preverified complete 2,250-slot decoded observation. The real-save integration test therefore **source-gates to SKIP**. A second explicitly marked synthetic decoder-plumbing test successfully calls the **actual Shared importer** with a complete observation shape and no modifier ledger, receiving the unchanged Shared blocker `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` and a null owner. This tests the code contract, **not** a claim of a completed real-save decode. Once the preexisting pinned executable is available, the real-root source gate exercises the actual decoded path, expecting the same blocker. **No new gameplay saves are required or requested.**

## 3. Trusted modifier ledger dependency

The production Campaign constructor accepts **no** arbitrary `authoritative_modifier_ledger` parameter. The private, code-owned `_trusted_pre_turn_modifier_ledger(root, capture)` extension point currently always returns **`None`**. Only an independently accepted source/effects resolver, in a future reviewed binding, may populate that dependency. Its pre-state evidence must cover country, technology, laws/ideas, dynamic modifiers, MIO and line-specific effects with no unknown contributors. There is no fallback to empty modifier lists, after-state curve fitting, apparent caps, fabricated source IDs or caller booleans.

Consequently the **accepted current real ENG root is blocked before factory-efficiency mutation** by `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` whenever a verified decoded observation reaches Shared. No synthetic replacement owner is created. Tests use a `TEST_FIXTURE_PARTIAL` fake ledger **only inside the bridge and explicitly mocked private interface harness**, never as a production resolver. Such a harness may exercise the factory owner transitions in memory, but the serialized Campaign evidence class stays `TEST_FIXTURE_PARTIAL`, the **whole Campaign exactness remains `UNRESOLVED_FAIL_CLOSED` at every stage**, and no legal player action is exposed. Ordinary `partial_fixture_for_tests` captures cannot authorize Campaign execution.

## 4. Chronology, exactness and audit

Chronology:

1. v0.89 accepted `1940.3.8.24` PRE_DATE_TURN root, including frozen root-specific exactness predicate;
2. unchanged certified v0.89 Research/Strategic/Macro gross-output date-turn owner APIs, no duplicate arithmetic;
3. Shared factory-owner **unchanged-assignment DATE_TURN** candidate only if a trusted imported owner exists;
4. Campaign owner reconciliation, complete body/fingerprint continuity, audit of all Shared mutations/events;
5. certified v0.89 permitted 1→2 research lock housekeeping;
6. **Shared `advance_post_turn_factory_housekeeping()`** on the successful trusted date-turn owner only, with its before/after fingerprints, ordinary-unused restoration, queued-slot hold and event/mutation audit;
7. **stop** before unresolved whole-state post-turn dependencies.

Confidence is **two-dimensional**:

| Boundary | Confidence |
|---|---|
| v0.89 owner rows from frozen certified root (factory disabled) | unchanged `BOUNDED_ROOT_EXACT` under old predicate |
| pre-date factory owner from accepted observation + trusted ledger | `OBSERVED_EXACT` owner input only |
| successful factory date-turn or factory housekeeping owner slice | `BOUNDED_EXECUTABLE_CANDIDATE`, never root-exact |
| missing ledger, decoder, Shared API, invalid/tampered owner | `UNRESOLVED_FAIL_CLOSED` |
| **whole Campaign continuation through `.2` even with successful candidate factory slice** | **`UNRESOLVED_FAIL_CLOSED`** (speed-cache, activation/allocation, stock routing etc.) |

Both owner and whole confidence are serialized separately. Unresolved capacity aggregation (`FACTORY_CAPACITY_UNRESOLVED`), reassignment, model switching, production absolute speed cache, automatic MIL/new-factory allocation, stock routing and remaining Force/Air/dockyard boundaries remain explicit. Nothing treats simulated slots as real equipment stock or advances Force/Air.

## 5. Checkpoint authenticity beyond canonical body hashes

`V090State.from_mapping()` checks the *outer* Campaign fingerprint; the bridge reimports Shared canonical owner checkpoints, verifying the **owner-body** fingerprint. **Neither is treated as proof of root authenticity.** On **each** `execute_date_turn` and `execute_housekeeping` / checkpoint resume, Campaign independently rederives the expected phase by replaying from the captured, verified pre-turn source through Shared's actual import, date-turn and housekeeping calls. It compares complete v0.89 phase state, Macro owner body, Macro fingerprint, exactness, audit, blockers and source receipt. A tamper that changes an efficiency slot or cap/gain field and recomputes both Shared and Campaign hashes is still rejected by the **trusted predecessor chain**. The pre-existing ISSUE-0057 v0.89 exact-root predicate is unchanged.

## 6. Validation and files changed

The following are additive Campaign-only files (nothing rewritten in the certified tree):

1. `src/hoi4_campaign_orchestrator/date_turn_v090.py` — phase composition/replay, exactness, blockers, audit, post-turn.
2. `src/hoi4_campaign_orchestrator/macro_factory_bridge_v090.py` — **sole final Shared API adapter**.
3. `src/hoi4_campaign_orchestrator/factory_capture_v090.py` — verified decoded observation envelope and coverage.
4. `tests/test_v090_campaign_factory_integration.py` — real Shared API / synthetic interface / accepted root controls / tamper / source gate.
5. `V090_CAMPAIGN_FACTORY_INTEGRATION.md` — this handoff.

Validation results are recorded in the accompanying final return. All **571** certified inherited Campaign SOURCE_MANIFEST payloads and the SOURCE_MANIFEST itself remain byte-identical to their pristine v0.89 counterparts; the certified v0.89 acceptance/frozen outputs remain unchanged. The accepted Chat 3 Shared patch is applied only to a **test workspace** and not repackaged here.

**Hard boundary: the Campaign implementation contains ZERO Macro factory-efficiency, factory-capacity, reassignment, production-speed or stock-routing equations.** No frozen designer/simulator is edited. No v0.90 release archive/manifest is emitted, no new save harvesting is requested, and v0.91 is not started.
