"""Land Combat Laboratory batches and sensitivity (L01c); run with ``land_lab --batch``.

PLANNING_APPROXIMATION. A batch file runs several ``land_lab`` scenarios and compares them: either a list of
scenarios, or one base scenario and a grid of values for dotted scenario keys (every combination is one row). An
optional ``sensitivity`` section varies one uncertain input across a range and reports whether the best option for
side ``mine`` changes. Every row is an unmodified ``land_lab.build_report`` run; technology sets, evaluated
templates and the tactic catalogue are cached between rows. This module computes no combat formula.

Batch file keys (schema ``land_lab_batch/1``): ``schema``, ``name``, ``description``; ``scenarios`` (list of
scenario files, example names or inline objects) OR ``base`` (one of those) with optional ``grid``
(``{"battle.terrain": ["plains", "forest"], "sides.mine.groups.0.template": [...]}``); ``sensitivity``
(``input`` = dotted key, ``values`` = list, or ``from``/``to``/``steps``; ``metric``, default ``ic_exchange``;
``choice`` = the grid key(s) you can choose between: the other grid keys are then compared separately);
``search`` (L01d; not with ``sensitivity``): the smallest integer value of ``input`` (a group ``quantity``) in
``low``..``high`` at which side ``mine`` wins with probability ``at_least`` (default 0.5), found by bisection per row.
"""
from __future__ import annotations

import copy
import csv
import itertools
import json
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from tools.approx import budget_guard as bg
from tools.approx import division_eval as de
from tools.approx import division_matchup as dm
from tools.approx import land_lab as ll
from tools.approx.clausewitz import open_pinned
from tools.approx.designer_bridge import DesignerBridgeError
from tools.approx.tech_at_date import TechAtDateError
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "land_lab_batch_report/1"
BATCH_SCHEMA = "land_lab_batch/1"
EXAMPLES_DIR = ll.HERE / "land_batches"
BATCH_KEYS = ("schema", "name", "description", "scenarios", "base", "grid", "sensitivity", "search")
SEARCH_KEYS = ("input", "low", "high", "at_least")
SENSITIVITY_KEYS = ("input", "values", "from", "to", "steps", "metric", "choice")
MAX_ROWS = 500
MAX_JOBS = 32
# metric -> True when a larger value is better for side "mine"
METRICS = {"ic_exchange": True, "mine_victory_probability": True, "mine_replacement_ic": False,
           "mine_manpower_lost": False, "enemy_replacement_ic": True}
DEFAULT_METRIC = "ic_exchange"
COLUMNS = ("mine_divisions", "enemy_divisions", "mine_equipment_ic", "enemy_equipment_ic", "budget_ratio",
           "within_budget_tolerance", "engine", "outcome",
           "mine_victory_probability", "enemy_victory_probability", "time_limit_probability", "hours",
           "mine_manpower_lost", "enemy_manpower_lost", "mine_replacement_ic", "enemy_replacement_ic", "ic_exchange")
ROW_ERRORS = (dm.MatchupError, de.DivisionEvalError, DesignerBridgeError, TechAtDateError)


def batch_names():
    return sorted(p.stem for p in EXAMPLES_DIR.glob("*.json"))


def load_batch(arg):
    """(batch, directory for relative paths) from a file path or a bundled batch name."""
    p = Path(arg)
    if not p.is_file():
        p = EXAMPLES_DIR / f"{arg}.json"
    if not p.is_file():
        raise ll.LandLabError(f"batch {arg!r} not found (file or bundled name; bundled: {batch_names()})")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ll.LandLabError(f"batch {arg!r} is not valid JSON: {exc}") from exc
    return data, p.parent


def set_path(scenario, dotted, value):
    """Set ``scenario[a][b]...`` for ``dotted`` = "a.b..." (integers index lists); missing objects are created."""
    node = scenario
    parts = dotted.split(".")
    for i, part in enumerate(parts):
        last = i == len(parts) - 1
        if isinstance(node, list):
            if not part.isdigit() or int(part) >= len(node):
                raise ll.LandLabError(f"{dotted!r}: {part!r} is not an index of a {len(node)}-item list")
            key = int(part)
        elif isinstance(node, dict):
            key = part
        else:
            raise ll.LandLabError(f"{dotted!r}: {'.'.join(parts[:i])!r} is not an object or list")
        if last:
            node[key] = value
        else:
            node = node[key] if isinstance(node, list) else node.setdefault(key, {})


