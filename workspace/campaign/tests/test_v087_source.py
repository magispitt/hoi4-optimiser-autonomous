from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator.binary_save_import import (
    IronmanSaveImportReceipt,
    RakalyHoi4BinaryDecoder,
)
from hoi4_campaign_orchestrator.factory_capacity_reconciliation import (
    extract_factory_state_records,
)
from hoi4_campaign_orchestrator.observed_save_differential import (
    compare_mapped_save_roots,
    read_campaign_identity,
    validate_same_campaign,
)
from hoi4_campaign_orchestrator.observed_executable_validation import (
    ExactObservedTickAlignedSliceEngine,
    compare_terminal_to_observation,
)
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState
from hoi4_campaign_orchestrator.save_rooted_playalong import (
    ExactSaveRootedSliceEngine,
    SaveRootedSliceState,
    build_save_rooted_playalong_owner,
)


ROOT = Path(__file__).resolve().parents[1]
PLUS25_SHA = "bdb75ab917ffef47139ce908a6fbb38b04afd28b58f9aae9aadf4e84a85a27d0"
PLUS1_SHA = "f3638b52ea731701e4f2175ff4410d80ada2e20133eaf80a713ca5d1f256b730"


def _need(*keys):
    values = [os.environ.get(key) for key in keys]
    if not all(values):
        pytest.skip("set " + ", ".join(keys) + " for the v0.87 source gate")
    paths = [Path(value) for value in values]
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        pytest.skip("v0.87 source fixture is unavailable: " + ", ".join(missing))
    return paths


def test_plus25_raw_reimports_to_the_frozen_receipt():
    save, decoder = _need("HOI4_V087_PLUS25_SAVE", "HOI4_V085_RAKALY_EXE")
    receipt = RakalyHoi4BinaryDecoder(decoder).import_save(
        save, expected_sha256=PLUS25_SHA, expected_country="ENG"
    )
    frozen = json.loads(
        (ROOT / "reference/V087_PLUS25_SAVE_ROOT_ACCEPTANCE_1.19.2.json")
        .read_text(encoding="utf-8")
    )
    assert receipt.to_dict() == frozen["receipt"]
    assert (receipt.save_date, receipt.save_hour) == ("1940-03-08", 15)
    assert receipt.build["raw"] == "Operation Postern v1.19.2.0.a729 (d245)"


def test_available_pair_rebuilds_the_complete_frozen_differential():
    baseline_melt, plus25_melt = _need(
        "HOI4_V087_BASELINE_MELT", "HOI4_V087_PLUS25_MELT"
    )
    v085 = json.loads(
        (ROOT / "reference/V085_IRONMAN_SAVE_ACCEPTANCE_1.19.2.json").read_text(
            encoding="utf-8"
        )
    )
    plus25 = json.loads(
        (ROOT / "reference/V087_PLUS25_SAVE_ROOT_ACCEPTANCE_1.19.2.json")
        .read_text(encoding="utf-8")
    )
    parent_receipt = IronmanSaveImportReceipt.from_mapping(v085["receipt"])
    child_receipt = IronmanSaveImportReceipt.from_mapping(plus25["receipt"])
    parent_owner = build_save_rooted_playalong_owner(parent_receipt, baseline_melt)
    child_owner = build_save_rooted_playalong_owner(child_receipt, plus25_melt)
    diff = compare_mapped_save_roots(
        parent_owner.save_root_owner,
        child_owner.save_root_owner,
        parent_campaign=read_campaign_identity(baseline_melt),
        child_campaign=read_campaign_identity(plus25_melt),
        declared_no_player_actions=True,
        procedure="same-campaign baseline to +25 game hours; user reports no player action",
    )
    frozen = json.loads(
        (ROOT / "reference/V087_BASELINE_TO_PLUS25_MAPPED_DIFFERENTIAL_1.19.2.json")
        .read_text(encoding="utf-8")
    )
    assert diff.to_dict() == frozen


def test_factory_sources_and_screenshot_bindings_remain_exact():
    game_source, baseline_melt, plus25_melt, baseline_image, plus25_image = _need(
        "HOI4_EXTRACTED_SOURCE",
        "HOI4_V087_BASELINE_MELT",
        "HOI4_V087_PLUS25_MELT",
        "HOI4_V087_BASELINE_SCREENSHOT",
        "HOI4_V087_PLUS25_SCREENSHOT",
    )
    expected_files = {
        "common/modifiers/00_static_modifiers.txt": "e38cf5c867170a175a9e56bd6ecd25f91c7e9e7682b1f31f330811bdf9ed292a",
        "common/autonomous_states/integrated_puppet.txt": "09e39f59eb50059c481d9c320a1f606d08f6ecb75547ddfa812ef77120367247",
        "common/autonomous_states/puppet.txt": "79d3b1c2986a1c6b8d8a1a9bc65f7b46b121412c1ece0da82e5f2955d5f0eb81",
        "common/autonomous_states/colony.txt": "a897a00d9d02f3d1ce106ea95ef785da3d8b852b16ef496bf444735517ffae45",
        "common/autonomous_states/dominion.txt": "cd685683080e89c3716c744ca6f996a74e69c80bf226924b8ad2d08b9e7b6b93",
        "common/ideas/malaysia.txt": "025fc90b273b8e77b05c674a2857ce2bf90deae6123725de62733842463eb64a",
    }
    for relative, expected in expected_files.items():
        actual = sha256((game_source / relative).read_bytes()).hexdigest()
        assert actual == expected
    assert sha256(baseline_image.read_bytes()).hexdigest() == "3d1738ce2213eafc6260ef5bbd5a202b732032cc16a82778f59705597839b031"
    assert sha256(plus25_image.read_bytes()).hexdigest() == "30c3c7a6bb65f9a323dd86012ead5da157f65926772a374d0e1606a04d9bbdb1"
    tags = {"ENG", "AST", "BRM", "CAN", "JOR", "KUW", "MAL", "NZL", "OMA", "PAL", "RAJ", "SAF"}
    for melt in (baseline_melt, plus25_melt):
        rows = extract_factory_state_records(
            melt, country_tags=tags, controlling_country="ENG"
        )
        owned = [row for row in rows if row.owner == "ENG"]
        assert sum(row.military_healthy for row in owned) == 38
        assert sum(row.military_level - row.military_healthy for row in owned) == 0
        assert sum(
            row.military_healthy
            for row in rows
            if row.controller == "ENG" and row.owner != "ENG"
        ) == 0


