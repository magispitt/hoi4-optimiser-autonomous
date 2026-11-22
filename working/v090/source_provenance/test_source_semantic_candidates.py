from source_semantic_candidates import candidates

K = {'production_factory_max_efficiency_factor'}

def test_nested_and_multiple_assignments():
    r = candidates(['ideas = { foo = { modifier = { production_factory_max_efficiency_factor = 0.2 other = 1 } } }'], K)
    assert len(r) == 1 and r[0]['scalar_literal'] == '0.2'
    assert [x['name'] for x in r[0]['enclosing_blocks']] == ['ideas', 'foo', 'modifier']

def test_quoted_comment_and_escaped_quote():
    lines = ['x = "escaped \\" production_factory_max_efficiency_factor = 5"',
             '# production_factory_max_efficiency_factor = 2',
             'modifier = { production_factory_max_efficiency_factor = -0.05 }']
    r = candidates(lines, K)
    assert len(r) == 1 and r[0]['scalar_literal'] == '-0.05'

def test_non_numeric_and_nonassignment():
    r = candidates(['x = { production_factory_max_efficiency_factor = scripted_value }',
                    'production_factory_max_efficiency_factor'], K)
    assert [x['syntax_status'] for x in r] == ['NONSCALAR_OR_AMBIGUOUS_ASSIGNMENT', 'NOT_ASSIGNMENT']

def test_malformed_fails_closed():
    r = candidates(['x = { production_factory_max_efficiency_factor = 0.2'], K)
    assert r[0]['syntax_status'] == 'MALFORMED_SOURCE' and r[0]['scalar_literal'] is None

def test_expression_not_literal():
    r = candidates(['x = { production_factory_max_efficiency_factor = 0.2 * 3 }'], K)
    assert r[0]['syntax_status'] == 'NONSCALAR_OR_AMBIGUOUS_ASSIGNMENT'
