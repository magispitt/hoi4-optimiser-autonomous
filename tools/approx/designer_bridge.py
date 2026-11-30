"""Byte-verified bridge to the certified designer bundles (PLANNING_APPROXIMATION tooling).

The certified designers live in ``baseline/v089/project`` as single-text "COMPLETE_SOURCE"
bundles: a sequence of ``BEGIN FILE: <path>`` / ``SHA256: <hex>`` / body / ``END FILE``
records. This module reconstructs a bundle into a private temporary directory **unmodified**,
refuses to use it unless

  * the bundle file's own sha256 equals its row in ``PROJECT_SOURCE_MANIFEST.txt``;
  * every ``BEGIN FILE`` record parses, and every reconstructed file's sha256 equals the
    per-file hash embedded in the bundle;

and only then imports the designer package from that directory. The compiled game data
(bundle 04) is verified the same way at bundle level, and every game file named in its
embedded provenance is re-hashed against the pinned ``HOI4 basic information.zip``; the
provenance ``source_set_sha256`` is recomputed from those records.

Nothing here writes to or feeds back into certified v0.89, the frozen designers, exact
owners, evidence or audits. Using a designer through this bridge is planning tooling, never
exactness evidence.

Bundles supported: ``air`` (11, Air Designer v0.8) and ``ship`` (15, Ship Designer v0.5, with its
embedded frozen naval unlock index). Others fail closed until a task adds them.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import re
import sys
import tempfile
import zipfile
from pathlib import Path

from tools.approx.clausewitz import PINNED_ZIP, REPO_ROOT

PROJECT_DIR = REPO_ROOT / "baseline" / "v089" / "project"
MANIFEST = PROJECT_DIR / "PROJECT_SOURCE_MANIFEST.txt"
COMPILED_BUNDLE = "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt"
BUNDLES = {
    "air": {"file": "11_Air_Designer_v0.8_COMPLETE_SOURCE.txt", "package": "hoi4_air_designer",
            "version": "0.8.0", "golden": "goldens/aircraft_stats_1.19.2.json"},
    "ship": {"file": "15_Ship_Designer_v0.5_COMPLETE_SOURCE.txt", "package": "hoi4_ship_designer",
             "version": "0.5.0", "golden": "goldens/ship_stats_1.19.2.json",
             "unlocks": "reference/naval_designer_unlocks_1.19.2.json"},
}
SEP = b"=" * 100
_RECORD = re.compile(rb"BEGIN FILE: (.+?)\nSHA256: ([0-9a-f]{64})\n" + SEP + rb"\n(.*?)" + SEP
                     + rb"\nEND FILE: \1\n", re.S)
_CACHE: dict = {}


class DesignerBridgeError(RuntimeError):
    """Verification failure: the bridge fails closed."""


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def manifest_sha256(name):
    """sha256 recorded for ``name`` in PROJECT_SOURCE_MANIFEST.txt (exactly one row)."""
    rows = [ln for ln in MANIFEST.read_text(encoding="utf-8").splitlines() if f" {name} " in ln]
    hexes = [h for ln in rows for h in re.findall(r"sha256 ([0-9a-f]{64})", ln)]
    if len(hexes) != 1:
        raise DesignerBridgeError(f"{name}: expected one sha256 row in {MANIFEST.name}, found {len(hexes)}")
    return hexes[0]


def verify_bundle_file(name):
    """Read a project bundle and check its sha256 against the project manifest."""
    path = PROJECT_DIR / name
    data = path.read_bytes()
    want = manifest_sha256(name)
    if _sha(data) != want:
        raise DesignerBridgeError(f"{name}: sha256 {_sha(data)} != manifest {want}")
    return data


def parse_records(data):
    """[(path, sha256, bytes)] with every body verified against its embedded hash.

    A body is the text between the header separator and the END separator. The embedded
    hash is of that text either as-is or without the final newline the record format adds;
    whichever form matches is the file. No other transformation is applied."""
    out = []
    for m in _RECORD.finditer(data):
        path, want, body = m.group(1).decode("utf-8"), m.group(2).decode(), m.group(3)
        for cand in (body, body[:-1] if body.endswith(b"\n") else None):
            if cand is not None and _sha(cand) == want:
                out.append((path, want, cand))
                break
        else:
            raise DesignerBridgeError(f"record {path}: no body form matches embedded sha256 {want}")
    declared = data.count(b"BEGIN FILE: ")
    if len(out) != declared or not out:
        raise DesignerBridgeError(f"parsed {len(out)} verified records but bundle declares {declared}")
    if len({p for p, _, _ in out}) != len(out):
        raise DesignerBridgeError("duplicate record paths in bundle")
    return out


def reconstruct(kind):
    """Reconstruct bundle ``kind`` into a private temp dir; returns (root Path, report dict)."""
    if kind not in BUNDLES:
        raise DesignerBridgeError(f"no verified bridge for designer {kind!r}; supported: {sorted(BUNDLES)}")
    if ("root", kind) in _CACHE:
        return _CACHE[("root", kind)]
    spec = BUNDLES[kind]
    data = verify_bundle_file(spec["file"])
    records = parse_records(data)
    root = Path(tempfile.mkdtemp(prefix=f"hoi4_bridge_{kind}_"))
    for path, want, body in records:
        if path.startswith(("/", "\\")) or ".." in Path(path).parts:
            raise DesignerBridgeError(f"unsafe record path {path!r}")
        dest = root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        if _sha(dest.read_bytes()) != want:
            raise DesignerBridgeError(f"{path}: reconstructed bytes do not match {want}")
    report = {"bundle": spec["file"], "bundle_sha256": _sha(data), "files_verified": len(records),
              "root": str(root)}
    _CACHE[("root", kind)] = (root, report)
    return root, report


def load_designer(kind):
    """Import the certified designer package from its verified reconstruction."""
    if ("module", kind) in _CACHE:
        return _CACHE[("module", kind)]
    root, report = reconstruct(kind)
    spec = BUNDLES[kind]
    src = str(root / "src")
    if spec["package"] in sys.modules:
        loaded = Path(sys.modules[spec["package"]].__file__).resolve()
        if not str(loaded).startswith(str(Path(src).resolve())):
            raise DesignerBridgeError(f"{spec['package']} already imported from {loaded}, not the verified bundle")
    sys.path.insert(0, src)
    mod = importlib.import_module(spec["package"])
    if getattr(mod, "__version__", None) != spec["version"]:
        raise DesignerBridgeError(f"{spec['package']} version {getattr(mod, '__version__', None)} != {spec['version']}")
    _CACHE[("module", kind)] = (mod, report)
    return mod, report


def source_set_sha256(files):
    h = hashlib.sha256()
    for f in sorted(files, key=lambda f: f["path"]):
        h.update(f"{f['path']}\0{f['sha256']}\n".encode())
    return h.hexdigest()


def load_compiled(zip_path=None):
    """Bundle 04 compiled game data, verified against the manifest and the pinned zip."""
    key = ("compiled", str(zip_path))
    if key in _CACHE:
        return _CACHE[key]
    data = verify_bundle_file(COMPILED_BUNDLE)
    compiled = json.loads(data)
    prov = compiled.get("provenance") or {}
    files = prov.get("files") or []
    if not files:
        raise DesignerBridgeError("compiled data has no provenance file list")
    with zipfile.ZipFile(zip_path or PINNED_ZIP) as zf:
        names = set(zf.namelist())
        for f in files:
            if f["path"] not in names:
                raise DesignerBridgeError(f"provenance file {f['path']} missing from pinned zip")
            if _sha(zf.read(f["path"])) != f["sha256"]:
                raise DesignerBridgeError(f"provenance file {f['path']} hash differs from pinned zip")
    if source_set_sha256(files) != prov.get("source_set_sha256"):
        raise DesignerBridgeError("provenance source_set_sha256 does not match its file records")
    report = {"bundle": COMPILED_BUNDLE, "bundle_sha256": _sha(data), "provenance_files_verified": len(files),
              "source_set_sha256": prov["source_set_sha256"], "game_version": prov.get("target_game_version")}
    _CACHE[key] = (compiled, report)
    return compiled, report


def golden_suite(kind):
    root, _ = reconstruct(kind)
    return json.loads((root / BUNDLES[kind]["golden"]).read_text(encoding="utf-8"))


def ship_unlocks():
    """The Ship Designer's embedded frozen naval unlock index (hash-verified with its bundle),
    required to carry the same source_set_sha256 as the verified compiled data."""
    root, _ = reconstruct("ship")
    unlocks = json.loads((root / BUNDLES["ship"]["unlocks"]).read_text(encoding="utf-8"))
    _, creport = load_compiled()
    if unlocks.get("source_set_sha256") != creport["source_set_sha256"]:
        raise DesignerBridgeError("naval unlock index source_set_sha256 differs from the compiled data")
    return unlocks
