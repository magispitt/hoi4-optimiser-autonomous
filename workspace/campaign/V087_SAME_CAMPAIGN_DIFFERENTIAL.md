# v0.87 — same-campaign differential validation and tick-aligned executable slice

Status: **STABLE**

v0.87 imports three SHA-bound real ENG Ironman observations from one HOI4 1.19.2 campaign, compares every mapped field over the two controlled intervals, preserves a failed v0.86 prediction as a correctness diagnostic, and replaces that prediction with a one-hour tick-aligned transition that matches the real +1-hour save on every declared dependency.

The stable acceptance is `v087threepointacceptance-34a59dfe009d603a0dc99e9b68acf446d26fb814e6cefcd496a6106ea77b3c59`.

## Exactness boundary

- **BYTE-EXACT / DECODE-EXACT:** each raw and melted fixture is SHA-bound to the pinned Rakaly 0.8.19 import path.
- **OBSERVED-EXACT:** mapped values describe state serialized at a real save boundary.
- **EXACT:** each interval comparator walks every mapped leaf and retains changed and unchanged rows.
- **OBSERVED_EXECUTABLE_DIFFERENTIAL_VALIDATED:** the corrected represented transition has been independently compared with the later real save and matches on its declared dependency surface.
- **DERIVED-EXACT:** canonical identities, same-campaign proof and tick-aligned endpoint arithmetic follow from the bound inputs.
- **PARETO-EXACT:** the sole action is the complete nondominated frontier of the declared one-action universe.
- **BOUNDED:** the executable claim covers only 1940-03-07 14:00→15:00, the listed dependency surface and retain-observed-orders action.
- **HEURISTIC:** none.

This does not claim whole-game executable parity or a predictable 24-hour wartime transition.

## Three real observations

| Point | Raw bytes / SHA-256 | Melt bytes / SHA-256 | Canonical identity |
| --- | --- | --- | --- |
| baseline | 47,359,352 / `82af8d45b99e6074c682cb3a03dd1fc0c06c9966b354839b83fd78da7ee66948` | 71,278,723 / `a43267938b9f67d2bc0a4cbe1741653bc27d4c9678e4c67b56ea08663e6d0a68` | `ironmansaveimport-ca295334da02de66a69ff014`; 1940-03-07 hour 14 |
| +1 hour | 47,218,353 / `f3638b52ea731701e4f2175ff4410d80ada2e20133eaf80a713ca5d1f256b730` | 70,901,123 / `799cce1450138f05db6d5d5c568b45e224f2652a371de93ab28f26307b547181` | `ironmansaveimport-f767b223543884624b7b1369`; owner `playalongownerstate-ddaddc497ac7d049d22731ca`; 1940-03-07 hour 15 |
| +25 hours | 47,558,317 / `bdb75ab917ffef47139ce908a6fbb38b04afd28b58f9aae9aadf4e84a85a27d0` | 71,492,374 / `a8220ba158888bd73c8bcc0c50f49db7a579c1ce4ef78b1c0e82cd4e0862132a` | `ironmansaveimport-98ae6d1f415ee7e9367d7960`; owner `playalongownerstate-7e7fb8f5d394803dd3b1e1e8`; 1940-03-08 hour 15 |

All three are genuine `HOI4bin5`, ENG, `Operation Postern v1.19.2.0.a729 (d245)`. Each pair has campaign fingerprint `campaign-e164d407503071857bb233c4`, game UUID `d874a282-a95c-46d9-88d6-48ba00c2a80e`, seed 1737147840, matching build/save/DLC fields and increasing sessions 48578→48705→48796. The decoded intervals are exactly one and 24 hours.

The +1 save was decoded independently twice, parsed again from a separately persisted melt, and round-tripped through both receipt and owner types with identical canonical output. Baseline and +25 retain their previously accepted deterministic import evidence.

## v0.86 prediction diagnostic and v0.87 correction

The frozen v0.86 engine advanced progress continuously over the first hour. The real +1 observation keeps every asserted progress counter unchanged. Its timestamp is correct but 25 fields disagree:

