"""Focused regressions for the PLANNING_APPROXIMATION country start summary (real pinned zip)."""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx.clausewitz import open_pinned, parse_text, read_member
from tools.approx.country_start import (CountryStartError, build_summary, country_files, expand_conditionals,
                                        load_states, main, make_context)


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


@pytest.fixture(scope="module")
def rom(zf):
    return build_summary(zf, "ROM")


def _raw_state(zf, name):
    """Independent re-read of a state file's undated, unconditional state-level buildings
    and owner with plain regexes (not via the module under test)."""
    text = re.sub(r"#[^\n]*", "", read_member(zf, name))
    owner = re.search(r"^\s*owner\s*=\s*([A-Z0-9]{3})", text, re.M).group(1)
    start = re.search(r"buildings\s*=\s*\{", text).end()
    depth, i = 1, start
    while depth:
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
    bblock = text[start:i - 1]
    bblock = re.sub(r"\d+\s*=\s*\{[^}]*\}", "", bblock)  # province-level entries
    builds = {k: int(v) for k, v in re.findall(r"(\w+)\s*=\s*(\d+)", bblock)}
    manpower = int(re.search(r"manpower\s*=\s*(\d+)", text).group(1))
    return owner, builds, manpower


def test_labelled_planning_approximation(rom):
    assert rom["classification"] == "PLANNING_APPROXIMATION"
    assert rom["exactness_evidence"] is False
    assert rom["country_files"] == ["history/countries/ROM - Romania.txt"]
    assert rom["malformed_files"] == []


def test_major_tag_state_and_factory_totals_reproduced_from_source(zf):
    ger = build_summary(zf, "GER")
    owned = {s["id"]: s for s in ger["owned_states"]}
    expected_ids, civ, mil, dock, mp = [], 0, 0, 0, 0
    for name in sorted(n for n in zf.namelist() if n.startswith("history/states/") and n.endswith(".txt")):
        text = read_member(zf, name)
        if not re.search(r"^\s*owner\s*=\s*GER\b", text, re.M):
            continue
        sid = int(re.search(r"\bid\s*=\s*(\d+)", text).group(1))
        owner, builds, manpower = _raw_state(zf, name)
        # re-derived independently: states with no conditional blocks and no dated block on or
        # before the 1936.1.1 start, whose (first) buildings block precedes any dated block
        dates = [m for m in re.finditer(r"(\d{4})\.(\d+)\.(\d+)\s*=\s*\{", text)]
        if owner != "GER" or re.search(r"\b(?:if|IF)\s*=", text):
            continue
        if any(tuple(map(int, m.groups())) <= (1936, 1, 1) for m in dates):
            continue
        if dates and text.find("buildings") > dates[0].start():
            continue
        expected_ids.append(sid)
        assert owned[sid]["buildings"]["value"] == builds, name
        assert owned[sid]["manpower"]["value"] == manpower
        civ += builds.get("industrial_complex", 0)
        mil += builds.get("arms_factory", 0)
        dock += builds.get("dockyard", 0)
        mp += manpower
    assert len(expected_ids) > 20
    # every owned state was either re-derived above or carries dated/conditional history
    f = ger["owned_totals"]["factories"]
    assert f["status"] == "SOURCE_DERIVED"
    assert f["value"]["industrial_complex"] >= civ and f["value"]["arms_factory"] >= mil
    plain = [owned[i] for i in expected_ids]
    assert sum(s["buildings"]["value"].get("arms_factory", 0) for s in plain) == mil
    assert sum(s["buildings"]["value"].get("dockyard", 0) for s in plain) == dock
    assert f["value"]["total_factories"] == sum(
        f["value"][k] for k in ("industrial_complex", "arms_factory", "dockyard"))


def test_rom_totals_match_independent_reread(zf, rom):
    civ = mil = dock = mp = 0
    for s in rom["owned_states"]:
        owner, builds, manpower = _raw_state(zf, s["file"])
        assert owner == "ROM"
        assert s["buildings"]["value"] == builds
        civ += builds.get("industrial_complex", 0)
        mil += builds.get("arms_factory", 0)
        dock += builds.get("dockyard", 0)
        mp += manpower
    f = rom["owned_totals"]["factories"]["value"]
    assert (f["industrial_complex"], f["arms_factory"], f["dockyard"]) == (civ, mil, dock)
    assert rom["owned_totals"]["manpower"]["value"] == mp
    assert rom["capital"]["value"] == 46 and rom["capital"]["status"] == "SOURCE_DERIVED"


