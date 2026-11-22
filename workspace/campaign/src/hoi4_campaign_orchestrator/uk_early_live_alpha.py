
from __future__ import annotations

"""Fresh bounded UK advisor view for the continuous-play alpha.

This module does not run HOI4 mechanics.  It renders a newly searched integrated
play-along frontier into dated instructions.  Unlike the frozen v0.63 artifact,
it is intended for a post-replay frontier (for example the source-backed May-31
Limited Conscription replan) and therefore binds every instruction to the fresh
frontier fingerprint rather than carrying stale provenance forward.
"""

from hashlib import sha256
import json
from typing import Any, Mapping

LIVE_ALPHA_ADVISOR_SCHEMA = 1
LIVE_ALPHA_ADVISOR_VERSION = "0.1.0"
LIVE_ALPHA_ADVISOR_STATUS = "FRESH_DATED_VIEW_OF_REOPTIMISED_INTEGRATED_FRONTIER"
LIVE_ALPHA_ADVISOR_BOUNDARY = (
    "BOUNDED UK EARLY-GAME VIEW OVER A FRESH INTEGRATED FRONTIER; THE FRONTIER'S DECLARED "
    "CONSTRUCTION/LAW/PRODUCTION UNIVERSE AND 1936-09-01 HORIZON REMAIN THE MODEL BOUNDARY"
)


class UKEarlyLiveAlphaError(ValueError):
    pass


def _canon(v: Any) -> str:
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _fp(payload: Mapping[str, Any]) -> str:
    return "livealphaadvisor-" + sha256(_canon(payload).encode("utf-8")).hexdigest()[:24]


_FOCUS_LABELS = {
    "ENG_steady_as_she_goes": "Steady as She Goes",
    "ENG_home_defence": "Home Defence",
    "ENG_prepare_for_the_inevitable": "Prepare for the Inevitable",
    "limited_rearmament_focus": "Limited Rearmament",
}
_TECH_LABELS = {
    "basic_fortification_tech": "Basic Fortification",
    "basic_machine_tools": "Basic Machine Tools",
    "construction1": "Construction I",
    "mechanical_computing": "Mechanical Computing",
    "coastal_fort_tech_1": "Coastal Fort I",
    "concentrated_industry": "Concentrated Industry",
    "dispersed_industry": "Dispersed Industry",
}
_EQUIP_LABELS = {
    "artillery_equipment_1": "Artillery Equipment I",
    "infantry_equipment_1": "Infantry Equipment I",
    "support_equipment_1": "Support Equipment I",
}
_BUILDING_LABELS = {
    "industrial_complex": "Civilian Factory",
    "arms_factory": "Military Factory",
    "dockyard": "Dockyard",
}
_DEFAULT_STATE_LABELS = {"119": "Northern Ireland", "120": "Scottish Highlands", "121": "Scottish Lowlands"}


def _action(action_id: str, category: str, when: str, instruction: str, provenance: str, rationale: str, raw_ids: list[str]) -> dict[str, Any]:
    return {
        "action_id": action_id,
        "category": category,
        "date": when,
        "instruction": instruction,
        "provenance": provenance,
        "rationale": rationale,
        "raw_ids": raw_ids,
    }


