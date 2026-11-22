from hashlib import sha256
import json
import os
from pathlib import Path
import pytest

from hoi4_campaign_orchestrator.binary_save_import import (
    RAKALY_0_8_19_LINUX_MUSL_PROVENANCE,
    detect_hoi4_save_type,
    parse_melted_hoi4_save,
    RakalyHoi4BinaryDecoder,
)
from hoi4_campaign_orchestrator.save_state_foundation import Hoi4SerializedClock, FoundationImportReceipt
from hoi4_campaign_orchestrator.save_state_v088 import build_foundation_import_receipt

FIXTURES = (
    (
        "HOI4_V088_H23_SAVE", "HOI4_V088_H23_MELT",
        "b2ca4f74fb9a95cb730eece1e7baa853a02cb97c54dda676e92337cc87f266b9",
        "1940.3.8.23", "1940-03-08T22:00:00", 71495646,
        "a783c3bfa9abd68037b67c70f4850c221290d588b254f9649a81d3d4ff3e8c88",
    ),
    (
        "HOI4_V088_H24_SAVE", "HOI4_V088_H24_MELT",
        "9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3",
        "1940.3.8.24", "1940-03-08T23:00:00", 71105580,
        "e28f46d6c834c07d8ab664c72b70dfc7d522d7627097d89e518ca0c9f6eb4b7b",
    ),
    (
        "HOI4_V088_H1_SAVE", "HOI4_V088_H1_MELT",
        "b71fee2d79087c6b361c8911ada4ae52870464aa54498c7d119a5927b5febbe4",
        "1940.3.9.1", "1940-03-09T00:00:00", 71291491,
        "d35122b560525f63206ff2cb0655e4bb701db28438d2969454fad2afa395cabf",
    ),
    (
        "HOI4_V088_H2_SAVE", "HOI4_V088_H2_MELT",
        "48dd1b116d3d09a161c1a7d1e06ff917e3dd715724aca2d26107eb85c4d24d36",
        "1940.3.9.2", "1940-03-09T01:00:00", 71021025,
        "4409cf0455f9fad509b9d05977e95f19089e3eddc3c8571951febdd5c2e083db",
    ),
)


def _need(key):
    value = os.environ.get(key)
    if not value:
        pytest.skip(f"set {key} for the v0.88 source gate")
    path = Path(value)
    if not path.exists():
        pytest.skip(f"v0.88 source fixture unavailable: {path}")
    return path


def test_linux_musl_decoder_archive_and_executable_are_exactly_pinned():
    archive = _need("HOI4_V088_RAKALY_LINUX_MUSL_ARCHIVE")
    executable = _need("HOI4_V088_RAKALY_LINUX_MUSL_EXE")
    provenance = RAKALY_0_8_19_LINUX_MUSL_PROVENANCE
    assert archive.name == provenance["archive_name"]
    assert archive.stat().st_size == provenance["archive_bytes"]
    assert sha256(archive.read_bytes()).hexdigest() == provenance["archive_sha256"]
    assert executable.stat().st_size == provenance["executable_bytes"]
    assert sha256(executable.read_bytes()).hexdigest() == provenance["executable_sha256"]
    RakalyHoi4BinaryDecoder(executable, provenance=provenance)._verify()


def test_real_midnight_raw_saves_and_fresh_melts_are_sha_bound():
    for save_key, melt_key, expected, _, _, melt_bytes, melt_sha in FIXTURES:
        source = _need(save_key)
        melt = _need(melt_key)
        assert sha256(source.read_bytes()).hexdigest() == expected
        info = detect_hoi4_save_type(source)
        assert info["save_type"] == "HOI4BIN5_BINARY"
        assert info["magic_ascii"] == "HOI4bin5"
        assert melt.stat().st_size == melt_bytes
        assert sha256(melt.read_bytes()).hexdigest() == melt_sha


@pytest.mark.parametrize("fixture", FIXTURES)
def test_real_midnight_schema2_import_and_roundtrip_from_linux_musl_melt(fixture):
    save_key, melt_key, expected_sha, raw_label, normalized, melt_bytes, melt_sha = fixture
    source = _need(save_key)
    melt = _need(melt_key)
    receipt = parse_melted_hoi4_save(
        melt,
        raw_save_sha256=expected_sha,
        raw_save_bytes=source.stat().st_size,
        external_filename=source.name,
        decoder_provenance=RAKALY_0_8_19_LINUX_MUSL_PROVENANCE,
        decoder_exit_code=1,
        expected_country="ENG",
    )
    assert receipt.decoder_provenance == RAKALY_0_8_19_LINUX_MUSL_PROVENANCE
    assert receipt.melted_bytes == melt_bytes
    assert receipt.melted_sha256 == melt_sha
    foundation = build_foundation_import_receipt(receipt, melt)
    assert foundation.schema_version == 2
    assert foundation.clock.raw_label == raw_label
    assert foundation.clock.normalized_timestamp == normalized
    assert "T24:" not in foundation.clock.normalized_timestamp
    assert FoundationImportReceipt.from_mapping(foundation.to_dict()).to_dict() == foundation.to_dict()


def test_real_midnight_series_serial_chronology():
    clocks = [Hoi4SerializedClock.from_raw_label(row[3]) for row in FIXTURES]
    assert [x.raw_label for x in clocks] == [x[3] for x in FIXTURES]
    assert [x.normalized_timestamp for x in clocks] == [x[4] for x in FIXTURES]
    assert [x.serial_hour for x in clocks] == [16998550, 16998551, 16998552, 16998553]
    assert [b.serial_hour - a.serial_hour for a, b in zip(clocks, clocks[1:])] == [1, 1, 1]


@pytest.mark.parametrize("raw_label", ["1940.3.8.0", "1940.3.8.25"])
def test_v088_clock_rejects_invalid_serialized_hours(raw_label):
    with pytest.raises(ValueError, match="hour"):
        Hoi4SerializedClock.from_raw_label(raw_label)
