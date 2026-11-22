

from pathlib import Path

from hoi4_campaign_orchestrator import LandAirDefines, LandAirCouplingAdapter, PersistentTheatreEngine

REPO_ROOT=Path(__file__).resolve().parents[3]
COMPACT=REPO_ROOT/'data/HOI4_1.19.2_Compiled_Game_Data_Compact.json'


def test_land_air_source_define_values_and_aa_curve():
    d=LandAirDefines.from_compact_path(COMPACT)
    assert d.enemy_air_superiority_impact == -0.35
    assert d.enemy_air_superiority_speed_impact == -0.3
    assert d.enemy_air_superiority_defense == 0.75
    assert d.enemy_air_superiority_defense_steepness == 625
    a=LandAirCouplingAdapter(d)
    noaa=a.effect(enemy_air_pressure=1.0,division_air_attack=0.0)
    assert noaa.enemy_air_defense_penalty == 0.35
    assert noaa.speed_multiplier == 0.70
    aa=a.effect(enemy_air_pressure=1.0,division_air_attack=100.0)
    assert 0 < aa.aa_penalty_reduction_fraction < 0.75
    assert aa.enemy_air_defense_penalty < noaa.enemy_air_defense_penalty
    assert aa.speed_multiplier == noaa.speed_multiplier


def test_score_deficit_proxy_is_explicit_and_bounded():
    a=LandAirCouplingAdapter(LandAirDefines(-.35,.75,625,-.3))
    assert a.score_deficit_proxy(friendly_superiority=100,enemy_superiority=100)==0
    assert a.score_deficit_proxy(friendly_superiority=0,enemy_superiority=100)==1
    assert abs(a.score_deficit_proxy(friendly_superiority=50,enemy_superiority=100)-.5)<1e-12


class FakeCombat:
    def __init__(self): self.battles=[]
    def battle_from_dict(self, raw): self.battles.append(raw); return raw
    def simulate_stochastic(self,battle,seed,include_history=False):
        class R:
            outcome='Attacker wins'; hours=10
            attacker_manpower_lost=defender_manpower_lost=0.0
            attacker_equipment_ic_lost=defender_equipment_ic_lost=0.0
            attacker_destroyed_divisions=defender_destroyed_divisions=0.0
            attacker_all_surviving_org_fraction=defender_all_surviving_org_fraction=1.0
            attacker_all_surviving_strength_fraction=defender_all_surviving_strength_fraction=1.0
        return R()

def _stats(speed=4.0):
    return {'name':'u','soft_attack':10,'hard_attack':0,'defense':20,'breakthrough':10,'armor':0,'piercing':1,'hardness':0,'organization':50,'hp':100,'width':20,'manpower':1000,'supply':.1,'fuel':0,'speed':speed,'ic_cost':100}


def test_persistent_theatre_accepts_strategic_side_air_modifiers_and_speed_multiplier():
    combat=FakeCombat()
    raw={
      'plan_id':'air-coupled','runs':1,'seed':1,'objective_segment':'front',
      'segments':[{'segment_id':'start','controller':'attacker','terrain':'Plains'},
                  {'segment_id':'front','controller':'defender','terrain':'Plains','defender_side_modifiers':{'enemy_air_defense_penalty':0.2}}],
      'connections':[{'from':'start','to':'front','distance_km':40,'supply_capacity':5,'attacker_speed_multiplier':0.8}],
      'force_groups':[{'group_id':'a','side':'attacker','stats':_stats(),'quantity':1,'location':'start'},
                      {'group_id':'d','side':'defender','stats':_stats(),'quantity':1,'location':'front'}],
      'actions':[{'action_id':'hit','kind':'attack','attacker_group_ids':['a'],'target_segment':'front','include_approach_movement':True}],
    }
    r=PersistentTheatreEngine(combat).evaluate_plan(raw)
    assert combat.battles[0]['defender']['modifiers']['enemy_air_defense_penalty']==0.2
    # 40 km / (4 kph * .8) = 12.5h approach + 10h battle.
    assert abs(r.mean_completion_hour_on_success-22.5)<1e-12


