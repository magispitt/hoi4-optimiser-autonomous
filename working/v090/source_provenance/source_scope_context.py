"""Conservative source-scope hints for lexical modifier occurrences.

This is not a Paradox script parser. No scope hint establishes executable
applicability or authorizes any game-mechanics computation.
"""
import re

SCOPE_NAME = re.compile(r'([A-Za-z_][A-Za-z0-9_.:-]*)\s*=\s*$')


def mask_code(line):
    """Preserve positions while blanking strings and trailing comments."""
    out = list(line)
    quoted = escaped = False
    for i, c in enumerate(line):
        if quoted:
            out[i] = ' '
            if escaped:
                escaped = False
            elif c == '\\':
                escaped = True
            elif c == '"':
                quoted = False
        elif c == '"':
            quoted = True
            out[i] = ' '
        elif c == '#':
            out[i:] = ' ' * (len(line) - i)
            break
    return ''.join(out), quoted


def annotate_scope(lines, key_pattern):
    """Return one non-authoritative context record per matching source line.

    Ambiguous scopes are retained as null labels. A malformed/unbalanced
    source is explicitly marked, not silently repaired.
    """
    stack, rows = [], []
    prefix = ''
    malformed = False
    for number, line in enumerate(lines, 1):
        code, unterminated_quote = mask_code(line)
        if unterminated_quote:
            malformed = True
        matches = list(key_pattern.finditer(line))
        positions = [m.start() for m in matches]
        snapshots = {}
        for i, c in enumerate(code):
            if i in positions:
                snapshots[i] = [dict(s) for s in stack]
            if c == '{':
                match = SCOPE_NAME.search(prefix)
                stack.append({'name': match.group(1) if match else None,
                              'opening_line': number})
                prefix = ''
            elif c == '}':
                if stack:
                    stack.pop()
                else:
                    malformed = True
                prefix = ''
            elif c in ';\n':
                prefix = ''
            else:
                prefix += c
                if len(prefix) > 512:
                    prefix = prefix[-512:]
        if positions:
            active = [p for p in positions if code[p:p+1] != ' ']
            rows.append({'line': number,
                         'scope_hints': snapshots.get(active[0]) if active else None,
                         'scope_hint_status': 'LEXICAL_ONLY' if not active else 'UNVERIFIED_BRACE_CONTEXT'})
        prefix += ' '
    if stack:
        malformed = True
    if malformed:
        for row in rows:
            row['scope_hint_status'] = 'MALFORMED_OR_UNBALANCED_SOURCE'
    return rows
