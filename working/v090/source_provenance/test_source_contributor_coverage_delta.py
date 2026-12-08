"""A022 regressions: versioned coverage matrix (v1 = A012 output, v2 = A020/A021 owners) and the delta report.

Synthetic fixtures reuse the A012 test helpers; the committed real-pipeline reports are re-derived independently
from the committed v2 matrix (no builder code is reused for those counts)."""
import copy
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

from source_contributor_coverage_delta import BLOCKER, DELTA_CLASSIFICATION, build_delta, render_markdown
from source_contributor_coverage_matrix import DOMAIN_OWNERS, VERSIONS, build_coverage_matrix
from test_source_contributor_coverage_matrix import GAIN, MAX, SNAP, START, diags, roles

HERE = Path(__file__).resolve().parent
# sha256 of the A012-era (pre-A020) builder output for the real pipeline, computed from that builder's own output
A012_V1_MATRIX_SHA256 = "1461353b7647fe6ee76d93cbb452d69c014cf12fd6edf3cafddb819b68fc586e"
NEW_OWNERS = {"common/national_focus", "common/modifiers"}


def pair():
    r, d = roles(), diags()
    return build_coverage_matrix(r, d, SNAP, version="v1"), build_coverage_matrix(r, d, SNAP)


def test_versions_and_defaults():
    assert set(VERSIONS["v2"]) - set(VERSIONS["v1"]) == NEW_OWNERS
    assert set(VERSIONS["v2"]) == set(DOMAIN_OWNERS)
    v1, v2 = pair()
    assert "matrix_version" not in v1 and "owner_domains" not in v1       # exact A012 key set
    assert v2["matrix_version"] == "v2" and set(v2["owner_domains"]) == set(DOMAIN_OWNERS)
    assert v2 == build_coverage_matrix(roles(), diags(), SNAP, version="v2")
    with pytest.raises(ValueError):
        build_coverage_matrix(roles(), diags(), SNAP, version="v3")


def test_v1_leaves_new_domains_without_owner_and_ignores_their_diagnostics():
    d = diags()
    for dom in NEW_OWNERS:
        del d[DOMAIN_OWNERS[dom][0]]                      # v1 must not require the new diagnostics
    v1 = build_coverage_matrix(roles(), d, SNAP, version="v1")
    assert v1["domains_without_diagnostic"] == sorted(NEW_OWNERS)
    for i in v1["instances"]:
        if i["source_domain"] in NEW_OWNERS:
            assert i["category"] == "UNRESOLVED" and i["category_reason"] == "NO_CONTRIBUTOR_DIAGNOSTIC_FOR_DOMAIN"
    with pytest.raises(ValueError):                       # v2 requires them
        build_coverage_matrix(roles(), d, SNAP, version="v2")


