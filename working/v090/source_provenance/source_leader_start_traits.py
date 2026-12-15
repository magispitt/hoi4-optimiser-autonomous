"""A037: source-derived start-date leader/adviser trait presence for the 49 country_leader sites (diagnostics only).

For every ``common/country_leader`` matrix site (a ``leader_traits = { <trait_id> = {...} }`` container that carries a
factory-efficiency key) this module asks, from the pinned archive alone and independently of save serialization,
whether the observed country (ENG, snapshot date 1940-03-08) can be shown from source to hold the trait:

* Holders: every character in ``common/characters`` whose ``country_leader`` or ``advisor`` block (directly or inside an
  ``instance`` block, whose ``allowed`` condition is never evaluated here) lists the trait id.
  A character is attributed to the country named by its file (``common/characters/<TAG>.txt``); any other file name is
  UNATTRIBUTED.
* History: ``history/countries/ENG - Britain.txt`` is walked for ``recruit_character``, ``promote_character`` and
  ``retire_character``. A statement counts as unconditional only at top level or inside a ``YYYY.M.D`` block dated on or
  before the snapshot date; anything nested in ``if``/``else``/``limit``/other blocks is conditional, and blocks dated after
  the snapshot are not yet applied.
* Reach: every token reference to a holder id or trait id in pinned ``common/``, ``events/`` and ``history/`` text files
  (character definitions and ``common/country_leader`` definitions excluded) is indexed. A reference that is a read-only
  ``has_*`` trigger is not counted as a way to add the trait.

Site classification (the only values):

* ``SOURCE_PRESENT_AT_START``: at least one ENG-attributed holder is recruited unconditionally by history on or before the
  snapshot date and not retired unconditionally afterwards. Roster presence only: it does not say the character is the
  active leader or a hired adviser.
* ``SOURCE_ABSENT_AT_START``: no holder can reach ENG by source (no holder; ENG holder never referenced or retired by
  history with no other reference; holder of another country referenced only in that country's own history) and the trait
  id is never referenced as something to add. This bounds source reachability; it is not a claim about the save.
* ``UNRESOLVED``: everything else, in particular a holder recruited inside a conditional block or referenced from a focus,
  event, decision or other file, which the pre-turn observations cannot exclude.

Nothing is promoted: no exact owner, schema, snapshot or status field changes, and no ledger is emitted.
"""
import hashlib
import json
import re
import zipfile

from source_dlc_gated_contributors import _block_end, _tokenize
from source_leader_contributor_bound import _entries

CLASSIFICATION = "NON_AUTHORITATIVE_COUNTRY_LEADER_START_TRAITS"
REPORT_VERSION = 1
COUNTRY = "ENG"
HISTORY_PATH = "history/countries/ENG - Britain.txt"
SNAPSHOT_DATE = (1940, 3, 8)
PRESENT = "SOURCE_PRESENT_AT_START"
ABSENT = "SOURCE_ABSENT_AT_START"
UNRESOLVED = "UNRESOLVED"
DATE_KEY = re.compile(r"^(\d{4})\.(\d{1,2})\.(\d{1,2})$")
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_.\-]*")
HISTORY_OPS = ("recruit_character", "promote_character", "retire_character")
SCAN_PREFIXES = ("common/", "events/", "history/")
EXCLUDED_SCAN_PREFIXES = ("common/characters/", "common/country_leader/")
ROLE_BLOCKS = ("country_leader", "advisor")


def _strip_comment(line):
    quote = False
    for i, c in enumerate(line):
        if c == '"':
            quote = not quote
        elif c == "#" and not quote:
            return line[:i]
    return line


def trait_ids(matrix):
    """Ordered (site index, trait id) for the matrix's common/country_leader sites."""
    out = []
    for n, row in enumerate(matrix["instances"]):
        if row["source_domain"] != "common/country_leader":
            continue
        path = row["brace_path"]
        if len(path) != 2 or path[0] != "leader_traits":
            raise ValueError(f"unexpected country_leader brace path {path}")
        out.append((n, path[1]))
    return out


