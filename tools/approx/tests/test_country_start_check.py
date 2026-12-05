"""Focused regressions for the country_start save check (X052, PLANNING_APPROXIMATION).

The start-date saves built here are synthetic, test-only edits of the melted fixture. They exercise the PASS and
CONTRADICTION paths; they are not a reference for country_start and nothing here is exactness evidence."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import country_start_check as chk
from tools.approx import save_summary as ss
from tools.approx.clausewitz import open_pinned
from tools.approx.country_start import build_summary


def run(args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = chk.main(args)
    return code, out.getvalue()


@pytest.fixture(scope="module")
def history():
    with open_pinned(None) as zf:
        return build_summary(zf, "ENG", chk.START)


@pytest.fixture(scope="module")
def fixture_report():
    code, out = run(["--format", "json"])
    assert code == 0, out
    return json.loads(out)


def _rows(rep):
    (country,) = rep["countries"]
    return {f["field"]: f for f in country["fields"]}


def test_fixture_is_not_comparable_and_never_a_pass(fixture_report):
    rep = fixture_report
    assert rep["is_repository_fixture"] is True and rep["exactness_evidence"] is False
    assert [c["tag"] for c in rep["countries"]] == ["ENG"]
    assert rep["counts"] == {"PASS": 0, "CONTRADICTION": 0, "NOT_COMPARABLE": len(chk.FIELDS)}
    assert rep["verdict"]["value"] == "NO_REFERENCE"
    rows = _rows(rep)
    for field in ("owned_states", "civilian_factories", "military_factories", "dockyards"):
        assert rows[field]["reason"].startswith("absent from save_summary:") and rows[field]["save"] is None
    for field in ("researched_technologies", "laws_and_ideas", "ruling_ideology"):
        assert "is not the start date" in rows[field]["reason"]


def test_both_sides_reproduced_from_their_sources(fixture_report, history):
    rows, summary = _rows(fixture_report), ss.summarize(ss.FIXTURE, "ENG")
    assert rows["owned_states"]["history"] == sorted(s["id"] for s in history["owned_states"])
    totals = history["owned_totals"]["factories"]["value"]
    assert rows["civilian_factories"]["history"] == totals["industrial_complex"]
    assert rows["military_factories"]["history"] == totals["arms_factory"]
    assert rows["dockyards"]["history"] == totals["dockyard"]
    assert rows["researched_technologies"]["history"] == sorted(history["technologies"]["value"])
    assert rows["researched_technologies"]["save"] == summary["researched_technologies"]["value"]
    assert rows["laws_and_ideas"]["save"] == summary["ideas_and_laws"]["value"]
    assert rows["ruling_ideology"]["history"] == history["ruling_ideology"]["value"]
    assert rows["ruling_ideology"]["save"] == summary["ideology"]["value"]


def _synthetic_start_save(path, history, ruling):
    text = ss.FIXTURE.read_text(encoding="utf-8")
    techs = "".join(f"\t\t\t\t{t}={{ level=1 date=1936.1.1.1 }}\n" for t in history["technologies"]["value"])
    ideas = " ".join(i["id"] for i in history["ideas"])
    for old, new in (("date=1936.5.1.12", "date=1936.1.1.12"),
                     ("\t\t\t\tbasic_machine_tools={ level=1 date=1936.4.2.1 }\n", techs),
                     ("ideas={ limited_conscription export_focus }", f"ideas={{ {ideas} }}"),
                     ("ruling_party=democratic", f"ruling_party={ruling}")):
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_start_date_save_passes_and_contradicts(tmp_path, history):
    code, out = run(["--save", _synthetic_start_save(tmp_path / "a.hoi4", history, "democratic"), "--format", "json"])
    rep = json.loads(out)
    assert code == 0 and rep["counts"] == {"PASS": 3, "CONTRADICTION": 0, "NOT_COMPARABLE": 4}, out
    assert rep["is_repository_fixture"] is False
    code, out = run(["--save", _synthetic_start_save(tmp_path / "b.hoi4", history, "fascism"), "--tag", "ENG",
                     "--format", "json"])
    row = _rows(json.loads(out))["ruling_ideology"]
    assert code == 1 and row["result"] == chk.CONTRADICTION
    assert row["difference"] == {"history": "democratic", "save": "fascism"}


def test_set_differences_are_reported(history):
    values = chk.history_values(history)
    summary = {"date": {"value": chk.SAVE_START_DATE}, "ideology": {"value": "democratic"},
               "researched_technologies": {"value": ["not_a_technology"]},
               "ideas_and_laws": {"value": ["not_an_idea"]}}
    rows = {r["field"]: r for r in chk.compare(values, summary)}
    assert rows["researched_technologies"]["difference"]["only_in_save"] == ["not_a_technology"]
    assert rows["laws_and_ideas"]["difference"]["only_in_save"] == ["not_an_idea"]
    assert rows["laws_and_ideas"]["difference"]["only_in_history"] == sorted(i["id"] for i in history["ideas"])


def test_text_output_shows_reasons():
    code, out = run([])
    assert code == 0 and "NOT_COMPARABLE - absent from save_summary" in out and "NO_REFERENCE" in out


@pytest.mark.parametrize("args", [["--save", "no_such_save.hoi4"], ["--tag", "ZZZ"]])
def test_bad_input_exits_2(args):
    code, out = run(args)
    assert code == 2 and json.loads(out)["status"] == "FAILED_CLOSED"


def test_missing_default_fixture_exits_2(monkeypatch, tmp_path):
    monkeypatch.setattr(ss, "FIXTURE", tmp_path / "gone.melted.hoi4")
    code, out = run([])
    assert code == 2 and "save not found" in out


def test_states_block_gives_pass_and_contradiction_per_field(tmp_path, history):
    """SYNTHETIC test-only states block built to match the history totals, then with one dockyard added."""
    values = chk.history_values(history)
    owned = values["owned_states"][0]
    totals = {chk.FACTORY_KEYS[f]: values[f][0] for f in chk.FACTORY_KEYS}

    def save(name, extra_dockyards):
        first = " ".join(f"{k}={{ level={v + (extra_dockyards if k == 'dockyard' else 0)} }}"
                         for k, v in totals.items())
        rows = "".join(f"\t{s}={{\n\t\towner=\"ENG\"\n\t\tbuildings={{ {first if i == 0 else ''} }}\n\t}}\n"
                       for i, s in enumerate(owned))
        path = tmp_path / name
        _synthetic_start_save(path, history, "democratic")
        path.write_text(path.read_text(encoding="utf-8").rstrip("\n") + "\nstates={\n" + rows + "}\n", encoding="utf-8")
        return str(path)

    code, out = run(["--save", save("a.hoi4", 0), "--tag", "ENG", "--format", "json"])
    rep = json.loads(out)
    assert code == 0 and rep["counts"] == {"PASS": 7, "CONTRADICTION": 0, "NOT_COMPARABLE": 0}, out
    assert _rows(rep)["dockyards"]["save_status"] == "APPROXIMATED"
    code, out = run(["--save", save("b.hoi4", 1), "--tag", "ENG", "--format", "json"])
    row = _rows(json.loads(out))["dockyards"]
    assert code == 1 and row["result"] == chk.CONTRADICTION
    assert row["difference"] == {"history": totals["dockyard"], "save": totals["dockyard"] + 1}
