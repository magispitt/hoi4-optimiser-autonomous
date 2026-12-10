"""Strategy search regressions over the four-candidate search (X079, PLANNING_APPROXIMATION). Not exactness evidence.

Split from test_strategy_search.py unchanged: together they exceeded the 45-minute CI shard limit.
"""
import pytest

from tools.approx import branch_compare as bc
from tools.approx import strategy_search as ss
from tools.approx.tests.test_strategy_search import A, ARTY, B, SMALL, WAR, _dump, zf  # noqa: F401 (zf is a fixture)


@pytest.fixture(scope="module")
def pair(zf):
    return ss.build_report(zf, "ROM", [A, B], [WAR], {"arty": ARTY}, **SMALL)


def test_allocation_candidate_equals_the_direct_run_with_that_allocation(zf, pair):
    row = next(c for c in pair["top"] if c["split"] == "arty" and c["goal"] == A)
    direct = bc._side(zf, "ROM", A, WAR, dict(SMALL, allocation=ARTY), None)
    assert _dump(row["result"]) == _dump(direct)


def test_top_candidate_is_no_worse_than_every_evaluated_candidate(pair):
    assert pair["bound"]["candidates"] == 4 == pair["evaluated"]
    scores = [r["score"]["value"] for r in pair["table"]]
    assert scores and scores == sorted(scores, reverse=True)
    assert pair["top"][0]["score"] == max(scores)
    assert [r["rank"] for r in pair["table"]] == [1, 2, 3, 4]
    assert len(pair["top"]) == min(pair["top_k"], 4)


def test_order_is_deterministic_under_input_permutation(zf, pair):
    rev = ss.build_report(zf, "ROM", [B, A], [WAR], **SMALL)
    searched = [r for r in pair["table"] if r["split"] == ss.SEARCHED]
    assert _dump(rev["table"]) == _dump([dict(r, rank=i) for i, r in enumerate(searched, 1)])


def test_cli_json_and_text_render(pair):
    for fmt in ("markdown", "text"):
        text = ss.render(pair, fmt)
        for word in ("Bound", "All evaluated candidates", "Top candidates", "Stage trust status", "Caveats",
                     "never the optimal playthrough", "PLANNING_APPROXIMATION"):
            assert word in text
    assert "4 candidates" in ss.render(pair, "text")
