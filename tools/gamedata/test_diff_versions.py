"""V02c regressions: version diff and dependency impact (synthetic data only, static level)."""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import diff_versions as dv  # noqa: E402
import synthetic_change  # noqa: E402

OLD = {
    "common/defines/00_defines.lua": 'NDefines = {\nNAir = {\n-- note\n  A = 1, -- c\n  B = "x",\n},\n}\n',
    "common/units/infantry.txt": "sub_units = { infantry = { combat_width = 2 priority = 1 active = yes } }\n",
    "common/technologies/t.txt": "technologies = { old_tech = { x = 1 } kept = { y = 1 } }\n",
    "common/national_focus/f.txt": "focus_tree = { focus = { id = F1 cost = 10 completion_reward = { add_pp = 1 } } }\n",
    "common/combat_tactics.txt": "t1 = { is_attacker = yes }\n",
    "common/buildings/b.txt": "buildings = { arms_factory = { base_cost = 10 } }\n",
    "history/countries/ROM - Romania.txt": "capital = 46\n",
}


def make(path: Path, files: dict) -> str:
    with zipfile.ZipFile(path, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return str(path)


def run(tmp_path, changes: dict, mapping=None) -> dict:
    new = {**OLD, **changes}
    new = {k: v for k, v in new.items() if v is not None}
    return dv.build_report(make(tmp_path / "a.zip", OLD), make(tmp_path / "b.zip", new), mapping=mapping or {})


def area(report, name):
    return report["areas"][name]["diff"]


def test_identical_sets_report_nothing(tmp_path):
    r = run(tmp_path, {})
    assert r["changed_paths"] == [] and all(a["diff"] is None for a in r["areas"].values())
    assert r["areas"]["defines"]["evidence_from_old_version"] == "POSSIBLY_TRANSFERABLE"
    assert r["areas"]["map_and_logistics"]["evidence_from_old_version"] == "NOT_COMPARED"
    assert r["impact"]["affected"] == {}


def test_numeric_value_structural_ids_and_scripted_changes(tmp_path):
    r = run(tmp_path, {
        "common/defines/00_defines.lua": OLD["common/defines/00_defines.lua"].replace("A = 1", "A = 3"),
        "common/units/infantry.txt": "sub_units = { infantry = { combat_width = 2 priority = 1 active = no new_key = 4 } }\n",
        "common/technologies/t.txt": "technologies = { new_tech = { x = 1 } kept = { y = 1 } }\n",
        "common/national_focus/f.txt": OLD["common/national_focus/f.txt"].replace("add_pp = 1", "add_pp = 2"),
        "history/countries/ROM - Romania.txt": "capital = 47\n",
    })
    (num,) = area(r, "defines")["numeric"]
    assert (num["key"], num["old"], num["new"]) == ("NDefines.NAir.A", ["1"], ["3"])
    units = area(r, "equipment_and_battalions")
    assert [i["key"] for i in units["value"]] == ["sub_units.infantry.active"]
    assert [i["key"] for i in units["structural"]] == ["sub_units.infantry.new_key"]
    tech = area(r, "technologies")
    assert tech["ids_added"] == ["technologies.new_tech"] and tech["ids_removed"] == ["technologies.old_tech"]
    focus = area(r, "focuses_and_decisions")
    assert focus["numeric"] == [] and [i["key"] for i in focus["scripted"]] == [
        "focus_tree.focus[F1].completion_reward.add_pp"]
    assert area(r, "history")["numeric"][0]["id"] == "ROM - Romania"
    assert r["areas"]["defines"]["evidence_from_old_version"] == "VERSION_INCOMPATIBLE"
    assert r["areas"]["industry"]["evidence_from_old_version"] == "POSSIBLY_TRANSFERABLE"


def test_comment_only_moved_and_unparsed_are_never_confused(tmp_path):
    r = run(tmp_path, {"common/buildings/b.txt": "# new comment\n" + OLD["common/buildings/b.txt"]})
    assert area(r, "industry")["comment_or_whitespace_only"] == ["common/buildings/b.txt"]
    assert r["areas"]["industry"]["evidence_from_old_version"] == "POSSIBLY_TRANSFERABLE"
    moved = run(tmp_path, {"common/technologies/t.txt": None, "common/technologies/u.txt": OLD["common/technologies/t.txt"]})
    d = area(moved, "technologies")
    assert d["reordered_or_moved_only"] and d["ids_added"] == d["ids_removed"] == []
    assert moved["areas"]["technologies"]["evidence_from_old_version"] == "VERSION_INCOMPATIBLE"
    broken = run(tmp_path, {"common/combat_tactics.txt": "t1 = { is_attacker = yes \n"})
    assert area(broken, "tactics")["unparsed_files"] == ["common/combat_tactics.txt"]
    assert broken["areas"]["tactics"]["evidence_from_old_version"] == "VERSION_INCOMPATIBLE"


def test_no_values_and_bad_input(tmp_path, capsys):
    a = make(tmp_path / "a.zip", OLD)
    b = make(tmp_path / "b.zip", {**OLD, "common/buildings/b.txt": "buildings = { arms_factory = { base_cost = 11 } }"})
    assert dv.main([a, b, "--no-values", "--out", str(tmp_path / "r")]) == 0
    report = json.loads((tmp_path / "r.json").read_text())
    (num,) = area(report, "industry")["numeric"]
    assert "old" not in num and "new" not in num
    assert "11" not in (tmp_path / "r.md").read_text().split("## Affected")[0].split("## industry")[1]
    assert dv.main([a, "9.9.9"]) == 2
    assert "not registered" in capsys.readouterr().err


def test_impact_map_follows_reads_and_imports():
    mapping = dv.impact_map()
    assert mapping["tools/approx/land_lab.py"]["category"] == "laboratories"
    hit = dv.impact(["common/units/infantry.txt"], mapping)
    assert "tools/approx/land_lab.py" in [a["name"] for a in hit["affected"]["laboratories"]]
    assert hit["tests_to_repeat"] and "validation_experiments" in hit["affected"]
    # a focus-only change must not sweep in the certified land/air/naval bridge
    focus = dv.impact(["common/national_focus/germany.txt"], mapping)
    assert "certified_kernels_and_bridges" not in focus["affected"]
    assert dv.impact([], mapping)["affected"] == {}


def test_synthetic_copy_of_pinned_data(tmp_path):
    out = tmp_path / "synthetic.zip"
    synthetic_change.write(out)
    r = dv.build_report("1.19.2", str(out))
    assert len(r["changed_paths"]) == 4
    assert [i["key"] for i in area(r, "defines")["numeric"]] == ["NDefines.NProduction.BASE_FACTORY_SPEED"]
    assert [i["key"] for i in area(r, "equipment_and_battalions")["numeric"]] == ["sub_units.infantry.combat_width"]
    assert area(r, "tactics")["ids_added"] == ["synthetic_tactic"]
    assert area(r, "industry")["comment_or_whitespace_only"] == ["common/buildings/00_buildings.txt"]


def test_synthetic_archive_refused_inside_repository():
    with pytest.raises(ValueError):
        synthetic_change.write(dv.ROOT / "synthetic.zip")
