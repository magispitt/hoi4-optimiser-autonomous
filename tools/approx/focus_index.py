"""Focus-tree index over the pinned HOI4 1.19.2 game files (PLANNING_APPROXIMATION).

Reads ``common/national_focus/*.txt`` and ``common/defines/00_defines.lua`` read-only
from ``baseline/v089/project/HOI4 basic information.zip``. Never writes to or feeds
back into certified v0.89, frozen designers/simulators, exact owners, evidence or
audits, and is never exactness evidence.

Value provenance tags:
  SOURCE_DERIVED  read directly from the game files (or arithmetic on such values);
  APPROXIMATED    a named simplification was applied;
  UNRESOLVED      the source has logic this tool does not evaluate.

Tree-to-country matching uses only lexical ``tag = X`` assignments inside a tree's
``country`` block. Every other condition in that block (has_dlc, factor weights,
NOT/OR logic, ...) is listed as UNRESOLVED and never evaluated.

CLI:  python -m tools.approx.focus_index --tag ROM [--format json|markdown|text] [--zip PATH]
"""
from __future__ import annotations

import argparse
import json
import re
import sys

from tools.approx import cache
from tools.approx.clausewitz import entries, first_scalar, open_pinned, parse_text, read_member, walk

CLASSIFICATION = "PLANNING_APPROXIMATION"
FOCUS_DIR = "common/national_focus/"
DEFINES = "common/defines/00_defines.lua"
NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)\Z")
FOCUS_KINDS = ("focus", "shared_focus", "joint_focus")
BASE_DAYS_NOTE = ("cost x NFocus.FOCUS_POINT_DAYS; base duration only — focus-speed modifiers "
                  "and peace/war progress rates are not applied")


def tagged(value, status, note=None):
    out = {"value": value, "status": status}
    if note:
        out["note"] = note
    return out


def read_focus_point_days(zf):
    text = read_member(zf, DEFINES)
    m = re.search(r"\bNFocus\s*=\s*\{(.*?)\n\}", text, re.S)
    if not m:
        raise ValueError("NFocus block not found in " + DEFINES)
    body = re.sub(r"--[^\n]*", "", m.group(1))
    d = re.search(r"\bFOCUS_POINT_DAYS\s*=\s*([0-9.]+)", body)
    if not d:
        raise ValueError("NFocus.FOCUS_POINT_DAYS not found in " + DEFINES)
    v = float(d.group(1))
    return int(v) if v.is_integer() else v


def read_focus_progress(zf):
    """``{"peace": rate, "war": rate}`` from NFocus.FOCUS_PROGRESS_PEACE / FOCUS_PROGRESS_WAR."""
    m = re.search(r"\bNFocus\s*=\s*\{(.*?)\n\}", read_member(zf, DEFINES), re.S)
    body = re.sub(r"--[^\n]*", "", m.group(1)) if m else ""
    out = {}
    for name in ("peace", "war"):
        d = re.search(r"\bFOCUS_PROGRESS_%s\s*=\s*([0-9.]+)" % name.upper(), body)
        if not d:
            raise ValueError(f"NFocus.FOCUS_PROGRESS_{name.upper()} not found in {DEFINES}")
        out[name] = float(d.group(1))
    return out


def _num(s):
    v = float(s)
    return int(v) if v.is_integer() else v


def _focus_refs(block):
    """Focus ids referenced by `focus = X` inside a prerequisite/mutually_exclusive block."""
    refs, other = [], []
    for e in block:
        if e["key"] == "focus" and isinstance(e["value"], str):
            refs.append(e["value"])
        else:
            other.append(e["key"] if e["key"] is not None else e["value"])
    return refs, other


def index_focus(block, kind, path, constants):
    fid = first_scalar(block, "id")
    out = {"id": fid, "kind": kind, "file": path, "line": None}
    raw_cost = first_scalar(block, "cost")
    if raw_cost is None:
        out["cost"] = tagged(None, "UNRESOLVED", "no cost assignment in focus block")
    elif NUMBER.match(raw_cost):
        out["cost"] = tagged(_num(raw_cost), "SOURCE_DERIVED")
    elif raw_cost in constants:
        out["cost"] = tagged(constants[raw_cost], "SOURCE_DERIVED", f"file-local constant {raw_cost}")
    else:
        out["cost"] = tagged(None, "UNRESOLVED", f"non-literal cost {raw_cost}")
    groups, unresolved_pre = [], []
    for e in entries(block, "prerequisite"):
        if isinstance(e["value"], list):
            refs, other = _focus_refs(e["value"])
            groups.append(refs)
            if other:
                unresolved_pre.append({"line": e["line"], "keys": other})
    out["prerequisite_groups"] = tagged(groups, "SOURCE_DERIVED",
                                        "each inner list is an OR-group; groups are ANDed")
    if unresolved_pre:
        out["prerequisite_unresolved"] = tagged(unresolved_pre, "UNRESOLVED", "non-focus entries in prerequisite")
    mex = []
    for e in entries(block, "mutually_exclusive"):
        if isinstance(e["value"], list):
            refs, _ = _focus_refs(e["value"])
            mex.extend(refs)
    out["mutually_exclusive"] = tagged(sorted(set(mex)), "SOURCE_DERIVED")
    for k in ("available", "bypass", "allow_branch"):
        out[f"has_{k}"] = tagged(any(e["key"] == k for e in block), "SOURCE_DERIVED",
                                 f"{k} logic itself is UNRESOLVED (not evaluated)")
    return out


