"""A011: fail-closed MIO contributor identities joined to accepted ENG save organizations.

MIO production-efficiency bonuses are line-scoped ``production_bonus`` keys
(``production_efficiency_gain_factor``, ``production_efficiency_cap_factor``)
that the country-wide factory-efficiency lexical census does not cover, so
this module scans the pinned ``common/military_industrial_organization``
source directly with a small brace parser.

1. Source candidates (``organizations/*.txt`` and ``policies/*.txt`` only):

   * ``<org> = { trait|add_trait = { token = T ... production_bonus = { ... K ... } } }``
     -> trait candidate ``T`` owned by ``<org>`` (directly or as an include template);
   * ``<org> = { initial_trait = { ... production_bonus = { ... K ... } } }``
     -> initial-trait candidate of ``<org>``;
   * ``<policy> = { production_bonus = { ... K ... } }`` in ``policies/`` -> policy candidate.

   K may sit inside nested blocks of ``production_bonus`` (e.g. ``same_as_mio``).
   Any other position of an efficiency key, a trait without exactly one
   identifier token, or a duplicated trait token / organization / policy name
   stays UNRESOLVED and is listed.

2. Save binding (``mio_industrial_manufacturer_state`` of the accepted pre-turn
   snapshot): each serialized organization's exact textual identity must equal
   exactly one source organization block; its effective source traits are its
   own plus those reached through exactly-resolving ``include`` chains.

3. Statuses per (organization, candidate):

   * trait: ``UNLOCKED_TRAIT_EXACT_MATCH`` when the exact token is in that
     organization's serialized ``unlocked_traits``; otherwise UNRESOLVED (queued
     or absent is never read as "not unlocked" because unlock-list completeness
     is not attested);
   * initial trait: UNRESOLVED (``INITIAL_TRAIT_SERIALIZATION_ABSENT``);
   * policy allowed for the organization: UNRESOLVED
     (``SELECTED_POLICY_SERIALIZATION_ABSENT``) -- absence of a selected-policy
     field is never read as "no policy selected".

   Production lines are attached by exact numeric manufacturer ID with matching
   textual identity; a mismatch leaves the line binding UNRESOLVED.

Line-level application, equipment-type limits, conditions and magnitudes are
not evaluated: ``activation`` and ``applicability`` stay UNRESOLVED and the
authoritative modifier ledger stays null.
"""
import hashlib
import re
import zipfile
from collections import Counter

CLASSIFICATION = "NON_AUTHORITATIVE_MIO_IDENTITY_JOIN"
ROOT = "common/military_industrial_organization/"
ORG_DIR, POLICY_DIR = ROOT + "organizations/", ROOT + "policies/"
MIO_EFFICIENCY_KEYS = frozenset(("production_efficiency_gain_factor", "production_efficiency_cap_factor"))
TRAIT_BLOCKS = ("trait", "add_trait")
UNLOCKED = "UNLOCKED_TRAIT_EXACT_MATCH"
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_TOKEN = re.compile(r'"[^"\n]*"|[{}=]|[^\s{}=#"]+|#[^\n]*')


class ParseError(ValueError):
    pass


def parse(text):
    """Parse Clausewitz-like text into a list of (key, value, line) where value is a str or list."""
    toks, line = [], 1
    pos = 0
    for m in _TOKEN.finditer(text):
        line += text.count("\n", pos, m.start())
        pos = m.start()
        t = m.group()
        if not t.startswith("#"):
            toks.append((t, line))
    stack, cur, i = [], [], 0
    while i < len(toks):
        t, ln = toks[i]
        if t == "}":
            if not stack:
                raise ParseError("unbalanced close brace at line %d" % ln)
            parent, key, kline = stack.pop()
            parent.append((key, cur, kline))
            cur = parent
            i += 1
        elif t == "{":
            stack.append((cur, None, ln)); cur = []; i += 1
        elif i + 1 < len(toks) and toks[i + 1][0] == "=":
            if i + 2 >= len(toks):
                raise ParseError("dangling assignment at line %d" % ln)
            v, vl = toks[i + 2]
            if v == "{":
                stack.append((cur, t, ln)); cur = []
            elif v in ("}", "="):
                raise ParseError("bad assignment at line %d" % ln)
            else:
                cur.append((t, v.strip('"'), ln))
            i += 3
        else:
            cur.append((None, t.strip('"'), ln)); i += 1
    if stack:
        raise ParseError("unbalanced open brace")
    return cur


