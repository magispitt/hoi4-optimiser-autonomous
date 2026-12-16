"""Naval Combat Laboratory: run a user-written naval scenario in the certified Naval Combat Simulator (L03a).

PLANNING_APPROXIMATION. A JSON scenario file (keys, units, defaults and provenance: ``naval_lab_schema.json``) gives a
date, battle settings, two sides (tag, assumed technologies, a fleet of one or more entries, side settings) and how the
fleets are sized (explicit ship counts or equal IC). An entry's design is one of the ``ship_designs`` designs of a hull
(by rank or design id) or an exact hull + modules, checked for legality and calculated by the certified Ship Designer
v0.5; several entries may share a hull, so mixed designs are allowed. Designs reach the certified Naval Combat
Simulator v2.2 only through the designer's own adapter; both are imported unmodified and nothing here recomputes a
combat formula. Unknown keys and unsupported inputs fail closed (exit 2). Never exactness evidence.

L03b adds the hourly timeline (``--csv``), per-side outcomes and batches (``naval_lab_batch``).

CLI:  python -m tools.approx.naval_lab <scenario.json | example name> [--format json|text|markdown] [--csv FILE]
      python -m tools.approx.naval_lab --batch <batch.json | batch name> [--format ...] [--csv FILE]
      python -m tools.approx.naval_lab --list-examples | --list-batches
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from dataclasses import asdict
from pathlib import Path

from tools.approx import budget_guard as bg
from tools.approx import naval_matchup as nm
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "naval_lab/1"
SCENARIO_SCHEMA = "naval_lab_scenario/1"
HERE = Path(__file__).resolve().parent
EXAMPLES_DIR = HERE / "naval_scenarios"
SPEC = json.loads((HERE / "naval_lab_schema.json").read_text(encoding="utf-8"))
SIDES = ("mine", "enemy")
SIZING_MODES = ("explicit", "equal_ic")
MAX_ENTRIES, MAX_SHIPS, MAX_LIMIT = 20, nm.MAX_SHIPS_PER_HULL, 2000
_NO = "not in the certified naval kernel (UNRESOLVED)"
NOT_SUPPORTED = {
    "retreat": f"retreat behaviour is {_NO}", "doctrine": f"naval doctrines are {_NO}; give the effect as side settings",
    "admiral": f"admirals are {_NO}; give the effect as side settings",
    "mio": f"MIO effects are {_NO}", "region": f"naval regions and spotting are {_NO}",
    "supremacy": f"naval supremacy is {_NO}", "air_wings": f"carrier air wings are {_NO}",
    "air_support": f"land-based naval air support is {_NO}",
}
UNRESOLVED_ALWAYS = (
    "retreat, sinking thresholds, repairs and reinforcement are modelled only as far as the certified kernel models "
    "them (an expected-value HP timeline of at most 72 hours)",
    "naval regions, spotting, naval supremacy, doctrines, admirals, MIO/refits, country and idea modifiers are not "
    "applied (only as typed-in side settings)",
    "carrier air wings are not simulated from designs: only the kernel's side-settings carrier inputs exist",
    "which designs a country or its AI actually builds and its fleet composition are unknown; each entry is an "
    "assumption",
    "conditional (e.g. DLC-gated) start technologies are excluded by tech_at_date; name them in "
    "assume_technologies if wanted",
)

TIMELINE_COLUMNS = ("hour", "a_screen_hp", "a_capital_hp", "a_carrier_hp", "a_sub_hp", "a_total_hp",
                    "b_screen_hp", "b_capital_hp", "b_carrier_hp", "b_sub_hp", "b_total_hp", "a_screen_efficiency",
                    "b_screen_efficiency", "a_positioning", "b_positioning", "a_full_hp_ship_equivalents",
                    "b_full_hp_ship_equivalents", "a_ic_equivalent_str_damage", "b_ic_equivalent_str_damage")
TIMELINE_NOTE = "columns a_ are side 'mine', b_ side 'enemy'; HP is expected value by line"
OUTCOME_NOTE = ("strength damage only: the kernel has no retreat and removes no ship at a sinking threshold, so "
                "'full-HP ship equivalents lost' is HP lost over ship HP, not a count of ships sunk, and 'more HP "
                "at the end' is not a victory")
TEXT_EVERY_HOURS = 6


class NavalLabError(nm.NavalMatchupError):
    """Fail-closed error (CLI exit 2)."""


def _section(data, name, where):
    """``data`` must be an object using only the keys of the schema section ``name``."""
    if not isinstance(data, dict):
        raise NavalLabError(f"{where} must be a JSON object")
    spec = SPEC[name]
    for key in data:
        if key not in spec:
            why = NOT_SUPPORTED.get(key)
            raise NavalLabError(f"{where}: unsupported key {key!r}" + (f": {why}" if why else "")
                                + f"; supported keys: {sorted(spec)}")
    missing = [k for k, v in spec.items() if v.get("required") and k not in data]
    if missing:
        raise NavalLabError(f"{where}: missing required key(s) {missing}")
    return data


def _int(value, where, low=1, high=MAX_SHIPS):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise NavalLabError(f"{where} must be an integer from {low} to {high}")
    return value


def _names(value, where):
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise NavalLabError(f"{where} must be a list of names")
    return value


def _settings(data, section, where):
    """Type-check settings against the schema; ranges are left to the certified simulator's own validation."""
    for key, value in _section(data, section, where).items():
        unit = SPEC[section][key]["unit"]
        if unit == "boolean":
            ok = isinstance(value, bool)
        elif unit == "integer":
            ok = isinstance(value, int) and not isinstance(value, bool)
        else:
            ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        if not ok:
            raise NavalLabError(f"{where}.{key} must be a {unit}")
    return data


