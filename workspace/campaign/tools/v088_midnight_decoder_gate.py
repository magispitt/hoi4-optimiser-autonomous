#!/usr/bin/env python3
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

from hoi4_campaign_orchestrator.binary_save_import import (
    RAKALY_0_8_19_LINUX_MUSL_PROVENANCE,
    detect_hoi4_save_type,
)
from hoi4_campaign_orchestrator.save_state_foundation import Hoi4SerializedClock

FIXTURES = (
    ("h23", "UK pre-midnight 23h.hoi4", "b2ca4f74fb9a95cb730eece1e7baa853a02cb97c54dda676e92337cc87f266b9", "1940.3.8.23"),
    ("h24", "UK midnight tick.hoi4", "9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3", "1940.3.8.24"),
    ("h1", "UK post-midnight +1h.hoi4", "b71fee2d79087c6b361c8911ada4ae52870464aa54498c7d119a5927b5febbe4", "1940.3.9.1"),
    ("h2", "UK post-midnight +2h.hoi4", "48dd1b116d3d09a161c1a7d1e06ff917e3dd715724aca2d26107eb85c4d24d36", "1940.3.9.2"),
)


def _sha(path: Path) -> str:
    h = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _raw_label(melt: Path) -> str:
    with melt.open("r", encoding="utf-8", newline="") as handle:
        if handle.readline().rstrip("\r\n") != "HOI4txt":
            raise ValueError("melt has wrong magic")
        for _ in range(80):
            line = handle.readline()
            if not line:
                break
            match = re.match(r"^date=(.*)$", line.rstrip("\r\n"))
            if match:
                return match.group(1).strip().strip('"')
    raise ValueError("melt lacks raw date label")


def run_gate(archive: Path, executable: Path, save_dir: Path, output_dir: Path) -> dict:
    p = RAKALY_0_8_19_LINUX_MUSL_PROVENANCE
    if archive.name != p["archive_name"] or archive.stat().st_size != p["archive_bytes"] or _sha(archive) != p["archive_sha256"]:
        raise ValueError("Linux-musl Rakaly archive differs from pinned provenance")
    if executable.stat().st_size != p["executable_bytes"] or _sha(executable) != p["executable_sha256"]:
        raise ValueError("Linux-musl Rakaly executable differs from pinned provenance")
    version = subprocess.run([str(executable), "--version"], capture_output=True, text=True, check=False)
    if version.returncode != 0 or version.stdout.strip() != p["version"]:
        raise ValueError("Linux-musl Rakaly version differs from pinned provenance")

    output_dir.mkdir(parents=True, exist_ok=True)
    allowed = {str(x).lower().removeprefix("0x") for x in p["allowed_exit1_unknown_token_ids"]}
    rows = []
    for fixture_id, filename, expected_sha, expected_label in FIXTURES:
        source = save_dir / filename
        if _sha(source) != expected_sha:
            raise ValueError(f"raw save SHA mismatch: {filename}")
        info = detect_hoi4_save_type(source)
        if info["save_type"] != "HOI4BIN5_BINARY" or info["magic_ascii"] != "HOI4bin5":
            raise ValueError(f"raw save magic mismatch: {filename}")
        melt = output_dir / f"{fixture_id}.melted.hoi4"
        result = subprocess.run(
            [str(executable), "melt", str(source), "--format", "hoi4", "--unknown-key", "stringify", "--out", str(melt)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode not in (0, 1):
            raise ValueError(f"Rakaly failed for {filename}: {result.returncode}: {result.stderr.strip()}")
        stderr_ids = [x.strip().lower() for x in result.stderr.splitlines() if x.strip()]
        if result.returncode == 1:
            if not stderr_ids or not all(re.fullmatch(r"[0-9a-f]{4}", x) and x in allowed for x in stderr_ids):
                raise ValueError(f"unexpected Rakaly stderr for {filename}: {result.stderr!r}")
        elif stderr_ids:
            raise ValueError(f"Rakaly exit 0 emitted unexpected stderr for {filename}: {result.stderr!r}")
        if not melt.is_file() or melt.stat().st_size <= 8:
            raise ValueError(f"Rakaly did not produce a complete melt: {filename}")
        label = _raw_label(melt)
        if label != expected_label:
            raise ValueError(f"decoded raw label mismatch for {filename}: {label} != {expected_label}")
        clock = Hoi4SerializedClock.from_raw_label(label)
        rows.append({
            "fixture_id": fixture_id,
            "filename": filename,
            "raw_save_sha256": expected_sha,
            "raw_save_bytes": source.stat().st_size,
            "raw_magic": info["magic_ascii"],
            "decoder_exit_code": result.returncode,
            "stderr_unresolved_token_ids": ["0x" + x for x in sorted(set(stderr_ids))],
            "melted_path_basename": melt.name,
            "melted_bytes": melt.stat().st_size,
            "melted_sha256": _sha(melt),
            "raw_label": label,
            "clock": clock.to_dict(),
        })
    serial_deltas = [rows[i + 1]["clock"]["serial_hour"] - rows[i]["clock"]["serial_hour"] for i in range(3)]
    if serial_deltas != [1, 1, 1]:
        raise ValueError(f"midnight serial-hour deltas are not exact: {serial_deltas}")
    return {
        "status": "PASS",
        "evidence_status": "BYTE_DECODE_EXACT_PINNED_RAKALY_0_8_19_LINUX_MUSL",
        "decoder_provenance": p,
        "sequence": rows,
        "serial_deltas": serial_deltas,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--archive", type=Path, required=True)
    ap.add_argument("--executable", type=Path, required=True)
    ap.add_argument("--save-dir", type=Path, required=True)
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--report", type=Path, required=True)
    args = ap.parse_args()
    report = run_gate(args.archive, args.executable, args.save_dir, args.output_dir)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
