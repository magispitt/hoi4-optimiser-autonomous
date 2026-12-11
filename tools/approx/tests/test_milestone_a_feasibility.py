"""M008d feasibility screen: the enumeration is complete inside its bounds, the report follows its confirmations, a
recorded confirmation reproduces, and nothing about the gate changes."""
import json
from pathlib import Path

import pytest

from tools.approx import milestone_a as ma
from tools.approx import milestone_a_bounds as bounds
from tools.approx import milestone_a_feasibility as feas
from tools.approx.clausewitz import open_pinned

APPROX = Path(feas.__file__).resolve().parent


@pytest.fixture(scope="module")
def report():
    return json.loads((APPROX / "milestone_a_feasibility.json").read_text(encoding="utf-8"))


def result(bid):
    return json.loads((APPROX / "milestone_a_pre_m008e" / (ma.SCENARIOS[bid]["result"] + ".json")).read_text(encoding="utf-8"))


def test_enumeration_is_complete_inside_the_bounds():
    widths = {"infantry": 2.0, "artillery_brigade": 3.0, "anti_air_brigade": 1.0}
    lines = feas.line_compositions(widths, 20.0)
    assert len(lines) == len({json.dumps(c, sort_keys=True) for c in lines}) == 44
    assert {"infantry": 10} in lines and {"infantry": 7, "artillery_brigade": 2} in lines
    assert all(sum(n * widths[u] for u, n in c.items()) == 20 and all(c.values()) for c in lines)
    templates = feas.enumerate_templates(widths, ["engineer", "recon", "artillery"], 20.0, 2)
    assert len(templates) == 44 * (1 + 3 + 3)


def test_screen_helpers():
    ok = {"mean_exchange": 0.6, "mean_win_rate": 0.5, "opponent_win_rate": 0.4}
    bad = {"mean_exchange": 0.49, "mean_win_rate": 0.5, "opponent_win_rate": 0.4}
    assert feas.screen_margin([ok]) > 0 > feas.screen_margin([ok, bad])
    assert feas.proxy_divisions(32, 560.0, 701.0) == 25 and feas.proxy_divisions(1, 1.0, 100.0) == 1
    rows = [(m, 1.0, str(m), cls) for cls in feas.SUPPORT_CLASSES for m in (0.0, 0.2, 0.1)]
    assert [(r[0], r[3]) for r in feas.pick_survivors(rows)] == [
        (m, cls) for cls in feas.SUPPORT_CLASSES for m in (0.2, 0.1)]


def test_report_covers_the_benchmarks_and_follows_its_confirmations(report):
    assert report["not_run"] == [b for b in ma.SCENARIOS if b not in report["benchmarks"]]
    assert report["passing_template_confirmed"] == feas.summarise(report["benchmarks"])
    for bid, b in report["benchmarks"].items():
        res = result(bid)
        assert b["failing_baselines"] and all(res["duels"][n]["verdict"] != "PASS" for n in b["failing_baselines"])
        if "same_duel_setup_as" in b:
            assert feas.duel_setup(res) == feas.duel_setup(result(b["same_duel_setup_as"]))
        for c in b["confirmed"]:
            assert c["support_class"] == feas.support_class(c["support"])
            assert c["passes_all_fought"] == all(d["verdict"] == "PASS" for d in c["duels"].values())
    # a diagnosis only: no verdict, result or gate is changed by it
    assert ma.flagship_not_ready()


