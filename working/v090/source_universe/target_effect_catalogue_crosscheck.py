"""A018: cross-check the Chat 3 target-effect source catalogue against the A012 coverage matrix (diagnostics only).

A catalogue entry or a lexical match is never activation, selection or applicability proof. Every matrix category
stays exactly what A012 computed (presence resolution only); nothing is promoted, no status field is written back,
and the v0.90 blocker stays open. Any hash mismatch (ZIP, extracted member, hash record, or a per-file source hash)
fails closed and is reported, never patched. No after-state is read beyond the accepted pre-turn snapshot A012 uses.

The A012 matrix is rebuilt in-process from the pinned game files with the same chain the source-contract workflow
runs (census -> inventory -> container index -> role diagnostics -> the seven contributor diagnostics -> matrix).

Compared sites are identified by (source path, key line, modifier key):

* ``country``: catalogue assignments for ``production_factory_{max_efficiency,efficiency_gain,start_efficiency}_factor``
  outside the MIO domains, against the matrix's ``country_modifier_container`` instances (each matrix container
  owns its inventory sites, so every site resolves to exactly one matrix instance and its category);
* ``mio``: catalogue assignments for ``production_efficiency_{cap,gain}_factor`` against the matrix's
  ``mio_line_scoped`` instances. Those exist only for the accepted ENG save's organisations, so a catalogue-only
  MIO row is further classified against A011's all-source candidate list (``a011_source_candidate_not_in_matrix``
  versus ``not_an_a011_candidate``) and carries the catalogue's own role/scope classification as text.

Per-domain counts, source file/line and domain are reported for every row set. ``in_both`` rows also carry the
matrix category, which is presence resolution only and never applicability.

CLI:  python working/v090/source_universe/target_effect_catalogue_crosscheck.py [OUTPUT.json]
"""
from __future__ import annotations

import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

import verify_source_universe_extraction as v

PROVENANCE = v.ROOT / "working" / "v090" / "source_provenance"
sys.path.insert(0, str(PROVENANCE))
from rebuild_source_lexical_census import rebuild  # noqa: E402
from source_assignment_inventory import build_inventory  # noqa: E402
from source_bop_presence import build_bop_presence  # noqa: E402
from source_container_index import build_container_index  # noqa: E402
from source_container_semantics import build_role_diagnostics  # noqa: E402
from source_contributor_coverage_matrix import build_coverage_matrix  # noqa: E402
from source_decision_identity import build_decision_identity  # noqa: E402
from source_dynamic_modifier_presence import build_dynamic_modifier_presence  # noqa: E402
from source_idea_contributor_candidates import build_idea_candidates  # noqa: E402
from source_idea_save_activation import build_idea_save_activation  # noqa: E402
from source_leader_adviser_identity import build_leader_adviser_identity  # noqa: E402
from source_national_focus_state import build_national_focus_state, zip_reader  # noqa: E402
from source_static_modifier_state import build_static_modifier_state  # noqa: E402
from source_mio_identity import build_mio_identity, scan_source  # noqa: E402
from source_technology_contributor_candidates import build_technology_candidates  # noqa: E402
from source_technology_save_completion import build_technology_save_completion  # noqa: E402

CLASSIFICATION = "NON_AUTHORITATIVE_TARGET_EFFECT_CATALOGUE_CROSSCHECK"
MEMBER = "catalogs/TARGET_EFFECT_SOURCE_CATALOGUE.json"
RECORD = "TARGET_EXTRACTION_HASHES.json"
SNAPSHOT = v.ROOT / "working" / "v090" / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
COUNTRY_KEYS = ("production_factory_max_efficiency_factor", "production_factory_efficiency_gain_factor",
                "production_factory_start_efficiency_factor")
MIO_KEYS = ("production_efficiency_cap_factor", "production_efficiency_gain_factor")
MIO_DOMAINS = ("mio_organization", "mio_policy", "mio_other")
# catalogue domain -> matrix source_domain
DOMAIN_MAP = {
    "balance_of_power": "common/bop",
    "country_leader_traits": "common/country_leader",
    "decisions": "common/decisions",
    "dynamic_modifiers": "common/dynamic_modifiers",
    "ideas_laws_spirits": "common/ideas",
    "static_modifiers_difficulty": "common/modifiers",
    "focus": "common/national_focus",
    "technologies": "common/technologies",
}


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
        raise v.SourceUniverseError("target-effect hash record disagrees with the pinned ZIP member")
    return json.loads(data)


