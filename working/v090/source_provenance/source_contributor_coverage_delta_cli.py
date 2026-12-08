"""Build (or --check) the committed v2 coverage matrix and its delta against the A012-era v1 matrix."""
import hashlib
import json
import sys
from pathlib import Path

from source_contributor_coverage_delta import build_delta, render_markdown
from source_contributor_coverage_matrix import build_coverage_matrix
from source_contributor_coverage_matrix_cli import NAMES


def dump(x):
    return json.dumps(x, indent=2, sort_keys=True) + "\n"


def main(argv):
    check = argv[:1] == ["--check"]
    argv = argv[1:] if check else argv
    n = 2 + len(NAMES)
    if len(argv) != n + 3:
        raise SystemExit("usage: source_contributor_coverage_delta_cli.py [--check] roles.json snapshot.json "
                         + " ".join(x + ".json" for x in NAMES) + " matrix_v2.json delta.json delta.md")
    load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
    roles, snapshot = load(argv[0]), load(argv[1])
    diags = {k: load(p) for k, p in zip(NAMES, argv[2:n])}
    sha = snapshot.get("canonical_snapshot_sha256")
    v1 = build_coverage_matrix(roles, diags, sha, version="v1")
    v2 = build_coverage_matrix(roles, diags, sha, version="v2")
    delta = build_delta(v1, v2)
    # sha256 of each matrix's canonical serialisation; the v1 hash is pinned independently in the regressions
    delta["matrix_sha256"] = {k: hashlib.sha256(dump(m).encode("utf-8")).hexdigest() for k, m in (("v1", v1), ("v2", v2))}
    outs = {argv[n]: dump(v2), argv[n + 1]: dump(delta), argv[n + 2]: render_markdown(delta)}
    for path, text in outs.items():
        if check:
            if Path(path).read_text(encoding="utf-8") != text:
                raise SystemExit("committed %s differs from the rebuilt output" % path)
        else:
            Path(path).write_text(text, encoding="utf-8")
    print("Coverage delta (v1 -> v2):", json.dumps(delta["totals"], sort_keys=True),
          "changed:", delta["changed_instance_count"], "remaining UNRESOLVED:", delta["remaining_unresolved_count"])


if __name__ == "__main__":
    main(sys.argv[1:])
