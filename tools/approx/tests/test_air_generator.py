"""L02d: the repaired air design generator against brute force and against the certified generator and pruner."""
import itertools

import pytest

from tools.approx.air_generator import complete_generator, pareto_survivors
from tools.approx.designer_bridge import load_compiled, load_designer

REPRODUCTION = ["basic_small_airframe", "aa_lmg", "aa_hmg", "engines_1"]
FRAME = "small_plane_airframe_1"
# One technology set per designer role that gives it more than one design.
ROLE_TECHS = {
    "fighter": REPRODUCTION,
    "cas": ["basic_small_airframe", "aa_lmg", "engines_1", "early_bombs"],
    "naval_bomber": ["basic_small_airframe", "aa_lmg", "engines_1", "air_torpedoe_1"],
    "heavy_fighter": ["basic_medium_airframe", "aa_lmg", "engines_1"],
}


@pytest.fixture(scope="module")
def bridge():
    air, _ = load_designer("air")
    compiled, _ = load_compiled()
    return air, compiled


def _inputs(air, techs, role, frames=()):
    context = air.AircraftDesignContext.from_dict(
        {"game_version": "1.19.2", "enabled_dlcs": ["By Blood Alone"], "technologies": sorted(techs)})
    return context, air.AircraftGenerationRequest.create(roles=[role], airframe_ids=list(frames), output_limit=None)


def _brute_force(air, generator, context, request, frame_id):
    """Every slot assignment, judged by the certified validator and calculator; no search pruning."""
    frame = generator.catalog.airframes[frame_id]
    slots = [s.slot_id for s in frame.slots]
    choices = [list(generator._candidate_modules(frame, s, context, request)) for s in slots]
    found = set()
    for combo in itertools.product(*choices):
        modules = {s: m for s, m in zip(slots, combo) if m is not None and frame.default_module_map.get(s) != m}
        design = air.AircraftDesign.create(frame_id, modules)
        legality = generator.validator.validate(design, context)
        if not legality.is_legal or legality.resolved_role not in request.roles:
            continue
        try:
            generator.stat_calculator.calculate(design, context, enforce_weight_thrust=True)
        except air.AircraftStatCalculationError:
            continue
        found.add(design.design_id)
    return found


def test_reproduction_is_complete(bridge):
    air, compiled = bridge
    context, request = _inputs(air, REPRODUCTION, "fighter", [FRAME])
    certified = air.AircraftExhaustiveGenerator.from_compiled(compiled).generate(context, request)
    repaired = complete_generator(air, compiled).generate(context, request)
    ids = [c.design.design_id for c in repaired]
    expected = _brute_force(air, complete_generator(air, compiled), context, request, FRAME)
    assert len(ids) == len(set(ids)) == len(expected) == 173
    assert set(ids) == expected
    assert len(certified) < 173 and {c.design.design_id for c in certified} <= expected


@pytest.mark.parametrize("role", sorted(ROLE_TECHS))
def test_each_role_matches_brute_force(bridge, role):
    air, compiled = bridge
    context, request = _inputs(air, ROLE_TECHS[role], role)
    repaired = complete_generator(air, compiled).generate(context, request)
    certified = air.AircraftExhaustiveGenerator.from_compiled(compiled).generate(context, request)
    ids = {c.design.design_id for c in repaired}
    assert ids and len(ids) == len(repaired)
    assert {c.design.design_id for c in certified} <= ids
    probe = complete_generator(air, compiled)
    expected = set()
    for frame_id in {c.design.airframe_id for c in repaired}:
        expected |= _brute_force(air, probe, context, request, frame_id)
    assert ids == expected


# heavy_fighter is left out here: its 11,297 designs take the certified pruner many minutes.
@pytest.mark.parametrize("role", ["cas", "fighter", "naval_bomber"])
def test_fast_pareto_matches_certified_pruner(bridge, role):
    air, compiled = bridge
    context, request = _inputs(air, ROLE_TECHS[role], role)
    pruner = air.AircraftParetoPruner.from_compiled(compiled, policy=air.AircraftParetoPolicy.safe_default())
    rows = list(pruner.candidates_from_generated(
        complete_generator(air, compiled).iter_designs(context, request), context))
    certified = pruner.prune_candidates(rows, context=context)
    survivors, stats = pareto_survivors(air, pruner, rows, context)
    assert [c.design_id for c in survivors] == [c.design_id for c in certified.candidates]
    assert stats["candidates_seen"] == len(rows) and stats["frontier_size"] == len(survivors)


def test_bound_applies_per_airframe_and_is_reported():
    from tools.approx.air_designs import designs_for
    sec = designs_for("fighter", REPRODUCTION, top=1000, limit=5)
    bounds = sec["search_bounds"]["value"]
    assert bounds["output_limit_scope"] == "per airframe" and bounds["stopped_by_limit"] is True
    assert FRAME in bounds["truncated_airframes"] and len(bounds["truncated_airframes"]) == 2  # land and carrier frame
    assert sec["generation"]["emitted"] == 10
    assert any(FRAME in u["value"] for u in sec["unresolved"])


def test_tank_generator_diagnostic_matches_brute_force_on_one_chassis():
    """L02d diagnostic: the certified tank generator passes selections by value, so it does not share the defect."""
    from tools.approx import tank_designs as td

    mod, _, full = td._land()
    generator = mod.TankExhaustiveGenerator(mod.TankCatalog.from_compiled(full))
    catalog = generator.catalog
    technologies = sorted({t for m in catalog.modules.values() for t in getattr(m, "unlock_technologies", ())}
                          | {t for c in catalog.chassis.values() for t in getattr(c, "unlock_technologies", ())})
    context = td.make_context(mod, technologies, ["No Step Back"])
    chassis_id = td.available_chassis(technologies, ["No Step Back"], (mod, None, full))[0]
    chassis = catalog.chassis[chassis_id]
    request = mod.TankGenerationRequest(chassis_ids=(chassis_id,), role="armor", include_upgrades=False,
                                        max_designs=None)
    # Up to three choices per slot (the last ones in ID order, so rejected last choices occur) keep brute force small.
    allow = []
    for index, slot in enumerate(chassis.module_slots):
        options = generator._module_options(chassis, index, {}, request, context, mod.TankGenerationStats())
        allow.append((slot.id, tuple(options[:1]) + tuple(options[-2:]) if len(options) > 3 else tuple(options)))
    request = mod.TankGenerationRequest(
        chassis_ids=(chassis_id,), role="armor", include_upgrades=False, max_designs=None,
        slot_module_allowlists=tuple((s, tuple(x for x in o if x != mod.EMPTY_MODULE_ID)) for s, o in allow
                                     if any(x != mod.EMPTY_MODULE_ID for x in o)))
    emitted = {g.design.design_id for g in generator.iter_designs(context, request)}
    choices = [list(generator._module_options(chassis, i, {}, request, context, mod.TankGenerationStats()))
               for i in range(len(chassis.module_slots))]
    expected = set()
    for combo in itertools.product(*choices):
        design = mod.TankDesign(chassis_id=chassis_id, role="armor", modules=tuple(
            mod.ModuleAssignment(s.id, m) for s, m in zip(chassis.module_slots, combo)))
        if generator.validator.validate_structure(design).is_legal and \
                generator.validator.validate(design, context).is_legal:
            expected.add(design.design_id)
    print(chassis_id, len(emitted), "of", len(expected))
    assert expected and emitted == expected
