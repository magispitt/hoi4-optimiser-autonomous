"""Doctrine and MIO stat modifiers: source-resolved index and matching (PLANNING_APPROXIMATION, X062).

Indexes, from the pinned zip, the stat modifiers each doctrine (``common/doctrines``: grand doctrines,
their milestones, subdoctrines and their rewards) and each military industrial organization trait
(``common/military_industrial_organization/organizations``) grants: stat, value, equipment or sub-unit
scope, file and line. For a tank / air / ship design or a division template (the same ``--design`` JSON
as ``design_techs``) it lists which of the selected modifiers match. Doctrines are not technologies in
the pinned 1.19.2 files: ``common/technologies`` holds no doctrine entries, so none are read from there.

Selection ids (user input, APPROXIMATED):
  doctrine: ``ID`` activation effects only; ``ID.REWARD`` a subdoctrine reward; ``ID.milestoneN`` a
  grand doctrine milestone; ``ID.*`` activation plus every reward / milestone;
  MIO: ``ORG`` initial trait only; ``ORG:TOKEN`` one trait; ``ORG:*`` initial trait plus every trait.

Not decided here (UNRESOLVED): ``allowed`` / ``available`` / ``visible`` triggers, grand doctrine and
subdoctrine exclusivity, mastery and XP costs, MIO trait parents, ordering, exclusivity and size
requirements. Effects, tactics, country, organization and unrecognised blocks are listed, never matched.
Modifiers are NOT stacked or applied (X063). The MIO ``include`` merge is a named approximation of the
organization documentation. Read-only; never feeds back into certified v0.89, frozen designers,
exact owners, evidence or audits; never exactness evidence; country-general.

CLI:  python -m tools.approx.stat_modifiers --tag <TAG> --date <D> [--doctrines ID ...] [--mio ID ...]
          [--design JSON|@FILE] [--kind tank|air|ship|division] [--format json|text]
"""
from __future__ import annotations

import argparse
import json
import re
import sys

from tools.approx.clausewitz import entries, first_scalar, open_pinned, parse_text, read_member
from tools.approx.design_techs import KINDS, DesignTechsError, design_parts
from tools.approx.tech_index import CLASSIFICATION, NUMBER

SCHEMA = "stat_modifiers/1"
GRAND = "common/doctrines/grand_doctrines/"
SUB = "common/doctrines/subdoctrines/"
MIO = "common/military_industrial_organization/organizations/"
GROUPS = "common/equipment_groups/"
UNITS = "common/units/"
EQUIPMENT = "common/units/equipment/"
MODULES = "common/units/equipment/modules/"
COUNTRY_TAGS = "common/country_tags/"
DATE = re.compile(r"\d{4}\.\d{1,2}\.\d{1,2}\Z")
# Keys of a doctrine body that are not activation effects.
DOCTRINE_META = {"folder", "track", "name", "description", "icon", "available", "visible", "xp_cost", "xp_type",
                 "ai_will_do", "tracks", "milestones", "rewards", "mastery", "max_track_rows", "max_track_columns",
                 "reward_gfx", "xor", "allow_in_multiple_tracks"}
MIO_BLOCKS = {"equipment_bonus": "equipment_stat", "production_bonus": "production_stat",
              "organization_modifier": "organization"}


class StatModifierError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def _files(zf, prefix):
    return sorted(n for n in zf.namelist() if n.startswith(prefix) and n.endswith(".txt"))


def _parsed(zf, prefix, errors, top_only=False):
    for name in _files(zf, prefix):
        if top_only and "/" in name[len(prefix):]:
            continue
        block, errs = parse_text(read_member(zf, name))
        errors.extend(f"{name}: {e}" for e in errs)
        yield name, block


def _bare(block):
    return [e["value"] for e in block if e["key"] is None and isinstance(e["value"], str)]


def _items(value):
    """A scalar or a bare-item list as a list of strings."""
    return _bare(value) if isinstance(value, list) else [value]