def _country_conditions(tree_block):
    tags, unresolved = [], []
    for e in entries(tree_block, "country"):
        if not isinstance(e["value"], list):
            unresolved.append({"line": e["line"], "path": ["country"], "key": "country", "value": e["value"]})
            continue
        for path, sub in walk(e["value"], ("country",)):
            if sub["key"] == "tag" and sub["op"] == "=" and isinstance(sub["value"], str):
                tags.append({"tag": sub["value"], "line": sub["line"], "path": list(path)})
            elif not isinstance(sub["value"], list):
                unresolved.append({"line": sub["line"], "path": list(path), "key": sub["key"],
                                   "value": sub["value"]})
    return tags, unresolved


def build_index(zf, keep_raw=False):
    """Focus index; read-through cached on archive hash + parser source hash (see cache.py)."""
    return cache.read_through("focus_index", _build_index, zf, (bool(keep_raw),), (__file__,))


def _build_index(zf, keep_raw=False):
    focus_point_days = read_focus_point_days(zf)
    files = sorted(n for n in zf.namelist()
                   if n.startswith(FOCUS_DIR) and n.endswith(".txt") and not n.endswith("/"))
    trees, shared, malformed = [], [], []
    raw = {}
    for path in files:
        block, errors = parse_text(read_member(zf, path))
        if errors:
            malformed.append({"file": path, "errors": errors})
        constants = {e["key"]: _num(e["value"]) for e in block
                     if isinstance(e["key"], str) and e["key"].startswith("@")
                     and isinstance(e["value"], str) and NUMBER.match(e["value"])}

        def mk(fb, kind):
            f = index_focus(fb["value"], kind, path, constants)
            f["line"] = fb["line"]
            if keep_raw:
                raw[(path, fb["line"])] = fb["value"]
            c = f["cost"]["value"]
            f["base_days"] = (tagged(c * focus_point_days, "SOURCE_DERIVED", BASE_DAYS_NOTE)
                              if c is not None else tagged(None, "UNRESOLVED", "cost unresolved"))
            return f

        for top in block:
            if top["key"] == "focus_tree" and isinstance(top["value"], list):
                tb = top["value"]
                tags, unresolved = _country_conditions(tb)
                default = first_scalar(tb, "default")
                trees.append({
                    "id": first_scalar(tb, "id"),
                    "file": path,
                    "line": top["line"],
                    "country_tags": tagged(tags, "SOURCE_DERIVED", "lexical `tag = X` in country block"),
                    "country_conditions_unresolved": tagged(unresolved, "UNRESOLVED",
                                                            "not evaluated; listed only"),
                    "default": tagged(default == "yes", "SOURCE_DERIVED"),
                    "shared_focus_refs": tagged([e["value"] for e in entries(tb, "shared_focus")
                                                 if isinstance(e["value"], str)], "SOURCE_DERIVED"),
                    "focuses": [mk(fb, "focus") for fb in entries(tb, "focus") if isinstance(fb["value"], list)],
                })
            elif top["key"] in ("shared_focus", "joint_focus") and isinstance(top["value"], list):
                shared.append(mk(top, top["key"]))
    index = {
        "classification": CLASSIFICATION,
        "exactness_evidence": False,
        "source": "baseline/v089/project/HOI4 basic information.zip",
        "focus_point_days": tagged(focus_point_days, "SOURCE_DERIVED", DEFINES + " NFocus.FOCUS_POINT_DAYS"),
        "focus_progress": tagged(read_focus_progress(zf), "SOURCE_DERIVED",
                                 DEFINES + " NFocus.FOCUS_PROGRESS_PEACE / FOCUS_PROGRESS_WAR"),
        "files_scanned": len(files),
        "malformed_files": malformed,
        "trees": trees,
        "shared_focuses": shared,
    }
    if keep_raw:
        index["raw_focus_blocks"] = raw  # (file, line) -> parsed focus block; not serialised
    return index


