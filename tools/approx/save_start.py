"""Plan from a save instead of the 1936 start (PLANNING_APPROXIMATION, X029).

Save-state start (2/2). Builds a *save start* for a tag from a 1.19.2 save, for the shared ``--save PATH``
option of ``construction_plan``, ``tech_at_date`` and ``force_for_date``:

  * date, researched technologies, laws and ideas, research slots and military production lines come from
    ``tools.approx.save_summary`` (X028, the certified save parser imported unmodified): SOURCE_DERIVED;
  * owned civilian/military factories and dockyards come from the save's top-level ``states`` block, read by
    this module's own bounded reader (sum of ``buildings.<type>.level`` over states whose ``owner`` is the
    tag). The certified parser does not represent that block, so these counts are APPROXIMATED (reader
    format: Clausewitz ``states={ <id>={ owner=<TAG> buildings={ <type>={ level=<n> } } } }``, the same
    building-entry shape the certified parser sees in the country block; not validated against a full
    campaign save in this repository). If the save has no ``states`` block, or the tag owns no state in it,
    the counts are UNRESOLVED and each consumer falls back to the country_start history-file totals at the
    save date, with the fallback named.

Every fallback from save data to history-file data is listed in ``fallbacks``; nothing is silently mixed.
Never writes to or feeds back into certified v0.89, exact owners, evidence or audits; never exactness
evidence. Nothing here is specific to a country.
"""
from __future__ import annotations

from pathlib import Path

from tools.approx.clausewitz import parse_text
from tools.approx.tech_index import tagged

FACTORY_TYPES = ("industrial_complex", "arms_factory", "dockyard")
STATES_READER = ("tools.approx.save_start states-block reader (APPROXIMATED: not the certified parser; "
                 "format not validated against a full campaign save in this repository)")


class SaveStartError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def save_date(iso):
    """'1936-05-01' -> '1936.5.1' (the approx tools' date form)."""
    y, m, d = (int(x) for x in str(iso).split("-"))
    return f"{y}.{m}.{d}"


def _states_text(melted):
    """Text of the top-level ``states={...}`` block of a melted/plaintext save, or None (bounded stream)."""
    out, depth, inside = [], 0, False
    with open(melted, encoding="utf-8", errors="strict") as fh:
        for line in fh:
            if not inside:
                if line.startswith("states={") or line.startswith("states ={") or line.startswith("states = {"):
                    inside = True
                else:
                    continue
            out.append(line)
            depth += line.count("{") - line.count("}")
            if depth <= 0:
                return "".join(out)
    if inside:
        raise SaveStartError("save states block is not closed (truncated save)")
    return None


def _scalar(block, key):
    for e in block:
        if e["key"] == key and not isinstance(e["value"], list):
            return str(e["value"]).strip('"')
    return None


def _level(state_id, kind, value):
    """Integer level of one building entry, or None when the entry has no ``level`` in the expected shape."""
    lvl = _scalar(value, "level") if isinstance(value, list) else None
    if lvl is None:
        return None
    try:
        return int(float(lvl))
    except (ValueError, OverflowError) as exc:
        raise SaveStartError(f"state {state_id} {kind} level {lvl!r} not numeric") from exc


