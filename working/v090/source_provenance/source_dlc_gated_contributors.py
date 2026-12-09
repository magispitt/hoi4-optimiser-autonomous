"""DLC-gated factory-efficiency contributors and the DLC bitset decoder search (A025, diagnostics only).

The accepted pre-turn snapshot stores DLC state as the integer bitset 257535
(`campaign dlcs bitset`) and v3 `active_dlc_ids` is UNRESOLVED because no
source-defined bit order is known. This module

1. searches the pinned game archive and the repository evidence for a
   source-defined bit order and decodes the bitset ONLY if one is found (the
   search is recorded, never skipped); and
2. lists every coverage-matrix (A022) contributor instance whose source block
   lexically references `has_dlc`, with the DLC names, so the effect of the
   unresolved field on the v0.90 blocker is bounded.

A lexical `has_dlc` is never proof that the DLC condition gates the
factory-efficiency modifier, and no DLC is marked enabled or disabled here.
No bit order is inferred from naming, ordering or after-state values.
"""
import hashlib
import json
import re
import zipfile
from collections import Counter, defaultdict

CLASSIFICATION = "NON_AUTHORITATIVE_DLC_GATED_CONTRIBUTOR_BOUND"
REPORT_VERSION = 1
BITSET_FIELD = "campaign dlcs bitset"
# Archive-member name patterns that could carry a DLC manifest or bit order.
MANIFEST_NAME = re.compile(r"(^|/)(dlc|dlc_load|dlc_signature|launcher|settings)[^/]*\.(dlc|json|txt|yml|mod)$", re.I)
# Text that could define a numeric DLC id/bit order. `has_dlc` alone never does.
BIT_ORDER_TEXT = re.compile(rb"dlc_signature|dlc_bit|dlc_mask|dlc_id\b|bit[ _-]?order|bit[ _-]?position", re.I)
# Source-domain -> index in brace_path of the entry (one technology, idea, trait, ...)
# whose block can lexically gate its own modifier. Shallower levels are shared
# wrappers (e.g. `ideas`, `technologies`) and are reported separately.
ENTRY_LEVEL = {
    "common/bop": 0,
    "common/dynamic_modifiers": 0,
    "common/modifiers": 0,
    "common/technologies": 1,
    "common/country_leader": 1,
    "common/national_focus": 1,
    "common/military_industrial_organization": 0,
}
TOKEN = re.compile(r'"(?:[^"\\\n]|\\.)*"|[A-Za-z_][A-Za-z_0-9.:@-]*|[{}=]|[^\s{}="#]+')


def _tokenize(text):
    """Tokens (value, line) with quoted strings kept whole and comments removed."""
    out = []
    for no, line in enumerate(text.splitlines(), 1):
        quote = False
        cut = len(line)
        for i, c in enumerate(line):
            if c == '"':
                quote = not quote
            elif c == "#" and not quote:
                cut = i
                break
        for m in TOKEN.finditer(line[:cut]):
            out.append((m.group(), no))
    return out


def _block_end(tokens, open_index):
    depth = 0
    for i in range(open_index, len(tokens)):
        if tokens[i][0] == "{":
            depth += 1
        elif tokens[i][0] == "}":
            depth -= 1
            if depth == 0:
                return i
    raise ValueError("unbalanced braces")


def _find_block(tokens, key, line, lo, hi):
    for i in range(lo, hi - 2):
        if tokens[i][0] == key and tokens[i][1] == line and tokens[i + 1][0] == "=" and tokens[i + 2][0] == "{":
            return i + 2, _block_end(tokens, i + 2)
    return None


def has_dlc_refs(tokens, lo, hi, direct_only=False):
    """(name, line) for each `has_dlc = <name>` between token indices lo..hi.

    direct_only keeps only references that are direct children of the block
    (nesting depth 0 relative to lo), used for shared wrapper levels so that
    sibling entries' references are never attributed to the wrapper.
    """
    refs, depth = [], 0
    for i in range(lo, hi - 2):
        t = tokens[i][0]
        if t == "{":
            depth += 1
        elif t == "}":
            depth -= 1
        elif t == "has_dlc" and tokens[i + 1][0] == "=" and (not direct_only or depth == 0):
            refs.append((tokens[i + 2][0].strip('"'), tokens[i][1]))
    return refs


