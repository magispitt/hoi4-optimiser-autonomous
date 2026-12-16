"""Naval Combat Laboratory batches and sensitivity (L03b); run with ``naval_lab --batch``.

PLANNING_APPROXIMATION. A batch file runs several ``naval_lab`` scenarios and compares them: either a list of
scenarios, or one base scenario and a grid of values for dotted scenario keys (every combination is one option). An
optional ``sensitivity`` section varies one uncertain input across a range and reports whether the best option for
side ``mine`` changes. Every row is an unmodified ``naval_lab.build_report`` run. Grid, sensitivity and comparison
helpers are those of ``land_lab_batch``. This module computes no combat formula.

Batch file keys (schema ``naval_lab_batch/1``): ``schema``, ``name``, ``description``; ``scenarios`` (list of
scenario files, example names or inline objects) OR ``base`` (one of those) with optional ``grid``
(``{"sides.mine.fleet.1.quantity": [4, 8]}``); ``sensitivity`` (``input`` = dotted key, ``values`` = list, or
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

from tools.approx import land_lab_batch as llb
from tools.approx import naval_lab as nl
from tools.approx import budget_guard as bg
from tools.approx import naval_matchup as nm
from tools.approx.clausewitz import open_pinned
from tools.approx.designer_bridge import DesignerBridgeError
from tools.approx.land_lab import LandLabError
from tools.approx.tech_at_date import TechAtDateError
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "naval_lab_batch_report/1"
BATCH_SCHEMA = "naval_lab_batch/1"
EXAMPLES_DIR = nl.HERE / "naval_batches"
BATCH_KEYS = ("schema", "name", "description", "scenarios", "base", "grid", "sensitivity")
MAX_ROWS = 200
# metric -> True when a larger value is better for side "mine"
METRICS = {"ic_exchange": True, "mine_ic_damage": False, "enemy_ic_damage": True, "mine_hp_lost_fraction": False,
           "enemy_hp_lost_fraction": True, "mine_ships_lost_equivalent": False, "enemy_ships_lost_equivalent": True}
DEFAULT_METRIC = "ic_exchange"
TABLE = (("mine_ic_fielded", "IC"), ("enemy_ic_fielded", "enemy IC"), ("budget_ratio", "IC ratio"), ("mine_hp_lost_fraction", "HP lost"),
         ("enemy_hp_lost_fraction", "enemy HP lost"), ("mine_ships_lost_equivalent", "ship eq. lost"),
         ("enemy_ships_lost_equivalent", "enemy ship eq. lost"), ("mine_ic_damage", "IC damage"),
         ("enemy_ic_damage", "enemy IC damage"), ("ic_exchange", "IC exchange"), ("more_hp_at_end", "more HP"),
         ("mine_screen_efficiency", "screening"), ("mine_positioning", "positioning"))
ROW_ERRORS = (nm.NavalMatchupError, DesignerBridgeError, TechAtDateError)


def batch_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_batch(arg):
    """(batch, directory for relative paths) from a file path or a bundled batch name."""
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise nl.NavalLabError(f"batch {arg!r} not found (file or bundled name; bundled: {batch_names()})")
    try:
        return json.loads(p.read_text(encoding="utf-8")), p.parent
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise nl.NavalLabError(f"batch {arg!r} is not valid JSON: {exc}") from exc


def _scenario(entry, batch_dir):
    if isinstance(entry, dict):
        return copy.deepcopy(entry)
    if not isinstance(entry, str):
        raise nl.NavalLabError("a scenario must be a file path, an example name or an object")
    local = batch_dir / entry
    return nl.load_scenario(str(local) if local.is_file() else entry)


def _sensitivity(spec):
    """(values, metric) of a sensitivity section; the range rules are ``land_lab_batch``'s."""
    if not isinstance(spec, dict):
        raise nl.NavalLabError("sensitivity must be an object")
    metric = spec.get("metric", DEFAULT_METRIC)
    if metric not in METRICS:
        raise nl.NavalLabError(f"sensitivity.metric must be one of {sorted(METRICS)}")
    values = llb.sensitivity_values({k: v for k, v in spec.items() if k not in ("metric", "choice")})
    return values, metric


