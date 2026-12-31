"""Write (or --check) the A042 unanchored has_dlc site classification (JSON + Markdown)."""
import argparse
import json
import sys
from pathlib import Path

import source_dlc_unanchored_sites as m

PROV = Path(__file__).resolve().parent
ARCHIVE = PROV.parents[2] / "baseline" / "v089" / "project" / "HOI4 basic information.zip"
OUT_JSON = PROV / "DLC_UNANCHORED_SITES.json"
OUT_MD = PROV / "DLC_UNANCHORED_SITES.md"


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    args = p.parse_args(argv)
    load = lambda n: json.loads((PROV / n).read_text(encoding="utf-8"))
    report = m.build_report(load("COVERAGE_MATRIX_V2.json"), load("DLC_GATED_CONTRIBUTORS.json"), ARCHIVE)
    for path, text in ((OUT_JSON, m.dumps(report)), (OUT_MD, m.render_markdown(report))):
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                print("STALE", path.name)
                return 1
        else:
            path.write_text(text, encoding="utf-8")
    print(report["classification_counts"], "sites:", report["site_count"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
