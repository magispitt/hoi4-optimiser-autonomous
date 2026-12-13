"""L01f: the CAS x2.5 check and directive scenario 7 (CAS against divisional anti-air). PLANNING_APPROXIMATION.

Reproduces a community worked example and the certified air CAS kernel on the same inputs, names the factor
between them with its source, and runs the committed scenario with and without a divisional anti-air company
under no CAS and each hit model. Writes ``cas_check_result.md``.

CLI:  python -m tools.approx.cas_check [--write | --check]
"""
from __future__ import annotations

import argparse
import copy
import re
import sys
from pathlib import Path

from tools.approx import land_cas
from tools.approx import land_lab as ll
from tools.approx.clausewitz import open_pinned

REPORT = Path(__file__).resolve().parent / "cas_check_result.md"
SCENARIO = "cas_vs_divisional_aa_1940"
SOURCE_URL = ("https://stratemgames.space/en/hearts-of-iron-iv/clusters/everything-about-air/complete-air-guide/"
              "air-basics/how-does-close-air-support-work")
RETRIEVED = "2026-12-13"
# as relayed by the page: 100 CAS, ground attack 16, full efficiency; 2 day sorties and 1 night sortie at 0.1
PAGE = {"str_per_day": 17.64, "org_per_day": 35.28, "str_per_day_aa25": 12.13, "planes_lost_per_day_aa25": 1.31}
DEFINE = "CHANCE_TO_AVOID_HIT_AT_NO_DEF"


def defines_line(zf):
    for n, line in enumerate(zf.read("common/defines/00_defines.lua").decode("utf-8", "replace").split("\n"), 1):
        m = re.match(rf"\s*{DEFINE}\s*=\s*(\d+)", line)
        if m:
            return int(m.group(1)), n
    raise ValueError(f"{DEFINE} not found in the pinned defines")


def worked_example(hit_model, air_attack=0.0):
    sim, _ = land_cas.kernel()
    block = land_cas.check_block({"planes": 100, "ground_attack": 16, "night_fraction": 1 / 3,
                                  "hit_model": hit_model}, "cas")
    wing = sim.AircraftStats(design_id="w", name="w", role="cas", ic_cost=1.0, air_attack=1.0, air_defence=1.0,
                             agility=1.0, max_speed=1.0, range_km=1.0, reliability=1.0, air_superiority=1.0,
                             fuel_use=0.0, air_ground_attack=16.0)
    r = land_cas.mission(wing, block, 40, air_attack)  # width 40: cap 120, all 100 planes participate
    sorties = 24 / r["sortie_interval_hours"]
    return {"str_per_day": r["after_aa_str_damage_per_hour"] * 24,
            "org_per_day": r["after_aa_org_damage_per_hour"] * 24,
            "planes_lost_per_day": r["provisional_expected_cas_losses_per_sortie"] * sorties,
            "aa_reduction": r["target_aa_damage_reduction"]}


def scenario_rows(zf):
    base, where = ll.load_scenario(SCENARIO)
    cache, rows = ll.Cache(), []
    for aa in (True, False):
        for cas in (None, "certified_kernel", "no_hit_factor"):
            sc = copy.deepcopy(base)
            if not aa:
                tpl = sc["sides"]["enemy"]["groups"][0]["template"]
                tpl["support"] = [s for s in tpl["support"] if s != "anti_air"]
                tpl["name"] = "infantry_9_no_aa"
            if cas is None:
                del sc["sides"]["mine"]["cas"]
            else:
                sc["sides"]["mine"]["cas"]["hit_model"] = cas
            rep = ll.build_report(zf, sc, where, cache=cache)
            r = rep["results"]["value"]["expected"]
            loss = rep["losses"]["value"]["expected"]
            info = rep.get("cas", {}).get("value", {}).get("mine")
            rows.append({"aa": aa, "cas": cas or "none", "outcome": r["outcome"], "hours": r["hours"],
                         "mine_manpower": loss["mine"]["manpower"], "enemy_manpower": loss["enemy"]["manpower"],
                         "mine_ic": loss["mine"]["replacement_ic"], "enemy_ic": loss["enemy"]["replacement_ic"],
                         "enemy_force_ic": rep["sizing"]["value"]["totals"]["enemy"]["equipment_ic"],
                         "air_attack": info["target_divisional_air_attack"] if info else None,
                         "reduction": info["kernel_result"]["target_aa_damage_reduction"] if info else None})
    return rows


