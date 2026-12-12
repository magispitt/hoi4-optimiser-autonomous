"""Plan configuration file for the planning CLIs (X083, PLANNING_APPROXIMATION).

``--config FILE.json`` supplies any option of ``force_for_date`` (including its war-date sweep), ``branch_compare`` and
``campaign_plan``; ``--write-config FILE`` writes the resolved configuration of the run.

* The file is one flat JSON object. A key is an option name without the leading ``--`` (``war-date``, ``tank-roles``,
  ``no-slot-cap``). Scalars are strings, integers or numbers as the option expects, list options take a JSON list of
  strings, flag options take a boolean. Unknown keys, wrong types and bad choices exit 2; nothing is ignored.
* Options given on the command line override the file's values (a list option is replaced, never merged).
* The file is user input, never evidence. Nothing here reads game files.
* The start-stockpile choice (``no-start-stockpile``, where the tool has it) is always recorded, default included;
  a file without the key replays with the default (stockpile included) and the report says so (M016).
* When ``--config`` or ``--write-config`` is used the report echoes the resolved configuration and its sha256
  (the sha256 of the canonical, key-sorted JSON), so a plan can be re-run exactly. A run without either option is
  byte-unchanged from before X083.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys

CLASSIFICATION = "PLANNING_APPROXIMATION"
CONTROL = ("config", "write-config")
STOCKPILE_KEY = "no-start-stockpile"
ALWAYS_RECORDED = (STOCKPILE_KEY,)  # M016: written even at its default, so a saved plan states the choice


class ConfigError(Exception):
    pass


def add_cli(ap):
    ap.add_argument("--config", default=None, metavar="FILE.json",
                    help="JSON object of option values (option name without --); command-line options override it (X083)")
    ap.add_argument("--write-config", default=None, metavar="FILE.json",
                    help="write this run's resolved configuration to FILE and echo it with its sha256 (X083)")


def _key(action):
    longs = [o for o in action.option_strings if o.startswith("--")]
    return longs[0][2:] if longs else None


def _options(ap):
    """{key: action} for every configurable option, in declaration order."""
    out = {}
    for act in ap._actions:
        k = _key(act)
        if k is None or k == "help" or k in CONTROL:
            continue
        out[k] = act
    return out


def _is_flag(act):
    return isinstance(act, (argparse._StoreTrueAction, argparse._StoreFalseAction))


def _is_list(act):
    return act.nargs in ("*", "+") or isinstance(act, argparse._AppendAction)


def canonical(resolved):
    return json.dumps(resolved, sort_keys=True, separators=(",", ":"), default=str)


def sha256(resolved):
    return hashlib.sha256(canonical(resolved).encode("utf-8")).hexdigest()


def load_file(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError as exc:
        raise ConfigError(f"cannot read configuration file {path}: {exc}") from None
    except json.JSONDecodeError as exc:
        raise ConfigError(f"configuration file {path} is not valid JSON: {exc}") from None
    if not isinstance(data, dict):
        raise ConfigError("configuration file must contain one JSON object")
    return data


def _tokens(key, act, value):
    """Command-line tokens for one file entry; wrong types raise ConfigError."""
    opt = f"--{key}"
    if _is_flag(act):
        if not isinstance(value, bool):
            raise ConfigError(f"{key}: expected true or false")
        return [opt] if value == (act.const is True) else []
    if _is_list(act):
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise ConfigError(f"{key}: expected a JSON list of strings")
        if isinstance(act, argparse._AppendAction):
            return [f"{opt}={v}" for v in value]
        if act.nargs == "+" and not value:
            raise ConfigError(f"{key}: expected a non-empty list")
        return [opt] + value
    if act.type is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ConfigError(f"{key}: expected an integer")
    elif act.type is float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ConfigError(f"{key}: expected a number")
    elif not isinstance(value, str):
        raise ConfigError(f"{key}: expected a string")
    return [f"{opt}={value}"]


class _Raiser:
    def __init__(self, ap):
        self.ap = ap

    def __enter__(self):
        self.old = self.ap.error

        def raise_error(message):
            raise ConfigError(message)
        self.ap.error = raise_error

    def __exit__(self, *exc):
        self.ap.error = self.old


def _given_on_cli(ap, argv):
    """Namespace holding only the options typed on the command line (defaults and requirements suspended)."""
    saved = [(a, a.default, a.required) for a in ap._actions]
    try:
        for a, _d, _r in saved:
            a.default = argparse.SUPPRESS
            if a.option_strings:
                a.required = False
        return ap.parse_args(argv)
    finally:
        for a, d, r in saved:
            a.default, a.required = d, r


def parse_args(ap, argv=None):
    """Parse with the optional configuration file; the namespace gets ``_plan_config`` (None when not used)."""
    argv = list(sys.argv[1:] if argv is None else argv)  # M016: a direct run must keep its typed options
    cli = _given_on_cli(ap, argv)
    cfg_path = getattr(cli, "config", None)
    write_path = getattr(cli, "write_config", None)
    if cfg_path is None and write_path is None:
        a = ap.parse_args(argv)
        a._plan_config = None
        return a
    opts = _options(ap)
    file_vals = load_file(cfg_path) if cfg_path is not None else {}
    for k in file_vals:
        if k in CONTROL:
            raise ConfigError(f"{k}: not allowed inside a configuration file")
        if k not in opts:
            raise ConfigError(f"unknown configuration key: {k}")
    typed = {act.dest for act in opts.values() if act.dest in vars(cli)}
    synth = []
    for k, v in file_vals.items():
        if opts[k].dest not in typed:
            synth += _tokens(k, opts[k], v)
    with _Raiser(ap):
        a = ap.parse_args(synth + argv)
    resolved = {}
    for k, act in opts.items():
        if act.dest in typed or k in file_vals or k in ALWAYS_RECORDED:
            val = getattr(a, act.dest)
            if _is_flag(act):
                if val != act.default or k in ALWAYS_RECORDED:
                    resolved[k] = val
            else:
                resolved[k] = val
    a._plan_config = {"resolved": resolved, "sha256": sha256(resolved),
                      "stockpile_unset_in_file": (cfg_path is not None and STOCKPILE_KEY in opts
                                                  and STOCKPILE_KEY not in file_vals)}
    if write_path is not None:
        try:
            with open(write_path, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(resolved, indent=1) + "\n")
        except OSError as exc:
            raise ConfigError(f"cannot write configuration file {write_path}: {exc}") from None
    return a


def section(a):
    """The echoed configuration block, or None when no configuration option was used."""
    pc = getattr(a, "_plan_config", None)
    if pc is None:
        return None
    out = {"resolved": pc["resolved"], "sha256": pc["sha256"], "status": "APPROXIMATED",
           "note": "user-supplied option values (never evidence); the sha256 is of the canonical key-sorted JSON "
                   "of the resolved options"}
    if STOCKPILE_KEY in pc["resolved"]:
        excluded = pc["resolved"][STOCKPILE_KEY]
        if excluded:
            why = "--no-start-stockpile: the start equipment stockpile is left out"
        elif pc["stockpile_unset_in_file"]:
            why = (f"the configuration file does not set {STOCKPILE_KEY}: the default (start stockpile included) "
                   "applies")
        else:
            why = "default: the start equipment stockpile is included"
        out["start_stockpile"] = {"value": "excluded" if excluded else "included", "note": why}
    return out


def attach(a, rep):
    """JSON reports: add the ``configuration`` key (no-op without a configuration option)."""
    sec = section(a)
    if sec is not None and isinstance(rep, dict):
        rep["configuration"] = sec
    return rep


def footer(a, fmt):
    """Text appended after a non-JSON report ('' without a configuration option)."""
    sec = section(a)
    if sec is None:
        return ""
    body = json.dumps(sec["resolved"], indent=1, sort_keys=True)
    stock = sec.get("start_stockpile")
    stock = "" if stock is None else f"start stockpile {stock['value']}: {stock['note']}"
    if fmt in ("html", "print"):
        return f"\n<!-- resolved configuration sha256={sec['sha256']}\n{body}\n{stock}\n-->\n"
    if fmt == "markdown":
        return (f"\n## Resolved configuration\n\nsha256 `{sec['sha256']}` ({sec['status']}: {sec['note']})\n\n"
                f"```json\n{body}\n```\n" + (f"\n{stock}\n" if stock else ""))
    return f"\nresolved configuration sha256 {sec['sha256']}\n{body}\n" + (f"{stock}\n" if stock else "")


def failure(exc):
    return json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)})
