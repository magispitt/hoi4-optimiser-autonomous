# CAS x2.5 check and directive scenario 7

PLANNING_APPROXIMATION: not exactness evidence. Regenerate: `python -m tools.approx.cas_check --write`.

## The x2.5 factor

Source page: https://stratemgames.space/en/hearts-of-iron-iv/clusters/everything-about-air/complete-air-guide/air-basics/how-does-close-air-support-work (retrieved 2026-12-13; no game version stated).

100 CAS, ground attack 16, full efficiency, two day sorties and one night sortie:

| Damage per day | Page | Certified kernel | Kernel without the hit chance |
|---|---|---|---|
| Strength, no anti-air | 17.64 | 7.06 | 17.64 |
| Organisation, no anti-air | 35.28 | 14.11 | 35.28 |
| Strength, 25 air attack | 12.13 | - | 12.13 |
| Planes lost to divisions, 25 air attack | 1.31 | 1.31 | 1.31 |

Factor: 2.50. It is the kernel's 0.40 hit chance, which equals 1 - CHANCE_TO_AVOID_HIT_AT_NO_DEF (60%) from `common/defines/00_defines.lua` line 921. That define is in the land-combat section. The kernel applies it to air-to-ground attacks by analogy (SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING); the game files do not say whether the engine does.

Verdict: **unresolved, speculative**. Neither reading is proven. The certified kernel is unchanged and stays the default; `no_hit_factor` is offered for sensitivity. The open question is in `CAPTURE_BACKLOG.json`.

## Scenario 7: CAS against divisional anti-air

`land_scenarios/cas_vs_divisional_aa_1940.json`: 5 GER 9/1 (with 200 CAS where on) attack 4 FRA 9-infantry divisions on plains; expected-value engine; the anti-air company is added or removed from the French template.

| FRA anti-air | CAS | Outcome | Hours | FRA manpower lost | FRA replacement IC | GER manpower lost | GER replacement IC | Air attack / CAS damage removed |
|---|---|---|---|---|---|---|---|---|
| yes | none | Time limit | 336 | 2860 | 137 | 4026 | 196 | - |
| yes | certified_kernel | Attacker wins | 151 | 4733 | 226 | 1302 | 63 | 15.2 / 16% |
| yes | no_hit_factor | Attacker wins | 73 | 4567 | 218 | 641 | 31 | 15.2 / 16% |
| no | none | Time limit | 336 | 2769 | 120 | 3762 | 183 | - |
| no | certified_kernel | Attacker wins | 146 | 5008 | 217 | 1195 | 58 | 0.0 / 0% |
| no | no_hit_factor | Attacker wins | 68 | 4790 | 207 | 567 | 28 | 0.0 / 0% |

The anti-air company costs the French force 320 more equipment IC (four divisions). Its other stats also differ between the two templates, so compare the no-CAS rows to see that part.

Limits: CAS is constant for the whole battle; no air superiority, interception, aircraft depletion or weather; air-attack averaging over divisions is this laboratory's choice; one terrain, date and force size. CAS aircraft losses are the kernel's provisional diagnostic only.
