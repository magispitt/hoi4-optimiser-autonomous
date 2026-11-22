

import json
from pathlib import Path


def test_frozen_v034_state_aware_construction_acceptance():
    root=Path(__file__).resolve().parents[1]
    d=json.loads((root/'examples/UK_1936_STATE_AWARE_CONSTRUCTION_ACCEPTANCE.json').read_text())
    assert d['orchestrator_version']=='0.34.0'
    assert d['fingerprint']=='siteaccept-14f14ad7690a7d4aa29c'
    assert d['source_site_catalog']['owned_core_state_count']==19
    sites={x['state_id']:x for x in d['source_site_catalog']['candidates']}
    assert sites[126]['infrastructure_level']==5 and sites[126]['coastal'] is True and sites[126]['free_shared_slots']==5
    assert sites[128]['infrastructure_level']==4 and sites[128]['coastal'] is False and sites[128]['free_shared_slots']==5
    assert sites[122]['infrastructure_level']==3 and sites[122]['coastal'] is True and sites[122]['free_shared_slots']==5
    g=d['site_generation']
    assert g['path_count']==30 and g['rejected_for_coastal']==6
    assert g['rejected_for_slots']==0 and g['rejected_for_state_max']==0
    rows={x['plan_id']:x for x in d['rows']}
    # Same MIL-first sequence, different infrastructure: London finishes first.
    london=rows['uk36placed-uk36site-s1-mil-civ-126-126-1']
    midlands=rows['uk36placed-uk36site-s1-mil-civ-128-128-1']
    wales=rows['uk36placed-uk36site-s1-mil-civ-122-122-1']
    assert london['first_completion']=='1936-02-29'
    assert midlands['first_completion']=='1936-03-07'
    assert wales['first_completion']=='1936-03-15'
    assert london['fighters'] > midlands['fighters'] > wales['fighters']
    # Dockyard-first in infra-5 London gives the largest DD output in the frozen universe.
    dd=rows['uk36placed-uk36site-s3-dock-mil-126-126-1']
    assert dd['first_completion']=='1936-02-23'
    assert round(dd['destroyers'],6)==round(max(x['destroyers'] for x in d['rows']),6)
    assert len(d['pareto_ids'])==4
    assert rows['uk36placed-uk36site-s1-mil-civ-126-126-1']['queue_completion_day']==149

