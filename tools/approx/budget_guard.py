"""Equal-budget guard (R016, PLANNING_APPROXIMATION): how unequal a budget-sized matchup really is.

Whole-division sizing can give one side far more equipment than the other. Every land matchup therefore reports
the ratio (mine / enemy) and, for budget sizing, rankings use only matchups within 1 +/- ``max_budget_gap``. Before
a matchup is excluded, ``land_lab.apply_sizing`` tries the smallest whole multiple of both sides that fits, up to
``MAX_SCALED_DIVISIONS`` divisions a side. No combat formula is computed here.

The air, naval and combined-arms tools (R016b) use the same ratio, tolerance and labels.
"""
DEFAULT_MAX_BUDGET_GAP = 0.10
MAX_SCALED_DIVISIONS = 24
MAX_SCALE = 24
LAND_CAP = f"no whole-division sizing within {MAX_SCALED_DIVISIONS} divisions a side brings it inside"
NOT_VALIDATED = "NOT VALIDATED IN GAME"


def ratio(mine, enemy):
    return mine / enemy if enemy else None


def within(value, gap=DEFAULT_MAX_BUDGET_GAP):
    return value is not None and abs(value - 1.0) <= gap + 1e-9


def reason(value, gap, cap=LAND_CAP):
    shown = "n/a" if value is None else f"{value:.3f}"
    return f"budget ratio {shown} is outside 1 +/- {gap:.2f} and {cap}"


def valid_gap(value):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and 0 <= value < 1


def fields(mine_ic, enemy_ic, gap, budget_sized):
    """Row keys of one matchup; ``within_budget_tolerance`` is None when the user sized the forces (nothing excluded)."""
    value = ratio(mine_ic, enemy_ic)
    return {"budget_ratio": value, "within_budget_tolerance": within(value, gap) if budget_sized else None,
            "max_budget_gap": gap}


def smallest_scale(trial, gap):
    """Smallest whole budget multiple k whose ratio ``trial(k)`` is within tolerance; 1 if none. ``trial`` returns None
    once a tool's caps are exceeded."""
    for k in range(1, MAX_SCALE + 1):
        value = trial(k)
        if value is None:
            break
        if within(value, gap):
            return k
    return 1


def cell(row):
    """Markdown/text cell for a matchup's ratio."""
    value = row["budget_ratio"]
    shown = "n/a" if value is None else f"{value:.3f}"
    return shown + (" (outside tolerance)" if row["within_budget_tolerance"] is False else "")
