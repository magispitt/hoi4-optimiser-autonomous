import hashlib
import zipfile
import pytest
from rebuild_source_lexical_census import rebuild

def test_lexical_not_authoritative(tmp_path):
    p = tmp_path / "source.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("common/ideas/example.txt", "# production_factory_max_efficiency_factor = 0.1\nproduction_factory_efficiency_gain_factor = 0.2\n")
    r = rebuild(p, hashlib.sha256(p.read_bytes()).hexdigest())
    assert r["matching_lines"] == 2
    assert r["rows"][0]["line"] == 1
    assert not r["ast_proven"]
    assert not r["factory_efficiency_execution_authorized"]

def test_wrong_zip_rejected(tmp_path):
    p = tmp_path / "source.zip"
    p.write_bytes(b"wrong")
    with pytest.raises(ValueError, match="SHA mismatch"):
        rebuild(p)


def test_syntax_candidates_distinguish_comments_strings_and_nested_assignments(tmp_path):
    p = tmp_path / "source.zip"
    key = "production_factory_max_efficiency_factor"
    lines = [
        "# " + key + " = 1",
        'label = "' + key + ' = 2"',
        "  " + key + " = 0.3 # actual assignment",
        "modifier = { " + key + " = 0.4 }",
        "other = 1 # " + key + " = 5",
    ]
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("common/ideas/example.txt", "\n".join(lines) + "\n")
    r = rebuild(p, hashlib.sha256(p.read_bytes()).hexdigest())
    assert r["matching_lines"] == 5
    assert [row["syntax_candidate_key"] for row in r["rows"]] == [None, None, key, None, None]
    assert not r["ast_proven"]
    assert not r["source_applicability_proven"]


def test_inline_brace_candidate_is_separate_and_fail_closed(tmp_path):
    p = tmp_path / "source.zip"
    key = "production_factory_max_efficiency_factor"
    lines = [
        "modifier = { " + key + " = 0.4 }",
        'label = "{ ' + key + ' = 0.5 }"',
        "# modifier = { " + key + " = 0.6 }",
        "other = 1 # { " + key + " = 0.7 }",
        "modifier = { other = 1 " + key + " = 0.8 }",
        "modifier = { " + key + " = 0.9 # comment",
        'label = "escaped \\" { ' + key + ' = 0.10 }"',
    ]
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("common/ideas/example.txt", "\n".join(lines) + "\n")
    r = rebuild(p, hashlib.sha256(p.read_bytes()).hexdigest())
    assert [row["inline_brace_candidate_key"] for row in r["rows"]] == [key, None, None, None, None, key, None]
    assert all(row["syntax_candidate_key"] is None for row in r["rows"])
    assert not r["ast_proven"] and not r["source_applicability_proven"]
    assert not r["factory_efficiency_execution_authorized"]
