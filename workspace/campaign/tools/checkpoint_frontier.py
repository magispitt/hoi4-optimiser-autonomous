"""Plan, execute, resume and merge bounded exact checkpoint-frontier work."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import (
    CheckpointFrontierPlan, execution_identity, merge_checkpoint_shards,
    publish_json, read_json, run_checkpoint_shard, shard_spec,
)
from hoi4_campaign_orchestrator.country_policy import SimpleCountryPolicyRequest


def parser():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    make = sub.add_parser("plan")
    make.add_argument("--roots", type=Path, required=True)
    make.add_argument("--request", type=Path, required=True)
    make.add_argument("--settings", type=Path, required=True)
    make.add_argument("--prefix-provenance", type=Path)
    worker = sub.add_parser("run")
    worker.add_argument("--plan", type=Path, required=True)
    worker.add_argument("--store", type=Path, required=True)
    worker.add_argument("--shard-index", type=int, default=0)
    worker.add_argument("--shard-count", type=int, default=1)
    worker.add_argument("--max-new-roots", type=int)
    worker.add_argument("--diagnostics", type=Path, help="optional timings, separate from semantic artifacts")
    for command in (make, worker):
        command.add_argument("--project-root", type=Path, required=True)
        command.add_argument("--shared-src", type=Path, required=True)
        command.add_argument("--hoi4-source", type=Path, required=True)
    merge = sub.add_parser("merge")
    merge.add_argument("--plan", type=Path, required=True)
    merge.add_argument("--shards", type=Path, nargs="+", required=True)
    inspect = sub.add_parser("inspect")
    inspect.add_argument("--plan", type=Path, required=True)
    for command in (make, worker, merge):
        command.add_argument("--output", type=Path, required=True)
    return ap


def main(argv=None):
    args = parser().parse_args(argv)
    started = time.perf_counter()
    if args.command in {"plan", "run"}:
        dependencies = dict(compact_path=args.project_root / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
                            hoi4_source=args.hoi4_source, shared_src=args.shared_src)
    if args.command == "plan":
        roots = read_json(args.roots)
        if isinstance(roots, dict) and roots.get("kind") == "prefix_frontier":
            from hoi4_campaign_orchestrator.checkpoint_prefix_frontier import validate_prefix_frontier
            validate_prefix_frontier(roots)
        if not isinstance(roots, dict) or "states" not in roots:
            raise ValueError("roots file must contain a states array and explicit prefix provenance")
        provenance = read_json(args.prefix_provenance) if args.prefix_provenance else {k: v for k, v in roots.items() if k != "states"}
        plan = CheckpointFrontierPlan.create(SimpleCountryPolicyRequest.from_dict(read_json(args.request)), roots["states"],
                    settings=read_json(args.settings), execution=execution_identity(**dependencies), prefix_provenance=provenance)
        result = plan.to_dict()
        if "root_set_sha256" in roots and roots["root_set_sha256"] != result["root_set_sha256"]:
            raise ValueError("input root-set SHA256 does not match actual roots")
        stats = {"root_count": len(result["roots"]), "plan_fingerprint": plan.fingerprint}
    else:
        plan = CheckpointFrontierPlan.load(args.plan)
        if args.command == "inspect":
            body = plan.to_dict()
            print(json.dumps({"plan_fingerprint": plan.fingerprint, "root_count": len(body["roots"]),
                              "root_set_sha256": body["root_set_sha256"], "settings": body["settings"], "boundary": body["boundary"]}, indent=2))
            return
        if args.command == "run":
            diagnostics = {}
            result, stats = run_checkpoint_shard(plan, shard_spec(plan, args.shard_index, args.shard_count),
                              store=args.store, max_new_roots=args.max_new_roots, diagnostics=diagnostics, **dependencies)
            if args.diagnostics:
                args.diagnostics.parent.mkdir(parents=True, exist_ok=True)
                args.diagnostics.write_text(json.dumps({**diagnostics, **stats}, indent=2) + "\n", encoding="utf-8")
            stats = {**stats, "status": result["status"], "missing_root_indices": result["missing_root_indices"]}
        else:
            result = merge_checkpoint_shards(plan, [read_json(path) for path in args.shards])
            stats = {"semantic_fingerprint": result["semantic_fingerprint"], **result["audit"]}
    publish_json(args.output, result, replace_snapshot=args.command == "run")
    print(json.dumps({**stats, "elapsed_seconds_diagnostic": time.perf_counter() - started}, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
    # Parsed source trees otherwise spend substantial time in interpreter teardown.
    # Every output/receipt is explicitly closed and flushed before this exit.
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)
