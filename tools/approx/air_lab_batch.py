"""Air Combat Laboratory batches and sensitivity (L02b); run with ``air_lab --batch``.

PLANNING_APPROXIMATION. A batch file runs several ``air_lab`` scenarios and compares them: either a list of
scenarios, or one base scenario and a grid of values for dotted scenario keys (every combination is one option). An
optional ``sensitivity`` section varies one uncertain input across a range and reports whether the best option for
side ``mine`` changes. Every row is one engagement of an unmodified ``air_lab.build_report`` run; engagements
against different enemy wings are compared separately. Grid, sensitivity and comparison helpers are those of
``land_lab_batch``. This module computes no combat formula.

Batch file keys (schema ``air_lab_batch/1``): ``schema``, ``name``, ``description``; ``scenarios`` (list of scenario
files, example names or inline objects) OR ``base`` (one of those) with optional ``grid``
(``{"sides.mine.wings.0.design.rank": [1, 2]}``); ``sensitivity`` (``input`` = dotted key, ``values`` = list, or
``from``/``to``/``steps``; ``metric``, default ``ic_exchange``; ``choice`` = the grid key(s) you can choose
between: the other grid keys are then compared separately).
"""
from __future__ import annotations

import copy
import csv
import itertools
import json
import math
from pathlib import Path

from tools.approx import air_lab as al
from tools.approx import air_matchup as am
from tools.approx import budget_guard as bg
from tools.approx import land_lab_batch as llb
from tools.approx.clausewitz import open_pinned
from tools.approx.designer_bridge import DesignerBridgeError
from tools.approx.land_lab import LandLabError
from tools.approx.tech_at_date import TechAtDateError
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "air_lab_batch_report/1"
BATCH_SCHEMA = "air_lab_batch/1"
EXAMPLES_DIR = al.HERE / "air_batches"
BATCH_KEYS = ("schema", "name", "description", "scenarios", "base", "grid", "sensitivity")
MAX_ROWS = 500
# metric -> True when a larger value is better for side "mine"
METRICS = {"ic_exchange": True, "kill_loss_ratio": True, "mine_ic_lost": False, "enemy_ic_lost": True,
           "mine_losses": False, "enemy_losses": True, "mine_remaining": True, "enemy_remaining": False}
DEFAULT_METRIC = "ic_exchange"
COLUMNS = ("mine_wing", "enemy_wing", "mine_planes", "enemy_planes", "budget_ratio", "within_budget_tolerance", "mine_remaining", "enemy_remaining",
           "mine_losses", "enemy_losses", "mine_ic_lost", "enemy_ic_lost", "kill_loss_ratio", "ic_exchange")
ROW_ERRORS = (am.AirMatchupError, DesignerBridgeError, TechAtDateError)


def batch_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_batch(arg):
    """(batch, directory for relative paths) from a file path or a bundled batch name."""
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise al.AirLabError(f"batch {arg!r} not found (file or bundled name; bundled: {batch_names()})")
    try:
        return json.loads(p.read_text(encoding="utf-8")), p.parent
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise al.AirLabError(f"batch {arg!r} is not valid JSON: {exc}") from exc


def _scenario(entry, batch_dir):
    if isinstance(entry, dict):
        return copy.deepcopy(entry)
    if not isinstance(entry, str):
        raise al.AirLabError("a scenario must be a file path, an example name or an object")
    local = batch_dir / entry
    return al.load_scenario(str(local) if local.is_file() else entry)


def _sensitivity(spec):
    """(values, metric) of a sensitivity section; the range rules are ``land_lab_batch``'s."""
    if not isinstance(spec, dict):
        raise al.AirLabError("sensitivity must be an object")
    metric = spec.get("metric", DEFAULT_METRIC)
    if metric not in METRICS:
        raise al.AirLabError(f"sensitivity.metric must be one of {sorted(METRICS)}")
    values = llb.sensitivity_values({k: v for k, v in spec.items() if k not in ("metric", "choice")})
    return values, metric


def _engagements(scenario):
    """(mine wing names, enemy wing names) of a validated scenario, as the report names them."""
    return tuple([w.get("name") or f"{side} wing {i + 1}" for i, w in enumerate(scenario["sides"][side]["wings"])]
                 for side in al.SIDES)