def test_delta_counts_match_hand_derivation():
    delta = build_delta(*pair())
    assert delta["classification"] == DELTA_CLASSIFICATION and delta["instance_count"] == 13
    # synthetic ROWS: v1 UNRESOLVED = dec, trait, focus_done, focus_other, static_mod, + 2 mio; INACTIVE/ACTIVE as owners say
    assert delta["totals"]["before"] == {"RESOLVED_ACTIVE": 2, "RESOLVED_INACTIVE": 4, "UNRESOLVED": 7}
    # v2: focus_done becomes ACTIVE, static_mod INACTIVE, focus_other stays UNRESOLVED
    assert delta["totals"]["after"] == {"RESOLVED_ACTIVE": 3, "RESOLVED_INACTIVE": 5, "UNRESOLVED": 5}
    assert delta["by_domain_component"]["common/national_focus"] == {
        "before": {"start": {"RESOLVED_ACTIVE": 0, "RESOLVED_INACTIVE": 0, "UNRESOLVED": 2}},
        "after": {"start": {"RESOLVED_ACTIVE": 1, "RESOLVED_INACTIVE": 0, "UNRESOLVED": 1}}}
    assert delta["by_domain_component"]["common/modifiers"] == {
        "before": {"gain": {"RESOLVED_ACTIVE": 0, "RESOLVED_INACTIVE": 0, "UNRESOLVED": 1}},
        "after": {"gain": {"RESOLVED_ACTIVE": 0, "RESOLVED_INACTIVE": 1, "UNRESOLVED": 0}}}
    # domains the new owners do not touch are unchanged
    for dom in ("common/ideas", "common/technologies", "common/bop", "common/decisions"):
        b = delta["by_domain_component"][dom]
        assert b["before"] == b["after"]
    names = {r["brace_path"][0]: r for r in delta["changed_instances"]}
    assert set(names) == {"focus_done", "focus_other", "static_mod"}
    assert (names["focus_done"]["category_before"], names["focus_done"]["category_after"]) == ("UNRESOLVED", "RESOLVED_ACTIVE")
    assert names["focus_other"]["category_after"] == "UNRESOLVED"          # reason changed only
    assert names["focus_other"]["category_reason_before"] == "NO_CONTRIBUTOR_DIAGNOSTIC_FOR_DOMAIN"
    assert delta["remaining_unresolved_count"] == 5 == len(delta["remaining_unresolved"])
    assert all(r["category_reason"] for r in delta["remaining_unresolved"])
    assert delta["primary_blocker"] == BLOCKER and delta["primary_blocker_status"] == "OPEN"


def test_fail_closed_even_when_everything_resolved():
    r, d = roles(), diags()
    delta = build_delta(*pair())
    assert delta["applicability_resolved"] is False and delta["source_applicability_proven"] is False
    assert delta["factory_efficiency_execution_authorized"] is False and delta["authoritative_modifier_ledger"] is None
    assert delta["real_root_factory_efficiency_execution"] == "FAIL_CLOSED"
    v2 = pair()[1]
    for i in v2["instances"]:                              # force zero UNRESOLVED: blocker still not closed
        i["category"] = "RESOLVED_INACTIVE"
    d2 = build_delta(pair()[0], v2)
    assert d2["remaining_unresolved_count"] == 0 and d2["primary_blocker_status"] == "OPEN_APPLICABILITY_UNRESOLVED"
    assert d2["factory_efficiency_execution_authorized"] is False


@pytest.mark.parametrize("change", ["snapshot", "source", "missing_instance", "promoted", "applicable", "wrong_order",
                                    "duplicate", "bad_category"])
def test_delta_rejects_inconsistent_inputs(change):
    b, a = pair()
    if change == "snapshot": a["snapshot_sha256"] = "other"
    elif change == "source": a["source_sha256"] = "other"
    elif change == "missing_instance": a["instances"].pop()
    elif change == "promoted": a["factory_efficiency_execution_authorized"] = True
    elif change == "applicable": a["instances"][0]["applicability"] = "APPLICABLE"
    elif change == "wrong_order": b, a = a, b
    elif change == "duplicate": a["instances"].append(copy.deepcopy(a["instances"][0]))
    elif change == "bad_category": a["instances"][0]["category"] = "RESOLVED"
    with pytest.raises(ValueError):
        build_delta(b, a)


def test_markdown_is_deterministic_and_states_fail_closed():
    delta = build_delta(*pair())
    md = render_markdown(delta)
    assert md == render_markdown(copy.deepcopy(delta))
    assert "FAIL_CLOSED" in md and "not applicability" in md and BLOCKER in md


def _cli_inputs(tmp_path):
    from source_contributor_coverage_matrix_cli import NAMES
    rp, sp = tmp_path / "roles.json", tmp_path / "snap.json"
    rp.write_text(json.dumps(roles())); sp.write_text(json.dumps({"canonical_snapshot_sha256": SNAP}))
    d, paths = diags(), []
    for n in NAMES:
        p = tmp_path / (n + ".json"); p.write_text(json.dumps(d[n])); paths.append(str(p))
    outs = [str(tmp_path / x) for x in ("m2.json", "delta.json", "delta.md")]
    return [str(rp), str(sp), *paths, *outs], outs


