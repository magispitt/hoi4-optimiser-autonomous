

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, asdict
from datetime import date, timedelta
from typing import Any, Mapping, Iterable
import math

from .model import CampaignAction, CampaignModelError, BoundaryRecord, parse_date

PP_ARITHMETIC_STATUS = "SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING"
FOCUS_ARITHMETIC_STATUS = "SOURCE_BACKED_SCRIPT_ARITHMETIC"


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CampaignModelError(f"{name} must be numeric")
    out = float(value)
    if not math.isfinite(out):
        raise CampaignModelError(f"{name} must be finite")
    return out


def _cmp(lhs: Any, op: str, rhs: Any) -> bool | None:
    try:
        return {">": lhs > rhs, ">=": lhs >= rhs, "<": lhs < rhs, "<=": lhs <= rhs,
                "=": lhs == rhs, "==": lhs == rhs, "!=": lhs != rhs}[op]
    except Exception:
        return None


@dataclass(frozen=True, slots=True)
class LawSpec:
    idea_id: str
    group: str
    source: str
    cost: float | None
    default: bool
    block: Any


class DecisionSpec:
    def __init__(self, decision_id, source, cost, days_remove, block):
        self.decision_id=str(decision_id); self.source=str(source); self.cost=float(cost); self.days_remove=None if days_remove is None else int(days_remove); self.block=block


@dataclass(frozen=True, slots=True)
class FocusEvent:
    focus_id: str
    action_id: str
    start_date: str
    completion_date: str
    cost_points: float
    days: int
    status: str = "COMPLETED"
    def to_dict(self): return asdict(self)


@dataclass(frozen=True, slots=True)
class PoliticalEvent:
    action_id: str
    date: str
    action_type: str
    item_id: str
    base_cost: float
    effective_cost: float
    pp_before: float
    pp_after: float
    status: str
    def to_dict(self): return asdict(self)


def _strategic_scripted_trigger_catalog(shared: Any) -> dict[str, Any]:
    """Compile no-argument scripted-trigger bodies once per Shared bridge.

    Bodies are still evaluated by ``StrategicConditionEvaluator`` and therefore
    remain fail-closed when their inner mechanics cannot be proven from represented
    state.  Expansion is useful when an unrelated country-specific trigger can be
    proven false early, so it does not contaminate an enclosing ``if`` gate with
    UNKNOWN.
    """
    cached = getattr(shared, "_strategic_scripted_trigger_catalog_cache", None)
    if cached is not None:
        return cached
    from hoi4_shared_context.clausewitz import Block
    out: dict[str, Any] = {}
    compiler = getattr(shared, "country_compiler", None)
    if compiler is None:
        return out
    for sf in compiler.source.iter_files("common/scripted_triggers/"):
        try:
            ast = compiler.parser.parse(sf.text())
        except Exception:
            continue
        for row in ast.assignments():
            if isinstance(row.value, Block):
                out.setdefault(str(row.key).lower(), row.value)
    setattr(shared, "_strategic_scripted_trigger_catalog_cache", out)
    return out


class StrategicConditionEvaluator:
    """Fail-closed condition evaluator for strategic action legality.

    It covers the subset needed for focus/law/advisor gates that can be proved
    from CountryState plus explicit campaign-world state. Unknown map/faction/
    target/character/event conditions remain None.
    """
    def __init__(self, *, country: Mapping[str, Any], world: Mapping[str, Any], shared, scripted_triggers: Mapping[str, Any] | None = None):
        self.country = country
        self.world = world
        self.shared = shared
        self.scripted_triggers = dict(scripted_triggers or _strategic_scripted_trigger_catalog(shared))
        self._scripted_trigger_stack: set[str] = set()
        from hoi4_shared_context.clausewitz import Block, Scalar, Bare, Assignment
        from hoi4_shared_context.compiler import scalar
        self.Block=Block; self.Scalar=Scalar; self.Bare=Bare; self.Assignment=Assignment; self.scalar=scalar

    @staticmethod
    def _and(vals: Iterable[bool | None]) -> bool | None:
        vals=list(vals)
        if any(x is False for x in vals): return False
        if vals and all(x is True for x in vals): return True
        return True if not vals else None

    @staticmethod
    def _or(vals: Iterable[bool | None]) -> bool | None:
        vals=list(vals)
        if any(x is True for x in vals): return True
        if vals and all(x is False for x in vals): return False
        return False if not vals else None

    def eval(self, value: Any) -> bool | None:
        if value is None: return True
        if isinstance(value,self.Scalar):
            return value.value if isinstance(value.value,bool) else None
        if not isinstance(value,self.Block): return None
        vals=[]
        for st in value.items:
            if isinstance(st,self.Bare): vals.append(self.eval(st.value))
            else: vals.append(self._assignment(st))
        return self._and(vals)

    def _assignment(self, st) -> bool | None:
        k=st.key.lower(); v=st.value; s=self.country; w=self.world; scalar=self.scalar
        if k in {"if","if_","else_if"} and isinstance(v,self.Block):
            lim=v.getone("limit"); cond=self.eval(lim) if lim is not None else None
            body=[x for x in v.items if not (isinstance(x,self.Assignment) and x.key.lower() in {"limit","else","else_if"})]
            if cond is False: return True
            if cond is None: return None
            return self.eval(self.Block(tuple(body)))
        if k == "always": return bool(scalar(v,False))
        if k == "has_dlc": return str(scalar(v,"")) in set(s.get("enabled_dlcs",()))
        if k in {"tag","original_tag"}: return str(scalar(v,"")).upper()==str(s.get("country_tag","")).upper()
        if k in {"has_tech","has_technology"}: return str(scalar(v,"")) in set(s.get("technologies",()))
        if k == "has_idea": return str(scalar(v,"")) in set(s.get("ideas",()))
        if k == "has_completed_focus": return str(scalar(v,"")) in set(s.get("completed_focuses",()))
        if k in {"has_country_flag","has_global_flag"}: return str(scalar(v,"")) in set(s.get("flags",()))
        if k == "is_special_project_completed":
            x=str(scalar(v,"")); x=x[3:] if x.startswith("sp:") else x
            return x in set(s.get("special_projects",()))
        if k in {"not","nor"}:
            z=self.eval(v); return None if z is None else not z
        if k == "and": return self._and(self._children(v))
        if k == "or": return self._or(self._children(v))
        if k == "threat": return _cmp(_finite(w.get("world_tension",0.0),"world_tension"),st.operator,_finite(scalar(v,0.0),"threat"))
        if k in {"has_war","is_at_war"}:
            desired=bool(scalar(v,True)); return bool(w.get("at_war",False)) is desired
        if k == "has_war_with":
            return str(scalar(v,"")).upper() in set(map(str.upper,w.get('wars_with',())))
        if k == "has_war_support":
            ws=s.get("war_support")
            return None if ws is None else _cmp(float(ws),st.operator,float(scalar(v,0.0)))
        if k == "has_government":
            gov=w.get("government")
            return None if gov in {None,""} else str(gov).lower()==str(scalar(v,"")).lower()
        if k == "date":
            raw=str(scalar(v,""))
            try: rhs=parse_date(raw); lhs=parse_date(s.get("target_date","1936-01-01")); return _cmp(lhs,st.operator,rhs)
            except Exception: return None
        if k == "num_subjects":
            lhs=s.get("num_subjects")
            rhs=scalar(v,None)
            return None if lhs is None or rhs is None else _cmp(lhs,st.operator,rhs)
        # Source-defined no-argument scripted triggers are expanded recursively.
        # Unsupported inner semantics remain UNKNOWN; no parameters/scopes are guessed.
        trig = self.scripted_triggers.get(k)
        if trig is not None:
            desired = scalar(v, None)
            if desired not in {True, False}:
                return None
            if k in self._scripted_trigger_stack:
                return None
            self._scripted_trigger_stack.add(k)
            try:
                z = self.eval(trig)
            finally:
                self._scripted_trigger_stack.discard(k)
            if z is None:
                return None
            return z if desired is True else (not z)
        # Explicit simple world booleans/numbers can be supplied by exact script key.
        if k in w:
            lhs=w[k]; rhs=scalar(v,None)
            if st.operator in {">",">=","<","<=","=","==","!="}: return _cmp(lhs,st.operator,rhs)
            return bool(lhs)==bool(rhs)
        return None

    def _children(self,v):
        if not isinstance(v,self.Block): return [None]
        return [self.eval(self.Block((x,))) for x in v.items]


