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

Bundles supported: ``air`` (11, Air Designer v0.8), ``ship`` (15, Ship Designer v0.5, with its
embedded frozen naval unlock index) and ``land`` (03, Land Designer v0.14). Single-file sources (X026):
the Land Combat Simulator v2.9 (01) and the Designer Combat Adapter v1.0 (02), each verified by its
manifest sha256, copied byte-for-byte and imported unmodified; ``run_combat_tests`` runs their own
self/golden/controlled tests. Others fail closed until a task adds them.

Land (bundle 03) differs: it embeds **no per-file hashes**, so it is verified only by its bundle-level
sha256 in the manifest; its 76 ``BEGIN FILE`` records are written verbatim plus the single terminal
newline the record format strips (terminal-newline identity with the lost original zip is not
certifiable, see ``evidence/recovered_artifacts/README.md``). The designer's tests expect the *full*
compiled data (with ``lossless`` blocks); bundle 04 is the compact form without them. The bridge
compiles the pinned zip with the bundle's own compiler and fails closed unless the result, with
``lossless`` removed, equals the verified bundle 04 exactly. The tank (19) and division (27) golden
corpora are unrecoverable (HAR-2026-11-30-X014-LAND-GOLDENS): their suites are never run or
regenerated and are reported UNRESOLVED.