def instance_dlc_refs(instance, tokens):
    """Per-level lexical has_dlc references for one matrix instance, or an unanchored reason."""
    path, lines = instance["brace_path"], instance["opening_lines"]
    if path and len(lines) == 1 and len(path) > 1:
        # Line-scoped (MIO) instances pin one opening line: the `trait = {` block (path[-2]) that holds token path[-1].
        span = _find_block(tokens, path[-2], lines[0], 0, len(tokens))
        if span is None:
            return {"anchor": "UNANCHORED_BLOCK_NOT_FOUND_AT_PINNED_LINE", "levels": []}
        refs = has_dlc_refs(tokens, span[0] + 1, span[1])
        return {"anchor": "ANCHORED_INNERMOST_KEY_ONLY", "levels": [
            {"level": len(path) - 2, "container": path[-2], "opening_line": lines[0],
             "own_has_dlc": [{"dlc": n, "line": l} for n, l in refs]}]}
    if not path or len(path) != len(lines):
        return {"anchor": "UNANCHORED_NO_BRACE_PATH", "levels": []}
    lo, hi, spans = 0, len(tokens), []
    for key, line in zip(path, lines):
        span = _find_block(tokens, key, line, lo, hi)
        if span is None:
            return {"anchor": "UNANCHORED_BLOCK_NOT_FOUND_AT_PINNED_LINE", "levels": []}
        spans.append(span)
        lo, hi = span
    levels = []
    for k, (start, end) in enumerate(spans):
        if k < entry_level(instance):
            refs = has_dlc_refs(tokens, start + 1, end, direct_only=True)
        else:
            refs = has_dlc_refs(tokens, start + 1, end)
        if k + 1 < len(spans):
            cs, ce = spans[k + 1]
            refs = [r for r in refs if not _within(tokens, start, end, cs, ce, r)]
        levels.append({"level": k, "container": path[k], "opening_line": lines[k],
                       "own_has_dlc": [{"dlc": n, "line": l} for n, l in refs]})
    return {"anchor": "ANCHORED", "levels": levels}


def _within(tokens, start, end, cs, ce, ref):
    """True if the reference's token lies inside the child block (cs..ce)."""
    name, line = ref
    for i in range(cs, ce):
        if tokens[i][0] == "has_dlc" and tokens[i][1] == line and tokens[i + 2][0].strip('"') == name:
            return True
    return False


def entry_level(instance):
    domain = instance.get("source_domain")
    if domain in ENTRY_LEVEL:
        return min(ENTRY_LEVEL[domain], max(len(instance["brace_path"]) - 1, 0))
    # decisions, ideas: the entry is the container directly above the modifier block.
    return max(len(instance["brace_path"]) - 2, 0)


def classify_instance(instance, tokens):
    r = instance_dlc_refs(instance, tokens)
    row = {"path": instance["path"], "source_domain": instance["source_domain"],
           "brace_path": instance["brace_path"], "opening_lines": instance["opening_lines"],
           "matrix_category": instance["category"], "components": instance["components"],
           "anchor": r["anchor"]}
    if not r["anchor"].startswith("ANCHORED"):
        row.update(has_dlc_reference="UNKNOWN_UNANCHORED", entry_scoped_dlcs=[], wrapper_level_dlcs=[],
                   entry_level=None)
        return row
    e = entry_level(instance)
    if r["anchor"] == "ANCHORED_INNERMOST_KEY_ONLY":
        e = r["levels"][0]["level"]
    entry = [x for lv in r["levels"] if lv["level"] >= e for x in lv["own_has_dlc"]]
    wrapper = [x for lv in r["levels"] if lv["level"] < e for x in lv["own_has_dlc"]]
    row.update(entry_level=e,
               entry_scoped_dlcs=sorted({x["dlc"] for x in entry}),
               entry_scoped_references=entry,
               wrapper_level_dlcs=sorted({x["dlc"] for x in wrapper}),
               has_dlc_reference="LEXICAL_REFERENCE_IN_ENTRY_SCOPE" if entry else "NO_LEXICAL_REFERENCE_IN_ENTRY_SCOPE")
    return row


def popcount_facts(bitset):
    """Pure arithmetic facts about the integer; not a decode."""
    bits = [i for i in range(bitset.bit_length()) if bitset >> i & 1]
    return {"value": bitset, "binary": bin(bitset), "set_bit_count": len(bits),
            "highest_set_bit_index": bits[-1] if bits else None, "set_bit_indices_are_NOT_dlc_identities": bits}