def unit_index(zf, errors):
    """{sub_unit: {"categories": set, "need": set}} from every common/units sub_units block."""
    out = {}
    for name, block in _parsed(zf, UNITS, errors, top_only=True):
        for top in entries(block, "sub_units"):
            for u in top["value"] if isinstance(top["value"], list) else []:
                if u["key"] is None or not isinstance(u["value"], list):
                    continue
                rec = out.setdefault(u["key"], {"categories": set(), "need": set()})
                for key, field in (("categories", "categories"), ("need", "need")):
                    for e in entries(u["value"], key):
                        if isinstance(e["value"], list):
                            rec[field].update(x["key"] or x["value"] for x in e["value"])
    return out


def equipment_index(zf, errors):
    """({equipment id: {"archetype", "types"}}, {module id: added types}, {group: members})."""
    equip, modules, groups = {}, {}, {}
    for name, block in _parsed(zf, EQUIPMENT, errors):
        key = "equipment_modules" if name.startswith(MODULES) else "equipments"
        for top in entries(block, key):
            for q in top["value"] if isinstance(top["value"], list) else []:
                if q["key"] is None or not isinstance(q["value"], list):
                    continue
                if key == "equipments":
                    types = [t for e in entries(q["value"], "type") for t in _items(e["value"])]
                    equip[q["key"]] = {"archetype": first_scalar(q["value"], "archetype"), "types": types}
                else:
                    modules[q["key"]] = [t for e in entries(q["value"], "add_equipment_type")
                                         for t in _items(e["value"])]
    for name, block in _parsed(zf, GROUPS, errors):
        for g in block:
            if g["key"] is None or not isinstance(g["value"], list):
                continue
            for e in entries(g["value"], "equipment_type"):
                groups.setdefault(g["key"], set()).update(_items(e["value"]))
    return equip, modules, groups


def _entry(source, ident, stat, value, scope_kind, scope, name, line, condition=None):
    numeric = isinstance(value, str) and bool(NUMBER.match(value))
    rec = {"source": source, "id": ident, "stat": stat, "value": float(value) if numeric else value,
           "scope_kind": scope_kind, "scope": list(scope), "file": name, "line": line,
           "tag": "SOURCE_DERIVED" if numeric else "UNRESOLVED"}
    if condition:
        rec["condition"] = condition
    return rec


def _doctrine_effects(ident, body, name, unit_keys, out, other):
    """Activation effects of one doctrine body, milestone or reward into ``out`` / ``other``."""
    for e in body:
        key, val = e["key"], e["value"]
        if key is None or key in DOCTRINE_META:
            continue
        if not isinstance(val, list):
            if NUMBER.match(val):
                out.append(_entry("doctrine", ident, key, val, "country", [], name, e["line"]))
            else:
                other.append({"id": ident, "key": key, "value": val, "file": name, "line": e["line"]})
        elif key == "modifiers":
            for m in val:
                if m["key"] and not isinstance(m["value"], list):
                    out.append(_entry("doctrine", ident, m["key"], m["value"], "country", [], name, m["line"]))
        elif key == "equipment_bonus":
            for g in val:
                for s in g["value"] if isinstance(g["value"], list) else []:
                    if s["key"] and s["key"] != "instant" and not isinstance(s["value"], list):
                        out.append(_entry("doctrine", ident, s["key"], s["value"], "equipment", [g["key"]],
                                          name, s["line"]))
        elif key in unit_keys:
            for s in val:
                if s["key"] is None:
                    continue
                if not isinstance(s["value"], list):
                    out.append(_entry("doctrine", ident, s["key"], s["value"], "sub_unit", [key], name, s["line"]))
                    continue
                if s["key"] == "battalion_mult":
                    other.append({"id": ident, "key": f"{key}.battalion_mult", "value": "{...}", "file": name,
                                  "line": s["line"]})
                    continue
                for t in s["value"]:  # terrain block inside a sub-unit block
                    if t["key"] and not isinstance(t["value"], list):
                        out.append(_entry("doctrine", ident, t["key"], t["value"], "sub_unit", [key], name,
                                          t["line"], condition=s["key"]))
        else:
            other.append({"id": ident, "key": key, "value": "{...}", "file": name, "line": e["line"]})