def characters(archive):
    """[{id, file, tag, role, trait_ids, line}] for every country_leader/advisor role in common/characters."""
    rows = []
    for path in sorted(n for n in archive.namelist() if n.startswith("common/characters/") and n.endswith(".txt")):
        stem = path.rsplit("/", 1)[1][:-4]
        tag = stem if re.fullmatch(r"[A-Z][A-Z0-9]{2}", stem) else None
        tokens = _tokenize(archive.read(path).decode("utf-8-sig", "replace"))
        for key, _, s, e in _entries(tokens, 0, len(tokens)):
            if key != "characters":
                continue
            for name, line, cs, ce in _entries(tokens, s + 1, e):
                containers = [(cs, ce, False, False)]
                for ckey, _, xs, xe in _entries(tokens, cs + 1, ce):
                    if ckey == "instance":
                        gated = any(k == "allowed" for k, _, _, _ in _entries(tokens, xs + 1, xe))
                        containers.append((xs, xe, True, gated))
                for lo, hi, in_instance, gated in containers:
                    for role, rline, rs, re_ in _entries(tokens, lo + 1, hi):
                        if role not in ROLE_BLOCKS:
                            continue
                        traits = []
                        for tkey, _, ts, te in _entries(tokens, rs + 1, re_):
                            if tkey == "traits":
                                traits += [t[0].strip('"') for t in tokens[ts + 1:te] if t[0] not in "{}="]
                        rows.append({"id": name, "file": path, "tag": tag, "role": role, "line": rline,
                                     "in_instance": in_instance, "instance_allowed_condition": gated,
                                     "trait_ids": sorted(set(traits))})
    return rows


def history_events(archive, snapshot_date=SNAPSHOT_DATE, path=HISTORY_PATH):
    """recruit/promote/retire statements of the observed country's history with their condition context."""
    tokens = _tokenize(archive.read(path).decode("utf-8-sig", "replace"))
    events = []

    def walk(lo, hi, ctx):
        i = lo
        while i < hi:
            if tokens[i][0] == "{":
                i = _block_end(tokens, i) + 1
                continue
            if i + 2 < hi and tokens[i + 1][0] == "=" and tokens[i + 2][0] == "{":
                end = _block_end(tokens, i + 2)
                m = DATE_KEY.match(tokens[i][0])
                if m and ctx["context"] == "top":
                    date = tuple(int(x) for x in m.groups())
                    walk(i + 3, end, {"context": "dated" if date <= snapshot_date else "after_snapshot", "date": date})
                else:
                    walk(i + 3, end, dict(ctx, context="conditional" if ctx["context"] != "after_snapshot" else "after_snapshot"))
                i = end + 1
                continue
            if i + 2 < hi and tokens[i + 1][0] == "=" and tokens[i][0] in HISTORY_OPS:
                events.append({"op": tokens[i][0], "character": tokens[i + 2][0].strip('"'), "line": tokens[i][1],
                               "context": ctx["context"], "date": ctx["date"], "seq": len(events)})
                i += 3
                continue
            i += 1

    walk(0, len(tokens), {"context": "top", "date": (0, 0, 0)})
    return events


def reference_index(archive, interest):
    """{token: [{file, line, key}]} for tokens in `interest` over scanned pinned text files."""
    index = {}
    for name in sorted(archive.namelist()):
        if not name.endswith(".txt") or not name.startswith(SCAN_PREFIXES) or name.startswith(EXCLUDED_SCAN_PREFIXES):
            continue
        for no, line in enumerate(archive.read(name).decode("utf-8-sig", "replace").splitlines(), 1):
            line = _strip_comment(line)
            for m in IDENT.finditer(line):
                tok = m.group()
                if tok in interest:
                    before = line[:m.start()].rstrip()
                    key = None
                    if before.endswith("="):
                        km = IDENT.findall(before[:-1])
                        key = km[-1] if km else None
                    index.setdefault(tok, []).append({"file": name, "line": no, "key": key})
    return index


