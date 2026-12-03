"""Printable single-file HTML and print-friendly markdown for force_for_date and branch_compare (X058).

PLANNING_APPROXIMATION. A pure renderer: every value shown comes from the report's JSON form (the same document
``--format json`` prints); no mechanics are computed, rounded or inferred here. Layout: a summary page (label,
header fields, every stage's trust status and headline values), one section per stage, the remaining report fields,
and the full UNRESOLVED and APPROXIMATED lists. The HTML is self-contained (inline CSS only; no scripts, links,
images or other external assets).
"""
from __future__ import annotations

import html
import json

FORMATS = ("html", "print")
SCHEMAS = ("force_for_date/1", "branch_compare/1")
LABEL = "PLANNING_APPROXIMATION"
# branch_compare: stage -> side/difference keys that carry that stage's values (display grouping only)
BRANCH_STAGE_KEYS = {
    "construction": ("factories_on_war_date", "factories_by_date"),
    "technologies": ("technologies",),
    "land": (), "air": (), "navy": (),
    "production": ("production_units", "divisions_fielded", "objective_score"),
    "focus": ("focuses_completed_by_war_date", "laws"),
    "opening_plan": ("target", "opening_period"),
}
_COLUMNS = ("Field", "Value", "Tag", "Note")
_CSS = """
body{font-family:system-ui,sans-serif;margin:1.5em;color:#111;background:#fff;font-size:10pt}
h1{font-size:16pt}h2{font-size:13pt;border-bottom:1px solid #999}h3{font-size:11pt}
table{border-collapse:collapse;width:100%;table-layout:fixed;margin-bottom:1em}
th,td{border:1px solid #bbb;padding:2px 4px;text-align:left;vertical-align:top;overflow-wrap:anywhere;
white-space:pre-wrap}
thead{display:table-header-group}tr{break-inside:avoid}
.label{font-weight:bold;border:2px solid #111;padding:4px 8px;display:inline-block}
.badge{font-size:8pt;font-weight:bold;border:1px solid #111;border-radius:3px;padding:0 4px;margin-left:6px}
.TRUSTED{background:#cfe8cf}.EXPERIMENTAL{background:#ffe2a8}
.page{break-after:page}
@media print{body{margin:0}}
"""


class RenderError(ValueError):
    """Fail-closed error: the input is not a report this renderer knows."""


def as_json(report):
    """The report exactly as its JSON output carries it."""
    return json.loads(json.dumps(report, default=str))


def text(value):
    """One JSON scalar or empty container as shown: strings verbatim, everything else in JSON notation."""
    return value if isinstance(value, str) else json.dumps(value)


def badge(status):
    """TRUSTED only when the recorded status says so; anything else is shown as EXPERIMENTAL."""
    return "TRUSTED" if str(status).split()[:1] == ["TRUSTED"] else "EXPERIMENTAL"


def _is_tagged(node):
    return isinstance(node, dict) and "value" in node and "status" in node


def _join(path, key):
    return f"{path}.{key}" if path else str(key)


def rows(node, path, tag="", note=""):
    """Table rows ``(path, value, tag, note)``: one per JSON leaf; a tagged node's status and note are columns
    (inherited by every row of its value)."""
    if _is_tagged(node):
        inner_note = text(node["note"]) if "note" in node else note
        out = rows(node["value"], path, text(node["status"]), inner_note)
        for k, v in node.items():
            if k not in ("value", "status", "note"):
                out += rows(v, _join(path, k))
        return out
    if isinstance(node, dict) and node:
        return [r for k, v in node.items() for r in rows(v, _join(path, k), tag, note)]
    if isinstance(node, list) and node:
        return [r for i, v in enumerate(node) for r in rows(v, f"{path}[{i}]", tag, note)]
    return [(path, text(node), tag, note)]


