

import pytest

from hoi4_campaign_orchestrator.capital_allocation import (
    CapitalAllocationError,
    ConstructionPlacementSpec,
    ConstructionPathSpec,
    generate_state_aware_construction_paths,
)


def _site(sid, *, infra=4, free=2, coastal=False, mil=0, civ=0, dock=0, mil_max=20, civ_max=20, dock_max=20):
    return {
        'state_id': sid,
        'source_file': f'{sid}-test.txt',
        'state_category': 'city',
        'owner': 'ENG',
        'is_core': True,
        'infrastructure_level': infra,
        'shared_slots': free + mil + civ + dock,
        'shared_slots_used': mil + civ + dock,
        'free_shared_slots': free,
        'coastal': coastal,
        'building_levels': {'arms_factory': mil, 'industrial_complex': civ, 'dockyard': dock},
        'building_caps': {
            'arms_factory': {'state_max': mil_max, 'only_coastal': False, 'shares_slots': True, 'current_level': mil},
            'industrial_complex': {'state_max': civ_max, 'only_coastal': False, 'shares_slots': True, 'current_level': civ},
            'dockyard': {'state_max': dock_max, 'only_coastal': True, 'shares_slots': True, 'current_level': dock},
        },
    }


def test_state_aware_generator_enforces_coastal_and_carries_infrastructure():
    r = generate_state_aware_construction_paths(
        sites=(_site(1, infra=5, coastal=True), _site(2, infra=3, coastal=False)),
        candidate_state_ids=(1, 2),
        building_sequences=(('dockyard', 'arms_factory'),),
        max_paths=10,
    )
    assert len(r.paths) == 2  # dockyard must be in state 1; MIL can be in either state
    assert r.rejected_for_coastal == 2
    for p in r.paths:
        assert p.state_aware
        assert p.placements[0].state_id == 1
        orders = p.orders('1936-01-01')
        assert orders[0]['infrastructure_level'] == 5
        assert orders[0]['state_id'] == 1
        assert orders[0]['placement_status'] == 'SOURCE_BACKED_STATE_LEGALITY'


def test_state_aware_generator_consumes_shared_slots_sequentially():
    r = generate_state_aware_construction_paths(
        sites=(_site(1, free=1, coastal=True),),
        building_sequences=(('arms_factory', 'industrial_complex'),),
        max_paths=10,
    )
    assert r.paths == ()
    assert r.rejected_for_slots == 1


def test_state_aware_generator_enforces_per_building_state_max():
    r = generate_state_aware_construction_paths(
        sites=(_site(1, free=3, coastal=True, mil=2, mil_max=2),),
        building_sequences=(('arms_factory',),),
        max_paths=10,
    )
    assert r.paths == ()
    assert r.rejected_for_state_max == 1


def test_state_aware_generator_complete_assignment_product_for_unrestricted_buildings():
    sites = (_site(1, free=4, coastal=True), _site(2, free=4, coastal=False))
    r = generate_state_aware_construction_paths(
        sites=sites,
        building_sequences=(('arms_factory', 'industrial_complex'), ('industrial_complex', 'arms_factory')),
        max_paths=20,
    )
    assert len(r.paths) == 8  # 2 sequences * 2^2 site assignments
    assert len({p.path_id for p in r.paths}) == 8
    assert all(len(p.placements) == 2 for p in r.paths)


def test_explicit_placement_must_match_sequence():
    with pytest.raises(CapitalAllocationError):
        ConstructionPathSpec(
            'bad', ('arms_factory',), 0,
            (ConstructionPlacementSpec(1, 'dockyard', 5, coastal=True, free_shared_slots_before=2),),
        )

