"""A021: fail-closed static-modifier domain owner for the contributor coverage matrix.

Every pinned-source ``common/modifiers`` container carrying a factory-efficiency
cap/gain/start key is classified from the pinned source and the accepted pre-turn
snapshot's difficulty fields (``difficulty_rules_dlc``).

How a static modifier is applied is taken ONLY from source text:

* A container whose name is the ``modifier = <name>`` of a ``difficulty_setting`` block in the
  digest-recorded ``common/difficulty_settings`` source is SETTING-SCOPED. The block names its
  ``key`` and ``countries``. When an ENG-scoped setting exists and the accepted snapshot's
  ``global difficulty_settings`` is attested PRESENT as an empty list, no setting of any kind is
  serialized, so no ENG-scoped setting can be selected: NOT_SELECTED_EMPTY_DIFFICULTY_SETTINGS
  (inactive). A non-empty list is UNRESOLVED (its entry format is undocumented here).
* Every other container (notably ``diff_<level>_player``) has NO source-defined application rule:
  the pinned source only gives display names (localisation) and no table from the snapshot's
  ``difficulty`` value (e.g. ``normal``) to a modifier, nor the player-country scope. The observed
  value is recorded for information but never used to classify. UNRESOLVED.

Results are presence/selection diagnostics only; magnitude, scope inside the engine and the
authoritative modifier ledger stay untouched (null).
"""
import hashlib
import re
import zipfile
from collections import Counter
from copy import deepcopy

CLASSIFICATION = "NON_AUTHORITATIVE_STATIC_MODIFIER_STATE"
ROLE_CLASSIFICATION = "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS"
DOMAIN = "common/modifiers"
SETTINGS_PATH = "common/difficulty_settings/00_difficulty.txt"
SETTINGS_SOURCE_PATH = "global difficulty_settings"
DIFFICULTY_SOURCE_PATH = "global difficulty"
_TOKEN = re.compile(r'"[^"\n]*"|[{}=]|[^\s{}=#"]+')


def _strip_comment(line):
    out, quoted = [], False
    for ch in line:
        if ch == '"':
            quoted = not quoted
        if ch == "#" and not quoted:
            break
        out.append(ch)
    return "".join(out)


def _tokens(text):
    toks = []
    for line in text.splitlines():
        toks.extend(_TOKEN.findall(_strip_comment(line)))
    return toks


def container_name_matches(text, name, opening_line):
    """True only if the line is exactly ``<name> = {`` at brace depth 0 of the file."""
    lines = text.splitlines()
    if type(opening_line) is not int or not 1 <= opening_line <= len(lines):
        return False
    depth = 0
    for n in range(opening_line - 1):
        for t in _tokens(lines[n]):
            depth += (t == "{") - (t == "}")
    return depth == 0 and _tokens(lines[opening_line - 1])[:3] == [name, "=", "{"]


def parse_difficulty_settings(text):
    """Return {modifier: [{"key", "countries"}]} from ``difficulty_settings = { difficulty_setting = {...} }``.

    Raises ValueError unless every difficulty_setting has exactly one key, one modifier and one
    countries list, and the braces balance."""
    toks = _tokens(text)
    if toks[:3] != ["difficulty_settings", "=", "{"]:
        raise ValueError("not a difficulty_settings file")
    out, depth, cur, i = {}, 0, None, 0
    while i < len(toks):
        t = toks[i]
        if t == "{":
            depth += 1
            if depth == 2:
                if toks[i - 2:i] != ["difficulty_setting", "="]:
                    raise ValueError("unexpected block")
                cur = {"key": [], "modifier": [], "countries": []}
        elif t == "}":
            if depth == 2:
                if any(len(cur[f]) != 1 for f in ("key", "modifier", "countries")):
                    raise ValueError("difficulty_setting without unique key/modifier/countries")
                out.setdefault(cur["modifier"][0], []).append(
                    {"key": cur["key"][0].strip('"'), "countries": sorted(cur["countries"][0])})
                cur = None
            depth -= 1
            if depth < 0:
                raise ValueError("unbalanced")
        elif depth == 2 and toks[i + 1:i + 2] == ["="] and t in ("key", "modifier"):
            cur[t].append(toks[i + 2])
            i += 2
        elif depth == 2 and toks[i:i + 3] == ["countries", "=", "{"]:
            j, names = i + 3, []
            while j < len(toks) and toks[j] != "}":
                names.append(toks[j]); j += 1
            cur["countries"].append(names)
            i = j
        i += 1
    if depth != 0:
        raise ValueError("unbalanced")
    return out


