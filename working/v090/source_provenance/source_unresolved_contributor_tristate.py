"""Tri-state evaluation of the UNRESOLVED coverage-matrix instances (A031, diagnostics only).

For each UNRESOLVED instance of the v2 matrix this module builds

    carrier AND source-stated gate(s)

where the *carrier* is the thing that would have to be in force (an idea, a taken
decision, a completed focus, a trait, a static modifier) and a gate is a
condition the pinned source evaluates independently of take-time (a decision
category's ``allowed`` block). Facts come only from the accepted pre-turn
snapshot's observed country flags, decisions, completed focus and active/timed
ideas:

* active and timed ideas: the serialized list is treated as complete (as the
  coverage matrix already does), so both TRUE and FALSE facts exist;
* decisions, completed focus, flags: positive observations only. Absence is not
  read as FALSE because completeness is not attested;
* traits, MIO traits and static modifiers: none of these four evidence sources
  says anything about them, so they stay UNKNOWN.

The result is diagnostic. No matrix category is rewritten, no magnitude or
stacking is resolved and no ledger is emitted.
"""
import hashlib
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

from source_condition_compiler import compile_source_condition
from source_condition_tristate import Truth, evaluate_condition
from source_national_focus_state import read_focus_id
from source_semantic_candidates import tokenize

CLASSIFICATION = "NON_AUTHORITATIVE_UNRESOLVED_CONTRIBUTOR_TRISTATE"
SCOPE = "COUNTRY"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MATRIX_PATH = HERE / "COVERAGE_MATRIX_V2.json"
SNAPSHOT_PATH = HERE.parent / "preturn_modifier_state/V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
ARCHIVE_PATH = ROOT / "baseline/v089/project/HOI4 basic information.zip"
REPORT_JSON = HERE / "UNRESOLVED_CONTRIBUTOR_TRISTATE.json"
REPORT_MD = HERE / "UNRESOLVED_CONTRIBUTOR_TRISTATE.md"
CATEGORY_DIR = "common/decisions/categories/"
DECISION_FIELDS = ("active_targeted_decision", "decision_to_re_enable", "decision_to_remove", "random_item")


def observed_evidence(snapshot):
    """The four pre-turn evidence sets; None where a field is not attested PRESENT."""
    def present(section, key):
        field = snapshot.get(section, {}).get(key)
        if isinstance(field, dict) and field.get("presence") == "PRESENT":
            return field.get("value")
        return None

    flags = present("dynamic_conditional_state", "country_flags")
    focus = present("dynamic_conditional_state", "focus_state")
    status = present("dynamic_conditional_state", "decision_status")
    active = present("ideas_laws_national_spirits", "active_idea_ids")
    timed = present("ideas_laws_national_spirits", "timed_idea_instances")
    decisions = None
    if status is not None:
        decisions = set(status.get("decisions_taken", []))
        for name in DECISION_FIELDS:
            item = status.get(name)
            for entry in item if isinstance(item, list) else [item]:
                if isinstance(entry, dict) and entry.get("decision"):
                    decisions.add(entry["decision"])
    ideas = None
    if active is not None and timed is not None:
        ideas = set(active) | {t["idea"] for t in timed}
    completed = None
    if focus is not None:
        done = focus.get("completed")
        completed = {done} if isinstance(done, str) else set(done or [])
    return {"country_flags": None if flags is None else set(flags), "decisions": decisions,
            "completed_focuses": completed, "ideas": ideas}


