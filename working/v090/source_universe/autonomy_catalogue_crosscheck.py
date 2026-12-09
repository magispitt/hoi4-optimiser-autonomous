"""A023: cross-check the Chat 3 autonomy factory-transfer catalogue against the accepted snapshot's observed
subject relations and the static capacity audit (HOI4-ISSUE-0051). Diagnostics only.

A catalogue entry is never activation, selection or applicability proof. Nothing is promoted or written back,
no after-state is read beyond the accepted pre-turn snapshot, and runtime usable factory capacity and line
reassignment stay UNRESOLVED_FAIL_CLOSED. A source transfer factor is not observed runtime capacity. A missing
``cic_to_overlord_factor``/``mic_to_overlord_factor`` key is reported as ABSENT_NOT_ASSUMED_ZERO, never as 0.
Any hash mismatch (ZIP, extracted member, hash record, per-state game-file hash) fails closed and is reported,
never patched.

Per observed relation (autonomy_state), the catalogue state is joined by exact id and the explicit factors are
listed. The ``allowed``/``can_take_level``/``can_lose_level``/``is_puppet`` conditions are listed as present
source text only: they are NOT evaluated, so applicability to an observed relation stays UNRESOLVED.

An independent text scan of each state's game file counts explicit factor assignments and must equal the
catalogue's, so a catalogue extraction error is caught.

CLI:  python working/v090/source_universe/autonomy_catalogue_crosscheck.py [OUTPUT.json]
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path

import verify_source_universe_extraction as v

CLASSIFICATION = "NON_AUTHORITATIVE_AUTONOMY_FACTORY_TRANSFER_CROSSCHECK"
MEMBER = "catalogs/AUTONOMY_FACTORY_TRANSFER_SOURCE.json"
RECORD = "AUTONOMY_EXTRACTION_HASHES.json"
SNAPSHOT = v.ROOT / "working" / "v090" / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
AUDIT = v.ROOT / "working" / "v090" / "save_state_evidence" / "V090_FACTORY_CAPACITY_STATIC_AUDIT.md"
AUDIT_NO_FACTOR_CLAIM = "eight subjects have no explicit transfer factor"
FACTOR_KEYS = ("cic_to_overlord_factor", "mic_to_overlord_factor")
CONDITION_KEYS = ("allowed", "can_take_level", "can_lose_level", "is_puppet")
UNRESOLVED = "UNRESOLVED"


def load_catalogue(directory: Path = v.HERE, source_zip: Path = v.SOURCE_ZIP) -> dict:
    """Return the extracted catalogue only if it and its hash record match the pinned ZIP member exactly."""
    directory = Path(directory)
    v._require_zip(Path(source_zip), v.SOURCE_ZIP_SHA256)
    with zipfile.ZipFile(source_zip) as zf:
        original = zf.read(MEMBER)
    path = directory / MEMBER
    if not path.is_file():
        raise v.SourceUniverseError(f"extracted member missing: {MEMBER}")
    data = path.read_bytes()
    if data != original:
        raise v.SourceUniverseError(
            f"extracted member differs from ZIP: {MEMBER} sha256 {v._sha(data)} != {v._sha(original)}")
    record = json.loads((directory / RECORD).read_text(encoding="utf-8"))
    expected = [{"path": MEMBER, "bytes": len(original), "sha256": v._sha(original)}]
    if record.get("source_zip_sha256") != v.SOURCE_ZIP_SHA256 or record.get("members") != expected:
        raise v.SourceUniverseError("autonomy hash record disagrees with the pinned ZIP member")
    return json.loads(data)


def read_game_files(catalogue: dict, game_zip: Path = v.GAME_ZIP) -> dict[str, bytes]:
    v._require_zip(Path(game_zip), v.GAME_ZIP_SHA256)
    if catalogue.get("source_zip_sha256") != v.GAME_ZIP_SHA256:
        raise v.SourceUniverseError("autonomy catalogue names a different game-files ZIP")
    with zipfile.ZipFile(game_zip) as zf:
        return {s["source_path"]: zf.read(s["source_path"]) for s in catalogue["states"]}


def _scan_factor_count(data: bytes, key: str) -> int:
    n = 0
    for line in data.decode("utf-8-sig", errors="replace").splitlines():
        if re.match(rf"\s*{key}\s*=\s*[-+0-9.]+", line.split("#", 1)[0]):
            n += 1
    return n


def _factor(state: dict, key: str):
    items = state.get(key)
    if not items:
        return {"status": "ABSENT_NOT_ASSUMED_ZERO", "value": None}
    if len(items) != 1 or items[0].get("type") != "scalar" or not isinstance(items[0].get("value"), (int, float)):
        return {"status": UNRESOLVED, "value": None}
    return {"status": "EXPLICIT_SOURCE_VALUE", "value": items[0]["value"], "raw": items[0]["raw"]}


def check_catalogue(catalogue: dict, game_files: dict[str, bytes]) -> list[dict]:
    """Per-state hash and independent factor-count check; raises listing every disagreement."""
    problems, rows = [], []
    ids = [s["autonomy_id"] for s in catalogue["states"]]
    if len(ids) != len(set(ids)):
        problems.append("duplicate autonomy ids in catalogue")
    for s in catalogue["states"]:
        data = game_files.get(s["source_path"])
        if data is None or v._sha(data) != s["source_sha256"]:
            problems.append(f"{s['source_path']}: sha256 differs from catalogue")
            continue
        for key in FACTOR_KEYS:
            scanned, listed = _scan_factor_count(data, key), len(s.get(key) or [])
            if scanned != listed:
                problems.append(f"{s['autonomy_id']}.{key}: text scan {scanned} != catalogue {listed}")
        rows.append(s)
    if problems:
        raise v.SourceUniverseError("autonomy catalogue check failed: " + "; ".join(problems))
    return rows


def load_snapshot_relations(path: Path = SNAPSHOT) -> tuple[str, list[dict]]:
    raw = Path(path).read_bytes()
    node = json.loads(raw)["factory_country_supporting_state"]["subjects_and_autonomy"]
    if node.get("presence") != "PRESENT" or not isinstance(node.get("value"), list):
        raise v.SourceUniverseError("snapshot subject relations are not attested PRESENT")
    return v._sha(raw), node["value"]


def audit_claims_eight(audit_path: Path = AUDIT) -> bool:
    return AUDIT_NO_FACTOR_CLAIM in Path(audit_path).read_text(encoding="utf-8")


def crosscheck(catalogue: dict, game_files: dict[str, bytes], snapshot_sha: str, relations: list[dict],
               audit_text_claims_eight: bool) -> dict:
    check_catalogue(catalogue, game_files)
    by_id = {s["autonomy_id"]: s for s in catalogue["states"]}
    observed = Counter(r["autonomy_state"] for r in relations)
    rows = []
    for r in sorted(relations, key=lambda r: r["subject_tag"]):
        s = by_id.get(r["autonomy_state"])
        row = {"subject_tag": r["subject_tag"], "autonomy_state": r["autonomy_state"],
               "observed_autonomy_value": r.get("value"), "catalogue_state_present": s is not None}
        if s is None:
            row.update(factors=None, condition_keys_present=None, factor_class="STATE_NOT_IN_CATALOGUE",
                       transfer_rule_applies_to_relation=UNRESOLVED)
        else:
            f = {k: _factor(s, k) for k in FACTOR_KEYS}
            has = [x["status"] == "EXPLICIT_SOURCE_VALUE" for x in f.values()]
            row.update(source_path=s["source_path"], source_line=s["source_line"], factors=f,
                       condition_keys_present=[k for k in CONDITION_KEYS if s.get("conditions", {}).get(k)],
                       factor_class=("BOTH_EXPLICIT" if all(has) else "PARTIAL_EXPLICIT" if any(has)
                                     else "NO_EXPLICIT_FACTOR"),
                       transfer_rule_applies_to_relation=UNRESOLVED)
        rows.append(row)
    classes = Counter(r["factor_class"] for r in rows)
    states = []
    for s in sorted(catalogue["states"], key=lambda s: s["autonomy_id"]):
        f = {k: _factor(s, k) for k in FACTOR_KEYS}
        states.append({"autonomy_id": s["autonomy_id"], "source_path": s["source_path"],
                       "factors": f, "observed_relation_count": observed.get(s["autonomy_id"], 0),
                       "status": "OBSERVED_IN_SNAPSHOT" if observed.get(s["autonomy_id"]) else "NOT_OBSERVED"})
    no_factor = classes["NO_EXPLICIT_FACTOR"] + classes["STATE_NOT_IN_CATALOGUE"]
    return {
        "classification": CLASSIFICATION,
        "catalogue_member": MEMBER,
        "catalogue_state_count": len(catalogue["states"]),
        "catalogue_states_with_any_explicit_factor": sum(
            any(x["status"] == "EXPLICIT_SOURCE_VALUE" for x in st["factors"].values()) for st in states),
        "catalogue_flags": {k: catalogue[k] for k in (
            "aggregate_rounding_not_proven_by_definitions", "explicit_source_zero_does_not_imply_absent_key_zero",
            "subject_state_and_factory_totals_required_from_chat1")},
        "snapshot_sha256": snapshot_sha,
        "observed_relation_count": len(relations),
        "observed_state_counts": dict(sorted(observed.items())),
        "observed_factor_class_counts": dict(sorted(classes.items())),
        "observed_relations": rows,
        "catalogue_states": states,
        "static_audit_claim_eight_subjects_without_explicit_factor": audit_text_claims_eight,
        "static_audit_claim_reproduced_from_source": audit_text_claims_eight and no_factor == 8,
        "observed_subjects_without_explicit_factor": no_factor,
        "source_defined_rules": "factors and conditions are source text only",
        "aggregation_rounding_order": UNRESOLVED,
        "runtime_usable_factory_capacity": "UNRESOLVED_FAIL_CLOSED",
        "line_reassignment": "UNRESOLVED_FAIL_CLOSED",
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
        "issue": "HOI4-ISSUE-0051",
        "primary_blocker": "FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED",
    }


def run() -> dict:
    catalogue = load_catalogue()
    sha, relations = load_snapshot_relations()
    return crosscheck(catalogue, read_game_files(catalogue), sha, relations, audit_claims_eight())


def render_markdown(r: dict) -> str:
    out = ["# A023 autonomy factory-transfer catalogue cross-check (diagnostic only)", "",
           "Status: **UNRESOLVED / FAIL-CLOSED** for HOI4-ISSUE-0051. A catalogue entry is not activation, selection "
           "or applicability proof; a source transfer factor is not observed runtime capacity; absent factor keys "
           "are never assumed zero; conditions are listed, not evaluated.", "",
           f"Catalogue states: {r['catalogue_state_count']} ({r['catalogue_states_with_any_explicit_factor']} with an "
           f"explicit CIC/MIC factor). Observed ENG subject relations in the accepted pre-turn snapshot: "
           f"{r['observed_relation_count']}.", "",
           "| Subject | Autonomy state | Observed autonomy | CIC factor | MIC factor | Class | Applicability |",
           "|---|---|---:|---:|---:|---|---|"]

    def cell(f):
        return "absent (not zero)" if f is None or f["status"] == "ABSENT_NOT_ASSUMED_ZERO" else str(f["value"])
    for x in r["observed_relations"]:
        f = x["factors"] or {}
        out.append(f"| {x['subject_tag']} | {x['autonomy_state']} | {x['observed_autonomy_value']} | "
                   f"{cell(f.get('cic_to_overlord_factor'))} | {cell(f.get('mic_to_overlord_factor'))} | "
                   f"{x['factor_class']} | {x['transfer_rule_applies_to_relation']} |")
    out += ["", f"Observed factor classes: {json.dumps(r['observed_factor_class_counts'], sort_keys=True)}.",
            f"Subjects without any explicit factor: {r['observed_subjects_without_explicit_factor']}; the static audit "
            f"states eight (claim present in audit text: {r['static_audit_claim_eight_subjects_without_explicit_factor']}; "
            f"reproduced from source: {r['static_audit_claim_reproduced_from_source']}).", "",
            "Not resolved: the `allowed`/`can_take_level`/`can_lose_level` conditions are not evaluated; the "
            "cross-subject aggregation, rounding and order are not proven by the definitions; the audit's "
            "GUI Subject Relations (8 MIL / 10 CIV) and the +5 MIL / +5 CIV residual stay unexplained; no "
            "reassignment action is enabled; the v0.90 primary blocker stays open.", ""]
    return "\n".join(out)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        report = run()
    except v.SourceUniverseError as exc:
        print(f"AUTONOMY_CROSSCHECK_FAILED: {exc}", file=sys.stderr)
        return 2
    if argv:
        Path(argv[0]).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        if len(argv) > 1:
            Path(argv[1]).write_text(render_markdown(report), encoding="utf-8")
    print("AUTONOMY_CROSSCHECK_OK (diagnostic only):", json.dumps(report["observed_factor_class_counts"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
