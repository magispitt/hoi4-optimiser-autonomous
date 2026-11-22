

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from hashlib import sha256
from itertools import product
from typing import Any, Mapping, Sequence

from .cross_domain import CrossDomainComponentSpec, build_cross_domain_program
from .model import CampaignModelError, canonical_json, parse_date

CAPITAL_ALLOCATION_VERSION = "0.2.0"
CAPITAL_ALLOCATION_STATUS = "STATE_AWARE_CONSTRUCTION_PLACEMENT_AND_SEGMENTED_REALLOCATION"
CAPITAL_ALLOCATION_BOUNDARY = (
    "SOURCE_BACKED_STATE_PLACEMENT_WITH_DECLARED_BUILDING_SEQUENCE_AND_MACRO_V0_5_CONTINUATION_STATE"
)


class CapitalAllocationError(CampaignModelError):
    pass


@dataclass(frozen=True, slots=True)
class ConstructionPlacementSpec:
    state_id: int
    building_id: str
    infrastructure_level: int
    state_category: str = ""
    coastal: bool = False
    free_shared_slots_before: int | None = None
    source_file: str | None = None

    def __post_init__(self):
        if isinstance(self.state_id, bool) or not isinstance(self.state_id, int) or self.state_id <= 0:
            raise CapitalAllocationError("construction placement state_id must be positive integer")
        if self.building_id not in {"industrial_complex", "arms_factory", "dockyard"}:
            raise CapitalAllocationError(f"unsupported placement building {self.building_id!r}")
        if isinstance(self.infrastructure_level, bool) or not isinstance(self.infrastructure_level, int) or not 0 <= self.infrastructure_level <= 5:
            raise CapitalAllocationError("placement infrastructure_level must be integer 0..5")
        if self.free_shared_slots_before is not None and int(self.free_shared_slots_before) < 1:
            raise CapitalAllocationError("placement must have at least one free shared slot before construction")


@dataclass(frozen=True, slots=True)
class ConstructionPathSpec:
    path_id: str
    building_sequence: tuple[str, ...]
    infrastructure_level: int = 0
    placements: tuple[ConstructionPlacementSpec, ...] = ()

    def __post_init__(self):
        if not isinstance(self.path_id, str) or not self.path_id.strip():
            raise CapitalAllocationError("construction path_id must be nonblank")
        if not self.building_sequence:
            raise CapitalAllocationError("construction path requires at least one building")
        allowed = {"industrial_complex", "arms_factory", "dockyard"}
        bad = sorted(set(map(str, self.building_sequence)) - allowed)
        if bad:
            raise CapitalAllocationError(f"unsupported capital building(s): {bad}")
        if isinstance(self.infrastructure_level, bool) or not isinstance(self.infrastructure_level, int) or not 0 <= self.infrastructure_level <= 5:
            raise CapitalAllocationError("infrastructure_level must be an integer 0..5")
        if self.placements:
            if len(self.placements) != len(self.building_sequence):
                raise CapitalAllocationError("placement count must equal building_sequence length")
            for i,(building,placement) in enumerate(zip(self.building_sequence,self.placements)):
                if str(building) != placement.building_id:
                    raise CapitalAllocationError(f"placement {i} building does not match building_sequence")

    @property
    def state_aware(self) -> bool:
        return bool(self.placements)

    def orders(self, start_date: str | date) -> tuple[dict[str, Any], ...]:
        d = parse_date(start_date).isoformat()
        out=[]
        for i,building in enumerate(self.building_sequence):
            placement=self.placements[i] if self.placements else None
            infra=placement.infrastructure_level if placement is not None else self.infrastructure_level
            row={
                "order_id": f"capital-{self.path_id}-{i+1:02d}-{building}",
                "building_id": str(building),
                "quantity": 1,
                "infrastructure_level": int(infra),
                "start_date": d,
            }
            if placement is not None:
                row["state_id"]=placement.state_id
                row["placement_status"]="SOURCE_BACKED_STATE_LEGALITY"
            out.append(row)
        return tuple(out)


