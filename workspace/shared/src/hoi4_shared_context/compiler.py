from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import json,re
from pathlib import Path
from typing import Any
from .clausewitz import ClausewitzParser, Block, Assignment, Bare, Scalar, scalar, to_python
from .source import open_source, SourceProvider, SourceFile
from .model import CountryStateRequest, CountryState
from .version import GAME_VERSION

_DATE_RE=re.compile(r"^(\d{4})\.(\d{1,2})\.(\d{1,2})$")
_TAG_RE=re.compile(r"^[A-Z0-9]{3}$")
class ContextCompilerError(ValueError): pass

def _as_date(k:str)->date|None:
    m=_DATE_RE.match(k)
    return date(*map(int,m.groups())) if m else None

def _scalars(v)->list[str]:
    if isinstance(v,Scalar): return [str(v.value)]
    if isinstance(v,Block):
        out=[]
        for x in v.items:
            if isinstance(x,Bare) and isinstance(x.value,Scalar): out.append(str(x.value.value))
            elif isinstance(x,Assignment) and isinstance(x.value,Scalar) and x.operator=="=": out.append(str(x.key)) if bool(x.value.value) else None
        return out
    return []

def _num(v,default=0.0):
    x=scalar(v,None)
    try:return float(x)
    except:return default

def _project_id(v):
    s=str(v)
    return s[3:] if s.startswith("sp:") else s

class DlcConditionEvaluator:
    """Evaluate only conditions provably determined by enabled DLCs.

    Returns True/False when fully known; None when game state outside DLCs is needed.
    """
    def __init__(self,enabled_dlcs:set[str]): self.enabled=set(enabled_dlcs)
    def eval(self,v)->bool|None:
        if isinstance(v,Scalar):
            if isinstance(v.value,bool): return v.value
            return None
        if not isinstance(v,Block): return None
        vals=[]
        for st in v.items:
            if isinstance(st,Bare):
                z=self.eval(st.value); vals.append(z)
                continue
            k=st.key.lower(); x=st.value
            if k=="has_dlc": vals.append(str(scalar(x,"")) in self.enabled)
            elif k=="always": vals.append(bool(scalar(x,False)))
            elif k in {"not","nor"}:
                z=self.eval(x); vals.append(None if z is None else not z)
            elif k=="and": vals.append(self._combine(self._children(x),all_mode=True))
            elif k=="or": vals.append(self._combine(self._children(x),all_mode=False))
            else: vals.append(None)
        return self._combine(vals,all_mode=True)
    def _children(self,v):
        if not isinstance(v,Block): return [None]
        return [self.eval(Block((x,))) for x in v.items]
    @staticmethod
    def _combine(vals,all_mode):
        vals=list(vals)
        if all_mode:
            if any(x is False for x in vals): return False
            if vals and all(x is True for x in vals): return True
            return True if not vals else None
        else:
            if any(x is True for x in vals): return True
            if vals and all(x is False for x in vals): return False
            return False if not vals else None

@dataclass
class FocusDef:
    focus_id:str; source:str; block:Block
    @property
    def completion_reward(self):
        x=self.block.getone("completion_reward")
        return x if isinstance(x,Block) else None
    def summary(self):
        def refs(key):
            out=[]
            for b in self.block.getall(key):
                if isinstance(b,Block):
                    for a in b.assignments("focus"):
                        if isinstance(a.value,Scalar): out.append(str(a.value.value))
            return sorted(set(out))
        cost=scalar(self.block.getone("cost"),None)
        cr=self.completion_reward
        return {"id":self.focus_id,"source":self.source,"cost":cost,"prerequisites":refs("prerequisite"),"mutually_exclusive":refs("mutually_exclusive"),"completion_effect_keys":sorted(set(a.key for a in cr.assignments())) if cr else []}