def test_province_buildings_counted_separately(rom):
    s971 = next(s for s in rom["owned_states"] if s["id"] == 971)
    assert "naval_base" not in s971["buildings"]["value"]
    assert s971["province_buildings"]["value"]["657"]["naval_base"] == 8
    assert "province-level" in s971["province_buildings"]["note"]


def test_conditioned_blocks_are_unresolved_not_applied(rom):
    techs = rom["technologies"]["value"]
    assert "infantry_weapons1" in techs
    # DLC-conditioned set_technology entries are not applied
    for dlc_tech in ("gwtank", "gwtank_chassis", "early_fighter", "iw_small_airframe", "early_submarine"):
        assert dlc_tech not in techs
    blocks = rom["unresolved_country_blocks"]
    assert all(b["status"] == "UNRESOLVED" for b in blocks)
    dlc = [b for b in blocks if any("has_dlc=" in c for c in b.get("conditions", []))]
    assert any("set_technology" in b["effects"] for b in dlc)
    # the DoD-conditioned idea is not applied
    assert "ROM_king_carol_ii_hedonist" not in [i["id"] for i in rom["ideas"]]
    assert [i["id"] for i in rom["ideas"]] == ["neutrality_idea"]


def test_politics_leader_and_laws(rom):
    assert rom["ruling_ideology"] == {"value": "democratic", "status": "SOURCE_DERIVED"}
    assert rom["popularities"]["value"] == {"democratic": 60, "fascism": 18, "communism": 2, "neutrality": 20}
    leader = rom["country_leader"]
    assert leader["value"] == "ROM_gheorghe_tatarescu" and leader["status"] == "APPROXIMATED"
    rec = {r["id"]: r for r in rom["recruited_characters"]}
    tat = rec["ROM_gheorghe_tatarescu"]["character"]
    assert tat["status"] == "SOURCE_DERIVED"
    assert {"ideology": "conservatism", "group": "democratic"} in tat["value"]["leader_ideologies"]
    # history sets no law ideas: category defaults are APPROXIMATED, not SOURCE_DERIVED
    assert rom["laws"]["economy"] == {
        "value": "civilian_economy", "status": "APPROXIMATED",
        "note": "category default (default = yes) assumed; history sets no idea of this law category"}


def test_history_set_laws_are_source_derived(zf):
    ger = build_summary(zf, "GER")
    assert ger["laws"]["economy"]["value"] == "partial_economic_mobilisation"
    assert ger["laws"]["economy"]["status"] == "SOURCE_DERIVED"


def test_dated_blocks_after_date_are_excluded(rom, zf):
    assert {b["date"] for b in rom["excluded_dated_blocks"]} == {"1939.1.1"}
    assert "interwar_artillery" not in rom["technologies"]["value"]
    late = build_summary(zf, "ROM", "1939.1.1")
    assert late["excluded_dated_blocks"] == []
    assert late["ruling_ideology"]["value"] == "neutrality"
    assert "interwar_artillery" in late["technologies"]["value"]
    assert "neutrality_idea" not in [i["id"] for i in late["ideas"]]


def test_state_dated_ownership_change(zf):
    # history/states/1033: owner GXC, 1938.10.25 = { owner = CHI }; the 1936.1.1 transfer is DLC-conditioned
    early = build_summary(zf, "GXC")
    late = build_summary(zf, "GXC", "1938.12.1")
    assert 1033 in [s["id"] for s in early["owned_states"]]
    assert 1033 not in [s["id"] for s in late["owned_states"]]
    cond = [u for u in early["unresolved_state_blocks"] if u["state"] == 1033]
    assert cond and "transfer_state_to" in cond[0]["effects"] and cond[0]["status"] == "UNRESOLVED"


def test_unknown_tag_fails_closed(zf):
    with pytest.raises(CountryStartError):
        build_summary(zf, "QQQ")
    with pytest.raises(CountryStartError):
        build_summary(zf, "ROM", "1936-01-01")
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--tag", "QQQ"]) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"


