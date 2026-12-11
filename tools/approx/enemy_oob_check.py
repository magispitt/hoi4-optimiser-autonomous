"""Enemy force trust check against the enemy's start order of battle (R014, PLANNING_APPROXIMATION).

``enemy_force`` assumes the enemy fields its own top-ranked templates. This check compares those assumed
templates at the 1936.1.1 start with the division templates the enemy really fields in ``history/units`` (the
start order of battle read by ``start_oob``, X065).

Per enemy:
  * a template is identified by its composition: line battalions by type and count (regiment columns and rows are
    not compared) plus the sorted support-company types;
  * ``matched``: an estimated composition equal to a composition the order of battle fields (at least one division);
  * ``estimate_only``: estimated compositions the enemy does not field, each with the per-battalion-type differences
    against the nearest fielded composition (smallest total line-count difference, ties by template name);
  * ``oob_only``: fielded compositions no estimate covers, with their division counts;
  * ``fielded_divisions_matched``: the share of the enemy's fielded divisions that use a matched composition.

Status (APPROXIMATED rule, a named summary and not a game mechanic):
  PASS            every estimated template is fielded by the enemy at the start (``oob_only`` is reported, not failing);
  CONTRADICTED    at least one estimated template is not fielded by the enemy at the start;
  NOT_COMPARABLE  the date is not the start date (a later-date estimate has no source reference), the enemy's land
                  order of battle is UNRESOLVED (an unevaluated condition or unreadable file), or it fields nothing.

The order of battle is read under a declared DLC set (default ``none``; DLC branches change e.g. Hungary's
divisions) and the check says so. Read-only on the pinned game files; never writes to or feeds back into certified
v0.89, frozen designers/simulators, exact owners, evidence or audits; never exactness evidence; nothing here is
specific to a country.

CLI:  python -m tools.approx.enemy_oob_check [--pair TAG:ENEMY ...] [--date 1936.1.1] [--dlc NAME ... | none | all]
          [--top N] [--pool N] [--division-limit N] [--format text|json]
"""
from __future__ import annotations

import argparse
import json
import sys

from tools.approx.clausewitz import open_pinned

SCHEMA = "enemy_oob_check/1"
CLASSIFICATION = "PLANNING_APPROXIMATION"
START_DATE = "1936.1.1"
PAIRS = (("ROM", "HUN"), ("GER", "FRA"), ("ENG", "GER"))  # the acceptance (milestone_a) enemy pairs
PASS, CONTRADICTED, NOT_COMPARABLE = "PASS", "CONTRADICTED", "NOT_COMPARABLE"
STATUS_NOTE = ("APPROXIMATED rule: PASS when every estimated template is fielded at the start; CONTRADICTED when any "
               "is not; NOT_COMPARABLE when there is no source reference (later date, UNRESOLVED or empty land OOB)")
LIMITS = [
    "Compositions are compared as line battalion counts and support company types; regiment layout, equipment "
    "variants, unit experience and equipment levels are not compared.",
    "The order of battle is read under the declared DLC set only; other sets can change the fielded templates.",
    "The start order of battle is the 1936.1.1 reference; units added later (focuses, events, production) are not "
    "followed, so a later-date estimate is NOT_COMPARABLE.",
]


class EnemyOobCheckError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def composition(line, support):
    """Canonical composition: (sorted ((battalion, count), ...), sorted support types)."""
    return (tuple(sorted((k, int(v)) for k, v in dict(line).items() if int(v) > 0)), tuple(sorted(support)))


def estimate_composition(template):
    """Composition of a land_force_design template dict (regiments -> battalions, support_companies)."""
    line = {}
    for reg in template.get("regiments", []):
        for b in reg["battalions"]:
            name = b["unit"]["battalion"]
            line[name] = line.get(name, 0) + 1
    support = [s["unit"]["battalion"] for s in template.get("support_companies", [])]
    return composition(line, support)


def line_difference(a, b):
    """{battalion: estimate count - fielded count} for every battalion type that differs."""
    da, db = dict(a[0]), dict(b[0])
    return {k: da.get(k, 0) - db.get(k, 0) for k in sorted(set(da) | set(db)) if da.get(k, 0) != db.get(k, 0)}


def _label(comp):
    return {"line": dict(comp[0]), "support": list(comp[1])}


