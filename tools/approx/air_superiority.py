"""Provisional air-superiority input for a side's CAS wing in the Land Combat Laboratory (L04b, project L04).

PLANNING_APPROXIMATION. How the game's air superiority changes what a CAS wing does to a land battle is
UNRESOLVED (CAPTURE_BACKLOG.json). This module only turns a friendly superiority share (typed, or read from an
``air_lab`` report) into two named PROVISIONAL alternatives, each applied to the certified CAS kernel's input or
output; no combat or CAS formula is written here. Share 1 is the plain L01f CAS result and share 0 the battle
without that CAS wing under every alternative.

``cas.air_superiority``: ``{"share": 0..1}`` or ``{"air_lab": <scenario file or bundled name>,
"side": "mine"|"enemy", "engagement": <index>}``, plus an optional ``alternatives`` list.
The share from an ``air_lab`` report is that side's surviving aircraft / both sides' surviving aircraft in one
engagement (a proxy: the engine's superiority value is not computed by any certified kernel).
"""
from __future__ import annotations

from pathlib import Path

ALTERNATIVES = {
    "planes_by_share": "PROVISIONAL: only planes x share fly the CAS mission (scaled before the kernel's "
                       "planes-per-width cap, rounded down), so a wing larger than the cap can lose nothing",
    "effect_by_share": "PROVISIONAL: the whole wing flies, then the kernel's CAS organisation damage, strength "
                       "damage and air-support bonus are multiplied by the share (after the width cap)",
}
KEYS = ("share", "air_lab", "side", "engagement", "alternatives")
SCALED_OUTPUTS = ("air_support_bonus", "pre_aa_str_damage_per_hour", "pre_aa_org_damage_per_hour",
                  "after_aa_str_damage_per_hour", "after_aa_org_damage_per_hour")
UNRESOLVED = ("the engine's actual air-superiority effect on land combat, including its defence and speed penalty "
              "on the outnumbered army (defines ENEMY_AIR_SUPERIORITY_*), is not modelled; the alternatives below "
              "only change the friendly CAS wing and none is claimed to be the game's rule")


class AirSuperiorityError(ValueError):
    pass


def check(block, where):
    if not isinstance(block, dict) or set(block) - set(KEYS):
        raise AirSuperiorityError(f"{where} must be an object with only {list(KEYS)}")
    if ("share" in block) == ("air_lab" in block):
        raise AirSuperiorityError(f"{where} needs exactly one of share (typed) or air_lab (scenario)")
    if "share" in block:
        v = block["share"]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1:
            raise AirSuperiorityError(f"{where}.share must be within [0, 1]")
        if "side" in block or "engagement" in block:
            raise AirSuperiorityError(f"{where}: side and engagement apply only to air_lab")
    else:
        if not isinstance(block["air_lab"], str):
            raise AirSuperiorityError(f"{where}.air_lab must name an air_lab scenario file or bundled example")
        if block.get("side", "mine") not in ("mine", "enemy"):
            raise AirSuperiorityError(f"{where}.side must be 'mine' or 'enemy'")
        e = block.get("engagement", 0)
        if not isinstance(e, int) or isinstance(e, bool) or e < 0:
            raise AirSuperiorityError(f"{where}.engagement must be a non-negative integer")
    names = block.get("alternatives", list(ALTERNATIVES))
    if not isinstance(names, list) or not names or any(n not in ALTERNATIVES for n in names):
        raise AirSuperiorityError(f"{where}.alternatives must be a non-empty list of {list(ALTERNATIVES)}")
    return block


def resolve(zf, block, tag, base_dir, where):
    """(share, provenance) for a checked block of the CAS side with country ``tag``."""
    if "share" in block:
        return float(block["share"]), {"source": "typed share"}
    from tools.approx import air_lab
    ref = block["air_lab"]
    local = Path(base_dir) / ref
    side = block.get("side", "mine")
    index = block.get("engagement")
    try:
        report = air_lab.build_report(zf, air_lab.load_scenario(str(local) if local.is_file() else ref),
                                      local.parent if local.is_file() else None)
    except air_lab.am.AirMatchupError as exc:
        raise AirSuperiorityError(f"{where}.air_lab: {exc}") from exc
    other = "enemy" if side == "mine" else "mine"
    if report["sides"][side]["tag"] != tag:
        raise AirSuperiorityError(f"{where}: air_lab side {side!r} is {report['sides'][side]['tag']}, but the CAS "
                                  f"wing belongs to {tag}")
    fights = report["engagements"]["value"]
    if index is None and len(fights) != 1:
        raise AirSuperiorityError(f"{where}: the air_lab report has {len(fights)} separate engagements; choose one "
                                  "with engagement (they are not one mixed battle and are not added up)")
    index = index or 0
    if index >= len(fights):
        raise AirSuperiorityError(f"{where}.engagement {index} is outside 0..{len(fights) - 1}")
    out = fights[index]["outcomes"]
    mine, theirs = float(out[side]["remaining"]), float(out[other]["remaining"])
    if mine + theirs <= 0:
        raise AirSuperiorityError(f"{where}: no aircraft survive on either side; the share is UNRESOLVED")
    return mine / (mine + theirs), {
        "source": "air_lab surviving aircraft share", "air_lab": ref, "side": side, "engagement": index,
        "engine": report["setup"]["value"]["engine"]["type"], "survivors": mine, "opposing_survivors": theirs}


def scale_result(result, share):
    """A copy of the certified kernel's CAS result with the effect outputs multiplied by ``share``."""
    return {**result, **{k: result[k] * share for k in SCALED_OUTPUTS}}
