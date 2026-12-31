"""Anchor the A025 unanchored contributor sites and classify them against has_dlc (A042, diagnostics only).

A025 listed 29 coverage-matrix instances it could not anchor: 3 `common/ideas` files with no brace path and 26
`common/military_industrial_organization` instances whose recorded brace-path keys are synthetic labels (`trait`,
`policy`, `unresolved_source_site`) rather than source tokens. This module anchors each by its pinned opening line (or,
for the idea files, by the modifier-key tokens themselves), walks the enclosing brace chain of every matching
modifier-key occurrence, and reports whether a `has_dlc` condition lexically encloses it.

GATED means: for every occurrence, some ancestor block of the modifier token (below the file level) has a direct-child
`has_dlc = <name>`. NOT_GATED means no occurrence has one. A site with some but not all occurrences enclosed is
GATED_PARTIAL (reported, never collapsed). UNANCHORED carries a reason. Lexical enclosure is structure only: it is not
activation, selection or applicability proof, no DLC is marked enabled or disabled (A039 found no decoded DLC set), and
no matrix category is rewritten.
"""
import hashlib
import json
import zipfile
from collections import Counter

from source_dlc_gated_contributors import _tokenize

CLASSIFICATION = "NON_AUTHORITATIVE_DLC_UNANCHORED_SITE_CLASSIFICATION"
REPORT_VERSION = 1
CLASSES = ("GATED", "GATED_PARTIAL", "NOT_GATED", "UNANCHORED")


def _parse(tokens):
    """Tolerant brace tree: returns (blocks, defects). Blocks left open at EOF get close=len(tokens) and an unmatched
    `}` is skipped; both are recorded in defects (the pinned idea files persia, switzerland and SOV have unbalanced braces)."""
    blocks, stack, defects = [], [], []
    for i, (t, line) in enumerate(tokens):
        if t == "{":
            key = tokens[i - 2][0] if i >= 2 and tokens[i - 1][0] == "=" else None
            kline = tokens[i - 2][1] if key is not None else line
            blocks.append({"key": key, "line": kline, "open": i, "close": None, "parent": stack[-1] if stack else None})
            stack.append(len(blocks) - 1)
        elif t == "}":
            if stack:
                blocks[stack.pop()]["close"] = i
            else:
                defects.append({"defect": "UNMATCHED_CLOSE_BRACE", "line": line})
    for n in stack:
        blocks[n]["close"] = len(tokens)
        defects.append({"defect": "BLOCK_NEVER_CLOSED", "container": blocks[n]["key"], "opening_line": blocks[n]["line"]})
    return blocks, defects


def _innermost(blocks, idx):
    best = None
    for n, b in enumerate(blocks):
        if b["open"] < idx < b["close"] and (best is None or b["open"] > blocks[best]["open"]):
            best = n
    return best


def _chain(blocks, n):
    out = []
    while n is not None:
        out.append(n)
        n = blocks[n]["parent"]
    return out[::-1]  # outermost first


def _direct_dlc(tokens, blocks, n):
    b, depth, refs = blocks[n], 0, []
    for i in range(b["open"] + 1, b["close"]):
        t = tokens[i][0]
        if t == "{":
            depth += 1
        elif t == "}":
            depth -= 1
        elif t == "has_dlc" and depth == 0 and tokens[i + 1][0] == "=":
            refs.append({"dlc": tokens[i + 2][0].strip('"'), "line": tokens[i][1]})
    return refs