def expand(batch, batch_dir):
    """The batch's scenario runs: ``{"option", "label", "context", "inputs", "value", "scenario"}``, validated."""
    if not isinstance(batch, dict):
        raise al.AirLabError("batch must be a JSON object")
    unknown = sorted(set(batch) - set(BATCH_KEYS))
    if unknown:
        raise al.AirLabError(f"batch: unsupported key(s) {unknown}; supported: {sorted(BATCH_KEYS)}")
    if batch.get("schema") != BATCH_SCHEMA:
        raise al.AirLabError(f"batch schema must be {BATCH_SCHEMA!r}")
    if ("scenarios" in batch) == ("base" in batch):
        raise al.AirLabError("batch needs exactly one of scenarios (a list) or base (with an optional grid)")
    grid = batch.get("grid", {})
    if not isinstance(grid, dict) or not all(isinstance(v, list) and v for v in grid.values()):
        raise al.AirLabError("batch.grid must map dotted scenario keys to non-empty lists")
    sens = batch.get("sensitivity")
    values, choice = [None], None
    if sens is not None:
        values = _sensitivity(sens)[0]
        choice = llb._choice_keys(sens, grid)
        if sens["input"] in grid:
            raise al.AirLabError(f"sensitivity.input {sens['input']!r} is already a grid key; give it once")
    names = llb.short_names(list(grid) + ([] if sens is None else [sens["input"]]))
    options = []
    if "scenarios" in batch:
        if grid:
            raise al.AirLabError("batch.grid needs base, not scenarios")
        entries = batch["scenarios"]
        if not isinstance(entries, list) or not entries:
            raise al.AirLabError("batch.scenarios must be a non-empty list")
        for i, entry in enumerate(entries):
            sc = _scenario(entry, batch_dir)
            name = (sc.get("name") if isinstance(sc, dict) else None) or f"scenario {i + 1}"
            options.append((f"{i + 1}: {name}", "", {}, sc))
    else:
        base = _scenario(batch["base"], batch_dir)
        keys = list(grid)
        if math.prod(len(grid[k]) for k in keys) > MAX_ROWS:
            raise al.AirLabError(f"batch has more than {MAX_ROWS} rows")
        for combo in itertools.product(*(grid[k] for k in keys)):
            sc = copy.deepcopy(base)
            for key, value in zip(keys, combo):
                llb.set_path(sc, key, copy.deepcopy(value))
            label = ", ".join(llb._label(names[k], v) for k, v in zip(keys, combo)) or "base"
            context = "" if choice is None else ", ".join(
                llb._label(names[k], v) for k, v in zip(keys, combo) if k not in choice)
            options.append((label, context, dict(zip(keys, combo)), sc))
    runs, total = [], 0
    for index, (label, context, inputs, sc) in enumerate(options):
        shape = None
        for value in values:
            row_sc, row_inputs, row_label = copy.deepcopy(sc), dict(inputs), label
            if sens is not None:
                llb.set_path(row_sc, sens["input"], copy.deepcopy(value))
                row_inputs[sens["input"]] = value
                row_label = f"{label}, {llb._label(names[sens['input']], value)}"
            try:
                al.validate_scenario(row_sc)
            except al.AirLabError as exc:
                raise al.AirLabError(f"batch row {row_label!r}: {exc}") from exc
            wings = _engagements(row_sc)
            count = (len(wings[0]), len(wings[1]))
            if shape is not None and count != shape:
                raise al.AirLabError("sensitivity.input must not change the number of wings")
            shape = count
            total += count[0] * count[1]
            if total > MAX_ROWS:
                raise al.AirLabError(f"batch has more than {MAX_ROWS} rows")
            runs.append({"option": index, "label": row_label, "option_label": label, "context": context,
                         "inputs": row_inputs, "value": value, "scenario": row_sc})
    return runs


def _rows(run, zf):
    """One row per engagement of one scenario run; a failed scenario gives a failed row per engagement."""
    mine, enemy = _engagements(run["scenario"])
    fights, error, unresolved = None, None, []
    try:
        rep = al.build_report(zf, run["scenario"])
        fights, unresolved = rep["engagements"]["value"], rep["unresolved"]
    except ROW_ERRORS as exc:
        error = str(exc)
    out = []
    for i, (a, b) in enumerate(itertools.product(mine, enemy)):
        wings = f"{a} vs {b}" if len(mine) * len(enemy) > 1 else ""
        context = ", ".join(x for x in (run["context"], f"vs {b}" if len(enemy) > 1 else "") if x)
        row = {"option": (run["option"], i), "context": context, "sensitivity_value": run["value"],
               "option_label": f"{run['option_label']} [{wings}]" if wings else run["option_label"],
               "label": f"{run['label']} [{wings}]" if wings else run["label"], "inputs": run["inputs"],
               "mine_wing": a, "enemy_wing": b}
        if fights is None:
            row.update(status="FAILED_CLOSED", error=error)
        else:
            o = fights[i]["outcomes"]
            row.update(status="OK", engine=run["scenario"].get("engine", {}).get("type", "combat"),
                       budget_cap=al.CAP_REASON, scale=fights[i]["scale"],
                       **{k: fights[i][k] for k in ("budget_ratio", "within_budget_tolerance", "max_budget_gap")},
                       kill_loss_ratio=o["mine"]["kill_loss_ratio"], ic_exchange=o["mine"]["ic_exchange_ratio"])
            for side in al.SIDES:
                row.update({f"{side}_planes": o[side]["planes"], f"{side}_remaining": o[side]["remaining"],
                            f"{side}_losses": o[side]["combat_losses"], f"{side}_ic_lost": o[side]["ic_lost"]})
        out.append(row)
    return out, unresolved


