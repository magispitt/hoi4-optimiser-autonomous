# GER fighters with 2:1 numbers over ENG fighters, 1939.9.1 (1939.9.1)

PLANNING_APPROXIMATION: not exactness evidence.

Setup: mission air_superiority, sizing explicit, one expected-value combat.

## Wings

- mine GER 'GER fighter': aircraft-9203a4784b8caa4c atk=20.0 def=9.0 agi=40.0 spd=425.0 IC=21.4; efficiency 1.0, detection 1.0
- enemy ENG 'ENG fighter': aircraft-9203a4784b8caa4c atk=20.0 def=9.0 agi=40.0 spd=425.0 IC=21.4; efficiency 1.0, detection 1.0

## Engagements (mine / enemy; ratios from your side)

| mine | enemy | planes | IC ratio | losses per combat | kill/loss | IC exchange |
|---|---|---|---|---|---|---|
| GER fighter | ENG fighter | 300 / 150 | 2.000 | 0.667 / 1.333 | 2.000 | 2.000 |

## Outcome per side

| engagement | side | planes | remaining | combat losses | reinforcements | IC lost | kill/loss | IC exchange |
|---|---|---|---|---|---|---|---|---|
| GER fighter vs ENG fighter | mine | 300 | 299.3 | 0.7 | 0.0 | 14.3 | 2.000 | 2.000 |
| GER fighter vs ENG fighter | enemy | 150 | 148.7 | 1.3 | 0.0 | 28.5 | 0.500 | 0.500 |

## Not modelled

- range, airbases, strategic-region coverage and fuel are not simulated (mission efficiency is a user input)
- radar, weather, night, accidents/reliability attrition and carrier combat are not simulated
- aces, air doctrines, MIO, country and idea modifiers are applied only as typed-in wing modifiers
- only air_superiority and interception are covered: CAS, naval strike and bombing are not fought here
- the certified kernel has no mixed-wing combat: several wings are separate pairwise engagements
- which designs a country or its AI actually builds is unknown; each wing's design is an assumption
- conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them in assume_technologies if wanted
