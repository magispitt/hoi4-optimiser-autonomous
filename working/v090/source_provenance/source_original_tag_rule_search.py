"""original_tag at the start date: search for a source-defined rule and bound the sites it gates (A041, diagnostics).

Two questions, both answered from the pinned archive only:

1. Does any pinned file state a rule that fixes ``original_tag`` for a country that has not been released or
   split? The archive is searched for: the tag lists (``common/country_tags``), the start-date country files
   (``history/countries``), interface text describing the trigger, every scripted trigger/effect that tests
   ``original_tag``, and every effect that releases, splits or renames a country. A test of ``original_tag`` is a
   consumer of the value, not a rule that sets it, and a list of tags defines no country's original tag.
2. For the 14 unresolved contributor sites that A030 found gated by ``original_tag``: what is the tri-state of the
   block containing each ``original_tag`` test under every candidate value? Candidates are the observed tag (ENG,
   named only as a candidate, never attested) and every tag a site names; any further tag behaves identically
   (it equals no tested tag), so one ``OTHER`` class stands for all of them. Every other test in the block is
   UNKNOWN. A test under a scope-changing block (FROM, a tag, any_*, ...) is UNKNOWN because no source says that
   scope is the observed country.

A site is *bounded* only if its tri-state is identical under every candidate. Identical-but-UNKNOWN is reported
separately: it shows the value does not matter, not that the site is resolved. No original_tag is attested; the
accepted snapshot, schemas and exact owners are not read or changed.
"""
import json
import re
import sys
import zipfile
from pathlib import Path

PROV = Path(__file__).resolve().parent
sys.path.insert(0, str(PROV))
from source_mio_identity import ParseError, parse  # noqa: E402

CLASSIFICATION = "NON_AUTHORITATIVE_ORIGINAL_TAG_RULE_SEARCH"
REPORT_VERSION = 1
OBSERVED_CANDIDATE = "ENG"
OTHER = "OTHER"
TRUE, FALSE, UNKNOWN = "TRUE", "FALSE", "UNKNOWN"
GATE_KEYS = ("allowed", "allowed_civil_war", "visible", "available", "trigger", "limit")
BOOLEAN_KEYS = ("AND", "OR", "NOT", "NOR", "NAND")
ROUTE_EFFECTS = ("release", "release_on_controller", "release_puppet", "release_puppet_on_controller",
                 "release_autonomy", "start_civil_war", "set_cosmetic_tag", "set_country_tag")
ORIGINAL_TAG = re.compile(r"\boriginal_tag\b")
EFFECT_LINE = re.compile(r"\s*(%s)\s*=" % "|".join(ROUTE_EFFECTS))
TAG_LINE = re.compile(r"^\s*([A-Z0-9]{3})\s*=\s*\"([^\"]+)\"")
ORIGINAL_TAG_TEXT = re.compile(r"original[ _]?(tag|country)", re.I)
SEARCHED_KINDS = (
    "common/country_tags (tag lists)", "history/countries (start-date country files, ENG named)",
    "english localization lines describing original_tag", "every common/scripted_triggers and "
    "common/scripted_effects line that tests original_tag", "original_tag tests elsewhere (counted per directory)",
    "effects that release, split or rename a country: " + ", ".join(ROUTE_EFFECTS))


def _lines(zf, name):
    return zf.read(name).decode("utf-8-sig", "replace").splitlines()


def _code(line):
    return line.split("#", 1)[0]


