"""Country start summary for any tag at a history date (PLANNING_APPROXIMATION).

Reads ``history/countries/<TAG>*.txt``, ``history/states/*.txt``, ``common/ideas/*.txt``,
``common/characters/*.txt`` and ``common/ideologies/*.txt`` read-only from
``baseline/v089/project/HOI4 basic information.zip``. Never writes to or feeds back into
certified v0.89, frozen designers/simulators, exact owners, evidence or audits, and is
never exactness evidence.

Value provenance tags:
  SOURCE_DERIVED  read directly from the game files (or arithmetic on such values);
  APPROXIMATED    a named simplification was applied;
  UNRESOLVED      the source has logic this tool does not evaluate.

History semantics (named simplifications, see ``SIMPLIFICATIONS``):
  * undated effects apply first, then dated blocks (``YYYY.M.D = { ... }``) with a date on
    or before ``--date`` in chronological order (stable by source order); later blocks
    are excluded;
  * ``if``/``else_if``/``else`` blocks (any case) — including DLC (``has_dlc``) and other
    ``limit`` conditions — are never applied; they are listed as UNRESOLVED with the
    effect keys they contain;
  * country-scope blocks (``TAG = { ... }``) are not evaluated and listed as UNRESOLVED.

CLI:  python -m tools.approx.country_start --tag ROM [--date 1936.1.1] [--format text|json|markdown]
"""
from __future__ import annotations

import argparse
import json
import re
import sys

from tools.approx import cache
from tools.approx.clausewitz import entries, first_scalar, open_pinned, parse_text, read_member

CLASSIFICATION = "PLANNING_APPROXIMATION"
COUNTRY_DIR = "history/countries/"
STATE_DIR = "history/states/"
IDEAS_DIR = "common/ideas/"
CHAR_DIR = "common/characters/"
IDEOLOGY_DIR = "common/ideologies/"
DEFAULT_DATE = "1936.1.1"

DATE_KEY = re.compile(r"(\d{1,4})\.(\d{1,2})\.(\d{1,2})\Z")
TAG_KEY = re.compile(r"[A-Z][A-Z0-9]{2}\Z")
NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)\Z")
CONDITIONAL_KEYS = {"if", "else_if", "else"}
FACTORY_TYPES = ("industrial_complex", "arms_factory", "dockyard")
SCALAR_EFFECTS = ("capital", "set_research_slots", "set_stability", "set_war_support",
                  "set_convoys", "set_fuel_ratio")

SIMPLIFICATIONS = [
    "Undated history effects are applied before dated blocks; dated blocks on or before "
    "--date are applied in chronological order (stable by source order).",
    "if/else_if/else blocks (DLC has_dlc and any other limit) are not evaluated: they are "
    "listed as UNRESOLVED and none of their effects are applied.",
    "Country-scope blocks (TAG = { ... }) and effects outside the interpreted set are listed "
    "as UNRESOLVED and not applied.",
    "State ownership/control comes only from history/states owner/controller; transfers made "
    "by effects in country history files are not followed.",
    "State 'manpower' is the raw state value from history/states, not in-game available "
    "manpower (laws, cores and modifiers are not applied).",
]


class CountryStartError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def tagged(value, status, note=None):
    out = {"value": value, "status": status}
    if note:
        out["note"] = note
    return out


def _num(s):
    v = float(s)
    return int(v) if v.is_integer() else v


def parse_date(s):
    m = DATE_KEY.match(s or "")
    if not m:
        raise CountryStartError(f"invalid date {s!r}; expected YYYY.M.D")
    return tuple(int(g) for g in m.groups())


def _scalar_or_number(v):
    return _num(v) if isinstance(v, str) and NUMBER.match(v) else v


def _effect_keys(block):
    keys = []
    for e in block:
        k = e["key"] if e["key"] is not None else "<list item>"
        if k not in keys:
            keys.append(k)
    return keys


