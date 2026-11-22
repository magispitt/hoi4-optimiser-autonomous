"""Fresh-process sharding/resume acceptance and empirical execution diagnostics."""
from __future__ import annotations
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
    CheckpointFrontierPlan, canonical, read_json, validate_merged_frontier,
)


def run(project_root: Path, shared_src: Path, hoi4_source: Path, work: Path) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    plan_path = work / "plan.json"
    command = [sys.executable, str(ROOT / "tools/checkpoint_frontier.py")]
    deps = ["--project-root", str(project_root), "--shared-src", str(shared_src), "--hoi4-source", str(hoi4_source)]
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "src"), str(shared_src), env.get("PYTHONPATH", "")])
    diagnostics = []
    def child(args):
        start = time.perf_counter()
        result = subprocess.run(command + args, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=360)
        if result.returncode:
            raise AssertionError(result.stdout[-8000:])
        summary = json.loads(result.stdout.strip().splitlines()[-1])
        diagnostics.append({"command": args[0], "wall_seconds": time.perf_counter() - start, **summary})
        return summary
    child(["plan", *deps, "--roots", str(ROOT / "reference/V076_SEP2_CHECKPOINT_ROOTS_1.19.2.json"),
           "--request", str(ROOT / "examples/V077_YEAR_END_REQUEST.json"), "--settings", str(ROOT / "examples/V077_YEAR_END_SETTINGS.json"),
           "--output", str(plan_path)])
    plan = CheckpointFrontierPlan.load(plan_path)
    outputs = [work / f"shard-{i}.json" for i in range(3)]
    worker_args = lambda i: ["run", *deps, "--plan", str(plan_path), "--store", str(work / f"store-{i}"),
                     "--shard-index", str(i), "--shard-count", "3", "--output", str(outputs[i])]
    partial = child([*worker_args(0), "--max-new-roots", "1"])
    assert partial["evaluated_roots"] == 1 and partial["reused_roots"] == 0 and partial["status"] == "PARTIAL"
    resumed = child(worker_args(0))
    assert resumed["evaluated_roots"] == 1 and resumed["reused_roots"] == 1 and resumed["status"] == "COMPLETE"
    for i in (1, 2):
        stats = child(worker_args(i))
        assert stats["evaluated_roots"] == 2 and stats["reused_roots"] == 0 and stats["status"] == "COMPLETE"
    before = outputs[0].read_bytes()
    repeat = child(worker_args(0))
    assert repeat["evaluated_roots"] == 0 and repeat["reused_roots"] == 2 and outputs[0].read_bytes() == before
    merged_path = work / "merged.json"
    child(["merge", "--plan", str(plan_path), "--shards", *map(str, reversed(outputs)), "--output", str(merged_path)])
    merged = read_json(merged_path)
    shards = [read_json(path) for path in outputs]
    validate_merged_frontier(plan, shards, merged)
    frozen = read_json(ROOT / "reference/V076_SEP2_MULTIROOT_YEAR_END_ACCEPTANCE_1.19.2.json")["result"]
    assert canonical(merged["candidates"]) == canonical(frozen["candidates"])
    assert canonical(merged["frontier"]) == canonical(frozen["frontier"])
    assert merged["root_result_fingerprints"] == [row["recursive_result_fingerprint"] for row in frozen["roots"]]
    assert merged["audit"]["segment_evaluations"] == 514
    return {
        "acceptance": "v0.77 exact root artifacts / Pareto-exact bounded continuation",
        "status": "PASS", "root_set_sha256": plan.to_dict()["root_set_sha256"],
        "semantic_fingerprint": merged["semantic_fingerprint"], "audit": merged["audit"],
        "fresh_evaluated_roots": 6, "independent_shards": 3,
        "interrupted_shard_resumed_in_fresh_process": True, "repeat_evaluated_roots": 0,
        "v076_candidates_and_frontier_byte_exact": True,
        "predecessor_multiroot_fingerprint": frozen["fingerprint"],
        "root_result_fingerprints": merged["root_result_fingerprints"],
        "diagnostics": diagnostics,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ("project-root", "shared-src", "hoi4-source", "work", "output"):
        ap.add_argument("--" + key, type=Path, required=True)
    args = ap.parse_args()
    result = run(args.project_root, args.shared_src, args.hoi4_source, args.work)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