def decoder_search(archive_path, repo_files):
    """Record what was searched for a source-defined bit order; decode only if one is found."""
    members, manifest_like, text_hits, dlc_loc = 0, [], [], []
    with zipfile.ZipFile(archive_path) as zf:
        for name in zf.namelist():
            if name.endswith("/"):
                continue
            members += 1
            if MANIFEST_NAME.search(name):
                manifest_like.append(name)
            if re.search(r"dlc", name, re.I):
                dlc_loc.append(name)
            hits = BIT_ORDER_TEXT.findall(zf.read(name))
            if hits:
                text_hits.append({"member": name, "matches": sorted({h.decode().lower() for h in hits})})
    repo_hits = []
    for path, data in repo_files:
        if BIT_ORDER_TEXT.search(data):
            repo_hits.append(path)
    found = bool(text_hits)
    return {"archive_members_scanned": members,
            "archive_members_with_dlc_in_name": sorted(dlc_loc),
            "archive_manifest_like_member_names": sorted(manifest_like),
            "archive_members_with_bit_order_text": text_hits,
            "repository_files_scanned": len(repo_files),
            "repository_files_with_bit_order_text": sorted(repo_hits),
            "patterns_searched": [MANIFEST_NAME.pattern, BIT_ORDER_TEXT.pattern.decode()],
            "source_defined_bit_order_found": found,
            "decoded_dlc_ids": None,
            "decode_status": ("CANDIDATE_TEXT_FOUND_NOT_ACCEPTED_AS_BIT_ORDER_WITHOUT_REVIEW" if found
                              else "UNRESOLVED_NO_SOURCE_DEFINED_BIT_ORDER"),
            "no_inference": "No bit order is inferred from naming, alphabetical or release order, or after-state values."}


def build_report(matrix, snapshot, archive_path, repo_files=()):
    if not str(matrix.get("classification", "")).startswith("NON_AUTHORITATIVE"):
        raise ValueError("requires a non-authoritative coverage matrix")
    if (matrix.get("source_applicability_proven") is not False
            or matrix.get("factory_efficiency_execution_authorized") is not False):
        raise ValueError("requires fail-closed coverage matrix")
    if matrix.get("snapshot_sha256") != snapshot.get("canonical_snapshot_sha256"):
        raise ValueError("snapshot identity mismatch")
    with open(archive_path, "rb") as fh:
        if hashlib.sha256(fh.read()).hexdigest() != matrix.get("source_sha256"):
            raise ValueError("source archive identity mismatch")
    dlcs = _find_dlcs(snapshot)
    if dlcs is None or dlcs.get("presence") != "PRESENT" or not isinstance(dlcs.get("value"), int):
        raise ValueError("snapshot DLC bitset not PRESENT")
    cache, rows = {}, []
    with zipfile.ZipFile(archive_path) as zf:
        for inst in matrix["instances"]:
            if inst["path"] not in cache:
                cache[inst["path"]] = _tokenize(zf.read(inst["path"]).decode("utf-8", "replace"))
            rows.append(classify_instance(inst, cache[inst["path"]]))
    gated = [r for r in rows if r["has_dlc_reference"] == "LEXICAL_REFERENCE_IN_ENTRY_SCOPE"]
    names = Counter(n for r in gated for n in r["entry_scoped_dlcs"])
    by_cat = Counter(r["matrix_category"] for r in gated)
    by_domain = defaultdict(Counter)
    for r in gated:
        by_domain[r["source_domain"]][r["matrix_category"]] += 1
    unanchored = [r for r in rows if not r["anchor"].startswith("ANCHORED")]
    return {
        "classification": CLASSIFICATION, "report_version": REPORT_VERSION,
        "source_sha256": matrix["source_sha256"], "snapshot_sha256": matrix["snapshot_sha256"],
        "matrix_instance_count": matrix["instance_count"],
        "bitset": popcount_facts(dlcs["value"]),
        "bitset_snapshot_field": {"presence": dlcs["presence"], "source_path": dlcs.get("source_path")},
        "decoder_search": decoder_search(archive_path, list(repo_files)),
        "distinct_has_dlc_names_in_entry_scope": sorted(names),
        "distinct_has_dlc_name_count_in_entry_scope": len(names),
        "gated_instance_count": len(gated),
        "gated_by_matrix_category": {k: by_cat.get(k, 0) for k in ("RESOLVED_ACTIVE", "RESOLVED_INACTIVE", "UNRESOLVED")},
        "gated_by_domain": {d: dict(c) for d, c in sorted(by_domain.items())},
        "unanchored_instance_count": len(unanchored),
        "unanchored_instances": [{"path": r["path"], "brace_path": r["brace_path"], "anchor": r["anchor"]} for r in unanchored],
        "bound": {
            "resolved_active_with_lexical_has_dlc": [r for r in gated if r["matrix_category"] == "RESOLVED_ACTIVE"],
            "unresolved_with_lexical_has_dlc_count": by_cat.get("UNRESOLVED", 0),
            "statement": ("A lexical has_dlc is not proof that the DLC condition gates the factory-efficiency "
                          "modifier. The unresolved DLC bitset can change the applicability of exactly the listed "
                          "instances and no others reached by this scan; RESOLVED_INACTIVE instances stay inactive "
                          "for their other, independently resolved reasons."),
        },
        "rows": gated,
        "all_required_contributors_resolved": False,
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": False,
        "active_dlc_ids_status": "UNRESOLVED",
    }