def _limit_summary(block):
    """Lexical list of condition keys/values inside a limit block (never evaluated)."""
    out = []

    def rec(b):
        for e in b:
            if isinstance(e["value"], list):
                rec(e["value"])
            elif e["key"] is not None:
                out.append(f"{e['key']}={e['value']}")
    for e in block:
        if e["key"] == "limit" and isinstance(e["value"], list):
            rec(e["value"])
    return out


def split_history(block, date):
    """Return (ordered applied entries, unresolved list, excluded dated blocks).

    Applied entries are the undated top-level entries followed by the entries of dated
    blocks on/before ``date`` in chronological order. Conditional and country-scope blocks
    are diverted to the unresolved list wherever they occur in an applied position.
    """
    undated, dated, excluded = [], [], []
    for e in block:
        k = e["key"]
        if k is not None and DATE_KEY.match(k) and isinstance(e["value"], list):
            d = parse_date(k)
            if d <= date:
                dated.append((d, e))
            else:
                excluded.append({"date": k, "line": e["line"], "effects": _effect_keys(e["value"])})
        else:
            undated.append((None, e))
    dated.sort(key=lambda x: x[0])
    applied, unresolved = [], []
    for d, e in undated + [(d, x) for d, blk in dated for x in blk["value"]]:
        k = e["key"]
        dstr = ".".join(map(str, d)) if d else None
        if k is not None and k.lower() in CONDITIONAL_KEYS and isinstance(e["value"], list):
            unresolved.append({"kind": "conditional_block", "key": k, "line": e["line"],
                               "date": dstr, "conditions": _limit_summary(e["value"]),
                               "effects": [x for x in _effect_keys(e["value"]) if x != "limit"],
                               "status": "UNRESOLVED"})
        elif k is not None and TAG_KEY.match(k) and isinstance(e["value"], list):
            unresolved.append({"kind": "country_scope_block", "key": k, "line": e["line"],
                               "date": dstr, "effects": _effect_keys(e["value"]),
                               "status": "UNRESOLVED"})
        elif k is not None and DATE_KEY.match(k):
            # nested dated block inside a dated block: not a standard form
            unresolved.append({"kind": "nested_dated_block", "key": k, "line": e["line"],
                               "date": dstr, "status": "UNRESOLVED"})
        else:
            applied.append((dstr, e))
    return applied, unresolved, excluded


# ---------------------------------------------------------------- reference data

def load_ideologies(zf):
    """Read-through cached (see cache.py)."""
    return cache.read_through("country_ideologies", _load_ideologies, zf, (), (__file__,))


def _load_ideologies(zf):
    groups = {}
    for name in sorted(n for n in zf.namelist() if n.startswith(IDEOLOGY_DIR) and n.endswith(".txt")):
        block, _ = parse_text(read_member(zf, name))
        for top in entries(block, "ideologies"):
            for g in top["value"]:
                if not isinstance(g["value"], list) or g["key"] is None:
                    continue
                for t in entries(g["value"], "types"):
                    for sub in t["value"]:
                        if sub["key"] is not None:
                            groups[sub["key"]] = g["key"]
                groups.setdefault(g["key"], g["key"])
    return groups


def load_ideas(zf):
    """Read-through cached (see cache.py)."""
    return cache.read_through("country_ideas", _load_ideas, zf, (), (__file__,))


def _load_ideas(zf):
    """idea id -> {category, law, default, file, line}."""
    ideas = {}
    for name in sorted(n for n in zf.namelist() if n.startswith(IDEAS_DIR) and n.endswith(".txt")):
        block, _ = parse_text(read_member(zf, name))
        for top in entries(block, "ideas"):
            if not isinstance(top["value"], list):
                continue
            for cat in top["value"]:
                if cat["key"] is None or not isinstance(cat["value"], list):
                    continue
                is_law = first_scalar(cat["value"], "law") == "yes"
                for idea in cat["value"]:
                    if idea["key"] is None or not isinstance(idea["value"], list):
                        continue
                    ideas.setdefault(idea["key"], {
                        "category": cat["key"], "law": is_law,
                        "default": first_scalar(idea["value"], "default") == "yes",
                        "file": name, "line": idea["line"]})
    return ideas


