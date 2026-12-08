"""Focused regressions for tools.approx.border_front and the ``--border`` options (X075, PLANNING_APPROXIMATION).

The border of the hand-checked pair (ROM and HUN, 1936.6.1) is re-read independently from the pinned files: state
ownership and province lists by regular expression over ``history/states``, terrain from ``map/definition.csv`` and
the bitmap contacts by a byte search over the raw BMP rows. The synthetic owner maps and the synthetic save block are
TEST-ONLY. Nothing here is a golden or exactness evidence."""
import io
import json
import math
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import border_front as bf
from tools.approx import division_matchup as dm
from tools.approx import enemy_force as ef
from tools.approx import force_for_date as ffd
from tools.approx import province_map as pm
from tools.approx import save_start as sst
from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.save_summary import FIXTURE

DATE = "1936.6.1"
BOUNDS = dict(top=2, division_limit=30, pool=30, tank_limit=5)


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def index(zf):
    return pm.load_index(zf)


@pytest.fixture(scope="module")
def rom_hun(zf, index):
    return bf.section(zf, "ROM", "HUN", DATE, index=index)


@pytest.fixture(scope="module")
def combat():
    return dm._combat()


def _cli(mod, argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = mod.main(argv)
    return code, buf.getvalue()


# ---- independent re-read of the files --------------------------------------------------------------------------

def _state_owner_and_provinces(zf):
    """{province: (state file owner tag)} by regex over the state files (the first ``owner =`` is the start owner)."""
    out = {}
    for name in zf.namelist():
        if "history/states/" not in name or not name.endswith(".txt"):
            continue
        text = read_member(zf, name)
        provs = re.search(r"provinces\s*=\s*\{([^}]*)\}", text)
        owner = re.search(r"\bowner\s*=\s*(\w+)", text)
        if provs and owner:
            for p in provs.group(1).split():
                out[int(p)] = owner.group(1)
    return out


def _definition(zf):
    rows = [ln.split(";") for ln in read_member(zf, "map/definition.csv").splitlines() if ln.strip()]
    return {int(r[0]): {"colour": bytes((int(r[3]), int(r[2]), int(r[1]))), "kind": r[4], "terrain": r[6]}
            for r in rows}


def _touch_in_bitmap(zf, a_colour, b_colour):
    """True when a pixel of colour a is directly left/right/above/below a pixel of colour b (byte search)."""
    data = zf.read(pm._member(zf, pm.BITMAP))
    width, height, rows = pm.read_bmp_rows(data)
    # reuse only the header parse; the contact search below is independent of province_map's pixel_contacts
    import struct
    offset = struct.unpack_from("<I", data, 10)[0]
    stride = (width * 3 + 3) // 4 * 4
    raw = [data[offset + y * stride: offset + y * stride + width * 3] for y in range(height)]

    def positions(row, colour):
        i = row.find(colour)
        while i != -1:
            if i % 3 == 0:
                yield i // 3
            i = row.find(colour, i + 1)

    for y, row in enumerate(raw):
        for x in positions(row, a_colour):
            if x + 1 < width and row[3 * x + 3: 3 * x + 6] == b_colour:
                return True
            if x > 0 and row[3 * x - 3: 3 * x] == b_colour:
                return True
            for yy in (y - 1, y + 1):
                if 0 <= yy < height and raw[yy][3 * x: 3 * x + 3] == b_colour:
                    return True
    return False


def test_rom_hun_border_reread_from_the_files(zf, index, rom_hun):
    owner = _state_owner_and_provinces(zf)
    d = _definition(zf)
    got = rom_hun["border_provinces"]["value"]
    assert got["mine"] and got["enemy"] and rom_hun["shared_border"] is True
    assert all(owner[p] == "ROM" and d[p]["kind"] == "land" for p in got["mine"])
    assert all(owner[p] == "HUN" and d[p]["kind"] == "land" for p in got["enemy"])
    contacts = [tuple(c) for c in got["contacts"]]
    assert contacts == sorted(set(contacts)) and {a for a, _ in contacts} == set(got["mine"])
    for a, b in contacts:  # every reported contact touches in the raw bitmap
        assert _touch_in_bitmap(zf, d[a]["colour"], d[b]["colour"]), (a, b)
    # nothing is missed: every ROM land province that a pixel contact joins to a HUN land province is reported
    expected = {(p, n) for p in index["provinces"] if owner.get(p) == "ROM" and d[p]["kind"] == "land"
                for n, cs in index["adjacency"][p].items()
                if owner.get(n) == "HUN" and d[n]["kind"] == "land" and any(c["type"] == "pixel" for c in cs)}
    assert set(contacts) == expected
    mix = {}
    for p in set(got["mine"]) | set(got["enemy"]):
        mix[d[p]["terrain"]] = mix.get(d[p]["terrain"], 0) + 1
    assert rom_hun["terrain_mix"]["value"] == dict(sorted(mix.items()))


def test_terrain_weights_sum_to_one_and_use_simulator_terrains(rom_hun):
    w = rom_hun["terrain_weights"]["value"]
    assert math.isclose(sum(w.values()), 1.0) and set(w) <= set(bf.SIM_TERRAINS) and all(v > 0 for v in w.values())
    assert rom_hun["terrain_weights"]["status"] == "APPROXIMATED"
    assert rom_hun["border_provinces"]["status"] == "SOURCE_DERIVED"
    assert rom_hun["exactness_evidence"] is False and rom_hun["classification"] == "PLANNING_APPROXIMATION"


def test_frontage_rule_is_named_and_scales(zf, index, rom_hun):
    n = len(rom_hun["border_provinces"]["value"]["mine"])
    f = rom_hun["frontage"]
    assert f["status"] == "APPROXIMATED" and "not a game mechanic" in f["note"]
    assert f["value"]["divisions_to_cover"] == n and f["value"]["divisions_per_border_province"] == 1.0
    for rule in (0.5, 2.0, 1.5):
        sec = bf.section(zf, "ROM", "HUN", DATE, rule=rule, index=index)
        assert sec["frontage"]["value"]["divisions_to_cover"] == math.ceil(rule * n)
    for bad in (0, -1, float("nan"), float("inf"), True, "2"):
        with pytest.raises(bf.BorderFrontError):
            bf.section(zf, "ROM", "HUN", DATE, rule=bad, index=index)


def test_unresolved_items_listed(rom_hun):
    text = " ".join(u["value"] for u in rom_hun["unresolved"])
    assert all(u["status"] == "UNRESOLVED" for u in rom_hun["unresolved"])
    for word in ("ownership changes", "fortifications", "adjacencies.csv"):
        assert word in text


def test_no_shared_border_reports_so(zf, index):
    sec = bf.section(zf, "ROM", "ENG", DATE, index=index)
    assert sec["shared_border"] is False
    assert sec["border_provinces"]["value"] == {"mine": [], "enemy": [], "contacts": []}
    assert sec["frontage"]["value"]["divisions_to_cover"] == 0
    assert sec["terrain_weights"]["value"] is None and sec["terrain_weights"]["status"] == "UNRESOLVED"
    assert any("share no land border" in u["value"] for u in sec["unresolved"])
    assert any("no land border" in x or "0" in x for x in bf.lines(sec))


def test_owner_override_changes_the_border(zf, index, rom_hun):
    assert bf.section(zf, "ROM", "HUN", DATE, owners={}, ownership_note="synthetic empty", index=index)[
        "shared_border"] is False
    # synthetic ownership: two neighbouring states, one for each tag; the border lies inside those two states
    sid = next(s for s in index["states"] if pm.state_report(index, s)["neighbour_states"]
               and any("pixel" in n["contact_types"] for n in pm.state_report(index, s)["neighbour_states"]))
    other = next(n["state"] for n in pm.state_report(index, sid)["neighbour_states"] if "pixel" in n["contact_types"])
    sec = bf.section(zf, "ROM", "HUN", DATE, owners={sid: "ROM", other: "HUN"}, ownership_note="synthetic test owners",
                     index=index)
    got = sec["border_provinces"]["value"]
    assert sec["shared_border"] and set(got["mine"]) <= set(index["states"][sid])
    assert set(got["enemy"]) <= set(index["states"][other])
    assert sec["ownership"]["status"] == "APPROXIMATED"
    swapped = bf.section(zf, "HUN", "ROM", DATE, owners={sid: "ROM", other: "HUN"}, index=index)
    assert set(swapped["border_provinces"]["value"]["mine"]) == set(got["enemy"])


# ---- save ownership reader --------------------------------------------------------------------------------------

def test_save_owner_reader(tmp_path):
    text = FIXTURE.read_text(encoding="utf-8").rstrip("\n") + "\n" + (
        'states={\n\t1={\n\t\towner="ENG"\n\t}\n\t2={\n\t\towner="FRA"\n\t}\n\t3={\n\t\tcontroller="FRA"\n\t}\n}\n')
    p = tmp_path / "synthetic_owners.melted.hoi4"
    p.write_text(text, encoding="utf-8")
    owners, note = sst.read_owners(p)
    assert owners == {1: "ENG", 2: "FRA"} and "1 without" in note
    start = sst.load_save_start(p, "ENG")
    assert start["state_owners"]["value"] == {1: "ENG", 2: "FRA"} and start["state_owners"]["status"] == "APPROXIMATED"
    assert "state_owners" not in sst.section(start)
    assert sst.read_owners(FIXTURE) == ({}, "the save has no top-level states block")
    assert sst.load_save_start(FIXTURE, "ENG")["state_owners"]["status"] == "UNRESOLVED"


def test_force_for_date_border_section_uses_save_owners_or_falls_back(zf, index):
    sid = next(s for s in index["states"] if any("pixel" in n["contact_types"]
                                                  for n in pm.state_report(index, s)["neighbour_states"]))
    other = next(n["state"] for n in pm.state_report(index, sid)["neighbour_states"] if "pixel" in n["contact_types"])
    save = {"save": "synthetic.hoi4", "date": "1936.5.1",
            "state_owners": {"value": {str(sid): "ROM", str(other): "HUN"}, "status": "APPROXIMATED", "note": "x"}}
    sec = ffd.border_section(zf, "ROM", "HUN", "1937.6.1", save)
    assert sec["ownership"]["value"]["source"].startswith("save states block owners")
    assert set(sec["border_provinces"]["value"]["mine"]) <= set(index["states"][sid])
    assert any("1936.5.1" in u["value"] and "1937.6.1" in u["value"] for u in sec["unresolved"])
    empty = {"save": "s", "date": "1936.5.1", "state_owners": {"value": None, "status": "UNRESOLVED", "note": "no block"}}
    fb = ffd.border_section(zf, "ROM", "HUN", DATE, empty)
    assert fb["border_provinces"] == bf.section(zf, "ROM", "HUN", DATE, index=index)["border_provinces"]
    assert any(u["status"] == "APPROXIMATED" and "fallback" in u["note"] for u in fb["unresolved"])
    for args in (("ROM", "ROM"), ("ROM", "ZZZ")):
        with pytest.raises(ffd.ForceForDateError):
            ffd.border_section(zf, args[0], args[1], DATE)


# ---- enemy_force wiring -----------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def runs(zf, combat):
    land = None
    kw = dict(combat=combat, **BOUNDS)
    plain = ef.build_report(zf, "ROM", "HUN", DATE, terrains=["plains", "forest"], **kw)
    explicit = ef.build_report(zf, "ROM", "HUN", DATE, terrains=["plains", "forest"], border=True, **kw)
    derived = ef.build_report(zf, "ROM", "HUN", DATE, border=True, **kw)
    return plain, explicit, derived


def _dump(rep, drop=()):
    return json.dumps({k: v for k, v in rep.items() if k not in drop}, sort_keys=True, default=str)


def test_explicit_terrain_output_is_unchanged_except_the_border_section(runs):
    plain, explicit, _ = runs
    assert "border" not in plain and "border" in explicit
    assert _dump(plain) == _dump(explicit, drop=("border",))
    assert explicit["border"]["terrain_weights_applied"]["value"] is False


def test_border_terrains_become_the_grid_terrains_and_weight_the_mean(runs, rom_hun):
    _, _, derived = runs
    w = rom_hun["terrain_weights"]["value"]
    assert derived["border"]["terrain_weights_applied"]["value"] is True
    assert sorted({c["terrain"] for c in derived["grid"]}) == sorted(w)
    assert derived["parameters"]["value"]["terrains"] == sorted(w)
    for row in derived["ranking"]["value"]:
        cells = [c for c in derived["grid"] if c["mine"] == row["template_id"]]
        want = sum(w[c["terrain"]] * c["score"]["value"] for c in cells) / sum(w[c["terrain"]] for c in cells)
        assert math.isclose(row["mean"], want) and row["worst_case"] == min(c["score"]["value"] for c in cells)
    assert "border terrain weights" in derived["ranking"]["note"]
    assert derived["border"]["border_provinces"] == rom_hun["border_provinces"]


def test_rank_without_weights_is_the_plain_mean():
    grid = [{"mine": "a", "terrain": t, "score": {"value": v}} for t, v in (("plains", 1.0), ("forest", -1.0))]
    assert ef.rank(grid, ["a"])[0]["mean"] == 0.0
    assert ef.rank(grid, ["a"], {"plains": 0.75, "forest": 0.25})[0]["mean"] == 0.5


def test_no_shared_border_keeps_the_users_terrain(zf, combat):
    rep = ef.build_report(zf, "ROM", "ENG", DATE, border=True, combat=combat, **BOUNDS)
    assert rep["border"]["shared_border"] is False and rep["border"]["terrain_weights_applied"]["value"] is False
    assert {c["terrain"] for c in rep["grid"]} == {"plains"}
    plain = ef.build_report(zf, "ROM", "ENG", DATE, combat=combat, **BOUNDS)
    assert _dump(plain) == _dump(rep, drop=("border",))


def test_text_output_shows_the_border(runs):
    text = ef.render_text(runs[2])
    assert "border: ROM vs HUN border at 1936.6.1" in text and "divisions to cover the border" in text
    assert "border" not in ef.render_text(runs[0])


def test_cli_fail_closed(zf):
    code, out = _cli(ef, ["--tag", "ROM", "--enemy", "HUN,GER", "--date", DATE, "--border"])
    assert code == 2 and "FAILED_CLOSED" in out
    code, out = _cli(ef, ["--tag", "ROM", "--enemy", "HUN", "--date", DATE, "--divisions-per-border-province", "2"])
    assert code == 2 and "needs --border" in out
    code, out = _cli(ef, ["--tag", "ROM", "--enemy", "HUN", "--date", DATE, "--border",
                          "--divisions-per-border-province", "0"])
    assert code == 2 and "positive number" in out
    code, out = _cli(ffd, ["--tag", "ROM", "--war-date", "1937.6.1", "--border"])
    assert code == 2 and "one --enemy tag" in out
    code, out = _cli(ffd, ["--tag", "ROM", "--war-date", "1937.6.1", "--enemy", "HUN,GER", "--border"])
    assert code == 2 and "one --enemy tag" in out
    code, out = _cli(ffd, ["--tag", "ROM", "--war-date", "1937.6.1", "--divisions-per-border-province", "2"])
    assert code == 2 and "needs --border" in out


FFD_ARGS = ["--tag", "ROM", "--war-date", "1937.6.1", "--enemy", "HUN", "--top", "1", "--tank-limit", "10",
            "--division-limit", "30", "--air-limit", "50", "--ship-limit", "20", "--max-hulls", "1", "--tank-roles",
            "light", "--assume-technologies", "basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light",
            "basic_battery", "basic_torpedo", "gwtank_chassis", "basic_medium_tank_chassis", "engine_tech_1",
            "armor_tech_1"]


def test_force_for_date_cli_adds_the_border_beside_the_force(zf, index):
    code, out = _cli(ffd, FFD_ARGS + ["--border", "--divisions-per-border-province", "2", "--format", "json"])
    assert code == 0
    rep = json.loads(out)
    want = bf.section(zf, "ROM", "HUN", "1937.6.1", rule=2.0, index=index)
    got = dict(rep["border"])
    applied = got.pop("terrain_weights_applied")  # M005: whether the combat used the border mix, recorded beside it
    assert got == json.loads(json.dumps(want))
    assert applied["status"] == "APPROXIMATED" and isinstance(applied["value"], bool)
    assert rep["border"]["frontage"]["value"]["divisions_to_cover"] == 2 * len(want["border_provinces"]["value"]["mine"])
    code, text = _cli(ffd, FFD_ARGS + ["--border", "--format", "text"])
    assert code == 0 and "Border with the enemy (PLANNING_APPROXIMATION):" in text
    assert "divisions to cover the border" in text
    code, plain = _cli(ffd, FFD_ARGS + ["--format", "json"])
    assert code == 0 and "border" not in json.loads(plain)
    # M005 (2026-12-08): --border now also weights the combat terrains by the border mix, so the land stage, the
    # production plan fielding it, the summary lines and the recorded parameters may legitimately differ. The earlier
    # pin ("everything but the border section is identical") encoded the pre-M005 behaviour in which the border changed
    # nothing but the added section; everything else stays byte-identical.
    with_b, base = json.loads(out), json.loads(plain)
    changed = {k for k in set(with_b) | set(base) if with_b.get(k) != base.get(k)}
    assert changed <= {"border", "land", "production", "summary", "parameters"}, changed
    if applied["value"]:
        assert with_b["land"]["division_templates"]["infantry"]["combat"]["value"]["terrain_weights"]
    else:
        assert changed == {"border"}