@dataclass(frozen=True, slots=True)
class StateAwareConstructionGenerationResult:
    paths: tuple[ConstructionPathSpec, ...]
    site_count: int
    declared_sequence_count: int
    rejected_for_slots: int = 0
    rejected_for_coastal: int = 0
    rejected_for_state_max: int = 0
    completeness: str = "COMPLETE_DECLARED_SITE_ASSIGNMENT_PRODUCT"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": CAPITAL_ALLOCATION_STATUS,
            "version": CAPITAL_ALLOCATION_VERSION,
            "site_count": self.site_count,
            "declared_sequence_count": self.declared_sequence_count,
            "path_count": len(self.paths),
            "rejected_for_slots": self.rejected_for_slots,
            "rejected_for_coastal": self.rejected_for_coastal,
            "rejected_for_state_max": self.rejected_for_state_max,
            "completeness": self.completeness,
            "paths": [asdict(x) for x in self.paths],
            "boundary": CAPITAL_ALLOCATION_BOUNDARY,
        }


def generate_state_aware_construction_paths(
    *,
    sites: Sequence[Mapping[str, Any]],
    building_sequences: Sequence[Sequence[str]],
    candidate_state_ids: Sequence[int] | None = None,
    id_prefix: str = "placed",
    max_paths: int | None = None,
) -> StateAwareConstructionGenerationResult:
    """Enumerate every legal placement for each declared priority sequence.

    The source-backed site records are expected from
    ``SharedInfrastructureBridge.construction_site_catalog``.  Legality is
    evaluated sequentially: each shared-slot building consumes one remaining
    state slot, per-building ``state_max`` is enforced, and dockyards require a
    coastal state.  The generator does not invent dynamic slot grants or
    infrastructure upgrades.
    """
    raw_sites={int(x['state_id']):deepcopy(dict(x)) for x in sites}
    if not raw_sites:
        raise CapitalAllocationError("state-aware construction requires at least one site")
    allowed_ids=tuple(sorted(set(int(x) for x in (candidate_state_ids or tuple(raw_sites)))))
    missing=sorted(set(allowed_ids)-set(raw_sites))
    if missing:
        raise CapitalAllocationError(f"unknown candidate state IDs: {missing}")
    sequences=tuple(tuple(map(str,x)) for x in building_sequences)
    if not sequences or any(not x for x in sequences):
        raise CapitalAllocationError("building_sequences must contain nonempty sequences")
    allowed_buildings={"industrial_complex","arms_factory","dockyard"}
    for seq in sequences:
        bad=sorted(set(seq)-allowed_buildings)
        if bad: raise CapitalAllocationError(f"unsupported construction building(s): {bad}")
    # Guard the raw assignment product before legality pruning.
    raw_total=sum(len(allowed_ids)**len(seq) for seq in sequences)
    if max_paths is not None and raw_total > int(max_paths)*100:
        raise CapitalAllocationError(f"raw declared placement product {raw_total} is unreasonably above max_paths={max_paths}")
    paths=[]; rej_slots=rej_coastal=rej_state_max=0
    for seq_i,seq in enumerate(sequences):
        for state_tuple in product(allowed_ids, repeat=len(seq)):
            free={sid:int(raw_sites[sid].get('free_shared_slots',0) or 0) for sid in allowed_ids}
            levels={sid:{str(k):int(v) for k,v in dict(raw_sites[sid].get('building_levels',{}) or {}).items()} for sid in allowed_ids}
            placements=[]; legal=True
            for building,sid in zip(seq,state_tuple):
                site=raw_sites[sid]; caps=dict(site.get('building_caps',{}) or {}).get(building)
                if not isinstance(caps,Mapping):
                    raise CapitalAllocationError(f"site {sid} lacks building cap metadata for {building}")
                if bool(caps.get('only_coastal',False)) and not bool(site.get('coastal',False)):
                    rej_coastal+=1; legal=False; break
                if bool(caps.get('shares_slots',False)) and free[sid] <= 0:
                    rej_slots+=1; legal=False; break
                current=levels[sid].get(building,0); state_max=caps.get('state_max')
                if state_max is not None and current+1 > int(state_max):
                    rej_state_max+=1; legal=False; break
                placements.append(ConstructionPlacementSpec(
                    state_id=sid, building_id=building,
                    infrastructure_level=int(site.get('infrastructure_level',0) or 0),
                    state_category=str(site.get('state_category','')),
                    coastal=bool(site.get('coastal',False)),
                    free_shared_slots_before=free[sid],
                    source_file=None if site.get('source_file') is None else str(site.get('source_file')),
                ))
                if bool(caps.get('shares_slots',False)): free[sid]-=1
                levels[sid][building]=current+1
            if not legal: continue
            sid_suffix='-'.join(str(x) for x in state_tuple)
            build_suffix='-'.join(x.replace('industrial_complex','civ').replace('arms_factory','mil').replace('dockyard','dock') for x in seq)
            pid=f"{id_prefix}-s{seq_i+1}-{build_suffix}-{sid_suffix}"
            paths.append(ConstructionPathSpec(pid,seq,0,tuple(placements)))
            if max_paths is not None and len(paths)>int(max_paths):
                raise CapitalAllocationError(f"legal placement paths exceed max_paths={max_paths}")
    return StateAwareConstructionGenerationResult(tuple(paths),len(allowed_ids),len(sequences),rej_slots,rej_coastal,rej_state_max)


