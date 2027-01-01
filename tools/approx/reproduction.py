"""S04a: laboratory reproduction scenarios for a force_for_date recommendation (PLANNING_APPROXIMATION).

OWNER_DIRECTIVE_2026-12-11 section 7: a user must be able to reproduce a recommendation's superiority in the
laboratory under the same assumptions. For every division template, aircraft design and ship design that
``force_for_date`` recommends this module writes ordinary ``land_lab`` / ``air_lab`` / ``naval_lab`` scenario files
(the laboratories' own versioned schemas, unchanged):

  * ``vs_alternative``  the recommendation fights the naive alternative (land: the bundled generic 9/1 infantry
                        template; air and ships: the laboratory's default single-stat pick for the same role and
                        tag) under the advisor's date, technologies and DLCs;
  * ``vs_reference``    the recommendation fights the expected enemy reference (the ``--enemy`` tag's technologies
                        and default pick; without an enemy tag the reference is the own pool, UNRESOLVED).

Nothing here computes a combat or economic formula: scenarios are data, and ``consistency`` only runs the
laboratories' own ``build_report`` and reads one of their reported numbers. Recommendations, rankings and
benchmark verdicts of ``force_for_date`` are not changed. Never exactness evidence; read-only on game files.
"""
from __future__ import annotations

import json
from pathlib import Path

from tools.approx.tech_index import tagged

SCHEMA = "reproduction_index/1"
LAND_SCHEMA, AIR_SCHEMA, NAVAL_SCHEMA = "land_lab_scenario/1", "air_lab_scenario/1", "naval_lab_scenario/1"
AIR_MISSION_VIEW = {"fighter": "air_superiority", "heavy": "air_superiority"}  # air_lab's only supported missions
NAIVE_LAND = {"name": "generic 9/1 infantry (naive alternative)", "line": {"infantry": 9, "artillery_brigade": 1},
              "support": ["engineer", "artillery"]}
DEFAULT_RUNS, DEFAULT_SEED, DEFAULT_QUANTITY = 20, 1, 6
LIMITATIONS = (
    "PLANNING_APPROXIMATION; no outcome reference in the real game; never exactness evidence.",
    "Each lab fights one design against one design: the advisor's combined production plan, doctrine, supply, air "
    "cover and movement are not part of a reproduction scenario.",
    "The naive alternative is a labelled default (land: generic 9/1 infantry; air and ships: the lab's default "
    "single-stat pick for the tag), not a historical start-date force (UNRESOLVED: no start-date design search is run).",
    "Without --enemy the reference enemy is the advisor's own pool (tag reused, UNRESOLVED).",
    "Air missions the certified air kernel does not simulate (cas, naval) and land tank designs inside templates "
    "are listed as not reproduced; no substitute is used.",
)


class ReproductionError(ValueError):
    pass


def _slug(text):
    return "".join(c if c.isalnum() else "_" for c in str(text)).strip("_").lower()[:60] or "x"


def _template_counts(template, name):
    from tools.approx.force_for_date import template_counts
    return template_counts(template, name)


def _land(rep, tag, war_date, enemy, dlcs, assume, runs, seed, quantity):
    out, skipped = [], []
    for role, block in sorted(rep.get("land", {}).get("division_templates", {}).items()):
        for i, t in enumerate(block.get("templates", []), 1):
            if not t.get("template"):
                skipped.append({"domain": "land", "item": f"{role}#{i}", "reason": "no template body in the report"})
                continue
            name = f"{role} #{i}"
            rec = _template_counts(t["template"], f"recommended {name}")
            if not rec["line"]:
                skipped.append({"domain": "land", "item": name, "reason": "template has no line battalions"})
                continue
            for kind, opp_tag, opp_tpl, label in (
                    ("vs_alternative", tag, dict(NAIVE_LAND), "naive alternative"),
                    ("vs_reference", enemy or tag,
                     {"name": "reference 9/1 infantry", "line": NAIVE_LAND["line"], "support": NAIVE_LAND["support"]},
                     "enemy reference" if enemy else "enemy reference (own pool, UNRESOLVED)")):
                sc = {"schema": LAND_SCHEMA, "name": f"{tag} {name} {kind.replace('_', ' ')}",
                      "description": (f"S04a reproduction of force_for_date {tag} {war_date}: recommended {role} template "
                                      f"{t.get('composition')} against the {label}; equal IC, plains, stochastic "
                                      f"{runs} runs seed {seed}. PLANNING_APPROXIMATION."),
                      "date": war_date,
                      "sides": {"mine": {"tag": tag, "assume_technologies": list(assume),
                                         "groups": [{"template": rec, "quantity": quantity}]},
                                "enemy": {"tag": opp_tag, "assume_technologies": list(assume),
                                          "groups": [{"template": opp_tpl, "quantity": quantity}]}},
                      "battle": {"terrain": "plains", "attacker": "mine", "max_hours": 720},
                      "sizing": {"mode": "equal_ic", "reference_side": "enemy"},
                      "engine": {"engine": "stochastic", "runs": runs, "seed": seed}}
                if dlcs is not None:
                    sc["dlc"] = list(dlcs)
                out.append({"domain": "land", "item": name, "kind": kind, "file": f"land/{_slug(role)}_{i}__{kind}.json",
                            "scenario": sc})
    return out, skipped


