"""Country-leader contributor bound over every serialized ruling-party leader (A026, diagnostics only).

The accepted pre-turn snapshot has no active-country-leader pointer
(`active_country_leader` is PRESENT_SEMANTICS_UNRESOLVED), but it does list the
ruling party's serialized leader references. For EVERY such reference this
module resolves the character and its country-leader traits from the pinned
archive and records which of them carry a factory-efficiency cap/gain/start
key. The traits considered per reference are the union of the traits the save
serializes and the traits any `country_leader` block of the pinned character
declares. If every reference resolves and no candidate carries a key, the
active leader's trait contribution is bounded to none whichever of them is
active; otherwise the alternatives are listed, or the bound stays UNRESOLVED.

The pointer itself stays UNRESOLVED: no reference (including the first) is
treated as the active leader.
"""
import hashlib
import json
import re
import zipfile

from source_dlc_gated_contributors import _block_end, _tokenize
from source_technology_contributor_candidates import FACTORY_EFFICIENCY_KEYS

CLASSIFICATION = "NON_AUTHORITATIVE_COUNTRY_LEADER_CONTRIBUTOR_BOUND"
REPORT_VERSION = 1
CHARACTER_PREFIX = "common/characters/"
TRAIT_PREFIX = "common/country_leader/"
BOUNDED_NONE = "BOUNDED_NO_CAP_GAIN_START_KEY_FOR_ANY_SERIALIZED_LEADER"
ALTERNATIVES = "ALTERNATIVES_DIFFER_ACTIVE_LEADER_UNRESOLVED"
INCOMPLETE = "UNRESOLVED_CANDIDATE_NOT_FULLY_RESOLVED"
SAVE_TOKEN = re.compile(r'^\s*token="([A-Za-z_][A-Za-z0-9_.\-]*)"\s*$', re.M)


def _entries(tokens, lo, hi):
    """Direct `key = { ... }` children between token indices lo..hi: (key, line, open, close)."""
    i = lo
    while i < hi:
        if tokens[i][0] == "{":
            i = _block_end(tokens, i) + 1
            continue
        if i + 2 < hi and tokens[i + 1][0] == "=" and tokens[i + 2][0] == "{":
            end = _block_end(tokens, i + 2)
            yield tokens[i][0].strip('"'), tokens[i][1], i + 2, end
            i = end + 1
            continue
        i += 1


def _declarations(archive, prefix, wrapper, wanted):
    """{name: [declaration]} for entries of top-level `wrapper = {}` blocks under prefix."""
    found = {name: [] for name in wanted}
    for path in sorted(n for n in archive.namelist() if n.startswith(prefix) and n.endswith(".txt")):
        tokens = _tokenize(archive.read(path).decode("utf-8-sig", "replace"))
        for key, _, start, end in _entries(tokens, 0, len(tokens)):
            if key != wrapper:
                continue
            for name, line, s, e in _entries(tokens, start + 1, end):
                if name in found:
                    found[name].append({"path": path, "line": line, "tokens": tokens, "open": s, "close": e})
    return found


def _key_hits(path, tokens, lo, hi):
    return [{"key": t.strip('"'), "path": path, "line": line}
            for t, line in tokens[lo:hi] if t.strip('"') in FACTORY_EFFICIENCY_KEYS]


def _character_leader_blocks(declaration):
    """Traits and key hits of every `country_leader` block inside one character declaration."""
    tokens, path = declaration["tokens"], declaration["path"]
    blocks, stack = [], [(declaration["open"], declaration["close"])]
    while stack:
        lo, hi = stack.pop()
        for key, line, s, e in _entries(tokens, lo + 1, hi):
            if key != "country_leader":
                stack.append((s, e))
                continue
            traits = []
            for tkey, _, ts, te in _entries(tokens, s + 1, e):
                if tkey == "traits":
                    traits += [t.strip('"') for t, _ in tokens[ts + 1:te]]
            blocks.append({"path": path, "line": line, "traits": traits,
                           "factory_efficiency_keys": _key_hits(path, tokens, s, e)})
    return sorted(blocks, key=lambda b: b["line"])


def _leader_refs(snapshot):
    sec = snapshot.get("leaders_advisers_traits")
    if not isinstance(sec, dict):
        raise ValueError("snapshot character section missing")
    refs = sec.get("serialized_ruling_party_leader_refs")
    recs = sec.get("referenced_character_records")
    for field in (refs, recs):
        if not isinstance(field, dict) or field.get("presence") != "PRESENT" or not isinstance(field.get("value"), list):
            raise ValueError("snapshot ruling-party leader state not PRESENT")
    if not refs["value"]:
        raise ValueError("no serialized ruling-party leader reference")
    records = {}
    for rec in recs["value"]:
        records.setdefault(rec.get("numeric_character_id"), []).append(rec)
    out = []
    for pos, ref in enumerate(refs["value"]):
        cid = (ref.get("character") or {}).get("id")
        if type(cid) is not int:
            raise ValueError("malformed ruling-party leader reference")
        match = records.get(cid, [])
        rec = match[0] if len(match) == 1 else None
        tokens = SAVE_TOKEN.findall(rec.get("raw_serialized_block", "")) if rec else []
        out.append({"serialized_position": pos, "numeric_character_id": cid, "serialized_ideology": ref.get("ideology"),
                    "character_token": tokens[0] if len(set(tokens)) == 1 else None,
                    "serialized_traits": (sorted(rec["country_leader_traits"])
                                          if rec and isinstance(rec.get("country_leader_traits"), list) else None)})
    return sec, refs, out