def _check_design(design, where):
    _section(design, "design", where)
    if "hull_id" in design:
        extra = sorted(set(design) - {"hull_id", "modules"})
        if extra:
            raise NavalLabError(f"{where}: hull_id takes only 'modules', not {extra}")
        mods = design.get("modules", {})
        if not isinstance(design["hull_id"], str) or not isinstance(mods, dict) \
                or not all(isinstance(v, str) for v in mods.values()):
            raise NavalLabError(f"{where}: hull_id is a name and modules is an object of slot: module names")
        return
    if "modules" in design:
        raise NavalLabError(f"{where}.modules needs hull_id")
    from tools.approx.ship_designs import HULLS
    if design.get("hull") not in HULLS:
        raise NavalLabError(f"{where}: give hull_id + modules, or hull as one of {sorted(HULLS)}")
    if "rank" in design and "design_id" in design:
        raise NavalLabError(f"{where}: give rank or design_id, not both")
    _int(design.get("rank", 1), f"{where}.rank", 1, MAX_LIMIT)
    _int(design.get("limit", SPEC["design"]["limit"]["default"]), f"{where}.limit", 1, MAX_LIMIT)
    _int(design.get("max_hulls", 1), f"{where}.max_hulls", 1, 5)
    for key in ("design_id", "objective"):
        if key in design and not isinstance(design[key], str):
            raise NavalLabError(f"{where}.{key} must be a name")
    if design.get("objective") == "combat":
        raise NavalLabError(f"{where}.objective must be a single stat, not 'combat'")