def compare(estimates, fielded):
    """``estimates``: [(template_id, composition)]; ``fielded``: [(name, composition, divisions)] with divisions >= 1.
    Returns the comparison section (no status; see ``status_of``)."""
    by_comp = {}
    for name, comp, n in fielded:
        by_comp.setdefault(comp, []).append((name, n))
    matched, estimate_only = [], []
    for tid, comp in sorted(estimates, key=lambda e: e[0]):
        if comp in by_comp:
            matched.append({"template_id": tid, "composition": _label(comp),
                            "fielded_as": [{"name": nm, "divisions": n} for nm, n in sorted(by_comp[comp])]})
            continue
        nearest = None
        for name, fcomp, n in sorted(fielded, key=lambda f: f[0]):
            diff = line_difference(comp, fcomp)
            size = sum(abs(v) for v in diff.values()) + (0 if comp[1] == fcomp[1] else 1)
            if nearest is None or size < nearest[0]:
                nearest = (size, name, fcomp, diff)
        row = {"template_id": tid, "composition": _label(comp)}
        if nearest is not None:
            row["nearest_fielded"] = {"name": nearest[1], "composition": _label(nearest[2]),
                                      "line_difference_estimate_minus_fielded": nearest[3],
                                      "support_equal": comp[1] == nearest[2][1]}
        estimate_only.append(row)
    est_comps = {c for _, c in estimates}
    oob_only = [{"name": nm, "composition": _label(c), "divisions": n}
                for nm, c, n in sorted(fielded, key=lambda f: f[0]) if c not in est_comps]
    total = sum(n for _, _, n in fielded)
    in_matched = sum(n for _, c, n in fielded if c in est_comps)
    return {"matched": matched, "estimate_only": estimate_only, "oob_only": oob_only,
            "fielded_divisions": total, "fielded_divisions_matched": in_matched,
            "fielded_divisions_matched_share": (in_matched / total) if total else None}


def status_of(date, land_divisions_status, fielded, comparison):
    """(status, reason). NOT_COMPARABLE before any content comparison; else PASS / CONTRADICTED."""
    if date != START_DATE:
        return NOT_COMPARABLE, f"the estimate at {date} has no source reference (the order of battle is the {START_DATE} start)"
    if land_divisions_status != "SOURCE_DERIVED":
        return NOT_COMPARABLE, ("the enemy's land order of battle is UNRESOLVED (an unevaluated condition or unreadable "
                                "file could change its land units)")
    if not fielded:
        return NOT_COMPARABLE, "the enemy fields no division template at the start"
    if comparison["estimate_only"]:
        return CONTRADICTED, (f"{len(comparison['estimate_only'])} of "
                              f"{len(comparison['estimate_only']) + len(comparison['matched'])} estimated templates "
                              "are not fielded by the enemy at the start")
    return PASS, "every estimated template is fielded by the enemy at the start"


def fielded_templates(oob):
    """[(name, composition, divisions)] for the templates in use (>= 1 division) in a start_oob report."""
    out = []
    for name, t in oob["land"]["templates"].items():
        n = t["divisions"]["value"]
        if n:
            out.append((name, composition(t["line"], t["support"]), n))
    return out


def check_pair(zf, tag, enemy, date=START_DATE, dlcs=None, top=None, pool=None, division_limit=None,
               estimate=None, oob=None):
    """One pair. ``estimate`` (an ``enemy_force`` report) and ``oob`` (a ``start_oob`` report) may be passed in."""
    from tools.approx import enemy_force as ef
    from tools.approx import start_oob as so
    dlcs = list(dlcs) if dlcs else ["none"]
    if oob is None:
        try:
            oob = so.build_report(zf, enemy, dlcs, evaluate_templates=False)
        except so.StartOobError as exc:
            raise EnemyOobCheckError(f"{enemy}: {exc}") from exc
    if estimate is None:
        bounds = {k: v for k, v in (("top", top), ("pool", pool), ("division_limit", division_limit)) if v is not None}
        try:
            # This check is about the single-stat estimate: the M009 default at the start date is the order of battle
            # itself, so comparing it here would prove nothing.
            estimate = ef.build_report(zf, tag, enemy, date, enemy_model="top-ranked", **bounds)
        except ef.EnemyForceError as exc:
            raise EnemyOobCheckError(f"{tag} vs {enemy}: {exc}") from exc
    ests = [(t["template_id"], estimate_composition(t["template"]))
            for t in estimate["enemy_estimate"]["templates"]["value"]]
    fielded = fielded_templates(oob)
    comparison = compare(ests, fielded)
    status, reason = status_of(date, oob["land"]["divisions"]["status"], fielded, comparison)
    return {"tag": tag, "enemy": enemy, "date": date, "declared_dlcs": oob["declared_dlcs"],
            "status": status, "reason": reason, "comparison": comparison,
            "oob_unresolved_land": [u["value"].get("reason") if isinstance(u["value"], dict) else str(u["value"])
                                    for u in oob["unresolved"]
                                    if isinstance(u["value"], dict) and "land" in u["value"].get("kinds", [])]}