def markdown(avoid, line, examples, rows):
    certified, plain, plain_aa = examples
    ratio = plain["str_per_day"] / certified["str_per_day"]
    L = ["# CAS x2.5 check and directive scenario 7", "",
         "PLANNING_APPROXIMATION: not exactness evidence. Regenerate: `python -m tools.approx.cas_check --write`.", "",
         "## The x2.5 factor", "",
         f"Source page: {SOURCE_URL} (retrieved {RETRIEVED}; no game version stated).", "",
         "100 CAS, ground attack 16, full efficiency, two day sorties and one night sortie:", "",
         "| Damage per day | Page | Certified kernel | Kernel without the hit chance |", "|---|---|---|---|",
         f"| Strength, no anti-air | {PAGE['str_per_day']} | {certified['str_per_day']:.2f} | {plain['str_per_day']:.2f} |",
         f"| Organisation, no anti-air | {PAGE['org_per_day']} | {certified['org_per_day']:.2f} | {plain['org_per_day']:.2f} |",
         f"| Strength, 25 air attack | {PAGE['str_per_day_aa25']} | - | {plain_aa['str_per_day']:.2f} |",
         f"| Planes lost to divisions, 25 air attack | {PAGE['planes_lost_per_day_aa25']} | "
         f"{plain_aa['planes_lost_per_day']:.2f} | {plain_aa['planes_lost_per_day']:.2f} |", "",
         f"Factor: {ratio:.2f}. It is the kernel's 0.40 hit chance, which equals 1 - {DEFINE} ({avoid}%) from "
         f"`common/defines/00_defines.lua` line {line}. That define is in the land-combat section. The kernel "
         "applies it to air-to-ground attacks by analogy (SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING); the game "
         "files do not say whether the engine does.", "",
         "Verdict: **unresolved, speculative**. Neither reading is proven. The certified kernel is unchanged and "
         "stays the default; `no_hit_factor` is offered for sensitivity. The open question is in "
         "`CAPTURE_BACKLOG.json`.", "",
         "## Scenario 7: CAS against divisional anti-air", "",
         f"`land_scenarios/{SCENARIO}.json`: 5 GER 9/1 (with 200 CAS where on) attack 4 FRA 9-infantry divisions "
         "on plains; expected-value engine; the anti-air company is added or removed from the French template.", "",
         "| FRA anti-air | CAS | Outcome | Hours | FRA manpower lost | FRA replacement IC | GER manpower lost | "
         "GER replacement IC | Air attack / CAS damage removed |", "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        aa = "-" if r["reduction"] is None else f"{r['air_attack']:.1f} / {r['reduction']:.0%}"
        L.append(f"| {'yes' if r['aa'] else 'no'} | {r['cas']} | {r['outcome']} | {r['hours']} | "
                 f"{r['enemy_manpower']:.0f} | {r['enemy_ic']:.0f} | {r['mine_manpower']:.0f} | {r['mine_ic']:.0f} | {aa} |")
    cost = rows[0]["enemy_force_ic"] - rows[3]["enemy_force_ic"]
    L += ["", f"The anti-air company costs the French force {cost:.0f} more equipment IC (four divisions). Its "
          "other stats also differ between the two templates, so compare the no-CAS rows to see that part.", "",
          "Limits: CAS is constant for the whole battle; no air superiority, interception, aircraft depletion or "
          "weather; air-attack averaging over divisions is this laboratory's choice; one terrain, date and force "
          "size. CAS aircraft losses are the kernel's provisional diagnostic only.", ""]
    return "\n".join(L)


def build():
    with open_pinned() as zf:
        avoid, line = defines_line(zf)
        rows = scenario_rows(zf)
    examples = (worked_example("certified_kernel"), worked_example("no_hit_factor"),
                worked_example("no_hit_factor", 25))
    return markdown(avoid, line, examples, rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true")
    group.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    text = build()
    if args.write:
        REPORT.write_text(text, encoding="utf-8")
    elif args.check:
        if not REPORT.is_file() or REPORT.read_text(encoding="utf-8") != text:
            print("CAS_CHECK_REPORT_STALE", file=sys.stderr)
            return 1
        print("CAS_CHECK_OK")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