def idea_sites(text, keys):
    """Return (sites, reason). sites = [(line, idea_id, key)] for every use of ``keys``.

    Fails closed unless each use sits exactly at ideas/<category>/<idea>/modifier and
    the only brace left open at end of file (if any) is the outer ``ideas`` one.
    """
    tokens, malformed = tokenize(text.splitlines(keepends=True))
    if malformed:
        return None, "IDEA_FILE_MALFORMED_TOKENS"
    stack, sites = [], []
    for n, token in enumerate(tokens):
        value, line = token[0], token[1]
        if value == "{":
            stack.append(tokens[n - 2][0] if n >= 2 and tokens[n - 1][0] == "=" else None)
        elif value == "}":
            if not stack:
                return None, "IDEA_FILE_EXTRA_CLOSING_BRACE"
            stack.pop()
        elif value in keys:
            if len(stack) != 4 or stack[0] != "ideas" or stack[3] != "modifier" or not stack[2]:
                return None, "MODIFIER_USE_NOT_AT_IDEA_MODIFIER_DEPTH_LINE_%d" % line
            sites.append((line, stack[2], value))
    if stack not in ([], ["ideas"]):
        return None, "IDEA_FILE_UNBALANCED_BELOW_ROOT"
    if not sites:
        return None, "NO_MODIFIER_USE_FOUND"
    return sites, None


def decision_category_gate(read, category):
    """Return the pinned ``allowed`` block of a decision category, or None."""
    for path in read.category_files:
        text = read(path).decode("utf-8", "replace")
        tokens, malformed = tokenize(text.splitlines(keepends=True))
        if malformed:
            continue
        depth = 0
        for i, token in enumerate(tokens):
            if token[0] == "{":
                depth += 1
            elif token[0] == "}":
                depth -= 1
            elif (depth == 0 and token[0] == category and i + 2 < len(tokens)
                  and tokens[i + 1][0] == "=" and tokens[i + 2][0] == "{"):
                d, j = 1, i + 3
                while j < len(tokens) and d:
                    if d == 1 and tokens[j][0] == "allowed" and tokens[j + 2][0] == "{":
                        e, k = 1, j + 3
                        while e:
                            e += {"{": 1, "}": -1}.get(tokens[k][0], 0)
                            k += 1
                        first, last = tokens[j][1], tokens[k - 1][1]
                        lines = text.splitlines()[first - 1:last]
                        return {"path": path, "lines": [first, last],
                                "source": "\n".join(x.split("#")[0].strip() for x in lines)}
                    d += {"{": 1, "}": -1}.get(tokens[j][0], 0)
                    j += 1
                return None
    return None


def _atom(fact):
    return {"op": "ATOM", "fact": fact, "scope": SCOPE}


def _fact(value):
    return {"provenance": "ATTESTED_PRETURN", "scope": SCOPE, "value": value}


def _carrier(instance, read):
    """Return (kind, [ids], reason). reason set when the carrier cannot be named."""
    domain, brace = instance["source_domain"], instance["brace_path"]
    if domain == "common/ideas":
        sites, reason = idea_sites(read(instance["path"]).decode("utf-8", "replace"),
                                   set(instance["modifier_keys"]))
        return "idea_active", None if sites is None else sorted({s[1] for s in sites}), reason
    if domain == "common/decisions":
        return "decision_taken", [brace[1]], None
    if domain == "common/national_focus":
        focus_id, reason = read_focus_id(read(instance["path"]).decode("utf-8", "replace"),
                                         instance["opening_lines"][1])
        return "focus_completed", None if focus_id is None else [focus_id], reason
    if domain == "common/country_leader":
        return "leader_trait_in_force", [brace[1]], None
    if domain == "common/military_industrial_organization":
        return "mio_trait_in_force", ["%s/%s" % (brace[0], brace[2] or brace[1])], None
    if domain == "common/modifiers":
        return "static_modifier_applied", [brace[0]], None
    return "unsupported_domain", None, "UNSUPPORTED_DOMAIN"


