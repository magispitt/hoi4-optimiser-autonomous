

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import date, timedelta
from math import ceil
from typing import Any, Mapping, Sequence

from .model import BoundaryRecord, CampaignModelError, parse_date

MIO_SIZE_FORMULA_STATUS = "SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING"
DOCTRINE_MASTERY_STATUS = "SOURCE_BACKED_DISCRETE_UNLOCKS_OR_EXPLICIT_MASTERY_ONLY"
PROJECT_TIMING_STATUS = "SOURCE_BACKED_COMPLETION_INTERVAL_STOCHASTIC_ITERATIONS_UNRESOLVED"


def _num(v: Any, name: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise CampaignModelError(f"{name} must be numeric")
    return float(v)


def _listify(v: Any) -> list[Any]:
    if v is None:
        return []
    return list(v) if isinstance(v, list) else [v]


@dataclass(frozen=True, slots=True)
class MioTrait:
    token: str
    any_parent: tuple[str, ...] = ()
    all_parents: tuple[str, ...] = ()
    mutually_exclusive: tuple[str, ...] = ()
    available: Mapping[str, Any] | None = None
    equipment_bonus: Mapping[str, Any] | None = None
    production_bonus: Mapping[str, Any] | None = None
    organization_modifier: Mapping[str, Any] | None = None


class ProgressionSourceCatalog:
    """Source-backed catalogue for strategic progression mechanics.

    It consumes the shared compact game data for MIO/doctrine definitions and the
    Shared compiler's source parser for special-project definitions/constants. It
    deliberately does not reproduce Designer/Research/Macro formulas.
    """

    def __init__(self, shared):
        self.shared = shared
        self.compact = shared.compact
        rec = self.compact.get("records", {})
        self.mios = {str(x["id"]): x for x in rec.get("mio_organization", ())}
        self.policies = {str(x["id"]): x for x in rec.get("mio_policy", ())}
        self.grand = {str(x["id"]): x for x in rec.get("doctrine_grand", ())}
        self.sub = {str(x["id"]): x for x in rec.get("doctrine_sub", ())}
        self.tracks = {str(x["id"]): x for x in rec.get("doctrine_track", ())}
        self.defines = self.compact.get("defines", {})
        self.nio = dict(self.defines.get("NIndustrialOrganisation", {}) or {})
        self.ndoc = dict(self.defines.get("NDoctrines", {}) or {})
        self.nmil = dict(self.defines.get("NMilitary", {}) or {})
        self.nproject = dict(self.defines.get("NProject", {}) or {})
        self._resolved_mio: dict[str, dict[str, Any]] = {}
        self.projects = self._project_catalog()
        self.project_constants = self._project_constants()

    def _project_catalog(self) -> dict[str, dict[str, Any]]:
        compiler = self.shared.country_compiler
        if compiler._effect_resolver is None:
            from hoi4_shared_context.effects import ScriptedEffectModifierResolver
            compiler._effect_resolver = ScriptedEffectModifierResolver(compiler)
        from hoi4_shared_context.clausewitz import to_python
        out = {}
        for pid, (source, line, block) in compiler._effect_resolver._project_catalog().items():
            out[str(pid)] = {"id": str(pid), "source": source, "line": line, "data": to_python(block), "block": block}
        return out

    def _project_constants(self) -> dict[str, Any]:
        from hoi4_shared_context.clausewitz import to_python
        for sf in self.shared.country_compiler.source.iter_files("common/script_constants/special_project_constants.txt"):
            return dict(to_python(self.shared.country_compiler.parser.parse(sf.text())))
        raise CampaignModelError("special-project source constants not found")

    @staticmethod
    def _merge_mio(base: dict[str, Any], child: Mapping[str, Any]) -> dict[str, Any]:
        out = deepcopy(base)
        for key, value in child.items():
            if key in {"trait", "add_trait", "override_trait"}:
                continue
            out[key] = deepcopy(value)
        traits = {str(x.get("token")): deepcopy(x) for x in _listify(out.get("trait")) if isinstance(x, Mapping) and x.get("token")}
        for row in _listify(child.get("trait")):
            if isinstance(row, Mapping) and row.get("token"):
                traits[str(row["token"])] = deepcopy(dict(row))
        for row in _listify(child.get("override_trait")):
            if not isinstance(row, Mapping) or not row.get("token"):
                continue
            token = str(row["token"])
            merged = deepcopy(traits.get(token, {})); merged.update(deepcopy(dict(row))); traits[token] = merged
        for row in _listify(child.get("add_trait")):
            if isinstance(row, Mapping) and row.get("token"):
                traits[str(row["token"])] = deepcopy(dict(row))
        out["trait"] = list(traits.values())
        return out

    def resolve_mio(self, organization_id: str) -> dict[str, Any]:
        oid = str(organization_id)
        if oid in self._resolved_mio:
            return deepcopy(self._resolved_mio[oid])
        row = self.mios.get(oid)
        if row is None:
            raise CampaignModelError(f"unknown MIO organization {oid}")
        data = deepcopy(dict(row.get("data", {}) or {}))
        inc = data.get("include")
        if inc:
            base = self.resolve_mio(str(inc))
            base.pop("id", None); base.pop("source", None)
            data = self._merge_mio(base, data)
        else:
            data = self._merge_mio({}, data)
        data["id"] = oid; data["source"] = row.get("source")
        self._resolved_mio[oid] = deepcopy(data)
        return data

    def mio_traits(self, organization_id: str) -> dict[str, MioTrait]:
        data = self.resolve_mio(organization_id)
        out = {}
        for row in _listify(data.get("trait")):
            if not isinstance(row, Mapping) or not row.get("token"):
                continue
            token = str(row["token"])
            out[token] = MioTrait(
                token,
                tuple(map(str, _listify(row.get("any_parent")))),
                tuple(map(str, _listify(row.get("all_parents")))),
                tuple(map(str, _listify(row.get("mutually_exclusive")))),
                deepcopy(row.get("available")) if isinstance(row.get("available"), Mapping) else None,
                deepcopy(row.get("equipment_bonus")) if isinstance(row.get("equipment_bonus"), Mapping) else None,
                deepcopy(row.get("production_bonus")) if isinstance(row.get("production_bonus"), Mapping) else None,
                deepcopy(row.get("organization_modifier")) if isinstance(row.get("organization_modifier"), Mapping) else None,
            )
        return out

    def mio_research_bonus(self, organization_id: str, traits: Sequence[str] = (), policies: Sequence[str] = ()) -> float:
        bonus = float(self.nio.get("DESIGN_TEAM_RESEARCH_BONUS", 0.05) or 0.0)
        data = self.resolve_mio(organization_id)
        def add_mod(block: Any):
            nonlocal bonus
            if isinstance(block, Mapping):
                x = block.get("military_industrial_organization_research_bonus")
                if isinstance(x, (int, float)) and not isinstance(x, bool): bonus += float(x)
        add_mod((data.get("initial_trait") or {}).get("organization_modifier") if isinstance(data.get("initial_trait"), Mapping) else None)
        trait_map = self.mio_traits(organization_id)
        for t in traits:
            tr = trait_map.get(str(t))
            if tr: add_mod(tr.organization_modifier)
        for p in policies:
            row = self.policies.get(str(p)); add_mod((row or {}).get("data", {}).get("organization_modifier") if row else None)
        return bonus

    def mio_size_up_cost(self, current_size: int) -> float:
        # Constants are source-backed; the expression combining them is not stated
        # in source documentation and therefore stays explicitly inferred.
        base = float(self.nio.get("FUNDS_FOR_SIZE_UP", 700) or 700)
        factor = float(self.nio.get("FUNDS_FOR_SIZE_UP_LEVEL_FACTOR", 100) or 100)
        power = float(self.nio.get("FUNDS_FOR_SIZE_UP_LEVEL_POW", 1.8) or 1.8)
        return base + factor * (max(0, int(current_size)) ** power)

    def doctrine(self, doctrine_id: str) -> tuple[str, dict[str, Any]]:
        did = str(doctrine_id)
        if did in self.grand: return "grand", deepcopy(self.grand[did])
        if did in self.sub: return "sub", deepcopy(self.sub[did])
        raise CampaignModelError(f"unknown doctrine {did}")

    def project_bounds(self, project_id: str) -> dict[str, Any]:
        pid = str(project_id)
        row = self.projects.get(pid)
        if row is None: raise CampaignModelError(f"unknown special project {pid}")
        data = row["data"]
        pt = str(data.get("prototype_time", ""))
        cx = str(data.get("complexity", ""))
        def dotted(root: Mapping[str, Any], key: str):
            cur: Any = root
            for part in key.split("."):
                if part.startswith("sp_time") or part.startswith("sp_complexity"):
                    continue
                if not isinstance(cur, Mapping) or part not in cur: return None
                cur = cur[part]
            return cur
        if pt.startswith("sp_time."):
            ptime = dotted(self.project_constants.get("sp_time", {}), ".".join(pt.split(".")[1:]))
        else: ptime = pt if isinstance(data.get("prototype_time"), (int, float)) else None
        if cx.startswith("sp_complexity."):
            comp = dotted(self.project_constants.get("sp_complexity", {}), ".".join(cx.split(".")[1:]))
        else: comp = None
        if not isinstance(ptime, (int, float)) or not isinstance(comp, Mapping):
            raise CampaignModelError(f"{pid}: unresolved prototype_time/complexity source constants")
        cmin = int(comp.get("min")); cmax = int(comp.get("max"))
        max_progress = float(self.nproject.get("PROTOTYPE_PHASE_MAX_PROGRESS", 100) or 100)
        best_iterations = int(ceil(max_progress / max(1, cmax)))
        worst_iterations = int(ceil(max_progress / max(1, cmin)))
        return {
            "project_id": pid,
            "prototype_days_per_iteration": int(ptime),
            "complexity_min": cmin,
            "complexity_max": cmax,
            "best_case_iterations": best_iterations,
            "worst_case_iterations": worst_iterations,
            "best_case_days": best_iterations * int(ptime),
            "worst_case_days": worst_iterations * int(ptime),
            "timing_status": PROJECT_TIMING_STATUS,
            "source": row["source"],
        }


class ProgressionTransitionEngine:
    """Campaign progression ledger for MIO, doctrine and special-project state.

    Exact resource spends/unlocks use source values. Mechanics whose executable
    recurrence/formula is not exposed remain explicitly labeled and/or bounded.
    """

    def __init__(self, shared):
        self.shared = shared
        self.catalog = ProgressionSourceCatalog(shared)

    def _initial_state(self, initial_country: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "xp": {"army": 0.0, "navy": 0.0, "air": 0.0},
            "grand_doctrines": list(map(str, initial_country.get("grand_doctrines", ()) or ())),
            "subdoctrines": list(map(str, initial_country.get("subdoctrines", ()) or ())),
            "doctrine_mastery": deepcopy(dict(initial_country.get("doctrine_mastery", {}) or {})),
            "doctrine_rewards": {},
            "mios": {},
            "breakthroughs": {},
            "facilities": {},
            "scientists": {},
            "special_projects": list(map(str, initial_country.get("special_projects", ()) or ())),
        }

    @staticmethod
    def _state_event(events: list[dict[str, Any]], at: date, state: Mapping[str, Any], reason: str, action_id: str | None = None):
        events.append({"date": at.isoformat(), "reason": reason, "action_id": action_id, "progression": deepcopy(dict(state))})

    def _apply_seed(self, state: dict[str, Any], payload: Mapping[str, Any]):
        xp = state["xp"]
        for k in ("army", "navy", "air"):
            if f"set_{k}_xp" in payload: xp[k] = _num(payload[f"set_{k}_xp"], f"set_{k}_xp")
            if f"add_{k}_xp" in payload: xp[k] += _num(payload[f"add_{k}_xp"], f"add_{k}_xp")
        for k, v in dict(payload.get("breakthroughs", {}) or {}).items(): state["breakthroughs"][str(k)] = float(v)
        for k, v in dict(payload.get("facilities", {}) or {}).items(): state["facilities"][str(k)] = deepcopy(v)
        for oid, raw in dict(payload.get("mios", {}) or {}).items():
            z = {"size": 0, "funds": 0.0, "trait_points": 0, "traits": [], "policies": []}
            z.update(deepcopy(dict(raw)))
            z["traits"] = list(map(str, z.get("traits", ()) or ())); z["policies"] = list(map(str, z.get("policies", ()) or ()))
            state["mios"][str(oid)] = z

    def _mio_unlock_trait(self, state: dict[str, Any], oid: str, token: str, action_id: str):
        mio = state["mios"].get(oid)
        if mio is None: raise CampaignModelError(f"{action_id}: MIO {oid} has no progression state; seed/initialize it first")
        traits = self.catalog.mio_traits(oid)
        tr = traits.get(token)
        if tr is None: raise CampaignModelError(f"{action_id}: unknown trait {token} for MIO {oid}")
        selected = set(map(str, mio.get("traits", ())))
        if token in selected: raise CampaignModelError(f"{action_id}: MIO trait {token} already unlocked")
        if tr.all_parents and not set(tr.all_parents).issubset(selected): raise CampaignModelError(f"{action_id}: MIO trait {token} missing all_parents {sorted(set(tr.all_parents)-selected)}")
        if tr.any_parent and not (set(tr.any_parent) & selected): raise CampaignModelError(f"{action_id}: MIO trait {token} requires one of {list(tr.any_parent)}")
        conflicts = set(tr.mutually_exclusive) & selected
        if conflicts: raise CampaignModelError(f"{action_id}: MIO trait {token} conflicts with {sorted(conflicts)}")
        if int(mio.get("trait_points", 0)) <= 0: raise CampaignModelError(f"{action_id}: MIO {oid} has no trait points")
        mio["trait_points"] = int(mio.get("trait_points", 0)) - 1
        mio["traits"] = sorted(selected | {token})

    def _doctrine_unlock(self, state: dict[str, Any], country: dict[str, Any], did: str, action_id: str):
        kind, row = self.catalog.doctrine(did); data = row.get("data", {})
        xp_type = str(data.get("xp_type", "")); cost = float(data.get("xp_cost", 0.0) or 0.0)
        if xp_type not in state["xp"]: raise CampaignModelError(f"{action_id}: doctrine {did} has unsupported XP type {xp_type}")
        if state["xp"][xp_type] + 1e-9 < cost: raise CampaignModelError(f"{action_id}: doctrine {did} needs {cost} {xp_type} XP")
        if kind == "grand":
            folder = str(data.get("folder", "")); existing = list(map(str, country.get("grand_doctrines", ()) or ()))
            if any(self.catalog.grand.get(x, {}).get("data", {}).get("folder") == folder for x in existing):
                raise CampaignModelError(f"{action_id}: a grand doctrine for folder {folder} is already active")
            country["grand_doctrines"] = sorted(set(existing) | {did}); state["grand_doctrines"] = list(country["grand_doctrines"])
        else:
            track = str(data.get("track", "")); active_grands = [self.catalog.grand.get(x) for x in country.get("grand_doctrines", ())]
            if not any(track in _listify((g or {}).get("data", {}).get("tracks")) for g in active_grands):
                raise CampaignModelError(f"{action_id}: subdoctrine {did} track {track} is not enabled by an active grand doctrine")
            subs = set(map(str, country.get("subdoctrines", ()) or ()))
            if did in subs: raise CampaignModelError(f"{action_id}: doctrine {did} already active")
            subs.add(did); country["subdoctrines"] = sorted(subs); state["subdoctrines"] = list(country["subdoctrines"])
            state["doctrine_mastery"].setdefault(did, 0.0)
        state["xp"][xp_type] -= cost

    def _mastery_rewards(self, state: dict[str, Any], did: str) -> list[str]:
        row = self.catalog.sub.get(did)
        if row is None: raise CampaignModelError(f"unknown subdoctrine {did}")
        rewards = row.get("data", {}).get("rewards", {}) or {}
        threshold = float(self.catalog.ndoc.get("DEFAULT_REWARD_MASTERY", 100.0) or 100.0)
        mastery = float(state["doctrine_mastery"].get(did, 0.0))
        unlocked = []
        for i, rid in enumerate(rewards.keys(), start=1):
            if mastery + 1e-9 >= threshold * i: unlocked.append(str(rid))
        state["doctrine_rewards"][did] = unlocked
        return unlocked

    def _project_start(self, state: dict[str, Any], country: Mapping[str, Any], payload: Mapping[str, Any], at: date, action_id: str, boundaries: list[dict[str, Any]]) -> dict[str, Any]:
        pid = str(payload.get("id", "")).strip()
        if not pid: raise CampaignModelError(f"{action_id}: special_project_start requires id")
        if pid in state["special_projects"] or pid in country.get("special_projects", ()): raise CampaignModelError(f"{action_id}: special project {pid} already complete")
        row = self.catalog.projects.get(pid)
        if row is None: raise CampaignModelError(f"{action_id}: unknown special project {pid}")
        data = row["data"]
        allowed = data.get("allowed")
        if isinstance(allowed, Mapping) and "has_dlc" in allowed:
            required = set(map(str, _listify(allowed["has_dlc"])))
            enabled = set(map(str, country.get("enabled_dlcs", ()) or ()))
            if not required.issubset(enabled): raise CampaignModelError(f"{action_id}: project {pid} requires DLC {sorted(required-enabled)}")
        available = data.get("available")
        # Source project availability commonly uses FROM={has_tech=...}; support
        # that deterministic shape and fail closed on other unproved shapes.
        if isinstance(available, Mapping):
            fr = available.get("FROM")
            if isinstance(fr, Mapping) and "has_tech" in fr:
                reqs = set(map(str, _listify(fr["has_tech"])))
                if not reqs.issubset(set(map(str, country.get("technologies", ()) or ()))):
                    raise CampaignModelError(f"{action_id}: project {pid} missing technologies {sorted(reqs-set(country.get('technologies',())))}")
            elif available not in ({"always": True}, {}):
                if not bool(payload.get("allow_unknown_availability", False)):
                    raise CampaignModelError(f"{action_id}: project {pid} availability is not provable by v0.4")
                boundaries.append(BoundaryRecord(f"{action_id}-project-availability", "special_project", "EXPLICIT_UNKNOWN_GATE_OVERRIDE", f"Project {pid} availability contained unsupported runtime conditions and was explicitly overridden.", action_id, row["source"]).to_dict())
        specialization = str(data.get("specialization", ""))
        facility_key = specialization.replace("specialization_", "")
        if bool(payload.get("require_facility", True)) and float(state["facilities"].get(facility_key, 0) or 0) <= 0:
            raise CampaignModelError(f"{action_id}: project {pid} requires a {facility_key} facility in progression state")
        costs = dict(data.get("breakthrough_cost", {}) or {})
        for spec, value in costs.items():
            need = float(value); have = float(state["breakthroughs"].get(str(spec), 0.0) or 0.0)
            if have + 1e-9 < need: raise CampaignModelError(f"{action_id}: project {pid} needs {need} {spec} breakthrough, has {have}")
        for spec, value in costs.items(): state["breakthroughs"][str(spec)] = float(state["breakthroughs"].get(str(spec), 0.0)) - float(value)
        bounds = self.catalog.project_bounds(pid)
        policy = str(payload.get("completion_policy", "interval_only"))
        if policy not in {"interval_only", "best_case", "worst_case"}: raise CampaignModelError(f"{action_id}: completion_policy must be interval_only/best_case/worst_case")
        completion = None
        if policy == "best_case": completion = at + timedelta(days=int(bounds["best_case_days"]))
        elif policy == "worst_case": completion = at + timedelta(days=int(bounds["worst_case_days"]))
        else:
            boundaries.append(BoundaryRecord(f"{action_id}-project-interval", "special_project", PROJECT_TIMING_STATUS, f"{pid} completion is bounded to {bounds['best_case_days']}–{bounds['worst_case_days']} source-prototype days before scientist/supply/resource modifiers; no exact RNG iteration sequence was invented.", action_id, row["source"]).to_dict())
        return {"project_id": pid, "start_date": at.isoformat(), "completion_policy": policy, "completion_date": None if completion is None else completion.isoformat(), "bounds": bounds, "source": row["source"]}

    def run_pre(self, *, plan, initial_country: Mapping[str, Any], strategic_result: Mapping[str, Any] | None = None) -> dict[str, Any]:
        actions = [a for a in plan.actions if a.kind == "progression_action"]
        state = self._initial_state(initial_country); country = deepcopy(dict(initial_country)); events=[]; boundaries=[]; project_events=[]
        self._state_event(events, plan.scenario.start_date, state, "progression_initial")
        # deterministic source events emitted by the strategic interpreter
        source_events = sorted((strategic_result or {}).get("progression_events", ()), key=lambda x: (x.get("date", ""), x.get("kind", "")))
        by_date: dict[date, list[Any]] = {}
        for a in actions: by_date.setdefault(a.date, []).append(a)
        for raw in source_events: by_date.setdefault(parse_date(raw["date"]), []).append(raw)
        scheduled_projects=[]
        all_dates=sorted(set(by_date) | {plan.scenario.end_date})
        for at in all_dates:
            # complete bounded projects due on/before this date
            due=[x for x in scheduled_projects if parse_date(x["completion_date"])<=at]
            for p in due:
                pid=p["project_id"]
                if pid not in state["special_projects"]: state["special_projects"].append(pid); state["special_projects"].sort()
                if pid not in country.get("special_projects", ()): country["special_projects"] = sorted(set(country.get("special_projects", ())) | {pid})
                self._state_event(events, parse_date(p["completion_date"]), state, "special_project_completed", p.get("action_id"))
                project_events.append({**p, "status":"COMPLETED_AT_SELECTED_BOUND"})
                scheduled_projects.remove(p)
            for item in sorted(by_date.get(at, ()), key=lambda x: getattr(x, "action_id", str(x.get("action_id", "")) if isinstance(x, Mapping) else "")):
                if isinstance(item, Mapping):
                    kind=str(item.get("kind", "")); value=float(item.get("value", 0.0) or 0.0)
                    if kind == "breakthrough": state["breakthroughs"][str(item["specialization"])] = float(state["breakthroughs"].get(str(item["specialization"]),0.0))+value
                    elif kind == "xp":
                        xp_type=str(item["xp_type"]); state["xp"][xp_type]=min(float(self.catalog.nmil.get(f"MAX_{xp_type.upper()}_EXPERIENCE",500) or 500),state["xp"].get(xp_type,0.0)+value)
                    elif kind == "facility": state["facilities"][str(item["specialization"])] = max(float(state["facilities"].get(str(item["specialization"]),0.0) or 0.0), float(item.get("level",1)))
                    self._state_event(events, at, state, f"source_{kind}", item.get("action_id")); continue
                a=item; p=a.payload; typ=str(p.get("action_type", "")).lower()
                if typ == "seed": self._apply_seed(state,p)
                elif typ == "mio_initialize":
                    oid=str(p.get("id", "")); self.catalog.resolve_mio(oid)
                    if oid in state["mios"]: raise CampaignModelError(f"{a.action_id}: MIO {oid} already initialized")
                    state["mios"][oid]={"size":int(p.get("size",0)),"funds":float(p.get("funds",0.0)),"trait_points":int(p.get("trait_points",0)),"traits":list(map(str,p.get("traits",()) or ())),"policies":list(map(str,p.get("policies",()) or ())) }
                elif typ == "mio_size_up":
                    oid=str(p.get("id", "")); mio=state["mios"].get(oid)
                    if mio is None: raise CampaignModelError(f"{a.action_id}: MIO {oid} not initialized")
                    cost=self.catalog.mio_size_up_cost(int(mio.get("size",0)))
                    if float(mio.get("funds",0.0))+1e-9<cost: raise CampaignModelError(f"{a.action_id}: MIO {oid} needs {cost:.6f} funds, has {mio.get('funds',0.0)}")
                    mio["funds"]-=cost; mio["size"]=int(mio.get("size",0))+1; mio["trait_points"]=int(mio.get("trait_points",0))+int(self.catalog.nio.get("UNLOCKED_TRAITS_PER_SIZE_UP",1) or 1)
                    boundaries.append(BoundaryRecord(f"{a.action_id}-mio-size-formula","mio",MIO_SIZE_FORMULA_STATUS,"MIO size-up constants are source-backed; their combined level-cost expression is source-inferred pending executable validation.",a.action_id).to_dict())
                elif typ == "mio_unlock_trait": self._mio_unlock_trait(state,str(p.get("id","")),str(p.get("trait","")),a.action_id)
                elif typ == "doctrine_unlock": self._doctrine_unlock(state,country,str(p.get("id","")),a.action_id)
                elif typ == "doctrine_add_mastery":
                    did=str(p.get("id","")); amount=_num(p.get("amount"),f"{a.action_id}.amount")
                    if did not in country.get("subdoctrines",()): raise CampaignModelError(f"{a.action_id}: subdoctrine {did} is not active")
                    state["doctrine_mastery"][did]=float(state["doctrine_mastery"].get(did,0.0))+amount
                    self._mastery_rewards(state,did)
                    boundaries.append(BoundaryRecord(f"{a.action_id}-mastery-source","doctrine",DOCTRINE_MASTERY_STATUS,"Mastery change was an explicit/source grant. Organic combat/training manpower-based mastery recurrence remains unresolved.",a.action_id,a.provenance).to_dict())
                elif typ == "special_project_start":
                    pe=self._project_start(state,country,p,at,a.action_id,boundaries); pe["action_id"]=a.action_id; pe["status"]="STARTED"; project_events.append(deepcopy(pe))
                    if pe["completion_date"] is not None: scheduled_projects.append(pe)
                else: raise CampaignModelError(f"{a.action_id}: unsupported progression action_type {typ}")
                self._state_event(events,at,state,typ,a.action_id)
        # any scheduled project completing after last action but before scenario end
        for p in sorted(list(scheduled_projects),key=lambda x:x["completion_date"]):
            cd=parse_date(p["completion_date"])
            if cd<=plan.scenario.end_date:
                pid=p["project_id"]; state["special_projects"]=sorted(set(state["special_projects"])|{pid}); country["special_projects"]=sorted(set(country.get("special_projects",()))|{pid})
                self._state_event(events,cd,state,"special_project_completed",p.get("action_id")); project_events.append({**p,"status":"COMPLETED_AT_SELECTED_BOUND"})
            else: project_events.append({**p,"status":"OUTSIDE_SCENARIO_HORIZON"})
        return {"version":"0.4.0","status":"STRATEGIC_PROGRESSION_STATE","state_events":events,"project_events":project_events,"boundaries":boundaries,"final_progression":deepcopy(state),"country_overlay":{"grand_doctrines":list(country.get('grand_doctrines',())),"subdoctrines":list(country.get('subdoctrines',())),"special_projects":list(country.get('special_projects',()))}}

    def finalize_income(self, pre: Mapping[str, Any], *, research_results: Sequence[Mapping[str, Any]], macro_results: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        """Derive auditable MIO funds from completed research and Macro IC output.

        This final ledger does not retroactively unlock traits; such choices remain
        explicit campaign actions. It provides the state needed by the next action
        generation/search layer.
        """
        out=deepcopy(dict(pre)); state=deepcopy(dict(out.get("final_progression",{}))); mios=state.setdefault("mios",{})
        factor=float(self.catalog.nio.get("FUNDS_FOR_RESEARCH_COMPLETION_PER_RESEARCH_COST",500) or 500)
        prod_factor=float(self.catalog.nio.get("FUNDS_FROM_MANUFACTURER_PER_IC_PER_DAY",0.1) or 0.1)
        prod_cap=float(self.catalog.nio.get("MAX_FUNDS_FROM_MANUFACTURER_PER_DAY",100) or 100)
        income=[]
        for r in research_results:
            for row in r.get("completed_research",()) or ():
                oid=row.get("mio_organization_id")
                if not oid: continue
                amount=float(row.get("research_cost_factor",0.0) or 0.0)*factor
                if str(oid) not in mios: mios[str(oid)]={"size":0,"funds":0.0,"trait_points":0,"traits":[],"policies":[]}
                mios[str(oid)]["funds"]=float(mios[str(oid)].get("funds",0.0))+amount
                income.append({"date":row.get("completion_date"),"mio_organization_id":str(oid),"kind":"research_completion","funds":amount})
        for mr in macro_results:
            for day in mr.get("history",()) or ():
                for oid,ic in day.get("mio_ic_output",()) or ():
                    amount=min(prod_cap,max(0.0,float(ic)*prod_factor))
                    if str(oid) not in mios: mios[str(oid)]={"size":0,"funds":0.0,"trait_points":0,"traits":[],"policies":[]}
                    mios[str(oid)]["funds"]=float(mios[str(oid)].get("funds",0.0))+amount
                    income.append({"date":day.get("date"),"mio_organization_id":str(oid),"kind":"production","funds":amount,"ic":float(ic)})
        out["final_progression"]=state; out["mio_income_events"]=income
        out["mio_income_status"]="SOURCE_BACKED_FUNDS_RATES_FROM_RESEARCH_COST_AND_MACRO_IC"
        return out

