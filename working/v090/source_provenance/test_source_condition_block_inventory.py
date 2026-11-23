import hashlib
import zipfile

import pytest

from source_condition_block_inventory import inventory


def make_archive(tmp_path, files):
    path = tmp_path / "source.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for name, body in files.items():
            archive.writestr(name, body)
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def test_pinned_archive_condition_inventory_is_fail_closed(tmp_path):
    path, digest = make_archive(tmp_path, {
        "common/ideas/sample.txt": "trigger = { a = yes OR = { b = no c = yes } }\nlimit = { unsupported = 2 }",
        "common/ideas/quoted.txt": 'trigger = { a = yes }\nname = "quoted"',
        "ignored.png": "trigger = { a = yes }",
    })
    result = inventory(path, digest)
    assert result["files_scanned"] == 2
    assert result["condition_blocks"] == 3
    assert result["status_counts"] == {"STRUCTURALLY_COMPILED": 1, "UNSUPPORTED": 2}
    assert all(row["applicability"] == "UNRESOLVED" for row in result["rows"])
    assert result["source_applicability_proven"] is False
    assert result["factory_efficiency_execution_authorized"] is False


def test_digest_and_unsafe_members_rejected(tmp_path):
    path, digest = make_archive(tmp_path, {"../escape.txt": "trigger = { a = yes }"})
    with pytest.raises(ValueError, match="digest"):
        inventory(path, "0" * 64)
    with pytest.raises(ValueError, match="unsafe"):
        inventory(path, digest)


def test_unbalanced_source_never_compiles(tmp_path):
    path, digest = make_archive(tmp_path, {"common/a.txt": "trigger = { a = yes"})
    result = inventory(path, digest)
    assert result["status_counts"] == {"UNSUPPORTED": 1}

def test_multiline_wrapper_tracks_opening_brace_line(tmp_path):
    path, digest = make_archive(tmp_path, {
        "common/ideas/multiline.txt": "trigger =\\n{ a = yes }\\n"
    })
    rows = inventory(path, digest)["rows"]
    assert len(rows) == 1
    assert rows[0]["line"] == 1
    assert rows[0]["opening_brace_line"] == 2
