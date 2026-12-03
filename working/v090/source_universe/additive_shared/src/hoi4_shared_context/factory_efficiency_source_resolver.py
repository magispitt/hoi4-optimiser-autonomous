"""Additive Shared-owned *source-side* production-efficiency resolver.

Does NOT decode saves or accept a user-supplied ``coverage=True`` as authority.
Does NOT read .1/.2 endpoints, alter factory-owner mechanics, or edit Campaign.

A source catalogue is complete only as a bounded enumeration of the supplied
HOI4 1.19.2 text snapshot. Runtime applicability is conditional on a future
trusted root-bound Chat 1 Save & State snapshot. Until that integration exists,
this resolver returns specific unresolved contributor instances and NO
``COMPLETE_AUTHORITATIVE_PRE_TURN_EFFECT_LEDGER`` payload.
"""
from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from pathlib import Path
from typing import Any,Mapping
import json

PINNED_SOURCE_SHA256='f5cda349e661ab608534f15723ecc591d890873d3221a35092412c8c52cdb845'
PINNED_ROOT_RAW_SHA256='9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3'
PINNED_ROOT_FINGERPRINT='v089root-c4adae098e248ab9a4268427'
PINNED_ROOT_CLOCK='1940.3.8.24'
PINNED_MIL_LINE_IDS=frozenset({9,10,11,12,13,14,15,16,334,363,364,380,706,1629,1630})
BLOCKER='FACTORY_EFFICIENCY_CAP_GAIN_START_PROVENANCE_UNRESOLVED'
_PINNED_CATALOGUE_CONTENT_SHA256={'target': 'f84ab5c2b63d06c7bc4cae6d437527ca5c4ef99e955f3ee16eea1e51c6647aef', 'mio': '9699740efb40af6140d9e7364ec759d7a303f9bedde3c8c827f6c0713df6d772', 'transitive': '111001d0fe202080a4758b55d04363ddc91d7efafd5ef2aedb8e2d9003666e0b', 'autonomy': '11482921a89691afbc2e46a615df9651bd64fee07a5ddc88576bc59a45b69744'}
COUNTRY_KEYS=('production_factory_max_efficiency_factor','production_factory_efficiency_gain_factor','production_factory_start_efficiency_factor')
MIO_MAP={'production_efficiency_cap_factor':COUNTRY_KEYS[0],
         'production_efficiency_gain_factor':COUNTRY_KEYS[1],
         'production_efficiency_start_factor':COUNTRY_KEYS[2]}
OWNER_DOMAINS={
 'technologies':'technologies',
 'ideas_laws_spirits':'ideas_laws_spirits',
 'country_leader_traits':'country_leader_traits',
 'dynamic_modifiers':'dynamic_modifiers',
 'balance_of_power':'balance_of_power',
 'decisions':'decisions',
 'static_modifiers_difficulty':'static_modifiers_difficulty',
}
# These lists are *what Chat 1 must provide*, not caller-asserted coverage flags.
SAVE_SNAPSHOT_DOMAINS=(
 'technologies','ideas_laws_spirits','country_leader_traits',
 'dynamic_modifiers','state_dynamic_modifiers','balance_of_power',
 'decisions','static_modifiers_difficulty','focus_event_persistent_effects',
 'scripted_effects_variables','mio_registry','mio_selected_state',
 'equipment_model_registry','line_mio_bindings','dlc_rules','country_state_scopes',
 'subject_autonomy',
)

@dataclass(frozen=True)
class SourceResolutionResult:
    status:str
    exactness_class:str
    blocker_reason:str|None
    source_universe_fingerprint:str
    global_patches:tuple[dict[str,Any],...]
    per_line_patches:tuple[dict[str,Any],...]
    unresolved_contributor_instances:tuple[dict[str,Any],...]
    authoritative_modifier_ledger:None=None
    def to_dict(self):
        return {'status':self.status,'exactness_class':self.exactness_class,
          'blocker_reason':self.blocker_reason,'source_universe_fingerprint':self.source_universe_fingerprint,
          'global_patches':list(self.global_patches),'per_line_patches':list(self.per_line_patches),
          'unresolved_contributor_instances':list(self.unresolved_contributor_instances),
          'authoritative_modifier_ledger':None}


def _canonical_hash(value,prefix):
    raw=json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
    return prefix+sha256(raw).hexdigest()


