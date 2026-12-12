"""Start equipment stockpiles of a tag (PLANNING_APPROXIMATION; X084).

Reads ``add_equipment_to_stockpile`` blocks (type, amount, optional variant_name / producer) from the tag's
``history/countries`` file(s) under the same history semantics as ``country_start`` (undated entries, then dated
blocks up to ``--date``; DLC-gated branches evaluated only under a declared ``--dlc`` set) and from the
order-of-battle files that history selects (``start_oob``, X065). Each entry's ``type`` is mapped to a
production-table equipment archetype where it is an equipment id of the compiled game data; entries that cannot
be mapped, amounts that are not plain numbers and blocks inside an unevaluated condition are listed UNRESOLVED
with their source line and never dropped.

Rule against double counting (named): stockpile units are counted as spare equipment IN ADDITION to planned
production; equipment of the start divisions (X065) is neither read from nor deducted from the stockpile, so no
stockpile unit is counted as a division's equipment twice by this tool. Whether the game draws the start
divisions' equipment from this stockpile is UNRESOLVED. Read-only on the pinned game files; never exactness
evidence. Nothing here is specific to a country.

CLI:  python -m tools.approx.start_stockpile --tag <TAG> [--dlc NAME ... | --dlc none|all] [--date 1936.1.1]
          [--format text|json]
Other tools accept ``--no-start-stockpile`` (anywhere on the command line) to leave the stockpile out, which
reproduces their earlier results exactly.
"""
from __future__ import annotations

import argparse
import json
import math
import sys

from tools.approx import country_start as cs
from tools.approx import start_oob as so
from tools.approx.clausewitz import first_scalar, open_pinned, parse_text, read_member

SCHEMA = "start_stockpile/1"
CLASSIFICATION = "PLANNING_APPROXIMATION"
KEY = "add_equipment_to_stockpile"
FLAG = "--no-start-stockpile"

SIMPLIFICATIONS = [
    "Only add_equipment_to_stockpile blocks are read; equipment variants (variant_name) of one type are summed "
    "under that type's archetype, so variant quality is not kept.",
    "Stockpile units are counted in addition to planned production; equipment of the start divisions (X065) is not "
    "deducted from the stockpile and is not read from it (no unit is counted twice by this tool).",
    "The stockpile at the start date is counted as if still available at the war date: use or losses in between are "
    "not modelled.",
]
ALWAYS_UNRESOLVED = [
    "whether the game draws the start divisions' equipment from this stockpile",
    "stockpile changes after the start date (focuses, events, trade, combat losses)",
]

_enabled = True
_memo = {}


class StartStockpileError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def tagged(value, status, note=None):
    return cs.tagged(value, status, note)


def enabled():
    return _enabled


def set_enabled(on):
    global _enabled
    _enabled = bool(on)


def consume_flag(argv):
    """Return argv (None = sys.argv[1:]) without ``--no-start-stockpile``; the stockpile is disabled when it was present."""
    args = list(sys.argv[1:] if argv is None else argv)
    set_enabled(FLAG not in args)  # every command-line run starts from its own flag, never from an earlier run
    return [x for x in args if x != FLAG]


def add_cli(ap):
    """M016: ``--no-start-stockpile`` as a real option, so ``--config`` / ``--write-config`` record it."""
    ap.add_argument(FLAG, action="store_true",
                    help="leave the start equipment stockpile (X084) out; recorded in a saved plan configuration "
                         "(no effect with --save, whose observed stockpile is used)")


def apply_args(args):
    """Set the stockpile choice of this run from the parsed options (every run starts from its own options)."""
    set_enabled(not args.no_start_stockpile)


def _num(s):
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v >= 0 else None


def _entry(e, file, date):
    body = e["value"]
    typ = first_scalar(body, "type")
    raw = first_scalar(body, "amount")
    return {"type": typ, "amount_text": raw, "amount": _num(raw), "variant_name": first_scalar(body, "variant_name"),
            "producer": first_scalar(body, "producer"), "file": file, "line": e["line"], "date": date,
            "source": f"{file}:{e['line']}"}


