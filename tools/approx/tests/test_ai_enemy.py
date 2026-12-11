"""Focused regressions for X066: enemy model from the AI files (PLANNING_APPROXIMATION).

AI target templates and design groups are re-read from the traced file:line by brace matching on the raw text.
Nothing here is exactness evidence.
"""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import ai_enemy
from tools.approx import enemy_force as ef
from tools.approx import force_for_date as ffd
from tools.approx import start_oob
from tools.approx.clausewitz import open_pinned, read_member

ASSUME = ["tech_support", "support_weapons", "tech_engineers", "tech_recon", "interwar_antitank",
          "interwar_antiair", "gw_artillery", "interwar_artillery", "infantry_weapons", "infantry_weapons1"]
COMMON = ["--tag", "ENG", "--date", "1937.1.1", "--top", "1", "--pool", "10", "--division-limit", "30",
          "--assume-technologies", *ASSUME]


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


def _run(main, argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = main(argv)
    return code, out.getvalue()


def _block_at(zf, source):
    name, line = source.rsplit(":", 1)
    text = "\n".join(ln.split("#", 1)[0] for ln in read_member(zf, name).splitlines()[int(line) - 1:])
    start = text.index("{") + 1
    depth, i = 1, start
    while depth:
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
    return text[start:i - 1]


def _counts(body, key):
    m = re.search(r"(?<![\w])" + key + r"\s*=\s*\{([^{}]*)\}", body)
    return {k: int(v) for k, v in re.findall(r"(\w+)\s*=\s*(\d+)", m.group(1))} if m else {}


@pytest.fixture(scope="module", params=[("HUN", "tag-specific", "templates_HUN"), ("ROM", "generic", "generic")])
def case(request):
    enemy, scope, stem = request.param
    code, out = _run(ef.main, [*COMMON, "--enemy", enemy, "--enemy-model", "ai-files", "--dlc", "none"])
    assert code == 0, out
    return enemy, scope, stem, json.loads(out)


def test_chosen_template_reread_from_source(zf, case):
    enemy, scope, stem, rep = case
    est = rep["enemy_estimate"]
    chosen = est["templates"]["value"][0]
    source = est["template_sources"][chosen["template_id"]]
    assert stem in source
    targets, _ = ai_enemy.template_targets(zf, enemy, ["infantry"])
    target = next(t for t in targets if t["template_id"] == chosen["template_id"])
    assert target["scope"] == scope and target["source"] == source
    body = _block_at(zf, source)
    for key in ("regiments", "support", "regimental_support"):
        assert target[key.replace("regiments", "line") if key == "regiments" else key] == _counts(body, key)
    built = {}
    for column in chosen["template"]["regiments"]:
        for b in column["battalions"]:
            built[b["unit"]["battalion"]] = built.get(b["unit"]["battalion"], 0) + 1
    assert built == _counts(body, "regiments")
    assert len(chosen["template"]["support_companies"]) == (sum(_counts(body, "support").values())
                                                           + sum(_counts(body, "regimental_support").values()))


def test_start_divisions_and_preferences_in_estimate(zf, case):
    enemy, _, _, rep = case
    est = rep["enemy_estimate"]
    expected = start_oob.build_report(zf, enemy, ["none"], evaluate_templates=False)["land"]["divisions"]
    assert est["start_divisions"]["divisions"] == expected and expected["value"] > 0
    prefs = est["equipment_preferences"]["value"]
    assert prefs and all(re.search(r"common/ai_equipment/.+:\d+$", g["source"]) for g in prefs)
    group = prefs[0]
    assert group["role"] in _block_at(zf, group["source"])
    assert all(r["reason"] for r in est["rejected_templates"]["value"])


def test_tag_specific_equipment_replaces_generic(zf):
    hun, _ = ai_enemy.equipment_preferences(zf, "HUN")
    rom, _ = ai_enemy.equipment_preferences(zf, "ROM")
    assert any("HUN_tank" in g["source"] for g in hun)
    assert not any("generic_tank" in g["source"] and g["role"] == "land_light_tank" for g in hun)
    assert any("generic_tank" in g["source"] and g["role"] == "land_light_tank" for g in rom)


def test_auto_is_the_default_and_top_ranked_stays_selectable():
    """M009: the former pin ("top-ranked is the unchanged default") kept the single-stat estimate R014 contradicted."""
    argv = [*COMMON, "--enemy", "HUN"]
    default = _run(ef.main, argv)
    explicit = _run(ef.main, [*argv, "--enemy-model", "auto"])
    assert default[0] == 0 and default == explicit
    assert json.loads(default[1])["enemy_model_requested"] == "auto"
    code, out = _run(ef.main, [*argv, "--enemy-model", "top-ranked"])
    assert code == 0 and "enemy_model" not in json.loads(out)


@pytest.mark.parametrize("main,argv", [
    (ef.main, ["--tag", "ENG", "--enemy", "HUN", "--date", "1937.1.1", "--enemy-model", "nonsense"]),
    (ef.main, ["--tag", "ENG", "--enemy", "HUN", "--date", "1937.1.1", "--enemy-model", "top-ranked", "--dlc", "none"]),
    (ffd.main, ["--tag", "ENG", "--war-date", "1937.1.1", "--enemy", "HUN", "--enemy-model", "nonsense"]),
    (ffd.main, ["--tag", "ENG", "--war-date", "1937.1.1", "--enemy-model", "ai-files"]),
])
def test_bad_model_arguments_exit_2(main, argv):
    code, out = _run(main, argv)
    assert code == 2 and json.loads(out)["status"] == "FAILED_CLOSED"


def test_force_for_date_adds_only_the_enemy_section():
    argv = ["--tag", "ROM", "--war-date", "1937.6.1", "--tank-roles", "light", "--top", "1", "--tank-limit", "10",
            "--division-limit", "30", "--air-limit", "50", "--ship-limit", "20", "--max-hulls", "1",
            "--assume-technologies", "basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light",
            "basic_battery", "basic_torpedo", "gwtank_chassis", "engine_tech_1", "armor_tech_1", "--format", "json"]
    code, plain = _run(ffd.main, argv)
    assert code == 0, plain
    code, out = _run(ffd.main, [*argv, "--enemy", "HUN", "--enemy-model", "ai-files", "--dlc", "none"])
    assert code == 0, out
    with_ai = json.loads(out)
    section = with_ai.pop("enemy_estimate")
    base = json.loads(plain)
    # M001 / M007: --enemy sets the combat opponents of the division, air and naval rankings (and --dlc, which needs
    # --enemy-model ai-files, also declares the own design stages' DLC set; M003), so the land, air and navy stages, the
    # production plan fielding them, the summary lines, the parameters and the unresolved list aggregated from the stages
    # legitimately differ. Earlier pins ("with_ai == plain", then no air/navy change) encoded the behaviour before those
    # tasks. Everything else stays byte-identical.
    changed = {k for k in set(with_ai) | set(base) if with_ai.get(k) != base.get(k)}
    assert changed <= {"land", "air", "navy", "production", "summary", "parameters", "unresolved"}, changed
    assert "land" in changed, "the enemy estimate must reach the division ranking"
    for rep in (base, with_ai):
        assert rep["unresolved"] == ffd.aggregate_unresolved(rep), "unresolved is only what the stages report"
    ranked = lambda rep: [r["design_ranking"]["value"] for s in ("air", "navy") for r in rep[s].values()
                          if "design_ranking" in r]
    assert ranked(with_ai) and ranked(base)
    # With an enemy given, an air/naval list is combat-ranked against that enemy or says it is not combat-ranked.
    assert all(v.endswith("against HUN") or v.endswith("UNRESOLVED-combat") for v in ranked(with_ai)), ranked(with_ai)
    assert not any("HUN" in v for v in ranked(base)), ranked(base)
    assert set(with_ai) == set(base)
    assert section["enemy"] == "HUN" and section["start_divisions"]["divisions"]["value"] > 0
