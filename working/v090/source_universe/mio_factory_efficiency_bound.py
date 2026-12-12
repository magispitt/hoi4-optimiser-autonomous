"""A028: bound the MIO contribution to factory efficiency over every serialized MIO (diagnostics only).

For each military-industrial organisation serialized in the accepted pre-turn snapshot this lists every pinned-source
site that could give it a factory-efficiency key, whatever is selected:

* traits: every efficiency key anywhere inside the organisation block and every block it ``include``s
  (``trait``, ``add_trait``, ``override_trait``, ``initial_trait`` or any other position). ``remove_trait``,
  unlock requirements and mutual exclusions are ignored, so the list over-approximates;
* policies: every efficiency key anywhere inside each policy of the organisation's serialized ``allowed_policies``.
  That the serialized list is the complete set of selectable policies is NOT attested; every other policy carrying
  an efficiency key is listed beside the bound.

An "efficiency key" is any assignment key containing ``efficiency``, so keys under ``equipment_bonus`` count as well
as keys under ``production_bonus``. No unlocked, queued or after-state value is read for the bound. Selected traits
and policies stay UNRESOLVED; no magnitude is summed or applied; the v0.90 primary blocker is unchanged.

CLI:  python working/v090/source_universe/mio_factory_efficiency_bound.py [--write | --check] [--org NAME]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

import mio_catalogue_crosscheck as x
import verify_source_universe_extraction as v
from source_mio_identity import ORG_DIR, POLICY_DIR, ParseError, parse, scan_source  # path set up by x

CLASSIFICATION = "NON_AUTHORITATIVE_MIO_FACTORY_EFFICIENCY_BOUND"
REPORT_JSON = v.HERE / "MIO_FACTORY_EFFICIENCY_BOUND_REPORT.json"
REPORT_MD = v.HERE / "MIO_FACTORY_EFFICIENCY_BOUND_REPORT.md"
NONE = "BOUNDED_NONE_OVER_ALL_CANDIDATES"
LISTED = "ALTERNATIVES_LISTED_SELECTION_UNRESOLVED"


def efficiency_sites(body, context=()):
    """Every efficiency assignment under ``body``: (brace context, token of the nearest block, key, raw, line)."""
    out = []

    def walk(block, path, token):
        own = [val for k, val, _ in block if k == "token" and isinstance(val, str)]
        token = own[0] if len(own) == 1 else token
        for key, value, line in block:
            if isinstance(value, list):
                walk(value, path + (key or "",), token)
            elif key and not key.startswith("@") and "efficiency" in key:
                out.append((path, token, key, value, line))
    walk(body, tuple(context), None)
    return out


def _site(path, variables, hit):
    context, token, key, raw, line = hit
    value = variables.get(raw, raw) if raw.startswith("@") else raw
    return {"block": "/".join(context), "token": token, "key": key, "value_raw": raw,
            "value": None if value.startswith("@") else value, "path": path, "line": line}


def read_definitions(zip_path, organizations_wanted):
    """Parse the pinned MIO organisation and policy files into name -> efficiency sites."""
    orgs, policies, unparsed = {}, {}, {}
    with zipfile.ZipFile(zip_path) as z:
        for path in sorted(z.namelist()):
            is_org, is_policy = path.startswith(ORG_DIR), path.startswith(POLICY_DIR)
            if not (is_org or is_policy) or not path.endswith(".txt"):
                continue
            text = z.read(path).decode("utf-8-sig")
            try:
                tree = parse(text)
            except ParseError:
                unparsed[path] = text
                continue
            variables = {k: val for k, val, _ in tree if k and k.startswith("@") and isinstance(val, str)}
            for name, body, _ in tree:
                if not isinstance(body, list):
                    continue
                sites = [_site(path, variables, h) for h in efficiency_sites(body)]
                (orgs if is_org else policies).setdefault(name, []).append(sites)
    # An unparsed file must not be able to redefine anything the bound depends on.
    for path, text in unparsed.items():
        if path.startswith(POLICY_DIR):
            raise v.SourceUniverseError(f"policy file unparsed, bound impossible: {path}")
        clash = sorted(n for n in organizations_wanted
                       if re.search(r"(?m)^\s*%s\s*=\s*\{" % re.escape(n), text))
        if clash:
            raise v.SourceUniverseError(f"unparsed file {path} defines a needed organisation: {', '.join(clash)}")
    return orgs, policies, sorted(unparsed)


def include_chain(name, organizations):
    """A011 organisation blocks reached from ``name``; None if any step is missing, duplicated or cyclic."""
    chain, todo = [], [name]
    while todo:
        current = todo.pop(0)
        definitions = organizations.get(current)
        if current in chain or not definitions or len(definitions) != 1:
            return None
        chain.append(current)
        todo.extend(definitions[0]["include"])
    return chain


def bound(snapshot, source, org_sites, policy_sites):
    state = snapshot["mio_industrial_manufacturer_state"]
    serialized = state["all_serialized_organizations"]
    if serialized.get("presence") != "PRESENT" or not serialized.get("value"):
        raise v.SourceUniverseError("snapshot MIO organisations are not present")
    lines = {}
    for b in state["line_to_manufacturer_binding"]["value"]:
        lines.setdefault(b["manufacturer_numeric_id"], []).append(b["line_id"])
    carrying = sorted(n for n, defs in policy_sites.items() if any(defs))
    rows = []
    for org in sorted(serialized["value"], key=lambda o: o["numeric_save_id"]):
        name, allowed = org["source_organization_identity"], org["allowed_policies"]
        chain = include_chain(name, source["organizations"])
        if chain is None or any(len(org_sites.get(n, [])) != 1 for n in chain):
            raise v.SourceUniverseError(f"organisation include chain not uniquely resolved: {name}")
        missing = sorted(p for p in allowed if len(policy_sites.get(p, [])) != 1)
        if missing:
            raise v.SourceUniverseError(f"{name}: allowed policy not uniquely defined: {', '.join(missing)}")
        traits = [dict(s, defined_in=n) for n in chain for s in org_sites[n][0]]
        policies = [dict(s, policy=p) for p in sorted(allowed) for s in policy_sites[p][0]]
        rows.append({
            "numeric_save_id": org["numeric_save_id"], "organization": name, "include_chain": chain,
            "line_ids": sorted(lines.get(org["numeric_save_id"], [])),
            "serialized_allowed_policy_count": len(allowed),
            "trait_alternatives": traits, "policy_alternatives": policies,
            "efficiency_policies_not_in_serialized_allowed": [p for p in carrying if p not in allowed],
            "keys_reachable": sorted({s["key"] for s in traits + policies}),
            "bound": LISTED if traits or policies else NONE,
            "selected_policies": "UNRESOLVED", "selected_traits": "UNRESOLVED"})
    all_sites = [s for table in (org_sites, policy_sites) for defs in table.values() for d in defs for s in d]
    return {
        "classification": CLASSIFICATION,
        "snapshot_sha256": snapshot.get("canonical_snapshot_sha256"),
        "efficiency_keys_in_pinned_mio_source": sorted({s["key"] for s in all_sites}),
        "premises": [
            "Candidate traits are every block of the organisation and its include chain; no unlock state is read.",
            "Candidate policies are the serialized allowed_policies; completeness of that list is not attested.",
            "Only keys containing 'efficiency' count; equipment scope, conditions and magnitudes are not evaluated.",
        ],
        "counts": {
            "organizations": len(rows),
            "bounded_none": sum(r["bound"] == NONE for r in rows),
            "with_alternatives": sum(r["bound"] == LISTED for r in rows),
            "military_lines_bound": sum(len(r["line_ids"]) for r in rows),
            "military_lines_of_bounded_none_organizations": sum(len(r["line_ids"]) for r in rows if r["bound"] == NONE),
        },
        "organizations": rows,
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
        "primary_blocker": "FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED",
    }


def run() -> dict:
    catalogue = x.load_catalogue()
    v._require_zip(v.GAME_ZIP, v.GAME_ZIP_SHA256)
    source = scan_source(v.GAME_ZIP)
    x.check_source_hashes(catalogue, source["files"])
    snapshot = json.loads(x.SNAPSHOT.read_text(encoding="utf-8"))
    wanted = {o["source_organization_identity"]
              for o in snapshot["mio_industrial_manufacturer_state"]["all_serialized_organizations"]["value"]}
    for name in sorted(wanted):
        wanted |= set(include_chain(name, source["organizations"]) or [])
    org_sites, policy_sites, unparsed = read_definitions(v.GAME_ZIP, wanted)
    report = bound(snapshot, source, org_sites, policy_sites)
    # The A014-verified catalogue is an independent parse: its include chains must reach the same organisations.
    listed = {o["organization_id"]: set(o["include_chain_source_order"]) for o in catalogue["organizations"]}
    for row in report["organizations"]:
        if listed.get(row["organization"], set()) | {row["organization"]} != set(row["include_chain"]):
            raise v.SourceUniverseError(f"catalogue include chain differs: {row['organization']}")
    report["catalogue_member"] = x.MEMBER
    report["unparsed_organization_files_not_needed"] = unparsed
    return report


def markdown(report: dict) -> str:
    c = report["counts"]
    out = ["# MIO factory-efficiency bound (A028, diagnostics only)", "",
           f"{c['organizations']} serialized organisations: {c['bounded_none']} have no efficiency key in any candidate, "
           f"{c['with_alternatives']} have alternatives. {c['military_lines_bound']} military lines are bound to a "
           f"manufacturer; {c['military_lines_of_bounded_none_organizations']} of them to a bounded-none one.", "",
           *[f"- {p}" for p in report["premises"]], "",
           "Selected traits and policies stay UNRESOLVED; no value is summed or applied; "
           "`FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays open.", "",
           "| Organisation | Lines | Bound | Alternatives (source: key value, file:line) |", "|---|---|---|---|"]
    for r in report["organizations"]:
        alts = []
        for s in r["trait_alternatives"] + r["policy_alternatives"]:
            owner = s.get("policy") or s["token"] or s["block"]
            if s["block"].startswith("equipment_bonus/"):
                owner += f" [{s['block'].split('/')[1]}]"
            alts.append(f"{owner}: {s['key'].replace('production_efficiency_', '').replace('_factor', '')} "
                        f"{s['value']} ({s['path'].split('/', 2)[2]}:{s['line']})")
        out.append(f"| {r['organization']} | {len(r['line_ids'])} | "
                   f"{'none' if r['bound'] == NONE else 'alternatives'} | {'<br>'.join(alts) or '-'} |")
    return "\n".join(out) + "\n"


def _dump(report):
    return json.dumps(report, indent=1, sort_keys=True) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true", help="rewrite the committed JSON and Markdown reports")
    group.add_argument("--check", action="store_true", help="fail unless the committed reports are reproduced")
    ap.add_argument("--org", help="print the alternatives of one serialized organisation")
    args = ap.parse_args(argv)
    try:
        report = run()
    except v.SourceUniverseError as exc:
        print(f"MIO_FACTORY_EFFICIENCY_BOUND_FAILED: {exc}", file=sys.stderr)
        return 2
    if args.org:
        rows = [r for r in report["organizations"] if r["organization"] == args.org]
        if not rows:
            print("unknown organisation; serialized: " + ", ".join(r["organization"] for r in report["organizations"]),
                  file=sys.stderr)
            return 2
        print(json.dumps(rows[0], indent=1, sort_keys=True))
    outputs = ((REPORT_JSON, _dump(report)), (REPORT_MD, markdown(report)))
    for path, text in outputs:
        if args.write:
            path.write_text(text, encoding="utf-8")
        elif args.check and (not path.is_file() or path.read_text(encoding="utf-8") != text):
            print(f"MIO_FACTORY_EFFICIENCY_BOUND_STALE: {path.name}", file=sys.stderr)
            return 1
    print("MIO_FACTORY_EFFICIENCY_BOUND_OK (diagnostic only):", json.dumps(report["counts"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
