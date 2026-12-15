"""Derive the game-data read set (V02a) from what this repository's tools reference in the pinned 1.19.2 archive.

Method: scan tracked ``*.py`` files and the pinned simulator/designer source ``.txt`` files for tokens of the form
``common/<x>``, ``history/<x>``, ``events/<x>`` and ``map/<x>``, keep those that match at least one member of the
pinned archive, and record them with the number of referencing files. A textual reference is a lower bound on
what the tools read (compiled data may include more); entries added by judgment are listed separately under
``chosen_extras`` and labelled as chosen, never derived. Output: tools/gamedata/read_set.json.

CLI: python tools/gamedata/derive_read_set.py [--check]
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ZIP = ROOT / "baseline" / "v089" / "project" / "HOI4 basic information.zip"
OUT = Path(__file__).with_name("read_set.json")
PAT = re.compile(r"(?<![A-Za-z0-9_])(common|history|events|map)/([A-Za-z0-9_\-]+(?:\.[a-z]{2,4})?)")
CHOSEN_EXTRAS = [
    {"prefix": "map/strategicregions", "reason": "region/weather/logistics inputs for planned campaign and logistics work"},
    {"prefix": "map/supplyareas", "reason": "supply areas for logistics work"},
    {"prefix": "map/supply_nodes.txt", "reason": "supply nodes for logistics work"},
    {"prefix": "map/railways.txt", "reason": "railway network for logistics work"},
    {"prefix": "map/buildings.txt", "reason": "building locations"},
    {"prefix": "map/default.map", "reason": "map definition entry point (terrain/continent file names)"},
    {"prefix": "map/terrain", "reason": "terrain definition files"},
    {"prefix": "localisation/english", "reason": "display names for reports; pinned archive stores these under 'english localization/'"},
]
DOC_PATTERN = "documentation/*.md"


def zip_members() -> list[str]:
    with zipfile.ZipFile(ZIP) as z:
        return [i.filename for i in z.infolist() if not i.filename.endswith("/")]


def derive() -> dict:
    members = zip_members()
    files = subprocess.check_output(
        ["git", "ls-files", "*.py", "baseline/v089/project/*.txt"], cwd=ROOT, text=True).split("\n")
    refs: dict[str, set[str]] = collections.defaultdict(set)
    for f in files:
        if not f or f.startswith("tools/gamedata/"):
            continue
        text = (ROOT / f).read_text(encoding="utf-8", errors="ignore")
        for m in PAT.finditer(text):
            refs[f"{m.group(1)}/{m.group(2)}"].add(f)
    derived = []
    for prefix in sorted(refs):
        hits = [x for x in members if x == prefix or x.startswith(prefix + "/")]
        if hits:
            derived.append({"prefix": prefix, "archive_members": len(hits), "referencing_files": len(refs[prefix])})
    return {
        "schema": "hoi4_gamedata_read_set/1",
        "method": "textual references to common/history/events/map paths in tracked *.py and baseline simulator sources, "
                  "kept when they match a member of the pinned 1.19.2 archive (lower bound on what tools read)",
        "pinned_archive": "baseline/v089/project/HOI4 basic information.zip",
        "derived": derived,
        "chosen_extras": CHOSEN_EXTRAS,
        "documentation_pattern": DOC_PATTERN,
        "layout_map": {"english localization/": "localisation/english/"},
        "note": "Prefixes are install-relative POSIX paths; a prefix selects the file with that name or every file below that directory.",
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="fail if read_set.json differs from a fresh derivation")
    a = ap.parse_args(argv)
    fresh = json.dumps(derive(), indent=1, sort_keys=True) + "\n"
    if a.check:
        return 0 if OUT.read_text(encoding="utf-8") == fresh else 1
    OUT.write_text(fresh, encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
