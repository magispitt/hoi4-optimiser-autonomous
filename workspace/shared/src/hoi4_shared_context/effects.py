from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, asdict
from hashlib import sha256
import json
from types import MappingProxyType
from typing import Any, Iterable, Mapping

from .clausewitz import Assignment, Bare, Block, Scalar, scalar, to_python
from .model import CountryState


_METADATA_KEYS = {
    "id", "name", "desc", "description", "picture", "icon", "folder", "path", "track", "categories",
    "research_cost", "start_year", "xp_cost", "xp_type", "ai_will_do", "allowed", "available", "visible",
    "enable_equipments", "enable_equipment_modules", "enable_subunits", "enable_tactic", "show_equipment_icon",
    "show_effect_as_desc", "force_use_small_tech_layout", "is_special_project_tech", "sub_tech_index", "xp_boost_cost", "xp_research_bonus",
    "dependencies", "allow_branch", "ai_research_weights", "on_research_complete_limit", "on_research_complete",
    "specialization", "project_tags", "prototype_time", "complexity", "breakthrough_cost", "resource_cost",
    "generic_prototype_rewards", "unique_prototype_rewards", "prototype_reward", "milestones", "rewards", "mastery",
    "tree_header_text", "position", "relative_position_id", "all_parents", "any_parent", "mutually_exclusive",
    "limit_to_equipment_type", "token", "traits", "removal_cost", "allowed_civil_war", "cancel", "cost",
    "ledger", "targeted_modifier", "do_effect", "on_add", "on_remove", "available_if_capitulated",
}

_AIR_PREFIXES = ("air_", "airforce_", "ace_", "ground_attack", "enemy_army_bonus_air_superiority")
_NAVAL_PREFIXES = ("naval_", "navy_", "convoy_", "screening", "sortie_", "port_strike", "shore_bombardment", "underway_replenishment")
_LAND_PREFIXES = (
    "army_", "land_", "planning", "max_planning", "dig_in", "max_dig", "entrench", "reinforce", "supply_consumption",
    "out_of_supply", "no_supply", "attrition", "training_time", "minimum_training", "org_", "organization_",
    "breakthrough", "defense", "soft_attack", "hard_attack", "armor", "ap_attack", "maximum_speed", "recovery_rate",
)
_RESEARCH_TOKENS = ("research", "doctrine_cost", "tech_cost", "ahead_reduction", "breakthrough_progress")
_CONSTRUCTION_PREFIXES = ("production_speed_", "state_production_speed_", "global_building_slots", "industry_repair", "local_building_slots")
_PRODUCTION_PREFIXES = (
    "industrial_capacity_", "production_factory_", "production_efficiency", "line_change_production", "equipment_conversion",
    "production_lack_of_resource", "production_capacity", "dockyard_output", "factory_output",
)
_RESOURCE_PREFIXES = ("local_resources", "local_supplies", "resource_", "fuel_", "max_fuel", "energy_", "min_export", "trade_")
_POLITICAL_PREFIXES = (
    "stability", "war_support", "political_", "conscription", "mobilization", "economy_cost", "fascism_", "democratic_",
    "communism_", "neutrality_", "drift_", "justify_", "surrender", "autonomy", "resistance", "compliance", "send_volunteer",
    "generate_wargoal", "join_faction", "lend_lease", "weekly_manpower", "non_core_manpower",
)
_INTEL_PREFIXES = ("intel_", "army_intel", "navy_intel", "airforce_intel", "civilian_intel", "operative_", "decryption", "encryption")


def _family_for_key(key: str, scope: tuple[str, ...] = ()) -> tuple[str, str]:
    k = key.lower()
    s = "/".join(scope).lower()
    # These two modifiers change the land-combat penalty produced by air
    # superiority.  They are consumed by the Land oracle even when the source
    # token is an air doctrine/idea; classifying ``enemy_army_*`` as generic
    # air combat would split one ground-effect formula across two owners.
    if k in {"army_bonus_air_superiority_factor", "enemy_army_bonus_air_superiority_factor"}:
        return "land_air_superiority", "land_oracle"
    if "equipment_bonus" in s:
        return "equipment", "designer_oracle"
    if scope and (scope[0].startswith("category_") or scope[0] in {
        "infantry", "artillery", "engineer", "logistics_company", "field_hospital", "signal_company", "maintenance_company",
        "paratrooper", "marine", "mountaineers", "motorized", "mechanized", "armored_car", "destroyer", "submarine",
        "battleship", "battle_cruiser", "light_cruiser", "heavy_cruiser", "carrier",
    }):
        return "unit_or_equipment", "domain_designer"
    if any(k.startswith(x) for x in _RESEARCH_TOKENS) or any(x in k for x in _RESEARCH_TOKENS):
        return "research", "research_oracle"
    if k.startswith("consumer_goods"):
        return "consumer_goods", "macro_oracle"
    if k.startswith("factory_energy_consumption"):
        return "resources_fuel_trade", "macro_oracle"
    if any(k.startswith(x) for x in _CONSTRUCTION_PREFIXES):
        return "construction", "macro_oracle"
    if any(k.startswith(x) for x in _PRODUCTION_PREFIXES):
        return "production", "macro_oracle"
    if any(k.startswith(x) for x in _RESOURCE_PREFIXES):
        return "resources_fuel_trade", "macro_oracle"
    if k.startswith("production_cost_max_ship_hull_"):
        return "naval_design_constraint", "naval_oracle"
    if k in {"command_power_gain", "max_command_power", "command_power_gain_mult"}:
        return "political_society", "shared_orchestrator"
    if k in {"coordination_bonus"}:
        return "land_combat", "land_oracle"
    if any(k.startswith(x) for x in _AIR_PREFIXES):
        return "air_combat", "air_oracle"
    if any(k.startswith(x) for x in _NAVAL_PREFIXES):
        return "naval_combat", "naval_oracle"
    if any(k.startswith(x) for x in _LAND_PREFIXES):
        return "land_combat", "land_oracle"
    if any(k.startswith(x) for x in _POLITICAL_PREFIXES):
        return "political_society", "shared_orchestrator"
    if any(k.startswith(x) for x in _INTEL_PREFIXES):
        return "intelligence", "shared_orchestrator"
    if "special_forces" in k or "paradrop" in k or "amphibious_invasion" in k:
        return "special_forces_operations", "land_oracle"
    return "generic_country", "shared_orchestrator"