def expand(batch, batch_dir):
    """The batch's scenario runs: ``{"option", "label", "context", "inputs", "value", "scenario"}``, validated."""
    if not isinstance(batch, dict):
        raise nl.NavalLabError("batch must be a JSON object")
    unknown = sorted(set(batch) - set(BATCH_KEYS))
    if unknown:
        raise nl.NavalLabError(f"batch: unsupported key(s) {unknown}; supported: {sorted(BATCH_KEYS)}")
    if batch.get("schema") != BATCH_SCHEMA:
        raise nl.NavalLabError(f"batch schema must be {BATCH_SCHEMA!r}")
    if ("scenarios" in batch) == ("base" in batch):
        raise nl.NavalLabError("batch needs exactly one of scenarios (a list) or base (with an optional grid)")
    grid = batch.get("grid", {})
    if not isinstance(grid, dict) or not all(isinstance(v, list) and v for v in grid.values()):
        raise nl.NavalLabError("batch.grid must map dotted scenario keys to non-empty lists")
    sens = batch.get("sensitivity")
    values, choice = [None], None
    if sens is not None:
        values = _sensitivity(sens)[0]
        choice = llb._choice_keys(sens, grid)
        if sens["input"] in grid:
            raise nl.NavalLabError(f"sensitivity.input {sens['input']!r} is already a grid key; give it once")
    names = llb.short_names(list(grid) + ([] if sens is None else [sens["input"]]))
    options = []
    if "scenarios" in batch:
        if grid:
            raise nl.NavalLabError("batch.grid needs base, not scenarios")
        entries = batch["scenarios"]
        if not isinstance(entries, list) or not entries:
            raise nl.NavalLabError("batch.scenarios must be a non-empty list")
        for i, entry in enumerate(entries):
            sc = _scenario(entry, batch_dir)
            name = (sc.get("name") if isinstance(sc, dict) else None) or f"scenario {i + 1}"
            options.append((f"{i + 1}: {name}", "", {}, sc))
    else:
        base = _scenario(batch["base"], batch_dir)
        keys = list(grid)
        if math.prod(len(grid[k]) for k in keys) > MAX_ROWS:
            raise nl.NavalLabError(f"batch has more than {MAX_ROWS} rows")
        for combo in itertools.product(*(grid[k] for k in keys)):
            sc = copy.deepcopy(base)
            for key, value in zip(keys, combo):
                llb.set_path(sc, key, copy.deepcopy(value))
            label = ", ".join(llb._label(names[k], v) for k, v in zip(keys, combo)) or "base"
            context = "" if choice is None else ", ".join(
                llb._label(names[k], v) for k, v in zip(keys, combo) if k not in choice)
            options.append((label, context, dict(zip(keys, combo)), sc))
    if len(options) * len(values) > MAX_ROWS:
        raise nl.NavalLabError(f"batch has more than {MAX_ROWS} rows")
    runs = []
    for index, (label, context, inputs, sc) in enumerate(options):
        for value in values:
            row_sc, row_inputs, row_label = copy.deepcopy(sc), dict(inputs), label
            if sens is not None:
                llb.set_path(row_sc, sens["input"], copy.deepcopy(value))
                row_inputs[sens["input"]] = value
                row_label = f"{label}, {llb._label(names[sens['input']], value)}"
            try:
                nl.validate_scenario(row_sc)
            except nl.NavalLabError as exc:
                raise nl.NavalLabError(f"batch row {row_label!r}: {exc}") from exc
            runs.append({"option": index, "label": row_label, "option_label": label, "context": context,
                         "inputs": row_inputs, "value": value, "scenario": row_sc})
    return runs


def _row(run, zf):
    row = {"option": run["option"], "context": run["context"], "sensitivity_value": run["value"],
           "option_label": run["option_label"], "label": run["label"], "inputs": run["inputs"]}
    try:
        rep = nl.build_report(zf, run["scenario"])
    except ROW_ERRORS as exc:
        return {**row, "status": "FAILED_CLOSED", "error": str(exc)}, []
    o = rep["outcomes"]["value"]
    last = rep["timeline"]["value"][-1]
    row.update(budget_cap=nl.CAP_REASON,
               **{k: rep[k] for k in ("scale", "budget_ratio", "within_budget_tolerance", "max_budget_gap")})
    row.update(status="OK", ic_exchange=rep["summary"]["value"]["ic_exchange"], more_hp_at_end=o["more_hp_at_end"],
               mine_screen_efficiency=last["a_screen_efficiency"], mine_positioning=last["a_positioning"])
    for side in nl.SIDES:
        row.update({f"{side}_ic_fielded": rep["sides"][side]["ic_fielded"],
                    f"{side}_hp_lost_fraction": o[side]["hp_lost_fraction"],
                    f"{side}_ships_lost_equivalent": o[side]["full_hp_ship_equivalents_lost"],
                    f"{side}_ic_damage": o[side]["ic_equivalent_strength_damage"]})
    return row, rep["unresolved"]