def read_states(melted, tag):
    """(info or None, note) from the save's top-level states block (APPROXIMATED; see STATES_READER).

    ``info``: ``owned`` ({state id: {building: level}}, states whose ``owner`` is the tag), ``controlled`` (ids whose
    ``controller`` is the tag, or None when no state names a controller), ``without_controller`` (count),
    ``unread`` ({building: [state ids]} for owned entries without a readable level) and ``no_buildings`` (ids of
    owned states with no buildings block). Nothing unread is counted as zero by callers of ``factory_gap``."""
    text = _states_text(melted)
    if text is None:
        return None, "the save has no top-level states block"
    parsed = parse_text(text)
    block, errors = parsed if isinstance(parsed, tuple) else (parsed, [])
    if errors:
        raise SaveStartError(f"save states block not parsable: {errors[:3]}")
    top = next((e for e in block if e["key"] == "states" and isinstance(e["value"], list)), None)
    if top is None:
        return None, "the save states block is empty or malformed"
    owned, controlled, unread, no_buildings = {}, [], {}, []
    without_controller = total = 0
    for st in top["value"]:
        if st["key"] is None or not isinstance(st["value"], list):
            continue
        sid = st["key"]
        total += 1
        controller = _scalar(st["value"], "controller")
        if controller is None:
            without_controller += 1
        elif controller == tag:
            controlled.append(sid)
        if _scalar(st["value"], "owner") != tag:
            continue
        levels = owned[sid] = {}
        blocks = [b for b in st["value"] if b["key"] == "buildings" and isinstance(b["value"], list)]
        if not blocks:
            no_buildings.append(sid)
        for b in blocks:
            for bt in b["value"]:
                if bt["key"] is None:
                    continue
                lvl = _level(sid, bt["key"], bt["value"])
                if lvl is None:
                    unread.setdefault(bt["key"], []).append(sid)
                else:
                    levels[bt["key"]] = levels.get(bt["key"], 0) + lvl
    return {"owned": owned, "controlled": None if without_controller == total else controlled,
            "without_controller": without_controller, "unread": unread, "no_buildings": no_buildings}, (
        f"{len(owned)} owned states in the save states block")


def read_owners(melted):
    """({state id: owner tag}, note) from the save's top-level states block (APPROXIMATED; see STATES_READER).

    Only states with a numeric id and a readable ``owner`` are returned; the others are counted in the note, never
    assigned to anyone. ``({}, note)`` when the save has no usable states block."""
    text = _states_text(melted)
    if text is None:
        return {}, "the save has no top-level states block"
    parsed = parse_text(text)
    block, errors = parsed if isinstance(parsed, tuple) else (parsed, [])
    if errors:
        raise SaveStartError(f"save states block not parsable: {errors[:3]}")
    top = next((e for e in block if e["key"] == "states" and isinstance(e["value"], list)), None)
    if top is None:
        return {}, "the save states block is empty or malformed"
    owners, skipped = {}, 0
    for st in top["value"]:
        if st["key"] is None or not isinstance(st["value"], list):
            continue
        owner = _scalar(st["value"], "owner")
        try:
            sid = int(st["key"])
        except (TypeError, ValueError):
            sid = None
        if owner is None or sid is None:
            skipped += 1
            continue
        owners[sid] = owner
    return owners, f"{len(owners)} states with an owner in the save states block ({skipped} without a readable id or owner)"


def factory_gap(info, tag):
    """Why factory totals cannot be summed from ``read_states`` info, or None."""
    if not info["owned"]:
        return f"{tag} owns no state in the save states block"
    if len(info["no_buildings"]) == len(info["owned"]):
        return f"no state owned by {tag} has a buildings block in the save states block"
    bad = {k: info["unread"][k] for k in FACTORY_TYPES if k in info["unread"]}
    if bad:
        return f"factory building entries without a readable level (state ids by type: {bad})"
    return None


def read_state_factories(melted, tag):
    """(counts dict or None, note). Counts are summed building levels over states owned by ``tag``."""
    info, note = read_states(melted, tag)
    if info is None:
        return None, note
    gap = factory_gap(info, tag)
    if gap:
        return None, gap
    counts = {k: sum(levels.get(k, 0) for levels in info["owned"].values()) for k in FACTORY_TYPES}
    owned = list(info["owned"])
    return {**counts, "owned_states": owned}, f"sum over {len(owned)} owned states in the save states block"