### Research

| Project | v0.86 predicted | observed |
| --- | ---: | ---: |
| `fire_control_methods_3` | 205.8558333333333333333333333333333 | 205.8 |
| `tech_logistics_company2` | 97.07666666666666666666666666666667 | 97.0 |
| `magnetic_detonator` | 20.63583333333333333333333333333333 | 20.58 |
| `mechanised_infantry` | 88.85625 | 88.78 |
| `centimetric_radar` | 12.69214375 | 12.58725 |

### Construction

| Line | v0.86 predicted | observed |
| --- | ---: | ---: |
| 2696 | 3506.375 | 3495.75 |
| 3136 | 2386.46 | 2378.71 |
| 3137 | 1263.4 | 1257.2 |

### Production

| Line | v0.86 predicted | observed |
| --- | ---: | ---: |
| military:9 | 0.4183735715132124659319824623770589 | 0.01763 |
| military:10 | 1.091962779209621993127147766323024 | 1.03645 |
| military:11 | 0.577235 | 0.51536 |
| military:12 | 2.459406998175182481751824817518248 | 2.41142 |
| military:13 | 0.4485615 | 0.21917 |
| military:14 | 2.057314285714285714285714285714286 | 1.9866 |
| military:15 | 6.868896902937420178799489144316731 | 6.8612 |
| military:16 | 13.73804581395348837209302325581395 | 13.73229 |
| military:334 | 12.34779149305555555555555555555556 | 12.29561 |
| military:363 | 11.0528963030303030303030303030303 | 11.04511 |
| military:364 | 23.63359401666666666666666666666667 | 23.61142 |
| military:380 | 23.52566966292134831460674157303371 | 23.5164 |
| military:706 | 0.7243028154148257241040746195385371 | 0.53133 |
| military:1629 | 62.893775 | 62.87447 |
| military:1630 | 9.718278935349940688018979833926453 | 9.54431 |
| naval:718 | 580.8763285024154589371980676328502 | 580.875 |
| naval:972 | 777.0012334258402713536848596978107 | 777.0 |

v0.87 keeps the historical v0.86 code and fingerprints intact as predecessor evidence. `ExactObservedTickAlignedSliceEngine` supersedes it for current advice. It rebuilds the one-hour endpoint from the immutable observed root, advances the timestamp, and preserves the declared research/construction/production counters. The result matches the real +1 owner with zero mismatches. Direct one-hour and two resumed half-hour paths produce identical terminal `saverootedslice-3f940908f0acdf5c949eee0c`; search identity is `observedtickalignedsearch-94c8452e50570cec6cb84bb8ccbd76d545a907d3e391d2b895d61c29ff1b48a4`.

## Complete interval differentials

Baseline→+1 compares 9,692 mapped rows: 9,614 identical; 42 automatic discrete; 29 continuous numeric; two rate/factor; five provenance; zero player-action, completion, creation, deletion, ordering or unresolved rows. Fingerprint: `savemappeddiff-d2a056860e22d41f92f2f5203d62dcadc410b1db58a4687ca4a080869fac8d29`.

+1→+25 compares 9,696 rows: 9,454 identical; 142 continuous numeric; 54 rate/factor; 29 automatic discrete; eight creations; four deletions; five provenance; zero player-action, completion, ordering or unresolved rows. Fingerprint: `savemappeddiff-531375f354869120bd594c8636f025413a4ba7c39ec7b63d3aadea8e1924059d`.

The earlier baseline→+25 artifact remains `savemappeddiff-9233ceff93bb27a325be25958e4fe0a445e98cdc7ab3191661db2b475129b5a2` and is retained as supporting evidence.

`executing_mission` is classified as automatic runtime activity. Seventeen air-superiority wings report an executing mission at 14:00, none at 15:00, and the same execution again at next-day 15:00 while their assigned mission type and region do not change. Treating this field as a player order was a comparator classification defect corrected before release.

## Established and unresolved tick semantics