@dataclass(frozen=True, slots=True)
class ProductionPhaseSpec:
    phase_id: str
    start_date: str
    allocations: tuple[tuple[str, int], ...]

    def __post_init__(self):
        if not isinstance(self.phase_id, str) or not self.phase_id.strip():
            raise CapitalAllocationError("phase_id must be nonblank")
        parse_date(self.start_date)
        seen: set[str] = set()
        for component_id, factories in self.allocations:
            cid = str(component_id)
            if not cid or cid in seen:
                raise CapitalAllocationError("phase allocations require unique nonblank component IDs")
            seen.add(cid)
            if isinstance(factories, bool) or not isinstance(factories, int) or factories < 0:
                raise CapitalAllocationError("phase factory allocations must be nonnegative integers")

    @property
    def allocation_map(self) -> dict[str, int]:
        return {str(k): int(v) for k, v in self.allocations}


@dataclass(frozen=True, slots=True)
class CapitalAllocationPlan:
    plan_id: str
    start_date: str
    end_date: str
    construction_path: ConstructionPathSpec
    phases: tuple[ProductionPhaseSpec, ...]
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not isinstance(self.plan_id, str) or not self.plan_id.strip():
            raise CapitalAllocationError("plan_id must be nonblank")
        start, end = parse_date(self.start_date), parse_date(self.end_date)
        if end < start:
            raise CapitalAllocationError("capital allocation end_date precedes start_date")
        if not self.phases:
            raise CapitalAllocationError("capital allocation requires at least one production phase")
        dates = [parse_date(x.start_date) for x in self.phases]
        if dates[0] != start:
            raise CapitalAllocationError("first production phase must begin on plan start_date")
        if dates != sorted(dates) or len(set(dates)) != len(dates):
            raise CapitalAllocationError("production phases must have unique increasing start dates")
        if dates[-1] > end:
            raise CapitalAllocationError("production phase begins after plan end_date")
        if len({x.phase_id for x in self.phases}) != len(self.phases):
            raise CapitalAllocationError("production phase IDs must be unique")

    @property
    def fingerprint(self) -> str:
        return "capitalplan-" + sha256(canonical_json(self.to_dict()).encode()).hexdigest()[:20]

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "construction_path": asdict(self.construction_path),
            "phases": [
                {"phase_id": p.phase_id, "start_date": p.start_date, "allocations": dict(p.allocations)}
                for p in self.phases
            ],
            "metadata": deepcopy(dict(self.metadata)),
        }


