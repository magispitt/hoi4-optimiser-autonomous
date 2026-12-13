"""A030: how far do ``original_tag`` and country variables reach into factory-efficiency contributors?

Diagnostics only. For every instance of the A022 coverage matrix v2 this reads the whole pinned definition that
declares the efficiency key (idea, focus, decision and its category, trait, dynamic/static modifier, balance of
power, technology, MIO organisation and trait), expands scripted triggers and effects by name, and lists with
file and line:

* ``original_tag`` tests;
* ``tag`` tests (listed separately: they read the current tag, not ``original_tag``);
* country-variable references: ``*_variable*`` commands, ``var:`` uses, and a non-numeric value on a
  factory-efficiency key (a variable-driven magnitude).

AI weighting blocks (``ai_will_do`` and similar) are listed as non-gating and do not count. Conditions are not
evaluated. External effects that add a contributor (focuses, events, decisions elsewhere) are not traced here.
The ENG target context is never used as an observed ``original_tag``, no variable value is read or inferred, and
``country_state`` / ``variable_values`` stay UNRESOLVED.

CLI:  python working/v090/source_universe/country_state_variable_reach.py [--write | --check]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

import verify_source_universe_extraction as v

PROV = v.ROOT / "working" / "v090" / "source_provenance"
sys.path.insert(0, str(PROV))
from source_mio_identity import ParseError, parse  # noqa: E402

CLASSIFICATION = "NON_AUTHORITATIVE_ORIGINAL_TAG_AND_VARIABLE_REACH"
MATRIX = PROV / "COVERAGE_MATRIX_V2.json"
REPORT_JSON = v.HERE / "COUNTRY_STATE_VARIABLE_REACH_REPORT.json"
REPORT_MD = v.HERE / "COUNTRY_STATE_VARIABLE_REACH_REPORT.md"
# index into opening_lines of the block that is the contributor's whole definition
DEFINITION_DEPTH = {"common/ideas": 2, "common/decisions": 1, "common/country_leader": 1, "common/technologies": 1,
                    "common/national_focus": 1, "common/dynamic_modifiers": 0, "common/modifiers": 0, "common/bop": 0}
MIO_DOMAIN = "common/military_industrial_organization"
CATEGORY_DIR = "common/decisions/categories/"
SCRIPTED = ("common/scripted_triggers/", "common/scripted_effects/")
AI_BLOCKS = ("ai_will_do", "ai_weight", "ai_chance", "ai_research_weights", "research_weights")
EFFICIENCY_KEYS = ("production_factory_max_efficiency_factor", "production_factory_efficiency_gain_factor",
                   "production_factory_start_efficiency_factor", "production_efficiency_cap_factor",
                   "production_efficiency_gain_factor")
KINDS = ("original_tag", "tag", "country_variable")
_NUMBER = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)\Z")


def _reference(key, value):
    """(kind, detail) for one assignment, or None."""
    if key == "original_tag":
        return "original_tag", f"original_tag = {value}"
    if key == "tag" and isinstance(value, str):
        return "tag", f"tag = {value}"
    if key is not None and "_variable" in key:
        return "country_variable", key
    for text in (key, value):
        if isinstance(text, str) and "var:" in text:
            return "country_variable", f"{key} = {value}" if isinstance(value, str) else key
    if key in EFFICIENCY_KEYS and isinstance(value, str) and not _NUMBER.match(value):
        return "country_variable", f"{key} = {value} (variable magnitude)"
    return None


def references(body, path, scripted, gating=True, block=(), via=(), expanded=None):
    """Every reference under ``body`` (a parsed block of file ``path``), following scripted calls by name."""
    expanded = set() if expanded is None else expanded
    out = []
    for key, value, line in body:
        inner = gating and key not in AI_BLOCKS
        found = _reference(key, value)
        if found:
            out.append({"kind": found[0], "detail": found[1], "path": path, "line": line,
                        "block": "/".join(k for k in block if k), "via": list(via), "gating": inner})
        if key in scripted and (key, inner) not in expanded:
            expanded.add((key, inner))
            spath, sbody = scripted[key]
            out += references(sbody, spath, scripted, inner, (key,), via + (f"{key} ({path}:{line})",), expanded)
        if isinstance(value, list):
            out += references(value, path, scripted, inner, block + (key or "",), via, expanded)
    return out


def _walk(body):
    for key, value, line in body:
        yield key, value, line
        if isinstance(value, list):
            yield from _walk(value)


def find_block(tree, line):
    """The (key, body) of the block opened on ``line``; fail closed unless exactly one."""
    found = [(k, val) for k, val, ln in _walk(tree) if ln == line and isinstance(val, list)]
    if len(found) != 1:
        raise v.SourceUniverseError(f"definition block not unique at line {line}: {len(found)}")
    return found[0]


def holding_definitions(tree):
    """The parent block of every block that directly holds an efficiency key, in file order."""
    found = {}
    for key, value, line in _walk(tree):
        if not isinstance(value, list):
            continue
        for ckey, cvalue, _ in value:
            if isinstance(cvalue, list) and any(k in EFFICIENCY_KEYS for k, _, _ in cvalue):
                found[line] = (key, value)
    return [found[line] for line in sorted(found)]


class Source:
    def __init__(self, game_zip: Path = v.GAME_ZIP):
        v._require_zip(Path(game_zip), v.GAME_ZIP_SHA256)
        self.zip = zipfile.ZipFile(game_zip)
        self.trees = {}
        self.repaired = {}
        self.scripted, self.categories, self.unparsed_support = {}, {}, []
        for path in sorted(self.zip.namelist()):
            if not path.endswith(".txt"):
                continue
            target = (self.scripted if path.startswith(SCRIPTED)
                      else self.categories if path.startswith(CATEGORY_DIR) else None)
            if target is None:
                continue
            tree = self.tree(path)
            if tree is None:
                self.unparsed_support.append(path)
                continue
            for key, value, _ in tree:
                if key and isinstance(value, list):
                    target[key] = (path, value)

    def tree(self, path):
        if path not in self.trees:
            try:
                self.trees[path] = parse(self.zip.read(path).decode("utf-8-sig"))
            except (ParseError, UnicodeDecodeError):
                self.trees[path] = None
        return self.trees[path]

    def repaired_tree(self, path):
        """A file with unclosed braces, parsed with the missing ones appended (line numbers unchanged)."""
        text = self.zip.read(path).decode("utf-8-sig")
        code = re.sub(r'"[^"\n]*"|#[^\n]*', "", text)
        missing = code.count("{") - code.count("}")
        if missing <= 0:
            return None
        try:
            tree = parse(text + "\n}" * missing)
        except ParseError:
            return None
        self.repaired[path] = missing
        return tree


def instance_references(instance: dict, source: Source):
    """(definition name, references) or (None, None) when the definition cannot be located."""
    tree = source.tree(instance["path"])
    domain = instance["source_domain"]
    lines = instance.get("opening_lines") or []
    path = instance["path"]
    if tree is None and domain == "common/ideas" and not lines:
        # one matrix row stands for the whole unparsed file: scan every definition declaring an efficiency key
        repaired = source.repaired_tree(path)
        definitions = holding_definitions(repaired) if repaired is not None else []
        if not definitions:
            return None, None
        refs = []
        for _, body in definitions:
            refs += references(body, path, source.scripted)
        return ", ".join(name for name, _ in definitions), refs
    if tree is None or not (lines or (domain == MIO_DOMAIN and "/policies/" in path)):
        return None, None
    if domain == MIO_DOMAIN and "/policies/" in path:
        # a policy candidate: the whole named policy block
        token = instance["brace_path"][2]
        found = [val for k, val, _ in tree if k == token and isinstance(val, list)]
        if len(found) != 1:
            raise v.SourceUniverseError(f"policy block not unique: {path}: {token}")
        return f"{instance['brace_path'][0]}/{token}", references(found[0], path, source.scripted)
    if domain == MIO_DOMAIN:
        name, body = find_block(tree, lines[0])
        kind, token = instance["brace_path"][1], instance["brace_path"][2]
        traits = [(k, val, ln) for k, val, ln in body
                  if k in ("trait", "add_trait", "initial_trait") and isinstance(val, list)]
        own = [t for t in traits if ("token", token) in [(k, val) for k, val, _ in t[1]]]
        shared = [e for e in body if e not in traits]
        # an initial trait has no token; a trait inherited through include is covered by the organisation level
        chosen = own or [t for t in traits if t[0] == kind]
        return f"{name}/{token}", references(shared + chosen, path, source.scripted)
    depth = DEFINITION_DEPTH[domain]
    name, body = find_block(tree, lines[depth])
    name = next((val for k, val, _ in body if k == "id" and isinstance(val, str)), name)
    refs = references(body, path, source.scripted)
    if domain == "common/decisions":
        category = instance["brace_path"][0]
        if category in source.categories:
            cpath, cbody = source.categories[category]
            refs += references(cbody, cpath, source.scripted, via=(f"decision category {category}",))
    return name, refs


def bound(instances: list[dict], source) -> dict:
    rows, unlocated = [], []
    for index, instance in enumerate(instances):
        name, refs = instance_references(instance, source)
        if refs is None:
            unlocated.append({"instance": index, "path": instance["path"], "category": instance["category"]})
            continue
        if refs:
            rows.append({"instance": index, "definition": name, "path": instance["path"],
                         "source_domain": instance["source_domain"], "category": instance["category"],
                         "components": instance["components"], "references": refs})
    summary = {}
    for kind in KINDS:
        hit = [r for r in rows if any(x["kind"] == kind and x["gating"] for x in r["references"])]
        by_category = {}
        for r in hit:
            by_category[r["category"]] = by_category.get(r["category"], 0) + 1
        summary[kind] = {"instances": len(hit), "by_category": dict(sorted(by_category.items())),
                         "unresolved_instances": [r["instance"] for r in hit if r["category"] == "UNRESOLVED"]}

    def verdict(kind):
        if summary[kind]["instances"]:
            return "CONTRIBUTORS_LISTED"
        return "NOT_BOUNDED_UNLOCATED_DEFINITIONS" if unlocated else "BOUNDED_NO_REFERENCE_IN_DEFINITIONS"

    variables = sorted({x["detail"] for r in rows for x in r["references"]
                        if x["kind"] == "country_variable" and x["gating"]})
    return {
        "classification": CLASSIFICATION,
        "instance_count": len(instances),
        "instances_with_any_reference": len(rows),
        "summary": summary,
        "country_state_original_tag": verdict("original_tag"),
        "variable_values": verdict("country_variable"),
        "variable_reference_forms": variables,
        "observation_needed": {
            "original_tag": "the serialized original_tag of the observed country (the ENG target context is not it)",
            "country_variable": "the serialized value and presence of each listed variable at the snapshot date",
        },
        "unlocated_definitions": unlocated,
        "unparsed_support_files": source.unparsed_support,
        "files_parsed_with_appended_closing_braces": dict(sorted(source.repaired.items())),
        "instances": rows,
        "conditions_evaluated": False,
        "external_activation_paths_traced": False,
        "country_state_field": "UNRESOLVED",
        "variable_values_field": "UNRESOLVED",
        "runtime_usable_factory_capacity": "UNRESOLVED_FAIL_CLOSED",
        "factory_efficiency_execution_authorized": False,
        "source_applicability_proven": False,
        "authoritative_modifier_ledger": None,
        "primary_blocker": "FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED",
    }


def run() -> dict:
    matrix = json.loads(MATRIX.read_text(encoding="utf-8"))
    if matrix.get("source_sha256") != v.GAME_ZIP_SHA256:
        raise v.SourceUniverseError("coverage matrix v2 was not built from the pinned game files")
    report = bound(matrix["instances"], Source())
    report["snapshot_sha256"] = matrix["snapshot_sha256"]
    return report


def markdown(r: dict) -> str:
    out = ["# A030 original_tag and country-variable reach into factory-efficiency contributors (diagnostic only)",
           "", f"{r['instance_count']} coverage-matrix v2 instances; {r['instances_with_any_reference']} definitions "
           f"reference original_tag, tag or a country variable; {len(r['unlocated_definitions'])} definitions could "
           "not be located and are not bounded.", "",
           "Files with unclosed braces, parsed with them appended at the end (their one matrix row covers every "
           "definition in the file that declares an efficiency key): "
           + (", ".join(f"`{p}`" for p in r["files_parsed_with_appended_closing_braces"]) or "none") + ".", "",
           f"- `original_tag`: **{r['country_state_original_tag']}**",
           f"- country variables: **{r['variable_values']}**", "",
           "| Reference (gating blocks) | Instances | By matrix category |", "|---|---:|---|"]
    out += [f"| {k} | {s['instances']} | {', '.join(f'{c} {n}' for c, n in s['by_category'].items()) or '-'} |"
            for k, s in r["summary"].items()]
    out += ["", "## UNRESOLVED contributors that reach original_tag or a variable", "",
            "| Definition | Components | First reference per kind |", "|---|---|---|"]
    for row in r["instances"]:
        first = {}
        for x in row["references"]:
            if x["gating"] and x["kind"] != "tag":
                first.setdefault(x["kind"], f"{x['detail']} at `{x['path']}:{x['line']}`")
        if row["category"] == "UNRESOLVED" and first:
            out.append(f"| {row['definition']} | {', '.join(row['components'])} | {'; '.join(first.values())} |")
    if r["unlocated_definitions"]:
        out += ["", "## Not located (not bounded)", ""]
        out += [f"- instance {u['instance']}: `{u['path']}` ({u['category']})" for u in r["unlocated_definitions"]]
    out += ["", "Every reference (all categories, with file and line) is in the JSON report.", "",
            "Observation needed: " + "; ".join(r["observation_needed"].values()) + ".", "",
            "Limits: conditions are not evaluated; effects elsewhere that add a contributor are not traced; a "
            "reference in a definition does not show the condition affects the efficiency key; `country_state` and "
            "`variable_values` stay UNRESOLVED; runtime capacity stays fail-closed; the v0.90 primary blocker stays "
            "open.", ""]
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
        print(f"REACH_FAILED: {exc}", file=sys.stderr)
        return 2
    texts = {REPORT_JSON: json.dumps(report, indent=1, sort_keys=True) + "\n", REPORT_MD: markdown(report)}
    if args.write:
        for path, text in texts.items():
            path.write_text(text, encoding="utf-8")
    if args.check:
        stale = [p.name for p, t in texts.items() if not p.is_file() or p.read_text(encoding="utf-8") != t]
        if stale:
            print(f"REACH_REPORT_STALE: {', '.join(stale)}", file=sys.stderr)
            return 1
    print("REACH_OK (diagnostic only): original_tag", report["country_state_original_tag"],
          "| variables", report["variable_values"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
