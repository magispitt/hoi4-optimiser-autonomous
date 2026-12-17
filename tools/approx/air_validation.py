"""Air model validation: compare air_lab with the external 30-day fighter test (claim R06) (L02e).

PLANNING_APPROXIMATION; never exactness evidence and never calibration. Runs the committed air_lab batch
``air_validation_files/r06_batch.json`` under each assumption alternative of ``r06_claim.json`` (the certified Air
Combat Simulator is used unmodified through ``air_lab``) and puts its 30-day losses beside the published figures.

The claim states no unit and no side order, so two readings are reported:
- ``percent``: the figures are percent of each side's starting planes; compared directly, in both side orders;
- ``planes``: the figures are plane counts at unstated wing sizes; only the larger/smaller loss quotient at each
  ratio can be compared.

Verdict: AGREES if every alternative matches every figure within the tolerance under one reading, PARTIAL if at least
one alternative does, DISAGREES if none does. CLI: python -m tools.approx.air_validation [--format json|text]
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

from tools.approx import air_lab as al
from tools.approx import air_lab_batch as ab
from tools.approx import land_lab_batch as llb
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION

SCHEMA = "air_validation_report/1"
FILES = al.HERE / "air_validation_files"
RATIOS = ("1:1", "3:1", "6:1")
AGREES, PARTIAL, DISAGREES = "AGREES", "PARTIAL", "DISAGREES"


def within(model, published, tolerance):
    return abs(model - published) <= tolerance * published


def compare(losses, published, tolerance):
    """``losses`` -> {ratio: (small side %, large side %, small planes, large planes)}; returns both readings."""
    percent = {}
    for order in ("first_is_small_side", "first_is_large_side"):
        cells = {}
        for ratio, (first, second) in published.items():
            pub = (first, second) if order == "first_is_small_side" else (second, first)
            model = losses[ratio][:2]
            cells[ratio] = {"published": list(pub), "model": list(model),
                            "model_over_published": [m / p for m, p in zip(model, pub)],
                            "within": all(within(m, p, tolerance) for m, p in zip(model, pub))}
        percent[order] = {"ratios": cells, "within": all(c["within"] for c in cells.values())}
    planes = {}
    for ratio, pub in published.items():
        _, _, small, large = losses[ratio]
        model_q, pub_q = max(small, large) / min(small, large), max(pub) / min(pub)
        planes[ratio] = {"published_quotient": pub_q, "model_quotient": model_q,
                         "model_over_published": model_q / pub_q, "within": within(model_q, pub_q, tolerance)}
    return {"percent": percent, "planes": {"ratios": planes, "within": all(c["within"] for c in planes.values())}}


def verdict(alternatives):
    """Judged reading by reading: an alternative matches when one reading fits all three ratios."""
    matched = [a["comparison"]["planes"]["within"] or any(o["within"] for o in a["comparison"]["percent"].values())
               for a in alternatives]
    return AGREES if all(matched) else PARTIAL if any(matched) else DISAGREES


def build_report(zf, claim_path=FILES / "r06_claim.json"):
    claim = json.loads(Path(claim_path).read_text(encoding="utf-8"))
    batch, base_dir = ab.load_batch(str(Path(claim_path).parent / claim["batch"]))
    published = claim["published"]
    out = []
    for alt in claim["alternatives"]:
        varied = copy.deepcopy(batch)
        for key, value in alt["set"].items():
            llb.set_path(varied["base"], key, value)
        rep = ab.build_batch_report(varied, base_dir, zf=zf)
        if rep["failed_rows"] or len(rep["rows"]) != len(RATIOS):
            raise al.AirLabError(f"alternative {alt['name']!r}: batch rows failed or do not match {RATIOS}")
        losses = {}
        for ratio, r in zip(RATIOS, rep["rows"]):
            if r["enemy_planes"] != int(ratio.split(":")[0]) * r["mine_planes"]:
                raise al.AirLabError(f"batch row does not have the plane ratio {ratio}")
            losses[ratio] = (100.0 * r["mine_losses"] / r["mine_planes"], 100.0 * r["enemy_losses"] / r["enemy_planes"],
                             r["mine_losses"], r["enemy_losses"])
        out.append({"name": alt["name"], "set": alt["set"], "losses": losses,
                    "comparison": compare(losses, published, claim["relative_tolerance"])})
    return {"schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
            "claim_id": claim["claim_id"], "claim_classification": "observed_gameplay (external, not reproduced)",
            "published": published, "published_note": claim["published_note"],
            "relative_tolerance": claim["relative_tolerance"], "assumptions": batch["description"],
            "alternatives": out, "verdict": verdict(out)}


def render_text(rep):
    L = [f"{rep['classification']} model validation of air_lab against claim {rep['claim_id']} "
         f"({rep['claim_classification']}; not exactness evidence)", f"  {rep['assumptions']}",
         f"  {rep['published_note']}", f"  tolerance: {rep['relative_tolerance']:.0%} of each published value"]
    for a in rep["alternatives"]:
        L.append(f"  alternative: {a['name']}")
        for ratio in RATIOS:
            small, large, ns, nl = a["losses"][ratio]
            q = a["comparison"]["planes"]["ratios"][ratio]
            pub = rep["published"][ratio]
            L.append(f"    {ratio}: published {pub[0]} vs {pub[1]}; model percent small {small:.1f} / large "
                     f"{large:.1f} (planes {ns:.1f} / {nl:.1f}); loss quotient model {q['model_quotient']:.2f} "
                     f"published {q['published_quotient']:.2f}")
        fits = [o for o, v in a["comparison"]["percent"].items() if v["within"]]
        L.append(f"    percent reading fits: {', '.join(fits) or 'neither side order'}; planes reading fits: "
                 f"{'yes' if a['comparison']['planes']['within'] else 'no'}")
    L.append(f"  VERDICT: {rep['verdict']}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compare air_lab with the external 30-day fighter test (claim R06)")
    ap.add_argument("--format", choices=("json", "text"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        with open_pinned(a.zip) as zf:
            rep = build_report(zf)
    except (*ab.ROW_ERRORS, OSError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "result": "UNRESOLVED",
                          "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
