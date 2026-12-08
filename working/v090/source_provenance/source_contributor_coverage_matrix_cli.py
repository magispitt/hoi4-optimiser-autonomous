"""Generate the deterministic, non-authoritative contributor coverage matrix."""
import json
import sys
from pathlib import Path

from source_contributor_coverage_matrix import build_coverage_matrix

NAMES = ("idea_save_activation", "technology_save_completion", "dynamic_modifier_presence", "bop_presence",
         "decision_identity", "leader_adviser_identity", "national_focus_state", "static_modifier_state", "mio_identity")

if __name__ == "__main__":
    if len(sys.argv) != 4 + len(NAMES):
        raise SystemExit("usage: source_contributor_coverage_matrix_cli.py roles.json snapshot.json "
                         + " ".join(n + ".json" for n in NAMES) + " output.json")
    load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
    roles, snapshot = load(sys.argv[1]), load(sys.argv[2])
    diags = {n: load(p) for n, p in zip(NAMES, sys.argv[3:-1])}
    result = build_coverage_matrix(roles, diags, snapshot.get("canonical_snapshot_sha256"))
    Path(sys.argv[-1]).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("Coverage categories:", json.dumps(result["category_counts"], sort_keys=True),
          "; by domain:", json.dumps(result["domain_category_counts"], sort_keys=True))