def _difficulty_state(snapshot):
    """Return (settings_list | None, difficulty | None, reason)."""
    block = snapshot.get("difficulty_rules_dlc") if isinstance(snapshot, dict) else None
    if not isinstance(block, dict):
        return None, None, "SNAPSHOT_DIFFICULTY_BLOCK_MISSING"
    diff = block.get("difficulty")
    difficulty = (diff.get("value") if isinstance(diff, dict) and diff.get("presence") == "PRESENT"
                  and diff.get("source_path") == DIFFICULTY_SOURCE_PATH and isinstance(diff.get("value"), str)
                  else None)
    st = block.get("difficulty_settings")
    if (not isinstance(st, dict) or st.get("presence") != "PRESENT"
            or st.get("source_path") != SETTINGS_SOURCE_PATH or not isinstance(st.get("value"), list)):
        return None, difficulty, "SNAPSHOT_DIFFICULTY_SETTINGS_MISSING_OR_UNATTESTED"
    return st["value"], difficulty, None


def build_static_modifier_state(roles, snapshot, read_source):
    """read_source(path) -> bytes of the pinned source file (or None if unavailable)."""
    if (not isinstance(roles, dict) or roles.get("classification") != ROLE_CLASSIFICATION
            or roles.get("source_applicability_proven") is not False
            or roles.get("factory_efficiency_execution_authorized") is not False):
        raise ValueError("requires fail-closed source role diagnostics")
    settings_list, difficulty, state_reason = _difficulty_state(snapshot)
    raw = read_source(SETTINGS_PATH)
    setting_map, settings_digest, settings_reason = {}, None, None
    if raw is None:
        settings_reason = "DIFFICULTY_SETTINGS_SOURCE_UNAVAILABLE"
    else:
        settings_digest = hashlib.sha256(raw).hexdigest()
        try:
            setting_map = parse_difficulty_settings(raw.decode("utf-8", "replace"))
        except ValueError:
            settings_reason = "DIFFICULTY_SETTINGS_SOURCE_UNPARSEABLE"
    rows, seen = [], set()
    for role in roles["rows"]:
        if role.get("source_domain") != DOMAIN:
            continue
        key = (role["path"], tuple(b["opening_line"] for b in role["brace_path"]))
        if key in seen:
            raise ValueError("duplicate source container")
        seen.add(key)
        name, reason = None, None
        if len(role["brace_path"]) != 1:
            reason = "CONTAINER_NOT_A_TOP_LEVEL_STATIC_MODIFIER"
        else:
            data = read_source(role["path"])
            if data is None:
                reason = "SOURCE_FILE_UNAVAILABLE"
            elif hashlib.sha256(data).hexdigest() != role.get("file_sha256"):
                reason = "SOURCE_FILE_DIGEST_MISMATCH"
            elif not container_name_matches(data.decode("utf-8", "replace"), role["brace_path"][0].get("name"),
                                            role["brace_path"][0]["opening_line"]):
                reason = "OPENING_LINE_IS_NOT_THE_NAMED_TOP_LEVEL_CONTAINER"
            else:
                name = role["brace_path"][0]["name"]
        eng_keys = []
        if name is None:
            status, why = "UNRESOLVED", reason
        elif settings_reason is not None:
            status, why = "UNRESOLVED", settings_reason
        elif name not in setting_map:
            status, why = "UNRESOLVED", "NO_SOURCE_DEFINED_APPLICATION_RULE"
        else:
            eng_keys = sorted(s["key"] for s in setting_map[name] if "ENG" in s["countries"])
            if not eng_keys:
                status, why = "UNRESOLVED", "NO_ENG_SCOPED_DIFFICULTY_SETTING_FOR_MODIFIER"
            elif settings_list is None:
                status, why = "UNRESOLVED", state_reason
            elif settings_list == []:
                status, why = "NOT_SELECTED_EMPTY_DIFFICULTY_SETTINGS", "EMPTY_SERIALIZED_DIFFICULTY_SETTINGS_LIST"
            else:
                status, why = "UNRESOLVED", "NON_EMPTY_DIFFICULTY_SETTINGS_ENTRY_FORMAT_UNDOCUMENTED"
        row = deepcopy(role)
        row.update(modifier_name=name, application_status=status, application_reason=why,
                   eng_scoped_setting_keys=eng_keys, applicability="UNRESOLVED")
        rows.append(row)
    return {
        "classification": CLASSIFICATION,
        "source_sha256": roles.get("source_sha256"),
        "snapshot_sha256": snapshot.get("canonical_snapshot_sha256") if isinstance(snapshot, dict) else None,
        "difficulty_settings_source_path": SETTINGS_PATH,
        "difficulty_settings_source_file_sha256": settings_digest,
        "snapshot_difficulty_settings": settings_list,
        "snapshot_difficulty_observed_not_used_for_classification": difficulty,
        "rows": rows,
        "application_status_counts": dict(sorted(Counter(r["application_status"] for r in rows).items())),
        "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "authoritative_modifier_ledger": None,
    }


def zip_reader(zip_path):
    zf = zipfile.ZipFile(zip_path)
    names = set(zf.namelist())

    def read(path):
        return zf.read(path) if path in names else None
    return read
