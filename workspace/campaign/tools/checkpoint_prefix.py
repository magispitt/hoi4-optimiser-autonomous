"""Build a complete common-date prefix root artifact from an exact saved root."""
import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hoi4_campaign_orchestrator import (
    AutonomousSimpleCountryPolicyEngine, ExactIncrementalMilProductionChoiceSearchEngine,
    SharedInfrastructureBridge, SimpleCountryPolicyRequest, UnifiedRollingCountryCoordinator,
)
from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import canonical, execution_identity, publish_json, read_json
from hoi4_campaign_orchestrator.checkpoint_prefix_frontier import capture_checkpoint_prefix
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState
from v076_widened_search_probe import InstrumentedEngine, write


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("project-root", "shared-src", "hoi4-source", "request", "settings", "output", "diagnostics"):
        ap.add_argument("--" + name, type=Path, required=True)
    ap.add_argument("--root", type=Path)
    ap.add_argument("--verify-earlier-cut", help="prove owner-state equality against a second exact decomposition")
    args = ap.parse_args()
    t0 = time.perf_counter()
    req = SimpleCountryPolicyRequest.from_dict(read_json(args.request))
    settings = read_json(args.settings)
    deps = dict(compact_path=args.project_root / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
                hoi4_source=args.hoi4_source, shared_src=args.shared_src)
    identity = execution_identity(**deps)
    hashed = time.perf_counter()
    with SharedInfrastructureBridge(**deps) as shared:
        coord = UnifiedRollingCountryCoordinator(shared, AutonomousSimpleCountryPolicyEngine(shared))
        if args.root:
            state = PlayalongOwnerState.from_mapping(read_json(args.root))
            provenance = {"kind": "caller_supplied_exact_root", "root_fingerprint": state.fingerprint}
        else:
            node = ExactIncrementalMilProductionChoiceSearchEngine(coord).build_first_construction_node(
                req, max_focus_choices=settings["max_focus_choices"], max_construction_choices=req.bounds.max_construction_choices)
            state = PlayalongOwnerState.from_branch_node(node, include_replan_dependencies=True)
            provenance = {"kind": "bounded_reference_first_construction_prefix", "root_fingerprint": state.fingerprint,
                          "boundary": "single source-built January to first-construction prefix; not exhaustive January branching"}
        setup = time.perf_counter()
        engine = InstrumentedEngine(coord, progress_path=args.diagnostics.with_suffix(".progress.json"),
                                    validate_node_roundtrips=True, retain_only_pareto_suffixes=False)
        artifact = capture_checkpoint_prefix(engine, req, state, settings=settings, execution=identity, provenance=provenance)
        prefix_seconds = time.perf_counter()-setup
        prefix_dates = dict(engine.state_dates)
        prefix_menus = {axis:max((row[axis] for rows in engine.menu_sizes.values() for row in rows),default=0)
                        for axis in ("focus", "research", "construction", "production", "political")}
        verification_started = time.perf_counter()
        split_equal = None
        if args.verify_earlier_cut:
            early_settings = {**settings, "end_date": args.verify_earlier_cut}
            early = capture_checkpoint_prefix(engine, req, state, settings=early_settings, execution=identity, provenance=provenance)
            recombined = {}
            for raw in early["states"]:
                captured = {}
                engine.search(req, raw, **settings, terminal_owner_states=captured)
                recombined.update(captured)
            split_equal = canonical([recombined[k].to_dict() for k in sorted(recombined)]) == canonical(artifact["states"])
            if not split_equal:
                raise ValueError("earlier-cut decomposition changes complete terminal owner states")
            publish_json(args.output.with_name(args.output.stem + "-earlier-cut.json"), early)
        publish_json(args.output, artifact)
        diagnostics = {"identity_seconds": hashed-t0, "source_and_root_seconds": setup-hashed,
                       "search_seconds": prefix_seconds, "total_seconds": time.perf_counter()-t0,
                       "decomposition_verification_seconds": time.perf_counter()-verification_started,
                       "root_count": len(artifact["states"]), "audit": artifact["prefix_result"]["audit"],
                       "earlier_cut_owner_sets_equal": split_equal,
                       "state_dates": prefix_dates, "menu_max": prefix_menus}
        write(args.diagnostics, diagnostics)
        print(json.dumps({k:v for k,v in diagnostics.items() if k != "audit"}), flush=True)


if __name__ == "__main__":
    main()
    sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