@dataclass(frozen=True, slots=True)
class CapitalAllocationGenerationResult:
    plans: tuple[CapitalAllocationPlan, ...]
    construction_path_count: int
    phase_option_product: int
    completeness: str = "COMPLETE_DECLARED_CARTESIAN_PRODUCT"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": CAPITAL_ALLOCATION_STATUS,
            "version": CAPITAL_ALLOCATION_VERSION,
            "construction_path_count": self.construction_path_count,
            "phase_option_product": self.phase_option_product,
            "plan_count": len(self.plans),
            "completeness": self.completeness,
            "plans": [x.to_dict() for x in self.plans],
            "boundary": CAPITAL_ALLOCATION_BOUNDARY,
        }


def generate_capital_allocation_plans(
    *,
    start_date: str,
    end_date: str,
    construction_paths: Sequence[ConstructionPathSpec],
    phase_dates: Sequence[str],
    phase_allocation_options: Sequence[Sequence[Mapping[str, int]]],
    id_prefix: str = "capital",
    max_plans: int | None = None,
) -> CapitalAllocationGenerationResult:
    """Generate the complete declared construction × reallocation Cartesian product.

    This is deliberately a bounded generator.  It does not invent component types,
    state placement, or arbitrary real-valued factory splits.  The caller declares
    the legal construction paths and whole-factory allocation options for each
    decision phase; this function generates every complete combination exactly.
    """
    paths = tuple(construction_paths)
    if not paths or len({x.path_id for x in paths}) != len(paths):
        raise CapitalAllocationError("construction_paths must be nonempty with unique IDs")
    dates = tuple(parse_date(x) for x in phase_dates)
    start, end = parse_date(start_date), parse_date(end_date)
    if not dates or dates[0] != start or dates != tuple(sorted(dates)) or len(set(dates)) != len(dates):
        raise CapitalAllocationError("phase_dates must be unique/increasing and begin on start_date")
    if dates[-1] > end:
        raise CapitalAllocationError("phase date after end_date")
    opts = tuple(tuple(dict(x) for x in group) for group in phase_allocation_options)
    if len(opts) != len(dates) or any(not group for group in opts):
        raise CapitalAllocationError("one nonempty allocation-option group is required per phase date")
    combos = 1
    for group in opts:
        combos *= len(group)
    total = len(paths) * combos
    if max_plans is not None and total > int(max_plans):
        raise CapitalAllocationError(f"declared Cartesian product {total} exceeds max_plans={max_plans}")
    plans: list[CapitalAllocationPlan] = []
    for path in paths:
        for option_indices in product(*(range(len(g)) for g in opts)):
            phases = []
            for i, (d, oi) in enumerate(zip(dates, option_indices)):
                alloc = opts[i][oi]
                phases.append(ProductionPhaseSpec(f"phase{i+1}-option{oi+1}", d.isoformat(), tuple(sorted((str(k), int(v)) for k, v in alloc.items()))))
            suffix = "-".join(str(i + 1) for i in option_indices)
            pid = f"{id_prefix}-{path.path_id}-{suffix}"
            plans.append(CapitalAllocationPlan(pid, start.isoformat(), end.isoformat(), path, tuple(phases), {"phase_option_indices": list(option_indices)}))
    return CapitalAllocationGenerationResult(tuple(plans), len(paths), combos)


@dataclass(frozen=True, slots=True)
class CapitalMacroSegmentResult:
    phase_id: str
    start_date: str
    end_date: str
    allocations: tuple[tuple[str, int], ...]
    line_factories: tuple[tuple[str, int], ...]
    line_efficiency: tuple[tuple[str, float], ...]
    macro_result: Mapping[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "phase_id": self.phase_id,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "allocations": dict(self.allocations),
            "line_factories": dict(self.line_factories),
            "line_efficiency": dict(self.line_efficiency),
            "macro_result": deepcopy(dict(self.macro_result)),
        }


