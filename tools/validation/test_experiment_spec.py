"""V01a regressions: experiment specification v1, catalogue integrity and feasibility-document cross-references.

Static checks only. None of these tests launches HOI4 or says anything about in-game behaviour."""
import copy
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import experiment_spec as xs  # noqa: E402

CAT = json.loads((xs.HERE / "catalogue.json").read_text(encoding="utf-8"))
EXAMPLE = json.loads((xs.HERE / "examples" / "IND-001.example.json").read_text(encoding="utf-8"))
FEAS = (ROOT / "docs" / "validation" / "FEASIBILITY.md").read_text(encoding="utf-8")
DIRECTIVE_IDS = (
    [f"LAND-{i:03d}" for i in range(1, 11)] + [f"AIR-{i:03d}" for i in range(1, 9)] + [f"CAS-{i:03d}" for i in range(1, 7)]
    + [f"NAVAL-{i:03d}" for i in range(1, 10)] + [f"IND-{i:03d}" for i in range(1, 9)] + [f"RES-{i:03d}" for i in range(1, 5)])


def test_example_validates_including_lab_scenario():
    xs.validate_experiment(EXAMPLE)


def test_example_does_not_claim_a_registered_prediction_or_validation():
    assert EXAMPLE["prediction"]["status"] == "NOT_REGISTERED"
    assert EXAMPLE["dataset_role"] == "UNASSIGNED"
    assert all(o["tolerance"] is None for o in EXAMPLE["measured_outcomes"])


@pytest.mark.parametrize("mutate,fragment", [
    (lambda e: e.pop("lab_scenario"), "lab_scenario"),
    (lambda e: e.update(surprise=1), "unsupported key"),
    (lambda e: e["game"].pop("version"), "version"),
    (lambda e: e["game"].update(version_basis="GUESS"), "not in"),
    (lambda e: e["lab_scenario"]["scenario"].update(unknown_key=1), "does not satisfy industry_lab"),
    (lambda e: e["prediction"].update(status="REGISTERED"), "REGISTERED"),
    (lambda e: e["owner_effort"].update(provenance="MEASURED"), "must equal"),
    (lambda e: e.update(id="IND-002"), "lettered variant"),
    (lambda e: e["observation"].update(methods=["O99"]), "does not match"),
    (lambda e: e["setup"].update(mechanisms=["X1"]), "does not match"),
    (lambda e: e["lab_scenario"].update(lab="NONE_YET"), "gap"),
])
def test_invalid_specs_fail_closed(mutate, fragment):
    exp = copy.deepcopy(EXAMPLE)
    mutate(exp)
    with pytest.raises(xs.SpecError, match=fragment):
        xs.validate_experiment(exp)


def test_registered_prediction_needs_hash_and_commit():
    exp = copy.deepcopy(EXAMPLE)
    exp["prediction"].update(status="REGISTERED", sha256="0" * 64, registered_commit="a" * 40)
    xs.validate_experiment(exp)


def test_version_guard_refuses_mixed_versions():
    other = copy.deepcopy(EXAMPLE)
    other["game"]["version"] = "1.20.0"
    assert xs.require_same_game_version(EXAMPLE, copy.deepcopy(EXAMPLE)) == "1.19.2"
    with pytest.raises(xs.SpecError, match="VERSION_INCOMPATIBLE"):
        xs.require_same_game_version(EXAMPLE, other)
    with pytest.raises(xs.SpecError, match="no game version"):
        xs.require_same_game_version(EXAMPLE, {"name": "x"})


def test_schema_file_is_the_one_the_validator_loads_and_is_closed():
    schema = xs.load_schema()
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) <= set(schema["properties"])
    for key in ("independent_variables", "controlled_variables", "measured_outcomes", "repetitions", "known_limitations",
                "owner_effort", "lab_scenario", "technologies", "designs", "compositions", "countries", "game", "start_date"):
        assert key in schema["required"], key


def test_catalogue_has_exactly_the_directive_families():
    ids = [e["id"] for e in CAT["entries"]]
    assert sorted(ids) == sorted(DIRECTIVE_IDS)
    assert len(set(ids)) == len(ids)