def evaluate_instance(instance, read, evidence):
    kind, ids, reason = _carrier(instance, read)
    facts, gates, missing = {}, [], []
    if ids:
        for ident in ids:
            key = "%s:%s" % (kind, ident)
            if kind == "idea_active" and evidence["ideas"] is not None:
                facts[key] = _fact(ident in evidence["ideas"])
            elif kind == "decision_taken" and ident in (evidence["decisions"] or ()):
                facts[key] = _fact(True)
            elif kind == "focus_completed" and ident in (evidence["completed_focuses"] or ()):
                facts[key] = _fact(True)
        atoms = [_atom("%s:%s" % (kind, i)) for i in ids]
        carrier_tree = atoms[0] if len(atoms) == 1 else {"op": "OR", "args": atoms}
    else:
        carrier_tree = {"op": "UNSUPPORTED"}
        missing.append(reason or "CARRIER_NOT_IDENTIFIED")
    carrier_truth = evaluate_condition(carrier_tree, facts)
    if carrier_truth is Truth.UNKNOWN and ids:
        missing.append({
            "idea_active": "attested complete active and timed idea lists",
            "decision_taken": "decision %s not observed; decision_status completeness not attested",
            "focus_completed": "focus %s not observed; completed-focus completeness not attested",
            "leader_trait_in_force": "trait %s: flags/decisions/focuses/ideas do not say which leader traits are in force",
            "mio_trait_in_force": "MIO trait %s: flags/decisions/focuses/ideas do not say MIO trait activation "
                                  "(matrix status " + str(instance.get("diagnostic_status")) + ")",
            "static_modifier_applied": "static modifier %s: no source-defined application rule",
        }[kind].replace("%s", ", ".join(ids)))
    if kind == "decision_taken":
        gate = decision_category_gate(read, instance["brace_path"][0])
        tree = {"op": "UNSUPPORTED"} if gate is None else compile_source_condition(gate["source"], SCOPE)
        truth = evaluate_condition(tree, facts)
        gates.append({"gate": "CATEGORY_ALLOWED", "source": gate, "tree": tree, "truth": truth.value})
        if truth is Truth.UNKNOWN:
            missing.append("category allowed block of %s not evaluable from the four evidence sources"
                           % instance["brace_path"][0])
    trees = [carrier_tree] + [g["tree"] for g in gates]
    overall = evaluate_condition({"op": "AND", "args": trees} if len(trees) > 1 else trees[0], facts)
    return {"source_domain": instance["source_domain"], "path": instance["path"],
            "brace_path": instance["brace_path"], "opening_lines": instance["opening_lines"],
            "components": instance["components"], "modifier_keys": instance["modifier_keys"],
            "numeric_save_id": instance.get("numeric_save_id"), "line_ids": instance.get("line_ids"),
            "carrier_kind": kind, "carrier_ids": ids, "carrier_truth": carrier_truth.value,
            "gates": gates, "truth": overall.value,
            "missing_state": sorted(set(missing)) if overall is Truth.UNKNOWN else [],
            "matrix_category": "UNRESOLVED", "applicability": "UNRESOLVED",
            "magnitude_and_stacking": "NOT_RESOLVED"}


def zip_reader(archive_path):
    zf = zipfile.ZipFile(archive_path)

    def read(path):
        return zf.read(path)
    read.category_files = sorted(n for n in zf.namelist()
                                 if n.startswith(CATEGORY_DIR) and n.endswith(".txt"))
    return read


def build_report(matrix, snapshot, archive_path):
    if (not str(matrix.get("classification", "")).startswith("NON_AUTHORITATIVE")
            or matrix.get("source_applicability_proven") is not False
            or matrix.get("factory_efficiency_execution_authorized") is not False):
        raise ValueError("requires a fail-closed non-authoritative coverage matrix")
    if matrix.get("snapshot_sha256") != snapshot.get("canonical_snapshot_sha256"):
        raise ValueError("snapshot identity mismatch")
    if hashlib.sha256(Path(archive_path).read_bytes()).hexdigest() != matrix.get("source_sha256"):
        raise ValueError("source archive identity mismatch")
    read, evidence = zip_reader(archive_path), observed_evidence(snapshot)
    rows = [evaluate_instance(i, read, evidence) for i in matrix["instances"] if i["category"] == "UNRESOLVED"]
    counts = Counter(r["truth"] for r in rows)
    by_domain = {}
    for r in rows:
        by_domain.setdefault(r["source_domain"], {"TRUE": 0, "FALSE": 0, "UNKNOWN": 0})[r["truth"]] += 1
    return {"classification": CLASSIFICATION, "report_version": 1,
            "source_sha256": matrix["source_sha256"], "snapshot_sha256": matrix["snapshot_sha256"],
            "evaluated_instance_count": len(rows),
            "truth_counts": {k: counts.get(k, 0) for k in ("TRUE", "FALSE", "UNKNOWN")},
            "truth_counts_by_domain": dict(sorted(by_domain.items())),
            "evidence_sizes": {k: None if v is None else len(v) for k, v in evidence.items()},
            "matrix_categories_rewritten": False,
            "source_applicability_proven": False,
            "factory_efficiency_execution_authorized": False,
            "authoritative_modifier_ledger": None,
            "rows": rows}