def tagged_list(node, status, path=""):
    """Every tagged node with this status anywhere in the report: ``(path, value JSON, note)``."""
    out = []
    if _is_tagged(node) and node["status"] == status:
        out.append((path, text(node["value"]), text(node["note"]) if "note" in node else ""))
    if isinstance(node, dict):
        for k, v in node.items():
            out += tagged_list(v, status, _join(path, k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            out += tagged_list(v, status, f"{path}[{i}]")
    return out


def _stage_rows(stages, prefix):
    """Trust table rows ``(stage, tool, badge, recorded status, other fields)``."""
    out = []
    for name, info in stages.items():
        extra = {k: v for k, v in info.items() if k not in ("tool", "trust_status")}
        out.append((_join(prefix, name), text(info.get("tool", "")), badge(info.get("trust_status", "")),
                    text(info.get("trust_status", "")), json.dumps(extra) if extra else ""))
    return out


def _table(title, columns, body, level=2, badges=()):
    return {"title": title, "level": level, "columns": columns, "rows": body, "badges": list(badges)}


def _section(title, body, level=2, badges=()):
    return _table(title, _COLUMNS, body, level, badges)


def _force_layout(rep):
    stages = rep.get("stages", {})
    used = {"schema", "classification", "exactness_evidence", "tag", "start", "war_date", "stages", "summary"}
    head = [r for k in ("schema", "classification", "exactness_evidence", "tag", "start", "war_date")
            if k in rep for r in rows(rep[k], k)]
    first = [_section("Report", head),
             _table("Stages and trust status", ("Stage", "Tool", "Badge", "Recorded status", "Other"),
                    _stage_rows(stages, ""))]
    if "summary" in rep:
        first.append(_section("Summary", rows(rep["summary"], "summary")))
    body = []
    for name, info in stages.items():
        if name in rep:
            used.add(name)
            body.append(_section(f"Stage: {name} ({info.get('tool', '')})", rows(rep[name], name),
                                 badges=[("", badge(info.get("trust_status", "")))]))
    for key, value in rep.items():
        if key not in used and key != "unresolved":
            body.append(_section(f"Report field: {key}", rows(value, key)))
    if "unresolved" in rep:
        body.append(_section("Report field: unresolved (aggregated)", rows(rep["unresolved"], "unresolved")))
    return f"Force for date: {rep.get('tag')}, war date {_war_date(rep)}", first, body


def _branch_layout(rep):
    head = [r for k in ("schema", "classification", "exactness_evidence", "tag", "war_date", "note", "status")
            if k in rep for r in rows(rep[k], k)]
    sides = [s for s in ("a", "b") if s in rep]
    first = [_section("Report", head), _section("Goals and reachability", rows(rep.get("reachability", {}),
                                                                              "reachability"))]
    diff = rep.get("differences", {})
    if sides:
        trust = [r for s in sides for r in _stage_rows(rep[s].get("stages", {}), s)]
        first.append(_table("Stages and trust status", ("Stage", "Tool", "Badge", "Recorded status", "Other"), trust))
        first.append(_section("Headline differences (B minus A)",
                              [r for k, v in diff.items() if k != "factories_by_date"
                               for r in rows(v, f"differences.{k}")]))
    body = []
    used = {s: {"stages", "unresolved"} for s in sides}
    used_diff = {k for k in diff if k != "factories_by_date"}
    for stage, keys in BRANCH_STAGE_KEYS.items():
        present = [(s, badge(rep[s]["stages"][stage].get("trust_status", ""))) for s in sides
                   if stage in rep[s].get("stages", {})]
        if not present:
            continue
        got = []
        for k in keys:
            for s in sides:
                if k in rep[s]:
                    used[s].add(k)
                    got += rows(rep[s][k], f"{s}.{k}")
            if k == "factories_by_date" and k in diff:
                used_diff.add(k)
                got += rows(diff[k], f"differences.{k}")
        if not got:
            got = [("(none)", "the comparison report carries no values of its own for this stage", "", "")]
        body.append(_section(f"Stage: {stage}", got, badges=[(s.upper(), b) for s, b in present]))
    rest = [r for s in sides for k, v in rep[s].items() if k not in used[s] and k != "stages"
            for r in rows(v, f"{s}.{k}")]
    rest += [r for k, v in diff.items() if k not in used_diff for r in rows(v, f"differences.{k}")]
    known = {"schema", "classification", "exactness_evidence", "tag", "war_date", "note", "status", "reachability",
             "a", "b", "differences"}
    rest += [r for k, v in rep.items() if k not in known for r in rows(v, k)]
    if rest:
        body.append(_section("Other report fields", rest))
    for s in sides:
        if "unresolved" in rep[s]:
            body.append(_section(f"Side {s.upper()}: unresolved", rows(rep[s]["unresolved"], f"{s}.unresolved")))
    return f"Branch comparison: {rep.get('tag')}, war date {_war_date(rep)}", first, body


def _war_date(rep):
    wd = rep.get("war_date")
    return text(wd["value"] if _is_tagged(wd) else wd)


def layout(report):
    """``(title, summary-page sections, other sections)`` for a force_for_date or branch_compare report."""
    rep = as_json(report)
    if rep.get("schema") not in SCHEMAS or rep.get("classification") != LABEL:
        raise RenderError(f"printable layout supports {', '.join(SCHEMAS)} reports labelled {LABEL}; got schema "
                          f"{rep.get('schema')!r}")
    title, first, body = (_force_layout if rep["schema"] == SCHEMAS[0] else _branch_layout)(rep)
    for status in ("UNRESOLVED", "APPROXIMATED"):
        found = tagged_list(rep, status)
        body.append(_table(f"All {status} values ({len(found)})", ("Field", "Value", "Note"),
                           found or [("(none)", "", "")]))
    return title, first, body


def _html_section(sec):
    e = lambda v: html.escape(v, quote=True)
    tags = "".join(f'<span class="badge {b}">{e((side + " " if side else "") + b)}</span>'
                   for side, b in sec["badges"])
    out = [f"<h{sec['level']}>{e(sec['title'])}{tags}</h{sec['level']}>", "<table><thead><tr>"
           + "".join(f"<th>{e(c)}</th>" for c in sec["columns"]) + "</tr></thead><tbody>"]
    out += ["<tr>" + "".join(f"<td>{e(c)}</td>" for c in row) + "</tr>" for row in sec["rows"]]
    out.append("</tbody></table>")
    return "\n".join(out)


def render_html(report):
    title, first, body = layout(report)
    out = ['<!DOCTYPE html>', '<html lang="en"><head><meta charset="utf-8">',
           f"<title>{html.escape(title)}</title>", f"<style>{_CSS}</style></head><body>",
           '<section class="page" id="summary">', f"<h1>{html.escape(title)}</h1>",
           f'<p class="label">{LABEL}: not exactness evidence</p>']
    out += [_html_section(s) for s in first]
    out += ["</section>"] + [f"<section>{_html_section(s)}</section>" for s in body]
    return "\n".join(out + ["</body></html>"]) + "\n"


def _cell(value):
    for old, new in (("\\", "\\\\"), ("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ("|", "\\|"), ("\r", ""),
                     ("\n", "<br>")):
        value = value.replace(old, new)
    return value


def _md_section(sec):
    tags = "".join(f" [{(side + ' ' if side else '') + b}]" for side, b in sec["badges"])
    out = ["", f"{'#' * sec['level']} {_cell(sec['title'])}{tags}", "",
           "| " + " | ".join(sec["columns"]) + " |", "|" + "---|" * len(sec["columns"])]
    return out + ["| " + " | ".join(_cell(c) for c in row) + " |" for row in sec["rows"]]


def render_print(report):
    title, first, body = layout(report)
    out = [f"# {_cell(title)}", "", f"**{LABEL}: not exactness evidence**"]
    for s in first:
        out += _md_section(s)
    out += ["", '<div style="page-break-after: always"></div>']
    for s in body:
        out += _md_section(s)
    return "\n".join(out) + "\n"


def render(report, fmt):
    if fmt not in FORMATS:
        raise RenderError(f"unknown printable format {fmt!r}")
    return render_html(report) if fmt == "html" else render_print(report)