def _scenario(entry, batch_dir):
    """(scenario, directory for its relative template paths) for a path, example name or inline object."""
    if isinstance(entry, dict):
        return copy.deepcopy(entry), batch_dir
    if not isinstance(entry, str):
        raise ll.LandLabError("a scenario must be a file path, an example name or an object")
    local = batch_dir / entry
    return ll.load_scenario(str(local) if local.is_file() else entry)


def _value_for(dotted, value, batch_dir):
    """A template file given in the batch is found relative to the batch file."""
    if dotted.endswith(".template") and isinstance(value, str) and (batch_dir / value).is_file():
        return str((batch_dir / value).resolve())
    return value


def short_names(keys):
    """Readable names for dotted keys: "mine template", "terrain"; the full key where two would read alike."""
    short = {}
    for key in keys:
        parts = key.split(".")
        short[key] = f"{parts[1]} {parts[-1]}" if parts[0] == "sides" and len(parts) > 2 else parts[-1]
    return {k: (v if list(short.values()).count(v) == 1 else k) for k, v in short.items()}


def _label(name, value):
    if isinstance(value, dict):
        value = value.get("name") or value.get("mode") or json.dumps(value, sort_keys=True)
    elif isinstance(value, list) and value and all(isinstance(v, dict) and v.get("name") for v in value):
        value = "+".join(v["name"] for v in value)
    elif isinstance(value, str) and value.endswith(".json"):
        value = Path(value).name
    return f"{name}={value}"


def _choice_keys(spec, grid):
    choice = spec.get("choice")
    if choice is None:
        return None
    keys = [choice] if isinstance(choice, str) else choice
    if not isinstance(keys, list) or not keys or not all(isinstance(k, str) and k in grid for k in keys):
        raise ll.LandLabError(f"sensitivity.choice must name grid key(s); grid keys: {sorted(grid)}")
    return keys


def sensitivity_values(spec):
    if not isinstance(spec, dict):
        raise ll.LandLabError("sensitivity must be an object")
    unknown = sorted(set(spec) - set(SENSITIVITY_KEYS))
    if unknown:
        raise ll.LandLabError(f"sensitivity: unsupported key(s) {unknown}; supported: {sorted(SENSITIVITY_KEYS)}")
    if not isinstance(spec.get("input"), str):
        raise ll.LandLabError("sensitivity.input must be a dotted scenario key")
    if spec.get("metric", DEFAULT_METRIC) not in METRICS:
        raise ll.LandLabError(f"sensitivity.metric must be one of {sorted(METRICS)}")
    ranged = [k for k in ("from", "to", "steps") if k in spec]
    if "values" in spec:
        if ranged or not isinstance(spec["values"], list):
            raise ll.LandLabError("sensitivity takes either values (a list) or from, to and steps")
        values = spec["values"]
    else:
        if len(ranged) != 3:
            raise ll.LandLabError("sensitivity takes either values (a list) or from, to and steps")
        low, high = ll._number(spec["from"], "sensitivity.from"), ll._number(spec["to"], "sensitivity.to")
        steps = ll._int(spec["steps"], "sensitivity.steps", low=2)
        if steps > MAX_ROWS:
            raise ll.LandLabError(f"sensitivity.steps must be at most {MAX_ROWS}")
        values = [low + (high - low) * i / (steps - 1) for i in range(steps)]
        if isinstance(low, int) and isinstance(high, int) and all(v == math.floor(v) for v in values):
            values = [int(v) for v in values]
    if len(values) < 2 or len({json.dumps(v, sort_keys=True) for v in values}) != len(values):
        raise ll.LandLabError("sensitivity needs at least two different values")
    return values


def check_search(batch):
    """The batch's ``search`` section with defaults filled in, or None."""
    spec = batch.get("search")
    if spec is None:
        return None
    if "sensitivity" in batch:
        raise ll.LandLabError("batch takes either search or sensitivity, not both")
    if not isinstance(spec, dict) or set(spec) - set(SEARCH_KEYS):
        raise ll.LandLabError(f"search must be an object with keys from {sorted(SEARCH_KEYS)}")
    parts = str(spec.get("input", "")).split(".")
    if len(parts) != 5 or parts[0] != "sides" or parts[2] != "groups" or parts[4] != "quantity":
        raise ll.LandLabError("search.input must be sides.<mine|enemy>.groups.<i>.quantity")
    low = ll._int(spec.get("low", 1), "search.low")
    high = ll._int(spec.get("high"), "search.high", low=low)
    if high > ll.MAX_DIVISIONS:
        raise ll.LandLabError(f"search.high must be at most {ll.MAX_DIVISIONS}")
    at_least = ll._number(spec.get("at_least", 0.5), "search.at_least")
    if not 0 < at_least <= 1:
        raise ll.LandLabError("search.at_least must be above 0 and at most 1")
    return {"input": spec["input"], "low": low, "high": high, "at_least": at_least}