def validate_scenario(sc):
    """Structural check against ``naval_lab_schema.json``; returns the scenario unchanged."""
    _section(sc, "top", "scenario")
    if sc["schema"] != SCENARIO_SCHEMA:
        raise NavalLabError(f"scenario schema must be {SCENARIO_SCHEMA!r}")
    _names(sc.get("dlc", []), "dlc")
    _settings(sc.get("battle", {}), "battle", "battle")
    sizing = _section(sc.get("sizing", {}), "sizing", "sizing")
    mode = sizing.get("mode", "explicit")
    if mode not in SIZING_MODES:
        raise NavalLabError(f"sizing.mode must be one of {SIZING_MODES}")
    ref = None
    gap = sizing.get("max_budget_gap", bg.DEFAULT_MAX_BUDGET_GAP)
    if not bg.valid_gap(gap):
        raise NavalLabError("sizing.max_budget_gap must be a number from 0 to below 1")
    given = [k for k in ("budget", "reference_side", "max_budget_gap") if k in sizing]
    if mode == "explicit" and given:
        raise NavalLabError(f"sizing.mode 'explicit' takes no {given}")
    if mode == "equal_ic":
        if len([k for k in given if k != "max_budget_gap"]) != 1:
            raise NavalLabError("sizing.mode 'equal_ic' needs exactly one of budget or reference_side")
        if "budget" in sizing:
            b = sizing["budget"]
            if isinstance(b, bool) or not isinstance(b, (int, float)) or not 1.0 <= b <= 1e9:
                raise NavalLabError("sizing.budget must be a number from 1 to 1e9")
        else:
            ref = sizing["reference_side"]
            if ref not in SIDES:
                raise NavalLabError(f"sizing.reference_side must be one of {SIDES}")
    sides = sc["sides"]
    if not isinstance(sides, dict) or set(sides) != set(SIDES):
        raise NavalLabError("sides must be an object with exactly the keys 'mine' and 'enemy'")
    for side in SIDES:
        s = _section(sides[side], "side", f"sides.{side}")
        if not isinstance(s["tag"], str):
            raise NavalLabError(f"sides.{side}.tag must be a country tag")
        _names(s.get("assume_technologies", []), f"sides.{side}.assume_technologies")
        _settings(s.get("settings", {}), "side_settings", f"sides.{side}.settings")
        fleet = s["fleet"]
        if not isinstance(fleet, list) or not 1 <= len(fleet) <= MAX_ENTRIES:
            raise NavalLabError(f"sides.{side}.fleet must be a list of 1 to {MAX_ENTRIES} entries")
        for i, entry in enumerate(fleet):
            where = f"sides.{side}.fleet[{i}]"
            _section(entry, "entry", where)
            _int(entry["quantity"], f"{where}.quantity")
            _check_design(entry["design"], f"{where}.design")
    return sc


def battle_settings(sim, sc):
    """The certified ``BattleSettings`` with both ``BattleSideSettings`` for a validated scenario."""
    try:
        side = {s: sim.BattleSideSettings(**sc["sides"][s].get("settings", {})) for s in SIDES}
        st = sim.BattleSettings(**sc.get("battle", {}), side_a=side["mine"], side_b=side["enemy"])
        st.validate()
    except sim.NavalCombatError as exc:
        raise NavalLabError(f"settings rejected by the certified simulator: {exc}") from exc
    return st


class _Designs:
    """Certified designer results for one side, cached per request."""

    def __init__(self, zf, sc, side):
        from tools.approx import ship_designs as sd
        from tools.approx.tech_at_date import TechAtDateError, build_report as tech_report
        s = sc["sides"][side]
        self.tag, self.date = s["tag"], sc["date"]
        self.dlcs = tuple(sc.get("dlc", sd.DEFAULT_DLCS))
        try:
            tr = tech_report(zf, self.tag, self.date, (), sc.get("start", "1936.1.1"))
        except TechAtDateError as exc:
            raise NavalLabError(f"sides.{side} ({self.tag}): {exc}") from exc
        self.tag = tr["tag"]
        self.techs = sorted(set(tr["technologies"]["value"]) | set(s.get("assume_technologies", [])))
        self._lists = {}

    def row(self, design, where):
        from tools.approx import ship_designs as sd
        if "hull_id" in design:
            return self._exact(design, where)
        hull = design["hull"]
        objective = design.get("objective")
        limit = design.get("limit", SPEC["design"]["limit"]["default"])
        max_hulls = design.get("max_hulls", 1)
        key = (hull, objective, limit, max_hulls)
        if key not in self._lists:
            try:
                self._lists[key] = sd.designs_for(hull, self.techs, self.dlcs, objective, limit * max_hulls, limit,
                                                  max_hulls, keep_stat_result=True)
            except sd.ShipDesignsError as exc:
                raise NavalLabError(f"{where} ({self.tag}): {exc}") from exc
        sec = self._lists[key]
        rows = sec["designs"]
        if "design_id" in design:
            found = [(i, r) for i, r in enumerate(rows, 1) if r["design_id"] == design["design_id"]]
            if not found:
                raise NavalLabError(f"{where}: design_id {design['design_id']!r} is not among the {len(rows)} {hull} "
                                    f"designs of {self.tag} at {self.date} (limit {limit})")
            rank, row = found[0]
        else:
            rank = design.get("rank", 1)
            if len(rows) < rank:
                why = "; ".join(u["value"] for u in sec["unresolved"])
                raise NavalLabError(f"{where} ({self.tag}): no {hull} design at rank {rank} ({len(rows)} buildable at "
                                    f"{self.date}; assume_technologies may be needed) {why}".rstrip())
            row = rows[rank - 1]
        return row, {"source": "ship_designs", "hull": hull, "objective": sec["objective"]["value"]["stat"],
                     "rank": rank, "limit": limit, "design": row["design"]}

    def _exact(self, design, where):
        from tools.approx.designer_bridge import load_compiled, load_designer, ship_unlocks
        ship, _ = load_designer("ship")
        compiled, _ = load_compiled()
        ctx = ship.ShipDesignContext.from_dict({"game_version": "1.19.2", "enabled_dlcs": list(self.dlcs),
                                                "technologies": self.techs})
        try:
            d = ship.ShipDesign.create(design["hull_id"], design.get("modules", {}))
            result = ship.ShipStatCalculator.from_compiled(compiled, ship_unlocks()).calculate(d, ctx).to_dict()
        except Exception as exc:  # the certified designer's own error types
            legality = getattr(exc, "legality", None)
            why = "; ".join(f"{i.code}: {i.message}" for i in getattr(legality, "issues", ()))
            raise NavalLabError(f"{where}: the certified Ship Designer rejects this design for {self.tag} at "
                                f"{self.date}: {exc}" + (f" [{why}]" if why else "")) from exc
        row = {"design_id": result["design_id"], "hull_id": result["hull_id"], "stat_result": result}
        return row, {"source": "hull_id + modules", "design": d.to_dict()}