def load_characters(zf):
    """Read-through cached (see cache.py)."""
    return cache.read_through("country_characters", _load_characters, zf, (), (__file__,))


def _load_characters(zf):
    chars = {}
    for name in sorted(n for n in zf.namelist() if n.startswith(CHAR_DIR) and n.endswith(".txt")):
        block, _ = parse_text(read_member(zf, name))
        for top in entries(block, "characters"):
            if not isinstance(top["value"], list):
                continue
            for c in top["value"]:
                if c["key"] is None or not isinstance(c["value"], list):
                    continue
                roles, leader_ideologies = [], []
                for r in c["value"]:
                    if r["key"] in ("country_leader", "corps_commander", "field_marshal",
                                    "navy_leader", "advisor", "unit_leader") and r["key"] not in roles:
                        roles.append(r["key"])
                    if r["key"] == "country_leader" and isinstance(r["value"], list):
                        ide = first_scalar(r["value"], "ideology")
                        if ide:
                            leader_ideologies.append(ide)
                chars.setdefault(c["key"], {"name": first_scalar(c["value"], "name"),
                                            "roles": roles, "leader_ideologies": leader_ideologies,
                                            "file": name, "line": c["line"]})
    return chars


# ---------------------------------------------------------------- states

def state_files(zf):
    return sorted(n for n in zf.namelist() if n.startswith(STATE_DIR) and n.endswith(".txt"))


def summarise_state(zf, name, date):
    block, errors = parse_text(read_member(zf, name))
    st = next((e["value"] for e in block if e["key"] == "state" and isinstance(e["value"], list)), None)
    if st is None:
        return None, errors or [{"line": None, "error": "NO_STATE_BLOCK"}]
    sid = first_scalar(st, "id")
    mp = first_scalar(st, "manpower")
    out = {"id": _num(sid) if sid and NUMBER.match(sid) else sid, "file": name,
           "name_key": first_scalar(st, "name"),
           "state_category": first_scalar(st, "state_category"),
           "manpower": tagged(_num(mp), "SOURCE_DERIVED") if mp and NUMBER.match(mp)
           else tagged(None, "UNRESOLVED", "no numeric manpower"),
           "owner": None, "controller": None, "cores": [],
           "buildings": {}, "province_buildings": {}, "province_controllers": [],
           "unresolved": [], "excluded_dated_blocks": []}
    hist = next((e["value"] for e in st if e["key"] == "history" and isinstance(e["value"], list)), [])
    applied, unresolved, excluded = split_history(hist, date)
    out["unresolved"] = unresolved
    out["excluded_dated_blocks"] = excluded
    for dstr, e in applied:
        k, v = e["key"], e["value"]
        if k == "owner" and isinstance(v, str):
            out["owner"] = v
        elif k == "controller" and isinstance(v, str):
            out["controller"] = v
        elif k == "add_core_of" and isinstance(v, str):
            if v not in out["cores"]:
                out["cores"].append(v)
        elif k == "remove_core_of" and isinstance(v, str):
            if v in out["cores"]:
                out["cores"].remove(v)
        elif k == "buildings" and isinstance(v, list):
            for b in v:
                if b["key"] is None:
                    continue
                if NUMBER.match(b["key"]) and isinstance(b["value"], list):
                    prov = out["province_buildings"].setdefault(b["key"], {})
                    for pb in b["value"]:
                        if pb["key"] and isinstance(pb["value"], str) and NUMBER.match(pb["value"]):
                            prov[pb["key"]] = _num(pb["value"])
                elif isinstance(b["value"], str) and NUMBER.match(b["value"]):
                    out["buildings"][b["key"]] = _num(b["value"])
                elif b["key"].lower() in CONDITIONAL_KEYS:
                    out["unresolved"].append({"kind": "conditional_block", "key": b["key"],
                                              "line": b["line"], "date": dstr,
                                              "conditions": _limit_summary(b["value"]),
                                              "effects": [x for x in _effect_keys(b["value"]) if x != "limit"],
                                              "status": "UNRESOLVED"})
        elif k == "victory_points":
            pass  # not part of this summary
        else:
            out.setdefault("other_effects", []).append({"key": k, "line": e["line"], "date": dstr})
    # tag-scope blocks inside state history that set province controllers are recorded
    for u in unresolved:
        if u["kind"] == "country_scope_block" and "set_province_controller" in u["effects"]:
            out["province_controllers"].append({"tag": u["key"], "line": u["line"], "date": u["date"],
                                                "status": "UNRESOLVED",
                                                "note": "province-level control set in a country scope; not applied"})
    if out["controller"] is None and out["owner"] is not None:
        out["controller_source"] = "owner (no controller assignment)"
        out["controller"] = out["owner"]
    return out, errors


