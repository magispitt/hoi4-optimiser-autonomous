"""UK BBA source-backed finished-airframe to operational-wing acceptance."""

import argparse
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hoi4_campaign_orchestrator import (
    AutonomousSimpleCountryPolicyEngine, OperationalAirOwnerState,
    SharedInfrastructureBridge, SimpleCountryPolicyRequest,
    UnifiedRollingCountryCoordinator, build_air_wing_formation_action,
)
from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import CheckpointConditionedActionGenerator
from hoi4_campaign_orchestrator.checkpoint_conditioned_suffix_search import CheckpointConditionedSuffixSearchEngine
from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import canonical, digest
from hoi4_campaign_orchestrator.existing_mil_reassignments import apply_existing_mil_reassignment
from hoi4_campaign_orchestrator.finished_models import FinishedProductionModel
from hoi4_campaign_orchestrator.land_air_terminal_artifacts import iter_terminal_owners
from hoi4_campaign_orchestrator.ordinary_force_portfolio import (
    FactorizedCheckpointPortfolioSpace, OperationalAirFactorizedCheckpointPortfolioSpace,
)
from hoi4_campaign_orchestrator.operational_air_readiness import ExplicitAirWingFormationActionSpace
from hoi4_campaign_orchestrator.packed_acceptance import read_packed, read_packed_json
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState
from hoi4_campaign_orchestrator.streaming_mil_allocations import ExistingMilAllocationSpace


