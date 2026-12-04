"""A017: cross-check the Chat 3 MIO selector catalogue against the A011 MIO identities (diagnostics only).

A catalogue entry is never activation, selection or applicability proof. Selected-policy and trait absence stays
UNRESOLVED exactly as in A011; no status from either side is promoted. Any hash mismatch (ZIP, extracted member,
hash record, or a per-file source hash) fails closed and is reported, never patched. No after-state is read.

Compared identity sets (``in_both`` / ``only_in_catalogue`` / ``only_in_a011``):

* ``organizations`` and ``policies``: the A011 source scan against the catalogue;
* ``organization_traits``: (organization, token) own declarations. A011 collects ``trait``/``add_trait`` only;
  the catalogue also lists ``override_trait``, so each catalogue-only row states its declaration kind;
* ``save_organizations``: the evidence root's serialized organisations (A011 output) against the catalogue,
  with each serialized unlocked token checked against the catalogue's own and inherited trait references;
* ``efficiency_candidates``: identities of A011's efficiency-bearing candidates found or not in the catalogue
  (one direction only: the catalogue is not filtered to efficiency keys).

CLI:  python working/v090/source_universe/mio_catalogue_crosscheck.py [OUTPUT.json]
"""
from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path

import verify_source_universe_extraction as v

sys.path.insert(0, str(v.ROOT / "working" / "v090" / "source_provenance"))
from source_mio_identity import build_mio_identity, scan_source  # noqa: E402

CLASSIFICATION = "NON_AUTHORITATIVE_MIO_CATALOGUE_CROSSCHECK"
MEMBER = "catalogs/MIO_SOURCE_SELECTOR_CATALOGUE.json"
RECORD = "MIO_EXTRACTION_HASHES.json"
SNAPSHOT = v.ROOT / "working" / "v090" / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"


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
        raise v.SourceUniverseError("MIO hash record disagrees with the pinned ZIP member")
    return json.loads(data)


def check_source_hashes(catalogue: dict, source_files: dict) -> None:
    """Every per-file hash the catalogue records must equal the pinned game file A011 scanned."""
    if catalogue.get("source_zip_sha256") != v.GAME_ZIP_SHA256:
        raise v.SourceUniverseError("MIO catalogue names a different game-files ZIP")
    rows = catalogue["organizations"] + catalogue["policies"]
    bad = sorted({r["source_path"] for r in rows if source_files.get(r["source_path"]) != r["source_sha256"]})
    if bad:
        raise v.SourceUniverseError("catalogue source hash mismatch: " + ", ".join(bad))


def _site(path, line):
    return {"path": path, "line": line}


def _unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise v.SourceUniverseError(f"duplicate identity in catalogue or source: {key}")
        out[key] = value
    return out


def _compare(cat: dict, a011: dict, names) -> dict:
    def row(key, **extra):
        values = key if isinstance(key, tuple) else (key,)
        return dict(zip(names, values), **extra)
    return {
        "in_both": [row(k, catalogue=cat[k], a011=a011[k]) for k in sorted(cat.keys() & a011.keys())],
        "only_in_catalogue": [row(k, catalogue=cat[k]) for k in sorted(cat.keys() - a011.keys())],
        "only_in_a011": [row(k, a011=a011[k]) for k in sorted(a011.keys() - cat.keys())],
    }


