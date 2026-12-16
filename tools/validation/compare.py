"""V01c: compare evidence archive(s) with a pre-registered prediction and classify the result (static tool).

Inputs: one or more archives made by collect_evidence.py (one archive = one run), the experiment spec and its
registered prediction. Checks, in this order and failing closed at each:
  1. archive integrity (manifest SHA-256 of every member);
  2. the prediction is the registered one (spec.prediction.sha256 == file hash, registered_before_observation);
  3. game version: all recorded versions agree with each other and with the prediction's version;
  4. observations: the before/after saves of each run give the stockpile delta of the predicted equipment over the
     predicted span (a run whose span differs from the prediction is not compared);
  5. comparison with the predicted [low, high] range, using repeats and a 95% t interval when there are several runs.

Classifications (HUMAN_ESCALATION_POLICY.md): SOURCE_CONSISTENT, EMPIRICALLY_SUPPORTED, EMPIRICALLY_CONTRADICTED,
INSUFFICIENT_EVIDENCE, VERSION_INCOMPATIBLE. Rules:
  * VERSION_INCOMPATIBLE when every recorded version agrees with one another but not with the prediction's version.
  * spec tolerance null (no tolerance fixed before observing): observations inside [low, high] give SOURCE_CONSISTENT, meaning
    "consistent with the registered PROVISIONAL range only"; never EMPIRICALLY_SUPPORTED (the range is wide by construction).
  * spec tolerance fixed (a relative fraction of the central value): EMPIRICALLY_SUPPORTED needs at least ``repetitions.required``
    runs, all (or, for stochastic outcomes, the whole 95% interval) within central*(1 +/- tolerance).
  * EMPIRICALLY_CONTRADICTED needs at least 2 runs entirely outside [low, high] on the same side (a single out-of-range run is
    reported as a candidate under INSUFFICIENT_EVIDENCE, as the prediction's own comparison rule says).
  * everything else, including runs that disagree although the spec says deterministic, is INSUFFICIENT_EVIDENCE.
A result never confers exactness and never turns CALIBRATION data into VALIDATION. The five levels are reported separately;
this tool executes only the model-comparison step, on whatever archive it is given.

CLI: python tools/validation/compare.py --spec experiments/IND-001.json --prediction predictions/IND-001.prediction.json
         ARCHIVE [ARCHIVE ...] [--json out.json] [--markdown out.md]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

SCHEMA = "validation_comparison/1"
CLASSES = ("SOURCE_CONSISTENT", "EMPIRICALLY_SUPPORTED", "EMPIRICALLY_CONTRADICTED", "INSUFFICIENT_EVIDENCE",
           "VERSION_INCOMPATIBLE")
# two-sided 95% Student t critical values (standard table), df 1..30; larger df uses the normal 1.96
T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201,
       12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086, 21: 2.080,
       22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060, 26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042}
VER_RE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")


class CompareError(ValueError):
    """Input that cannot be trusted at all (tampered archive, wrong prediction): exit 2, no classification."""


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def norm_version(s: str):
    m = VER_RE.search(s or "")
    return None if not m else tuple(int(x) for x in m.groups() if x is not None)


# ---------------------------------------------------------------- archive
def read_archive(path: Path) -> dict:
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, FileNotFoundError) as e:
        raise CompareError(f"{path}: not a readable archive ({e})") from e
    with zf:
        names = set(zf.namelist())
        if "MANIFEST.json" not in names:
            raise CompareError(f"{path}: MANIFEST.json missing")
        man = json.loads(zf.read("MANIFEST.json"))
        if man.get("schema") != "evidence_archive/1":
            raise CompareError(f"{path}: unsupported manifest schema {man.get('schema')!r}")
        files = {}
        for n, meta in man["files"].items():
            if n not in names:
                raise CompareError(f"{path}: member {n} listed in the manifest is missing")
            b = zf.read(n)
            if sha(b) != meta["sha256"]:
                raise CompareError(f"{path}: member {n} does not match its manifest hash (altered or corrupted)")
            files[n] = b
        extra = sorted(names - set(man["files"]) - {"MANIFEST.json"})
        if extra:
            raise CompareError(f"{path}: members not in the manifest: {extra}")
    return {"manifest": man, "files": files, "path": str(path)}


# ---------------------------------------------------------------- saves
def reader_from_summary(summary: dict, equipment: str) -> dict:
    """Adapt a tools.approx.save_summary summary to the comparer's save record (shape per its source; STATIC_ONLY)."""
    rows = summary["equipment_stockpile"]["value"]
    total, seen = 0.0, False
    for r in rows:
        if (r.get("model") or {}).get("name") == equipment:
            total += float(r["amount"])
            seen = True
    return {"date": summary["date"]["value"], "game_version": summary["game_version"]["value"],
            "stock": total if seen else None}