class CountryStateCompiler:
    def __init__(self,hoi4_source:str|Path,compiled_game_data:str|Path|None=None):
        self.source_path=Path(hoi4_source); self.source=open_source(hoi4_source); self.parser=ClausewitzParser()
        self.compiled_path=Path(compiled_game_data) if compiled_game_data else None
        self.compiled=json.loads(self.compiled_path.read_text(encoding="utf-8")) if self.compiled_path else None
        self.tech_years={}
        self.game_data_source_sha=None
        self.base_research_slots=2
        if self.compiled:
            prov=self.compiled.get("provenance",{})
            if str(prov.get("target_game_version"))!=GAME_VERSION: raise ContextCompilerError("compiled game-data version mismatch")
            self.game_data_source_sha=prov.get("source_set_sha256")
            try:
                self.base_research_slots=int(self.compiled.get("defines",{}).get("NCountry",{}).get("BASE_RESEARCH_SLOTS",2))
            except Exception:
                self.base_research_slots=2
            for r in self.compiled.get("records",{}).get("technology",[]):
                data=r.get("data",{})
                if isinstance(data,list):
                    data=next((x for x in reversed(data) if isinstance(x,dict)),{})
                sy=data.get("start_year")
                if isinstance(sy,list): sy=sy[-1] if sy else None
                try: sy=int(sy) if sy is not None else None
                except: sy=None
                self.tech_years[str(r.get("id"))]=sy
        self._country_files=self._load_country_files()
        self._focuses=None
        self._effect_resolver=None
        self._military_characters=None
        self.context_source_sha=self._compute_context_source_hash()
    def _compute_context_source_hash(self):
        h=sha256()
        prefixes=("history/countries/","common/national_focus/","common/ideas/","common/special_projects/","common/country_tags/","common/characters/","common/country_leader/","common/dynamic_modifiers/","events/")
        files=[]
        for p in prefixes: files.extend(self.source.iter_files(p))
        for sf in sorted(files,key=lambda x:x.path):
            h.update(sf.path.encode()); h.update(b"\0"); h.update(sf.sha256.encode()); h.update(b"\n")
        if self.game_data_source_sha: h.update(self.game_data_source_sha.encode())
        return h.hexdigest()
    def _load_country_files(self):
        out={}
        for sf in self.source.iter_files("history/countries/"):
            name=Path(sf.path).name
            tag=name.split(" - ",1)[0].split("-",1)[0].strip().upper()
            if _TAG_RE.match(tag): out[tag]=sf
        return out
    def _focus_catalog(self):
        if self._focuses is not None:return self._focuses
        found={}; dup={}
        def walk(b:Block,source):
            for a in b.assignments():
                if a.key.lower() in {"focus","shared_focus","joint_focus"} and isinstance(a.value,Block):
                    fid=scalar(a.value.getone("id"),None)
                    if fid:
                        fd=FocusDef(str(fid),source,a.value)
                        if fd.focus_id in found: dup.setdefault(fd.focus_id,[found[fd.focus_id].source]).append(source)
                        else: found[fd.focus_id]=fd
                if isinstance(a.value,Block): walk(a.value,source)
        for sf in self.source.iter_files("common/national_focus/"):
            try: walk(self.parser.parse(sf.text()),sf.path)
            except Exception as e: pass
        self._focuses=found; self._focus_duplicates=dup
        return found
    def compile(self,request:CountryStateRequest|dict)->CountryState:
        if isinstance(request,dict): request=CountryStateRequest.from_dict(request)
        if request.country_tag not in self._country_files: raise ContextCompilerError(f"unknown/no country history: {request.country_tag}")
        if request.history_policy not in {"starting_only","scripted_bookmark"}: raise ContextCompilerError("history_policy must be starting_only or scripted_bookmark")
        if request.focus_effect_policy not in {"record_only","apply_supported"}: raise ContextCompilerError("focus_effect_policy must be record_only or apply_supported")
        sf=self._country_files[request.country_tag]
        parse_warning=None
        try:
            ast=self.parser.parse(sf.text())
        except Exception as exc:
            if request.history_policy != "starting_only":
                raise ContextCompilerError(f"country history parse failed for {request.country_tag}: {exc}") from exc
            # Baseline-only fallback is safe when the malformed syntax occurs in a later
            # dated bookmark block: parse only the source prefix preceding the first
            # top-level-looking YYYY.M.D assignment.  This is explicitly warned and
            # never used for scripted_bookmark state.
            lines=sf.text().splitlines()
            cut=None
            for idx,line in enumerate(lines):
                if re.match(r"^\s*\d{4}\.\d{1,2}\.\d{1,2}\s*=",line):
                    cut=idx; break
            if cut is None:
                raise ContextCompilerError(f"country history parse failed for {request.country_tag}: {exc}") from exc
            try:
                ast=self.parser.parse("\n".join(lines[:cut])+"\n")
            except Exception as exc2:
                raise ContextCompilerError(f"country history baseline fallback failed for {request.country_tag}: {exc2}") from exc2
            parse_warning=f"full country-history parse failed; starting-only baseline fallback used before first dated block: {exc}"
        state=CountryState(request.country_tag,request.target_date,request.scenario_start,set(request.enabled_dlcs),self.context_source_sha)
        state.research_slots=self.base_research_slots
        if parse_warning: state.warnings.append(parse_warning)
        ev=DlcConditionEvaluator(state.enabled_dlcs)
        # baseline = all non-date top-level statements; foreign scopes are ignored/unresolved
        baseline_items=[]; dated=[]
        for st in ast.items:
            if isinstance(st,Assignment):
                d=_as_date(st.key)
                if d and isinstance(st.value,Block): dated.append((d,st.value,st.line)); continue
            baseline_items.append(st)
        self._apply_block(Block(tuple(baseline_items)),state,ev,origin=f"history:{sf.path}:baseline")
        state.applied_history_blocks.append("baseline")
        if request.history_policy=="scripted_bookmark":
            for d,b,line in sorted(dated,key=lambda x:x[0]):
                if d <= request.target_date:
                    self._apply_block(b,state,ev,origin=f"history:{sf.path}:{d.isoformat()}@L{line}")
                    state.applied_history_blocks.append(f"{d.isoformat()}@L{line}")
        # explicit focus sequence belongs to user/optimizer strategy state, not inferred history
        focuses=self._focus_catalog()
        for fid in request.overlay.complete_focuses:
            state.completed_focuses.append(fid)
            fd=focuses.get(fid)
            if not fd:
                state.warnings.append(f"unknown focus id in overlay: {fid}"); continue
            report=fd.summary(); report["effect_policy"]=request.focus_effect_policy
            if request.focus_effect_policy=="apply_supported" and fd.completion_reward:
                before=len(state.unresolved_effects)
                self._apply_block(fd.completion_reward,state,ev,origin=f"focus:{fid}",allow_scopes=False)
                report["new_unresolved_effects"]=len(state.unresolved_effects)-before
            state.focus_effect_reports.append(report)
        ov=request.overlay
        state.technologies |= set(ov.add_technologies); state.technologies -= set(ov.remove_technologies)
        state.ideas |= set(ov.add_ideas); state.ideas -= set(ov.remove_ideas)
        state.special_projects |= set(ov.complete_special_projects); state.special_projects -= set(ov.remove_special_projects)
        state.grand_doctrines |= set(ov.add_grand_doctrines); state.subdoctrines |= set(ov.add_subdoctrines)
        state.doctrine_mastery.update(dict(ov.doctrine_mastery))
        if ov.set_research_slots is not None: state.research_slots=ov.set_research_slots
        state.research_slots += ov.research_slots_delta
        state.mio_selection=ov.mio_selection
        state.equipment_stat_factors.update(dict(ov.equipment_stat_factors)); state.equipment_add_stats.update(dict(ov.equipment_add_stats)); state.resource_additions.update(dict(ov.resource_additions))
        state.technology_years={t:self.tech_years.get(t) for t in sorted(state.technologies)}
        unknown=[t for t in state.technologies if self.compiled and t not in self.tech_years]
        if unknown: state.warnings.append(f"{len(unknown)} technology id(s) absent from compiled game data")
        self._materialize_recruited_commanders(state)
        self.refresh_effects(state)
        return state

    def _dlc_evaluator(self, state: CountryState):
        return DlcConditionEvaluator(set(state.enabled_dlcs))

    def refresh_effects(self, state: CountryState) -> CountryState:
        """Rebuild typed effects after a supported state mutation.

        This is used both at compile time and by the scheduled-country-event
        runtime.  It deliberately reuses the authoritative resolver instead of
        attempting to patch modifier ledgers incrementally.
        """
        from .effects import ScriptedEffectModifierResolver
        if self._effect_resolver is None:
            self._effect_resolver=ScriptedEffectModifierResolver(self)
        resolver=self._effect_resolver
        for _ in range(4):
            er=resolver.resolve_country_state(state)
            changed=False
            for patch in er.state_effects:
                if patch.origin_kind != "special_project" or not patch.deterministic:
                    continue
                if patch.effect == "set_technology" and isinstance(patch.payload,dict):
                    for tech,val in patch.payload.items():
                        before=tech in state.technologies
                        if isinstance(val,(int,float,bool)) and bool(val): state.technologies.add(str(tech))
                        elif isinstance(val,(int,float,bool)): state.technologies.discard(str(tech))
                        changed = changed or (before != (str(tech) in state.technologies))
                elif patch.effect == "complete_special_project":
                    vals=[]
                    if isinstance(patch.payload,str): vals=[patch.payload]
                    elif isinstance(patch.payload,dict):
                        q=patch.payload.get("project")
                        if q is not None: vals=[q]
                    for q in vals:
                        q=_project_id(q); before=q in state.special_projects; state.special_projects.add(q); changed=changed or not before
                elif patch.effect == "set_grand_doctrine":
                    vals=[patch.payload] if isinstance(patch.payload,str) else []
                    for q in vals:
                        before=q in state.grand_doctrines; state.grand_doctrines.add(q); changed=changed or not before
                elif patch.effect == "set_sub_doctrine":
                    vals=[patch.payload] if isinstance(patch.payload,str) else []
                    for q in vals:
                        before=q in state.subdoctrines; state.subdoctrines.add(q); changed=changed or not before
            if not changed: break
        er=resolver.resolve_country_state(state)
        state.technology_years={t:self.tech_years.get(t) for t in sorted(state.technologies)}
        state.modifier_patches=[x.to_dict() for x in er.modifiers]
        state.research_bonus_patches=[x.to_dict() for x in er.research_bonuses]
        state.state_effect_patches=[x.to_dict() for x in er.state_effects]
        state.resolver_unresolved_effects=[dict(x) for x in er.unresolved]
        state.effect_warnings=list(er.warnings)
        families={}; consumers={}
        for x in er.modifiers:
            families[x.family]=families.get(x.family,0)+1
            consumers[x.consumer]=consumers.get(x.consumer,0)+1
        state.effect_summary={
            "modifier_patches":len(er.modifiers),
            "research_bonus_patches":len(er.research_bonuses),
            "state_effect_patches":len(er.state_effects),
            "resolver_unresolved":len(er.unresolved),
            "modifier_families":dict(sorted(families.items())),
            "modifier_consumers":dict(sorted(consumers.items())),
        }
        return state

    @staticmethod
    def _commander_profile(character_id: str, role: str, block: Block, source: str, line: int | None) -> dict[str,Any]:
        def nums(key):
            q=scalar(block.getone(key),None)
            if isinstance(q,(int,float)) and not isinstance(q,bool): return int(q) if float(q).is_integer() else float(q)
            return None
        traits=[]
        tv=block.getone("traits")
        if isinstance(tv,Block):
            for x in tv.items:
                if isinstance(x,Bare) and isinstance(x.value,Scalar): traits.append(str(x.value.value))
        out={"character_id":character_id,"role":role,"source":source,"source_line":line,"traits":sorted(set(traits))}
        for key in ("skill","attack_skill","defense_skill","planning_skill","logistics_skill","maneuvering_skill","coordination_skill","legacy_id"):
            q=nums(key)
            if q is not None: out[key]=q
        return out

    def _military_character_catalog(self):
        if self._military_characters is not None: return self._military_characters
        out:dict[str,list[dict[str,Any]]]={}
        roles={"corps_commander","field_marshal","navy_leader"}
        for sf in self.source.iter_files("common/characters/"):
            try: ast=self.parser.parse(sf.text())
            except Exception: continue
            for wrap in ast.getall("characters"):
                if not isinstance(wrap,Block): continue
                for ca in wrap.assignments():
                    if not isinstance(ca.value,Block): continue
                    cid=ca.key
                    for st in ca.value.assignments():
                        if st.key in roles and isinstance(st.value,Block):
                            out.setdefault(cid,[]).append({"profile":self._commander_profile(cid,st.key,st.value,sf.path,st.line),"instance_allowed":None})
                        elif st.key=="instance" and isinstance(st.value,Block):
                            iallowed=st.value.getone("allowed")
                            for inner in st.value.assignments():
                                if inner.key in roles and isinstance(inner.value,Block):
                                    out.setdefault(cid,[]).append({"profile":self._commander_profile(cid,inner.key,inner.value,sf.path,inner.line),"instance_allowed":iallowed})
        self._military_characters=out
        return out

    def _materialize_recruited_commanders(self, state: CountryState):
        cat=self._military_character_catalog(); ev=DlcConditionEvaluator(set(state.enabled_dlcs)); rows=list(state.commander_profiles)
        for cid in sorted(state.recruited_characters):
            candidates=cat.get(cid,())
            if not candidates: continue
            evaluated=[]
            for c in candidates:
                cond=c.get("instance_allowed"); z=ev.eval(cond) if cond is not None else True
                if z is not False: evaluated.append((c,z))
            true_rows=[c for c,z in evaluated if z is True]
            chosen=true_rows if true_rows else [c for c,z in evaluated]
            # Keep distinct simultaneous military roles (e.g. no accidental advisor mixing),
            # but fail closed on multiple unresolved variants of the same role.
            by_role={}
            for c in chosen: by_role.setdefault(c["profile"]["role"],[]).append(c["profile"])
            for role, profs in sorted(by_role.items()):
                unique={json.dumps(x,sort_keys=True):x for x in profs}
                if len(unique)==1: rows.append(next(iter(unique.values())))
                else:
                    state.unresolved_effects.append({"origin":f"character:{cid}","key":role,"line":None,"reason":"multiple_commander_instances_not_disambiguated","value":list(unique.values())})
        state.commander_profiles=sorted(rows,key=lambda x:(x.get("role",""),x.get("character_id","")))

    def _apply_block(self,b:Block,s:CountryState,ev:DlcConditionEvaluator,origin:str,allow_scopes=True):
        i=0
        while i<len(b.items):
            st=b.items[i]; i+=1
            if isinstance(st,Bare): continue
            k=st.key; kl=k.lower(); v=st.value
            # deterministic if/else only when its limit is DLC-only
            if kl in {"if","if_"} and isinstance(v,Block):
                lim=v.getone("limit"); cond=ev.eval(lim) if lim is not None else None
                then_items=[x for x in v.items if not (isinstance(x,Assignment) and x.key.lower() in {"limit","else"})]
                els=v.getone("else")
                if cond is True: self._apply_block(Block(tuple(then_items)),s,ev,origin+":if",allow_scopes)
                elif cond is False and isinstance(els,Block): self._apply_block(els,s,ev,origin+":else",allow_scopes)
                elif cond is None: s.unresolved_effects.append({"origin":origin,"key":k,"line":st.line,"reason":"condition_requires_non_DLC_state"})
                continue
            if kl=="set_technology" and isinstance(v,Block):
                for a in v.assignments():
                    val=scalar(a.value,0)
                    if isinstance(val,(int,float)) and val>0:s.technologies.add(a.key)
                    elif val in (False,0): s.technologies.discard(a.key)
                continue
            if kl in {"add_ideas","add_idea"}:
                s.ideas.update(_scalars(v)); continue
            if kl in {"remove_ideas","remove_idea"}:
                s.ideas.difference_update(_scalars(v)); continue
            if kl=="complete_national_focus":
                for x in _scalars(v):
                    if x not in s.completed_focuses:s.completed_focuses.append(x)
                continue
            if kl=="set_grand_doctrine": s.grand_doctrines.update(_scalars(v)); continue
            if kl=="set_sub_doctrine": s.subdoctrines.update(_scalars(v)); continue
            if kl=="add_mastery" and isinstance(v,Block):
                d=str(scalar(v.getone("sub_doctrine"),"")); a=_num(v.getone("amount"),0)
                if d:s.doctrine_mastery[d]=s.doctrine_mastery.get(d,0)+a
                continue
            if kl=="complete_special_project" and isinstance(v,Block):
                p=scalar(v.getone("project"),None)
                if p:s.special_projects.add(_project_id(p))
                continue
            if kl=="set_research_slots": s.research_slots=int(_num(v,0)); continue
            if kl=="add_research_slot": s.research_slots+=int(_num(v,1) or 1); continue
            if kl=="set_stability": s.stability=_num(v); continue
            if kl=="add_stability": s.stability=(s.stability or 0)+_num(v); continue
            if kl=="set_war_support": s.war_support=_num(v); continue
            if kl=="add_war_support": s.war_support=(s.war_support or 0)+_num(v); continue
            if kl=="add_political_power": s.political_power+=_num(v); continue
            if kl=="add_command_power": s.command_power+=_num(v); continue
            if kl=="set_convoys": s.convoys=int(_num(v)); continue
            if kl=="capital": s.capital=int(_num(v)); continue
            if kl=="set_capital":
                z=scalar(v,None)
                if z is None and isinstance(v,Block): z=scalar(v.getone("state"),None)
                try: s.capital=int(float(z))
                except (TypeError,ValueError): s.unresolved_effects.append({"origin":origin,"key":k,"line":st.line,"reason":"unsupported_set_capital_shape","value":to_python(v) if isinstance(v,(Block,Scalar)) else None})
                continue
            if kl in {"oob","set_oob","set_naval_oob","set_air_oob"}:
                z=scalar(v,None)
                if z is not None:s.oob_refs["set_oob" if kl=="oob" else kl]=str(z)
                continue
            if kl in {"set_global_flag","set_country_flag"}:
                if isinstance(v,Scalar): s.flags.add(str(v.value))
                elif isinstance(v,Block):
                    f=scalar(v.getone("flag"),None)
                    if f:s.flags.add(str(f))
                continue
            if kl in {"clr_global_flag","clr_country_flag"}:
                if isinstance(v,Scalar):s.flags.discard(str(v.value))
                continue
            if kl=="set_variable" and isinstance(v,Block):
                n=scalar(v.getone("var"),None); val=scalar(v.getone("value"),None)
                if n is not None and isinstance(val,(int,float)):
                    s.variables[str(n)]=float(val); continue
                direct=[]
                for a in v.assignments():
                    q=scalar(a.value,None)
                    if a.key.lower() not in {"var","value"} and isinstance(q,(int,float)) and not isinstance(q,bool): direct.append((a.key,float(q)))
                if direct:
                    for name,q in direct: s.variables[str(name)]=q
                else:s.unresolved_effects.append({"origin":origin,"key":k,"line":st.line,"reason":"unsupported_variable_shape","value":to_python(v)})
                continue
            if kl=="add_dynamic_modifier" and isinstance(v,Block):
                mid=scalar(v.getone("modifier"),None)
                if mid is not None: s.dynamic_modifiers.add(str(mid))
                else: s.unresolved_effects.append({"origin":origin,"key":k,"line":st.line,"reason":"missing_dynamic_modifier_id","value":to_python(v)})
                continue
            if kl=="remove_dynamic_modifier":
                mid=scalar(v,None)
                if mid is None and isinstance(v,Block): mid=scalar(v.getone("modifier"),None)
                if mid is not None: s.dynamic_modifiers.discard(str(mid))
                continue
            if kl=="recruit_character":
                z=scalar(v,None)
                if z is not None: s.recruited_characters.add(str(z))
                continue
            if kl in {"create_corps_commander","create_field_marshal","create_navy_leader"} and isinstance(v,Block):
                role={"create_corps_commander":"corps_commander","create_field_marshal":"field_marshal","create_navy_leader":"navy_leader"}[kl]
                name=str(scalar(v.getone("name"),f"history_commander_L{st.line}"))
                pid=f"history:{s.country_tag}:{name}:{st.line}"
                s.commander_profiles.append(self._commander_profile(pid,role,v,origin,st.line)); continue
            if kl=="country_event":
                from .country_events import make_schedule
                eid=None; days=0; random_days=0
                if isinstance(v,Scalar): eid=str(v.value)
                elif isinstance(v,Block):
                    unsupported=[a.key for a in v.assignments() if a.key.lower() not in {"id","days","random_days"}]
                    if unsupported:
                        s.unresolved_effects.append({"origin":origin,"key":k,"line":st.line,"reason":"unsupported_country_event_schedule_shape","unsupported_keys":sorted(set(unsupported)),"value":to_python(v)}); continue
                    q=scalar(v.getone("id"),None); eid=str(q) if q is not None else None
                    days=int(_num(v.getone("days"),0)); random_days=int(_num(v.getone("random_days"),0))
                if eid:
                    s.scheduled_country_events.append(make_schedule(event_id=eid,base_date=s.scenario_start,days=days,random_days=random_days,source=origin,line=st.line,origin=origin,ordinal=s.event_schedule_sequence)); s.event_schedule_sequence+=1
                else: s.unresolved_effects.append({"origin":origin,"key":k,"line":st.line,"reason":"country_event_missing_id","value":to_python(v)})
                continue
            if kl=="random_list" and isinstance(v,Block):
                choices=[]
                for a in v.assignments():
                    try: weight=float(a.key)
                    except Exception: continue
                    if weight>0 and isinstance(a.value,Block): choices.append((weight,a.value,a.line))
                # A single positive branch is deterministic regardless of weight.
                if len(choices)==1:
                    self._apply_block(choices[0][1],s,ev,origin+f":random_list@L{choices[0][2]}",allow_scopes); continue
                s.unresolved_effects.append({"origin":origin,"key":k,"line":st.line,"reason":"stochastic_random_list_requires_runtime","value":to_python(v)}); continue
            if k.upper()==s.country_tag and isinstance(v,Block) and allow_scopes:
                self._apply_block(v,s,ev,origin+f":scope:{k.upper()}",allow_scopes); continue
            # State scopes preserve deterministic starting state dynamic modifiers.
            if k.isdigit() and isinstance(v,Block) and allow_scopes:
                sid=int(k)
                for inner in v.assignments():
                    ik=inner.key.lower(); iv=inner.value
                    if ik=="add_dynamic_modifier" and isinstance(iv,Block):
                        mid=scalar(iv.getone("modifier"),None)
                        if mid is not None: s.state_dynamic_modifiers.setdefault(sid,set()).add(str(mid))
                        else: s.unresolved_effects.append({"origin":origin,"key":inner.key,"line":inner.line,"reason":"missing_state_dynamic_modifier_id","state_id":sid,"value":to_python(iv)})
                    elif ik=="remove_dynamic_modifier":
                        mid=scalar(iv,None)
                        if mid is None and isinstance(iv,Block): mid=scalar(iv.getone("modifier"),None)
                        if mid is not None: s.state_dynamic_modifiers.setdefault(sid,set()).discard(str(mid))
                    else:
                        s.unresolved_effects.append({"origin":origin,"key":inner.key,"line":inner.line,"reason":"unsupported_state_scope_effect","state_id":sid,"value":to_python(iv) if isinstance(iv,(Block,Scalar)) else None})
                continue
            # Scopes and economic/diplomatic effects are intentionally retained as unresolved.
            if _TAG_RE.match(k.upper()) or k.isdigit():
                if allow_scopes: continue
            # Noise that does not change the reusable capability state is not treated as fatal.
            if kl in {"starting_train_buffer","set_politics","set_popularities","promote_character","retire_character","give_guarantee","give_military_access","add_to_faction","create_faction_from_template","set_autonomy","puppet","add_to_tech_sharing_group","add_breakthrough_progress","set_naval_oob","set_air_oob","set_oob"}:
                continue
            # Nested random/state effects, construction, research bonuses, XP etc. are for future macro/state resolvers.
            s.unresolved_effects.append({"origin":origin,"key":k,"line":st.line,"reason":"unsupported_effect","value":to_python(v) if isinstance(v,(Block,Scalar)) else None})
