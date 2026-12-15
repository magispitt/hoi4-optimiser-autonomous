"""HOI4 game-data import utility (V02a). Python 3 standard library only.

Reads a local Hearts of Iron IV installation and produces a minimal versioned export (zip) plus a JSON manifest.
It NEVER writes inside the installation, uploads nothing and contacts no network service (only the explicit
``fetch`` subcommand calls ``gh api``, and only to download an export you published yourself).

Subcommands
  detect    print the detected game version, checksum, DLC and the source of every value
  import    select the files the project reads, hash them, compare with the pinned 1.19.2 manifest, write
            <out>/hoi4-gamedata-<version>.zip, its .manifest.json and an import report
  verify    check an export zip against its manifest (hashes, missing or extra members)
  fetch     download a published export with ``gh api`` and verify its SHA-256 (private repository release asset)
  baseline  (maintainers) rebuild the 1.19.2 manifest from the pinned archive

Levels (V01/V02 honesty): this tool is statically tested against a synthetic install. Running it on a real
install is an owner action (docs/OWNER_ACTIONS.md OA-002); until then real-install behaviour is NOT_EXECUTED.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath

TOOL_VERSION = "1.0.0"
MANIFEST_SCHEMA = "hoi4_gamedata_manifest/1"
ROOT = Path(__file__).resolve().parents[2]
READ_SET = Path(__file__).with_name("read_set.json")
BASELINE_MANIFEST = ROOT / "gamedata" / "manifests" / "hoi4-1.19.2.manifest.json"
PINNED_ZIP = ROOT / "baseline" / "v089" / "project" / "HOI4 basic information.zip"
DATA_REPO = "magispitt/hoi4-gamedata"
EXPORT_MANIFEST_NAME = "hoi4_export_manifest.json"
FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)
BASELINE_ZIP_LAYOUT = {"english localization/": "localisation/english/"}
STEAM_RELATIVE = ("steamapps", "common", "Hearts of Iron IV")


class ImportError_(Exception):
    """Fail-closed condition (exit 2)."""


# ----------------------------------------------------------------------------------------------- hashing
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# ----------------------------------------------------------------------------------------------- read set
def load_read_set(path: Path = READ_SET) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def read_set_prefixes(rs: dict) -> list[str]:
    return sorted({e["prefix"] for e in rs["derived"]} | {e["prefix"] for e in rs["chosen_extras"]})


def select_files(install: Path, rs: dict) -> list[str]:
    """Install-relative POSIX paths of regular files under the read-set prefixes (no symlinks) plus documentation/*.md."""
    out: set[str] = set()
    for prefix in read_set_prefixes(rs):
        base = install.joinpath(*PurePosixPath(prefix).parts)
        if base.is_symlink():
            continue
        if base.is_file():
            out.add(prefix)
        elif base.is_dir():
            for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
                dirnames[:] = sorted(d for d in dirnames if not (Path(dirpath) / d).is_symlink())
                for fn in sorted(filenames):
                    p = Path(dirpath) / fn
                    if p.is_symlink() or not p.is_file():
                        continue
                    out.add(p.relative_to(install).as_posix())
    doc_dir = install / "documentation"
    if doc_dir.is_dir() and not doc_dir.is_symlink():
        for p in sorted(doc_dir.iterdir()):
            if p.is_file() and not p.is_symlink() and fnmatch.fnmatch(p.name, "*.md"):
                out.add(p.relative_to(install).as_posix())
    return sorted(out)


def in_read_set(path: str, rs: dict) -> bool:
    if fnmatch.fnmatch(path, rs["documentation_pattern"]) and path.count("/") == 1:
        return True
    return any(path == p or path.startswith(p + "/") for p in read_set_prefixes(rs))


# ----------------------------------------------------------------------------------------------- detection
def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def detect_version(install: Path, checksum_override: str | None = None, version_override: str | None = None,
                   exe_file_version: str | None = None) -> dict:
    """Detect version and checksum from files present in an install; every value records the file it came from."""
    sources, warnings = [], []
    version = raw = checksum = None
    for rel in ("launcher/launcher-settings.json", "launcher-settings.json"):
        p = install / rel
        data = _read_json(p) if p.is_file() else None
        if isinstance(data, dict):
            for key in ("rawVersion", "version"):
                if isinstance(data.get(key), str) and data[key].strip():
                    sources.append({"source": rel, "key": key, "value": data[key].strip()})
            break
    for s in sources:
        if s["key"] == "rawVersion" and raw is None:
            raw = s["value"]
    m = None
    if raw:
        m = re.match(r"^v?(\d+(?:\.\d+){1,3})\s*(?:\(([0-9A-Za-z]{3,12})\))?\s*$", raw)
    if m:
        version = m.group(1)
        checksum = m.group(2)
        checksum_source = f"{sources[0]['source']} rawVersion" if checksum else None
    else:
        checksum_source = None
        for s in sources:
            if s["key"] == "version" and re.match(r"^\d+(\.\d+){1,3}$", s["value"]):
                version = s["value"]
        if raw and version is None:
            warnings.append(f"rawVersion {raw!r} not parseable")
    if exe_file_version:
        sources.append({"source": "powershell_exe_fileversion", "key": "FileVersion", "value": exe_file_version})
    if version_override:
        warnings.append(f"version overridden by owner to {version_override!r} (detected {version!r})")
        version = version_override
        sources.append({"source": "owner_supplied", "key": "--version", "value": version_override})
    if checksum_override:
        checksum = checksum_override
        checksum_source = "owner_supplied"
        sources.append({"source": "owner_supplied", "key": "--checksum", "value": checksum_override})
    if checksum is None:
        warnings.append("build checksum not found on disk; read it from the HOI4 main menu and pass --checksum")
    if version is None:
        warnings.append("game version not detected; pass --version only if you are sure what it is")
    return {"version": version, "raw_version": raw, "checksum": checksum, "checksum_source": checksum_source,
            "sources": sources, "warnings": warnings}


def _parse_dlc_file(path: Path) -> dict:
    info: dict = {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return info
    for key in ("name", "archive", "category"):
        m = re.search(rf'^\s*{key}\s*=\s*"?([^"\r\n]+?)"?\s*$', text, re.M)
        if m:
            info[key] = m.group(1)
    return info


def detect_dlc(install: Path, user_dir: Path | None = None) -> dict:
    dlc_root = install / "dlc"
    installed = []
    if dlc_root.is_dir():
        for d in sorted(p for p in dlc_root.iterdir() if p.is_dir()):
            entry = {"folder": f"dlc/{d.name}"}
            for f in sorted(d.glob("*.dlc")):
                entry.update(_parse_dlc_file(f))
                break
            installed.append(entry)
    enabled = None
    enabled_source = None
    if user_dir is not None:
        cfg = _read_json(user_dir / "dlc_load.json")
        if isinstance(cfg, dict):
            enabled = {"enabled_dlcs": cfg.get("enabled_dlcs"), "disabled_dlcs": cfg.get("disabled_dlcs")}
            enabled_source = "dlc_load.json in --user-dir"
    return {"installed": installed, "enabled_state": enabled, "enabled_source": enabled_source,
            "note": "Installed DLC folders are listed from the install; enabled state needs --user-dir (dlc_load.json)."}


def candidate_installs(env=None, winreg_mod=None, exists=os.path.isdir, read_text=None) -> list[dict]:
    """Default Steam location detection (injectable for tests). Returns candidates in priority order."""
    env = os.environ if env is None else env
    cands: list[dict] = []
    if env.get("HOI4_INSTALL"):
        cands.append({"path": env["HOI4_INSTALL"], "source": "HOI4_INSTALL environment variable"})
    steam_roots: list[tuple[str, str]] = []
    wr = winreg_mod
    if wr is None and sys.platform == "win32":
        try:
            import winreg as wr  # type: ignore
        except ImportError:
            wr = None
    if wr is not None:
        for hive, sub, val in (("HKEY_CURRENT_USER", r"Software\Valve\Steam", "SteamPath"),
                               ("HKEY_LOCAL_MACHINE", r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
            try:
                with wr.OpenKey(getattr(wr, hive), sub) as k:
                    steam_roots.append((str(wr.QueryValueEx(k, val)[0]), f"registry {hive}\\{sub}"))
            except OSError:
                pass
    for pf in (env.get("ProgramFiles(x86)"), env.get("ProgramFiles")):
        if pf:
            steam_roots.append((str(Path(pf) / "Steam"), "Program Files default"))
    home = env.get("HOME")
    if home:
        steam_roots.append((str(Path(home) / ".steam" / "steam"), "Linux Steam default"))
        steam_roots.append((str(Path(home) / "Library" / "Application Support" / "Steam"), "macOS Steam default"))
    for root, why in steam_roots:
        libs = [root]
        vdf = Path(root) / "steamapps" / "libraryfolders.vdf"
        try:
            text = read_text(vdf) if read_text else vdf.read_text(encoding="utf-8", errors="replace")
            libs += [m.replace("\\\\", "\\") for m in re.findall(r'"path"\s+"([^"]+)"', text)]
        except OSError:
            pass
        for lib in libs:
            cands.append({"path": str(Path(lib).joinpath(*STEAM_RELATIVE)), "source": why})
    seen, out = set(), []
    for c in cands:
        if c["path"] not in seen and exists(c["path"]):
            seen.add(c["path"])
            out.append(c)
    return out


# ----------------------------------------------------------------------------------------------- comparison
def compare_to_baseline(entries: dict[str, dict], baseline: dict, rs: dict) -> dict:
    """entries: install-relative path -> {size, sha256} for the selection; baseline: committed manifest."""
    base_files = {p: v for p, v in baseline["files"].items() if v.get("in_read_set")}
    covered = baseline["scope"]["top_level_prefixes"]
    missing = sorted(p for p in base_files if p not in entries)
    changed, unchanged = [], 0
    for p, e in sorted(entries.items()):
        b = base_files.get(p)
        if b is not None:
            if b["sha256"] == e["sha256"]:
                unchanged += 1
            else:
                changed.append({"path": p, "baseline_size": b["size"], "size": e["size"]})
    unexpected, out_of_scope = [], []
    for p in sorted(entries):
        if p in base_files:
            continue
        if any(p == c or p.startswith(c + "/") for c in covered):
            unexpected.append(p)
        else:
            out_of_scope.append(p)
    return {"baseline_version": baseline["game_version"], "baseline_manifest_sha256_of_files": baseline["files_digest"],
            "unchanged": unchanged, "changed": changed, "missing_from_install": missing, "added_in_install": unexpected,
            "not_in_baseline_scope": out_of_scope,
            "note": "Counts compare file bytes only; a changed file is not an assessment of changed mechanics (V02c)."}


def files_digest(files: dict) -> str:
    """Digest over the sorted path/size/hash triples, independent of manifest formatting."""
    h = hashlib.sha256()
    for p in sorted(files):
        h.update(f"{p}\0{files[p]['size']}\0{files[p]['sha256']}\n".encode())
    return h.hexdigest()


# ----------------------------------------------------------------------------------------------- manifests
def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hash_selection(install: Path, selection: list[str]) -> dict[str, dict]:
    return {p: {"size": (install / p).stat().st_size, "sha256": sha256_file(install / p)} for p in selection}


def build_baseline_manifest(zip_path: Path = PINNED_ZIP, rs: dict | None = None, generated_at: str | None = None) -> dict:
    rs = rs or load_read_set()
    files: dict[str, dict] = {}
    zip_names: dict[str, str] = {}
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            if info.filename.endswith("/"):
                continue
            canon = info.filename
            for src, dst in BASELINE_ZIP_LAYOUT.items():
                if canon.startswith(src):
                    canon = dst + canon[len(src):]
            data_hash = hashlib.sha256()
            with z.open(info) as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    data_hash.update(chunk)
            files[canon] = {"size": info.file_size, "sha256": data_hash.hexdigest(), "in_read_set": in_read_set(canon, rs)}
            if canon != info.filename:
                zip_names[canon] = info.filename
    tops = sorted({p.split("/")[0] if not p.startswith("localisation/") else "localisation/english" for p in files})
    return {
        "schema": MANIFEST_SCHEMA,
        "kind": "baseline_pinned_archive",
        "game_version": "1.19.2",
        "version_source": "project documents name this archive HOI4 1.19.2 (baseline/v089 compiled data 04_HOI4_1.19.2_...); the archive itself holds no version file",
        "build_checksum": None,
        "build_checksum_note": "not recorded anywhere in the repository for 1.19.2",
        "dlc": None,
        "dlc_note": "the pinned archive has no dlc/ folder, so the DLC set at export time is unknown",
        "tool": {"name": "import_hoi4.py", "version": TOOL_VERSION},
        "generated_at": generated_at or _now(),
        "source": {"path": "baseline/v089/project/HOI4 basic information.zip", "size": zip_path.stat().st_size,
                   "sha256": sha256_file(zip_path), "layout_map_applied": BASELINE_ZIP_LAYOUT, "renamed_members": zip_names},
        "scope": {"top_level_prefixes": tops, "read_set": "tools/gamedata/read_set.json",
                  "read_set_sha256": sha256_file(READ_SET),
                  "note": "all archive members are hashed; in_read_set marks the ones the importer selects. documentation/*.md is absent from the archive."},
        "storage": {"status": "PINNED_IN_THIS_REPOSITORY", "path": "baseline/v089/project/HOI4 basic information.zip",
                    "note": "the archive is already in git history and is unchanged; no export is uploaded for 1.19.2"},
        "file_count": len(files),
        "files_digest": files_digest(files),
        "files": files,
    }


def dump_manifest(m: dict) -> str:
    """Stable text form: header keys sorted, one file entry per line (reviewable diffs)."""
    files = m["files"]
    head = {k: v for k, v in m.items() if k != "files"}
    body = json.dumps(head, indent=1, sort_keys=True)
    lines = ",\n".join(f" {json.dumps(p)}: {json.dumps(files[p], sort_keys=True)}" for p in sorted(files))
    return body[:-2] + ',\n "files": {\n' + lines + "\n }\n}\n"


def load_baseline() -> dict:
    return json.loads(BASELINE_MANIFEST.read_text(encoding="utf-8"))


def build_export(install: Path, out_dir: Path, *, checksum: str | None = None, version: str | None = None,
                 user_dir: Path | None = None, exe_file_version: str | None = None, rs: dict | None = None,
                 baseline: dict | None = None, generated_at: str | None = None) -> dict:
    install = install.resolve()
    out_dir = out_dir.resolve()
    if not install.is_dir():
        raise ImportError_(f"install path is not a directory: {install}")
    if out_dir == install or install in out_dir.parents:
        raise ImportError_("output directory must be outside the game installation (the tool never writes there)")
    rs = rs or load_read_set()
    det = detect_version(install, checksum, version, exe_file_version)
    if not det["version"]:
        raise ImportError_("game version not detected: " + "; ".join(det["warnings"]))
    selection = select_files(install, rs)
    if not selection:
        raise ImportError_("no project files found under the install path; is this a Hearts of Iron IV folder?")
    entries = hash_selection(install, selection)
    baseline = baseline if baseline is not None else load_baseline()
    cmp = compare_to_baseline(entries, baseline, rs)
    ver = det["version"]
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_name = f"hoi4-gamedata-{ver}.zip"
    zip_path = out_dir / zip_name
    manifest = {
        "schema": MANIFEST_SCHEMA, "kind": "export", "game_version": ver, "build_checksum": det["checksum"],
        "version_detection": det, "dlc": detect_dlc(install, user_dir),
        "tool": {"name": "import_hoi4.py", "version": TOOL_VERSION}, "generated_at": generated_at or _now(),
        "scope": {"read_set": "tools/gamedata/read_set.json", "read_set_sha256": sha256_file(READ_SET) if READ_SET.exists() else None},
        "comparison_to_baseline": cmp, "file_count": len(entries), "files_digest": files_digest(entries),
        "files": {p: dict(v, in_read_set=True) for p, v in entries.items()},
    }
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in selection:
            zi = zipfile.ZipInfo(p, FIXED_ZIP_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            z.writestr(zi, (install / p).read_bytes())
        zi = zipfile.ZipInfo(EXPORT_MANIFEST_NAME, FIXED_ZIP_TIME)
        zi.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(zi, dump_manifest(manifest).encode("utf-8"))
    manifest["storage"] = {"repository": DATA_REPO, "release_tag": f"gamedata-{ver}", "asset_name": zip_name,
                           "asset_sha256": sha256_file(zip_path), "asset_size": zip_path.stat().st_size,
                           "note": "private repository; the owner uploads the zip as a release asset (docs/gamedata/IMPORT_GUIDE.md). "
                                   "Commit only this manifest, never the zip."}
    man_path = out_dir / f"hoi4-gamedata-{ver}.manifest.json"
    man_path.write_text(dump_manifest(manifest), encoding="utf-8")
    report = out_dir / f"hoi4-gamedata-{ver}.import_report.md"
    report.write_text(render_report(manifest), encoding="utf-8")
    return {"zip": zip_path, "manifest": man_path, "report": report, "manifest_data": manifest}


def render_report(m: dict) -> str:
    c = m["comparison_to_baseline"]
    det = m["version_detection"]
    lines = [f"# HOI4 import report: game version {m['game_version']}", "",
             f"- generated_at: {m['generated_at']}; tool {m['tool']['version']}",
             f"- build checksum: {m['build_checksum'] or 'not found (pass --checksum)'}",
             f"- version sources: " + "; ".join(f"{s['source']}:{s['key']}={s['value']}" for s in det["sources"]),
             f"- warnings: {det['warnings'] or 'none'}",
             f"- DLC folders installed: {len(m['dlc']['installed'])}; enabled state: {m['dlc']['enabled_source'] or 'not read (no --user-dir)'}",
             f"- files exported: {m['file_count']}", "",
             f"## Byte comparison with pinned {c['baseline_version']} (not a mechanics assessment)",
             f"- unchanged: {c['unchanged']}; changed: {len(c['changed'])}; added: {len(c['added_in_install'])}; "
             f"missing from install: {len(c['missing_from_install'])}; outside baseline scope: {len(c['not_in_baseline_scope'])}", "",
             "A new export is not support for a new version: nothing here establishes that any calculator, lab or evidence "
             "transfers to this version (see V02b/V02c).", "",
             "## Five levels", "- static validation: this report was produced from file bytes only",
             "- installation / in-game execution / evidence collection / model validation: not applicable to this tool"]
    return "\n".join(lines) + "\n"


# ----------------------------------------------------------------------------------------------- verify / fetch
def verify_export(zip_path: Path, manifest: dict | None = None) -> list[str]:
    problems: list[str] = []
    with zipfile.ZipFile(zip_path) as z:
        names = {i.filename for i in z.infolist() if not i.filename.endswith("/")}
        if manifest is None:
            if EXPORT_MANIFEST_NAME not in names:
                return [f"{EXPORT_MANIFEST_NAME} missing from export"]
            manifest = json.loads(z.read(EXPORT_MANIFEST_NAME))
        want = manifest["files"]
        for p in sorted(set(want) - names):
            problems.append(f"missing member {p}")
        for p in sorted(names - set(want) - {EXPORT_MANIFEST_NAME}):
            problems.append(f"unlisted member {p}")
        for p in sorted(set(want) & names):
            data = z.read(p)
            if len(data) != want[p]["size"] or sha256_bytes(data) != want[p]["sha256"]:
                problems.append(f"hash/size mismatch {p}")
    storage = manifest.get("storage")
    if storage and storage.get("asset_sha256") and sha256_file(zip_path) != storage["asset_sha256"]:
        problems.append("zip SHA-256 differs from manifest storage.asset_sha256")
    return problems


def fetch_export(manifest: dict, dest: Path, run=subprocess.run) -> Path:
    """Download the release asset named in the manifest with ``gh api`` and verify its SHA-256 (fail closed)."""
    st = manifest.get("storage") or {}
    for k in ("repository", "release_tag", "asset_name", "asset_sha256"):
        if not st.get(k):
            raise ImportError_(f"manifest storage.{k} missing; this manifest does not point at a published export")
    rel = run(["gh", "api", f"repos/{st['repository']}/releases/tags/{st['release_tag']}"], capture_output=True, check=False)
    if rel.returncode != 0:
        raise ImportError_("gh api could not read the release (is the private repository shared with this account?): "
                           + rel.stderr.decode("utf-8", "replace")[:300])
    assets = json.loads(rel.stdout).get("assets", [])
    match = [a for a in assets if a.get("name") == st["asset_name"]]
    if len(match) != 1:
        raise ImportError_(f"release {st['release_tag']} has {len(match)} assets named {st['asset_name']}")
    dl = run(["gh", "api", "-H", "Accept: application/octet-stream",
              f"repos/{st['repository']}/releases/assets/{match[0]['id']}"], capture_output=True, check=False)
    if dl.returncode != 0:
        raise ImportError_("asset download failed: " + dl.stderr.decode("utf-8", "replace")[:300])
    if sha256_bytes(dl.stdout) != st["asset_sha256"]:
        raise ImportError_("downloaded asset SHA-256 does not match the manifest; file discarded")
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / st["asset_name"]
    out.write_bytes(dl.stdout)
    return out


# ----------------------------------------------------------------------------------------------- CLI
def _pick_install(arg: str | None) -> Path:
    if arg:
        return Path(arg)
    c = candidate_installs()
    if not c:
        raise ImportError_("no HOI4 install found; pass the folder that contains hoi4.exe, or set HOI4_INSTALL")
    print(f"using install {c[0]['path']} (found via {c[0]['source']})", file=sys.stderr)
    return Path(c[0]["path"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="import_hoi4.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("detect", "import"):
        p = sub.add_parser(name)
        p.add_argument("install", nargs="?", help="folder containing hoi4.exe (default: Steam detection)")
        p.add_argument("--checksum")
        p.add_argument("--version", help="override only if detection failed and you are sure")
        p.add_argument("--user-dir", help="Documents/Paradox Interactive/Hearts of Iron IV (reads dlc_load.json only)")
        p.add_argument("--exe-file-version", help="passed by the PowerShell wrapper")
        if name == "import":
            p.add_argument("--out", default="hoi4_export")
    v = sub.add_parser("verify")
    v.add_argument("zip")
    v.add_argument("--manifest")
    f = sub.add_parser("fetch")
    f.add_argument("manifest")
    f.add_argument("--dest", default="gamedata_downloads")
    b = sub.add_parser("baseline")
    b.add_argument("--out", default=str(BASELINE_MANIFEST))
    a = ap.parse_args(argv)
    try:
        if a.cmd == "detect":
            inst = _pick_install(a.install)
            det = detect_version(inst, a.checksum, a.version, a.exe_file_version)
            det["dlc"] = detect_dlc(inst, Path(a.user_dir) if a.user_dir else None)
            print(json.dumps(det, indent=1))
            return 0 if det["version"] else 2
        if a.cmd == "import":
            inst = _pick_install(a.install)
            r = build_export(inst, Path(a.out), checksum=a.checksum, version=a.version,
                             user_dir=Path(a.user_dir) if a.user_dir else None, exe_file_version=a.exe_file_version)
            m = r["manifest_data"]
            print(f"version {m['game_version']} checksum {m['build_checksum']}; {m['file_count']} files")
            print(f"zip: {r['zip']}\nmanifest: {r['manifest']}\nreport: {r['report']}")
            for w in m["version_detection"]["warnings"]:
                print("WARNING:", w)
            return 0
        if a.cmd == "verify":
            man = json.loads(Path(a.manifest).read_text(encoding="utf-8")) if a.manifest else None
            problems = verify_export(Path(a.zip), man)
            print("\n".join(problems) if problems else "VERIFY_OK")
            return 1 if problems else 0
        if a.cmd == "fetch":
            out = fetch_export(json.loads(Path(a.manifest).read_text(encoding="utf-8")), Path(a.dest))
            print(f"downloaded and verified {out}")
            return 0
        if a.cmd == "baseline":
            m = build_baseline_manifest()
            Path(a.out).parent.mkdir(parents=True, exist_ok=True)
            Path(a.out).write_text(dump_manifest(m), encoding="utf-8")
            print(f"wrote {a.out} ({m['file_count']} files)")
            return 0
    except ImportError_ as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