@dataclass(frozen=True, slots=True)
class CapitalMacroResult:
    status: str
    version: str
    plan_id: str
    plan_fingerprint: str
    macro_result: Mapping[str, Any]
    segments: tuple[CapitalMacroSegmentResult, ...]
    final_line_efficiency: tuple[tuple[str, float], ...]
    final_line_factories: tuple[tuple[str, int], ...]
    boundaries: tuple[str, ...] = (CAPITAL_ALLOCATION_BOUNDARY,)

    def to_dict(self) -> dict[str, Any]:
        out = {
            "status": self.status,
            "version": self.version,
            "plan_id": self.plan_id,
            "plan_fingerprint": self.plan_fingerprint,
            "macro_result": deepcopy(dict(self.macro_result)),
            "segments": [x.to_dict() for x in self.segments],
            "final_line_efficiency": dict(self.final_line_efficiency),
            "final_line_factories": dict(self.final_line_factories),
            "boundaries": list(self.boundaries),
        }
        out["fingerprint"] = "capitalmacro-" + sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out


def _slice_state_schedule(state_schedule: Sequence[tuple[date, Mapping[str, Any]]], start: date, end: date):
    rows = sorted((parse_date(d), deepcopy(dict(s))) for d, s in state_schedule)
    prior = [x for x in rows if x[0] <= start]
    if not prior:
        raise CapitalAllocationError(f"state schedule has no state on/before segment start {start}")
    base = deepcopy(prior[-1][1])
    out = [(start, base)]
    out.extend((d, deepcopy(s)) for d, s in rows if start < d <= end)
    return tuple(out)


def _slice_events(events: Sequence[Mapping[str, Any]], start: date, end: date):
    return tuple(deepcopy(dict(x)) for x in events if start <= parse_date(x["date"]) <= end)


