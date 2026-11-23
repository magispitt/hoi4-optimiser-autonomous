import pytest
from source_container_index import build_container_index


def inventory(sites):
    return {"classification": "NON_AUTHORITATIVE_SOURCE_LOCATION_INVENTORY",
            "source_sha256": "pinned", "sites": sites,
            "source_applicability_proven": False,
            "factory_efficiency_execution_authorized": False}


def site(path, line, scope, status="SCALAR_LITERAL_CANDIDATE"):
    return {"path": path, "file_sha256": "digest", "line": line, "column": 4,
            "key": "production_factory_efficiency_gain_factor",
            "syntax_status": status, "enclosing_blocks": scope}


def test_distinct_named_containers_and_multiple_sites():
    a = [{"name": "ideas", "opening_line": 1}, {"name": "alpha", "opening_line": 3}]
    b = [{"name": "ideas", "opening_line": 1}, {"name": "alpha", "opening_line": 30}]
    out = build_container_index(inventory([site("common/ideas/x.txt", 4, a),
                                           site("common/ideas/x.txt", 5, a),
                                           site("common/ideas/x.txt", 31, b)]))
    assert out["container_count"] == 2
    assert sorted(c["site_count"] for c in out["containers"]) == [1, 2]
    assert all(c["applicability"] == "UNRESOLVED" for c in out["containers"])
    assert not out["factory_efficiency_execution_authorized"]


def test_unnamed_and_malformed_fail_closed():
    unnamed = [{"name": None, "opening_line": 2}]
    out = build_container_index(inventory([site("common/x.txt", 3, unnamed),
                                           site("common/x.txt", 7, unnamed, "MALFORMED_SOURCE")]))
    assert {c["scope_status"] for c in out["containers"]} == {
        "UNNAMED_BRACE_UNRESOLVED", "MALFORMED_UNRESOLVED"}
    assert next(c for c in out["containers"] if c["scope_status"] == "MALFORMED_UNRESOLVED")["brace_path"] == []


def test_rejects_authorization_and_invalid_scope():
    x = inventory([])
    x["source_applicability_proven"] = True
    with pytest.raises(ValueError):
        build_container_index(x)
    with pytest.raises(ValueError):
        build_container_index(inventory([site("common/x.txt", 2, [{"name": "foo", "opening_line": 0}])]))