def default_save_reader(path: Path, tag: str, equipment: str) -> dict:
    from tools.approx import save_summary as ss
    return reader_from_summary(ss.summarize(path, tag), equipment)


def day_of(date: str) -> int:
    from tools.approx.conflict_dates import date_to_day
    return date_to_day(".".join(date.split(".")[:3]))


# ---------------------------------------------------------------- one run
def observe_run(arc: dict, tag: str, equipment: str, save_reader, tmp_dir: Path) -> dict:
    saves = sorted(n for n in arc["files"] if n.startswith("saves/"))
    out = {"archive": arc["path"], "origin": arc["manifest"].get("origin"), "save_files": saves, "problems": []}
    days = []
    for n, b in arc["files"].items():
        if n.startswith("evidence/") and n.endswith(".log.txt"):
            days = [int(m.group(1)) for m in re.finditer(r"\bday=(\d+)", b.decode("utf-8", "replace"))]
            out["log"] = {"start_marker": b" start" in b, "days_logged": len(days), "max_day": max(days) if days else None}
    recs = []
    for n in saves:
        p = tmp_dir / Path(n).name
        p.write_bytes(arc["files"][n])
        try:
            r = save_reader(p, tag, equipment)
            r["file"] = n
            recs.append(r)
        except Exception as e:  # fail closed: a save that cannot be read is a problem, not a zero
            out["problems"].append(f"{n}: not readable ({type(e).__name__}: {e})")
    out["saves"] = recs
    out["versions"] = [{"version": r["game_version"], "source": f"SAVE_PARSED:{r['file']}"} for r in recs if r.get("game_version")]
    try:
        dated = sorted(recs, key=lambda r: day_of(r["date"]))
    except Exception as e:
        out["problems"].append(f"save dates unreadable ({e})")
        dated = []
    if len(dated) >= 2 and not out["problems"]:
        b, a = dated[0], dated[-1]
        out["span_days"] = day_of(a["date"]) - day_of(b["date"])
        out["span"] = {"start": b["date"], "end": a["date"]}
        if b["stock"] is None or a["stock"] is None:
            out["problems"].append(f"{equipment} not present in the stockpile of one of the saves; delta not inferred (no zero default)")
        else:
            out["stockpile_delta"] = a["stock"] - b["stock"]
    elif not out["problems"]:
        out["problems"].append("fewer than two readable saves with distinct dates; the stockpile delta needs a before and an after save")
    return out


# ---------------------------------------------------------------- statistics / rules
def summarize_values(vals: list[float]) -> dict:
    n = len(vals)
    mean = sum(vals) / n
    if n < 2:
        return {"n": n, "mean": mean, "sd": None, "ci95": None}
    sd = math.sqrt(sum((v - mean) ** 2 for v in vals) / (n - 1))
    half = T95.get(n - 1, 1.96) * sd / math.sqrt(n)
    return {"n": n, "mean": mean, "sd": sd, "ci95": [mean - half, mean + half]}


