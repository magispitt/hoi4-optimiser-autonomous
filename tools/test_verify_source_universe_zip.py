"""Regressions for the A014 recovery gate: altered, incomplete or missing payloads fail closed."""
import hashlib
import json
import zipfile

import pytest

import verify_source_universe_zip as gate

MANIFEST = json.loads(gate.VERIFIER.with_name("SOURCE_UNIVERSE_FILES_CHANGED_AND_SHA256.json").read_text())


def test_committed_zip_passes():
    report = json.loads(gate.gate())
    assert report["classification"] == "BYTE_VERIFIED_DIAGNOSTIC_PAYLOAD"
    assert report["counts"]["VERIFIED"] == report["manifest_entries"] == len(MANIFEST["files"])
    assert report["factory_efficiency_execution_authorized"] is False


@pytest.mark.parametrize("offset", [0, 100_000, -1])
def test_one_byte_altered_copy_fails_closed(tmp_path, offset):
    data = bytearray(gate.ZIP.read_bytes())
    data[offset] ^= 0x01
    copy = tmp_path / "altered.zip"
    copy.write_bytes(bytes(data))
    with pytest.raises(gate.GateError, match="sha256 mismatch"):
        gate.gate(copy)
    assert gate.main([str(copy)]) == 2


def _rewrite(tmp_path, change):
    """Re-zip the committed members after ``change(name, bytes)``; None drops the member."""
    out = tmp_path / "rewritten.zip"
    with zipfile.ZipFile(gate.ZIP) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for name in src.namelist():
            data = change(name, src.read(name))
            if data is not None:
                dst.writestr(name, data)
    return out


@pytest.mark.parametrize("change, status", [
    (lambda d: bytes([d[0] ^ 0x01]) + d[1:], "HASH_OR_SIZE_MISMATCH"),
    (lambda d: None, "MISSING"),
])
def test_altered_or_missing_member_fails_the_unmodified_verifier(tmp_path, change, status):
    target = MANIFEST["files"][0]["path"]
    copy = _rewrite(tmp_path, lambda name, data: change(data) if name == target else data)
    result = gate.verify_members(copy)
    assert result.returncode == 2
    assert json.loads(result.stdout)["counts"][status] == 1
    # even with the ZIP-level hash accepted, the member check alone fails the gate
    with pytest.raises(gate.GateError, match="member verification failed"):
        gate.gate(copy, hashlib.sha256(copy.read_bytes()).hexdigest())


def test_missing_zip_fails_never_skips(tmp_path):
    assert gate.main([str(tmp_path / "absent.zip")]) == 2


def test_unsafe_member_rejected(tmp_path):
    bad = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("../escape", b"x")
    with pytest.raises(gate.GateError, match="unsafe"):
        gate.gate(bad, hashlib.sha256(bad.read_bytes()).hexdigest())