class StrategicSourceCatalog:
    def __init__(self, shared):
        self.shared=shared
        self.compiler=shared.country_compiler
        self.focuses=self.compiler._focus_catalog()
        if self.compiler._effect_resolver is None:
            from hoi4_shared_context.effects import ScriptedEffectModifierResolver
            self.compiler._effect_resolver=ScriptedEffectModifierResolver(self.compiler)
        self.resolver=self.compiler._effect_resolver
        self.laws=self._law_catalog()
        self.advisors=self.resolver._character_catalog()
        self.decisions=self._decision_catalog()
        self.leader_traits=self.resolver._leader_trait_catalog()
        self.focus_point_days=int(shared.compact.get("defines",{}).get("NFocus",{}).get("FOCUS_POINT_DAYS",7))
        nc=shared.compact.get("defines",{}).get("NCountry",{})
        self.base_pp=float(nc.get("BASE_POLITICAL_POWER_INCREASE",2.0))
        self.pp_lower=float(nc.get("POLITICAL_POWER_LOWER_CAP",-500.0))
        self.pp_upper=float(nc.get("POLITICAL_POWER_UPPER_CAP",2000.0))
        self.default_advisor_cost=float(nc.get("DEFAULT_PP_COST_FOR_POLITICAL_ADVISOR",150.0))
        self.mio_daily_pp=float(shared.compact.get("defines",{}).get("NIndustrialOrganisation",{}).get("ASSIGN_DESIGN_TEAM_PP_COST_PER_DAY",0.1))
        self.army_xp_max=float(shared.compact.get("defines",{}).get("NMilitary",{}).get("MAX_ARMY_EXPERIENCE",500.0))
        self.focus_daily_pp_cost=self._focus_pp_cost()

    def _focus_pp_cost(self)->float:
        from hoi4_shared_context.clausewitz import Block
        from hoi4_shared_context.compiler import scalar
        for sf in self.compiler.source.iter_files("common/modifiers/00_static_modifiers.txt"):
            ast=self.compiler.parser.parse(sf.text()); b=ast.getone("gain_focus")
            if isinstance(b,Block):
                v=scalar(b.getone("political_power_cost"),None)
                if isinstance(v,(int,float)): return float(v)
        raise CampaignModelError("source missing gain_focus.political_power_cost")

    def _law_catalog(self)->dict[str,LawSpec]:
        from hoi4_shared_context.clausewitz import Block
        from hoi4_shared_context.compiler import scalar
        out={}
        for sf in self.compiler.source.iter_files("common/ideas/"):
            try: ast=self.compiler.parser.parse(sf.text())
            except Exception: continue
            for ideas in ast.getall("ideas"):
                if not isinstance(ideas,Block): continue
                for ga in ideas.assignments():
                    if not isinstance(ga.value,Block): continue
                    if scalar(ga.value.getone("law"),False) is not True: continue
                    group=ga.key
                    for ia in ga.value.assignments():
                        if not isinstance(ia.value,Block): continue
                        cost=scalar(ia.value.getone("cost"),None)
                        default=scalar(ia.value.getone("default"),False) is True
                        if cost is not None and (isinstance(cost,bool) or not isinstance(cost,(int,float))): cost=None
                        out.setdefault(ia.key,LawSpec(ia.key,group,sf.path,None if cost is None else float(cost),default,ia.value))
        return out

    def _decision_catalog(self):
        from hoi4_shared_context.clausewitz import Block
        from hoi4_shared_context.compiler import scalar
        out={}
        def walk(b,source):
            for a in b.assignments():
                if not isinstance(a.value,Block): continue
                cost=scalar(a.value.getone("cost"),None)
                keys={x.key.lower() for x in a.value.assignments()}
                if isinstance(cost,(int,float)) and not isinstance(cost,bool) and keys & {"available","visible","complete_effect","remove_effect","days_remove","fire_only_once","ai_will_do"}:
                    days=scalar(a.value.getone("days_remove"),None)
                    out.setdefault(a.key,DecisionSpec(a.key,source,float(cost),days if isinstance(days,(int,float)) and not isinstance(days,bool) else None,a.value))
                walk(a.value,source)
        for sf in self.compiler.source.iter_files("common/decisions/"):
            try: walk(self.compiler.parser.parse(sf.text()),sf.path)
            except Exception: continue
        return out

    def default_laws(self)->dict[str,str]:
        out={}
        for x in self.laws.values():
            if x.default and x.group not in out: out[x.group]=x.idea_id
        return out

    def leader_modifier(self, traits: Iterable[str], key: str)->float:
        total=0.0
        for tid in traits:
            row=self.leader_traits.get(str(tid))
            if not row: continue
            for k,v,_line in row[2]:
                if str(k)==key: total += float(v)
        return total


