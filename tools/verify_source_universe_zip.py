"""CI recovery gate for the committed Chat 3 source-universe diagnostic ZIP (A014).

Fails closed (exit 2) unless the ZIP has the pinned SHA-256 of the recovered original bytes and its unpacked
members pass the unmodified ``working/v090/source_provenance/verify_source_universe_recovery.py``. A missing
ZIP is a failure, never a skip. This is an integrity gate only: the ZIP and its catalogues are diagnostics,
never activation or applicability proof.

CLI:  python tools/verify_source_universe_zip.py [ZIP]
"""
from __future__ import annotations

import argparse
import hashlib
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / "evidence" / "recovered_artifacts" / "CHAT3_HOI4_1_19_2_FACTORY_SOURCE_UNIVERSE_NOT_RELEASE.zip"
ZIP_SHA256 = "b8e2ac34cc87bfb859a676dfbf1417c7e7c61fc95dbef2663909dbb39c48cebd"
VERIFIER = ROOT / "working" / "v090" / "source_provenance" / "verify_source_universe_recovery.py"


class GateError(ValueError):
    pass


def unpack(zip_path: Path, dest: Path) -> None:
    """Extract regular files only; unsafe or symlink members fail closed."""
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            name = PurePosixPath(info.filename)
            if name.is_absolute() or ".." in name.parts or stat.S_ISLNK(info.external_attr >> 16):
                raise GateError(f"unsafe ZIP member {info.filename!r}")
        zf.extractall(dest)


def verify_members(zip_path: Path) -> subprocess.CompletedProcess:
    """Run the unmodified verifier over the unpacked ZIP."""
    with tempfile.TemporaryDirectory(prefix="source_universe_") as tmp:
        unpack(zip_path, Path(tmp))
        return subprocess.run([sys.executable, "-B", str(VERIFIER), tmp], capture_output=True, text=True,
                              check=False)


def gate(zip_path: Path = ZIP, expected_sha256: str = ZIP_SHA256) -> str:
    zip_path = Path(zip_path)
    if not zip_path.is_file():
        raise GateError(f"recovered ZIP missing: {zip_path}")
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    if digest != expected_sha256:
        raise GateError(f"ZIP sha256 mismatch: {digest} != {expected_sha256}")
    try:
        result = verify_members(zip_path)
    except zipfile.BadZipFile as exc:
        raise GateError(f"bad ZIP: {exc}") from exc
    if result.returncode != 0:
        raise GateError(f"member verification failed (exit {result.returncode}):\n{result.stdout}{result.stderr}")
    return result.stdout


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Chat 3 source-universe recovery gate")
    ap.add_argument("zip", nargs="?", type=Path, default=ZIP)
    a = ap.parse_args(argv)
    try:
        report = gate(a.zip)
    except GateError as exc:
        print(f"SOURCE_UNIVERSE_GATE_FAILED: {exc}", file=sys.stderr)
        return 2
    print(report, end="")
    print("SOURCE_UNIVERSE_GATE_OK (byte integrity only; not activation or applicability proof)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