def load_states(zf, date):
    """Per-state ownership/history summaries at a date. Read-through cached (see cache.py)."""
    return cache.read_through("country_states", _load_states, zf, (date,), (__file__,))


def _load_states(zf, date):
    states, malformed = [], []
    for name in state_files(zf):
        s, errors = summarise_state(zf, name, date)
        if errors:
            malformed.append({"file": name, "errors": errors})
        if s is not None:
            states.append(s)
    return states, malformed


# ---------------------------------------------------------------- country

def country_files(zf, tag):
    pat = re.compile(re.escape(COUNTRY_DIR + tag) + r"(?:[^A-Za-z0-9].*)?\.txt\Z")
    return sorted(n for n in zf.namelist() if pat.match(n))


def _idea_list(v):
    if isinstance(v, str):
        return [v]
    return [x["value"] if x["key"] is None else x["key"] for x in v if isinstance(x["value"], str) or x["key"]]


def summarise_country(zf, tag, date):
    files = country_files(zf, tag)
    if not files:
        raise CountryStartError(f"unknown tag {tag!r}: no {COUNTRY_DIR}{tag}*.txt in pinned files")
    out = {"files": files, "scalars": {}, "technologies": [], "ideas": [], "politics": {},
           "popularities": {}, "recruited_characters": [], "promoted_characters": [],
           "unresolved": [], "excluded_dated_blocks": [], "not_interpreted": [], "malformed": []}
    for name in files:
        block, errors = parse_text(read_member(zf, name))
        if errors:
            out["malformed"].append({"file": name, "errors": errors})
        applied, unresolved, excluded = split_history(block, date)
        for u in unresolved:
            u["file"] = name
        out["unresolved"] += unresolved
        out["excluded_dated_blocks"] += [dict(x, file=name) for x in excluded]
        for dstr, e in applied:
            k, v = e["key"], e["value"]
            src = {"file": name, "line": e["line"], "date": dstr}
            if k in SCALAR_EFFECTS and isinstance(v, str):
                out["scalars"][k] = dict(tagged(_scalar_or_number(v), "SOURCE_DERIVED"), **src)
            elif k == "set_technology" and isinstance(v, list):
                for t in v:
                    if t["key"] and t["key"] not in out["technologies"]:
                        out["technologies"].append(t["key"])
            elif k == "add_ideas":
                for i in _idea_list(v):
                    if i not in out["ideas"]:
                        out["ideas"].append(i)
            elif k == "remove_ideas":
                for i in _idea_list(v):
                    if i in out["ideas"]:
                        out["ideas"].remove(i)
            elif k == "set_politics" and isinstance(v, list):
                out["politics"] = {x["key"]: x["value"] for x in v
                                   if x["key"] and isinstance(x["value"], str)}
                out["politics_source"] = src
            elif k == "set_popularities" and isinstance(v, list):
                out["popularities"] = {x["key"]: _scalar_or_number(x["value"]) for x in v
                                       if x["key"] and isinstance(x["value"], str)}
                out["popularities_source"] = src
            elif k == "recruit_character" and isinstance(v, str):
                if v not in out["recruited_characters"]:
                    out["recruited_characters"].append(v)
            elif k == "promote_character" and isinstance(v, str):
                out["promoted_characters"].append(v)
            else:
                out["not_interpreted"].append({"key": k, "status": "UNRESOLVED", **src})
    return out