def expand(batch, batch_dir):
    """The batch's rows: ``{"option", "label", "inputs", "scenario", "base_dir"}``, structurally validated."""
    if not isinstance(batch, dict):
        raise ll.LandLabError("batch must be a JSON object")
    unknown = sorted(set(batch) - set(BATCH_KEYS))
    if unknown:
        raise ll.LandLabError(f"batch: unsupported key(s) {unknown}; supported: {sorted(BATCH_KEYS)}")
    if batch.get("schema") != BATCH_SCHEMA:
        raise ll.LandLabError(f"batch schema must be {BATCH_SCHEMA!r}")
    if ("scenarios" in batch) == ("base" in batch):
        raise ll.LandLabError("batch needs exactly one of scenarios (a list) or base (with an optional grid)")
    grid = batch.get("grid", {})
    if not isinstance(grid, dict) or not all(isinstance(v, list) and v for v in grid.values()):
        raise ll.LandLabError("batch.grid must map dotted scenario keys to non-empty lists")
    options = []
    search = check_search(batch)
    sens = batch.get("sensitivity")
    values = [None] if sens is None else sensitivity_values(sens)
    choice = None if sens is None else _choice_keys(sens, grid)
    if sens is not None and sens["input"] in grid:
        raise ll.LandLabError(f"sensitivity.input {sens['input']!r} is already a grid key; give it once")
    names = short_names(list(grid) + ([] if sens is None else [sens["input"]]))
    if "scenarios" in batch:
        if grid:
            raise ll.LandLabError("batch.grid needs base, not scenarios")
        entries = batch["scenarios"]
        if not isinstance(entries, list) or not entries:
            raise ll.LandLabError("batch.scenarios must be a non-empty list")
        for i, entry in enumerate(entries):
            sc, base = _scenario(entry, batch_dir)
            name = sc.get("name") or (entry if isinstance(entry, str) else f"scenario {i + 1}")
            options.append((f"{i + 1}: {name}", "", {}, sc, base))
    else:
        base_sc, base = _scenario(batch["base"], batch_dir)
        keys = list(grid)
        if math.prod(len(grid[k]) for k in keys) > MAX_ROWS:
            raise ll.LandLabError(f"batch has more than {MAX_ROWS} rows")
        for combo in itertools.product(*(grid[k] for k in keys)):
            sc = copy.deepcopy(base_sc)
            for key, value in zip(keys, combo):
                set_path(sc, key, copy.deepcopy(_value_for(key, value, batch_dir)))
            label = ", ".join(_label(names[k], v) for k, v in zip(keys, combo)) or "base"
            context = "" if choice is None else ", ".join(_label(names[k], v) for k, v in zip(keys, combo)
                                                          if k not in choice)
            options.append((label, context, dict(zip(keys, combo)), sc, base))
    if len(options) * len(values) > MAX_ROWS:
        raise ll.LandLabError(f"batch has more than {MAX_ROWS} rows")
    rows = []
    for index, (label, context, inputs, sc, base) in enumerate(options):
        for value in values:
            row_sc, row_inputs, row_label = copy.deepcopy(sc), dict(inputs), label
            if sens is not None:
                set_path(row_sc, sens["input"], copy.deepcopy(_value_for(sens["input"], value, batch_dir)))
                row_inputs[sens["input"]] = value
                row_label = f"{label}, {_label(names[sens['input']], value)}"
            try:
                ll.validate_scenario(row_sc)
            except ll.LandLabError as exc:
                raise ll.LandLabError(f"batch row {row_label!r}: {exc}") from exc
            if search:
                if row_sc.get("sizing", {}).get("mode", "explicit") != "explicit":
                    raise ll.LandLabError(f"batch row {row_label!r}: search needs sizing mode explicit")
                if row_sc.get("engine", {}).get("engine") == "expected":
                    raise ll.LandLabError(f"batch row {row_label!r}: search needs the stochastic engine")
                try:
                    set_path(copy.deepcopy(row_sc), search["input"], search["low"])
                except ll.LandLabError as exc:
                    raise ll.LandLabError(f"batch row {row_label!r}: {exc}") from exc
            rows.append({"option": index, "option_label": label, "context": context, "label": row_label,
                         "inputs": row_inputs,
                         "sensitivity_value": value, "scenario": row_sc, "base_dir": base,
                         **({"search": search} if search else {})})
    return rows


