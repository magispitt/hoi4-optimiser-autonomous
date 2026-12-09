"""Ranking stability of the combat recommendation (R012, PLANNING_APPROXIMATION).

Does the recommended design survive a second rank seed and a permuted terrain order? The candidates of a ranking are
re-scored (land and tank: stochastic engine, second seed, terrain order reversed; air and naval: the certified kernels
are expected-value models with no seed, so the second ranking uses only the held-out score parts) and the top's score
margin over the runner-up is given with a paired bootstrap interval over battles (land and tank: cells = opponent x
terrain x attack/defence; air and naval: the held-out score parts).

Statuses (labelled APPROXIMATED; never exactness evidence):
  STABLE        second ranking has the same top. ``margin_separated`` says whether its interval excludes zero.
  UNSTABLE      the top changed and the margin interval of the new top over the old one includes zero.
  TOP_CHANGED   the top changed but the new top's margin interval excludes zero (reported, not hidden).
  NOT_ASSESSED  fewer than two candidates or no battles; never reported as stable.
Bootstrap: ``RESAMPLES`` resamples with ``BOOTSTRAP_SEED``, central ``LEVEL`` interval; all printed in the result.
"""
from __future__ import annotations

import random

RESAMPLES = 1000
BOOTSTRAP_SEED = 7
LEVEL = 0.95
SECOND_SEED = 101  # the held-out seed of acceptance, used as the second rank seed
STABLE, UNSTABLE, TOP_CHANGED, NOT_ASSESSED = "STABLE", "UNSTABLE", "TOP_CHANGED", "NOT_ASSESSED"
SIMPLIFICATION = ("the same candidate set is re-scored (screening is not repeated); battles are the unit resampled; "
                  "air/naval kernels have no seed, so only their held-out score parts are re-ranked")


def permuted_terrains(terrains):
    """Deterministic permutation of the terrain order (reversed; unchanged for fewer than two terrains)."""
    return tuple(reversed(tuple(terrains)))


def cell_scores(cells):
    """{(opponent, terrain, posture): win_rate + exchange} of one candidate's combat cells."""
    return {(c["opponent"], c["terrain"], c["posture"]): c["win_rate"] + c["exchange"] for c in cells}


def bootstrap_margin(first, second, resamples=RESAMPLES, seed=BOOTSTRAP_SEED, level=LEVEL):
    """Paired bootstrap of mean(first - second) over equally long per-battle score lists."""
    if len(first) != len(second):
        raise ValueError("paired battle lists must have equal length")
    n = len(first)
    if n == 0:
        return {"battles": 0, "margin": None, "low": None, "high": None, "includes_zero": None,
                "resamples": resamples, "bootstrap_seed": seed, "level": level}
    diffs = [a - b for a, b in zip(first, second)]
    rng = random.Random(seed)
    means = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(resamples))
    tail = (1 - level) / 2
    low, high = means[int(tail * resamples)], means[min(resamples - 1, int((1 - tail) * resamples))]
    return {"battles": n, "margin": sum(diffs) / n, "low": low, "high": high, "includes_zero": low <= 0 <= high,
            "resamples": resamples, "bootstrap_seed": seed, "level": level}


def _order(scores, order_key):
    return sorted(scores, key=lambda i: (-sum(scores[i].values()) / len(scores[i]), (order_key or {}).get(i, 0), i))


def assess(first_top, battle_scores, order_key=None, *, second_seed=None, terrain_order=None, resamples=RESAMPLES):
    """Stability of ``first_top`` (the recommendation of the first ranking) against a second ranking.

    ``battle_scores``: {candidate id: {battle key: score}} of the second ranking (same battle keys for every
    candidate); ``order_key``: {id: tie-break value, ascending (equipment IC)}. Never raises on thin input."""
    meta = {"second_seed": second_seed, "terrain_order": list(terrain_order) if terrain_order else None,
            "simplification": SIMPLIFICATION, "tag": "APPROXIMATED"}
    if first_top not in battle_scores or len(battle_scores) < 2:
        return {"status": NOT_ASSESSED, "first_top": first_top, "candidates": len(battle_scores),
                "reason": "fewer than two candidates or the first top was not re-scored", **meta}
    keys = sorted(battle_scores[first_top], key=repr)
    if not keys or any(sorted(s, key=repr) != keys for s in battle_scores.values()):
        return {"status": NOT_ASSESSED, "first_top": first_top, "candidates": len(battle_scores),
                "reason": "no battles, or candidates were not fought on the same battles", **meta}
    ranked = _order(battle_scores, order_key)
    second_top = ranked[0]
    vec = lambda i: [battle_scores[i][k] for k in keys]
    if second_top == first_top:
        rival = ranked[1]
        m = bootstrap_margin(vec(first_top), vec(rival), resamples)
        status, subject = STABLE, {"top": first_top, "over": rival}
    else:
        m = bootstrap_margin(vec(second_top), vec(first_top), resamples)
        status = UNSTABLE if m["includes_zero"] else TOP_CHANGED
        subject = {"top": second_top, "over": first_top}
    return {"status": status, "first_top": first_top, "second_top": second_top, "candidates": len(battle_scores),
            "margin_of": subject, "margin": m, "margin_separated": not m["includes_zero"], **meta}


def assess_cells(first_top, cells_by_id, order_key=None, **meta):
    """``assess`` on combat cells (land and tank): ``cells_by_id`` {id: dc.fight_cells list} of the second ranking."""
    return assess(first_top, {i: cell_scores(c) for i, c in cells_by_id.items()}, order_key, **meta)


def assess_parts(first_top, scores, parts, order_key=None):
    """``assess`` for the expected-value air and naval kernels: ``scores`` {id: {part: score}}; the battles are the
    held-out ``parts`` (budgets or fleet sizes and the held-out opponent set); None parts are left out for all."""
    use = [p for p in parts if all(s.get(p) is not None for s in scores.values())]
    return assess(first_top, {i: {p: s[p] for p in use} for i, s in scores.items()}, order_key,
                  terrain_order=None, second_seed=None)


def describe(st):
    """One-line text of a stability result for the reports."""
    if st is None:
        return "stability not recorded"
    if st["status"] == NOT_ASSESSED:
        return f"stability NOT_ASSESSED ({st['reason']})"
    m = st["margin"]
    seed = f"second seed {st['second_seed']}, terrain order {st['terrain_order']}" if st.get("second_seed") else \
        "no seed (expected-value kernel)"
    flag = " [margin interval includes zero: top not separated]" if st["status"] == STABLE and not st["margin_separated"] else ""
    return (f"stability {st['status']}{flag}: {st['margin_of']['top']} over {st['margin_of']['over']} margin "
            f"{m['margin']:.4f} [{m['low']:.4f}, {m['high']:.4f}] ({m['level']:.0%} bootstrap, {m['battles']} battles, "
            f"{m['resamples']} resamples, bootstrap seed {m['bootstrap_seed']}; {seed})")