def test_country_file_match_is_exact_tag(zf):
    assert country_files(zf, "ROM") == ["history/countries/ROM - Romania.txt"]
    assert all(n.startswith("history/countries/GER") for n in country_files(zf, "GER"))


def test_date_tokens_are_merged():
    block, errors = parse_text("1939.1.1 = { a = 1 }\nlast = \"1933.12.20\"\nd > 1936.1.1\nx = 44.5")
    assert errors == []
    assert [e["key"] for e in block] == ["1939.1.1", "last", "d", "x"]
    assert block[2]["value"] == "1936.1.1" and block[3]["value"] == "44.5"


def test_cli_formats(zf):
    for fmt in ("text", "markdown", "json"):
        buf = io.StringIO()
        with redirect_stdout(buf):
            assert main(["--tag", "ROM", "--format", fmt]) == 0
        assert "PLANNING_APPROXIMATION" in buf.getvalue()


# ---------------------------------------------------------------- X078: declared DLC / game-rule conditions

def test_has_dlc_block_applied_under_one_set_and_not_another(zf):
    # hand-checked: ROM history gates early_submarine on NOT Man the Guns and early_ship_hull_light on Man the Guns
    mtg = build_summary(zf, "ROM", dlcs=["Man the Guns"])
    none = build_summary(zf, "ROM", dlcs=["none"])
    assert "early_ship_hull_light" in mtg["technologies"]["value"]
    assert "early_submarine" not in mtg["technologies"]["value"]
    assert "early_submarine" in none["technologies"]["value"]
    assert "early_ship_hull_light" not in none["technologies"]["value"]
    assert none["declared"]["dlcs"] == [] and mtg["declared"]["dlcs"] == ["Man the Guns"]
    assert {b["result"] for b in mtg["evaluated_country_blocks"]} == {True, False}


def test_state_country_scope_transfers_follow_the_declared_set(zf):
    # history/states/594 and 599: 1938.10.25 `if NOT Waking the Tiger { CHI = { transfer_state = PREV } }`
    def states(dlcs):
        return {s["id"]: s for s in load_states(zf, (1939, 1, 1), make_context(zf, dlcs))[0]}
    default, without, with_ = states(None), states(["none"]), states(["Waking the Tiger"])
    for sid in (594, 599):
        assert default[sid]["owner"] == "GXC" and with_[sid]["owner"] == "GXC"
        assert without[sid]["owner"] == without[sid]["controller"] == "CHI"
    assert "GXC" not in without[594]["cores"] and "GXC" in without[599]["cores"]
    # history/states/592: JAP = { set_province_controller = 1047 } does not change the state controller
    assert any(p["tag"] == "JAP" and p["province"] == 1047 for p in without[592]["province_controllers"])
    assert without[592]["controller"] != "JAP"


def test_non_dlc_limit_and_its_chain_stay_unresolved():
    block, errors = parse_text(
        'if = { limit = { has_dlc = "A" has_war = yes } a = 1 else = { b = 1 } }\n'
        'if = { limit = { has_dlc = "B" } c = 1 }\n'
        'else_if = { limit = { has_game_rule = { rule = r option = o } } d = 1 }\n'
        'else = { e = 1 }\n'
        'if = { limit = { NOT = { has_dlc = "A" has_dlc = "B" } } f = 1 }')
    assert errors == []

    def run(dlcs, rules=()):
        unresolved, evaluated = [], []
        out = expand_conditionals([(None, e) for e in block], make_context(None, dlcs, rules),
                                  unresolved, evaluated)
        return [e["key"] for _, e in out], unresolved

    keys, unresolved = run(["A"])
    assert keys == []  # undeclared game rule: else_if and else unknown; mixed NOT unknown
    assert unresolved[0]["conditions"] == ["has_dlc=A", "has_war=yes"]
    assert len(unresolved) == 5 and all(u["status"] == "UNRESOLVED" for u in unresolved)
    assert run(["B"])[0] == ["c"]
    assert run(["A"], ["r=o"])[0] == ["d"]
    assert run(["A"], ["r=other"])[0] == ["e"]
    assert run(["none"], ["r=other"])[0] == ["e", "f"]
    assert make_context(None) is None
    for bad in (dict(dlcs=["none", "A"]), dict(game_rules=["r"])):
        with pytest.raises(CountryStartError):
            make_context(None, **bad)


