"""A021 regressions. Fixtures are SYNTHETIC except the pinned-source test, which reads the
committed pinned source zip and accepted pre-turn snapshot read-only."""
import copy
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from source_static_modifier_state import (CLASSIFICATION, SETTINGS_PATH, build_static_modifier_state,
                                          container_name_matches, parse_difficulty_settings, zip_reader)

HERE = Path(__file__).resolve().parent
ZIP = HERE.parents[2] / "baseline" / "v089" / "project" / "HOI4 basic information.zip"
ACCEPTED = HERE.parent / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
PATH = "common/modifiers/x.txt"
MOD = b"""# Difficulty modifiers
diff_normal_player = {
\tno_supply_grace = 36
}
diff_hard_player = { # comment {
\tproduction_factory_max_efficiency_factor = -0.2
}
strong_eng = {
\tproduction_factory_efficiency_gain_factor = 0.25
}
strong_ger = {
\tproduction_factory_efficiency_gain_factor = 0.25
}
"""
SETTINGS = b"""difficulty_settings = {
\tdifficulty_setting = {
\t\tkey = "custom_eng"
\t\tmodifier = strong_eng
\t\tcountries = { ENG }
\t\tmultiplier = 2.0
\t}
\tdifficulty_setting = {
\t\tkey = "custom_ger"
\t\tmodifier = strong_ger
\t\tcountries = { GER ITA }
\t\tmultiplier = 2.0
\t}
}
"""
SETTINGS_BYTES = SETTINGS
DIGEST = hashlib.sha256(MOD).hexdigest()


def role(name, line):
    return {"path": PATH, "source_domain": "common/modifiers", "file_sha256": DIGEST,
            "brace_path": [{"name": name, "opening_line": line}], "site_indices": [0], "site_count": 1,
            "modifier_keys": ["production_factory_max_efficiency_factor"], "applicability": "UNRESOLVED"}


def roles(*rows):
    return {"classification": "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS", "source_sha256": "src",
            "rows": list(rows) + [{"path": "common/ideas/i.txt", "source_domain": "common/ideas",
                                   "file_sha256": "h", "brace_path": [], "modifier_keys": []}],
            "source_applicability_proven": False, "factory_efficiency_execution_authorized": False}


def snap(settings=(), difficulty="normal", **kw):
    block = {"difficulty": {"presence": "PRESENT", "source_path": "global difficulty", "value": difficulty},
             "difficulty_settings": {"presence": "PRESENT", "source_path": "global difficulty_settings",
                                     "value": list(settings)}}
    block.update(kw)
    return {"canonical_snapshot_sha256": "snap", "difficulty_rules_dlc": block}


def reader(mod=MOD, settings=SETTINGS):
    files = {PATH: mod, SETTINGS_PATH: settings}
    return lambda p: files.get(p)


ALL = (role("diff_normal_player", 2), role("diff_hard_player", 5), role("strong_eng", 8), role("strong_ger", 11))


def by_name(out):
    return {r["modifier_name"]: r for r in out["rows"]}


def test_setting_scoped_eng_modifier_inactive_others_unresolved():
    r, s = roles(*ALL), snap()
    orig = copy.deepcopy((r, s))
    out = build_static_modifier_state(r, s, reader())
    assert (r, s) == orig
    assert out["classification"] == CLASSIFICATION and len(out["rows"]) == 4
    b = by_name(out)
    assert b["strong_eng"]["application_status"] == "NOT_SELECTED_EMPTY_DIFFICULTY_SETTINGS"
    assert b["strong_eng"]["eng_scoped_setting_keys"] == ["custom_eng"]
    # the setting exists only for other countries: not classified from this scope
    assert b["strong_ger"]["application_status"] == "UNRESOLVED"
    assert b["strong_ger"]["application_reason"] == "NO_ENG_SCOPED_DIFFICULTY_SETTING_FOR_MODIFIER"
    # undocumented application: the observed difficulty 'normal' is never used to decide
    for n in ("diff_normal_player", "diff_hard_player"):
        assert b[n]["application_status"] == "UNRESOLVED"
        assert b[n]["application_reason"] == "NO_SOURCE_DEFINED_APPLICATION_RULE"
    assert out["snapshot_difficulty_observed_not_used_for_classification"] == "normal"
    assert out["application_status_counts"] == {"NOT_SELECTED_EMPTY_DIFFICULTY_SETTINGS": 1, "UNRESOLVED": 3}
    assert all(x["applicability"] == "UNRESOLVED" for x in out["rows"])
    assert out["source_applicability_proven"] is False and out["factory_efficiency_execution_authorized"] is False
    assert out["authoritative_modifier_ledger"] is None


