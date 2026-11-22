from __future__ import annotations

"""Source-backed scheduled country-event catalogue and bounded runtime.

This module owns the *script semantics* needed to preserve and execute dated
``country_event`` chains.  The Campaign Orchestrator remains responsible for
coordinating these discrete events with research, construction, production,
and other continuous campaign owners.

The runtime is intentionally fail-closed.  It executes only effect/condition
shapes that it can prove from the supplied country/world state.  Random-list
selection and ``random_days`` are deterministic for a supplied scenario seed,
so repeated event prediction is idempotent and shard-safe.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from hashlib import sha256
from typing import Any, Mapping, Sequence
import random

from .clausewitz import Assignment, Bare, Block, Scalar, scalar, to_python
from .model import CountryState

COUNTRY_EVENT_VERSION = "0.1.0"
COUNTRY_EVENT_STATUS = "SOURCE_BACKED_SCHEDULED_COUNTRY_EVENT_RUNTIME"


class CountryEventError(ValueError):
    pass


def _as_int(v: Any, default: int = 0) -> int:
    try:
        if isinstance(v, bool): return default
        return int(float(v))
    except Exception:
        return default


def _stable_offset(seed: int, schedule_id: str, random_days: int) -> int:
    if random_days <= 0:
        return 0
    raw = f"{int(seed)}|{schedule_id}".encode()
    n = int.from_bytes(sha256(raw).digest()[:8], "big")
    return n % (random_days + 1)


def make_schedule(*, event_id: str, base_date: date, days: int = 0, random_days: int = 0,
                  source: str, line: int | None, origin: str, ordinal: int = 0) -> dict[str, Any]:
    if days < 0 or random_days < 0:
        raise CountryEventError("country_event days/random_days must be nonnegative")
    material = f"{event_id}|{base_date.isoformat()}|{days}|{random_days}|{source}|{line}|{origin}|{ordinal}"
    sid = "countryschedule-" + sha256(material.encode()).hexdigest()[:20]
    return {
        "schedule_id": sid,
        "event_id": str(event_id),
        "base_date": base_date.isoformat(),
        "days": int(days),
        "random_days": int(random_days),
        "earliest_date": (base_date + timedelta(days=int(days))).isoformat(),
        "latest_date": (base_date + timedelta(days=int(days) + int(random_days))).isoformat(),
        "source": str(source),
        "line": line,
        "origin": str(origin),
        "status": "SOURCE_WINDOW_PRESERVED",
    }


def materialized_schedule_date(schedule: Mapping[str, Any], *, scenario_seed: int = 0) -> date:
    base = date.fromisoformat(str(schedule["base_date"]))
    days = _as_int(schedule.get("days"), 0)
    random_days = _as_int(schedule.get("random_days"), 0)
    return base + timedelta(days=days + _stable_offset(scenario_seed, str(schedule["schedule_id"]), random_days))


@dataclass(frozen=True, slots=True)
class CountryEventOption:
    name: str
    source_line: int | None
    block: Block


@dataclass(frozen=True, slots=True)
class CountryEventDefinition:
    event_id: str
    source: str
    source_line: int | None
    trigger: Block | Scalar | None
    immediate: Block | None
    options: tuple[CountryEventOption, ...]
    hidden: bool
    triggered_only: bool


class CountryEventCatalog:
    def __init__(self, compiler):
        self.compiler = compiler
        self._events: dict[str, CountryEventDefinition] | None = None

    @property
    def events(self) -> Mapping[str, CountryEventDefinition]:
        if self._events is None:
            self._events = self._compile()
        return self._events

    def _compile(self) -> dict[str, CountryEventDefinition]:
        out: dict[str, CountryEventDefinition] = {}
        for sf in self.compiler.source.iter_files("events/"):
            try:
                ast = self.compiler.parser.parse(sf.text())
            except Exception:
                continue
            for a in ast.assignments("country_event"):
                if not isinstance(a.value, Block):
                    continue
                eid = scalar(a.value.getone("id"), None)
                if eid is None:
                    continue
                eid = str(eid)
                if eid in out:
                    raise CountryEventError(f"duplicate country_event id {eid!r}")
                immediate = a.value.getone("immediate")
                trigger = a.value.getone("trigger")
                opts = []
                for oa in a.value.assignments("option"):
                    if not isinstance(oa.value, Block):
                        continue
                    name = scalar(oa.value.getone("name"), None)
                    if name is None:
                        name = f"{eid}:option@L{oa.line}"
                    opts.append(CountryEventOption(str(name), oa.line, oa.value))
                out[eid] = CountryEventDefinition(
                    eid, sf.path, a.line, trigger,
                    immediate if isinstance(immediate, Block) else None,
                    tuple(opts), bool(scalar(a.value.getone("hidden"), False)),
                    bool(scalar(a.value.getone("is_triggered_only"), False)),
                )
        return out

    def get(self, event_id: str) -> CountryEventDefinition:
        try:
            return self.events[str(event_id)]
        except KeyError as exc:
            raise CountryEventError(f"country_event definition not found: {event_id}") from exc


class CountryEventConditionEvaluator:
    """Small fail-closed evaluator for country-event trigger/option conditions."""
    def __init__(self, state: CountryState, *, current_date: date, world: Mapping[str, Any] | None = None):
        self.state = state
        self.current_date = current_date
        self.world = dict(world or {})

    def eval(self, v) -> bool | None:
        if isinstance(v, Scalar):
            return v.value if isinstance(v.value, bool) else None
        if not isinstance(v, Block):
            return None
        vals: list[bool | None] = []
        for st in v.items:
            if isinstance(st, Bare):
                vals.append(self.eval(st.value)); continue
            k = st.key.lower(); x = st.value
            if k == "always": vals.append(bool(scalar(x, False)))
            elif k == "has_dlc": vals.append(str(scalar(x, "")) in self.state.enabled_dlcs)
            elif k == "has_idea": vals.append(str(scalar(x, "")) in self.state.ideas)
            elif k == "has_country_flag": vals.append(str(scalar(x, "")) in self.state.flags)
            elif k in {"not", "nor"}:
                z = self.eval(x); vals.append(None if z is None else not z)
            elif k == "and": vals.append(self._combine(self._children(x), True))
            elif k == "or": vals.append(self._combine(self._children(x), False))
            elif k == "date":
                raw = str(scalar(x, ""))
                try:
                    target = date.fromisoformat(raw.replace(".", "-"))
                except Exception:
                    vals.append(None); continue
                if st.operator == "<": vals.append(self.current_date < target)
                elif st.operator == ">": vals.append(self.current_date > target)
                elif st.operator in {"=", "=="}: vals.append(self.current_date == target)
                elif st.operator == "<=": vals.append(self.current_date <= target)
                elif st.operator == ">=": vals.append(self.current_date >= target)
                else: vals.append(None)
            else:
                # Optional caller-supplied world booleans can prove simple named gates.
                key = f"{st.key}:{scalar(x, '')}"
                vals.append(self.world.get(key) if isinstance(self.world.get(key), bool) else None)
        return self._combine(vals, True)

    def _children(self, v):
        if not isinstance(v, Block): return [None]
        return [self.eval(Block((x,))) for x in v.items]

    @staticmethod
    def _combine(vals: Sequence[bool | None], all_mode: bool) -> bool | None:
        vals = list(vals)
        if all_mode:
            if any(x is False for x in vals): return False
            if vals and all(x is True for x in vals): return True
            return True if not vals else None
        if any(x is True for x in vals): return True
        if vals and all(x is False for x in vals): return False
        return False if not vals else None


@dataclass(frozen=True, slots=True)
class CountryEventFireResult:
    event_id: str
    event_date: str
    status: str
    selected_option: str | None
    scheduled_event_ids: tuple[str, ...]
    timed_idea_ids: tuple[str, ...]
    warnings: tuple[str, ...]


class CountryEventRuntime:
    def __init__(self, compiler):
        self.compiler = compiler
        self.catalog = CountryEventCatalog(compiler)

    def materialize_due_date(self, schedule: Mapping[str, Any], *, scenario_seed: int = 0) -> date:
        return materialized_schedule_date(schedule, scenario_seed=scenario_seed)

    def expire_timed_ideas(self, state: CountryState, through_date: date) -> tuple[str, ...]:
        expired = []
        for iid, raw in list(state.timed_ideas.items()):
            try: expiry = date.fromisoformat(str(raw))
            except Exception: continue
            if expiry <= through_date:
                state.ideas.discard(iid); state.timed_ideas.pop(iid, None); expired.append(iid)
        if expired:
            self.compiler.refresh_effects(state)
        return tuple(sorted(expired))

    def legal_options(self, state: CountryState, event_id: str, *, current_date: date,
                      world: Mapping[str, Any] | None = None) -> tuple[str, ...]:
        ev = self.catalog.get(event_id)
        out = []
        cond = CountryEventConditionEvaluator(state, current_date=current_date, world=world)
        for opt in ev.options:
            avail = opt.block.getone("available")
            z = cond.eval(avail) if avail is not None else True
            if z is True: out.append(opt.name)
            elif z is None:
                # Unknown availability is not treated as legal by default.
                continue
        return tuple(out)

    def fire(self, state: CountryState, event_id: str, *, current_date: date,
             option_name: str | None = None, scenario_seed: int = 0,
             world: Mapping[str, Any] | None = None) -> CountryEventFireResult:
        ev = self.catalog.get(event_id)
        cond = CountryEventConditionEvaluator(state, current_date=current_date, world=world)
        if ev.trigger is not None:
            z = cond.eval(ev.trigger)
            if z is False:
                return CountryEventFireResult(event_id,current_date.isoformat(),"TRIGGER_FALSE",None,(),(),())
            if z is None:
                raise CountryEventError(f"event {event_id} trigger cannot be proved from represented state")

        before_schedules = {x.get("schedule_id") for x in state.scheduled_country_events}
        before_timed = set(state.timed_ideas)
        warnings: list[str] = []
        if ev.immediate is not None:
            self._apply_effect_block(ev.immediate, state, current_date=current_date,
                                     scenario_seed=scenario_seed, world=world,
                                     origin=f"event:{event_id}:immediate", warnings=warnings)

        selected = None
        if ev.options:
            legal = self.legal_options(state,event_id,current_date=current_date,world=world)
            if option_name is None:
                if len(legal) != 1:
                    raise CountryEventError(f"event {event_id} requires explicit option; legal options={list(legal)}")
                option_name = legal[0]
            if option_name not in legal:
                raise CountryEventError(f"event {event_id} option {option_name!r} is not provably legal; legal={list(legal)}")
            opt = next(x for x in ev.options if x.name == option_name)
            selected = option_name
            self._apply_effect_block(opt.block, state, current_date=current_date,
                                     scenario_seed=scenario_seed, world=world,
                                     origin=f"event:{event_id}:option:{option_name}", warnings=warnings,
                                     skip_keys={"name","ai_chance","available","trigger"})

        self.compiler.refresh_effects(state)
        after_sched = tuple(sorted(str(x["event_id"]) for x in state.scheduled_country_events if x.get("schedule_id") not in before_schedules))
        after_timed = tuple(sorted(set(state.timed_ideas) - before_timed))
        return CountryEventFireResult(event_id,current_date.isoformat(),"FIRED",selected,after_sched,after_timed,tuple(warnings))

    def _apply_effect_block(self, block: Block, state: CountryState, *, current_date: date,
                            scenario_seed: int, world: Mapping[str, Any] | None,
                            origin: str, warnings: list[str], skip_keys: set[str] | None = None):
        skip_keys = {x.lower() for x in (skip_keys or set())}
        evcond = CountryEventConditionEvaluator(state,current_date=current_date,world=world)
        for st in block.items:
            if isinstance(st, Bare):
                continue
            k = st.key; kl = k.lower(); v = st.value
            if kl in skip_keys:
                continue
            if kl in {"hidden_effect","custom_effect_tooltip"} and isinstance(v,Block):
                self._apply_effect_block(v,state,current_date=current_date,scenario_seed=scenario_seed,world=world,origin=origin+f":{kl}",warnings=warnings); continue
            if kl in {"if","if_"} and isinstance(v,Block):
                lim=v.getone("limit"); z=evcond.eval(lim) if lim is not None else None
                then_items=[x for x in v.items if not (isinstance(x,Assignment) and x.key.lower() in {"limit","else","else_if"})]
                els=v.getone("else")
                if z is True:
                    self._apply_effect_block(Block(tuple(then_items)),state,current_date=current_date,scenario_seed=scenario_seed,world=world,origin=origin+":if",warnings=warnings)
                elif z is False and isinstance(els,Block):
                    self._apply_effect_block(els,state,current_date=current_date,scenario_seed=scenario_seed,world=world,origin=origin+":else",warnings=warnings)
                else:
                    raise CountryEventError(f"{origin}: conditional effect cannot be proved")
                continue
            if kl == "random_list" and isinstance(v,Block):
                choices=[]
                for a in v.assignments():
                    try: w=float(a.key)
                    except Exception: continue
                    if w > 0 and isinstance(a.value,Block): choices.append((w,a))
                if not choices: raise CountryEventError(f"{origin}: random_list has no positive weighted blocks")
                total=sum(w for w,_ in choices)
                key=f"{scenario_seed}|{origin}|{st.line}|random_list"
                rr=random.Random(int.from_bytes(sha256(key.encode()).digest()[:8],"big"))
                r=rr.random()*total; acc=0.0; chosen=choices[-1][1]
                for w,a in choices:
                    acc+=w
                    if r < acc: chosen=a; break
                self._apply_effect_block(chosen.value,state,current_date=current_date,scenario_seed=scenario_seed,world=world,origin=origin+f":random@L{chosen.line}",warnings=warnings); continue
            if kl == "country_event":
                eid=None; days=0; random_days=0
                if isinstance(v,Scalar): eid=str(v.value)
                elif isinstance(v,Block):
                    unsupported=[a.key for a in v.assignments() if a.key.lower() not in {"id","days","random_days"}]
                    if unsupported: raise CountryEventError(f"{origin}: unsupported country_event schedule keys {sorted(set(unsupported))}")
                    q=scalar(v.getone("id"),None); eid=str(q) if q is not None else None
                    days=_as_int(scalar(v.getone("days"),0),0); random_days=_as_int(scalar(v.getone("random_days"),0),0)
                if not eid: raise CountryEventError(f"{origin}: country_event missing id")
                sch=make_schedule(event_id=eid,base_date=current_date,days=days,random_days=random_days,source=origin,line=st.line,origin=origin,ordinal=state.event_schedule_sequence)
                state.event_schedule_sequence+=1; state.scheduled_country_events.append(sch); continue
            if kl == "add_timed_idea" and isinstance(v,Block):
                iid=scalar(v.getone("idea"),None); days=scalar(v.getone("days"),None)
                if iid is None or not isinstance(days,(int,float)) or isinstance(days,bool):
                    raise CountryEventError(f"{origin}: unsupported add_timed_idea shape")
                iid=str(iid); expiry=current_date+timedelta(days=int(days))
                state.ideas.add(iid); state.timed_ideas[iid]=expiry.isoformat(); continue
            # Delegate the ordinary supported country-state mutation surface to the
            # same compiler used for history/focus effects.  Unknown effects remain
            # explicitly recorded rather than silently approximated.
            before=len(state.unresolved_effects)
            self.compiler._apply_block(Block((st,)),state,self.compiler._dlc_evaluator(state),origin=origin,allow_scopes=False)
            if len(state.unresolved_effects)>before:
                rec=state.unresolved_effects[-1]
                if rec.get("origin") == origin and rec.get("line") == st.line:
                    raise CountryEventError(f"{origin}: unsupported event effect {k!r} at line {st.line}")
