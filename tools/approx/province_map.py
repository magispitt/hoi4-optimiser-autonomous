"""Province map index: adjacency and terrain from the map files (X074, PLANNING_APPROXIMATION).

Reads the pinned ``map/definition.csv`` (id, colour, land/sea/lake, coastal, terrain, continent),
``map/provinces.bmp`` (standard-library BMP reader), ``map/adjacencies.csv`` and ``history/states``:

* two provinces are ``pixel`` neighbours when two of their pixels touch on one of the four sides (SOURCE_DERIVED from
  the bitmap). The left and right edges of the bitmap are NOT joined (UNRESOLVED);
* every ``adjacencies.csv`` row is added as its own contact with the type, through province and rule name as written.
  Its gameplay effect (including impassable borders and the ``adjacency_rules.txt`` rules) is UNRESOLVED: nothing is
  removed from the pixel contacts;
* every province keeps its definition type; provinces without a state or without pixels are listed, never dropped.

Malformed input fails closed (exit 2). Uses the X048 parse cache. Never exactness evidence; nothing is specific to a
country.

CLI:  python -m tools.approx.province_map (--province ID [ID ...] | --state ID [ID ...]) [--zip PATH]
          [--format text|json]
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
import zipfile
from collections import Counter

from tools.approx import cache
from tools.approx.clausewitz import open_pinned, parse_text, read_member
from tools.approx.country_start import state_files
from tools.approx.tech_index import CLASSIFICATION, tagged

SCHEMA = "province_map/1"
DEFINITION = "map/definition.csv"
BITMAP = "map/provinces.bmp"
ADJACENCIES = "map/adjacencies.csv"
TYPES = ("land", "sea", "lake")
UNRESOLVED = ("wrap-around contacts between the left and right bitmap edges are not added",
              "the gameplay effect of adjacencies.csv types and adjacency_rules.txt rules (straits, canals, "
              "impassable borders) is not evaluated; pixel contacts are kept as they are")


class ProvinceMapError(ValueError):
    """Fail-closed error (CLI exit 2)."""


def _member(zf, suffix):
    hits = [n for n in zf.namelist() if n == suffix or n.endswith("/" + suffix)]
    if len(hits) != 1:
        raise ProvinceMapError(f"expected exactly one {suffix} in the archive, found {len(hits)}")
    return hits[0]


def read_definition(text):
    """({id: row}, {BGR bytes: id}) from definition.csv text."""
    provinces, colours = {}, {}
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        f = line.split(";")
        try:
            pid, r, g, b = (int(x) for x in f[:4])
            kind, coastal, terrain, continent = f[4], f[5], f[6], int(f[7])
            colour = bytes((b, g, r))
        except (ValueError, IndexError) as exc:
            raise ProvinceMapError(f"{DEFINITION} line {n} is malformed: {line!r}") from exc
        if kind not in TYPES or pid in provinces or colour in colours:
            raise ProvinceMapError(f"{DEFINITION} line {n}: unknown type, repeated id or repeated colour: {line!r}")
        provinces[pid] = {"type": kind, "coastal": coastal == "true", "terrain": terrain, "continent": continent}
        colours[colour] = pid
    if not provinces:
        raise ProvinceMapError(f"{DEFINITION} has no provinces")
    return provinces, colours


def read_bmp_rows(data):
    """(width, height, iterator of rows; each row a list of 3-byte BGR pixels) of an uncompressed 24-bit BMP."""
    if len(data) < 54 or data[:2] != b"BM":
        raise ProvinceMapError(f"{BITMAP} is not a BMP file")
    offset = struct.unpack_from("<I", data, 10)[0]
    header, width, height, planes, bpp, compression = struct.unpack_from("<IiiHHI", data, 14)
    if header < 40 or planes != 1 or bpp != 24 or compression != 0 or width <= 0 or height == 0:
        raise ProvinceMapError(f"{BITMAP}: only uncompressed 24-bit BMP is read (header {header}, {width}x{height}, "
                               f"{bpp} bits, compression {compression})")
    height = abs(height)  # row order does not change which pixels touch
    used, stride = width * 3, (width * 3 + 3) // 4 * 4
    if offset < 14 + header or len(data) < offset + stride * height:
        raise ProvinceMapError(f"{BITMAP} is truncated or has a bad pixel offset")

    def rows():
        for y in range(height):
            o = offset + y * stride
            yield [data[i:i + 3] for i in range(o, o + used, 3)]
    return width, height, rows()


def pixel_contacts(rows):
    """(set of ordered colour pairs that touch on a side, set of colours seen)."""
    pairs, seen, prev = set(), set(), None
    for row in rows:
        seen.update(row)
        pairs.update(zip(row, row[1:]))
        if prev is not None:
            pairs.update(zip(prev, row))
        prev = row
    return pairs, seen


def read_adjacencies(text, provinces):
    """Rows of adjacencies.csv as written (the ``-1`` terminator and ``#`` comment lines are skipped)."""
    out = []
    for n, line in enumerate(text.splitlines()[1:], 2):
        if not line.strip() or line.startswith("#"):
            continue
        f = line.split(";")
        try:
            a, b, through = int(f[0]), int(f[1]), int(f[3])
            kind, rule = f[2], f[8]
        except (ValueError, IndexError) as exc:
            raise ProvinceMapError(f"{ADJACENCIES} line {n} is malformed: {line!r}") from exc
        if a == -1 and b == -1:
            continue
        if a not in provinces or b not in provinces or (through != -1 and through not in provinces):
            raise ProvinceMapError(f"{ADJACENCIES} line {n} names a province missing from {DEFINITION}: {line!r}")
        out.append({"from": a, "to": b, "type": kind, "through": None if through == -1 else through,
                    "rule": rule or None, "line": n})
    return out


def read_states(zf, provinces):
    """{state id: sorted province ids} from history/states; a province in two states fails closed."""
    states, owner = {}, {}
    for name in state_files(zf):
        block, errors = parse_text(read_member(zf, name))
        found = [e["value"] for e in block if e["key"] == "state" and isinstance(e["value"], list)]
        if errors or not found:
            raise ProvinceMapError(f"{name} is not a readable state file: {errors[:3]}")
        for st in found:
            try:
                sid = int(next(e["value"] for e in st if e["key"] == "id"))
                pids = sorted({int(x["value"]) for e in st if e["key"] == "provinces" for x in e["value"]})
            except (StopIteration, ValueError, TypeError) as exc:
                raise ProvinceMapError(f"{name}: unreadable state id or provinces list") from exc
            if sid in states:
                raise ProvinceMapError(f"{name}: state id {sid} is defined twice")
            for p in pids:
                if p not in provinces:
                    raise ProvinceMapError(f"{name}: province {p} is missing from {DEFINITION}")
                if p in owner:
                    raise ProvinceMapError(f"province {p} is listed by states {owner[p]} and {sid}")
                owner[p] = sid
            states[sid] = pids
    return states, owner


def build_index(zf):
    """Parsed map index (uncached)."""
    provinces, colours = read_definition(read_member(zf, _member(zf, DEFINITION)))
    width, height, rows = read_bmp_rows(zf.read(_member(zf, BITMAP)))
    pairs, seen = pixel_contacts(rows)
    unknown = seen - colours.keys()
    if unknown:
        raise ProvinceMapError(f"{BITMAP} has {len(unknown)} colour(s) not in {DEFINITION}")
    adjacency = {p: {} for p in provinces}

    def add(a, b, contact):
        for x, y in ((a, b), (b, a)):
            contacts = adjacency[x].setdefault(y, [])
            if contact not in contacts:
                contacts.append(contact)

    for ca, cb in pairs:
        if ca != cb:
            add(colours[ca], colours[cb], {"type": "pixel"})
    listed = read_adjacencies(read_member(zf, _member(zf, ADJACENCIES)), provinces)
    for r in listed:
        add(r["from"], r["to"], {"type": r["type"], "through": r["through"], "rule": r["rule"],
                                 "file_line": r["line"], "source": ADJACENCIES})
    states, state_of = read_states(zf, provinces)
    present = {colours[c] for c in seen}
    return {"size": [width, height], "provinces": provinces, "adjacency": adjacency, "states": states,
            "state_of": state_of, "listed_adjacencies": listed,
            "without_pixels": sorted(provinces.keys() - present),
            "land_without_state": sorted(p for p, v in provinces.items() if v["type"] == "land" and p not in state_of)}


def load_index(zf):
    """Map index through the X048 read-through cache."""
    return cache.read_through("province_map", build_index, zf, (), (__file__,))


def province_report(index, pid):
    if pid not in index["provinces"]:
        raise ProvinceMapError(f"unknown province {pid}")

    def describe(p):
        v = index["provinces"][p]
        return {"province": p, "type": v["type"], "terrain": v["terrain"], "state": index["state_of"].get(p)}

    return {**describe(pid), "coastal": index["provinces"][pid]["coastal"],
            "neighbours": [{**describe(n), "contacts": c} for n, c in sorted(index["adjacency"][pid].items())]}


def state_report(index, sid):
    if sid not in index["states"]:
        raise ProvinceMapError(f"unknown state {sid}")
    members = index["states"][sid]
    states, outside = {}, set()
    for p in members:
        for n, contacts in index["adjacency"][p].items():
            other = index["state_of"].get(n)
            if other is None:
                outside.add(n)
            elif other != sid:
                states.setdefault(other, set()).update(c["type"] for c in contacts)
    return {"state": sid, "provinces": members,
            "terrain": dict(sorted(Counter(index["provinces"][p]["terrain"] for p in members).items())),
            "neighbour_states": [{"state": s, "contact_types": sorted(t)} for s, t in sorted(states.items())],
            "neighbour_provinces_without_state": [
                {"province": n, "type": index["provinces"][n]["type"], "terrain": index["provinces"][n]["terrain"]}
                for n in sorted(outside)]}


def build_report(zf, provinces=(), states=()):
    index = load_index(zf)
    return {"schema": SCHEMA, "classification": CLASSIFICATION, "exactness_evidence": False,
            "provinces": [province_report(index, p) for p in provinces],
            "states": [state_report(index, s) for s in states],
            "map": tagged({"provinces": len(index["provinces"]), "states": len(index["states"]),
                           "without_pixels": index["without_pixels"],
                           "land_without_state": index["land_without_state"]}, "SOURCE_DERIVED",
                          f"{DEFINITION}, {BITMAP}, {ADJACENCIES}, history/states"),
            "unresolved": [tagged(u, "UNRESOLVED") for u in UNRESOLVED]}


def render_text(rep):
    L = [f"{rep['classification']} province map (not exactness evidence)"]
    for p in rep["provinces"]:
        L.append(f"province {p['province']}: {p['type']} {p['terrain']}, state {p['state']} [SOURCE_DERIVED]")
        L += [f"  neighbour {n['province']}: {n['type']} {n['terrain']}, state {n['state']} "
              f"({', '.join(c['type'] or '(empty type)' for c in n['contacts'])})" for n in p["neighbours"]]
    for s in rep["states"]:
        L.append(f"state {s['state']}: {len(s['provinces'])} provinces, terrain {s['terrain']} [SOURCE_DERIVED]")
        L += [f"  neighbour state {n['state']} ({', '.join(t or '(empty type)' for t in n['contact_types'])})"
              for n in s["neighbour_states"]]
        L += [f"  neighbour province {n['province']}: {n['type']} {n['terrain']}, no state"
              for n in s["neighbour_provinces_without_state"]]
    L += [f"[UNRESOLVED] {u['value']}" for u in rep["unresolved"]]
    return "\n".join(L)


def main(argv=None):
    argv = cache.consume_no_cache(argv)
    ap = argparse.ArgumentParser(description="Province neighbours and terrain (PLANNING_APPROXIMATION)")
    ap.add_argument("--province", type=int, nargs="+", default=[])
    ap.add_argument("--state", type=int, nargs="+", default=[])
    ap.add_argument("--zip", default=None)
    ap.add_argument("--format", choices=("text", "json"), default="text")
    a = ap.parse_args(argv)
    try:
        if not a.province and not a.state:
            raise ProvinceMapError("--province or --state is required")
        with open_pinned(a.zip) as zf:
            rep = build_report(zf, a.province, a.state)
    except (ProvinceMapError, OSError, zipfile.BadZipFile) as exc:
        print(json.dumps({"classification": CLASSIFICATION, "status": "FAILED_CLOSED", "error": str(exc)}))
        return 2
    print(json.dumps(rep, indent=1) if a.format == "json" else render_text(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
