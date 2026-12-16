"""Search the pinned game files for a source-defined DLC bit order (A039, diagnostics only).

A025 searched for explicit bit-order text. This lists the ordered or numbered DLC lists the pinned files do
contain, with file and line, and asks of each whether the source says it is the order of the serialized bitset.
A list being ordered or numbered is not such a statement. No DLC identity is attested and nothing is inferred
from numbering, list order, names or release dates.
"""
import json
import re
import zipfile

CLASSIFICATION = "NON_AUTHORITATIVE_DLC_BIT_ORDER_SEARCH"
REPORT_VERSION = 1
TEXT_SUFFIXES = (".txt", ".lua", ".gfx", ".gui", ".yml", ".md", ".csv", ".asset")
NUMBERED = re.compile(r"(?<![a-z])dlc_?(\d{2,3})(?!\d)", re.I)
REQUIRED = re.compile(r"(?:required_dlc|dlc_allowed)\s*=\s*\{?\s*\"([^\"]+)\"")
# A statement that would make a list the serialized order.
ORDER_STATEMENT = re.compile(r"dlc[_ -]?(bit|mask|signature|index|id)\b|bit[_ -]?(order|position|index)", re.I)
DESCRIPTOR = re.compile(r"(^|/)dlc/|\.dlc$", re.I)
SEARCHED_KINDS = ("dlc/ folder and *.dlc descriptors", "numbered dlcNNN identifiers",
                  "required_dlc / dlc_allowed lists", "statements naming a DLC bit, mask, signature, index or id")


def set_bits(value):
    """Positions of the set bits, least significant first. Arithmetic only, not DLC identities."""
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError("bitset must be a non-negative integer")
    return [i for i in range(value.bit_length()) if value >> i & 1]


def search(archive_path, bitset):
    numbered, required, statements, descriptors, scanned, skipped = {}, {}, [], [], 0, 0
    with zipfile.ZipFile(archive_path) as zf:
        for name in sorted(n for n in zf.namelist() if not n.endswith("/")):
            if DESCRIPTOR.search(name):
                descriptors.append(name)
            if not name.lower().endswith(TEXT_SUFFIXES):
                skipped += 1
                continue
            scanned += 1
            for line_no, line in enumerate(zf.read(name).decode("utf-8-sig", "replace").splitlines(), 1):
                site = {"file": name, "line": line_no}
                for m in NUMBERED.finditer(line):
                    row = numbered.setdefault(int(m.group(1)), {"number": int(m.group(1)), "occurrences": 0,
                                                               "first_site": site})
                    row["occurrences"] += 1
                for m in REQUIRED.finditer(line.split("#", 1)[0]):
                    row = required.setdefault(m.group(1), {"name": m.group(1), "occurrences": 0, "first_site": site})
                    row["occurrences"] += 1
                if ORDER_STATEMENT.search(line):
                    statements.append({**site, "text": line.strip()[:160]})
    bits = set_bits(bitset)
    candidates = [
        {"candidate": "dlcNNN asset identifiers", "entries": [numbered[k] for k in sorted(numbered)],
         "source_defined_as_serialized_bit_order": False,
         "reason": "Numbers name interface assets and subscription-screen description strings; no line ties "
                   "them to the serialized bitset."},
        {"candidate": "required_dlc / dlc_allowed names, in first-occurrence order",
         "entries": list(required.values()), "source_defined_as_serialized_bit_order": False,
         "reason": "The order is that of the files scanned; the lists gate content and define no index."},
    ]
    return {
        "classification": CLASSIFICATION, "report_version": REPORT_VERSION,
        "bitset": {"value": bitset, "set_bit_positions": bits,
                   "unset_positions_below_highest": sorted(set(range(bitset.bit_length())) - set(bits))},
        "searched": {"kinds": list(SEARCHED_KINDS), "text_members_scanned": scanned,
                     "non_text_members_not_scanned": skipped, "text_suffixes": list(TEXT_SUFFIXES),
                     "outside_the_archive_not_searched": "the install's dlc/ folder and the executable"},
        "descriptor_members": descriptors,
        "order_statement_sites": statements,
        "candidates": candidates,
        # Any statement site needs human review; none is accepted as an order automatically.
        "source_defined_bit_order_found": False,
        "review_required": bool(statements or descriptors),
        "active_dlc_ids_status": "UNRESOLVED",
        "attested_dlc_ids": [],
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
    }


def dumps(report):
    return json.dumps(report, indent=1, sort_keys=True) + "\n"


def render_markdown(report):
    b, s = report["bitset"], report["searched"]
    out = ["# DLC bit-order search (A039, non-authoritative diagnostics)", "",
           "`active_dlc_ids` stays **UNRESOLVED**. No DLC identity is attested. Primary blocker "
           "`FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays **OPEN**.", "",
           "Bitset `%d`: set positions %s (least significant is 0); unset below the highest: %s." % (
               b["value"], b["set_bit_positions"], b["unset_positions_below_highest"]), "",
           "Searched %d text members of the pinned archive for: %s. %d non-text members not scanned; %s not "
           "searched." % (s["text_members_scanned"], "; ".join(s["kinds"]), s["non_text_members_not_scanned"],
                          s["outside_the_archive_not_searched"]), "",
           "- dlc/ folder or descriptor members: %d" % len(report["descriptor_members"]),
           "- lines naming a DLC bit, mask, signature, index or id: %d" % len(report["order_statement_sites"])]
    out += ["  - `%s`:%d `%s`" % (x["file"], x["line"], x["text"]) for x in report["order_statement_sites"]]
    for c in report["candidates"]:
        out += ["", "## Candidate: %s" % c["candidate"], "",
                "Source-defined as the serialized bit order: **no**. %s" % c["reason"], "",
                "| Entry | Occurrences | First site |", "|---|---|---|"]
        out += ["| %s | %d | `%s`:%d |" % (e.get("number", e.get("name")), e["occurrences"],
                                           e["first_site"]["file"], e["first_site"]["line"]) for e in c["entries"]]
    return "\n".join(out) + "\n"