def run_capital_allocation(
    *,
    shared,
    state_schedule: Sequence[tuple[date, Mapping[str, Any]]],
    plan: CapitalAllocationPlan,
    component_catalog: Mapping[str, CrossDomainComponentSpec],
    unlock_dates: Mapping[str, str],
    training_orders: Sequence[Mapping[str, Any]] = (),
    initial_stockpile: Mapping[str, float] | None = None,
    macro_payload_base: Mapping[str, Any] | None = None,
    economy_events: Sequence[Mapping[str, Any]] = (),
) -> CapitalMacroResult:
    """Execute generated capital/reallocation phases through Macro v0.5.

    Production line IDs are held stable across phases by using ``plan.plan_id``
    as the cross-domain line namespace.  Macro continuation state therefore owns
    efficiency retention when the factory count on a surviving line changes.
    Omitted lines are paused rather than deleted, exactly matching Macro v0.5's
    continuation contract.
    """
    catalog = {str(k): v for k, v in component_catalog.items()}
    if not catalog:
        raise CapitalAllocationError("component_catalog must be nonempty")
    start, end = parse_date(plan.start_date), parse_date(plan.end_date)
    construction = plan.construction_path.orders(start)
    continuation = None
    segments: list[CapitalMacroSegmentResult] = []
    combined_history: list[dict[str, Any]] = []
    first_macro: Mapping[str, Any] | None = None
    last_macro: Mapping[str, Any] | None = None

    for i, phase in enumerate(plan.phases):
        seg_start = parse_date(phase.start_date)
        seg_end = (parse_date(plan.phases[i + 1].start_date) - timedelta(days=1)) if i + 1 < len(plan.phases) else end
        allocations = phase.allocation_map
        unknown = sorted(set(allocations) - set(catalog))
        if unknown:
            raise CapitalAllocationError(f"phase {phase.phase_id!r} references unknown component(s) {unknown}")
        active: list[CrossDomainComponentSpec] = []
        # Component-catalog insertion order is the declared production priority
        # when Macro must cap requested factories to the actually owned total.
        for cid, base in catalog.items():
            factories = int(allocations.get(cid, 0))
            if factories <= 0:
                continue
            if base.unlock_equipment_id is not None:
                if base.unlock_equipment_id not in unlock_dates:
                    raise CapitalAllocationError(f"phase {phase.phase_id!r}: missing unlock for {base.unlock_equipment_id!r}")
                unlock = parse_date(unlock_dates[base.unlock_equipment_id])
                if unlock > seg_end:
                    raise CapitalAllocationError(
                        f"phase {phase.phase_id!r} allocates {factories} factories to {cid!r} before its unlock {unlock}"
                    )
            explicit_start = base.start_date
            if base.unlock_equipment_id is not None:
                unlock = parse_date(unlock_dates[base.unlock_equipment_id])
                explicit_start = max(seg_start, unlock).isoformat()
            elif explicit_start is not None:
                explicit_start = max(seg_start, parse_date(explicit_start)).isoformat()
            active.append(CrossDomainComponentSpec(cid, base.domain, base.profile, int(factories), base.unlock_equipment_id, explicit_start))
        if not active:
            raise CapitalAllocationError(f"phase {phase.phase_id!r} has no active production component")
        base_payload = deepcopy(dict(macro_payload_base or {}))
        base_payload["construction"] = [dict(x) for x in construction]
        # Only the first segment owns the caller-supplied starting stockpile;
        # subsequent segments continue Macro's preserved stockpiles.
        build = build_cross_domain_program(
            program_id=f"{plan.plan_id}-{phase.phase_id}",
            line_namespace=plan.plan_id,
            start_date=seg_start.isoformat(),
            end_date=seg_end.isoformat(),
            components=tuple(active),
            unlock_dates=unlock_dates,
            training_orders=(),
            macro_payload_base=base_payload,
            initial_stockpile=initial_stockpile if i == 0 else {},
            metadata={"capital_plan_id": plan.plan_id, "phase_id": phase.phase_id, "allocations": allocations},
        )
        ss = _slice_state_schedule(state_schedule, seg_start, seg_end)
        ev = _slice_events(economy_events, seg_start, seg_end)
        macro = shared.macro_dynamic(ss, build.program.macro_payload, continuation, ev)
        if first_macro is None:
            first_macro = macro
        last_macro = macro
        combined_history.extend(deepcopy(list(macro.get("history", ()) or ())))
        continuation = deepcopy(dict(macro.get("continuation_state", {}) or {}))
        cont_lines = dict(continuation.get("production_lines", {}))
        line_fact = tuple(sorted((str(k), int(v.get("factories", 0))) for k, v in cont_lines.items()))
        line_eff = tuple(sorted((str(k), float(v.get("efficiency", 0.0))) for k, v in cont_lines.items()))
        segments.append(CapitalMacroSegmentResult(phase.phase_id, seg_start.isoformat(), seg_end.isoformat(), tuple(sorted(allocations.items())), line_fact, line_eff, macro))

    if first_macro is None or last_macro is None or continuation is None:
        raise CapitalAllocationError("capital allocation produced no Macro segments")
    combined = deepcopy(dict(last_macro))
    combined["start_date"] = start.isoformat()
    combined["end_date"] = end.isoformat()
    for key in ("initial_civ", "initial_mil", "initial_dockyards"):
        combined[key] = first_macro.get(key)
    combined["history"] = combined_history
    combined["strategy_segments"] = [
        {"phase_id": x.phase_id, "start_date": x.start_date, "end_date": x.end_date, "allocations": dict(x.allocations)}
        for x in segments
    ]
    combined["continuity_status"] = "CONTINUOUS_MACRO_V0_5_SEGMENTED_REALLOCATION"
    line_state = dict(continuation.get("production_lines", {}) or {})
    efficiencies = tuple(sorted((str(k), float(v.get("efficiency", 0.0))) for k, v in line_state.items()))
    factories = tuple(sorted((str(k), int(v.get("factories", 0))) for k, v in line_state.items()))
    return CapitalMacroResult(
        CAPITAL_ALLOCATION_STATUS, CAPITAL_ALLOCATION_VERSION, plan.plan_id, plan.fingerprint,
        combined, tuple(segments), efficiencies, factories,
    )

