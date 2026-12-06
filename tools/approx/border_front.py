"""Border with the enemy: shared land provinces, terrain mix and a frontage rule (X075, PLANNING_APPROXIMATION).

Province map (2/2). Using the X074 index (``province_map``) this module finds, for a tag and an enemy tag:

* the land provinces of the two tags' owned states that touch on a side in the bitmap (``pixel`` contacts between two
  land provinces; SOURCE_DERIVED from ``map/provinces.bmp`` and ``history/states``). ``adjacencies.csv`` rows are not
  counted (their gameplay effect is UNRESOLVED, as in X074);
* ownership at the date from the state history files (``country_start.load_states``), or, for ``force_for_date --save``,
  from the save's states block (X029 reader, APPROXIMATED). Ownership changes after that date are UNRESOLVED;
* the terrain mix of the border provinces (each border province counted once) and the terrain weights built from it
  (APPROXIMATED: every border province weighs the same). Terrains the certified Land Combat Simulator does not know
  (for example ``unknown``) are listed and left out of the weights, which sum to 1 over the rest;
* an approximate number of divisions to cover the border: ``ceil(rule * border provinces on your side)`` at a named
  divisions-per-border-province rule (APPROXIMATED planning parameter, default 1, not a game mechanic).

Tags without a shared land border report so (no border provinces, frontage 0, no weights) instead of failing.
Occupation, fortifications, supply, rivers, straits and the real frontage of a province are UNRESOLVED. Never exactness
evidence; read-only on the pinned game files; nothing is specific to a country.
"""
from __future__ import annotations

import math

from tools.approx import country_start as cs
from tools.approx import province_map as pm
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "border_front/1"
DEFAULT_DIVISIONS_PER_PROVINCE = 1.0
SIM_TERRAINS = ("plains", "hills", "forest", "jungle", "mountain", "marsh", "urban", "desert")
RULE_NOTE = ("APPROXIMATED planning rule chosen by this tool, not a game mechanic: divisions to cover the border = "
             "ceil(divisions_per_border_province * land provinces on your side that touch the enemy)")
UNRESOLVED = ("ownership changes after the ownership date (events, focus effects, wars, occupation) are not followed",
              "fortifications, rivers, supply, straits and the real combat width of each province are not evaluated",
              "adjacencies.csv contacts and the left/right bitmap edge wrap-around are not counted as border")


class BorderFrontError(ValueError):
    """Fail-closed error (callers turn it into exit 2)."""


def check_rule(rule):
    if rule is None:
        return DEFAULT_DIVISIONS_PER_PROVINCE
    if isinstance(rule, bool) or not isinstance(rule, (int, float)) or not math.isfinite(rule) or rule <= 0:
        raise BorderFrontError("--divisions-per-border-province must be a positive number")
    return float(rule)


def history_owners(zf, date):
    """({state id: owner}, note) from the state history files at ``date`` (YYYY.M.D)."""
    try:
        states, malformed = cs.load_states(zf, cs.parse_date(date))
    except cs.CountryStartError as exc:
        raise BorderFrontError(str(exc)) from exc
    if malformed:
        raise BorderFrontError(f"state history files not readable: {malformed[:2]}")
    owners = {int(s["id"]): s["owner"] for s in states if s["owner"] is not None}
    return owners, f"history/states owners at {date}"


def border_pairs(index, owners, tag, enemy):
    """Sorted (my province, enemy province) pairs of land provinces in contact on a bitmap side."""
    mine, theirs = set(), set()
    for sid, owner in owners.items():
        if owner == tag:
            mine.update(index["states"].get(sid, ()))
        elif owner == enemy:
            theirs.update(index["states"].get(sid, ()))
    land = lambda p: index["provinces"][p]["type"] == "land"  # noqa: E731
    pairs = set()
    for p in mine:
        if not land(p):
            continue
        for n, contacts in index["adjacency"][p].items():
            if n in theirs and land(n) and any(c["type"] == "pixel" for c in contacts):
                pairs.add((p, n))
    return sorted(pairs)


