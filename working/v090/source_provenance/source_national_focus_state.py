"""A020: fail-closed national-focus domain owner for the contributor coverage matrix.

Every pinned-source ``common/national_focus`` container carrying a factory-efficiency
cap/gain/start key is joined, by exact focus id, to the accepted pre-turn snapshot's
``dynamic_conditional_state.focus_state`` (source path ``ENG.focus``).

The focus id is read from the pinned source file itself (digest-checked against the
role row): the unique ``id = <token>`` at depth 1 of the ``focus = { ... }`` block
whose opening line is the container's ``focus`` brace. Anything else is UNRESOLVED.

Statuses (completion presence only; the focus reward's own conditions, scope and
magnitude are never evaluated, and the authoritative modifier ledger stays null):

* COMPLETED_EXACT_ID_MATCH: the exact id equals the snapshot's ``completed`` value
  (a string, or a list of strings if a snapshot ever serializes one).
* UNRESOLVED: every other case. The snapshot's single ``completed`` value is not
  attested to be the complete completed-focus set, so absence from it is never read
  as "not completed", and an id equal to ``current`` (in progress) is not promoted
  either, because the engine's handling of in-progress focuses is not documented in
  this repository. No path to NOT_COMPLETED exists until an independent source
  proves completed-set completeness.
"""
import hashlib
import re
import zipfile
from collections import Counter
from copy import deepcopy

CLASSIFICATION = "NON_AUTHORITATIVE_NATIONAL_FOCUS_STATE"
ROLE_CLASSIFICATION = "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS"
DOMAIN = "common/national_focus"
FOCUS_SOURCE_PATH = "ENG.focus"
_TOKEN = re.compile(r'"[^"\n]*"|[{}=]|[^\s{}=#"]+')
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_.\-]*\Z")


def _strip_comment(line):
    out, quoted = [], False
    for ch in line:
        if ch == '"':
            quoted = not quoted
        if ch == "#" and not quoted:
            break
        out.append(ch)
    return "".join(out)


def read_focus_id(text, opening_line):
    """Return (focus_id, reason). reason is None on success."""
    lines = text.splitlines()
    if type(opening_line) is not int or not 1 <= opening_line <= len(lines):
        return None, "OPENING_LINE_OUT_OF_RANGE"
    toks = []
    for n in range(opening_line - 1, len(lines)):
        toks.extend(_TOKEN.findall(_strip_comment(lines[n])))
        if n == opening_line - 1 and toks[:3] != ["focus", "=", "{"]:
            return None, "OPENING_LINE_IS_NOT_FOCUS_BLOCK"
    depth, ids, i = 0, [], 0
    while i < len(toks):
        t = toks[i]
        if t == "{":
            depth += 1
        elif t == "}":
            depth -= 1
            if depth == 0:
                break
        elif depth == 1 and t == "id" and toks[i + 1:i + 2] == ["="] and i + 2 < len(toks):
            ids.append(toks[i + 2])
        i += 1
    if depth != 0:
        return None, "FOCUS_BLOCK_UNBALANCED"
    if len(ids) != 1:
        return None, "FOCUS_ID_NOT_UNIQUE_AT_BLOCK_DEPTH"
    if not _IDENT.match(ids[0]):
        return None, "FOCUS_ID_NOT_A_PLAIN_TOKEN"
    return ids[0], None


def _focus_state(snapshot):
    """Return (completed ids set | None, current | None, reason)."""
    dyn = snapshot.get("dynamic_conditional_state") if isinstance(snapshot, dict) else None
    field = dyn.get("focus_state") if isinstance(dyn, dict) else None
    if (not isinstance(field, dict) or field.get("presence") != "PRESENT"
            or field.get("source_path") != FOCUS_SOURCE_PATH or not isinstance(field.get("value"), dict)):
        return None, None, "SNAPSHOT_FOCUS_STATE_MISSING_OR_UNATTESTED"
    value = field["value"]
    completed = value.get("completed")
    if isinstance(completed, str) and completed:
        done = {completed}
    elif isinstance(completed, list) and all(isinstance(c, str) and c for c in completed):
        done = set(completed)
    else:
        return None, None, "SNAPSHOT_COMPLETED_FOCUS_VALUE_MALFORMED"
    current = value.get("current")
    return done, current if isinstance(current, str) and current else None, None


def build_national_focus_state(roles, snapshot, read_source):
    """read_source(path) -> bytes of the pinned source file (or None if unavailable)."""
    if (not isinstance(roles, dict) or roles.get("classification") != ROLE_CLASSIFICATION
            or roles.get("source_applicability_proven") is not False
            or roles.get("factory_efficiency_execution_authorized") is not False):
        raise ValueError("requires fail-closed source role diagnostics")
    done, current, state_reason = _focus_state(snapshot)
    rows, seen = [], set()
    for role in roles["rows"]:
        if role.get("source_domain") != DOMAIN:
            continue
        key = (role["path"], tuple(b["opening_line"] for b in role["brace_path"]))
        if key in seen:
            raise ValueError("duplicate source container")
        seen.add(key)
        focus_scopes = [b for b in role["brace_path"] if b.get("name") == "focus"]
        focus_id, reason = None, None
        if len(focus_scopes) != 1:
            reason = "CONTAINER_NOT_INSIDE_EXACTLY_ONE_FOCUS_BLOCK"
        else:
            data = read_source(role["path"])
            if data is None:
                reason = "SOURCE_FILE_UNAVAILABLE"
            elif hashlib.sha256(data).hexdigest() != role.get("file_sha256"):
                reason = "SOURCE_FILE_DIGEST_MISMATCH"
            else:
                focus_id, reason = read_focus_id(data.decode("utf-8", "replace"), focus_scopes[0]["opening_line"])
        if focus_id is None:
            status, why = "UNRESOLVED", reason
        elif done is None:
            status, why = "UNRESOLVED", state_reason
        elif focus_id in done:
            status, why = "COMPLETED_EXACT_ID_MATCH", "EXACT_ID_IN_SNAPSHOT_COMPLETED_VALUE"
        elif focus_id == current:
            status, why = "UNRESOLVED", "CURRENT_FOCUS_IN_PROGRESS_COMPLETION_NOT_PROVEN"
        else:
            status, why = "UNRESOLVED", "ABSENT_FROM_SINGLE_VALUE_COMPLETED_FIELD_COMPLETENESS_NOT_ATTESTED"
        row = deepcopy(role)
        row.update(focus_id=focus_id, completion_status=status, completion_reason=why,
                   reward_conditions="UNRESOLVED", applicability="UNRESOLVED")
        rows.append(row)
    return {
        "classification": CLASSIFICATION,
        "source_sha256": roles.get("source_sha256"),
        "snapshot_sha256": snapshot.get("canonical_snapshot_sha256") if isinstance(snapshot, dict) else None,
        "snapshot_focus_state_attested": done is not None,
        "snapshot_completed_focus_ids": sorted(done) if done is not None else None,
        "snapshot_current_focus": current,
        "completed_set_completeness_attested": False,
        "rows": rows,
        "completion_status_counts": dict(sorted(Counter(r["completion_status"] for r in rows).items())),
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
