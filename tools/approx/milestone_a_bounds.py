"""M008f: do the bounds the M008d/M008e measurements did not screen hide a passing infantry template?
(PLANNING_APPROXIMATION; never exactness evidence).

Same screen-and-confirm method as ``milestone_a_feasibility`` (M008d), on the CURRENT committed benchmark records, over
three declared segments for each benchmark that still has a failing duel:

  * ``support_3_to_5``: every line composition at combat width 20 with three to five support companies;
  * ``width_10_to_19`` and ``width_21_to_30``: every line composition at the integer widths of that range, with at most
    one support company.

The screen is the deterministic expected-value engine against the failing baselines, with fielded divisions
APPROXIMATED by equal total equipment IC.  Every screen passer of a segment (at most ``CONFIRM_CAP``, best screen
exchange first), or the ``CONFIRM_NEAR`` nearest misses when none passes, is then confirmed: recorded production search,
every baseline, held-out seeds, runs and terrains.  The screen is a heuristic: a template it rejects was not fought
stochastically.  Another width with two or more supports, widths outside 10-30 and line units outside the advisor's
infantry pool stay unscreened.  No advisor bound, verdict, result file or gate changes.

Sharding (M008j): ``--shard K/N`` (1 <= K <= N) screens exactly the templates whose index in the unsharded
``segment_templates`` list is congruent to K-1 modulo N, and confirms that shard's own best (the same cap / nearest-miss
rule applied to the shard).  ``--merge`` reports a sharded segment as screened only when every shard 1..N is present and
complete; the merged confirmation set is then recomputed over all shards' confirmed rows with the unsharded rule, so it
equals the set an unsharded run would confirm (shard-only extra confirmations are kept, labelled, and cannot hide a pass).
A segment with missing shards stays NOT_RUN.

CLI:  python -m tools.approx.milestone_a_bounds --benchmark ID [--segment NAME ...] [--shard K/N] --out PART.json
      python -m tools.approx.milestone_a_bounds --merge PART.json [PART.json ...]
"""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path

from tools.approx import milestone_a as ma
from tools.approx import milestone_a_feasibility as feas

HERE = Path(__file__).resolve().parent
OUT = HERE / "milestone_a_bounds.json"
SCHEMA = "milestone_a_bounds/1"
WIDTH = 20
WINDOWS = {"width_10_to_19": (10, 19), "width_21_to_30": (21, 30)}
SUPPORT_RANGE = (3, 5)
CONFIRM_CAP = 8
CONFIRM_NEAR = 3
SEGMENTS = ("support_3_to_5", "width_10_to_19", "width_21_to_30")
UNSCREENED = ["combat width other than 20 together with two or more support companies",
              "combat width below 10 or above 30, and non-integer widths",
              "line units outside the advisor's infantry pool",
              "templates the expected-value screen rejected, other than the recorded nearest misses, were never fought"]


def failing_benchmarks():
    """Benchmarks whose current committed record has a duel that did not pass."""
    return [b for b in ma.SCENARIOS if any(d["verdict"] != "PASS" for d in feas._result(b)["duels"].values())]


def current_failing(benchmark_id):
    """M008k: the duels of the committed result that did not pass (every duel is fought, community baselines included)."""
    return sorted(n for n, d in feas._result(benchmark_id)["duels"].items() if d["verdict"] != "PASS")


def segment_templates(segment, widths, supports):
    """Every count template of a declared segment."""
    if segment == "support_3_to_5":
        sets = [list(c) for k in range(SUPPORT_RANGE[0], SUPPORT_RANGE[1] + 1)
                for c in itertools.combinations(sorted(supports), k)]
        return [{"line": line, "support": s} for line in feas.line_compositions(widths, WIDTH) for s in sets]
    low, high = WINDOWS[segment]
    sets = [[]] + [[s] for s in sorted(supports)]
    return [{"line": line, "support": s} for w in range(low, high + 1)
            for line in feas.line_compositions(widths, w) for s in sets]


