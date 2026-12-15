"""Write (or --check) the committed A037 country-leader start-date trait diagnostic."""
import argparse
import json
import sys
import zipfile
from pathlib import Path

import source_leader_start_traits as m

ROOT = Path(__file__).resolve().parents[3]
PROV = ROOT / "working/v090/source_provenance"
SNAP = ROOT / "working/v090/preturn_modifier_state/V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
MATRIX = PROV / "COVERAGE_MATRIX_V2.json"
ZIP = ROOT / "baseline/v089/project/HOI4 basic information.zip"
OUT_JSON = PROV / "COUNTRY_LEADER_START_TRAITS.json"
OUT_MD = PROV / "COUNTRY_LEADER_START_TRAITS.md"


def build():
    matrix = json.loads(MATRIX.read_text(encoding="utf-8"))
    snap = json.loads(SNAP.read_text(encoding="utf-8"))
    with zipfile.ZipFile(ZIP) as archive:
        return m.build_report(matrix, archive, m.sha256_file(ZIP), snap["canonical_snapshot_sha256"])


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    args = p.parse_args(argv)
    report = build()
    outputs = {OUT_JSON: m.dumps(report), OUT_MD: m.render_markdown(report)}
    for path, text in outputs.items():
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                print("STALE", path.name)
                return 1
        else:
            path.write_text(text, encoding="utf-8")
    print(report["counts"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