def sensitivity_report(spec, rows):
    values, metric = _sensitivity(spec)
    groups = {}
    for row in rows:
        groups.setdefault(row["context"], []).append(row)
    contexts = [{"context": context, **llb._compare(values, metric, group, METRICS[metric])}
                for context, group in groups.items()]
    flags = [c["leading_option_changes"] for c in contexts if c["leading_option_changes"] is not None]
    notes = ["expected-value timeline: no sampling noise; a small margin can still be within model uncertainty",
             "options are compared as given: unless they field equal IC the metric is not a like-for-like budget"]
    if len(flags) < len(contexts):
        notes.append("a context with fewer than two comparable options has no leading option to change")
    return {"input": spec["input"], "values": values, "metric": metric, "choice": spec.get("choice"),
            "better": "higher" if METRICS[metric] else "lower", "contexts": contexts,
            "leading_option_changes": any(flags) if flags else None, "notes": notes}


def build_batch_report(batch, batch_dir=EXAMPLES_DIR, zip_path=None, zf=None):
    try:
        runs = expand(batch, Path(batch_dir))
    except LandLabError as exc:  # shared grid / sensitivity helpers
        raise nl.NavalLabError(str(exc)) from exc
    rows, unresolved = [], []

    def execute(z):
        for run in runs:
            row, notes = _row(run, z)
            rows.append(row)
            unresolved.extend(u for u in notes if u not in unresolved)

    if zf is None:
        with open_pinned(zip_path) as z:
            execute(z)
    else:
        execute(zf)
    sens = batch.get("sensitivity")
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "name": batch.get("name"),
        "inputs": tagged({k: batch[k] for k in ("base", "scenarios", "grid", "sensitivity") if k in batch},
                         "APPROXIMATED", "user batch file"),
        "row_count": len(rows), "failed_rows": sum(r["status"] != "OK" for r in rows), "rows": rows,
        "row_note": tagged("one naval_lab scenario per row; " + nl.OUTCOME_NOTE, "APPROXIMATED", nm.SIM_NOTE),
        "sensitivity": None if sens is None else tagged(sensitivity_report(sens, rows), "APPROXIMATED", nm.SIM_NOTE),
        "unresolved": unresolved,
    }


def _table(rep):
    header = ["scenario"] + [title for _, title in TABLE]
    body = [[r["label"]] + [bg.cell(r) if k == "budget_ratio" else llb._cell(r[k]) for k, _ in TABLE] if r["status"] == "OK"
            else [r["label"], f"FAILED: {r['error']}"] + [""] * (len(header) - 2) for r in rep["rows"]]
    return header, body


def render_text(rep):
    header, body = _table(rep)
    lines = [f"{rep['classification']} naval_lab batch: {rep['name'] or 'batch'} (not exactness evidence)",
             f"  {rep['row_count']} rows ({rep['failed_rows']} failed)", " | ".join(header)]
    lines += [" | ".join(x for x in row if x) for row in body]
    lines += llb._sensitivity_lines(rep)
    lines += [f"[UNRESOLVED] {u['value']}" for u in rep["unresolved"]]
    return "\n".join(lines)


def render_markdown(rep):
    header, body = _table(rep)
    lines = [f"# {rep['name'] or 'Naval combat batch'}", "", f"{rep['classification']}: not exactness evidence.", "",
             f"{rep['row_count']} rows ({rep['failed_rows']} failed)", "",
             "| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c).replace("|", "/") for c in row) + " |" for row in body]
    lines += [""] + llb._sensitivity_lines(rep) + ["", "## Not modelled", ""]
    lines += [f"- {u['value']}" for u in rep["unresolved"]]
    return "\n".join(lines)


def write_csv(rep, path):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, ["label", "status", "error", *(k for k, _ in TABLE)], extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rep["rows"])


def run_cli(arg, fmt, csv_path, zip_path):
    """``naval_lab --batch``. Exit 2 when the batch is invalid or no row ran; failed rows are listed."""
    batch, base = load_batch(arg)
    rep = build_batch_report(batch, base, zip_path)
    if csv_path:
        try:
            write_csv(rep, csv_path)
        except OSError as exc:
            raise nl.NavalLabError(f"cannot write --csv {csv_path}: {exc}") from exc
    render = {"json": lambda r: json.dumps(r, indent=1, default=str), "text": render_text,
              "markdown": render_markdown}
    print(render[fmt](rep))
    return 2 if rep["failed_rows"] == rep["row_count"] else 0
