"""Start air wings and fleets of a tag as ``air_lab`` and ``naval_lab`` scenarios (S01b; PLANNING_APPROXIMATION).

Extends the S01a export of ``start_oob``: the start order of battle read from ``history/units`` (air wings by airframe
or legacy equipment name, ships by hull type and fleet) becomes a scenario the existing laboratories run unmodified.

Air (``air_lab``, air superiority): an airframe is a fighter airframe when it is a land ``small_plane_airframe_N``
(role fighter) or a ``medium_plane_fighter_airframe_N`` (role heavy fighter) the certified Air Designer can design.
Legacy equipment names (``fighter_equipment_N``) are resolved to their airframe through the ``derived_variant_name`` of
``common/units/equipment/plane_airframes.txt``. Every other entry (bombers, CAS, naval bombers, transports, carrier air
groups, names the designer does not know) is **omitted and named with the reason**, never guessed. The history files
give an airframe and a plane count but not its modules, so the design is an **assumption**: the highest ``air_attack``
legal design of that airframe among the first ``--design-limit`` the certified generator emits for the start
technologies (APPROXIMATED, named in the wing).

Naval (``naval_lab``): each ship block names its class (``definition``: destroyer, light_cruiser, heavy_cruiser,
battleship, carrier, submarine, battle_cruiser) and its hull type (legacy ``destroyer_1`` or Man the Guns
``ship_hull_light_1``). The ``ship_designs`` hull of the same name as the class is used when the hull type belongs to that
class's family; anything else (battle_cruiser, carrier conversions, coastal defence ships, pre-dreadnoughts,
panzerschiffe) is omitted and named. The hull generation (``_<n>``) and the ship's modules are not in the history file,
so every entry is the rank-1 design of its hull under the start technologies (APPROXIMATED). ``--fleets`` /
``--vs-fleets`` restrict a side to named fleets; otherwise every fleet is put into one battle.

Both scenarios are validated by the laboratories' own schema checks. Read-only on the pinned game files; never
exactness evidence; nothing here recomputes a combat or economic formula; nothing is specific to a country.

CLI (through ``start_oob``):
  python -m tools.approx.start_oob --tag ENG --date 1939.9.1 --dlc "By Blood Alone" --vs GER --air-lab-scenario a.json
  python -m tools.approx.start_oob --tag ENG --date 1939.9.1 --dlc "By Blood Alone" --vs GER --naval-lab-scenario n.json
          [--fleets "Home Command" ...] [--vs-fleets NAME ...] [--design-limit 20000]  (naval needs "Man the Guns")
"""
from __future__ import annotations

import re

from tools.approx import country_start as cs
from tools.approx.clausewitz import first_scalar, parse_text, read_member, walk

AIRFRAMES_FILE = "common/units/equipment/plane_airframes.txt"
DEFAULT_DESIGN_LIMIT = 20_000
MAX_AIR_WINGS = 10
# the history file names each ship's class (``definition``) and its hull type: legacy types are ``destroyer_1``, Man the
# Guns types ``ship_hull_light_1``; the designer hull is the class when the hull type belongs to that class's family
LEGACY_SHIP = re.compile(r"^(destroyer|light_cruiser|heavy_cruiser|battleship|carrier|submarine)_(\d+)$")
FAMILY_SHIP = re.compile(r"^ship_hull_(light|cruiser|heavy|carrier|submarine)_(\d+)$")
HULL_FAMILY = {"destroyer": "light", "light_cruiser": "cruiser", "heavy_cruiser": "cruiser", "battleship": "heavy",
               "carrier": "carrier", "submarine": "submarine"}
NAVAL_DLC = "Man the Guns"
NAVAL_HULL_ORDER = ("battleship", "heavy_cruiser", "light_cruiser", "destroyer", "carrier", "submarine")


def variant_to_airframe(zf):
    """{legacy equipment name: airframe id} from ``derived_variant_name`` in the pinned airframe file."""
    block, _ = parse_text(read_member(zf, AIRFRAMES_FILE))
    out = {}
    for _, e in walk(block):
        if isinstance(e["value"], list):
            name = first_scalar(e["value"], "derived_variant_name")
            if name:
                out[str(name)] = e["key"]
    return out