def test_difficulty_value_never_changes_the_result():
    a = build_static_modifier_state(roles(*ALL), snap(difficulty="normal"), reader())
    h = build_static_modifier_state(roles(*ALL), snap(difficulty="hard"), reader())
    assert [r["application_status"] for r in a["rows"]] == [r["application_status"] for r in h["rows"]]


def test_non_empty_or_unattested_settings_stay_unresolved():
    out = build_static_modifier_state(roles(role("strong_eng", 8)), snap(settings=["custom_ger"]), reader())
    assert out["rows"][0]["application_status"] == "UNRESOLVED"
    assert out["rows"][0]["application_reason"] == "NON_EMPTY_DIFFICULTY_SETTINGS_ENTRY_FORMAT_UNDOCUMENTED"
    # even the selecting key being present is not promoted to ACTIVE
    out = build_static_modifier_state(roles(role("strong_eng", 8)), snap(settings=["custom_eng"]), reader())
    assert out["rows"][0]["application_status"] == "UNRESOLVED"


@pytest.mark.parametrize("change", ["presence", "path", "type", "no_block", "bad_snapshot"])
def test_unattested_snapshot_settings(change):
    s = snap()
    f = s["difficulty_rules_dlc"]["difficulty_settings"]
    if change == "presence": f["presence"] = "ABSENT"
    elif change == "path": f["source_path"] = "global game_rules"
    elif change == "type": f["value"] = None
    elif change == "no_block": s = {"canonical_snapshot_sha256": "snap"}
    elif change == "bad_snapshot": s = None
    out = build_static_modifier_state(roles(role("strong_eng", 8)), s, reader())
    assert out["rows"][0]["application_status"] == "UNRESOLVED"
    assert out["snapshot_difficulty_settings"] is None


@pytest.mark.parametrize("change,reason", [
    ("digest", "SOURCE_FILE_DIGEST_MISMATCH"), ("missing", "SOURCE_FILE_UNAVAILABLE"),
    ("wrong_line", "OPENING_LINE_IS_NOT_THE_NAMED_TOP_LEVEL_CONTAINER"),
    ("wrong_name", "OPENING_LINE_IS_NOT_THE_NAMED_TOP_LEVEL_CONTAINER"),
    ("range", "OPENING_LINE_IS_NOT_THE_NAMED_TOP_LEVEL_CONTAINER"),
    ("nested", "CONTAINER_NOT_A_TOP_LEVEL_STATIC_MODIFIER")])
def test_unverifiable_container_identity_stays_unresolved(change, reason):
    row, rd = role("strong_eng", 8), reader()
    if change == "digest": row["file_sha256"] = "0" * 64
    elif change == "missing": rd = lambda p: None if p == PATH else SETTINGS_BYTES
    elif change == "wrong_line": row["brace_path"][0]["opening_line"] = 9
    elif change == "wrong_name": row["brace_path"][0]["name"] = "strong_ger"
    elif change == "range": row["brace_path"][0]["opening_line"] = 999
    elif change == "nested": row["brace_path"].append({"name": "inner", "opening_line": 9})
    out = build_static_modifier_state(roles(row), snap(), rd)
    assert out["rows"][0]["application_status"] == "UNRESOLVED" and out["rows"][0]["modifier_name"] is None
    assert out["rows"][0]["application_reason"] == reason


def test_settings_source_unavailable_or_unparseable():
    out = build_static_modifier_state(roles(role("strong_eng", 8)), snap(), lambda p: MOD if p == PATH else None)
    assert out["rows"][0]["application_reason"] == "DIFFICULTY_SETTINGS_SOURCE_UNAVAILABLE"
    out = build_static_modifier_state(roles(role("strong_eng", 8)), snap(), reader(settings=b"x = {"))
    assert out["rows"][0]["application_reason"] == "DIFFICULTY_SETTINGS_SOURCE_UNPARSEABLE"
    assert out["rows"][0]["application_status"] == "UNRESOLVED"


