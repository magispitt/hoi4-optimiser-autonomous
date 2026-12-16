"""V01e: build a LOCAL release zip of the testing mods, owner scripts and guide. Never publishes or uploads anything.

    python3 tools/validation/package_release.py OUT.zip

The zip holds only this repository's own files and the generated mods (no game files). It is not committed. Static
level only: nothing here installs or runs anything in HOI4.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import build_mod  # noqa: E402

RUNNABLE = ("IND-001", "LAND-001")  # CAS-001/002 have specs and predictions but no setup generator
FILES = ("docs/validation/OWNER_GUIDE.md", "docs/validation/TESTING_MOD_GUIDE.md",
         "tools/validation/install_testing_mod.ps1", "tools/validation/uninstall_testing_mod.ps1",
         "tools/validation/collect_evidence.ps1", "tools/validation/collect_evidence.py")


def members() -> dict[str, bytes]:
    out = {rel: (ROOT / rel).read_bytes() for rel in FILES}
    for exp in RUNNABLE:
        spec = json.loads((HERE / "experiments" / f"{exp}.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            build_mod.build(spec, Path(tmp))
            for p in sorted(Path(tmp).rglob("*")):
                if p.is_file():
                    out[f"mods/{exp}/{p.relative_to(tmp).as_posix()}"] = p.read_bytes()
        rel = f"tools/validation/predictions/{exp}.prediction.json"
        out[rel] = (ROOT / rel).read_bytes()
    return out


def write(target: Path) -> list[str]:
    target = Path(target).resolve()
    if ROOT in target.parents:
        raise ValueError("write the release zip outside the repository; it is never committed")
    content = members()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(content):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, content[name])
    return sorted(content)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    a = ap.parse_args(argv)
    try:
        names = write(Path(a.out))
    except (ValueError, OSError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    print(f"wrote {a.out} ({len(names)} files; local only, not installed, not run in HOI4)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
