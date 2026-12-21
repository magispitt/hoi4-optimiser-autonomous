"""Land model validation: mechanic checks of land_lab against external claims C01, C02, T04 and A01-A07 (L01h).

PLANNING_APPROXIMATION; never exactness evidence and never calibration. Each check isolates one mechanic of the
certified Land Combat Simulator (through the committed land_lab scenario ``land_validation_files/t04_spaa_vs_infantry``)
or of the certified air CAS kernel (through ``land_cas.mission``, the call land_lab itself makes), and puts the
measured effect beside the value an external claim states (``evidence/external_claims/stratemgames.json``). The
constants each claim cites are read from the pinned game files. Nothing is changed to agree with a claim: a
disagreement is reported with both values.

Verdicts: AGREES (measured equals the claim), PARTIAL (equals it only in part of the claimed range), DISAGREES, and
NOT_ISOLATED (the kernel has no input that could test the claim; recorded, not approximated).

Piercing checks (C01, C02, T04) fight the same 4-v-4 battle on plains and compare the first fought hour's strength
and organisation damage to the armoured division, varying only the attacker's piercing; the target's hit chance is
unchanged by piercing, so the damage quotient is the kernel's retained-damage share. CLI:
python -m tools.approx.land_validation [--format json|text] [--zip PATH]
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import re
import sys
from pathlib import Path

from tools.approx import division_matchup as dm
from tools.approx import land_cas
from tools.approx import land_lab as ll
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import CLASSIFICATION

SCHEMA = "land_validation_report/1"
FILES = Path(__file__).resolve().parent / "land_validation_files"
SCENARIO = FILES / "t04_spaa_vs_infantry.json"
CLAIMS = Path(__file__).resolve().parents[2] / "evidence" / "external_claims" / "stratemgames.json"
DEFINES = "common/defines/00_defines.lua"
AGREES, PARTIAL, DISAGREES, NOT_ISOLATED = "AGREES", "PARTIAL", "DISAGREES", "NOT_ISOLATED"
TOLERANCE = 1e-9
AA_TOLERANCE = 0.01  # the page rounds its percentages to whole or half percentage points
# piercing / armour ratio probes: (ratio, damage share the claim states for that ratio)
C01_PROBES = ((1.5, 1.0), (1.0, 1.0), (0.99, 0.8), (0.75, 0.8), (0.74, 0.65), (0.5, 0.65), (0.49, 0.5), (0.1, 0.5))
AA_PROBES = ((15, 0.16), (25, 0.3125), (32, 0.42), (55.77, 0.75))
NAMES = ("LAND_COMBAT_STR_ARMOR_DEFLECTION_FACTOR", "LAND_COMBAT_ORG_ARMOR_DEFLECTION_FACTOR",
         "LAND_AIR_COMBAT_MAX_PLANES_PER_ENEMY_WIDTH", "CAS_NIGHT_ATTACK_FACTOR", "ENEMY_AIR_SUPERIORITY_DEFENSE",
         "ANTI_AIR_ATTACK_TO_DAMAGE_REDUCTION_FACTOR", "ANTI_AIR_MAXIMUM_DAMAGE_REDUCTION_FACTOR")


class ValidationError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def read_defines(zf):
    """The constants the claims cite, from the pinned defines (SOURCE_DERIVED)."""
    lines = [re.sub(r"--.*", "", ln) for ln in zf.read(DEFINES).decode("utf-8", "replace").split("\n")]
    out = {}
    for name in NAMES:
        for ln in lines:
            m = re.match(rf"\s*{name}\s*=\s*([-0-9.]+)", ln)
            if m:
                out[name] = float(m.group(1))
                break
        else:
            raise ValidationError(f"{name} not found in the pinned {DEFINES}")
    for name in ("PIERCING_THRESHOLDS", "PIERCING_THRESHOLD_DAMAGE_VALUES"):
        idx = next((i for i, ln in enumerate(lines) if re.match(rf"\s*{name}\s*=\s*\{{", ln)), None)
        if idx is None:
            raise ValidationError(f"{name} not found in the pinned {DEFINES}")
        body = "\n".join(lines[idx + 1:])
        out[name] = [float(x) for x in re.findall(r"[-0-9.]+", body[:body.index("}")])]
    return out


def claim_register():
    return {c["id"]: c for c in json.loads(CLAIMS.read_text(encoding="utf-8"))["claims"]}


def _stats(group):
    value = dict(group["division_stats"]["value"])
    value["unit_types"] = tuple(value["unit_types"])
    return value


def first_hour(sim, attacker, defender):
    """Strength and organisation damage the defender takes in the first fought hour (expected engine)."""
    battle = dm.build_battle(sim, attacker, 4, defender, 4, dm.terrain_name(sim, "plains"))
    result = sim.simulate_legacy_workbook_expected(battle, include_history=True)
    rec = result.history[0]
    return rec.hp_damage_to_defender, rec.org_damage_to_defender


def piercing_probes(sim, attacker, defender, probes):
    """For each (ratio, claimed share): the measured share of the first hour's damage against the same battle with
    piercing at least equal to the armour."""
    armor = defender.armor
    base_hp, base_org = first_hour(sim, dataclasses.replace(attacker, piercing=armor), defender)
    rows = []
    for ratio, claimed in probes:
        hp, org = first_hour(sim, dataclasses.replace(attacker, piercing=ratio * armor), defender)
        rows.append({"piercing_over_armor": ratio, "claimed_share": claimed, "measured_strength_share": hp / base_hp,
                     "measured_organisation_share": org / base_org,
                     "within": abs(hp / base_hp - claimed) <= TOLERANCE and abs(org / base_org - claimed) <= TOLERANCE})
    return rows, armor


def run_scenario(zf):
    report = ll.build_report(zf, json.loads(SCENARIO.read_text(encoding="utf-8")), SCENARIO.parent)
    groups = {s: report["sides"][s]["groups"][0] for s in ll.SIDES}
    sim, _, _ = dm._combat()
    stats = {s: sim.DivisionStats(**_stats(groups[s])) for s in ll.SIDES}
    return sim, stats["enemy"], stats["mine"], report


def _wing(sim, ground_attack=16.0):
    return sim.AircraftStats(design_id="w", name="w", role="cas", ic_cost=1.0, air_attack=1.0, air_defence=1.0,
                             agility=1.0, max_speed=1.0, range_km=1.0, reliability=1.0, air_superiority=1.0,
                             fuel_use=0.0, air_ground_attack=ground_attack)


def cas(planes, width, air_attack=0.0, night=0.0):
    sim, _ = land_cas.kernel()
    block = land_cas.check_block({"planes": planes, "ground_attack": 16, "night_fraction": night}, "cas")
    return land_cas.mission(_wing(sim), block, width, air_attack)


def check_pierce(zf, defines, reg):
    sim, attacker, defender, report = run_scenario(zf)
    rows, armor = piercing_probes(sim, attacker, defender, C01_PROBES)
    tiers = list(zip(defines["PIERCING_THRESHOLDS"], defines["PIERCING_THRESHOLD_DAMAGE_VALUES"]))
    c01 = {"claim_id": "C01", "register_classification": reg["C01"]["classification"],
           "claimed": "damage share 1.00 / 0.80 / 0.65 / 0.50 for piercing over armour >= 1.00 / 0.75 / 0.50 / below",
           "game_files": {"PIERCING_THRESHOLDS": defines["PIERCING_THRESHOLDS"],
                          "PIERCING_THRESHOLD_DAMAGE_VALUES": defines["PIERCING_THRESHOLD_DAMAGE_VALUES"]},
           "probes": rows, "verdict": AGREES if all(r["within"] for r in rows) else DISAGREES,
           "note": f"probe attacker: {report['sides']['enemy']['tag']} infantry; target armour {armor:g} "
                   f"(the division's averaged armour); tiers read: {tiers}"}
    below = [r for r in rows if r["piercing_over_armor"] < 1.0]
    halved = [r for r in below if abs(r["measured_strength_share"] - 0.5) <= TOLERANCE
              and abs(r["measured_organisation_share"] - 0.5) <= TOLERANCE]
    c02 = {"claim_id": "C02", "register_classification": reg["C02"]["classification"],
           "claimed": "an armoured division the enemy cannot pierce takes 50% less strength and organisation damage",
           "game_files": {k: defines[k] for k in NAMES[:2]},
           "probes": [{"piercing_over_armor": r["piercing_over_armor"], "claimed_share": 0.5,
                       "measured_strength_share": r["measured_strength_share"],
                       "measured_organisation_share": r["measured_organisation_share"],
                       "within": r in halved} for r in below],
           "verdict": AGREES if len(halved) == len(below) else PARTIAL if halved else DISAGREES,
           "note": "the kernel has one retained-damage function (the C01 tiers): 50% only below piercing/armour 0.50, "
                   "80% and 65% for a division that is pierced in part. Whether the two ARMOR_DEFLECTION defines "
                   "(0.5) are that same floor or a further factor is UNRESOLVED; the kernel applies no further factor"}
    t_ratio = attacker.piercing / defender.armor
    base_hp, base_org = first_hour(sim, dataclasses.replace(attacker, piercing=defender.armor), defender)
    hp, org = first_hour(sim, attacker, defender)
    t04 = {"claim_id": "T04", "register_classification": reg["T04"]["classification"],
           "claimed": "armoured SP anti-air infantry divisions halve damage from enemy infantry that cannot pierce them",
           "scenario": SCENARIO.name, "target_division_armor": defender.armor,
           "enemy_infantry_piercing": attacker.piercing, "piercing_over_armor": t_ratio,
           "piercing_needed_to_leave_the_floor": 0.5 * defender.armor,
           "measured_strength_share": hp / base_hp, "measured_organisation_share": org / base_org,
           "verdict": AGREES if t_ratio < 0.5 and abs(hp / base_hp - 0.5) <= TOLERANCE
           and abs(org / base_org - 0.5) <= TOLERANCE else PARTIAL if hp < base_hp else DISAGREES,
           "note": "one template (4 infantry + 1 generated medium SP anti-air + engineers, width 10, GER 1940, assumed "
                   "chassis technologies and DLC No Step Back) against FRA generic infantry; the halving rests on "
                   "this pairing's piercing/armour ratio, so a pairing with piercing above half the armour is not "
                   "halved. Other widths and enemy templates are not tested"}
    return [c01, c02, t04]


def check_cas(defines, reg):
    out = []
    cap = defines["LAND_AIR_COMBAT_MAX_PLANES_PER_ENEMY_WIDTH"]
    rows = []
    for planes, width in ((400, 20), (400, 40), (400, 60), (50, 40)):
        r = cas(planes, width)
        claimed = min(planes, cap * width)
        rows.append({"planes": planes, "enemy_width": width, "claimed_participating": claimed,
                     "measured_participating": r["participating_planes"],
                     "within": abs(r["participating_planes"] - claimed) <= TOLERANCE})
    out.append({"claim_id": "A01", "register_classification": reg["A01"]["classification"],
                "claimed": "at most 3 CAS/TAC per point of enemy combat width join a land battle",
                "game_files": {"LAND_AIR_COMBAT_MAX_PLANES_PER_ENEMY_WIDTH": cap}, "probes": rows,
                "verdict": AGREES if all(r["within"] for r in rows) else DISAGREES,
                "note": "land_lab passes the engaged enemy width (capped by the battle width) to this call"})
    out.append({"claim_id": "A02", "register_classification": reg["A02"]["classification"],
                "claimed": "the cap is multiplied by a terrain share (plains 100%, hills 95%, forest/mountain 90%, "
                          "jungle 75%, urban 50%)", "probes": [], "verdict": NOT_ISOLATED,
                "note": "the certified CAS kernel's input has no terrain (fields: enemy_combat_width, planes, "
                        "mission_efficiency, night_fraction, ground_support_factor, air_ground_attack_factor, "
                        "target_average_air_attack); the terrain shares are UNRESOLVED in land_lab, not approximated"})
    day, night = cas(100, 40), cas(100, 40, night=1.0)
    half = cas(100, 40, night=0.5)
    factor = defines["CAS_NIGHT_ATTACK_FACTOR"]
    rows = [{"night_fraction": nf, "claimed_share_of_day_damage": 1 - nf + nf * factor,
             "measured_strength_share": r["night_adjusted_str_damage_per_sortie"] / day["night_adjusted_str_damage_per_sortie"],
             "measured_organisation_share": r["night_adjusted_org_damage_per_sortie"] / day["night_adjusted_org_damage_per_sortie"]}
            for nf, r in ((0.0, day), (0.5, half), (1.0, night))]
    for r in rows:
        r["within"] = all(abs(r[k] - r["claimed_share_of_day_damage"]) <= TOLERANCE
                          for k in ("measured_strength_share", "measured_organisation_share"))
    out.append({"claim_id": "A05", "register_classification": reg["A05"]["classification"],
                "claimed": "CAS damage at night is multiplied by 0.1", "game_files": {"CAS_NIGHT_ATTACK_FACTOR": factor},
                "probes": rows, "verdict": AGREES if all(r["within"] for r in rows) else DISAGREES,
                "note": "the kernel mixes day and night linearly by night_fraction; land_lab's night_fraction is a "
                        "typed input (APPROXIMATED), not derived from the battle's hours"})
    rows = []
    for aa, claimed in AA_PROBES:
        measured = cas(100, 40, aa)["target_aa_damage_reduction"]
        rows.append({"divisional_air_attack": aa, "claimed_reduction": claimed, "measured_reduction": measured,
                     "within": abs(measured - claimed) <= AA_TOLERANCE})
    out.append({"claim_id": "A07", "register_classification": reg["A07"]["classification"],
                "claimed": "divisional AA reduces CAS damage: 15 -> 16%, 25 -> 31.25%, 32 -> 42%, capped at 75% from "
                          "about 55.77",
                "game_files": {k: defines[k] for k in NAMES[4:]}, "probes": rows,
                "tolerance": AA_TOLERANCE, "verdict": AGREES if all(r["within"] for r in rows) else DISAGREES,
                "note": "an external model: it agrees with the certified kernel's curve (L01f); the files give the "
                        "constants, not how the engine combines them, so agreement is with the kernel's reading"})
    return out


CITED = ({"claim_id": "A04", "verdict": NOT_ISOLATED,
          "note": "not re-derived: tools/approx/cas_check_result.md (L01f) shows the page's 17.64 strength per day is "
                  "2.5 times the certified kernel's 0.40 hit chance; whether the engine applies it to CAS is CAP-011"},
         {"claim_id": "A03", "verdict": NOT_ISOLATED, "note": "dice sizes and damage factors are inside the kernel; "
                                                             "not exercised by a separate check here"},
         {"claim_id": "A06", "verdict": NOT_ISOLATED,
          "note": "the 0.25 air support base is read by the kernel; its linearity in planes is the kernel's own "
                  "assumption and is not tested here"})


def build_report(zf):
    defines = read_defines(zf)
    reg = claim_register()
    checks = check_pierce(zf, defines, reg) + check_cas(defines, reg)
    for c in checks:
        c["claim"] = reg[c["claim_id"]]["claim"]
    cited = [{**c, "register_classification": reg[c["claim_id"]]["classification"], "claim": reg[c["claim_id"]]["claim"]}
             for c in CITED]
    verdicts = {c["claim_id"]: c["verdict"] for c in checks + cited}
    return {"schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
            "purpose": "model validation, not calibration: nothing in a simulator or define was changed to agree",
            "game_data_source": f"pinned {DEFINES} (read-only)", "checks": checks, "cited_not_rechecked": cited,
            "verdicts": dict(sorted(verdicts.items()))}


def render_text(rep):
    lines = [f"{rep['classification']} model validation of land_lab against external claims (not exactness evidence; "
             f"not calibration)"]
    for c in rep["checks"] + rep["cited_not_rechecked"]:
        lines.append(f"{c['claim_id']} [{c['register_classification']}] {c['verdict']}: {c['claim']}")
        for p in c.get("probes", []):
            lines.append("    " + ", ".join(f"{k} {v:.4g}" if isinstance(v, float) else f"{k} {v}"
                                            for k, v in p.items()))
        if "measured_strength_share" in c:
            lines.append(f"    armour {c['target_division_armor']:g}, piercing {c['enemy_infantry_piercing']:g}; "
                         f"strength share {c['measured_strength_share']:.4g}, organisation share "
                         f"{c['measured_organisation_share']:.4g}")
        lines.append(f"    note: {c['note']}")
    lines.append("VERDICTS: " + ", ".join(f"{k} {v}" for k, v in rep["verdicts"].items()))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compare land_lab with external claims C01, C02, T04 and A01-A07")
    ap.add_argument("--format", choices=("json", "text"), default="text")
    ap.add_argument("--zip", default=None)
    a = ap.parse_args(argv)
    try:
        with open_pinned(a.zip) as zf:
            rep = build_report(zf)
    except (ValidationError, ll.LandLabError, dm.MatchupError, land_cas.CasError, KeyError, OSError) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "result": "UNRESOLVED",
                          "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
