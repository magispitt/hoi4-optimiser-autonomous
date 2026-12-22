"""Industry model validation: compare industry_lab with the external German build-order outcome (claims I06/I07) (L05c).

PLANNING_APPROXIMATION; never exactness evidence and never calibration. Runs the committed policy file
``industry_validation_files/i06_policy.json`` through ``industry_lab`` (unmodified) at the war date and one month
earlier, and puts the civilian and military factory counts and the rifle output per day at the war date beside the
values published in claim I07, at the low / central / high parameter levels.

Rifles per day = (infantry_equipment_1 units produced by the war date - by ``rate_window_start``) / ``rate_days``: a
difference of two industry_lab runs, not a new production formula. The claim is observed_gameplay: a disagreement is a
recorded discrepancy, never fitted away.

Per quantity: ``within_bracket`` (the published value lies between the low and high levels), ``central_within_tolerance``
(the central level is within the relative tolerance of it) and the central ratio. Verdict: AGREES if every published value
of the guide run is within its bracket and the central level is within tolerance for all three; PARTIAL if at least one
quantity is within its bracket; DISAGREES if none is.
CLI: python -m tools.approx.industry_validation [--format json|text]
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

from tools.approx import industry_lab as il
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION

SCHEMA = "industry_validation_report/1"
FILES = Path(__file__).resolve().parent / "industry_validation_files"
QUANTITIES = ("civilian_factories", "military_factories", "rifles_per_day")
LEVELS = ("low", "central", "high")
AGREES, PARTIAL, DISAGREES = "AGREES", "PARTIAL", "DISAGREES"


def _policy(rep, name):
    return next(p for p in rep["policies"] if p["name"] == name)


def _levels(spread):
    return {lv: spread[lv] for lv in LEVELS}


def measured(zf, scenario, claim, name):
    """Factory counts and rifles per day of policy ``name`` at the war date, per level."""
    late = il.build_report(zf, scenario)
    early_scenario = copy.deepcopy(scenario)
    early_scenario["war_date"] = claim["rate_window_start"]
    early = il.build_report(zf, early_scenario)
    now, before = _policy(late, name)["at_war_date"]["value"], _policy(early, name)["at_war_date"]["value"]
    rifle = claim["rifle_equipment"]
    rifles = {lv: (now["equipment_units"][rifle][lv] - before["equipment_units"][rifle][lv]) / claim["rate_days"]
              for lv in LEVELS}
    return {"civilian_factories": _levels(now["civilian_factories"]),
            "military_factories": _levels(now["military_factories"]), "rifles_per_day": rifles}


def compare(model, published, tolerance):
    out = {}
    for q in QUANTITIES:
        m, p = model[q], published[q]
        out[q] = {"published": p, "model": {lv: round(m[lv], 3) for lv in LEVELS},
                  "central_over_published": round(m["central"] / p, 4),
                  "within_bracket": min(m["low"], m["high"]) <= p <= max(m["low"], m["high"]),
                  "central_within_tolerance": abs(m["central"] - p) <= tolerance * p}
    return out


def verdict(comparison):
    if all(c["within_bracket"] and c["central_within_tolerance"] for c in comparison.values()):
        return AGREES
    return PARTIAL if any(c["within_bracket"] for c in comparison.values()) else DISAGREES


def build_report(zf, claim_path=FILES / "i07_claim.json"):
    claim = json.loads(Path(claim_path).read_text(encoding="utf-8"))
    scenario = json.loads((Path(claim_path).parent / claim["scenario"]).read_text(encoding="utf-8"))
    il.validate_scenario(scenario)
    runs = {}
    for key, name in (("guide", claim["policy_following_the_guide"]), ("without_guide", claim["policy_without_the_guide"])):
        published = claim["published"] if key == "guide" else claim["published_without_guide"]
        model = measured(zf, scenario, claim, name)
        comparison = compare(model, published, claim["relative_tolerance"])
        runs[key] = {"policy": name, "comparison": comparison, "verdict": verdict(comparison)}
    return {"schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
            "claim_id": claim["claim_id"], "related_claim": claim["related_claim"],
            "claim_classification": claim["claim_classification"], "tag": scenario["tag"],
            "war_date": claim["war_date"], "published_note": claim["published_note"],
            "relative_tolerance": claim["relative_tolerance"], "rifle_equipment": claim["rifle_equipment"],
            "rate_method": f"({claim['rifle_equipment']} units by {claim['war_date']} - by {claim['rate_window_start']}) / "
                           f"{claim['rate_days']} days, from two industry_lab runs",
            "runs": runs, "verdict": runs["guide"]["verdict"],
            "unrepresented": claim["unrepresented"],
            "frozen_evidence_bearing": list(il.UNRESOLVED_ALWAYS[:1]) + [
                "the frozen UK midnight-tick saves contradict construction speed and the production speed, efficiency "
                "cap and growth magnitudes, so factory and rifle counts are sensitivity brackets of a contradicted "
                "forecast; an agreement would not validate them and a disagreement is not by itself a refutation of the claim"]}


def render_text(rep):
    L = [f"{rep['classification']} model validation of industry_lab against claims {rep['related_claim']}/{rep['claim_id']} "
         f"({rep['claim_classification']}; not exactness evidence)", f"  {rep['published_note']}",
         f"  rifles per day: {rep['rate_method']}", f"  tolerance: {rep['relative_tolerance']:.0%} of each published value"]
    for key, run in rep["runs"].items():
        L.append(f"  run: {key} ({run['policy']}) -> {run['verdict']}")
        for q, c in run["comparison"].items():
            m = c["model"]
            L.append(f"    {q}: published {c['published']}; low {m['low']:.1f} / central {m['central']:.1f} / high "
                     f"{m['high']:.1f}; central/published {c['central_over_published']:.2f}; within bracket "
                     f"{'yes' if c['within_bracket'] else 'no'}; central within tolerance "
                     f"{'yes' if c['central_within_tolerance'] else 'no'}")
    L.append("  not represented: " + "; ".join(rep["unrepresented"]))
    L.append("  frozen evidence: " + rep["frozen_evidence_bearing"][1])
    L.append(f"  VERDICT: {rep['verdict']}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compare industry_lab with the external German build-order outcome (I06/I07)")
    ap.add_argument("--format", choices=("json", "text"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        with open_pinned(a.zip) as zf:
            rep = build_report(zf)
    except (il.IndustryLabError, OSError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "result": "UNRESOLVED",
                          "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
