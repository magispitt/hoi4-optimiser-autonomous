"""Write the A024 active-contributor condition report (JSON + Markdown)."""
import json
import sys
from pathlib import Path

from source_active_contributor_condition_eval import build_report, render_markdown

if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit("usage: cli.py matrix.json snapshot.json source.zip out.json out.md")
    load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
    report = build_report(load(sys.argv[1]), load(sys.argv[2]), sys.argv[3])
    Path(sys.argv[4]).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    Path(sys.argv[5]).write_text(render_markdown(report), encoding="utf-8")
    print("Condition truth:", json.dumps(report["condition_truth_counts"], sort_keys=True),
          "fully decided:", report["fully_decided_instance_count"])