def load_save_start(save, tag, decoder=None):
    """Save start for ``tag``: dict with date, factories, technologies, ideas, slots, lines and fallbacks."""
    from tools.approx import save_summary as ss
    bsi = ss._parser()
    save = Path(save)
    try:
        kind = bsi.detect_hoi4_save_type(save)
    except bsi.BinarySaveImportError as exc:
        raise SaveStartError(str(exc)) from exc
    melted = ss.melt_binary(save, decoder) if kind["save_type"] == "HOI4BIN5_BINARY" else save
    try:
        summ = ss.summarize(melted, tag)
    except ss.SaveSummaryError as exc:
        raise SaveStartError(f"{exc.code}: {exc}") from exc
    tag = summ["tag"]
    counts, note = read_state_factories(melted, tag)
    owners, owners_note = read_owners(melted)
    fallbacks = []
    if counts is None:
        factories = tagged(None, "UNRESOLVED", note)
        fallbacks.append(tagged(f"factories: {note}; consumers use the country_start history-file owned totals "
                                "at the save date instead", "APPROXIMATED", "fallback to history files"))
    else:
        factories = tagged(counts, "APPROXIMATED", f"{note}; {STATES_READER}")
    return {
        "save": save.name, "format": kind["save_type"], "tag": tag,
        "date": save_date(summ["date"]["value"]),
        "date_tagged": tagged(save_date(summ["date"]["value"]), "SOURCE_DERIVED", "save header"),
        "factories": factories,
        "state_owners": tagged(owners, "APPROXIMATED", f"{owners_note}; {STATES_READER}") if owners
        else tagged(None, "UNRESOLVED", owners_note),
        "technologies": summ["researched_technologies"],
        "ideas_and_laws": summ["ideas_and_laws"],
        "research_slots": summ["research_slots"],
        "military_production_lines": summ["military_production_lines"],
        "equipment_stockpile": summ["equipment_stockpile"],
        "active_research": summ["active_research"],
        "fallbacks": fallbacks,
        "unresolved": summ["unresolved"],
    }


def section(ss_start, extra_fallbacks=()):
    """Report section describing the save start and every fallback a consumer made."""
    return {
        "save": ss_start["save"], "format": ss_start["format"], "date": ss_start["date_tagged"],
        "factories": ss_start["factories"], "technologies": ss_start["technologies"],
        "ideas_and_laws": ss_start["ideas_and_laws"], "research_slots": ss_start["research_slots"],
        "military_production_lines": ss_start["military_production_lines"],
        "fallbacks": list(ss_start["fallbacks"]) + list(extra_fallbacks),
        "unresolved": ss_start["unresolved"],
    }


def economy_law(zf, ideas):
    """The economy-category law among the save's ideas/laws, or None."""
    from tools.approx.country_start import load_ideas
    db = load_ideas(zf)
    hits = [i for i in ideas if db.get(i, {}).get("category") == "economy" and db[i].get("law")]
    return hits[0] if len(hits) == 1 else None


def fallback(text):
    return tagged(text, "APPROXIMATED", "fallback to history files")


def add_cli(ap):
    """Shared ``--save PATH`` / ``--decoder PATH`` options."""
    ap.add_argument("--save", default=None,
                    help="start from this 1.19.2 save (plaintext/melted, or HOI4bin5 with the pinned decoder) "
                         "instead of the history-file 1936 start")
    ap.add_argument("--decoder", default=None, help="pinned Rakaly 0.8.19 executable for HOI4bin5 saves")


def from_args(a, start_attr=None, default_start=None):
    """Save start from parsed args, or None. ``--save`` excludes a non-default ``--start``."""
    if not getattr(a, "save", None):
        return None
    if start_attr and getattr(a, start_attr, default_start) not in (None, default_start):
        raise SaveStartError("--save sets the start date from the save; do not also pass --start")
    return load_save_start(a.save, a.tag, a.decoder)


def text_lines(sec):
    """Plain-text lines for a report's save_start section."""
    L = [f"  save start: {sec['save']} ({sec['format']}) date {sec['date']['value']}; factories "
         f"{sec['factories']['value']} [{sec['factories']['status']}]"]
    L += [f"  FALLBACK: {f['value']}" for f in sec["fallbacks"]]
    return L