def build_fresh_uk_early_advisor(frontier: Mapping[str, Any], *, state_labels: Mapping[str | int, str] | None = None) -> dict[str, Any]:
    """Render the unique fieldability winner of a fresh integrated frontier.

    The renderer derives dates/IDs from the frontier itself.  It fails closed if the
    expected early-UK structure is absent rather than filling missing decisions from the
    old v0.63 advisor.
    """
    ffp = str(frontier.get("fingerprint", ""))
    if not ffp.startswith("integratedplayalongsearch-"):
        raise UKEarlyLiveAlphaError("frontier is not an integrated play-along result")
    root = frontier.get("root_node")
    if not isinstance(root, Mapping) or str(root.get("country_tag", "")) != "ENG":
        raise UKEarlyLiveAlphaError("fresh UK alpha currently supports only ENG")
    selected_path = frontier.get("recommended_for_fieldable_force")
    if not isinstance(selected_path, str) or not selected_path:
        raise UKEarlyLiveAlphaError("fresh frontier lacks a unique fieldability winner")
    candidates = frontier.get("candidates")
    if not isinstance(candidates, list):
        raise UKEarlyLiveAlphaError("frontier candidates are missing")
    matches = [x for x in candidates if isinstance(x, Mapping) and x.get("path_id") == selected_path]
    if len(matches) != 1:
        raise UKEarlyLiveAlphaError("selected path is not uniquely present")
    cand = matches[0]
    leaf = cand.get("leaf")
    metrics = cand.get("fieldable_metrics")
    if not isinstance(leaf, Mapping) or not isinstance(metrics, Mapping):
        raise UKEarlyLiveAlphaError("selected candidate is incomplete")
    dates = cand.get("decision_dates")
    if not isinstance(dates, Mapping):
        raise UKEarlyLiveAlphaError("selected candidate decision dates are missing")
    labels = dict(_DEFAULT_STATE_LABELS)
    labels.update({str(k): str(v) for k, v in (state_labels or {}).items()})

    actions: list[dict[str, Any]] = []
    # Opening focus is part of the exact declared root history.
    focus_history = list(root.get("focus_history", ()))
    if len(focus_history) < 3 or focus_history[:3] != ["ENG_steady_as_she_goes", "ENG_home_defence", "ENG_prepare_for_the_inevitable"]:
        raise UKEarlyLiveAlphaError("fresh root does not carry the declared UK focus prefix")
    actions.append(_action("focus:opening", "focus", "1936-01-01", "Start national focus Steady as She Goes.", ffp, "Opening focus on the freshly re-optimised integrated chronology.", [focus_history[0]]))

    tasks = root.get("declared_research_tasks")
    if not isinstance(tasks, list) or len(tasks) != 4:
        raise UKEarlyLiveAlphaError("opening four-slot research schedule is missing")
    opening_techs = [str(x.get("technology_id")) for x in sorted(tasks, key=lambda x: int(x.get("slot", 0)))]
    actions.append(_action(
        "research:opening", "research", "1936-01-01",
        "Fill research slots — " + ", ".join(f"slot {i+1}: {_TECH_LABELS.get(t,t)}" for i,t in enumerate(opening_techs)) + ".",
        ffp, "Exact opening research schedule retained by the fresh integrated frontier.", opening_techs,
    ))

    opening_con = root.get("declared_construction")
    if not isinstance(opening_con, list) or len(opening_con) != 1:
        raise UKEarlyLiveAlphaError("opening construction is missing")
    oc = opening_con[0]; ob = str(oc.get("building_id")); osid = str(oc.get("state_id"));
    actions.append(_action("construction:opening", "construction", "1936-01-01", f"Start a {_BUILDING_LABELS.get(ob,ob)} in {labels.get(osid,'state '+osid)}.", ffp, "Common construction prefix retained by the fresh frontier.", [ob, osid]))

    production = root.get("production")
    lines = production.get("production_lines") if isinstance(production, Mapping) else None
    if not isinstance(lines, list) or not lines:
        raise UKEarlyLiveAlphaError("opening production lines are missing")
    line_parts=[]; line_ids=[]
    for row in lines:
        eq=str(row.get("equipment_id")); fac=int(row.get("factories",0)); line_ids.append(eq); line_parts.append(f"{fac} MIL → {_EQUIP_LABELS.get(eq,eq)}")
    actions.append(_action("production:opening", "production", "1936-01-01", "Use the represented ground-equipment baseline: " + ", ".join(line_parts) + ".", ffp, "Demand-allocated opening production carried by the fresh integrated search.", line_ids))

    profile=frontier.get("force_profile")
    if not isinstance(profile, Mapping): raise UKEarlyLiveAlphaError("force profile is missing")
    ep=profile.get("equipment_profile") if isinstance(profile.get("equipment_profile"), Mapping) else {}
    target=int(ep.get("target_force_count",0)); template=str(ep.get("template_id",""))
    actions.append(_action("training:target", "training", "1936-01-01", f"Queue {target} copies of the declared reference infantry division.", ffp, "This remains the bounded fieldability target, not a proof of globally optimal UK force composition.", [template]))

    prefix_batches = root.get("prefix_batches")
    if not isinstance(prefix_batches, list): raise UKEarlyLiveAlphaError("root prefix batches are missing")
    for batch in prefix_batches:
        selected = batch.get("selected_focus") if isinstance(batch, Mapping) else None
        if selected:
            fid=str(selected); when=str(batch.get("event_date"));
            actions.append(_action(f"focus:{fid}","focus",when,f"Start national focus {_FOCUS_LABELS.get(fid,fid)}.",ffp,"Selected from the source-generated legal focus menu on the fresh chronology.",[fid]))

    first_choice=str(cand.get("first_construction_choice_id","")); first_date=str(dates.get("construction_1",""))
    parts=first_choice.split(":")
    if len(parts)<3: raise UKEarlyLiveAlphaError("first construction choice is malformed")
    bld=parts[1]; sid=parts[-1]; sid_label=sid[5:] if sid.startswith("state") else sid
    actions.append(_action("construction:first_branch","construction",first_date,f"Start a {_BUILDING_LABELS.get(bld,bld)} in {labels.get(sid_label,'state '+sid_label)}.",ffp,"Fresh integrated winner for the first post-opening construction branch.",[bld,sid,first_choice]))

    law_id=str(cand.get("law_choice_id","")); law_date=str(dates.get("law",""))
    actions.append(_action(f"law:{law_id.split(':',1)[-1]}","law",law_date,f"Change conscription law to {law_id.split(':',1)[-1].replace('_',' ').title()}.",ffp,"Fresh integrated re-optimisation certifies this law on the observed chronology.",[law_id.split(':',1)[-1]]))

    # Leaf focus starts and research refills are explicit in the terminal continuation.
    for batch in leaf.get("suffix_batches", ()) or ():
        if not isinstance(batch, Mapping): continue
        fid=batch.get("selected_focus")
        if fid:
            fid=str(fid); when=str(batch.get("event_date"))
            actions.append(_action(f"focus:{fid}","focus",when,f"Start national focus {_FOCUS_LABELS.get(fid,fid)}.",ffp,"Fresh suffix focus continuation.",[fid]))
    # limited_rearmament is sometimes carried in focus_history but its start batch belongs to the second-node prefix, not suffix.
    leaf_focus=list(leaf.get("focus_history",()) or ())
    if "limited_rearmament_focus" in leaf_focus and not any(a["action_id"]=="focus:limited_rearmament_focus" for a in actions):
        actions.append(_action("focus:limited_rearmament_focus","focus","1936-06-24","Start national focus Limited Rearmament.",ffp,"Fresh integrated continuation after Prepare for the Inevitable.",["limited_rearmament_focus"]))

    # Research history includes opening tasks plus refills. Group refills by their true not-before date.
    grouped: dict[str,list[tuple[int,str]]]={}
    for row in leaf.get("research_history",()) or ():
        when=str(row.get("not_before","")); tech=str(row.get("technology_id","")); slot=int(row.get("slot",0))
        if when > "1936-01-01": grouped.setdefault(when,[]).append((slot,tech))
    for when, rows in sorted(grouped.items()):
        rows=sorted(rows); techs=[t for _,t in rows]
        text=", ".join(_TECH_LABELS.get(t,t) for t in techs)
        actions.append(_action(f"research:refill:{when}","research",when,f"Start research: {text}.",ffp,"Fresh integrated research continuation.",techs))

    second=str(cand.get("second_construction_choice_id","")); second_date=str(dates.get("construction_2",""))
    if second:
        p=second.split(":"); bld2=p[1]; sid2=p[-1]; sid2_label=sid2[5:] if sid2.startswith("state") else sid2
        actions.append(_action("construction:second_branch","construction",second_date,f"Start a {_BUILDING_LABELS.get(bld2,bld2)} in {labels.get(sid2_label,'state '+sid2_label)}.",ffp,"Fresh integrated second construction continuation.",[bld2,sid2,second]))
    prod_choice=cand.get("production_choice_id")
    if prod_choice:
        prod_choice=str(prod_choice); eq=prod_choice.split(":",1)[1]; prod_date=str(dates.get("production",""))
        actions.append(_action(f"production:{eq}","production",prod_date,f"Assign the newly completed MIL to {_EQUIP_LABELS.get(eq,eq)}.",ffp,"Fresh integrated new-factory allocation winner.",[eq]))

    priority={"focus":0,"research":1,"construction":2,"production":3,"law":4,"training":5}
    actions.sort(key=lambda x:(x["date"],priority.get(x["category"],9),x["action_id"]))
    checkpoint={
        "date": str(leaf.get("end_date")),
        "deployed_target_forces": int(metrics.get("deployed_forces",0)),
        "queued_target_forces": int(metrics.get("queued_forces",0)),
        "last_target_deployment_date": metrics.get("last_deployment_date"),
        "limiting_dimensions": list(metrics.get("limiting_dimensions",()) or ()),
        "next_unit_training_fill": float(metrics.get("next_unit_training_fill",0.0)),
        "next_unit_equipment_fill": float(metrics.get("next_unit_equipment_fill",0.0)),
        "next_unit_manpower_fill": float(metrics.get("next_unit_manpower_fill",0.0)),
        "final_free_manpower": float(metrics.get("final_free_manpower",0.0)),
    }
    payload={
        "schema_version":LIVE_ALPHA_ADVISOR_SCHEMA,"version":LIVE_ALPHA_ADVISOR_VERSION,"status":LIVE_ALPHA_ADVISOR_STATUS,
        "boundary":LIVE_ALPHA_ADVISOR_BOUNDARY,"country_tag":"ENG",
        "objective":"maximize fieldable divisions for the declared 24-reference-infantry target",
        "source_frontier_fingerprint":ffp,"selected_path_id":selected_path,"selected_candidate_fingerprint":str(cand.get("fingerprint","")),
        "validated_through":str(leaf.get("end_date")),"actions":actions,"checkpoint":checkpoint,
        "alternate_pareto_path_ids":[str(x.get("path_id")) for x in frontier.get("pareto_frontier",()) if isinstance(x,Mapping) and x.get("path_id")!=selected_path],
        "model_boundaries":[
            "Mechanically validated only through 1936-09-01; later instructions require a fresh checkpoint/re-optimisation.",
            "The 24 reference infantry divisions remain an explicit bounded target, not a proof of globally optimal UK force composition.",
            "Construction, conscription timing and first-new-MIL allocation are jointly searched; later focus/research alternatives are not fully jointly branched.",
            "Existing-factory reassignment and equipment-model switching remain outside this validated frontier.",
            "No weighted conversion between PP, CIVs, MIL output, dockyard output and divisions is used.",
        ],
    }
    payload["fingerprint"]=_fp(payload)
    return payload


__all__=["LIVE_ALPHA_ADVISOR_SCHEMA","LIVE_ALPHA_ADVISOR_VERSION","LIVE_ALPHA_ADVISOR_STATUS","LIVE_ALPHA_ADVISOR_BOUNDARY","UKEarlyLiveAlphaError","build_fresh_uk_early_advisor"]