def summarise(rep):
    """The comparison columns of one ``land_lab`` report; losses and hours from the stochastic engine if run."""
    totals = rep["sizing"]["value"]["totals"]
    results, outcomes, losses = rep["results"]["value"], rep["outcomes"]["value"], rep["losses"]["value"]
    engine = "stochastic" if "stochastic" in results else "expected"
    out = {f"{side}_{key}": totals[side][key] for side in ll.SIDES for key in ("divisions", "equipment_ic")}
    out.update({k: rep["sizing"]["value"][k] for k in ("budget_ratio", "ic_ratio", "manpower_ratio", "scale",
                                                      "within_budget_tolerance", "max_budget_gap")})
    out.update(engine=engine, mine_victory_probability=None, enemy_victory_probability=None,
               time_limit_probability=None, probability_intervals=None)
    if engine == "stochastic":
        x = outcomes["stochastic"]
        probs = x["probabilities"]
        out.update(mine_victory_probability=x["mine_victory_probability"],
                   enemy_victory_probability=x["enemy_victory_probability"],
                   time_limit_probability=probs["time_limit"]["probability"], hours=x["hours"]["mean"],
                   outcome=max(probs, key=lambda k: probs[k]["count"]))
        kind = "attacker" if rep["sides"]["mine"]["role"] == "attacker" else "defender"
        mine = probs[f"{kind}_victory"]
        out["probability_intervals"] = [mine["ci95_lower"], mine["ci95_upper"]]
    else:
        out.update(hours=outcomes["expected"]["hours"], outcome=outcomes["expected"]["classification"])
    for side in ll.SIDES:
        out[f"{side}_manpower_lost"] = losses[engine][side]["manpower"]
        out[f"{side}_replacement_ic"] = losses[engine][side]["replacement_ic"]
    mine_ic = out["mine_replacement_ic"]
    out["ic_exchange"] = out["enemy_replacement_ic"] / mine_ic if mine_ic > 0 else None
    return out


def bisect_quantity(search, run):
    """Smallest n in low..high with ``run(n)`` (report, summary) winning at least ``at_least``. Bisection assumes
    the win probability does not fall when divisions are added; every evaluated point is returned so that this can
    be checked. Returns (n or None, report and summary at n or at high, evaluated points)."""
    seen = {}

    def wins(n):
        if n not in seen:
            rep = run(n)
            seen[n] = (rep, summarise(rep))
        p = seen[n][1]["mine_victory_probability"]
        if p is None:
            raise ll.LandLabError("search needs the stochastic engine")
        return p >= search["at_least"]

    low, high = search["low"], search["high"]
    found = None
    if wins(high):
        if wins(low):
            found = low
        else:
            while high - low > 1:
                mid = (low + high) // 2
                low, high = (low, mid) if wins(mid) else (mid, high)
            found = high
    points = [{"quantity": n, "mine_victory_probability": seen[n][1]["mine_victory_probability"],
               "probability_intervals": seen[n][1]["probability_intervals"]} for n in sorted(seen)]
    return found, seen[search["high"] if found is None else found], points


def run_row(row, zf, combat, land, cache, zip_path=None):
    base = {k: row[k] for k in ("option", "option_label", "context", "label", "inputs", "sensitivity_value")}
    search, extra = row.get("search"), {}

    def run(quantity=None):
        scenario = row["scenario"]
        if quantity is not None:
            scenario = copy.deepcopy(scenario)
            set_path(scenario, search["input"], quantity)
        return ll.build_report(zf, scenario, row["base_dir"], combat=combat, land=land, zip_path=zip_path,
                               cache=cache)

    try:
        if search:
            found, (rep, summary), points = bisect_quantity(search, run)
            extra = {"required_quantity": found, "search_evaluations": points,
                     "search_non_monotone": found is not None and any(
                         p["quantity"] > found and p["mine_victory_probability"] < search["at_least"] for p in points)}
        else:
            rep = run()
            summary = summarise(rep)
    except ROW_ERRORS as exc:
        return {**base, "status": "FAILED_CLOSED", "error": str(exc)}
    return {**base, "status": "OK", **summary, **extra, "warnings": rep["warnings"], "unresolved": rep["unresolved"],
            "settings": {"battle": rep["battle"], "engine": rep["engine"],
                         "sizing_mode": rep["sizing"]["value"]["mode"],
                         "modifiers": {side: rep["sides"][side]["modifiers"] for side in ll.SIDES}}}


