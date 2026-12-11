"""Enemy land estimate models for ``enemy_force`` (PLANNING_APPROXIMATION, M009). Library only, no command line.

  * ``start-oob``: the division templates the enemy fields in its start order of battle (``start_oob``, X065), most
    fielded first, with the enemy's own start technologies. Only for the start date.
  * ``combat-ranked``: ``land_force_design`` for the enemy at the date with its division templates ranked by simulated
    combat against the generic reference set (R001), not by a single stat. APPROXIMATED: never the enemy's actual order
    of battle.
  * ``auto`` (``enemy_force`` default): ``start-oob`` at the start date, ``combat-ranked`` at later dates. When the
    start order of battle is UNRESOLVED or none of its templates can be simulated, ``auto`` uses ``combat-ranked``
    and prints why; an explicit ``start-oob`` fails closed.

Read-only on the pinned game files; never exactness evidence; nothing is specific to a country.
"""
from __future__ import annotations

from tools.approx.country_start import parse_date

MODELS = ("auto", "start-oob", "combat-ranked")
START_OOB_NOTE = ("APPROXIMATED battle use of SOURCE_DERIVED compositions: the line battalions and support companies "
                  "the enemy fields in history/units at the start date, most fielded first; layout, equipment, "
                  "experience and equipment levels are not those of the order of battle")
COMBAT_NOTE = ("APPROXIMATED: the enemy is assumed to research the same target set (and the same asserted "
               "technologies) and to field templates ranked by simulated combat against the generic reference set; "
               "never the enemy's actual order of battle; AI behaviour UNRESOLVED")


class EnemyEstimateError(ValueError):
    """Fail-closed error."""


def resolve(model, date, start):
    """The model actually tried for ``model`` at ``date``."""
    if model not in MODELS:
        raise EnemyEstimateError(f"enemy model must be one of {MODELS}")
    at_start = parse_date(date) == parse_date(start)
    if model == "auto":
        return "start-oob" if at_start else "combat-ranked"
    if model == "start-oob" and not at_start:
        raise EnemyEstimateError(f"start-oob describes the start date {start} only, not {date}; use combat-ranked")
    return model


def start_oob_candidates(zf, tag, start, dlcs, techs, top, land, sim, adapter):
    """(accepted candidates, rejected rows) from the start order of battle."""
    from tools.approx import ai_enemy, start_oob
    from tools.approx.enemy_force import accepted_candidates
    try:
        rep = start_oob.build_report(zf, tag, None if dlcs is None else list(dlcs), start, evaluate_templates=False)
    except start_oob.StartOobError as exc:
        raise EnemyEstimateError(f"{tag} start order of battle: {exc}") from exc
    total = rep["land"]["divisions"]
    if total["status"] == "UNRESOLVED":
        raise EnemyEstimateError(f"{tag} start land order of battle is UNRESOLVED (declare the DLC set)")
    fielded = sorted(((n, t) for n, t in rep["land"]["templates"].items() if t["divisions"]["value"]),
                     key=lambda x: (-x[1]["divisions"]["value"], x[0]))
    built, rejected = [], []
    for name, t in fielded:
        tid = f"oob-{tag}-{name}"
        support = {}
        for s in t["support"]:
            support[s] = support.get(s, 0) + 1
        template, reason = ai_enemy.build_template(
            {"template_id": tid, "line": dict(t["line"]), "support": support, "regimental_support": {}}, techs, land)
        row = {"template_id": tid, "role": "start-oob"}
        if reason is not None:
            rejected.append({**row, "reason": reason})
        else:
            built.append({**row, "template": template, "divisions": t["divisions"]["value"], "source": t["source"]})
    kept, refused = accepted_candidates(built, top, techs, () if dlcs is None else tuple(dlcs), land, sim, adapter,
                                        tag)
    if not kept:
        raise EnemyEstimateError(f"{tag}: no fielded start template can be simulated "
                                 f"({len(rejected) + len(refused)} rejected)")
    return kept, rejected + refused


_REPORTS = {}  # one combat ranking per (archive, enemy, request) in a process: several stages ask for the same one


def combat_ranked_report(zf, tag, date, p, targets, assume, start, land, start_dlcs):
    """The enemy's ``land_force_design`` report with combat-ranked templates; callers only read it."""
    key = (zf.filename, tag, date, repr(sorted(p.items())), tuple(targets), tuple(assume), start,
           None if start_dlcs is None else tuple(start_dlcs))
    if zf.filename is None or key not in _REPORTS:
        _REPORTS[key] = _combat_ranked(zf, tag, date, p, targets, assume, start, land, start_dlcs)
    return _REPORTS[key]


def _combat_ranked(zf, tag, date, p, targets, assume, start, land, start_dlcs):
    from tools.approx import land_force_design as lfd
    declared = {} if start_dlcs is None else {"start_dlcs": list(start_dlcs), "dlcs": tuple(start_dlcs)}
    try:
        return lfd.build_report(zf, tag, date, width=p["width"], tank_roles=p["tank_roles"],
                                division_roles=p["division_roles"], division_objective="combat",
                                tank_objective="soft_attack", top=p["pool"], tank_limit=p["tank_limit"],
                                division_limit=p["division_limit"], max_support=p["max_support"],
                                targets=targets, assume=assume, start=start, land=land, **declared)
    except lfd.LandForceDesignError as exc:
        raise EnemyEstimateError(str(exc)) from exc
