import copy
import json
import re
import zipfile
from collections import Counter

import pytest

import source_idea_brace_anchor as m

KEYS = ("production_factory_max_efficiency_factor", "production_factory_efficiency_gain_factor",
        "production_factory_start_efficiency_factor")
MAX = KEYS[0]


def committed():
    return json.loads(m.REPORT_JSON.read_text(encoding="utf-8"))


def pinned(path):
    with zipfile.ZipFile(m.ARCHIVE_PATH) as archive:
        names = {n.replace("\\", "/"): n for n in archive.namelist()}
        return archive.read(names[path]).decode("utf-8-sig", "replace")


def by_hand(text):
    """Independent brace walk (no shared tokenizer): line -> (category, idea id, key) per use."""
    stack, found, pending = [], [], ""
    for number, line in enumerate(text.splitlines(), 1):
        code = re.sub(r'"[^"]*"', " ", line).split("#")[0]
        for part in re.split(r"([{}])", code):
            if part == "{":
                named = re.search(r"([A-Za-z0-9_.:-]+)\s*=\s*$", pending)
                stack.append(named.group(1) if named else None)
                pending = ""
            elif part == "}":
                stack.pop()
                pending = ""
            else:
                for key in re.findall("|".join(KEYS), part):
                    found.append((number, stack[1], stack[2], key))
                pending += " " + part
    return found, stack


def test_committed_report_and_markdown_are_reproducible():
    assert m.main(["--check"]) == 0


def test_every_anchor_matches_a_hand_walk_of_the_pinned_file():
    report = committed()
    assert [i["path"] for i in report["instances"]] == [
        "common/ideas/SOV.txt", "common/ideas/persia.txt", "common/ideas/switzerland.txt"]
    for item in report["instances"]:
        found, left_open = by_hand(pinned(item["path"]))
        assert left_open == ["ideas"]
        assert found == [(r["line"], r["category"], r["idea_id"], r["key"]) for r in item["lines"]]
    assert report["line_count"] == sum(len(i["lines"]) for i in report["instances"]) == 39


def test_statuses_follow_the_observed_idea_list_and_stay_non_authoritative():
    report = committed()
    snapshot = json.loads(m.SNAPSHOT_PATH.read_text(encoding="utf-8"))
    active = set(snapshot["ideas_laws_national_spirits"]["active_idea_ids"]["value"])
    ids = {r["idea_id"] for i in report["instances"] for r in i["lines"]}
    assert ids and not ids & active
    assert report["instance_status_counts"] == {"RESOLVED_ACTIVE": 0, "RESOLVED_INACTIVE": 3, "UNRESOLVED": 0}
    assert report["matrix_categories_rewritten"] is False
    assert report["source_applicability_proven"] is False
    assert report["factory_efficiency_execution_authorized"] is False
    assert report["authoritative_modifier_ledger"] is None


def idea_file(body, close="}"):
    return "ideas = {\n country = {\n" + body + " }\n" + close


def one(name):
    return f"  {name} = {{\n   modifier = {{ {MAX} = 0.1 }}\n  }}\n"


def statuses(text, active=frozenset(), timed=frozenset()):
    rows, _ = m.anchor_file(text, [MAX], None if active is None else set(active),
                            None if timed is None else set(timed))
    return [(r["status"], r["reason"]) for r in rows]


@pytest.mark.parametrize("close", ["}", ""])
def test_missing_only_the_outer_brace_still_anchors(close):
    text = idea_file(one("a") + one("b"), close)
    assert statuses(text, active={"b"}) == [("RESOLVED_INACTIVE", None), ("RESOLVED_ACTIVE", None)]


@pytest.mark.parametrize("text, reason", [
    # a second brace missing: which blocks enclose the line is ambiguous
    ("ideas = {\n country = {\n" + one("a"), "IDEA_FILE_UNBALANCED_BELOW_ROOT"),
    (idea_file(one("a")) + "\n}\n", "IDEA_FILE_EXTRA_CLOSING_BRACE"),
    (idea_file("  a = {\n   " + MAX + " = 0.1\n  }\n"), "MODIFIER_USE_NOT_AT_IDEA_MODIFIER_DEPTH_LINE_4"),
    (idea_file(one("a") + one("a")), "IDEA_ID_NOT_DECLARED_EXACTLY_ONCE"),
])
def test_ambiguous_anchor_fails_closed(text, reason):
    found = statuses(text)
    assert found and set(found) == {("UNRESOLVED", reason)}


def test_incomplete_or_disagreeing_idea_lists_fail_closed():
    text = idea_file(one("a"))
    assert statuses(text, active=None) == [("UNRESOLVED", "ACTIVE_IDEA_LIST_NOT_COMPLETE")]
    for timed in (None, {"a"}):
        assert statuses(text, timed=timed) == [("UNRESOLVED", "TIMED_IDEA_LIST_MISSING_OR_DISAGREES")]


def test_one_unresolved_line_keeps_the_whole_instance_unresolved():
    rows = [{"status": "RESOLVED_INACTIVE"}, {"status": "UNRESOLVED"}]
    assert m.instance_status(rows) == "UNRESOLVED"
    assert m.instance_status([]) == "UNRESOLVED"
    assert m.instance_status([{"status": "RESOLVED_ACTIVE"}, {"status": "RESOLVED_INACTIVE"}]) \
        == "RESOLVED_ACTIVE"


def test_matrix_for_another_snapshot_is_rejected():
    matrix = json.loads(m.MATRIX_PATH.read_text(encoding="utf-8"))
    snapshot = json.loads(m.SNAPSHOT_PATH.read_text(encoding="utf-8"))
    bad = copy.deepcopy(matrix)
    bad["snapshot_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="different snapshot"):
        m.build_report(bad, snapshot, lambda path: pinned(path).encode())
