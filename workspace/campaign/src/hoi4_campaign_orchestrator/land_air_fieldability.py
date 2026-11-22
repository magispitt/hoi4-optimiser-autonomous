"""Stream complete production -> Macro -> Force Ledger -> scenario evaluations.

No owner transition cache. A declared, production-independent Strategic/Research
and construction trajectory may be replayed from its committed Macro call inputs.
Specialist combat calls alone are memoized under their complete immutable inputs.
"""
from copy import deepcopy
from dataclasses import asdict, replace
from datetime import date, timedelta
from math import floor

from .checkpoint_frontier_artifacts import digest, canonical
from .fieldability import StartingForceBaseline
from .force_ledger import ContinuousForceLedger, TrainingOrder, equipment_flows_from_macro_history
from .finished_models import require, validate_finished_line_bindings
from .playalong_owner_checkpoint import PlayalongOwnerState
from .cas_land import apply_cas_result_to_land_battle


class ScenarioOracle:
    """Exact memoization of specialist calls, bound to full inputs and source IDs."""
    def __init__(self, bridge, candidates):
        self.bridge = bridge
        self.candidates = deepcopy(candidates)
        self.results = {}
        self.dependencies = dict(candidates_fingerprint=candidates['fingerprint'],
            source=bridge.compact['provenance'], land_version=bridge.land_combat.__version__,
            air_version=bridge.air_combat.__version__, land_adapter=bridge.land_adapter.ADAPTER_VERSION,
            air_adapter='0.8.0', contract='v081-full-specialist-scenario-inputs-v1')
        self.aircraft = {x['model']['model_id']: bridge.air_combat.aircraft_from_mapping(x['combat_stats']) for x in candidates['air']}
        self.reference_air_id = min(x['model']['model_id'] for x in candidates['air'] if x['mission']=='air_superiority')
        self.cas_id = next(x['model']['model_id'] for x in candidates['air'] if x['mission']=='cas')

    def _call(self, inputs, evaluate):
        key = 'specialistscenario-' + digest(dict(dependencies=self.dependencies, inputs=inputs))
        if key not in self.results:
            self.results[key] = dict(inputs=deepcopy(inputs), result=evaluate())
        return key, deepcopy(self.results[key]['result'])

    def land(self, candidate):
        L = self.bridge.land_combat
        ref = self.candidates['land'][0]['combat_stats']
        outputs = {}
        for role, terrain, enemy_cas in [('attacker','Plains',0), ('defender','Forest',0), ('defender','Plains',30)]:
            label = role+'_'+terrain+'_enemy_cas_'+str(enemy_cas)
            inputs = dict(domain='land', candidate=candidate, reference=ref, role=role,
                terrain=terrain, enemy_cas=enemy_cas, reference_cas=self.candidates['air'], max_hours=24,
                quantity=1, model='expected', interpretation='standardized full-strength template quality, separate from green-unit readiness')
            def simulate():
                own = {'stats':candidate['combat_stats'], 'quantity':1}
                other = {'stats':ref,'quantity':1}
                battle = L.battle_from_dict(dict(attacker={'name':'attacker','groups':[own if role=='attacker' else other]},
                    defender={'name':'defender','groups':[own if role=='defender' else other]}, terrain=terrain,max_hours=24))
                if enemy_cas:
                    # The Land Designer owns the target's AA; the Air owner owns
                    # its reduction, and the existing bridge applies it once.
                    aa = candidate['candidate']['stats']['stats'].get('air_attack',0.0)
                    cas = self.bridge.air_cas.simulate_cas_mission(self.bridge.air_cas.CASMissionInput(
                        aircraft=self.aircraft[self.cas_id],planes=enemy_cas,enemy_combat_width=candidate['combat_stats']['width'],
                        target_average_air_attack=aa))
                    apply_cas_result_to_land_battle(battle,cas,cas_side='attacker')
                result = L.simulate_expected(battle,include_history=False)
                return L._result_payload(result,False)
            key, result = self._call(inputs, simulate)
            enemy = 'defender' if role=='attacker' else 'attacker'
            outputs[label] = dict(key=key, enemy_ic_lost=result[enemy+'_equipment_ic_lost'], own_ic_lost=result[role+'_equipment_ic_lost'])
        return outputs

    def air(self, quantities):
        A = self.bridge.air_combat
        reference = self.aircraft[self.reference_air_id]
        outputs = {}
        for row in self.candidates['air']:
            mid = row['model']['model_id']; n = quantities[mid]; own = self.aircraft[mid]
            if row['mission']=='air_superiority':
                inputs=dict(domain='fighter',candidate=row,planes=n,opponent=asdict(reference),opponent_planes=30,
                    mission_efficiency=1.0,detection=0.8,combats=1)
                key, result=self._call(inputs,lambda:A.simulate_combat(A.AirWing(own,n,enemy_detection=0.8),
                    A.AirWing(reference,30,enemy_detection=0.8)).to_dict())
                outputs[mid]=dict(fighter=dict(key=key,enemy_losses=result['b_losses_per_combat'],own_losses=result['a_losses_per_combat']))
            else:
                outputs[mid]={}
                for label,interceptors,scale in [('clear',0,1.0),('opposed_scale_0',30,0.0),('opposed_scale_1',30,1.0),('opposed_scale_2',30,2.0)]:
                    scenario=self.bridge.air_cas_opposition.CASOppositionScenario(cas_aircraft=own,starting_cas=n,
                        enemy_combat_width=16,horizon_days=1,sorties_per_day=3,interceptors_aircraft=reference,
                        starting_interceptors=interceptors,interceptor_detection=0.8,disruption_scale=scale)
                    inputs=dict(domain='cas',candidate=row,scenario=asdict(scenario))
                    key,result=self._call(inputs,lambda:self.bridge.air_cas_opposition.simulate_cas_opposition_campaign(scenario,include_history=False).to_dict())
                    outputs[mid][label]=dict(key=key,delivered_org_per_hour=result['average_after_aa_org_damage_per_hour'],
                        losses=result['cas_losses_to_fighters']+result['cas_losses_to_ground_aa'])
        return outputs


