"""V01b: pre-register an industry_lab prediction for an experiment spec (static; nothing is observed here).

Runs the industry laboratory on the spec's embedded lab scenario with the pinned 1.19.2 files and writes the numbers
the lab predicts BEFORE any in-game observation exists. The file records the spec id, the scenario hash, the pinned
archive hash, the repository commit it was generated at and the game version of the files. It never reads observations.

CLI: python tools/validation/register_prediction.py experiments/IND-001.json predictions/IND-001.prediction.json [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
import experiment_spec as es  # noqa: E402

ZIP = ROOT / "baseline" / "v089" / "project" / "HOI4 basic information.zip"


def canon_sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def head_commit() -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def predict(spec: dict, commit: str, zip_path: Path = ZIP) -> dict:
    lab = spec["lab_scenario"]
    if lab["lab"] != "industry_lab":
        raise es.SpecError("register_prediction supports industry_lab scenarios only (V01b)")
    from tools.approx import industry_lab as il
    with zipfile.ZipFile(zip_path) as zf:
        rep = il.build_report(zf, lab["scenario"])
    pol = rep["policies"][0]["at_war_date"]["value"]
    equip = next(iter(pol["equipment_units"]))
    days = es_days(spec["start_date"], lab["scenario"]["war_date"])
    return {
        "schema": "validation_prediction/1",
        "experiment_id": spec["id"],
        "registered_before_observation": True,
        "observations_present": False,
        "dataset_role": "VALIDATION",
        "game": {"version": spec["game"]["version"], "version_basis": spec["game"]["version_basis"],
                 "archive_sha256": file_sha(zip_path)},
        "repository_commit_at_generation": commit,
        "scenario_sha256": canon_sha(lab["scenario"]),
        "lab": {"name": "industry_lab", "report_schema": rep["schema"], "classification": rep["classification"],
                "exactness_evidence": rep["exactness_evidence"], "parameter_ranges_note": rep["parameter_ranges"]["note"]},
        "span": {"start": spec["start_date"], "end": lab["scenario"]["war_date"], "days": days},
        "predicted": {
            "equipment_units_produced": {"equipment": equip, "unit": "equipment", **pol["equipment_units"][equip]},
            "military_ic_produced": {"unit": "IC", **pol["military_ic"]},
            "military_factories_at_end": {"unit": "factories", **pol["military_factories"]},
        },
        "comparison_rule": ("Observed equipment_stockpile_delta within [low, high] = consistent with the PROVISIONAL range only "
                            "(not EMPIRICALLY_SUPPORTED: the range is wide by construction); outside it = candidate "
                            "EMPIRICALLY_CONTRADICTED after a repeat and a game-version check (V02). Any recalibration from "
                            "this run makes it CALIBRATION data, never VALIDATION data for the adjusted model."),
        "assumptions": spec["prediction"]["assumptions"],
    }


def es_days(a: str, b: str) -> int:
    from tools.approx.conflict_dates import date_to_day
    return date_to_day(b) - date_to_day(a)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("out")
    ap.add_argument("--commit")
    ap.add_argument("--check", action="store_true", help="verify the committed file's hash against the spec's registration")
    from tools.gamedata import registry as reg
    reg.add_cli_arguments(ap)
    a = ap.parse_args(argv)
    spec = es.validate_experiment(json.loads(Path(a.spec).read_text(encoding="utf-8")))
    out = Path(a.out)
    if a.check:
        reg = spec["prediction"]
        ok = reg["status"] == "REGISTERED" and reg["sha256"] == file_sha(out)
        print("PREDICTION_HASH_OK" if ok else "PREDICTION_HASH_MISMATCH")
        return 0 if ok else 1
    try:  # V02b: the data a prediction is computed from must be the version the spec names
        data_version = a.game_version or reg.default_version()
        check = reg.check_versions([spec, data_version], a.allow_version_mismatch)
        zip_path = reg.resolve_zip(data_version)
    except reg.VersionError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    pred = predict(spec, a.commit or head_commit(), zip_path)
    if check["mismatch"]:
        reg.label_report(pred, check)
    out.write_text(json.dumps(pred, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {out} sha256 {file_sha(out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