def sensitivity_report(spec, rows):
    values, metric = _sensitivity(spec)
    groups = {}
    for row in rows:
        groups.setdefault(row["context"], []).append(row)
    contexts = [{"context": context, **llb._compare(values, metric, group, METRICS[metric])}
                for context, group in groups.items()]
    flags = [c["leading_option_changes"] for c in contexts if c["leading_option_changes"] is not None]
    notes = ["expected-value engine: no sampling noise; a small margin can still be within model uncertainty"]
    if len(flags) < len(contexts):
        notes.append("a context with fewer than two comparable options has no leading option to change")
    return {"input": spec["input"], "values": values, "metric": metric, "choice": spec.get("choice"),
            "better": "higher" if METRICS[metric] else "lower", "contexts": contexts,
            "leading_option_changes": any(flags) if flags else None, "notes": notes}


def build_batch_report(batch, batch_dir=EXAMPLES_DIR, zip_path=None, zf=None):
    try:
        runs = expand(batch, Path(batch_dir))
    except LandLabError as exc:  # shared grid / sensitivity helpers
        raise al.AirLabError(str(exc)) from exc
    rows, unresolved = [], []

    def execute(z):
        for run in runs:
            out, notes = _rows(run, z)
            rows.extend(out)
            unresolved.extend(u for u in notes if u not in unresolved)

    if zf is None:
        with open_pinned(zip_path) as z:
            execute(z)
    else:
        execute(zf)
    warnings = []
    if len({r["engine"] for r in rows if r["status"] == "OK"}) > 1:
        warnings.append("rows use different engines (one combat and campaign); their numbers are not like for like")
    sens = batch.get("sensitivity")
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "name": batch.get("name"),
        "inputs": tagged({k: batch[k] for k in ("base", "scenarios", "grid", "sensitivity") if k in batch},
                         "APPROXIMATED", "user batch file"),
        "row_count": len(rows), "failed_rows": sum(r["status"] != "OK" for r in rows), "rows": rows,
        "row_note": tagged("one engagement per row; " + al.OUTCOME_NOTE, "APPROXIMATED", al.SIM_NOTE),
        "sensitivity": None if sens is None else tagged(sensitivity_report(sens, rows), "APPROXIMATED", al.SIM_NOTE),
        "warnings": warnings, "unresolved": unresolved,
    }


TABLE = (("mine_planes", "planes"), ("enemy_planes", "vs planes"), ("budget_ratio", "IC ratio"), ("mine_remaining", "remaining"),
         ("enemy_remaining", "enemy remaining"), ("mine_losses", "losses"), ("enemy_losses", "enemy losses"),
         ("mine_ic_lost", "IC lost"), ("enemy_ic_lost", "enemy IC lost"), ("kill_loss_ratio", "kill/loss"),
         ("ic_exchange", "IC exchange"))


def _table(rep):
    header = ["scenario"] + [title for _, title in TABLE]
    body = [[r["label"]] + [bg.cell(r) if k == "budget_ratio" else llb._cell(r[k]) for k, _ in TABLE] if r["status"] == "OK"
            else [r["label"], f"FAILED: {r['error']}"] + [""] * (len(header) - 2) for r in rep["rows"]]
    return header, body


def render_text(rep):
    header, body = _table(rep)
    lines = [f"{rep['classification']} air_lab batch: {rep['name'] or 'batch'} (not exactness evidence)",
             f"  {rep['row_count']} rows ({rep['failed_rows']} failed)", " | ".join(header)]
    lines += [" | ".join(x for x in row if x) for row in body]
    lines += llb._sensitivity_lines(rep)
    lines += [f"WARNING: {w}" for w in rep["warnings"]]
    lines += [f"[UNRESOLVED] {u['value']}" for u in rep["unresolved"]]
    return "\n".join(lines)


def render_markdown(rep):
    header, body = _table(rep)
    lines = [f"# {rep['name'] or 'Air combat batch'}", "", f"{rep['classification']}: not exactness evidence.", "",
             f"{rep['row_count']} rows ({rep['failed_rows']} failed)", ""] + al._md_table(header, body)
    lines += [""] + llb._sensitivity_lines(rep) + ["", "## Not modelled", ""]
    lines += [f"- {u['value']}" for u in rep["unresolved"]] + [f"- WARNING: {w}" for w in rep["warnings"]]
    return "\n".join(lines)


def write_csv(rep, path):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, ["label", "status", "error", *COLUMNS], extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rep["rows"])


def run_cli(arg, fmt, csv_path, zip_path):
    """``air_lab --batch``. Exit 2 when the batch is invalid or no row ran; failed rows are listed."""
    batch, base = load_batch(arg)
    rep = build_batch_report(batch, base, zip_path)
    if csv_path:
        try:
            write_csv(rep, csv_path)
        except OSError as exc:
            raise al.AirLabError(f"cannot write --csv {csv_path}: {exc}") from exc
    render = {"json": lambda r: json.dumps(r, indent=1, default=str), "text": render_text,
              "markdown": render_markdown}
    print(render[fmt](rep))
    return 2 if rep["failed_rows"] == rep["row_count"] else 0