def _air(rep, tag, war_date, enemy, dlcs, assume):
    out, skipped = [], []
    for mission, block in sorted(rep.get("air", {}).items()):
        view = AIR_MISSION_VIEW.get(mission)
        if view is None:
            skipped.append({"domain": "air", "item": mission, "reason": f"air_lab has no {mission!r} mission view "
                            "(certified kernel covers air_superiority and interception only)"})
            continue
        for i, d in enumerate(block.get("designs", []), 1):
            dz = d.get("design") or {}
            if not dz.get("airframe_id") or "modules" not in dz:
                skipped.append({"domain": "air", "item": f"{mission}#{i}", "reason": "design body not in the report"})
                continue
            name = f"{mission} #{i}"
            rec = {"name": f"recommended {name}", "design": {"airframe_id": dz["airframe_id"], "modules": dz["modules"]}}
            for kind, opp_tag, label in (("vs_alternative", tag, "naive alternative (lab default pick)"),
                                         ("vs_reference", enemy or tag,
                                          "enemy reference" if enemy else "enemy reference (own pool, UNRESOLVED)")):
                sc = {"schema": AIR_SCHEMA, "name": f"{tag} {name} {kind.replace('_', ' ')}",
                      "description": (f"S04a reproduction of force_for_date {tag} {war_date}: recommended {mission} design "
                                      f"{d.get('design_id')} against the {label}; equal IC. PLANNING_APPROXIMATION."),
                      "date": war_date, "mission": view,
                      "sides": {"mine": {"tag": tag, "assume_technologies": list(assume), "wings": [rec]},
                                "enemy": {"tag": opp_tag, "assume_technologies": list(assume),
                                          "wings": [{"name": label, "design": {"rank": 1}}]}},
                      "sizing": {"mode": "equal_ic", "budget": 4000}}
                if dlcs is not None:
                    sc["dlc"] = list(dlcs)
                out.append({"domain": "air", "item": name, "kind": kind, "file": f"air/{_slug(mission)}_{i}__{kind}.json",
                            "scenario": sc})
    return out, skipped


def _naval(rep, tag, war_date, enemy, dlcs, assume):
    out, skipped = [], []
    for hull, block in sorted(rep.get("navy", {}).items()):
        for i, d in enumerate(block.get("designs", []), 1):
            dz = d.get("design") or {}
            hull_id = d.get("hull_id") or dz.get("hull_id")
            if not hull_id or "modules" not in dz:
                skipped.append({"domain": "naval", "item": f"{hull}#{i}", "reason": "design body not in the report"})
                continue
            name = f"{hull} #{i}"
            for kind, opp_tag, label in (("vs_alternative", tag, "naive alternative (lab default pick)"),
                                         ("vs_reference", enemy or tag,
                                          "enemy reference" if enemy else "enemy reference (own pool, UNRESOLVED)")):
                sc = {"schema": NAVAL_SCHEMA, "name": f"{tag} {name} {kind.replace('_', ' ')}", "date": war_date,
                      "sizing": {"mode": "equal_ic", "budget": 30000},
                      "sides": {"mine": {"tag": tag, "assume_technologies": list(assume),
                                         "fleet": [{"name": f"recommended {name}", "quantity": 1,
                                                    "design": {"hull_id": hull_id, "modules": dz["modules"]}}]},
                                "enemy": {"tag": opp_tag, "assume_technologies": list(assume),
                                          "fleet": [{"name": label, "quantity": 1, "design": {"hull": hull}}]}}}
                if dlcs is not None:
                    sc["dlc"] = list(dlcs)
                out.append({"domain": "naval", "item": name, "kind": kind,
                            "file": f"naval/{_slug(hull)}_{i}__{kind}.json", "scenario": sc})
    return out, skipped


def build(rep, tag, war_date, enemy=None, dlcs=None, assume=(), runs=DEFAULT_RUNS, seed=DEFAULT_SEED,
          quantity=DEFAULT_QUANTITY):
    """The reproduction set of one ``force_for_date`` report: {'entries', 'not_reproduced', 'limitations', ...}.

    Pure data; fails closed (ReproductionError) on a report without the land/air/navy sections."""
    for s in ("land", "air", "navy"):
        if s not in rep:
            raise ReproductionError(f"report has no {s!r} section (UNRESOLVED): nothing to reproduce")
    tag = tag.strip().upper()
    enemy = enemy.strip().upper() if enemy else None
    entries, skipped = [], []
    for fn, args in ((_land, (runs, seed, quantity)), (_air, ()), (_naval, ())):
        e, s = fn(rep, tag, war_date, enemy, dlcs, list(assume), *args)
        entries += e
        skipped += s
    return {"schema": SCHEMA, "classification": "PLANNING_APPROXIMATION", "exactness_evidence": False,
            "tag": tag, "war_date": war_date, "enemy": tagged(enemy, "APPROXIMATED", "user --enemy tag")
            if enemy else tagged(None, "UNRESOLVED", "no --enemy: reference enemy is the own pool"),
            "entries": entries, "not_reproduced": skipped, "limitations": list(LIMITATIONS)}


