"""M008i: does an alternative ranking score separate the infantry picks M008h could not separate?
(PLANNING_APPROXIMATION; never exactness evidence).

M008h found the pick NOT_SEPARATED (lead inside seed noise, or the second seed picks another template) on benchmarks
where the default ``mean`` score is used.  This re-runs the SAME candidates, opponents, bounds and seeds under each
other declared ranking score (``worst-cell``, ``rival``; ``division_combat.SCORINGS``) with M008h's declared rule
(``m008h_opponent_measurement.classify``), unchanged and fixed before any result was read.  Adoption rule, also fixed
in advance: a score is only a candidate for adoption when it turns a NOT_SEPARATED benchmark into DISCRIMINATES and
leaves the DISCRIMINATES benchmarks DISCRIMINATES; adoption itself additionally needs every duel re-run on all four
benchmarks with no passing duel starting to fail (``milestone_a``), which this module does NOT do.  No advisor default,
verdict file or gate is changed by this module.

CLI:  python -m tools.approx.m008i_scoring_separation --benchmark ID [ID ...] --scoring worst-cell rival --out F.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from tools.approx import division_combat as dc
from tools.approx import m008h_opponent_measurement as m8h
from tools.approx import milestone_a as ma

HERE = Path(__file__).resolve().parent
OUT = HERE / "m008i_scoring_separation.json"
SCHEMA = "m008i_scoring_separation/1"
ALTERNATIVES = tuple(s for s in dc.SCORINGS if s != dc.DEFAULT_SCORING)


def adoption_candidate(default_verdicts, alternative_verdicts):
    """``default_verdicts``/``alternative_verdicts``: ``{benchmark: verdict}`` under ``mean`` and under one alternative.
    A candidate only if it separates at least one default NOT_SEPARATED benchmark and loses no separated one."""
    gained = [b for b, v in default_verdicts.items() if v == "NOT_SEPARATED" and alternative_verdicts.get(b) == "DISCRIMINATES"]
    lost = [b for b, v in default_verdicts.items() if v == "DISCRIMINATES" and alternative_verdicts.get(b) != "DISCRIMINATES"]
    return {"candidate": bool(gained) and not lost, "gained": sorted(gained), "lost": sorted(lost)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="M008i ranking-score separation (PLANNING_APPROXIMATION)")
    ap.add_argument("--benchmark", nargs="+", choices=list(ma.SCENARIOS), required=True)
    ap.add_argument("--scoring", nargs="+", choices=list(ALTERNATIVES), default=list(ALTERNATIVES))
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    from tools.approx.clausewitz import open_pinned
    done = {}
    with open_pinned(None) as zf:
        for bid in a.benchmark:
            for sc in a.scoring:
                e = m8h.measure(zf, bid, log=lambda msg: print(msg, flush=True), scoring=sc)
                done.setdefault(bid, {})[sc] = e
                print(bid, sc, e["result"]["verdict"], "pick", e["result"]["pick"], flush=True)
                Path(a.out).write_text(json.dumps({"schema": SCHEMA, "classification": "PLANNING_APPROXIMATION",
                                                   "exactness_evidence": False, "benchmarks": done},
                                                  indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