class LandAirAllocationEvaluator:
    def __init__(self, shared, root, terminal_template, timeline, candidates, oracle):
        self.shared=shared; self.root=root; self.terminal_template=terminal_template
        self.timeline=deepcopy(timeline); self.candidates=deepcopy(candidates); self.oracle=oracle
        raw=deepcopy(dict(root.force_baseline_payload)); raw.pop('fingerprint')
        raw['starting_army_equipment_commitments']=tuple(sorted(raw['starting_army_equipment_commitments'].items()))
        self.baseline=StartingForceBaseline(**raw)
        self.force=ContinuousForceLedger.from_compact(shared.compact)
        self.deployment_fraction=float(shared.compact['defines']['NMilitary']['MIN_DIVISION_DEPLOYMENT_TRAINING'])
        self.model_ids=sorted({x['model_id'] for x in candidates['models']} | set(root.macro_continuation['stockpiles']))
        cursor=date.fromisoformat(root.checkpoint_date)
        for row in self.timeline:
            require(row['start']==cursor.isoformat(), 'owner timeline is not contiguous')
            require(row['payload']['start_date']==row['start'] and row['payload']['end_date']==row['end'], 'owner timeline dates mismatch')
            cursor=date.fromisoformat(row['end'])+timedelta(days=1)
        require(cursor.isoformat()==terminal_template.checkpoint_date, 'owner timeline terminal mismatch')

    def macro(self, production, continuation, at):
        require(at==self.root.checkpoint_date,'allocation checkpoint mismatch')
        validate_finished_line_bindings(production,continuation)
        history=[]; current=deepcopy(continuation)
        for row in self.timeline:
            payload=deepcopy(row['payload']); payload['production_lines']=deepcopy(production['production_lines'])
            result=self.shared.macro_dynamic([(date.fromisoformat(row['start']),deepcopy(row['country']))],payload,current,())
            current=result['continuation_state']; history.extend(result['history'])
        validate_finished_line_bindings(production,current)
        return current,history

    def __call__(self, production, continuation, at):
        macro,history=self.macro(production,continuation,at)
        flows=equipment_flows_from_macro_history(history)
        end=self.timeline[-1]['end']; outputs=[]
        for candidate in self.candidates['land']:
            # Explicit bounded order: up to four additional divisions of ONE
            # template. Full manpower/equipment and source minimum training gate.
            order=TrainingOrder('v081-'+candidate['role'],at,4,candidate['combat_stats']['manpower'],
                tuple(sorted(candidate['requirements'].items())),candidate['training_days'],self.deployment_fraction)
            force=self.force.advance(self.root.force_continuation,baseline=self.baseline,end_date=end,
                equipment_flows=flows,new_training_orders=[order])
            report=self.force.result(force,baseline=self.baseline)
            units=[x for x in force.units if x.order_id==order.order_id]
            deployed=[x for x in units if x.deployed_date is not None]
            require(all(x.manpower_assigned>=x.manpower_target-1e-9 and
                all(dict(x.equipment_assigned).get(k,0)>=v-1e-9 for k,v in x.equipment_target) and
                x.training_progress_days>=x.training_required_days-1e-12 for x in deployed), 'incomplete division counted as fieldable')
            stock=dict(force.stockpile)
            aircraft={x['model']['model_id']:floor(stock.get(x['model']['model_id'],0.0)) for x in self.candidates['air']}
            air=self.oracle.air(aircraft); land=self.oracle.land(candidate)
            qty=len(deployed); stats=candidate['combat_stats']
            vector={'fieldable_divisions':qty, 'negative_committed_training_manpower':-sum(x.manpower_assigned for x in units),
                'negative_deployed_supply':-qty*stats['supply'],'negative_deployed_fuel':-qty*stats['fuel'],
                'civ':macro['civ'],'mil':macro['mil'],'dockyards':macro['dockyards']}
            for key, value in land.items():
                vector['land_'+key+'_enemy_ic_lost']=value['enemy_ic_lost'] if qty else 0.0
                vector['land_'+key+'_negative_own_ic_lost']=-value['own_ic_lost'] if qty else 0.0
            for mid,scenarios in air.items():
                vector['aircraft_'+mid]=aircraft[mid]
                for scenario,data in scenarios.items():
                    for key,value in data.items():
                        if key=='key':continue
                        vector[mid+'_'+scenario+'_'+key]=(-value if key in {'own_losses','losses'} else value)
            for mid in self.model_ids: vector['reserve_'+mid]=stock.get(mid,0.0)
            terminal=replace(self.terminal_template,production=deepcopy(production),macro_continuation=deepcopy(macro),
                force_continuation=force.to_dict())
            encoded=terminal.to_dict()
            require(canonical(PlayalongOwnerState.from_mapping(encoded).to_dict())==canonical(encoded),'terminal owner round trip failed')
            outputs.append(dict(template_id=candidate['template_id'],template_fingerprint=candidate['fingerprint'],role=candidate['role'],
                fieldable_divisions=qty,aircraft=aircraft,land_scenarios=land,air_scenarios=air,vector=vector,
                force_continuation=force.to_dict(),force_report=report.to_dict(),terminal_owner_fingerprint=terminal.fingerprint,
                terminal_owner_sha256=digest(encoded)))
        return dict(macro_continuation=macro, macro_daily_history_sha256=digest(history), outcomes=outputs)


class ExactTerminalFrontier:
    """Online terminal nondominance; strict comparison retains all equal scores."""
    def __init__(self): self.rows=[]; self.axes=None
    def add(self, row):
        vector=row['vector']
        if self.axes is None:self.axes=tuple(sorted(vector))
        require(tuple(sorted(vector))==self.axes,'terminal vector axes changed')
        values=tuple(vector[k] for k in self.axes)
        def dominates(a,b):return all(x>=y for x,y in zip(a,b)) and any(x>y for x,y in zip(a,b))
        if any(dominates(v,values) for _,v in self.rows):return
        self.rows=[(r,v) for r,v in self.rows if not dominates(values,v)]
        self.rows.append((deepcopy(row),values))
    def to_dict(self):
        rows=sorted((x for x,_ in self.rows),key=lambda x:x['terminal_owner_fingerprint'])
        return dict(boundary='PARETO-EXACT terminal comparison; all axes maximize; negative burden axes minimize costs; exact ties retained',
            axes=list(self.axes or ()),rows=rows,fingerprint='landairfrontier-'+digest(rows))
