import json
import zipfile
from pathlib import Path

import pytest

import source_dlc_bit_order_search as m

PROV = Path(__file__).resolve().parent


def test_bit_positions_of_the_snapshot_value():
    bits = m.set_bits(257535)
    assert bits == [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 13, 14, 15, 16, 17]
    assert sum(1 << i for i in bits) == 257535
    assert m.set_bits(0) == []
    for bad in (-1, True, "257535"):
        with pytest.raises(ValueError):
            m.set_bits(bad)


def test_candidates_are_recorded_with_sites_and_never_accepted(tmp_path):
    z = tmp_path / "a.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("interface/x.gfx", 'a\nname = "GFX_bg_dlc018"\n')
        f.writestr("common/r.txt", 'required_dlc = { "Named Pack" }\n# dlc_bit 3\n')
        f.writestr("dlc/dlc001/a.dlc", 'name = "x"\n')
    r = m.search(z, 5)
    numbered, names = r["candidates"]
    assert numbered["entries"] == [{"number": 18, "occurrences": 1, "first_site": {"file": "interface/x.gfx", "line": 2}}]
    assert names["entries"][0]["name"] == "Named Pack"
    assert r["order_statement_sites"][0]["line"] == 2 and r["review_required"]
    assert not any(c["source_defined_as_serialized_bit_order"] for c in r["candidates"])
    assert r["attested_dlc_ids"] == [] and r["active_dlc_ids_status"] == "UNRESOLVED"


def test_committed_report_stays_unresolved():
    r = json.loads((PROV / "DLC_BIT_ORDER_SEARCH.json").read_text(encoding="utf-8"))
    assert r["bitset"]["value"] == 257535
    assert r["bitset"]["set_bit_positions"] == m.set_bits(257535)
    assert r["source_defined_bit_order_found"] is False
    assert r["attested_dlc_ids"] == [] and r["active_dlc_ids_status"] == "UNRESOLVED"
