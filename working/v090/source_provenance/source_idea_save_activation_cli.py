"""Generate deterministic, non-authoritative idea activation diagnostics."""
import argparse
import json
from pathlib import Path

from source_idea_save_activation import build_idea_save_activation


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidates", type=Path)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    result = build_idea_save_activation(
        json.loads(args.candidates.read_text(encoding="utf-8")),
        json.loads(args.snapshot.read_text(encoding="utf-8")),
    )
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    print("Idea activation status counts:",
          json.dumps(result["activation_status_counts"], sort_keys=True))


if __name__ == "__main__":
    main()
