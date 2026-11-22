"""Declared UK land/air candidate slices using the public specialist owners."""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import re
from .checkpoint_frontier_artifacts import digest
from .finished_models import FinishedProductionModel, require
from .fieldability import template_training_time_from_candidate
from .ordinary_force_portfolio import SourceTrainingTemplate


def _balanced_block(text, start):
    opening = text.find('{', start)
    require(opening >= 0, 'source block lacks opening brace')
    depth = 0; quoted = False; escaped = False
    for i in range(opening, len(text)):
        ch = text[i]
        if quoted:
            if escaped: escaped = False
            elif ch == '\\': escaped = True
            elif ch == '"': quoted = False
            continue
        if ch == '"': quoted = True
        elif ch == '{': depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0: return text[start:i + 1]
    raise ValueError('unterminated source block')


def audit_eng_starting_templates(source_path):
    """Extract the explicitly declared 1936 ENG templates with source receipts."""
    path = Path(source_path); raw = path.read_bytes(); text = raw.decode('utf-8-sig')
    rows = []
    for match in re.finditer(r'(?m)^\s*division_template\s*=\s*\{', text):
        block = _balanced_block(text, match.start())
        name_match = re.search(r'(?m)^\s*name\s*=\s*"([^"]+)"', block)
        require(name_match is not None, 'ENG starting template lacks a literal name')
        placements = {}
        for section in ('regiments', 'support'):
            section_match = re.search(r'(?m)^\s*' + section + r'\s*=\s*\{', block)
            section_block = '' if section_match is None else _balanced_block(block, section_match.start())
            placements[section] = [
                {'battalion_id': x.group(1), 'x': int(x.group(2)), 'y': int(x.group(3))}
                for x in re.finditer(
                    r'(?m)^\s*([A-Za-z0-9_]+)\s*=\s*\{\s*x\s*=\s*(\d+)\s+y\s*=\s*(\d+)\s*\}',
                    section_block,
                )
            ]
        rows.append({
            'name': name_match.group(1),
            'regiments': placements['regiments'],
            'support': placements['support'],
            'source_block_sha256': sha256(block.encode('utf-8')).hexdigest(),
        })
    require(rows, 'ENG source has no starting division templates')
    normalized_path = str(path).replace('\\', '/')
    logical_path = ('history/' + normalized_path.split('/history/', 1)[1]
                    if '/history/' in normalized_path else path.name)
    receipt = {
        'source_path': logical_path,
        'source_file_sha256': sha256(raw).hexdigest(),
        'templates': rows,
        'availability': 'EXACT explicit 1936 country OOB starting-template declaration',
        'army_xp_boundary': (
            'unchanged starting templates require no template-edit procurement; edited templates remain '
            'blocked until the campaign owner carries and spends exact Army XP'
        ),
    }
    receipt['fingerprint'] = 'engstartingtemplates-' + digest(receipt)
    return receipt


