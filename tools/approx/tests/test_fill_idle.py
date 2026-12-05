"""Focused regressions for the idle research slot fill policy (X070, PLANNING_APPROXIMATION; real pinned zip)."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import design_techs as dt
from tools.approx import tech_at_date as tad
from tools.approx import tech_schedule as ts
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_index import build_index

TARGET = "advanced_machine_tools"
DATE = "1938.1.1"


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def index(zf):
    return build_index(zf)


@pytest.fixture(scope="module")
def reports(zf):
    return {p: tad.build_report(zf, "ROM", DATE, [TARGET], fill_idle=p) for p in (None, "none", "cheapest")}


def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = tad.main(argv)
    return code, buf.getvalue()


def test_none_is_byte_equal(reports):
    assert json.dumps(reports[None]) == json.dumps(reports["none"])
    assert "fill_idle" not in reports["none"]["research"]
    base = ["--tag", "ROM", "--date", DATE, "--research-targets", TARGET]
    for fmt in ("json", "text"):
        assert _cli(base + ["--format", fmt]) == _cli(base + ["--format", fmt, "--fill-idle", "none"])


def test_targets_unchanged_and_filled_added(reports):
    plain, filled = reports["none"], reports["cheapest"]
    for t, v in plain["per_technology"].items():
        assert filled["per_technology"][t] == v
    added = set(filled["per_technology"]) - set(plain["per_technology"])
    assert added and all(filled["per_technology"][t]["filled"] for t in added)
    assert set(plain["technologies"]["value"]) < set(filled["technologies"]["value"])
    assert filled["research"]["fill_idle"]["status"] == "APPROXIMATED"
    assert filled["research"]["fill_skipped"]["status"] == "UNRESOLVED"


@pytest.mark.parametrize("bound", ts.BOUNDS)
def test_no_idle_slot_while_available_and_prerequisites_first(index, reports, bound):
    techs = index["technologies"]
    granted = reports["none"]["per_technology"]
    granted = [t for t, v in granted.items() if v["status"] == "start"]
    until = ts.date_to_day(DATE) - ts.date_to_day("1936.1.1")
    sch = ts.schedule(index, [], granted, 3, "1936.1.1", fill=ts.parse_fill(index, "cheapest"), until=DATE)
    rows = sch[bound]["fill_rows"]
    done = {r["id"]: r["end_day"] for r in rows}
    start = {r["id"]: r["start_day"] for r in rows}
    assert len(done) == len(rows) and rows
    t0 = ts.date_to_day("1936.1.1")

    def met(x, day):
        return x in granted or (x in done and done[x] <= day + 0.01)

    def available(tid, day):
        t = techs[tid]
        return (ts._fill_exclusion(t) is None and tid not in granted and (tid not in start or start[tid] > day + 0.01)
                and t["start_year"]["value"] * 365 <= t0 + day + 0.01
                and all(met(d, day) for d in t["dependencies"]) and (not t["parents"] or any(met(p, day)
                                                                                             for p in t["parents"])))

    for r in rows:
        t = techs[r["id"]]
        assert r["start_day"] <= until
        assert t["start_year"]["value"] * 365 <= t0 + r["start_day"] + 0.01  # no ahead-of-time penalty
        assert all(met(d, r["start_day"]) for d in t["dependencies"])
        assert not t["parents"] or any(met(p, r["start_day"]) for p in t["parents"])
        assert not t["xor_all"] and t["conditions_present"]["status"] != "UNRESOLVED"
    for slot in (1, 2, 3):
        mine = sorted((r for r in rows if r["slot"] == slot), key=lambda r: r["start_day"])
        gaps, last = [], 0.0
        for r in mine:
            gaps.append((last, r["start_day"]))
            last = r["end_day"]
        gaps.append((last, until))
        for a, b in gaps:
            if b - a > 0.01:
                assert not [x for x in techs if available(x, a)], (slot, a, b)


def test_categories_policy_priority_and_errors(zf, index):
    cats = sorted(index["technologies"][TARGET]["categories"])
    rep = tad.build_report(zf, "ROM", DATE, [], fill_idle=f"categories:{cats[0]}")
    filled = [t for t, v in rep["per_technology"].items() if v.get("filled")]
    assert filled and all(cats[0] in index["technologies"][t]["categories"] for t in filled)
    for bad in ("categories:not_a_category", "categories:", "fastest"):
        code, out = _cli(["--tag", "ROM", "--date", DATE, "--fill-idle", bad])
        assert code == 2 and json.loads(out)["status"] == "FAILED_CLOSED", bad


def test_exclusive_pair_listed_and_never_picked(index):
    techs = index["technologies"]
    owned = {p for t in techs.values() if t["xor_all"] for p in t["parents"]}
    owned -= {x for t, v in techs.items() if v["xor_all"] for x in [t, *v["xor_all"]]}
    skipped = ts.fill_skipped(techs, {"policy": "cheapest", "categories": None}, owned, set(), {},
                              ts.date_to_day("1950.1.1"))
    assert skipped["exclusive_pairs"]
    a, b = skipped["exclusive_pairs"][0]
    assert ts._fill_exclusion(techs[a]) and ts._fill_exclusion(techs[b])
    named = ts.fill_skipped(techs, {"policy": "cheapest", "categories": None}, owned, {a}, {},
                            ts.date_to_day("1950.1.1"))
    assert [a, b] not in named["exclusive_pairs"]


def test_design_availability_uses_filled_unlock(zf, reports):
    unlocks = dt.unlock_index(zf)
    full = tad.build_report(zf, "ROM", dt.HORIZON, [], fill_idle="cheapest")["per_technology"]
    pid, tech = next((p, es[0]["technology"]) for p, es in sorted(unlocks["equipment"].items())
                     if p.startswith("ship_hull") and len(es) == 1 and full.get(es[0]["technology"], {}).get("filled")
                     and full[es[0]["technology"]].get("complete_upper"))
    rep = dt.build_report(zf, "ROM", {"hull_id": pid, "modules": {}}, "ship", cache={"index": unlocks},
                          fill_idle="cheapest")
    part = next(r for r in rep["parts"] if r["id"] == pid)
    assert part["via"] == tech and part["available"]["value"] == full[tech]["complete_upper"]
    plain = dt.build_report(zf, "ROM", {"hull_id": pid, "modules": {}}, "ship", cache={"index": unlocks})
    assert plain == dt.build_report(zf, "ROM", {"hull_id": pid, "modules": {}}, "ship", cache={"index": unlocks},
                                    fill_idle="none")


def test_force_for_date_passes_fill_through(zf):
    from tools.approx import force_for_date as ffd
    kw = dict(assume=["basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light", "basic_battery",
                      "basic_torpedo", "gwtank_chassis", "basic_medium_tank_chassis", "engine_tech_1",
                      "armor_tech_1"],
              tank_roles=["light"], top=1, tank_limit=10, division_limit=30, air_limit=50, ship_limit=20,
              max_hulls=1, design_availability=True)
    rep = ffd.build_report(zf, "ROM", "1937.6.1", fill_idle="cheapest", **kw)
    per = rep["technologies"]["per_technology"]
    assert any(v.get("filled") for v in per.values())
    assert rep["technologies"]["research"]["fill_idle"]["value"]["policy"] == "cheapest"
    assert rep["design_availability"]["designs"]
    assert "Technologies" in ffd.render_text(rep)
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = ffd.main(["--tag", "ROM", "--war-date", "1937.6.1", "--fill-idle", "fastest"])
    assert code == 2 and "--fill-idle" in buf.getvalue()
