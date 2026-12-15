"""Game-data version registry and mismatch guards (V02b). Static tooling; never exactness evidence.

* ``registry.json`` lists registered game-data versions (1.19.2 is the pinned baseline and the default).
* ``resolve_zip(version)`` returns the local archive of a version: the repository zip for 1.19.2, otherwise the verified
  copy in a cache folder outside the git tree, downloaded with ``fetch`` from the private data repository release.
* ``check_versions`` refuses (``VersionMismatchError``, CLI exit 2) to combine items of different game versions unless
  ``allow_mismatch`` is set, in which case every output must carry ``mismatch_banner(...)``.

A registered version is only resolvable data. It is not support for that version (V02c decides that) and it is
not a claim that evidence transfers between versions.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = Path(__file__).with_name("registry.json")
REGISTRY_SCHEMA = "hoi4_gamedata_registry/1"
CACHE_ENV = "HOI4_GAMEDATA_CACHE"
VERSION_RE = re.compile(r"\d+\.\d+(\.\d+)*\Z")
BANNER_PREFIX = "VERSION_MISMATCH"


class VersionError(Exception):
    """Fail-closed condition (CLI exit 2)."""


class VersionMismatchError(VersionError):
    """Items of different game versions were combined without the explicit override."""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_registry(path: Path | None = None) -> dict:
    """``HOI4_GAMEDATA_REGISTRY`` points at an alternative registry file (used by the regressions)."""
    path = path or os.environ.get("HOI4_GAMEDATA_REGISTRY") or REGISTRY_PATH
    reg = json.loads(Path(path).read_text(encoding="utf-8"))
    if reg.get("schema") != REGISTRY_SCHEMA:
        raise VersionError(f"registry schema must be {REGISTRY_SCHEMA!r}")
    if reg["default_version"] not in reg["versions"]:
        raise VersionError("registry default_version is not registered")
    return reg


def default_version(reg: dict | None = None) -> str:
    return (reg or load_registry())["default_version"]


def cache_dir(env=None) -> Path:
    """Download cache. Must lie outside the git tree so exported game files can never be committed."""
    env = os.environ if env is None else env
    base = Path(env[CACHE_ENV]) if env.get(CACHE_ENV) else Path.home() / ".cache" / "hoi4-optimiser" / "gamedata"
    base = base.resolve()
    if base == ROOT or ROOT in base.parents:
        raise VersionError(f"{CACHE_ENV} {base} is inside the repository tree; choose a folder outside it")
    return base


def entry(version: str, reg: dict | None = None) -> dict:
    reg = reg or load_registry()
    if not isinstance(version, str) or not VERSION_RE.match(version):
        raise VersionError(f"malformed game version {version!r}")
    if version not in reg["versions"]:
        raise VersionError(f"game version {version} is not registered (registered: {sorted(reg['versions'])}); "
                           "import and register it first (docs/gamedata/IMPORT_GUIDE.md)")
    return reg["versions"][version]


def resolve(version: str | None = None, reg: dict | None = None, env=None) -> dict:
    """Describe where a version's archive is and whether it is present and verified locally."""
    reg = reg or load_registry()
    version = version or reg["default_version"]
    e = entry(version, reg)
    src = e["source"]
    if src["kind"] == "repository_zip":
        path = ROOT / src["path"]
    elif src["kind"] == "private_release":
        path = cache_dir(env) / version / src["asset_name"]
    else:
        raise VersionError(f"version {version}: unknown source kind {src['kind']!r}")
    return {"version": version, "status": e["status"], "manifest_id": e["manifest_id"], "kind": src["kind"],
            "path": path, "sha256": src["sha256" if src["kind"] == "repository_zip" else "asset_sha256"],
            "simulators": e.get("simulators", {}), "present": path.is_file()}


def resolve_zip(version: str | None = None, reg: dict | None = None, env=None, verify: bool = True) -> Path:
    """Local archive of ``version`` (default 1.19.2: the pinned repository zip, behaviour unchanged)."""
    r = resolve(version, reg, env)
    if not r["present"]:
        raise VersionError(f"game data {r['version']} is not present at {r['path']}; run "
                           f"`python tools/gamedata/registry.py fetch {r['version']}` (needs access to the private data "
                           "repository, owner action OA-005)")
    if verify and r["kind"] != "repository_zip" and sha256_file(r["path"]) != r["sha256"]:
        raise VersionError(f"cached archive for {r['version']} does not match the registered SHA-256; delete and refetch")
    return r["path"]


def mismatch_banner(versions) -> str:
    return (f"{BANNER_PREFIX}: items of game versions {sorted(set(versions))} were combined by explicit "
            "--allow-version-mismatch; results may not transfer between versions and are not evidence of either")


def item_version(item) -> str | None:
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        g = item.get("game")
        v = g.get("version") if isinstance(g, dict) else None
        return v or item.get("game_version")
    return None


def check_versions(items, allow_mismatch: bool = False, require_declared: bool = True) -> dict:
    """Return ``{"versions": [...], "mismatch": bool, "banner": str|None}`` or raise ``VersionMismatchError``.

    Items are version strings or mappings with ``game.version`` / ``game_version``. A missing version fails closed
    when ``require_declared``."""
    seen = []
    for i, it in enumerate(items):
        v = item_version(it)
        if not v:
            if require_declared:
                raise VersionError(f"item {i} declares no game version; refusing to combine")
            continue
        seen.append(v)
    versions = sorted(set(seen))
    if len(versions) <= 1:
        return {"versions": versions, "mismatch": False, "banner": None}
    if not allow_mismatch:
        raise VersionMismatchError(f"VERSION_INCOMPATIBLE: refusing to combine game versions {versions}; "
                                   "pass --allow-version-mismatch to override (every output is then labelled)")
    return {"versions": versions, "mismatch": True, "banner": mismatch_banner(versions)}