def test_a_recorded_confirmation_reproduces_on_the_pinned_files(report):
    from tools.approx import division_combat as dc
    from tools.approx import division_designs as dd
    from tools.approx import land_force_design as lfd
    from tools.approx.division_eval import load_template_arg
    bid, row = next((bid, c) for bid, b in report["benchmarks"].items() for c in b["confirmed"]
                    if "infantry_9_1" in c["duels"])
    res = result(bid)
    plan = res["plan"]
    land = dd._land()
    sim, adapter = dc._engine(None)
    with open_pinned(None) as zf:
        rep = lfd.build_report(zf, plan["tag"], plan["war_date"], tank_roles=["light"],
                               tank_objective="breakthrough_per_ic", tank_limit=5, division_roles=["infantry"],
                               division_objective="soft_attack_per_ic", dlcs=list(plan["declared_dlcs"]),
                               division_limit=20, start_dlcs=list(plan["declared_dlcs"]))
        techs = list(rep["technologies"]["assumed"]["value"])
        enabled = tuple(rep["enabled_dlcs"]["value"])
        mine = dc.accept({"line": row["line"], "support": row["support"]}, techs, enabled, "date", land, sim, adapter)
        other = dc.accept(load_template_arg("infantry_9_1"), techs, enabled, "date", land, sim, adapter)
        assert mine[0]["stats"]["value"][dc.IC_STAT] == pytest.approx(row["equipment_ic"])
        assert ma.plan_force(zf, plan, "recommended", mine[0]["template"])["divisions_fielded"] == row["divisions_fielded"]
    per_seed = {s: ma.summarise_cells(ma.fight_forces(sim, adapter, mine, row["divisions_fielded"], other,
                                                      res["forces"]["infantry_9_1"]["divisions_fielded"],
                                                      plan["combat"]["terrains"], res["runs"], s))
                for s in res["seeds"]}
    judged = ma.judge_duel(per_seed)
    assert judged["verdict"] == row["duels"]["infantry_9_1"]["verdict"]
    assert judged["mean_exchange"] == pytest.approx(row["duels"]["infantry_9_1"]["mean_exchange"])


# M008f unscreened bounds (kept in this file so the CI shard partition does not move): the segments are complete inside
# their declared bounds, screen passers are fought, the report follows its confirmations, one confirmation reproduces.
BOUND_WIDTHS = {"infantry": 2.0, "artillery_brigade": 3.0, "anti_air_brigade": 1.0}
BOUND_SUPPORTS = ["engineer", "recon", "artillery", "anti_air", "field_guns", "anti_air_battery"]


@pytest.fixture(scope="module")
def bounds_report():
    return json.loads((APPROX / "milestone_a_bounds.json").read_text(encoding="utf-8"))


def test_segments_are_complete_inside_the_declared_bounds():
    at20 = len(feas.line_compositions(BOUND_WIDTHS, 20))
    three = bounds.segment_templates("support_3_to_5", BOUND_WIDTHS, BOUND_SUPPORTS)
    assert len(three) == at20 * (20 + 15 + 6) and {len(t["support"]) for t in three} == {3, 4, 5}
    for segment, low, high in (("width_10_to_19", 10, 19), ("width_21_to_30", 21, 30)):
        rows = bounds.segment_templates(segment, BOUND_WIDTHS, BOUND_SUPPORTS)
        window = sum(len(feas.line_compositions(BOUND_WIDTHS, w)) for w in range(low, high + 1))
        assert len(rows) == window * (1 + 6) and {len(t["support"]) for t in rows} == {0, 1}
        assert {sum(n * BOUND_WIDTHS[u] for u, n in t["line"].items()) for t in rows} == set(range(low, high + 1))
    with pytest.raises(KeyError):
        bounds.segment_templates("other", BOUND_WIDTHS, BOUND_SUPPORTS)


def test_every_screen_passer_is_confirmed_and_ties_break_on_exchange():
    rows = [(0.0, 0.51, 600, "b"), (0.0, 0.55, 900, "c"), (-0.01, 0.70, 100, "a"), (0.0, 0.51, 500, "d")]
    assert [r[3] for r in bounds.to_confirm(rows)] == ["c", "d", "b"]
    assert [r[3] for r in bounds.to_confirm(rows, cap=2)] == ["c", "d"]
    misses = [(-0.2, 0.3, 1, "x"), (-0.1, 0.4, 1, "y"), (-0.3, 0.2, 1, "z")]
    assert [r[3] for r in bounds.to_confirm(misses, near=2)] == ["y", "x"]


