# tools/approx — planning-approximation tools

**Every output here is `PLANNING_APPROXIMATION`.** These tools answer HOI4 planning questions now from the pinned 1.19.2 game files (`baseline/v089/project/HOI4 basic information.zip`, read-only). They are never exactness evidence, and they never write to or feed back into certified v0.89, frozen designers/simulators, exact owners, evidence or audits. See `ROADMAP.md`, "Usefulness-first approximation track".

Each value carries a status:

- `SOURCE_DERIVED`: read directly from game files, or arithmetic on such values.
- `APPROXIMATED`: a named simplification was applied (the note names it).
- `UNRESOLVED`: the source has logic the tool does not evaluate. It is listed, never assumed true or false.

## Focus-tree index (`focus_index.py`)

```
python -m tools.approx.focus_index --tag ROM               # text listing
python -m tools.approx.focus_index --tag ROM --format json # full tagged JSON
```

Run from the repository root. It indexes `common/national_focus/*.txt`:

- **Per tree:** id, file/line, the lexical `tag = X` assignments in its `country` block, the other `country` conditions (listed as UNRESOLVED), `default`, and `shared_focus` references.
- **Per focus:** id, cost, base days, prerequisite groups, mutually exclusive ids, and whether `available` / `bypass` / `allow_branch` blocks are present (their logic is UNRESOLVED).
  - Prerequisite groups: each `prerequisite` block is an OR-group, and the blocks are ANDed.
  - Base days = cost × `NFocus.FOCUS_POINT_DAYS` from `common/defines/00_defines.lua`. Focus-speed modifiers are not applied.
- Top-level `shared_focus` / `joint_focus` blocks are indexed as `shared_focuses`.

Tree selection is lexical only. A tree is a candidate for a tag when its `country` block contains `tag = <TAG>`. Weights (`factor`, `add`), `has_dlc` and other conditions are not evaluated. Trees with `default = yes` are listed separately as the fallback.

Malformed or unparseable files are reported in `malformed_files`, never silently skipped. In 1.19.2, `TSR_lingguang_incident_joint_branch.txt` has an extra closing brace.

Tokenising reuses `working/v090/source_provenance/source_semantic_candidates.py` by import, unmodified. `clausewitz.py` protects quoted strings and builds the nested structure.

Tests: `python -m pytest -q tools/approx/tests` (CI workflow `.github/workflows/approx-tools.yml`).
