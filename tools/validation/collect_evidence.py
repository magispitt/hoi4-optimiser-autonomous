"""V01c: evidence collector. Packs ONLY what is tied to one experiment id into a zip with a hashed manifest.

Reads (never modifies) two places the owner names, and nothing else:
  * game.log: only lines that carry the testing mod's marker ``VAL <experiment-id>`` (see build_mod.py);
  * the save-games folder: only files whose NAME carries the experiment id (e.g. ``IND-001_before.hoi4``).
No other save, log line, screenshot or personal file is read. It writes one archive and nothing else, sends nothing
anywhere, and does not touch the game installation. ``--dry-run`` lists what would be included and writes nothing.

Game version: the collector never guesses. It records (a) the version the owner declares with ``--game-version`` and
(b) any ``version="..."`` found in the header of each included save, each with its source, so compare.py can check them
against the prediction. Static tool: it has been exercised on synthetic files only (see test_compare.py), not on a real
game.log or real saves.

CLI: python tools/validation/collect_evidence.py IND-001 --log <game.log> --saves <save games dir> --out IND-001.evidence.zip
         [--game-version 1.19.2] [--dry-run] [--created-at ISO8601]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

COLLECTOR_VERSION = "1"
SCHEMA = "evidence_archive/1"
ID_RE = re.compile(r"^(LAND|AIR|CAS|NAVAL|IND|RES)-[0-9]{3}[a-z]?$")
HEADER_BYTES = 65536
VERSION_RE = re.compile(rb'(?m)^\s*version\s*=\s*"([^"\r\n]{1,80})"')
SAVE_SUFFIXES = (".hoi4",)


class CollectError(ValueError):
    pass


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def log_marker(exp: str) -> re.Pattern:
    return re.compile(r"\bVAL " + re.escape(exp) + r"(?=\s|$)")


def name_matches(name: str, exp: str) -> bool:
    return re.search(r"(?<![A-Za-z0-9])" + re.escape(exp) + r"(?![A-Za-z0-9])", name, re.I) is not None


def select_log_lines(log_path: Path, exp: str) -> tuple[list[str], int]:
    pat = log_marker(exp)
    kept, total = [], 0
    with open(log_path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            total += 1
            if pat.search(line):
                kept.append(line.rstrip("\r\n"))
    return kept, total


def select_saves(save_dir: Path, exp: str) -> list[Path]:
    return sorted(p for p in save_dir.iterdir()
                  if p.is_file() and p.suffix.lower() in SAVE_SUFFIXES and name_matches(p.name, exp))


def header_version(path: Path) -> str | None:
    with open(path, "rb") as fh:
        m = VERSION_RE.search(fh.read(HEADER_BYTES))
    return m.group(1).decode("utf-8", "replace") if m else None


def collect(exp: str, log_path: Path | None, save_dir: Path | None, out: Path | None, game_version: str | None = None,
            created_at: str | None = None, origin: str = "OWNER_RUN", dry_run: bool = False) -> dict:
    if not ID_RE.match(exp):
        raise CollectError(f"experiment id {exp!r} is not of the form IND-001")
    if log_path is None and save_dir is None:
        raise CollectError("give --log and/or --saves")
    lines, scanned = [], 0
    if log_path is not None:
        if not log_path.is_file():
            raise CollectError(f"log file not found: {log_path}")
        lines, scanned = select_log_lines(log_path, exp)
    saves = []
    if save_dir is not None:
        if not save_dir.is_dir():
            raise CollectError(f"save folder not found: {save_dir}")
        saves = select_saves(save_dir, exp)
    if not lines and not saves:
        raise CollectError(f"nothing tied to {exp} was found (no 'VAL {exp}' log lines, no save with {exp} in its name); "
                           "no archive written")
    members: dict[str, bytes] = {}
    if lines:
        members[f"evidence/{exp}.log.txt"] = ("\n".join(lines) + "\n").encode("utf-8")
    versions = []
    if game_version:
        versions.append({"version": game_version, "source": "OWNER_DECLARED"})
    for p in saves:
        members[f"saves/{p.name}"] = p.read_bytes()
        v = header_version(p)
        if v:
            versions.append({"version": v, "source": f"SAVE_HEADER:{p.name}"})
    manifest = {
        "schema": SCHEMA, "experiment_id": exp, "collector_version": COLLECTOR_VERSION, "origin": origin,
        "created_at": created_at or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "game_versions": versions,
        "log": {"included_lines": len(lines), "scanned_lines": scanned, "marker": f"VAL {exp}"} if log_path else None,
        "files": {n: {"sha256": sha(b), "bytes": len(b)} for n, b in sorted(members.items())},
        "excluded": "everything not named above: other saves, other log lines, screenshots and personal files are never read",
    }
    if not dry_run:
        out.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
            for n, b in sorted(members.items()):
                zf.writestr(zipfile.ZipInfo(n, (1980, 1, 1, 0, 0, 0)), b)
            zf.writestr(zipfile.ZipInfo("MANIFEST.json", (1980, 1, 1, 0, 0, 0)),
                        json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("experiment_id")
    ap.add_argument("--log", type=Path)
    ap.add_argument("--saves", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--game-version")
    ap.add_argument("--created-at")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if not a.dry_run and a.out is None:
        ap.error("--out is required unless --dry-run")
    try:
        m = collect(a.experiment_id, a.log, a.saves, a.out, a.game_version, a.created_at, dry_run=a.dry_run)
    except CollectError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    print(("DRY RUN, nothing written. Would include:" if a.dry_run else f"wrote {a.out}. Included:"))
    for n, f in m["files"].items():
        print(f"  {n}  {f['bytes']} bytes  sha256 {f['sha256'][:16]}...")
    if m["log"]:
        print(f"  log lines kept {m['log']['included_lines']} of {m['log']['scanned_lines']} scanned")
    print("Game versions recorded:", ", ".join(f"{v['version']} ({v['source']})" for v in m["game_versions"]) or "NONE (pass --game-version)")
    print("Evidence collection level: archive built from the files you named; not an in-game execution claim and not validation.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
