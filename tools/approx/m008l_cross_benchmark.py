"""M008l: is a narrower-division template that passes every duel on GER vs FRA a general fix or a GER vs FRA special case?
(PLANNING_APPROXIMATION; never exactness evidence).

Every confirmed GER vs FRA width 10-19 template of ``milestone_a_bounds.json`` that passes every duel it fought is fought, with
the same ``Context.confirm`` the bounds screen uses (recorded production search, every baseline, held-out seeds, runs and
terrains), as the recommendation of each OTHER benchmark.  The result is compared duel by duel with that benchmark's committed
verdicts: a duel that was FAIL and is PASS is helped, a PASS that becomes FAIL is hurt.  A template the benchmark's technology
cannot field (``accept`` returns None) is recorded UNAVAILABLE, never as a failure.  No advisor default, verdict or gate changes.

CLI:  python -m tools.approx.m008l_cross_benchmark [--out PATH]
"""
import argparse
import json
from pathlib import Path

from tools.approx import milestone_a as ma
from tools.approx import milestone_a_bounds as mb

OUT = Path(__file__).with_name("m008l_cross_benchmark.json")
SOURCE = "milestone_a:GER:1939.9.1:FRA"
SEGMENT = "width_10_to_19"


def source_templates(bounds=None):
    """Confirmed source-benchmark templates that passed every duel they fought, as ``{line, support}`` dicts."""
    bounds = bounds or json.loads(mb.OUT.read_text(encoding="utf-8"))
    seg = bounds["benchmarks"][SOURCE]["segments"][SEGMENT]
    return [{"line": r["line"], "support": r["support"]} for r in seg["confirmed"]
            if r["passes_all_fought"] and r["all_baselines_fought"]]


def compare(committed, duels):
    """Duel-by-duel change of ``duels`` (a ``Context.confirm`` result) against the committed verdicts."""
    helped, hurt, same = [], [], []
    for name, now in sorted(duels.items()):
        before = committed[name]["verdict"]
        (helped if before != "PASS" and now["verdict"] == "PASS" else
         hurt if before == "PASS" and now["verdict"] != "PASS" else same).append(name)
    return {"helped": helped, "hurt": hurt, "unchanged": same}


def measure(templates, benchmarks, zf):
    out = {}
    for bid in benchmarks:
        ctx = mb.Context(zf, bid)
        committed = ctx.result["duels"]
        rows = []
        for tpl in templates:
            if ctx.accept(tpl) is None:
                rows.append({"line": tpl["line"], "support": tpl["support"], "status": "UNAVAILABLE"})
                continue
            row = ctx.confirm(tpl)
            rows.append({"line": tpl["line"], "support": tpl["support"], "status": "FOUGHT",
                         "duels": {k: v["verdict"] for k, v in row["duels"].items()},
                         "all_baselines_fought": row["all_baselines_fought"],
                         "change_vs_committed": compare(committed, row["duels"])})
            print(bid, tpl["line"], tpl["support"], rows[-1]["change_vs_committed"], flush=True)
        out[bid] = {"committed_verdicts": {k: v["verdict"] for k, v in sorted(committed.items())}, "templates": rows,
                    "any_template_hurts": any(r.get("change_vs_committed", {}).get("hurt") for r in rows),
                    "any_template_passes_every_duel": any(
                        r["status"] == "FOUGHT" and all(v == "PASS" for v in r["duels"].values()) for r in rows)}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="M008l cross-benchmark measurement (PLANNING_APPROXIMATION)")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    from tools.approx.clausewitz import open_pinned
    templates = source_templates()
    others = [b for b in ma.SCENARIOS if b != SOURCE]
    with open_pinned(None) as zf:
        res = measure(templates, others, zf)
    rep = {"classification": "PLANNING_APPROXIMATION", "exactness_evidence": False, "source_benchmark": SOURCE, "source_segment": SEGMENT,
           "source_templates": templates, "benchmarks": res,
           "general_fix": all(r["any_template_passes_every_duel"] for r in res.values()),
           "any_hurts": any(r["any_template_hurts"] for r in res.values())}
    Path(a.out).write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
