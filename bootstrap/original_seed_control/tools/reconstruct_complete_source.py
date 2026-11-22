#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path


def _parse_embedded_manifest(data: bytes) -> dict:
    for name in (b"SNAPSHOT_MANIFEST.json", b"SOURCE_MANIFEST.json"):
        marker = b"===== FILE: " + name + b" ====="
        idx = data.find(marker)
        if idx < 0:
            continue
        pos = idx + len(marker)
        if data[pos:pos + 2] == b"\r\n":
            pos += 2
        elif data[pos:pos + 1] == b"\n":
            pos += 1
        if data[pos:pos + 7] == b"SHA256:":
            nl = data.find(b"\n", pos)
            if nl < 0:
                raise ValueError("unterminated embedded manifest SHA line")
            pos = nl + 1
        while data[pos:pos + 2] == b"\r\n":
            pos += 2
        while data[pos:pos + 1] == b"\n":
            pos += 1
        text = data[pos:].decode("utf-8")
        obj, _ = json.JSONDecoder().raw_decode(text)
        if not isinstance(obj, dict) or not isinstance(obj.get("files"), list):
            raise ValueError("embedded manifest has unexpected shape")
        return obj
    raise ValueError("no supported embedded manifest found")


def reconstruct_bundle(bundle: str | Path, output_dir: str | Path, *, clean: bool = True) -> dict:
    bundle = Path(bundle)
    output_dir = Path(output_dir)
    data = bundle.read_bytes()
    manifest = _parse_embedded_manifest(data)
    if clean and output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    cursor = 0
    written = []
    for entry in manifest["files"]:
        rel = entry["path"]
        expected_bytes = int(entry["bytes"])
        expected_sha = str(entry["sha256"])
        marker = f"===== FILE: {rel} =====".encode("utf-8")
        idx = data.find(marker, cursor)
        if idx < 0:
            raise ValueError(f"missing delimiter for {rel}")
        base = idx + len(marker)
        candidates = (
            b"\n\n",
            b"\n\r\n",
            b"\r\n\n",
            b"\r\n\r\n",
            b"\nSHA256: " + expected_sha.encode() + b"\n\n",
            b"\nSHA256: " + expected_sha.encode() + b"\n\r\n",
            b"\r\nSHA256: " + expected_sha.encode() + b"\r\n\r\n",
        )
        start = None
        for prefix in candidates:
            if data.startswith(prefix, base):
                candidate = base + len(prefix)
                payload = data[candidate:candidate + expected_bytes]
                if len(payload) == expected_bytes and hashlib.sha256(payload).hexdigest() == expected_sha:
                    start = candidate
                    break
        if start is None:
            raise ValueError(f"cannot locate hash-exact payload for {rel}")
        payload = data[start:start + expected_bytes]
        dest = output_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload)
        cursor = start + expected_bytes
        written.append(rel)

    return {
        "bundle": str(bundle),
        "bundle_sha256": hashlib.sha256(data).hexdigest(),
        "files_written": len(written),
        "files": written,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Reconstruct a certified HOI4 complete-source bundle.")
    parser.add_argument("bundle")
    parser.add_argument("output_dir")
    parser.add_argument("--no-clean", action="store_true")
    args = parser.parse_args()
    result = reconstruct_bundle(args.bundle, args.output_dir, clean=not args.no_clean)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