def _ideas_report(idea_ids, ideas_db):
    rows = []
    for i in idea_ids:
        meta = ideas_db.get(i)
        if meta is None:
            rows.append({"id": i, "category": tagged(None, "UNRESOLVED", "idea not found in common/ideas")})
        else:
            rows.append({"id": i, "category": tagged(meta["category"], "SOURCE_DERIVED"),
                         "law": meta["law"], "source": f"{meta['file']}:{meta['line']}"})
    laws = {}
    set_cats = {ideas_db[i]["category"] for i in idea_ids if i in ideas_db and ideas_db[i]["law"]}
    for i in idea_ids:
        meta = ideas_db.get(i)
        if meta and meta["law"]:
            laws[meta["category"]] = tagged(i, "SOURCE_DERIVED", "set by history add_ideas")
    for iid, meta in sorted(ideas_db.items(), key=lambda kv: (kv[1]["file"], kv[1]["line"])):
        if meta["law"] and meta["default"] and meta["category"] not in set_cats \
                and meta["category"] not in laws:
            laws[meta["category"]] = tagged(iid, "APPROXIMATED",
                                            "category default (default = yes) assumed; history sets "
                                            "no idea of this law category")
    law_cats = sorted({m["category"] for m in ideas_db.values() if m["law"]})
    for cat in law_cats:
        laws.setdefault(cat, tagged(None, "UNRESOLVED",
                                    "no history idea and no default = yes idea in this law category"))
    return rows, {k: laws[k] for k in sorted(laws)}


def _leader(country, chars, ideology_groups):
    ruling = country["politics"].get("ruling_party")
    resolved = []
    for cid in country["recruited_characters"]:
        meta = chars.get(cid)
        if meta is None:
            resolved.append({"id": cid, "character": tagged(None, "UNRESOLVED",
                                                            "no common/characters entry; raw id reported")})
            continue
        resolved.append({"id": cid, "character": tagged(
            {"name": meta["name"], "roles": meta["roles"], "leader_ideologies": [
                {"ideology": x, "group": ideology_groups.get(x)} for x in meta["leader_ideologies"]],
             "source": f"{meta['file']}:{meta['line']}"}, "SOURCE_DERIVED")})
    if country["promoted_characters"]:
        leader = tagged(country["promoted_characters"][-1], "SOURCE_DERIVED",
                        "last unconditional promote_character in history")
    elif ruling is None:
        leader = tagged(None, "UNRESOLVED", "no unconditional set_politics.ruling_party")
    else:
        cands = [r["id"] for r in resolved if r["character"]["status"] == "SOURCE_DERIVED" and any(
            li["group"] == ruling for li in r["character"]["value"]["leader_ideologies"])]
        if cands:
            leader = tagged(cands[0], "APPROXIMATED",
                            "first recruited character with a country_leader role whose sub-ideology "
                            f"belongs to the ruling party group {ruling!r} (engine selection not evaluated)"
                            + (f"; other candidates: {', '.join(cands[1:])}" if len(cands) > 1 else ""))
        else:
            leader = tagged(None, "UNRESOLVED",
                            f"no recruited character has a country_leader role in group {ruling!r}")
    return leader, resolved


