"""Write the A025 DLC-gated contributor report (JSON + Markdown)."""
import json
import subprocess
import sys
from pathlib import Path

from source_dlc_gated_contributors import build_report, render_markdown

TEXT_SUFFIXES = (".py", ".md", ".json", ".txt", ".yml")


def repo_files(root):
    names = subprocess.run(["git", "-C", root, "ls-files"], capture_output=True, text=True, check=True).stdout.split("\n")
    for n in names:
        # baseline/ holds certified v0.89 sources and large binaries; this report's own outputs are excluded.
        if not n or not n.endswith(TEXT_SUFFIXES) or n.startswith(("baseline/", "runs/")) or "DLC_GATED_CONTRIBUTORS" in n \
                or "source_dlc_gated_contributors" in n or n == "AUTONOMOUS_ATOMIC_QUEUE.json":
            continue
        p = Path(root, n)
        if p.is_file() and p.stat().st_size < 5_000_000:
            yield n, p.read_bytes()


if __name__ == "__main__":
    if len(sys.argv) != 7:
        raise SystemExit("usage: cli.py matrix.json snapshot.json source.zip repo_root out.json out.md")
    load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
    report = build_report(load(sys.argv[1]), load(sys.argv[2]), sys.argv[3], list(repo_files(sys.argv[4])))
    Path(sys.argv[5]).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    Path(sys.argv[6]).write_text(render_markdown(report), encoding="utf-8")
    print("gated:", report["gated_instance_count"], report["gated_by_matrix_category"],
          "names:", report["distinct_has_dlc_name_count_in_entry_scope"], "unanchored:", report["unanchored_instance_count"],
          "decode:", report["decoder_search"]["decode_status"])