def classify_airframe(frame):
    """(designer role, None) for an airframe air_lab can field, else (None, reason)."""
    if frame.startswith("cv_"):
        return None, "carrier air group: carrier combat is UNRESOLVED in air_lab (land-based wings only)"
    if re.fullmatch(r"small_plane_airframe_\d+", frame):
        return "fighter", None
    if re.fullmatch(r"medium_plane_fighter_airframe_\d+", frame):
        return "heavy_fighter", None
    return None, ("role is not fought by air_lab (air_superiority / interception only: CAS, naval strike, tactical "
                  "and strategic bombing and transport are not simulated)")


def _technologies(zf, rep, date, game_rules):
    """(start technologies assumed beyond tech_at_date) exactly as the S01a land export does."""
    from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
    from tools.approx.start_oob import StartOobError
    try:
        start = cs.build_summary(zf, rep["tag"], date, rep["declared_dlcs"], game_rules)["technologies"]["value"]
        base = tech_report(zf, rep["tag"], date, (), date)["technologies"]["value"]
    except (cs.CountryStartError, TechAtDateError) as exc:
        raise StartOobError(str(exc)) from None
    return sorted(set(start)), sorted(set(start) - set(base))


def air_groups(zf, rep):
    """Start air units grouped by airframe: ({airframe: {"planes", "wings", "history_names"}}, omitted rows)."""
    resolve = variant_to_airframe(zf)
    frames, omitted = {}, []
    for name, row in rep["air"]["by_equipment"].items():
        frame = resolve.get(name, name)
        role, why = classify_airframe(frame)
        if role is None:
            omitted.append({"equipment": name, "airframe": frame, "wings": row["wings"],
                            "aircraft": row["aircraft"], "reason": why})
            continue
        g = frames.setdefault(frame, {"role": role, "planes": 0, "wings": 0, "history_names": []})
        g["planes"] += row["aircraft"]
        g["wings"] += row["wings"]
        g["history_names"].append(name)
    return frames, omitted


def best_design(zf, tag, frame, role, technologies, dlcs, limit):
    """Highest air_attack legal design of ``frame`` among the first ``limit`` the certified generator emits."""
    from tools.approx.air_generator import complete_generator
    from tools.approx.designer_bridge import load_compiled, load_designer
    air, _ = load_designer("air")
    compiled, _ = load_compiled()
    ctx = air.AircraftDesignContext.from_dict({"game_version": "1.19.2", "enabled_dlcs": list(dlcs),
                                               "technologies": sorted(technologies)})
    gen = complete_generator(air, compiled)
    known = gen.catalog.airframes.get(frame)
    if known is None or known.is_archetype:
        return None, f"the certified Air Designer has no designable airframe {frame!r}"
    calc = air.AircraftStatCalculator.from_compiled(compiled)
    req = air.AircraftGenerationRequest.create(roles=[role], airframe_ids=[frame], output_limit=limit)
    best, count = None, 0
    try:
        for g in gen.iter_designs(ctx, req):
            count += 1
            design = g.design if hasattr(g, "design") else g
            res = calc.calculate(design, ctx)
            if not res.buildable:
                continue
            out = res.to_dict(include_trace=False)
            view = out["mission_stats"].get("air_superiority")
            if not view or "air_attack" not in view["stats"]:
                continue
            key = (-view["stats"]["air_attack"], view["stats"].get("build_cost_ic") or 0.0, out["design_id"])
            if best is None or key < best[0]:
                best = (key, design.to_dict()["modules"], out["design_id"])
    except Exception as exc:  # the certified generator's own error types
        return None, f"the certified Air Designer cannot generate {frame!r}: {exc}"
    if best is None:
        return None, (f"no buildable {role} design of {frame!r} for the start technologies and declared DLC set "
                      f"({count} generated)")
    return {"modules": best[1], "design_id": best[2], "generated": count,
            "stopped_by_limit": count >= limit}, None


def _side_air(zf, rep, date, game_rules, limit):
    from tools.approx.start_oob import StartOobError
    start, assumed = _technologies(zf, rep, date, game_rules)
    frames, omitted = air_groups(zf, rep)
    dlcs = tuple(rep["declared_dlcs"] or ())
    wings, notes = [], []
    for frame in sorted(frames):
        g = frames[frame]
        found, why = best_design(zf, rep["tag"], frame, g["role"], start, dlcs, limit)
        if found is None:
            omitted.append({"equipment": "+".join(g["history_names"]), "airframe": frame, "wings": g["wings"],
                            "aircraft": g["planes"], "reason": why})
            continue
        wings.append({"name": f"{frame} ({g['wings']} wing(s))", "planes": g["planes"],
                      "design": {"airframe_id": frame, "modules": found["modules"]}})
        notes.append(f"{frame}: {g['planes']} planes in {g['wings']} wing(s); modules are not in the history file - "
                     f"highest air_attack design among {found['generated']} generated"
                     + (" (generator stopped at the limit: a prefix, not every legal design)"
                        if found["stopped_by_limit"] else "") + f" [{found['design_id']}]")
    if len(wings) > MAX_AIR_WINGS:
        raise StartOobError(f"{rep['tag']}: {len(wings)} fighter airframe groups exceed air_lab's {MAX_AIR_WINGS}")
    if not wings:
        raise StartOobError(f"{rep['tag']}: no start air wing can be fielded by air_lab: "
                            + "; ".join(f"{o['equipment']}: {o['reason']}" for o in omitted))
    return {"tag": rep["tag"], "assume_technologies": assumed, "wings": wings}, omitted, notes


