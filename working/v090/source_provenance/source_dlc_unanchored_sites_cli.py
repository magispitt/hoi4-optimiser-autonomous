"""Write or --check the A042 unanchored has_dlc site report (JSON + Markdown)."""
import argparse
import json
import sys
from pathlib import Path

import source_dlc_gated_contributors as a025
import source_dlc_unanchored_sites as m

PROV = Path(__file__).resolve().parent
ROOT = PROV.parents[2]
ZIP = ROOT / "baseline/v089/project/HOI4 basic information.zip"
OUT_JSON = PROV / "DLC_UNANCHORED_SITES.json"
OUT_MD = PROV / "DLC_UNANCHORED_SITES.md"


def load(name):
    return json.loads((PROV / name).read_text(encoding="utf-8"))


def build():
    return m.build_report(load("COVERAGE_MATRIX_V2.json"), load("DLC_GATED_CONTRIBUTORS.json"),
                          load("IDEA_BRACE_ANCHOR.json"), str(ZIP), a025.classify_instance)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    args = p.parse_args(argv)
    report = build()
    outputs = {OUT_JSON: json.dumps(report, indent=2, sort_keys=True) + "\n", OUT_MD: m.render_markdown(report)}
    for path, text in outputs.items():
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                print("STALE", path.name)
                return 1
        else:
            path.write_text(text, encoding="utf-8")
    print(report["site_count"], report["counts"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