def check_source_hashes(catalogue: dict, game_files: dict[str, str]) -> None:
    """The catalogue's game ZIP, its manifest and every assignment's file hash must equal the pinned game files."""
    if catalogue.get("source_zip_sha256") != v.GAME_ZIP_SHA256:
        raise v.SourceUniverseError("target-effect catalogue names a different game-files ZIP")
    manifest = catalogue["source_file_manifest"]
    bad = sorted({a["source_path"] for a in catalogue["explicit_target_assignments"]
                  if game_files.get(a["source_path"]) != a["source_sha256"]
                  or manifest.get(a["source_path"]) != a["source_sha256"]})
    if bad:
        raise v.SourceUniverseError("catalogue source hash mismatch: " + ", ".join(bad))


def build_matrix_inputs(game_zip: Path = v.GAME_ZIP, snapshot_path: Path = SNAPSHOT) -> dict:
    """Run the source-contract workflow chain in-process; return inventory, roles, MIO identity and the matrix."""
    v._require_zip(Path(game_zip), v.GAME_ZIP_SHA256)
    snapshot = json.loads(Path(snapshot_path).read_text(encoding="utf-8"))
    inventory = build_inventory(rebuild(str(game_zip)))
    roles = build_role_diagnostics(build_container_index(inventory))
    idea = build_idea_save_activation(build_idea_candidates(roles), snapshot)
    tech = build_technology_save_completion(build_technology_candidates(roles), snapshot)
    source = scan_source(str(game_zip))
    mio = build_mio_identity(source, snapshot)
    diagnostics = {
        "idea_save_activation": idea,
        "technology_save_completion": tech,
        "dynamic_modifier_presence": build_dynamic_modifier_presence(roles, snapshot),
        "bop_presence": build_bop_presence(roles, snapshot),
        "decision_identity": build_decision_identity(roles, snapshot),
        "leader_adviser_identity": build_leader_adviser_identity(roles, snapshot),
        "national_focus_state": build_national_focus_state(roles, snapshot, zip_reader(str(game_zip))),
        "static_modifier_state": build_static_modifier_state(roles, snapshot, zip_reader(str(game_zip))),
        "mio_identity": mio,
    }
    matrix = build_coverage_matrix(roles, diagnostics, snapshot.get("canonical_snapshot_sha256"))
    with zipfile.ZipFile(game_zip) as zf:
        game_files = {n: v._sha(zf.read(n)) for n in zf.namelist() if not n.endswith("/")}
    return {"inventory": inventory, "roles": roles, "mio_identity": mio, "matrix": matrix,
            "game_file_hashes": game_files}


def _site(path, line, key):
    return (path, line, key)


def _unique(pairs, what):
    out = {}
    for key, value in pairs:
        if key in out:
            raise v.SourceUniverseError(f"duplicate {what} site: {key}")
        out[key] = value
    return out


def _count(rows, field):
    return dict(sorted(Counter(r[field] for r in rows).items()))


def _per_domain(groups: dict) -> dict:
    domains = sorted({r["domain"] for rows in groups.values() for r in rows})
    return {d: {name: sum(r["domain"] == d for r in rows) for name, rows in groups.items()} for d in domains}


def _value_relation(catalogue_value, inventory_literal):
    if inventory_literal is None:
        return "INVENTORY_NOT_SCALAR_LITERAL"
    raw = catalogue_value.get("raw") if isinstance(catalogue_value, dict) else None
    return "SAME_RAW_TEXT" if raw == inventory_literal else "RAW_TEXT_DIFFERS"