def shard_of(templates, k, n):
    """Shard ``k`` of ``n`` (1-based): the templates whose index is congruent to ``k - 1`` modulo ``n``.  The ``n``
    shards partition the list exactly."""
    if not (1 <= k <= n):
        raise ValueError(f"shard {k}/{n} out of range")
    return templates[k - 1::n]


def parse_shard(text):
    k, _, n = text.partition("/")
    return int(k), int(n)


def to_confirm(rows, cap=CONFIRM_CAP, near=CONFIRM_NEAR):
    """``rows`` are ``(margin, exchange, ic, key, ...)``.  Screen passers (margin >= 0), best exchange first and at
    most ``cap``; the ``near`` best margins when none passes.  The exchange breaks the tie at margin 0 that every
    passer has when neither side ever wins in the expected-value engine."""
    ranked = sorted(rows, key=lambda r: (-r[0], -r[1], r[2], r[3]))
    passers = [r for r in ranked if r[0] >= 0]
    return passers[:cap] if passers else ranked[:near]


def summarise(benchmarks):
    """Per segment: which probed benchmarks have a confirmed template that passes every duel of the committed result.
    A row that did not fight every one of those duels (M008j: the community baselines of M018 are not in a plan's
    ``baselines``) never counts, however many of the duels it fought it passes."""
    return {seg: {bid: any(c["passes_all_fought"] and c["all_baselines_fought"] for c in b["segments"][seg]["confirmed"])
                  for bid, b in benchmarks.items() if seg in b["segments"]} for seg in SEGMENTS}


def _shard_records(parts):
    """``({(benchmark, segment): {k: record}}, plain)``: every shard record found in ``parts`` (as written by a shard
    run, or kept as partial by an earlier assemble), and the benchmark entries with the shard records removed."""
    shards, plain = {}, {}
    for p in parts:
        for bid, b in p["benchmarks"].items():
            have = plain.setdefault(bid, {"segments": {}})
            # M008k: a later part's setup (failing set, seeds) replaces an earlier one; every segment records the failing
            # set it was screened against, so a segment screened before the community baselines were fought is never
            # presented as screened against them
            have.update({k: v for k, v in b.items() if k not in ("segments", "segments_partial")})
            for seg, rec in b["segments"].items():
                rec = {**rec, "screened_against": rec.get("screened_against", b.get("failing_baselines"))}
                if "shard" in rec:
                    shards.setdefault((bid, seg), {})[rec["shard"]["k"]] = rec
                else:
                    have["segments"][seg] = rec
            for seg, part in b.get("segments_partial", {}).items():
                for k, rec in part["shards"].items():
                    shards.setdefault((bid, seg), {})[int(k)] = rec
    return shards, plain


def merge_shards(recs):
    """Combine the shard records of one segment: ``(merged, None)`` when every shard is present and complete, else
    ``(None, partial)``.  The merged confirmation set is ``to_confirm`` over all shards' confirmed rows."""
    n = next(iter(recs.values()))["shard"]["n"]
    if any(r["shard"]["n"] != n for r in recs.values()):
        raise ValueError("shards of one segment disagree on N")
    missing = [k for k in range(1, n + 1) if k not in recs or not recs[k].get("shard_complete")]
    if missing:
        return None, {"n": n, "missing": missing, "shards": {str(k): recs[k] for k in sorted(recs)}}
    total = recs[1]["counts"]["enumerated"]
    if sum(r["counts"]["shard_enumerated"] for r in recs.values()) != total or any(
            r["counts"]["enumerated"] != total for r in recs.values()):
        raise ValueError("shard sizes do not partition the segment")
    rows = [(*r["screen_rank"][:3], r["screen_rank"][3], r) for rec in recs.values() for r in rec["confirmed"]]
    chosen = {id(r[4]) for r in to_confirm(rows)}
    confirmed = [r[4] for r in sorted(rows, key=lambda r: (-r[0], -r[1], r[2], str(r[3]))) if id(r[4]) in chosen]
    extra = [r[4] for r in rows if id(r[4]) not in chosen]
    counts = {"enumerated": total, "accepted": sum(r["counts"]["accepted"] for r in recs.values()),
              "screen_pass": sum(r["counts"]["screen_pass"] for r in recs.values()), "to_confirm": len(confirmed)}
    return {"counts": counts, "confirmed": confirmed, "shards_merged": n,
            "screened_against": recs[min(recs)].get("screened_against"),
            "extra_shard_confirmations": extra,
            "extra_shard_confirmation_passes_all_fought": any(r["passes_all_fought"] for r in extra)}, None


