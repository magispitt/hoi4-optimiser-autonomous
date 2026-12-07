"""A019: transitive effect-reference diagnostic for factory-efficiency contributor containers (diagnostics only).

The recovered Chat 3 member ``catalogs/TRANSITIVE_EFFECT_SOURCE_REFERENCES.json`` lists, for every container that
owns a ``production_factory_{max_efficiency,efficiency_gain,start_efficiency}_factor`` assignment, every place in the
pinned game files whose text names that container's id (``referent_hits``), plus lexical activation-operation sites
and routing file paths. Its own status is ``CANDIDATE_REFERENCE_NOT_EFFECT_EXECUTION`` and every hit is
``LEXICAL_REFERENCE_NOT_YET_ACTIVATION_PROOF``.

This diagnostic joins each referent id to (a) the catalogue's explicit target assignments (A018 catalogue) and (b) the
A012 coverage matrix category of the container that owns the assignment (rebuilt in-process exactly as A018 does), and
groups the reference sites by the kind of file that mentions the id: ``scripted_effects``, ``national_focus``,
``decisions``, ``events`` and ``on_actions`` are the routing domains named by the task; every other domain is reported
as ``other``. A reference path's existence is never evidence that it fired: every row stays ``applicability:
UNRESOLVED``, every matrix category is copied unchanged (presence resolution only) and the v0.90 primary blocker stays
open. Any hash mismatch (ZIP, extracted member, hash record, a hit's or activation site's source hash) or a referent
without a stable join fails closed and is reported, never patched.

CLI:  python working/v090/source_universe/transitive_effect_reference_diagnostic.py [OUTPUT.json]
"""
from __future__ import annotations

import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

import target_effect_catalogue_crosscheck as t
import verify_source_universe_extraction as v

CLASSIFICATION = "NON_AUTHORITATIVE_TRANSITIVE_EFFECT_REFERENCE_DIAGNOSTIC"
MEMBER = "catalogs/TRANSITIVE_EFFECT_SOURCE_REFERENCES.json"
RECORD = "TRANSITIVE_EXTRACTION_HASHES.json"
ROUTING_DOMAINS = {  # path prefix -> routing domain named by the A019 task
    "common/scripted_effects": "scripted_effects",
    "common/national_focus": "national_focus",
    "common/decisions": "decisions",
    "events": "events",
    "common/on_actions": "on_actions",
}
STATUS = "CANDIDATE_REFERENCE_NOT_EFFECT_EXECUTION"
HIT_CLASS = "LEXICAL_REFERENCE_NOT_YET_ACTIVATION_PROOF"


def load_references(directory: Path = v.HERE, source_zip: Path = v.SOURCE_ZIP) -> dict:
    """Return the extracted references only if it and its hash record match the pinned ZIP member exactly."""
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
        raise v.SourceUniverseError("transitive-reference hash record disagrees with the pinned ZIP member")
    return json.loads(data)


def check_references(refs: dict, game_files: dict[str, str]) -> None:
    """Statuses, game ZIP and every hit/activation/routing file hash must equal the pinned game files."""
    if refs.get("source_zip_sha256") != v.GAME_ZIP_SHA256:
        raise v.SourceUniverseError("transitive references name a different game-files ZIP")
    if refs.get("reference_status") != STATUS:
        raise v.SourceUniverseError(f"unexpected reference_status: {refs.get('reference_status')}")
    bad_class = sorted({h["reference_class"] for h in refs["referent_hits"]} - {HIT_CLASS})
    if bad_class:
        raise v.SourceUniverseError("hit promoted beyond lexical reference: " + ", ".join(bad_class))
    bad = sorted({r["source_path"] for r in refs["referent_hits"] + refs["candidate_activation_sites"]
                  if game_files.get(r["source_path"]) != r["source_sha256"]})
    if bad:
        raise v.SourceUniverseError("transitive reference source hash mismatch: " + ", ".join(bad))
    missing = sorted(p for p in refs["routing_paths"] if p not in game_files)
    if missing:
        raise v.SourceUniverseError("routing path not in the pinned game files: " + ", ".join(missing))
    searched = refs["referent_ids_searched"]
    if len(set(searched)) != len(searched):
        raise v.SourceUniverseError("duplicate referent id searched")
    stray = sorted({h["referent_id"] for h in refs["referent_hits"]} - set(searched))
    if stray:
        raise v.SourceUniverseError("hit for an id that was not searched: " + ", ".join(stray))


def path_domain(path: str) -> str:
    """Routing domain named by the task, else ``other``."""
    for prefix, name in ROUTING_DOMAINS.items():
        if path.startswith(prefix + "/"):
            return name
    return "other"


def _dir_domain(path: str) -> str:
    parts = path.split("/")
    if len(parts) == 1:
        return "(root)"
    return "/".join(parts[:2]) if parts[0] == "common" else parts[0]


def _count(items) -> dict:
    return dict(sorted(Counter(items).items()))