_WORKER = {}


def _start_worker(zip_path):
    ctx = open_pinned(zip_path)
    _WORKER.update(ctx=ctx, zf=ctx.__enter__(), combat=dm._combat(), land=de._land(), cache=ll.Cache(),
                   zip_path=zip_path)


def _counts(cache):
    return {kind: dict(v) for kind, v in cache.counts.items()}


def _work(row):
    cache = _WORKER["cache"]
    before = _counts(cache)
    out = run_row(row, _WORKER["zf"], _WORKER["combat"], _WORKER["land"], cache, _WORKER["zip_path"])
    delta = {kind: {k: v[k] - before.get(kind, {}).get(k, 0) for k in v} for kind, v in _counts(cache).items()}
    return out, delta


def _compare(values, metric, rows, higher=None):
    """Leaders per value of the uncertain input among ``rows`` (one context). ``higher`` is given by callers with
    their own metrics (``air_lab_batch``)."""
    higher = METRICS[metric] if higher is None else higher
    by_option = {}
    for row in rows:
        by_option.setdefault((row["option"], row["option_label"]), []).append(row)
    compared, excluded = {}, []
    for (_, label), group in by_option.items():
        bad = [r for r in group if r["status"] != "OK" or r.get(metric) is None]
        unfair = [r for r in group if r.get("within_budget_tolerance") is False]
        if bad:
            excluded.append({"option": label, "reason": bad[0].get("error") or f"{metric} not available"})
        elif unfair:
            excluded.append({"option": label,
                             "reason": bg.reason(unfair[0]["budget_ratio"], unfair[0]["max_budget_gap"],
                                                 unfair[0].get("budget_cap", bg.LAND_CAP))})
        else:
            compared[label] = group
    per_value = []
    for i, value in enumerate(values):
        scored = {label: group[i][metric] for label, group in compared.items()}
        if not scored:
            per_value.append({"value": value, "leaders": [], "metric_by_option": {}})
            continue
        best = (max if higher else min)(scored.values())
        leaders = [k for k, v in scored.items() if math.isclose(v, best, rel_tol=1e-9, abs_tol=1e-9)]
        noisy = None
        if metric == "mine_victory_probability" and len(scored) > 1:
            low, _ = compared[leaders[0]][i]["probability_intervals"]
            rivals = [k for k in scored if k not in leaders]
            noisy = len(leaders) > 1 or any(compared[k][i]["probability_intervals"][1] >= low for k in rivals)
        others = [v for k, v in scored.items() if k not in leaders]
        margin = None
        if others and best != 0:
            margin = min(abs(best - v) for v in others) / abs(best)
        per_value.append({"value": value, "leaders": leaders, "metric_by_option": scored,
                          "relative_margin_to_next": margin, "leader_within_sampling_noise": noisy})
    changes = None
    if len(compared) > 1:
        common = set(per_value[0]["leaders"])
        for entry in per_value[1:]:
            common &= set(entry["leaders"])
        changes = not common
    response = {label: {"at_first_value": group[0][metric], "at_last_value": group[-1][metric],
                        "min": min(r[metric] for r in group), "max": max(r[metric] for r in group)}
                for label, group in compared.items()}
    return {"per_value": per_value, "leading_option_changes": changes, "option_response": response,
            "excluded_options": excluded}


