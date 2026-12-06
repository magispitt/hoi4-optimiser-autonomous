"""Focused regressions for tools.approx.province_map (X074, PLANNING_APPROXIMATION).

Expectations are re-read independently from the pinned map files; the broken inputs are SYNTHETIC test-only zips.
Nothing here is a golden or exactness evidence."""
import io
import json
import re
import struct
import zipfile
from contextlib import redirect_stdout

import pytest

from tools.approx import cache
from tools.approx import province_map as pm
from tools.approx.clausewitz import open_pinned, read_member

CHECK = 3  # province whose row and neighbours are re-read directly from the files


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def index(zf):
    return pm.build_index(zf)


def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = pm.main(argv)
    return code, buf.getvalue()


def _rows(zf):
    return [ln.split(";") for ln in read_member(zf, "map/definition.csv").splitlines() if ln.strip()]


def test_adjacency_symmetric_and_nothing_dropped(zf, index):
    adj = index["adjacency"]
    assert set(adj) == set(index["provinces"]) == {int(r[0]) for r in _rows(zf)}
    for a, nbs in adj.items():
        assert a not in nbs
        for b, contacts in nbs.items():
            assert adj[b][a] == contacts
    assert {r[4] for r in _rows(zf)} == {v["type"] for v in index["provinces"].values()}
    assert all(index["adjacency"][p] or p in index["without_pixels"] for p in index["provinces"])


def test_hand_checked_province_reread_from_files(zf, index):
    rows = _rows(zf)
    row = rows[CHECK]
    assert row[:8] == ["3", "0", "0", "205", "land", "false", "forest", "1"]
    assert index["provinces"][CHECK] == {"type": "land", "coastal": False, "terrain": "forest", "continent": 1}
    data = zf.read("map/provinces.bmp")
    width, height = struct.unpack_from("<ii", data, 18)
    assert width * 3 % 4 == 0 and height > 0
    pixels = memoryview(data)[54:]
    colour = {bytes((int(r[3]), int(r[2]), int(r[1]))): int(r[0]) for r in rows}
    target = bytes((205, 0, 0))
    found, at = set(), data.find(target, 54)
    while at != -1:
        o = at - 54
        if o % 3 == 0:
            i = o // 3
            y, x = divmod(i, width)
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if 0 <= nx < width and 0 <= ny < height:
                    j = (ny * width + nx) * 3
                    found.add(colour[bytes(pixels[j:j + 3])])
        at = data.find(target, at + 1)
    found.discard(CHECK)
    pixel = {n for n, c in index["adjacency"][CHECK].items() if {"type": "pixel"} in c}
    assert found and pixel == found


def test_listed_adjacencies_kept_with_type(zf, index):
    lines = read_member(zf, "map/adjacencies.csv").splitlines()
    wanted = [ln.split(";") for ln in lines[1:] if re.match(r"\d+;\d+;", ln)]
    assert len(index["listed_adjacencies"]) == len(wanted) > 0
    for f in wanted:
        assert any(c["type"] == f[2] for c in index["adjacency"][int(f[0])][int(f[1])])


def test_every_state_province_in_exactly_one_state(zf, index):
    seen = {}
    for name in zf.namelist():
        if "history/states/" not in name or not name.endswith(".txt"):
            continue
        text = re.sub(r"#[^\n]*", "", read_member(zf, name))
        sid = int(re.search(r"\bid\s*=\s*(\d+)", text).group(1))
        for p in set(re.search(r"\bprovinces\s*=\s*\{([^}]*)\}", text).group(1).split()):
            assert seen.setdefault(int(p), sid) == sid
    assert seen == index["state_of"]


def test_cached_equals_fresh_and_cli(zf, index, tmp_path, monkeypatch):
    monkeypatch.setenv("HOI4_APPROX_CACHE", str(tmp_path))
    monkeypatch.delenv("HOI4_APPROX_NO_CACHE", raising=False)
    cache.enable()
    first = pm.load_index(zf)
    hits = cache.stats["hits"]
    assert pm.load_index(zf) == first == index and cache.stats["hits"] == hits + 1
    code, out = _cli(["--province", str(CHECK), "--state", str(index["state_of"][CHECK]), "--format", "json"])
    rep = json.loads(out)
    assert code == 0 and rep["classification"] == "PLANNING_APPROXIMATION"
    assert [n["province"] for n in rep["provinces"][0]["neighbours"]] == sorted(index["adjacency"][CHECK])
    assert CHECK in rep["states"][0]["provinces"]
    code, out = _cli(["--province", str(CHECK)])
    assert code == 0 and "forest" in out
    assert _cli(["--province", "99999999"])[0] == 2 and _cli([])[0] == 2


def _bmp(pixels, bpp=24, truncate=0):
    body = b"".join(pixels) + b"\x00\x00"
    head = struct.pack("<2sIHHIIiiHHIIiiII", b"BM", 54 + len(body), 0, 0, 54, 40, len(pixels), 1, 1, bpp, 0,
                       len(body), 0, 0, 0, 0)
    return (head + body)[:54 + len(body) - truncate]


def _zip(tmp_path, bmp, states=("1 2",)):
    p = tmp_path / "synthetic.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("map/definition.csv", "1;1;0;0;land;false;plains;1\n2;2;0;0;sea;false;ocean;0\n")
        z.writestr("map/provinces.bmp", bmp)
        z.writestr("map/adjacencies.csv", "From;To;Type\n-1;-1;;-1;-1;-1;-1;-1;-1\n")
        for i, provinces in enumerate(states, 1):
            z.writestr(f"history/states/{i}.txt", f"state={{ id={i} provinces={{ {provinces} }} }}")
    return str(p)


PIXELS = (b"\x00\x00\x01", b"\x00\x00\x02")


def test_synthetic_map_reads(tmp_path):
    with zipfile.ZipFile(_zip(tmp_path, _bmp(PIXELS))) as z:
        idx = pm.build_index(z)
    assert idx["adjacency"] == {1: {2: [{"type": "pixel"}]}, 2: {1: [{"type": "pixel"}]}}


@pytest.mark.parametrize("bmp", [b"not a bitmap", _bmp(PIXELS, bpp=8), _bmp(PIXELS, truncate=4),
                                 _bmp((b"\x09\x09\x09", b"\x00\x00\x02"))])
def test_malformed_bmp_exits_2(tmp_path, bmp):
    code, out = _cli(["--province", "1", "--zip", _zip(tmp_path, bmp)])
    assert code == 2 and "provinces.bmp" in out


def test_province_in_two_states_exits_2(tmp_path):
    code, out = _cli(["--province", "1", "--zip", _zip(tmp_path, _bmp(PIXELS), states=("1", "1"))])
    assert code == 2 and "listed by states" in out