def section(zf, tag, enemy, date, owners=None, ownership_note=None, rule=None, index=None):
    """Border section for ``tag`` against ``enemy``; ``owners`` ({state id: owner}) overrides the history files."""
    rule = check_rule(rule)
    index = index or pm.load_index(zf)
    if owners is None:
        owners, ownership_note = history_owners(zf, date)
    pairs = border_pairs(index, owners, tag, enemy)
    mine = sorted({a for a, _ in pairs})
    theirs = sorted({b for _, b in pairs})
    both = sorted(set(mine) | set(theirs))
    terrain = {}
    for p in both:
        t = index["provinces"][p]["terrain"]
        terrain[t] = terrain.get(t, 0) + 1
    terrain = dict(sorted(terrain.items()))
    known = {t: n for t, n in terrain.items() if t in SIM_TERRAINS}
    left_out = {t: n for t, n in terrain.items() if t not in SIM_TERRAINS}
    total = sum(known.values())
    weights = {t: n / total for t, n in known.items()} if total else None
    unresolved = [tagged(u, "UNRESOLVED") for u in UNRESOLVED]
    if left_out:
        unresolved.append(tagged(f"border provinces with terrain unknown to the combat simulator are left out of "
                                 f"the weights: {left_out}", "UNRESOLVED"))
    if not pairs:
        unresolved.append(tagged(f"{tag} and {enemy} share no land border at the ownership date; frontage 0 and no "
                                 "terrain weights (consumers keep the user's terrain)", "UNRESOLVED"))
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "tag": tag, "enemy": enemy, "date": date,
        "shared_border": bool(pairs),
        "ownership": tagged({"source": ownership_note, "owned_states": {
            tag: sum(1 for o in owners.values() if o == tag), enemy: sum(1 for o in owners.values() if o == enemy)}},
            "SOURCE_DERIVED" if ownership_note and ownership_note.startswith("history") else "APPROXIMATED",
            "state ownership used for the border"),
        "border_provinces": tagged({"mine": mine, "enemy": theirs, "contacts": [list(p) for p in pairs]},
                                   "SOURCE_DERIVED", "pixel contacts between land provinces of the two owners "
                                   "(map/provinces.bmp, map/definition.csv, history/states)"),
        "terrain_mix": tagged(terrain, "SOURCE_DERIVED", "border provinces counted once each (both sides)"),
        "terrain_weights": tagged(weights, "APPROXIMATED" if weights else "UNRESOLVED",
                                  "share of border provinces per simulator terrain, every province weighing the "
                                  "same" if weights else "no border province with a simulator terrain"),
        "frontage": tagged({"divisions_per_border_province": rule, "border_provinces_mine": len(mine),
                            "divisions_to_cover": math.ceil(rule * len(mine) - 1e-9)}, "APPROXIMATED", RULE_NOTE),
        "unresolved": unresolved,
    }


def lines(sec):
    """Plain text lines for a border section."""
    f = sec["frontage"]["value"]
    L = [f"{sec['tag']} vs {sec['enemy']} border at {sec['date']} [{sec['border_provinces']['status']}]: "
         f"{f['border_provinces_mine']} of your land provinces and {len(sec['border_provinces']['value']['enemy'])} "
         f"enemy land provinces touch; ownership {sec['ownership']['value']['source']} "
         f"[{sec['ownership']['status']}]"]
    if sec["terrain_weights"]["value"]:
        L.append("terrain weights [APPROXIMATED]: " + ", ".join(
            f"{t} {w:.3f}" for t, w in sec["terrain_weights"]["value"].items()))
    L.append(f"divisions to cover the border: {f['divisions_to_cover']} at {f['divisions_per_border_province']:g} "
             f"per border province [APPROXIMATED, named rule, not a game mechanic]")
    L += [f"UNRESOLVED {u['value']}" for u in sec["unresolved"]]
    return L