def doctrine_index(zf, units, errors):
    """{selection id: {"entries": [...], "other": [...], "file", "line", "children": [ids]}}."""
    unit_keys = set(units)
    for u in units.values():
        unit_keys |= u["categories"]
    out = {}

    def add(ident, body, name, line):
        if ident in out:
            errors.append(f"{name}:{line}: duplicate doctrine id {ident}")
            return
        rec = out[ident] = {"entries": [], "other": [], "file": name, "line": line, "children": []}
        _doctrine_effects(ident, body, name, unit_keys, rec["entries"], rec["other"])

    for prefix in (GRAND, SUB):
        for name, block in _parsed(zf, prefix, errors):
            for d in block:
                if d["key"] is None or d["key"].startswith("@") or not isinstance(d["value"], list):
                    continue
                add(d["key"], d["value"], name, d["line"])
                kids = []
                for ms in entries(d["value"], "milestones"):
                    blocks = [m for m in ms["value"] if isinstance(m["value"], list)]
                    kids += [(f"{d['key']}.milestone{i}", m) for i, m in enumerate(blocks, 1)]
                for rw in entries(d["value"], "rewards"):
                    blocks = [r for r in rw["value"] if isinstance(r["value"], list)]
                    kids += [(f"{d['key']}.{r['key'] or f'reward{i}'}", r) for i, r in enumerate(blocks, 1)]
                for ident, child in kids:
                    add(ident, child["value"], name, child["line"])
                    out[d["key"]]["children"].append(ident)
    return out


def _fields(body, name):
    """A trait body as {key: (entry, file)}; repeated keys keep the last."""
    return {e["key"]: (e, name) for e in body if e["key"] is not None}


def _raw_organizations(zf, errors):
    out = {}
    for name, block in _parsed(zf, MIO, errors):
        variables = {e["key"]: e["value"] for e in block
                     if e["key"] and e["key"].startswith("@") and not isinstance(e["value"], list)}
        for o in block:
            if o["key"] is None or o["key"].startswith("@") or not isinstance(o["value"], list):
                continue
            if o["key"] in out:
                errors.append(f"{name}:{o['line']}: duplicate organization {o['key']}")
                continue
            out[o["key"]] = {"body": o["value"], "file": name, "line": o["line"], "variables": variables}
    return out


def _resolve_org(oid, raw, done, errors, seen=()):
    """Merge ``include`` per the organization documentation (named approximation)."""
    if oid in done:
        return done[oid]
    if oid not in raw or oid in seen:
        errors.append(f"include of {oid!r} cannot be resolved")
        return None
    org, name, body = raw[oid], raw[oid]["file"], raw[oid]["body"]
    res = {"equipment_type": None, "initial": {}, "traits": {}, "file": name, "line": org["line"],
           "allowed_line": None, "variables": {}, "include": first_scalar(body, "include"), "unresolved": []}
    if res["include"]:
        base = _resolve_org(res["include"], raw, done, errors, seen + (oid,))
        if base is None:
            res["unresolved"].append(f"include {res['include']} not resolved")
        else:
            res["equipment_type"] = base["equipment_type"]
            res["variables"] = dict(base["variables"])
            res["initial"] = dict(base["initial"])
            res["traits"] = {k: dict(v) for k, v in base["traits"].items()}
    res["variables"][name] = org["variables"]
    for e in entries(body, "delete_included_values"):
        gone = _items(e["value"])
        if "initial_trait" in gone:
            res["initial"] = {}
        if "equipment_type" in gone:
            res["equipment_type"] = None
    for e in entries(body, "allowed"):
        res["allowed_line"] = e["line"]
    for e in entries(body, "equipment_type"):
        res["equipment_type"] = _items(e["value"])
    for e in entries(body, "initial_trait"):
        res["initial"].update(_fields(e["value"], name))
    for e in entries(body, "remove_trait"):
        for token in _items(e["value"]):
            res["traits"].pop(token, None)
    for kind in ("trait", "add_trait", "override_trait"):
        for e in entries(body, kind):
            token = first_scalar(e["value"], "token")
            if token is None:
                res["unresolved"].append(f"{kind} without token at {name}:{e['line']}")
                continue
            if kind == "override_trait":
                if token not in res["traits"]:
                    res["unresolved"].append(f"override of unknown trait {token} at {name}:{e['line']}")
                    continue
                for d in entries(e["value"], "delete_included_values"):
                    for key in _items(d["value"]):
                        res["traits"][token].pop(key, None)
                res["traits"][token].update(_fields(e["value"], name))
            else:
                res["traits"][token] = _fields(e["value"], name)
    done[oid] = res
    return res