def test_bounds_report_covers_the_failing_benchmarks_and_follows_its_confirmations(bounds_report):
    assert bounds_report["passing_template_confirmed"] == bounds.summarise(bounds_report["benchmarks"])
    assert bounds_report["not_run"] == bounds.assemble([bounds_report])["not_run"]
    for bid, b in bounds_report["benchmarks"].items():
        result = feas._result(bid)
        assert b["failing_baselines"] and all(result["duels"][n]["verdict"] != "PASS" for n in b["failing_baselines"])
        for other in b["duel_setup_shared_with"]:
            assert feas.duel_setup(feas._result(other)) == feas.duel_setup(result)
        for segment_name, segment in b["segments"].items():
            counts = segment["counts"]
            assert counts["screen_pass"] <= counts["accepted"] <= counts["enumerated"]
            passers = [c for c in segment["confirmed"] if c["screen_margin"] >= 0]
            assert counts["to_confirm"] == min(counts["screen_pass"] or bounds.CONFIRM_NEAR,
                                               bounds.CONFIRM_CAP if counts["screen_pass"] else counts["accepted"])
            assert len(segment["confirmed"]) <= counts["to_confirm"]  # fewer only when a run was cut off
            if counts["screen_pass"]:
                assert len(passers) == len(segment["confirmed"])
            for c in segment["confirmed"]:
                # M008j: a row records honestly whether it fought every duel of the committed result; rows recorded before
                # the M018 community baselines were added did, the GER vs FRA widths 21-30 rows did not
                assert c["all_baselines_fought"] == (set(c["duels"]) == set(result["duels"]))
                if not c["all_baselines_fought"]:
                    assert not bounds_report["passing_template_confirmed"][segment_name][bid]
                assert c["passes_all_fought"] == all(d["verdict"] == "PASS" for d in c["duels"].values())
    # a measurement only: no verdict, result or gate is changed by it
    assert ma.flagship_not_ready()


def test_a_recorded_bounds_confirmation_reproduces_on_the_pinned_files(bounds_report):
    bid, row = next((bid, s["confirmed"][0]) for bid, b in bounds_report["benchmarks"].items()
                    for s in b["segments"].values() if s["confirmed"])
    with open_pinned(None) as zf:
        got = bounds.Context(zf, bid).confirm({"line": row["line"], "support": row["support"]})
    assert got["divisions_fielded"] == row["divisions_fielded"]
    assert got["equipment_ic"] == pytest.approx(row["equipment_ic"])
    for name, duel in row["duels"].items():
        assert got["duels"][name]["verdict"] == duel["verdict"]
        assert got["duels"][name]["mean_exchange"] == pytest.approx(duel["mean_exchange"])


# M008j sharding: the shards partition the unsharded template list exactly, and the merge reports a segment screened
# only when every shard is complete, with the unsharded confirmation rule applied over all shards.
def test_shards_partition_the_unsharded_template_list_exactly():
    rows = bounds.segment_templates("width_21_to_30", BOUND_WIDTHS, BOUND_SUPPORTS)
    for n in (1, 2, 3, 7):
        parts = [bounds.shard_of(rows, k, n) for k in range(1, n + 1)]
        assert sum(len(p) for p in parts) == len(rows)
        keys = [feas.template_key(t) for p in parts for t in p]
        assert sorted(keys) == sorted(feas.template_key(t) for t in rows) and len(set(keys)) == len(keys)
        assert parts[0][:2] == rows[0:2 * n:n][:2]
    with pytest.raises(ValueError):
        bounds.shard_of(rows, 3, 2)
    assert bounds.parse_shard("2/5") == (2, 5)


