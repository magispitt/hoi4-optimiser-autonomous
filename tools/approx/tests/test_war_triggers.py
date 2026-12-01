"""Focused regressions for tools.approx.war_triggers (X030, PLANNING_APPROXIMATION tooling).

Expected counts are re-read independently from the pinned files (comment-stripped regex over the matched
focus-tree file); nothing here is a golden or exactness evidence."""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import war_triggers as wt
from tools.approx.clausewitz import open_pinned, read_member

TAGS = ("ROM", "GER")


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def focus_hits(zf):
    sc = wt.scripted_effect_names(zf)
    return {t: wt._focus_hits(zf, t, sc) for t in TAGS}


def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = wt.main(argv)
    return code, buf.getvalue()


def test_focus_counts_equal_independent_reread(zf, focus_hits):
    from tools.approx.focus_index import build_index
    trees_per_file = {}
    for t in build_index(zf)["trees"]:
        trees_per_file[t["file"]] = trees_per_file.get(t["file"], 0) + 1
    for tag, (hits, _, matched, _) in focus_hits.items():
        assert matched and hits
        for f in {h["file"] for h in hits}:
            assert trees_per_file[f] == 1  # the file holds only this tree, so a whole-file count is comparable
            text = re.sub(r"#[^\n]*", "", read_member(zf, f))
            expected = sum(len(re.findall(r"\b%s\s*=" % e, text)) for e in wt.WAR_EFFECTS)
            assert sum(1 for h in hits if h["file"] == f) == expected, (tag, f)


def test_hits_point_at_their_source_line(zf, focus_hits):
    for hits, *_ in focus_hits.values():
        for h in hits:
            line = read_member(zf, h["file"]).splitlines()[h["line"] - 1]
            assert re.search(r"\b%s\s*=" % h["effect"], line), (h["file"], h["line"])


def test_unconditional_and_conditional_wargoals_found(zf, focus_hits):
    hits = focus_hits["ROM"][0]
    unc = [h for h in hits if h["effect"] == "create_wargoal" and not h["conditional"]["value"]]
    assert unc and unc[0]["file"].startswith("common/national_focus/") and unc[0]["line"] > 0
    assert unc[0]["conditional"]["status"] == "SOURCE_DERIVED" and unc[0]["actor"]["value"] == "ROM"
    cond = [h for h in hits if h["conditional"]["value"]]
    assert cond and all(h["conditional"]["status"] == "UNRESOLVED" for h in cond)
    assert all("if" in h["block_path"] or "random_list" in h["block_path"] or "else" in h["block_path"]
               or "else_if" in h["block_path"] or "effect_tooltip" in h["block_path"] for h in cond)


def test_report_shape_enemy_filter_and_targets(zf):
    rep = wt.build_report(zf, "GER")
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False
    for h in rep["triggers"]:
        assert h["actor"]["status"] in ("SOURCE_DERIVED", "APPROXIMATED", "UNRESOLVED")
        if h["target"]["status"] == "SOURCE_DERIVED" and h["effect"] != "start_civil_war":
            assert wt.TAG_RE.match(h["target"]["value"])
    assert any(u["value"].startswith("event firing") for u in rep["unresolved"])
    assert rep["scripted_effects_not_followed"]["status"] == "UNRESOLVED"
    vs = wt.build_report(zf, "GER", "POL")
    assert vs["triggers"] and len(vs["triggers"]) < len(rep["triggers"])
    for h in vs["triggers"]:
        assert "POL" in (h["target"]["value"], h["actor"]["value"]) or h["target"]["status"] == "UNRESOLVED"


def test_events_never_assumed_to_fire(zf):
    rep = wt.build_report(zf, "GER")
    ev = [h for h in rep["triggers"] if h["kind"] == "event"]
    assert ev and all(h["fires"]["status"] == "UNRESOLVED" and h["fires"]["value"] is None for h in ev)
    # without a literal tag scope the event actor is the undetermined recipient
    assert all(h["actor"]["status"] == "UNRESOLVED" for h in ev
               if not any(isinstance(k, str) and wt.TAG_RE.match(k) for k in h["block_path"]))


def test_unknown_tag_fails_closed():
    for argv in (["--tag", "XXZ"], ["--tag", "ger1"], ["--tag", "ROM", "--enemy", "QQQ"]):
        code, out = _cli(argv)
        assert code == 2 and json.loads(out)["status"] == "FAILED_CLOSED"


def test_cli_text():
    code, out = _cli(["--tag", "ROM", "--format", "text"])
    assert code == 0 and "PLANNING_APPROXIMATION" in out and "create_wargoal" in out