def assemble(parts):
    shards, benchmarks = _shard_records(parts)
    for (bid, seg), recs in sorted(shards.items()):
        merged, partial = merge_shards(recs)
        if merged:
            benchmarks[bid]["segments"][seg] = merged
        else:
            benchmarks[bid].setdefault("segments_partial", {})[seg] = partial
    ordered = {b: benchmarks[b] for b in ma.SCENARIOS if b in benchmarks}
    covered = dict(ordered)  # a benchmark with an identical duel setup is covered by the one probed
    for b in ordered.values():
        covered.update({other: b for other in b.get("duel_setup_shared_with", ())})
    return {"schema": SCHEMA, "classification": "PLANNING_APPROXIMATION", "exactness_evidence": False,
            "benchmarks": ordered,
            "not_run": [f"{b}:{s}" for b in failing_benchmarks() for s in SEGMENTS
                        if s not in covered.get(b, {}).get("segments", {})],
            "stale_against_committed_duels": [
                f"{b}:{s}" for b, e in ordered.items() for s, rec in e["segments"].items()
                if sorted(rec.get("screened_against") or []) != current_failing(b)],
            "unscreened": UNSCREENED, "passing_template_confirmed": summarise(ordered)}


class Context:
    """One benchmark's recorded setup: engine, technologies, unit widths and baselines."""

    def __init__(self, zf, benchmark_id):
        from tools.approx import division_combat as dc
        from tools.approx import division_designs as dd
        from tools.approx import division_matchup as dm
        from tools.approx import land_force_design as lfd
        from tools.approx.division_eval import evaluate, load_template_arg
        self.zf = zf
        result = self.result = feas._result(benchmark_id)
        plan = self.plan = result["plan"]
        adv, dlcs = plan["advisor"], list(plan["declared_dlcs"])
        self.sim, self.adapter, _ = dm._combat()
        self.land = dd._land()
        rep = lfd.build_report(zf, plan["tag"], plan["war_date"], tank_roles=["light"],
                               tank_objective="breakthrough_per_ic", tank_limit=5, division_roles=["infantry"],
                               division_objective="soft_attack_per_ic", dlcs=dlcs, division_limit=20,
                               assume=list(plan["assume"]), start_dlcs=dlcs)
        self.techs = list(rep["technologies"]["assumed"]["value"])
        self.enabled = tuple(rep["enabled_dlcs"]["value"])
        sec = dd.combat_pool(self.techs, WIDTH, "infantry", None, None, self.enabled, adv["division_limit"], 0.0,
                             adv["max_support"], "date", self.land)
        self.widths = {}
        for unit in sorted(sec["line_candidates"]["value"]):
            one = evaluate({"line": {unit: 1}, "support": []}, self.techs, self.enabled, "date", self.land, raw=True)
            self.widths[unit] = one["stats"]["value"]["combat_width"]
        self.supports = sorted(sec["support_candidates"]["value"])
        self.baselines = {}
        for name, b in plan["baselines"].items():
            if name not in result["duels"]:
                continue
            if b["kind"] == "bundled_template":
                tpl = load_template_arg(b["template"])
            elif b["kind"] == "start_oob_template":
                tpl = ma.historical_template(zf, plan)
            else:
                continue  # the previous recommendation is added below
            got = self.accept(tpl)
            if got is not None:
                self.baselines[name] = (got, result["forces"][name]["divisions_fielded"])
        # M008k: the M018 community baselines are fought by milestone_a (not in a plan's ``baselines``); build them the
        # same way so ``failing`` and every confirmation cover every duel of the committed result.
        _, community = ma.community_baselines()
        for name, tpl in sorted(community.items()):
            if name not in result["duels"]:
                continue
            got = self.accept(tpl)
            if got is not None:
                self.baselines[name] = (got, result["forces"][name]["divisions_fielded"])
        prev = result["forces"].get("previous_soft_attack")
        if prev and "previous_soft_attack" in result["duels"]:
            got = feas._previous(zf, plan, self.techs, self.enabled, prev["template_id"], self.accept)
            if got is not None:
                self.baselines["previous_soft_attack"] = (got, prev["divisions_fielded"])
        self.failing = sorted(n for n, d in result["duels"].items() if d["verdict"] != "PASS" and n in self.baselines)

    def accept(self, template):
        from tools.approx import division_combat as dc
        return dc.accept(template, self.techs, self.enabled, "date", self.land, self.sim, self.adapter)

    def screen(self, got):
        """``(margin, lowest mean exchange, proxy divisions)`` of an accepted template against the failing baselines."""
        from tools.approx import division_combat as dc
        from tools.approx import division_matchup as dm
        rec = self.result["forces"]["recommended"]
        n = feas.proxy_divisions(rec["divisions_fielded"], rec["equipment_ic"], got[0]["stats"]["value"][dc.IC_STAT])
        metrics = []
        for name in self.failing:
            other, n_other = self.baselines[name]
            cells = []
            for terrain in self.plan["combat"]["terrains"]:
                for attacker in dm.SIDES:
                    _, _, view, _ = dm.matchup(self.sim, self.adapter, got[0], other[0], terrain, attacker, n, n_other,
                                               engine="expected", runs=1, seed=self.result["seeds"][0])
                    s = view["expected"]
                    m = s["my_manpower_lost"] / (n * got[1].manpower)
                    e = s["enemy_manpower_lost"] / (n_other * other[1].manpower)
                    cells.append((float(s["my_win"]), float(s["enemy_win"]), e / (e + m) if e + m > 0 else 0.5))
            metrics.append({"mean_win_rate": sum(c[0] for c in cells) / len(cells),
                            "opponent_win_rate": sum(c[1] for c in cells) / len(cells),
                            "mean_exchange": sum(c[2] for c in cells) / len(cells)})
        return feas.screen_margin(metrics), min(m["mean_exchange"] for m in metrics), n

    def confirm(self, template):
        """Recorded production search, then every baseline on the held-out seeds, runs and terrains."""
        from tools.approx import division_combat as dc
        got = self.accept(template)
        fielded = ma.plan_force(self.zf, self.plan, "recommended", got[0]["template"])["divisions_fielded"]
        duels = {}
        for name, (other, n_other) in sorted(self.baselines.items()):
            per_seed = {s: ma.summarise_cells(ma.fight_forces(
                self.sim, self.adapter, got, fielded, other, n_other, self.plan["combat"]["terrains"],
                self.result["runs"], s)) for s in self.result["seeds"]}
            judged = ma.judge_duel(per_seed)
            duels[name] = {k: judged[k] for k in ("verdict", "mean_exchange", "mean_win_rate", "failures")}
        return {"line": template["line"], "support": template["support"],
                "equipment_ic": got[0]["stats"]["value"][dc.IC_STAT], "divisions_fielded": fielded, "duels": duels,
                "all_baselines_fought": set(duels) == set(self.result["duels"]),
                "passes_all_fought": all(d["verdict"] == "PASS" for d in duels.values())}


