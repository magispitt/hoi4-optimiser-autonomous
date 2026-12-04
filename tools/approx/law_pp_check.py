"""Political power tick check of ``law_path`` against source and frozen evidence (PLANNING_APPROXIMATION; X090).

Source: ``NPolitics.BASE_POLITICAL_POWER_INCREASE`` (value and its own comment, cited by line).
Evidence (read only): political power observed in the committed ENG save-import receipts. For each consecutive pair
the observed net change is compared with ``law_path.daily_gain`` for the ideas those receipts serialize:

  PASS            one date change and the net change equals the modelled daily gain (within ``TOLERANCE``);
  CONTRADICTED    one date change and it does not;
  NOT_COMPARABLE  no value, no single date change, or the idea set differs (reason recorded).

Nothing is fitted to the observation and law_path's mechanics are not changed. Never exactness evidence.

CLI:  python -m tools.approx.law_pp_check [--format text|json]
"""
from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path

from tools.approx import law_path as lp
from tools.approx.clausewitz import open_pinned

REPO_ROOT = Path(__file__).resolve().parents[2]
REFERENCE = "workspace/campaign/reference/"
# (evidence path, keys leading to the save-import receipt), in time order
OBSERVATIONS = (
    (REFERENCE + "V085_IRONMAN_SAVE_ACCEPTANCE_1.19.2.json", ("receipt",)),
    (REFERENCE + "V087_THREE_POINT_EXECUTABLE_ACCEPTANCE_1.19.2.json", ("fixtures", "plus1", "receipt")),
    (REFERENCE + "V087_PLUS25_SAVE_ROOT_ACCEPTANCE_1.19.2.json", ("receipt",)),
)
TOLERANCE = 0.001


def observation(path, keys):
    node = json.loads((REPO_ROOT / path).read_text(encoding="utf-8"))
    for k in keys:
        node = node[k]
    politics = node.get("observed_state", {}).get("politics", {})
    return {"evidence_path": f"{path}#{'.'.join(keys)}.observed_state.politics.political_power",
            "country": node.get("country_tag"), "save_date": node.get("save_date"), "save_hour": node.get("save_hour"),
            "raw_save_sha256": node.get("raw_save_sha256"), "political_power": politics.get("political_power"),
            "ideas": politics.get("ideas")}


def compare(before, after, model_gain):
    """One comparison row. ``model_gain``: callable(idea ids) -> modelled daily gain."""
    row = {"from": f"{before['save_date']} h{before['save_hour']}", "to": f"{after['save_date']} h{after['save_hour']}",
           "evidence_paths": [before["evidence_path"], after["evidence_path"]],
           "observed_values": [before["political_power"], after["political_power"]]}

    def result(verdict, reason, **extra):
        return {**row, "verdict": verdict, "reason": reason, **extra}

    if before["political_power"] is None or after["political_power"] is None:
        return result("NOT_COMPARABLE", "no political power value observed")
    change = round(after["political_power"] - before["political_power"], 6)
    row["observed_change"] = change
    if before["country"] != after["country"]:
        return result("NOT_COMPARABLE", "different countries")
    days = (datetime.date.fromisoformat(after["save_date"]) - datetime.date.fromisoformat(before["save_date"])).days
    if days != 1:
        return result("NOT_COMPARABLE", f"{days} date changes between the saves; exactly one is needed for a daily gain")
    if not before["ideas"] or sorted(before["ideas"]) != sorted(after["ideas"] or []):
        return result("NOT_COMPARABLE", "serialized idea sets are missing or differ")
    gain = round(model_gain(before["ideas"]), 6)
    verdict = "PASS" if abs(change - gain) <= TOLERANCE else "CONTRADICTED"
    return result(verdict, "net change across one date change against law_path's daily gain; spending in the interval "
                           "is not attested either way", model_daily_gain=gain, difference=round(change - gain, 6))


def build_report(zf):
    base = lp.base_gain(zf, "day")
    value = base["per_day"]["value"]

    def model_gain(ideas):
        return lp.daily_gain(value, list(ideas), lp.idea_modifiers(zf, list(ideas)))

    obs = [observation(p, k) for p, k in OBSERVATIONS]
    rows = [compare(a, b, model_gain) for a, b in zip(obs, obs[1:])]
    verdicts = [r["verdict"] for r in rows]
    overall = next((v for v in ("CONTRADICTED", "PASS") if v in verdicts), "NOT_COMPARABLE")
    return {
        "schema": "law_pp_check/1", "classification": lp.CLASSIFICATION, "exactness_evidence": False,
        "base_define": base["define"],
        "tick_period": {"value": None, "status": "UNRESOLVED",
                        "note": "the define's comment says weekly; the evidence shows a net change across a single "
                                "date change but no save series that fixes the tick period"},
        "observations": [{k: v for k, v in o.items() if k != "ideas"} for o in obs],
        "comparisons": rows,
        "verdict": overall,
        "law_path_status": "EXPERIMENTAL",
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="law_path political power check (PLANNING_APPROXIMATION; X090)")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    with open_pinned(a.zip) as zf:
        rep = build_report(zf)
    if a.format == "json":
        print(json.dumps(rep, indent=1))
        return 0
    print(f"{rep['classification']} law_path political power check (not exactness evidence): {rep['verdict']}")
    print(f"  define {rep['base_define']['value']}: {rep['base_define']['note']}")
    for o in rep["observations"]:
        print(f"  observed {o['political_power']} on {o['save_date']} h{o['save_hour']} ({o['evidence_path']})")
    for r in rep["comparisons"]:
        print(f"  {r['from']} -> {r['to']}: {r['verdict']}; change {r.get('observed_change')}, model "
              f"{r.get('model_daily_gain')}; {r['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
