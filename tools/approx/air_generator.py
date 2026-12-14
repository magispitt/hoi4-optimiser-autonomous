"""Complete design enumeration on the certified Air Designer v0.8 (PLANNING_APPROXIMATION).

The certified ``AircraftExhaustiveGenerator`` leaves a slot's last choice selected when that choice
fails the count, role, conflict or weight check (it ``continue``s past its own clean-up, and unlike
``ShipExhaustiveGenerator`` has none after the slot loop). Sibling branches then test their partial
designs against that stale module and prune legal designs (OPEN_ISSUES
AIR_DESIGNER_GENERATOR_OMITS_LEGAL_DESIGNS).

The repair is a subclass; the certified, byte-verified source is imported unmodified and every
legality rule, statistic and search step is still its own. Only two inherited hooks are wrapped: the
partial-check hook hands over the live selection, and each slot's candidate list removes that slot
from the selection once it has been fully iterated. The certified search writes every slot again
before reaching a leaf, so nothing else reads a stale entry. ``tools/approx/tests/test_air_generator.py``
checks the result against brute-force enumeration and fails if the certified internals change.

``pareto_survivors`` returns the same survivor set as the certified ``AircraftParetoPruner`` under its
safe-default policy, computing each design's partition and dimension vector once instead of once per
pairwise comparison (the complete space is thousands of designs; the certified pass takes minutes).
It uses the certified policy, partition key and candidate validation, computes no statistic, and the
tests compare both pruners' survivors.
"""
from __future__ import annotations

from operator import ge


class _SlotChoices(list):
    """One slot's candidates; exhausting the iteration clears the slot from the live selection."""

    def __init__(self, choices, generator, slot_id):
        super().__init__(choices)
        self._generator = generator
        self._slot_id = slot_id

    def __iter__(self):
        yield from super().__iter__()
        selected = self._generator._live_selection
        if selected is not None:
            selected.pop(self._slot_id, None)


def complete_generator(air, compiled):
    """A generator from the loaded certified designer module ``air`` that emits every legal design."""

    class CompleteAircraftGenerator(air.AircraftExhaustiveGenerator):
        _live_selection = None

        def _candidate_modules(self, frame, slot_id, context, request):
            return _SlotChoices(super()._candidate_modules(frame, slot_id, context, request), self, slot_id)

        def _partial_count_ok(self, frame, materialized, stats):
            self._live_selection = materialized
            return super()._partial_count_ok(frame, materialized, stats)

    return CompleteAircraftGenerator.from_compiled(compiled)


def _dimensions(policy, candidate, resources):
    """The candidate's dominance vector, every component oriented so that larger is better."""
    stats = candidate.stats
    vector = [stats.stat(x) for x in policy.maximize_stats] + [-stats.stat(x) for x in policy.minimize_stats]
    if policy.compare_mission_stats:
        missions = stats.mission_map
        for mission in sorted(missions):
            vector += [missions[mission].stat(x) for x in policy.mission_maximize_stats]
            vector += [-missions[mission].stat(x) for x in policy.mission_minimize_stats]
    held = stats.resource_map
    vector += [-float(held.get(x, 0.0)) for x in resources]
    return tuple(vector)


def pareto_survivors(air, pruner, candidates, context):
    """Nondominated candidates (design-ID order) and the certified pruner's statistics object as a dict."""
    policy = pruner.policy
    if policy.epsilon or policy.collapse_equivalent or not policy.partition_by_mission_set:
        raise ValueError("fast Pareto pass supports only exact dominance that keeps equivalents and separates "
                         "mission sets (the certified safe default)")
    stats = air.AircraftParetoStats()
    partitions = {}
    for candidate in candidates:
        stats.candidates_seen += 1
        partitions.setdefault(pruner._partition_key(candidate), []).append(candidate)
    stats.partitions_created = len(partitions)
    survivors = []
    for members in partitions.values():
        resources = set(policy.resource_ids)
        if policy.minimize_all_resources:
            for c in members:
                resources.update(c.stats.resource_map)
        resources = sorted(resources)
        equal = {}
        for c in members:
            equal.setdefault(_dimensions(policy, c, resources), []).append(c)
        front = []
        # A dominator is lexicographically greater, so it is always visited before what it dominates.
        for vector in sorted(equal, reverse=True):
            for i, kept in enumerate(front):
                stats.comparisons += 1
                if all(map(ge, kept, vector)):
                    stats.dominated_rejected += len(equal[vector])
                    if i:
                        front.insert(0, front.pop(i))  # strong dominators first
                    break
            else:
                front.append(vector)
                survivors += equal[vector]
    survivors.sort(key=lambda c: c.design_id)
    stats.frontier_size = len(survivors)
    return tuple(survivors), stats.to_dict()
