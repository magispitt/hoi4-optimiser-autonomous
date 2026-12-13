"""Optional process-parallel evaluation of independent combat tasks (M011b; a speed aid, never evidence).

``HOI4_APPROX_JOBS`` sets the number of worker processes: unset or ``1`` (default) evaluates in this process exactly as
before; a positive integer or ``auto`` (the CPUs this process may use) forks that many workers. Every task carries its
own seed and shares no state with the others, so results and their order do not depend on the number of workers
(regression: ``tests/test_combat_parallel.py``). No search bound, seed, opponent, terrain or run count is changed.
Workers are forked (they inherit the loaded certified simulator); where ``fork`` is not available the tasks run in this
process.
"""
from __future__ import annotations

import multiprocessing
import os
import time

ENV = "HOI4_APPROX_JOBS"
MIN_TASKS = 4  # fewer tasks than this are not worth forking for

# wall = seconds spent in forked batches; task = the same batches' summed per-task seconds (in the workers)
stats = {"batches": 0, "tasks": 0, "task_seconds": 0.0, "wall_seconds": 0.0}
_FN = None
_ITEMS = None


class JobsError(ValueError):
    """Fail-closed error: an unusable HOI4_APPROX_JOBS value."""


def jobs(env=None):
    """Worker count asked for by ``HOI4_APPROX_JOBS`` (1 when unset)."""
    text = (os.environ.get(ENV, "") if env is None else env).strip().lower()
    if not text:
        return 1
    if text == "auto":
        return len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    if not text.isdigit() or int(text) < 1:
        raise JobsError(f"{ENV} must be a positive integer or 'auto', not {text!r}")
    return int(text)


def _run(index):
    started = time.monotonic()
    return _FN(_ITEMS[index]), time.monotonic() - started


def ordered_map(fn, items):
    """``[fn(x) for x in items]``, in forked worker processes when ``HOI4_APPROX_JOBS`` asks for more than one."""
    global _FN, _ITEMS
    items = list(items)
    n = min(jobs(), len(items))
    if n < 2 or len(items) < MIN_TASKS or _FN is not None or "fork" not in multiprocessing.get_all_start_methods():
        return [fn(x) for x in items]
    started = time.monotonic()
    _FN, _ITEMS = fn, items  # inherited by the forked workers; only indexes and results are pickled
    try:
        with multiprocessing.get_context("fork").Pool(n) as pool:
            out = pool.map(_run, range(len(items)), chunksize=1)
    finally:
        _FN = _ITEMS = None
    stats["batches"] += 1
    stats["tasks"] += len(items)
    stats["task_seconds"] += sum(seconds for _, seconds in out)
    stats["wall_seconds"] += time.monotonic() - started
    return [result for result, _ in out]
