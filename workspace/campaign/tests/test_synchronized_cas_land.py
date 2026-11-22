

from types import SimpleNamespace
from hoi4_campaign_orchestrator.synchronized_cas_land import simulate_synchronized_cas_land

class Mods:
 def __init__(self):
  self.starting_organization=1.0; self.starting_strength=1.0; self.air_support=0.0
  self.cas_hp_damage_per_hour=0.0; self.cas_org_damage_per_hour=0.0; self.enemy_cas_damage_reduction=0.0
class Group:
 def __init__(self,q=5): self.quantity=q
class Army:
 def __init__(self): self.groups=[Group()]; self.modifiers=Mods()
class Battle:
 def __init__(self): self.attacker=Army(); self.defender=Army(); self.max_hours=16

class FakeAir:
 class CASOppositionState:
  def __init__(self,cas,escorts,interceptors,sorties_completed=0): self.cas=cas; self.escorts=escorts; self.interceptors=interceptors; self.sorties_completed=sorties_completed
 def simulate_cas_opposition_sorties(self,s,n,state=None,include_history=True):
  state=state or self.CASOppositionState(s.starting_cas,s.starting_escorts,s.starting_interceptors,0)
  new=self.CASOppositionState(state.cas-1,state.escorts,state.interceptors,state.sorties_completed+1)
  sortie=SimpleNamespace(sortie=new.sorties_completed)
  r=SimpleNamespace(average_air_support_bonus=.1,average_pre_aa_str_damage_per_hour=.2,average_pre_aa_org_damage_per_hour=.3,target_aa_damage_reduction=0.0,
    cas_losses_to_fighters=1.0,cas_losses_to_ground_aa=0.0,escort_losses=0.0,interceptor_losses=0.0,
    average_effective_ground_mission_cas=50.0,average_disrupted_fraction=.5,sorties=(sortie,))
  return r,new
class Scenario:
 starting_cas=10; starting_escorts=0; starting_interceptors=0
class FakeLand:
 def simulate_expected(self,b,include_history=False):
  # first interval times out, second wins
  prior=b.attacker.modifiers.starting_organization
  return SimpleNamespace(hours=8,outcome='Time limit' if prior>0.75 else 'Attacker wins',attacker_manpower_lost=10,defender_manpower_lost=20,
   attacker_equipment_ic_lost=1,defender_equipment_ic_lost=2,attacker_all_surviving_org_fraction=prior-.25,defender_all_surviving_org_fraction=.5,
   attacker_all_surviving_strength_fraction=.9,defender_all_surviving_strength_fraction=.8,attacker_destroyed_divisions=0,defender_destroyed_divisions=0)

def test_synchronization_carries_air_and_land_state():
 r=simulate_synchronized_cas_land(land=FakeLand(),air_opposition=FakeAir(),air_scenario=Scenario(),battle=Battle(),interval_hours=8)
 assert r.intervals_run==2 and r.hours==16
 assert r.ending_cas==8
 assert r.attacker_manpower_lost==20
 assert r.attacker_remaining_org_fraction==.5
 assert len(r.history)==2