def _find(items, ctx, file, date, out, unresolved):
    """Collect stockpile blocks from entries whose conditionals are expanded (recursively); skipped ones are listed."""
    skipped = []
    if ctx is not None:
        flat = [e for _, e in cs.expand_conditionals([(None, e) for e in items], ctx, skipped, [])]
    else:
        flat = []
        for e in items:
            if (e["key"] or "").lower() in cs.CONDITIONAL_KEYS and isinstance(e["value"], list):
                skipped.append({"line": e["line"], "key": e["key"], "conditions": cs._limit_summary(e["value"])})
            else:
                flat.append(e)
    if skipped:
        conditionals = so._blocks_by_line(items, {})
        for u in skipped:
            inner = conditionals.get((u["line"], u.get("key")), [])
            if so._contains(inner, {KEY}):
                unresolved.append({"file": file, "line": u["line"], "conditions": u.get("conditions", []),
                                   "reason": "stockpile entry inside an unevaluated condition"})
    for e in flat:
        if (e["key"] or "").lower() == KEY and isinstance(e["value"], list):
            out.append(_entry(e, file, date))
        elif isinstance(e["value"], list) and e["key"] is not None and (e["key"] or "").lower() not in cs.CONDITIONAL_KEYS:
            _find(e["value"], ctx, file, date, out, unresolved)


def read_entries(zf, tag, dlcs=None, date=cs.DEFAULT_DATE, game_rules=None):
    """(entries, unresolved rows, files read) for the tag."""
    try:
        d = cs.parse_date(date)
        ctx = cs.make_context(zf, dlcs, game_rules)
    except cs.CountryStartError as exc:
        raise StartStockpileError(str(exc)) from None
    out, unresolved, files = [], [], []
    try:
        chosen, sel_unresolved = so.select_files(zf, tag, d, ctx)
    except so.StartOobError as exc:
        raise StartStockpileError(str(exc)) from None
    for name in cs.country_files(zf, tag):
        files.append(name)
        block, errors = parse_text(read_member(zf, name))
        if errors:
            unresolved.append({"file": name, "line": None, "conditions": [], "reason": f"parse errors: {errors[:3]}"})
        applied, skipped, _ = cs.split_history(block, d, ctx, [])
        conditionals = so._blocks_by_line(block, {})
        for u in skipped:
            inner = conditionals.get((u["line"], u.get("key")))
            if inner is not None and so._contains(inner, {KEY}):
                unresolved.append({"file": name, "line": u["line"], "conditions": u.get("conditions", []),
                                   "reason": "stockpile entry inside an unevaluated condition"})
        for dstr, e in applied:
            if (e["key"] or "").lower() == KEY and isinstance(e["value"], list):
                out.append(_entry(e, name, dstr))
            elif isinstance(e["value"], list):
                _find(e["value"], ctx, name, dstr, out, unresolved)
    names = set(zf.namelist())
    seen = set()
    for kind in so.KINDS:
        for row in chosen[kind]:
            member = f"{so.UNITS_DIR}{row['oob']}.txt"
            if member in seen or member not in names:
                continue
            seen.add(member)
            files.append(member)
            block, errors = parse_text(read_member(zf, member))
            if errors:
                unresolved.append({"file": member, "line": None, "conditions": [],
                                   "reason": f"parse errors: {errors[:3]}"})
            _find(block, ctx, member, None, out, unresolved)
    units_with_stock = [n for n in sorted(names) if n.startswith(so.UNITS_DIR) and n.endswith(".txt")
                        and KEY in read_member(zf, n) and n not in seen]
    for u in (sel_unresolved if units_with_stock else []):  # only matters if some unselected unit file holds one
        unresolved.append({"file": u["file"], "line": u["line"], "conditions": u["conditions"],
                           "reason": "order-of-battle file selection is unevaluated: its stockpile entries (if any) "
                                     "are unknown"})
    return out, unresolved, files