def _country_side(catalogue, inputs) -> dict:
    sites = inputs["inventory"]["sites"]
    matrix_by_container = {}
    for i in inputs["matrix"]["instances"]:
        if i["family"] == "country_modifier_container":
            matrix_by_container[(i["path"], tuple(i["opening_lines"]))] = i
    matrix_sites = {}
    for row in inputs["roles"]["rows"]:
        container = matrix_by_container.get((row["path"], tuple(b["opening_line"] for b in row["brace_path"])))
        if container is None:
            raise v.SourceUniverseError("role row without a matrix instance: " + row["path"])
        for idx in row["site_indices"]:
            s = sites[idx]
            if s["key"] in COUNTRY_KEYS:
                matrix_sites[_site(s["path"], s["line"], s["key"])] = (s, container)
    # the same inventory site may not be claimed by two matrix containers
    claimed = Counter(k for row in inputs["roles"]["rows"] for k in
                      (_site(sites[i]["path"], sites[i]["line"], sites[i]["key"]) for i in row["site_indices"]))
    if any(n > 1 for n in claimed.values()):
        raise v.SourceUniverseError("an inventory site is owned by more than one role row")
    cat = _unique(((_site(a["source_path"], a["source_line"], a["key"]), a)
                   for a in catalogue["explicit_target_assignments"]
                   if a["key"] in COUNTRY_KEYS and a["domain"] not in MIO_DOMAINS), "catalogue country")

    def loc(a):
        return {"path": a[0], "line": a[1], "key": a[2]}

    in_both, only_cat, only_matrix, domain_disagreements = [], [], [], []
    for k in sorted(cat.keys() & matrix_sites.keys()):
        a, (s, inst) = cat[k], matrix_sites[k]
        mapped = DOMAIN_MAP.get(a["domain"])
        row = dict(loc(k), domain=a["domain"], matrix_domain=inst["source_domain"],
                   owning_object=a["owning_object"], matrix_category=inst["category"],
                   matrix_category_reason=inst["category_reason"], matrix_opening_lines=inst["opening_lines"],
                   catalogue_scope_classification=a["contributor_scope_classification"],
                   catalogue_source_conditions_recorded=bool(a["source_condition_dependencies"]),
                   value_relation=_value_relation(a["value_expression"], s.get("scalar_literal_candidate")),
                   applicability="UNRESOLVED")
        if mapped != inst["source_domain"]:
            domain_disagreements.append(row)
        in_both.append(row)
    for k in sorted(cat.keys() - matrix_sites.keys()):
        a = cat[k]
        only_cat.append(dict(loc(k), domain=a["domain"], owning_object=a["owning_object"],
                             catalogue_scope_classification=a["contributor_scope_classification"],
                             applicability="UNRESOLVED"))
    for k in sorted(matrix_sites.keys() - cat.keys()):
        s, inst = matrix_sites[k]
        only_matrix.append(dict(loc(k), domain=inst["source_domain"], matrix_category=inst["category"],
                                matrix_category_reason=inst["category_reason"], applicability="UNRESOLVED"))
    groups = {"in_both": in_both, "only_in_catalogue": only_cat, "only_in_matrix": only_matrix}
    return {
        "in_both": in_both, "only_in_catalogue": only_cat, "only_in_matrix": only_matrix,
        "domain_disagreements": domain_disagreements,
        "counts": {n: len(r) for n, r in groups.items()},
        "per_domain_counts": _per_domain(groups),
        "per_key_counts": {n: _count(r, "key") for n, r in groups.items()},
        "in_both_matrix_category_counts": _count(in_both, "matrix_category"),
        "in_both_value_relation_counts": _count(in_both, "value_relation"),
    }


def _anchors(a):
    """Lines of the catalogue assignment's enclosing blocks; A011 and the matrix key MIO sites by block line."""
    return [e["line"] for e in a["scope_path"][:-1]]