def write(repro, outdir):
    """Write each scenario under ``outdir/<domain>/`` and ``reproduction_index.json``; returns the index dict."""
    root = Path(outdir)
    index = {k: v for k, v in repro.items() if k != "entries"}
    index["files"] = []
    for e in repro["entries"]:
        p = root / e["file"]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(e["scenario"], indent=1) + "\n", encoding="utf-8")
        index["files"].append({"domain": e["domain"], "item": e["item"], "kind": e["kind"], "file": e["file"],
                               "run": f"python -m tools.approx.{e['domain']}_lab {e['file']}"})
    (root / "reproduction_index.json").write_text(json.dumps(index, indent=1, default=str) + "\n", encoding="utf-8")
    return index


def _score(domain, rep):
    """(number where larger favours 'mine', what it is): read from the laboratory's own report, not recomputed."""
    if domain == "land":
        sto = rep["outcomes"]["value"].get("stochastic")
        if sto:
            return sto["mine_victory_probability"] - sto["enemy_victory_probability"], \
                "land_lab P(mine wins) minus P(enemy wins)"
        return None, "land_lab has no stochastic outcomes"
    if domain == "air":
        fights = rep["engagements"]["value"]
        v = fights[0]["result"].get("ic_exchange_a") if fights else None
        v = v if v is not None else (fights[0]["result"].get("kill_loss_ratio_a") if fights else None)
        return (None if v is None else v - 1.0), "air_lab IC exchange of mine minus 1 (above 0 favours the recommendation)"
    s = rep["summary"]["value"]
    mine, theirs = s["my_ic_equivalent_damage_taken"], s["enemy_ic_equivalent_damage_taken"]
    return theirs - mine, "naval_lab enemy minus own IC-equivalent damage taken"


def consistency(zf, repro, base_dir=None):
    """Run each ``vs_alternative`` scenario in its laboratory and compare with the advisor's ordering.

    The advisor ranks every recommendation at or above its alternative; a recommendation whose laboratory score is
    not above zero (a loss, a tie, or a score the lab cannot give) is listed as DIFFERS, never hidden."""
    from tools.approx import air_lab, land_lab, naval_lab
    labs = {"land": land_lab, "air": air_lab, "naval": naval_lab}
    rows = []
    for e in repro["entries"]:
        if e["kind"] != "vs_alternative":
            continue
        lab = labs[e["domain"]]
        try:
            rep = lab.build_report(zf, e["scenario"]) if e["domain"] != "air" else lab.build_report(zf, e["scenario"], None)
            score, what = _score(e["domain"], rep)
        except Exception as exc:  # the lab fails closed with its own message; it is reported, not swallowed
            rows.append({"domain": e["domain"], "item": e["item"], "lab_score": None, "status": "LAB_ERROR",
                         "detail": f"{type(exc).__name__}: {exc}"})
            continue
        status = "UNRESOLVED" if score is None else ("AGREES" if score > 0 else "DIFFERS")
        rows.append({"domain": e["domain"], "item": e["item"], "lab_score": score, "status": status, "detail": what})
    return {"note": "advisor ordering: every recommendation is ranked at or above its naive alternative; DIFFERS means "
                    "the laboratory does not show a superiority under the scenario's assumptions (PLANNING_APPROXIMATION)",
            "rows": rows, "differs": [r["item"] for r in rows if r["status"] != "AGREES"]}


def render_markdown(repro, cons=None):
    L = ["## Laboratory reproduction scenarios (S04a)", "",
         f"{len(repro['entries'])} scenario files for {repro['tag']} at {repro['war_date']} "
         f"(PLANNING_APPROXIMATION, enemy: {repro['enemy']['value']} [{repro['enemy']['status']}]).", ""]
    for e in repro["entries"]:
        L.append(f"- `{e['file']}`: `python -m tools.approx.{e['domain']}_lab {e['file']}`")
    for s in repro["not_reproduced"]:
        L.append(f"- not reproduced, {s['domain']} {s['item']}: {s['reason']}")
    if cons is not None:
        L += ["", "### Scorer consistency (advisor vs laboratory)", "", "| domain | item | status | lab score |", "|---|---|---|---|"]
        L += [f"| {r['domain']} | {r['item']} | {r['status']} | "
              f"{'n/a' if r['lab_score'] is None else round(r['lab_score'], 3)} |" for r in cons["rows"]]
        L += ["", "Recommendations whose laboratory ordering differs from the advisor's: "
              + (", ".join(cons["differs"]) if cons["differs"] else "none"), "", cons["note"]]
    L += ["", "Limitations: " + " ".join(repro["limitations"])]
    return "\n".join(L) + "\n"