def probe_segment(ctx, segment, log=print, save=lambda done: None, shard=None):
    templates = segment_templates(segment, ctx.widths, ctx.supports)
    total = len(templates)
    mark = {}
    if shard:
        templates = shard_of(templates, *shard)
        mark = {"shard": {"k": shard[0], "n": shard[1]}, "shard_complete": False}
    log(f"{segment}: screening {len(templates)} of {total} templates against {ctx.failing} ...")
    counts = {"enumerated": total, "accepted": 0, "screen_pass": 0}
    if shard:
        counts["shard_enumerated"] = len(templates)
    rows = []
    for i, tpl in enumerate(templates):
        got = ctx.accept(tpl)
        if got is not None:
            from tools.approx import division_combat as dc
            counts["accepted"] += 1
            margin, exchange, n = ctx.screen(got)
            counts["screen_pass"] += margin >= 0
            rows.append((margin, exchange, got[0]["stats"]["value"][dc.IC_STAT], feas.template_key(tpl), tpl, n))
            if len(rows) > 1000:  # only the best can be confirmed
                rows = sorted(rows, key=lambda r: (-r[0], -r[1], r[2], r[3]))[:CONFIRM_CAP]
        if i % 2000 == 1999:
            log(f"{segment}: {i + 1} screened, {counts['screen_pass']} pass")
    confirmed = []
    chosen = to_confirm(rows)
    counts["to_confirm"] = len(chosen)
    for margin, exchange, _, _, tpl, n in chosen:
        row = {**ctx.confirm(tpl), "screen_margin": round(margin, 4), "screen_exchange": round(exchange, 4),
               "proxy_divisions": n}
        if shard:  # the unrounded ranking key, so the merge can apply the unsharded rule over all shards
            row["screen_rank"] = [margin, exchange, row["equipment_ic"], feas.template_key(tpl)]
        confirmed.append(row)
        log(f"{segment}: confirm {tpl['line']} {tpl['support']}: "
            + str({k: d["verdict"] for k, d in row["duels"].items()}))
        save({"counts": counts, "confirmed": confirmed, **mark})
    return {"counts": counts, "confirmed": confirmed, **({**mark, "shard_complete": True} if shard else {})}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Milestone A unscreened bounds (PLANNING_APPROXIMATION)")
    ap.add_argument("--benchmark", choices=list(ma.SCENARIOS))
    ap.add_argument("--segment", nargs="+", choices=SEGMENTS, default=list(SEGMENTS))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--merge", nargs="+")
    ap.add_argument("--shard", type=parse_shard, help="K/N: screen only shard K (1-based) of N; needs --out")
    a = ap.parse_args(argv)
    if a.shard and a.out == str(OUT):
        ap.error("--shard needs an explicit --out part file (the committed result is only written by --merge)")
    if a.merge:
        rep = assemble([json.loads(Path(p).read_text(encoding="utf-8")) for p in a.merge])
        _write(a.out, rep)
        print(json.dumps(rep["passing_template_confirmed"], indent=1))
        return 0
    from tools.approx.clausewitz import open_pinned
    with open_pinned(None) as zf:
        ctx = Context(zf, a.benchmark)
        entry = {"failing_baselines": ctx.failing, "line_widths": ctx.widths, "support_units": ctx.supports,
                 "seeds": ctx.result["seeds"], "runs": ctx.result["runs"],
                 "terrains": ctx.plan["combat"]["terrains"], "duel_setup_shared_with": sorted(
                     b for b in ma.SCENARIOS
                     if b != a.benchmark and feas.duel_setup(feas._result(b)) == feas.duel_setup(ctx.result)),
                 "segments": {}}
        for segment in a.segment:
            def save(done):
                entry["segments"][segment] = done
                _write(a.out, assemble([{"benchmarks": {a.benchmark: entry}}]))

            save(probe_segment(ctx, segment, log=lambda m: print(m, flush=True), save=save, shard=a.shard))
    return 0


def _write(path, rep):
    Path(path).write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