SELECTOR = {
    "opening_index": 5,
    "row_index": 0,
    "action_id": "production:existing-mil-reassignment:allocation:1dd8eb9c1b494037fbb7cf19",
    "outcome_index": 0,
    "terminal_owner_fingerprint": "playalongownerstate-91b8606e54c3ad3fd258dc0e",
}
FIGHTER_MODEL_ID = "aircraft-b6722f531853fcd3"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def source_audit(game_source: Path):
    paths = {
        "defines": game_source / "common/defines/00_defines.lua",
        "air_units": game_source / "common/units/air.txt",
        "airframes": game_source / "common/units/equipment/plane_airframes.txt",
        "eng_country": game_source / "history/countries/ENG - Britain.txt",
        "eng_air_oob": game_source / "history/units/ENG_1936_air_bba.txt",
        "east_anglia": game_source / "history/states/125-East Anglia.txt",
        "air_localization": game_source / "english localization/air_l_english.yml",
    }
    raw = {key: path.read_bytes() for key, path in paths.items()}
    text = {key: value.decode("utf-8-sig") for key, value in raw.items()}
    expected_hashes = {
        "defines": "405a24ce579815443cafe052cff1361e20c712ca8182e3f10ccbf45330dd4be4",
        "air_units": "13a5f3ff144c9bc754c7d7aea60d2a90cb282c335bfe312f9762785134d0c574",
        "airframes": "6bf753c2bd7ac5a79520b43b12331e0e84cd122d997378676d3facf78fa9b05a",
        "eng_country": "5d8a15ae229d98ab7da18c85a3e1ced673d8b1a29af0644b8125b76e2570aa49",
        "eng_air_oob": "1c73da15c75062c87e9ea8394d4ff45ec5835e67d743c8d5b8c3e730265ad995",
        "east_anglia": "ee523354b708af55e4711240ff5a3f099ac8c00b7813df2c6843ac9cb77d8c17",
        "air_localization": "cb8f50ce29282389a3765c1c8c0811a981d11fd261b77045678a6cef62e7d7b6",
    }
    hashes = {key: sha256(value).hexdigest() for key, value in raw.items()}
    require(hashes == expected_hashes, "audited 1.19.2 air source files changed")

    def define(name):
        match = re.search(rf"\b{name}\s*=\s*([0-9.]+)", text["defines"])
        require(match is not None, f"missing source define {name}")
        return float(match.group(1))

    require(define("AIRBASE_CAPACITY_MULT") == 200, "unexpected airbase capacity multiplier")
    require(define("AIR_WING_MAX_SIZE") == 1000, "unexpected maximum wing size")
    require(define("AIR_DEPLOYMENT_DAYS") == 2, "unexpected air deployment duration")
    require(define("AIR_WING_XP_TRAINING_MAX") == 300, "unexpected pilot exercise XP cap")
    require(define("AIR_WING_XP_TRAINING_MISSION_GAIN_DAILY") == 7, "unexpected pilot exercise XP gain")
    fighter = re.search(r"(?ms)^\s*fighter\s*=\s*\{(.*?)^\s*\}", text["air_units"])
    require(fighter and re.search(r"need\s*=\s*\{\s*small_plane_airframe\s*=\s*1\s*\}", fighter.group(1)),
            "fighter equipment need changed")
    size = re.search(r"land_air_wing_size\s*=\s*(\d+)", fighter.group(1))
    require(size and int(size.group(1)) == 100, "fighter land wing size changed")
    small_start = text["airframes"].index("small_plane_airframe = {")
    small_end = text["airframes"].index("cv_small_plane_airframe = {", small_start)
    small = text["airframes"][small_start:small_end]
    require(re.search(r"manpower\s*=\s*20(?:\.0)?\b", small),
            "small-airframe service manpower changed")
    require('set_air_oob = "ENG_1936_air_bba"' in text["eng_country"],
            "UK BBA air OOB selection changed")
    require(re.search(r"(?m)^\s*owner\s*=\s*ENG\s*$", text["east_anglia"]),
            "East Anglia starting owner changed")
    require(re.search(r"(?m)^\s*air_base\s*=\s*10\s*$", text["east_anglia"]),
            "East Anglia airbase level changed")
    oob_amounts = []
    for block in re.finditer(r"(?ms)^\s*125\s*=\s*\{(.*?)^\s*\}", text["eng_air_oob"]):
        amount = re.search(r"\bamount\s*=\s*(\d+)", block.group(1))
        if amount:
            oob_amounts.append(int(amount.group(1)))
    require(oob_amounts == [64, 48], "East Anglia starting air-wing occupancy changed")
    for phrase in (
        "Cannot create empty air wing", "Not enough service manpower",
        "There are no airplanes in reserve", "Deployment in progress",
        "can't select this Air Wing before it has been deployed",
    ):
        require(phrase in text["air_localization"], f"missing operational UI source evidence: {phrase}")
    return {
        "files": {
            key: {"path": paths[key].relative_to(game_source).as_posix(),
                  "bytes": len(raw[key]), "sha256": hashes[key]}
            for key in sorted(paths)
        },
        "values": {
            "airbase_capacity_per_level": 200, "air_wing_max_size": 1000,
            "deployment_days": 2, "fighter_land_air_wing_size": 100,
            "small_airframe_manpower_per_aircraft": 20,
            "pilot_exercise_xp_cap": 300.0, "pilot_exercise_daily_xp_gain": 7.0,
            "east_anglia_state_id": 125, "east_anglia_airbase_level": 10,
            "east_anglia_capacity": 2000, "east_anglia_starting_occupancy": 112,
        },
        "boundary": (
            "EXACT source constants/OOB/state text; BOUNDED no-air-transfer/no-occupation prefix preserves "
            "starting East Anglia occupancy/access; exercise defines are evidence only because accident "
            "selection/rounding and automatic reinforcement execution are not exposed"
        ),
    }


