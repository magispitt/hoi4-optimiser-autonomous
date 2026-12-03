"""Save continuation: existing military lines and stockpiles seed the production plan (PLANNING_APPROXIMATION, X056).

Takes a ``save_start`` (X028/X029, certified save parser imported unmodified) and maps its observed military
production lines and equipment stockpile to source equipment ids. The mapping is only the equipment type
token of the save's own equipment registry looked up in the verified compiled data: no country-specific or
hand-written mapping table. Anything that does not map is UNRESOLVED and kept out of the totals.

Used by ``production_plan --save`` and ``force_for_date --save``. Never writes to or feeds back into certified
v0.89, exact owners, evidence or audits; never exactness evidence.
"""
from __future__ import annotations

from tools.approx.tech_index import tagged

SIMPLIFICATIONS = [
    "Carried lines keep their observed active factories to the war date (no reassignment, switching or removal); "
    "queued factories and line priority are ignored.",
    "A carried line starts at the mean of its observed factory efficiencies over the active factories (one value "
    "per line) and then grows with production_plan's efficiency model; an observed efficiency above the model cap "
    "is kept and does not grow.",
    "Observed produced progress is read as IC already spent on the next unit and is added before whole units are "
    "counted; the observed line cost is the unit IC.",
    "The allocation shares apply only to military factories not on a carried or unmapped line.",
    "Line output uses production_plan's model speed and the modifiers of the save's ideas, laws and technologies, "
    "not the observed line speed.",
]


def _equipment_id(model, rows):
    """(source equipment id, None) or (None, reason)."""
    if not model or not model.get("archetype"):
        return None, "the equipment id is not in the save's equipment registry"
    token = model["archetype"]  # the registry assignment key, i.e. the equipment type token
    if token not in rows:
        return None, f"save equipment type {token!r} is not in the verified source equipment data"
    return token, None


def carry_lines(lines, rows):
    """(carried, unmapped) from the save's observed military lines."""
    carried, unmapped = [], []
    for ln in lines:
        n = ln["active_factories"]
        eid, why = _equipment_id(ln.get("model"), rows)
        if eid is not None and not rows[eid]["buildable"]:
            why = f"{eid} is not buildable in the source data (archetype or is_buildable = no)"
        eff = None
        if why is None and n > 0:
            used = ln["factory_efficiencies"][:n]
            if len(used) < n or min(used) <= 0:
                why = "observed factory efficiencies are missing or not positive for the active factories"
            else:
                eff = sum(used) / n / 100.0  # the save states percentages
        if why is None and not ln["cost"] > 0:
            why = "observed line cost is not positive"
        if why is not None:
            unmapped.append({"line_id": ln["line_id"], "equipment_id": ln["equipment_id"],
                             "active_factories": n, "reason": why})
            continue
        carried.append({"key": f"save_line:{ln['line_id']}", "line_id": ln["line_id"], "equipment": eid,
                        "factories": n, "efficiency": eff, "cost": ln["cost"],
                        "progress": ln["produced_progress"], "observed_speed": ln["speed"]})
    return carried, unmapped


def map_stockpile(stock, rows):
    """({source equipment id: amount}, unmapped rows) from the save's equipment stockpile."""
    out, unmapped = {}, []
    for r in stock:
        eid, why = _equipment_id(r.get("model"), rows)
        if why is None and not r["amount"] >= 0:
            why = "negative stockpile amount"
        if why is not None:
            unmapped.append({"equipment_id": r["equipment_id"], "amount": r["amount"], "reason": why})
            continue
        out[eid] = out.get(eid, 0.0) + r["amount"]
    return out, unmapped


def from_save_start(save_start, rows):
    """Everything production_plan needs from the save's lines and stockpile."""
    carried, unmapped = carry_lines(save_start["military_production_lines"]["value"], rows)
    stock, stock_unmapped = map_stockpile(save_start["equipment_stockpile"]["value"], rows)
    return {"carried": carried, "unmapped_lines": unmapped, "stockpile": stock,
            "unmapped_stockpile": stock_unmapped,
            "occupied_factories": sum(c["factories"] for c in carried) + sum(u["active_factories"] for u in unmapped)}


def section(save_start, mapped):
    """Report section ``save_continuation``."""
    S = "SOURCE_DERIVED"
    out = {
        "save": save_start["save"], "date": save_start["date_tagged"],
        "carried_lines": tagged([{k: v for k, v in c.items() if k != "key"} | {"line": c["key"]}
                                 for c in mapped["carried"]], S,
                                "observed in the save (efficiency = mean over active factories, a fraction)"),
        "stockpile": tagged(mapped["stockpile"], S, "observed equipment stockpile by source equipment id"),
        "occupied_factories": tagged(mapped["occupied_factories"], S,
                                     "observed active factories on all military lines, mapped or not"),
        "simplifications": tagged(SIMPLIFICATIONS, "APPROXIMATED"),
        "fallbacks": list(save_start["fallbacks"]),
        "unresolved": [tagged("naval and air-wing equipment, construction lines and queued production not "
                              "represented by the save summary", "UNRESOLVED")],
    }
    if mapped["unmapped_lines"]:
        out["unmapped_lines"] = tagged(mapped["unmapped_lines"], "UNRESOLVED",
                                       "save lines not mapped to source equipment; excluded from the totals")
    if mapped["unmapped_stockpile"]:
        out["unmapped_stockpile"] = tagged(mapped["unmapped_stockpile"], "UNRESOLVED",
                                           "stockpile not mapped to source equipment; not counted")
    return out


def text_lines(sec):
    L = [f"  save continuation: {sec['save']} at {sec['date']['value']}; {sec['occupied_factories']['value']} "
         "factories on observed lines [SOURCE_DERIVED]"]
    for c in sec["carried_lines"]["value"]:
        L.append(f"    {c['line']} {c['equipment']}: {c['factories']} factories, efficiency {c['efficiency']} "
                 f"[SOURCE_DERIVED]")
    L.append(f"    stockpile: {sec['stockpile']['value']} [SOURCE_DERIVED]")
    for k in ("unmapped_lines", "unmapped_stockpile"):
        if k in sec:
            L.append(f"    [UNRESOLVED] {sec[k]['note']}: {sec[k]['value']}")
    L += [f"    FALLBACK: {f['value']}" for f in sec["fallbacks"]]
    L += [f"    [UNRESOLVED] {u['value']}" for u in sec["unresolved"]]
    return L
