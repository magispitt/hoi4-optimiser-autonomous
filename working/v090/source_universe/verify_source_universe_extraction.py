"""Fail-closed checks for the extracted Chat 3 factory-efficiency source resolver (A015).

Diagnostics only. A pass means: the extracted files are byte-identical to the members of the pinned recovered
ZIP, and every define in the catalogue agrees with ``common/defines/00_defines.lua`` in the pinned game-files
ZIP. It is never activation or applicability proof and authorizes no modifier ledger. Mismatches are reported,
never patched.

CLI:  python working/v090/source_universe/verify_source_universe_extraction.py
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import zipfile
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE_ZIP = ROOT / "evidence" / "recovered_artifacts" / "CHAT3_HOI4_1_19_2_FACTORY_SOURCE_UNIVERSE_NOT_RELEASE.zip"
SOURCE_ZIP_SHA256 = "b8e2ac34cc87bfb859a676dfbf1417c7e7c61fc95dbef2663909dbb39c48cebd"
GAME_ZIP = ROOT / "baseline" / "v089" / "project" / "HOI4 basic information.zip"
GAME_ZIP_SHA256 = "f5cda349e661ab608534f15723ecc591d890873d3221a35092412c8c52cdb845"
MEMBERS = (
    "additive_shared/src/hoi4_shared_context/factory_efficiency_source_resolver.py",
    "catalogs/FACTORY_EFFICIENCY_SOURCE_DEFINES.json",
    "catalogs/SOURCE_COVERAGE_RECEIPT.json",
)
DEFINES_NAMESPACE = "NProduction"


class SourceUniverseError(ValueError):
    pass


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _require_zip(path: Path, expected: str) -> None:
    if not path.is_file():
        raise SourceUniverseError(f"pinned ZIP missing: {path}")
    digest = _sha(path.read_bytes())
    if digest != expected:
        raise SourceUniverseError(f"ZIP sha256 mismatch for {path.name}: {digest} != {expected}")


def verify_extraction(directory: Path = HERE, source_zip: Path = SOURCE_ZIP) -> None:
    """Each extracted file and its hash record must match the pinned ZIP member exactly."""
    directory = Path(directory)
    _require_zip(Path(source_zip), SOURCE_ZIP_SHA256)
    record = json.loads((directory / "EXTRACTION_HASHES.json").read_text(encoding="utf-8"))
    if record.get("source_zip_sha256") != SOURCE_ZIP_SHA256:
        raise SourceUniverseError("hash record names a different source ZIP")
    rows = {row["path"]: row for row in record["members"]}
    if sorted(rows) != sorted(MEMBERS) or len(record["members"]) != len(MEMBERS):
        raise SourceUniverseError("hash record does not list exactly the extracted members")
    with zipfile.ZipFile(source_zip) as zf:
        for name in MEMBERS:
            original = zf.read(name)
            path = directory / name
            if not path.is_file():
                raise SourceUniverseError(f"extracted member missing: {name}")
            data = path.read_bytes()
            if data != original:
                raise SourceUniverseError(f"extracted member differs from ZIP: {name}")
            if rows[name]["sha256"] != _sha(original) or rows[name]["bytes"] != len(original):
                raise SourceUniverseError(f"hash record disagrees with ZIP member: {name}")


def read_game_defines(game_zip: Path = GAME_ZIP) -> dict[str, bytes]:
    _require_zip(Path(game_zip), GAME_ZIP_SHA256)
    with zipfile.ZipFile(game_zip) as zf:
        return {n: zf.read(n) for n in zf.namelist() if n.startswith("common/defines/") and n.endswith(".lua")}


def cross_check_defines(catalogue: dict, lua_files: dict[str, bytes]) -> list[dict]:
    """Compare every catalogue define with the game text; raise listing all disagreements.

    Each key must be assigned exactly once across all defines files, inside ``NProduction`` of the named file,
    on the recorded line, with the recorded numeric literal. A second assignment anywhere (a possible override)
    fails closed. Units in the catalogue are not stated by the game file in machine form and are not checked.
    """
    source = catalogue["source_path"]
    if source not in lua_files:
        raise SourceUniverseError(f"defines source not in game files: {source}")
    problems = []
    if _sha(lua_files[source]) != catalogue["source_sha256"]:
        problems.append(f"{source}: sha256 differs from catalogue")
    if catalogue["source_zip_sha256"] != GAME_ZIP_SHA256:
        problems.append("catalogue names a different game-files ZIP")
    if not catalogue["values"]:
        problems.append("catalogue lists no defines")
    rows = []
    for key, entry in sorted(catalogue["values"].items()):
        pattern = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(key)}\s*=\s*([^,\s}}]+)")
        hits = []
        for name, data in sorted(lua_files.items()):
            namespace = None
            for number, line in enumerate(data.decode("utf-8-sig", errors="replace").split("\n"), 1):
                code = line.split("--", 1)[0]
                opened = re.match(r"\s*(N[A-Za-z0-9_]+)\s*=\s*\{", code)
                if opened and opened.group(1) != "NDefines":
                    namespace = opened.group(1)
                hits.extend((name, number, namespace, m.group(1)) for m in pattern.finditer(code))
        if len(hits) != 1:
            problems.append(f"{key}: expected exactly one assignment, found {[h[:2] for h in hits]}")
            continue
        name, number, namespace, text = hits[0]
        if name != source or namespace != DEFINES_NAMESPACE:
            problems.append(f"{key}: assigned in {name}/{namespace}, not {source}/{DEFINES_NAMESPACE}")
        if number != entry["line"]:
            problems.append(f"{key}: line {number} != catalogue {entry['line']}")
        if not re.fullmatch(r"-?\d+(\.\d+)?", text) or Decimal(text) != Decimal(str(entry["literal"])):
            problems.append(f"{key}: game literal {text} != catalogue {entry['literal']}")
        rows.append({"define": key, "path": name, "line": number, "literal": text})
    if problems:
        raise SourceUniverseError("define cross-check failed: " + "; ".join(problems))
    return rows


def main() -> int:
    try:
        verify_extraction()
        catalogue = json.loads((HERE / MEMBERS[1]).read_text(encoding="utf-8"))
        rows = cross_check_defines(catalogue, read_game_defines())
    except SourceUniverseError as exc:
        print(f"SOURCE_UNIVERSE_EXTRACTION_FAILED: {exc}", file=sys.stderr)
        return 2
    for row in rows:
        print(f"{row['define']} = {row['literal']} ({row['path']}:{row['line']})")
    print("SOURCE_UNIVERSE_EXTRACTION_OK (diagnostic only; not activation or applicability proof)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
