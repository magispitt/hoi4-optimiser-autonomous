"""M013 measurement: the 1939.9.1 tank acceptance scenarios with every tank fight at exact equipment IC
(PLANNING_APPROXIMATION). Writes only ``--out``; the acceptance record is never touched."""
import argparse
import functools
import json
import sys

from tools.approx import acceptance as ac
from tools.approx import division_combat as dc
from tools.approx.clausewitz import open_pinned


def main(argv=None):
    ap = argparse.ArgumentParser(description="M013 exact-IC tank measurement (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", nargs="+", default=list(ac.TAGS))
    ap.add_argument("--date", default="1939.9.1")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    original = dc.fight_cells
    dc.fight_cells = functools.partial(original, ic_exact=True)
    try:
        with open_pinned(None) as zf:
            out = {f"{ac.TANK_TOOL}:{tag}:{a.date}": ac.run_tank_scenario(zf, tag, a.date, declared_start=True)
                   for tag in a.tag}
    finally:
        dc.fight_cells = original
    with open(a.out, "w", encoding="utf-8") as handle:
        json.dump(out, handle, indent=1)
        handle.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
