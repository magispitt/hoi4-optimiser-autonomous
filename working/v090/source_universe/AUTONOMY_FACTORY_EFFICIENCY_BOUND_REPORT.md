# A029 autonomy rules and factory-efficiency cap/gain/start (diagnostic only)

Result for the 11 observed ENG subject relations: **BOUNDED_NONE** through autonomy state definitions. 21 pinned autonomy states scanned; 0 carry any efficiency key.

| Subject | Autonomy state | Bound |
|---|---|---|
| AST | autonomy_dominion | BOUNDED_NO_CAP_GAIN_START_EFFECT |
| BRM | autonomy_colony | BOUNDED_NO_CAP_GAIN_START_EFFECT |
| CAN | autonomy_dominion | BOUNDED_NO_CAP_GAIN_START_EFFECT |
| JOR | autonomy_colony | BOUNDED_NO_CAP_GAIN_START_EFFECT |
| KUW | autonomy_integrated_puppet | BOUNDED_NO_CAP_GAIN_START_EFFECT |
| MAL | autonomy_integrated_puppet | BOUNDED_NO_CAP_GAIN_START_EFFECT |
| NZL | autonomy_dominion | BOUNDED_NO_CAP_GAIN_START_EFFECT |
| OMA | autonomy_colony | BOUNDED_NO_CAP_GAIN_START_EFFECT |
| PAL | autonomy_integrated_puppet | BOUNDED_NO_CAP_GAIN_START_EFFECT |
| RAJ | autonomy_colony | BOUNDED_NO_CAP_GAIN_START_EFFECT |
| SAF | autonomy_dominion | BOUNDED_NO_CAP_GAIN_START_EFFECT |

## autonomy_colony (4 relations)

`common/autonomous_states/colony.txt` line 1. Effect keys:

| Block | Key | Value | Line |
|---|---|---|---:|
| rule | can_not_declare_war | yes | 13 |
| rule | can_decline_call_to_war | no | 14 |
| rule | can_be_spymaster | no | 15 |
| rule | contributes_operatives | no | 16 |
| rule | can_create_collaboration_government | no | 17 |
| modifier | autonomy_manpower_share | 0.7 | 21 |
| modifier | extra_trade_to_overlord_factor | 0.5 | 23 |
| modifier | overlord_trade_cost_factor | -0.5 | 24 |
| modifier | can_master_build_for_us | 1 | 25 |
| modifier | peace_score_ratio_transferred_to_overlord | 0.1 | 26 |
| modifier | lend_lease_tension_with_overlord | -0.30 | 27 |
| modifier | research_sharing_per_country_bonus_factor | -0.5 | 29 |
| modifier | faction_subject_contribution_gain | -0.75 | 31 |
| modifier | faction_influence_contribution_factor | -0.75 | 32 |

## autonomy_dominion (4 relations)

`common/autonomous_states/dominion.txt` line 1. Effect keys:

| Block | Key | Value | Line |
|---|---|---|---:|
| rule | can_not_declare_war | yes | 11 |
| rule | can_decline_call_to_war | yes | 12 |
| rule | can_be_spymaster | yes | 13 |
| modifier | autonomy_manpower_share | 0.0 | 17 |
| modifier | extra_trade_to_overlord_factor | 0.25 | 18 |
| modifier | overlord_trade_cost_factor | -0.25 | 19 |
| modifier | peace_score_ratio_transferred_to_overlord | 0.05 | 20 |
| modifier | lend_lease_tension_with_overlord | -0.1 | 21 |
| modifier | faction_influence_contribution_factor | -0.1 | 22 |

## autonomy_integrated_puppet (3 relations)

`common/autonomous_states/integrated_puppet.txt` line 1. Effect keys:

| Block | Key | Value | Line |
|---|---|---|---:|
| rule | can_not_declare_war | yes | 13 |
| rule | can_decline_call_to_war | no | 14 |
| rule | units_deployed_to_overlord | yes | 15 |
| rule | can_be_spymaster | no | 16 |
| rule | contributes_operatives | no | 17 |
| rule | can_create_collaboration_government | no | 18 |
| modifier | autonomy_manpower_share | 1.0 | 22 |
| modifier | can_master_build_for_us | 1 | 23 |
| modifier | extra_trade_to_overlord_factor | 1.0 | 24 |
| modifier | overlord_trade_cost_factor | -0.9 | 25 |
| modifier | cic_to_overlord_factor | 0.25 | 26 |
| modifier | mic_to_overlord_factor | 0.75 | 27 |
| modifier | peace_score_ratio_transferred_to_overlord | 0.2 | 28 |
| modifier | lend_lease_tension_with_overlord | -0.40 | 29 |
| modifier | research_sharing_per_country_bonus_factor | -0.5 | 31 |
| modifier | faction_influence_contribution_factor | -0.75 | 32 |

`cic_to_overlord_factor`/`mic_to_overlord_factor` move factory counts, not efficiency cap, gain or start.

Limits: conditions are not evaluated (every rule is assumed to apply); ideas, focuses, decisions or dynamic modifiers that are only conditional on having subjects are not examined; subject factory counts remain absent and `active_subjects` stays UNRESOLVED; runtime capacity stays fail-closed; the v0.90 primary blocker stays open.
