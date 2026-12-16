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
    if lab["lab"] == "land_lab" and any("cas" in x for x in lab["scenario"]["sides"].values()):
        return predict_cas(spec, commit, zip_path)
    if lab["lab"] == "land_lab":
        return predict_land(spec, commit, zip_path)
    if lab["lab"] != "industry_lab":
        raise es.SpecError("register_prediction supports industry_lab and land_lab scenarios only")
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


def predict_land(spec: dict, commit: str, zip_path: Path = ZIP) -> dict:
    """The land laboratory's outcome, duration and loss distributions for the spec's scenario (V01d)."""
    from tools.approx import land_lab as ll
    scenario = spec["lab_scenario"]["scenario"]
    with zipfile.ZipFile(zip_path) as zf:
        rep = ll.build_report(zf, scenario)

    def clean(value):  # six decimals, so the registered hash does not depend on float formatting noise
        if isinstance(value, float):
            return round(value, 6)
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items()}
        return value

    results = rep["results"]["value"]
    x, e = results["stochastic"], results["expected"]
    measures = ("hours", "attacker_manpower_lost", "defender_manpower_lost", "attacker_equipment_ic_lost",
                "defender_equipment_ic_lost")
    return {
        "schema": "validation_prediction/1",
        "experiment_id": spec["id"],
        "registered_before_observation": True,
        "observations_present": False,
        "dataset_role": "VALIDATION",
        "game": {"version": spec["game"]["version"], "version_basis": spec["game"]["version_basis"],
                 "archive_sha256": file_sha(zip_path)},
        "repository_commit_at_generation": commit,
        "scenario_sha256": canon_sha(scenario),
        "lab": {"name": "land_lab", "report_schema": rep["schema"], "classification": rep["classification"],
                "exactness_evidence": rep["exactness_evidence"]},
        "predicted": clean({
            "attacker": "ROM" if scenario["battle"]["attacker"] == "mine" else scenario["sides"]["enemy"]["tag"],
            "stochastic": {"runs": x["runs"], "seed_start": x["seed_start"],
                           "outcome_probability": {k: v["probability"] for k, v in x["outcomes"].items()},
                           **{m: x[m] for m in measures}},
            "expected": {"outcome": e["outcome"], **{m: e[m] for m in measures},
                         **{k: e[k] for k in e if k.endswith("_fraction")}},
        }),
        "comparison_rule": ("Each observed battle is compared with the stochastic 5-95% ranges and the predicted "
                            "winner. A different winner, or at least 2 of 3 battles outside a range on the same side, "
                            "is a candidate EMPIRICALLY_CONTRADICTED after a game-version check (V02); inside the "
                            "ranges is consistency only, not EMPIRICALLY_SUPPORTED (no tolerance is fixed). Any "
                            "recalibration from these runs makes them CALIBRATION data."),
        "assumptions": spec["prediction"]["assumptions"],
    }


CAS_HIT_MODELS = ("certified_kernel", "no_hit_factor")


def predict_cas(spec: dict, commit: str, zip_path: Path = ZIP) -> dict:
    """V01e: both CAS hit models, expected-value engine, so the observation can decide between them."""
    import copy
    from tools.approx import land_lab as ll
    scenario = spec["lab_scenario"]["scenario"]
    predicted, rep = {}, None
    for model in CAS_HIT_MODELS:
        sc = copy.deepcopy(scenario)
        for side in sc["sides"].values():
            if "cas" in side:
                side["cas"]["hit_model"] = model
        with zipfile.ZipFile(zip_path) as zf:
            rep = ll.build_report(zf, sc)
        result, losses = rep["results"]["value"]["expected"], rep["losses"]["value"]["expected"]
        wing = rep["cas"]["value"]["mine"]
        predicted[model] = {
            "outcome": result["outcome"], "hours": result["hours"],
            "manpower_lost": {s: round(losses[s]["manpower"], 6) for s in ("mine", "enemy")},
            "replacement_ic": {s: round(losses[s]["replacement_ic"], 6) for s in ("mine", "enemy")},
            "target_divisional_air_attack": round(wing["target_divisional_air_attack"], 6),
            "cas_damage_removed_by_aa": round(wing["kernel_result"]["target_aa_damage_reduction"], 6),
        }
    return {
        "schema": "validation_prediction/1",
        "experiment_id": spec["id"],
        "registered_before_observation": True,
        "observations_present": False,
        "dataset_role": "VALIDATION",
        "game": {"version": spec["game"]["version"], "version_basis": spec["game"]["version_basis"],
                 "archive_sha256": file_sha(zip_path)},
        "repository_commit_at_generation": commit,
        "scenario_sha256": canon_sha(scenario),
        "lab": {"name": "land_lab", "report_schema": rep["schema"], "classification": rep["classification"],
                "exactness_evidence": rep["exactness_evidence"]},
        "predicted": {"hit_models": predicted},
        "comparison_rule": ("The observed duration and defender losses are compared with both hit models. No tolerance "
                            "is fixed: the closer model is a lead for CAPTURE_BACKLOG CAP-011, not "
                            "EMPIRICALLY_SUPPORTED, and the certified kernel is not changed by it."),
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