Simulator bundles (X036): the Air Combat Simulator v2.7 (10) is a per-file-hashed bundle like the
designers but has no ``src`` package; it is reconstructed the same way (bundle-level and per-file sha256),
its module is imported unmodified from the reconstruction, and ``run_simulator_tests`` runs the bundle's
own pytest suite there (the bundle's stated count must pass, none may fail).
"""
from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import os
import re
import subprocess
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
    "land": {"file": "03_Land_Designer_v0.14_COMPLETE_SOURCE.txt", "package": "hoi4_land_designer",
             "version": "0.14.0", "format": "plain", "subdir": "HOI4_1.19.2_Land_Designer_v0.14",
             "records": 76, "compiler_version": "1.0.3"},
}
# certified simulator bundles: per-file-hashed records at the bundle root, imported module by file name
SIMULATOR_BUNDLES = {
    "air_combat": {"file": "10_Air_Combat_Simulator_v2.7_SOURCE.txt", "module": "air_combat_simulator",
                   "filename": "air_combat_simulator.py", "version": "2.7.0", "tests": 61},
    "naval_combat": {"file": "14_Naval_Combat_Simulator_v2.2_SOURCE.txt", "module": "naval_combat_simulator",
                     "filename": "naval_combat_simulator.py", "version": "2.2.0", "tests": 37,
                     # sibling module the simulator imports by name; loaded from the same verified reconstruction
                     "deps": (("naval_formula_engine", "naval_formula_engine.py"),)},
}
LAND_FULL_REFERENCE = "reference/HOI4_1.19.2_compiled_game_data_full_v1.0.3.json"
# the bundle's tests read the pinned game zip from the bundle author's absolute path
LAND_AUTHOR_ZIP = Path("/mnt/data/HOI4 basic information.zip")
LAND_GOLDEN_SUITES = {
    "tests/test_tank_goldens.py": {"cases": 19, "corpus": "goldens/tank_stats_1.19.2.json"},
    "tests/test_division_goldens.py": {"cases": 27, "corpus": "goldens/division_stats_1.19.2.json"},
}
# a test outside the two golden suites that loads the unrecoverable division golden corpus
LAND_GOLDEN_DEPENDENT_TESTS = [
    "tests/test_division_generator.py::DivisionGeneratorTests::"
    "test_exact_modular_tank_profile_survives_generation_and_stat_calculation",
]
LAND_GOLDEN_HAR = "HAR-2026-11-30-X014-LAND-GOLDENS (CLOSED_UNRECOVERABLE)"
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


_PLAIN_RECORD = re.compile(rb"\n" + SEP + rb"\nBEGIN FILE: (.+?)\n" + SEP + rb"\n(.*?)\n" + SEP
                           + rb"\nEND FILE: \1\n" + SEP + rb"\n", re.S)


def parse_plain_records(data, expected):
    """[(path, None, bytes)] for a bundle without per-file hashes (bundle 03).

    Integrity rests on the bundle-level manifest sha256 already checked by the caller. Each body is
    the text between the separators plus the one terminal newline the record format strips."""
    out = [(m.group(1).decode("utf-8"), None, m.group(2) + b"\n") for m in _PLAIN_RECORD.finditer(data)]
    declared = data.count(b"BEGIN FILE: ")
    if len(out) != declared or len(out) != expected:
        raise DesignerBridgeError(f"parsed {len(out)} records; bundle declares {declared}, expected {expected}")
    if len({p for p, _, _ in out}) != len(out):
        raise DesignerBridgeError("duplicate record paths in bundle")
    return out


def _strip_lossless(compiled):
    out = dict(compiled)
    out["records"] = {k: [{f: v for f, v in r.items() if f != "lossless"} for r in recs]
                      for k, recs in compiled["records"].items()}
    return out


def _land_full_reference(root, zip_path=None):
    """Compile the pinned zip with the verified bundle's own compiler; require it to equal the
    verified compact bundle 04 once ``lossless`` blocks are removed; write it where the tests expect."""
    compact, creport = load_compiled(zip_path)
    # bundle 04 records the author's source_path; compile from that path (verified byte-identical
    # to the pinned zip) so the comparison is exact, provenance included
    author_zip = ensure_land_author_zip()
    code = ("import json,sys\nsys.path.insert(0, sys.argv[4])\nfrom hoi4_data_compiler import GameDataCompiler, __version__ as v\n"
            "assert v == sys.argv[3], v\n"
            "c = GameDataCompiler().compile(sys.argv[1]).to_dict()\n"
            "open(sys.argv[2], 'w', encoding='utf-8').write(json.dumps(c, ensure_ascii=False))\n")
    dest = root / LAND_FULL_REFERENCE
    dest.parent.mkdir(parents=True, exist_ok=True)
    out = subprocess.run([sys.executable, "-I", "-c", code, author_zip, str(dest),
                          BUNDLES["land"]["compiler_version"], str(root / "src")], cwd=root, capture_output=True,
                         text=True, timeout=600)
    if out.returncode != 0:
        raise DesignerBridgeError(f"bundle compiler failed: {out.stderr[-500:]}")
    full = json.loads(dest.read_text(encoding="utf-8"))
    if _strip_lossless(full) != compact:
        dest.unlink()
        raise DesignerBridgeError("full compiled data without lossless blocks differs from bundle 04")
    return {"full_reference": LAND_FULL_REFERENCE, "full_reference_sha256": _sha(dest.read_bytes()),
            "equals_bundle04_without_lossless": True, "bundle04_sha256": creport["bundle_sha256"]}


def reconstruct(kind):
    """Reconstruct bundle ``kind`` into a private temp dir; returns (root Path, report dict)."""
    if kind not in BUNDLES and kind not in SIMULATOR_BUNDLES:
        raise DesignerBridgeError(f"no verified bridge for designer {kind!r}; supported: "
                                  f"{sorted(BUNDLES) + sorted(SIMULATOR_BUNDLES)}")
    if ("root", kind) in _CACHE:
        return _CACHE[("root", kind)]
    spec = BUNDLES.get(kind) or SIMULATOR_BUNDLES[kind]
    data = verify_bundle_file(spec["file"])
    plain = spec.get("format") == "plain"
    records = parse_plain_records(data, spec["records"]) if plain else parse_records(data)
    base = Path(tempfile.mkdtemp(prefix=f"hoi4_bridge_{kind}_"))
    for path, want, body in records:
        if path.startswith(("/", "\\")) or ".." in Path(path).parts:
            raise DesignerBridgeError(f"unsafe record path {path!r}")
        dest = base / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        if _sha(dest.read_bytes()) != (want or _sha(body)):
            raise DesignerBridgeError(f"{path}: reconstructed bytes do not match")
    root = base / spec["subdir"] if plain else base
    report = {"bundle": spec["file"], "bundle_sha256": _sha(data), "files_verified": len(records),
              "root": str(root),
              "verification": "bundle-level sha256 only (no per-file hashes embedded)" if plain
              else "bundle-level and per-file sha256"}
    if kind == "land":
        report.update(_land_full_reference(root))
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


def land_golden_status():
    """The two Land golden suites: never run, never regenerated; UNRESOLVED."""
    return [{"suite": suite, "cases": v["cases"], "corpus": v["corpus"], "status": "UNRESOLVED",
             "value": f"corpus unrecoverable ({LAND_GOLDEN_HAR}); not run and not regenerated"}
            for suite, v in LAND_GOLDEN_SUITES.items()] + [
            {"test": t, "status": "UNRESOLVED", "value": "loads the unrecoverable division golden corpus; deselected"}
            for t in LAND_GOLDEN_DEPENDENT_TESTS]


def ensure_land_author_zip(path=LAND_AUTHOR_ZIP):
    """The Land tests read the pinned zip at the bundle author's absolute path. Provide it as a
    symlink when absent and writable; in every case require it to be byte-identical to the pinned zip."""
    if not path.exists():
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.symlink_to(PINNED_ZIP.resolve())
        except OSError as exc:
            raise DesignerBridgeError(f"{path} missing and not creatable ({exc}); link it to {PINNED_ZIP}") from exc
    if _sha(path.read_bytes()) != _sha(PINNED_ZIP.read_bytes()):
        raise DesignerBridgeError(f"{path} is not byte-identical to the pinned zip")
    return str(path)


def run_land_tests(timeout=900):
    """The Land Designer's own automated tests on the verified reconstruction, minus the two golden
    suites and the golden-dependent test. Any failure fails closed."""
    root, _ = reconstruct("land")
    ensure_land_author_zip()
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]
    for suite in LAND_GOLDEN_SUITES:
        cmd += ["--ignore", suite]
    for t in LAND_GOLDEN_DEPENDENT_TESTS:
        cmd += ["--deselect", t]
    out = subprocess.run(cmd, cwd=root, env={"PYTHONPATH": str(root / "src"), "PATH": os.environ.get("PATH", "")},
                         capture_output=True, text=True, timeout=timeout)
    m = re.search(r"(\d+) passed(?:, (\d+) deselected)?", out.stdout)
    if out.returncode != 0 or not m or re.search(r"\b(failed|error)", out.stdout.splitlines()[-1]):
        raise DesignerBridgeError(f"Land Designer tests failed:\n{out.stdout[-2000:]}")
    return {"passed": int(m.group(1)), "deselected": int(m.group(2) or 0),
            "ignored_suites": sorted(LAND_GOLDEN_SUITES), "summary": out.stdout.strip().splitlines()[-1]}


def _land_cli(root, *args):
    out = subprocess.run([sys.executable, "-m", "hoi4_land_designer.cli", *args], cwd=root,
                         env={"PYTHONPATH": str(root / "src"), "PATH": os.environ.get("PATH", "")},
                         capture_output=True, text=True, timeout=600)
    if out.returncode != 0:
        raise DesignerBridgeError(f"land CLI {args[0]} exited {out.returncode}: {out.stderr[-500:]}")
    return out.stdout


def land_examples():
    """Run the bundled example JSONs through the designer CLI. The 9/1 infantry stat example must
    reproduce exactly; every legality example must be legal; generation examples must emit designs."""
    root, _ = reconstruct("land")
    ref = LAND_FULL_REFERENCE
    ex = "examples/divisions/"
    got = json.loads(_land_cli(root, "calculate-division", ref, ex + "example_9_1_infantry_template.json"))
    want = json.loads((root / ex / "example_9_1_infantry_stats.json").read_text(encoding="utf-8"))
    results = {"example_9_1_infantry_stats": got == want}
    legal = json.loads(_land_cli(root, "validate-division", ref, ex + "example_9_1_infantry_template.json",
                                 "--context-json", ex + "example_division_legality_context.json"))
    results["example_9_1_infantry_legal"] = legal.get("is_legal") is True
    tank = json.loads(_land_cli(root, "validate-tank", ref, "examples/example_medium_tank_design.json",
                                "examples/example_medium_tank_context.json"))
    results["example_medium_tank_legal"] = tank.get("is_legal") is True
    stats = json.loads(_land_cli(root, "calculate-tank", ref, "examples/example_medium_tank_design.json",
                                 "examples/example_medium_tank_context.json"))
    results["example_medium_tank_stats"] = stats.get("design_id") == tank.get("design_id") and bool(stats.get("stats"))
    gen = _land_cli(root, "generate-pareto-tanks", ref, "examples/example_medium_tank_generation_context.json",
                    "examples/example_medium_tank_generation_request.json").splitlines()
    results["example_medium_tank_generation"] = len(gen) > 0
    dgen = _land_cli(root, "generate-pareto-divisions", ref, "examples/division_generation/legality_context.json",
                     "examples/division_generation/division_context.json",
                     "examples/division_generation/request_small_infantry.json").splitlines()
    results["example_small_infantry_generation"] = len(dgen) > 0
    failed = [k for k, v in results.items() if not v]
    if failed:
        raise DesignerBridgeError(f"Land example(s) failed through the bridge: {failed}")
    return results


# ---------------------------------------------------------------------------------------------
# Single-file certified sources (X026): Land Combat Simulator v2.9 (01) and the Designer Combat
# Adapter v1.0 (02). Each is one Python file whose bundle-level sha256 is its manifest row; it is
# copied byte-for-byte into a private temp dir and imported from there, never edited.
COMBAT_SOURCES = {
    "combat_simulator": {"file": "01_Land_Combat_Simulator_v2.9_SOURCE.txt", "module": "hoi4_land_combat_simulator",
                         "filename": "hoi4_land_combat_simulator.py", "version_attr": "__version__",
                         "version": "2.9.0"},
    "combat_adapter": {"file": "02_Designer_Combat_Adapter_v1.0_SOURCE.txt", "module": "hoi4_designer_combat_adapter",
                       "filename": "hoi4_designer_combat_adapter.py", "version_attr": "ADAPTER_VERSION",
                       "version": "1.0.0"},
}
# files the simulator's opt-in golden/controlled tests read, extracted read-only from the pinned zip
COMBAT_GOLDEN_FILES = ("common/combat_tactics.txt", "common/defines/00_defines.lua", "common/terrain/00_terrain.txt")


def combat_source_path(kind):
    """Write certified single-file source ``kind`` verbatim to a private temp dir; returns (Path, report)."""
    if kind not in COMBAT_SOURCES:
        raise DesignerBridgeError(f"no verified combat source {kind!r}; supported: {sorted(COMBAT_SOURCES)}")
    if ("combat_path", kind) in _CACHE:
        return _CACHE[("combat_path", kind)]
    spec = COMBAT_SOURCES[kind]
    data = verify_bundle_file(spec["file"])
    dest = Path(tempfile.mkdtemp(prefix=f"hoi4_bridge_{kind}_")) / spec["filename"]
    dest.write_bytes(data)
    if _sha(dest.read_bytes()) != manifest_sha256(spec["file"]):
        raise DesignerBridgeError(f"{spec['file']}: written copy does not match the manifest sha256")
    report = {"source": spec["file"], "source_sha256": _sha(data),
              "verification": "manifest sha256 of the single-file source; copied byte-for-byte, unmodified"}
    _CACHE[("combat_path", kind)] = (dest, report)
    return dest, report


def load_combat_source(kind):
    """Import a certified single-file combat source from its verified copy (version-checked)."""
    if ("combat_module", kind) in _CACHE:
        return _CACHE[("combat_module", kind)]
    path, report = combat_source_path(kind)
    spec = COMBAT_SOURCES[kind]
    if spec["module"] in sys.modules:
        loaded = Path(sys.modules[spec["module"]].__file__).resolve()
        if loaded != path.resolve():
            raise DesignerBridgeError(f"{spec['module']} already imported from {loaded}, not the verified source")
    for dep_name, dep_file in spec.get("deps", ()):
        dep_path = root / dep_file
        if dep_name in sys.modules:
            loaded = Path(sys.modules[dep_name].__file__).resolve()
            if loaded != dep_path.resolve():
                raise DesignerBridgeError(f"{dep_name} already imported from {loaded}, not the verified bundle")
            continue
        dspec = importlib.util.spec_from_file_location(dep_name, dep_path)
        dmod = importlib.util.module_from_spec(dspec)
        sys.modules[dep_name] = dmod
        dspec.loader.exec_module(dmod)
    ispec = importlib.util.spec_from_file_location(spec["module"], path)
    mod = importlib.util.module_from_spec(ispec)
    sys.modules[spec["module"]] = mod  # dataclasses resolve annotations through sys.modules
    ispec.loader.exec_module(mod)
    if getattr(mod, spec["version_attr"], None) != spec["version"]:
        raise DesignerBridgeError(f"{spec['module']} version {getattr(mod, spec['version_attr'], None)} != {spec['version']}")
    report = dict(report, version=spec["version"])
    _CACHE[("combat_module", kind)] = (mod, report)
    return mod, report


def _run_py(args, timeout=600):
    return subprocess.run([sys.executable, "-I", *args], capture_output=True, text=True, timeout=timeout,
                          env={"PATH": os.environ.get("PATH", "")})


def run_combat_tests(zip_path=None, controlled_samples=4000):
    """The combat sources' own regression subset on the verified copies; any failure fails closed:

    * simulator ``--self-test`` (embedded regression/invariant tests);
    * simulator ``--golden-test`` and ``--controlled-test`` against the three game files they name,
      extracted read-only from the pinned zip into a temp data root;
    * adapter ``--self-test`` with the Land Designer bundle's own 9/1 example stats (byte-verified bundle 03)."""
    sim, _ = combat_source_path("combat_simulator")
    adapter, _ = combat_source_path("combat_adapter")
    data_root = Path(tempfile.mkdtemp(prefix="hoi4_bridge_combat_data_"))
    with zipfile.ZipFile(zip_path or PINNED_ZIP) as zf:
        for name in COMBAT_GOLDEN_FILES:
            dest = data_root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(zf.read(name))
    land_root, _ = reconstruct("land")
    example = land_root / "examples" / "divisions" / "example_9_1_infantry_stats.json"
    runs = {
        "simulator_self_test": ([str(sim), "--self-test"], r"All (\d+) self-tests passed"),
        "simulator_golden_test": ([str(sim), "--golden-test", "--golden-data-root", str(data_root)],
                                  r"All (\d+) HOI4 1\.19\.2 golden tests passed"),
        "simulator_controlled_test": ([str(sim), "--controlled-test", "--golden-data-root", str(data_root),
                                       "--controlled-samples", str(controlled_samples)],
                                      r"All simulator-side controlled checks passed()"),
        "adapter_self_test": ([str(adapter), "--self-test", "--example-json", str(example),
                               "--simulator-path", str(sim)], r"Adapter self-tests: PASS()"),
    }
    out = {}
    for name, (args, pattern) in runs.items():
        res = _run_py(args)
        m = re.search(pattern, res.stdout)
        if res.returncode != 0 or not m:
            raise DesignerBridgeError(f"{name} failed (exit {res.returncode}):\n{res.stdout[-1500:]}{res.stderr[-800:]}")
        out[name] = {"status": "PASS", "tests": int(m.group(1)) if m.group(1) else None}
    return out


# ---------------------------------------------------------------------------------------------
# Simulator bundles (X036 air, X037 naval).

def load_simulator(kind):
    """Import a certified simulator bundle's module unmodified from its verified reconstruction."""
    if kind not in SIMULATOR_BUNDLES:
        raise DesignerBridgeError(f"no verified simulator bundle {kind!r}; supported: {sorted(SIMULATOR_BUNDLES)}")
    if ("sim_module", kind) in _CACHE:
        return _CACHE[("sim_module", kind)]
    root, report = reconstruct(kind)
    spec = SIMULATOR_BUNDLES[kind]
    path = root / spec["filename"]
    if spec["module"] in sys.modules:
        loaded = Path(sys.modules[spec["module"]].__file__).resolve()
        if loaded != path.resolve():
            raise DesignerBridgeError(f"{spec['module']} already imported from {loaded}, not the verified bundle")
    for dep_name, dep_file in spec.get("deps", ()):
        dep_path = root / dep_file
        if dep_name in sys.modules:
            loaded = Path(sys.modules[dep_name].__file__).resolve()
            if loaded != dep_path.resolve():
                raise DesignerBridgeError(f"{dep_name} already imported from {loaded}, not the verified bundle")
            continue
        dspec = importlib.util.spec_from_file_location(dep_name, dep_path)
        dmod = importlib.util.module_from_spec(dspec)
        sys.modules[dep_name] = dmod
        dspec.loader.exec_module(dmod)
    ispec = importlib.util.spec_from_file_location(spec["module"], path)
    mod = importlib.util.module_from_spec(ispec)
    sys.modules[spec["module"]] = mod  # dataclasses resolve annotations through sys.modules
    ispec.loader.exec_module(mod)
    if getattr(mod, "__version__", None) != spec["version"]:
        raise DesignerBridgeError(f"{spec['module']} version {getattr(mod, '__version__', None)} != {spec['version']}")
    report = {k: v for k, v in report.items() if k != "root"}
    report["version"] = spec["version"]
    _CACHE[("sim_module", kind)] = (mod, report)
    return mod, report


def run_simulator_tests(kind, timeout=600):
    """The simulator bundle's own pytest suite on its verified reconstruction. The bundle's stated test
    count must pass and nothing may fail or error; otherwise fail closed."""
    if kind not in SIMULATOR_BUNDLES:
        raise DesignerBridgeError(f"no verified simulator bundle {kind!r}; supported: {sorted(SIMULATOR_BUNDLES)}")
    root, _ = reconstruct(kind)
    out = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=root,
                         env={"PYTHONPATH": str(root), "PATH": os.environ.get("PATH", "")},
                         capture_output=True, text=True, timeout=timeout)
    last = out.stdout.strip().splitlines()[-1] if out.stdout.strip() else ""
    m = re.search(r"(\d+) passed", last)
    want = SIMULATOR_BUNDLES[kind]["tests"]
    if out.returncode != 0 or not m or re.search(r"\b(failed|error)", last) or int(m.group(1)) != want:
        raise DesignerBridgeError(f"{kind} bundle tests did not pass {want}/{want}:\n{out.stdout[-2000:]}{out.stderr[-500:]}")
    return {"status": "PASS", "passed": int(m.group(1)), "expected": want, "summary": last}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Verify a certified designer bundle through the bridge (PLANNING_APPROXIMATION tooling).")
    ap.add_argument("--verify", choices=sorted(BUNDLES) + ["combat"] + sorted(SIMULATOR_BUNDLES), required=True)
    ap.add_argument("--run-tests", action="store_true", help="land: also run the bundle's own tests minus the golden suites")
    args = ap.parse_args(argv)
    try:
        if args.verify == "combat":
            report = {k: load_combat_source(k)[1] for k in COMBAT_SOURCES}
            report["regressions"] = run_combat_tests()
            print(json.dumps({"status": "VERIFIED", "classification": "PLANNING_APPROXIMATION",
                              "exactness_evidence": False, **report}, indent=2))
            return 0
        if args.verify in SIMULATOR_BUNDLES:
            _, report = load_simulator(args.verify)
            report["regressions"] = run_simulator_tests(args.verify)
            print(json.dumps({"status": "VERIFIED", "classification": "PLANNING_APPROXIMATION",
                              "exactness_evidence": False, **report}, indent=2))
            return 0
        _, report = load_designer(args.verify)
        report = {k: v for k, v in report.items() if k != "root"}
        if args.verify == "land":
            report["examples"] = land_examples()
            report["goldens"] = land_golden_status()
            if args.run_tests:
                report["bundle_tests"] = run_land_tests()
        print(json.dumps({"status": "VERIFIED", "classification": "PLANNING_APPROXIMATION",
                          "exactness_evidence": False, **report}, indent=2))
        return 0
    except DesignerBridgeError as exc:
        print(json.dumps({"status": "FAILED_CLOSED", "error": str(exc)}, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