def selected_v081_owner(project_root: Path):
    acceptance_path = ROOT / "reference/V081_LAND_AIR_ACCEPTANCE_1.19.2.packed.json"
    terminals_path = ROOT / "reference/V081_LAND_AIR_TERMINALS_1.19.2.packed.json"
    acceptance = read_packed_json(acceptance_path)
    body = dict(acceptance); claimed = body.pop("fingerprint")
    require(claimed == "landairfieldability-" + digest(body), "v0.81 acceptance fingerprint mismatch")
    terminal_bytes = read_packed(terminals_path)
    require(sha256(terminal_bytes).hexdigest() == acceptance["rows_sha256"],
            "v0.81 terminal stream differs from acceptance")
    chosen = None
    for line in terminal_bytes.splitlines():
        row = json.loads(line)
        if row["opening_index"] == SELECTOR["opening_index"] and row["index"] == SELECTOR["row_index"]:
            require(row["action_id"] == SELECTOR["action_id"], "selected v0.81 action identity changed")
            chosen = row
            break
    require(chosen is not None, "selected v0.81 terminal row is absent")
    root = PlayalongOwnerState.from_mapping(
        acceptance["context"]["opening_owners"][SELECTOR["opening_index"]]
    )
    production_action = next(
        x for x in ExistingMilAllocationSpace(root).options() if x.option_id == SELECTOR["action_id"]
    )
    production = apply_existing_mil_reassignment(
        root.production, root.macro_continuation, root.checkpoint_date, production_action
    )
    outcome = chosen["result"]["outcomes"][SELECTOR["outcome_index"]]
    template = PlayalongOwnerState.from_mapping(acceptance["context"]["terminal_template"])
    owner = replace(
        template, production=deepcopy(production),
        macro_continuation=deepcopy(chosen["result"]["macro_continuation"]),
        force_continuation=deepcopy(outcome["force_continuation"]),
    )
    require(owner.fingerprint == outcome["terminal_owner_fingerprint"] == SELECTOR["terminal_owner_fingerprint"],
            "selected v0.81 terminal owner identity changed")
    require(outcome["aircraft"].get(FIGHTER_MODEL_ID) == 88,
            "selected v0.81 terminal no longer has 88 finished fighters")
    # Complete predecessor recovery remains separately covered by the v0.81 portable test.
    return acceptance, owner, outcome, {
        **SELECTOR, "terminal_stream_bytes": len(terminal_bytes),
        "terminal_stream_sha256": sha256(terminal_bytes).hexdigest(),
        "predecessor_acceptance_fingerprint": claimed,
    }


