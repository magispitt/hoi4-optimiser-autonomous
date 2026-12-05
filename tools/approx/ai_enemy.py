"""Enemy model from the AI files (PLANNING_APPROXIMATION; X066, ``--enemy-model ai-files``).

Land candidates are the ``target_template`` blocks of ``common/ai_templates`` whose role is one of the requested
division roles: the role entries naming the tag in ``available_for``; where a role has none, the entries that
neither name other tags only nor block the tag (the generic ones). Tank, air and naval design preferences are the
``common/ai_equipment`` role entries selected the same way, with their written priority factors. Every item is
traced to file:line. The AI files state preferences, not what the AI will build.

A template is evaluated with the certified Land Designer on the enemy's technologies at the date. One that cannot
be unlocked, is illegal or is refused by the combat adapter is listed with that reason and never repaired.
Read-only on the pinned game files; never exactness evidence; nothing is specific to a country.
"""
from __future__ import annotations

from tools.approx.clausewitz import entries, first_scalar, parse_text, read_member
from tools.approx.tech_index import tagged

MODELS = ("top-ranked", "ai-files")
TEMPLATE_DIR = "common/ai_templates/"
EQUIPMENT_DIR = "common/ai_equipment/"
NOTE = ("APPROXIMATED: the AI files state AI preferences, not what the AI will actually build; candidates are the "
        "first accepted target templates in role order then file order")
UNRESOLVED = (
    "AI upgrade_prio / priority weights and their modifiers (only the written priority factor is reported)",
    "AI role ratios: how many divisions or designs of each role the AI wants",
    "trigger conditions of AI roles, templates and designs (enable, date, replace_with, upgrade conditions)",
    "AI roles not named by the requested division roles",
)


def _blocks(items):
    return [e for e in items if e["key"] is not None and isinstance(e["value"], list)]


def _list(block, key):
    return [x["value"] if x["key"] is None else x["key"] for e in entries(block, key)
            if isinstance(e["value"], list) for x in e["value"]]


def _role_entries(zf, directory):
    """Every top-level block of the directory's files, as (file, entry)."""
    out, malformed = [], []
    for name in sorted(n for n in zf.namelist() if n.startswith(directory) and n.endswith(".txt")):
        block, errors = parse_text(read_member(zf, name))
        if errors:
            malformed.append({"file": name, "errors": errors[:3]})
        out += [(name, e) for e in _blocks(block)]
    return out, malformed


def select_for_tag(rows, tag, roles_of):
    """{role: [(file, entry, scope)]}: tag-specific entries where present, else generic ones."""
    specific, generic = {}, {}
    for name, e in rows:
        allowed, blocked = _list(e["value"], "available_for"), _list(e["value"], "blocked_for")
        for role in roles_of(e["value"]):
            if tag in allowed:
                specific.setdefault(role, []).append((name, e, "tag-specific"))
            elif not allowed and tag not in blocked:
                generic.setdefault(role, []).append((name, e, "generic"))
    return {role: specific.get(role) or generic.get(role) for role in {*specific, *generic}}


def _counts(block, key):
    out = {}
    for blk in entries(block, key):
        for x in blk["value"]:
            if x["key"] is not None:
                out[x["key"]] = out.get(x["key"], 0) + int(float(x["value"]))
    return out


def template_targets(zf, tag, roles):
    """Target templates of the selected role entries, in requested role order then file order."""
    rows, malformed = _role_entries(zf, TEMPLATE_DIR)
    chosen = select_for_tag(rows, tag, lambda b: [r for r in [first_scalar(b, "role")] if r])
    out = []
    for role in dict.fromkeys(roles):
        for name, e, scope in chosen.get(role) or []:
            for t in _blocks(e["value"]):
                for target in entries(t["value"], "target_template"):
                    out.append({"template_id": f"{e['key']}.{t['key']}", "role": role, "scope": scope,
                                "source": f"{name}:{target['line']}",
                                "line": _counts(target["value"], "regiments"),
                                "support": _counts(target["value"], "support"),
                                "regimental_support": _counts(target["value"], "regimental_support")})
    return out, malformed


def _priority(block):
    for p in entries(block, "priority"):
        if isinstance(p["value"], list):
            return first_scalar(p["value"], "factor") or first_scalar(p["value"], "base")
        return p["value"]
    return None


def equipment_preferences(zf, tag):
    rows, malformed = _role_entries(zf, EQUIPMENT_DIR)
    chosen = select_for_tag(rows, tag, lambda b: _list(b, "roles"))
    out = []
    for role in sorted(chosen):
        for name, e, scope in chosen[role] or []:
            designs = []
            for d in _blocks(e["value"]):
                for v in entries(d["value"], "target_variant"):
                    designs.append({"design": d["key"], "type": first_scalar(v["value"], "type"),
                                    "priority_factor": _priority(d["value"]), "source": f"{name}:{d['line']}"})
            out.append({"role": role, "group": e["key"], "category": first_scalar(e["value"], "category"),
                        "scope": scope, "priority_factor": _priority(e["value"]),
                        "source": f"{name}:{e['line']}", "designs": designs})
    return out, malformed