def label_report(report: dict, check: dict) -> dict:
    """Attach the version identity (and the prominent banner on mismatch) to a JSON report."""
    report["game_version_check"] = {"versions": check["versions"], "mismatch": check["mismatch"]}
    if check["mismatch"]:
        report["VERSION_MISMATCH"] = check["banner"]
    return report


def resolve_for_tool(game_version: str | None, scenario_version: str | None = None, allow_mismatch: bool = False,
                     zip_override: str | None = None, reg: dict | None = None, env=None):
    """Common entry for tools that load game files: ``(zip_path_or_None, check)``.

    ``zip_path`` is None for the default version with no override, so the tool's existing default is untouched."""
    reg = reg or load_registry()
    wanted = game_version or reg["default_version"]
    entry(wanted, reg)
    items = [wanted] + ([scenario_version] if scenario_version else [])
    check = check_versions(items, allow_mismatch)
    if scenario_version and scenario_version != wanted:
        entry(scenario_version, reg)
    if zip_override:
        return zip_override, check
    if wanted == reg["default_version"]:
        return None, check
    return str(resolve_zip(wanted, reg, env)), check


def add_cli_arguments(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--game-version", default=None,
                    help="registered game-data version to load (default: the registry default, 1.19.2)")
    ap.add_argument("--allow-version-mismatch", action="store_true",
                    help="allow items of different game versions to be combined; output is labelled VERSION_MISMATCH")


# ------------------------------------------------------------------------------------------- fetch / register
def fetch(version: str, reg: dict | None = None, env=None, run=None) -> Path:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from tools.gamedata import import_hoi4 as imp
    reg = reg or load_registry()
    e = entry(version, reg)
    if e["source"]["kind"] != "private_release":
        raise VersionError(f"version {version} is stored in the repository; nothing to fetch")
    s = e["source"]
    manifest = {"storage": {"repository": s["repository"], "release_tag": s["release_tag"],
                            "asset_name": s["asset_name"], "asset_sha256": s["asset_sha256"]}}
    dest = cache_dir(env) / version
    try:
        kwargs = {"run": run} if run else {}
        return imp.fetch_export(manifest, dest, **kwargs)
    except imp.ImportError_ as exc:
        raise VersionError(str(exc)) from exc


def register_manifest(manifest_path: Path, reg_path: Path | None = None) -> dict:
    """Add a version from a published export manifest (``storage`` names the private release asset)."""
    reg_path = Path(reg_path or REGISTRY_PATH)
    reg = load_registry(reg_path)
    raw = Path(manifest_path).read_bytes()
    m = json.loads(raw)
    if m.get("schema") != "hoi4_gamedata_manifest/1":
        raise VersionError("manifest schema must be hoi4_gamedata_manifest/1")
    version = m.get("game_version")
    if not version or not VERSION_RE.match(version):
        raise VersionError("manifest has no usable game_version")
    if version in reg["versions"]:
        raise VersionError(f"version {version} is already registered; versions are never overwritten")
    st = m.get("storage") or {}
    for k in ("repository", "release_tag", "asset_name", "asset_sha256"):
        if not st.get(k):
            raise VersionError(f"manifest storage.{k} missing; publish the export first (OA-001/OA-005)")
    rel = os.path.relpath(manifest_path, ROOT) if Path(manifest_path).resolve().is_relative_to(ROOT) else None
    reg["versions"][version] = {
        "status": "REGISTERED_UNSUPPORTED",
        "manifest": rel, "manifest_sha256": hashlib.sha256(raw).hexdigest(),
        "manifest_id": f"hoi4_gamedata_manifest/1:{version}:files_digest={m.get('files_digest')}",
        "source": {"kind": "private_release", "repository": st["repository"], "release_tag": st["release_tag"],
                   "asset_name": st["asset_name"], "asset_sha256": st["asset_sha256"]},
        "simulators": {}}
    reg_path.write_text(json.dumps(reg, indent=1) + "\n", encoding="utf-8")
    return reg["versions"][version]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="registry.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    r = sub.add_parser("resolve"); r.add_argument("version", nargs="?")
    c = sub.add_parser("check"); c.add_argument("versions", nargs="+"); c.add_argument("--allow-version-mismatch", action="store_true")
    f = sub.add_parser("fetch"); f.add_argument("version")
    g = sub.add_parser("register"); g.add_argument("manifest")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "list":
            reg = load_registry()
            for v, e in sorted(reg["versions"].items()):
                print(f"{v}{' (default)' if v == reg['default_version'] else ''}\t{e['status']}\t{resolve(v, reg)['present'] and 'present' or 'not present'}")
        elif a.cmd == "resolve":
            r_ = resolve(a.version); r_["path"] = str(r_["path"]); print(json.dumps(r_, indent=1))
        elif a.cmd == "check":
            res = check_versions(a.versions, a.allow_version_mismatch)
            print(res["banner"] or f"SAME_VERSION {res['versions']}")
        elif a.cmd == "fetch":
            print(f"downloaded and verified {fetch(a.version)}")
        elif a.cmd == "register":
            print(json.dumps(register_manifest(Path(a.manifest)), indent=1))
    except VersionError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