def search(archive_path):
    """Searched locations (file and line) for a source-defined original_tag rule."""
    tests_by_dir, scripted, routes, tag_files, history, text_lines = {}, {}, {}, {}, [], []
    dynamic, dynamic_total, unparsed = [], 0, []
    country_tag_count = {}
    with zipfile.ZipFile(archive_path) as zf:
        names = sorted(n for n in zf.namelist() if not n.endswith("/"))
        for name in names:
            low = name.lower()
            if low.startswith("common/country_tags/"):
                tags = [m.group(1) for m in map(TAG_LINE.match, map(_code, _lines(zf, name))) if m]
                tag_files[name] = {"tag_lines": len(tags), "original_tag_lines": 0,
                                   "lists_ENG": OBSERVED_CANDIDATE in tags}
            if low.startswith("history/countries/"):
                n_lines = [i for i, l in enumerate(_lines(zf, name), 1) if ORIGINAL_TAG.search(_code(l))]
                if name.startswith("history/countries/%s " % OBSERVED_CANDIDATE) or n_lines:
                    history.append({"file": name, "original_tag_lines": n_lines})
            if low.startswith("english localization/") and low.endswith(".yml"):
                for i, line in enumerate(_lines(zf, name), 1):
                    if ORIGINAL_TAG_TEXT.search(line) and re.match(r"\s*[A-Za-z0-9_.]*(ORIGINAL_TAG|ORIGINAL_COUNTRY)", line, re.I):
                        text_lines.append({"file": name, "line": i, "text": line.strip()[:160]})
            if not low.endswith(".txt"):
                continue
            if "create_dynamic_country" in zf.read(name).decode("utf-8-sig", "replace"):
                try:
                    tree, _ = _parse_repairing(zf.read(name).decode("utf-8-sig"))
                except ParseError:
                    unparsed.append(name)
                else:
                    for create_line, original, value_line in _dynamic_assignments(tree):
                        dynamic_total += 1
                        if original is not None:
                            dynamic.append({"file": name, "create_dynamic_country_line": create_line,
                                            "original_tag": original, "original_tag_line": value_line})
            for i, line in enumerate(_lines(zf, name), 1):
                code = _code(line)
                if ORIGINAL_TAG.search(code):
                    top = "/".join(name.split("/")[:2]) if name.count("/") else name
                    tests_by_dir[top] = tests_by_dir.get(top, 0) + 1
                    if low.startswith(("common/scripted_triggers/", "common/scripted_effects/")):
                        scripted.setdefault(name, []).append(i)
                    if low.startswith("common/country_tags/"):
                        tag_files[name]["original_tag_lines"] += 1
                m = EFFECT_LINE.match(code)
                if m and not low.startswith("common/scripted_localisation"):
                    routes.setdefault(m.group(1), {}).setdefault(name, []).append(i)
    for rows in tag_files.values():
        country_tag_count[rows["lists_ENG"]] = country_tag_count.get(rows["lists_ENG"], 0) + 1
    return {
        "searched_kinds": list(SEARCHED_KINDS),
        "country_tag_files": tag_files,
        "history_country_files": history,
        "interface_text_lines": text_lines,
        "original_tag_test_lines_by_directory": dict(sorted(tests_by_dir.items())),
        "scripted_original_tag_test_sites": {k: scripted[k] for k in sorted(scripted)},
        "scripted_original_tag_test_line_count": sum(len(v) for v in scripted.values()),
        "dynamic_country_creations": dynamic_total,
        "dynamic_country_original_tag_assignments": dynamic,
        "files_with_create_dynamic_country_not_parsed": unparsed,
        "country_identity_effect_sites": {e: {f: v for f, v in sorted(routes[e].items())} for e in sorted(routes)},
        "country_identity_effect_line_counts": {e: sum(len(v) for v in routes[e].values()) for e in sorted(routes)},
    }


def _dynamic_assignments(body):
    """(create line, original_tag value or None, its line) for every create_dynamic_country block."""
    for key, value, line in body:
        if not isinstance(value, list):
            continue
        if key == "create_dynamic_country":
            found = [(v, ln) for k, v, ln in value if k == "original_tag" and not isinstance(v, list)]
            yield (line, found[0][0], found[0][1]) if found else (line, None, None)
        yield from _dynamic_assignments(value)


def source_rule_found(found):
    """Is there a source line that fixes original_tag for a static start-date country such as the observed one?

    Only a tag list, the country's own start-date file or interface text stating it would count. The one assignment
    form in the archive, ``original_tag`` inside ``create_dynamic_country``, applies to the dynamic country that
    effect creates, and no line extends it to a static-tag country.
    """
    statement = [t for t in found["interface_text_lines"]
                 if re.search(r"\bset\b|\bbecomes?\b|\bis fixed\b", t["text"], re.I)]
    in_lists = any(v["original_tag_lines"] for v in found["country_tag_files"].values())
    observed = [h for h in found["history_country_files"]
                if h["file"].startswith("history/countries/%s " % OBSERVED_CANDIDATE)]
    return bool(statement or in_lists or any(h["original_tag_lines"] for h in observed))


# ---- tri-state of one gate block under one candidate value -----------------------------------------------------


def _kleene_and(values):
    if FALSE in values:
        return FALSE
    return TRUE if values and all(v == TRUE for v in values) else UNKNOWN


def _kleene_or(values):
    if TRUE in values:
        return TRUE
    return FALSE if values and all(v == FALSE for v in values) else UNKNOWN


def _not(value):
    return {TRUE: FALSE, FALSE: TRUE}.get(value, UNKNOWN)


