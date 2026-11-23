import json
import sys
from pathlib import Path
from source_idea_contributor_candidates import build_idea_candidates

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: source_idea_contributor_candidates_cli.py roles.json output.json")
    result = build_idea_candidates(json.loads(Path(sys.argv[1]).read_text()))
    Path(sys.argv[2]).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print("Idea declaration candidates:", result["candidate_count"],
          "of", len(result["rows"]), "modifier containers")
