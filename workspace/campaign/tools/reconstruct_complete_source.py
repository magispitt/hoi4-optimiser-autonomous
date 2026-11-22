"""Reconstruct complete-source snapshots using byte lengths, never delimiter endings."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re


def reconstruct(bundle, destination):
    blob = Path(bundle).read_bytes()
    headers = list(re.finditer(rb"(?m)^===== FILE: (.+?) =====\r?\nSHA256: ([0-9a-f]{64})\r?\n\r?\n", blob))
    indexed = {m[1].decode(): m for m in headers}
    if len(indexed) != len(headers):
        raise ValueError("duplicate file headers")
    mh = indexed["SNAPSHOT_MANIFEST.json"]
    tail = blob[mh.end():].decode("utf-8")
    manifest, end = json.JSONDecoder().raw_decode(tail)
    # JSON self-delimits the manifest; its advertised digest determines its exact
    # trailing whitespace. File payloads below use only manifest byte counts.
    n = len(tail[:end].encode("utf-8"))
    choices = [blob[mh.end():mh.end()+n+i] for i in range(4)]
    matches = [b for b in choices if hashlib.sha256(b).hexdigest() == mh[2].decode()]
    if len(matches) != 1:
        raise ValueError("manifest digest mismatch")
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    expected = {"SNAPSHOT_MANIFEST.json"}
    for row in manifest["files"]:
        name = row["path"]
        parts = PurePosixPath(name).parts
        if not parts or PurePosixPath(name).is_absolute() or ".." in parts or "\\" in name or ":" in name:
            raise ValueError("unsafe path: " + name)
        if name in expected:
            raise ValueError("duplicate manifest path")
        expected.add(name)
        header = indexed[name]
        content = blob[header.end():header.end()+row["bytes"]]
        if len(content) != row["bytes"] or hashlib.sha256(content).hexdigest() != row["sha256"] or header[2].decode() != row["sha256"]:
            raise ValueError("file integrity mismatch: " + name)
        target = destination.joinpath(*parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    if set(indexed) != expected:
        raise ValueError("unlisted payloads")
    (destination / "SNAPSHOT_MANIFEST.json").write_bytes(matches[0])
    return {"bundle": str(bundle), "files_verified": len(manifest["files"]), "byte_hash_mismatches": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle")
    parser.add_argument("destination")
    args = parser.parse_args()
    print(json.dumps(reconstruct(args.bundle, args.destination), indent=2))