def build_summary(zf, tag, date=DEFAULT_DATE):
    tag = tag.strip().upper()
    if not TAG_KEY.match(tag):
        raise CountryStartError(f"invalid tag {tag!r}")
    d = parse_date(date)
    country = summarise_country(zf, tag, d)
    states, malformed_states = load_states(zf, d)
    ideas_db = load_ideas(zf)
    chars = load_characters(zf)
    groups = load_ideologies(zf)

    owned = [s for s in states if s["owner"] == tag]
    controlled = [s for s in states if s["controller"] == tag]
    conditional_touching = [
        {"state": s["id"], "file": s["file"], "conditions": u.get("conditions", []),
         "effects": u.get("effects", []), "line": u["line"], "date": u["date"], "status": "UNRESOLVED"}
        for s in states for u in s["unresolved"]
        if u["kind"] == "conditional_block" and (s["owner"] == tag or tag in s["cores"]
                                                 or any(x in ("owner", "transfer_state_to", "controller")
                                                        for x in u.get("effects", [])))
    ]

    def state_row(s):
        return {"id": s["id"], "file": s["file"], "name_key": s["name_key"],
                "state_category": s["state_category"], "owner": s["owner"],
                "controller": s["controller"], "cores": s["cores"],
                "manpower": s["manpower"],
                "buildings": tagged(s["buildings"], "SOURCE_DERIVED", "state-level buildings"),
                "province_buildings": tagged(s["province_buildings"], "SOURCE_DERIVED",
                                             "province-level buildings, counted separately"),
                "unresolved": s["unresolved"] + s["province_controllers"]}

    def totals(rows):
        f = {k: sum(r["buildings"].get(k, 0) for r in rows) for k in FACTORY_TYPES}
        f["total_factories"] = f["industrial_complex"] + f["arms_factory"] + f["dockyard"]
        mp = [r["manpower"]["value"] for r in rows]
        return {"factories": tagged(f, "SOURCE_DERIVED",
                                    "sum of unconditional state-level buildings; conditional blocks excluded"),
                "manpower": tagged(sum(mp) if all(v is not None for v in mp) else None,
                                   "SOURCE_DERIVED" if all(v is not None for v in mp) else "UNRESOLVED",
                                   "sum of raw state manpower values")}

    idea_rows, laws = _ideas_report(country["ideas"], ideas_db)
    leader, recruited = _leader(country, chars, groups)
    ruling = country["politics"].get("ruling_party")
    return {
        "classification": CLASSIFICATION,
        "exactness_evidence": False,
        "tag": tag,
        "date": date,
        "simplifications": tagged(SIMPLIFICATIONS, "APPROXIMATED"),
        "country_files": country["files"],
        "capital": country["scalars"].get("capital", tagged(None, "UNRESOLVED", "no unconditional capital")),
        "scalars": {k: v for k, v in country["scalars"].items() if k != "capital"},
        "owned_states": [state_row(s) for s in owned],
        "controlled_states": [s["id"] for s in controlled],
        "owned_totals": totals(owned),
        "controlled_totals": totals(controlled),
        "ideas": idea_rows,
        "laws": laws,
        "technologies": tagged(country["technologies"], "SOURCE_DERIVED",
                               "unconditional set_technology entries; conditional ones are UNRESOLVED"),
        "politics": tagged(country["politics"], "SOURCE_DERIVED") if country["politics"]
        else tagged({}, "UNRESOLVED", "no unconditional set_politics"),
        "ruling_ideology": tagged(ruling, "SOURCE_DERIVED") if ruling
        else tagged(None, "UNRESOLVED", "no unconditional set_politics.ruling_party"),
        "popularities": tagged(country["popularities"], "SOURCE_DERIVED") if country["popularities"]
        else tagged({}, "UNRESOLVED", "no unconditional set_popularities"),
        "country_leader": leader,
        "recruited_characters": recruited,
        "unresolved_country_blocks": country["unresolved"],
        "unresolved_state_blocks": conditional_touching,
        "not_interpreted_effects": country["not_interpreted"],
        "excluded_dated_blocks": country["excluded_dated_blocks"],
        "malformed_files": country["malformed"] + malformed_states,
    }


# ---------------------------------------------------------------- output

