

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping, Sequence

from .dated_production import DatedProductionProgram, macro_resource_diagnostics
from .model import CampaignModelError, parse_date
from .production_planner import materialize_candidate_production, combine_materializations

CROSS_DOMAIN_VERSION = "0.2.0"
CROSS_DOMAIN_STATUS = "DATED_CROSS_DOMAIN_CONTINUATION_MATERIALIZATION"
CROSS_DOMAIN_BOUNDARY = "DECLARED_COMPONENT_UNIVERSE_WITH_SPECIALIST_DOMAIN_OWNERSHIP"

class CrossDomainError(CampaignModelError):
    pass

@dataclass(frozen=True, slots=True)
class CrossDomainComponentSpec:
    component_id: str
    domain: str
    profile: Mapping[str, Any]
    factories: int
    unlock_equipment_id: str | None = None
    start_date: str | None = None

    def __post_init__(self):
        if not self.component_id or self.domain not in {"land","fighter","cas","naval"}:
            raise CrossDomainError("component_id and supported domain are required")
        if isinstance(self.factories,bool) or not isinstance(self.factories,int) or self.factories <= 0:
            raise CrossDomainError("component factories must be a positive integer")
        if not isinstance(self.profile, Mapping):
            raise CrossDomainError("component profile must be a mapping")
        ft=str(self.profile.get("factory_type") or ("mil" if self.domain!="naval" else "dockyard"))
        expected="dockyard" if self.domain=="naval" else "mil"
        if ft != expected:
            raise CrossDomainError(f"domain {self.domain!r} requires factory_type={expected!r}")

@dataclass(frozen=True, slots=True)
class CrossDomainBuildResult:
    program: DatedProductionProgram
    component_starts: tuple[tuple[str,str], ...]
    mil_factories: int
    dockyard_factories: int

    def to_dict(self):
        return {"status":CROSS_DOMAIN_STATUS,"version":CROSS_DOMAIN_VERSION,"program":self.program.to_dict(),
                "component_starts":dict(self.component_starts),"mil_factories":self.mil_factories,
                "dockyard_factories":self.dockyard_factories,"boundary":CROSS_DOMAIN_BOUNDARY}

def build_cross_domain_program(*, program_id:str, start_date:str, end_date:str,
                               components:Sequence[CrossDomainComponentSpec], unlock_dates:Mapping[str,str],
                               line_namespace:str|None=None,
                               training_orders:Sequence[Mapping[str,Any]]=(), macro_payload_base:Mapping[str,Any]|None=None,
                               initial_stockpile:Mapping[str,float]|None=None, metadata:Mapping[str,Any]|None=None) -> CrossDomainBuildResult:
    start=parse_date(start_date); end=parse_date(end_date)
    if end < start: raise CrossDomainError("end_date precedes start_date")
    comps=tuple(components)
    if not comps or len({x.component_id for x in comps}) != len(comps):
        raise CrossDomainError("components must be nonempty with unique IDs")
    mats=[]; starts=[]; mil=dock=0
    for c in comps:
        if c.start_date is not None:
            actual=parse_date(c.start_date)
        elif c.unlock_equipment_id is not None:
            if c.unlock_equipment_id not in unlock_dates:
                raise CrossDomainError(f"component {c.component_id!r} requires missing unlock {c.unlock_equipment_id!r}")
            actual=parse_date(unlock_dates[c.unlock_equipment_id])
        else:
            actual=start
        if not start <= actual <= end:
            raise CrossDomainError(f"component {c.component_id!r} starts outside programme window")
        mats.append(materialize_candidate_production(c.profile,factory_budget=c.factories,start_date=actual.isoformat(),line_prefix=f"{line_namespace or program_id}-{c.component_id}"))
        starts.append((c.component_id,actual.isoformat()))
        if c.domain=='naval': dock += c.factories
        else: mil += c.factories
    lines=combine_materializations(*mats)
    payload=dict(macro_payload_base or {})
    payload.update({"start_date":start.isoformat(),"end_date":end.isoformat(),"production_lines":list(lines)})
    payload.setdefault("consumer_goods_ratio",0.35); payload.setdefault("construction",[]); payload.setdefault("stockpiles",{})
    payload.setdefault("oil_for_fuel",0.0); payload.setdefault("fuel_consumption_per_day",0.0); payload.setdefault("trade_imports",[])
    tracked=tuple(sorted({str(x['equipment_id']) for x in lines}))
    dp=DatedProductionProgram(program_id,payload,tuple(dict(x) for x in training_orders),tuple(sorted((str(k),str(v)) for k,v in unlock_dates.items())),tracked,
                              tuple(sorted((str(k),float(v)) for k,v in dict(initial_stockpile or {}).items())),metadata=dict(metadata or {}))
    return CrossDomainBuildResult(dp,tuple(starts),mil,dock)

def cross_domain_inventory(force_result:Mapping[str,Any], macro_result:Mapping[str,Any], *,
                           equipment_domains:Mapping[str,str], training_order_domains:Mapping[str,str]|None=None) -> dict[str,Any]:
    allowed={"land","fighter","cas","naval"}
    final=dict(force_result.get("final_stockpile",{}) or {})
    out={d:0.0 for d in allowed}
    detail={d:{} for d in allowed}
    for eid,domain in equipment_domains.items():
        if domain not in allowed: raise CrossDomainError(f"unknown equipment domain {domain!r}")
        q=float(final.get(eid,0.0) or 0.0); out[domain]+=q; detail[domain][eid]=q
    deployed={d:0 for d in allowed}
    order_domains=dict(training_order_domains or {})
    for row in force_result.get("deployment_log",()) or ():
        oid=str(row.get("order_id","")); d=order_domains.get(oid)
        if d is not None:
            if d not in allowed: raise CrossDomainError(f"unknown training domain {d!r}")
            deployed[d]+=1
    return {"equipment_quantity":out,"equipment_detail":detail,"deployed":deployed,**macro_resource_diagnostics(macro_result)}

