"""Anchor the 29 has_dlc sites the A025 scan could not anchor (A042, diagnostics only).

A025 anchors a matrix instance by walking its ``brace_path`` keys at the pinned
opening lines. 29 instances failed: three idea instances carry no brace path
(A033 later anchored their 39 modifier lines), and 26 MIO instances name the
save-identity organisation and the words ``trait``/``policy``/
``unresolved_source_site`` rather than the keys written in the file
(``add_trait = {``, ``mio_policy_x = {``).

This module anchors each of the 29 by LINE: the block that opens on the pinned
line (or the innermost block containing it), the factory-efficiency modifier
lines inside it, and the chain of enclosing blocks. It then reports whether a
``has_dlc`` lexically encloses a modifier line:

* ``GATED``: a ``has_dlc`` sits (directly or under AND/OR/NOT/NOR/NAND) in a
  block that is an ancestor of the modifier line, or in a ``limit`` block that
  is a direct child of such an ancestor;
* ``NOT_GATED``: anchored, and no such reference;
* ``UNANCHORED``: with the reason.

Lexical enclosure is structure, not activation: no DLC is marked enabled or
disabled (the bit order, A039, is unresolved), nothing is promoted and no
coverage-matrix category is rewritten.
"""
import hashlib
import zipfile
from collections import Counter

from source_dlc_gated_contributors import _tokenize

CLASSIFICATION = "NON_AUTHORITATIVE_DLC_UNANCHORED_SITE_ANCHORING"
REPORT_VERSION = 1
BOOLEAN_WRAPPERS = frozenset({"AND", "OR", "NOT", "NOR", "NAND"})
CONDITION_SIBLING_KEYS = frozenset({"limit"})
FACTORY_KEYS = frozenset({
    "production_factory_efficiency_gain_factor", "production_factory_max_efficiency_factor",
    "production_factory_start_efficiency_factor", "production_efficiency_cap_factor",
    "production_efficiency_gain_factor"})


def build_tree(tokens):
    """Blocks as dicts (key, open_line, open_idx, close_idx, parent). Tolerates unbalanced braces."""
    blocks, stack, stray = [], [], 0
    for i, (tok, line) in enumerate(tokens):
        if tok == "{":
            key = tokens[i - 2][0] if i >= 2 and tokens[i - 1][0] == "=" else None
            blocks.append({"id": len(blocks), "key": key, "open_line": line, "open_idx": i, "close_idx": None,
                           "parent": stack[-1] if stack else None})
            stack.append(len(blocks) - 1)
        elif tok == "}":
            if stack:
                blocks[stack.pop()]["close_idx"] = i
            else:
                stray += 1
    unclosed = len(stack)
    for b in blocks:
        if b["close_idx"] is None:
            b["close_idx"] = len(tokens)
    return blocks, {"unclosed_blocks": unclosed, "stray_closing_braces": stray}


def _chain(blocks, bid):
    out = []
    while bid is not None:
        out.append(bid)
        bid = blocks[bid]["parent"]
    return out  # innermost first


def _innermost(blocks, idx):
    best = None
    for b in blocks:
        if b["open_idx"] < idx < b["close_idx"] and (best is None or b["open_idx"] > blocks[best]["open_idx"]):
            best = b["id"]
    return best


def _describe(blocks, bid):
    b = blocks[bid]
    return {"key": b["key"], "open_line": b["open_line"]}


def _has_dlc_refs(tokens):
    return [(i, tokens[i + 2][0].strip('"'), tokens[i][1]) for i in range(len(tokens) - 2)
            if tokens[i][0] == "has_dlc" and tokens[i + 1][0] == "="]


def _holder(blocks, bid):
    """Block that holds a condition once AND/OR/NOT-style wrappers are stripped."""
    while bid is not None and blocks[bid]["key"] in BOOLEAN_WRAPPERS:
        bid = blocks[bid]["parent"]
    return bid