class StrategicTransitionEngine:
    def __init__(self, shared):
        self.shared=shared
        cached=getattr(shared,"_strategic_source_catalog",None)
        if cached is None:
            cached=StrategicSourceCatalog(shared); setattr(shared,"_strategic_source_catalog",cached)
        self.catalog=cached

    def _country_modifier(self,country,key)->float:
        return sum(float(x.get("value",0.0)) for x in country.get("modifier_patches",()) if x.get("key")==key and x.get("operation") in {"add","factor"})

    def _compile(self, base_request, at, completed, active_ideas, removed_ideas=()):
        # v0.3 owns dated one-time strategic state transitions. Shared still
        # resolves modifier/research-bonus ledgers from completed focuses, but
        # focus completion rewards are record-only here to avoid double-applying
        # state changes that the richer campaign condition evaluator executes.
        return self.shared.compile_strategy_state(base_request,target_date=at,completed_focuses=completed,add_ideas=active_ideas,remove_ideas=removed_ideas,focus_effect_policy='record_only')

    def _condition(self, block, country, world):
        return StrategicConditionEvaluator(country=country,world=world,shared=self.shared).eval(block)

    @staticmethod
    def _focus_refs(block,key):
        from hoi4_shared_context.clausewitz import Block, Scalar
        groups=[]
        for b in block.getall(key):
            if not isinstance(b,Block): continue
            vals=[]
            for a in b.assignments("focus"):
                if isinstance(a.value,Scalar): vals.append(str(a.value.value))
            if vals: groups.append(tuple(vals))
        return groups

    def _check_focus(self,fd,country,world,allow_unknown=False):
        completed=set(country.get("completed_focuses",()))
        # HOI4 prerequisite blocks are ANDed; focus entries inside one block are alternatives.
        for group in self._focus_refs(fd.block,"prerequisite"):
            if not any(x in completed for x in group):
                return False,f"missing prerequisite alternatives {group}"
        mutex={x for g in self._focus_refs(fd.block,"mutually_exclusive") for x in g}
        hit=sorted(mutex & completed)
        if hit: return False,f"mutually exclusive focus already completed: {hit}"
        avail=fd.block.getone("available")
        z=self._condition(avail,country,world) if avail is not None else True
        if z is False: return False,"availability trigger is false"
        if z is None and not allow_unknown: return None,"availability trigger is not provable from current campaign state"
        return True,"availability proven" if z is True else "availability explicitly assumed despite unknown trigger"

    def _advisor_candidate(self,token,country,world):
        rows=list(self.catalog.advisors.get(token,()))
        if not rows: raise CampaignModelError(f"advisor idea token not found in source: {token}")
        viable=[]
        for row in rows:
            ev=StrategicConditionEvaluator(country=country,world=world,shared=self.shared)
            conds=[]
            for k in ("instance_allowed","advisor_allowed"):
                b=row.get(k)
                if b is not None: conds.append(ev.eval(b))
            b=row.get("block")
            if b is not None and b.getone("available") is not None: conds.append(ev.eval(b.getone("available")))
            z=StrategicConditionEvaluator._and(conds)
            if z is not False: viable.append((row,z))
        true=[r for r,z in viable if z is True]
        if len(true)==1:return true[0],True
        if len(true)>1:
            # Identical trait variants are safe to collapse.
            by={tuple(x.get("traits",())):x for x in true}
            if len(by)==1:return next(iter(by.values())),True
        if len(viable)==1:return viable[0][0],viable[0][1]
        raise CampaignModelError(f"advisor {token} source instance is ambiguous or unavailable")

    def _apply_source_effect_block(self, block, *, current, country, world, active_ideas, country_overrides, completed, pp, action_id, source, boundaries, scheduled_effects, army_xp_box=None):
        """Apply only deterministic strategic state effects whose semantics are explicit.

        Unsupported map/unit/diplomatic/random/scripted-effect shapes are retained as
        boundaries. This interpreter owns state transitions only; Shared Context is
        recompiled immediately afterward so modifiers/research bonuses remain owned by
        the Shared resolver.
        """
        from hoi4_shared_context.clausewitz import Block, Scalar, Assignment, Bare
        from hoi4_shared_context.compiler import scalar, to_python
        if not isinstance(block,Block):
            return pp,False
        changed=False
        def _building_rows(scope, placement_status, state_id=None):
            if not isinstance(scope,Block): return []
            rows=[]
            for bc in scope.getall('add_building_construction'):
                if not isinstance(bc,Block): continue
                btype=scalar(bc.getone('type'),None); level=scalar(bc.getone('level'),None); instant=scalar(bc.getone('instant_build'),False)
                if btype is None or not isinstance(level,(int,float)) or isinstance(level,bool) or not bool(instant): continue
                rows.append({'date':current.isoformat(),'building_id':str(btype),'delta':int(level),'source':source,'action_id':action_id,'placement_status':placement_status,'state_id':state_id})
            return rows
        def scalars(v):
            if isinstance(v,Scalar): return [str(v.value)]
            if isinstance(v,Block):
                out=[]
                for x in v.items:
                    if isinstance(x,Bare) and isinstance(x.value,Scalar): out.append(str(x.value.value))
                    elif isinstance(x,Assignment) and isinstance(x.value,Scalar): out.append(str(x.value.value))
                return out
            return []
        def ui_only_effects(items):
            allowed={
                'mark_focus_tree_layout_dirty','custom_effect_tooltip','effect_tooltip',
                'show_ideas_tooltip','unlock_decision_tooltip','unlock_decision_category_tooltip',
                'event_option_tooltip',
            }
            meaningful=[x for x in items if isinstance(x,Assignment) and x.key.lower() not in {'limit','tooltip','localization_key','text'}]
            return bool(meaningful) and all(x.key.lower() in allowed for x in meaningful)
        def ai_strategy_only_scope(v):
            if not isinstance(v,Block): return False
            meaningful=[x for x in v.items if isinstance(x,Assignment)]
            return bool(meaningful) and all(x.key.lower()=='add_ai_strategy' for x in meaningful)
        for st in block.items:
            if isinstance(st,Bare): continue
            key=st.key; kl=key.lower(); v=st.value
            if kl in {'custom_effect_tooltip','effect_tooltip','show_ideas_tooltip','unlock_decision_tooltip','unlock_decision_category_tooltip','event_option_tooltip'}:
                continue
            if kl in {'random_owned_controlled_state','random_owned_state','random_state'} and isinstance(v,Block):
                rows=_building_rows(v,'AGGREGATE_EXACT_LOCATION_RANDOM_OR_UNRESOLVED')
                if rows:
                    self._economic_events.extend(rows)
                    boundaries.append(BoundaryRecord(f'{action_id}-economic-random-state-L{st.line}','economic_state','SOURCE_AGGREGATE_COUNT_EXACT_LOCATION_UNRESOLVED',f'Random-state source effect contributes an exact aggregate building count when a valid target state exists; placement is unresolved: {[(x["building_id"],x["delta"]) for x in rows]}.',action_id,source).to_dict())
                    changed=True
                else:
                    boundaries.append(BoundaryRecord(f'{action_id}-unsupported-random-state-L{st.line}','strategic_effect','SOURCE_EFFECT_NOT_YET_TRANSITIONED',f'Source random-state scope {key} has no safely aggregatable instant factory effect in v0.4.',action_id,source).to_dict())
                continue
            if kl.isdigit() and isinstance(v,Block):
                rows=_building_rows(v,'FIXED_STATE_SOURCE',int(kl))
                if rows:
                    self._economic_events.extend(rows); changed=True
                    for row in rows:
                        if row['building_id'].endswith('_facility'):
                            self._progression_events.append({'date':current.isoformat(),'kind':'facility','specialization':row['building_id'].replace('_facility',''),'level':row['delta'],'state_id':int(kl),'action_id':action_id,'source':source})
                else:
                    boundaries.append(BoundaryRecord(f'{action_id}-state-scope-L{st.line}','strategic_effect','SOURCE_STATE_SCOPE_NOT_YET_TRANSITIONED',f'Fixed state scope {key} could not be safely reduced to a supported aggregate/facility transition.',action_id,source).to_dict())
                continue
            if kl=='add_breakthrough_progress' and isinstance(v,Block):
                spec=scalar(v.getone('specialization'),None); val=scalar(v.getone('value'),None)
                if spec is not None and isinstance(val,(int,float)) and not isinstance(val,bool):
                    self._progression_events.append({'date':current.isoformat(),'kind':'breakthrough','specialization':str(spec),'value':float(val),'action_id':action_id,'source':source}); changed=True
                else: boundaries.append(BoundaryRecord(f'{action_id}-breakthrough-L{st.line}','strategic_effect','UNSUPPORTED_EFFECT_SHAPE','add_breakthrough_progress did not have specialization + numeric value.',action_id,source).to_dict())
                continue
            if kl in {'army_experience','navy_experience','air_experience'}:
                val=scalar(v,None)
                if isinstance(val,(int,float)) and not isinstance(val,bool):
                    self._progression_events.append({'date':current.isoformat(),'kind':'xp','xp_type':kl.split('_')[0],'value':float(val),'action_id':action_id,'source':source}); changed=True
                    if kl == 'army_experience' and army_xp_box is not None:
                        army_xp_box['state'] = army_xp_box['state'].apply_delta(
                            float(val), date=current.isoformat(),
                            event_id=f'{action_id}:{kl}:L{st.line}', source=source,
                        )
                        country['army_experience'] = army_xp_box['state'].balance
                else: boundaries.append(BoundaryRecord(f'{action_id}-{kl}-L{st.line}','strategic_effect','UNSUPPORTED_EFFECT_SHAPE',f'{key} was not numeric.',action_id,source).to_dict())
                continue
            if kl in {'if','if_'} and isinstance(v,Block):
                lim=v.getone('limit'); z=StrategicConditionEvaluator(country=country,world=world,shared=self.shared).eval(lim) if lim is not None else None
                then_items=[x for x in v.items if not (isinstance(x,Assignment) and x.key.lower() in {'limit','else','else_if'})]
                els=v.getone('else')
                if z is True:
                    pp,ch=self._apply_source_effect_block(Block(tuple(then_items)),current=current,country=country,world=world,active_ideas=active_ideas,country_overrides=country_overrides,completed=completed,pp=pp,action_id=action_id,source=source,boundaries=boundaries,scheduled_effects=scheduled_effects,army_xp_box=army_xp_box); changed|=ch
                elif z is False and isinstance(els,Block):
                    pp,ch=self._apply_source_effect_block(els,current=current,country=country,world=world,active_ideas=active_ideas,country_overrides=country_overrides,completed=completed,pp=pp,action_id=action_id,source=source,boundaries=boundaries,scheduled_effects=scheduled_effects,army_xp_box=army_xp_box); changed|=ch
                else:
                    # A condition guarding presentation-only tree-layout/tool-tip effects
                    # has no mechanical player-state consequence. Preserve the boundary
                    # without forcing a fail-closed rejection of an otherwise exact
                    # domestic policy branch.
                    else_items=[]
                    if isinstance(els,Block): else_items=list(els.items)
                    if ui_only_effects(then_items) and (not else_items or ui_only_effects(else_items)):
                        boundaries.append(BoundaryRecord(
                            f'{action_id}-ui-condition-L{st.line}','strategic_effect',
                            'SOURCE_UI_ONLY_CONDITION_OUTSIDE_MECHANICAL_STATE',
                            f'Conditional source effect {key} controls only presentation/layout state and was not evaluated.',
                            action_id,source).to_dict())
                    else:
                        boundaries.append(BoundaryRecord(f'{action_id}-effect-condition-L{st.line}','strategic_effect','CONDITION_NOT_PROVABLE_EFFECT_NOT_APPLIED',f'Conditional source effect {key} could not be proved from campaign state; branch was not guessed.',action_id,source).to_dict())
                continue
            if kl in {'hidden_effect','custom_override_tooltip'} and isinstance(v,Block):
                inner=[x for x in v.items if not (isinstance(x,Assignment) and x.key.lower() in {'tooltip','localization_key','text'})]
                pp,ch=self._apply_source_effect_block(Block(tuple(inner)),current=current,country=country,world=world,active_ideas=active_ideas,country_overrides=country_overrides,completed=completed,pp=pp,action_id=action_id,source=source,boundaries=boundaries,scheduled_effects=scheduled_effects,army_xp_box=army_xp_box); changed|=ch
                continue
            if kl=='mark_focus_tree_layout_dirty':
                boundaries.append(BoundaryRecord(
                    f'{action_id}-ui-layout-L{st.line}','strategic_effect',
                    'SOURCE_UI_ONLY_EFFECT_OUTSIDE_MECHANICAL_STATE',
                    'mark_focus_tree_layout_dirty changes presentation/layout state only.',
                    action_id,source).to_dict())
                continue
            if kl=='add_ai_strategy':
                boundaries.append(BoundaryRecord(
                    f'{action_id}-ai-strategy-L{st.line}','strategic_effect',
                    'SOURCE_AI_BEHAVIOR_EFFECT_OUTSIDE_CURRENT_PLAYER_STATE_MODEL',
                    'AI-strategy mutation is preserved as an opponent-behavior boundary; it does not mutate the optimized player country state.',
                    action_id,source).to_dict())
                continue
            if len(key)==3 and key.isupper() and ai_strategy_only_scope(v):
                boundaries.append(BoundaryRecord(
                    f'{action_id}-foreign-ai-strategy-L{st.line}','strategic_effect',
                    'SOURCE_AI_BEHAVIOR_EFFECT_OUTSIDE_CURRENT_PLAYER_STATE_MODEL',
                    f'Foreign-country scope {key} contains only AI-strategy mutations; preserved as an opponent-behavior boundary.',
                    action_id,source).to_dict())
                continue
            if kl in {'add_ideas','add_idea'}:
                vals=scalars(v); active_ideas.update(vals); changed|=bool(vals); continue
            if kl in {'remove_ideas','remove_idea'}:
                vals=scalars(v); before=len(active_ideas); active_ideas.difference_update(vals); changed|=(len(active_ideas)!=before); continue
            if kl=='swap_ideas' and isinstance(v,Block):
                rem=[]; add=[]
                for a in v.assignments():
                    if a.key.lower() in {'remove_idea','remove_ideas'}: rem.extend(scalars(a.value))
                    elif a.key.lower() in {'add_idea','add_ideas'}: add.extend(scalars(a.value))
                active_ideas.difference_update(rem); active_ideas.update(add); changed|=bool(rem or add); continue
            if kl=='add_timed_idea' and isinstance(v,Block):
                idea=scalar(v.getone('idea'),None); days=scalar(v.getone('days'),None)
                if idea is not None and isinstance(days,(int,float)) and not isinstance(days,bool):
                    idea=str(idea); active_ideas.add(idea); scheduled_effects.append({'date':current+timedelta(days=int(days)),'kind':'remove_idea','idea':idea,'action_id':action_id,'source':source}); changed=True
                else:
                    boundaries.append(BoundaryRecord(f'{action_id}-timed-idea-L{st.line}','strategic_effect','UNSUPPORTED_EFFECT_SHAPE','add_timed_idea was not in the supported {idea, days} shape.',action_id,source).to_dict())
                continue
            if kl in {'set_stability','add_stability','set_war_support','add_war_support','add_command_power','set_command_power'}:
                val=scalar(v,None)
                if not isinstance(val,(int,float)) or isinstance(val,bool):
                    boundaries.append(BoundaryRecord(f'{action_id}-{kl}-L{st.line}','strategic_effect','UNSUPPORTED_EFFECT_SHAPE',f'{key} did not have a numeric scalar payload.',action_id,source).to_dict()); continue
                field={'set_stability':'stability','add_stability':'stability','set_war_support':'war_support','add_war_support':'war_support','add_command_power':'command_power','set_command_power':'command_power'}[kl]
                cur=country_overrides.get(field,country.get(field))
                country_overrides[field]=float(val) if kl.startswith('set_') else float(cur or 0.0)+float(val); changed=True; continue
            if kl=='add_political_power':
                val=scalar(v,None)
                if isinstance(val,(int,float)) and not isinstance(val,bool): pp+=float(val); changed=True
                else: boundaries.append(BoundaryRecord(f'{action_id}-add-pp-L{st.line}','strategic_effect','UNSUPPORTED_EFFECT_SHAPE','add_political_power was not numeric.',action_id,source).to_dict())
                continue
            if kl in {'add_research_slot','set_research_slots'}:
                val=scalar(v,1 if kl=='add_research_slot' else None)
                if isinstance(val,(int,float)) and not isinstance(val,bool):
                    cur=int(country_overrides.get('research_slots',country.get('research_slots',0)) or 0)
                    country_overrides['research_slots']=cur+int(val) if kl=='add_research_slot' else int(val); changed=True
                else: boundaries.append(BoundaryRecord(f'{action_id}-{kl}-L{st.line}','strategic_effect','UNSUPPORTED_EFFECT_SHAPE',f'{key} was not numeric.',action_id,source).to_dict())
                continue
            if kl in {'set_country_flag','set_global_flag','clr_country_flag','clr_global_flag'}:
                vals=scalars(v)
                if not vals and isinstance(v,Block):
                    q=scalar(v.getone('flag'),None); vals=[str(q)] if q is not None else []
                flags=set(country_overrides.get('flags',country.get('flags',())))
                if kl.startswith('clr_'): flags.difference_update(vals)
                else: flags.update(vals)
                country_overrides['flags']=sorted(flags); changed|=bool(vals); continue
            if kl=='complete_national_focus':
                vals=scalars(v)
                for x in vals:
                    if x not in completed: completed.append(x); changed=True
                continue
            # Research bonuses attached to completed focuses are already ledgered by
            # Shared's resolver from completed_focuses, so they are not executed here.
            if kl in {'add_tech_bonus','add_doctrine_cost_reduction'}:
                continue
            boundaries.append(BoundaryRecord(f'{action_id}-unsupported-effect-L{st.line}','strategic_effect','SOURCE_EFFECT_NOT_YET_TRANSITIONED',f'Source effect {key} is preserved but not applied by the v0.3 deterministic strategic transition subset.',action_id,source).to_dict())
        return pp,changed

    def run(self, *, plan, initial_country: Mapping[str,Any], continuation_state: Mapping[str, Any] | None = None, allow_incomplete_focus: bool = False, end_phase: str = "start_of_day")->dict[str,Any]:
        strategic_actions=[a for a in plan.actions if a.kind in {"focus","political_action","strategic_state","strategic_wait"}]
        self._economic_events=[]; self._progression_events=[]
        base_request=deepcopy(dict(plan.scenario.country_request))
        base_request["focus_effect_policy"]="record_only"
        if end_phase not in {"start_of_day", "end_of_day"}:
            raise CampaignModelError("strategic end_phase must be start_of_day or end_of_day")
        # Shared event runtime owns these fields. Strategic source recompilation
        # must carry them unchanged unless a represented strategic action
        # explicitly updates the same field.
        event_owned_fields = (
            "flags", "variables", "scheduled_country_events",
            "timed_ideas", "event_schedule_sequence",
        )
        if continuation_state is None:
            world={
                "world_tension":0.0,
                "at_war":False,
                "government":str(initial_country.get("source_backed_starting_government", "") or ""),
                "wars_with":set(),
            }
            leader_traits=set()
            has_event_continuation = any(bool(initial_country.get(key)) for key in (
                "scheduled_country_events", "timed_ideas", "event_schedule_sequence",
            ))
            country_overrides = {
                key: deepcopy(initial_country[key])
                for key in event_owned_fields
                if has_event_continuation and key in initial_country
            }
            if "num_subjects" in initial_country:
                num_subjects = initial_country["num_subjects"]
                if not isinstance(num_subjects, int) or isinstance(num_subjects, bool) or num_subjects < 0:
                    raise CampaignModelError("source-backed starting num_subjects must be a nonnegative integer")
                country_overrides["num_subjects"] = num_subjects
            completed=list(initial_country.get("completed_focuses",()))
            active_laws=self.catalog.default_laws()
            active_advisors=set()
            active_ideas=set(initial_country.get("ideas",())) | set(active_laws.values())
            removed_ideas=set()
            pp=float(initial_country.get("political_power",0.0) or 0.0)
            foregone=0.0
            active_focus=None
            scheduled_effects=[]
        else:
            cont=deepcopy(dict(continuation_state))
            expected=parse_date(cont.get("next_date"))
            if expected != plan.scenario.start_date:
                raise CampaignModelError(
                    f"strategic continuation expects next_date {expected.isoformat()} but scenario starts {plan.scenario.start_date.isoformat()}"
                )
            wr=deepcopy(dict(cont.get("world", {}) or {}))
            world={
                "world_tension":float(wr.get("world_tension",0.0) or 0.0),
                "at_war":bool(wr.get("at_war",False)),
                "government":str(wr.get("government","") or ""),
                "wars_with":set(map(str, wr.get("wars_with",()) or ())),
            }
            if "mio_research_slots" in wr:
                world["mio_research_slots"]=int(wr.get("mio_research_slots",0) or 0)
            leader_traits=set(map(str, cont.get("leader_traits",()) or ()))
            country_overrides=deepcopy(dict(cont.get("country_overrides", {}) or {}))
            completed=list(map(str, cont.get("completed_focuses",()) or ()))
            active_laws={str(k):str(v) for k,v in dict(cont.get("active_laws", {}) or {}).items()}
            active_advisors=set(map(str, cont.get("active_advisors",()) or ()))
            active_ideas=set(map(str, cont.get("active_ideas",()) or ()))
            removed_ideas=set(map(str, cont.get("removed_ideas",()) or ()))
            removed_ideas.difference_update(active_ideas)
            pp=float(cont.get("political_power", initial_country.get("political_power",0.0)) or 0.0)
            foregone=float(cont.get("political_power_foregone",0.0) or 0.0)
            raw_focus=cont.get("active_focus")
            active_focus=None
            if raw_focus is not None:
                if not isinstance(raw_focus, Mapping):
                    raise CampaignModelError("strategic continuation active_focus must be a mapping or null")
                active_focus=deepcopy(dict(raw_focus))
                active_focus["start_date"]=parse_date(active_focus["start_date"])
                active_focus["completion_date"]=parse_date(active_focus["completion_date"])
            scheduled_effects=[]
            for row in cont.get("scheduled_effects",()) or ():
                if not isinstance(row, Mapping):
                    raise CampaignModelError("strategic continuation scheduled_effects entries must be mappings")
                if row.get("block") is not None:
                    raise CampaignModelError("strategic continuation cannot serialize pending source-block effects yet")
                rr=deepcopy(dict(row)); rr["date"]=parse_date(rr["date"]); scheduled_effects.append(rr)
        raw_army_owner = (
            initial_country.get("army_experience_owner") if continuation_state is None
            else continuation_state.get("army_experience_owner")
        )
        army_xp_box = None
        if raw_army_owner is not None:
            from .army_experience_templates import ArmyExperienceOwnerState
            if not isinstance(raw_army_owner, Mapping):
                raise CampaignModelError("Army XP owner must be a mapping")
            army_owner = ArmyExperienceOwnerState.from_mapping(raw_army_owner)
            if army_owner.maximum != self.catalog.army_xp_max:
                raise CampaignModelError("Army XP owner maximum differs from source MAX_ARMY_EXPERIENCE")
            army_xp_box = {"state": army_owner}
        country=self._compile(base_request,plan.scenario.start_date,completed,active_ideas,removed_ideas)
        for key, value in country_overrides.items():
            country[key] = deepcopy(value)
        country["political_power"]=pp
        if army_xp_box is not None:
            country["army_experience"] = army_xp_box["state"].balance
        focus_events=[]; political_events=[]; state_events=[]; boundaries=[]; pp_history=[]
        by_date={}
        for a in strategic_actions: by_date.setdefault(a.date,[]).append(a)
        for rows in by_date.values(): rows.sort(key=lambda a:({"strategic_wait":0,"strategic_state":1,"political_action":2,"focus":3}[a.kind],a.action_id))
        current=plan.scenario.start_date
        end=plan.scenario.end_date

        def apply_country_overrides():
            nonlocal country, pp
            for k,v in country_overrides.items(): country[k]=deepcopy(v)
            country["political_power"]=pp
            if army_xp_box is not None:
                country["army_experience"] = army_xp_box["state"].balance

        def snapshot_event(reason,action_id=None):
            c=deepcopy(country); c["political_power"]=pp; c["target_date"]=current.isoformat()
            state_events.append({"date":current.isoformat(),"reason":reason,"action_id":action_id,"country":c,
                                 "markers":{"world_tension":world.get("world_tension"),"at_war":world.get("at_war"),"government":world.get("government"),
                                            "leader_traits":sorted(leader_traits),"wars_with":sorted(world.get("wars_with",set())),"active_laws":dict(sorted(active_laws.items())),"active_advisors":sorted(active_advisors),
                                            "active_focus":None if active_focus is None else active_focus["focus_id"],"political_power_foregone":foregone}})

        snapshot_event("strategic_initial")
        while current <= end:
            # Timed decision/idea effects due today resolve before new same-date clicks.
            due=[x for x in scheduled_effects if x['date']==current]
            if due:
                for evrow in sorted(due,key=lambda x:(str(x.get('action_id','')),str(x.get('kind','')))):
                    before_ideas=set(active_ideas)
                    if evrow.get('kind')=='remove_idea':
                        active_ideas.discard(str(evrow['idea']))
                    else:
                        pp,_=self._apply_source_effect_block(evrow.get('block'),current=current,country=country,world=world,active_ideas=active_ideas,country_overrides=country_overrides,completed=completed,pp=pp,action_id=str(evrow.get('action_id')),source=str(evrow.get('source','')),boundaries=boundaries,scheduled_effects=scheduled_effects,army_xp_box=army_xp_box)
                    removed_ideas.update(before_ideas-active_ideas); removed_ideas.difference_update(active_ideas)
                    country=self._compile(base_request,current,completed,active_ideas,removed_ideas); apply_country_overrides(); country['political_power']=pp
                    snapshot_event('decision_effect',str(evrow.get('action_id')))
                scheduled_effects[:]=[x for x in scheduled_effects if x['date']!=current]
            # A focus finishing today has completed before same-date clicks/new focus selection.
            if active_focus is not None and active_focus["completion_date"]==current:
                fid=active_focus["focus_id"]; completed.append(fid)
                fd=self.catalog.focuses[fid]
                if fd.completion_reward is not None:
                    before_ideas=set(active_ideas)
                    pp,_=self._apply_source_effect_block(fd.completion_reward,current=current,country=country,world=world,active_ideas=active_ideas,country_overrides=country_overrides,completed=completed,pp=pp,action_id=active_focus["action_id"],source=fd.source,boundaries=boundaries,scheduled_effects=scheduled_effects,army_xp_box=army_xp_box)
                    removed_ideas.update(before_ideas-active_ideas); removed_ideas.difference_update(active_ideas)
                country=self._compile(base_request,current,completed,active_ideas,removed_ideas); apply_country_overrides()
                pp=max(self.catalog.pp_lower,min(self.catalog.pp_upper,pp)); country["political_power"]=pp
                focus_events.append(FocusEvent(fid,active_focus["action_id"],active_focus["start_date"].isoformat(),current.isoformat(),active_focus["cost"],active_focus["days"]).to_dict())
                active_focus=None; snapshot_event("focus_completed",focus_events[-1]["action_id"])

            for a in by_date.get(current,()):
                if a.kind=="strategic_wait":
                    snapshot_event("strategic_wait",a.action_id)
                elif a.kind=="strategic_state":
                    p=a.payload
                    if "set_world_tension" in p: world["world_tension"]=_finite(p["set_world_tension"],f"{a.action_id}.world_tension")
                    if "set_at_war" in p: world["at_war"]=bool(p["set_at_war"])
                    if "set_government" in p: world["government"]=str(p["set_government"])
                    if "add_wars_with" in p or "remove_wars_with" in p:
                        ww=set(map(str.upper,world.get('wars_with',set()))); ww.update(map(str.upper,p.get('add_wars_with',()) or ())); ww.difference_update(map(str.upper,p.get('remove_wars_with',()) or ())); world['wars_with']=ww
                    for field in ("war_support","stability","command_power"):
                        if "set_"+field in p: country_overrides[field]=p["set_"+field]; country[field]=p["set_"+field]
                    if "set_political_power" in p:
                        pp=_finite(p["set_political_power"],f"{a.action_id}.political_power"); country["political_power"]=pp
                    if "add_flags" in p or "remove_flags" in p:
                        flags=set(country_overrides.get("flags",country.get("flags",())))
                        flags.update(map(str,p.get("add_flags",()) or ())); flags.difference_update(map(str,p.get("remove_flags",()) or ()))
                        country_overrides["flags"]=sorted(flags); country["flags"]=sorted(flags)
                    if "add_ideas" in p or "remove_ideas" in p:
                        before_ideas=set(active_ideas)
                        active_ideas.update(map(str,p.get("add_ideas",()) or ()))
                        active_ideas.difference_update(map(str,p.get("remove_ideas",()) or ()))
                        removed_ideas.update(before_ideas-active_ideas); removed_ideas.difference_update(active_ideas)
                        country=self._compile(base_request,current,completed,active_ideas,removed_ideas); apply_country_overrides(); country["political_power"]=pp
                    for k,v in dict(p.get("set_world_values",{}) or {}).items(): world[str(k)]=v
                    leader_traits.update(map(str,p.get("add_leader_traits",()) or ()))
                    leader_traits.difference_update(map(str,p.get("remove_leader_traits",()) or ()))
                    boundaries.append(BoundaryRecord(f"{a.action_id}-strategic-state","strategic_world_state","EXPLICIT_SCENARIO_ASSUMPTION","World/government/leader state is supplied explicitly because these runtime dimensions are not yet organically simulated.",a.action_id,a.provenance).to_dict())
                    snapshot_event("strategic_state",a.action_id)
                elif a.kind=="political_action":
                    p=a.payload; typ=str(p.get("action_type","")).lower(); item=str(p.get("id","")).strip()
                    if typ not in {"law","advisor","decision"} or not item: raise CampaignModelError(f"{a.action_id}: political_action requires action_type law/advisor/decision and id")
                    pp_before=pp
                    if typ=="law":
                        spec=self.catalog.laws.get(item)
                        if not spec: raise CampaignModelError(f"{a.action_id}: unknown law {item}")
                        ev=StrategicConditionEvaluator(country=country,world=world,shared=self.shared)
                        allowed=ev.eval(spec.block.getone("allowed")) if spec.block.getone("allowed") is not None else True
                        available=ev.eval(spec.block.getone("available")) if spec.block.getone("available") is not None else True
                        z = False if allowed is False or available is False else (True if allowed is True and available is True else None)
                        if z is not True:
                            if z is None and bool(p.get("allow_unknown_availability",False)):
                                boundaries.append(BoundaryRecord(f"{a.action_id}-unknown-law-gate","political_legality","EXPLICIT_UNKNOWN_GATE_OVERRIDE",f"Law {item} allowed/availability gates were not fully provable and were explicitly allowed.",a.action_id,spec.source).to_dict())
                            else: raise CampaignModelError(f"{a.action_id}: law {item} is not proven allowed and available ({z})")
                        base=float(spec.cost if spec.cost is not None else p.get("cost",0.0))
                        cost=base
                    elif typ=="advisor":
                        row,z=self._advisor_candidate(item,country,world)
                        if z is not True and not bool(p.get("allow_unknown_availability",False)):
                            raise CampaignModelError(f"{a.action_id}: advisor {item} availability is not proven")
                        if z is not True: boundaries.append(BoundaryRecord(f"{a.action_id}-unknown-advisor-gate","political_legality","EXPLICIT_UNKNOWN_GATE_OVERRIDE",f"Advisor {item} availability was not provable and was explicitly allowed.",a.action_id,row.get("source")).to_dict())
                        from hoi4_shared_context.compiler import scalar
                        raw=scalar(row["block"].getone("cost"),None)
                        base=float(raw if isinstance(raw,(int,float)) and not isinstance(raw,bool) else self.catalog.default_advisor_cost)
                        factor=self.catalog.leader_modifier(leader_traits,"political_advisor_cost_factor")+self._country_modifier(country,"political_advisor_cost_factor")
                        cost=base*max(0.0,1.0+factor)
                    else:
                        specd=self.catalog.decisions.get(item)
                        if specd is not None:
                            ev=StrategicConditionEvaluator(country=country,world=world,shared=self.shared)
                            z=ev.eval(specd.block.getone("available")) if specd.block.getone("available") is not None else True
                            if z is not True:
                                if z is None and bool(p.get("allow_unknown_availability",False)):
                                    boundaries.append(BoundaryRecord(f"{a.action_id}-unknown-decision-gate","political_legality","EXPLICIT_UNKNOWN_GATE_OVERRIDE",f"Decision {item} availability was not provable and was explicitly allowed.",a.action_id,specd.source).to_dict())
                                else: raise CampaignModelError(f"{a.action_id}: decision {item} is not proven available ({z})")
                            base=cost=specd.cost
                            effect_key="remove_effect" if specd.days_remove is not None and specd.block.getone("remove_effect") is not None else "complete_effect"
                            effect_block=specd.block.getone(effect_key)
                            if effect_block is not None:
                                when=current+(timedelta(days=specd.days_remove) if specd.days_remove is not None and effect_key=='remove_effect' else timedelta(0))
                                scheduled_effects.append({'date':when,'kind':'source_block','block':effect_block,'action_id':a.action_id,'source':specd.source,'effect_key':effect_key})
                        else:
                            if "cost" not in p: raise CampaignModelError(f"{a.action_id}: unknown decision {item} requires explicit cost")
                            base=cost=_finite(p["cost"],f"{a.action_id}.cost")
                            boundaries.append(BoundaryRecord(f"{a.action_id}-decision-source-boundary","political_action","EXPLICIT_ACTION_COST_SOURCE_NOT_PARSED","Decision definition was not found; PP cost is supplied explicitly by the plan.",a.action_id,a.provenance).to_dict())
                    if pp+1e-9 < cost: raise CampaignModelError(f"{a.action_id}: insufficient political power ({pp:.6f} < {cost:.6f})")
                    pp-=cost
                    before_ideas=set(active_ideas)
                    if typ=="law":
                        active_laws[spec.group]=item
                        active_ideas={x for x in active_ideas if x not in self.catalog.laws or self.catalog.laws[x].group!=spec.group}; active_ideas.add(item)
                    elif typ=="advisor": active_advisors.add(item); active_ideas.add(item)
                    removed_ideas.update(before_ideas-active_ideas); removed_ideas.difference_update(active_ideas)
                    country=self._compile(base_request,current,completed,active_ideas,removed_ideas); apply_country_overrides()
                    # Immediate complete_effect decisions execute on the click date.
                    immediate=[x for x in scheduled_effects if x['date']==current and x.get('action_id')==a.action_id]
                    for evrow in immediate:
                        before_ideas=set(active_ideas)
                        pp,_=self._apply_source_effect_block(evrow.get('block'),current=current,country=country,world=world,active_ideas=active_ideas,country_overrides=country_overrides,completed=completed,pp=pp,action_id=a.action_id,source=str(evrow.get('source','')),boundaries=boundaries,scheduled_effects=scheduled_effects,army_xp_box=army_xp_box)
                        removed_ideas.update(before_ideas-active_ideas); removed_ideas.difference_update(active_ideas)
                        scheduled_effects.remove(evrow)
                    if immediate:
                        country=self._compile(base_request,current,completed,active_ideas,removed_ideas); apply_country_overrides(); country['political_power']=pp
                    political_events.append(PoliticalEvent(a.action_id,current.isoformat(),typ,item,base,cost,pp_before,pp,"APPLIED").to_dict())
                    snapshot_event("political_action",a.action_id)
                elif a.kind=="focus":
                    if active_focus is not None: raise CampaignModelError(f"{a.action_id}: cannot start focus while {active_focus['focus_id']} is active")
                    fid=str(a.payload.get("focus_id","")).strip(); fd=self.catalog.focuses.get(fid)
                    if not fd: raise CampaignModelError(f"{a.action_id}: unknown focus {fid}")
                    ok,reason=self._check_focus(fd,country,world,bool(a.payload.get("allow_unknown_availability",False)))
                    if ok is not True: raise CampaignModelError(f"{a.action_id}: focus {fid} illegal: {reason}")
                    if "unknown" in reason: boundaries.append(BoundaryRecord(f"{a.action_id}-unknown-focus-gate","focus_legality","EXPLICIT_UNKNOWN_GATE_OVERRIDE",reason,a.action_id,fd.source).to_dict())
                    from hoi4_shared_context.compiler import scalar
                    cost=scalar(fd.block.getone("cost"),None)
                    if not isinstance(cost,(int,float)) or isinstance(cost,bool): raise CampaignModelError(f"{a.action_id}: focus {fid} has no numeric source cost")
                    days=int(round(float(cost)*self.catalog.focus_point_days))
                    finish=current+timedelta(days=days)
                    if finish>end and not allow_incomplete_focus: raise CampaignModelError(f"{a.action_id}: focus {fid} completes after scenario end")
                    expected=a.payload.get("expected_completion_date")
                    if expected and parse_date(expected)!=finish: raise CampaignModelError(f"{a.action_id}: expected completion {expected} != source-derived {finish.isoformat()}")
                    active_focus={"focus_id":fid,"action_id":a.action_id,"start_date":current,"completion_date":finish,"cost":float(cost),"days":days}
                    snapshot_event("focus_started",a.action_id)

            # End-of-day PP recurrence. The base 2 define's tick semantics are not
            # executable-confirmed in supplied script, so the arithmetic is labeled.
            if current < end or end_phase == "end_of_day":
                factor=self.catalog.leader_modifier(leader_traits,"political_power_factor")+self._country_modifier(country,"political_power_factor")
                gross=self.catalog.base_pp*(1.0+factor)
                focus_cost=self.catalog.focus_daily_pp_cost if active_focus is not None else 0.0
                mio_slots=int(world.get("mio_research_slots",0) or 0)
                delta=gross-focus_cost-self.catalog.mio_daily_pp*mio_slots
                raw=pp+delta
                if raw>self.catalog.pp_upper: foregone += raw-self.catalog.pp_upper
                pp=min(self.catalog.pp_upper,max(self.catalog.pp_lower,raw)); country["political_power"]=pp
                pp_history.append({"date":current.isoformat(),"pp_end":pp,"base":self.catalog.base_pp,"factor":factor,"active_focus_cost":focus_cost,"mio_research_cost":self.catalog.mio_daily_pp*mio_slots,"delta":delta,"foregone_total":foregone})
            current += timedelta(days=1)

        if active_focus is not None and not allow_incomplete_focus:
            raise CampaignModelError(f"focus {active_focus['focus_id']} remains active beyond scenario horizon")
        # Ensure final state exists on end date after the requested phase.
        current=end; country["political_power"]=pp; snapshot_event("strategic_final")
        boundaries.append(BoundaryRecord("pp-recurrence-semantics","political_power",PP_ARITHMETIC_STATUS,"PP recurrence uses the source BASE_POLITICAL_POWER_INCREASE value as the established daily campaign-model rate; the supplied define comment says 'Weekly increase', so executable tick semantics remain explicitly unconfirmed.",source="common/defines/00_defines.lua").to_dict())
        boundaries.append(BoundaryRecord("focus-duration-arithmetic","focus",FOCUS_ARITHMETIC_STATUS,f"Focus completion uses source NFocus.FOCUS_POINT_DAYS={self.catalog.focus_point_days} and each focus's source cost; active focus PP cost is source gain_focus.political_power_cost={self.catalog.focus_daily_pp_cost}.",source="common/defines/00_defines.lua + common/modifiers/00_static_modifiers.txt").to_dict())
        serial_focus=None
        if active_focus is not None:
            serial_focus=deepcopy(dict(active_focus))
            serial_focus["start_date"]=active_focus["start_date"].isoformat()
            serial_focus["completion_date"]=active_focus["completion_date"].isoformat()
        serial_scheduled=[]
        for row in scheduled_effects:
            if row.get("block") is not None:
                if allow_incomplete_focus:
                    raise CampaignModelError("strategic continuation cannot serialize pending source-block effects yet")
                continue
            rr=deepcopy(dict(row)); rr["date"]=parse_date(rr["date"]).isoformat(); serial_scheduled.append(rr)
        next_date=(end + timedelta(days=1)).isoformat() if end_phase == "end_of_day" else end.isoformat()
        continuation={
            "schema_version":1, "next_date":next_date, "phase":end_phase,
            "political_power":pp, "political_power_foregone":foregone,
            "completed_focuses":list(completed), "active_focus":serial_focus,
            "active_laws":dict(sorted(active_laws.items())), "active_advisors":sorted(active_advisors),
            "active_ideas":sorted(active_ideas), "leader_traits":sorted(leader_traits),
            "world":{"world_tension":world.get("world_tension",0.0),"at_war":bool(world.get("at_war",False)),"government":world.get("government",""),"wars_with":sorted(world.get("wars_with",set())),"mio_research_slots":int(world.get("mio_research_slots",0) or 0)},
            "country_overrides":deepcopy(country_overrides), "scheduled_effects":serial_scheduled,
        }
        # Backward-compatible continuation extension: existing early paths with no
        # removed starting ideas serialize identically; only a real tombstone adds
        # this field.
        if removed_ideas:
            continuation["removed_ideas"]=sorted(removed_ideas)
        if army_xp_box is not None:
            continuation["army_experience_owner"] = army_xp_box["state"].to_dict()
        result={"version":"0.6.0","status":"STRATEGIC_CONTINUITY_WITH_ACTIVE_FOCUS_RESUME","focus_events":focus_events,"political_events":political_events,"state_events":state_events,"pp_history":pp_history,"economic_events":list(self._economic_events),"progression_events":list(self._progression_events),"final_political_power":pp,"foregone_political_power":foregone,"active_laws":dict(sorted(active_laws.items())),"active_advisors":sorted(active_advisors),"continuation_state":continuation,"boundaries":boundaries,
                "source_constants":{"focus_point_days":self.catalog.focus_point_days,"focus_daily_pp_cost":self.catalog.focus_daily_pp_cost,"base_pp_increase":self.catalog.base_pp,"pp_lower_cap":self.catalog.pp_lower,"pp_upper_cap":self.catalog.pp_upper,"default_advisor_cost":self.catalog.default_advisor_cost,"mio_research_pp_per_day":self.catalog.mio_daily_pp},"catalog_counts":{"focuses":len(self.catalog.focuses),"laws":len(self.catalog.laws),"advisor_tokens":len(self.catalog.advisors),"decisions":len(self.catalog.decisions)}}
        if army_xp_box is not None:
            result["final_army_experience"] = army_xp_box["state"].balance
            result["source_constants"]["max_army_experience"] = self.catalog.army_xp_max
        return result
