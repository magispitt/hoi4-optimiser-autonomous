"""Safety regressions for diagnostic source-universe recovery verification."""
import hashlib
from pathlib import Path
import pytest
from verify_source_universe_recovery import inspect_payload


def entry(path, content):
    return {"path": path, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}


def test_exact_regular_payload(tmp_path):
    (tmp_path / "catalogs").mkdir()
    (tmp_path / "catalogs" / "one.json").write_bytes(b"trusted")
    result = inspect_payload(tmp_path, {"files": [entry("catalogs/one.json", b"trusted")]})
    assert result["classification"] == "BYTE_VERIFIED_DIAGNOSTIC_PAYLOAD"
    assert result["counts"]["VERIFIED"] == 1
    assert not result["factory_efficiency_execution_authorized"]


def test_symlinked_parent_never_counts_as_verified(tmp_path):
    external = tmp_path / "external"
    external.mkdir()
    (external / "one.json").write_bytes(b"trusted")
    root = tmp_path / "payload"
    root.mkdir()
    (root / "catalogs").symlink_to(external, target_is_directory=True)
    result = inspect_payload(root, {"files": [entry("catalogs/one.json", b"trusted")]})
    assert result["counts"]["UNSAFE_SYMLINK"] == 1
    assert result["classification"] == "INCOMPLETE_SOURCE_UNIVERSE_PAYLOAD"


def test_duplicate_manifest_path_rejected(tmp_path):
    (tmp_path / "one").write_bytes(b"x")
    with pytest.raises(ValueError, match="duplicate"):
        inspect_payload(tmp_path, {"files": [entry("one", b"x"), entry("one", b"x")]})


@pytest.mark.parametrize("path", ["../escape", "/absolute/file", "sub/../../escape"])
def test_manifest_traversal_rejected(tmp_path, path):
    with pytest.raises(ValueError, match="unsafe"):
        inspect_payload(tmp_path, {"files": [entry(path, b"x")]})
