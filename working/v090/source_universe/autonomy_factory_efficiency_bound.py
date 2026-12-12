"""A029: can any autonomy transfer rule reach the overlord's factory-efficiency cap, gain or start? Diagnostics only.

For each subject relation observed in the accepted pre-turn snapshot this reads the whole pinned
``autonomy_state`` definition of the observed state and lists every effect key in its ``modifier`` and ``rule``
blocks with file and line. Any assignment key containing ``efficiency`` anywhere in the definition counts as a
candidate (an over-approximation of cap/gain/start). ``allowed``/``can_take_level``/``can_lose_level`` are not
evaluated: every listed rule is treated as if it applied. All other autonomy states in the pinned files are
scanned the same way, so the bound does not depend on which state a relation is in.

The bound covers only what the autonomy state definitions themselves declare. Content elsewhere that is merely
conditional on having subjects (ideas, focuses, decisions, dynamic modifiers) belongs to its own contributor
domain and is not examined here. Subject factory counts stay absent, ``active_subjects`` stays UNRESOLVED in v3,
and runtime capacity stays fail-closed. Reuses the A023 catalogue, snapshot loader and fail-closed checks.

CLI:  python working/v090/source_universe/autonomy_factory_efficiency_bound.py [--write | --check]
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

import autonomy_catalogue_crosscheck as a
import verify_source_universe_extraction as v

sys.path.insert(0, str(v.ROOT / "working" / "v090" / "source_provenance"))
from source_mio_identity import ParseError, parse  # noqa: E402

CLASSIFICATION = "NON_AUTHORITATIVE_AUTONOMY_FACTORY_EFFICIENCY_BOUND"
REPORT_JSON = v.HERE / "AUTONOMY_FACTORY_EFFICIENCY_BOUND_REPORT.json"
REPORT_MD = v.HERE / "AUTONOMY_FACTORY_EFFICIENCY_BOUND_REPORT.md"
STATE_DIR = "common/autonomous_states/"
CAP_GAIN_START_KEYS = ("production_factory_max_efficiency_factor", "production_factory_efficiency_gain_factor",
                       "production_factory_start_efficiency_factor")
EFFECT_BLOCKS = ("modifier", "rule")
NONE = "BOUNDED_NO_CAP_GAIN_START_EFFECT"
LISTED = "AFFECTED_KEYS_LISTED"


def _keys(body, path=()):
    """Every assignment under ``body`` as (brace path, key, raw value or None for a block, line)."""
    for key, value, line in body:
        block = isinstance(value, list)
        if key is not None:
            yield path, key, None if block else value, line
        if block:
            yield from _keys(value, path + (key or "",))


def read_states(game_zip: Path = v.GAME_ZIP) -> dict:
    """autonomy id -> effect keys and efficiency keys, from every pinned autonomy state file."""
    v._require_zip(Path(game_zip), v.GAME_ZIP_SHA256)
    states = {}
    with zipfile.ZipFile(game_zip) as zf:
        for path in sorted(zf.namelist()):
            if not (path.startswith(STATE_DIR) and path.endswith(".txt")):
                continue
            try:
                tree = parse(zf.read(path).decode("utf-8-sig"))
            except ParseError as exc:
                raise v.SourceUniverseError(f"autonomy file unparsed, bound impossible: {path}: {exc}")
            for name, body, line in tree:
                if name != "autonomy_state" or not isinstance(body, list):
                    raise v.SourceUniverseError(f"unexpected top-level entry in {path}:{line}: {name}")
                ids = [val for k, val, _ in body if k == "id" and isinstance(val, str)]
                if len(ids) != 1 or ids[0] in states:
                    raise v.SourceUniverseError(f"missing or duplicate autonomy id in {path}:{line}")
                entries = list(_keys(body))
                states[ids[0]] = {
                    "path": path, "line": line,
                    "effect_keys": [{"block": p[0], "key": k, "value_raw": val, "line": ln}
                                    for p, k, val, ln in entries
                                    if len(p) == 1 and p[0] in EFFECT_BLOCKS and k != "desc"],
                    "efficiency_keys": [{"block": "/".join(p), "key": k, "value_raw": val, "line": ln}
                                        for p, k, val, ln in entries if "efficiency" in k],
                }
    return states


def bound(states: dict, snapshot_sha: str, relations: list[dict]) -> dict:
    rows = []
    for r in sorted(relations, key=lambda r: r["subject_tag"]):
        s = states.get(r["autonomy_state"])
        if s is None:
            raise v.SourceUniverseError(f"observed autonomy state has no pinned definition: {r['autonomy_state']}")
        rows.append({"subject_tag": r["subject_tag"], "autonomy_state": r["autonomy_state"],
                     "bound": LISTED if s["efficiency_keys"] else NONE})
    observed = {}
    for name in sorted({r["autonomy_state"] for r in relations}):
        s = states[name]
        observed[name] = dict(s, relation_count=sum(r["autonomy_state"] == name for r in relations),
                              transfer_keys=[e for e in s["effect_keys"] if e["key"] in a.FACTOR_KEYS])
    all_none = all(r["bound"] == NONE for r in rows)
    unobserved_with = sorted(n for n, s in states.items() if s["efficiency_keys"])
    return {
        "classification": CLASSIFICATION,
        "snapshot_sha256": snapshot_sha,
        "cap_gain_start_keys": list(CAP_GAIN_START_KEYS),
        "match_rule": "any assignment key containing 'efficiency' anywhere in the autonomy_state definition",
        "observed_relation_count": len(rows),
        "observed_relations": rows,
        "observed_states": observed,
        "autonomy_states_scanned": len(states),
        "autonomy_states_with_any_efficiency_key": unobserved_with,
        "active_subjects_effect_on_factory_efficiency_via_autonomy_rules":
            "BOUNDED_NONE" if all_none else "ALTERNATIVES_LISTED",
        "conditions_evaluated": False,
        "content_merely_conditional_on_subjects_examined": False,
        "active_subjects_field": a.UNRESOLVED,
        "runtime_usable_factory_capacity": "UNRESOLVED_FAIL_CLOSED",
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
        "issue": "HOI4-ISSUE-0051",
        "primary_blocker": "FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED",
    }


def run() -> dict:
    catalogue = a.load_catalogue()
    # A023's per-file hashes and unique ids must still hold, and both readings must name the same states.
    a.check_catalogue(catalogue, a.read_game_files(catalogue))
    states = read_states()
    listed = {s["autonomy_id"] for s in catalogue["states"]}
    if set(states) != listed:
        raise v.SourceUniverseError(f"autonomy states differ from catalogue: {sorted(set(states) ^ listed)}")
    sha, relations = a.load_snapshot_relations()
    return bound(states, sha, relations)


def markdown(r: dict) -> str:
    out = ["# A029 autonomy rules and factory-efficiency cap/gain/start (diagnostic only)", "",
           f"Result for the {r['observed_relation_count']} observed ENG subject relations: "
           f"**{r['active_subjects_effect_on_factory_efficiency_via_autonomy_rules']}** through autonomy state "
           f"definitions. {r['autonomy_states_scanned']} pinned autonomy states scanned; "
           f"{len(r['autonomy_states_with_any_efficiency_key'])} carry any efficiency key.", "",
           "| Subject | Autonomy state | Bound |", "|---|---|---|"]
    out += [f"| {x['subject_tag']} | {x['autonomy_state']} | {x['bound']} |" for x in r["observed_relations"]]
    for name, s in r["observed_states"].items():
        out += ["", f"## {name} ({s['relation_count']} relations)", "", f"`{s['path']}` line {s['line']}. Effect keys:",
                "", "| Block | Key | Value | Line |", "|---|---|---|---:|"]
        out += [f"| {e['block']} | {e['key']} | {e['value_raw']} | {e['line']} |" for e in s["effect_keys"]]
    out += ["", "`cic_to_overlord_factor`/`mic_to_overlord_factor` move factory counts, not efficiency cap, gain or "
            "start.", "",
            "Limits: conditions are not evaluated (every rule is assumed to apply); ideas, focuses, decisions or "
            "dynamic modifiers that are only conditional on having subjects are not examined; subject factory "
            "counts remain absent and `active_subjects` stays UNRESOLVED; runtime capacity stays fail-closed; the "
            "v0.90 primary blocker stays open.", ""]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true")
    group.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    try:
        report = run()
    except v.SourceUniverseError as exc:
        print(f"AUTONOMY_BOUND_FAILED: {exc}", file=sys.stderr)
        return 2
    texts = {REPORT_JSON: json.dumps(report, indent=1, sort_keys=True) + "\n", REPORT_MD: markdown(report)}
    if args.write:
        for path, text in texts.items():
            path.write_text(text, encoding="utf-8")
    if args.check:
        stale = [p.name for p, t in texts.items() if not p.is_file() or p.read_text(encoding="utf-8") != t]
        if stale:
            print(f"AUTONOMY_BOUND_REPORT_STALE: {', '.join(stale)}", file=sys.stderr)
            return 1
    print("AUTONOMY_BOUND_OK (diagnostic only):",
          report["active_subjects_effect_on_factory_efficiency_via_autonomy_rules"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
