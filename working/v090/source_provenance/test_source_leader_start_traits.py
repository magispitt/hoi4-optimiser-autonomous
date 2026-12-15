import io
import json
import re
import zipfile

import pytest

import source_leader_start_traits as m
import source_leader_start_traits_cli as cli

SNAP = "a" * 64


def committed():
    return json.loads(cli.OUT_JSON.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def archive():
    with zipfile.ZipFile(cli.ZIP) as z:
        yield z


def plain_hits(archive, token):
    """Independent plain-text search (no tokenizer): file -> [line numbers] for whole-word matches in .txt files."""
    pat = re.compile(r"(?<![A-Za-z0-9_.\-])" + re.escape(token) + r"(?![A-Za-z0-9_.\-])")
    out = {}
    for name in archive.namelist():
        if name.endswith(".txt"):
            lines = [i for i, l in enumerate(archive.read(name).decode("utf-8-sig", "replace").splitlines(), 1)
                     if pat.search(l.split("#")[0])]
            if lines:
                out[name] = lines
    return out


def row(trait):
    return next(r for r in committed()["rows"] if r["trait_id"] == trait)


# ---- committed report
def test_committed_report_and_markdown_are_reproducible():
    assert cli.main(["--check"]) == 0


def test_report_covers_exactly_the_matrix_sites_and_is_diagnostic_only():
    r = committed()
    matrix = json.loads(cli.MATRIX.read_text(encoding="utf-8"))
    sites = [(n, i["brace_path"][-1]) for n, i in enumerate(matrix["instances"]) if i["source_domain"] == "common/country_leader"]
    assert [(x["instance"], x["trait_id"]) for x in r["rows"]] == sites and r["site_count"] == 49
    assert sum(r["counts"].values()) == 49
    assert set(x["classification"] for x in r["rows"]) <= {m.PRESENT, m.ABSENT, m.UNRESOLVED}
    assert r["authoritative_modifier_ledger"] is None and r["all_required_contributors_resolved"] is False
    assert r["factory_efficiency_execution_authorized"] is False
    assert r["classification"] == "NON_AUTHORITATIVE_COUNTRY_LEADER_START_TRAITS"


def test_snapshot_mismatch_fails_closed(archive):
    matrix = json.loads(cli.MATRIX.read_text(encoding="utf-8"))
    with pytest.raises(ValueError):
        m.build_report(matrix, archive, "x", "b" * 64)


# ---- hand derivations from the pinned files
def test_absent_no_holder_derived_by_plain_search(archive):
    t = "GER_four_year_plan_plenipotentiary"
    assert row(t)["classification"] == m.ABSENT and row(t)["holder_count"] == 0
    files = plain_hits(archive, t)
    assert set(files) <= {"common/country_leader/00_traits.txt"} or all(f.startswith("common/country_leader/") for f in files)
    assert not any(f.startswith("common/characters/") for f in files)


def test_absent_other_country_holder_derived_by_plain_search(archive):
    t = "JAN_polarizing_leader"
    r = row(t)
    assert r["classification"] == m.ABSENT and r["reason"] == "NO_HOLDER_CAN_REACH_ENG_BY_SOURCE"
    assert [h["character"] for h in r["holders"]] == ["JAN_grand_admiral_johan_mayen"]
    assert list(plain_hits(archive, t)) == ["common/characters/JAN.txt", "common/country_leader/00_traits.txt"] or \
        set(plain_hits(archive, t)) == {"common/characters/JAN.txt", "common/country_leader/00_traits.txt"}
    refs = {f for f in plain_hits(archive, "JAN_grand_admiral_johan_mayen") if not f.startswith("common/characters/")}
    assert refs and all(f.startswith("history/countries/JAN - ") for f in refs)


def test_trait_added_elsewhere_stays_unresolved(archive):
    r = row("the_academic")
    assert r["classification"] == m.UNRESOLVED and r["reason"] == "TRAIT_ID_REFERENCED_OUTSIDE_DEFINITION_AND_CHARACTERS"
    files = {f for f in plain_hits(archive, "the_academic") if not f.startswith(("common/characters/", "common/country_leader/"))}
    assert files, "a non-definition reference must exist for this to be unresolved"


def test_no_site_has_an_eng_holder_in_pinned_characters(archive):
    # Hand check: no ENG.txt character role lists any of the 49 trait ids.
    wanted = {r["trait_id"] for r in committed()["rows"]}
    text = archive.read("common/characters/ENG.txt").decode("utf-8-sig")
    assert not [t for t in wanted if re.search(r"(?<![A-Za-z0-9_])" + re.escape(t) + r"(?![A-Za-z0-9_])", text)]
    assert all(h["attributed_tag"] != "ENG" for r in committed()["rows"] for h in r["holders"])


def test_real_history_contexts_match_hand_reading(archive):
    ev = m.history_events(archive)
    by = {e["character"]: e for e in ev if e["op"] == "recruit_character"}
    assert by["ENG_winston_churchill"]["context"] == "top"          # line 631, top level
    assert by["ENG_neville_chamberlain"]["context"] == "dated"      # inside 1939.1.1
    assert by["ENG_robert_menzies"]["context"] == "conditional"     # inside if has_dlc
    assert by["ENG_jack_churchill"]["context"] == "conditional"
    assert committed()["history_statement_contexts"]["conditional"] == 2


# ---- synthetic archives: each rule isolated
def synth(chars, history, extra=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in chars.items():
            z.writestr(f"common/characters/{name}.txt", text)
        z.writestr(m.HISTORY_PATH, history)
        for name, text in (extra or {}).items():
            z.writestr(name, text)
    return zipfile.ZipFile(io.BytesIO(buf.getvalue()))


def matrix_for(*traits):
    return {"snapshot_sha256": SNAP, "instances": [
        {"source_domain": "common/country_leader", "brace_path": ["leader_traits", t], "path": "common/country_leader/x.txt",
         "opening_lines": [1, 2]} for t in traits]}


def char(name, trait, role="country_leader", wrap=None):
    body = f"{role} = {{ traits = {{ {trait} }} }}"
    if wrap:
        body = f"instance = {{ {wrap} {body} }}"
    return f"characters = {{ {name} = {{ {body} }} }}"


def classify(chars, history, trait="t_x", extra=None):
    a = synth(chars, history, extra)
    r = m.build_report(matrix_for(trait), a, "z", SNAP)
    return r["rows"][0]


def test_top_level_recruit_is_present():
    r = classify({"ENG": char("ENG_a", "t_x")}, "recruit_character = ENG_a\n")
    assert r["classification"] == m.PRESENT


def test_dated_before_snapshot_present_and_after_snapshot_unresolved():
    ok = classify({"ENG": char("ENG_a", "t_x")}, "1939.1.1 = { recruit_character = ENG_a }\n")
    late = classify({"ENG": char("ENG_a", "t_x")}, "1941.1.1 = { recruit_character = ENG_a }\n")
    assert ok["classification"] == m.PRESENT
    assert late["classification"] == m.UNRESOLVED and late["holders"][0]["status"] == "UNRESOLVED_RECRUITMENT_NOT_EXCLUDED"


def test_conditionally_recruited_character_stays_unresolved():
    r = classify({"ENG": char("ENG_a", "t_x")},
                 'if = { limit = { has_dlc = "X" } recruit_character = ENG_a }\n')
    assert r["classification"] == m.UNRESOLVED
    assert r["holders"][0]["history_state"] == "CONDITIONAL_OR_LATER"


def test_recruit_then_retire_is_not_present_but_other_reference_keeps_unresolved():
    h = "recruit_character = ENG_a\n1939.1.1 = { retire_character = ENG_a }\n"
    r = classify({"ENG": char("ENG_a", "t_x")}, h)
    assert r["classification"] == m.ABSENT and r["holders"][0]["status"] == "RETIRED_BY_HISTORY_NO_OTHER_REFERENCE"
    r2 = classify({"ENG": char("ENG_a", "t_x")}, h,
                  extra={"common/national_focus/x.txt": "focus = { completion_reward = { recruit_character = ENG_a } }"})
    assert r2["classification"] == m.UNRESOLVED


def test_instance_allowed_condition_blocks_present():
    c = char("ENG_a", "t_x", wrap='allowed = { has_dlc = "X" }')
    assert classify({"ENG": c}, "recruit_character = ENG_a\n")["classification"] == m.UNRESOLVED
    c2 = char("ENG_a", "t_x", wrap="")
    assert classify({"ENG": c2}, "recruit_character = ENG_a\n")["classification"] == m.PRESENT


def test_other_country_holder_reachable_from_focus_is_unresolved_but_own_history_is_absent():
    base = {"GER": char("GER_a", "t_x", role="advisor")}
    own = {"history/countries/GER - Germany.txt": "recruit_character = GER_a"}
    assert classify(base, "", extra=own)["classification"] == m.ABSENT
    out = dict(own, **{"events/e.txt": "country_event = { option = { ENG = { recruit_character = GER_a } } }"})
    assert classify(base, "", extra=out)["classification"] == m.UNRESOLVED


def test_unattributed_file_and_trait_reference_rules():
    assert classify({"00_generic": char("X_a", "t_x")}, "")["classification"] == m.UNRESOLVED
    read_only = {"events/e.txt": "trigger = { has_country_leader_trait = t_x }"}
    adding = {"events/e.txt": "effect = { add_country_leader_trait = t_x }"}
    assert classify({}, "", extra=read_only)["classification"] == m.ABSENT
    assert classify({}, "", extra=adding)["classification"] == m.UNRESOLVED


def test_comment_text_is_not_a_reference():
    assert classify({}, "", extra={"events/e.txt": "# add_country_leader_trait = t_x\n"})["classification"] == m.ABSENT


# ---- blocker remainder integration
def test_blocker_remainder_carries_the_a037_counts():
    rem = json.loads((cli.PROV / "BLOCKER_REMAINDER.json").read_text(encoding="utf-8"))
    st = rem["bounds"]["country_leader"]["start_traits"]
    assert st["counts"] == committed()["counts"] and st["site_count"] == 49
    assert rem["primary_blocker_status"] == "OPEN"
    assert "A037" in (cli.PROV / "BLOCKER_REMAINDER.md").read_text(encoding="utf-8")