def _history_status(character, events, index):
    """Unconditional-presence state of one ENG-attributed character from history statements."""
    mine = sorted((e for e in events if e["character"] == character),
                  key=lambda e: (e["date"] if e["context"] in ("top", "dated") else (9999, 0, 0), e["seq"]))
    state = "NOT_IN_HISTORY"
    for e in mine:
        if e["context"] in ("conditional", "after_snapshot"):
            state = "CONDITIONAL_OR_LATER" if state == "NOT_IN_HISTORY" else state
            continue
        if e["op"] == "recruit_character":
            state = "RECRUITED"
        elif e["op"] == "retire_character" and state == "RECRUITED":
            state = "RETIRED"
    return state, mine


def classify_holder(holder, events, index):
    ref_rows = index.get(holder["id"], [])
    stmt_lines = {e["line"] for e in events if e["character"] == holder["id"]}
    if holder["tag"] == COUNTRY:
        hist, mine = _history_status(holder["id"], events, index)
        other = [r for r in ref_rows if not (r["file"] == HISTORY_PATH and r["line"] in stmt_lines)]
        if hist == "RECRUITED" and holder["instance_allowed_condition"]:
            status = "UNRESOLVED_INSTANCE_ALLOWED_CONDITION_NOT_EVALUATED"
        elif hist == "RECRUITED":
            status = "PRESENT_RECRUITED_UNCONDITIONALLY"
        elif other or hist == "CONDITIONAL_OR_LATER":
            status = "UNRESOLVED_RECRUITMENT_NOT_EXCLUDED"
        elif hist == "RETIRED":
            status = "RETIRED_BY_HISTORY_NO_OTHER_REFERENCE"
        else:
            status = "NEVER_REFERENCED_BY_SOURCE"
    elif holder["tag"] is None:
        status, other = "UNRESOLVED_UNATTRIBUTED_CHARACTER_FILE", ref_rows
        hist = None
    else:
        own = f"history/countries/{holder['tag']} - "
        other = [r for r in ref_rows if not r["file"].startswith(own)]
        hist = None
        status = ("UNRESOLVED_REFERENCED_OUTSIDE_OWN_COUNTRY_HISTORY" if other else "OTHER_COUNTRY_ONLY")
    return {"character": holder["id"], "role": holder["role"], "file": holder["file"], "line": holder["line"],
            "attributed_tag": holder["tag"], "in_instance": holder["in_instance"],
            "instance_allowed_condition": holder["instance_allowed_condition"], "history_state": hist, "status": status,
            "other_reference_count": len(other),
            "other_reference_examples": [f"{r['file']}:{r['line']}" for r in other[:3]]}


ABSENT_HOLDER_STATUSES = {"OTHER_COUNTRY_ONLY", "NEVER_REFERENCED_BY_SOURCE", "RETIRED_BY_HISTORY_NO_OTHER_REFERENCE"}


def classify_site(trait, holders, trait_refs):
    adding = [r for r in trait_refs if not (r["key"] or "").startswith("has_")]
    present = [h for h in holders if h["status"] == "PRESENT_RECRUITED_UNCONDITIONALLY"]
    if present:
        return PRESENT, "HOLDER_RECRUITED_UNCONDITIONALLY_BY_HISTORY_ROSTER_ONLY"
    reasons = sorted({h["status"] for h in holders if h["status"].startswith("UNRESOLVED")})
    if adding:
        reasons.append("TRAIT_ID_REFERENCED_OUTSIDE_DEFINITION_AND_CHARACTERS")
    if reasons:
        return UNRESOLVED, "+".join(reasons)
    return ABSENT, ("NO_HOLDER_ANYWHERE_IN_PINNED_CHARACTERS" if not holders else "NO_HOLDER_CAN_REACH_ENG_BY_SOURCE")