def mio_index(zf, errors):
    raw, done = _raw_organizations(zf, errors), {}
    for oid in raw:
        _resolve_org(oid, raw, done, errors)
    return done


def mio_trait(org_id, org, token):
    """(entries, other) of one trait (``token`` None = the initial trait)."""
    fields = org["initial"] if token is None else org["traits"][token]
    ident = org_id if token is None else f"{org_id}:{token}"
    scope = org["equipment_type"] or []
    if "limit_to_equipment_type" in fields:
        scope = _items(fields["limit_to_equipment_type"][0]["value"])
    out, other = [], []
    for key, (e, name) in fields.items():
        if key in MIO_BLOCKS and isinstance(e["value"], list):
            kind = MIO_BLOCKS[key]
            for s in e["value"]:
                if s["key"] is None or isinstance(s["value"], list):
                    other.append({"id": ident, "key": key, "value": "{...}", "file": name, "line": s["line"]})
                    continue
                value = org["variables"].get(name, {}).get(s["value"], s["value"])  # same-file @constant
                out.append(_entry("mio", ident, s["key"], value, kind,
                                  [] if kind == "organization" else scope, name, s["line"]))
        elif key == "on_complete":
            other.append({"id": ident, "key": key, "value": "{...}", "file": name, "line": e["line"]})
    return out, other


def design_scope(design, kind, units, equip, modules, groups):
    """(kind, sub-unit tokens, equipment tokens, unresolved) a design or template matches."""
    kind, parts = design_parts(design, kind)
    subunits, ids, mods, unresolved = [], [], [], []
    for cat, pid in parts:
        {"subunit": subunits, "equipment": ids, "module": mods}[cat].append(pid)
    unit_tokens, equipment = set(), set()
    for u in subunits:
        if u not in units:
            unresolved.append(f"sub-unit {u} not found in common/units")
            continue
        unit_tokens |= {u} | units[u]["categories"]
        ids += sorted(units[u]["need"])
    for pid in ids:
        if pid not in equip:
            unresolved.append(f"equipment {pid} not found in common/units/equipment")
            continue
        rec = equip[pid]
        arch = rec["archetype"]
        equipment |= {pid, *rec["types"]}
        if arch:
            equipment |= {arch, *equip.get(arch, {}).get("types", [])}
    if kind != "division":
        for m in mods:
            equipment |= set(modules.get(m, []))
    equipment |= {g for g, members in groups.items() if members & equipment}
    return kind, unit_tokens, equipment, unresolved


def matches(entry, unit_tokens, equipment):
    if entry["scope_kind"] == "sub_unit":
        return bool(set(entry["scope"]) & unit_tokens)
    if entry["scope_kind"] in ("equipment", "equipment_stat", "production_stat"):
        return bool(set(entry["scope"]) & equipment)
    return False


