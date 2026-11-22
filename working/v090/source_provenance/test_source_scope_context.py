import re
from source_scope_context import annotate_scope

KEY = re.compile(r'production_factory_max_efficiency_factor')


def test_multiline_scope_and_inline_braces():
    lines = ['ideas = {', ' country = {', '  modifier = { production_factory_max_efficiency_factor = 0.2 }', ' }', '}']
    rows = annotate_scope(lines, KEY)
    assert len(rows) == 1
    assert [s['name'] for s in rows[0]['scope_hints']] == ['ideas', 'country', 'modifier']
    assert [s['opening_line'] for s in rows[0]['scope_hints']] == [1, 2, 3]
    assert rows[0]['scope_hint_status'] == 'UNVERIFIED_BRACE_CONTEXT'


def test_strings_comments_do_not_create_scopes_or_authority():
    lines = ['idea = {', ' name = "{ production_factory_max_efficiency_factor = 9 }"',
             ' # { production_factory_max_efficiency_factor = 4',
             ' modifier = { production_factory_max_efficiency_factor = 0.1 }', '}']
    rows = annotate_scope(lines, KEY)
    assert [r['scope_hint_status'] for r in rows] == ['LEXICAL_ONLY', 'LEXICAL_ONLY', 'UNVERIFIED_BRACE_CONTEXT']
    assert [s['name'] for s in rows[2]['scope_hints']] == ['idea', 'modifier']


def test_unbalanced_braces_fail_closed():
    rows = annotate_scope(['bad = {', 'production_factory_max_efficiency_factor = 1'], KEY)
    assert rows[0]['scope_hint_status'] == 'MALFORMED_OR_UNBALANCED_SOURCE'


def test_unknown_scope_preserved():
    rows = annotate_scope(['{ production_factory_max_efficiency_factor = 1 }'], KEY)
    assert rows[0]['scope_hints'][0]['name'] is None
