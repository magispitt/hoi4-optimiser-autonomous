"""Write (or --check) the committed blocker remainder report (A027, v2 A032, A033, A034, A035, A036, A038, v3 A040)."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import source_blocker_remainder as m

PROV = Path(__file__).resolve().parent
INPUTS = tuple(PROV / name for name in (
    "COVERAGE_MATRIX_V2.json",
    "ACTIVE_CONTRIBUTOR_CONDITION_EVAL.json",
    "DLC_GATED_CONTRIBUTORS.json",
    "COUNTRY_LEADER_CONTRIBUTOR_BOUND.json",
    "CHAT1_V3_PRESENCE_AWARE_RECONCILIATION.json",
)) + tuple(PROV.parent / "source_universe" / name for name in (
    "MIO_FACTORY_EFFICIENCY_BOUND_REPORT.json",
    "AUTONOMY_FACTORY_EFFICIENCY_BOUND_REPORT.json",
    "COUNTRY_STATE_VARIABLE_REACH_REPORT.json",
)) + (PROV / "UNRESOLVED_CONTRIBUTOR_TRISTATE.json",
                                                    PROV / "IDEA_BRACE_ANCHOR.json",
                                                    PROV / "DIFFICULTY_MODIFIER_RULE.json",
                                                    PROV / "MIO_POLICY_SITES.json",
                                                    PROV / "MIO_INITIAL_TRAIT_RULE.json",
                                                    PROV / "COUNTRY_LEADER_START_TRAITS.json",
                                                    PROV / "MIO_TRAIT_ACTIVATION.json",
                                                    PROV / "DLC_BIT_ORDER_SEARCH.json",
                                                    PROV / "ORIGINAL_TAG_RULE_SEARCH.json",
                                                    PROV / "DLC_UNANCHORED_SITES.json")
SNAPSHOT = PROV.parent / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
OUT_JSON = PROV / "BLOCKER_REMAINDER.json"
OUT_MD = PROV / "BLOCKER_REMAINDER.md"


def load_inputs():
    return [json.loads(p.read_text(encoding="utf-8")) for p in INPUTS]


def snapshot_fingerprints():
    raw = SNAPSHOT.read_bytes()
    return {"snapshot_file_sha256": hashlib.sha256(raw).hexdigest(),
            "snapshot_canonical_sha256": json.loads(raw)["canonical_snapshot_sha256"]}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    args = p.parse_args(argv)
    report = m.build_report(*load_inputs(), **snapshot_fingerprints())
    outputs = {OUT_JSON: m.dumps(report), OUT_MD: m.render_markdown(report)}
    for path, text in outputs.items():
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                print("STALE", path.name)
                return 1
        else:
            path.write_text(text, encoding="utf-8")
    print(report["primary_blocker_status"], report["totals"]["unresolved"], "unresolved contributor sites")
    return 0


if __name__ == "__main__":
    sys.exit(main())
