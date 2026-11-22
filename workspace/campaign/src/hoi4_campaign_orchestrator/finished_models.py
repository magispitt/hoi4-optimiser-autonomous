"""Immutable handoffs from specialist owners; no design or production formula.

Serialized evidence is a trusted owner receipt, not a cryptographic attestation.
Resources retain the owners' per-factory meaning; Macro's legacy input spelling
is resources_per_unit. No efficiency override is ever emitted for a new line.
"""
from dataclasses import dataclass
from copy import deepcopy
import json, math
from hashlib import sha256

from .checkpoint_frontier_artifacts import canonical, digest
from .version import GAME_VERSION, EXPECTED_SOURCE_SET_SHA256, EXPECTED_CONTEXT_SOURCE_SHA256


def require(ok, message):
    if not ok:
        raise ValueError(message)


@dataclass(frozen=True, slots=True)
class FinishedProductionModel:
    _json: str

    def __post_init__(self):
        raw = json.loads(self._json)
        require(set(raw) == {'schema', 'domain', 'owner_version', 'game_version', 'source_set_sha256',
            'model_id', 'unit_ic', 'resources_per_factory', 'factory_type', 'roles', 'owner_evidence'},
            'finished model has unknown or missing fields')
        require(raw['schema'] == 1 and raw['game_version'] == GAME_VERSION and
                raw['source_set_sha256'] == EXPECTED_SOURCE_SET_SHA256, 'finished model source/version mismatch')
        require(raw['factory_type'] == 'mil', 'finished model supports MIL only')
        require(raw['domain'] in {'air', 'land'} and bool(raw['roles']), 'unknown finished model domain/roles')
        evidence = raw['owner_evidence']
        require(isinstance(evidence, dict) and evidence.get('context') and evidence.get('result'), 'missing owner provenance')
        result = evidence['result']
        if raw['domain'] == 'air':
            require(raw['owner_version'] == 'Aircraft Designer 0.8.0', 'unsupported aircraft owner')
            require(result['source_set_sha256'] == raw['source_set_sha256'] and
                    result['game_version'] == GAME_VERSION, 'aircraft result source mismatch')
            require(result['context_fingerprint'] == evidence['context']['fingerprint'], 'aircraft context mismatch')
            ctx=deepcopy(evidence['context']); claimed=ctx.pop('fingerprint')
            require(claimed=='airctx-'+sha256(json.dumps(ctx,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()[:16],
                'aircraft context fingerprint does not match its contents')
            require(result['legality']['is_legal'] and result['buildability']['buildable'], 'illegal/unbuildable aircraft')
            require(not any(x.get('severity') in {'error', 'fatal'} for x in result['issues']), 'aircraft owner reported error')
            expected_id, cost, resources = result['design_id'], result['stats']['build_cost_ic'], result['resources']
            require(raw['roles'] == sorted(result['mission_stats']), 'aircraft mission provenance mismatch')
            require(evidence.get('design', {}).get('fingerprint') == expected_id, 'aircraft design identity mismatch')
            design=evidence['design']
            identity={k:design[k] for k in ('schema_version','airframe_id','modules')}
            require(expected_id=='aircraft-'+sha256(json.dumps(identity,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()[:16],
                'aircraft design fingerprint does not match its contents')
            require(result['legality']['context_fingerprint']==claimed and result['legality']['design_fingerprint']==expected_id,
                'aircraft legality proof is bound to different inputs')
        else:
            require(raw['owner_version'] == 'Land Designer 0.14.0 EquipmentCatalog', 'unsupported land equipment owner')
            require(result['source_kind'] == 'equipment', 'only conventional land equipment is supported')
            option = evidence['source_legal_option']
            require(option['payload']['equipment_id'] == result['id'] and option['source'], 'missing source equipment unlock proof')
            require(evidence['context']['source_set_sha256'] == EXPECTED_CONTEXT_SOURCE_SHA256, 'land country context source mismatch')
            expected_id, cost, resources = result['id'], result['stats']['build_cost_ic'], result['resources']
            require(option['payload']['unit_ic'] == cost and option['payload']['resources_per_unit'] == resources,
                    'Land Designer and production owner disagree on equipment cost/resources')
            require(raw['roles'] == [result['archetype']], 'land equipment role mismatch')
        require(raw['model_id'] == expected_id and raw['unit_ic'] == cost and raw['resources_per_factory'] == resources,
                'finished model differs from specialist result')
        require(type(cost) in (int, float) and math.isfinite(cost) and cost > 0, 'invalid model IC')
        require(all(type(x) in (int, float) and math.isfinite(x) and x >= 0 for x in resources.values()), 'invalid model resources')
        object.__setattr__(self, '_json', canonical(raw))

    @property
    def fingerprint(self):
        return 'finishedmodel-' + digest(json.loads(self._json))

    @property
    def model_id(self):
        return json.loads(self._json)['model_id']

    def to_dict(self):
        return {**json.loads(self._json), 'fingerprint': self.fingerprint}

    @classmethod
    def from_mapping(cls, raw):
        body = deepcopy(dict(raw)); claimed = body.pop('fingerprint')
        out = cls(canonical(body))
        require(out.fingerprint == claimed, 'finished model integrity mismatch')
        return out

    @classmethod
    def from_aircraft(cls, candidate, context):
        result = candidate.stats.to_dict(include_trace=False)
        context_raw = context.to_dict()
        context_raw['fingerprint'] = context.fingerprint
        return cls(canonical(dict(schema=1, domain='air', owner_version='Aircraft Designer 0.8.0',
            game_version=result['game_version'], source_set_sha256=result['source_set_sha256'],
            model_id=result['design_id'], unit_ic=result['stats']['build_cost_ic'],
            resources_per_factory=result['resources'], factory_type='mil', roles=sorted(result['mission_stats']),
            owner_evidence=dict(context=context_raw, design=candidate.design.to_dict(), result=result))))

    @classmethod
    def from_land_equipment(cls, catalog, equipment_id, legal_option, country):
        profile = catalog.profile(equipment_id).to_dict()
        # Retain the exact country receipt identity and only the capability/stat
        # fields relevant to this handoff; characters/events are not model inputs.
        context={k:deepcopy(country[k]) for k in ('country_tag','game_version','source_set_sha256','fingerprint',
            'target_date','technologies','enabled_dlcs','mio_selection','equipment_stat_factors','equipment_add_stats','resource_additions')}
        return cls(canonical(dict(schema=1, domain='land', owner_version='Land Designer 0.14.0 EquipmentCatalog',
            game_version=catalog.game_version, source_set_sha256=catalog.source_set_sha256,
            model_id=profile['id'], unit_ic=profile['stats']['build_cost_ic'], resources_per_factory=profile['resources'],
            factory_type='mil', roles=[profile['archetype']], owner_evidence=dict(result=profile,
                context=context, source_legal_option=legal_option.to_dict()))))

    def validate_country(self, country):
        raw=json.loads(self._json);ctx=raw['owner_evidence']['context']
        require(sorted(ctx['technologies'])==sorted(country['technologies']) and
            sorted(ctx['enabled_dlcs'])==sorted(country['enabled_dlcs']), 'finished model capability context differs from current country; regenerate with its owner')
        for key in ('equipment_stat_factors','equipment_add_stats','resource_additions'):
            require(ctx.get(key,{})==country.get(key,{}), 'finished model modifier context differs from country')
        if raw['domain']=='land':require(ctx['country_tag']==country['country_tag'],'finished model country mismatch')
        else:require(not ctx['explicitly_unlocked_modules'] and not ctx['explicitly_unlocked_airframes'], 'explicit design unlock overrides are outside campaign boundary')

    def new_line(self, line_id, factories, start_date):
        require(type(factories) is int and factories > 0, 'a new line requires actual pending MILs')
        raw = json.loads(self._json)
        line = dict(line_id=line_id, equipment_id=raw['model_id'], factories=factories,
                    unit_ic=raw['unit_ic'], resources_per_unit=raw['resources_per_factory'],
                    factory_type='mil', start_date=start_date)
        # Design MIO effects are already in the finished stats. Production MIO
        # state is not inferred from them; this first slice requires no selected MIO.
        ctx = raw['owner_evidence']['context']
        require(not ctx.get('mio_organization_id') and not ctx.get('mio_selection'), 'production MIO handoff is outside this slice')
        return line


def validate_finished_line_bindings(production, macro=None):
    """Check immutable model/cost/resource provenance without touching Macro state."""
    lines = {x['line_id']: x for x in production.get('production_lines', ())}
    for lid, raw in production.get('finished_model_bindings', {}).items():
        model = FinishedProductionModel.from_mapping(raw)
        require(lid in lines, 'finished model binding has no input line')
        expected = model.to_dict()
        for line in [lines[lid]] + ([] if macro is None else [macro['production_lines'][lid]]):
            require(line['equipment_id'] == model.model_id and line['unit_ic'] == expected['unit_ic'] and
                    line.get('resources_per_unit', {}) == expected['resources_per_factory'] and
                    line.get('factory_type', 'mil') == 'mil', 'model switching or finished model mutation is forbidden')
