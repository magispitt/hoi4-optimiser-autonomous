"""Compare two HOI4 game-data sets and report what a version change touches (V02c). Standard library only; static.

    python3 tools/gamedata/diff_versions.py OLD NEW [--format markdown|json] [--out BASENAME] [--no-values]

OLD and NEW are each a registered version (registry.json), an export zip from import_hoi4.py, the pinned archive or
an install-shaped directory. Only read-set files (what the project reads) are compared; nothing is written inside
either input. A changed area means the game files differ, not that a model is wrong; an unchanged area does not prove
that the executable behaves the same.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, Path(__file__).parent):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import import_hoi4 as imp  # noqa: E402
import registry  # noqa: E402
from tools.approx import clausewitz  # noqa: E402

SCHEMA = "hoi4_version_diff/1"
# First matching prefix wins.
AREAS = [
    ("defines", ("common/defines",)),
    ("tank_air_ship_modules", ("common/units/equipment/modules",)),
    ("equipment_and_battalions", ("common/units", "common/equipment_groups")),
    ("technologies", ("common/technologies", "common/technology_tags")),
    ("doctrines", ("common/doctrines",)),
    ("tactics", ("common/combat_tactics",)),
    ("terrain", ("common/terrain", "map/terrain")),
    ("focuses_and_decisions", ("common/national_focus", "common/decisions", "events")),
    ("ideas_laws_modifiers", ("common/ideas", "common/modifiers", "common/dynamic_modifiers", "common/opinion_modifiers")),
    ("industry", ("common/buildings", "common/resources", "common/state_category",
                  "common/military_industrial_organization")),
    ("order_of_battle", ("history/units",)),
    ("history", ("history",)),
    ("map_and_logistics", ("map",)),
    ("localisation", ("localisation",)),
    ("interface", ("interface",)),
    ("other", ("",)),
]
NOT_IN_GAME_FILES = {"save_structure": "NOT_AVAILABLE: save layout is not described by game files; compare real saves"}
SCRIPT_SUFFIXES = (".txt", ".lua")
WRAPPERS = {"sub_units", "equipments", "equipment_modules", "technologies", "focus_tree", "ideas", "NDefines"}
ID_LABEL_KEYS = {"focus", "shared_focus", "joint_focus", "country_event", "news_event", "state_event", "state",
                 "division_template"}
SCRIPTED_KEYS = {"allowed", "allowed_civil_war", "available", "visible", "bypass", "cancel", "trigger", "effect",
                 "immediate", "option", "completion_reward", "select_effect", "complete_effect", "remove_effect",
                 "timeout_effect", "cancel_effect", "on_add", "on_remove", "on_research_complete", "ai_will_do",
                 "limit", "if", "else_if", "else", "activation", "allow", "allow_branch", "mutually_exclusive",
                 "prerequisite", "do_effect", "hidden_effect", "on_actions"}
SCRIPTED_PREFIXES = ("common/scripted_", "common/on_actions", "events")


def area_of(path: str) -> str:
    for name, prefixes in AREAS:
        if any(p == "" or path == p or path.startswith((p + "/", p + ".")) for p in prefixes):
            return name
    return "other"


# ------------------------------------------------------------------------------------------------ loading
def load(spec: str, rs: dict, reg: dict | None = None) -> tuple[dict[str, bytes], dict]:
    """(canonical install-relative path -> bytes, description) for a version, zip or directory."""
    path = Path(spec)
    described = {"input": spec}
    if not path.exists():
        path = registry.resolve_zip(spec, reg)
        described["registered_version"] = spec
    files: dict[str, bytes] = {}
    if path.is_dir():
        for rel in imp.select_files(path, rs):
            files[rel] = (path / rel).read_bytes()
    else:
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                name = info.filename
                if name.endswith("/") or name == imp.EXPORT_MANIFEST_NAME:
                    continue
                for src, dst in imp.BASELINE_ZIP_LAYOUT.items():
                    if name.startswith(src):
                        name = dst + name[len(src):]
                if imp.in_read_set(name, rs):
                    files[name] = z.read(info)
            if imp.EXPORT_MANIFEST_NAME in z.namelist():
                described["manifest_game_version"] = json.loads(z.read(imp.EXPORT_MANIFEST_NAME)).get("game_version")
    if not files:
        raise registry.VersionError(f"{spec}: no read-set game files found")
    h = hashlib.sha256()
    for p in sorted(files):
        h.update(f"{p}\0{hashlib.sha256(files[p]).hexdigest()}\n".encode())
    described.update(file_count=len(files), content_digest=h.hexdigest())
    return files, described


# ------------------------------------------------------------------------------------------------ parsing
def parse(path: str, data: bytes):
    """Parsed tree, or None when the file cannot be parsed (the caller must then say UNPARSED, never 'unchanged')."""
    text = data.decode("utf-8-sig", errors="replace")
    if path.endswith(".lua"):
        text = re.sub(r"--\[\[.*?\]\]", " ", text, flags=re.S)
        text = re.sub(r"--[^\n]*", "", text).replace(",", " ").replace(";", " ")
    tree, errors = clausewitz.parse_text(text)
    return None if errors else tree


def shape(tree):
    """The tree without line numbers."""
    return [(e["key"], e["op"], shape(e["value"]) if isinstance(e["value"], list) else e["value"]) for e in tree]


def flatten(tree, prefix, out):
    """key path (tuple) -> list of values in order. Blocks with an id/name are labelled by it, others by position."""
    seen: dict[str, int] = {}
    for e in tree:
        key, value = e["key"], e["value"]
        if key is None and not isinstance(value, list):
            out.setdefault(prefix + ("[items]",), []).append(value)
            continue
        label = key if key is not None else "[]"
        if isinstance(value, list):
            ident = None
            if key in ID_LABEL_KEYS:
                ident = clausewitz.first_scalar(value, "id") or clausewitz.first_scalar(value, "name")
            if ident is not None:
                label = f"{key}[{ident}]"
            else:
                n = seen.get(label, 0)
                seen[label] = n + 1
                if n:
                    label = f"{label}[{n}]"
            out.setdefault(prefix + (label, "{}"), []).append("")
            flatten(value, prefix + (label,), out)
        else:
            out.setdefault(prefix + (label,), []).append(value if e["op"] in (None, "=") else f"{e['op']} {value}")


def definition_of(keys: tuple) -> str:
    """The definition a key path belongs to: descend through container keys to the first named object."""
    parts = []
    for i, k in enumerate(keys):
        if k == "{}":
            break
        parts.append(k)
        container = k in WRAPPERS or (i and keys[i - 1] in ("ideas", "NDefines"))
        if not container:
            break
    return ".".join(parts)


def _number(values):
    if len(values) != 1:
        return None
    try:
        return float(values[0])
    except ValueError:
        return None


def _scripted(path_hint: str, keys: tuple) -> bool:
    if path_hint.startswith(SCRIPTED_PREFIXES):
        return True
    return any(k.split("[")[0] in SCRIPTED_KEYS or k.startswith("on_") for k in keys if k != "{}")


# ------------------------------------------------------------------------------------------------ diff
def diff_area(old: dict[str, bytes], new: dict[str, bytes], paths: list[str]) -> dict:
    """paths: the files of one area that were added, removed or differ in bytes."""
    result = {"files_added": [p for p in paths if p not in old], "files_removed": [p for p in paths if p not in new],
              "files_changed": [p for p in paths if p in old and p in new], "comment_or_whitespace_only": [],
              "unparsed_files": [], "reordered_or_moved_only": False, "ids_added": [], "ids_removed": [],
              "numeric": [], "value": [], "structural": [], "scripted": []}
    flat = [{}, {}]
    origin: dict[tuple, str] = {}
    for p in paths:
        is_script = p.endswith(SCRIPT_SUFFIXES) and not p.startswith("localisation/")
        trees = [parse(p, side[p]) if p in side and is_script else None for side in (old, new)]
        if any(p in side and trees[i] is None for i, side in enumerate((old, new))):
            result["unparsed_files"].append(p)  # not parsed on one side: compared by bytes only
            continue
        if p in old and p in new and shape(trees[0]) == shape(trees[1]):
            result["comment_or_whitespace_only"].append(p)
            continue
        # history files have no top-level object of their own: the file name is the id
        prefix = (Path(p).stem,) if p.startswith(("history/countries", "history/units")) else ()
        for i, tree in enumerate(trees):
            if tree is not None:
                one: dict = {}
                flatten(tree, prefix, one)
                for k, v in one.items():
                    flat[i].setdefault(k, []).extend(v)
                    origin[k] = p
    ids = [{definition_of(k) for k in side} for side in flat]
    result["ids_added"] = sorted(ids[1] - ids[0])
    result["ids_removed"] = sorted(ids[0] - ids[1])
    whole = set(result["ids_added"]) | set(result["ids_removed"])
    for keys in sorted(set(flat[0]) | set(flat[1])):
        a, b = flat[0].get(keys), flat[1].get(keys)
        if a == b or definition_of(keys) in whole:
            continue
        item = {"id": definition_of(keys), "key": ".".join(k for k in keys if k != "{}"), "old": a, "new": b,
                "file": origin[keys]}
        if _scripted(origin[keys], keys):
            result["scripted"].append(item)
        elif a is None or b is None or keys[-1] == "{}":
            result["structural"].append(item)
        elif _number(a) is not None and _number(b) is not None:
            if _number(a) != _number(b):
                result["numeric"].append(item)
        else:
            result["value"].append(item)
    semantic = any(result[k] for k in ("ids_added", "ids_removed", "numeric", "value", "structural", "scripted"))
    parsed_diff = [p for p in paths if p not in result["unparsed_files"] + result["comment_or_whitespace_only"]]
    result["reordered_or_moved_only"] = bool(parsed_diff) and not semantic
    return result


def evidence_status(entry: dict | None, present: bool) -> str:
    if not present:
        return "NOT_COMPARED"
    if entry is None or set(entry["comment_or_whitespace_only"]) == set(
            entry["files_added"] + entry["files_removed"] + entry["files_changed"]):
        return "POSSIBLY_TRANSFERABLE"
    return "VERSION_INCOMPATIBLE"


def diff(old: dict[str, bytes], new: dict[str, bytes]) -> dict:
    changed = sorted(p for p in set(old) | set(new) if old.get(p) != new.get(p))
    by_area: dict[str, list[str]] = {}
    for p in changed:
        by_area.setdefault(area_of(p), []).append(p)
    present = {area_of(p) for p in old} & {area_of(p) for p in new}
    areas = {}
    for name, _ in AREAS:
        d = diff_area(old, new, by_area[name]) if name in by_area else None
        areas[name] = {"evidence_from_old_version": evidence_status(d, name in present or d is not None), "diff": d}
    return {"changed_paths": changed, "areas": areas, "not_covered": NOT_IN_GAME_FILES}


# ------------------------------------------------------------------------------------------------ impact map
GAME_PATH = re.compile(r"^(common|history|map|events|interface|localisation)(/[A-Za-z0-9_.\-/]*)?$")
COMPILED_DATA = ROOT / "baseline" / "v089" / "project" / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt"
OPAQUE_MARKERS = ("PINNED_ZIP", "open_pinned", "HOI4 basic information.zip")


def scan_module(source: str) -> tuple[set[str], set[str], bool]:
    """(game paths named in string literals, imported module stems, opens the pinned archive)."""
    tree = ast.parse(source)
    docstrings = {id(n.body[0].value) for n in ast.walk(tree)
                  if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))
                  and n.body and isinstance(n.body[0], ast.Expr)}
    reads, imports = set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings:
            if GAME_PATH.match(n.value) and "/" in n.value:
                reads.add(n.value.rstrip("/"))
        elif isinstance(n, ast.Import):
            imports.update(a.name.split(".")[-1] for a in n.names)
        elif isinstance(n, ast.ImportFrom):
            if n.module:
                imports.add(n.module.split(".")[-1])
            imports.update(a.name for a in n.names)
    return reads, imports, any(m in source for m in OPAQUE_MARKERS)


def category(rel: str) -> str:
    stem = Path(rel).stem
    if stem.startswith("test_"):
        return "regression_fixtures"
    if stem.endswith(("_lab", "_lab_batch")):
        return "laboratories"
    if re.search(r"designs|rank|search|generator|force_design|production_plan|construction_plan", stem):
        return "optimizers"
    if re.search(r"plan|campaign|orchestrat|coalition|force_for_date", stem):
        return "planners"
    if re.search(r"designer|combat_adapter|designer_bridge", stem):
        return "certified_kernels_and_bridges"
    if rel.startswith("tools/validation"):
        return "validation_tools"
    return "calculators_and_other_tools"


def impact_map(root: Path = ROOT) -> dict[str, dict]:
    """module path -> {category, reads (transitive through imports), unknown_reads}."""
    modules = {}
    for top in ("tools", "workspace"):
        for f in sorted((root / top).rglob("*.py")):
            rel = f.relative_to(root).as_posix()
            if rel.startswith("tools/gamedata/"):
                continue  # the version tooling itself
            try:
                modules[rel] = scan_module(f.read_text(encoding="utf-8", errors="replace"))
            except SyntaxError:
                modules[rel] = (set(), set(), True)
    by_stem: dict[str, list[str]] = {}
    for rel in modules:
        by_stem.setdefault(Path(rel).stem, []).append(rel)
    compiled: set[str] = set()
    cpath = root / COMPILED_DATA.relative_to(ROOT)
    if cpath.is_file():
        compiled = set(re.findall(r'"path":"((?:common|history|map)/[^"]+)"', cpath.read_text(encoding="utf-8")
                                  .replace('": "', '":"')))
    out = {}
    for rel in modules:
        reads, opaque, todo, done = set(), False, [rel], set()
        while todo:
            m = todo.pop()
            if m in done:
                continue
            done.add(m)
            r, imports, pinned = modules[m]
            reads |= r
            opaque |= pinned
            if Path(m).stem == "designer_bridge":
                reads |= compiled
                continue  # the certified bundle's inputs are exactly its compiled-data provenance
            for name in imports:
                todo.extend(by_stem.get(name, []))
        unknown = opaque and not reads  # opens the archive but no path is visible anywhere in its imports
        if reads or unknown:
            out[rel] = {"category": category(rel), "reads": sorted(reads), "unknown_reads": unknown}
    for f in sorted((root / "tools" / "validation" / "experiments").glob("*.json")):
        text = f.read_text(encoding="utf-8")
        labs = [rel for rel, m in out.items() if m["category"] == "laboratories" and Path(rel).stem in text]
        out[f.relative_to(root).as_posix()] = {
            "category": "validation_experiments", "reads": sorted({r for l in labs for r in out[l]["reads"]}),
            "unknown_reads": not labs or any(out[l]["unknown_reads"] for l in labs)}
    return out


def impact(changed_paths: list[str], mapping: dict[str, dict]) -> dict:
    affected: dict[str, list] = {}
    for name, m in sorted(mapping.items()):
        hits = [p for p in changed_paths if any(p == r or p.startswith(r + "/") for r in m["reads"])]
        if hits or (m["unknown_reads"] and changed_paths):
            affected.setdefault(m["category"], []).append(
                {"name": name, "because": "CHANGED_FILE_READ" if hits else "READS_UNKNOWN_ASSUMED_AFFECTED",
                 "files": hits[:5], "file_hits": len(hits)})
    tests = [a["name"] for a in affected.get("regression_fixtures", [])]
    return {"affected": affected, "tests_to_repeat": tests,
            "method": "static: game paths named in string literals, followed through imports; certified bridge inputs "
                      "from the compiled-data provenance. Paths built at run time can be missed."}


# ------------------------------------------------------------------------------------------------ output
BUCKETS = ("ids_added", "ids_removed", "numeric", "value", "structural", "scripted")


def markdown(report: dict, limit: int = 15) -> str:
    out = ["# Game-data version diff", "",
           f"Old: `{report['old']['input']}` ({report['old']['file_count']} files)  ",
           f"New: `{report['new']['input']}` ({report['new']['file_count']} files)  ",
           "Static file comparison only: nothing was run in HOI4 and no model was validated.", "",
           "| Area | Files +/-/changed | ids +/- | numeric | value | structural | scripted | Old-version evidence |",
           "|---|---|---|---|---|---|---|---|"]
    for name, a in report["areas"].items():
        d = a["diff"]
        cells = ["0", "0", "0", "0", "0", "0"] if d is None else [
            f"{len(d['files_added'])}/{len(d['files_removed'])}/{len(d['files_changed'])}",
            f"{len(d['ids_added'])}/{len(d['ids_removed'])}", *(str(len(d[k])) for k in BUCKETS[2:])]
        out.append(f"| {name} | {' | '.join(cells)} | {a['evidence_from_old_version']} |")
    out += ["", *(f"- {k}: {v}" for k, v in report["not_covered"].items())]
    for name, a in report["areas"].items():
        d = a["diff"]
        if d is None:
            continue
        out += ["", f"## {name}"]
        if d["comment_or_whitespace_only"]:
            out.append(f"- comment/whitespace only: {len(d['comment_or_whitespace_only'])} file(s)")
        if d["unparsed_files"]:
            out.append("- UNPARSED (bytes differ, content not compared): " + ", ".join(d["unparsed_files"][:limit]))
        if d["reordered_or_moved_only"]:
            out.append("- parsed values are equal but order or file differs; order can matter in scripts")
        for bucket in BUCKETS:
            for item in d[bucket][:limit]:
                if isinstance(item, str):
                    out.append(f"- {bucket}: `{item}`")
                elif "old" in item:
                    out.append(f"- {bucket}: `{item['key']}` {item['old']} -> {item['new']}")
                else:
                    out.append(f"- {bucket}: `{item['key']}`")
            if len(d[bucket]) > limit:
                out.append(f"- {bucket}: ... {len(d[bucket]) - limit} more (see JSON)")
    out += ["", "## Affected tools and tests", report["impact"]["method"]]
    for cat, items in sorted(report["impact"]["affected"].items()):
        hit = [i["name"] for i in items if i["because"] == "CHANGED_FILE_READ"]
        unknown = [i["name"] for i in items if i["because"] != "CHANGED_FILE_READ"]
        out += ["", f"### {cat}: {len(hit)} read a changed file, {len(unknown)} assumed affected (reads unknown)"]
        out += [f"- `{n}`" for n in hit[:limit * 2]]
        if len(hit) > limit * 2:
            out.append(f"- ... {len(hit) - limit * 2} more (see JSON)")
    return "\n".join(out) + "\n"


def strip_values(report: dict) -> None:
    for a in report["areas"].values():
        for bucket in BUCKETS[2:]:
            for item in (a["diff"] or {}).get(bucket, []):
                item.pop("old", None)
                item.pop("new", None)


def build_report(old_spec: str, new_spec: str, reg: dict | None = None, mapping: dict | None = None) -> dict:
    rs = imp.load_read_set()
    old, old_d = load(old_spec, rs, reg)
    new, new_d = load(new_spec, rs, reg)
    report = {"schema": SCHEMA, "old": old_d, "new": new_d, **diff(old, new)}
    report["impact"] = impact(report["changed_paths"], impact_map() if mapping is None else mapping)
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("--format", choices=("markdown", "json"), default="markdown")
    ap.add_argument("--out", help="write BASENAME.md and BASENAME.json instead of printing")
    ap.add_argument("--no-values", action="store_true",
                    help="omit game values (use for any report on a private export that will be committed)")
    args = ap.parse_args(argv)
    try:
        report = build_report(args.old, args.new)
    except (registry.VersionError, imp.ImportError_, OSError, zipfile.BadZipFile) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    if args.no_values:
        strip_values(report)
    text = json.dumps(report, indent=1, sort_keys=True) + "\n"
    if args.out:
        Path(args.out + ".json").write_text(text, encoding="utf-8")
        Path(args.out + ".md").write_text(markdown(report), encoding="utf-8")
        print(f"wrote {args.out}.md and {args.out}.json")
    else:
        sys.stdout.write(text if args.format == "json" else markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
