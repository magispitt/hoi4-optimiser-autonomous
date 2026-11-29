"""Focused regressions for ideology-branch mode and markdown/json output (real pinned zip)."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import focus_index, focus_path
from tools.approx.focus_branch import branch_report, main, read_ideologies
from tools.approx.focus_index import build_index, open_pinned
from tools.approx.focus_path import RouteError


@pytest.fixture(scope="module")
def ctx():
    zf = open_pinned()
    yield zf, build_index(zf, keep_raw=True)
    zf.close()


def test_ideologies_read_from_source(ctx):
    names, files = read_ideologies(ctx[0])
    assert names == ["communism", "democratic", "fascism", "neutrality"]
    assert files == ["common/ideologies/00_ideologies.txt"]


def test_real_tree_yields_candidate_for_ideology_in_rewards(ctx):
    zf, index = ctx
    r = branch_report(index, zf, "ROM", "communism")
    assert r["classification"] == "PLANNING_APPROXIMATION" and r["exactness_evidence"] is False
    focuses = {c["focus"]: c for c in r["candidates"]}
    c = focuses["ROM_a_deal_with_the_devil"]
    assert c["strength"] == "SUPPORTS"
    assert c["matched_effects"]["status"] == "APPROXIMATED"
    assert c["matched_effects"]["value"][0]["effect"] == "add_popularity.ideology"
    assert r["status"] == "ROUTE"
    chosen = focuses[r["target"]]
    assert chosen["strength"] == "FIXES"
    assert r["route"]["steps"][-1]["id"] == r["target"]


def test_unconditional_fix_selected(ctx):
    zf, index = ctx
    r = branch_report(index, zf, "GER", "democratic")
    assert r["status"] == "ROUTE" and r["target"] == "GER_the_monarchy_compromise"
    c = next(c for c in r["candidates"] if c["focus"] == r["target"])
    assert c["conditional"] is False
    assert any(e["effect"] == "set_politics.ruling_party" for e in c["matched_effects"]["value"])
    assert r["route"]["total_days"]["status"] == "APPROXIMATED"


def test_scripted_effects_listed_unresolved(ctx):
    zf, index = ctx
    r = branch_report(index, zf, "GER", "democratic")
    s = r["scripted_effects_not_followed"]
    assert s["status"] == "UNRESOLVED" and len(s["value"]) > 0


def test_nonexistent_ideology_fails_closed(ctx):
    zf, index = ctx
    with pytest.raises(RouteError, match="UNKNOWN_IDEOLOGY"):
        branch_report(index, zf, "ROM", "monarchism_not_in_source")
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--tag", "ROM", "--branch", "monarchism_not_in_source"]) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"


def test_branch_cli_json_and_markdown():
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--tag", "ROM", "--branch", "communism", "--format", "json"]) == 0
    r = json.loads(buf.getvalue())
    assert r["branch"] == "communism" and "raw_focus_blocks" not in r
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--tag", "ROM", "--branch", "communism", "--format", "markdown"]) == 0
    assert buf.getvalue().startswith("# ROM: communism branch")
    assert "| focus | strength |" in buf.getvalue()


def test_markdown_for_index_and_path_commands():
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert focus_index.main(["--tag", "ROM", "--format", "markdown"]) == 0
    assert buf.getvalue().startswith("# Focus trees for ROM")
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert focus_path.main(["--tag", "ROM", "--target", "ROM_join_comintern", "--format", "markdown"]) == 0
    out = buf.getvalue()
    assert out.startswith("# ROM: route to `ROM_join_comintern`")
    assert "| 4 | ROM_join_comintern | 70 | 280 |" in out