def _omitted_text(tag, omitted):
    return [f"{tag}: omitted {o['wings']} wing(s) / {o['aircraft']} aircraft of {o['equipment']} ({o['airframe']}): "
            f"{o['reason']}." for o in omitted]


def air_lab_scenario(zf, tag, vs, dlcs=None, date=cs.DEFAULT_DATE, mission="air_superiority", game_rules=None,
                     limit=DEFAULT_DESIGN_LIMIT):
    """A validated ``air_lab`` scenario: ``tag``'s start fighter wings against ``vs``'s (explicit plane counts)."""
    from tools.approx import air_lab as al
    from tools.approx.start_oob import StartOobError, build_report
    if not isinstance(limit, int) or limit < 1:
        raise StartOobError("--design-limit must be a positive integer")
    sides, notes, omitted_all = {}, [], {}
    for side, name in (("mine", tag), ("enemy", vs)):
        rep = build_report(zf, name, dlcs, date, evaluate_templates=False, game_rules=game_rules)
        sides[side], omitted, designed = _side_air(zf, rep, date, game_rules, limit)
        notes += [f"{rep['tag']}: {d}." for d in designed] + _omitted_text(rep["tag"], omitted)
        omitted_all[side] = omitted
        if rep["air"]["aircraft"]["status"] == "UNRESOLVED":
            notes.append(f"{rep['tag']}: an unevaluated condition could change its air wings; counts are those read "
                         "(declare --dlc to evaluate)")
    scenario = {
        "schema": al.SCENARIO_SCHEMA,
        "name": f"{sides['mine']['tag']} start fighter wings vs {sides['enemy']['tag']} start fighter wings, {date}",
        "description": "PLANNING_APPROXIMATION, exported by start_oob (S01b). Wings and plane counts from "
                       "history/units grouped by airframe; each mine wing meets each enemy wing as a separate "
                       "engagement (the certified kernel has no mixed-wing combat); no airbases, range, stockpiles, "
                       "experience or replacement. " + " ".join(notes),
        "date": date, "start": date, "dlc": list(rep["declared_dlcs"] or ()), "mission": mission,
        "sides": sides, "sizing": {"mode": "explicit"}, "engine": {"type": "combat"},
    }
    try:
        return al.validate_scenario(scenario)
    except al.AirLabError as exc:
        raise StartOobError(str(exc)) from None


def ship_hull(hull_type, definition):
    """(designer hull, None) for a start ship's hull type and class, else (None, reason)."""
    m = LEGACY_SHIP.match(hull_type)
    if m:
        return (m.group(1), None) if m.group(1) == definition else (
            None, f"hull type {hull_type} with class {definition!r} has no certified Ship Designer hull (UNRESOLVED)")
    m = FAMILY_SHIP.match(hull_type)
    if m and definition in HULL_FAMILY and HULL_FAMILY[definition] == m.group(1):
        return definition, None
    return None, (f"class {definition!r} on hull type {hull_type} has no certified Ship Designer hull (UNRESOLVED; "
                  "never mapped to another hull)")


def naval_groups(rep, fleets=None):
    """({hull: ships}, {(type, class): (ships, reason)}, fleet names) from the report's fleets (all, or those named)."""
    from tools.approx.start_oob import StartOobError
    available = rep["naval"]["fleet_classes"]
    if fleets:
        unknown = sorted(set(fleets) - set(available))
        if unknown:
            raise StartOobError(f"{rep['tag']} has no start fleet {unknown}; fleets: {sorted(available)}")
    chosen = {n: c for n, c in available.items() if not fleets or n in fleets}
    hulls, omitted = {}, {}
    for classes in chosen.values():
        for key, count in classes.items():
            hull_type, definition = key.split("|")
            hull, why = ship_hull(hull_type, definition)
            if hull:
                hulls[hull] = hulls.get(hull, 0) + count
            else:
                n, _ = omitted.get(key, (0, why))
                omitted[key] = (n + count, why)
    return hulls, omitted, sorted(chosen)