def generate_source_starting_land_candidates(bridge, country, unit_source_path, *, template_names=(
    'Infantry Division', 'Colonial Garrison',
)):
    """Regenerate selected explicit UK starting templates through Land Designer v0.14."""
    audit = audit_eng_starting_templates(unit_source_path)
    source_by_name = {x['name']: x for x in audit['templates']}
    require(all(x in source_by_name for x in template_names), 'requested UK starting template is absent from source')
    bridge._ensure_designer_path('land_designer')
    from hoi4_land_designer import (
        DivisionContext, DivisionLegalityContext, DivisionGenerationRequest,
        DivisionConstrainedGenerator,
    )
    from hoi4_land_designer.battalions.equipment import EquipmentCatalog
    catalog = EquipmentCatalog.from_compiled(bridge.compact)

    def unit(battalion, assignments):
        return {'unit': {'battalion': battalion, 'loadout': {'assignments': [
            {'requirement': requirement, 'profile': catalog.profile(equipment).to_dict()}
            for requirement, equipment in assignments
        ]}}}

    infantry = unit('infantry', (('infantry_equipment', 'infantry_equipment_1'),))
    engineer = unit('engineer', (
        ('infantry_equipment', 'infantry_equipment_1'),
        ('support_equipment', 'support_equipment_1'),
    ))
    support_artillery = unit('artillery', (('artillery_equipment', 'artillery_equipment_1'),))
    specs = {
        'Infantry Division': dict(lines=9, columns=3, supports=(engineer, support_artillery)),
        'Colonial Garrison': dict(lines=6, columns=2, supports=()),
    }
    ctx = DivisionContext.from_dict(bridge._land_context(country))
    legality = DivisionLegalityContext.from_dict(bridge._land_legality(country))
    generator = DivisionConstrainedGenerator.from_compiled(bridge.compact)
    rows = []
    templates = []
    for name in template_names:
        spec = specs[name]; source = deepcopy(source_by_name[name])
        require(len(source['regiments']) == spec['lines'], f'{name} source line count changed')
        require(len({x['x'] for x in source['regiments']}) == spec['columns'], f'{name} source regiment columns changed')
        expected_supports = sorted(x['battalion_id'] for x in source['support'])
        require(expected_supports == sorted(
            x['unit']['battalion'] for x in spec['supports']
        ), f'{name} source support companies changed')
        request = DivisionGenerationRequest.from_dict({
            'line_candidates': [infantry],
            'support_candidates': list(spec['supports']),
            'min_line_battalions': spec['lines'], 'max_line_battalions': spec['lines'],
            'min_regiment_columns': spec['columns'], 'max_regiment_columns': spec['columns'],
            'min_support_companies': len(spec['supports']),
            'max_support_companies': len(spec['supports']),
            'include_divisional_support': bool(spec['supports']),
            'include_regimental_support': False,
            'layout_mode': 'canonical', 'max_templates': None,
        })
        generated = generator.generate(legality, ctx, request)
        source_column_lengths = tuple(sorted(
            sum(1 for x in source['regiments'] if x['x'] == column)
            for column in sorted({x['x'] for x in source['regiments']})
        ))
        exact = tuple(
            row for row in generated.divisions
            if tuple(sorted(len(column.battalions) for column in row.template.regiments)) == source_column_lengths
        )
        require(len(exact) == 1, f'{name} source regiment layout did not select one exact Land Designer template')
        candidate = exact[0]
        adapter = bridge.land_adapter.adapt_division_stat_result(candidate.stats, name=name)
        combat = adapter.to_simulator_division_stats(bridge.land_combat)
        requirements = {x.equipment_id: x.quantity for x in adapter.equipment_requirements}
        row = {
            'role': ('source_infantry_division' if name == 'Infantry Division' else 'source_colonial_garrison'),
            'source_template_name': name,
            'source_template': source,
            'source_audit_fingerprint': audit['fingerprint'],
            'template_id': candidate.template.template_id,
            'candidate': candidate.to_dict(),
            'generation': dict(generated.stats),
            'request': request.to_dict(),
            'division_context': ctx.to_dict(),
            'legality_context': legality.to_dict(),
            'adapter': adapter.to_dict(),
            'combat_stats': asdict(combat),
            'training_days': template_training_time_from_candidate(candidate, bridge.compact),
            'requirements': requirements,
            'availability': 'EXACT explicit unchanged ENG 1936 starting template; zero Army-XP edit cost',
            'army_xp_edit_cost': 0.0,
        }
        row['fingerprint'] = 'sourcelandcandidate-' + digest(row)
        rows.append(row)
        templates.append(SourceTrainingTemplate(
            template_id='eng-source-' + name.lower().replace(' ', '-'),
            template_name=name,
            template_fingerprint=row['fingerprint'],
            manpower_per_force=float(row['combat_stats']['manpower']),
            equipment_per_force=tuple(sorted((str(k), float(v)) for k, v in requirements.items())),
            training_time_days=float(row['training_days']),
            source=str(audit['source_path']) + '#' + name,
            availability=row['availability'], specialist_payload=row,
        ))
    out = {'audit': audit, 'land': rows, 'training_templates': [x.to_dict() for x in templates]}
    out['fingerprint'] = 'sourcelandcandidates-' + digest(out)
    return out