def _decimal(value):
    if isinstance(value,bool):raise ValueError('bool cannot be a modifier value')
    try:r=Decimal(str(value))
    except (InvalidOperation,TypeError,ValueError) as e:raise ValueError('non-numeric modifier value') from e
    if not r.is_finite():raise ValueError('nonfinite modifier value')
    return r


def _as_id_set(value):
    if not isinstance(value,(list,tuple)) or any(not isinstance(x,str) or not x for x in value):
        raise ValueError('active IDs must be complete string lists')
    return set(value)


def _patch(row,value,line_id=None):
    out={'key':MIO_MAP.get(row['key'],row['key']),'operation':'add',
         'origin_id':row['occurrence_id'],'source':row['source_path']+':'+str(row['source_line']),
         'value':str(_decimal(value))}
    if line_id is not None:out['line_id']=line_id
    return out


class FactoryEfficiencySourceUniverse:
    """Checks catalogue integrity before performing source-bound selection.

    The two phases are deliberately independent:
      catalogue completeness = all direct target-key occurrences from pinned source;
      root applicability = a future verified Save & State snapshot.  The latter
      is NOT implemented as a trusted conversion here.
    """
    def __init__(self, catalogue:Mapping[str,Any],mio_catalogue:Mapping[str,Any],
                 transitive_graph:Mapping[str,Any],autonomy_catalogue:Mapping[str,Any]):
        for name,x in [('target',catalogue),('mio',mio_catalogue),('transitive',transitive_graph),('autonomy',autonomy_catalogue)]:
            if not isinstance(x,Mapping) or x.get('source_zip_sha256')!=PINNED_SOURCE_SHA256:
                raise ValueError(f'{name}: pinned source mismatch')
        for name,obj in [('target',catalogue),('mio',mio_catalogue),
                         ('transitive',transitive_graph),('autonomy',autonomy_catalogue)]:
            canonical=json.dumps(obj,sort_keys=True,ensure_ascii=False,
                                 separators=(',',':')).encode()
            if sha256(canonical).hexdigest()!=_PINNED_CATALOGUE_CONTENT_SHA256[name]:
                raise ValueError(f'{name}: SOURCE_CATALOGUE_CONTENT_TAMPER')
        if not catalogue.get('complete_source_key_enumeration') or catalogue.get('unparsed_relevant_files'):
            raise ValueError('source target-key parser coverage incomplete')
        if len(catalogue.get('explicit_target_assignments',[]))!=catalogue.get('target_assignment_count'):
            raise ValueError('target assignment inventory count mismatch')
        if mio_catalogue.get('inheritance_issues') or mio_catalogue.get('duplicate_source_organization_ids'):
            raise ValueError('MIO source inheritance unresolved')
        if transitive_graph.get('reference_parse_failures'):
            raise ValueError('transitive source graph has unparsed references')
        rows=catalogue['explicit_target_assignments']
        if len({r['occurrence_id'] for r in rows})!=len(rows):
            raise ValueError('duplicate source occurrence identity')
        self.catalogue=dict(catalogue);self.mio=dict(mio_catalogue)
        self.transitive=dict(transitive_graph);self.autonomy=dict(autonomy_catalogue)
        self.source_universe_fingerprint=_canonical_hash({
          'source_sha256':PINNED_SOURCE_SHA256,
          'occurrences':sorted(r['occurrence_id'] for r in rows),
          'mio_organizations':[(o['organization_id'],o['source_sha256']) for o in self.mio['organizations']],
          'autonomy_sources':[(o['autonomy_id'],o['source_sha256']) for o in self.autonomy['states']],
          'scripted_source_names':sorted(self.transitive['source_defined_scripted_effects']),
        },'macrofactorysourceuniverse-')
        self._mio_by_id={x['organization_id']:x for x in self.mio['organizations']}
        self._policy_by_id={x['policy_id']:x for x in self.mio['policies']}

    @classmethod
    def from_directory(cls,path:str|Path):
        p=Path(path)
        return cls(*[json.loads((p/name).read_text()) for name in (
            'TARGET_EFFECT_SOURCE_CATALOGUE.json','MIO_SOURCE_SELECTOR_CATALOGUE.json',
            'TRANSITIVE_EFFECT_AST_GRAPH.json','AUTONOMY_FACTORY_TRANSFER_SOURCE.json')])

    def check_source_bytes(self,zip_path:str|Path):
        h=sha256()
        with open(zip_path,'rb') as f:
            for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
        if h.hexdigest()!=PINNED_SOURCE_SHA256:raise ValueError('PINNED_SOURCE_BYTES_MISMATCH')
        return True

    def _block(self,problems,global_patches=(),per_line_patches=()):
        # Failing includes concrete source occurrence IDs or specifically missing
        # snapshot evidence fields; no errors get silently interpreted as zero.
        return SourceResolutionResult('UNRESOLVED_DEPENDENCY','UNRESOLVED_FAIL_CLOSED',
            BLOCKER,self.source_universe_fingerprint,tuple(global_patches),
            tuple(per_line_patches),tuple(sorted(problems,key=lambda x:json.dumps(x,sort_keys=True))))

    def _snapshot_root_errors(self,s):
        if not isinstance(s,Mapping):return [{'code':'ROOT_BOUND_SNAPSHOT_MISSING','field':'snapshot'}]
        root=s.get('root')
        if not isinstance(root,Mapping):return [{'code':'ROOT_BOUND_SNAPSHOT_MISSING','field':'root'}]
        problems=[]
        for field,value in [('raw_sha256',PINNED_ROOT_RAW_SHA256),
                            ('root_fingerprint',PINNED_ROOT_FINGERPRINT),
                            ('raw_label',PINNED_ROOT_CLOCK)]:
            if root.get(field)!=value:problems.append({'code':'STALE_OR_UNBOUND_ROOT_IDENTITY','field':'root.'+field})
        if s.get('source_zip_sha256')!=PINNED_SOURCE_SHA256:
            problems.append({'code':'PINNED_SOURCE_PROVENANCE_MISMATCH','field':'source_zip_sha256'})
        # A caller-provided true/false cannot establish a trusted Save & State import.
        return problems

    def resolve_source_side(self,snapshot:Mapping[str,Any]|None)->SourceResolutionResult:
        """Resolve what the source can prove; NEVER issue authoritative ledger.

        Future Chat 1 must supply a genuine decoded-root receipt and register a
        trusted conversion in Shared.  Until then even complete synthetic lists
        remain TEST_FIXTURE_PARTIAL_SCOPE and cannot enter Macro production.
        """
        problems=self._snapshot_root_errors(snapshot)
        if problems:return self._block(problems)
        s=dict(snapshot)
        forbidden={'after_efficiencies','efficiency_after','post_turn_observation',
                   'post_midnight_efficiencies','observed_43_active_gains',
                   'efficiency_slot_endpoint'}
        if forbidden.intersection(s):
            return self._block([{'code':'AFTER_STATE_INPUT_FORBIDDEN','fields':sorted(forbidden.intersection(s))}])
        domain_status=s.get('complete_decoded_domains')
        if not isinstance(domain_status,Mapping):domain_status={}
        for domain in SAVE_SNAPSHOT_DOMAINS:
            # This is a declared *input presence* check, NOT a completeness proof.
            if domain not in domain_status:
                problems.append({'code':'PRETURN_DOMAIN_NOT_SUPPLIED','domain':domain})
        ids=s.get('active_identifiers')
        if not isinstance(ids,Mapping):ids={}
        active={}
        for name in OWNER_DOMAINS.values():
            try:active[name]=_as_id_set(ids[name])
            except (KeyError,ValueError):
                problems.append({'code':'PRETURN_ACTIVE_INSTANCE_SET_NOT_SUPPLIED','domain':name})
        # An unknown active dynamic ID must never be silently interpreted as zero.
        known_dynamic={r['owning_object'] for r in self.catalogue['explicit_target_assignments'] if r['domain']=='dynamic_modifiers'}
        if 'dynamic_modifiers' in active:
            for mid in sorted(active['dynamic_modifiers'] - known_dynamic):
                # The precise zero-contributor proof for a known definition is
                # performed against the entire source universe by Chat 1's
                # bound snapshot reader, not inferred from the target-only index.
                problems.append({'code':'DYNAMIC_MODIFIER_SOURCE_ZERO_OR_UNKNOWN_NOT_PROVED','dynamic_modifier_id':mid})
        binds=s.get('line_bindings')
        if isinstance(binds,Mapping):
            try:seen={int(k) for k in binds}
            except (ValueError,TypeError):seen=set()
            if seen != PINNED_MIL_LINE_IDS:
                problems.append({'code':'PRETURN_MIL_LINE_MIO_MANIFEST_INCOMPLETE',
                                 'missing_line_ids':sorted(PINNED_MIL_LINE_IDS-seen),
                                 'unexpected_line_ids':sorted(seen-PINNED_MIL_LINE_IDS)})
        # A selected unknown MIO trait/policy is not a zero bonus.
        org_mapping=s.get('runtime_mio_source_id_map')
        instances=s.get('mio_instances')
        if isinstance(org_mapping,Mapping) and isinstance(instances,Mapping):
            for mid,inst in instances.items():
                org=org_mapping.get(str(mid))
                if org not in self._mio_by_id:
                    problems.append({'code':'ACTIVE_MIO_SOURCE_ID_UNKNOWN','mio_runtime_id':str(mid),'mio_source_id':org})
                    continue
                if not isinstance(inst,Mapping):
                    problems.append({'code':'ACTIVE_MIO_INSTANCE_MALFORMED','mio_runtime_id':str(mid)});continue
                known_traits={r['trait_token'] for r in self._mio_by_id[org].get('inherited_candidate_trait_refs',[])}
                known_policies=set(self._policy_by_id)
                for token in inst.get('selected_traits',[]):
                    if token not in known_traits:
                        problems.append({'code':'ACTIVE_MIO_TRAIT_SOURCE_UNKNOWN','mio_runtime_id':str(mid),'trait_token':token})
                for token in inst.get('selected_policies',[]):
                    if token not in known_policies:
                        problems.append({'code':'ACTIVE_MIO_POLICY_SOURCE_UNKNOWN','mio_runtime_id':str(mid),'policy_id':token})
        # Transitive variable writes and persistent effects cannot disappear merely
        # because a current owner list lacks a corresponding numeric field.
        if not isinstance(s.get('variable_values'),Mapping):
            problems.append({'code':'PRETURN_VARIABLE_VALUES_NOT_SUPPLIED','domain':'scripted_effects_variables'})
        if not isinstance(s.get('mio_instances'),Mapping):
            problems.append({'code':'PRETURN_MIO_INSTANCES_NOT_SUPPLIED','domain':'mio_selected_state'})
        if not isinstance(s.get('line_bindings'),Mapping):
            problems.append({'code':'PRETURN_LINE_MIO_BINDINGS_NOT_SUPPLIED','domain':'line_mio_bindings'})
        if not isinstance(s.get('runtime_mio_source_id_map'),Mapping):
            problems.append({'code':'PRETURN_MIO_NUMERIC_SOURCE_MAP_NOT_SUPPLIED','domain':'mio_registry'})
        if not isinstance(s.get('equipment_model_types'),Mapping):
            problems.append({'code':'PRETURN_EQUIPMENT_MODEL_TYPES_NOT_SUPPLIED','domain':'equipment_model_registry'})
        patches=[];perline=[]
        variables=s.get('variable_values',{}) if isinstance(s.get('variable_values'),Mapping) else {}
        for r in self.catalogue['explicit_target_assignments']:
            if r['domain'] in ('mio_other',):
                # AI bonus-selection weights do not apply numeric production bonuses.
                continue
            if r['domain'] in ('mio_organization','mio_policy'):
                p,errs=self._resolve_mio_row(r,s)
                perline.extend(p);problems.extend(errs)
                continue
            if r['alias_kind'] in ('VARIABLE_WRITE_REFERENCE_NOT_A_DIRECT_BONUS',):
                # Action mutating a variable is a cause of future modifiers, not
                # itself a modifier patch. Preserve the effect-graph dependency.
                continue
            if r['domain'] not in OWNER_DOMAINS:
                problems.append({'code':'SOURCE_CONTRIBUTION_OWNER_UNHANDLED',
                    'occurrence_id':r['occurrence_id'],'domain':r['domain'],
                    'source':r['source_path'],'line':r['source_line']})
                continue
            status=active.get(OWNER_DOMAINS[r['domain']])
            if status is None:continue
            if r['owning_object'] not in status:continue
            if r['domain']=='balance_of_power':
                # BOP object identity does not prove which side/range is active.
                problems.append({'code':'BOP_SOURCE_SIDE_RANGE_APPLICABILITY_UNRESOLVED',
                  'occurrence_id':r['occurrence_id'],'source':r['source_path'],'line':r['source_line']})
                continue
            if r['domain']=='dynamic_modifiers' and any(k in r['structural_path'] for k in ('state_modifier','state')):
                problems.append({'code':'STATE_DYNAMIC_MODIFIER_SCOPE_INSTANCE_UNRESOLVED',
                  'occurrence_id':r['occurrence_id']})
                continue
            value=r['value_expression'].get('value')
            if r['value_expression']['type']!='scalar':
                problems.append({'code':'UNRESOLVED_SOURCE_VALUE_EXPRESSION',
                    'occurrence_id':r['occurrence_id'],'source':r['source_path'],'line':r['source_line']});continue
            if isinstance(value,str):
                if value not in variables:
                    problems.append({'code':'DYNAMIC_VARIABLE_NOT_MAPPED',
                       'occurrence_id':r['occurrence_id'],'source_variable':value});continue
                value=variables[value]
            try:patches.append(_patch(r,value))
            except ValueError:
                problems.append({'code':'SOURCE_VALUE_NOT_NUMERIC',
                    'occurrence_id':r['occurrence_id'],'value_expression':r['value_expression']})
        # Even when the listed direct patches all resolve, source transitive effects
        # and the true save-state attestation cannot be inferred from snapshot flags.
        if not problems:
            problems.append({'code':'TRUSTED_CHAT1_ROOT_BOUND_SNAPSHOT_ATTESTATION_NOT_INSTALLED',
              'domain':'Save & State','detail':'synthetic or caller-asserted coverage never authorizes Macro'})
        return self._block(problems,patches,perline)

    def _resolve_mio_row(self,row,s):
        binds=s.get('line_bindings')
        instances=s.get('mio_instances')
        map_ids=s.get('runtime_mio_source_id_map')
        types=s.get('equipment_model_types')
        if not all(isinstance(x,Mapping) for x in (binds,instances,map_ids,types)):
            return [],[] # Missing domain errors added by resolve_source_side.
        patches=[];errs=[]
        if row['domain']=='mio_policy':
            token=row['owning_object']
        else:token=row.get('owning_trait_token')
        for lineid,info in binds.items():
            if not isinstance(info,Mapping):
                errs.append({'code':'MALFORMED_LINE_MIO_BINDING','line_id':lineid});continue
            mid=info.get('mio_runtime_id');model=info.get('equipment_model_id')
            org=map_ids.get(str(mid)); inst=instances.get(str(mid))
            if org is None or not isinstance(inst,Mapping) or str(model) not in types:
                errs.append({'code':'UNKNOWN_MIO_OR_EQUIPMENT_ROOT_STATE','line_id':lineid,
                             'mio_runtime_id':mid,'equipment_model_id':model});continue
            if org not in self._mio_by_id:
                errs.append({'code':'UNKNOWN_MIO_SOURCE_ORGANIZATION','line_id':lineid,
                             'mio_source_id':org});continue
            if row['domain']=='mio_policy':
                selected=inst.get('selected_policies')
                if not isinstance(selected,list):
                    errs.append({'code':'MIO_SELECTED_POLICY_STATE_UNRESOLVED','line_id':lineid});continue
                if token not in selected:continue
            else:
                if row['owning_object'] not in self._mio_by_id[org].get('include_chain_source_order',[]):continue
                selected=inst.get('selected_traits')
                if not isinstance(selected,list):
                    errs.append({'code':'MIO_SELECTED_TRAIT_STATE_UNRESOLVED','line_id':lineid});continue
                if 'initial_trait' not in row['structural_path'] and token not in selected:continue
                if 'trait' not in row['structural_path'] and 'add_trait' not in row['structural_path'] and 'initial_trait' not in row['structural_path']:
                    errs.append({'code':'MIO_BONUS_OUTSIDE_KNOWN_TRAIT_CONTEXT','line_id':lineid,
                                 'occurrence_id':row['occurrence_id']});continue
            # Equipment selector resolution needs source equipment group definitions.
            selectors=[x['key'] for x in row['scope_path'] if x['key'].startswith('mio_cat_')]
            equipment_types=types[str(model)]
            if not isinstance(equipment_types,list):
                errs.append({'code':'MODEL_EQUIPMENT_TYPE_SET_MISSING','line_id':lineid});continue
            if 'same_as_mio' in row['structural_path'] and not info.get('equipment_identity_source_verified'):
                errs.append({'code':'MIO_SAME_AS_MIO_EQUIPMENT_APPLICABILITY_UNPROVED',
                            'line_id':lineid,'occurrence_id':row['occurrence_id']});continue
            if selectors:
                # Selector expansion is source-only: missing group/category must
                # block, not default to all equipment.
                group_map=self.mio.get('equipment_group_definitions',{}).get('body',{})
                matched=False;unrecognized=[]
                for selector in selectors:
                    group=group_map.get(selector) if isinstance(group_map,Mapping) else None
                    if not isinstance(group,Mapping):unrecognized.append(selector);continue
                    vals=group.get('equipment_type',[])
                    if isinstance(vals,str):vals=[vals]
                    if isinstance(vals,list) and set(vals).intersection(equipment_types):matched=True
                if unrecognized:
                    errs.append({'code':'MIO_EQUIPMENT_GROUP_SELECTOR_UNRESOLVED',
                                 'line_id':lineid,'source_selectors':unrecognized});continue
                if not matched:continue
            # Presence of an unresolved source-level trait/policy guard blocks
            # selection until Chat 1 provides the relevant condition state.
            # Selection-time allowed/visible/available do not themselves
            # switch an already active save-selected trait on and off. True
            # production selectors (equipment type and conditional limit) do.
            skip_equipment=False;unknown_guard=[]
            for parent in row.get('source_container_requirements',[]):
                for guard in parent['source_conditions']:
                    key=guard['key'];val=guard.get('raw_structure')
                    if key=='limit_to_equipment_type':
                        wanted=val if isinstance(val,list) else [val] if isinstance(val,str) else []
                        if not wanted:unknown_guard.append(key)
                        elif not set(wanted).intersection(equipment_types):skip_equipment=True
                    elif key=='allowed':
                        # Verify the simple source original_tag condition. A
                        # selected foreign MIO needs explicit imported owner tag.
                        if isinstance(val,dict) and set(val)=={'original_tag'}:
                            observed_tag=s.get('country_state',{}).get('original_tag')
                            if observed_tag!=val['original_tag']:
                                unknown_guard.append('allowed.original_tag')
                        elif isinstance(val,dict) and val.get('always') is True:
                            pass
                        else:unknown_guard.append('allowed.complex')
                    elif key in ('limit','trigger','enable','potential'):
                        unknown_guard.append(key)
            if skip_equipment:continue
            if unknown_guard:
                errs.append({'code':'MIO_SOURCE_GUARD_EVALUATION_PENDING','line_id':lineid,
                             'occurrence_id':row['occurrence_id'],
                             'unresolved_source_guards':sorted(set(unknown_guard))});continue
            value=row['value_expression'].get('value')
            if row['value_expression']['type']!='scalar':
                errs.append({'code':'MIO_PRODUCTION_BONUS_EXPRESSION_UNRESOLVED','line_id':lineid,
                             'occurrence_id':row['occurrence_id']});continue
            try:patches.append(_patch(row,value,int(lineid)))
            except (ValueError,TypeError):
                errs.append({'code':'MIO_PRODUCTION_BONUS_NONNUMERIC','line_id':lineid,
                             'occurrence_id':row['occurrence_id']})
        return patches,errs

    def resolve_autonomy_source_factor(self,autonomy_id:str)->dict[str,Any]:
        matches=[x for x in self.autonomy['states'] if x['autonomy_id']==autonomy_id]
        if len(matches)!=1:
            return {'status':'UNRESOLVED_DEPENDENCY','blocker_reason':'AUTONOMY_SOURCE_TYPE_UNKNOWN',
                    'autonomy_id':autonomy_id}
        x=matches[0]
        if x['cic_to_overlord_factor'] is None or x['mic_to_overlord_factor'] is None:
            return {'status':'SOURCE_FACTOR_ABSENT_NOT_ASSUMED_ZERO',
                    'autonomy_id':autonomy_id,'source_path':x['source_path'],
                    'source_sha256':x['source_sha256'],
                    'cic_to_overlord_factor':x['cic_to_overlord_factor'],
                    'mic_to_overlord_factor':x['mic_to_overlord_factor'],
                    'runtime_aggregation':'UNRESOLVED'}
        return {'status':'SOURCE_FACTOR_MAPPED_NOT_RUNTIME_FACTORY_COUNT',
                'autonomy_id':autonomy_id,'source_path':x['source_path'],
                'source_sha256':x['source_sha256'],
                'cic_to_overlord_factor':x['cic_to_overlord_factor'],
                'mic_to_overlord_factor':x['mic_to_overlord_factor'],
                'conditions':x['conditions'],'runtime_aggregation':'UNRESOLVED'}


def resolve_source_side_preturn(universe:FactoryEfficiencySourceUniverse,
                                  snapshot:Mapping[str,Any]|None)->SourceResolutionResult:
    return universe.resolve_source_side(snapshot)