def build_report(zf, pairs=PAIRS, date=START_DATE, dlcs=None, top=None, pool=None, division_limit=None):
    rows = [check_pair(zf, t, e, date, dlcs, top, pool, division_limit) for t, e in pairs]
    statuses = [r["status"] for r in rows]
    if CONTRADICTED in statuses:
        overall = CONTRADICTED
    elif PASS in statuses:
        overall = PASS if NOT_COMPARABLE not in statuses else "PASS_PARTIAL"
    else:
        overall = NOT_COMPARABLE
    return {"schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "date": date,
            "status_rule": STATUS_NOTE, "overall": overall, "pairs": rows,
            "enemy_force_status": "EXPERIMENTAL" if overall != PASS else "EXPERIMENTAL (no contradiction found; "
            "TRUSTED needs a decision on the remaining limits)",
            "limitations": LIMITS}


def render_text(rep):
    L = [f"{rep['classification']} enemy force vs start order of battle at {rep['date']} (not exactness evidence)",
         f"overall: {rep['overall']}; enemy_force stays {rep['enemy_force_status']}", f"rule: {rep['status_rule']}"]
    for r in rep["pairs"]:
        c = r["comparison"]
        L.append(f"{r['tag']} vs {r['enemy']} (OOB DLC set {r['declared_dlcs'] or 'none'}): {r['status']} - {r['reason']}")
        L += [f"  matched {m['template_id']} = {m['fielded_as']}" for m in c["matched"]]
        for e in c["estimate_only"]:
            n = e.get("nearest_fielded")
            L.append(f"  estimate-only {e['template_id']} line {e['composition']['line']} support "
                     f"{e['composition']['support']}" + (f"; nearest fielded {n['name']}: line difference "
                                                         f"{n['line_difference_estimate_minus_fielded']}" if n else ""))
        L += [f"  OOB-only {o['name']} x{o['divisions']} line {o['composition']['line']} support "
              f"{o['composition']['support']}" for o in c["oob_only"]]
        L.append(f"  fielded divisions in matched compositions: {c['fielded_divisions_matched']} of "
                 f"{c['fielded_divisions']}")
        L += [f"  UNRESOLVED land OOB: {u}" for u in r["oob_unresolved_land"]]
    L += [f"limitation: {x}" for x in rep["limitations"]]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Enemy force vs start order of battle (PLANNING_APPROXIMATION)")
    ap.add_argument("--pair", action="append", default=None, metavar="TAG:ENEMY",
                    help="repeatable; default the acceptance pairs ROM:HUN GER:FRA ENG:GER")
    ap.add_argument("--date", default=START_DATE)
    ap.add_argument("--dlc", nargs="*", default=None, help="DLC set for the order of battle (default none)")
    ap.add_argument("--top", type=int, default=None)
    ap.add_argument("--pool", type=int, default=None)
    ap.add_argument("--division-limit", type=int, default=None)
    ap.add_argument("--format", choices=("text", "json"), default="text")
    a = ap.parse_args(argv)
    try:
        pairs = PAIRS
        if a.pair:
            pairs = []
            for p in a.pair:
                t, sep, e = p.partition(":")
                if not sep or not t or not e:
                    raise EnemyOobCheckError(f"--pair {p!r} must be TAG:ENEMY")
                pairs.append((t.strip().upper(), e.strip().upper()))
        with open_pinned() as zf:
            rep = build_report(zf, tuple(pairs), a.date, a.dlc, a.top, a.pool, a.division_limit)
    except EnemyOobCheckError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(rep, indent=2, sort_keys=True) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