def render_text(rep):
    L = [f"{rep['classification']} country start summary: {rep['tag']} at {rep['date']} "
         "(not exactness evidence)"]
    L.append(f"  capital: {rep['capital']['value']} [{rep['capital']['status']}]")
    for k, v in rep["scalars"].items():
        L.append(f"  {k}: {v['value']} [{v['status']}]")
    f = rep["owned_totals"]["factories"]["value"]
    L.append(f"  owned states: {len(rep['owned_states'])}; controlled states: {len(rep['controlled_states'])}")
    L.append(f"  factories (owned): civ {f['industrial_complex']}, mil {f['arms_factory']}, "
             f"dockyard {f['dockyard']}, total {f['total_factories']} [SOURCE_DERIVED]")
    L.append(f"  state manpower (owned): {rep['owned_totals']['manpower']['value']} "
             f"[{rep['owned_totals']['manpower']['status']}]")
    L.append(f"  ruling ideology: {rep['ruling_ideology']['value']} [{rep['ruling_ideology']['status']}]")
    L.append(f"  popularities: {rep['popularities']['value']} [{rep['popularities']['status']}]")
    ld = rep["country_leader"]
    L.append(f"  country leader: {ld['value']} [{ld['status']}]")
    L.append("  laws: " + ", ".join(f"{c}={v['value']} [{v['status']}]" for c, v in rep["laws"].items()))
    L.append("  ideas: " + ", ".join(f"{i['id']} ({i['category']['value']})" for i in rep["ideas"]))
    L.append(f"  technologies ({len(rep['technologies']['value'])}): "
             + ", ".join(rep["technologies"]["value"]))
    L.append("  states:")
    for s in rep["owned_states"]:
        b = ", ".join(f"{k}={v}" for k, v in s["buildings"]["value"].items())
        L.append(f"    {s['id']} {s['state_category']} manpower={s['manpower']['value']} {b}"
                 + (f" province={s['province_buildings']['value']}" if s["province_buildings"]["value"] else ""))
    L.append(f"  UNRESOLVED country blocks: {len(rep['unresolved_country_blocks'])}; "
             f"UNRESOLVED state blocks: {len(rep['unresolved_state_blocks'])}; "
             f"not interpreted effects: {len(rep['not_interpreted_effects'])}; "
             f"excluded dated blocks: {len(rep['excluded_dated_blocks'])}")
    for u in rep["unresolved_country_blocks"]:
        L.append(f"    UNRESOLVED {u['kind']} line {u['line']}: conditions={u.get('conditions', [])} "
                 f"effects={u['effects']}")
    return "\n".join(L)


def render_markdown(rep):
    L = [f"# Country start summary — {rep['tag']} at {rep['date']}", "",
         f"**{rep['classification']}** — not exactness evidence.", "",
         "| Field | Value | Status |", "|---|---|---|",
         f"| Capital | {rep['capital']['value']} | {rep['capital']['status']} |"]
    for k, v in rep["scalars"].items():
        L.append(f"| {k} | {v['value']} | {v['status']} |")
    f = rep["owned_totals"]["factories"]["value"]
    L += [f"| Civilian factories | {f['industrial_complex']} | SOURCE_DERIVED |",
          f"| Military factories | {f['arms_factory']} | SOURCE_DERIVED |",
          f"| Dockyards | {f['dockyard']} | SOURCE_DERIVED |",
          f"| Ruling ideology | {rep['ruling_ideology']['value']} | {rep['ruling_ideology']['status']} |",
          f"| Country leader | {rep['country_leader']['value']} | {rep['country_leader']['status']} |"]
    for c, v in rep["laws"].items():
        L.append(f"| Law: {c} | {v['value']} | {v['status']} |")
    L += ["", "## Owned states", "", "| State | Category | Manpower | Buildings |", "|---|---|---|---|"]
    for s in rep["owned_states"]:
        b = ", ".join(f"{k}={v}" for k, v in s["buildings"]["value"].items())
        L.append(f"| {s['id']} | {s['state_category']} | {s['manpower']['value']} | {b} |")
    L += ["", "## UNRESOLVED", ""]
    for u in rep["unresolved_country_blocks"] + rep["unresolved_state_blocks"]:
        L.append(f"- line {u['line']} {u.get('kind', 'state conditional')}: "
                 f"conditions {u.get('conditions', [])}, effects {u.get('effects', [])}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Country start summary (PLANNING_APPROXIMATION)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--date", default=DEFAULT_DATE)
    ap.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(cache.consume_no_cache(argv))
    try:
        with open_pinned(a.zip) as zf:
            rep = build_summary(zf, a.tag, a.date)
    except CountryStartError as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED",
                          "error": str(exc)}))
        return 2
    if a.format == "json":
        print(json.dumps(rep, indent=1))
    elif a.format == "markdown":
        print(render_markdown(rep))
    else:
        print(render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
