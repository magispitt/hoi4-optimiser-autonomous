"""Regressions for the printable force-for-date / branch-comparison layouts (X058, PLANNING_APPROXIMATION).

The sample under ``samples/`` is synthetic rendering input, not game data and not exactness evidence."""
import io
import json
from contextlib import redirect_stdout
from html.parser import HTMLParser
from pathlib import Path

import pytest

from tools.approx import branch_compare as bc
from tools.approx import force_for_date as ffd
from tools.approx import report_render as rr
from tools.approx.clausewitz import open_pinned

SAMPLES = Path(__file__).resolve().parent / "samples"
ASSUME = ["basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light", "basic_battery", "basic_torpedo",
          "gwtank_chassis", "engine_tech_1", "armor_tech_1"]
KW = dict(assume=ASSUME, tank_roles=["light"], top=1, tank_limit=10, division_limit=30, air_limit=50,
          ship_limit=20, max_hulls=1)


class Doc(HTMLParser):
    VOID = {"meta", "br"}

    def __init__(self, source):
        super().__init__()
        self.stack, self.rows, self.tags, self.attrs, self.summary = [], [], set(), [], []
        self.feed(source)
        self.close()
        assert not self.stack, self.stack

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        self.attrs += [k for k, _ in attrs]
        if tag not in self.VOID:
            self.stack.append((tag, dict(attrs)))
        if tag == "tr":
            self.rows.append([])
        if tag == "td":
            self.rows[-1].append("")

    def handle_endtag(self, tag):
        assert self.stack and self.stack[-1][0] == tag, (tag, self.stack[-3:])
        self.stack.pop()

    def handle_data(self, data):
        if self.stack and self.stack[-1][0] == "td":
            self.rows[-1][-1] += data
        if any(a.get("id") == "summary" for _, a in self.stack):
            self.summary.append(data)


def leaves(node):
    """Every JSON key-less leaf, walked independently of the renderer."""
    if isinstance(node, dict) and node:
        for v in node.values():
            yield from leaves(v)
    elif isinstance(node, list) and node:
        for v in node:
            yield from leaves(v)
    else:
        yield node if isinstance(node, str) else json.dumps(node)


def check_html(rep, stage_maps):
    data = json.loads(json.dumps(rep, default=str))
    out = rr.render_html(rep)
    doc = Doc(out)
    assert not doc.tags & {"script", "link", "img", "iframe", "object", "a"}
    assert not {"src", "href"} & set(doc.attrs)
    for banned in ("http://", "https://", "url(", "@import"):
        assert banned not in out
    cells = {c for row in doc.rows for c in row}
    missing = [v for v in leaves(data) if v not in cells]
    assert not missing, missing[:5]
    first = "".join(doc.summary)
    assert "PLANNING_APPROXIMATION" in first
    for stages in stage_maps:
        assert stages
        for info in stages.values():
            assert info["trust_status"] in first and rr.badge(info["trust_status"]) in first
    return doc


def check_paths(rep, doc):
    """Each field outside the tag/trust columns sits on a row with its own path and value."""
    pairs = {(r[0], r[1]) for r in doc.rows if len(r) == 4}

    def walk(node, path):
        if isinstance(node, dict) and "value" in node and "status" in node:
            walk(node["value"], path)
        elif isinstance(node, dict) and node:
            for k, v in node.items():
                walk(v, f"{path}.{k}")
        elif isinstance(node, list) and node:
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")
        else:
            assert (path, node if isinstance(node, str) else json.dumps(node)) in pairs, path
    for key, value in json.loads(json.dumps(rep, default=str)).items():
        if key != "stages":
            walk(value, key)


@pytest.fixture(scope="module")
def sample():
    return json.loads((SAMPLES / "report_render_force.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def force_report():
    with open_pinned(None) as zf:
        return ffd.build_report(zf, "ROM", "1937.6.1", **KW)


def test_print_markdown_matches_committed_sample(sample):
    expected = (SAMPLES / "report_render_force.print.md").read_text(encoding="utf-8")
    assert rr.render(sample, "print") == expected
    first = expected.split("page-break-after")[0]
    assert "PLANNING_APPROXIMATION" in first and "EXPERIMENTAL (synthetic)" in first and "| TRUSTED |" in first


def test_sample_html_values_badges_and_lists(sample):
    doc = check_html(sample, [sample["stages"]])
    check_paths(sample, doc)
    out = rr.render_html(sample)
    assert "<tag>" not in out  # report text is escaped
    assert 'class="badge TRUSTED"' in out and 'class="badge EXPERIMENTAL"' in out
    assert "All UNRESOLVED values (3)" in out and "All APPROXIMATED values (3)" in out
    assert rr.badge("TRUSTEDISH") == rr.badge("") == "EXPERIMENTAL"


def test_real_force_report_every_value_rendered(force_report):
    check_paths(force_report, check_html(force_report, [force_report["stages"]]))
    md = rr.render(force_report, "print")
    for stage in force_report["stages"]:
        assert f"## Stage: {stage} " in md
    assert rr.render_html(force_report) == rr.render_html(json.loads(json.dumps(force_report, default=str)))


def test_real_branch_report_every_value_rendered():
    with open_pinned(None) as zf:
        rep = bc.build_report(zf, "ROM", "branch:communism", "branch:neutrality", "1938.1.1", **KW)
    assert rep["status"] == "COMPARED"
    check_html(rep, [rep["a"]["stages"], rep["b"]["stages"]])
    md = rr.render(rep, "print")
    for stage in rep["a"]["stages"]:
        assert f"## Stage: {stage} [" in md


def test_not_comparable_and_unknown_inputs(sample):
    rep = {"schema": "branch_compare/1", "classification": "PLANNING_APPROXIMATION", "exactness_evidence": False,
           "tag": "AAA", "war_date": {"value": "1938.1.1", "status": "APPROXIMATED"}, "status": "NOT_COMPARABLE",
           "reachability": {"a": {"goal": "x", "reachable": False, "reason": "no route"}}}
    assert "NOT_COMPARABLE" in rr.render(rep, "html")
    for bad in ({**sample, "schema": "other/1"}, {**sample, "classification": "EXACT"}):
        with pytest.raises(rr.RenderError):
            rr.render(bad, "html")
    with pytest.raises(rr.RenderError):
        rr.render(sample, "pdf")


def test_cli_formats_and_sweep_fails_closed(monkeypatch, sample):
    monkeypatch.setattr(ffd, "build_report", lambda *a, **k: sample)
    for fmt in rr.FORMATS:
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert ffd.main(["--tag", "AAA", "--war-date", "1938.1.1", "--format", fmt]) == 0
        assert buf.getvalue() == rr.render(sample, fmt)
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert ffd.main(["--tag", "AAA", "--war-date-sweep", "1938.1.1,1939.1.1", "--format", "html"]) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"