def build_report(matrix, archive, zip_sha256, snapshot_canonical_sha256):
    if matrix["snapshot_sha256"] != snapshot_canonical_sha256:
        raise ValueError("matrix is for a different snapshot")
    sites = trait_ids(matrix)
    wanted = {t for _, t in sites}
    chars = characters(archive)
    holders_by_trait = {t: [c for c in chars if t in c["trait_ids"]] for t in wanted}
    holder_ids = {c["id"] for t in wanted for c in holders_by_trait[t]}
    events = history_events(archive)
    index = reference_index(archive, holder_ids | wanted)
    rows, cache = [], {}
    for n, t in sites:
        hs = []
        for h in holders_by_trait[t]:
            key = (h["id"], h["role"], h["line"])
            if key not in cache:
                cache[key] = classify_holder(h, events, index)
            hs.append(cache[key])
        status, reason = classify_site(t, hs, index.get(t, []))
        inst = matrix["instances"][n]
        rows.append({"instance": n, "path": inst["path"], "opening_lines": inst["opening_lines"], "trait_id": t,
                     "classification": status, "reason": reason, "holder_count": len(hs),
                     "holders": hs, "trait_reference_count": len(index.get(t, [])),
                     "trait_reference_examples": [f"{r['file']}:{r['line']} ({r['key']})" for r in index.get(t, [])[:3]]})
    counts = {k: sum(1 for r in rows if r["classification"] == k) for k in (PRESENT, ABSENT, UNRESOLVED)}
    return {
        "classification": CLASSIFICATION, "report_version": REPORT_VERSION, "country": COUNTRY,
        "snapshot_date": "1940-03-08", "source_sha256": zip_sha256, "snapshot_sha256": snapshot_canonical_sha256,
        "history_path": HISTORY_PATH, "site_count": len(rows), "counts": counts,
        "history_statement_count": len(events),
        "history_statement_contexts": {c: sum(1 for e in events if e["context"] == c)
                                      for c in ("top", "dated", "conditional", "after_snapshot")},
        "character_role_count": len(chars),
        "rows": rows,
        "limits": [
            "Diagnostics only: nothing is imported into workspace exact owners and no status field is promoted.",
            "SOURCE_PRESENT_AT_START is roster presence by history, not the active leader pointer or a hired adviser, and not "
            "evidence that the trait's modifier applies.",
            "SOURCE_ABSENT_AT_START bounds source reachability of the trait for ENG; it does not attest the save's serialization "
            "completeness, and gameplay between the scenario start and the snapshot is not excluded beyond the stated references.",
            "Character-to-country attribution is by character file name; other file names stay UNATTRIBUTED and UNRESOLVED.",
            "Magnitude and stacking are not resolved; no modifier ledger is emitted; the primary blocker stays OPEN.",
        ],
        "authoritative_modifier_ledger": None,
        "all_required_contributors_resolved": False,
        "factory_efficiency_execution_authorized": False,
    }


def dumps(report):
    return json.dumps(report, indent=1, sort_keys=True) + "\n"


def render_markdown(r):
    c = r["counts"]
    lines = ["# Country-leader start-date trait diagnostic (A037)", "",
             f"Classification: `{r['classification']}`. Diagnostics only; the primary blocker "
             "`FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays **OPEN**.", "",
             f"{r['site_count']} `common/country_leader` sites for {r['country']} at {r['snapshot_date']}: "
             f"**{c[PRESENT]} {PRESENT}**, **{c[ABSENT]} {ABSENT}**, **{c[UNRESOLVED]} {UNRESOLVED}**.", "",
             "| Trait | Class | Reason | Holders |", "|---|---|---|---|"]
    for row in r["rows"]:
        lines.append(f"| `{row['trait_id']}` | {row['classification']} | {row['reason']} | {row['holder_count']} |")
    lines += ["", "## Limits", ""] + [f"- {x}" for x in r["limits"]]
    return "\n".join(lines) + "\n"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