def _rows():
    from tools.approx.designer_bridge import load_compiled
    from tools.approx.production_table import equipment_rows
    return {r["id"]: r for r in equipment_rows(load_compiled()[0])}


def build_report(zf, tag, dlcs=None, date=cs.DEFAULT_DATE, game_rules=None, rows=None):
    tag = tag.strip().upper()
    if not cs.TAG_KEY.match(tag):
        raise StartStockpileError(f"invalid tag {tag!r}")
    entries, unres, files = read_entries(zf, tag, dlcs, date, game_rules)
    if rows is None and entries:
        rows = _rows()
    by_arch, by_type, mapped, unmapped = {}, {}, [], []
    for en in entries:
        if en["type"] is None or en["amount"] is None:
            unmapped.append(dict(en, reason="missing type or amount is not a plain non-negative number"))
            continue
        row = rows.get(en["type"])
        arch = (en["type"] if row["is_archetype"] else row["archetype"]) if row else None
        if arch is None:
            unmapped.append(dict(en, reason="type is not an equipment id with a production-table archetype"))
            continue
        units = math.floor(en["amount"] + 1e-9)
        by_arch[arch] = by_arch.get(arch, 0) + units
        by_type[en["type"]] = by_type.get(en["type"], 0) + units
        mapped.append(dict(en, archetype=arch, units=units))
    unresolved = [tagged(u, "UNRESOLVED", u["reason"]) for u in unres]
    unresolved += [tagged(u, "UNRESOLVED", u["reason"]) for u in unmapped]
    unresolved += [tagged(x, "UNRESOLVED", "not modelled") for x in ALWAYS_UNRESOLVED]
    complete = not unres and not unmapped
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "tag": tag, "date": date,
        "declared_dlcs": None if dlcs is None else sorted(cs.make_context(zf, dlcs, game_rules)[0] or ()),
        "simplifications": tagged(SIMPLIFICATIONS, "APPROXIMATED"),
        "files_read": files,
        "entries": mapped,
        "by_archetype": tagged(by_arch, "SOURCE_DERIVED" if complete else "UNRESOLVED",
                               "sum of mapped entries by production-table archetype"
                               + ("" if complete else "; an unmapped or unevaluated entry could add to it")),
        "by_type": by_type,
        "unmapped": unmapped,
        "unresolved": unresolved,
    }


def cached_report(zf, tag, dlcs=None):
    """Memoised build_report(zf, tag, dlcs) for optimiser loops."""
    key = (id(zf), tag.strip().upper(), None if dlcs is None else tuple(dlcs))
    if key not in _memo:
        _memo[key] = build_report(zf, tag, dlcs)
    return _memo[key]


def render_text(rep):
    L = [f"{rep['classification']} start equipment stockpile: {rep['tag']} at {rep['date']} (not exactness "
         f"evidence; schema {rep['schema']})",
         f"  declared DLC set: {'not declared' if rep['declared_dlcs'] is None else rep['declared_dlcs'] or 'none'}",
         "  files: " + (", ".join(rep["files_read"]) or "none"),
         f"  by archetype [{rep['by_archetype']['status']}]: {rep['by_archetype']['value'] or 'none'}"]
    for e in rep["entries"]:
        L.append(f"    {e['type']} x{e['units']} -> {e['archetype']}"
                 + (f" ({e['variant_name']})" if e["variant_name"] else "") + f" [{e['source']}]")
    for u in rep["unresolved"]:
        v = u["value"]
        L.append(f"  [UNRESOLVED] {v if isinstance(v, str) else (v.get('source') or v.get('file'))}: "
                 f"{u.get('note', '')}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Start equipment stockpile of a tag (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--date", default=cs.DEFAULT_DATE)
    ap.add_argument("--dlc", nargs="*", default=None)
    ap.add_argument("--game-rule", action="append", default=[])
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--zip", default=None)
    from tools.approx import cache
    a = ap.parse_args(cache.consume_no_cache(argv))
    from tools.approx.designer_bridge import DesignerBridgeError
    try:
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.dlc, a.date, a.game_rule)
    except (StartStockpileError, DesignerBridgeError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