def _occurrences(tokens, blocks, keys, lo, hi):
    out = []
    for i in range(lo, hi):
        if tokens[i][0] in keys and i + 1 < len(tokens) and tokens[i + 1][0] == "=":
            n = _innermost(blocks, i)
            chain = _chain(blocks, n) if n is not None else []
            enclosing = []
            for c in chain:
                refs = _direct_dlc(tokens, blocks, c)
                if refs:
                    enclosing.append({"container": blocks[c]["key"], "opening_line": blocks[c]["line"], "has_dlc": refs})
            near = sorted({tokens[j + 2][0].strip('"') for c in chain[-2:] for j in range(blocks[c]["open"], blocks[c]["close"] - 2)
                           if tokens[j][0] == "has_dlc" and tokens[j + 1][0] == "="})
            out.append({"modifier_key": tokens[i][0], "line": tokens[i][1],
                        "has_dlc_names_anywhere_in_nearest_two_ancestors_not_enclosure": near,
                        "container_path": [blocks[c]["key"] for c in chain],
                        "container_lines": [blocks[c]["line"] for c in chain],
                        "enclosing_has_dlc": enclosing})
    return out


def _entry_has_dlc_elsewhere(tokens, lo, hi):
    return sorted({tokens[i + 2][0].strip('"') for i in range(lo, hi - 2)
                   if tokens[i][0] == "has_dlc" and tokens[i + 1][0] == "="})


def classify_site(instance, tokens, parsed):
    blocks, defects = parsed
    keys = set(instance["modifier_keys"]) or {"production_efficiency_cap_factor", "production_efficiency_gain_factor"}
    base = {"path": instance["path"], "source_domain": instance["source_domain"],
            "matrix_brace_path": instance["brace_path"], "matrix_opening_lines": instance["opening_lines"],
            "matrix_category": instance["category"], "modifier_keys": sorted(instance["modifier_keys"])}
    lines = instance["opening_lines"]
    if not lines:
        lo, hi, scope = 0, len(tokens), "FILE"
        scope_block = None
    else:
        at = [n for n, b in enumerate(blocks) if b["line"] == lines[0] and b["key"] is not None]
        if at:
            n = min(at, key=lambda k: blocks[k]["open"])
            lo, hi, scope, scope_block = blocks[n]["open"], blocks[n]["close"], "BLOCK_OPENING_AT_PINNED_LINE", n
        else:
            tok = [i for i, (t, l) in enumerate(tokens) if l == lines[0] and t in keys]
            if not tok:
                return dict(base, anchor="UNANCHORED", reason="NO_BLOCK_OPENER_OR_MODIFIER_KEY_AT_PINNED_LINE",
                            classification="UNANCHORED", occurrences=[])
            lo, hi, scope, scope_block = tok[0], tok[0] + 1, "MODIFIER_TOKEN_AT_PINNED_LINE", None
    occ = _occurrences(tokens, blocks, keys, lo, hi if scope != "MODIFIER_TOKEN_AT_PINNED_LINE" else hi)
    if not occ:
        return dict(base, anchor="UNANCHORED", reason="NO_MODIFIER_KEY_OCCURRENCE_IN_ANCHORED_SCOPE",
                    anchor_scope=scope, classification="UNANCHORED", occurrences=[])
    gated = sum(1 for o in occ if o["enclosing_has_dlc"])
    cls = "GATED" if gated == len(occ) else "GATED_PARTIAL" if gated else "NOT_GATED"
    row = dict(base, anchor="ANCHORED", anchor_scope=scope, classification=cls, occurrences=occ,
               gated_occurrences=gated, occurrence_count=len(occ), file_brace_defects=defects)
    if scope_block is not None:
        row["scope_block"] = {"key": blocks[scope_block]["key"], "line": blocks[scope_block]["line"]}
        row["has_dlc_names_anywhere_in_scope_block"] = _entry_has_dlc_elsewhere(tokens, lo, hi)
    return row