def _modifier_lines(tokens, blocks, site_bid, keys):
    """(token index, key, line) of factory-efficiency assignments inside the site block (or on its pinned line)."""
    b = blocks[site_bid]
    return [(i, tokens[i][0], tokens[i][1]) for i in range(b["open_idx"], b["close_idx"])
            if tokens[i][0] in keys and i + 1 < len(tokens) and tokens[i + 1][0] == "="]


def classify_modifier_line(tokens, blocks, refs, mod_idx):
    """Enclosing / non-enclosing has_dlc references for one modifier assignment."""
    mod_block = _innermost(blocks, mod_idx)
    ancestors = set(_chain(blocks, mod_block)) if mod_block is not None else set()
    enclosing = []
    for idx, dlc, line in refs:
        ref_block = _innermost(blocks, idx)
        holder = _holder(blocks, ref_block)
        if holder is None:
            continue
        if holder in ancestors:
            enclosing.append({"dlc": dlc, "line": line, "via": "ANCESTOR_BLOCK",
                              "holder": _describe(blocks, holder)})
        elif (blocks[holder]["key"] in CONDITION_SIBLING_KEYS and blocks[holder]["parent"] in ancestors):
            enclosing.append({"dlc": dlc, "line": line, "via": "LIMIT_SIBLING_OF_ANCESTOR",
                              "holder": _describe(blocks, holder)})
    return mod_block, enclosing


def _anchor_by_line(tokens, blocks, line):
    opening = [b["id"] for b in blocks if b["open_line"] == line]
    if opening:
        return min(opening, key=lambda i: blocks[i]["open_idx"]), "BLOCK_OPENS_ON_PINNED_LINE"
    idxs = [i for i, (_, ln) in enumerate(tokens) if ln == line]
    if not idxs:
        return None, "UNANCHORED_NO_TOKEN_AT_PINNED_LINE"
    inner = [_innermost(blocks, i) for i in idxs]
    inner = [b for b in inner if b is not None]
    if not inner:
        return None, "UNANCHORED_PINNED_LINE_OUTSIDE_EVERY_BLOCK"
    return max(inner, key=lambda i: blocks[i]["open_idx"]), "INNERMOST_BLOCK_CONTAINING_PINNED_LINE"