def classify(vals: list[float], pred: dict, tolerance, required: int, deterministic: bool) -> tuple[str, str, dict]:
    low, high, central = pred["low"], pred["high"], pred["central"]
    st = summarize_values(vals)
    n = st["n"]
    spread = max(vals) - min(vals)
    if deterministic and n >= 2 and spread > 0:
        return "INSUFFICIENT_EVIDENCE", (f"the spec says deterministic but {n} runs differ (spread {spread}); the determinism "
                                         "assumption or the setup is wrong, so no agreement or disagreement is established"), st
    lo, hi = (st["ci95"] if (not deterministic and n >= 2) else (min(vals), max(vals)))
    if not deterministic and n < 2:
        return "INSUFFICIENT_EVIDENCE", "stochastic outcome with one run: no distribution, no uncertainty estimate", st
    inside = low <= lo and hi <= high
    if tolerance is not None:
        band = (central * (1 - tolerance), central * (1 + tolerance))
        within = band[0] <= lo and hi <= band[1]
        st["tolerance_band"] = list(band)
        if within and n >= required:
            return "EMPIRICALLY_SUPPORTED", f"{n} run(s) (required {required}) within the pre-fixed tolerance band {band}", st
        if within:
            return "INSUFFICIENT_EVIDENCE", f"within tolerance but only {n} of {required} required runs", st
    if hi < low or lo > high:
        if n >= 2:
            return "EMPIRICALLY_CONTRADICTED", f"{n} runs entirely {'below' if hi < low else 'above'} the registered range [{low}, {high}]", st
        return "INSUFFICIENT_EVIDENCE", (f"CANDIDATE contradiction: the single run is {'below' if hi < low else 'above'} "
                                         f"[{low}, {high}]; repeat it (and confirm the game version) before concluding"), st
    if inside and tolerance is None:
        return "SOURCE_CONSISTENT", ("inside the registered PROVISIONAL range only; no tolerance was fixed before observing, so this is "
                                     "not empirical support (the range is wide by construction)"), st
    if inside:
        return "INSUFFICIENT_EVIDENCE", "inside the registered range but not within the pre-fixed tolerance band", st
    return "INSUFFICIENT_EVIDENCE", f"observations straddle a boundary of [{low}, {high}] (or the interval does)", st


# ---------------------------------------------------------------- main comparison
def compare(spec: dict, prediction_bytes: bytes, archive_paths: list[Path], save_reader=default_save_reader, tmp_dir: Path | None = None) -> dict:
    import tempfile
    pred = json.loads(prediction_bytes)
    reg = spec["prediction"]
    if reg["status"] != "REGISTERED" or reg.get("sha256") != sha(prediction_bytes):
        raise CompareError("the prediction file is not the one registered in the spec (hash mismatch or not REGISTERED)")
    if pred.get("registered_before_observation") is not True or pred.get("observations_present"):
        raise CompareError("the prediction was not registered before observation")
    if pred["experiment_id"] != spec["id"]:
        raise CompareError("prediction and spec name different experiments")
    if "equipment_units_produced" not in pred.get("predicted", {}):
        raise CompareError(f"{spec['id']}: only production predictions can be compared; combat observations (duration, "
                           "organisation, strength, losses) have no automated reader yet, so compare them by hand")
    arcs = [read_archive(p) for p in archive_paths]
    for a in arcs:
        if a["manifest"]["experiment_id"] != spec["id"]:
            raise CompareError(f"{a['path']} is for experiment {a['manifest']['experiment_id']}, not {spec['id']}")
    tag = next(c["tag"] for c in spec["countries"] if c["role"] == "PLAYER")
    equip = pred["predicted"]["equipment_units_produced"]["equipment"]
    target = pred["predicted"]["equipment_units_produced"]
    predicted_version = pred["game"]["version"]
    tol = next((o["tolerance"] for o in spec["measured_outcomes"] if o["name"] == "equipment_stockpile_delta"), None)
    required, deterministic = spec["repetitions"]["required"], spec["repetitions"]["deterministic"]

    with tempfile.TemporaryDirectory() as td:
        runs = [observe_run(a, tag, equip, save_reader, Path(tmp_dir or td)) for a in arcs]
    synthetic = any((a["manifest"].get("origin") or "") != "OWNER_RUN" for a in arcs)
    versions = [v for a in arcs for v in a["manifest"].get("game_versions", [])] + [v for r in runs for v in r["versions"]]
    problems = [p for r in runs for p in r["problems"]]
    res = {"schema": SCHEMA, "experiment_id": spec["id"], "dataset_role": spec["dataset_role"],
           "prediction": {"sha256": reg["sha256"], "registered_commit": reg["registered_commit"], "game_version": predicted_version,
                          "range": {k: target[k] for k in ("low", "central", "high")}, "equipment": equip},
           "versions_seen": versions, "runs": runs, "evidence_origin": "SYNTHETIC_TEST" if synthetic else "OWNER_RUN",
           "not_compared": ["military_ic_produced", "military_factories_at_end", "production_efficiency"]}

    def finish(cls, why, stats=None):
        res.update({"classification": cls, "reason": why, "statistics": stats})
        res["levels"] = {
            "static_validation": "this comparer's own tests are static/synthetic (test_compare.py); not a claim about these archives",
            "installation": "NOT_VERIFIED_BY_THIS_TOOL (owner-run step)",
            "in_game_execution": ("NOT_CLAIMED: synthetic archive" if synthetic else "REPORTED_BY_ARCHIVE_ONLY: not verifiable from here"),
            "evidence_collection": ("SYNTHETIC_ONLY" if synthetic else "ARCHIVE_INTEGRITY_VERIFIED (hashes), provenance owner-reported"),
            "model_validation": ("NOT_EXECUTED: synthetic input cannot validate a model" if synthetic else
                                 f"{cls} against the PROVISIONAL range; never exactness; "
                                 + ("VALIDATION dataset" if spec["dataset_role"] == "VALIDATION" else "CALIBRATION data: not independent validation"))}
        return res

    if problems:
        return finish("INSUFFICIENT_EVIDENCE", "; ".join(problems))
    distinct = sorted({norm_version(v["version"]) for v in versions if norm_version(v["version"])})
    if not distinct:
        return finish("INSUFFICIENT_EVIDENCE", "no game version recorded in the archives or readable from the saves (use --game-version when collecting)")
    if len(distinct) > 1:
        return finish("INSUFFICIENT_EVIDENCE", f"recorded game versions conflict: {['.'.join(map(str, d)) for d in distinct]}")
    pv = norm_version(predicted_version)
    k = min(len(pv), len(distinct[0]))
    if distinct[0][:k] != pv[:k]:
        return finish("VERSION_INCOMPATIBLE",
                      f"observed game version {'.'.join(map(str, distinct[0]))} differs from the prediction's {predicted_version}; "
                      "observations were not compared (a prediction from the pinned files is not a prediction of another version; see V02)")
    span = pred["span"]["days"]
    bad = [r["archive"] for r in runs if r.get("span_days") != span]
    if bad:
        return finish("INSUFFICIENT_EVIDENCE", f"run(s) {bad} cover a span different from the predicted {span} days; not compared")
    cls, why, st = classify([r["stockpile_delta"] for r in runs], target, tol, required, deterministic)
    st["values"] = [r["stockpile_delta"] for r in runs]
    st["note"] = ("stockpile delta is net of consumption and of vanilla starting lines (see the spec's known_limitations); "
                  "it is compared with the predicted equipment_units_produced range as the prediction's comparison_rule states")
    return finish(cls, why, st)