def build_template(cand, techs, land):
    """(full DivisionTemplate dict, None) or (None, reason). Composition is exactly the AI target's."""
    from tools.approx.division_eval import DivisionEvalError, build_count_template
    mod, _, full = land
    catalogs = (mod.BattalionCatalog.from_compiled(full), mod.DivisionRulesCatalog.from_compiled(full), full)
    support = [s for s, n in cand["support"].items() for _ in range(n)]
    regimental = [s for s, n in cand["regimental_support"].items() for _ in range(n)]
    try:
        tpl, _, unresolved, _, _ = build_count_template(
            mod, catalogs, {"name": cand["template_id"], "line": cand["line"], "support": support}, techs)
        if tpl is None:
            return None, "; ".join(u["value"] for u in unresolved)
        if not regimental:
            return tpl.to_dict(), None
        extra, _, unresolved, _, _ = build_count_template(
            mod, catalogs, {"name": "regimental", "line": {}, "support": regimental}, techs)
    except (DivisionEvalError, ValueError) as exc:
        return None, str(exc)
    if extra is None:
        return None, "; ".join(u["value"] for u in unresolved)
    limits = catalogs[1].limits
    need = min(limits.regimental_support_required_battalions)
    # Regimental support needs full columns: lay each sub-unit out in columns of that size where they fit
    # (APPROXIMATED layout choice; the composition is unchanged).
    units = {}
    for column in tpl.regiments:
        for placement in column.battalions:
            units.setdefault(placement.unit.battalion_id, []).append(placement.unit)
    chunks = [group[i:i + need] for group in units.values() for i in range(0, len(group), need)]
    regiments = (tuple(mod.RegimentColumn(c, tuple(mod.LineBattalionPlacement(r, u) for r, u in enumerate(chunk)))
                       for c, chunk in enumerate(chunks))
                 if len(chunks) <= limits.max_line_columns else tpl.regiments)
    columns = [c.column for c in regiments if len(c.battalions) >= need]
    if len(regimental) > len(columns):
        return None, (f"{len(regimental)} regimental support companies but only {len(columns)} line column(s) "
                      "can hold one in this layout")
    placed = tuple(mod.SupportCompanyPlacement(mod.SupportSlot("regiment", 0, c), p.unit)
                   for c, p in zip(columns, extra.support_companies))
    return mod.DivisionTemplate(regiments, tuple(tpl.support_companies) + placed, name=tpl.name).to_dict(), None


def land_candidates(zf, tag, roles, techs, top, land, sim, adapter, dlcs=()):
    """(accepted candidates in enemy_force shape, rejected rows, malformed files)."""
    from tools.approx.enemy_force import accepted_candidates
    targets, malformed = template_targets(zf, tag, roles)
    built, rejected = [], []
    for c in targets:
        from tools.approx.division_eval import DivisionEvalError, evaluate
        row = {"template_id": c["template_id"], "role": c["role"], "source": c["source"]}
        template, reason = build_template(c, techs, land)
        if template is not None:
            try:
                sec = evaluate(template, techs, dlcs, "date", land)
                if not sec["legality"]["is_legal"]:
                    reason = "illegal: " + ", ".join(sorted({f"{i['code']}: {i['message']}"
                                                             for i in sec["legality"]["issues"]
                                                             if i["severity"] == "error"}))
            except DivisionEvalError as exc:
                reason = str(exc)
        if reason is not None:
            rejected.append({**row, "reason": reason})
        else:
            built.append({**row, "template": template, "scope": c["scope"]})
    kept, refused = accepted_candidates(built, top, techs, dlcs, land, sim, adapter, tag)
    sources = {c["template_id"]: c["source"] for c in built}
    rejected += [{**r, "source": sources[r["template_id"]]} for r in refused]
    return kept, rejected, malformed


def start_divisions(zf, tag, dlcs):
    """The X065 start divisions of the enemy, as an estimate section."""
    from tools.approx import start_oob
    rep = start_oob.build_report(zf, tag, dlcs, evaluate_templates=False)
    return {"divisions": rep["land"]["divisions"],
            "by_template": {n: t["divisions"] for n, t in rep["land"]["templates"].items()},
            "files_read": rep["files_read"], "declared_dlcs": rep["declared_dlcs"],
            "unresolved": [u for u in rep["unresolved"] if isinstance(u["value"], dict)],
            "note": "start order of battle (X065); not added to or fought in the matchup grid"}


def section(zf, tag, techs, roles, top, land, sim, adapter, dlcs=None):
    """The whole AI-files estimate of one enemy (used by force_for_date)."""
    kept, rejected, malformed = land_candidates(zf, tag, roles, techs, top, land, sim, adapter)
    prefs, bad = equipment_preferences(zf, tag)
    return {"model": "ai-files", "enemy": tag, "note": NOTE,
            "land_templates": tagged([{k: c[k] for k in ("template_id", "role", "scope", "source", "template")}
                                      for c in kept], "APPROXIMATED", NOTE),
            "rejected_templates": tagged(rejected, "SOURCE_DERIVED",
                                         "AI target templates not usable at the date, with the reason"),
            "equipment_preferences": tagged(prefs, "SOURCE_DERIVED", "written preferences only; " + NOTE),
            "start_divisions": start_divisions(zf, tag, dlcs),
            "unresolved": [tagged(u, "UNRESOLVED") for u in UNRESOLVED]
            + [tagged(m, "UNRESOLVED", "parse errors") for m in malformed + bad]}
