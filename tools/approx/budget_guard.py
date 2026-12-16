"""Equal-budget guard (R016, PLANNING_APPROXIMATION): how unequal a budget-sized matchup really is.

Whole-division sizing can give one side far more equipment than the other. Every land matchup therefore reports
the ratio (mine / enemy) and, for budget sizing, rankings use only matchups within 1 +/- ``max_budget_gap``. Before
a matchup is excluded, ``land_lab.apply_sizing`` tries the smallest whole multiple of both sides that fits, up to
``MAX_SCALED_DIVISIONS`` divisions a side. No combat formula is computed here.
"""
DEFAULT_MAX_BUDGET_GAP = 0.10
MAX_SCALED_DIVISIONS = 24
NOT_VALIDATED = "NOT VALIDATED IN GAME"


def ratio(mine, enemy):
    return mine / enemy if enemy else None


def within(value, gap=DEFAULT_MAX_BUDGET_GAP):
    return value is not None and abs(value - 1.0) <= gap + 1e-9


def reason(value, gap):
    shown = "n/a" if value is None else f"{value:.3f}"
    return (f"budget ratio {shown} is outside 1 +/- {gap:.2f} and no whole-division sizing within "
            f"{MAX_SCALED_DIVISIONS} divisions a side brings it inside")
