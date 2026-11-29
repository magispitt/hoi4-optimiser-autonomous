"""Read-only Clausewitz-text reader for the planning-approximation track.

PLANNING_APPROXIMATION tooling only. Never exactness evidence.

Tokenisation is delegated, by import and without modification, to the existing
owner tokenizer ``working/v090/source_provenance/source_semantic_candidates.py``.
That tokenizer blanks quoted strings, so this module first replaces each quoted
string with a placeholder identifier (``__q<n>__``) and restores the original
text after parsing. It then builds a nested structure from the token stream.

Parsed block = list of entries. Each entry is a dict:
  {"key": str, "op": "=", "<", ">", "<=", ">=", "value": scalar str | block list, "line": int}
or, for bare list items inside a block (``{ A B }``),
  {"key": None, "op": None, "value": str, "line": int}.

Anything that cannot be parsed is reported in ``errors``; nothing is silently skipped.
"""
from __future__ import annotations

import importlib.util
import re
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PINNED_ZIP = REPO_ROOT / "baseline" / "v089" / "project" / "HOI4 basic information.zip"
_TOKENIZER_PATH = REPO_ROOT / "working" / "v090" / "source_provenance" / "source_semantic_candidates.py"

_spec = importlib.util.spec_from_file_location("_approx_source_semantic_candidates", _TOKENIZER_PATH)
_tok = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_tok)
tokenize = _tok.tokenize

IDENT = re.compile(r"[A-Za-z_][A-Za-z_0-9.:-]*\Z")
_DATE_HEAD = re.compile(r"\d+\.\d+\Z")
_DATE_TAIL = re.compile(r"\.\d+\Z")


def merge_date_tokens(tokens):
    """Re-join Clausewitz dates (``1939.1.1``) that the owner tokenizer splits into
    ``1939.1`` + ``.1``. Only directly adjacent fragments on the same line are joined."""
    out = []
    for tok in tokens:
        if out and _DATE_TAIL.match(tok[0]):
            prev = out[-1]
            if (_DATE_HEAD.match(prev[0]) and prev[1] == tok[1]
                    and prev[2] + len(prev[0]) == tok[2]):
                out[-1] = (prev[0] + tok[0], prev[1], prev[2])
                continue
        out.append(tok)
    return out
_PLACEHOLDER = re.compile(r"__q(\d+)__\Z")


def _protect_quotes(text):
    """Replace quoted strings (outside comments) by placeholders; return lines, strings, unterminated."""
    strings = []
    out_lines = []
    unterminated = False
    for line in text.splitlines():
        out = []
        i = 0
        n = len(line)
        while i < n:
            c = line[i]
            if c == "#":
                out.append(line[i:])
                break
            if c == '"':
                j = i + 1
                buf = []
                escape = False
                closed = False
                while j < n:
                    d = line[j]
                    if escape:
                        buf.append(d)
                        escape = False
                    elif d == "\\":
                        escape = True
                    elif d == '"':
                        closed = True
                        break
                    else:
                        buf.append(d)
                    j += 1
                if not closed:
                    unterminated = True
                    out.append(line[i:])
                    break
                out.append(f" __q{len(strings)}__ ")
                strings.append("".join(buf))
                i = j + 1
                continue
            out.append(c)
            i += 1
        out_lines.append("".join(out))
    return out_lines, strings, unterminated


def parse_text(text):
    """Parse Clausewitz text. Returns (block, errors)."""
    lines, strings, unterminated = _protect_quotes(text)
    tokens, malformed = tokenize(lines)
    tokens = merge_date_tokens(tokens)
    errors = []
    if unterminated or malformed:
        errors.append({"line": None, "error": "UNTERMINATED_QUOTED_STRING"})

    def scalar(tok):
        m = _PLACEHOLDER.match(tok)
        return strings[int(m.group(1))] if m else tok

    root = []
    stack = [root]
    i = 0
    n = len(tokens)
    while i < n:
        value, line, _ = tokens[i]
        if value == "}":
            if len(stack) == 1:
                errors.append({"line": line, "error": "UNBALANCED_CLOSING_BRACE"})
            else:
                stack.pop()
            i += 1
            continue
        if value == "{":
            # anonymous block as list item
            block = []
            stack[-1].append({"key": None, "op": None, "value": block, "line": line})
            stack.append(block)
            i += 1
            continue
        key = value
        if key == "@" and i + 1 < n and IDENT.match(tokens[i + 1][0]):
            key = "@" + tokens[i + 1][0]
            i += 1
        # operator?
        op = None
        j = i + 1
        if j < n and tokens[j][0] in ("=", "<", ">"):
            op = tokens[j][0]
            j += 1
            if op in ("<", ">") and j < n and tokens[j][0] == "=":
                op += "="
                j += 1
        if op is None:
            stack[-1].append({"key": None, "op": None, "value": scalar(key), "line": line})
            i += 1
            continue
        if j >= n:
            errors.append({"line": line, "error": f"MISSING_VALUE_AFTER_{key}"})
            break
        rhs = tokens[j][0]
        if rhs == "{":
            block = []
            stack[-1].append({"key": scalar(key), "op": op, "value": block, "line": line})
            stack.append(block)
            i = j + 1
            continue
        if rhs in ("}", "="):
            errors.append({"line": line, "error": f"MISSING_VALUE_AFTER_{key}"})
            i = j
            continue
        if rhs == "@" and j + 1 < n and IDENT.match(tokens[j + 1][0]):
            rhs = "@" + tokens[j + 1][0]
            j += 1
        stack[-1].append({"key": scalar(key), "op": op, "value": scalar(rhs), "line": line})
        i = j + 1
    if len(stack) > 1:
        errors.append({"line": None, "error": f"UNCLOSED_BLOCKS_{len(stack) - 1}"})
    return root, errors


def entries(block, key):
    return [e for e in block if e["key"] == key]


def first_scalar(block, key):
    for e in block:
        if e["key"] == key and isinstance(e["value"], str):
            return e["value"]
    return None


def walk(block, path=()):
    """Yield (path_of_keys, entry) for every entry, depth-first."""
    for e in block:
        yield path, e
        if isinstance(e["value"], list):
            yield from walk(e["value"], path + (e["key"],))


def open_pinned(path=None):
    return zipfile.ZipFile(path or PINNED_ZIP)


def read_member(zf, name):
    return zf.read(name).decode("utf-8-sig", errors="replace")