def _shard_rec(k, n, rows, complete=True, total=10):
    conf = [{"line": {"infantry": 1}, "support": [key], "passes_all_fought": False, "screen_rank": [m, e, ic, key]}
            for m, e, ic, key in rows]
    return {"counts": {"enumerated": total, "shard_enumerated": total // n, "accepted": 3, "screen_pass": len(rows)},
            "confirmed": conf, "shard": {"k": k, "n": n}, "shard_complete": complete}


def test_merge_requires_every_shard_and_recomputes_the_unsharded_confirmation_set(monkeypatch):
    monkeypatch.setattr(bounds, "failing_benchmarks", lambda: [])
    bid = next(iter(bounds.ma.SCENARIOS))
    entry = lambda *recs: {"benchmarks": {bid: {"segments": {"width_21_to_30": r}} for r in recs[:1]}}
    one = _shard_rec(1, 2, [(0.0, 0.55, 900, "c"), (0.0, 0.51, 600, "b")])
    two = _shard_rec(2, 2, [(0.0, 0.52, 500, "d"), (-0.1, 0.9, 1, "e")], total=10)
    partial = bounds.assemble([entry(one)])
    seg = partial["benchmarks"][bid]
    assert "width_21_to_30" not in seg["segments"] and seg["segments_partial"]["width_21_to_30"]["missing"] == [2]
    unfinished = bounds.assemble([entry(one), entry(_shard_rec(2, 2, [], complete=False))])
    assert "width_21_to_30" not in unfinished["benchmarks"][bid]["segments"]
    merged = bounds.assemble([entry(one), entry(two)])["benchmarks"][bid]["segments"]["width_21_to_30"]
    # passers (margin >= 0) win over the near miss; best exchange first, the unsharded rule
    assert [r["support"] for r in merged["confirmed"]] == [["c"], ["d"], ["b"]]
    assert [r["support"] for r in merged["extra_shard_confirmations"]] == [["e"]]
    assert merged["counts"]["enumerated"] == 10 and merged["counts"]["screen_pass"] == 4
    # a partial written by an earlier assemble is completed by a later part
    again = bounds.assemble([partial, entry(two)])["benchmarks"][bid]["segments"]["width_21_to_30"]
    assert again == merged


def test_a_row_that_did_not_fight_every_duel_is_never_counted_as_passing():
    row = {"passes_all_fought": True, "all_baselines_fought": False}
    seg = {"confirmed": [row]}
    assert not bounds.summarise({"b": {"segments": {s: seg for s in bounds.SEGMENTS}}})["width_21_to_30"]["b"]
    row2 = {"passes_all_fought": True, "all_baselines_fought": True}
    assert bounds.summarise({"b": {"segments": {s: {"confirmed": [row2]} for s in bounds.SEGMENTS}}})["width_21_to_30"]["b"]


# M008k: the bounds Context fights every duel of the committed result, including the M018 community baselines, so
# ``failing`` and every confirmation row cover the same duel keys as the result.
def test_bounds_context_fights_every_duel_of_the_committed_result():
    bid = "milestone_a:GER:1939.9.1:FRA"
    with open_pinned(None) as zf:
        ctx = bounds.Context(zf, bid)
    assert set(ctx.baselines) == set(ctx.result["duels"])
    assert "community_inf_15w" in ctx.baselines
    # the community baseline the recommendation loses to is in the failing set the screen uses
    assert "community_inf_15w" in ctx.failing
    assert set(ctx.failing) == {n for n, d in ctx.result["duels"].items() if d["verdict"] != "PASS"}


def test_a_segment_screened_against_an_older_failing_set_is_reported_stale():
    bid = "milestone_a:GER:1939.9.1:FRA"
    now = bounds.current_failing(bid)
    assert "community_inf_15w" in now
    old = {"benchmarks": {bid: {"failing_baselines": ["historical_start_template"], "segments": {
        "width_10_to_19": {"counts": {}, "confirmed": []}}}}}
    new = {"benchmarks": {bid: {"failing_baselines": now, "segments": {
        "width_21_to_30": {"counts": {}, "confirmed": []}}}}}
    rep = bounds.assemble([old, new])
    assert rep["stale_against_committed_duels"] == [f"{bid}:width_10_to_19"]
    assert rep["benchmarks"][bid]["failing_baselines"] == now