def generate_source_template_edit_candidates(bridge, country, starting_candidates):
    """Build the complete bounded v0.83 UK edit frontier through Land Designer.

    The declared universe adds one infantry battalion to either source baseline,
    adds engineers to Colonial Garrison, or adds support AA to Infantry Division.
    Land Designer performs generation, baseline-aware legality, exact XP costing,
    stat calculation and safe Pareto pruning.  No candidate cap is used.
    """
    bridge._ensure_designer_path('land_designer')
    from hoi4_land_designer import (
        DivisionContext, DivisionLegalityContext, DivisionGenerationRequest,
        DivisionConstrainedGenerator, DivisionParetoPruner, DivisionTemplate,
    )
    from hoi4_land_designer.battalions.equipment import EquipmentCatalog
    catalog = EquipmentCatalog.from_compiled(bridge.compact)

    def unit(battalion, assignments):
        return {'unit': {'battalion': battalion, 'loadout': {'assignments': [
            {'requirement': requirement, 'profile': catalog.profile(equipment).to_dict()}
            for requirement, equipment in assignments
        ]}}}

    infantry = unit('infantry', (('infantry_equipment', 'infantry_equipment_1'),))
    engineer = unit('engineer', (
        ('infantry_equipment', 'infantry_equipment_1'),
        ('support_equipment', 'support_equipment_1'),
    ))
    support_artillery = unit('artillery', (('artillery_equipment', 'artillery_equipment_1'),))
    support_aa = unit('anti_air', (('anti_air_equipment', 'anti_air_equipment_1'),))
    ctx = DivisionContext.from_dict(bridge._land_context(country))
    legality_raw = bridge._land_legality(country)
    # Cost discovery is independent from campaign affordability.  Omitting the
    # balance lets Land Designer return every otherwise-legal candidate and its
    # exact cost; the campaign action owner filters against current persisted XP.
    legality_raw.pop('army_experience', None)
    legality = DivisionLegalityContext.from_dict(legality_raw)
    generator = DivisionConstrainedGenerator.from_compiled(bridge.compact)
    pruner = DivisionParetoPruner.from_compiled(bridge.compact)
    by_name = {x['source_template_name']: x for x in starting_candidates['land']}
    training_by_name = {
        x['template_name']: SourceTrainingTemplate.from_mapping(x)
        for x in starting_candidates['training_templates']
    }
    declarations = (
        ('Infantry Division', 'add_infantry_existing_regiment', 10, 3,
         (engineer, support_artillery), (infantry,)),
        ('Colonial Garrison', 'add_infantry_existing_regiment', 7, 2,
         (), (infantry,)),
        ('Colonial Garrison', 'add_engineers', 6, 2,
         (engineer,), (infantry,)),
        ('Infantry Division', 'add_support_aa', 9, 3,
         (engineer, support_artillery, support_aa), (infantry,)),
    )
    rows = []
    audits = []
    for baseline_name, role, lines, columns, supports, line_candidates in declarations:
        base_row = by_name[baseline_name]
        baseline = DivisionTemplate.from_dict(base_row['candidate']['template'])
        request = DivisionGenerationRequest.from_dict({
            'line_candidates': list(line_candidates),
            'support_candidates': list(supports),
            'min_line_battalions': lines, 'max_line_battalions': lines,
            'min_regiment_columns': columns, 'max_regiment_columns': columns,
            'min_support_companies': len(supports),
            'max_support_companies': len(supports),
            'include_divisional_support': bool(supports),
            'include_regimental_support': False,
            'layout_mode': 'canonical', 'max_templates': None,
        })
        generated = generator.generate(legality, ctx, request, baseline_template=baseline)
        require(not generated.stats.get('stopped_by_limit', False),
                'bounded template edit generation was truncated')
        frontier = pruner.prune_generated(
            generated.divisions, legality, ctx, baseline_template=baseline,
        )
        require(frontier.candidates, 'declared template edit produced no Pareto candidates: ' + role)
        audits.append({
            'baseline': baseline_name, 'role': role, 'request': request.to_dict(),
            'generation': dict(generated.stats),
            'pareto': {
                'policy_fingerprint': frontier.policy_fingerprint,
                'legality_context_fingerprint': frontier.legality_context_fingerprint,
                'division_context_fingerprint': frontier.division_context_fingerprint,
                'baseline_template_fingerprint': frontier.baseline_template_fingerprint,
                'source_set_sha256': frontier.source_set_sha256,
                'candidate_ids': [x.template_id for x in frontier.candidates],
                'stats': dict(frontier.stats),
            },
            'baseline_designer_fingerprint': baseline.fingerprint,
        })
        source_training = training_by_name[baseline_name]
        for candidate in frontier.candidates:
            receipt = candidate.to_dict()
            xp = receipt['legality']['army_xp_edit']
            require(isinstance(xp, dict) and xp['total'] > 0,
                    'edited candidate lacks a positive Land Designer XP cost')
            adapter = bridge.land_adapter.adapt_division_stat_result(
                candidate.stats, name=f'{baseline_name} — {role}'
            )
            combat = adapter.to_simulator_division_stats(bridge.land_combat)
            requirements = {x.equipment_id: x.quantity for x in adapter.equipment_requirements}
            row = {
                'role': role, 'baseline_template_name': baseline_name,
                'baseline_training_template_fingerprint': source_training.template_fingerprint,
                'baseline_designer_template_fingerprint': baseline.fingerprint,
                'template_id': candidate.template_id, 'candidate': receipt,
                'request': request.to_dict(), 'division_context': ctx.to_dict(),
                'legality_context': legality.to_dict(),
                'adapter': adapter.to_dict(), 'combat_stats': asdict(combat),
                'training_days': template_training_time_from_candidate(candidate, bridge.compact),
                'requirements': requirements, 'army_xp_edit_cost': float(xp['total']),
                'availability': (
                    'EXACT only after the bound dated Army-XP template-edit transaction is applied'
                ),
                'pareto_policy_fingerprint': frontier.policy_fingerprint,
                'source_set_sha256': frontier.source_set_sha256,
            }
            row['fingerprint'] = 'sourceeditcandidate-' + digest(row)
            training = SourceTrainingTemplate(
                template_id='eng-edit-' + candidate.template_id,
                template_name=f'{baseline_name} — {role}',
                template_fingerprint=row['fingerprint'],
                manpower_per_force=float(row['combat_stats']['manpower']),
                equipment_per_force=tuple(sorted((str(k), float(v)) for k, v in requirements.items())),
                training_time_days=float(row['training_days']),
                source=(str(starting_candidates['audit']['source_path']) + '#' + baseline_name),
                availability=row['availability'], specialist_payload=row,
            )
            row['training_template'] = training.to_dict()
            rows.append(row)
    rows.sort(key=lambda x: (x['army_xp_edit_cost'], x['baseline_template_name'],
                             x['role'], x['template_id']))
    out = {
        'status': 'PARETO-EXACT within the complete declared bounded edit universe',
        'boundary': (
            'BOUNDED two exact UK starting baselines and four declared low-XP edit families; '
            'no template cap or HEURISTIC pruning'
        ),
        'candidates': rows, 'declaration_audits': audits,
        'candidate_count': len(rows),
        'costs': sorted({x['army_xp_edit_cost'] for x in rows}),
    }
    out['fingerprint'] = 'sourceeditfrontier-' + digest(out)
    return out


