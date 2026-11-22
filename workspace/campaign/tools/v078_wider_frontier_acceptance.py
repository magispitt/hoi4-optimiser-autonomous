"""Regenerate the wider prefix and all 24 year-end continuations from source."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import (
    CheckpointFrontierPlan, _make_shard, canonical, execution_identity, merge_checkpoint_shards,
    publish_json, read_json, shard_spec,
)
from hoi4_campaign_orchestrator.country_policy import SimpleCountryPolicyRequest


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ("project-root", "shared-src", "hoi4-source", "work", "output"):
        ap.add_argument("--"+key, type=Path, required=True)
    args = ap.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    deps = ["--project-root", str(args.project_root.resolve()), "--shared-src", str(args.shared_src.resolve()),
            "--hoi4-source", str(args.hoi4_source.resolve())]
    def run(tool, *argv):
        start = time.perf_counter()
        proc = subprocess.run([sys.executable, str(ROOT / "tools" / tool), *argv], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, timeout=1800)
        assert proc.returncode == 0, proc.stdout[-6000:]
        print(proc.stdout.strip(), flush=True)
        return time.perf_counter()-start
    diagnostics = {}
    diagnostics["prefix_process_seconds"] = run("checkpoint_prefix.py", *deps,
        "--request", str(ROOT / "examples/V077_YEAR_END_REQUEST.json"),
        "--settings", str(ROOT / "examples/V078_PREFIX_SETTINGS.json"),
        "--output", str(work / "prefix.json"), "--diagnostics", str(work / "prefix-diagnostics.json"),
        "--verify-earlier-cut", "1936-06-30")
    prefix = read_json(work / "prefix.json")
    prefix_diagnostics = read_json(work / "prefix-diagnostics.json")
    assert prefix_diagnostics["earlier_cut_owner_sets_equal"] is True
    request = SimpleCountryPolicyRequest.from_dict(read_json(ROOT / "examples/V077_YEAR_END_REQUEST.json"))
    settings = read_json(ROOT / "examples/V077_YEAR_END_SETTINGS.json")
    identity = execution_identity(compact_path=args.project_root / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
                                  hoi4_source=args.hoi4_source, shared_src=args.shared_src)
    plan = CheckpointFrontierPlan.create(request, prefix["states"], settings=settings, execution=identity,
                                         prefix_provenance={k:v for k,v in prefix.items() if k != "states"})
    publish_json(work / "plan.json", plan.to_dict())
    command = ["run", "--plan", str(work / "plan.json"), "--store", str(work / "store"),
               "--output", str(work / "whole-shard.json"), *deps]
    diagnostics["worker_process_seconds"] = run("checkpoint_frontier.py", *command, "--diagnostics", str(work / "worker-diagnostics.json"))
    whole = read_json(work / "whole-shard.json")
    shards = []
    for index in range(3):
        spec = shard_spec(plan,index,3)
        shard = _make_shard(plan,spec,[row for row in whole["roots"] if spec["start"] <= row["root_index"] < spec["stop"]])
        publish_json(work / f"shard-{index}.json", shard)
        shards.append(shard)
    merged = merge_checkpoint_shards(plan,shards)
    assert canonical(merged) == canonical(merge_checkpoint_shards(plan,list(reversed(shards))))
    assert canonical(merged) == canonical(merge_checkpoint_shards(plan,[whole]))
    publish_json(work / "merged.json",merged)
    diagnostics["reused_process_seconds"] = run("checkpoint_frontier.py", *command, "--diagnostics", str(work / "reuse-diagnostics.json"))
    reused = read_json(work / "reuse-diagnostics.json")
    assert reused["evaluated_roots"] == 0 and reused["reused_roots"] == 24
    result = {"status":"PASS", "root_count": len(prefix["states"]), "root_set_sha256": prefix["root_set_sha256"],
              "prefix_result_fingerprint": prefix["prefix_result"]["fingerprint"], "prefix_audit": prefix["prefix_result"]["audit"],
              "earlier_cut_owner_sets_equal": True, "semantic_fingerprint": merged["semantic_fingerprint"], "audit": merged["audit"],
              "reused_roots": 24, "reused_evaluations": 0,
              "diagnostics": {**diagnostics,"prefix":prefix_diagnostics,"worker":read_json(work/"worker-diagnostics.json"),"reuse":reused}}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k not in {"diagnostics","prefix_audit"}}),flush=True)


if __name__ == "__main__":
    main()
    sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