@dataclass(frozen=True, slots=True)
class ModifierPatch:
    origin_kind: str
    origin_id: str
    source: str
    line: int | None
    scope: tuple[str, ...]
    key: str
    operation: str
    value: float | int | bool | str
    family: str
    consumer: str
    selector: str | None = None
    temporal_semantics: str = "while_source_active"
    note: str | None = None

    @property
    def patch_id(self) -> str:
        raw = json.dumps(self.to_dict(include_id=False), sort_keys=True, separators=(",", ":"))
        return "modpatch-" + sha256(raw.encode()).hexdigest()[:20]

    def to_dict(self, include_id: bool = True) -> dict[str, Any]:
        d = asdict(self)
        d["scope"] = list(self.scope)
        if include_id:
            d["patch_id"] = self.patch_id
        return d


@dataclass(frozen=True, slots=True)
class ResearchBonusPatch:
    origin_kind: str
    origin_id: str
    source: str
    line: int | None
    kind: str
    categories: tuple[str, ...]
    bonus: float
    uses: int | None = None
    ahead_reduction: float | None = None
    name: str | None = None
    temporal_semantics: str = "while_source_active"
    consumption_state: str = "not_consumable"

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["categories"] = list(self.categories)
        return d


@dataclass(frozen=True, slots=True)
class StateEffectPatch:
    origin_kind: str
    origin_id: str
    source: str
    line: int | None
    effect: str
    payload: Any
    family: str
    consumer: str
    deterministic: bool
    applied_by_context_compiler: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class EffectResolution:
    modifiers: tuple[ModifierPatch, ...] = ()
    research_bonuses: tuple[ResearchBonusPatch, ...] = ()
    state_effects: tuple[StateEffectPatch, ...] = ()
    unresolved: tuple[dict[str, Any], ...] = ()
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "modifiers": [x.to_dict() for x in self.modifiers],
            "research_bonuses": [x.to_dict() for x in self.research_bonuses],
            "state_effects": [x.to_dict() for x in self.state_effects],
            "unresolved": [dict(x) for x in self.unresolved],
            "warnings": list(self.warnings),
        }


class StateConditionEvaluator:
    """Conservative evaluator for conditions provable from a compiled CountryState.

    Unknown game state returns None rather than guessing. This is intentionally a
    small subset: enough to resolve many country/focus/script branches while keeping
    map, war, faction, government, character, variable-expression and random state
    conditions explicit.
    """
    def __init__(self, state: CountryState):
        self.state = state

    def eval(self, value: Any) -> bool | None:
        if isinstance(value, Scalar):
            return value.value if isinstance(value.value, bool) else None
        if not isinstance(value, Block):
            return None
        vals: list[bool | None] = []
        for st in value.items:
            if isinstance(st, Bare):
                vals.append(self.eval(st.value)); continue
            vals.append(self._assignment(st))
        return self._and(vals)

    def _assignment(self, st: Assignment) -> bool | None:
        k = st.key.lower(); v = st.value; s = self.state
        if k == "always": return bool(scalar(v, False))
        if k == "has_dlc": return str(scalar(v, "")) in s.enabled_dlcs
        if k in {"tag", "original_tag"}: return str(scalar(v, "")).upper() == s.country_tag.upper()
        if k in {"has_tech", "has_technology"}: return str(scalar(v, "")) in s.technologies
        if k == "has_idea": return str(scalar(v, "")) in s.ideas
        if k == "has_completed_focus": return str(scalar(v, "")) in set(s.completed_focuses)
        if k in {"has_country_flag", "has_global_flag"}: return str(scalar(v, "")) in s.flags
        if k == "is_special_project_completed":
            x = str(scalar(v, "")); x = x[3:] if x.startswith("sp:") else x
            return x in s.special_projects
        if k in {"not", "nor"}:
            z = self.eval(v); return None if z is None else not z
        if k == "and": return self._and(self._children(v))
        if k == "or": return self._or(self._children(v))
        if k == "date":
            # Clausewitz date comparisons are represented by assignment operator.
            raw = str(scalar(v, ""))
            try:
                y, m, d = [int(x) for x in raw.replace("-", ".").split(".")[:3]]
                lhs = s.target_date; rhs = __import__("datetime").date(y, m, d)
                return {">": lhs > rhs, ">=": lhs >= rhs, "<": lhs < rhs, "<=": lhs <= rhs, "=": lhs == rhs, "==": lhs == rhs, "!=": lhs != rhs}.get(st.operator)
            except Exception:
                return None
        return None

    def _children(self, v: Any) -> list[bool | None]:
        if not isinstance(v, Block): return [None]
        return [self.eval(Block((x,))) for x in v.items]

    @staticmethod
    def _and(vals: Iterable[bool | None]) -> bool | None:
        vals = list(vals)
        if any(x is False for x in vals): return False
        if vals and all(x is True for x in vals): return True
        return True if not vals else None

    @staticmethod
    def _or(vals: Iterable[bool | None]) -> bool | None:
        vals = list(vals)
        if any(x is True for x in vals): return True
        if vals and all(x is False for x in vals): return False
        return False if not vals else None