def test_source_resolved_terrain_and_typed_country_doctrine_modifiers():
    import json
    from hoi4_campaign_orchestrator import LandAirModifierResolver
    compiled=json.loads(COMPACT.read_text())
    r=LandAirModifierResolver(compiled)
    dominant={'modifier_patches':[
        {'key':'army_bonus_air_superiority_factor','value':0.10,'operation':'add','family':'land_air_superiority','consumer':'land_oracle','origin_kind':'doctrine_reward','origin_id':'test_air_bonus','source':'test'},
    ]}
    pressured={'modifier_patches':[
        {'key':'enemy_army_bonus_air_superiority_factor','value':-0.15,'operation':'add','family':'land_air_superiority','consumer':'land_oracle','origin_kind':'idea','origin_id':'test_enemy_air_reduction','source':'test'},
    ]}
    res=r.resolve(terrain_id='forest',air_dominant_state=dominant,pressured_state=pressured)
    assert res.air_dominant_army_bonus == 0.10
    assert res.pressured_country_enemy_bonus == -0.15
    assert res.terrain_enemy_bonus == -0.10
    assert abs(res.effect_multiplier - 0.85) < 1e-12
    urban=r.resolve(terrain_id='urban')
    assert urban.terrain_enemy_bonus == -0.50
    assert urban.effect_multiplier == 0.50
    plains=r.resolve(terrain_id='plains')
    assert plains.terrain_enemy_bonus == 0.0
    assert plains.effect_multiplier == 1.0


def test_robust_score_pressure_envelope_bounds_unknown_mapping():
    from hoi4_campaign_orchestrator import LandAirModifierResolution, LandAirModifierResolver, LandAirPressureScenario
    import json
    compiled=json.loads(COMPACT.read_text())
    resolver=LandAirModifierResolver(compiled)
    res=resolver.resolve(terrain_id='forest')
    a=LandAirCouplingAdapter(LandAirDefines.from_compact_mapping(compiled))
    env=a.robust_score_envelope(
        friendly_superiority=50,
        enemy_superiority=100,
        division_air_attack=0,
        modifier_resolution=res,
        pressure_scenarios=(
            LandAirPressureScenario('low',0.5),
            LandAirPressureScenario('base',1.0),
            LandAirPressureScenario('high',1.5),
        ),
    )
    assert abs(env.base_score_deficit_proxy-0.5)<1e-12
    pressures=[x['effect']['enemy_air_pressure'] for x in env.scenarios]
    assert pressures == [0.25,0.5,0.75]
    assert env.min_defense_breakthrough_penalty < env.max_defense_breakthrough_penalty
    assert env.modifier_resolution.effect_multiplier == 0.9


def test_project_bridge_robust_operation_consumes_snapshot_typed_patches():
    from hoi4_campaign_orchestrator.project_bridge import ProjectOracleBridge
    import json
    b=object.__new__(ProjectOracleBridge)
    b.compact=json.loads(COMPACT.read_text())
    snapshot={'country':{'modifier_patches':[
        {'key':'enemy_army_bonus_air_superiority_factor','value':-0.15,'operation':'add','family':'land_air_superiority','consumer':'land_oracle','origin_kind':'idea','origin_id':'x','source':'x'},
    ]}}
    ev=b._operational_air_superiority_land_effect_robust('x',{
        'terrain_id':'forest','friendly_superiority':50,'enemy_superiority':100,'division_air_attack':0,
        'air_dominant_state':{'modifier_patches':[
            {'key':'army_bonus_air_superiority_factor','value':0.10,'operation':'add','family':'land_air_superiority','consumer':'land_oracle','origin_kind':'doctrine','origin_id':'y','source':'y'},
        ]},
        'pressure_scenarios':[{'scenario_id':'base','proxy_scale':1.0}],
    },snapshot)
    assert ev.result['modifier_resolution']['terrain_enemy_bonus']==-0.1
    assert abs(ev.result['modifier_resolution']['effect_multiplier']-0.85)<1e-12
    assert len(ev.result['scenarios'])==1

