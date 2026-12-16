"""Close air support and divisional anti-air for the Land Combat Laboratory (L01f, project L04).

PLANNING_APPROXIMATION. A side's ``cas`` block is turned into the certified simulator's CAS inputs by the
certified Air Combat Simulator v2.7 CAS kernel (``air_cas.simulate_cas_mission``, imported unmodified from its
verified reconstruction) and copied onto the land battle by the campaign's ``cas_land`` bridge (also unmodified).
No CAS or land formula is written here. Divisional anti-air is the quantity-weighted mean ``air_attack`` of the
target side's certified designer templates.

The kernel's damage packet is SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING. ``hit_model`` selects between its
0.40 hit chance (``certified_kernel``) and no hit-chance factor (``no_hit_factor``, the reading of a community
worked example). The second only changes that one constant passed to the kernel; it is SPECULATIVE.
"""
from __future__ import annotations

import dataclasses
import importlib.util
import sys
from pathlib import Path

from tools.approx import air_superiority
from tools.approx.designer_bridge import load_simulator, reconstruct

ROOT = Path(__file__).resolve().parents[2]
CAS_LAND = ROOT / "workspace" / "campaign" / "src" / "hoi4_campaign_orchestrator" / "cas_land.py"
HIT_MODELS = {"certified_kernel": None, "no_hit_factor": 1.0}
DEFAULTS = {"mission_efficiency": 1.0, "night_fraction": 0.0, "hit_model": "certified_kernel"}
KEYS = ("planes", "ground_attack", "design", "air_superiority", *DEFAULTS)
DESIGN_KEYS = ("rank", "limit")
_CACHE = {}


class CasError(ValueError):
    pass


def _load(name, path):
    if name not in _CACHE:
        if name in sys.modules:
            raise CasError(f"{name} already imported from elsewhere")
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod  # dataclasses resolve annotations through sys.modules
        spec.loader.exec_module(mod)
        _CACHE[name] = mod
    return _CACHE[name]


def kernel():
    sim, _ = load_simulator("air_combat")  # registers air_combat_simulator, which air_cas imports
    root, _ = reconstruct("air_combat")
    return sim, _load("air_cas", Path(root) / "air_cas.py")


def bridge():
    return _load("hoi4_cas_land_bridge", CAS_LAND)


def check_block(block, where):
    """Structural check of a side's ``cas`` block; returns it with defaults filled in."""
    if not isinstance(block, dict):
        raise CasError(f"{where} must be a JSON object")
    unknown = sorted(set(block) - set(KEYS))
    if unknown:
        raise CasError(f"{where}: unsupported key(s) {unknown}; allowed: {list(KEYS)}")
    planes = block.get("planes")
    if not isinstance(planes, int) or isinstance(planes, bool) or planes < 1:
        raise CasError(f"{where}.planes must be an integer >= 1")
    if ("ground_attack" in block) == ("design" in block):
        raise CasError(f"{where} needs exactly one of ground_attack (typed) or design (generated)")
    if "air_superiority" in block:
        try:
            air_superiority.check(block["air_superiority"], f"{where}.air_superiority")
        except air_superiority.AirSuperiorityError as exc:
            raise CasError(str(exc)) from exc
    out = {**DEFAULTS, **block}
    for key in ("mission_efficiency", "night_fraction"):
        v = out[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1:
            raise CasError(f"{where}.{key} must be within [0, 1]")
    if out["hit_model"] not in HIT_MODELS:
        raise CasError(f"{where}.hit_model must be one of {sorted(HIT_MODELS)}")
    if "ground_attack" in out:
        v = out["ground_attack"]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v <= 100:
            raise CasError(f"{where}.ground_attack must be within (0, 100]")
    else:
        d = out["design"]
        if not isinstance(d, dict) or set(d) - set(DESIGN_KEYS) or \
                any(not isinstance(x, int) or isinstance(x, bool) or x < 1 for x in d.values()):
            raise CasError(f"{where}.design may only set positive integers {list(DESIGN_KEYS)}")
    return out


def wing(zf, block, tag, date, assumed, dlcs, start, where):
    """(AircraftStats, provenance) for a checked ``cas`` block."""
    sim, _ = kernel()
    if "ground_attack" in block:
        # the kernel reads only air_ground_attack; the other fields are placeholders that pass its validation
        ac = sim.AircraftStats(design_id="typed", name="typed wing", role="cas", ic_cost=1.0, air_attack=1.0,
                               air_defence=1.0, agility=1.0, max_speed=1.0, range_km=1.0, reliability=1.0,
                               air_superiority=1.0, fuel_use=0.0, air_ground_attack=float(block["ground_attack"]))
        return ac, {"source": "typed ground_attack", "ground_attack": ac.air_ground_attack}
    from tools.approx import air_designs as ad
    rank, limit = block["design"].get("rank", 1), block["design"].get("limit", ad.DEFAULT_LIMIT)
    # air_designs has its own DLC default when the scenario names no air DLC
    air_dlcs = tuple(dlcs) if "By Blood Alone" in dlcs else (*dlcs, *ad.DEFAULT_DLCS)
    try:
        rep = ad.build_report(zf, tag, date, "cas", "air_ground_attack", rank, limit, (), tuple(assumed), air_dlcs,
                              start)
    except ad.AirDesignsError as exc:
        raise CasError(f"{where}.design: {exc}") from exc
    rows = rep["designs"]
    if len(rows) < rank:
        raise CasError(f"{where}.design: no buildable CAS design of rank {rank} at {date}; assume the airframe, "
                       "engine and weapon technologies on this side or type ground_attack")
    row = rows[rank - 1]
    view = row["mission_stats"]["cas"]
    value = float(view["air_ground_attack"])
    ac = sim.AircraftStats(design_id=str(row["design_id"]), name=str(row["design_id"]), role="cas",
                           ic_cost=float(row["build_cost_ic"]), air_attack=1.0, air_defence=1.0,
                           agility=1.0, max_speed=1.0, range_km=1.0, reliability=1.0, air_superiority=1.0,
                           fuel_use=0.0, air_ground_attack=value)
    return ac, {"source": "certified air designer", "design_id": row["design_id"], "design": row["design"],
                "rank": rank, "limit": limit, "ground_attack": value, "build_cost_ic": row["build_cost_ic"],
                "search_bounded": "generation may stop at limit; the ranking covers the generated prefix only"}


def mission(aircraft, block, enemy_width, target_air_attack):
    """The certified kernel's CAS result as a dict."""
    _, cas = kernel()
    constants = cas.CONSTANTS
    hit = HIT_MODELS[block["hit_model"]]
    if hit is not None:
        constants = dataclasses.replace(constants, undefended_hit_chance=hit)
    result = cas.simulate_cas_mission(cas.CASMissionInput(
        aircraft=aircraft, planes=float(block["planes"]), enemy_combat_width=float(enemy_width),
        mission_efficiency=float(block["mission_efficiency"]), night_fraction=float(block["night_fraction"]),
        target_average_air_attack=float(target_air_attack)), constants=constants)
    return result.to_dict()


def apply(battle, result, side):
    bridge().apply_cas_result_to_land_battle(battle, result, cas_side=side)