The one-hour pair proves that all five research, ten construction and eighteen production progress counters are unchanged from 14:00 to 15:00. The next 24-hour interval crosses a daily boundary.

The three active construction lines advance by exactly their +1 save speeds: line 2696 +255, line 3136 +186, line 3137 +148.8. This identifies daily construction serialization for this observation.

Research deltas do not equal the mapped `effective_daily_points`: observed deltas are 2.94, 1.94, 2.94, 1.93 and 2.54245 while mapped values are 1.34, 1.84, 1.34, 1.83 and 2.51745. Production counters advance or wrap while efficiency arrays and speeds change, and do not follow the v0.86 continuous formula. These fields need a source-backed daily owner before a 24-hour prediction can be claimed.

The 24-hour interval also contains wartime Force reinforcement, equipment, strength, supply, fuel, XP and operational-air changes. A later observation may supersede stale advice, but these effects are not converted into deterministic future mechanics.

The maximum externally validated exact horizon is therefore **one hour**. HOI4-ISSUE-0052 is partially fixed for that endpoint and remains open for longer horizons.

## Factory capacity

The +1 save adds a third save-side observation of 38 healthy state MIL, 43 healthy state CIV and 22 healthy dockyards, with no represented damage and no ENG-controlled foreign-owned state factories. It contains the same subject state totals. No +1 GUI screenshot was supplied, so no new UI total is invented.

The two screenshot-bound observations remain 37 Owned MIL, +8 Subject Relations and 50 total MIL; 38 Owned CIV, +10 Subject Relations, +9 trade and 62 total CIV. Source-backed non-core/compliance arithmetic makes the raw 38→GUI 37 military discrepancy consistent with integer observation, although executable aggregation/rounding is not proven. Audited explicit subject modifiers yield 6.75 MIL and 5.25 CIV before unresolved runtime defaults and aggregation; the GUI independently observes +8 and +10.

Five military factories remain unexplained: `50 - 37 - 8 = 5`. The visible civilian categories also leave five. HOI4-ISSUE-0051 remains `OPEN_PARTIALLY_RECONCILED_FAIL_CLOSED`; factory reallocation is illegal and its action menu is empty.

## Practical action and remaining boundaries

The real action menu still contains exactly `continue:retain-observed-orders:one-hour`. One continuation is evaluated and one Pareto survivor returned. Advice is valid only until the next observation boundary, at which point the later canonical save root supersedes stale advice.

HOI4-ISSUE-0049 remains fixed for observed operational air and open for prediction of reinforcement, transfer, exercise, accidents, XP/readiness and combat. HOI4-ISSUE-0042 remains `NO_MODEL_SWITCH`. HOI4-ISSUE-0036 remains open and the unsafe historical broad cache stays disabled.

Tokens `0x0000`, `0x3f75` and `0x49d0` remain unnamed, identity-carried and fail-closed. Their structures are unchanged across all three roots and remain immaterial only to this declared one-hour dependency surface.

HOI4-ISSUE-0053 records the v0.86 continuous-within-hour counter defect and is fixed by the current tick-aligned engine without rewriting the predecessor artifact.

## Next tranche

The best next step is a controlled daily-tick micro-series around midnight, with paused saves immediately before and after the tick and no player actions. That experiment should isolate research bonus/MIO accounting, production output wrapping, efficiency update ordering, strategic daily gains and automatic factory allocation before any longer exact horizon is exposed. Factory-capacity work should separately obtain authoritative runtime aggregation evidence for the unexplained five factories.

## Validation

The stable portable barrier is **626 PASS / 60 source-gated SKIP / 0 FAIL**. The first complete run produced 620 pass, 60 skip and six identical missing-fixture failures; restoring the unchanged compact-data workspace alias made those six affected tests pass. All 18 focused v0.87 portable tests pass.

Five v0.87 source gates are accepted: the four currently available raw/melt interval gates pass, while the screenshot/source binding gate remains accepted from its earlier successful execution against the exact frozen image hashes and is source-gated when those external PNG paths are absent. No historical 46,512-continuation benchmark was rerun; its accepted v0.81 result remains unchanged.
