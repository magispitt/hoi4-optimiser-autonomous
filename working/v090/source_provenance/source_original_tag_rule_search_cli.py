"""Write (or --check) the committed original_tag rule search report (A041)."""
import argparse
import json
import sys
from pathlib import Path

import source_original_tag_rule_search as m

PROV = Path(__file__).resolve().parent
ARCHIVE = PROV.parents[2] / "baseline" / "v089" / "project" / "HOI4 basic information.zip"
REACH = PROV.parent / "source_universe" / "COUNTRY_STATE_VARIABLE_REACH_REPORT.json"
OUT_JSON = PROV / "ORIGINAL_TAG_RULE_SEARCH.json"
OUT_MD = PROV / "ORIGINAL_TAG_RULE_SEARCH.md"


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    args = p.parse_args(argv)
    reach = json.loads(REACH.read_text(encoding="utf-8"))
    report = m.build_report(ARCHIVE, reach)
    for path, text in {OUT_JSON: m.dumps(report), OUT_MD: m.render_markdown(report)}.items():
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                print("STALE", path.name)
                return 1
        else:
            path.write_text(text, encoding="utf-8")
    c = report["counts"]
    print(report["original_tag_status"], "rule found:", report["source_defined_rule_found"], c)
    return 0


if __name__ == "__main__":
    sys.exit(main())
