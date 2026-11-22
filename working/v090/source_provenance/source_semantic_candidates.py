"""Conservative token-level source assignment candidates, NOT game applicability.

Only lexical key = scalar patterns and enclosing named braces are recognized.
Effects, triggers, scripted modifiers and game applicability remain unresolved.
"""
import re

TOKEN = re.compile(r'[A-Za-z_][A-Za-z_0-9.:-]*|[+-]?(?:\\d+(?:\\.\\d*)?|\\.\\d+)(?:[eE][+-]?\\d+)?|[{}=]|\\S')
NUMBER = re.compile(r'[+-]?(?:\\d+(?:\\.\\d*)?|\\.\\d+)(?:[eE][+-]?\\d+)?\\Z')


def tokenize(lines):
    tokens = []
    malformed = False
    for line_no, line in enumerate(lines, 1):
        code = list(line)
        quote = escape = False
        for i, c in enumerate(line):
            if quote:
                code[i] = ' '
                if escape:
                    escape = False
                elif c == '\\':
                    escape = True
                elif c == '"':
                    quote = False
            elif c == '"':
                quote = True
                code[i] = ' '
            elif c == '#':
                code[i:] = ' ' * (len(line) - i)
                break
        malformed |= quote
        for m in TOKEN.finditer(''.join(code)):
            tokens.append((m.group(), line_no, m.start()))
    return tokens, malformed


def candidates(lines, keys):
    """Token-aligned key sites, never authoritative modifier applicability."""
    tokens, malformed = tokenize(lines)
    stack, result = [], []
    for i, (value, line, column) in enumerate(tokens):
        if value == '{':
            name = tokens[i-2][0] if i >= 2 and tokens[i-1][0] == '=' and re.fullmatch(r'[A-Za-z_][A-Za-z_0-9.:-]*', tokens[i-2][0]) else None
            stack.append({'name': name, 'opening_line': line})
        elif value == '}':
            if stack:
                stack.pop()
            else:
                malformed = True
        elif value in keys:
            equals = i + 1 < len(tokens) and tokens[i+1][0] == '='
            rhs = tokens[i+2][0] if equals and i+2 < len(tokens) else None
            numeric = rhs is not None and NUMBER.fullmatch(rhs) is not None
            after = tokens[i+3][0] if numeric and i+3 < len(tokens) else None
            boundary = after is None or after == '}' or (i+4 < len(tokens) and tokens[i+4][0] == '=')
            result.append({'line': line, 'column': column, 'key': value,
                           'rhs_token': rhs if equals else None,
                           'scalar_literal': rhs if numeric and boundary else None,
                           'syntax_status': ('SCALAR_LITERAL_CANDIDATE' if numeric and boundary else
                                             'NONSCALAR_OR_AMBIGUOUS_ASSIGNMENT' if equals else 'NOT_ASSIGNMENT'),
                           'enclosing_blocks': [dict(s) for s in stack]})
    if stack:
        malformed = True
    if malformed:
        for row in result:
            row['syntax_status'] = 'MALFORMED_SOURCE'
            row['scalar_literal'] = None
    return result
