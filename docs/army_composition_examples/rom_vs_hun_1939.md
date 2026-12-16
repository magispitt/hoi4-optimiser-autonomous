# ROM 1939 assault and holding divisions under one budget, against HUN 9/1

PLANNING_APPROXIMATION army composition for ROM at 1939.9.1 (not exactness evidence; schema army_composition/1)  
budget 12000 IC and 250000 manpower; frontage min_combat_width >= 150; 15 mixes fought (count step 4, bound 60); holding 30 runs seed 1; assault 30 runs seed 1  
one division: assault 4/2: 535 IC, 5600 men, width 14; holding 6/1: 551 IC, 7100 men, width 15  

| set | mix | IC | manpower | width | hold | assault win | replacement IC |
|---|---|---|---|---|---|---|---|
| PARETO | 16 assault 4/2 | 8560 | 89600 | 224 | 1.00 | 0.67 | 625 |
| PARETO | 20 holding 6/1 | 11020 | 142000 | 300 | 1.00 | 0.00 | 547 |
| PARETO | 4 assault 4/2 + 8 holding 6/1 | 6548 | 79200 | 176 | 1.00 | 0.07 | 606 |
| PARETO | 8 assault 4/2 + 12 holding 6/1 | 10892 | 130000 | 292 | 1.00 | 0.13 | 614 |
| dominated | 12 assault 4/2 | 6420 | 67200 | 168 | 1.00 | 0.57 | 637 |
| dominated | 12 assault 4/2 + 4 holding 6/1 | 8624 | 95600 | 228 | 1.00 | 0.53 | 636 |
| dominated | 12 assault 4/2 + 8 holding 6/1 | 10828 | 124000 | 288 | 1.00 | 0.20 | 628 |
| dominated | 12 holding 6/1 | 6612 | 85200 | 180 | 1.00 | 0.00 | 549 |
| dominated | 16 assault 4/2 + 4 holding 6/1 | 10764 | 118000 | 284 | 1.00 | 0.23 | 638 |
| dominated | 16 holding 6/1 | 8816 | 113600 | 240 | 1.00 | 0.00 | 548 |
| dominated | 20 assault 4/2 | 10700 | 112000 | 280 | 1.00 | 0.47 | 641 |
| dominated | 4 assault 4/2 + 12 holding 6/1 | 8752 | 107600 | 236 | 1.00 | 0.00 | 597 |
| dominated | 4 assault 4/2 + 16 holding 6/1 | 10956 | 136000 | 296 | 1.00 | 0.00 | 579 |
| dominated | 8 assault 4/2 + 4 holding 6/1 | 6484 | 73200 | 172 | 1.00 | 0.23 | 638 |
| dominated | 8 assault 4/2 + 8 holding 6/1 | 8688 | 101600 | 232 | 1.00 | 0.13 | 624 |

- WARNING: hold_probability is the same for every mix: this scenario does not separate them on it
hold_probability = 1 - enemy victory probability in 'holding'; assault_victory_probability = your victory probability in 'assault'; replacement_ic = your replacement IC summed over one battle of each (means of the seeded runs).

## Not modelled

- production feasibility by the date is UNRESOLVED: production_plan fields copies of one template per run, not a mix
- only mixes of the listed role templates on the count step were compared
- one battle of each scenario: no redeployment, reserve timing across fronts or campaign sequence; divisions in one mix fight together
- dominance uses point estimates of seeded runs: small differences can be sampling noise
- weather, movement, air support for the searched side and reliability or attrition losses are not modelled
- Land division golden corpus unrecoverable: designer stats are not golden-verified