def run_cli(args, check=False):
    cmd = [sys.executable, str(HERE / "source_contributor_coverage_delta_cli.py")] + (["--check"] if check else []) + args
    return subprocess.run(cmd, cwd=HERE, capture_output=True, text=True)


def test_cli_deterministic_and_check_mode(tmp_path):
    args, outs = _cli_inputs(tmp_path)
    assert run_cli(args).returncode == 0
    first = [Path(o).read_text() for o in outs]
    assert run_cli(args).returncode == 0 and [Path(o).read_text() for o in outs] == first
    assert json.loads(first[0]) == build_coverage_matrix(roles(), diags(), SNAP)
    delta = json.loads(first[1])
    assert set(delta["matrix_sha256"]) == {"v1", "v2"} and delta["matrix_sha256"]["v1"] != delta["matrix_sha256"]["v2"]
    assert run_cli(args, check=True).returncode == 0
    Path(outs[1]).write_text(first[1].replace('"instance_count": 13', '"instance_count": 14'))
    bad = run_cli(args, check=True)
    assert bad.returncode != 0 and "differs" in bad.stderr


# ---- committed real-pipeline reports, re-derived independently from the committed v2 matrix ----
def committed():
    return (json.loads((HERE / "COVERAGE_MATRIX_V2.json").read_text()),
            json.loads((HERE / "COVERAGE_MATRIX_V2_DELTA.json").read_text()),
            (HERE / "COVERAGE_MATRIX_V2_DELTA.md").read_text())


def test_committed_reports_consistent_and_fail_closed():
    m2, delta, md = committed()
    assert m2["matrix_version"] == "v2" and delta["classification"] == DELTA_CLASSIFICATION
    assert delta["matrix_sha256"]["v1"] == A012_V1_MATRIX_SHA256        # A012 output reproducible, pinned independently
    assert delta["snapshot_sha256"] == m2["snapshot_sha256"] == "6f043919c81deb8446463751d1ff63f07511e6db0379634336622b0110c004e9"
    assert delta["source_sha256"] == m2["source_sha256"]
    cats = Counter(i["category"] for i in m2["instances"])
    assert delta["totals"]["after"] == {k: cats.get(k, 0) for k in ("RESOLVED_ACTIVE", "RESOLVED_INACTIVE", "UNRESOLVED")}
    assert delta["instance_count"] == len(m2["instances"]) == sum(delta["totals"]["before"].values())
    unresolved = [i for i in m2["instances"] if i["category"] == "UNRESOLVED"]
    assert delta["remaining_unresolved_count"] == len(unresolved) == len(delta["remaining_unresolved"])
    assert Counter(r["source_domain"] for r in delta["remaining_unresolved"]) == Counter(i["source_domain"] for i in unresolved)
    assert all(r["category_reason"] for r in delta["remaining_unresolved"])
    by = {}
    for i in m2["instances"]:                                            # per domain/component re-count
        for c in i["components"] or ["unclassified"]:
            by.setdefault((i["source_domain"], c), Counter())[i["category"]] += 1
    for dom, v in delta["by_domain_component"].items():
        for comp, cell in v["after"].items():
            assert cell == {k: by[(dom, comp)].get(k, 0) for k in ("RESOLVED_ACTIVE", "RESOLVED_INACTIVE", "UNRESOLVED")}
    # only the two new domains may differ between before and after
    for dom, v in delta["by_domain_component"].items():
        assert dom in NEW_OWNERS or v["before"] == v["after"]
    for r in delta["changed_instances"]:
        assert r["source_domain"] in NEW_OWNERS
    assert delta["applicability_resolved"] is False and delta["factory_efficiency_execution_authorized"] is False
    assert delta["authoritative_modifier_ledger"] is None and delta["primary_blocker_status"] == "OPEN"
    assert delta["remaining_unresolved_count"] > 0
    assert md == render_markdown(delta)