def _mio_side(catalogue, inputs) -> dict:
    instances = [i for i in inputs["matrix"]["instances"] if i["family"] == "mio_line_scoped"]
    matrix_sites = {}
    for i in instances:
        for key in i["modifier_keys"]:
            if key in MIO_KEYS:
                matrix_sites.setdefault(_site(i["path"], i["opening_lines"][0], key), []).append(i)
    a011 = {}
    for c in inputs["mio_identity"]["source_candidates"]:
        for key in c["keys"]:
            if key in MIO_KEYS:
                a011.setdefault(_site(c["path"], c["line"], key), []).append(c["kind"])
    cat = _unique(((_site(a["source_path"], a["source_line"], a["key"]), a)
                   for a in catalogue["explicit_target_assignments"]
                   if a["key"] in MIO_KEYS and a["domain"] in MIO_DOMAINS), "catalogue MIO")

    def hits(table, k, a):
        found = sorted({line for line in _anchors(a) if (k[0], line, k[2]) in table})
        if len(found) > 1:
            raise v.SourceUniverseError(f"ambiguous block anchor for {k}: {found}")
        return found[0] if found else None

    def base(k, a):
        return {"path": k[0], "line": k[1], "key": k[2], "domain": a["domain"], "owning_object": a["owning_object"],
                "catalogue_scope_classification": a["contributor_scope_classification"],
                "catalogue_alias_kind": a["alias_kind"], "applicability": "UNRESOLVED"}

    in_both, only_cat, only_matrix, matched_matrix = [], [], [], set()
    for k in sorted(cat):
        a = cat[k]
        anchor = hits(matrix_sites, k, a)
        if anchor is not None:
            site = (k[0], anchor, k[2])
            matched_matrix.add(site)
            insts = matrix_sites[site]
            in_both.append(dict(base(k, a), block_line=anchor, matrix_instance_count=len(insts),
                                matrix_numeric_save_ids=sorted({i["numeric_save_id"] for i in insts}),
                                matrix_categories=sorted({i["category"] for i in insts}),
                                matrix_category_reasons=sorted({i["category_reason"] for i in insts})))
        else:
            cand_anchor = hits(a011, k, a)
            only_cat.append(dict(base(k, a), a011_relation=(
                "a011_source_candidate_not_in_matrix" if cand_anchor is not None else "not_an_a011_candidate"),
                block_line=cand_anchor,
                a011_candidate_kinds=sorted(set(a011[(k[0], cand_anchor, k[2])])) if cand_anchor is not None else []))
    for site in sorted(matrix_sites.keys() - matched_matrix):
        for i in matrix_sites[site]:
            only_matrix.append({"path": site[0], "block_line": site[1], "key": site[2],
                                "domain": "mio_organization", "numeric_save_id": i["numeric_save_id"],
                                "matrix_category": i["category"],
                                "matrix_category_reason": i["category_reason"], "applicability": "UNRESOLVED"})
    matched_a011 = {(k[0], hits(a011, k, a), k[2]) for k, a in cat.items() if hits(a011, k, a) is not None}
    groups = {"in_both": in_both, "only_in_catalogue": only_cat, "only_in_matrix": only_matrix}
    return {
        "join": "catalogue enclosing-block line == A011/matrix block line, same path and key",
        "in_both": in_both, "only_in_catalogue": only_cat, "only_in_matrix": only_matrix,
        "counts": {n: len(r) for n, r in groups.items()},
        "per_domain_counts": _per_domain(groups),
        "per_key_counts": {n: _count(r, "key") for n, r in groups.items()},
        "only_in_catalogue_a011_relation_counts": _count(only_cat, "a011_relation"),
        "only_in_catalogue_scope_classification_counts": _count(only_cat, "catalogue_scope_classification"),
        "a011_source_candidate_site_count": len(a011),
        "a011_candidate_sites_missing_from_catalogue": [
            {"path": k[0], "block_line": k[1], "key": k[2]} for k in sorted(a011.keys() - matched_a011)],
    }


def crosscheck(catalogue: dict, inputs: dict) -> dict:
    check_source_hashes(catalogue, inputs["game_file_hashes"])
    if inputs["matrix"]["snapshot_sha256"] != inputs["mio_identity"]["snapshot_sha256"]:
        raise v.SourceUniverseError("matrix and MIO identity disagree on the snapshot")
    country = _country_side(catalogue, inputs)
    mio = _mio_side(catalogue, inputs)
    return {
        "classification": CLASSIFICATION,
        "catalogue_member": MEMBER,
        "catalogue_target_keys": catalogue["target_keys"],
        "catalogue_assignment_count": len(catalogue["explicit_target_assignments"]),
        "catalogue_lexical_nonassignment_references": [
            {"path": r["path"], "line": r["line"], "classification": r["classification"], "keys": r["keys"]}
            for r in catalogue["lexical_nonassignment_references"]],
        "catalogue_direct_target_occurrence_coverage": catalogue["direct_target_occurrence_coverage"],
        "snapshot_sha256": inputs["matrix"]["snapshot_sha256"],
        "matrix_instance_count": inputs["matrix"]["instance_count"],
        "matrix_category_counts": inputs["matrix"]["category_counts"],
        "country": country, "mio": mio,
        "counts": {"country": country["counts"], "mio": mio["counts"]},
        "matrix_all_required_contributors_resolved": inputs["matrix"]["all_required_contributors_resolved"],
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
        "primary_blocker": "FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED",
    }


def run() -> dict:
    return crosscheck(load_catalogue(), build_matrix_inputs())


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        report = run()
    except v.SourceUniverseError as exc:
        print(f"TARGET_EFFECT_CROSSCHECK_FAILED: {exc}", file=sys.stderr)
        return 2
    if argv:
        Path(argv[0]).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("TARGET_EFFECT_CROSSCHECK_OK (diagnostic only):", json.dumps(report["counts"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