def candidate_trees(index, tag):
    """Trees with a lexical `tag = <tag>` match, plus default trees as fallback."""
    matched = [t for t in index["trees"] if any(x["tag"] == tag for x in t["country_tags"]["value"])]
    defaults = [t for t in index["trees"] if t["default"]["value"]]
    return matched, defaults


def tag_report(index, tag):
    matched, defaults = candidate_trees(index, tag)
    return {
        "classification": CLASSIFICATION,
        "exactness_evidence": False,
        "tag": tag,
        "focus_point_days": index["focus_point_days"],
        "malformed_files": index["malformed_files"],
        "selection_note": ("Lexical tag matches only. Country-block weights and other conditions are "
                           "UNRESOLVED; the game picks among candidates by evaluating them."),
        "lexical_tag_matches": matched,
        "default_trees": tagged([t["id"] for t in defaults], "APPROXIMATED",
                                "default = yes trees are the game's fallback when no other tree is selected; "
                                "listed, not assumed"),
    }


def _text(report):
    lines = [f"[{report['classification']}] focus trees for tag {report['tag']}",
             f"focus_point_days = {report['focus_point_days']['value']} (SOURCE_DERIVED)"]
    if report["malformed_files"]:
        lines.append(f"WARNING malformed files: {[m['file'] for m in report['malformed_files']]}")
    if not report["lexical_tag_matches"]:
        lines.append("no lexical tag match; default trees: " + ", ".join(report["default_trees"]["value"]))
    for t in report["lexical_tag_matches"]:
        lines.append(f"tree {t['id']} ({t['file']}:{t['line']}) focuses={len(t['focuses'])} "
                     f"unresolved_country_conditions={len(t['country_conditions_unresolved']['value'])}")
        for f in t["focuses"]:
            pre = " AND ".join("(" + " OR ".join(g) + ")" for g in f["prerequisite_groups"]["value"]) or "-"
            flags = ",".join(k[4:] for k in ("has_available", "has_bypass", "has_allow_branch") if f[k]["value"])
            lines.append(f"  {f['id']}: cost={f['cost']['value']} days={f['base_days']['value']} "
                         f"pre={pre} mex={','.join(f['mutually_exclusive']['value']) or '-'}"
                         + (f" conds[{flags}]=UNRESOLVED" if flags else ""))
    return "\n".join(lines)


def _markdown(report):
    out = [f"# Focus trees for {report['tag']}", "", f"`{report['classification']}` — not exactness evidence.", "",
           f"- focus_point_days: {report['focus_point_days']['value']} (SOURCE_DERIVED)",
           f"- default trees: {', '.join(report['default_trees']['value'])} (APPROXIMATED fallback)"]
    if report["malformed_files"]:
        out.append(f"- malformed files: {', '.join(m['file'] for m in report['malformed_files'])}")
    for t in report["lexical_tag_matches"]:
        out += ["", f"## {t['id']} (`{t['file']}`:{t['line']})", "",
                f"Unresolved country conditions: {len(t['country_conditions_unresolved']['value'])}", "",
                "| focus | cost | base days | prerequisites | mutually exclusive | unresolved conditions |",
                "|---|---|---|---|---|---|"]
        for f in t["focuses"]:
            pre = " AND ".join("(" + " OR ".join(g) + ")" for g in f["prerequisite_groups"]["value"]) or "-"
            conds = ",".join(k[4:] for k in ("has_available", "has_bypass", "has_allow_branch") if f[k]["value"])
            out.append(f"| {f['id']} | {f['cost']['value']} | {f['base_days']['value']} | {pre} | "
                       f"{', '.join(f['mutually_exclusive']['value']) or '-'} | {conds or '-'} |")
    return "\n".join(out)


def render(report, fmt):
    if fmt == "json":
        return json.dumps(report, indent=1, sort_keys=True)
    return _markdown(report) if fmt == "markdown" else _text(report)


def main(argv=None):
    ap = argparse.ArgumentParser(description="PLANNING_APPROXIMATION focus-tree index")
    ap.add_argument("--tag", required=True, help="country tag, e.g. ROM")
    ap.add_argument("--format", choices=("json", "markdown", "text"), default="text")
    ap.add_argument("--zip", default=None, help="override pinned game-file zip path")
    a = ap.parse_args(cache.consume_no_cache(argv))
    with open_pinned(a.zip) as zf:
        report = tag_report(build_index(zf), a.tag.upper())
    print(render(report, a.format))
    return 0


if __name__ == "__main__":
    sys.exit(main())