def crosscheck(catalogue: dict, source: dict, identity: dict) -> dict:
    """``source`` is A011 ``scan_source`` output; ``identity`` is ``build_mio_identity`` for the evidence root."""
    check_source_hashes(catalogue, source["files"])
    if not identity["mio_state_indexed"]:
        raise v.SourceUniverseError("A011 did not index the evidence MIO state: " + identity["mio_state_reason"])
    cat_orgs = _unique((o["organization_id"], o) for o in catalogue["organizations"])
    cat_policies = _unique((p["policy_id"], _site(p["source_path"], p["source_line"])) for p in catalogue["policies"])
    cat_traits = _unique(
        ((o["organization_id"], t["token"]),
         dict(_site(o["source_path"], t["line"]), declaration_kind=t["declaration_kind"]))
        for o in catalogue["organizations"] for t in o["traits"])
    parse_failed = {u["path"] for u in source["unresolved_sites"] if u["reason"] == "SOURCE_PARSE_FAILED"}

    # Duplicated A011 names keep every site; they are never collapsed to one.
    a_orgs = {n: {"sites": [_site(d["path"], d["line"]) for d in defs]} for n, defs in source["organizations"].items()}
    a_policies = {n: {"sites": [_site(d["path"], d["line"]) for d in defs]} for n, defs in source["policies"].items()}
    candidate_lines = {(c["organization"], c["token"]): c["line"] for c in identity["source_candidates"]
                       if c["kind"] == "trait"}
    a_traits = {(n, t): _site(d["path"], candidate_lines.get((n, t)))
                for n, defs in source["organizations"].items() for d in defs for t in d["trait_tokens"]}

    orgs = _compare({n: _site(o["source_path"], o["source_line"]) for n, o in cat_orgs.items()},
                    a_orgs, ("organization",))
    traits = _compare(cat_traits, a_traits, ("organization", "token"))
    for r in orgs["only_in_catalogue"] + traits["only_in_catalogue"]:
        if r["catalogue"]["path"] in parse_failed:
            r["a011_note"] = "A011_SOURCE_PARSE_FAILED"

    save_rows = []
    for g in identity["organizations"]:
        name = g["source_organization_identity"]
        entry = cat_orgs.get(name)
        known = set() if entry is None else (
            {t["token"] for t in entry["traits"]}
            | {t["trait_token"] for t in entry["inherited_candidate_trait_refs"]})
        unlocked = sorted({i["token"] for i in identity["instances"] if i["numeric_save_id"] == g["numeric_save_id"]
                           and i["identity_reason"] == "EXACT_TOKEN_IN_SERIALIZED_UNLOCKED_TRAITS"})
        save_rows.append({
            "numeric_save_id": g["numeric_save_id"], "organization": name,
            "a011_source_binding": g["source_binding"],
            "catalogue": None if entry is None else _site(entry["source_path"], entry["source_line"]),
            "unlocked_candidate_tokens_missing_from_catalogue": sorted(set(unlocked) - known),
            "unlocked_candidate_tokens": unlocked,
            "selected_policies": "UNRESOLVED", "initial_traits": "UNRESOLVED",
            "activation": "UNRESOLVED", "applicability": "UNRESOLVED"})

    candidates = []
    for c in identity["source_candidates"]:
        if c["kind"] == "policy":
            hit = cat_policies.get(c["token"])
        elif c["kind"] == "trait":
            hit = cat_traits.get((c["organization"], c["token"]))
        else:
            entry = cat_orgs.get(c["organization"])
            lines = [] if entry is None else [t["line"] for t in entry["initial_trait"]]
            hit = _site(entry["source_path"], c["line"]) if c["line"] in lines else None
        candidates.append({"kind": c["kind"], "organization": c["organization"], "token": c["token"],
                           "a011": _site(c["path"], c["line"]), "catalogue": hit,
                           "presence": "IN_BOTH" if hit else "ONLY_IN_A011"})

    sets = {"organizations": orgs, "organization_traits": traits,
            "policies": _compare(cat_policies, a_policies, ("policy",))}
    counts = {name: {k: len(rows) for k, rows in group.items()} for name, group in sets.items()}
    counts["efficiency_candidates"] = {
        k: sum(c["presence"] == k for c in candidates) for k in ("IN_BOTH", "ONLY_IN_A011")}
    counts["save_organizations"] = {
        "serialized": len(save_rows), "in_catalogue": sum(r["catalogue"] is not None for r in save_rows)}
    return dict(
        sets, classification=CLASSIFICATION, snapshot_sha256=identity["snapshot_sha256"],
        save_organizations=save_rows, efficiency_candidates=candidates, counts=counts,
        a011_parse_failed_files=sorted(parse_failed), source_applicability_proven=False,
        factory_efficiency_execution_authorized=False, authoritative_modifier_ledger=None,
        primary_blocker="FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED")


def run() -> dict:
    catalogue = load_catalogue()
    v._require_zip(v.GAME_ZIP, v.GAME_ZIP_SHA256)
    source = scan_source(v.GAME_ZIP)
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    return crosscheck(catalogue, source, build_mio_identity(source, snapshot))


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        report = run()
    except v.SourceUniverseError as exc:
        print(f"MIO_CATALOGUE_CROSSCHECK_FAILED: {exc}", file=sys.stderr)
        return 2
    if argv:
        Path(argv[0]).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("MIO_CATALOGUE_CROSSCHECK_OK (diagnostic only):", json.dumps(report["counts"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
