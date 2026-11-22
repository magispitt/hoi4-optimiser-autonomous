

from __future__ import annotations

"""Thin Shared-country-event -> dated campaign coordinator bridge.

Shared owns event parsing, trigger/effect execution, timed ideas and schedule
semantics.  The Orchestrator owns chronology and composition with other campaign
subsystems.  No event effect arithmetic is duplicated here.
"""

from copy import deepcopy
from datetime import date
from typing import Any, Callable, Mapping, Sequence

from .campaign_events import DatedCampaignEvent, DatedCampaignEventCoordinator
from .model import CampaignModelError, parse_date

COUNTRY_EVENT_BRIDGE_VERSION = "0.1.0"
COUNTRY_EVENT_BRIDGE_STATUS = "SOURCE_COUNTRY_EVENT_COORDINATOR_BRIDGE"
COUNTRY_EVENT_BRIDGE_BOUNDARY = (
    "EXACT_FOR_SHARED_V0_12_SUPPORTED_EVENT_SEMANTICS; "
    "UNSUPPORTED_TRIGGERS_EFFECTS_FAIL_CLOSED; RANDOM_WINDOWS_MATERIALIZED_BY_SCENARIO_SEED"
)


class CountryEventBridgeError(CampaignModelError):
    pass


class SourceCountryEventBridge:
    """Expose Shared pending country events as ``DatedCampaignEvent`` objects.

    ``campaign_state`` is an ordinary mapping with a serialized Shared
    ``CountryState`` under ``country_state``.  This keeps coordinator snapshots
    hashable/serializable and makes the bridge suitable for future FactionState
    composition.
    """

    def __init__(self, shared_bridge, *, scenario_seed: int = 0,
                 option_policy: Mapping[str, str] | Callable[[str, Mapping[str, Any]], str | None] | None = None,
                 world_state: Mapping[str, Any] | None = None):
        self.shared = shared_bridge
        self.runtime = shared_bridge.country_event_runtime
        self.CountryState = shared_bridge.CountryState
        self.scenario_seed = int(scenario_seed)
        self.option_policy = option_policy
        self.world_state = deepcopy(dict(world_state or {}))

    def _country(self, campaign_state: Mapping[str, Any]):
        raw=campaign_state.get("country_state")
        if not isinstance(raw, Mapping):
            raise CountryEventBridgeError("campaign state must contain serialized country_state mapping")
        return self.CountryState.from_dict(raw)

    def _option(self, event_id: str, campaign_state: Mapping[str, Any]) -> str | None:
        if callable(self.option_policy):
            return self.option_policy(event_id,campaign_state)
        if isinstance(self.option_policy, Mapping):
            v=self.option_policy.get(event_id)
            return None if v is None else str(v)
        return None

    def predictor(self, campaign_state: Mapping[str, Any], processed_through: date, end_date: date) -> Sequence[DatedCampaignEvent]:
        c=self._country(campaign_state); out=[]
        for row in c.scheduled_country_events:
            due=self.runtime.materialize_due_date(row,scenario_seed=self.scenario_seed)
            if due <= processed_through or due > end_date: continue
            out.append(DatedCampaignEvent.from_values(
                str(row["schedule_id"]),"country_event",due,"start_of_day",
                {"schedule_id":str(row["schedule_id"]),"event_id":str(row["event_id"])},
                provenance="shared_country_event_schedule",
            ))
        for iid, raw_expiry in c.timed_ideas.items():
            expiry=parse_date(raw_expiry)
            if expiry <= processed_through or expiry > end_date: continue
            out.append(DatedCampaignEvent.from_values(
                f"timedidea:{c.country_tag}:{iid}:{expiry.isoformat()}","timed_idea_expiry",expiry,"start_of_day",
                {"idea_id":iid},provenance="shared_timed_idea_expiry",
            ))
        return tuple(out)

    def apply(self, campaign_state: Mapping[str, Any], events: Sequence[DatedCampaignEvent]) -> Mapping[str, Any]:
        out=deepcopy(dict(campaign_state)); c=self._country(out)
        audit=list(out.get("country_event_audit",()) or ())
        for ev in events:
            if ev.kind == "timed_idea_expiry":
                expired=self.runtime.expire_timed_ideas(c,ev.event_date)
                audit.append({"event_id":ev.event_id,"kind":ev.kind,"date":ev.event_date.isoformat(),"expired_ideas":list(expired)})
                continue
            if ev.kind != "country_event":
                raise CountryEventBridgeError(f"unexpected bridge event kind {ev.kind!r}")
            sid=str(ev.payload.get("schedule_id","")); eid=str(ev.payload.get("event_id",""))
            matches=[x for x in c.scheduled_country_events if str(x.get("schedule_id"))==sid]
            if len(matches)!=1:
                raise CountryEventBridgeError(f"pending country-event schedule {sid!r} not found exactly once")
            c.scheduled_country_events.remove(matches[0])
            option=self._option(eid,out)
            result=self.runtime.fire(c,eid,current_date=ev.event_date,option_name=option,
                                     scenario_seed=self.scenario_seed,world=self.world_state)
            audit.append({"event_id":ev.event_id,"kind":ev.kind,"script_event_id":eid,"date":ev.event_date.isoformat(),
                          "status":result.status,"selected_option":result.selected_option,
                          "scheduled_event_ids":list(result.scheduled_event_ids),"timed_idea_ids":list(result.timed_idea_ids),
                          "warnings":list(result.warnings)})
        out["country_state"]=c.to_dict(); out["country_event_audit"]=audit
        return out

    @staticmethod
    def passthrough_advance(campaign_state: Mapping[str, Any], start_date: date, end_date: date) -> Mapping[str, Any]:
        return deepcopy(dict(campaign_state))

    def run(self, *, country_state: Mapping[str, Any], start_date: date | str, end_date: date | str,
            advance: Callable[[Mapping[str, Any], date, date], Mapping[str, Any]] | None = None,
            initial_campaign_state: Mapping[str, Any] | None = None):
        state=deepcopy(dict(initial_campaign_state or {})); state["country_state"]=deepcopy(dict(country_state))
        return DatedCampaignEventCoordinator().run(
            start_date=start_date,end_date=end_date,initial_state=state,
            predictor=self.predictor,advance=advance or self.passthrough_advance,apply=self.apply,
        )