def sensitivity_report(spec, rows):
    """For each value of the uncertain input, the best option for side ``mine`` by ``metric``; flags whether any
    option stays best across the whole range. Only options that ran at every value are compared. With ``choice``
    the comparison is made separately in each context (the grid values that are not chosen)."""
    metric = spec.get("metric", DEFAULT_METRIC)
    values = sensitivity_values(spec)
    groups = {}
    for row in rows:
        groups.setdefault(row["context"], []).append(row)
    contexts = [{"context": context, **_compare(values, metric, group)} for context, group in groups.items()]
    flags = [c["leading_option_changes"] for c in contexts if c["leading_option_changes"] is not None]
    notes = []
    if len(flags) < len(contexts):
        notes.append("a context with fewer than two comparable options has no leading option to change")
    if metric == "mine_victory_probability":
        if any(c["excluded_options"] for c in contexts):
            notes.append("mine_victory_probability needs the stochastic engine")
    else:
        notes.append(f"sampling noise is not assessed for {metric}; raise engine.runs or change engine.seed to check "
                     "close results")
    return {"input": spec["input"], "values": values, "metric": metric, "choice": spec.get("choice"),
            "better": "higher" if METRICS[metric] else "lower", "contexts": contexts,
            "leading_option_changes": any(flags) if flags else None, "notes": notes}


def build_batch_report(batch, batch_dir=EXAMPLES_DIR, jobs=1, zip_path=None, env=None):
    """``env`` = (zip file, combat, land) reuses already loaded sources for a serial run."""
    if not isinstance(jobs, int) or not 1 <= jobs <= MAX_JOBS:
        raise ll.LandLabError(f"--jobs must be 1..{MAX_JOBS}")
    rows = expand(batch, Path(batch_dir))
    counts = {}

    def add(delta):
        for kind, v in delta.items():
            total = counts.setdefault(kind, {"hits": 0, "misses": 0})
            for k in total:
                total[k] += v[k]

    if jobs == 1:
        cache = ll.Cache()
        if env:
            out = [run_row(r, *env, cache, zip_path) for r in rows]
        else:
            with open_pinned(zip_path) as zf:
                combat, land = dm._combat(), de._land()
                out = [run_row(r, zf, combat, land, cache, zip_path) for r in rows]
        add(cache.counts)
    else:
        with ProcessPoolExecutor(max_workers=jobs, initializer=_start_worker, initargs=(zip_path,)) as pool:
            done = list(pool.map(_work, rows))
        out = [row for row, _ in done]
        for _, delta in done:
            add(delta)
    ok = [r for r in out if r["status"] == "OK"]
    warnings = list(dict.fromkeys(f"{r['label']}: {w}" for r in ok for w in r.pop("warnings")))
    unresolved = []
    for r in ok:
        unresolved += [u for u in r.pop("unresolved") if u not in unresolved]
    if len({r["engine"] for r in ok}) > 1:
        warnings.append("rows use different engines (expected and stochastic); their numbers are not like for like")
    sens = batch.get("sensitivity")
    return {
        "schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False, "name": batch.get("name"),
        "inputs": tagged({k: batch[k] for k in ("base", "scenarios", "grid", "sensitivity", "search") if k in batch},
                         "APPROXIMATED", "user batch file"),
        "row_count": len(out), "failed_rows": len(out) - len(ok), "jobs": jobs,
        "cache": counts, "rows": out,
        "row_note": tagged("probabilities, hours and losses of each row; stochastic engine where it ran, else the "
                           "expected engine; ic_exchange = enemy replacement IC / mine", "APPROXIMATED", dm.SIM_NOTE),
        "sensitivity": None if sens is None else tagged(sensitivity_report(sens, out), "APPROXIMATED", dm.SIM_NOTE),
        "search": None if "search" not in batch else tagged(check_search(batch), "APPROXIMATED",
                                                              "bisection over whole divisions; " + dm.SIM_NOTE),
        "warnings": warnings, "unresolved": unresolved,
    }


def _cell(value):
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.3f}" if abs(value) < 10 else f"{value:.1f}"
    return str(value)


TABLE = (("mine_divisions", "div"), ("enemy_divisions", "vs div"), ("budget_ratio", "budget ratio"),
         ("mine_victory_probability", "P(mine wins)"),
         ("enemy_victory_probability", "P(enemy wins)"), ("time_limit_probability", "P(time limit)"),
         ("hours", "hours"), ("mine_manpower_lost", "men lost"), ("enemy_manpower_lost", "enemy men lost"),
         ("mine_replacement_ic", "IC lost"), ("enemy_replacement_ic", "enemy IC lost"),
         ("ic_exchange", "IC exchange"))


