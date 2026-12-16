"""Write (or --check) the committed DLC bit-order search report (A039)."""
import argparse
import json
import sys
from pathlib import Path

import source_dlc_bit_order_search as m

PROV = Path(__file__).resolve().parent
ARCHIVE = PROV.parents[2] / "baseline" / "v089" / "project" / "HOI4 basic information.zip"
GATED = PROV / "DLC_GATED_CONTRIBUTORS.json"
OUT_JSON = PROV / "DLC_BIT_ORDER_SEARCH.json"
OUT_MD = PROV / "DLC_BIT_ORDER_SEARCH.md"


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    args = p.parse_args(argv)
    bitset = json.loads(GATED.read_text(encoding="utf-8"))["bitset"]["value"]
    report = m.search(ARCHIVE, bitset)
    for path, text in {OUT_JSON: m.dumps(report), OUT_MD: m.render_markdown(report)}.items():
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                print("STALE", path.name)
                return 1
        else:
            path.write_text(text, encoding="utf-8")
    print(report["active_dlc_ids_status"], "order statement sites:", len(report["order_statement_sites"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