def _fleet(sim, ship, zf, sc, side):
    designs = _Designs(zf, sc, side)
    out = []
    for i, entry in enumerate(sc["sides"][side]["fleet"]):
        where = f"sides.{side}.fleet[{i}]"
        row, info = designs.row(entry["design"], f"{where}.design")
        stats, spec = nm.ship_stats(ship, sim, row, where)
        out.append({"name": entry.get("name") or f"{side} entry {i + 1}", "ship": stats, "info": info,
                    "quantity": entry["quantity"], "warnings": list(spec.warnings)})
    return designs.tag, out


def fleet_ic(fleet):
    return sum(e["quantity"] * e["ship"].ic_cost for e in fleet)


CAP_REASON = f"no budget multiple up to {bg.MAX_SCALE} within {MAX_SHIPS} ships an entry brings it inside"


def size_fleets(fleets, sizing):
    """(ship counts per side, IC budget, budget multiple). equal_ic scales a side's quantities by budget / its IC and
    rounds each down; if that leaves the fielded IC outside tolerance, the smallest fitting budget multiple is used."""
    counts = {side: [e["quantity"] for e in fleets[side]] for side in SIDES}
    if sizing.get("mode", "explicit") == "explicit":
        return counts, None, 1
    ref = sizing.get("reference_side")
    base = float(sizing["budget"]) if ref is None else fleet_ic(fleets[ref])

    def sized(k):
        out = {}
        for side in SIDES:
            scale = k * base / fleet_ic(fleets[side])
            out[side] = [k * e["quantity"] if side == ref else int(math.floor(e["quantity"] * scale + 1e-9))
                         for e in fleets[side]]
        return out

    def trial(k):
        c = sized(k)
        if any(min(c[s]) < 1 for s in SIDES) or (k > 1 and any(max(c[s]) > MAX_SHIPS for s in SIDES)):
            return None
        ic = {s: sum(n * e["ship"].ic_cost for n, e in zip(c[s], fleets[s])) for s in SIDES}
        return bg.ratio(ic["mine"], ic["enemy"])

    first = sized(1)
    for side in SIDES:
        if side == ref:
            continue
        if min(first[side]) < 1:
            raise NavalLabError(f"sizing: an IC budget of {base:g} buys no ship of some {side} entry; raise it")
        if sum(first[side]) > MAX_SHIPS * MAX_ENTRIES:
            raise NavalLabError(f"sizing: an IC budget of {base:g} buys too many {side} ships; lower it")
    k = bg.smallest_scale(trial, sizing.get("max_budget_gap", bg.DEFAULT_MAX_BUDGET_GAP))
    return sized(k), k * base, k