def test_v086_one_hour_prediction_matches_real_plus1_dependency_surface():
    plus1_save, plus1_melt, decoder = _need(
        "HOI4_V087_PLUS1_SAVE", "HOI4_V087_PLUS1_MELT", "HOI4_V085_RAKALY_EXE"
    )
    assert sha256(plus1_save.read_bytes()).hexdigest() == PLUS1_SHA
    receipt = RakalyHoi4BinaryDecoder(decoder).import_save(
        plus1_save, expected_sha256=PLUS1_SHA, expected_country="ENG"
    )
    assert (receipt.save_date, receipt.save_hour) == ("1940-03-07", 15)
    child_owner = build_save_rooted_playalong_owner(receipt, plus1_melt)
    child_root = child_owner.save_root_owner

    acceptance = json.loads(
        (ROOT / "reference/V087_THREE_POINT_EXECUTABLE_ACCEPTANCE_1.19.2.json")
        .read_text(encoding="utf-8")
    )
    assert receipt.to_dict() == acceptance["fixtures"]["plus1"]["receipt"]
    assert child_owner.to_dict() == acceptance["fixtures"]["plus1"]["root_owner"]

    baseline = json.loads(
        (ROOT / "reference/V086_REAL_SAVE_ROOTED_PLAYALONG_ACCEPTANCE_1.19.2.json")
        .read_text(encoding="utf-8")
    )
    parent_owner = PlayalongOwnerState.from_mapping(baseline["root_owner"])
    old_search = ExactSaveRootedSliceEngine().search(
        parent_owner, expected_owner_fingerprint=parent_owner.fingerprint
    )
    old_mismatches = compare_terminal_to_observation(
        old_search["pareto_survivors"][0]["terminal"], child_root
    )
    assert old_mismatches == acceptance["v086_prediction_diagnostic"]["mismatches"]
    assert sum(len(rows) for rows in old_mismatches.values()) == 25

    corrected = ExactObservedTickAlignedSliceEngine().search(
        parent_owner, expected_owner_fingerprint=parent_owner.fingerprint
    )
    assert corrected == acceptance["corrected_one_hour_acceptance"]["search"]
    assert compare_terminal_to_observation(
        corrected["pareto_survivors"][0]["terminal"], child_root
    ) == {}


def test_three_real_melts_rebuild_the_two_controlled_interval_differentials():
    baseline_melt, plus1_melt, plus25_melt = _need(
        "HOI4_V087_BASELINE_MELT", "HOI4_V087_PLUS1_MELT", "HOI4_V087_PLUS25_MELT"
    )
    acceptance = json.loads(
        (ROOT / "reference/V087_THREE_POINT_EXECUTABLE_ACCEPTANCE_1.19.2.json")
        .read_text(encoding="utf-8")
    )
    v085 = json.loads(
        (ROOT / "reference/V085_IRONMAN_SAVE_ACCEPTANCE_1.19.2.json").read_text(encoding="utf-8")
    )
    baseline_receipt = IronmanSaveImportReceipt.from_mapping(v085["receipt"])
    plus1_receipt = IronmanSaveImportReceipt.from_mapping(acceptance["fixtures"]["plus1"]["receipt"])
    plus25_receipt = IronmanSaveImportReceipt.from_mapping(
        json.loads(
            (ROOT / "reference/V087_PLUS25_SAVE_ROOT_ACCEPTANCE_1.19.2.json").read_text(encoding="utf-8")
        )["receipt"]
    )
    owners = [
        build_save_rooted_playalong_owner(baseline_receipt, baseline_melt),
        build_save_rooted_playalong_owner(plus1_receipt, plus1_melt),
        build_save_rooted_playalong_owner(plus25_receipt, plus25_melt),
    ]
    identities = [read_campaign_identity(path) for path in (baseline_melt, plus1_melt, plus25_melt)]
    assert validate_same_campaign(identities[0], identities[1])["elapsed_hours"] == 1
    assert validate_same_campaign(identities[1], identities[2])["elapsed_hours"] == 24
    for name, parent_index, child_index in (
        ("baseline_to_plus1", 0, 1),
        ("plus1_to_plus25", 1, 2),
    ):
        diff = compare_mapped_save_roots(
            owners[parent_index].save_root_owner,
            owners[child_index].save_root_owner,
            parent_campaign=identities[parent_index],
            child_campaign=identities[child_index],
            declared_no_player_actions=True,
            procedure=(
                "same-campaign baseline to +1 game hour; user reports no player action"
                if name == "baseline_to_plus1"
                else "same-campaign +1 to +25 game hours; user reports no player action"
            ),
        )
        frozen = json.loads(
            (ROOT / "reference" / acceptance["interval_differentials"][name]["filename"])
            .read_text(encoding="utf-8")
        )
        assert diff.to_dict() == frozen