def run(project_root: Path, shared_src: Path, game_source: Path):
    audit = source_audit(game_source)
    predecessor, owner, predecessor_outcome, selector = selected_v081_owner(project_root)
    model = FinishedProductionModel.from_mapping(next(
        x for x in predecessor["context"]["candidates"]["models"]
        if x["model_id"] == FIGHTER_MODEL_ID
    ))
    model_raw = model.to_dict()
    require(model_raw["owner_evidence"]["result"]["stats"]["manpower"] == 20.0,
            "Air Designer service-manpower receipt differs from source")
    require("air_superiority" in model_raw["roles"] and "training" in model_raw["roles"],
            "finished fighter model lacks operational/training mission proof")

    base = {
        "base_id": "ENG-state-125", "state_id": 125,
        "owner_tag": "ENG", "controller_tag": "ENG", "level": 10, "capacity": 2000,
        "starting_occupied_aircraft": 112, "access_status": "owned_and_controlled",
        "source_path": audit["files"]["east_anglia"]["path"],
        "source_sha256": audit["files"]["east_anglia"]["sha256"],
    }
    air = OperationalAirOwnerState.initial(
        country_tag="ENG", as_of_date=owner.checkpoint_date,
        source_set_sha256=model_raw["source_set_sha256"], deployment_days=2,
        airbase_capacity_multiplier=200, airbases=(base,),
    )
    rooted = replace(owner, operational_air_owner=air.to_dict())
    formations = tuple(build_air_wing_formation_action(
        rooted, finished_model=model, mission_role="air_superiority", sub_unit="fighter",
        aircraft_count=count, target_size=100, airbase_id="ENG-state-125",
        wing_size_source_path=audit["files"]["air_units"]["path"],
        wing_size_source_sha256=audit["files"]["air_units"]["sha256"],
        action_label=f"form-v081-produced-fighter-wing-{count}",
    ) for count in range(1, 89))
    formation = formations[-1]

    request = SimpleCountryPolicyRequest.from_dict(predecessor["context"]["request"])
    with SharedInfrastructureBridge(
        compact_path=project_root / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
        hoi4_source=game_source, shared_src=shared_src,
    ) as shared:
        coordinator = UnifiedRollingCountryCoordinator(
            shared, AutonomousSimpleCountryPolicyEngine(shared)
        )
        generator = CheckpointConditionedActionGenerator(coordinator)
        portfolio_engine = CheckpointConditionedSuffixSearchEngine(coordinator)
        universe = generator.generate(
            request, rooted, max_focus_choices=1, max_research_choices_per_slot=1,
            research_assignment_mode="bounded_schedules",
            pending_unassigned_military_factories=0,
        )
        # This acceptance isolates one source-legal ordinary continuation row and
        # streams save-stock/form-wing over it. Portable tests cover larger products.
        universe = replace(
            universe, focus_actions=universe.focus_actions[:1], research_actions=(),
            construction_actions=universe.construction_actions[:1],
            production_actions=(), political_actions=(), production_action_space=None,
        )
        production_space = ExistingMilAllocationSpace(rooted)
        upstream = FactorizedCheckpointPortfolioSpace(
            portfolio_engine, universe, rooted, production_space=production_space,
            max_nonproduction_portfolios=8,
        )
        upstream_receipt = upstream.stream_receipt()
        air_space = ExplicitAirWingFormationActionSpace(
            tuple(x.to_checkpoint_action() for x in formations)
        )
        factorized = OperationalAirFactorizedCheckpointPortfolioSpace(upstream, air_space)
        factorized_receipt = factorized.stream_receipt()
        selected = next(
            x for x in factorized.iter_portfolios()
            if x.operational_air_action is not None
            and x.operational_air_action.option_id == formation.to_checkpoint_action().option_id
        )
        node = portfolio_engine._node_for_portfolio(request, rooted, universe, selected)
        terminal = {}
        candidate = portfolio_engine.suffix_engine.evaluate_construction_suffix(
            request, node, selected.construction_action.option_id, end_date="1936-11-15",
            max_focus_choices=1, max_research_choices_per_slot=1,
            terminal_owner_capture=terminal, bind_terminal_owner_fingerprint=True,
        )
    ready_owner = PlayalongOwnerState.from_mapping(terminal)
    ready_air = OperationalAirOwnerState.from_mapping(ready_owner.operational_air_owner)
    require(ready_owner.checkpoint_date == "1936-11-16", "terminal checkpoint date changed")
    require(len(ready_air.operational_ready_wing_ids) == 1, "formed fighter wing is not operational")
    wing = ready_air.wings[0]
    require(wing["aircraft_count"] == 88 and wing["target_size"] == 100,
            "formed fighter wing composition changed")
    require(wing["formation_date"] == "1936-11-14" and wing["ready_date"] == "1936-11-16",
            "formed fighter wing deployment dates changed")

    output = {
        "status": "PASS", "game_version": "1.19.2",
        "contract": "v084_source_backed_operational_air_readiness",
        "source_audit": audit, "predecessor_selector": selector,
        "finished_model": {
            "model_id": model.model_id, "fingerprint": model.fingerprint,
            "roles": model_raw["roles"], "manpower_per_aircraft": 20.0,
        },
        "formation": formation.to_dict(),
        "root_owner_fingerprint": rooted.fingerprint,
        "formed_node_fingerprint": node.fingerprint,
        "ready_owner_fingerprint": ready_owner.fingerprint,
        "ready_operational_air_owner": ready_air.to_dict(),
        "suffix_candidate_fingerprint": candidate.fingerprint,
        "ordinary_upstream_receipt": upstream_receipt,
        "factorized_receipt": factorized_receipt,
        "resource_receipt": {
            "finished_fighters_before": predecessor_outcome["aircraft"][FIGHTER_MODEL_ID],
            "fighters_reserved": 88,
            "service_manpower_reserved": 1760.0,
            "base_occupancy_before": 112, "base_occupancy_after": 200,
            "base_capacity": 2000,
        },
        "boundaries": {
            "owner_and_transition": "EXACT for declared source/model/owner inputs",
            "formation_menu": "BOUNDED to save stock or form one 1-88/100 fighter wing at East Anglia",
            "search": "EXACT over 153 existing-MIL assignments x 89 operational-air choices; other ordinary axes intentionally bounded to one",
            "pareto": "not applied; this is a state-transition acceptance",
            "operational": "deployed and selectable, explicitly untrained; no mission-efficiency or combat claim",
            "training": "HEURISTIC arithmetic forbidden; exercise XP/accident outcomes require observation",
            "reinforcement": "automatic reinforcement and aircraft-model switching forbidden",
            "cache": "ISSUE-0036 cache disabled",
        },
    }
    output["fingerprint"] = "operationalairreadiness-" + digest(output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--shared-src", type=Path, required=True)
    parser.add_argument("--hoi4-source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.project_root, args.shared_src, args.hoi4_source)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({
        "status": result["status"], "fingerprint": result["fingerprint"],
        "root_owner_fingerprint": result["root_owner_fingerprint"],
        "ready_owner_fingerprint": result["ready_owner_fingerprint"],
        "factorized_count": result["factorized_receipt"]["emitted_count"],
    }, sort_keys=True))


if __name__ == "__main__":
    main()
