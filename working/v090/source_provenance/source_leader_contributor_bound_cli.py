"""Write (or --check) the committed A026 country-leader bound report."""
import argparse
import json
import sys
from pathlib import Path

import source_leader_contributor_bound as m

ROOT = Path(__file__).resolve().parents[3]
PROV = ROOT / "working/v090/source_provenance"
SNAP = ROOT / "working/v090/preturn_modifier_state/V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
ZIP = ROOT / "baseline/v089/project/HOI4 basic information.zip"
OUT_JSON = PROV / "COUNTRY_LEADER_CONTRIBUTOR_BOUND.json"
OUT_MD = PROV / "COUNTRY_LEADER_CONTRIBUTOR_BOUND.md"


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    args = p.parse_args(argv)
    report = m.build_report(json.loads(SNAP.read_text(encoding="utf-8")), str(ZIP))
    outputs = {OUT_JSON: m.dumps(report), OUT_MD: m.render_markdown(report)}
    for path, text in outputs.items():
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                print("STALE", path.name)
                return 1
        else:
            path.write_text(text, encoding="utf-8")
    print(report["bound_status"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