def bound_verdict(leaders):
    """INCOMPLETE if any candidate is unresolved; a found key never hides behind it."""
    if any(l["resolution"] != "RESOLVED" for l in leaders) or not leaders:
        return INCOMPLETE
    return ALTERNATIVES if any(l["factory_efficiency_keys"] for l in leaders) else BOUNDED_NONE


def build_report(snapshot, archive_path):
    with open(archive_path, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    sec, refs, leaders = _leader_refs(snapshot)
    with zipfile.ZipFile(archive_path) as archive:
        characters = _declarations(archive, CHARACTER_PREFIX, "characters",
                                   {l["character_token"] for l in leaders if l["character_token"]})
        for l in leaders:
            decls = characters.get(l["character_token"], [])
            blocks = [b for d in decls for b in _character_leader_blocks(d)]
            l["source_character_declarations"] = [{"path": d["path"], "line": d["line"]} for d in decls]
            l["source_country_leader_blocks"] = blocks
            l["candidate_trait_ids"] = sorted({t for b in blocks for t in b["traits"]}
                                              | set(l["serialized_traits"] or []))
        traits = _declarations(archive, TRAIT_PREFIX, "leader_traits",
                               {t for l in leaders for t in l["candidate_trait_ids"]})
    for l in leaders:
        missing, rows = [], []
        for trait in l["candidate_trait_ids"]:
            decls = traits[trait]
            if not decls:
                missing.append(trait)
            rows.append({"trait_id": trait,
                         "serialized_in_save": trait in (l["serialized_traits"] or []),
                         "declarations": [{"path": d["path"], "line": d["line"]} for d in decls],
                         "factory_efficiency_keys": [h for d in decls
                                                     for h in _key_hits(d["path"], d["tokens"], d["open"], d["close"])]})
        l["traits"] = rows
        l["unresolved_trait_ids"] = missing
        l["factory_efficiency_keys"] = ([h for r in rows for h in r["factory_efficiency_keys"]]
                                        + [h for b in l["source_country_leader_blocks"]
                                           for h in b["factory_efficiency_keys"]])
        if l["character_token"] is None or l["serialized_traits"] is None:
            l["resolution"] = "UNRESOLVED_SAVE_CHARACTER_IDENTITY"
        elif not l["source_character_declarations"]:
            l["resolution"] = "UNRESOLVED_CHARACTER_NOT_IN_PINNED_SOURCE"
        elif missing:
            l["resolution"] = "UNRESOLVED_TRAIT_NOT_IN_PINNED_SOURCE"
        else:
            l["resolution"] = "RESOLVED"
    return {
        "classification": CLASSIFICATION, "report_version": REPORT_VERSION,
        "source_sha256": digest, "snapshot_sha256": snapshot.get("canonical_snapshot_sha256"),
        "factory_efficiency_keys_checked": sorted(FACTORY_EFFICIENCY_KEYS),
        "ruling_party": (sec.get("ruling_party") or {}).get("value"),
        "leader_refs_source_path": refs.get("source_path"),
        "serialized_leader_ref_count": len(leaders),
        "leaders": leaders,
        "bound_status": bound_verdict(leaders),
        "premise": ("The active country leader is one of the serialized ruling-party references. The snapshot "
                    "lists them but carries no pointer, so this premise is stated, not proven."),
        "scope": ("Active country-leader traits and country_leader blocks only. Appointed advisors, ideas, "
                  "ideology and every other contributor domain are outside this bound."),
        "active_country_leader_pointer": "UNRESOLVED",
        "all_required_contributors_resolved": False,
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }


def render_markdown(report):
    out = ["# Country-leader contributors bounded over the serialized ruling-party leaders (A026)", "",
           "Classification: `%s`. Source applicability proven: **false**; factory-efficiency execution authorized: "
           "**false**; the active country leader pointer stays **UNRESOLVED**. Primary blocker "
           "`FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED` stays **OPEN**." % report["classification"], "",
           "Source sha256 `%s`; snapshot sha256 `%s`." % (report["source_sha256"], report["snapshot_sha256"]), "",
           "## Result: `%s`" % report["bound_status"], "",
           "%d serialized references under `%s` (ruling party `%s`). Keys checked: %s." % (
               report["serialized_leader_ref_count"], report["leader_refs_source_path"], report["ruling_party"],
               ", ".join("`%s`" % k for k in report["factory_efficiency_keys_checked"])), "",
           "| Position | Character | Resolution | Trait | In save | Declared at | Cap/gain/start keys |",
           "|---|---|---|---|---|---|---|"]
    for l in report["leaders"]:
        for t in l["traits"]:
            out.append("| %d | `%s` | %s | `%s` | %s | %s | %s |" % (
                l["serialized_position"], l["character_token"], l["resolution"], t["trait_id"],
                "yes" if t["serialized_in_save"] else "no",
                ", ".join("`%s:%d`" % (d["path"], d["line"]) for d in t["declarations"]) or "not found",
                ", ".join("`%s` (%s:%d)" % (h["key"], h["path"], h["line"])
                          for h in t["factory_efficiency_keys"]) or "none"))
    out += ["", "## Interpretation limits", "",
            "- Premise: %s" % report["premise"],
            "- Scope: %s" % report["scope"],
            "- The save's trait list is not attested complete, so each reference's candidates are the union of the "
            "serialized traits and those its pinned character declares.",
            "- The pinned character files can disagree with the save (for example on ideology); the save stays the "
            "observed state and no value is overwritten.",
            "- Nothing here changes the coverage matrix, the v1/v2/v3 contracts or any exact owner.", ""]
    return "\n".join(out)


def dumps(report):
    return json.dumps(report, indent=1, sort_keys=True) + "\n"