def _side_naval(zf, rep, date, game_rules, fleets):
    from tools.approx.start_oob import StartOobError
    from tools.approx import naval_lab as nl
    from tools.approx.ship_designs import HULLS
    _, assumed = _technologies(zf, rep, date, game_rules)
    hulls, omitted, chosen = naval_groups(rep, fleets)
    entries_ = []
    for hull in NAVAL_HULL_ORDER:
        if hulls.get(hull):
            if hull not in HULLS:  # defensive: the designer's own hull list is authoritative
                omitted[hull] = (hulls[hull], "no certified Ship Designer hull of this class (UNRESOLVED)")
                continue
            entries_.append({"name": f"{hull} x{hulls[hull]}", "quantity": hulls[hull], "design": {"hull": hull}})
    # the lab's own design path decides which hulls are buildable at the start technologies; the rest are omitted
    stub = {"date": date, "start": date, "dlc": list(rep["declared_dlcs"] or ()),
            "sides": {"mine": {"tag": rep["tag"], "assume_technologies": assumed}}}
    try:
        designs = nl._Designs(zf, stub, "mine")
    except nl.NavalLabError as exc:
        raise StartOobError(str(exc)) from None
    buildable = []
    for e in entries_:
        try:
            designs.row(e["design"], e["name"])
            buildable.append(e)
        except nl.NavalLabError as exc:
            omitted[f"{e['design']['hull']}|hull"] = (e["quantity"], f"no buildable rank-1 design at the start "
                                                      f"technologies ({exc})")
    entries_ = buildable
    if not entries_:
        raise StartOobError(f"{rep['tag']}: no start ship can be fielded by naval_lab"
                            + (f" (omitted: {omitted})" if omitted else ""))
    notes = [f"{rep['tag']}: fleets {chosen}; " + ", ".join(f"{e['quantity']} {e['design']['hull']}"
                                                            for e in entries_) + "."]
    notes += [f"{rep['tag']}: omitted {n} x {t.replace('|', ' / ')}: {why}." for t, (n, why) in sorted(omitted.items())]
    return {"tag": rep["tag"], "assume_technologies": assumed, "fleet": entries_}, omitted, notes


def naval_lab_scenario(zf, tag, vs, dlcs=None, date=cs.DEFAULT_DATE, fleets=None, vs_fleets=None, game_rules=None):
    """A validated ``naval_lab`` scenario: ``tag``'s start ships against ``vs``'s, explicit ship counts."""
    from tools.approx import naval_lab as nl
    from tools.approx.start_oob import StartOobError, build_report
    if NAVAL_DLC not in (dlcs or ()):
        raise StartOobError(f"the certified Ship Designer's hulls and the history fleets' hull names need the "
                            f"{NAVAL_DLC!r} DLC: declare it with --dlc (declared: {list(dlcs or ())})")
    sides, notes = {}, []
    for side, name, keep in (("mine", tag, fleets), ("enemy", vs, vs_fleets)):
        rep = build_report(zf, name, dlcs, date, evaluate_templates=False, game_rules=game_rules)
        sides[side], _, n = _side_naval(zf, rep, date, game_rules, keep)
        notes += n
        if rep["naval"]["ships"]["status"] == "UNRESOLVED":
            notes.append(f"{rep['tag']}: an unevaluated condition could change its ships; counts are those read "
                         "(declare --dlc to evaluate)")
    # naval_lab scenarios have no description key (fail-closed schema), so the provenance travels in the name
    scenario = {
        "schema": nl.SCENARIO_SCHEMA,
        "name": f"{sides['mine']['tag']} start fleet vs {sides['enemy']['tag']} start fleet, {date} "
                "[PLANNING_APPROXIMATION, exported by start_oob (S01b); ship counts per hull from history/units; "
                "hull generation and modules are not in the history file, so each entry is the rank-1 design of its "
                "hull under the start technologies; every selected ship is in one battle with no carrier air wings, "
                "regions, supremacy or doctrine] " + " ".join(notes),
        "date": date, "start": date, "dlc": list(rep["declared_dlcs"] or ()), "sides": sides,
        "sizing": {"mode": "explicit"},
    }
    try:
        return nl.validate_scenario(scenario)
    except nl.NavalLabError as exc:
        raise StartOobError(str(exc)) from None