def _site_row(index, inst, tokens, blocks, refs, idea_lines):
    row = {"matrix_instance": index, "path": inst["path"], "source_domain": inst["source_domain"],
           "family": inst["family"], "matrix_category": inst["category"], "brace_path": inst["brace_path"],
           "opening_lines": inst["opening_lines"], "components": inst["components"]}
    mods, notes = [], []
    if idea_lines is not None:  # idea instance: A033 supplies the modifier assignments, we anchor each by line
        for ln in idea_lines:
            idxs = [i for i, (t, l) in enumerate(tokens) if l == ln["line"] and t == ln["key"]]
            if len(idxs) != 1:
                return dict(row, classification="UNANCHORED", anchor="UNANCHORED_A033_LINE_NOT_UNIQUE_TOKEN",
                            reason="A033 line %d key %s matches %d tokens" % (ln["line"], ln["key"], len(idxs)),
                            modifier_lines=[], site_block=None)
            mods.append((idxs[0], ln["key"], ln["line"], ln["brace_path"]))
        method = "A033_MODIFIER_LINES_ANCHORED_BY_LINE"
        site_bid = None
    else:
        site_bid, method = _anchor_by_line(tokens, blocks, inst["opening_lines"][0])
        if site_bid is None:
            return dict(row, classification="UNANCHORED", anchor=method, reason=method, modifier_lines=[],
                        site_block=None)
        keys = set(inst["modifier_keys"]) or FACTORY_KEYS
        found = _modifier_lines(tokens, blocks, site_bid, keys)
        if not found:
            return dict(row, classification="UNANCHORED", anchor="UNANCHORED_NO_MODIFIER_LINE_IN_SITE_BLOCK",
                        reason="no %s assignment inside the block at line %d" % (sorted(keys), inst["opening_lines"][0]),
                        modifier_lines=[], site_block=_describe(blocks, site_bid))
        mods = [(i, k, l, None) for i, k, l in found]
    out, gated = [], False
    for idx, key, line, a033_path in mods:
        mod_block, enclosing = classify_modifier_line(tokens, blocks, refs, idx)
        chain = [_describe(blocks, b) for b in reversed(_chain(blocks, mod_block))] if mod_block is not None else []
        if a033_path is not None and [c["key"] for c in chain] != a033_path:
            return dict(row, classification="UNANCHORED", anchor="UNANCHORED_CHAIN_DISAGREES_WITH_A033",
                        reason="line %d chain %s != A033 %s" % (line, [c["key"] for c in chain], a033_path),
                        modifier_lines=[], site_block=None)
        # references inside the entry block that do not enclose the modifier (allowed/available/visible, ...)
        entry = None
        if a033_path is not None:
            entry = next((b for b in _chain(blocks, mod_block) if blocks[b]["key"] == a033_path[-2]), None)
        else:
            entry = site_bid
        other = []
        if entry is not None:
            enc_lines = {(e["dlc"], e["line"]) for e in enclosing}
            for ridx, dlc, rline in refs:
                if blocks[entry]["open_idx"] < ridx < blocks[entry]["close_idx"] and (dlc, rline) not in enc_lines:
                    holder = _holder(blocks, _innermost(blocks, ridx))
                    other.append({"dlc": dlc, "line": rline,
                                  "holder": _describe(blocks, holder) if holder is not None else None})
        gated |= bool(enclosing)
        out.append({"line": line, "key": key, "enclosing_chain": chain, "enclosing_has_dlc": enclosing,
                    "entry_scope_non_enclosing_has_dlc": other})
    row.update(anchor="ANCHORED", anchor_method=method, modifier_lines=out,
               site_block=_describe(blocks, site_bid) if site_bid is not None else None,
               classification="GATED" if gated else "NOT_GATED", reason=None)
    return row