def outcomes(summary):
    """Per-side losses read off ``naval_matchup.summary``, and which side holds more HP at the end."""
    out = {}
    for side, key, ic in (("mine", "my", "my_ic_equivalent_damage_taken"),
                          ("enemy", "enemy", "enemy_ic_equivalent_damage_taken")):
        hp, ships = summary[f"{key}_hp"], summary[f"{key}_full_hp_ship_equivalents"]
        out[side] = {"hp_start": hp["start"], "hp_end": hp["end"], "hp_lost_fraction": hp["lost_fraction"],
                     "full_hp_ship_equivalents_lost": ships["start"] - ships["end"],
                     "ic_equivalent_strength_damage": summary[ic]}
    a, b = out["mine"]["hp_end"], out["enemy"]["hp_end"]
    out["more_hp_at_end"] = "equal" if math.isclose(a, b, rel_tol=1e-9) else "mine" if a > b else "enemy"
    return out


def build_report(zf, scenario):
    from tools.approx.designer_bridge import load_designer
    sc = validate_scenario(scenario)
    sim, sreport = nm._sim()
    settings = battle_settings(sim, sc)  # fail closed before the design searches
    ship, _ = load_designer("ship")
    tags, fleets = {}, {}
    for side in SIDES:
        tags[side], fleets[side] = _fleet(sim, ship, zf, sc, side)
    sizing = {"mode": "explicit", **sc.get("sizing", {})}
    counts, budget, scale = size_fleets(fleets, sizing)
    try:
        result = sim.simulate_battle(*(tuple(sim.FleetEntry(e["ship"], n) for e, n in zip(fleets[s], counts[s]))
                                       for s in SIDES), settings)
    except sim.NavalCombatError as exc:
        raise NavalLabError(f"rejected by the certified simulator: {exc}") from exc

    def used(data, given):
        return {k: {"value": data[k], "source": "scenario" if k in given else "default"} for k in data}

    st = asdict(settings)
    side_settings = {s: st.pop(k) for s, k in (("mine", "side_a"), ("enemy", "side_b"))}
    sides = {}
    for side in SIDES:
        s = sc["sides"][side]
        entries = [{"name": e["name"], "ships": n, "ic_each": e["ship"].ic_cost, "ic": n * e["ship"].ic_cost,
                    "design": tagged(e["info"], "APPROXIMATED", "which design is built is a user choice"),
                    "simulator_ship": tagged(asdict(e["ship"]), "SOURCE_DERIVED",
                                             "certified Ship Designer v0.5 stats via its own naval-combat adapter"),
                    "adapter_warnings": e["warnings"]} for e, n in zip(fleets[side], counts[side])]
        sides[side] = {"tag": tags[side],
                       "assume_technologies": tagged(list(s.get("assume_technologies", [])), "APPROXIMATED",
                                                     "user assertion"),
                       "fleet": entries, "ic_fielded": sum(e["ic"] for e in entries),
                       "settings": tagged(used(side_settings[side], s.get("settings", {})), "APPROXIMATED",
                                          "user inputs and certified simulator defaults")}
    res = result.to_dict()
    ic = {s: sides[s]["ic_fielded"] for s in SIDES}
    matchup = {"scale": scale, **bg.fields(ic["mine"], ic["enemy"],
                                           sizing.get("max_budget_gap", bg.DEFAULT_MAX_BUDGET_GAP),
                                           sizing["mode"] == "equal_ic")}
    return {
        **matchup,
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
        "name": sc.get("name"), "date": sc["date"],
        "enabled_dlcs": tagged(list(sc.get("dlc", SPEC["top"]["dlc"]["default"])), "APPROXIMATED", "user assumption"),
        "sizing": tagged({**sizing, "ic_budget": budget,
                          "rounding": "equal_ic scales each entry's quantity and rounds down"},
                         "APPROXIMATED", "user input"),
        "battle": tagged(used(st, sc.get("battle", {})), "APPROXIMATED",
                         "user inputs and certified simulator defaults"),
        "sides": sides, "simulator": sreport,
        "results": tagged({"hour_0": res["timeline"][0], "final": res["timeline"][-1],
                           "model_status": res["model_status"]}, "APPROXIMATED", nm.SIM_NOTE),
        "summary": tagged(nm.summary(result), "APPROXIMATED", nm.SIM_NOTE + "; from your side"),
        "outcomes": tagged(outcomes(nm.summary(result)), "APPROXIMATED", OUTCOME_NOTE),
        "timeline": tagged([{k: point[k] for k in TIMELINE_COLUMNS} for point in res["timeline"]], "APPROXIMATED",
                           TIMELINE_NOTE),
        "unresolved": [tagged(u, "UNRESOLVED") for u in UNRESOLVED_ALWAYS],
    }


