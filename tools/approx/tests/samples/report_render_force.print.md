# Force for date: AAA, war date 1938.1.1

**PLANNING_APPROXIMATION: not exactness evidence**

## Report

| Field | Value | Tag | Note |
|---|---|---|---|
| schema | force_for_date/1 |  |  |
| classification | PLANNING_APPROXIMATION |  |  |
| exactness_evidence | false |  |  |
| tag | AAA |  |  |
| start | 1936.1.1 |  |  |
| war_date | 1938.1.1 | APPROXIMATED | synthetic rendering fixture, not game data |

## Stages and trust status

| Stage | Tool | Badge | Recorded status | Other |
|---|---|---|---|---|
| construction | construction_plan | EXPERIMENTAL | EXPERIMENTAL (synthetic) |  |
| production | production_plan | TRUSTED | TRUSTED |  |

## Summary

| Field | Value | Tag | Note |
|---|---|---|---|
| summary.technologies_on_war_date | 4 | APPROXIMATED | count |

<div style="page-break-after: always"></div>

## Stage: construction (construction_plan) [EXPERIMENTAL]

| Field | Value | Tag | Note |
|---|---|---|---|
| construction.final.civilian_factories | 3 | APPROXIMATED |  |
| construction.final.military_factories | 2 | APPROXIMATED |  |
| construction.unresolved[0] | a \| pipe &lt;tag&gt; &amp; line<br>break | UNRESOLVED |  |

## Stage: production (production_plan) [TRUSTED]

| Field | Value | Tag | Note |
|---|---|---|---|
| production.lines[0].equipment | sample_equipment |  |  |
| production.lines[0].units | null | UNRESOLVED | no rate |
| production.candidates | [] | SOURCE_DERIVED |  |

## Report field: goal

| Field | Value | Tag | Note |
|---|---|---|---|
| goal | null |  |  |

## Report field: unresolved (aggregated)

| Field | Value | Tag | Note |
|---|---|---|---|
| unresolved[0] | a \| pipe &lt;tag&gt; &amp; line<br>break | UNRESOLVED | null |
| unresolved[0].sections[0] | construction |  |  |

## All UNRESOLVED values (3)

| Field | Value | Note |
|---|---|---|
| construction.unresolved[0] | a \| pipe &lt;tag&gt; &amp; line<br>break |  |
| production.lines[0].units | null | no rate |
| unresolved[0] | a \| pipe &lt;tag&gt; &amp; line<br>break | null |

## All APPROXIMATED values (3)

| Field | Value | Note |
|---|---|---|
| war_date | 1938.1.1 | synthetic rendering fixture, not game data |
| construction.final | {"civilian_factories": 3, "military_factories": 2} |  |
| summary.technologies_on_war_date | 4 | count |