def build_report(matrix, dlc_report, idea_anchor, archive_path, a025_classify):
    """Pure given the parsed reports and the pinned archive. ``a025_classify`` is A025's classify_instance."""
    for r in (dlc_report, idea_anchor):
        _check = (r["source_sha256"], r["snapshot_sha256"])
        if _check != (matrix["source_sha256"], matrix["snapshot_sha256"]):
            raise ValueError("inputs disagree on source/snapshot identity")
    with open(archive_path, "rb") as fh:
        if hashlib.sha256(fh.read()).hexdigest() != matrix["source_sha256"]:
            raise ValueError("source archive identity mismatch")
    a033 = {i["instance"]: i["lines"] for i in idea_anchor["instances"]}
    cache, rows = {}, []
    with zipfile.ZipFile(archive_path) as zf:
        for n, inst in enumerate(matrix["instances"]):
            if inst["path"] not in cache:
                toks = _tokenize(zf.read(inst["path"]).decode("utf-8", "replace"))
                blocks, shape = build_tree(toks)
                cache[inst["path"]] = (toks, blocks, shape, _has_dlc_refs(toks))
            toks, blocks, shape, refs = cache[inst["path"]]
            if a025_classify(inst, toks)["anchor"].startswith("ANCHORED"):
                continue
            if inst["source_domain"] == "common/ideas" and n not in a033:
                rows.append(dict(_site_row(n, inst, toks, [], [], []), classification="UNANCHORED",
                                 anchor="UNANCHORED_NO_A033_LINES", reason="A033 did not list this instance"))
                continue
            rows.append(_site_row(n, inst, toks, blocks, refs, a033.get(n)))
    if len(rows) != dlc_report["unanchored_instance_count"]:
        raise ValueError("re-derived unanchored set (%d) disagrees with A025 (%d)"
                         % (len(rows), dlc_report["unanchored_instance_count"]))
    expect = Counter((u["path"], tuple(u["brace_path"])) for u in dlc_report["unanchored_instances"])
    if Counter((r["path"], tuple(r["brace_path"])) for r in rows) != expect:
        raise ValueError("re-derived unanchored sites disagree with A025's list")
    counts = Counter(r["classification"] for r in rows)
    return {
        "classification": CLASSIFICATION, "report_version": REPORT_VERSION,
        "source_sha256": matrix["source_sha256"], "snapshot_sha256": matrix["snapshot_sha256"],
        "a025_unanchored_instance_count": dlc_report["unanchored_instance_count"],
        "site_count": len(rows),
        "counts": {k: counts.get(k, 0) for k in ("GATED", "NOT_GATED", "UNANCHORED")},
        "by_domain": {d: {k: sum(1 for r in rows if r["source_domain"] == d and r["classification"] == k)
                          for k in ("GATED", "NOT_GATED", "UNANCHORED")}
                      for d in sorted({r["source_domain"] for r in rows})},
        "file_brace_shape": {p: v[2] for p, v in sorted(cache.items()) if any(r["path"] == p for r in rows)},
        "definitions": {"boolean_wrappers_stripped": sorted(BOOLEAN_WRAPPERS),
                        "limit_sibling_keys": sorted(CONDITION_SIBLING_KEYS),
                        "factory_keys_when_matrix_lists_none": sorted(FACTORY_KEYS)},
        "limits": [
            "Lexical enclosure is structure, not activation, selection or applicability proof.",
            "For MIO policy sites brace_path[0] is the save-identity organisation; policies are global blocks, so the "
            "anchor is the policy block at the pinned line, not an organisation block.",
            "No DLC is marked enabled or disabled (A039: bit order unresolved); no matrix category is rewritten.",
            "Magnitude and stacking are not resolved and no ledger is emitted."],
        "sites": rows,
        "all_required_contributors_resolved": False, "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False, "authoritative_modifier_ledger": False,
        "active_dlc_ids_status": "UNRESOLVED",
    }


def render_markdown(r):
    c = r["counts"]
    out = ["# Unanchored has_dlc sites (A042, non-authoritative diagnostics)", "",
           "Classification: `%s`. Source applicability proven: **false**; `active_dlc_ids` stays **UNRESOLVED**. "
           "Primary blocker `FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays **OPEN**." % r["classification"], "",
           "%d sites (A025 reported %d unanchored): **GATED %d**, **NOT_GATED %d**, **UNANCHORED %d**. Lexical "
           "enclosure is structure only." % (r["site_count"], r["a025_unanchored_instance_count"], c["GATED"],
                                           c["NOT_GATED"], c["UNANCHORED"]), "",
           "| # | Matrix | Source | Site block (line) | Modifier lines | Classification | Enclosing has_dlc |",
           "|---|---|---|---|---|---|---|"]
    for n, s in enumerate(r["sites"], 1):
        sb = s["site_block"]
        lines = ", ".join(str(m["line"]) for m in s["modifier_lines"]) or "-"
        enc = sorted({"%s@%d" % (e["dlc"], e["line"]) for m in s["modifier_lines"] for e in m["enclosing_has_dlc"]})
        out.append("| %d | %d | `%s` | %s | %s | %s | %s |" % (
            n, s["matrix_instance"], s["path"],
            ("`%s` (%d)" % (sb["key"], sb["open_line"])) if sb else "A033 idea lines", lines,
            s["classification"] + ("" if s["classification"] != "UNANCHORED" else " (%s)" % s["reason"]),
            ", ".join(enc) or "-"))
    out += ["", "## Limits", ""] + ["- " + x for x in r["limits"]] + [""]
    return "\n".join(out)