def _fmt(v, digits=3):
    return "n/a" if v is None else f"{v:.{digits}f}"


def _fleet_lines(rep):
    for side in SIDES:
        s = rep["sides"][side]
        for e in s["fleet"]:
            sh = e["simulator_ship"]["value"]
            yield (f"{side} {s['tag']} '{e['name']}': {e['ships']} x {sh['ship_class']} {sh['design_id'].split(':', 1)[-1]} "
                   f"hp={sh['max_hp']:g} la={sh['light_attack']:g} ha={sh['heavy_attack']:g} "
                   f"torp={sh['torpedo_attack']:g} armor={sh['armor']:g} IC={e['ic_each']:g} each, {e['ic']:g} total")


def _setting_lines(rep):
    st = rep["battle"]["value"]
    yield ("battle: " + ", ".join(f"{k} {v['value']}" + ("" if v["source"] == "default" else " (scenario)")
                                  for k, v in st.items()))
    for side in SIDES:
        given = {k: v["value"] for k, v in rep["sides"][side]["settings"]["value"].items() if v["source"] == "scenario"}
        yield (f"{side} side settings: " + (", ".join(f"{k} {v}" for k, v in given.items()) + "; others default"
                                           if given else "all simulator defaults")
               + " (every value in --format json)")


def _outcome_rows(rep):
    s = rep["summary"]["value"]
    yield ["HP lost fraction", _fmt(s["my_hp"]["lost_fraction"]), _fmt(s["enemy_hp"]["lost_fraction"])]
    yield ["full-HP ship equivalents, end", _fmt(s["my_full_hp_ship_equivalents"]["end"], 1),
           _fmt(s["enemy_full_hp_ship_equivalents"]["end"], 1)]
    yield ["IC-equivalent damage taken", _fmt(s["my_ic_equivalent_damage_taken"], 1),
           _fmt(s["enemy_ic_equivalent_damage_taken"], 1)]


def _timeline_table(rep):
    """Every ``TEXT_EVERY_HOURS`` hours and the last hour; every hour is in json and --csv."""
    rows = rep["timeline"]["value"]
    header = ["hour"] + [f"{s} {c}" for s in SIDES for c in ("screen HP", "capital HP", "carrier HP", "sub HP",
                                                             "screening", "positioning")]
    body = [[str(r["hour"])] + [_fmt(r[f"{p}_{c}"], 2 if c in ("screen_efficiency", "positioning") else 1)
                                for p in "ab" for c in ("screen_hp", "capital_hp", "carrier_hp", "sub_hp",
                                                        "screen_efficiency", "positioning")]
            for i, r in enumerate(rows) if r["hour"] % TEXT_EVERY_HOURS == 0 or i == len(rows) - 1]
    return header, body


def write_csv(rep, path):
    """The hourly timeline as CSV."""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, TIMELINE_COLUMNS)
        writer.writeheader()
        writer.writerows(rep["timeline"]["value"])


def _head(rep):
    sz = rep["sizing"]["value"]
    size = "explicit ship counts" if sz["mode"] == "explicit" else f"equal IC (budget {sz['ic_budget']:g})"
    return (f"{rep['summary']['value']['hours']} h, {size}; "
            f"IC fielded {rep['sides']['mine']['ic_fielded']:g} vs {rep['sides']['enemy']['ic_fielded']:g} "
            f"(ratio {bg.cell(rep)}" + (f", budget x{rep['scale']}" if rep["scale"] > 1 else "") + ")")