def _rows(value: Any) -> list[Mapping[str, Any]]:
    if isinstance(value, Mapping): return [value]
    if isinstance(value, list): return [x for x in value if isinstance(x, Mapping)]
    return []


def _merge_mapping(a: Mapping[str, Any] | None, b: Mapping[str, Any] | None) -> dict[str, Any]:
    out = deepcopy(dict(a or {}))
    for k, v in dict(b or {}).items(): out[k] = deepcopy(v)
    return out


class ScriptedEffectModifierResolver:
    """Resolve deterministic active-source modifiers into a shared typed ledger.

    It does not run combat, production, construction or research scheduling. The
    ledger deliberately records ownership so downstream oracles apply each effect
    exactly once.
    """
    def __init__(self, compiler):
        self.compiler = compiler
        self.compiled = compiler.compiled or {}
        self._ideas: dict[str, tuple[str, int | None, Block]] | None = None
        self._repaired_idea_sources: set[str] = set()
        self._projects: dict[str, tuple[str, int | None, Block]] | None = None
        self._dynamic_modifiers: dict[str, tuple[str, int | None, Block]] | None = None
        self._character_advisors = None
        self._leader_traits = None
        self._records: dict[str, dict[str, Mapping[str, Any]]] = {}
        for kind, rows in self.compiled.get("records", {}).items():
            byid = {}
            for r in rows if isinstance(rows, list) else []:
                if isinstance(r, Mapping) and r.get("id") is not None:
                    byid[str(r["id"])] = r
            self._records[kind] = byid
        self._mio_resolved_cache: dict[str, dict[str, Any]] = {}

    def resolve_country_state(self, state: CountryState) -> EffectResolution:
        mods: list[ModifierPatch] = []
        research: list[ResearchBonusPatch] = []
        state_effects: list[StateEffectPatch] = []
        unresolved: list[dict[str, Any]] = []
        warnings: list[str] = []

        # Active national ideas/laws/designers.
        ideas = self._idea_catalog()
        for iid in sorted(state.ideas):
            hit = ideas.get(iid)
            if hit is None:
                if not self._resolve_character_idea(iid, state, mods, unresolved, warnings):
                    warnings.append(f"active idea/advisor definition not found: {iid}")
                continue
            source, line, block = hit
            if source in self._repaired_idea_sources:
                warnings.append(f"idea source parsed with EOF closing-brace recovery: {source}")
            self._resolve_idea(iid, source, line, block, mods, research, state_effects, unresolved)

        # Active dynamic modifiers are source-backed and may reference CountryState
        # variables. Resolve only literal numerics or exact variable names; any
        # expression/runtime dependency fails closed into the unresolved ledger.
        dynamic = self._dynamic_modifier_catalog()
        for mid in sorted(state.dynamic_modifiers):
            hit = dynamic.get(mid)
            if hit is None:
                warnings.append(f"active dynamic modifier definition not found: {mid}")
                continue
            source, line, block = hit
            self._resolve_dynamic_modifier(mid, source, line, block, state, mods, unresolved, scope=())
        for sid in sorted(state.state_dynamic_modifiers):
            for mid in sorted(state.state_dynamic_modifiers[sid]):
                hit = dynamic.get(mid)
                if hit is None:
                    warnings.append(f"active state dynamic modifier definition not found: {mid} on state {sid}")
                    continue
                source, line, block = hit
                self._resolve_dynamic_modifier(mid, source, line, block, state, mods, unresolved, scope=("state",str(sid)), origin_kind="state_dynamic_modifier")

        # Technologies: base numeric and nested unit/equipment modifiers only.
        for tid in sorted(state.technologies):
            rec = self._records.get("technology", {}).get(tid)
            if rec:
                data = rec.get("data", {})
                if isinstance(data, list): data = next((x for x in reversed(data) if isinstance(x, Mapping)), {})
                if isinstance(data, Mapping):
                    self._extract_mapping_modifiers("technology", tid, str(rec.get("source", "")), data, mods)

        # Grand/subdoctrine base effects. Milestones/rewards are omitted unless later
        # state explicitly records their selected progression.
        for did in sorted(state.grand_doctrines):
            rec = self._records.get("doctrine_grand", {}).get(did)
            if rec and isinstance(rec.get("data"), Mapping):
                self._extract_mapping_modifiers("grand_doctrine", did, str(rec.get("source", "")), rec["data"], mods)
                eff = rec["data"].get("effect")
                if isinstance(eff, Mapping): unresolved.append(self._unresolved("grand_doctrine", did, rec.get("source", ""), "effect", "one_time_effect_requires_timeline", eff))
        for did in sorted(state.subdoctrines):
            rec = self._records.get("doctrine_sub", {}).get(did)
            if rec and isinstance(rec.get("data"), Mapping):
                self._extract_mapping_modifiers("subdoctrine", did, str(rec.get("source", "")), rec["data"], mods)
                eff = rec["data"].get("effect")
                if isinstance(eff, Mapping): self._resolve_mapping_effects("subdoctrine", did, str(rec.get("source", "")), eff, state, research, state_effects, unresolved, temporal="granted_on_unlock_consumption_unknown")
                # Mastery rewards are persistent modifiers whose unlock threshold is
                # source-defined by NDoctrines.DEFAULT_REWARD_MASTERY. Organic
                # mastery generation remains outside Shared; when campaign state
                # explicitly supplies mastery, reward projection is deterministic.
                rewards = rec["data"].get("rewards")
                if isinstance(rewards, Mapping):
                    try: threshold=float((self.compiler.compiled or {}).get("defines",{}).get("NDoctrines",{}).get("DEFAULT_REWARD_MASTERY",100.0))
                    except Exception: threshold=100.0
                    mastery=float(state.doctrine_mastery.get(did,0.0) or 0.0)
                    for idx,(rid,reward) in enumerate(rewards.items(),start=1):
                        if mastery + 1e-12 < threshold*idx: break
                        if isinstance(reward,Mapping):
                            self._extract_mapping_modifiers("doctrine_reward", f"{did}:{rid}", str(rec.get("source", "")), reward, mods, scope=("rewards",str(rid)))

        # Completed special projects: resolve deterministic country_effects in output.
        projects = self._project_catalog()
        for pid in sorted(state.special_projects):
            hit = projects.get(pid)
            if hit is None: continue
            source, line, block = hit
            po = block.getone("project_output")
            if isinstance(po, Block):
                ce = po.getone("country_effects")
                if isinstance(ce, Block):
                    self._resolve_ast_effects("special_project", pid, source, ce, state, research, state_effects, unresolved, temporal="granted_on_completion_consumption_unknown")

        # Selected MIO: equipment bonuses are recorded but explicitly owned by
        # designers; production/organization modifiers are for macro/research.
        if state.mio_selection is not None:
            self._resolve_mio(state, mods, unresolved, warnings)

        # Completed focuses are a source of one-time grants. Even when v0.1 applied
        # supported state mutations, recording them here is not a second mutation.
        focuses = self.compiler._focus_catalog()
        for fid in state.completed_focuses:
            fd = focuses.get(fid)
            if fd and fd.completion_reward:
                self._resolve_ast_effects("focus", fid, fd.source, fd.completion_reward, state, research, state_effects, unresolved, temporal="granted_on_focus_completion_consumption_unknown")

        # Deterministic order and exact duplicate suppression by canonical payload.
        mods = self._dedupe(mods, lambda x: json.dumps(x.to_dict(include_id=False), sort_keys=True, separators=(",", ":")))
        research = self._dedupe(research, lambda x: json.dumps(x.to_dict(), sort_keys=True, separators=(",", ":")))
        state_effects = self._dedupe(state_effects, lambda x: json.dumps(x.to_dict(), sort_keys=True, separators=(",", ":"), default=str))
        unresolved = self._dedupe(unresolved, lambda x: json.dumps(x, sort_keys=True, separators=(",", ":"), default=str))
        mods.sort(key=lambda x: (x.origin_kind, x.origin_id, x.source, x.scope, x.key, str(x.value)))
        research.sort(key=lambda x: (x.origin_kind, x.origin_id, x.kind, x.categories, x.bonus, x.uses or -1))
        state_effects.sort(key=lambda x: (x.origin_kind, x.origin_id, x.effect, json.dumps(x.payload, sort_keys=True, default=str)))
        unresolved.sort(key=lambda x: (str(x.get("origin_kind")), str(x.get("origin_id")), str(x.get("key")), str(x.get("reason"))))
        return EffectResolution(tuple(mods), tuple(research), tuple(state_effects), tuple(unresolved), tuple(sorted(set(warnings))))

    @staticmethod
    def _dedupe(rows, key):
        seen=set(); out=[]
        for r in rows:
            k=key(r)
            if k not in seen: seen.add(k); out.append(r)
        return out

    def _dynamic_modifier_catalog(self):
        if self._dynamic_modifiers is not None: return self._dynamic_modifiers
        found: dict[str, tuple[str, int | None, Block]] = {}
        for sf in self.compiler.source.iter_files("common/dynamic_modifiers/"):
            try: ast=self.compiler.parser.parse(sf.text())
            except Exception: continue
            for a in ast.assignments():
                if isinstance(a.value,Block): found.setdefault(a.key,(sf.path,a.line,a.value))
        self._dynamic_modifiers=found
        return found

    def _resolve_dynamic_modifier(self, mid, source, line, block, state, mods, unresolved, scope=(), origin_kind="dynamic_modifier"):
        metadata={"icon","enable","remove_trigger","monthly_update","on_activation","on_deactivation","validity"}
        for a in block.assignments():
            key=a.key; kl=key.lower(); v=a.value
            if kl in metadata: continue
            z=scalar(v,None)
            value=None
            if isinstance(z,(int,float)) and not isinstance(z,bool): value=float(z)
            elif isinstance(z,str) and z in state.variables: value=float(state.variables[z])
            if value is not None:
                fam,consumer=_family_for_key(key,scope)
                mods.append(ModifierPatch(origin_kind,mid,source,a.line,tuple(scope),key,"add",value,fam,consumer,note="dynamic modifier value resolved from literal/source variable"))
                continue
            if isinstance(z,str):
                unresolved.append(self._unresolved(origin_kind,mid,source,key,"dynamic_modifier_variable_or_expression_unresolved",z,a.line))
            else:
                unresolved.append(self._unresolved(origin_kind,mid,source,key,"unsupported_dynamic_modifier_shape",to_python(v) if isinstance(v,(Block,Scalar)) else None,a.line))

    def _idea_catalog(self):
        if self._ideas is not None: return self._ideas
        found: dict[str, tuple[str, int | None, Block]] = {}
        indicators = {"modifier", "research_bonus", "equipment_bonus", "traits", "allowed", "picture", "removal_cost", "rule", "targeted_modifier", "on_add", "on_remove"}
        def walk(b: Block, source: str):
            for a in b.assignments():
                if isinstance(a.value, Block):
                    keys = {x.key.lower() for x in a.value.assignments()}
                    if keys & indicators:
                        found.setdefault(a.key, (source, a.line, a.value))
                    walk(a.value, source)
        for sf in self.compiler.source.iter_files("common/ideas/"):
            text=sf.text(); ast=None
            try:
                ast=self.compiler.parser.parse(text)
            except Exception as exc:
                # Three supplied 1.19.2 idea files are missing one final closing
                # brace. Recover only by closing still-open EOF containers; no
                # effect content is invented or skipped.
                if "Unclosed block" in str(exc):
                    for n in range(1,5):
                        try:
                            ast=self.compiler.parser.parse(text+"\n"+("}\n"*n)); self._repaired_idea_sources.add(sf.path); break
                        except Exception: pass
            if ast is not None: walk(ast,sf.path)
        self._ideas = found
        return found

    def _character_catalog(self):
        if self._character_advisors is not None: return self._character_advisors
        out: dict[str, list[dict[str, Any]]] = {}
        def scalars_from(v):
            vals=[]
            if isinstance(v,Scalar): vals=[str(v.value)]
            elif isinstance(v,Block):
                for x in v.items:
                    if isinstance(x,Bare) and isinstance(x.value,Scalar): vals.append(str(x.value.value))
            return vals
        def process_character(char_id: str, block: Block, source: str, inherited_allowed=None):
            def add_advisor(ab: Block, line, instance_allowed):
                tok=scalar(ab.getone("idea_token"),char_id)
                if tok is None: tok=char_id
                out.setdefault(str(tok),[]).append({"character_id":char_id,"source":source,"line":line,"block":ab,"instance_allowed":instance_allowed,"advisor_allowed":ab.getone("allowed"),"traits":tuple(scalars_from(ab.getone("traits")))})
            for st in block.assignments():
                if st.key=="advisor" and isinstance(st.value,Block): add_advisor(st.value,st.line,inherited_allowed)
                elif st.key=="instance" and isinstance(st.value,Block):
                    iallowed=st.value.getone("allowed")
                    for a in st.value.assignments("advisor"):
                        if isinstance(a.value,Block): add_advisor(a.value,a.line,iallowed)
        for sf in self.compiler.source.iter_files("common/characters/"):
            try: ast=self.compiler.parser.parse(sf.text())
            except Exception: continue
            # Character IDs are direct child assignments of a top-level characters block.
            for cwrap in ast.getall("characters"):
                if not isinstance(cwrap,Block): continue
                for ca in cwrap.assignments():
                    if isinstance(ca.value,Block): process_character(ca.key,ca.value,sf.path)
        self._character_advisors=out
        return out

    def _leader_trait_catalog(self):
        if self._leader_traits is not None: return self._leader_traits
        constants={}; found={}
        asts=[]
        for sf in self.compiler.source.iter_files("common/country_leader/"):
            try: ast=self.compiler.parser.parse(sf.text())
            except Exception: continue
            asts.append((sf.path,ast))
            for a in ast.assignments():
                if a.key.startswith("@"):
                    v=scalar(a.value,None)
                    if isinstance(v,(int,float)) and not isinstance(v,bool): constants[a.key]=float(v)
        def resolve_num(v):
            x=scalar(v,None)
            if isinstance(x,(int,float)) and not isinstance(x,bool): return float(x)
            if isinstance(x,str) and x in constants: return constants[x]
            return None
        for source,ast in asts:
            for wrap in ast.getall("leader_traits"):
                if not isinstance(wrap,Block): continue
                for a in wrap.assignments():
                    if not isinstance(a.value,Block): continue
                    rows=[]
                    for x in a.value.assignments():
                        if x.key.lower() in {"sprite","random","ai_will_do","command_power","allowed","available","visible"}: continue
                        z=resolve_num(x.value)
                        if z is not None: rows.append((x.key,z,x.line))
                        elif isinstance(x.value,Block) and x.key.lower()=="modifier":
                            for y in x.value.assignments():
                                q=resolve_num(y.value)
                                if q is not None: rows.append((y.key,q,y.line))
                    found[a.key]=(source,a.line,tuple(rows))
        self._leader_traits=found
        return found

    def _resolve_character_idea(self, iid, state, mods, unresolved, warnings):
        candidates=list(self._character_catalog().get(iid,()))
        if not candidates: return False
        # The active idea/advisor token in CountryState is stronger evidence than
        # the advisor's hiring-time allowed/available trigger. Those triggers may
        # reference original_tag, government, leader state, etc., but once the
        # token is already active its trait modifiers are active. We use only
        # instance-level DLC selection to disambiguate alternate character instances.
        ev=StateConditionEvaluator(state)
        viable=[]
        for cand in candidates:
            cond=cand.get("instance_allowed")
            z=ev.eval(cond) if cond is not None else True
            if z is not False: viable.append((cand,z))
        true_rows=[c for c,z in viable if z is True]
        chosen=true_rows if true_rows else [c for c,z in viable]
        # Collapse duplicate candidate trait sets. If genuinely different variants
        # remain unresolved, do not guess which one supplied the active token.
        by_traits={tuple(c.get("traits",())):c for c in chosen}
        if len(by_traits)>1:
            unresolved.append(self._unresolved("character_advisor",iid,chosen[0]["source"],"instance","multiple_character_instances_not_disambiguated",{"trait_sets":[list(x) for x in sorted(by_traits)]},chosen[0].get("line")))
            return True
        if not by_traits:
            warnings.append(f"advisor/idea token found but no source instance matches enabled DLCs: {iid}")
            return True
        cand=next(iter(by_traits.values()))
        traits=self._leader_trait_catalog()
        for tid in cand.get("traits",()):
            tr=traits.get(tid)
            if tr is None:
                warnings.append(f"advisor trait definition not found for {iid}: {tid}"); continue
            source,line,rows=tr
            for key,value,rowline in rows:
                fam,cons=_family_for_key(key,("advisor_trait",tid))
                mods.append(ModifierPatch("advisor_trait",tid,source,rowline,("advisor",iid),key,"add",value,fam,cons,note=f"active via advisor/idea token {iid}"))
        return True

    def _project_catalog(self):
        if self._projects is not None: return self._projects
        found={}
        def walk(b: Block, source: str):
            for a in b.assignments():
                if isinstance(a.value, Block):
                    keys={x.key.lower() for x in a.value.assignments()}
                    if a.key.startswith("sp_") and keys & {"specialization", "project_tags", "project_output", "prototype_time", "complexity"}:
                        found.setdefault(a.key, (source, a.line, a.value))
                    walk(a.value, source)
        for sf in self.compiler.source.iter_files("common/special_projects/projects/"):
            try: walk(self.compiler.parser.parse(sf.text()), sf.path)
            except Exception: continue
        self._projects=found
        return found

    def _resolve_idea(self, iid, source, line, block, mods, research, state_effects, unresolved):
        mb=block.getone("modifier")
        if isinstance(mb, Block): self._extract_ast_modifiers("idea", iid, source, mb, mods, scope=("modifier",))
        rb=block.getone("research_bonus")
        if isinstance(rb, Block):
            for a in rb.assignments():
                val=scalar(a.value, None)
                if isinstance(val,(int,float)) and not isinstance(val,bool):
                    research.append(ResearchBonusPatch("idea",iid,source,a.line,"persistent_category_factor",(a.key,),float(val)))
                else: unresolved.append(self._unresolved("idea",iid,source,a.key,"non_numeric_research_bonus",to_python(a.value)))
        eb=block.getone("equipment_bonus")
        if isinstance(eb, Block): self._extract_ast_modifiers("idea",iid,source,eb,mods,scope=("equipment_bonus",),force_family=("equipment","designer_oracle"),skip_keys={"instant"})
        rule=block.getone("rule")
        if isinstance(rule,Block):
            for a in rule.assignments():
                v=scalar(a.value,None)
                if isinstance(v,(bool,int,float,str)):
                    state_effects.append(StateEffectPatch("idea",iid,source,a.line,"rule",{"key":a.key,"value":v},"rules","shared_orchestrator",True,False))
        for special in ("targeted_modifier","on_add","on_remove"):
            x=block.getone(special)
            if x is not None: unresolved.append(self._unresolved("idea",iid,source,special,"runtime_or_target_dependent_idea_effect",to_python(x)))

    def _extract_mapping_modifiers(self, kind, oid, source, data, mods, scope=()):
        for key, value in data.items():
            kl=str(key).lower()
            if kl in _METADATA_KEYS: continue
            if isinstance(value,bool): continue
            if isinstance(value,(int,float)):
                fam,cons=_family_for_key(str(key),scope)
                mods.append(ModifierPatch(kind,oid,source,None,scope,str(key),"add",float(value),fam,cons))
            elif isinstance(value,Mapping):
                # Only numeric nested blocks are stat/modifier scopes. Control/effect blocks remain excluded.
                if kl in {"effect","on_research_complete","available","allowed","visible","ai_will_do","milestones","rewards","mastery","enable_building"}: continue
                self._extract_mapping_modifiers(kind,oid,source,value,mods,scope+((str(key)),))
            elif isinstance(value,list):
                # Repeated numeric/mapping values may be source duplication. Keep numeric mappings; metadata lists are skipped.
                for i,row in enumerate(value):
                    if isinstance(row,Mapping): self._extract_mapping_modifiers(kind,oid,source,row,mods,scope+(f"{key}[{i}]",))

    def _extract_ast_modifiers(self, kind, oid, source, block, mods, scope=(), force_family=None, skip_keys=frozenset()):
        for a in block.assignments():
            if a.key.lower() in skip_keys: continue
            v=scalar(a.value,None)
            if isinstance(v,(int,float)) and not isinstance(v,bool):
                fam,cons=force_family or _family_for_key(a.key,scope)
                selector = scope[-1] if force_family and len(scope)>1 else None
                mods.append(ModifierPatch(kind,oid,source,a.line,scope,a.key,"factor" if force_family else "add",float(v),fam,cons,selector=selector))
            elif isinstance(a.value,Block):
                self._extract_ast_modifiers(kind,oid,source,a.value,mods,scope+(a.key,),force_family,skip_keys)

    def _resolve_ast_effects(self, kind, oid, source, block, state, research, state_effects, unresolved, temporal):
        evaluator=StateConditionEvaluator(state)
        for st in block.items:
            if isinstance(st,Bare): continue
            key=st.key; kl=key.lower(); v=st.value
            if kl in {"custom_effect_tooltip","effect_tooltip","show_ideas_tooltip","unlock_decision_tooltip","unlock_decision_category_tooltip","show_unit_leaders_tooltip","event_option_tooltip"}: continue
            if kl in {"if","if_"} and isinstance(v,Block):
                lim=v.getone("limit"); cond=evaluator.eval(lim) if lim is not None else None
                then_items=[x for x in v.items if not (isinstance(x,Assignment) and x.key.lower() in {"limit","else","else_if"})]
                els=v.getone("else")
                if cond is True: self._resolve_ast_effects(kind,oid,source,Block(tuple(then_items)),state,research,state_effects,unresolved,temporal)
                elif cond is False and isinstance(els,Block): self._resolve_ast_effects(kind,oid,source,els,state,research,state_effects,unresolved,temporal)
                else: unresolved.append(self._unresolved(kind,oid,source,key,"condition_not_provable_from_country_state",to_python(v),st.line))
                continue
            if kl in {"custom_override_tooltip","hidden_effect","effect_tooltip"} and isinstance(v,Block):
                inner=[x for x in v.items if not (isinstance(x,Assignment) and x.key.lower() in {"tooltip","localization_key","text"})]
                self._resolve_ast_effects(kind,oid,source,Block(tuple(inner)),state,research,state_effects,unresolved,temporal)
                continue
            if kl == "set_technology" and isinstance(v,Block):
                payload={}
                for a in v.assignments():
                    if a.key.lower()=="popup": continue
                    z=scalar(a.value,None)
                    if isinstance(z,(int,float,bool)): payload[a.key]=z
                if payload:
                    state_effects.append(StateEffectPatch(kind,oid,source,st.line,key,payload,"capability_state","shared_context",True,False))
                else:
                    unresolved.append(self._unresolved(kind,oid,source,key,"unsupported_set_technology_shape",to_python(v),st.line))
                continue
            if kl in {"complete_special_project","set_grand_doctrine","set_sub_doctrine"}:
                state_effects.append(StateEffectPatch(kind,oid,source,st.line,key,to_python(v),"capability_state","shared_context",True,False))
                continue
            if kl == "add_tech_bonus" and isinstance(v,Block):
                cats=[]
                for k2 in ("category","categories"):
                    z=v.getone(k2)
                    if isinstance(z,Scalar): cats.append(str(z.value))
                    elif isinstance(z,Block): cats.extend(str(x.value.value) for x in z.items if isinstance(x,Bare) and isinstance(x.value,Scalar))
                bonus=float(scalar(v.getone("bonus"),0) or 0); uses=scalar(v.getone("uses"),None); ar=scalar(v.getone("ahead_reduction"),None); name=scalar(v.getone("name"),None)
                research.append(ResearchBonusPatch(kind,oid,source,st.line,"consumable_tech_bonus",tuple(sorted(set(cats))),bonus,int(uses) if isinstance(uses,(int,float)) else None,float(ar) if isinstance(ar,(int,float)) else None,str(name) if name is not None else None,temporal,"unknown_without_research_timeline"))
                continue
            if kl == "add_doctrine_cost_reduction" and isinstance(v,Block):
                cats=[]
                for k2 in ("cost_reduction","category","doctrine"):
                    z=scalar(v.getone(k2),None)
                    if isinstance(z,str): cats.append(z)
                uses=scalar(v.getone("uses"),None); bonus=scalar(v.getone("reduction"),scalar(v.getone("bonus"),0))
                research.append(ResearchBonusPatch(kind,oid,source,st.line,"consumable_doctrine_cost_reduction",tuple(sorted(set(cats))),float(bonus or 0),int(uses) if isinstance(uses,(int,float)) else None,None,None,temporal,"unknown_without_doctrine_timeline"))
                continue
            if kl in {"add_stability","set_stability","add_war_support","set_war_support","add_political_power","add_command_power","add_research_slot","set_research_slots","add_manpower","army_experience","navy_experience","air_experience","add_breakthrough_progress","set_country_flag","clr_country_flag","add_ideas","remove_ideas","swap_ideas","add_equipment_to_stockpile","add_offsite_building","add_dynamic_modifier","remove_dynamic_modifier","add_equipment_subsidy","add_mastery_bonus"}:
                family,consumer=("research","research_oracle") if kl in {"add_research_slot","set_research_slots","add_breakthrough_progress","add_mastery_bonus"} else (("macro_state","macro_oracle") if kl in {"add_manpower","add_equipment_to_stockpile","add_offsite_building","add_equipment_subsidy"} else ("political_state","shared_orchestrator"))
                state_effects.append(StateEffectPatch(kind,oid,source,st.line,key,to_python(v),family,consumer,True,kl in {"add_stability","set_stability","add_war_support","set_war_support","add_political_power","add_command_power","add_research_slot","set_research_slots","set_country_flag","clr_country_flag","add_ideas","remove_ideas"}))
                continue
            # Scoped/random/every-state effects cannot be applied without richer runtime state.
            if isinstance(v,Block) and (kl.startswith("random_") or kl.startswith("every_") or kl.endswith("_scope") or kl.isdigit() or len(key)==3 and key.upper()==key):
                unresolved.append(self._unresolved(kind,oid,source,key,"scope_or_random_state_required",to_python(v),st.line)); continue
            # Named scripted effects, events, diplomacy, variables and map/building effects remain explicit.
            unresolved.append(self._unresolved(kind,oid,source,key,"unsupported_or_runtime_dependent_effect",to_python(v) if isinstance(v,(Block,Scalar)) else None,st.line))

    def _resolve_mapping_effects(self, kind, oid, source, data, state, research, state_effects, unresolved, temporal):
        # Convert JSON mapping to a small equivalent resolution for compiled doctrine effects.
        for key,value in data.items():
            kl=str(key).lower()
            rows=value if isinstance(value,list) else [value]
            for row in rows:
                if kl=="add_tech_bonus" and isinstance(row,Mapping):
                    cats=row.get("category") or row.get("categories") or []
                    if isinstance(cats,str): cats=[cats]
                    research.append(ResearchBonusPatch(kind,oid,source,None,"consumable_tech_bonus",tuple(sorted(map(str,cats))),float(row.get("bonus",0) or 0),int(row["uses"]) if isinstance(row.get("uses"),(int,float)) else None,float(row["ahead_reduction"]) if isinstance(row.get("ahead_reduction"),(int,float)) else None,str(row.get("name")) if row.get("name") is not None else None,temporal,"unknown_without_research_timeline"))
                else: unresolved.append(self._unresolved(kind,oid,source,key,"compiled_one_time_effect_requires_timeline",row))

    def _resolve_mio(self, state, mods, unresolved, warnings):
        sel=state.mio_selection; oid=sel.organization_id
        data=self._resolve_mio_org(oid)
        if not data:
            warnings.append(f"selected MIO definition not found: {oid}"); return
        source=str(self._records.get("mio_organization",{}).get(oid,{}).get("source", ""))
        self._mio_bonus_blocks("mio_initial_trait",oid,source,data.get("initial_trait"),mods)
        trait_map={str(x.get("token")):x for x in _rows(data.get("trait")) if x.get("token") is not None}
        for tid in sorted(sel.traits):
            tr=trait_map.get(tid)
            if tr is None: warnings.append(f"selected MIO trait not found in resolved organization {oid}: {tid}")
            else: self._mio_bonus_blocks("mio_trait",tid,source,tr,mods)
        for pid in sorted(sel.policies):
            rec=self._records.get("mio_policy",{}).get(pid)
            if not rec or not isinstance(rec.get("data"),Mapping): warnings.append(f"selected MIO policy definition not found: {pid}"); continue
            self._mio_bonus_blocks("mio_policy",pid,str(rec.get("source", "")),rec["data"],mods)

    def _mio_bonus_blocks(self, kind, oid, source, data, mods):
        if not isinstance(data,Mapping): return
        for block_key,fam,consumer in (("equipment_bonus","equipment","designer_oracle"),("production_bonus","production","macro_oracle"),("organization_modifier","research","research_oracle")):
            block=data.get(block_key)
            if not isinstance(block,Mapping): continue
            self._extract_mio_mapping(kind,oid,source,block,mods,(block_key,),fam,consumer)

    def _extract_mio_mapping(self, kind, oid, source, data, mods, scope, fam, consumer):
        for k,v in data.items():
            if isinstance(v,bool): continue
            if isinstance(v,(int,float)):
                selector=scope[-1] if len(scope)>1 else None
                mods.append(ModifierPatch(kind,oid,source,None,scope,str(k),"factor",float(v),fam,consumer,selector=selector,note="MIO equipment bonuses remain designer-owned; shared ledger is audit/coordination only" if fam=="equipment" else None))
            elif isinstance(v,Mapping): self._extract_mio_mapping(kind,oid,source,v,mods,scope+(str(k),),fam,consumer)

    def _resolve_mio_org(self, oid, stack=()):
        if oid in self._mio_resolved_cache: return deepcopy(self._mio_resolved_cache[oid])
        rec=self._records.get("mio_organization",{}).get(oid)
        if not rec or not isinstance(rec.get("data"),Mapping) or oid in stack: return {}
        local=rec["data"]; base={}
        inc=local.get("include")
        if isinstance(inc,str): base=self._resolve_mio_org(inc,stack+(oid,))
        result=deepcopy(base)
        for key in (local.get("delete_included_values") or [] if isinstance(local.get("delete_included_values"),list) else [local.get("delete_included_values")]):
            if isinstance(key,str): result.pop(key,None)
        special={"include","delete_included_values","initial_trait","trait","add_trait","remove_trait","override_trait"}
        for k,v in local.items():
            if k not in special: result[k]=deepcopy(v)
        result["initial_trait"]=_merge_mapping(base.get("initial_trait") if isinstance(base.get("initial_trait"),Mapping) else {}, local.get("initial_trait") if isinstance(local.get("initial_trait"),Mapping) else {})
        trait_map={}; order=[]
        def ingest(rows, merge=False):
            for row in _rows(rows):
                tok=row.get("token")
                if tok is None: continue
                tok=str(tok)
                if tok not in order: order.append(tok)
                trait_map[tok]=_merge_mapping(trait_map.get(tok) if merge else {}, row)
        ingest(base.get("trait")); ingest(local.get("trait"),True)
        rem=local.get("remove_trait"); rem=[rem] if isinstance(rem,str) else (rem or [])
        for tok in rem:
            trait_map.pop(str(tok),None)
            if str(tok) in order: order.remove(str(tok))
        ingest(local.get("override_trait"),True); ingest(local.get("add_trait"),True)
        result["trait"]=[trait_map[t] for t in order if t in trait_map]
        self._mio_resolved_cache[oid]=deepcopy(result)
        return result

    @staticmethod
    def _unresolved(kind, oid, source, key, reason, value=None, line=None):
        return {"origin_kind":kind,"origin_id":oid,"source":str(source),"line":line,"key":str(key),"reason":reason,"value":value}