def _keys_under(block):
    out = set()
    for k, v, _ in block:
        if isinstance(v, list):
            out |= _keys_under(v)
        elif k in MIO_EFFICIENCY_KEYS:
            out.add(k)
    return out


def _pb_keys(block):
    keys = set()
    for k, v, _ in block:
        if k == "production_bonus" and isinstance(v, list):
            keys |= _keys_under(v)
    return keys


def scan_source(zip_path):
    """Scan the pinned source archive; return a deterministic source inventory."""
    with zipfile.ZipFile(zip_path) as z:
        names = sorted(n for n in z.namelist() if n.endswith(".txt") and any(
            n.startswith(d) and "/" not in n[len(d):] for d in (ORG_DIR, POLICY_DIR)))
        files = {n: z.read(n) for n in names}
    orgs, policies, candidates, unresolved, file_hashes = {}, {}, [], [], {}
    org_names, policy_names = Counter(), Counter()
    for path in names:
        raw = files[path]
        file_hashes[path] = hashlib.sha256(raw).hexdigest()
        try:
            tree = parse(raw.decode("utf-8-sig"))
        except (ParseError, UnicodeDecodeError) as exc:
            unresolved.append({"path": path, "line": None, "brace_path": [],
                               "reason": "SOURCE_PARSE_FAILED", "detail": str(exc)[:200]})
            continue
        is_org = path.startswith(ORG_DIR)
        claimed = set()
        for name, body, ln in tree:
            if not isinstance(body, list):
                continue
            if is_org:
                org_names[name] += 1
                incl = [v for k, v, _ in body if k == "include"]
                org = {"path": path, "line": ln, "include": incl, "trait_tokens": []}
                for k, b, bl in body:
                    if not isinstance(b, list) or k not in TRAIT_BLOCKS + ("initial_trait",):
                        continue
                    tokens = [v for kk, v, _ in b if kk == "token" and isinstance(v, str)]
                    if k in TRAIT_BLOCKS and len(tokens) == 1 and _IDENT.match(tokens[0]):
                        org["trait_tokens"].append(tokens[0])
                    keys = _pb_keys(b)
                    if not keys:
                        continue
                    if k == "initial_trait":
                        cand = {"kind": "initial_trait", "organization": name, "token": None}
                    elif len(tokens) == 1 and _IDENT.match(tokens[0]):
                        cand = {"kind": "trait", "organization": name, "token": tokens[0]}
                    else:
                        unresolved.append({"path": path, "line": bl, "brace_path": [name, k],
                                           "reason": "TRAIT_TOKEN_NOT_UNIQUE_IDENTIFIER", "detail": None})
                        claimed.add(id(b))
                        continue
                    cand.update(path=path, line=bl, keys=sorted(keys))
                    candidates.append(cand)
                    claimed.add(id(b))
                orgs.setdefault(name, []).append(org)
            else:
                policy_names[name] += 1
                policies.setdefault(name, []).append({"path": path, "line": ln})
                keys = _pb_keys(body)
                if keys:
                    candidates.append({"kind": "policy", "organization": None, "token": name,
                                       "path": path, "line": ln, "keys": sorted(keys)})
                    claimed.add(id(body))
        # every efficiency key not inside a claimed block's production_bonus is unresolved
        for name, body, ln in tree:
            if not isinstance(body, list):
                continue
            for site in _unclaimed(name, body, claimed, is_org):
                unresolved.append({"path": path, "line": site[1], "brace_path": list(site[0]),
                                   "reason": "MIO_STRUCTURE_UNRESOLVED", "detail": None})
    dup_orgs = sorted(n for n, c in org_names.items() if c > 1)
    dup_policies = sorted(n for n, c in policy_names.items() if c > 1)
    # Trait tokens are scoped to one organization block (templates reuse generic
    # tokens); a token repeated inside one block is not an exact identity.
    per_block = Counter((c["organization"], c["token"]) for c in candidates if c["kind"] == "trait")
    block_tokens = Counter((n, t) for n, lst in orgs.items() for o in lst for t in o["trait_tokens"])
    kept = []
    for c in candidates:
        reason = None
        if c["kind"] == "trait" and (per_block[(c["organization"], c["token"])] > 1
                                     or block_tokens[(c["organization"], c["token"])] > 1):
            reason = "DUPLICATE_TRAIT_TOKEN_IN_ORGANIZATION"
        elif c["kind"] == "policy" and c["token"] in dup_policies:
            reason = "DUPLICATE_POLICY_NAME"
        elif c["organization"] in dup_orgs:
            reason = "DUPLICATE_ORGANIZATION_NAME"
        if reason:
            unresolved.append({"path": c["path"], "line": c["line"],
                               "brace_path": [c["organization"] or c["token"]], "reason": reason,
                               "detail": c["token"]})
        else:
            kept.append(c)
    kept.sort(key=lambda c: (c["path"], c["line"]))
    unresolved.sort(key=lambda u: (u["path"], u["line"] or 0, u["reason"]))
    return {"files": file_hashes, "organizations": orgs, "policies": policies,
            "duplicate_organizations": dup_orgs, "candidates": kept, "unresolved_sites": unresolved}