def build_report(catalogue: dict, refs: dict, inputs: dict) -> dict:
    t.check_source_hashes(catalogue, inputs["game_file_hashes"])
    check_references(refs, inputs["game_file_hashes"])
    country = t._country_side(catalogue, inputs)
    matrix_row = {(r["path"], r["line"], r["key"]): r for r in country["in_both"]}
    owners: dict[str, list[dict]] = {}
    for a in catalogue["explicit_target_assignments"]:
        if a["key"] in t.COUNTRY_KEYS and a["domain"] not in t.MIO_DOMAINS and a["owning_object"]:
            owners.setdefault(a["owning_object"], []).append(a)
    hits_by_id: dict[str, list[dict]] = {}
    for h in refs["referent_hits"]:
        hits_by_id.setdefault(h["referent_id"], []).append(h)
    rows = []
    for rid in sorted(refs["referent_ids_searched"]):
        sites = []
        for a in sorted(owners.get(rid, []), key=lambda a: (a["source_path"], a["source_line"], a["key"])):
            m = matrix_row.get((a["source_path"], a["source_line"], a["key"]))
            sites.append({"path": a["source_path"], "line": a["source_line"], "key": a["key"],
                          "domain": a["domain"],
                          "matrix_category": m["matrix_category"] if m else None,
                          "matrix_status": "CLASSIFIED_IN_A012_MATRIX" if m else "ABSENT_FROM_A012_MATRIX"})
        if not sites:
            join = "NO_CATALOGUE_TARGET_OWNER_FOR_ID"
        elif all(s["matrix_category"] for s in sites):
            join = "ALL_OWNER_SITES_IN_MATRIX"
        elif any(s["matrix_category"] for s in sites):
            join = "SOME_OWNER_SITES_ABSENT_FROM_MATRIX"
        else:
            join = "ALL_OWNER_SITES_ABSENT_FROM_MATRIX"
        hits = sorted(hits_by_id.get(rid, []), key=lambda h: (h["source_path"], h["source_line"]))
        owner_files = {s["path"] for s in sites}
        refs_out = [{"path": h["source_path"], "line": h["source_line"], "routing_domain": path_domain(h["source_path"]),
                     "in_owner_definition_file": h["source_path"] in owner_files} for h in hits]
        rows.append({
            "referent_id": rid, "owner_sites": sites, "join": join,
            "matrix_categories": sorted({s["matrix_category"] for s in sites if s["matrix_category"]}),
            "reference_count": len(refs_out),
            "references_by_routing_domain": _count(r["routing_domain"] for r in refs_out),
            "routed_reference_count": sum(r["routing_domain"] != "other" for r in refs_out),
            "references": refs_out, "applicability": "UNRESOLVED"})
    routed = [r for r in rows if r["routed_reference_count"]]
    searched = set(refs["referent_ids_searched"])
    unsearched = [{"path": a["source_path"], "line": a["source_line"], "key": a["key"], "domain": a["domain"],
                   "owning_object": a["owning_object"],
                   "matrix_category": matrix_row[(a["source_path"], a["source_line"], a["key"])]["matrix_category"],
                   "applicability": "UNRESOLVED"}
                  for ids in owners.values() for a in ids if a["owning_object"] not in searched]
    unsearched.sort(key=lambda r: (r["path"], r["line"], r["key"]))
    ops = _count(s["effect_operation"] for s in refs["candidate_activation_sites"])
    return {
        "classification": CLASSIFICATION,
        "reference_member": MEMBER,
        "reference_status": refs["reference_status"],
        "referent_id_count": len(rows),
        "referent_hit_count": len(refs["referent_hits"]),
        "referents_by_join": _count(r["join"] for r in rows),
        "referents_by_matrix_categories": _count("+".join(r["matrix_categories"]) or "NONE" for r in rows),
        "referents_with_routed_reference_count": len(routed),
        "routed_referents_by_matrix_categories": _count("+".join(r["matrix_categories"]) or "NONE" for r in routed),
        "referents_with_no_reference_hit": [r["referent_id"] for r in rows if not r["reference_count"]],
        "referents_with_only_definition_file_hits": [
            r["referent_id"] for r in rows if r["reference_count"]
            and all(x["in_owner_definition_file"] for x in r["references"])],
        "referents_absent_from_matrix": [r["referent_id"] for r in rows if r["join"] in (
            "ALL_OWNER_SITES_ABSENT_FROM_MATRIX", "SOME_OWNER_SITES_ABSENT_FROM_MATRIX")],
        "referents_without_catalogue_owner": [r["referent_id"] for r in rows if r["join"] == "NO_CATALOGUE_TARGET_OWNER_FOR_ID"],
        "country_sites_whose_owner_id_was_not_searched": unsearched,
        "hits_by_routing_domain": _count(path_domain(h["source_path"]) for h in refs["referent_hits"]),
        "hits_by_directory": _count(_dir_domain(h["source_path"]) for h in refs["referent_hits"]),
        "routing_paths": sorted(refs["routing_paths"]),
        "candidate_activation_site_count": len(refs["candidate_activation_sites"]),
        "candidate_activation_operations": ops,
        "candidate_activation_sites_are_lexical_only": all(
            s["classification"].startswith("ACTIVATION_SITE_LEXICAL_ONLY") for s in refs["candidate_activation_sites"]),
        "matrix_instance_count": inputs["matrix"]["instance_count"],
        "matrix_category_counts": inputs["matrix"]["category_counts"],
        "matrix_all_required_contributors_resolved": inputs["matrix"]["all_required_contributors_resolved"],
        "referents": rows,
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
        "primary_blocker": "FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED",
    }


def run() -> dict:
    return build_report(t.load_catalogue(), load_references(), t.build_matrix_inputs())


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        report = run()
    except v.SourceUniverseError as exc:
        print(f"TRANSITIVE_REFERENCE_DIAGNOSTIC_FAILED: {exc}", file=sys.stderr)
        return 2
    if argv:
        Path(argv[0]).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("TRANSITIVE_REFERENCE_DIAGNOSTIC_OK (diagnostic only):", json.dumps({
        k: report[k] for k in ("referent_id_count", "referent_hit_count", "referents_by_join",
                               "referents_with_routed_reference_count")}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