def test_every_entry_has_mapping_verdict_effort_and_rank():
    verdicts = set(CAT["feasibility_verdicts"])
    backlog = {e["id"] for e in json.loads((ROOT / "CAPTURE_BACKLOG.json").read_text(encoding="utf-8"))["entries"]}
    projects = {p["id"] for p in json.loads((ROOT / "PRODUCT_ROADMAP.json").read_text(encoding="utf-8"))["projects"]}
    for e in CAT["entries"]:
        assert e["projects"] and set(e["projects"]) <= projects, e["id"]
        assert set(e["capture_backlog"]) <= backlog, e["id"]
        assert set(e["priority_questions"]) <= {1, 2, 3, 4, 5, 6}, e["id"]
        assert e["feasibility"]["verdict"] in verdicts, e["id"]
        assert e["feasibility"]["setup_mechanisms"] and e["feasibility"]["observation_mechanisms"], e["id"]
        assert e["owner_minutes_estimate"] > 0 and e["estimate_provenance"] == "ESTIMATE", e["id"]
        assert 1 <= e["information_gain_1_to_5"] <= 5, e["id"]
        assert e["gain_per_owner_minute"] == round(e["information_gain_1_to_5"] / e["owner_minutes_estimate"], 4), e["id"]
        assert e["family"] == e["id"].split("-")[0]
        assert e["lab"] in {*xs.LABS, "NONE_YET"}, e["id"]


def test_ranks_follow_information_gain_per_owner_minute():
    ents = sorted(CAT["entries"], key=lambda e: e["rank"])
    assert [e["rank"] for e in ents] == list(range(1, len(ents) + 1))
    gains = [e["gain_per_owner_minute"] for e in ents]
    assert gains == sorted(gains, reverse=True)


def test_all_six_priority_questions_are_covered():
    covered = {q for e in CAT["entries"] for q in e["priority_questions"]}
    assert covered == {1, 2, 3, 4, 5, 6}


def test_no_entry_claims_a_level_beyond_static_study():
    assert "level 1 (static) only" in CAT["levels_note"]
    for e in CAT["entries"]:
        assert "not executed in game" in e["feasibility"]["basis"], e["id"]


def test_mechanism_ids_exist_in_the_feasibility_document():
    documented = set(re.findall(r"\|\s*([SO][0-9]{2})\s*\|", FEAS))
    used = {m for e in CAT["entries"] for m in e["feasibility"]["setup_mechanisms"] + e["feasibility"]["observation_mechanisms"]}
    assert used <= documented, sorted(used - documented)


def test_example_mechanisms_exist_in_the_feasibility_document():
    documented = set(re.findall(r"\|\s*([SO][0-9]{2})\s*\|", FEAS))
    used = set(EXAMPLE["setup"]["mechanisms"]) | set(EXAMPLE["observation"]["methods"])
    for o in EXAMPLE["measured_outcomes"]:
        used |= set(o["observation_methods"])
    assert used <= documented


def test_feasibility_document_keeps_the_five_levels_and_verdict_vocabulary():
    for text in ("Static validation", "Installation", "In-game execution", "Evidence collection", "Model validation",
                 "VERIFIED_IN_FILES", "NEEDS_IN_GAME_CHECK", "NOT_SCRIPTABLE"):
        assert text in FEAS
    assert not re.search(r"\|\s*[SO][0-9]{2}\s*\|[^\n]*\bexecuted in game\b", FEAS)


def test_verified_in_files_citations_point_at_real_pinned_lines():
    """Every `path:line` citation marked as an archive path must exist in the pinned zip and the line must be non-empty."""
    import zipfile
    zpath = ROOT / "baseline" / "v089" / "project" / "HOI4 basic information.zip"
    if not zpath.exists():
        pytest.skip("pinned archive absent")
    with zipfile.ZipFile(zpath) as z:
        names = set(z.namelist())
        cites = set(re.findall(r"`((?:common|history)/[^`:]+\.(?:txt|md)):([0-9]+)(?:-[0-9]+)?`", FEAS))
        assert len(cites) >= 25
        for path, line in sorted(cites):
            assert path in names, path
            lines = z.read(path).decode("utf-8-sig", "replace").splitlines()
            assert 1 <= int(line) <= len(lines), (path, line)
            assert lines[int(line) - 1].strip(), (path, line)
