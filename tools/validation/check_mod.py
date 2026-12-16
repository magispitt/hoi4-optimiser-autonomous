"""V01b: static checker for a generated testing mod (brace balance, descriptor fields, known effect/trigger names).

Static validation only (V01 level 1). It cannot tell whether HOI4 accepts the mod. Known names come from
FEASIBILITY.md verdicts VERIFIED_IN_FILES; the test-suite verifies each against the pinned archive.

CLI: python tools/validation/check_mod.py OUT_DIR   (exit 0 = STATIC_CHECKED, 1 = problems)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REQUIRED_DESCRIPTOR = ("version", "name", "supported_version")
STRUCTURAL = {"on_actions", "on_startup", "effect", "equipment", "type", "creator", "requested_factories", "progress",
              "tags"}
KNOWN_EFFECTS = {"log", "add_equipment_production", "set_variable", "add_to_variable", "declare_war_on", "load_oob",
                 "delete_unit_template_and_units"}
# keys of those effects' blocks, and of the order-of-battle files under history/units (LAND experiments)
STRUCTURAL |= {"target", "division_template", "disband"}
OOB_KEYS = {"division_template", "name", "regiments", "infantry", "x", "y", "units", "division", "location",
            "start_experience_factor", "start_equipment_factor"}
MOD_DIR = "hoi4_optimiser_validation"


def strip_comments(text: str) -> str:
    out = []
    for line in text.splitlines():
        q = False
        for i, c in enumerate(line):
            if c == '"':
                q = not q
            elif c == "#" and not q:
                line = line[:i]
                break
        out.append(line)
    return "\n".join(out)


def check_script(text: str, tags: set[str], extra: set[str] = frozenset()) -> list[str]:
    body = strip_comments(text)
    problems = []
    depth = 0
    for ch in re.sub(r'"[^"]*"', '""', body):
        depth += ch == "{"
        depth -= ch == "}"
        if depth < 0:
            problems.append("closing brace without opening brace")
            break
    if depth > 0:
        problems.append(f"{depth} unclosed brace(s)")
    allowed_vars = set(re.findall(r"set_variable = \{ (\w+) =", body))
    country_tags = set(tags)
    for key in re.findall(r"(?m)^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=", re.sub(r'"[^"]*"', '""', body)):
        if key in extra or key in STRUCTURAL or key in KNOWN_EFFECTS or key in allowed_vars or key in country_tags:
            continue
        if re.fullmatch(r"on_daily_[A-Z][A-Z0-9]{2}", key):
            continue
        problems.append(f"unknown key {key!r} (not a verified name; add it to the feasibility study first)")
    return problems


def check_mod(out_dir: Path) -> list[str]:
    problems: list[str] = []
    root = out_dir / MOD_DIR
    desc = root / "descriptor.mod"
    outer = out_dir / f"{MOD_DIR}.mod"
    for p in (desc, outer):
        if not p.is_file():
            problems.append(f"missing {p.name}")
            continue
        text = p.read_text(encoding="utf-8")
        for key in REQUIRED_DESCRIPTOR:
            if not re.search(rf'(?m)^{key}="[^"]+"\s*$', text):
                problems.append(f"{p.name}: missing or empty {key}")
        if p is outer and not re.search(rf'(?m)^path="mod/{MOD_DIR}"\s*$', text):
            problems.append(f"{p.name}: path must be mod/{MOD_DIR}")
        if not re.search(r"supported_version=\"\d+\.\d+\.\*\"", text):
            problems.append(f"{p.name}: supported_version must look like 1.19.*")
    mf = root / "MOD_MANIFEST.json"
    tags = set()
    if mf.is_file():
        m = json.loads(mf.read_text(encoding="utf-8"))
        import hashlib
        for rel, digest in m["files"].items():
            f = root / rel
            if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != digest:
                problems.append(f"manifest mismatch for {rel}")
    else:
        problems.append("missing MOD_MANIFEST.json")
    scripts = list((root / "common").rglob("*.txt")) if (root / "common").is_dir() else []
    if not scripts:
        problems.append("no script files under common/")
    for s in scripts:
        t = s.read_text(encoding="utf-8")
        tags |= set(re.findall(r"(?m)^\s*([A-Z][A-Z0-9]{2})\s*=\s*\{", strip_comments(t)))
    for s in scripts:
        problems += [f"{s.relative_to(root).as_posix()}: {x}" for x in check_script(s.read_text(encoding="utf-8"), tags)]
    for s in sorted((root / "history" / "units").glob("*.txt")):
        problems += [f"{s.relative_to(root).as_posix()}: {x}"
                     for x in check_script(s.read_text(encoding="utf-8"), set(), OOB_KEYS)]
    for name in set(re.findall(r'load_oob = "([^"]+)"', "".join(s.read_text(encoding="utf-8") for s in scripts))):
        if not (root / "history" / "units" / f"{name}.txt").is_file():
            problems.append(f"load_oob names a missing history/units/{name}.txt")
    for forbidden in ("defines", "units", "technologies"):
        if (root / "common" / forbidden).exists():
            problems.append(f"common/{forbidden} must not exist: the testing mod overrides no formulas")
    return problems


def main(argv=None) -> int:
    out = Path((argv or sys.argv[1:])[0])
    probs = check_mod(out)
    print("\n".join(probs) if probs else "STATIC_CHECKED (generated only; not installed, not run in HOI4)")
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
