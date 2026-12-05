"""User-defined weighted objective and constraints file (X043, PLANNING_APPROXIMATION).

A planning score chosen by the user, never a combat prediction and never exactness evidence.

Schema ``approx-objective/1`` (JSON object):

  {
    "domain_weights": {"land": 1, "air": 0.5},      # production_plan vs-enemy (X068): >= 0, default 1 each
    "schema": "approx-objective/1",                 # optional; if present it must match
    "weights": {"soft_attack/ic": 1.0, "defense": 0.25},   # stat -> finite weight; "/ic" divides by the IC stat
    "equipment_weights": {"infantry_equipment_1": 2},      # production_plan: value per unit (as --weights)
    "constraints": {                                       # all optional
      "max_factory_share": 0.6,    # production_plan: no military line may take more than this share (0..1]
      "max_dockyard_share": 0.5,   # production_plan: no naval line may take more than this share (0..1]
      "min_divisions": 12,         # recorded and reported only (see force_for_date); not a filter
      "max_width": 40              # division designs: combat width upper bound (positive number)
    },
    "tie_breaks": ["defense", "-equipment_ic"]             # applied in order after the score; "-" = lower is better
  }

Unknown keys, non-finite or boolean numbers, empty ``weights`` and unknown constraint names fail closed.
"""
import json
import math

SCHEMA = "approx-objective/1"
CLASSIFICATION = "PLANNING_APPROXIMATION"
CONSTRAINTS = ("max_factory_share", "max_dockyard_share", "min_divisions", "max_width")
TOP_KEYS = {"schema", "weights", "equipment_weights", "constraints", "tie_breaks", "domain_weights"}
DOMAINS = ("land", "air", "naval")


class ObjectiveError(ValueError):
    """Fail-closed error."""


def _num(name, v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ObjectiveError(f"{name} must be a finite number, got {v!r}")
    return float(v)


class Objective:
    def __init__(self, weights, equipment_weights=None, constraints=None, tie_breaks=None, source=None,
                 domain_weights=None):
        self.domain_weights = dict(domain_weights or {})
        self.weights = dict(weights)
        self.equipment_weights = dict(equipment_weights or {})
        self.constraints = dict(constraints or {})
        self.tie_breaks = list(tie_breaks or [])
        self.source = source

    # ---- scoring -------------------------------------------------------------------------------------------
    @staticmethod
    def _stat(stats, key, ic_stat):
        per_ic = key.endswith("/ic")
        name = key[:-3] if per_ic else key
        if name not in stats or stats[name] is None:
            return None
        if per_ic:
            ic = stats.get(ic_stat)
            return None if not ic else stats[name] / ic
        return stats[name]

    def score(self, stats, ic_stat="equipment_ic"):
        """Weighted sum, or None (UNRESOLVED) when any weighted stat is missing; never a silent zero."""
        total = 0.0
        for key in sorted(self.weights):
            v = self._stat(stats, key, ic_stat)
            if v is None:
                return None
            total += self.weights[key] * v
        return total

    def tie_key(self, stats, ic_stat="equipment_ic"):
        out = []
        for t in self.tie_breaks:
            lower = t.startswith("-")
            v = self._stat(stats, t[1:] if lower else t, ic_stat)
            if v is None:
                out.append((1, 0.0))  # missing sorts last
            else:
                out.append((0, v if lower else -v))
        return tuple(out)

    def describe(self):
        return {"weights": self.weights, "equipment_weights": self.equipment_weights,
                "constraints": self.constraints, "tie_breaks": self.tie_breaks, "schema": SCHEMA,
                "note": "user-defined planning score; not a combat prediction"}

    # ---- production_plan constraints -------------------------------------------------------------------------
    def share_cap(self, pool):
        key = "max_dockyard_share" if pool == "naval" else "max_factory_share"
        return self.constraints.get(key)


def parse(data, source=None):
    if not isinstance(data, dict):
        raise ObjectiveError("objective file must be a JSON object")
    extra = sorted(set(data) - TOP_KEYS)
    if extra:
        raise ObjectiveError(f"unknown key(s) {extra}; allowed {sorted(TOP_KEYS)}")
    if data.get("schema", SCHEMA) != SCHEMA:
        raise ObjectiveError(f"schema must be {SCHEMA!r}")
    weights = data.get("weights", {})
    if not isinstance(weights, dict):
        raise ObjectiveError("weights must be an object {stat: weight}")
    eq = data.get("equipment_weights", {})
    if not isinstance(eq, dict):
        raise ObjectiveError("equipment_weights must be an object {equipment_id: value}")
    dw = data.get("domain_weights", {})
    if not isinstance(dw, dict) or set(dw) - set(DOMAINS):
        raise ObjectiveError(f"domain_weights must be an object over {list(DOMAINS)}")
    dw = {k: _num(f"domain_weights[{k}]", v) for k, v in dw.items()}
    if any(v < 0 for v in dw.values()):
        raise ObjectiveError("domain_weights must be >= 0")
    if not weights and not eq and not dw:
        raise ObjectiveError("give at least one of weights / equipment_weights / domain_weights")
    w = {}
    for k, v in weights.items():
        if not isinstance(k, str) or not k or k in ("/ic",):
            raise ObjectiveError(f"bad stat name {k!r}")
        w[k] = _num(f"weights[{k}]", v)
    ew = {k: _num(f"equipment_weights[{k}]", v) for k, v in eq.items()}
    cons = data.get("constraints", {})
    if not isinstance(cons, dict):
        raise ObjectiveError("constraints must be an object")
    bad = sorted(set(cons) - set(CONSTRAINTS))
    if bad:
        raise ObjectiveError(f"unknown constraint(s) {bad}; allowed {list(CONSTRAINTS)}")
    c = {}
    for k, v in cons.items():
        x = _num(f"constraints.{k}", v)
        if k.endswith("_share") and not 0 < x <= 1:
            raise ObjectiveError(f"constraints.{k} must be in (0, 1]")
        if k == "max_width" and x <= 0:
            raise ObjectiveError("constraints.max_width must be > 0")
        if k == "min_divisions" and (x < 0 or x != int(x)):
            raise ObjectiveError("constraints.min_divisions must be a non-negative integer")
        c[k] = int(x) if k == "min_divisions" else x
    tb = data.get("tie_breaks", [])
    if not isinstance(tb, list) or not all(isinstance(t, str) and t.lstrip("-") for t in tb):
        raise ObjectiveError("tie_breaks must be a list of stat names (optional '-' prefix)")
    return Objective(w, ew, c, tb, source, dw)


def load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError as exc:
        raise ObjectiveError(f"cannot read objective file {path!r}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ObjectiveError(f"objective file {path!r} is not valid JSON: {exc}") from exc
    return parse(data, source=str(path))
