

from __future__ import annotations

"""Fixed-IC cross-domain force-package allocation and robust Pareto search.

This module owns *allocation/search arithmetic only*.  Designers remain the
source of truth for unit/equipment IC and stats; Air/Land/Naval oracles own
combat.  Callers evaluate each materialized package in declared scenarios and
return metric rows.  This layer aggregates worst-case metrics and Pareto-prunes
without a weighted military-power score.
"""

from dataclasses import asdict, dataclass
from itertools import combinations
from math import floor, isfinite
from typing import Any, Callable, Iterable, Mapping, Sequence

FIXED_BUDGET_VERSION = "0.1.0"
FIXED_BUDGET_STATUS = "FIXED_PROCUREMENT_IC_ROBUST_CROSS_DOMAIN_PARETO"
FIXED_BUDGET_BOUNDARY = "PROCUREMENT_BUDGET_ONLY_NOT_DATED_MACRO_PRODUCTION"

class FixedBudgetError(ValueError):
    pass


def _finite_nonnegative(v: Any, name: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise FixedBudgetError(f"{name} must be numeric")
    x=float(v)
    if not isfinite(x) or x < 0:
        raise FixedBudgetError(f"{name} must be finite and nonnegative")
    return x

@dataclass(frozen=True, slots=True)
class ProcurementComponent:
    component_id: str
    unit_ic: float
    unit_manpower: float = 0.0
    unit_supply: float = 0.0
    unit_fuel: float = 0.0
    metadata: Mapping[str, Any] | None = None

    def __post_init__(self):
        if not isinstance(self.component_id,str) or not self.component_id.strip():
            raise FixedBudgetError("component_id must be nonblank")
        if _finite_nonnegative(self.unit_ic,"unit_ic") <= 0:
            raise FixedBudgetError("unit_ic must be positive")
        _finite_nonnegative(self.unit_manpower,"unit_manpower")
        _finite_nonnegative(self.unit_supply,"unit_supply")
        _finite_nonnegative(self.unit_fuel,"unit_fuel")

@dataclass(frozen=True, slots=True)
class ProcurementAllocation:
    allocation_id: str
    budget_ic: float
    share_units: tuple[tuple[str,int], ...]
    share_quanta: int
    quantities: tuple[tuple[str,int], ...]
    allocated_ic: tuple[tuple[str,float], ...]
    spent_ic: float
    unspent_ic: float
    manpower: float
    supply: float
    fuel: float

    def to_dict(self)->dict[str,Any]:
        d=asdict(self)
        for k in ("share_units","quantities","allocated_ic"):
            d[k]=dict(d[k])
        return d

@dataclass(frozen=True, slots=True)
class RobustMetric:
    metric_id: str
    direction: str
    source_key: str | None = None
    precision: int | None = None

    def __post_init__(self):
        if self.direction not in {"maximize","minimize"}:
            raise FixedBudgetError("metric direction must be maximize or minimize")

@dataclass(frozen=True, slots=True)
class FixedBudgetSearchResult:
    status: str
    model_version: str
    budget_ic: float
    share_quanta: int
    allocation_count: int
    evaluated_count: int
    metrics: tuple[dict[str,Any], ...]
    rows: tuple[dict[str,Any], ...]
    pareto_frontier: tuple[dict[str,Any], ...]

    def to_dict(self)->dict[str,Any]:
        return asdict(self)


def _compositions(total:int,n:int)->Iterable[tuple[int,...]]:
    """All weak n-part compositions of total, deterministic lexicographic order."""
    if n <= 0 or total < 0:
        return
    # Stars-and-bars via separator positions.  Reverse each result so the first
    # component receives the high share first; sorting by allocation_id later
    # keeps the public surface deterministic regardless.
    for bars in combinations(range(total+n-1), n-1):
        pts=(-1,)+bars+(total+n-1,)
        yield tuple(pts[i+1]-pts[i]-1 for i in range(n))


def generate_allocations(*,budget_ic:float,components:Sequence[ProcurementComponent],share_quanta:int=4)->tuple[ProcurementAllocation,...]:
    budget=_finite_nonnegative(budget_ic,"budget_ic")
    if budget <= 0: raise FixedBudgetError("budget_ic must be positive")
    if isinstance(share_quanta,bool) or not isinstance(share_quanta,int) or share_quanta <= 0:
        raise FixedBudgetError("share_quanta must be a positive integer")
    comps=tuple(components)
    if not comps: raise FixedBudgetError("at least one component is required")
    ids=[c.component_id for c in comps]
    if len(set(ids)) != len(ids): raise FixedBudgetError("duplicate component_id")
    rows=[]
    for shares in _compositions(share_quanta,len(comps)):
        quantities=[]; alloc_ic=[]; spent=mp=supply=fuel=0.0
        for c,s in zip(comps,shares):
            target=budget*(s/share_quanta)
            qty=int(floor((target+1e-12)/c.unit_ic)) if s > 0 else 0
            cost=qty*c.unit_ic
            quantities.append((c.component_id,qty)); alloc_ic.append((c.component_id,target))
            spent+=cost; mp+=qty*c.unit_manpower; supply+=qty*c.unit_supply; fuel+=qty*c.unit_fuel
        sid="|".join(f"{c.component_id}:{s}" for c,s in zip(comps,shares))
        aid="alloc-"+sid
        rows.append(ProcurementAllocation(aid,budget,tuple(zip(ids,shares)),share_quanta,tuple(quantities),tuple(alloc_ic),spent,max(0.0,budget-spent),mp,supply,fuel))
    return tuple(sorted(rows,key=lambda x:x.allocation_id))


def aggregate_robust_metrics(variant_rows:Sequence[Mapping[str,Any]],metrics:Sequence[RobustMetric])->dict[str,float]:
    if not variant_rows: raise FixedBudgetError("variant_rows must not be empty")
    out={}
    for m in metrics:
        key=m.source_key or m.metric_id
        vals=[]
        for i,row in enumerate(variant_rows):
            if key not in row: raise FixedBudgetError(f"variant row {i} lacks metric {key!r}")
            v=row[key]
            if isinstance(v,bool): v=float(v)
            if not isinstance(v,(int,float)) or not isfinite(float(v)):
                raise FixedBudgetError(f"metric {key!r} must be finite numeric")
            vals.append(float(v))
        # Robust/worst-case aggregation: maximize metrics keep the minimum;
        # minimize metrics keep the maximum.
        val=min(vals) if m.direction=="maximize" else max(vals)
        if m.precision is not None: val=round(val,m.precision)
        out[m.metric_id]=val
    return out


def dominates(a:Mapping[str,Any],b:Mapping[str,Any],metrics:Sequence[RobustMetric])->bool:
    no_worse=True; strict=False
    for m in metrics:
        av=float(a[m.metric_id]); bv=float(b[m.metric_id])
        if m.direction=="maximize":
            if av < bv-1e-12: no_worse=False; break
            if av > bv+1e-12: strict=True
        else:
            if av > bv+1e-12: no_worse=False; break
            if av < bv-1e-12: strict=True
    return no_worse and strict


def robust_pareto(rows:Sequence[Mapping[str,Any]],metrics:Sequence[RobustMetric])->tuple[dict[str,Any],...]:
    out=[]
    for i,row in enumerate(rows):
        if not any(i!=j and dominates(other,row,metrics) for j,other in enumerate(rows)):
            out.append(dict(row))
    return tuple(sorted(out,key=lambda x:str(x.get("allocation_id",x.get("package_id","")))))


class FixedBudgetForcePackageSearchEngine:
    def __init__(self,components:Sequence[ProcurementComponent],metrics:Sequence[RobustMetric]):
        self.components=tuple(components); self.metrics=tuple(metrics)
        if not self.components or not self.metrics: raise FixedBudgetError("components and metrics are required")

    def run(self,*,budget_ic:float,share_quanta:int,scenario_ids:Sequence[str],evaluator:Callable[[ProcurementAllocation,str],Mapping[str,Any]])->FixedBudgetSearchResult:
        sids=tuple(str(x) for x in scenario_ids)
        if not sids or len(set(sids)) != len(sids): raise FixedBudgetError("scenario_ids must be unique and nonempty")
        allocations=generate_allocations(budget_ic=budget_ic,components=self.components,share_quanta=share_quanta)
        rows=[]
        for alloc in allocations:
            variants=[]
            for sid in sids:
                raw=dict(evaluator(alloc,sid)); raw["scenario_id"]=sid; variants.append(raw)
            robust=aggregate_robust_metrics(variants,self.metrics)
            row={"allocation_id":alloc.allocation_id,"allocation":alloc.to_dict(),"robust_metrics":dict(robust),"variants":variants,**robust}
            rows.append(row)
        frontier=robust_pareto(rows,self.metrics)
        return FixedBudgetSearchResult(FIXED_BUDGET_STATUS,FIXED_BUDGET_VERSION,float(budget_ic),int(share_quanta),len(allocations),len(rows),tuple(asdict(x) for x in self.metrics),tuple(rows),frontier)