def render_markdown(report):
    c = report["truth_counts"]
    out = ["# Tri-state evaluation of UNRESOLVED contributors (A031, non-authoritative diagnostics)", "",
           "Classification: `%s`. No matrix category is rewritten. Source applicability proven: **false**; "
           "factory-efficiency execution authorized: **false**. Primary blocker "
           "`FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays **OPEN**." % report["classification"], "",
           "Of %d UNRESOLVED instances: **TRUE %d, FALSE %d, UNKNOWN %d**." % (
               report["evaluated_instance_count"], c["TRUE"], c["FALSE"], c["UNKNOWN"]), "",
           "| Domain | TRUE | FALSE | UNKNOWN |", "|---|---:|---:|---:|"]
    out += ["| `%s` | %d | %d | %d |" % (d, v["TRUE"], v["FALSE"], v["UNKNOWN"])
            for d, v in report["truth_counts_by_domain"].items()]
    out += ["", "## FALSE instances", ""]
    out += ["- `%s`: none of the %d ideas in the file that carry an efficiency key is in the active or timed "
            "idea lists (%s)." % (r["path"], len(r["carrier_ids"]), ", ".join("`%s`" % i for i in r["carrier_ids"]))
            for r in report["rows"] if r["truth"] == "FALSE"]
    out += ["", "## UNKNOWN instances and the missing state", "",
            "| Domain | Entry | Missing state |", "|---|---|---|"]
    out += ["| `%s` | `%s` | %s |" % (r["source_domain"], "/".join(x for x in r["brace_path"] if x) or r["path"],
                                      "; ".join(r["missing_state"]))
            for r in report["rows"] if r["truth"] == "UNKNOWN"]
    out += ["", "## Interpretation limits", "",
            "- No instance is TRUE: none of the observed flags, decisions, completed focus or ideas is the "
            "carrier of an UNRESOLVED instance.",
            "- FALSE relies on the same completeness reading of the serialized idea lists that the coverage matrix "
            "already uses, and on the three idea files having only their outer `ideas` brace unclosed.",
            "- A decision's `visible`/`available` blocks are not used as gates: they govern taking the decision, "
            "not an already running modifier.",
            "- Country flags are read but no carrier or evaluated gate depends on one.", ""]
    return "\n".join(out)


def main(argv):
    load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
    report = build_report(load(MATRIX_PATH), load(SNAPSHOT_PATH), ARCHIVE_PATH)
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    md = render_markdown(report)
    if argv == ["--write"]:
        REPORT_JSON.write_text(text, encoding="utf-8")
        REPORT_MD.write_text(md, encoding="utf-8")
    elif argv == ["--check"]:
        if REPORT_JSON.read_text(encoding="utf-8") != text or REPORT_MD.read_text(encoding="utf-8") != md:
            raise SystemExit("committed A031 report is stale")
    else:
        raise SystemExit("usage: source_unresolved_contributor_tristate.py --write|--check")
    print("Unresolved instances:", json.dumps(report["truth_counts"], sort_keys=True))


if __name__ == "__main__":
    main(sys.argv[1:])