def test_parse_difficulty_settings_and_rejections():
    p = parse_difficulty_settings(SETTINGS.decode())
    assert p == {"strong_eng": [{"key": "custom_eng", "countries": ["ENG"]}],
                 "strong_ger": [{"key": "custom_ger", "countries": ["GER", "ITA"]}]}
    for bad in ("difficulty_settings = { difficulty_setting = { key = \"a\" countries = { ENG } } }",
                "difficulty_settings = { difficulty_setting = { key = \"a\" modifier = m } }",
                "difficulty_settings = { other = { key = \"a\" } }",
                "difficulty_settings = { difficulty_setting = { key = \"a\" key = \"b\" modifier = m countries = { A } } }",
                "difficulty_settings = {"):
        with pytest.raises(ValueError):
            parse_difficulty_settings(bad)


def test_container_name_matches_requires_top_level_exact_line():
    t = MOD.decode()
    assert container_name_matches(t, "diff_normal_player", 2)
    assert not container_name_matches(t, "diff_normal_player", 3)
    assert not container_name_matches(t, "diff_normal", 2)
    assert not container_name_matches("outer = {\n inner = {\n }\n}\n", "inner", 2)


@pytest.mark.parametrize("change", ["cls", "promoted", "authorized", "dup"])
def test_rejects_promoted_inputs(change):
    r = roles(role("strong_eng", 8))
    if change == "cls": r["classification"] = "X"
    elif change == "promoted": r["source_applicability_proven"] = True
    elif change == "authorized": r["factory_efficiency_execution_authorized"] = True
    else: r["rows"].append(copy.deepcopy(r["rows"][0]))
    with pytest.raises(ValueError):
        build_static_modifier_state(r, snap(), reader())


def test_pinned_source_against_accepted_snapshot():
    """The five pinned common/modifiers containers: only diff_strong_ai_generic is source-scoped to ENG via
    custom_diff_strong_eng and the accepted snapshot serializes an empty difficulty_settings list."""
    snapshot = json.loads(ACCEPTED.read_text(encoding="utf-8"))
    read = zip_reader(ZIP)
    data = read("common/modifiers/00_static_modifiers.txt")
    digest = hashlib.sha256(data).hexdigest()
    rows = [dict(role(n, ln), path="common/modifiers/00_static_modifiers.txt", file_sha256=digest)
            for n, ln in (("diff_very_easy_player", 367), ("diff_easy_player", 379), ("diff_hard_player", 395),
                          ("diff_very_hard_player", 403), ("diff_strong_ai_generic", 439))]
    out = build_static_modifier_state(roles(*rows), snapshot, read)
    b = by_name(out)
    assert b["diff_strong_ai_generic"]["application_status"] == "NOT_SELECTED_EMPTY_DIFFICULTY_SETTINGS"
    assert b["diff_strong_ai_generic"]["eng_scoped_setting_keys"] == ["custom_diff_strong_eng"]
    assert all(b[n]["application_status"] == "UNRESOLVED" for n in b if n != "diff_strong_ai_generic")
    assert out["snapshot_difficulty_settings"] == []
    assert out["snapshot_difficulty_observed_not_used_for_classification"] == "normal"
    assert out["difficulty_settings_source_file_sha256"] == \
        "640da95ff21f96b06a9f38860ec1dc69cad9d5cccaec3e597317cfa8e13c103f"


def test_deterministic_cli(tmp_path):
    zp = tmp_path / "src.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr(PATH, MOD)
        z.writestr(SETTINGS_PATH, SETTINGS)
    rp, sp, op = tmp_path / "roles.json", tmp_path / "snap.json", tmp_path / "out.json"
    rp.write_text(json.dumps(roles(*ALL))); sp.write_text(json.dumps(snap()))
    texts = []
    for _ in range(2):
        subprocess.run([sys.executable, str(HERE / "source_static_modifier_state_cli.py"), str(rp), str(zp), str(sp),
                        str(op)], check=True, cwd=HERE, capture_output=True)
        texts.append(op.read_text())
    assert texts[0] == texts[1]
    assert json.loads(texts[0]) == build_static_modifier_state(roles(*ALL), snap(), reader())