def build_report(zf, tag, date, doctrines=(), mios=(), design=None, kind=None):
    errors = []
    if not DATE.match(date or ""):
        raise StatModifierError(f"--date must be Y.M.D, got {date!r}")
    tags = {e["key"] for _n, b in _parsed(zf, COUNTRY_TAGS, errors) for e in b if e["key"]}
    if tag not in tags:
        raise StatModifierError(f"unknown country tag {tag!r}")
    units = unit_index(zf, errors)
    docs = doctrine_index(zf, units, errors)
    orgs = mio_index(zf, errors)
    selected, other, notes = [], [], []
    for sel in dict.fromkeys(doctrines):
        base, every = (sel[:-2], True) if sel.endswith(".*") else (sel, False)
        if base not in docs:
            raise StatModifierError(f"unknown doctrine id {sel!r}")
        for ident in [base] + (docs[base]["children"] if every else []):
            selected += docs[ident]["entries"]
            other += docs[ident]["other"]
    for sel in dict.fromkeys(mios):
        oid, _, token = sel.partition(":")
        if oid not in orgs or (token not in ("", "*") and token not in orgs[oid]["traits"]):
            raise StatModifierError(f"unknown MIO id {sel!r}")
        org = orgs[oid]
        for t in ([None] + list(org["traits"]) if token == "*" else [token or None]):
            got, rest = mio_trait(oid, org, t)
            selected += got
            other += rest
        notes += org["unresolved"]
        notes.append(f"{oid}: `allowed` for {tag} not evaluated ({org['file']}:{org['allowed_line'] or org['line']})")
    rep = {"schema": SCHEMA, "classification": CLASSIFICATION, "tag": tag, "date": date,
           "selection": {"doctrines": list(dict.fromkeys(doctrines)), "mio": list(dict.fromkeys(mios)),
                         "tag": "APPROXIMATED", "note": "user-selected; availability at the date not evaluated"},
           "available": {"doctrine_ids": len(docs), "mio_organizations": len(orgs),
                         "mio_traits": sum(len(o["traits"]) for o in orgs.values())},
           "modifiers": selected, "not_indexed": other,
           "unresolved": ["triggers (allowed / available / visible) and the --date are not evaluated",
                          "doctrine exclusivity, mastery and XP; MIO trait parents, ordering, exclusivity and size",
                          "modifier stacking is not applied (index and match only)"] + notes,
           "parse_errors": errors}
    if design is not None:
        equip, modules, groups = equipment_index(zf, errors)
        kind, unit_tokens, equipment, missing = design_scope(design, kind, units, equip, modules, groups)
        rep["design"] = {
            "kind": kind, "sub_unit_tokens": sorted(unit_tokens), "equipment_tokens": sorted(equipment),
            "tag": "APPROXIMATED",
            "note": "equipment tokens = id, archetype, their types, module add_equipment_type and equipment groups",
            "matched": [m for m in selected if matches(m, unit_tokens, equipment)],
            "unmatched": [m for m in selected if not matches(m, unit_tokens, equipment)],
        }
        rep["unresolved"] += missing
    return rep


def _line(m):
    where = "/".join(m["scope"]) or m["scope_kind"]
    cond = f" in {m['condition']}" if m.get("condition") else ""
    return f"  {m['id']}: {m['stat']} {m['value']} [{where}{cond}] {m['tag']} ({m['file']}:{m['line']})"


def render_text(rep):
    out = [f"{rep['classification']}  stat modifiers  {rep['tag']} {rep['date']}",
           "Selection is user input (APPROXIMATED). Values are not stacked or applied."]
    av = rep["available"]
    out.append(f"Indexed: {av['doctrine_ids']} doctrine ids, {av['mio_organizations']} MIOs, "
               f"{av['mio_traits']} MIO traits.")
    if "design" in rep:
        d = rep["design"]
        out.append(f"Match {d['kind']} (APPROXIMATED): {len(d['matched'])} matched, {len(d['unmatched'])} not matched")
        out += ["Matched:"] + [_line(m) for m in d["matched"]]
        out += ["Not matched:"] + [_line(m) for m in d["unmatched"]]
    else:
        out += ["Selected modifiers:"] + [_line(m) for m in rep["modifiers"]]
    out += ["Listed, not indexed as stats:"] + [f"  {o['id']}: {o['key']} = {o['value']} ({o['file']}:{o['line']})"
                                                for o in rep["not_indexed"]]
    out += ["UNRESOLVED:"] + [f"  {u}" for u in rep["unresolved"]]
    if rep["parse_errors"]:
        out.append(f"Parse errors: {len(rep['parse_errors'])} (see --format json)")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Doctrine and MIO stat-modifier index (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--doctrines", nargs="*", default=[])
    ap.add_argument("--mio", nargs="*", default=[])
    ap.add_argument("--design", default=None, help="design or template JSON, or @FILE")
    ap.add_argument("--kind", choices=KINDS, default=None)
    ap.add_argument("--format", choices=("json", "text"), default="json")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        design = None
        if a.design is not None:
            raw = a.design
            if raw.startswith("@"):
                with open(raw[1:], encoding="utf-8") as fh:
                    raw = fh.read()
            design = json.loads(raw)
            for key in ("design", "template"):
                if isinstance(design, dict) and isinstance(design.get(key), dict):
                    design = design[key]
                    break
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.tag, a.date, a.doctrines, a.mio, design, a.kind)
    except (OSError, json.JSONDecodeError, StatModifierError, DesignTechsError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