def _find_dlcs(snapshot):
    """Locate the {presence, value} object stored under key `dlcs` (depth-first)."""
    stack = [snapshot]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            if isinstance(cur.get("dlcs"), dict) and "presence" in cur["dlcs"]:
                return cur["dlcs"]
            stack.extend(cur.values())
    return None


def render_markdown(report):
    d = report["decoder_search"]
    b = report["bitset"]
    out = ["# DLC-gated contributors and the DLC bitset (A025, non-authoritative diagnostics)", "",
           "Classification: `%s`. Source applicability proven: **false**; factory-efficiency execution authorized: "
           "**false**; `active_dlc_ids` stays **UNRESOLVED**. Primary blocker "
           "`FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays **OPEN**." % report["classification"], "",
           "Source sha256 `%s`; snapshot sha256 `%s`." % (report["source_sha256"], report["snapshot_sha256"]), "",
           "## Bitset decoder search", "",
           "Snapshot value `%d` (`%s`): %d bits set, highest index %d. These are arithmetic facts, **not** DLC "
           "identities." % (b["value"], b["binary"], b["set_bit_count"], b["highest_set_bit_index"]), "",
           "Searched %d pinned-archive members and %d repository files (patterns in the JSON). Archive members with "
           "`dlc` in the name: %s. Manifest-like member names: %s. Archive members with bit-order text: %d. "
           "Repository files with bit-order text: %s." % (
               d["archive_members_scanned"], d["repository_files_scanned"],
               ", ".join("`%s`" % x for x in d["archive_members_with_dlc_in_name"]) or "none",
               ", ".join("`%s`" % x for x in d["archive_manifest_like_member_names"]) or "none",
               len(d["archive_members_with_bit_order_text"]),
               ", ".join("`%s`" % x for x in d["repository_files_with_bit_order_text"]) or "none"), "",
           "Decode status: **%s**. %s" % (d["decode_status"], d["no_inference"]), "",
           "## Contributors whose source block lexically references `has_dlc`", "",
           "%d of %d matrix instances reference `has_dlc` in their entry scope (RESOLVED_ACTIVE %d, "
           "RESOLVED_INACTIVE %d, UNRESOLVED %d); %d distinct DLC names; %d instances could not be anchored." % (
               report["gated_instance_count"], report["matrix_instance_count"],
               report["gated_by_matrix_category"]["RESOLVED_ACTIVE"], report["gated_by_matrix_category"]["RESOLVED_INACTIVE"],
               report["gated_by_matrix_category"]["UNRESOLVED"], report["distinct_has_dlc_name_count_in_entry_scope"],
               report["unanchored_instance_count"]), "",
           "DLC names: %s." % (", ".join("`%s`" % n for n in report["distinct_has_dlc_names_in_entry_scope"]) or "none"), "",
           "| Domain | Source | Entry | Category | DLC names | Lines |", "|---|---|---|---|---|---|"]
    for r in report["rows"]:
        out.append("| %s | `%s` | `%s` | %s | %s | %s |" % (
            r["source_domain"], r["path"], r["brace_path"][r["entry_level"]], r["matrix_category"],
            ", ".join(r["entry_scoped_dlcs"]), ", ".join(str(x["line"]) for x in r["entry_scoped_references"])))
    out += ["", "## Interpretation limits", "",
            "- `has_dlc` is a lexical hit inside the entry's own block (entry level chosen per source domain, listed in "
            "the module); it can sit in an unrelated trigger or effect of that entry and is not proof of gating.",
            "- Hits at wrapper levels shared by many entries are recorded per row only as `wrapper_level_dlcs` in the "
            "JSON when present and are not attributed to any entry.",
            "- A DLC name mapped to a bit would need a source-defined order; none was found, so no DLC is marked "
            "enabled or disabled and no instance is promoted.", ""]
    return "\n".join(out)
