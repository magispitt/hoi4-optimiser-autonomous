from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import date
from hashlib import sha256
import json
from typing import Any, Mapping
from .version import GAME_VERSION, SCHEMA_VERSION

def _hash(prefix:str,obj)->str:
    s=json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False)
    return f"{prefix}-"+sha256(s.encode()).hexdigest()[:24]
def _d(v)->date:
    if isinstance(v,date): return v
    s=str(v).replace(".","-")
    parts=[int(x) for x in s.split("-")]
    if len(parts)==1:return date(parts[0],1,1)
    if len(parts)==2:return date(parts[0],parts[1],1)
    return date(*parts[:3])
@dataclass(frozen=True,slots=True)
class MioSelection:
    organization_id:str
    traits:frozenset[str]=frozenset()
    policies:frozenset[str]=frozenset()
    @classmethod
    def from_dict(cls,d): return cls(str(d["organization_id"]),frozenset(map(str,d.get("traits",()))),frozenset(map(str,d.get("policies",()))))
    def to_dict(self): return {"organization_id":self.organization_id,"traits":sorted(self.traits),"policies":sorted(self.policies)}
@dataclass(frozen=True,slots=True)
class StrategyOverlay:
    add_technologies:frozenset[str]=frozenset(); remove_technologies:frozenset[str]=frozenset()
    complete_focuses:tuple[str,...]=(); add_ideas:frozenset[str]=frozenset(); remove_ideas:frozenset[str]=frozenset()
    complete_special_projects:frozenset[str]=frozenset(); remove_special_projects:frozenset[str]=frozenset()
    add_grand_doctrines:frozenset[str]=frozenset(); add_subdoctrines:frozenset[str]=frozenset()
    mio_selection:MioSelection|None=None
    equipment_stat_factors:tuple[tuple[str,float],...]=(); equipment_add_stats:tuple[tuple[str,float],...]=(); resource_additions:tuple[tuple[str,float],...]=()
    set_research_slots:int|None=None; research_slots_delta:int=0
    doctrine_mastery:tuple[tuple[str,float],...]=()
    @classmethod
    def from_dict(cls,d):
        def fs(k): return frozenset(map(str,d.get(k,()) or ()))
        def pairs(k): return tuple(sorted((str(a),float(b)) for a,b in dict(d.get(k,{}) or {}).items()))
        m=d.get("mio_selection")
        return cls(fs("add_technologies"),fs("remove_technologies"),tuple(map(str,d.get("complete_focuses",()) or ())),fs("add_ideas"),fs("remove_ideas"),fs("complete_special_projects"),fs("remove_special_projects"),fs("add_grand_doctrines"),fs("add_subdoctrines"),MioSelection.from_dict(m) if m else None,pairs("equipment_stat_factors"),pairs("equipment_add_stats"),pairs("resource_additions"),int(d["set_research_slots"]) if d.get("set_research_slots") is not None else None,int(d.get("research_slots_delta",0)),pairs("doctrine_mastery"))
    def to_dict(self):
        return {"add_technologies":sorted(self.add_technologies),"remove_technologies":sorted(self.remove_technologies),"complete_focuses":list(self.complete_focuses),"add_ideas":sorted(self.add_ideas),"remove_ideas":sorted(self.remove_ideas),"complete_special_projects":sorted(self.complete_special_projects),"remove_special_projects":sorted(self.remove_special_projects),"add_grand_doctrines":sorted(self.add_grand_doctrines),"add_subdoctrines":sorted(self.add_subdoctrines),"mio_selection":self.mio_selection.to_dict() if self.mio_selection else None,"equipment_stat_factors":dict(self.equipment_stat_factors),"equipment_add_stats":dict(self.equipment_add_stats),"resource_additions":dict(self.resource_additions),"set_research_slots":self.set_research_slots,"research_slots_delta":self.research_slots_delta,"doctrine_mastery":dict(self.doctrine_mastery)}
