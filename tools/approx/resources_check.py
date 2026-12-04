"""resources against the frozen evidence: domestic resource totals (PLANNING_APPROXIMATION; X093, fix 1/3).

Compares, per resource, the ``resources`` tool's domestic total for the evidence country and date with what the
frozen evidence records, read only. Only a recorded domestic total of the same country is comparable (PASS or
CONTRADICTED with the difference). The accepted ENG pre-turn snapshot records subject resource transfers, which
are a different quantity: each is listed with its path and value and is NOT_COMPARABLE. Nothing is derived from
model outputs elsewhere in the repository and no reference is invented. Never writes to or feeds back into
certified v0.89, exact owners, evidence or audits; never exactness evidence.

CLI:  python -m tools.approx.resources_check [--format text|json]
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx import resources as res
from tools.approx.clausewitz import REPO_ROOT, open_pinned
from tools.approx.country_start import load_states, parse_date

SCHEMA = "resources_check/1"
TAG = "ENG"
SNAPSHOT = "working/v090/preturn_modifier_state/V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
TRANSFER_KEYS = ("factory_country_supporting_state", "subject_resource_transfer")
DOMESTIC = "DOMESTIC_TOTAL"
TRANSFER = "SUBJECT_RESOURCE_TRANSFER"
TOLERANCE = 0.001
RAW_SAVES_NOTE = ("the frozen UK saves are HOI4bin5 and are not decoded by this check (the pinned decoder is not in "
                  "the repository); whatever they hold stays unread here")


def references(snapshot):
    """({resource: reference row}, evidence date) from the accepted snapshot."""
    node = snapshot
    for k in TRANSFER_KEYS:
        node = node.get(k, {})
    values = node.get("value") if node.get("presence") == "PRESENT" else None
    path = f"{SNAPSHOT}#{'.'.join(TRANSFER_KEYS)}.value"
    out = {}
    for r in res.RESOURCES:
        if isinstance(values, dict) and r in values:
            out[r] = {"evidence_path": f"{path}.{r}", "evidence_value": values[r], "evidence_kind": TRANSFER,
                      "save_source_path": node.get("source_path")}
        else:
            out[r] = {"evidence_path": path, "evidence_value": None, "evidence_kind": None}
    y, m, d = snapshot["identity"]["clock"]["raw_label"].split(".")[:3]
    return out, f"{y}.{m}.{d}"


def compare(modelled, reference):
    """Pure: one comparison row for a modelled domestic total and one reference row."""
    row = {**reference, "modelled_domestic_total": modelled}
    value, kind = reference["evidence_value"], reference["evidence_kind"]
    if value is None:
        return {**row, "verdict": "NOT_COMPARABLE", "reason": "the evidence records no value for this resource"}
    if kind != DOMESTIC:
        return {**row, "verdict": "NOT_COMPARABLE",
                "reason": "the evidence value is a subject resource transfer, not the country's domestic total"}
    diff = round(value - modelled, 6)
    return {**row, "difference": diff, "verdict": "PASS" if abs(diff) <= TOLERANCE else "CONTRADICTED",
            "reason": "evidence domestic total minus modelled domestic total"}


def overall(verdicts):
    if "CONTRADICTED" in verdicts:
        return "CONTRADICTED"
    return "PASS" if verdicts and all(v == "PASS" for v in verdicts) else "NOT_COMPARABLE"


def ownership_differences(zf, tag, start, date):
    """States whose unconditional history ownership by ``tag`` differs between ``start`` and ``date``."""
    def owned(d):
        return {s["id"]: s["file"] for s in load_states(zf, parse_date(d))[0] if s["owner"] == tag}
    a, b = owned(start), owned(date)
    return {"gained": [{"state": i, "file": b[i]} for i in sorted(b.keys() - a.keys(), key=str)],
            "lost": [{"state": i, "file": a[i]} for i in sorted(a.keys() - b.keys(), key=str)],
            "status": "APPROXIMATED",
            "note": "unconditional dated history blocks only; scripted, event and war ownership changes between "
                    "the start and the evidence date are UNRESOLVED"}


def build_report(zf, snapshot=None):
    if snapshot is None:
        snapshot = json.loads((REPO_ROOT / SNAPSHOT).read_text(encoding="utf-8"))
    refs, date = references(snapshot)
    tool = res.build_report(zf, TAG, date)
    rows = [{"resource": r, **compare(tool["available"]["value"][r], refs[r])} for r in res.RESOURCES]
    verdict = overall([r["verdict"] for r in rows])
    return {
        "schema": SCHEMA, "classification": res.CLASSIFICATION, "exactness_evidence": False,
        "tag": TAG, "evidence_date": date, "start": tool["start"],
        "modelled_status": "APPROXIMATED", "comparisons": rows, "verdict": verdict,
        "ownership_differences": ownership_differences(zf, TAG, tool["start"], date),
        "unread_evidence": {"value": "evidence/raw_saves", "status": "UNRESOLVED", "note": RAW_SAVES_NOTE},
        "resources_status": "TRUSTED" if verdict == "PASS" else "EXPERIMENTAL",
    }


def render_text(rep):
    L = [f"{rep['classification']} resources_check {rep['tag']} on {rep['evidence_date']}: {rep['verdict']}; "
         f"resources stays {rep['resources_status']} (not exactness evidence)"]
    L += [f"  {r['resource']:<10} modelled {r['modelled_domestic_total']:g} [APPROXIMATED]  evidence "
          f"{r['evidence_value']} at {r['evidence_path']}: {r['verdict']} ({r['reason']})" for r in rep["comparisons"]]
    own = rep["ownership_differences"]
    L.append(f"  ownership vs start {rep['start']}: gained {[s['state'] for s in own['gained']]}, lost "
             f"{[s['state'] for s in own['lost']]} ({own['note']})")
    L.append(f"  UNRESOLVED: {rep['unread_evidence']['note']}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="resources evidence check (PLANNING_APPROXIMATION; X093)")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        with open_pinned(a.zip) as zf:
            rep = build_report(zf)
    except res.ResourcesError as exc:
        print(json.dumps({"classification": res.CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