def build_report(matrix, dlc, archive_path):
    if not str(matrix.get("classification", "")).startswith("NON_AUTHORITATIVE"):
        raise ValueError("requires a non-authoritative coverage matrix")
    if matrix.get("source_applicability_proven") is not False or matrix.get("factory_efficiency_execution_authorized") is not False:
        raise ValueError("requires fail-closed coverage matrix")
    if dlc.get("source_sha256") != matrix.get("source_sha256") or dlc.get("snapshot_sha256") != matrix.get("snapshot_sha256"):
        raise ValueError("A025 report and coverage matrix identity mismatch")
    with open(archive_path, "rb") as fh:
        if hashlib.sha256(fh.read()).hexdigest() != matrix["source_sha256"]:
            raise ValueError("source archive identity mismatch")
    wanted = {(u["path"], tuple(u["brace_path"]), u["anchor"]) for u in dlc["unanchored_instances"]}
    targets = [i for i in matrix["instances"]
               if any(i["path"] == p and tuple(i["brace_path"]) == b for p, b, _ in wanted)]
    if len(targets) != dlc["unanchored_instance_count"] or len(targets) != len(dlc["unanchored_instances"]):
        raise ValueError("A025 unanchored list does not match the coverage matrix instances")
    cache, rows = {}, []
    with zipfile.ZipFile(archive_path) as zf:
        for inst in targets:
            if inst["path"] not in cache:
                toks = _tokenize(zf.read(inst["path"]).decode("utf-8", "replace"))
                cache[inst["path"]] = (toks, _parse(toks))
            rows.append(classify_site(inst, *cache[inst["path"]]))
    counts = Counter(r["classification"] for r in rows)
    by_cat = Counter(r["matrix_category"] for r in rows)
    return {
        "classification": CLASSIFICATION, "report_version": REPORT_VERSION,
        "source_sha256": matrix["source_sha256"], "snapshot_sha256": matrix["snapshot_sha256"],
        "site_count": len(rows), "a025_unanchored_instance_count": dlc["unanchored_instance_count"],
        "classification_counts": {c: counts.get(c, 0) for c in CLASSES},
        "matrix_category_counts": dict(sorted(by_cat.items())),
        "distinct_has_dlc_names_enclosing": sorted({e["dlc"] for r in rows for o in r["occurrences"]
                                                     for x in o["enclosing_has_dlc"] for e in x["has_dlc"]}),
        "rows": rows,
        "interpretation": ("Lexical enclosure by a direct-child has_dlc of an ancestor block is structure, not "
                           "activation: no DLC is marked enabled or disabled (active_dlc_ids stays UNRESOLVED, A039) "
                           "and no matrix category is rewritten."),
        "all_required_contributors_resolved": False,
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": False,
    }


def dumps(report):
    return json.dumps(report, indent=2, sort_keys=True) + "\n"


def render_markdown(r):
    c = r["classification_counts"]
    out = ["# Unanchored has_dlc sites (A042, non-authoritative diagnostics)", "",
           "Classification: `%s`. Source applicability proven: **false**; execution authorized: **false**. Primary blocker "
           "`FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays **OPEN**." % r["classification"], "",
           "%d sites (A025 unanchored: %d). GATED %d, GATED_PARTIAL %d, NOT_GATED %d, UNANCHORED %d. Distinct DLC names "
           "enclosing a modifier: %s." % (r["site_count"], r["a025_unanchored_instance_count"], c["GATED"], c["GATED_PARTIAL"],
                                          c["NOT_GATED"], c["UNANCHORED"],
                                          ", ".join("`%s`" % n for n in r["distinct_has_dlc_names_enclosing"]) or "none"), "",
           "| # | Source | Matrix path | Anchor | Class | Occurrences (line: container path) |", "|---|---|---|---|---|---|"]
    for n, s in enumerate(r["rows"], 1):
        occ = "; ".join("%d: %s" % (o["line"], "/".join(str(k) for k in o["container_path"]) or "(file)")
                        for o in s["occurrences"][:3])
        if len(s["occurrences"]) > 3:
            occ += "; +%d more" % (len(s["occurrences"]) - 3)
        out.append("| %d | `%s` | %s | %s | %s | %s |" % (n, s["path"], "/".join(s["matrix_brace_path"]) or "(none)",
                                                         s.get("reason", s["anchor_scope"]), s["classification"], occ or "-"))
    out += ["", "## Interpretation limits", "", "- " + r["interpretation"],
            "- A site's classification covers the modifier-key occurrences found in its anchored scope; for the three "
            "`common/ideas` files the scope is the whole file because the matrix recorded no brace path or line.", ""]
    return "\n".join(out)
