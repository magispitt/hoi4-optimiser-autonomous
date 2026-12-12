"""Write (or --check) the committed A027 blocker remainder report."""
import argparse
import json
import sys
from pathlib import Path

import source_blocker_remainder as m

PROV = Path(__file__).resolve().parent
INPUTS = tuple(PROV / name for name in (
    "COVERAGE_MATRIX_V2.json",
    "ACTIVE_CONTRIBUTOR_CONDITION_EVAL.json",
    "DLC_GATED_CONTRIBUTORS.json",
    "COUNTRY_LEADER_CONTRIBUTOR_BOUND.json",
    "CHAT1_V3_PRESENCE_AWARE_RECONCILIATION.json",
))
OUT_JSON = PROV / "BLOCKER_REMAINDER.json"
OUT_MD = PROV / "BLOCKER_REMAINDER.md"


def load_inputs():
    return [json.loads(p.read_text(encoding="utf-8")) for p in INPUTS]


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    args = p.parse_args(argv)
    report = m.build_report(*load_inputs())
    outputs = {OUT_JSON: m.dumps(report), OUT_MD: m.render_markdown(report)}
    for path, text in outputs.items():
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                print("STALE", path.name)
                return 1
        else:
            path.write_text(text, encoding="utf-8")
    print(report["primary_blocker_status"], report["totals"]["unresolved"], "unresolved contributor sites")
    return 0


if __name__ == "__main__":
    sys.exit(main())