@dataclass(frozen=True,slots=True)
class CountryStateRequest:
    country_tag:str; target_date:date=date(1936,1,1); scenario_start:date=date(1936,1,1)
    enabled_dlcs:frozenset[str]=frozenset(); history_policy:str="starting_only"; focus_effect_policy:str="record_only"
    overlay:StrategyOverlay=StrategyOverlay()
    @classmethod
    def from_dict(cls,d):
        return cls(str(d["country_tag"]).upper(),_d(d.get("target_date","1936-01-01")),_d(d.get("scenario_start","1936-01-01")),frozenset(map(str,d.get("enabled_dlcs",()) or ())),str(d.get("history_policy","starting_only")),str(d.get("focus_effect_policy","record_only")),StrategyOverlay.from_dict(d.get("overlay",{}) or {}))
    def to_dict(self): return {"country_tag":self.country_tag,"target_date":self.target_date.isoformat(),"scenario_start":self.scenario_start.isoformat(),"enabled_dlcs":sorted(self.enabled_dlcs),"history_policy":self.history_policy,"focus_effect_policy":self.focus_effect_policy,"overlay":self.overlay.to_dict()}
@dataclass(slots=True)
class CountryState:
    country_tag:str; target_date:date; scenario_start:date; enabled_dlcs:set[str]; source_set_sha256:str
    technologies:set[str]=field(default_factory=set); ideas:set[str]=field(default_factory=set); completed_focuses:list[str]=field(default_factory=list)
    grand_doctrines:set[str]=field(default_factory=set); subdoctrines:set[str]=field(default_factory=set); doctrine_mastery:dict[str,float]=field(default_factory=dict)
    special_projects:set[str]=field(default_factory=set); research_slots:int=0; stability:float|None=None; war_support:float|None=None; political_power:float=0.; command_power:float=0.; convoys:int|None=None; capital:int|None=None
    oob_refs:dict[str,str]=field(default_factory=dict); flags:set[str]=field(default_factory=set); variables:dict[str,float]=field(default_factory=dict)
    dynamic_modifiers:set[str]=field(default_factory=set); state_dynamic_modifiers:dict[int,set[str]]=field(default_factory=dict); recruited_characters:set[str]=field(default_factory=set)
    commander_profiles:list[dict[str,Any]]=field(default_factory=list); scheduled_country_events:list[dict[str,Any]]=field(default_factory=list); timed_ideas:dict[str,str]=field(default_factory=dict); event_schedule_sequence:int=0
    mio_selection:MioSelection|None=None; equipment_stat_factors:dict[str,float]=field(default_factory=dict); equipment_add_stats:dict[str,float]=field(default_factory=dict); resource_additions:dict[str,float]=field(default_factory=dict)
    unresolved_effects:list[dict[str,Any]]=field(default_factory=list); warnings:list[str]=field(default_factory=list); applied_history_blocks:list[str]=field(default_factory=list); focus_effect_reports:list[dict[str,Any]]=field(default_factory=list)
    technology_years:dict[str,int|None]=field(default_factory=dict)
    modifier_patches:list[dict[str,Any]]=field(default_factory=list); research_bonus_patches:list[dict[str,Any]]=field(default_factory=list); state_effect_patches:list[dict[str,Any]]=field(default_factory=list)
    resolver_unresolved_effects:list[dict[str,Any]]=field(default_factory=list); effect_warnings:list[str]=field(default_factory=list); effect_summary:dict[str,Any]=field(default_factory=dict)
    @classmethod
    def from_dict(cls,d):
        state=cls(str(d["country_tag"]).upper(),_d(d.get("target_date","1936-01-01")),_d(d.get("scenario_start","1936-01-01")),set(map(str,d.get("enabled_dlcs",()) or ())),str(d.get("source_set_sha256","")))
        state.technologies=set(map(str,d.get("technologies",()) or ())); state.ideas=set(map(str,d.get("ideas",()) or ())); state.completed_focuses=list(map(str,d.get("completed_focuses",()) or ()))
        state.grand_doctrines=set(map(str,d.get("grand_doctrines",()) or ())); state.subdoctrines=set(map(str,d.get("subdoctrines",()) or ())); state.doctrine_mastery={str(k):float(v) for k,v in dict(d.get("doctrine_mastery",{}) or {}).items()}
        state.special_projects=set(map(str,d.get("special_projects",()) or ())); state.research_slots=int(d.get("research_slots",0) or 0); state.stability=d.get("stability"); state.war_support=d.get("war_support"); state.political_power=float(d.get("political_power",0) or 0); state.command_power=float(d.get("command_power",0) or 0); state.convoys=d.get("convoys"); state.capital=d.get("capital")
        state.oob_refs={str(k):str(v) for k,v in dict(d.get("oob_refs",{}) or {}).items()}; state.flags=set(map(str,d.get("flags",()) or ())); state.variables={str(k):float(v) for k,v in dict(d.get("variables",{}) or {}).items()}
        state.dynamic_modifiers=set(map(str,d.get("dynamic_modifiers",()) or ())); state.state_dynamic_modifiers={int(k):set(map(str,v or ())) for k,v in dict(d.get("state_dynamic_modifiers",{}) or {}).items()}; state.recruited_characters=set(map(str,d.get("recruited_characters",()) or ()))
        state.commander_profiles=[dict(x) for x in d.get("commander_profiles",()) or ()]; state.scheduled_country_events=[dict(x) for x in d.get("scheduled_country_events",()) or ()]; state.timed_ideas={str(k):str(v) for k,v in dict(d.get("timed_ideas",{}) or {}).items()}; state.event_schedule_sequence=int(d.get("event_schedule_sequence",len(state.scheduled_country_events)) or 0)
        m=d.get("mio_selection"); state.mio_selection=MioSelection.from_dict(m) if m else None; state.equipment_stat_factors={str(k):float(v) for k,v in dict(d.get("equipment_stat_factors",{}) or {}).items()}; state.equipment_add_stats={str(k):float(v) for k,v in dict(d.get("equipment_add_stats",{}) or {}).items()}; state.resource_additions={str(k):float(v) for k,v in dict(d.get("resource_additions",{}) or {}).items()}
        state.technology_years={str(k):(int(v) if v is not None else None) for k,v in dict(d.get("technology_years",{}) or {}).items()}; state.applied_history_blocks=list(d.get("applied_history_blocks",()) or ()); state.focus_effect_reports=[dict(x) for x in d.get("focus_effect_reports",()) or ()]; state.unresolved_effects=[dict(x) for x in d.get("unresolved_effects",()) or ()]; state.warnings=list(map(str,d.get("warnings",()) or ()))
        state.modifier_patches=[dict(x) for x in d.get("modifier_patches",()) or ()]; state.research_bonus_patches=[dict(x) for x in d.get("research_bonus_patches",()) or ()]; state.state_effect_patches=[dict(x) for x in d.get("state_effect_patches",()) or ()]; state.resolver_unresolved_effects=[dict(x) for x in d.get("resolver_unresolved_effects",()) or ()]; state.effect_warnings=list(map(str,d.get("effect_warnings",()) or ())); state.effect_summary=dict(d.get("effect_summary",{}) or {})
        return state
    def commander_context(self):
        return {"schema_version":SCHEMA_VERSION,"game_version":GAME_VERSION,"country_tag":self.country_tag,"source_set_sha256":self.source_set_sha256,"oob_refs":dict(sorted(self.oob_refs.items())),"commanders":[dict(x) for x in self.commander_profiles],"fingerprint":_hash("commanders",{"country_tag":self.country_tag,"oob_refs":self.oob_refs,"commanders":self.commander_profiles})}

    @property
    def fingerprint(self): return _hash("countryctx",self.to_dict(include_fingerprint=False))
    def to_dict(self,include_fingerprint=True):
        d={"schema_version":SCHEMA_VERSION,"game_version":GAME_VERSION,"country_tag":self.country_tag,"target_date":self.target_date.isoformat(),"scenario_start":self.scenario_start.isoformat(),"enabled_dlcs":sorted(self.enabled_dlcs),"source_set_sha256":self.source_set_sha256,"technologies":sorted(self.technologies),"ideas":sorted(self.ideas),"completed_focuses":list(self.completed_focuses),"grand_doctrines":sorted(self.grand_doctrines),"subdoctrines":sorted(self.subdoctrines),"doctrine_mastery":dict(sorted(self.doctrine_mastery.items())),"special_projects":sorted(self.special_projects),"research_slots":self.research_slots,"stability":self.stability,"war_support":self.war_support,"political_power":self.political_power,"command_power":self.command_power,"convoys":self.convoys,"capital":self.capital,"oob_refs":dict(sorted(self.oob_refs.items())),"flags":sorted(self.flags),"variables":dict(sorted(self.variables.items())),"dynamic_modifiers":sorted(self.dynamic_modifiers),"state_dynamic_modifiers":{str(k):sorted(v) for k,v in sorted(self.state_dynamic_modifiers.items())},"recruited_characters":sorted(self.recruited_characters),"commander_profiles":[dict(x) for x in self.commander_profiles],"scheduled_country_events":[dict(x) for x in self.scheduled_country_events],"timed_ideas":dict(sorted(self.timed_ideas.items())),"event_schedule_sequence":self.event_schedule_sequence,"mio_selection":self.mio_selection.to_dict() if self.mio_selection else None,"equipment_stat_factors":dict(sorted(self.equipment_stat_factors.items())),"equipment_add_stats":dict(sorted(self.equipment_add_stats.items())),"resource_additions":dict(sorted(self.resource_additions.items())),"technology_years":dict(sorted(self.technology_years.items())),"applied_history_blocks":list(self.applied_history_blocks),"focus_effect_reports":list(self.focus_effect_reports),"unresolved_effects":list(self.unresolved_effects),"warnings":list(self.warnings),"modifier_patches":list(self.modifier_patches),"research_bonus_patches":list(self.research_bonus_patches),"state_effect_patches":list(self.state_effect_patches),"resolver_unresolved_effects":list(self.resolver_unresolved_effects),"effect_warnings":list(self.effect_warnings),"effect_summary":dict(self.effect_summary)}
        if include_fingerprint:d["fingerprint"]=self.fingerprint
        return d
    def effects_dict(self):
        return {"schema_version":SCHEMA_VERSION,"game_version":GAME_VERSION,"country_tag":self.country_tag,"target_date":self.target_date.isoformat(),"source_set_sha256":self.source_set_sha256,"fingerprint":self.fingerprint,"modifier_patches":list(self.modifier_patches),"research_bonus_patches":list(self.research_bonus_patches),"state_effect_patches":list(self.state_effect_patches),"resolver_unresolved_effects":list(self.resolver_unresolved_effects),"effect_warnings":list(self.effect_warnings),"effect_summary":dict(self.effect_summary)}
    def air_designer_context(self):
        m=self.mio_selection
        return {"game_version":GAME_VERSION,"enabled_dlcs":sorted(self.enabled_dlcs),"technologies":sorted(self.technologies),"completed_special_projects":sorted(self.special_projects),"explicitly_unlocked_modules":[],"explicitly_unlocked_airframes":[],"mio_organization_id":m.organization_id if m else None,"mio_traits":sorted(m.traits) if m else [],"mio_policies":sorted(m.policies) if m else [],"equipment_stat_factors":dict(self.equipment_stat_factors),"equipment_add_stats":dict(self.equipment_add_stats),"resource_additions":dict(self.resource_additions)}
    def tank_designer_context(self):
        m=self.mio_selection
        return {"game_version":GAME_VERSION,"date":self.target_date.isoformat(),"country_tag":self.country_tag,"technologies":sorted(self.technologies),"enabled_dlcs":sorted(self.enabled_dlcs),"ideas":sorted(self.ideas),"unlocked_equipment":[],"unlocked_modules":[],"mio_organization_id":m.organization_id if m else None,"mio_traits":sorted(m.traits) if m else [],"mio_policies":sorted(m.policies) if m else [],"flags":sorted(self.flags),"equipment_stat_factors":dict(self.equipment_stat_factors),"equipment_add_stats":dict(self.equipment_add_stats),"resource_additions":dict(self.resource_additions)}
    def land_battalion_context(self):
        return {"game_version":GAME_VERSION,"technologies":sorted(self.technologies),"doctrines":sorted(self.grand_doctrines|self.subdoctrines),"direct_stat_additions":{},"equipment_stat_factors":dict(self.equipment_stat_factors),"division_stat_modifiers":{},"terrain_modifiers":{}}
    def division_legality_context(self):
        return {"technologies":sorted(self.technologies),"enabled_dlcs":sorted(self.enabled_dlcs),"enabled_subunits":[],"disabled_subunits":[]}
