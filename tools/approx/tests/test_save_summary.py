"""Focused regressions for tools.approx.save_summary (X028, PLANNING_APPROXIMATION tooling).

The only save used is the repository's own melted 1.19.2 fixture
(workspace/campaign/tests/fixtures/v085_minimal_1_19_2.melted.hoi4); expected values are re-read from the
fixture text, not invented. No decoder is downloaded or executed."""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import save_summary as ss

FIX = ss.FIXTURE


def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = ss.main(argv)
    return code, buf.getvalue()


def test_fixture_summarised_with_every_field_tagged():
    code, out = _cli(["--save", str(FIX), "--tag", "ENG"])
    assert code == 0
    rep = json.loads(out)
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False
    assert "_observed" not in rep
    meta = {"schema", "classification", "exactness_evidence", "tag", "parser", "save", "is_player", "unresolved"}
    for k, v in rep.items():
        if k in meta:
            continue
        assert isinstance(v, dict) and v["status"] in ("SOURCE_DERIVED", "APPROXIMATED", "UNRESOLVED"), k
    for u in rep["unresolved"]:
        assert u["status"] == "UNRESOLVED"
    names = " ".join(u["value"] for u in rep["unresolved"])
    for field in ("owned_states", "controlled_states", "civilian_factories", "military_factories", "dockyards",
                  "construction_lines", "available_manpower"):
        assert field in names  # never defaulted
        assert field not in rep


def test_fixture_values_equal_the_fixture_text():
    text = FIX.read_text(encoding="utf-8")
    rep = ss.summarize(FIX, "ENG")
    assert rep["date"]["value"] == "1936-05-01" and rep["hour"]["value"] == 12
    assert re.search(r'^date=1936\.5\.1\.12$', text, re.M)
    assert rep["game_version"]["value"] == "1.19.2.0"
    assert rep["ideology"]["value"] == "democratic"
    assert rep["ideas_and_laws"]["value"] == ["limited_conscription", "export_focus"]
    assert rep["researched_technologies"]["value"] == ["basic_machine_tools"]
    assert rep["active_research"]["value"][0]["technology"] == "construction1"
    lines = rep["military_production_lines"]["value"]
    assert len(lines) == 1 and lines[0]["line_id"] == 7 and lines[0]["active_factories"] == 2
    assert lines[0]["factory_efficiencies"] == [60.0, 50.0]
    assert lines[0]["model"]["archetype"] == "small_plane_airframe_1" and lines[0]["model"]["name"] == "Hurricane Mk I"
    assert rep["manpower_raw_ratio"]["value"] == 123456.0
    assert rep["is_player"] is True
    assert any("0x49d0" in u["value"] for u in rep["unresolved"])


def test_text_and_markdown_render():
    for fmt in ("text", "markdown"):
        code, out = _cli(["--save", str(FIX), "--tag", "eng", "--format", fmt])
        assert code == 0 and "PLANNING_APPROXIMATION save summary for ENG" in out and "[UNRESOLVED]" in out


def test_binary_save_without_verified_decoder_fails_closed(tmp_path, monkeypatch):
    monkeypatch.delenv("HOI4_RAKALY", raising=False)
    fake = tmp_path / "ironman.hoi4"
    fake.write_bytes(b"HOI4bin5" + b"\x00" * 64)
    code, out = _cli(["--save", str(fake), "--tag", "ENG"])
    assert code == 2 and json.loads(out)["status"] == "DECODER_UNAVAILABLE"
    bogus = tmp_path / "rakaly"
    bogus.write_bytes(b"not the pinned decoder")
    code, out = _cli(["--save", str(fake), "--tag", "ENG", "--decoder", str(bogus)])
    assert code == 2 and json.loads(out)["status"] == "DECODER_UNAVAILABLE"
    assert ss.decoder_provenance()["version"] == "0.8.19"


def test_unknown_tag_bad_magic_and_wrong_version_fail_closed(tmp_path):
    code, out = _cli(["--save", str(FIX), "--tag", "GER"])
    assert code == 2 and json.loads(out)["status"] == "FAILED_CLOSED"
    bad = tmp_path / "x.hoi4"
    bad.write_bytes(b"NOTASAVE" * 4)
    assert _cli(["--save", str(bad), "--tag", "ENG"])[0] == 2
    old = tmp_path / "old.hoi4"
    old.write_text(FIX.read_text(encoding="utf-8").replace("v1.19.2.0.a729", "v1.14.8.0.a729"), encoding="utf-8")
    code, out = _cli(["--save", str(old), "--tag", "ENG"])
    assert code == 2 and "1.19.2" in json.loads(out)["error"]


def test_uk_freeze_check_skips_with_reason_when_unavailable(tmp_path):
    code, out = _cli(["--uk-freeze-check"])
    rep = json.loads(out)
    assert code == 0 and rep["status"] == "SKIP" and "never fetched" in rep["reason"]
    other = tmp_path / "not_uk.hoi4"
    other.write_bytes(FIX.read_bytes())
    with pytest.raises(ss.SaveSummaryError):
        ss.uk_freeze_check(str(other))
