"""Regressions for the worked examples (X046, PLANNING_APPROXIMATION).

The full byte-equality regeneration runs once in CI (`python -m tools.approx.examples --check`, about two minutes);
these tests cover the committed files' structure and the checker's behaviour without regenerating. Nothing here is
a golden or exactness evidence."""
import re
import shutil
from pathlib import Path

import pytest

from tools.approx import examples as ex
from tools.approx import force_for_date as ffd

COMMITTED = ex.OUT_DIR
STAGE_LINE = re.compile(r"^- (\w+): (\w+) -> (.+)$", re.M)


def test_three_materially_different_tags():
    tags = [e["args"][e["args"].index("--tag") + 1] for e in ex.EXAMPLES]
    assert len(set(tags)) == 3
    assert any("--goal" in e["args"] and "branch:" in e["args"][e["args"].index("--goal") + 1] for e in ex.EXAMPLES)
    assert any("--checklist" in e["args"] for e in ex.EXAMPLES)


def test_module_has_no_tag_specific_logic():
    src = Path(ex.__file__).read_text(encoding="utf-8")
    code = src.split("EXAMPLES = [", 1)[0] + src.split("def command_line", 1)[1]
    for tag in ("ENG", "ROM", "SOV"):
        assert tag not in code, f"tag {tag} appears outside the EXAMPLES data"


def test_committed_files_exist_and_index_lists_every_example():
    assert (COMMITTED / ex.INDEX).is_file()
    index = (COMMITTED / ex.INDEX).read_text(encoding="utf-8")
    assert index == ex.index_text()
    assert "not exactness evidence" in index
    for e in ex.EXAMPLES:
        assert (COMMITTED / f"{e['name']}.md").is_file()
        assert f"`{e['name']}.md`" in index and ex.command_line(e) in index
    assert {p.name for p in COMMITTED.iterdir()} == {f"{e['name']}.md" for e in ex.EXAMPLES} | {ex.INDEX}


@pytest.mark.parametrize("e", ex.EXAMPLES, ids=lambda e: e["name"])
def test_each_example_shows_every_stage_with_readme_trust_status(e):
    text = (COMMITTED / f"{e['name']}.md").read_text(encoding="utf-8")
    assert "PLANNING_APPROXIMATION" in text and "not exactness evidence" in text
    found = {m.group(1): (m.group(2), m.group(3)) for m in STAGE_LINE.finditer(text)}
    expected = list(ffd.STAGES)
    if "--checklist" not in e["args"]:
        expected = [s for s in expected if s not in ("focus", "design_availability")] if "--goal" not in e["args"] \
            else [s for s in expected if s != "design_availability"]
    for s in expected:
        assert s in found, f"{e['name']}: stage {s} missing"
        tool, key = ffd.STAGE_TOOLS[s]
        assert found[s][0] == tool
        assert found[s][1] == ffd.trust_status().get(key, "EXPERIMENTAL (no README row)")
    assert "## Unresolved (aggregated)" in text


def test_checklist_example_has_dated_checklist_section():
    text = (COMMITTED / "rom_minor_communist_branch.md").read_text(encoding="utf-8")
    assert "Dated checklist" in text


def test_check_passes_on_committed_files_and_detects_tampering(tmp_path):
    files = {p.name: p.read_text(encoding="utf-8") for p in COMMITTED.iterdir()}
    assert ex.check(COMMITTED, files) == []
    d = tmp_path / "out"
    shutil.copytree(COMMITTED, d)
    assert ex.check(d, files) == []
    (d / "eng_major_democracy.md").write_text(files["eng_major_democracy.md"] + "x\n", encoding="utf-8")
    assert any(p.startswith("differs: eng_major_democracy.md") for p in ex.check(d, files))
    (d / "sov_major_non_democracy.md").unlink()
    assert any(p == "missing: sov_major_non_democracy.md" for p in ex.check(d, files))
    (d / "stray.md").write_text("x", encoding="utf-8")
    assert any(p == "unexpected file: stray.md" for p in ex.check(d, files))


def test_cli_list_and_missing_dir_fail_closed(tmp_path, capsys):
    assert ex.main(["--list"]) == 0
    out = capsys.readouterr().out
    assert all(e["name"] in out for e in ex.EXAMPLES)
    files = {p.name: p.read_text(encoding="utf-8") for p in COMMITTED.iterdir()}
    problems = ex.check(tmp_path / "none", files)
    assert sorted(problems) == sorted(f"missing: {n}" for n in files)


@pytest.mark.parametrize("e", ex.EXAMPLES, ids=lambda e: e["name"])
def test_goal_examples_list_focus_rewards(e):
    text = (COMMITTED / f"{e['name']}.md").read_text(encoding="utf-8")
    has_goal = "--goal" in e["args"] and "--no-focus-rewards" not in e["args"]
    assert ("## Focus rewards (PLANNING_APPROXIMATION)" in text) == has_goal