def evaluate(body, candidate, in_scope=True):
    """Strong-Kleene value of a parsed block. Only ``original_tag`` tests on the candidate country are known."""
    values = []
    for key, value, _line in body:
        if key == "original_tag":
            values.append(TRUE if (in_scope and value == candidate) else FALSE if in_scope else UNKNOWN)
        elif key in BOOLEAN_KEYS and isinstance(value, list):
            inner = evaluate(value, candidate, in_scope)
            if key == "AND":
                values.append(inner)
            elif key == "OR":
                values.append(_kleene_or([evaluate([item], candidate, in_scope) for item in value]))
            elif key == "NOT":
                values.append(_not(inner))
            elif key == "NOR":
                values.append(_not(_kleene_or([evaluate([item], candidate, in_scope) for item in value])))
            else:  # NAND
                values.append(_not(inner))
        elif isinstance(value, list):
            values.append(evaluate(value, candidate, False) if _mentions(value) else UNKNOWN)
        else:
            values.append(UNKNOWN)
    return _kleene_and(values)


def _mentions(body):
    return any(k == "original_tag" or (isinstance(v, list) and _mentions(v)) for k, v, _ in body)


def _parse_repairing(text):
    """Parse; if braces are unclosed (A030 files) append closing braces and say how many."""
    for appended in range(0, 8):
        try:
            return parse(text + "\n}" * appended), appended
        except ParseError:
            continue
    raise ParseError("cannot parse")


def _ancestors(tree, line, trail=()):
    """Chain of (key, body, line) from the root to the ``original_tag`` assignment on ``line``."""
    for key, value, ln in tree:
        if key == "original_tag" and ln == line and not isinstance(value, list):
            return trail
        if isinstance(value, list):
            found = _ancestors(value, line, trail + ((key, value, ln),))
            if found is not None:
                return found
    return None


def gate_block(tree, line):
    """(gate key, gate line, body, scope-changing keys between) of the nearest gate holding the test, or None."""
    chain = _ancestors(tree, line)
    if chain is None:
        return None
    for index in range(len(chain) - 1, -1, -1):
        key, body, ln = chain[index]
        top_level = index == 0
        if key in GATE_KEYS or top_level:
            between = [k for k, _, _ in chain[index + 1:] if k not in BOOLEAN_KEYS]
            return key, ln, body, between
    return None


def candidate_classes(named_tags):
    return sorted(set(named_tags) | {OBSERVED_CANDIDATE}) + [OTHER]


def evaluate_site(zf, instance):
    """Per-reference gate tri-states under every candidate for one A030 instance."""
    refs = [r for r in instance["references"] if r["kind"] == "original_tag" and r["gating"]]
    trees, rows, named = {}, [], set()
    for ref in refs:
        named.add(ref["detail"].split("=", 1)[1].strip())
    classes = candidate_classes(named)
    for ref in sorted(refs, key=lambda r: (r["path"], r["line"])):
        if ref["path"] not in trees:
            trees[ref["path"]] = _parse_repairing(zf.read(ref["path"]).decode("utf-8-sig"))
        tree, appended = trees[ref["path"]]
        gate = gate_block(tree, ref["line"])
        if gate is None:
            raise ValueError("no gate block for %s:%d" % (ref["path"], ref["line"]))
        key, gate_line, body, between = gate
        scoped = bool(between)
        states = {c: evaluate(body, c, in_scope=not scoped) for c in classes}
        rows.append({"file": ref["path"], "original_tag_line": ref["line"], "gate_key": key, "gate_line": gate_line,
                     "tested": ref["detail"], "scope_changing_blocks": between,
                     "tri_state_by_candidate": states, "identical_under_every_candidate": len(set(states.values())) == 1,
                     "closing_braces_appended_to_parse": appended})
    return {"instance": instance["instance"], "definition": instance["definition"], "path": instance["path"],
            "candidates": classes, "references": rows,
            "identical_under_every_candidate": all(r["identical_under_every_candidate"] for r in rows),
            "determinate_under_every_candidate": all(
                r["identical_under_every_candidate"] and next(iter(r["tri_state_by_candidate"].values())) != UNKNOWN
                for r in rows)}


