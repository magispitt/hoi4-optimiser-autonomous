"""Non-authoritative first-stage reconstruction of the missing Chat 3 source catalogue."""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path
from source_scope_context import annotate_scope
from source_semantic_candidates import candidates

PINNED = "f5cda349e661ab608534f15723ecc591d890873d3221a35092412c8c52cdb845"
KEYS = ("production_factory_max_efficiency_factor", "production_factory_efficiency_gain_factor", "production_factory_start_efficiency_factor")
MATCH = re.compile(r"(?<![a-zA-Z0-9_])(?:" + "|".join(KEYS) + r")(?![a-zA-Z0-9_])")
ASSIGNMENT = re.compile(r"^\s*(" + "|".join(KEYS) + r")\s*=")
INLINE_ASSIGNMENT = re.compile(r"\{\s*(" + "|".join(KEYS) + r")\s*=")

def strip_comment(line):
    """Remove # comments outside quoted strings, preserving escaped quotes."""
    quoted, escaped = False, False
    for i, char in enumerate(line):
        if escaped:
            escaped = False
        elif char == "\\" and quoted:
            escaped = True
        elif char == '"':
            quoted = not quoted
        elif char == "#" and not quoted:
            return line[:i]
    return line


def mask_quoted_strings(line):
    """Mask double-quoted strings without altering brace positions."""
    result, quoted, escaped = [], False, False
    for char in line:
        if escaped:
            result.append(" ")
            escaped = False
        elif quoted and char == "\\":
            result.append(" ")
            escaped = True
        elif char == '"':
            result.append(" ")
            quoted = not quoted
        else:
            result.append(" " if quoted else char)
            if char == '"':
                quoted = True
    return "".join(result)


def rebuild(path, expected=PINNED):
    data = Path(path).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected:
        raise ValueError("pinned source ZIP SHA mismatch")
    rows, seen, count = [], set(), 0
    with zipfile.ZipFile(path) as z:
        for item in sorted(z.infolist(), key=lambda x: x.filename):
            name = item.filename.replace("\\", "/")
            if name.startswith("/") or ".." in name.split("/") or name in seen:
                raise ValueError("unsafe or duplicate ZIP member")
            seen.add(name)
            if item.is_dir() or not name.lower().endswith((".txt", ".lua")):
                continue
            count += 1
            raw = z.read(item)
            filehash = hashlib.sha256(raw).hexdigest()
            lines = raw.decode("utf-8-sig", errors="replace").splitlines()
            contexts = {row["line"]: row for row in annotate_scope(lines, MATCH)}
            semantic = {}
            for candidate in candidates(lines, set(KEYS)):
                semantic.setdefault(candidate["line"], []).append(candidate)
            for line_no, line in enumerate(lines, 1):
                keys = sorted(set(MATCH.findall(line)))
                if keys:
                    code_line = strip_comment(line)
                    assignment = ASSIGNMENT.match(mask_quoted_strings(code_line))
                    inline = INLINE_ASSIGNMENT.search(mask_quoted_strings(code_line))
                    rows.append(dict(path=name, sha256=filehash, line=line_no, keys=keys, text=line,
                                     syntax_candidate_key=assignment.group(1) if assignment else None,
                                     inline_brace_candidate_key=inline.group(1) if inline else None,
                                     scope_hints=contexts[line_no]["scope_hints"],
                                     scope_hint_status=contexts[line_no]["scope_hint_status"],
                                     token_assignment_candidates=semantic.get(line_no, [])))
    return dict(classification="NON_AUTHORITATIVE_LEXICAL_CENSUS", source_sha256=digest,
                files_scanned=count, matching_lines=len(rows), rows=rows,
                ast_proven=False, source_applicability_proven=False,
                factory_efficiency_execution_authorized=False)

if __name__ == "__main__":
    result = rebuild(sys.argv[1])
    Path(sys.argv[2]).write_text(json.dumps(result, indent=2) + "\n")
