"""Write a synthetic "newer version" of the pinned 1.19.2 data (V02c test input). NOT real game data.

    python3 tools/gamedata/synthetic_change.py OUT.zip      # OUT must be outside the repository
"""
from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PINNED = ROOT / "baseline" / "v089" / "project" / "HOI4 basic information.zip"


def _sub(pattern, repl):
    def apply(text):
        new, n = re.subn(pattern, repl, text, count=1, flags=re.M)
        if n != 1:
            raise ValueError(f"synthetic edit {pattern!r} did not apply")
        return new
    return apply


EDITS = {
    # numeric define
    "common/defines/00_defines.lua": _sub(r"(\bBASE_FACTORY_SPEED\s*=\s*)[\d.]+", r"\g<1>99"),
    # numeric battalion stat
    "common/units/infantry.txt": _sub(r"(\bcombat_width\s*=\s*)[\d.]+", r"\g<1>7"),
    # added id
    "common/combat_tactics.txt": lambda t: t + "\nsynthetic_tactic = { is_attacker = yes }\n",
    # comment only
    "common/buildings/00_buildings.txt": lambda t: t + "\n# synthetic comment\n",
}


def write(out: Path) -> list[str]:
    out = Path(out).resolve()
    if ROOT in out.parents:
        raise ValueError("write the synthetic archive outside the repository")
    applied = []
    with zipfile.ZipFile(PINNED) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            data = src.read(info)
            if info.filename in EDITS:
                data = EDITS[info.filename](data.decode("utf-8-sig")).encode("utf-8")
                applied.append(info.filename)
            dst.writestr(info.filename, data)
    missing = sorted(set(EDITS) - set(applied))
    if missing:
        raise ValueError(f"files to edit are not in the archive: {missing}")
    return applied


if __name__ == "__main__":
    print("\n".join(write(Path(sys.argv[1]))))