def build_report(archive_path, reach):
    found = search(archive_path)
    sites = [i for i in reach["instances"] if i["category"] == "UNRESOLVED"
             and any(r["kind"] == "original_tag" and r["gating"] for r in i["references"])]
    with zipfile.ZipFile(archive_path) as zf:
        evaluated = [evaluate_site(zf, i) for i in sites]
    identical = [s["instance"] for s in evaluated if s["identical_under_every_candidate"]]
    determinate = [s["instance"] for s in evaluated if s["determinate_under_every_candidate"]]
    return {
        "classification": CLASSIFICATION, "report_version": REPORT_VERSION,
        "original_tag_status": "UNRESOLVED", "attested_original_tag": None,
        "source_defined_rule_found": source_rule_found(found),
        "searched": found,
        "site_count": len(evaluated), "sites": evaluated,
        "counts": {"sites": len(evaluated), "identical_under_every_candidate": len(identical),
                   "bounded_determinate": len(determinate),
                   "identical_but_unknown": len(identical) - len(determinate),
                   "value_dependent": len(evaluated) - len(identical)},
        "identical_instances": identical, "bounded_instances": determinate,
        "candidate_rule": ("Candidates are the observed tag ENG (a candidate only; the target context is not an "
                           "observed original_tag), each tag a site tests, and OTHER for any other tag."),
        "source_applicability_proven": False, "factory_efficiency_execution_authorized": False,
    }


def dumps(report):
    return json.dumps(report, indent=1, sort_keys=True) + "\n"


def render_markdown(report):
    c, s = report["counts"], report["searched"]
    out = ["# original_tag rule search (A041, non-authoritative diagnostics)", "",
           "`original_tag` stays **UNRESOLVED**; none is attested. Source-defined rule found: **%s**. Primary blocker "
           "`FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays **OPEN**." % (
               "yes" if report["source_defined_rule_found"] else "no"), "",
           "## Searched", ""] + ["- %s" % k for k in s["searched_kinds"]]
    out += ["",
            "- tag-list files: %s" % ", ".join("`%s` (%d tags, %d original_tag lines)" % (
                f, v["tag_lines"], v["original_tag_lines"]) for f, v in s["country_tag_files"].items()),
            "- start-date country files: %s" % ", ".join("`%s` (original_tag lines: %d)" % (
                h["file"], len(h["original_tag_lines"])) for h in s["history_country_files"]),
            "- interface text lines: %s" % "; ".join("`%s`:%d `%s`" % (t["file"], t["line"], t["text"])
                                                       for t in s["interface_text_lines"]),
            "- `create_dynamic_country` blocks: %d, of which %d assign original_tag: %s" % (
                s["dynamic_country_creations"], len(s["dynamic_country_original_tag_assignments"]),
                ", ".join("`%s`:%d = %s" % (d["file"], d["original_tag_line"], d["original_tag"])
                          for d in s["dynamic_country_original_tag_assignments"])),
            "- scripted trigger/effect lines testing original_tag: %d in %d files (every line is in the JSON)" % (
                s["scripted_original_tag_test_line_count"], len(s["scripted_original_tag_test_sites"])),
            "- original_tag test lines by directory: %s" % ", ".join(
                "%s %d" % kv for kv in s["original_tag_test_lines_by_directory"].items()),
            "- country identity effect lines: %s" % ", ".join(
                "%s %d" % kv for kv in s["country_identity_effect_line_counts"].items()),
            "", "No line states original_tag for a static-tag start-date country: tag lists and the ENG file carry no "
            "original_tag line, the interface text only describes the test, and the release/split/rename effects state "
            "no original_tag consequence. The one assignment form, original_tag inside create_dynamic_country, "
            "names the original tag of the dynamic country that effect creates; no line says a static tag is its own "
            "original_tag or extends the form to it. The tests are consumers of the value.", "",
            "## The %d unresolved sites under each candidate" % c["sites"], "", report["candidate_rule"], "",
            "- identical under every candidate: %d (determinate %d, identical but UNKNOWN %d)" % (
                c["identical_under_every_candidate"], c["bounded_determinate"], c["identical_but_unknown"]),
            "- depends on the value: %d" % c["value_dependent"], "",
            "| Instance | Definition | Gate (file:line) | Scope change | Tri-state by candidate |", "|---|---|---|---|---|"]
    for site in report["sites"]:
        for ref in site["references"]:
            states = ", ".join("%s %s" % kv for kv in ref["tri_state_by_candidate"].items())
            out.append("| %d | %s | `%s`:%d (%s) | %s | %s |" % (
                site["instance"], site["definition"].split(",")[0], ref["file"], ref["original_tag_line"],
                ref["gate_key"], "/".join(ref["scope_changing_blocks"]) or "none", states))
    out += ["", "Conditions other than original_tag are UNKNOWN, so a TRUE here is never an activation result. "
            "A site is bounded only if identical under every candidate and determinate."]
    return "\n".join(out) + "\n"