def _unclaimed(name, body, claimed, is_org):
    out = []

    def walk(block, path, inside_claimed_pb):
        for k, v, ln in block:
            if isinstance(v, list):
                claimed_here = id(block) in claimed and k == "production_bonus"
                walk(v, path + [k], inside_claimed_pb or claimed_here)
            elif k in MIO_EFFICIENCY_KEYS and not inside_claimed_pb:
                out.append((tuple(path), ln))
    walk(body, [name], False)
    return out


def _effective_traits(org_name, orgs):
    """Return (sorted tokens, reason) following include chains; None on any ambiguity."""
    seen, tokens, todo = set(), set(), [org_name]
    while todo:
        n = todo.pop()
        if n in seen:
            return None, "INCLUDE_CYCLE"
        seen.add(n)
        defs = orgs.get(n)
        if not defs or len(defs) != 1:
            return None, "INCLUDE_NOT_UNIQUELY_RESOLVED" if n != org_name else "SOURCE_ORGANIZATION_NOT_UNIQUE"
        tokens |= set(defs[0]["trait_tokens"])
        todo.extend(defs[0]["include"])
    return sorted(tokens), "SOURCE_ORGANIZATION_BOUND"


def _save_state(snapshot):
    sec = snapshot.get("mio_industrial_manufacturer_state") if isinstance(snapshot, dict) else None
    if not isinstance(sec, dict):
        return None, None, "SNAPSHOT_MIO_SECTION_MISSING"
    orgs, lines = sec.get("all_serialized_organizations"), sec.get("line_to_manufacturer_binding")
    if (not isinstance(orgs, dict) or orgs.get("presence") != "PRESENT"
            or orgs.get("source_path") != "ENG.production.industrial_organisations"
            or not isinstance(orgs.get("value"), list)):
        return None, None, "SNAPSHOT_MIO_ORGANIZATIONS_MISSING"
    if not isinstance(lines, dict) or lines.get("presence") != "PRESENT" or not isinstance(lines.get("value"), list):
        return None, None, "SNAPSHOT_MIO_LINE_BINDING_MISSING"
    by_id = {}
    for o in orgs["value"]:
        nid = o.get("numeric_save_id") if isinstance(o, dict) else None
        ident, unlocked = (o.get("source_organization_identity"), o.get("unlocked_traits")) if isinstance(
            o, dict) else (None, None)
        allowed = o.get("allowed_policies") if isinstance(o, dict) else None
        if (type(nid) is not int or nid in by_id or not isinstance(ident, str) or not ident
                or not isinstance(unlocked, list) or any(not isinstance(t, str) or not t for t in unlocked)
                or not isinstance(allowed, list) or any(not isinstance(p, str) for p in allowed)):
            return None, None, "SNAPSHOT_MIO_ORGANIZATION_MALFORMED"
        by_id[nid] = o
    if len({o["source_organization_identity"] for o in by_id.values()}) != len(by_id):
        return None, None, "SNAPSHOT_MIO_ORGANIZATION_MALFORMED"
    line_map = {}
    for b in lines["value"]:
        if not isinstance(b, dict) or type(b.get("line_id")) is not int or type(b.get("manufacturer_numeric_id")) is not int:
            return None, None, "SNAPSHOT_MIO_LINE_BINDING_MALFORMED"
        org = by_id.get(b["manufacturer_numeric_id"])
        ok = org is not None and org["source_organization_identity"] == b.get("source_organization_identity")
        line_map.setdefault(b["manufacturer_numeric_id"], []).append(
            {"line_id": b["line_id"], "binding_status": "EXACT_NUMERIC_AND_TEXTUAL" if ok else "UNRESOLVED"})
    return by_id, line_map, "MIO_STATE_INDEXED"