def test_default_is_unchanged_and_declared_set_is_printed(zf, rom):
    assert build_summary(zf, "ROM", dlcs=None) == rom and "declared" not in rom
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--tag", "ROM", "--dlc", "none"]) == 0
    assert "declared DLC set: none" in buf.getvalue()
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--tag", "ROM", "--dlc", "Waking the Tiger", "--format", "markdown"]) == 0
    assert "Declared DLC set: ['Waking the Tiger']" in buf.getvalue()


# ---------------------------------------------------------------- X085: --start at a bookmark year

def _raw_dated_lines(zf, member, date_prefix):
    """Independent re-read: line numbers of the first key inside a dated block 'YYYY.M.D = {'."""
    lines = read_member(zf, member).splitlines()
    for i, ln in enumerate(lines, 1):
        if re.match(rf"\s*{re.escape(date_prefix)}\s*=\s*\{{", ln):
            return i
    return None


def test_start_1939_ger_adds_dated_blocks(zf):
    s36 = build_summary(zf, "GER", "1936.1.1")
    s39 = build_summary(zf, "GER", "1939.1.1", start_mode=True)
    assert s39["start_bookmark"]["value"]["bookmark"]["date"] == "1939.8.14"
    assert s39["start_bookmark"]["status"] == "APPROXIMATED"
    assert set(s36["technologies"]["value"]) < set(s39["technologies"]["value"])
    assert (s39["owned_totals"]["factories"]["value"]["total_factories"]
            > s36["owned_totals"]["factories"]["value"]["total_factories"])
    assert len(s39["owned_states"]) > len(s36["owned_states"])
    ab = s39["applied_dated_blocks"]
    assert ab["country"] and ab["states"]
    first = next(x for x in ab["country"] if x["date"] == "1939.1.1")
    assert first["file"].startswith("history/countries/GER")
    # the reported line is inside the raw dated block, which starts above it
    block_line = _raw_dated_lines(zf, first["file"], "1939.1.1")
    assert block_line is not None and first["line"] > block_line
    # an Anschluss state transfer is traced to its file/line
    st = next(x for x in ab["states"] if x["state"] == 152 and x["key"] == "owner")
    assert st["date"] == "1938.3.12" and "Upper Austria" in st["file"]
    assert _raw_dated_lines(zf, st["file"], "1938.3.12") < st["line"]
    assert 152 in {r["id"] for r in s39["owned_states"]}
    assert 152 not in {r["id"] for r in s36["owned_states"]}


def test_start_1939_non_major_poland(zf):
    s36 = build_summary(zf, "POL", "1936.1.1")
    s39 = build_summary(zf, "POL", "1939.1.1", start_mode=True)
    assert set(s36["technologies"]["value"]) < set(s39["technologies"]["value"])
    assert any(x["key"] == "add_claim_by" and "Danzig" in x["file"]
               for x in s39["applied_dated_blocks"]["states"])
    assert all(tuple(map(int, x["date"].split("."))) <= (1939, 1, 1)
               for x in s39["applied_dated_blocks"]["country"] + s39["applied_dated_blocks"]["states"])


def test_start_without_bookmark_exits_2(zf):
    with pytest.raises(CountryStartError, match="no bookmark"):
        build_summary(zf, "GER", "1937.1.1", start_mode=True)
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(["--tag", "GER", "--start", "1937.1.1"])
    assert rc == 2 and json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"


def test_default_output_has_no_start_keys(zf):
    s = build_summary(zf, "GER")
    assert "start_bookmark" not in s and "applied_dated_blocks" not in s
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert main(["--tag", "GER", "--start", "1936.1.1", "--format", "json"]) == 0
    r = json.loads(buf.getvalue())
    assert r["start_bookmark"]["value"]["bookmark"]["date"] == "1936.1.1"
    for k in s:
        if k not in ("simplifications",):
            assert r[k] == s[k], k