def generate_candidates(bridge, country, legal_ground_options):
    bridge._ensure_designer_path('land_designer')
    from hoi4_land_designer import (DivisionContext, DivisionLegalityContext, DivisionGenerationRequest,
        DivisionConstrainedGenerator, DivisionParetoPruner)
    from hoi4_land_designer.battalions.equipment import EquipmentCatalog
    catalog = EquipmentCatalog.from_compiled(bridge.compact)
    legal = {x.payload['equipment_id']: x for x in legal_ground_options}
    equipment = ['infantry_equipment_1', 'artillery_equipment_1', 'anti_air_equipment_1', 'motorized_equipment_1']
    require(all(x in legal for x in equipment), 'bounded land equipment unavailable in current country')
    models = [FinishedProductionModel.from_land_equipment(catalog, x, legal[x], country) for x in equipment]
    def unit(battalion, ids):
        return dict(unit=dict(battalion=battalion, loadout=dict(assignments=[
            dict(requirement=catalog.profile(e).archetype_id, profile=catalog.profile(e).to_dict()) for e in ids])))
    infantry = unit('infantry', ['infantry_equipment_1'])
    motorized = unit('motorized', ['infantry_equipment_1', 'motorized_equipment_1'])
    ctx = DivisionContext.from_dict(bridge._land_context(country))
    legality = DivisionLegalityContext.from_dict(bridge._land_legality(country))
    land = []
    for role, line, n, support in [
        ('economical_infantry', infantry, 4, None),
        ('artillery_infantry', infantry, 4, unit('artillery', ['artillery_equipment_1'])),
        ('aa_infantry', infantry, 4, unit('anti_air', ['anti_air_equipment_1'])),
        ('mobile_infantry', motorized, 3, None),
    ]:
        request = DivisionGenerationRequest.from_dict(dict(line_candidates=[line],
            support_candidates=[] if support is None else [support], min_line_battalions=n, max_line_battalions=n,
            min_regiment_columns=1, max_regiment_columns=1, min_support_companies=int(support is not None),
            max_support_companies=int(support is not None), include_regimental_support=False, max_templates=None))
        generated = DivisionConstrainedGenerator.from_compiled(bridge.compact).generate(legality, ctx, request)
        frontier = DivisionParetoPruner.from_compiled(bridge.compact).prune_generated(generated.divisions, legality, ctx)
        require(len(frontier.candidates) == 1, 'declared exact land candidate did not generate uniquely: '+role)
        candidate = frontier.candidates[0]
        adapter = bridge.land_adapter.adapt_division_stat_result(candidate.stats, name=role)
        combat = adapter.to_simulator_division_stats(bridge.land_combat)
        row = dict(role=role, template_id=candidate.template_id, candidate=candidate.to_dict(),
            generation=dict(generated.stats), request=request.to_dict(), division_context=ctx.to_dict(),
            legality_context=legality.to_dict(), pareto=dict(stats=dict(frontier.stats),
                policy_fingerprint=frontier.policy_fingerprint, source_set_sha256=frontier.source_set_sha256), adapter=adapter.to_dict(),
            combat_stats=asdict(combat), training_days=template_training_time_from_candidate(candidate, bridge.compact),
            requirements={x.equipment_id: x.quantity for x in adapter.equipment_requirements},
            availability='BOUNDED declared template availability; template editing/Army XP procurement not simulated')
        row['fingerprint'] = 'landcandidate-' + digest(row)
        land.append(row)
    bridge._ensure_designer_path('air_designer')
    from hoi4_air_designer import (AircraftDesignContext, AircraftGenerationRequest, AircraftExhaustiveGenerator,
        AircraftParetoPruner, adapt_pareto_candidate)
    air_context = AircraftDesignContext.from_dict(bridge._air_context(country))
    weapons = ['light_mg_2x', 'light_mg_4x', 'bomb_locks']
    air_request = AircraftGenerationRequest.from_dict(dict(airframe_ids=['small_plane_airframe_1'],
        allow_modules=weapons+['engine_2_1x'], per_slot_deny={'fixed_auxiliary_weapon_slot_1': weapons},
        include_empty_optional=True))
    generator = AircraftExhaustiveGenerator.from_compiled(bridge.compact)
    frontier = AircraftParetoPruner.from_compiled(bridge.compact).generate_and_prune(generator, air_context, air_request)
    require(not generator.last_stats.stopped_by_limit and len(frontier.candidates) >= 2, 'incomplete air candidate set')
    air = []
    for candidate in frontier.candidates:
        mission = 'cas' if candidate.stats.resolved_role == 'cas' else 'air_superiority'
        adapter = adapt_pareto_candidate(candidate, mission_type=mission)
        model = FinishedProductionModel.from_aircraft(candidate, air_context)
        row = dict(model=model.to_dict(), candidate=candidate.to_dict(), adapter=adapter.to_dict(), mission=mission,
            combat_stats=asdict(adapter.to_simulator_aircraft_stats(bridge.air_combat)))
        row['fingerprint'] = 'aircandidate-' + digest(row)
        air.append(row); models.append(model)
    out = dict(land=land, air=air, air_generation=generator.last_stats.to_dict(), air_frontier=frontier.to_dict(),
        air_context=air_context.to_dict(), air_request=air_request.to_dict(), models=[x.to_dict() for x in models],
        boundary='BOUNDED exact source-legal finished designs/templates; specialist PARETO-EXACT reduction; no HEURISTIC')
    out['fingerprint'] = 'landaircandidates-' + digest(out)
    return out