def render_text(rep):
    L = [f"{rep['classification']} naval scenario {rep['name'] or ''} at {rep['date']} (not exactness evidence; "
         f"schema {rep['schema']})", f"  setup [APPROXIMATED]: {_head(rep)}"]
    L += [f"  {x}" for x in _fleet_lines(rep)]
    L += [f"  {x}" for x in _setting_lines(rep)]
    L += [f"  {name} [APPROXIMATED]: mine {a}, enemy {b}" for name, a, b in _outcome_rows(rep)]
    L.append(f"  IC exchange (enemy damage / mine) [APPROXIMATED]: {_fmt(rep['summary']['value']['ic_exchange'])}")
    L.append(f"  more HP at end [APPROXIMATED]: {rep['outcomes']['value']['more_hp_at_end']} ({OUTCOME_NOTE})")
    header, body = _timeline_table(rep)
    L += [f"  Timeline (every {TEXT_EVERY_HOURS} h):", "  " + " | ".join(header)] + ["  " + " | ".join(r) for r in body]
    L += [f"  [UNRESOLVED] {u['value']}" for u in rep["unresolved"]]
    return "\n".join(L)


def render_markdown(rep):
    L = [f"# {rep['name'] or 'Naval scenario'} ({rep['date']})", "",
         f"{rep['classification']}: not exactness evidence.", "", f"Setup: {_head(rep)}.", "", "## Fleets", ""]
    L += [f"- {x}" for x in _fleet_lines(rep)]
    L += ["", "## Settings", ""] + [f"- {x}" for x in _setting_lines(rep)]
    L += ["", "## Outcome", "", "| measure | mine | enemy |", "|---|---|---|"]
    L += ["| " + " | ".join(row) + " |" for row in _outcome_rows(rep)]
    L += ["", f"IC exchange (enemy damage / mine): {_fmt(rep['summary']['value']['ic_exchange'])}.",
          "", f"More HP at end: {rep['outcomes']['value']['more_hp_at_end']} ({OUTCOME_NOTE}).", "",
          f"## Timeline (every {TEXT_EVERY_HOURS} h)", ""]
    header, body = _timeline_table(rep)
    L += ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)] + ["| " + " | ".join(r) + " |" for r in body]
    L += ["", "## Not modelled", ""] + [f"- {u['value']}" for u in rep["unresolved"]]
    return "\n".join(L)


def example_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_scenario(arg):
    """Scenario object from a file path or a bundled example name."""
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise NavalLabError(f"scenario {arg!r} not found (file or example name; examples: {example_names()})")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NavalLabError(f"scenario {arg!r} is not valid JSON: {exc}") from exc


def main(argv=None):
    from tools.approx.designer_bridge import DesignerBridgeError
    from tools.approx.tech_at_date import TechAtDateError
    ap = argparse.ArgumentParser(description="Naval Combat Laboratory: run a scenario file in the certified Naval "
                                             "Combat Simulator (PLANNING_APPROXIMATION)")
    ap.add_argument("scenario", nargs="?", help="scenario JSON file or bundled example name")
    ap.add_argument("--format", choices=("json", "text", "markdown"), default="text")
    ap.add_argument("--list-examples", action="store_true")
    ap.add_argument("--csv", default=None, help="also write the hourly timeline (or batch rows) to this CSV file")
    ap.add_argument("--batch", default=None, help="batch JSON file or bundled batch name (see --list-batches)")
    ap.add_argument("--list-batches", action="store_true")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    from tools.approx import naval_lab_batch as nb
    try:
        if a.list_batches:
            print("\n".join(nb.batch_names()))
            return 0
        if a.batch:
            if a.scenario:
                raise NavalLabError("give a scenario or --batch, not both")
            return nb.run_cli(a.batch, a.format, a.csv, a.zip)
        if a.list_examples:
            print("\n".join(example_names()))
            return 0
        if not a.scenario:
            raise NavalLabError("give a scenario file or example name")
        scenario = validate_scenario(load_scenario(a.scenario))
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, scenario)
        if a.csv:
            try:
                write_csv(rep, a.csv)
            except OSError as exc:
                raise NavalLabError(f"cannot write --csv {a.csv}: {exc}") from exc
    except (nm.NavalMatchupError, DesignerBridgeError, TechAtDateError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "result": "UNRESOLVED",
                          "error": str(exc)}))
        return 2
    render = {"json": lambda r: json.dumps(r, indent=1, default=str), "text": render_text,
              "markdown": render_markdown}
    print(render[a.format](rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