def render_markdown(r: dict) -> str:
    o = [f"# Validation comparison: {r['experiment_id']}", "", f"**Classification: {r['classification']}**", "", r["reason"], "",
         f"- Evidence origin: {r['evidence_origin']}; dataset role: {r['dataset_role']}",
         f"- Prediction sha256 `{r['prediction']['sha256'][:16]}...` (commit {r['prediction']['registered_commit'][:10]}), game {r['prediction']['game_version']}, "
         f"range {r['prediction']['range']} for {r['prediction']['equipment']}",
         f"- Versions seen: " + (", ".join(f"{v['version']} ({v['source']})" for v in r["versions_seen"]) or "none")]
    if r.get("statistics"):
        o.append(f"- Statistics: {json.dumps(r['statistics'], sort_keys=True)}")
    o += ["", "## Five levels (reported separately)", ""] + [f"- {k}: {v}" for k, v in r["levels"].items()]
    o += ["", "## Runs", ""] + [f"- {x['archive']}: delta {x.get('stockpile_delta')}, span {x.get('span_days')} days" for x in r["runs"]]
    o += ["", f"Not compared (no observation of them): {', '.join(r['not_compared'])}", ""]
    return "\n".join(o)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("archives", nargs="+", type=Path)
    ap.add_argument("--spec", required=True, type=Path)
    ap.add_argument("--prediction", required=True, type=Path)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--markdown", type=Path)
    a = ap.parse_args(argv)
    import experiment_spec as es
    try:
        spec = es.validate_experiment(json.loads(a.spec.read_text(encoding="utf-8")))
        r = compare(spec, a.prediction.read_bytes(), a.archives)
    except (CompareError, es.SpecError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    if a.json:
        a.json.write_text(json.dumps(r, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    md = render_markdown(r)
    if a.markdown:
        a.markdown.write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