def _table(rep):
    search = rep.get("search") and rep["search"]["value"]
    header = ["scenario"] + (["required"] if search else []) + [title for _, title in TABLE]
    body = []
    for r in rep["rows"]:
        if r["status"] == "OK":
            required = []
            if search:
                n = r["required_quantity"]
                required = [f"not reached up to {search['high']}" if n is None else
                            f"{'<= ' if n == search['low'] else ''}{n}{' (non-monotone)' if r['search_non_monotone'] else ''}"]
            body.append([r["label"]] + required + [_cell(r[k]) for k, _ in TABLE])
        else:
            body.append([r["label"], f"FAILED: {r['error']}"] + [""] * (len(header) - 2))
    return header, body


def _search_lines(rep):
    if not rep.get("search"):
        return []
    s = rep["search"]["value"]
    return [f"required = smallest {s['input']} in {s['low']}..{s['high']} at which mine wins with probability >= "
            f"{s['at_least']}; the other columns are the battle at that size (at {s['high']} if not reached). "
            "Bisection assumes more divisions never lower the win probability."]


def _sensitivity_lines(rep):
    if rep["sensitivity"] is None:
        return []
    s = rep["sensitivity"]["value"]
    verdict = {True: "YES - no option is best across the whole range", False: "no", None: "not applicable"}
    lines = [f"Sensitivity to {s['input']} ({s['metric']}, {s['better']} is better; PLANNING_APPROXIMATION, "
             f"{bg.NOT_VALIDATED}):"]
    for c in s["contexts"]:
        if c["context"]:
            lines.append(f"In {c['context']}:")
        for e in c["per_value"]:
            noise = " (within sampling noise)" if e.get("leader_within_sampling_noise") else ""
            if e.get("relative_margin_to_next") is not None:
                noise += f" by {100 * e['relative_margin_to_next']:.1f}%"
            scores = "; ".join(f"{k} {_cell(v)}" for k, v in e["metric_by_option"].items())
            value = _cell(e["value"]) if isinstance(e["value"], float) else e["value"]
            lines.append(f"- {value}: best {' | '.join(e['leaders']) or '-'}{noise} [{scores}]")
        lines.append(f"Leading option changes across the range: {verdict[c['leading_option_changes']]}")
        lines += [f"- excluded {x['option']}: {x['reason']}" for x in c["excluded_options"]]
    lines += [f"- note: {n}" for n in s["notes"]]
    return lines


def _cache_line(rep):
    parts = [f"{k} {v['hits']} hits / {v['misses']} misses" for k, v in sorted(rep["cache"].items())]
    return f"{rep['row_count']} rows ({rep['failed_rows']} failed), {rep['jobs']} job(s); cache: {', '.join(parts)}"


def render_text(rep):
    header, body = _table(rep)
    lines = [f"{rep['classification']} land_lab batch: {rep['name'] or 'batch'} (not exactness evidence)",
             "  " + _cache_line(rep), " | ".join(header)]
    lines += [" | ".join(x for x in row if x) for row in body]
    lines += _search_lines(rep) + _sensitivity_lines(rep)
    lines += [f"WARNING: {w}" for w in rep["warnings"]]
    lines += [f"[UNRESOLVED] {u['value']}" for u in rep["unresolved"]]
    return "\n".join(lines)


def render_markdown(rep):
    header, body = _table(rep)
    lines = [f"# {rep['name'] or 'Land combat batch'}", "", f"{rep['classification']}: not exactness evidence.", "",
             _cache_line(rep), "", "| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(c.replace("|", "/") for c in row) + " |" for row in body]
    lines += [""] + _search_lines(rep) + _sensitivity_lines(rep) + ["", "## Not modelled", ""]
    lines += [f"- {u['value']}" for u in rep["unresolved"]] + [f"- WARNING: {w}" for w in rep["warnings"]]
    return "\n".join(lines)


def write_csv(rep, path):
    columns = ["label", "status", "error", *(["required_quantity"] if rep.get("search") else []), *COLUMNS]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rep["rows"])


def run_cli(arg, jobs, fmt, csv_path, zip_path):
    """``land_lab --batch``. Exit 2 when the batch is invalid or no row ran; failed rows are listed."""
    batch, base = load_batch(arg)
    rep = build_batch_report(batch, base, jobs, zip_path)
    if csv_path:
        try:
            write_csv(rep, csv_path)
        except OSError as exc:
            raise ll.LandLabError(f"cannot write --csv {csv_path}: {exc}") from exc
    render = {"json": lambda r: json.dumps(r, indent=1, default=str), "text": render_text,
              "markdown": render_markdown}
    print(render[fmt](rep))
    return 2 if rep["failed_rows"] == rep["row_count"] else 0
