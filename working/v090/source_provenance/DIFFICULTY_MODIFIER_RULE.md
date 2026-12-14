# Static difficulty modifiers: application-rule search (A034)

Classification: `NON_AUTHORITATIVE_DIFFICULTY_MODIFIER_RULE_SEARCH`. It resolves nothing and authorizes no execution.

Searched all 5660 files of the pinned source zip for each unresolved id.

| Modifier | Status | References | Kind | File:line |
|---|---|---|---|---|
| `diff_easy_player` | `NO_SOURCE_DEFINED_APPLICATION_RULE` | 2 | LOCALISATION | `english localization/core_l_english.yml:42` |
| `diff_easy_player` | `NO_SOURCE_DEFINED_APPLICATION_RULE` | 2 | DEFINITION | `common/modifiers/00_static_modifiers.txt:379` |
| `diff_hard_player` | `NO_SOURCE_DEFINED_APPLICATION_RULE` | 2 | LOCALISATION | `english localization/core_l_english.yml:43` |
| `diff_hard_player` | `NO_SOURCE_DEFINED_APPLICATION_RULE` | 2 | DEFINITION | `common/modifiers/00_static_modifiers.txt:395` |
| `diff_very_easy_player` | `NO_SOURCE_DEFINED_APPLICATION_RULE` | 2 | LOCALISATION | `english localization/core_l_english.yml:41` |
| `diff_very_easy_player` | `NO_SOURCE_DEFINED_APPLICATION_RULE` | 2 | DEFINITION | `common/modifiers/00_static_modifiers.txt:367` |
| `diff_very_hard_player` | `NO_SOURCE_DEFINED_APPLICATION_RULE` | 2 | LOCALISATION | `english localization/core_l_english.yml:44` |
| `diff_very_hard_player` | `NO_SOURCE_DEFINED_APPLICATION_RULE` | 2 | DEFINITION | `common/modifiers/00_static_modifiers.txt:403` |

## Observed pre-turn state

- `difficulty`: PRESENT, value `"normal"`
- `difficulty_settings`: PRESENT, value `[]`
- `game_rules`: PRESENT, value `[]`
- Snapshot fields naming a player: none.

## What is missing

A source-defined rule mapping the serialized difficulty value to a diff_<level>_player container and saying which countries receive it. The pinned source holds only the definitions and display names, so the observed difficulty value cannot be applied.

## Reading the source does not define (not used)

If the container suffix followed the difficulty value (a naming pattern, not a rule), the observed value would select a sibling container instead of any listed site.
- `diff_normal_player` (line 391): no factory-efficiency key.

Lexical search of the pinned source zip only; the game executable, which may apply these by name, is not part of it.