def build_mio_identity(source, snapshot):
    by_id, line_map, state_reason = _save_state(snapshot)
    cands = source["candidates"]
    unresolved_by_name = {}
    for u in source["unresolved_sites"]:
        if u["brace_path"]:
            unresolved_by_name.setdefault(u["brace_path"][0], []).append(u)
    org_rows, instances = [], []
    for nid in sorted(by_id or {}):
        o = by_id[nid]
        ident = o["source_organization_identity"]
        eff, bind_reason = _effective_traits(ident, source["organizations"])
        unlocked = set(o["unlocked_traits"])
        lines = sorted(line_map.get(nid, []), key=lambda l: l["line_id"])
        unmatched = sorted(unlocked - set(eff)) if eff is not None else sorted(unlocked)
        org_rows.append({"numeric_save_id": nid, "source_organization_identity": ident,
                         "source_binding": "BOUND" if eff is not None else "UNRESOLVED",
                         "source_binding_reason": bind_reason, "lines": lines,
                         "unlocked_tokens_not_in_bound_source": unmatched,
                         "selected_policies": "UNRESOLVED", "initial_traits": "UNRESOLVED"})
        base = {"numeric_save_id": nid, "source_organization_identity": ident,
                "line_ids": [l["line_id"] for l in lines if l["binding_status"] != "UNRESOLVED"],
                "activation": "UNRESOLVED", "applicability": "UNRESOLVED"}

        def add(kind, token, keys, path, line, status, reason):
            instances.append(dict(base, kind=kind, token=token, keys=keys, source_path=path,
                                  source_line=line, identity_status=status, identity_reason=reason))
        if eff is None:
            continue
        chain, todo = set(), [ident]
        while todo:
            n = todo.pop()
            if n not in chain:
                chain.add(n); todo.extend(source["organizations"][n][0]["include"])
        chain_traits = [c for c in cands if c["kind"] == "trait" and c["organization"] in chain]
        tok_count = Counter(c["token"] for c in chain_traits)
        for c in chain_traits:
            if tok_count[c["token"]] > 1:
                st, why = "UNRESOLVED", "TOKEN_NOT_UNIQUE_IN_INCLUDE_CHAIN"
            elif c["token"] in unlocked:
                st, why = UNLOCKED, "EXACT_TOKEN_IN_SERIALIZED_UNLOCKED_TRAITS"
            else:
                st, why = "UNRESOLVED", "TOKEN_NOT_IN_UNLOCKED_TRAITS_COMPLETENESS_UNATTESTED"
            add("trait", c["token"], c["keys"], c["path"], c["line"], st, why)
        for c in cands:
            if c["kind"] == "initial_trait" and c["organization"] in chain:
                add("initial_trait", None, c["keys"], c["path"], c["line"],
                    "UNRESOLVED", "INITIAL_TRAIT_SERIALIZATION_ABSENT")
            elif c["kind"] == "policy" and c["token"] in o["allowed_policies"]:
                add("policy", c["token"], c["keys"], c["path"], c["line"],
                    "UNRESOLVED", "SELECTED_POLICY_SERIALIZATION_ABSENT")
        for name in sorted(chain | set(o["allowed_policies"])):
            for u in unresolved_by_name.get(name, []):
                add("unresolved_source_site", name, [], u["path"], u["line"] or 0,
                    "UNRESOLVED", "SOURCE_SITE_" + u["reason"])
    instances.sort(key=lambda r: (r["numeric_save_id"], r["kind"], r["token"] or "", r["source_line"]))
    return {
        "classification": CLASSIFICATION,
        "source_files_sha256": source["files"],
        "snapshot_sha256": snapshot.get("canonical_snapshot_sha256") if isinstance(snapshot, dict) else None,
        "efficiency_keys": sorted(MIO_EFFICIENCY_KEYS),
        "line_scoped_keys_not_country_factory_efficiency": True,
        "mio_state_indexed": by_id is not None,
        "mio_state_reason": state_reason,
        "unlock_list_completeness_attested": False,
        "selected_policy_serialization": "ABSENT_UNRESOLVED",
        "source_candidate_count": len(cands),
        "source_candidate_kind_counts": dict(sorted(Counter(c["kind"] for c in cands).items())),
        "source_candidates": cands,
        "unresolved_source_sites": source["unresolved_sites"],
        "organizations": org_rows,
        "instances": instances,
        "instance_status_counts": dict(sorted(Counter(i["identity_status"] for i in instances).items())),
        "instance_reason_counts": dict(sorted(Counter(i["identity_reason"] for i in instances).items())),
        "unlocked_candidate_tokens": sorted({i["token"] for i in instances if i["identity_status"] == UNLOCKED}),
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }
