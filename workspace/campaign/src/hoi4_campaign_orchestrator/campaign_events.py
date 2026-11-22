

from __future__ import annotations

"""Dated campaign-event coordination and bounded source research-choice generation.

The Orchestrator owns *when* already-owned subsystems are advanced and when their
legal-action menus are regenerated.  It does not reproduce research, political,
construction, production, training, or combat arithmetic.

v0.41 adds two reusable pieces:

* ``BoundedResearchChoiceGenerator`` reads the Shared TechnologyCatalog's source-
  compiled prerequisites and exposes legal choices only from a caller-declared
  allowlist.
* ``DatedCampaignEventCoordinator`` arbitrates start-of-day and end-of-day event
  boundaries.  Callbacks advance the owning subsystems only to the next event,
  apply the completed event(s), and make any new decisions immediately.
"""

from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from hashlib import sha256
from typing import Any, Callable, Mapping, Sequence

from .model import CampaignModelError, canonical_json, parse_date

CAMPAIGN_EVENT_VERSION = "0.1.0"
CAMPAIGN_EVENT_STATUS = "DATED_STRATEGIC_RESEARCH_CAPITAL_EVENT_COORDINATOR"
CAMPAIGN_EVENT_BOUNDARY = (
    "EVENT_ORDERING_EXACT_WITHIN_CALLER_SUPPLIED_SOURCE_BACKED_PREDICTORS_ADVANCERS_AND_ACTION_ALLOWLISTS"
)
RESEARCH_CHOICE_VERSION = "0.1.0"
RESEARCH_CHOICE_STATUS = "BOUNDED_SOURCE_TECHNOLOGY_PREREQUISITE_CHOICE_GENERATOR"


class CampaignEventError(CampaignModelError):
    pass


@dataclass(frozen=True, slots=True)
class ResearchChoicePolicy:
    technology_ids: tuple[str, ...]
    max_ahead_years: int | None = None

    def __post_init__(self):
        if not self.technology_ids:
            raise CampaignEventError("research choice policy requires a bounded technology_ids allowlist")
        if len(set(self.technology_ids)) != len(self.technology_ids):
            raise CampaignEventError("research technology_ids must be unique")
        if self.max_ahead_years is not None and (not isinstance(self.max_ahead_years, int) or self.max_ahead_years < 0):
            raise CampaignEventError("max_ahead_years must be a nonnegative integer or None")


@dataclass(frozen=True, slots=True)
class GeneratedResearchChoice:
    generator_id: str
    slot: int
    technology_id: str
    start_year: int | None
    categories: tuple[str, ...]
    source: str
    prerequisite_all: tuple[str, ...]
    prerequisite_any: tuple[str, ...]

    def task_payload(self, *, not_before: date | str, bonus_patch_id: str | None = None,
                     research_speed_factor_addition: float = 0.0,
                     mio_organization_id: str | None = None) -> dict[str, Any]:
        return {
            "technology_id": self.technology_id,
            "slot": self.slot,
            "not_before": parse_date(not_before).isoformat(),
            "bonus_patch_id": bonus_patch_id,
            "research_speed_factor_addition": float(research_speed_factor_addition),
            "mio_organization_id": mio_organization_id,
        }


class BoundedResearchChoiceGenerator:
    """Generate source-prerequisite-legal research choices for currently free slots.

    The Shared ``TechnologyCatalog`` remains the source of truth for technology
    identity, start year, categories and path prerequisites.  This generator is
    intentionally bounded by an explicit allowlist; it is a campaign branching
    layer, not a second technology compiler or research-time calculator.
    """

    def __init__(self, technology_catalog, policy: ResearchChoicePolicy):
        self.catalog = technology_catalog
        self.policy = policy
        records = getattr(technology_catalog, "records", None)
        if not isinstance(records, Mapping):
            raise CampaignEventError("technology_catalog must expose a records mapping")
        missing = sorted(set(policy.technology_ids) - set(records))
        if missing:
            raise CampaignEventError(f"research allowlist contains unknown technologies: {missing}")

    @staticmethod
    def _continuation_sets(country_state: Mapping[str, Any], continuation: Mapping[str, Any] | None):
        cont = dict(continuation or {})
        researched = set(map(str, country_state.get("technologies", ()) or ()))
        researched.update(map(str, cont.get("researched_technologies", ()) or ()))
        active_raw = dict(cont.get("active_tasks", {}) or {})
        active_slots: set[int] = set()
        active_techs: set[str] = set()
        for raw_slot, raw in active_raw.items():
            if not isinstance(raw, Mapping):
                raise CampaignEventError(f"research continuation active_tasks[{raw_slot!r}] is not a mapping")
            try:
                slot = int(raw_slot)
            except Exception as exc:
                raise CampaignEventError(f"invalid research continuation slot {raw_slot!r}") from exc
            tid = str(raw.get("technology_id", "")).strip()
            if not tid:
                raise CampaignEventError(f"research continuation active task in slot {slot} lacks technology_id")
            active_slots.add(slot); active_techs.add(tid)
        return researched, active_slots, active_techs

    def generate(self, country_state: Mapping[str, Any], *, at_date: date | str,
                 continuation: Mapping[str, Any] | None = None) -> tuple[GeneratedResearchChoice, ...]:
        at = parse_date(at_date)
        slots = int(country_state.get("research_slots", 0) or 0)
        if slots < 1:
            raise CampaignEventError("country state research_slots must be positive")
        researched, active_slots, active_techs = self._continuation_sets(country_state, continuation)
        out: list[GeneratedResearchChoice] = []
        for slot in range(slots):
            if slot in active_slots:
                continue
            for tid in self.policy.technology_ids:
                if tid in researched or tid in active_techs:
                    continue
                rec = self.catalog.records[tid]
                if self.policy.max_ahead_years is not None and rec.start_year is not None:
                    if rec.start_year > at.year + self.policy.max_ahead_years:
                        continue
                if any(x not in researched for x in rec.prerequisite_all):
                    continue
                if rec.prerequisite_any and not any(x in researched for x in rec.prerequisite_any):
                    continue
                gid = f"research:slot{slot}:{tid}"
                out.append(GeneratedResearchChoice(
                    gid, slot, tid, rec.start_year, tuple(rec.categories), str(rec.source),
                    tuple(rec.prerequisite_all), tuple(rec.prerequisite_any),
                ))
        return tuple(sorted(out, key=lambda x: (x.slot, x.technology_id)))


@dataclass(frozen=True, slots=True)
class DatedCampaignEvent:
    event_id: str
    kind: str
    event_date: date
    phase: str  # start_of_day | end_of_day
    payload: Mapping[str, Any]
    provenance: str = "declared_event_predictor"

    def __post_init__(self):
        if not self.event_id or not self.kind:
            raise CampaignEventError("event_id and kind must be nonblank")
        if self.phase not in {"start_of_day", "end_of_day"}:
            raise CampaignEventError("event phase must be start_of_day or end_of_day")

    @classmethod
    def from_values(cls, event_id: str, kind: str, event_date: date | str, phase: str,
                    payload: Mapping[str, Any] | None = None, provenance: str = "declared_event_predictor"):
        return cls(str(event_id), str(kind), parse_date(event_date), str(phase), deepcopy(dict(payload or {})), str(provenance))

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self); out["event_date"] = self.event_date.isoformat(); return out


@dataclass(frozen=True, slots=True)
class CampaignEventBatchAudit:
    batch_index: int
    event_date: str
    phase: str
    event_ids: tuple[str, ...]
    event_kinds: tuple[str, ...]
    advanced_from: str | None
    advanced_through: str | None
    state_fingerprint_after: str


@dataclass(frozen=True, slots=True)
class CampaignEventCoordinatorResult:
    status: str
    version: str
    start_date: str
    end_date: str
    processed_through: str
    event_count: int
    batches: tuple[CampaignEventBatchAudit, ...]
    final_state: Mapping[str, Any]
    boundary: str = CAMPAIGN_EVENT_BOUNDARY

    def to_dict(self) -> dict[str, Any]:
        out = {
            "status": self.status, "version": self.version,
            "start_date": self.start_date, "end_date": self.end_date,
            "processed_through": self.processed_through,
            "event_count": self.event_count,
            "batches": [asdict(x) for x in self.batches],
            "final_state": deepcopy(dict(self.final_state)),
            "boundary": self.boundary,
        }
        out["fingerprint"] = "eventcoord-" + sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out


class DatedCampaignEventCoordinator:
    """Advance all campaign subsystems only to the next dated event boundary.

    ``predictor`` returns pending source/model events from the *current* state.
    ``advance`` advances every continuous owner from the day after
    ``processed_through`` through a requested inclusive date.  ``apply`` mutates
    only the discrete state caused by a completed event batch. ``decide`` may
    start/schedule new actions immediately after a batch (or at campaign start).

    Start-of-day events are applied before that calendar day's continuous
    arithmetic. End-of-day events are applied after that day's arithmetic. This
    lets strategic modifier changes coexist with research/construction events
    without replaying or double-processing a day.
    """

    def __init__(self, *, max_event_batches: int = 1000):
        if not isinstance(max_event_batches, int) or max_event_batches < 1:
            raise CampaignEventError("max_event_batches must be a positive integer")
        self.max_event_batches = max_event_batches

    @staticmethod
    def _state_fingerprint(state: Mapping[str, Any]) -> str:
        def norm(v):
            if isinstance(v, date): return v.isoformat()
            if isinstance(v, Mapping): return {str(k):norm(x) for k,x in v.items()}
            if isinstance(v, (list,tuple)): return [norm(x) for x in v]
            return v
        return "eventstate-" + sha256(canonical_json(norm(state)).encode()).hexdigest()[:20]

    def run(
        self, *, start_date: date | str, end_date: date | str, initial_state: Mapping[str, Any],
        predictor: Callable[[Mapping[str, Any], date, date], Sequence[DatedCampaignEvent]],
        advance: Callable[[Mapping[str, Any], date, date], Mapping[str, Any]],
        apply: Callable[[Mapping[str, Any], Sequence[DatedCampaignEvent]], Mapping[str, Any]],
        decide: Callable[[Mapping[str, Any], date, str], Mapping[str, Any]] | None = None,
    ) -> CampaignEventCoordinatorResult:
        start = parse_date(start_date); end = parse_date(end_date)
        if end < start: raise CampaignEventError("end_date precedes start_date")
        state = deepcopy(dict(initial_state))
        processed_through = start - timedelta(days=1)
        seen: set[str] = set(); audits: list[CampaignEventBatchAudit] = []
        if decide is not None:
            state = deepcopy(dict(decide(state, start, "initial")))

        for batch_index in range(1, self.max_event_batches + 1):
            raw = tuple(predictor(state, processed_through, end) or ())
            events: list[DatedCampaignEvent] = []
            ids=set()
            for ev in raw:
                if not isinstance(ev, DatedCampaignEvent):
                    raise CampaignEventError("predictor must return DatedCampaignEvent objects")
                if ev.event_id in seen or ev.event_id in ids:
                    raise CampaignEventError(f"predictor repeated already-processed/duplicate event_id {ev.event_id!r}")
                if ev.event_date < start or ev.event_date > end:
                    continue
                required_before = ev.event_date - timedelta(days=1) if ev.phase == "start_of_day" else ev.event_date
                if required_before < processed_through:
                    raise CampaignEventError(f"event {ev.event_id!r} is earlier than the already processed campaign clock")
                ids.add(ev.event_id); events.append(ev)
            if not events:
                if processed_through < end:
                    seg_start = processed_through + timedelta(days=1)
                    state = deepcopy(dict(advance(state, seg_start, end)))
                    processed_through = end
                break

            def k(ev: DatedCampaignEvent):
                return (ev.event_date, 0 if ev.phase == "start_of_day" else 1, ev.kind, ev.event_id)
            first = min(events, key=k)
            same = tuple(sorted((ev for ev in events if ev.event_date == first.event_date and ev.phase == first.phase), key=k))
            target = first.event_date - timedelta(days=1) if first.phase == "start_of_day" else first.event_date
            adv_from = None; adv_through = None
            if target > processed_through:
                seg_start = processed_through + timedelta(days=1)
                adv_from = seg_start.isoformat(); adv_through = target.isoformat()
                state = deepcopy(dict(advance(state, seg_start, target)))
                processed_through = target
            state = deepcopy(dict(apply(state, same)))
            seen.update(ev.event_id for ev in same)
            if decide is not None:
                decision_date = first.event_date if first.phase == "start_of_day" else first.event_date + timedelta(days=1)
                state = deepcopy(dict(decide(state, decision_date, first.phase)))
            audits.append(CampaignEventBatchAudit(
                batch_index, first.event_date.isoformat(), first.phase,
                tuple(ev.event_id for ev in same), tuple(ev.kind for ev in same),
                adv_from, adv_through, self._state_fingerprint(state),
            ))
        else:
            raise CampaignEventError("maximum event-batch count reached before horizon")

        return CampaignEventCoordinatorResult(
            CAMPAIGN_EVENT_STATUS, CAMPAIGN_EVENT_VERSION, start.isoformat(), end.isoformat(),
            processed_through.isoformat(), len(seen), tuple(audits), state,
        )

